"""
Tests for Multi-DMD `FrontendSync` (`*_sync`) Live Monitoring, Per-Board Badge Identifiers,
Stream Lifecycle (`preparing -> ready -> playing -> last_played`), `local_sd` (`not_modified`)
Tracking, `batch_*` Worker Exclusion, and `stop` / `purge` Controls.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
import struct
from typing import Any, Dict, List, Tuple

import pytest

from app.application.consume_once_orchestrator import ConsumeOnceOrchestrator
from app.domain.board_identity import extract_sync_board_badge_id
from app.domain.entities import (
    DomainType,
    FilterCriteria,
    MediaCandidate,
    PanelGeometry,
)
from app.domain.ports import (
    IFrameStreamerPort,
    IMediaTranscoderPort,
    IMqttControlGatewayPort,
)
from app.infrastructure.persistence.dmd_profile_store import DmdProfileStore
from app.infrastructure.persistence.json_seen_repository import JsonSeenHistoryRepository
from app.infrastructure.persistence.on_demand_cache_store import FileOnDemandCacheStore
from app.infrastructure.persistence.server_config_store import ServerConfigStore
from app.models import QueueAddRequest


class _NoopMqtt(IMqttControlGatewayPort):
    def __init__(self) -> None:
        self.published: List[Tuple[str, Dict[str, Any], bool]] = []

    def set_handlers(self, *args: Any, **kwargs: Any) -> None:
        return None

    async def publish_json(
        self, topic: str, data: Dict[str, Any], retain: bool = False
    ) -> None:
        self.published.append((topic, data, retain))


class _NoopStreamer(IFrameStreamerPort):
    active_streams_count: int = 0

    async def start_udp_clock_stream(self, *args: Any, **kwargs: Any) -> bool:
        return True

    async def stop_stream(self, dmd_id: str) -> None:
        return None


class _GatedTranscoder(IMediaTranscoderPort):
    def __init__(self, gate: asyncio.Event) -> None:
        self.gate = gate
        self.aborted_dmds: List[str] = []

    def abort_conversions_for_dmd(self, dmd_id: str) -> int:
        self.aborted_dmds.append(dmd_id)
        return 1

    async def transcode_candidate(
        self,
        cand: MediaCandidate,
        criteria: FilterCriteria,
        geometry: PanelGeometry,
        out_dir: Path,
        dmd_id: str = "",
    ) -> Dict[str, object]:
        await self.gate.wait()
        out_dir.mkdir(parents=True, exist_ok=True)
        w, h = geometry.width, geometry.height
        header = struct.pack("<4sBBHHHHH", b"DMDS", 1, 25, w, h, 4, 40, 0)
        stream_path = out_dir / f"unified_{w}x{h}.rgb565.stream"
        stream_path.write_bytes(header + (b"\x1f\x00" * (w * h * 4)))
        poster_path = out_dir / "poster.rgb565"
        poster_path.write_bytes(b"\x00\x00" * (32 * 32))
        return {
            "poster_rgb565": "poster.rgb565",
            "poster_width": 32,
            "poster_height": 32,
            "unified_stream_path": str(stream_path),
            "stream_frames": 4,
            "stream_fps": 25,
            "stream_duration_s": 12.0,
            "has_panoramas": True,
            "has_video": True,
        }


class _SimpleSyncChain:
    def get_staged_candidate(self, candidate_id: str) -> None:
        return None

    async def acquire_unseen_candidates(self, *args: Any, **kwargs: Any) -> List[MediaCandidate]:
        return []

    async def search_candidates(
        self, criteria: FilterCriteria, query: str, limit: int = 1
    ) -> List[MediaCandidate]:
        return [
            MediaCandidate(
                id=f"games_{query.strip().lower().replace(' ', '_')}",
                domain="games",
                title=query.strip(),
                year="1992",
                badge="SNES",
                badge_color="#5C6BC0",
                subtitle="Nintendo",
                rating="9.5",
                synopsis="Mode 7 racing classic.",
                source_id="screenscraper",
                lang=criteria.lang,
            )
        ]

    async def search_on_demand(
        self, domain: DomainType, query: str, lang: str = "fr"
    ) -> None:
        return None


def test_extract_sync_board_badge_id_distinguishes_multiple_dmds() -> None:
    assert extract_sync_board_badge_id("esp32_a4cf12_games_128x32_sync") == "ESP32 #A4CF12"
    assert extract_sync_board_badge_id("esp32_7b19e0_games_128x32_sync") == "ESP32 #7B19E0"
    assert extract_sync_board_badge_id("rpi_9b03e1_games_256x64_sync") == "RPI #9B03E1"
    assert (
        extract_sync_board_badge_id("esp32_games_128x32_sync", "192.168.1.54")
        == "ESP32 • 192.168.1.54"
    )
    assert (
        extract_sync_board_badge_id("esp32_games_128x32_sync", "172.18.0.1")
        == "ESP32 • 128x32"
    )
    assert extract_sync_board_badge_id("cab_astro_sync", "192.168.1.88") == "CAB_ASTRO • 192.168.1.88"
    assert extract_sync_board_badge_id("cab_astro_sync") == "CAB_ASTRO"


@pytest.mark.asyncio
async def test_multi_dmd_frontend_sync_monitoring_lifecycle_and_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.config import settings

    monkeypatch.setattr(settings, "cache_dir", tmp_path / "ephemeral_cache")
    gate = asyncio.Event()
    transcoder = _GatedTranscoder(gate=gate)
    orch = ConsumeOnceOrchestrator(
        chain_service=_SimpleSyncChain(),  # type: ignore[arg-type]
        seen_repo=JsonSeenHistoryRepository(file_path=tmp_path / "seen.json"),
        transcoder=transcoder,
        streamer=_NoopStreamer(),
        mqtt_gateway=_NoopMqtt(),
        profile_store=DmdProfileStore(file_path=tmp_path / "profiles.json"),
        on_demand_cache=FileOnDemandCacheStore(
            cache_root=tmp_path / "od_cache",
            config_store=ServerConfigStore(file_path=tmp_path / "srv.json"),
        ),
    )

    dmd_a = "esp32_a4cf12_games_128x32_sync"
    dmd_b = "esp32_7b19e0_games_128x32_sync"
    batch_worker = "batch_job99_games_128x32_sync"

    orch.record_http_client(dmd_a, "games", client_ip="192.168.1.41")
    orch.record_http_client(dmd_b, "games", client_ip="192.168.1.42")

    # 1. Enqueue simultaneous FrontendSync jobs on two distinct ESP32 DMDs + one internal batch worker
    item_a = await orch.enqueue_on_demand(
        dmd_a,
        QueueAddRequest(
            domain="games",
            systems=["snes"],
            query="Super Mario Kart",
            mode="play_now",
            mark_seen=False,
            async_prepare=True,
            render_card_in_stream=True,
            width=128,
            height=32,
        ),
    )
    await orch.enqueue_on_demand(
        dmd_b,
        QueueAddRequest(
            domain="games",
            systems=["neogeo"],
            query="Metal Slug X",
            mode="play_now",
            mark_seen=False,
            async_prepare=True,
            render_card_in_stream=True,
            width=128,
            height=32,
        ),
    )
    await orch.enqueue_on_demand(
        batch_worker,
        QueueAddRequest(
            domain="games",
            systems=["snes"],
            query="F-Zero",
            mode="play_now",
            mark_seen=False,
            async_prepare=True,
            render_card_in_stream=True,
            width=128,
            height=32,
        ),
    )
    await asyncio.sleep(0.03)

    # Zero N+1 rotation slot registration, and internal batch_* worker is strictly hidden
    assert orch.state.client_configs == {}
    assert (batch_worker, "games") not in orch.state.sync_client_configs
    assert orch.distinct_dmd_count == 2

    rows_preparing = {r["dmd_id"]: r for r in orch.describe_connected_clients()}
    assert set(rows_preparing.keys()) == {dmd_a, dmd_b}
    assert rows_preparing[dmd_a]["is_frontend_sync"] is True
    assert rows_preparing[dmd_a]["sync_ident"] == "ESP32 #A4CF12"
    assert rows_preparing[dmd_a]["client_ip"] == "192.168.1.41"
    assert rows_preparing[dmd_a]["preparing"] is True
    assert rows_preparing[dmd_a]["preparing_title"] == "Super Mario Kart"

    assert rows_preparing[dmd_b]["is_frontend_sync"] is True
    assert rows_preparing[dmd_b]["sync_ident"] == "ESP32 #7B19E0"
    assert rows_preparing[dmd_b]["client_ip"] == "192.168.1.42"
    assert rows_preparing[dmd_b]["preparing"] is True
    assert rows_preparing[dmd_b]["preparing_title"] == "Metal Slug X"

    # Live read-only profile inspector works for *_sync rows
    assert orch.is_live_client_managed_dmd(dmd_a) is True
    syn_prof = orch.synthesize_live_client_profile(dmd_a)
    assert syn_prof is not None
    assert syn_prof["read_only_client_managed"] is True

    # 2. Release transcode gate -> both reach `ready`
    gate.set()
    for q_id in (dmd_a, dmd_b, batch_worker):
        for entry in list(orch.state.priority_queues.get(q_id) or ()):
            if entry.prep_task is not None:
                await entry.prep_task

    rows_ready = {r["dmd_id"]: r for r in orch.describe_connected_clients()}
    assert rows_ready[dmd_a]["ready_title"] == "Super Mario Kart"
    assert rows_ready[dmd_a]["ready_source"] == "screenscraper"
    assert rows_ready[dmd_a]["is_playing"] is False

    # 3. DMD A starts streaming `.dmdz` -> promotes from `ready` to `playing`
    pkg_a = orch.state.priority_queues[dmd_a][0].package
    assert pkg_a is not None
    orch.state.mark_sync_stream_started(pkg_a, "games")

    rows_playing = {r["dmd_id"]: r for r in orch.describe_connected_clients()}
    assert rows_playing[dmd_a]["is_playing"] is True
    assert rows_playing[dmd_a]["playing_title"] == "Super Mario Kart"
    assert rows_playing[dmd_a]["playing_source"] == "screenscraper"
    assert rows_playing[dmd_a]["ready_title"] is None

    # 4. Stop control on DMD B aborts conversions & clears queue; clearing DMD A preserves last_played_title
    await orch.control_client(dmd_b, "stop")
    assert dmd_b in transcoder.aborted_dmds
    assert orch.list_queue(dmd_b) == []

    await orch.clear_queue(dmd_a)
    rows_after_exit = {r["dmd_id"]: r for r in orch.describe_connected_clients()}
    assert rows_after_exit[dmd_a]["is_playing"] is False
    assert rows_after_exit[dmd_a]["last_played_title"] == "Super Mario Kart"
    assert rows_after_exit[dmd_a]["last_played_source"] == "screenscraper"

    # 5. Subsequent launch hitting MicroSD `if_none_match_sig` (`not_modified`) surfaces `local_sd`
    hit_res = await orch.enqueue_on_demand(
        dmd_a,
        QueueAddRequest(
            domain="games",
            systems=["snes"],
            query="Super Mario Kart",
            mode="play_now",
            mark_seen=False,
            async_prepare=True,
            render_card_in_stream=True,
            width=128,
            height=32,
            if_none_match_sig=item_a["media_signature"],
        ),
    )
    assert hit_res["status"] == "not_modified"

    rows_sd = {r["dmd_id"]: r for r in orch.describe_connected_clients()}
    assert rows_sd[dmd_a]["last_played_title"] == "Super Mario Kart"
    assert rows_sd[dmd_a]["last_played_source"] == "local_sd"

    # 6. Purging DMD A removes its FrontendSync row cleanly while keeping DMD B intact
    await orch.purge_dmd_client(dmd_a)
    await orch.clear_queue(batch_worker)
    rows_final = {r["dmd_id"]: r for r in orch.describe_connected_clients()}
    assert set(rows_final.keys()) == {dmd_b}
