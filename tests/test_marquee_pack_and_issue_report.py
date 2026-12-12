"""
Unit & Integration Tests for Custom-Resolution Pixel-Perfect Marquee Packs,
Recalbox Publishers, Durable Stop/Resume, and Structured Issue Reports
(`tests/test_marquee_pack_and_issue_report.py`).
"""

from __future__ import annotations

import asyncio
import base64
import io
from collections.abc import Sequence
from pathlib import Path

import pytest
from app.application.marquee_pack_service import (
    MarqueePackService,
    build_marquee_work_items,
    compute_gamelist_total_target,
)
from app.domain.aggregates.batch_job import BatchScrapeJob
from app.domain.batch_scraper_specs import BatchScrapeConfig, FolderNamingPolicy, GifEncodingSpec
from app.domain.gamelist_catalog import parse_recalbox_gamelist_xml
from app.domain.marquee_pack_specs import (
    MarqueePackOptions,
    MarqueeTargetKind,
    classify_failure_category,
    parse_recalbox_conf_manufacturers,
)
from app.domain.ports.marquee_ports import (
    IBrandLogoSourcePort,
    IPixelcadeCatalogPort,
    MarqueeArtworkCandidate,
    MarqueeRenderOptions,
)
from app.infrastructure.persistence.ephemeral_batch_queue import EphemeralBatchArtifactQueue
from app.infrastructure.rendering.pixel_perfect_marquee import (
    is_valid_marquee_binary,
    pil_marquee_renderer,
)
from fastapi.testclient import TestClient
from PIL import Image


def _make_png_bytes(width: int, height: int, color: tuple[int, int, int, int] = (255, 180, 0, 255)) -> bytes:
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    # Draw crisp non-empty rectangle inside canvas so auto-trim keeps exact aspect
    for x in range(max(1, width // 10), max(2, width - width // 10)):
        for y in range(max(1, height // 10), max(2, height - height // 10)):
            img.putpixel((x, y), color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_pixel_perfect_marquee_renderer_multi_resolution_and_scrolling():
    # 1. Wide 4:1 logo -> crisp static non-interlaced PNG at both 128x32 and 256x64
    wide_png = _make_png_bytes(400, 100, (255, 210, 0, 255))
    res_128 = pil_marquee_renderer.render_marquee(wide_png, MarqueeRenderOptions(width=128, height=32))
    assert res_128.ext == "png"
    assert res_128.mode_used == "static_png"
    assert (res_128.width, res_128.height) == (128, 32)
    assert res_128.valid_catalog and is_valid_marquee_binary(res_128.data, "png")

    res_256 = pil_marquee_renderer.render_marquee(wide_png, MarqueeRenderOptions(width=256, height=64))
    assert res_256.ext == "png"
    assert (res_256.width, res_256.height) == (256, 64)
    assert res_256.valid_catalog and is_valid_marquee_binary(res_256.data, "png")

    # 1b. Compact 1.4:1 logo (e.g. Irem M72/M92, Seibu) stays a crisp static PNG (no excessive scrolling)
    compact_png = _make_png_bytes(140, 100, (255, 110, 0, 255))
    res_compact = pil_marquee_renderer.render_marquee(compact_png, MarqueeRenderOptions(width=128, height=32))
    assert res_compact.ext == "png"
    assert res_compact.mode_used == "static_png"
    assert res_compact.valid_catalog

    # 2. Tall poster on 256x64 YOKO -> auto vertical scrolling GIF
    tall_png = _make_png_bytes(200, 300, (40, 220, 255, 255))
    res_scroll_v = pil_marquee_renderer.render_marquee(tall_png, MarqueeRenderOptions(width=256, height=64))
    assert res_scroll_v.ext == "gif"
    assert res_scroll_v.mode_used == "scroll_v_gif"
    assert res_scroll_v.frame_count > 2
    assert res_scroll_v.valid_catalog and is_valid_marquee_binary(res_scroll_v.data, "gif")

    # 3. Wide banner on TATE 64x128 -> auto horizontal scrolling GIF
    res_tate = pil_marquee_renderer.render_marquee(wide_png, MarqueeRenderOptions(width=64, height=128))
    assert res_tate.ext == "gif"
    assert res_tate.mode_used == "scroll_h_gif"
    assert (res_tate.width, res_tate.height) == (64, 128)
    assert res_tate.valid_catalog

    # 4. Minimalist 2-color solid block must still exceed 100-byte catalog floor
    solid = Image.new("RGB", (128, 32), (255, 0, 0))
    sb = io.BytesIO()
    solid.save(sb, format="PNG")
    res_solid = pil_marquee_renderer.render_marquee(
        sb.getvalue(), MarqueeRenderOptions(width=128, height=32, strategy="static_png")
    )
    assert len(res_solid.data) > 100
    assert res_solid.valid_catalog


def test_parse_recalbox_conf_manufacturers_and_failure_classification():
    conf = """
    # Recalbox configuration
    emulationstation.arcade.manufacturers=manufacturer\\Toaplan, Psikyo, Banpresto, Video System, toaplan
    """
    pubs = parse_recalbox_conf_manufacturers(conf)
    assert pubs == ["toaplan", "psikyo", "banpresto", "video_system"]
    assert classify_failure_category("Wikimedia HTTP 429 (temporary error)") == "transient_error"
    assert classify_failure_category("Connection timed out while fetching") == "transient_error"
    assert classify_failure_category("No marquee or logo found for 'Obscure Game'") == "not_found"


def test_batch_job_stop_resume_retry_transient_and_abandon_not_found_persistence():
    cfg = BatchScrapeConfig(
        mode="recalbox_gamelist",
        gamelist_content_mode="marquee_only",
        marquee_options=MarqueePackOptions(include_games=True, include_systems=True, include_publishers=True),
        encoding=GifEncodingSpec(width=256, height=64),
    )
    job: BatchScrapeJob[BatchScrapeConfig] = BatchScrapeJob(job_id="job_durability", meta=cfg, total_target=5)
    job.start()

    job.record_issue(
        item_key="publisher:toaplan",
        kind="publisher",
        system="toaplan",
        label="Toaplan",
        target_relpath="pixelcade/console/default-toaplan.png",
        category="transient_error",
        reason="HTTP 429 rate limit",
    )
    job.record_issue(
        item_key="game:amiga500:obscure",
        kind="game",
        system="amiga500",
        label="Obscure Demo",
        target_relpath="pixelcade/amiga500/obscure.png",
        category="not_found",
        reason="No marquee found",
        rom_stem="obscure",
    )
    assert job.issues_summary() == {
        "total": 2,
        "transient_error": 1,
        "not_found": 1,
        "abandoned": 0,
        "pending_retry": 0,
    }

    # Stop (cancel) mid-job -> still resumable because processed_count (2) < total_target (5)
    job.cancel()
    assert job.status == "cancelled"
    assert job.can_resume() is True

    # Persist & restore across simulated restart
    persisted = job.to_persisted_state(meta_dict=cfg.to_persisted_dict())
    restored = BatchScrapeJob.restore_from_persisted_state(persisted, meta=cfg)
    assert restored.status == "cancelled"
    assert restored.can_resume() is True
    assert restored.issues_summary()["transient_error"] == 1
    assert restored.issues_summary()["not_found"] == 1

    # Resume from stopped state
    assert restored.resume() is True
    assert restored.status == "running"

    # Abandon all not_found items
    abandoned_n = restored.abandon_issues(only_not_found=True)
    assert abandoned_n == 1
    assert "game:amiga500:obscure" in restored.abandoned_keys
    assert restored.issues_summary()["abandoned"] == 1
    assert restored.issues_summary()["not_found"] == 0

    # Mark completed, then force retry of ONLY transient_error items -> reactivates job!
    restored.mark_completed()
    queued = restored.requeue_issues(only_transient=True)
    assert [q.item_key for q in queued] == ["publisher:toaplan"]
    assert restored.status == "running"
    assert restored.pop_pending_retry_keys() == ["publisher:toaplan"]

    # When retry succeeds, issue disappears and failed_count decrements cleanly
    restored.resolve_issue("publisher:toaplan")
    assert restored.issues_summary()["transient_error"] == 0
    assert restored.failed_count == 1


class _FakeBrandSource(IBrandLogoSourcePort):
    def __init__(self, fail_once_slugs: Sequence[str], missing_slugs: Sequence[str]) -> None:
        self._fail_once = set(fail_once_slugs)
        self._missing = set(missing_slugs)
        self._calls: dict[str, int] = {}
        self._img = _make_png_bytes(400, 100, (255, 120, 0, 255))

    async def search_brand_logos(
        self,
        slug: str,
        kind: MarqueeTargetKind,
        search_query: str = "",
        limit: int = 8,
    ) -> tuple[list[MarqueeArtworkCandidate], str | None]:
        self._calls[slug] = self._calls.get(slug, 0) + 1
        if slug in self._fail_once and self._calls[slug] == 1:
            return [], "Wikimedia HTTP 429 (temporary error)"
        if slug in self._missing:
            return [], None
        return [
            MarqueeArtworkCandidate(
                url=f"https://example.test/{kind}/{slug}.png",
                asset_type="logo_png",
                title=f"{slug} logo",
                source="fake",
            )
        ], None

    async def download_image_bytes(self, url: str) -> tuple[bytes | None, str, bool]:
        return self._img, "", False


class _FakeCatalog(IPixelcadeCatalogPort):
    async def has_existing_marquee(self, kind: MarqueeTargetKind, raw_system: str, stems: Sequence[str] = ()) -> bool | None:
        return False


@pytest.mark.asyncio
async def test_marquee_only_pack_transient_retry_and_exact_recalbox_folders(tmp_path: Path):
    xml = """<?xml version="1.0"?>
    <gameList>
      <game><path>./turrican.adf</path><name>Turrican</name></game>
    </gameList>"""
    entries = parse_recalbox_gamelist_xml(xml, source_relpath="roms/amiga500/gamelist.xml")
    assert len(entries) == 1
    assert entries[0].recalbox_folder == "amiga500"

    cfg = BatchScrapeConfig(
        mode="recalbox_gamelist",
        gamelist_content_mode="marquee_only",
        marquee_options=MarqueePackOptions(
            include_games=False,
            include_systems=True,
            include_publishers=True,
            publishers=("toaplan", "ghostpub"),
        ),
        encoding=GifEncodingSpec(width=256, height=64),
    )
    planned = FolderNamingPolicy.plan_initial_directories(cfg, gamelist_systems=["amiga500"])
    assert planned == ["pixelcade/console"]
    assert compute_gamelist_total_target(cfg, entries) == 3  # 1 system + 2 publishers

    fake_brand = _FakeBrandSource(fail_once_slugs=["toaplan"], missing_slugs=["ghostpub"])
    mq_svc = MarqueePackService(
        marquee_renderer=pil_marquee_renderer,
        brand_logo_source=fake_brand,
        pixelcade_catalog=_FakeCatalog(),
    )
    spool = EphemeralBatchArtifactQueue(tmp_path / "spool")
    job: BatchScrapeJob[BatchScrapeConfig] = BatchScrapeJob(
        job_id="mq_e2e_1", meta=cfg, total_target=3, max_workers=2
    )
    job.start()
    cond = asyncio.Condition()
    tasks: set[asyncio.Task[None]] = set()
    work = build_marquee_work_items(cfg, entries)
    await mq_svc.dispatch_marquee_items(job, cond, spool, lambda: None, work, tasks)
    await asyncio.gather(*tasks)

    # First pass: amiga500 succeeded, toaplan transient_error, ghostpub not_found
    assert job.succeeded_count == 1
    assert job.issues_summary()["transient_error"] == 1
    assert job.issues_summary()["not_found"] == 1

    # Verify staged PNG is native 256x64
    staged_1 = spool.get_staged("mq_e2e_1", 1)
    assert staged_1 is not None and staged_1.filename == "default-amiga500.png"
    with Image.open(staged_1.gif_path) as im:
        assert im.size == (256, 64)

    # Abandon not_found, then force retry ONLY transient_error (toaplan succeeds on attempt #2!)
    assert job.abandon_issues(only_not_found=True) == 1
    queued = job.requeue_issues(only_transient=True)
    assert [q.item_key for q in queued] == ["publisher:toaplan"]
    tasks2: set[asyncio.Task[None]] = set()
    await mq_svc.dispatch_marquee_items(
        job, cond, spool, lambda: None, work, tasks2, retry_keys=set(job.pop_pending_retry_keys())
    )
    await asyncio.gather(*tasks2)

    assert job.succeeded_count == 2
    assert job.issues_summary()["transient_error"] == 0
    assert job.issues_summary()["abandoned"] == 1


def test_marquee_studio_http_endpoints_render_custom_resolution():
    from app.main import app

    client = TestClient(app)
    resp_pubs = client.get("/api/v1/marquees/publishers/defaults")
    assert resp_pubs.status_code == 200
    body_pubs = resp_pubs.json()
    assert body_pubs["ok"] is True
    assert any(p["slug"] == "toaplan" for p in body_pubs["publishers"])

    sample_b64 = base64.b64encode(_make_png_bytes(320, 80, (255, 220, 40, 255))).decode("ascii")
    resp_render = client.post(
        "/api/v1/marquees/render",
        json={"image_b64": sample_b64, "width": 256, "height": 64, "strategy": "auto"},
    )
    assert resp_render.status_code == 200
    rdata = resp_render.json()
    assert rdata["ok"] is True
    assert rdata["meta"]["width"] == 256
    assert rdata["meta"]["height"] == 64
    assert rdata["meta"]["ext"] == "png"
    assert rdata["meta"]["valid_catalog"] is True
    assert len(base64.b64decode(rdata["data_b64"])) > 100
