"""
Tests for Embedded Media Metadata (`DMDM` trailer in `.dmdz`, `GIF89a 0x21 0xFE` in `.gif`),
Canonical Signature Parity (Batch Scraper <-> `FrontendSync`), `< 2 ms` `if_none_match_sig`
`not_modified` Short-Circuit, and Smart Metadata-Mismatch Batch Override.
"""

from __future__ import annotations

import asyncio
import io
import struct
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image

from app.application.consume_once_orchestrator import ConsumeOnceOrchestrator
from app.application.sync_metadata_policy import BatchExistingMediaIndex
from app.domain.batch_scraper_specs import BatchScrapeConfig, ChapterSelectionSpec, GifEncodingSpec
from app.domain.dmd_media_metadata import (
    DMDM_TRAILER_READ_WINDOW,
    GIF_HEADER_READ_WINDOW,
    DmdMediaMetadata,
    append_dmdz_metadata_trailer,
    compute_canonical_media_signature,
    extract_metadata_from_bytes,
    extract_render_sig_from_bytes,
    inject_gif_metadata_comment,
    strip_dmdz_metadata_trailer,
)
from app.domain.entities import FilterCriteria, MediaCandidate, PanelGeometry
from app.domain.ports import IFrameStreamerPort, IMediaTranscoderPort, IMqttControlGatewayPort
from app.infrastructure.persistence.dmd_profile_store import DmdProfileStore
from app.infrastructure.persistence.json_seen_repository import JsonSeenHistoryRepository
from app.infrastructure.persistence.on_demand_cache_store import FileOnDemandCacheStore
from app.infrastructure.persistence.server_config_store import ServerConfigStore
from app.infrastructure.rendering.batch_media_finalizer import (
    build_batch_media_metadata,
    encode_rgb24_file_to_dmdz_with_metadata,
)
from app.infrastructure.rendering.dmdz_codec import (
    decode_dmdz_bytes,
    encode_dmdz_bytes,
    ensure_dmdz_sibling,
)
from app.main import app


class _RecordingMqttGateway(IMqttControlGatewayPort):
    def __init__(self) -> None:
        self.published: list[tuple[str, dict[str, Any], bool]] = []

    def set_handlers(self, *args: Any, **kwargs: Any) -> None:
        return None

    async def publish_json(self, topic: str, data: dict[str, Any], retain: bool = False) -> None:
        self.published.append((topic, data, retain))


class _NoopStreamer(IFrameStreamerPort):
    active_streams_count: int = 0

    async def start_udp_clock_stream(self, *args: Any, **kwargs: Any) -> bool:
        return True

    async def stop_stream(self, dmd_id: str) -> None:
        return None


class _TrailerAwareFakeTranscoder(IMediaTranscoderPort):
    def __init__(self) -> None:
        self.calls: int = 0

    async def transcode_candidate(
        self,
        cand: MediaCandidate,
        criteria: FilterCriteria,
        geometry: PanelGeometry,
        out_dir: Path,
    ) -> dict[str, object]:
        self.calls += 1
        out_dir.mkdir(parents=True, exist_ok=True)
        w, h = geometry.width, geometry.height
        header = struct.pack("<4sBBHHHHH", b"DMDS", 1, 15, w, h, 2, 66, 0)
        f0 = np.full((h, w), 0xF800, dtype="<u2").tobytes()
        f1 = np.full((h, w), 0x07E0, dtype="<u2").tobytes()
        stream_path = out_dir / f"unified_{w}x{h}.rgb565.stream"
        stream_path.write_bytes(header + f0 + f1)
        meta = DmdMediaMetadata.from_criteria(geometry, criteria)
        ensure_dmdz_sibling(stream_path, metadata=meta)
        poster_path = out_dir / "poster.rgb565"
        poster_path.write_bytes(b"\x00\x00" * (32 * 32))
        return {
            "poster_rgb565": "poster.rgb565",
            "poster_width": 32,
            "poster_height": 32,
            "unified_stream_path": str(stream_path),
            "stream_frames": 2,
            "stream_fps": 15,
            "stream_duration_s": 0.13,
            "has_panoramas": True,
            "has_video": True,
            "media_metadata": meta.to_compact_dict(),
        }


class _CountingChainService:
    def __init__(self) -> None:
        self.search_calls: int = 0

    def get_staged_candidate(self, candidate_id: str) -> None:
        return None

    async def search_candidates(
        self, criteria: FilterCriteria, query: str, limit: int = 1
    ) -> list[MediaCandidate]:
        self.search_calls += 1
        return [
            MediaCandidate(
                id="games_ss_mslugx",
                domain="games",
                title="Metal Slug X",
                year="1999",
                badge="NEOGEO",
                badge_color="#E53935",
                subtitle="SNK • Run & Gun",
                rating="9.5",
                synopsis="Super Vehicle-001 arcade classic.",
                poster_url="",
                backdrop_url="",
                video_url="",
                lang=criteria.lang,
                source_id="screenscraper",
            )
        ]


def test_dmdz_trailer_and_gif_comment_roundtrip_and_decoder_transparency() -> None:
    geom = PanelGeometry(width=128, height=32)
    crit_a = FilterCriteria(
        domain="games",
        lang="fr",
        include_card_intro=True,
        card_layout="classic_split",
        card_theme="tinted",
        video_max_duration_s=10.0,
        video_fps=15,
    )
    crit_b = FilterCriteria(
        domain="games",
        lang="fr",
        include_card_intro=True,
        card_layout="hero_banner",
        card_theme="neon_border",
        video_max_duration_s=20.0,
        video_fps=20,
    )
    meta_a = DmdMediaMetadata.from_criteria(geom, crit_a)
    meta_b = DmdMediaMetadata.from_criteria(geom, crit_b)
    assert len(meta_a.sig) == 12
    assert meta_a.sig != meta_b.sig

    # 1. `.dmdz` (`DMDZ` v2) trailer round-trip + decoder transparency
    f0 = np.zeros((32, 128), dtype="<u2")
    f0[:, :64] = 0xF800
    f1 = np.roll(f0, shift=2, axis=1)
    dmds_hdr = struct.pack("<4sBBHHHHH", b"DMDS", 1, 15, 128, 32, 2, 66, 0)
    raw_dmdz = encode_dmdz_bytes(dmds_hdr + f0.tobytes() + f1.tobytes())
    with_meta_a = append_dmdz_metadata_trailer(raw_dmdz, meta_a)
    assert len(with_meta_a) > len(raw_dmdz)
    assert strip_dmdz_metadata_trailer(with_meta_a) == raw_dmdz

    decoded = decode_dmdz_bytes(with_meta_a)
    assert decoded.shape == (2, 32, 128)
    assert np.array_equal(decoded[0], f0)
    assert np.array_equal(decoded[1], f1)

    tail_slice = with_meta_a[-DMDM_TRAILER_READ_WINDOW:]
    extracted_a = extract_metadata_from_bytes(tail_slice)
    assert extracted_a == meta_a

    # Idempotent trailer update (replaces instead of stacking)
    with_meta_b = append_dmdz_metadata_trailer(with_meta_a, meta_b)
    assert strip_dmdz_metadata_trailer(with_meta_b) == raw_dmdz
    assert extract_render_sig_from_bytes(with_meta_b[-DMDM_TRAILER_READ_WINDOW:]) == meta_b.sig

    # 2. `.gif` (`GIF89a 0x21 0xFE` Comment Extension) round-trip + Pillow frame fidelity
    img0 = Image.new("RGB", (128, 32), (220, 40, 20))
    img1 = Image.new("RGB", (128, 32), (20, 180, 90))
    buf = io.BytesIO()
    img0.save(buf, format="GIF", save_all=True, append_images=[img1], duration=66, loop=0)
    raw_gif = buf.getvalue()

    gif_a = inject_gif_metadata_comment(raw_gif, meta_a)
    assert gif_a[:6] == b"GIF89a"
    head_slice = gif_a[:GIF_HEADER_READ_WINDOW]
    assert extract_metadata_from_bytes(head_slice) == meta_a

    gif_b = inject_gif_metadata_comment(gif_a, meta_b)
    assert extract_render_sig_from_bytes(gif_b[:GIF_HEADER_READ_WINDOW]) == meta_b.sig
    with Image.open(io.BytesIO(gif_b)) as im:
        assert getattr(im, "n_frames", 1) == 2
        im.seek(0)
        assert im.convert("RGB").getpixel((10, 10)) == (220, 40, 20)
        im.seek(1)
        assert im.convert("RGB").getpixel((10, 10)) == (20, 180, 90)


def test_canonical_signature_parity_between_batch_scraper_and_frontendsync() -> None:
    chapters = ChapterSelectionSpec(
        preset="full_showcase",
        include_card=True,
        card_layout="poster_right",
        card_theme="neon_border",
        include_poster_in_card=True,
        include_description=True,
        include_jacket=True,
        jacket_mode="panorama",
        include_marquee=False,
        snapshot_count=2,
        panorama_duration_s=4.0,
        include_video=True,
    )
    encoding = GifEncodingSpec(
        width=128,
        height=32,
        fps=15,
        video_max_duration_s=14.0,
        video_mode="auto_action",
        color_boost="auto",
        output_format="dmdz",
    )
    batch_cfg = BatchScrapeConfig(
        mode="recalbox_gamelist",
        domain="games",
        lang="fr",
        chapters=chapters,
        encoding=encoding,
    )
    batch_sig = batch_cfg.target_render_signature()
    batch_meta = build_batch_media_metadata(chapters, encoding, lang="fr")
    assert batch_meta.sig == batch_sig

    sync_criteria = FilterCriteria(
        domain="games",
        systems=["neogeo"],
        lang="fr",
        render_card_in_stream=True,
        include_card_intro=True,
        card_layout="poster_right",
        card_theme="neon_border",
        include_poster=True,
        include_synopsis=True,
        jacket_panorama=True,
        marquee_panorama=False,
        snapshot_panorama_count=2,
        panorama_duration_s=4.0,
        include_video=True,
        video_max_duration_s=14.0,
        video_fps=15,
        video_mode="auto_action",
        color_boost="auto",
    )
    sync_sig = compute_canonical_media_signature(PanelGeometry(width=128, height=32), sync_criteria)
    assert sync_sig == batch_sig

    # Changing video duration or card layout deterministically changes the signature
    longer_criteria = FilterCriteria(**{**sync_criteria.__dict__, "video_max_duration_s": 25.0})
    assert compute_canonical_media_signature(PanelGeometry(width=128, height=32), longer_criteria) != sync_sig


@pytest.mark.asyncio
async def test_queue_async_if_none_match_sig_not_modified_and_mismatch_regeneration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.config import settings

    monkeypatch.setattr(settings, "cache_dir", tmp_path / "work_cache")
    chain = _CountingChainService()
    transcoder = _TrailerAwareFakeTranscoder()
    mqtt = _RecordingMqttGateway()
    cfg_store = ServerConfigStore(file_path=tmp_path / "server_config.json")
    # Register donor display geometry + profile style (128x32) without spawning passive loop
    profile_store = DmdProfileStore(file_path=tmp_path / "dmd_profiles.json")
    orch = ConsumeOnceOrchestrator(
        chain_service=chain,  # type: ignore[arg-type]
        seen_repo=JsonSeenHistoryRepository(file_path=tmp_path / "seen.json"),
        transcoder=transcoder,
        streamer=_NoopStreamer(),
        mqtt_gateway=mqtt,
        profile_store=profile_store,
        on_demand_cache=FileOnDemandCacheStore(
            cache_root=tmp_path / "ondemand_cache",
            config_store=cfg_store,
        ),
    )
    profile_store.upsert_profile(
        "esp32_test",
        {
            "width": 128,
            "height": 32,
            "lang": "fr",
            "config_source": "server",
            "supports_local_card": True,
            "domain_styles": {
                "games": {
                    "include_card_intro": True,
                    "card_layout": "classic_split",
                    "card_theme": "tinted",
                    "video_max_duration_s": 8.0,
                    "video_fps": 15,
                }
            },
        },
    )

    monkeypatch.setattr("app.infrastructure.http.routers.clients_and_queue.get_orchestrator", lambda: orch)
    monkeypatch.setattr("app.infrastructure.http.routers.consume_once.get_orchestrator", lambda: orch)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. First launch with no SD file -> prepares stream & returns target_relpath + media_signature
            r1 = await client.post(
                "/api/v1/clients/esp32_test_games_128x32_sync/queue/async",
                json={
                    "domain": "games",
                    "query": "mslugx.zip",
                    "systems": ["neogeo"],
                    "lang": "fr",
                    "mode": "play_now",
                    "mark_seen": False,
                },
            )
            assert r1.status_code == 202
            body1 = r1.json()
            sig_v1 = body1["item"]["media_signature"]
            assert len(sig_v1) == 12
            assert body1["item"]["target_relpath"] == "showcase/neogeo/mslugx.dmdz"

            for _ in range(50):
                q_resp = await client.get("/api/v1/clients/esp32_test_games_128x32_sync/queue")
                q_items = q_resp.json()["items"]
                if q_items and q_items[0]["status"] == "ready":
                    item_id = q_items[0]["item_id"]
                    break
                await asyncio.sleep(0.02)
            else:
                pytest.fail("Queue item did not reach ready state")

            # Stream endpoint serves `.dmdz2.stream` carrying `X-DMD-Media-Sig` AND embedded `DMDM` trailer!
            r_stream = await client.get(
                f"/api/v1/games/stream/{item_id}.rgb565.stream?purge=false&codec=dmdz2"
            )
            assert r_stream.status_code == 200
            assert r_stream.headers.get("X-DMD-Media-Sig") == sig_v1
            assert extract_render_sig_from_bytes(r_stream.content[-DMDM_TRAILER_READ_WINDOW:]) == sig_v1
            frames_dec = decode_dmdz_bytes(r_stream.content)
            assert frames_dec.shape == (2, 32, 128)

            prev_searches = chain.search_calls
            prev_transcodes = transcoder.calls

            # 2. Second launch with matching `if_none_match_sig` -> instant `not_modified` (0 scraper, 0 transcode)
            r_match = await client.post(
                "/api/v1/clients/esp32_test_games_128x32_sync/queue/async",
                json={
                    "domain": "games",
                    "query": "mslugx.zip",
                    "systems": ["neogeo"],
                    "lang": "fr",
                    "mode": "play_now",
                    "mark_seen": False,
                    "if_none_match_sig": sig_v1,
                },
            )
            assert r_match.status_code == 202
            b_match = r_match.json()
            assert b_match["status"] == "not_modified"
            assert b_match["item"]["status"] == "not_modified"
            assert b_match["item"]["up_to_date"] is True
            assert chain.search_calls == prev_searches
            assert transcoder.calls == prev_transcodes

            # 3. User updates Studio profile on server (e.g. card_theme='amber_dmd', video_max_duration_s=16.0)
            profile_store.upsert_profile(
                "esp32_test",
                {
                    "width": 128,
                    "height": 32,
                    "lang": "fr",
                    "config_source": "server",
                    "supports_local_card": True,
                    "domain_styles": {
                        "games": {
                            "include_card_intro": True,
                            "card_layout": "hero_banner",
                            "card_theme": "amber_dmd",
                            "video_max_duration_s": 16.0,
                            "video_fps": 15,
                        }
                    },
                },
            )
            r_mismatch = await client.post(
                "/api/v1/clients/esp32_test_games_128x32_sync/queue/async",
                json={
                    "domain": "games",
                    "query": "mslugx.zip",
                    "systems": ["neogeo"],
                    "lang": "fr",
                    "mode": "play_now",
                    "mark_seen": False,
                    "if_none_match_sig": sig_v1,
                },
            )
            assert r_mismatch.status_code == 202
            b_mismatch = r_mismatch.json()
            assert b_mismatch["status"] in ("accepted", "ready")
            assert b_mismatch["item"]["media_signature"] != sig_v1
    finally:
        await orch.clear_queue("esp32_test_games_128x32_sync")


def test_batch_existing_media_index_and_dmdz_batch_finalizer_smart_override(tmp_path: Path) -> None:
    idx = BatchExistingMediaIndex(
        existing_relpaths=[
            "showcase/neogeo/mslugx.dmdz",
            "showcase/neogeo/garou.dmdz",
            "showcase/snes/smw.gif",
        ],
        existing_signatures=[
            ("showcase/neogeo/mslugx.dmdz", "aaaaaaaaaaaa"),
            ("showcase/neogeo/garou.dmdz", "bbbbbbbbbbbb"),
        ],
        cross_format_showcase=True,
    )

    # Classic resume (`override_existing=False`) skips all existing files regardless of format/sig
    assert idx.evaluate("showcase/neogeo/mslugx.dmdz", False, "cccccccccccc") == (True, "")
    assert idx.evaluate("showcase/snes/smw.dmdz", False, "aaaaaaaaaaaa") == (True, "")

    # Smart override (`override_existing=True`):
    # 1) Matching `.dmdz` signature -> skipped
    assert idx.evaluate("showcase/neogeo/mslugx.dmdz", True, "aaaaaaaaaaaa") == (True, "")
    # 2) Mismatched `.dmdz` signature -> regenerated in place (no sibling extension to delete)
    assert idx.evaluate("showcase/neogeo/garou.dmdz", True, "aaaaaaaaaaaa") == (False, "")
    # 3) Legacy `.gif` without metadata when target is `.dmdz` -> regenerated + marks `.gif` as superseded
    assert idx.evaluate("showcase/snes/smw.dmdz", True, "aaaaaaaaaaaa") == (
        False,
        "showcase/snes/smw.gif",
    )

    # Direct `.dmdz` batch finalizer produces lossless decodable `DMDZ` v2 with `DMDM` metadata
    raw_rgb24 = tmp_path / "chapters.rgb24"
    frame_a = np.zeros((32, 128, 3), dtype=np.uint8)
    frame_a[:, :, 0] = 248
    frame_b = np.zeros((32, 128, 3), dtype=np.uint8)
    frame_b[:, :, 1] = 252
    raw_rgb24.write_bytes(frame_a.tobytes() + frame_b.tobytes())

    meta = DmdMediaMetadata(sig="123456abcdef", w=128, h=32, lang="fr")
    out_dmdz = tmp_path / "mslugx.dmdz"
    ok = encode_rgb24_file_to_dmdz_with_metadata(
        raw_rgb24_path=raw_rgb24,
        out_dmdz_path=out_dmdz,
        width=128,
        height=32,
        fps=15,
        total_frames=2,
        metadata=meta,
    )
    assert ok is True
    raw_out = out_dmdz.read_bytes()
    assert extract_render_sig_from_bytes(raw_out[-DMDM_TRAILER_READ_WINDOW:]) == "123456abcdef"
    frames = decode_dmdz_bytes(raw_out)
    assert frames.shape == (2, 32, 128)
    assert int(frames[0, 0, 0]) == 0xF800
    assert int(frames[1, 0, 0]) == 0x07E0


def test_signature_normalizes_scroll_speed_legacy_aliases_and_60fps_batch_spec() -> None:
    geom = PanelGeometry(width=128, height=32)

    # 1. Scroll speed aliases (`normal` == `4`, `slow` == `2`, `fast` == `6`, `turbo` == `10`)
    for named, num in (("slow", "2"), ("normal", "4"), ("fast", "6"), ("turbo", "10")):
        c_named = FilterCriteria(domain="games", text_scroll_speed=named, video_fps=30)
        c_num = FilterCriteria(domain="games", text_scroll_speed=num, video_fps=30)
        assert compute_canonical_media_signature(geom, c_named) == compute_canonical_media_signature(geom, c_num)

    # 2. Legacy RPi (`crt_amber`) and ESP32 (`dark_oled`, `full_bleed`, `minimal_banner`, `arcade_cabinet`) aliases
    c_legacy = FilterCriteria(
        domain="games",
        card_layout="full_bleed",
        card_theme="crt_amber",
        text_scroll_speed="normal",
        video_fps=30,
    )
    c_canonical = FilterCriteria(
        domain="games",
        card_layout="hero_banner",
        card_theme="amber_dmd",
        text_scroll_speed="4",
        video_fps=30,
    )
    assert compute_canonical_media_signature(geom, c_legacy) == compute_canonical_media_signature(geom, c_canonical)

    # 3. Batch Scraper encoding spec allows up to 60 FPS matching ESP32 / RPi / Live
    enc_60 = GifEncodingSpec(width=128, height=32, fps=60).normalized()
    assert enc_60.fps == 60

