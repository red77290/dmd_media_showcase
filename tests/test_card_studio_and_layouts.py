"""
Unit and end-to-end integration tests for the Mode 2B Card Studio, Pixel-Art Layouts,
YOKO/TATE Orientation Reflow, Visual Themes (`amber_dmd`, `pure_black`, `neon_border`,
`poster_wash`, `tinted`), Two-Speed Binary `DMDS` Preview Endpoints, and 0 ms
Zero-Retranscode Promotion into Active DMD Queues.
"""

from __future__ import annotations

import asyncio
import io
import json
import struct
from pathlib import Path
from typing import Dict, List

import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image

from app.application.consume_once_orchestrator import ConsumeOnceOrchestrator
from app.config import settings
from app.domain.entities import FilterCriteria, MediaCandidate, PanelGeometry
from app.infrastructure.persistence.dmd_profile_store import DmdProfileStore
from app.infrastructure.persistence.json_seen_repository import JsonSeenHistoryRepository
from app.infrastructure.transcoder.dmd_converter_adapter import (
    DmdConverterTranscoderAdapter,
    merge_rgb565_streams_with_chapters,
)
from app.main import app
from app.scheduler.asset_builder import (
    build_card_stream_sync,
    build_fast_studio_card_preview_sync,
)

DMDS_HEADER_FMT = "<4sBBHHHHH"
DMDS_HEADER_SIZE = 16
DMDS_MAGIC = b"DMDS"


def _make_vivid_poster_bytes(w: int = 96, h: int = 128) -> bytes:
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    arr[:, :, 0] = np.linspace(40, 245, w, dtype=np.uint8)[None, :]
    arr[:, :, 1] = np.linspace(20, 180, h, dtype=np.uint8)[:, None]
    arr[:, :, 2] = 160
    buf = io.BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="PNG")
    return buf.getvalue()


def _decode_dmds_first_frame_rgb(dmds_bytes: bytes) -> tuple[int, int, int, int, np.ndarray]:
    assert len(dmds_bytes) >= DMDS_HEADER_SIZE
    magic, version, fps, w, h, total_frames, frame_dur_ms, _res = struct.unpack(
        DMDS_HEADER_FMT, dmds_bytes[:DMDS_HEADER_SIZE]
    )
    assert magic == DMDS_MAGIC
    assert version == 1
    expected_len = DMDS_HEADER_SIZE + total_frames * w * h * 2
    assert len(dmds_bytes) == expected_len
    px565 = np.frombuffer(
        dmds_bytes[DMDS_HEADER_SIZE : DMDS_HEADER_SIZE + w * h * 2], dtype="<u2"
    ).reshape((h, w))
    r = (((px565 >> 11) & 0x1F) << 3).astype(np.uint8)
    g = (((px565 >> 5) & 0x3F) << 2).astype(np.uint8)
    b = ((px565 & 0x1F) << 3).astype(np.uint8)
    return w, h, fps, total_frames, np.stack([r, g, b], axis=-1)


@pytest.mark.parametrize(
    "card_layout",
    ["classic_split", "poster_right", "badge_header", "hero_banner", "minimal_arcade"],
)
@pytest.mark.parametrize(
    "panel_dims",
    [(64, 32), (128, 32), (64, 64), (128, 64), (256, 64), (32, 64), (32, 128), (64, 128)],
)
def test_all_card_layouts_across_yoko_square_and_tate_geometries(
    tmp_path: Path, card_layout: str, panel_dims: tuple[int, int]
):
    """
    Verify all 5 pixel-art card layouts produce valid, non-black `DMDS` RGB565LE streams
    across horizontal YOKO, square, and vertical TATE HUB75 geometries.
    """
    w, h = panel_dims
    item_dir = tmp_path / f"item_{card_layout}_{w}x{h}"
    item_dir.mkdir(parents=True, exist_ok=True)
    (item_dir / "poster.png").write_bytes(_make_vivid_poster_bytes())

    stream_name = build_card_stream_sync(
        item_dir=str(item_dir),
        width=w,
        height=h,
        fps=15,
        title="Metal Slug X",
        year="1999",
        badge="NEOGEO",
        badge_color="#FF6D00",
        subtitle="SNK",
        rating="9.3",
        synopsis="Run and gun arcade masterpiece.",
        poster_png_name="poster.png",
        include_poster=True,
        include_synopsis=True,
        text_scroll_speed="6",
        include_card_intro=True,
        card_layout=card_layout,
        card_theme="tinted",
        card_font="arcade_pixel",
        card_hold_s=0.4,
    )
    assert stream_name == f"card_intro_{w}x{h}.rgb565.stream"
    raw = (item_dir / stream_name).read_bytes()
    dw, dh, dfps, dframes, rgb = _decode_dmds_first_frame_rgb(raw)
    assert (dw, dh, dfps) == (w, h, 15)
    assert dframes > 0
    assert int(rgb.max()) > 40, f"Rendered card frame is unexpectedly blank for {card_layout} @ {w}x{h}"


def test_card_themes_amber_dmd_pure_black_japanese_cjk_and_disable_intro(tmp_path: Path):
    """
    Verify:
    - `amber_dmd` enforces pinball plasma monochrome (`R >= G > B` on all lit pixels),
    - `pure_black` keeps unlit background pixels strictly `(0, 0, 0)`,
    - `arcade_pixel` automatically falls back to CJK glyphs for Japanese titles (`機動戦士ガンダム`),
    - `include_card_intro=False` cleanly skips card generation (`""`).
    """
    poster = _make_vivid_poster_bytes()

    # 1. Amber DMD Pinball Plasma Theme
    amber_bytes, n_amber, _, _ = build_fast_studio_card_preview_sync(
        cache_root=str(tmp_path),
        width=128,
        height=32,
        fps=15,
        title="Medieval Madness",
        year="1997",
        badge="PINBALL",
        badge_color="#00E5FF",
        subtitle="Williams",
        rating="9.5",
        synopsis="Defend the castle in classic orange plasma.",
        poster_url="",
        poster_w=30,
        poster_h=30,
        include_card_intro=True,
        card_layout="classic_split",
        card_theme="amber_dmd",
        card_font="arcade_pixel",
        card_accent_color="auto",
        include_poster=False,
        show_badge=True,
        show_year=True,
        show_rating=True,
        include_synopsis=True,
        text_scroll_speed="5",
        card_hold_s=0.4,
        color_boost="pixel_art",
    )
    assert n_amber > 0
    _, _, _, _, rgb_amber = _decode_dmds_first_frame_rgb(amber_bytes)
    lit_mask = rgb_amber.sum(axis=-1) > 24
    assert bool(lit_mask.any())
    lit_px = rgb_amber[lit_mask]
    assert np.all(lit_px[:, 0] >= lit_px[:, 1]), "Amber DMD must have Red >= Green on lit pixels"
    assert np.all(lit_px[:, 2] <= 16), "Amber DMD must suppress Blue channel on lit pixels"

    # 2. Pure Black HUB75 + Japanese CJK Title
    jp_dir = tmp_path / "jp_pure_black"
    jp_dir.mkdir(parents=True, exist_ok=True)
    (jp_dir / "poster.png").write_bytes(poster)
    jp_name = build_card_stream_sync(
        item_dir=str(jp_dir),
        width=128,
        height=32,
        fps=15,
        title="機動戦士ガンダム 逆襲のシャア",
        year="1988",
        badge="ANIME",
        badge_color="#FF1744",
        subtitle="Sunrise",
        rating="8.6",
        synopsis="アムロとシャアの最後の戦い。",
        poster_png_name="poster.png",
        include_poster=False,
        include_synopsis=True,
        text_scroll_speed="4",
        include_card_intro=True,
        card_layout="minimal_arcade",
        card_theme="pure_black",
        card_font="arcade_pixel",
        card_hold_s=0.3,
    )
    assert jp_name != ""
    _, _, _, dframes_jp, rgb_jp = _decode_dmds_first_frame_rgb((jp_dir / jp_name).read_bytes())
    assert dframes_jp > 0
    assert tuple(int(c) for c in rgb_jp[0, 0]) == (0, 0, 0)

    # 3. include_card_intro=False skips card generation cleanly when used inside full sequence
    skip_dir = tmp_path / "skipped_card"
    skip_dir.mkdir(parents=True, exist_ok=True)
    skip_name = build_card_stream_sync(
        item_dir=str(skip_dir),
        width=128,
        height=32,
        fps=15,
        title="No Intro",
        year="2024",
        badge="GAME",
        badge_color="#FF6D00",
        subtitle="",
        rating="",
        synopsis="",
        include_poster=True,
        include_synopsis=False,
        text_scroll_speed="normal",
        include_card_intro=False,
    )
    assert skip_name == ""


def test_merge_rgb565_streams_with_chapters_metadata(tmp_path: Path):
    """Verify chapter frame offsets and durations are accurately tracked across merged `DMDS` segments."""
    seg1 = tmp_path / "seg1.rgb565.stream"
    seg2 = tmp_path / "seg2.rgb565.stream"
    out = tmp_path / "merged.rgb565.stream"
    w, h, fps = 64, 32, 15
    hdr1 = struct.pack(DMDS_HEADER_FMT, DMDS_MAGIC, 1, fps, w, h, 10, 67, 0)
    hdr2 = struct.pack(DMDS_HEADER_FMT, DMDS_MAGIC, 1, fps, w, h, 20, 67, 0)
    seg1.write_bytes(hdr1 + b"\x1f\x00" * (10 * w * h))
    seg2.write_bytes(hdr2 + b"\xe0\x07" * (20 * w * h))

    total_frames, dur_s, chapters = merge_rgb565_streams_with_chapters(
        [("card", "1. Card Info", seg1), ("video", "2. Video", seg2)],
        out,
        w,
        h,
        fps,
    )
    assert total_frames == 30
    assert dur_s == 2.0
    assert len(chapters) == 2
    assert chapters[0]["id"] == "card" and chapters[0]["start_frame"] == 0 and chapters[0]["frames"] == 10
    assert chapters[1]["id"] == "video" and chapters[1]["start_frame"] == 10 and chapters[1]["frames"] == 20

    # Mixed-FPS regression guard: a 20 FPS 1 px/frame panorama followed by a 10 FPS segment
    # keeps the unified header anchored at 20 FPS and resamples the 10 FPS segment to 2x frames
    # instead of slowing the earlier 20 FPS panorama down to 10 FPS.
    pan_seg = tmp_path / "pan20.rgb565.stream"
    vid_seg = tmp_path / "vid10.rgb565.stream"
    out_mixed = tmp_path / "merged_mixed.rgb565.stream"
    pan_seg.write_bytes(struct.pack(DMDS_HEADER_FMT, DMDS_MAGIC, 1, 20, w, h, 20, 50, 0) + b"\x1f\x00" * (20 * w * h))
    vid_seg.write_bytes(struct.pack(DMDS_HEADER_FMT, DMDS_MAGIC, 1, 10, w, h, 10, 100, 0) + b"\xe0\x07" * (10 * w * h))

    m_total, m_dur, m_chapters = merge_rgb565_streams_with_chapters(
        [("jacket", "2. Jacket", pan_seg), ("video", "5. Video", vid_seg)],
        out_mixed,
        w,
        h,
        20,
    )
    _, _, hdr_out_fps, _, _, _, _, _ = struct.unpack(DMDS_HEADER_FMT, out_mixed.read_bytes()[:16])
    assert hdr_out_fps == 20
    assert m_total == 40
    assert m_dur == 2.0
    assert m_chapters[0]["frames"] == 20
    assert m_chapters[1]["frames"] == 20


@pytest.mark.asyncio
async def test_studio_endpoints_zero_retranscode_queue_promotion_and_profile_persistence(
    tmp_path: Path, monkeypatch
):
    """
    End-to-end verification of:
    1. `POST /api/v1/studio/card-preview` (< 100 ms `DMDS` binary stream + `X-DMD-Chapters`, TATE 64x128 & YOKO 128x32).
    2. `POST /api/v1/studio/full-preview` returning `X-DMD-Preview-Id` + `X-DMD-Chapters`.
    3. `POST /api/v1/clients/{dmd_id}/queue` with `preview_id` promoting the simulation in 0 ms
       (`status == 'ready'`, `from_studio_sim == True`) with ZERO extra `transcode_candidate` calls
       when target DMD resolution matches (`128x32`), and adapting seamlessly when resolution differs (`64x128`).
    4. `PUT /api/v1/clients/{dmd_id}/profile` persisting `card_style` and `POST /api/v1/clients/hello`
       preserving `card_style` intact.
    """
    monkeypatch.setattr(settings, "cache_dir", tmp_path / "cache")
    seen_repo = JsonSeenHistoryRepository(file_path=tmp_path / "data" / "seen_history.json")
    prof_store = DmdProfileStore(file_path=tmp_path / "data" / "dmd_profiles.json")

    staged_cand = MediaCandidate(
        id="ss:neogeo:mslugx",
        domain="games",
        title="Metal Slug X",
        year="1999",
        badge="NEOGEO",
        badge_color="#FF6D00",
        subtitle="SNK",
        rating="9.4",
        synopsis="Explosive 2D run-and-gun action.",
        lang="fr",
        source_id="screenscraper",
        poster_url="",
    )

    class _FakeChain:
        def get_staged_candidate(self, cid: str):
            return staged_cand if cid == staged_cand.id else None

        async def search_candidates(self, criteria: FilterCriteria, query: str = "", limit: int = 8):
            return [staged_cand]

        async def acquire_unseen_candidates(self, criteria: FilterCriteria, count: int = 1, extra_exclude_ids=None):
            return [staged_cand]

    class _FakeMqtt:
        is_running = False

        def __init__(self):
            self.published: List[tuple[str, dict, bool]] = []

        def set_handlers(self, **kwargs):
            return None

        async def publish_json(self, topic: str, payload: dict, retain: bool = False):
            self.published.append((topic, payload, retain))

    class _FakeStreamer:
        active_streams_count = 0

        async def start_udp_clock_stream(self, **kwargs):
            return True

        async def stop_stream(self, dmd_id: str):
            return None

    real_adapter = DmdConverterTranscoderAdapter()
    transcode_calls: List[tuple[int, int, str, str]] = []

    class _CountingTranscoder:
        async def transcode_candidate(
            self,
            cand: MediaCandidate,
            criteria: FilterCriteria,
            geometry: PanelGeometry,
            output_dir: Path,
        ) -> Dict[str, object]:
            transcode_calls.append(
                (geometry.width, geometry.height, criteria.card_layout, criteria.card_theme)
            )
            return await real_adapter.transcode_candidate(cand, criteria, geometry, output_dir)

    isolated_co = ConsumeOnceOrchestrator(
        chain_service=_FakeChain(),  # type: ignore[arg-type]
        transcoder=_CountingTranscoder(),  # type: ignore[arg-type]
        seen_repo=seen_repo,
        mqtt_gateway=_FakeMqtt(),  # type: ignore[arg-type]
        streamer=_FakeStreamer(),  # type: ignore[arg-type]
        profile_store=prof_store,
    )
    monkeypatch.setattr("app.main.consume_once_orchestrator", isolated_co)
    monkeypatch.setattr("app.main.dmd_profile_store", prof_store)

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Fast TATE Card-Only Preview (`64x128`) — zero heavy transcode_candidate calls!
            r_fast = await client.post(
                "/api/v1/studio/card-preview",
                json={
                    "domain": "games",
                    "width": 64,
                    "height": 128,
                    "fps": 15,
                    "title": "DoDonPachi",
                    "year": "1997",
                    "badge": "ARCADE",
                    "badge_color": "#FF1744",
                    "rating": "9.2",
                    "synopsis": "Vertical bullet-hell shmup in TATE mode.",
                    "card_layout": "badge_header",
                    "card_theme": "neon_border",
                    "card_font": "arcade_pixel",
                    "text_scroll_speed": "7",
                    "card_hold_s": 0.5,
                },
            )
            assert r_fast.status_code == 200
            assert "X-DMD-Chapters" in r_fast.headers
            fast_chapters = json.loads(r_fast.headers["X-DMD-Chapters"])
            assert len(fast_chapters) == 1 and fast_chapters[0]["id"] == "card"
            fw, fh, ffps, fframes, _ = _decode_dmds_first_frame_rgb(r_fast.content)
            assert (fw, fh, ffps) == (64, 128, 15)
            assert fframes > 0
            assert len(transcode_calls) == 0

            # 2. Full Sequence Preview (`128x32`) -> returns `X-DMD-Preview-Id`
            r_full = await client.post(
                "/api/v1/studio/full-preview",
                json={
                    "domain": "games",
                    "candidate_id": staged_cand.id,
                    "query": staged_cand.title,
                    "lang": "fr",
                    "width": 128,
                    "height": 32,
                    "fps": 15,
                    "video_fps": 15,
                    "card_layout": "poster_right",
                    "card_theme": "amber_dmd",
                    "card_font": "arcade_pixel",
                    "text_scroll_speed": "5",
                    "card_hold_s": 0.4,
                    "jacket_panorama": False,
                    "marquee_panorama": False,
                    "snapshot_panorama_count": 0,
                    "include_video": False,
                },
            )
            assert r_full.status_code == 200
            preview_id = r_full.headers.get("X-DMD-Preview-Id", "")
            assert preview_id.startswith("sim_")
            assert len(transcode_calls) == 1
            assert transcode_calls[0] == (128, 32, "poster_right", "amber_dmd")

            # 3. Register a Mode 2B Passive DMD (`128x32`) with custom `card_style`
            r_prof = await client.put(
                "/api/v1/clients/esp32_cab_2b/profile",
                json={
                    "dmd_id": "esp32_cab_2b",
                    "display_name": "Cabinet Marquee 2B",
                    "config_source": "server",
                    "supports_local_card": False,
                    "always_stream_udp": False,
                    "paused": True,
                    "width": 128,
                    "height": 32,
                    "udp_ip": "192.168.1.90",
                    "udp_port": 4210,
                    "lang": "fr",
                    "card_style": {
                        "card_layout": "badge_header",
                        "card_theme": "neon_border",
                        "card_font": "arcade_pixel",
                        "text_scroll_speed": "6",
                        "card_hold_s": 0.8,
                    },
                },
            )
            assert r_prof.status_code == 200
            saved_prof = r_prof.json()["profile"]
            assert saved_prof["card_style"]["card_layout"] == "badge_header"
            assert saved_prof["card_style"]["card_theme"] == "neon_border"

            # Verify HTTP `hello` heartbeat preserves `card_style` intact!
            r_hello = await client.post(
                "/api/v1/clients/hello",
                json={
                    "dmd_id": "esp32_cab_2b",
                    "width": 128,
                    "height": 32,
                    "udp_ip": "192.168.1.91",
                    "udp_port": 4210,
                    "supports_local_card": False,
                },
            )
            assert r_hello.status_code == 200
            assert r_hello.json()["profile"]["card_style"]["card_layout"] == "badge_header"

            # 4. Promote Studio Simulation (`preview_id`) into `esp32_cab_2b` (`128x32`) -> 0 ms ZERO re-transcode!
            calls_before_promo = len(transcode_calls)
            r_queue_fast = await client.post(
                "/api/v1/clients/esp32_cab_2b/queue",
                json={
                    "preview_id": preview_id,
                    "candidate_id": staged_cand.id,
                    "domain": "games",
                    "query": staged_cand.title,
                    "lang": "fr",
                    "mode": "enqueue_next",
                    "mark_seen": False,
                },
            )
            assert r_queue_fast.status_code == 200
            q_item = r_queue_fast.json()["item"]
            assert q_item["from_studio_sim"] is True
            assert q_item["status"] == "ready"
            assert len(transcode_calls) == calls_before_promo, "Expected 0 re-transcode calls on matching geometry!"

            # 5. Enqueue same simulation onto a TATE `64x128` DMD -> adapts geometry via background transcode
            await client.put(
                "/api/v1/clients/esp32_tate_2b/profile",
                json={
                    "dmd_id": "esp32_tate_2b",
                    "config_source": "server",
                    "supports_local_card": False,
                    "paused": True,
                    "width": 64,
                    "height": 128,
                    "lang": "fr",
                },
            )
            r_queue_tate = await client.post(
                "/api/v1/clients/esp32_tate_2b/queue",
                json={
                    "preview_id": preview_id,
                    "candidate_id": staged_cand.id,
                    "domain": "games",
                    "query": staged_cand.title,
                    "lang": "fr",
                    "mode": "enqueue_next",
                    "mark_seen": False,
                },
            )
            assert r_queue_tate.status_code == 200
            assert r_queue_tate.json()["item"]["from_studio_sim"] is True
            for _ in range(40):
                if any(c[:2] == (64, 128) and c[2:] == ("poster_right", "amber_dmd") for c in transcode_calls):
                    break
                await asyncio.sleep(0.05)
            assert any(c[:2] == (64, 128) and c[2:] == ("poster_right", "amber_dmd") for c in transcode_calls)
    finally:
        await isolated_co.stop_server_managed_profiles()


@pytest.mark.asyncio
async def test_per_domain_studio_profiles_persistence_partial_merge_and_passive_rotation(
    tmp_path: Path, monkeypatch
):
    """
    Verify:
    1. `PUT /api/v1/clients/{dmd_id}/profile` persists 4 independent per-domain Studio profiles
       (`domain_styles.games`, `movies`, `series`, `anime`), each owning its Card layout, theme,
       panoramas, screenshot count, framing (`video_mode`), `color_boost`, `video_max_duration_s`,
       and `video_type`.
    2. Updating a single domain in `domain_styles` preserves the other 3 domains intact.
    3. Passive rotation (`_next_playlist_slot_criteria`) combines each slot's visual tag arrays
       (`systems`, `genres`, `decades`) with that domain's authoritative `domain_styles[dom]`.
    """
    monkeypatch.setattr(settings, "cache_dir", tmp_path / "cache_dom")
    seen_repo = JsonSeenHistoryRepository(file_path=tmp_path / "data_dom" / "seen_history.json")
    prof_store = DmdProfileStore(file_path=tmp_path / "data_dom" / "dmd_profiles.json")

    class _NoopChain:
        async def acquire_unseen_candidates(self, criteria: FilterCriteria, count: int = 1, extra_exclude_ids=None):
            return []

    class _NoopMqtt:
        is_running = False

        def set_handlers(self, **kwargs):
            return None

        async def publish_json(self, topic: str, payload: dict, retain: bool = False):
            return None

    class _NoopStreamer:
        active_streams_count = 0

        async def start_udp_clock_stream(self, **kwargs):
            return True

        async def stop_stream(self, dmd_id: str):
            return None

    isolated_co = ConsumeOnceOrchestrator(
        chain_service=_NoopChain(),  # type: ignore[arg-type]
        transcoder=DmdConverterTranscoderAdapter(),
        seen_repo=seen_repo,
        mqtt_gateway=_NoopMqtt(),  # type: ignore[arg-type]
        streamer=_NoopStreamer(),  # type: ignore[arg-type]
        profile_store=prof_store,
    )
    monkeypatch.setattr("app.main.consume_once_orchestrator", isolated_co)
    monkeypatch.setattr("app.main.dmd_profile_store", prof_store)

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r_put = await client.put(
                "/api/v1/clients/esp32_arcade_room/profile",
                json={
                    "dmd_id": "esp32_arcade_room",
                    "display_name": "Arcade Room DMD",
                    "config_source": "server",
                    "supports_local_card": False,
                    "paused": True,
                    "width": 128,
                    "height": 32,
                    "lang": "fr",
                    "domain_styles": {
                        "games": {
                            "card_layout": "classic_split",
                            "card_theme": "amber_dmd",
                            "card_font": "arcade_pixel",
                            "snapshot_panorama_count": 3,
                            "video_max_duration_s": 9.0,
                            "video_mode": "auto_action",
                            "color_boost": "pixel_art",
                            "video_type": "any",
                        },
                        "movies": {
                            "card_layout": "poster_right",
                            "card_theme": "poster_wash",
                            "card_font": "clean_sans",
                            "snapshot_panorama_count": 1,
                            "video_max_duration_s": 14.0,
                            "video_mode": "panorama",
                            "color_boost": "cinema",
                            "video_type": "trailer",
                        },
                        "series": {
                            "card_layout": "hero_banner",
                            "card_theme": "tinted",
                            "card_font": "clean_sans",
                            "snapshot_panorama_count": 2,
                            "video_max_duration_s": 11.0,
                            "video_mode": "center_crop",
                            "color_boost": "cinema",
                            "video_type": "trailer",
                        },
                        "anime": {
                            "card_layout": "badge_header",
                            "card_theme": "neon_border",
                            "card_font": "clean_sans",
                            "snapshot_panorama_count": 4,
                            "video_max_duration_s": 15.0,
                            "video_mode": "auto_action",
                            "color_boost": "anime",
                            "video_type": "opening",
                        },
                    },
                    "playlist": [
                        {
                            "enabled": True,
                            "domain": "games",
                            "count": 1,
                            "systems": ["neogeo", "cps2"],
                            "genres": ["fighting"],
                            "decades": ["1990s"],
                        },
                        {
                            "enabled": True,
                            "domain": "movies",
                            "count": 1,
                            "systems": [],
                            "genres": ["sci-fi"],
                            "decades": ["1980s"],
                        },
                        {"enabled": False, "domain": "series", "count": 1},
                        {
                            "enabled": True,
                            "domain": "anime",
                            "count": 1,
                            "systems": [],
                            "genres": ["mecha"],
                            "decades": ["1990s"],
                        },
                    ],
                },
            )
            assert r_put.status_code == 200
            prof = r_put.json()["profile"]
            assert set(prof["domain_styles"].keys()) == {"games", "movies", "series", "anime"}
            assert prof["domain_styles"]["games"]["card_theme"] == "amber_dmd"
            assert prof["domain_styles"]["movies"]["card_layout"] == "poster_right"
            assert prof["domain_styles"]["anime"]["video_type"] == "opening"

            # Partial update on `anime` only must NOT overwrite `games` or `movies`
            prof_after = prof_store.upsert_profile(
                "esp32_arcade_room",
                {
                    "domain_styles": {
                        "anime": {
                            "card_layout": "minimal_arcade",
                            "card_theme": "pure_black",
                            "video_max_duration_s": 16.5,
                            "video_type": "ending",
                        }
                    }
                },
            )
            assert prof_after["domain_styles"]["games"]["card_theme"] == "amber_dmd"
            assert prof_after["domain_styles"]["movies"]["card_layout"] == "poster_right"
            assert prof_after["domain_styles"]["anime"]["card_layout"] == "minimal_arcade"
            assert prof_after["domain_styles"]["anime"]["card_theme"] == "pure_black"
            assert prof_after["domain_styles"]["anime"]["video_type"] == "ending"

            # Verify passive rotation pulls tag filters from `playlist` AND rendering profile from `domain_styles[dom]`
            await isolated_co.stop_server_managed_profiles()
            isolated_co._director_playlist_cursors.clear()
            dom1, _geom1, crit1 = isolated_co._next_playlist_slot_criteria("esp32_arcade_room", prof_after)  # type: ignore[misc]
            assert dom1 == "games"
            assert crit1.systems == ["neogeo", "cps2"]
            assert crit1.genres == ["fighting"]
            assert crit1.decades == ["1990s"]
            assert crit1.card_layout == "classic_split"
            assert crit1.card_theme == "amber_dmd"
            assert crit1.color_boost == "pixel_art"
            assert crit1.video_max_duration_s == 9.0
            assert crit1.snapshot_panorama_count == 3
            assert crit1.render_card_in_stream is True

            dom2, _geom2, crit2 = isolated_co._next_playlist_slot_criteria("esp32_arcade_room", prof_after)  # type: ignore[misc]
            assert dom2 == "movies"
            assert crit2.genres == ["scifi"]
            assert crit2.decades == ["1980s"]
            assert crit2.card_layout == "poster_right"
            assert crit2.card_theme == "poster_wash"
            assert crit2.video_mode == "panorama"
            assert crit2.color_boost == "cinema"
            assert crit2.video_max_duration_s == 14.0
            assert crit2.video_type == "trailer"

            dom3, _geom3, crit3 = isolated_co._next_playlist_slot_criteria("esp32_arcade_room", prof_after)  # type: ignore[misc]
            assert dom3 == "anime"
            assert crit3.genres == ["mecha"]
            assert crit3.decades == ["1990s"]
            assert crit3.card_layout == "minimal_arcade"
            assert crit3.card_theme == "pure_black"
            assert crit3.video_max_duration_s == 16.5
            assert crit3.video_type == "ending"
            assert crit3.snapshot_panorama_count == 4
    finally:
        await isolated_co.stop_server_managed_profiles()


def test_card_banner_scrolls_when_year_and_rating_overflow(tmp_path: Path):
    """
    Verify that when `badge` + `year` + `*rating` exceeds the horizontal banner width:
    1. On `128x32` (`classic_split`, `scroll_meta`), the `[NEO-GEO]` badge stays anchored on the left
       while the overflowing `1999 *8.8` metadata region scrolls smoothly across frames (even when
       `title` is short and `include_synopsis=False`).
    2. On narrow viewports (`64x32` `badge_header` or `128x32` with a wide `MEGA DRIVE` badge, `scroll_full`),
       the full banner strip scrolls cleanly without static truncation.
    """
    poster = _make_vivid_poster_bytes(32, 32)
    (tmp_path / "poster.png").write_bytes(poster)

    # 1. `scroll_meta`: 128x32 with short static title & no synopsis, overflowing year+rating
    meta_stream = build_card_stream_sync(
        item_dir=str(tmp_path),
        width=128,
        height=32,
        fps=15,
        title="Garou",
        year="1999-11-26",
        badge="NEO-GEO",
        badge_color="#FF3D00",
        rating="★ 8.8/10",
        synopsis="",
        poster_png_name="poster.png",
        include_poster=True,
        include_synopsis=False,
        text_scroll_speed="7",
        include_card_intro=True,
        card_layout="classic_split",
        card_theme="tinted",
        card_hold_s=0.3,
    )
    raw1 = (tmp_path / meta_stream).read_bytes()
    _, _, _, w1, h1, n1, _, _ = struct.unpack(DMDS_HEADER_FMT, raw1[:DMDS_HEADER_SIZE])
    assert (w1, h1) == (128, 32)
    assert n1 >= 25
    px1 = np.frombuffer(raw1[DMDS_HEADER_SIZE : DMDS_HEADER_SIZE + n1 * w1 * h1 * 2], dtype="<u2").reshape(
        (n1, h1, w1)
    )
    # Left pinned `[NEO-GEO]` badge region (`x = 35..80, y = 1..10`) stays constant across frames
    assert np.array_equal(px1[0, 1:10, 35:80], px1[15, 1:10, 35:80])
    # Right metadata viewport (`x = 89..126, y = 1..10`) actively scrolls rather than staying frozen
    assert not np.array_equal(px1[0, 1:10, 89:126], px1[12, 1:10, 89:126])

    # 2. `scroll_full`: 64x32 `badge_header` with overflowing `MEGA DRIVE` + `1992 *9.5`
    full_dir = tmp_path / "narrow_hdr"
    full_dir.mkdir(parents=True, exist_ok=True)
    full_stream = build_card_stream_sync(
        item_dir=str(full_dir),
        width=64,
        height=32,
        fps=15,
        title="SOR2",
        year="1992",
        badge="MEGA DRIVE",
        badge_color="#00B0FF",
        rating="9.5",
        synopsis="",
        include_poster=False,
        include_synopsis=False,
        text_scroll_speed="7",
        include_card_intro=True,
        card_layout="badge_header",
        card_theme="neon_border",
        card_hold_s=0.3,
    )
    raw2 = (full_dir / full_stream).read_bytes()
    _, _, _, w2, h2, n2, _, _ = struct.unpack(DMDS_HEADER_FMT, raw2[:DMDS_HEADER_SIZE])
    assert (w2, h2) == (64, 32)
    px2 = np.frombuffer(raw2[DMDS_HEADER_SIZE : DMDS_HEADER_SIZE + n2 * w2 * h2 * 2], dtype="<u2").reshape(
        (n2, h2, w2)
    )
    # Entire header interior (`y = 1..9, x = 2..62`) scrolls while `neon_border` at `x = 0` & `x = 63` stays intact
    assert np.array_equal(px2[0, :, 0], px2[12, :, 0])
    assert np.array_equal(px2[0, :, 63], px2[12, :, 63])
    assert not np.array_equal(px2[0, 1:9, 2:62], px2[12, 1:9, 2:62])


def test_french_accents_ligatures_html_entities_and_nfd_render_crisp_pixel_glyphs(tmp_path: Path):
    """
    Regression test ensuring French accented titles & descriptions never render `.notdef` tofu boxes
    under `arcade_pixel` (Pillow >= 10.1's `ImageFont.load_default()` is ASCII-only).
    """
    from PIL import ImageDraw, ImageFont
    from app.infrastructure.rendering.arcade_bitmap_font import encode_for_arcade_bitmap_font
    from app.infrastructure.rendering.card_layout_engine import render_card_rgb888_frames_sync
    from app.infrastructure.rendering.imaging_primitives import load_card_font, sanitize_card_text

    # 1. HTML entities + NFD decomposed accents + French narrow no-break spaces (`\u202f`)
    raw_fr = "L&#039;E\u0301pe\u0301e\u202f: &laquo;&nbsp;C\u0153ur &amp; Gar\u00e7on&nbsp;&raquo; \u2014 15\u202f\u20ac"
    cleaned = sanitize_card_text(raw_fr)
    assert cleaned == "L'Épée : « Cœur & Garçon » - 15 €"

    font = load_card_font(cleaned, size=9, font_style="arcade_pixel")
    assert not isinstance(font, ImageFont.FreeTypeFont)

    def _glyph_bitmap(ch: str) -> np.ndarray:
        im = Image.new("L", (10, 14), 0)
        d = ImageDraw.Draw(im)
        d.text((1, 1), encode_for_arcade_bitmap_font(ch), fill=255, font=font)
        return np.asarray(im, dtype=np.uint8)

    bm_q = _glyph_bitmap("?")
    bm_e = _glyph_bitmap("e")
    bm_e_acute = _glyph_bitmap("é")
    bm_e_grave = _glyph_bitmap("è")
    bm_e_circ = _glyph_bitmap("ê")
    bm_E = _glyph_bitmap("E")
    bm_E_acute = _glyph_bitmap("É")
    bm_c = _glyph_bitmap("c")
    bm_c_ced = _glyph_bitmap("ç")
    bm_oe = _glyph_bitmap("œ")
    bm_euro = _glyph_bitmap("€")

    # Every French glyph is distinct from '?' (.notdef/fallback) AND distinct from its unaccented base
    for accented, base in (
        (bm_e_acute, bm_e),
        (bm_e_grave, bm_e),
        (bm_e_circ, bm_e),
        (bm_E_acute, bm_E),
        (bm_c_ced, bm_c),
    ):
        assert not np.array_equal(accented, bm_q)
        assert not np.array_equal(accented, base)
    assert not np.array_equal(bm_e_acute, bm_e_grave)
    assert not np.array_equal(bm_e_acute, bm_e_circ)
    assert not np.array_equal(bm_oe, bm_q)
    assert not np.array_equal(bm_euro, bm_q)

    # 2. Full 128x32 card render preserves top diacritics and bottom cedillas without clipping
    frames, _ = render_card_rgb888_frames_sync(
        item_dir=str(tmp_path),
        width=128,
        height=32,
        fps=15,
        title="Épée : À l'été",
        year="1994",
        badge="MÉGA",
        synopsis="Garçon, cœur & château",
        include_poster=False,
        card_layout="classic_split",
        card_theme="pure_black",
        card_font="arcade_pixel",
    )
    f0 = frames[0]
    # Title upper accent rows (`y = 11..13`) and synopsis cedilla rows (`y = 30..31`) contain lit pixels
    assert int(f0[11:14, :, :].max()) > 200
    assert int(f0[30:32, :, :].max()) > 180

    # 3. Romanized Japanese macrons (`Hadōken`, `Shōryūken`, `Ryū`) and non-breaking hyphens (`\u2011`)
    #    must fold cleanly to `cp1252` so Western arcade synopses stay on crisp `arcade_pixel` instead of 9px CJK TTF
    macron_sample = sanitize_card_text("Street\u2011Fighter Alpha 3 : Ry\u016b lance un Had\u014dken \u2605 \u2192 KO !")
    assert macron_sample == "Street-Fighter Alpha 3 : Ryu lance un Hadoken * -> KO !"
    macron_font = load_card_font(macron_sample, size=9, font_style="arcade_pixel")
    assert not isinstance(macron_font, ImageFont.FreeTypeFont)

