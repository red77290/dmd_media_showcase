"""
Application Service: Pixel-Perfect Marquee Pack & Studio Orchestrator
(`app/application/marquee_pack_service.py`).

Pure Hexagonal Application layer (depends exclusively on `app/domain/`, `app/domain/ports/`,
and `app/application/` — zero `app.infrastructure.*`, FastAPI, PIL, or HTTPX imports).

Responsibilities:
1. Multi-source marquee & brand logo candidate discovery (`game`, `system`, `publisher`).
2. Arbitrary-resolution pixel-perfect LED rendering (`.png` static or `.gif` scrolling).
3. Batch execution of `marquee_only` jobs, extra system/publisher brand passes for `both` jobs,
   and targeted retry/abandon workflows for long-running Recalbox/Batocera batch scrapes.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
import shutil
import uuid
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from app.application.source_chain_service import DomainSourceChainService, source_chain_service
from app.domain.aggregates.batch_job import BatchScrapeJob
from app.domain.batch_scraper_specs import BatchScrapeConfig, FolderNamingPolicy
from app.domain.entities import FilterCriteria
from app.domain.gamelist_catalog import (
    GamelistGameEntry,
    build_gamelist_search_queries,
    clean_gamelist_search_title,
)
from app.domain.marquee_pack_specs import (
    KNOWN_ARCADE_PUBLISHERS,
    MarqueeTargetKind,
    build_marquee_pack_target,
    classify_failure_category,
    resolve_brand_label_and_query,
    sanitize_recalbox_folder,
)
from app.domain.ports import (
    IBrandLogoSourcePort,
    IEphemeralArtifactQueuePort,
    IMarqueeRendererPort,
    IPixelcadeCatalogPort,
    MarqueeArtworkCandidate,
    MarqueeRenderOptions,
    RenderedMarqueeAsset,
    default_port_registry,
)

logger = logging.getLogger("dmd_showcase.application.marquee_pack")


@dataclass(frozen=True)
class MarqueeWorkItem:
    """Normalized unit of work for a marquee-only job or system/publisher logo pass."""

    item_key: str
    kind: MarqueeTargetKind
    raw_system: str
    canonical_system: str
    rom_stem: str
    label: str
    search_query: str
    target_rel_dir: str
    target_stem: str


def _norm_rel(path: str) -> str:
    return (path or "").replace("\\", "/").strip("/").lower()


def _existing_stem_set(relpaths: Sequence[str]) -> Dict[str, str]:
    """Map normalized `rel_dir/stem` (without `.png`/`.gif`) -> exact original relpath."""
    out: Dict[str, str] = {}
    for rp in relpaths:
        norm = _norm_rel(rp)
        for ext in (".png", ".gif"):
            if norm.endswith(ext):
                out[norm[: -len(ext)]] = rp
                break
    return out


def build_marquee_work_items(
    cfg: BatchScrapeConfig,
    gamelist_entries: Sequence[GamelistGameEntry],
    include_games_override: Optional[bool] = None,
) -> List[MarqueeWorkItem]:
    """Build deterministic ordered `MarqueeWorkItem` list (systems, publishers, and optionally games)."""
    mq_opts = cfg.marquee_options.normalized()
    inc_games = mq_opts.include_games if include_games_override is None else bool(include_games_override)
    items: List[MarqueeWorkItem] = []
    seen_keys: Set[str] = set()

    # 1. System logos (`pixelcade/console/default-<raw_sys>.{png,gif}`)
    if mq_opts.include_systems:
        raw_systems: List[str] = []
        seen_sys: Set[str] = set()
        for entry in gamelist_entries:
            rs = sanitize_recalbox_folder(entry.recalbox_folder if mq_opts.preserve_recalbox_folders else entry.system)
            if rs and rs not in seen_sys:
                seen_sys.add(rs)
                raw_systems.append(rs)
        if not raw_systems:
            for s_fallback in cfg.systems:
                rs = sanitize_recalbox_folder(s_fallback)
                if rs and rs not in seen_sys:
                    seen_sys.add(rs)
                    raw_systems.append(rs)

        for rs in sorted(raw_systems):
            key = f"system:{rs}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            label, query = resolve_brand_label_and_query(rs, "system")
            rel_dir, fname = build_marquee_pack_target("system", rs, ext="png")
            items.append(
                MarqueeWorkItem(
                    item_key=key,
                    kind="system",
                    raw_system=rs,
                    canonical_system=FolderNamingPolicy.resolve_showcase_system_folder(rs),
                    rom_stem="",
                    label=label,
                    search_query=query,
                    target_rel_dir=rel_dir,
                    target_stem=fname[:-4],
                )
            )

    # 2. Recalbox Arcade Publishers (`pixelcade/console/default-<pub>.{png,gif}`)
    if mq_opts.include_publishers:
        pub_source: List[str] = list(mq_opts.publishers) or list(cfg.manufacturers)
        if not pub_source:
            pub_source = [row["slug"] for row in KNOWN_ARCADE_PUBLISHERS[:16]]
        for raw_p in pub_source:
            slug = sanitize_recalbox_folder(raw_p)
            if not slug:
                continue
            key = f"publisher:{slug}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            label, query = resolve_brand_label_and_query(slug, "publisher")
            rel_dir, fname = build_marquee_pack_target("publisher", slug, ext="png")
            items.append(
                MarqueeWorkItem(
                    item_key=key,
                    kind="publisher",
                    raw_system=slug,
                    canonical_system="mame",
                    rom_stem="",
                    label=label,
                    search_query=query,
                    target_rel_dir=rel_dir,
                    target_stem=fname[:-4],
                )
            )

    # 3. Games (`pixelcade/<exact_recalbox_sys>/<rom_stem>.{png,gif}`)
    if inc_games:
        for entry in gamelist_entries:
            canon_sys = FolderNamingPolicy.resolve_showcase_system_folder(entry.system)
            raw_sys = sanitize_recalbox_folder(entry.recalbox_folder) or canon_sys
            folder_sys = raw_sys if mq_opts.preserve_recalbox_folders else canon_sys
            stem = FolderNamingPolicy.sanitize_filename_stem(entry.rom_stem, max_len=92)
            key = f"game:{folder_sys}:{stem.lower()}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            rel_dir, fname = build_marquee_pack_target(
                "game",
                folder_sys,
                rom_stem=stem,
                ext="png",
                fallback_folder=canon_sys,
                preserve_recalbox_folders=mq_opts.preserve_recalbox_folders,
            )
            items.append(
                MarqueeWorkItem(
                    item_key=key,
                    kind="game",
                    raw_system=folder_sys,
                    canonical_system=canon_sys,
                    rom_stem=stem,
                    label=entry.title or stem,
                    search_query=clean_gamelist_search_title(entry.title or stem),
                    target_rel_dir=rel_dir,
                    target_stem=fname[:-4],
                )
            )

    return items


class MarqueePackService:
    """Orchestrates custom-resolution LED marquee discovery, conversion, and batch execution."""

    def __init__(
        self,
        chain_service: Optional[DomainSourceChainService] = None,
        marquee_renderer: Optional[IMarqueeRendererPort] = None,
        brand_logo_source: Optional[IBrandLogoSourcePort] = None,
        pixelcade_catalog: Optional[IPixelcadeCatalogPort] = None,
    ) -> None:
        self._chain = chain_service
        self._renderer = marquee_renderer
        self._brand_source = brand_logo_source
        self._catalog = pixelcade_catalog

    @property
    def chain_service(self) -> DomainSourceChainService:
        return self._chain or source_chain_service

    @property
    def marquee_renderer(self) -> IMarqueeRendererPort:
        return self._renderer or default_port_registry.resolve("marquee_renderer")

    @property
    def brand_logo_source(self) -> IBrandLogoSourcePort:
        return self._brand_source or default_port_registry.resolve("brand_logo_source")

    @property
    def pixelcade_catalog(self) -> IPixelcadeCatalogPort:
        return self._catalog or default_port_registry.resolve("pixelcade_catalog")

    async def find_marquee_candidates(
        self,
        kind: MarqueeTargetKind,
        system: str,
        query: str = "",
        rom_stem: str = "",
        lang: str = "fr",
        limit: int = 8,
    ) -> Tuple[List[MarqueeArtworkCandidate], Optional[str]]:
        """Discover prioritized marquee/logo artwork URLs using Showcase's multi-source scrapers."""
        if kind in ("system", "publisher"):
            return await self.brand_logo_source.search_brand_logos(
                slug=system,
                kind=kind,
                search_query=query,
                limit=limit,
            )

        canon_sys = FolderNamingPolicy.resolve_showcase_system_folder(system) if system else ""
        queries: List[str] = []
        if rom_stem:
            dummy = GamelistGameEntry(system=canon_sys or system or "mame", rom_path=rom_stem, rom_stem=rom_stem, title=query or rom_stem)
            queries.extend(build_gamelist_search_queries(dummy, canon_sys or system or "mame"))
        elif query.strip():
            queries.append(query.strip())

        dedup_queries: List[str] = []
        seen_q: Set[str] = set()
        for q in queries:
            ql = (q or "").strip().lower()
            if ql and ql not in seen_q:
                seen_q.add(ql)
                dedup_queries.append(q.strip())

        candidates: List[MarqueeArtworkCandidate] = []
        seen_urls: Set[str] = set()
        transient_error: Optional[str] = None
        crit = FilterCriteria(
            domain="games",
            lang=lang or "fr",
            systems=[canon_sys] if canon_sys else [],
        )

        for q_text in dedup_queries[:3]:
            try:
                found = await self.chain_service.search_candidates(
                    domain="games",
                    query=q_text,
                    lang=lang or "fr",
                    criteria=crit,
                    limit=max(2, min(10, limit)),
                )
            except Exception as exc:
                if classify_failure_category(str(exc)) == "transient_error":
                    transient_error = str(exc)
                continue

            for item in found:
                src_id = str(item.source_id or "showcase")
                mq_url = (item.marquee_url or "").strip()
                if mq_url and mq_url not in seen_urls:
                    seen_urls.add(mq_url)
                    candidates.append(
                        MarqueeArtworkCandidate(
                            url=mq_url,
                            asset_type="marquee",
                            title=item.title,
                            source=src_id,
                            year=item.year,
                        )
                    )
                poster_url = (item.resolved_jacket_url() or "").strip()
                if poster_url and poster_url not in seen_urls:
                    seen_urls.add(poster_url)
                    candidates.append(
                        MarqueeArtworkCandidate(
                            url=poster_url,
                            asset_type="poster",
                            title=item.title,
                            source=f"{src_id} (boxart)",
                            year=item.year,
                        )
                    )
            if any(c.asset_type == "marquee" for c in candidates):
                break

        # Prioritize dedicated marquees/wheels ahead of posters/boxarts
        candidates.sort(key=lambda c: 0 if c.asset_type == "marquee" else 1)
        return candidates[:limit], (transient_error if not candidates else None)

    async def render_marquee_preview(
        self,
        options: MarqueeRenderOptions,
        image_url: str = "",
        image_bytes: Optional[bytes] = None,
        prefer_scroll_for_poster: bool = False,
    ) -> Tuple[Optional[RenderedMarqueeAsset], str, bool]:
        """Download (if needed) and render a single pixel-perfect LED marquee at arbitrary `W×H`."""
        raw = image_bytes
        if raw is None:
            raw, err_msg, is_transient = await self.brand_logo_source.download_image_bytes(image_url)
            if not raw:
                return None, err_msg or "Download failed", is_transient
        try:
            rendered = await asyncio.to_thread(
                self.marquee_renderer.render_marquee,
                raw,
                options.normalized(),
                prefer_scroll_for_poster,
            )
            if not rendered.valid_catalog:
                return None, "; ".join(rendered.warnings) or "Invalid marquee output", False
            return rendered, "", False
        except Exception as exc:
            return None, f"Marquee render failed: {exc}", False

    async def process_marquee_work_item(
        self,
        job: BatchScrapeJob[BatchScrapeConfig],
        cond: asyncio.Condition,
        artifact_queue: IEphemeralArtifactQueuePort,
        persist_fn: Callable[[], None],
        work: MarqueeWorkItem,
        existing_by_stem: Dict[str, str],
    ) -> None:
        """Execute a single marquee work item, staging `.png`/`.gif` and recording categorized issues."""
        cfg = job.meta
        enc = cfg.encoding.normalized()
        mq_opts = cfg.marquee_options.normalized()
        stem_key = _norm_rel(f"{work.target_rel_dir}/{work.target_stem}")
        default_target_rel = f"{work.target_rel_dir}/{work.target_stem}.png"
        scratch_dir = artifact_queue.create_worker_scratch_dir(job.job_id, uuid.uuid4().hex[:10])
        try:
            # Optional upstream Pixelcade catalog skip check
            if mq_opts.only_missing_from_pixelcade:
                probe_stems = [work.target_stem]
                if work.kind in ("system", "publisher"):
                    probe_stems.append(work.raw_system)
                elif work.rom_stem:
                    probe_stems.append(work.rom_stem)
                exists_upstream = await self.pixelcade_catalog.has_existing_marquee(
                    work.kind, work.raw_system, probe_stems
                )
                if exists_upstream is True:
                    async with cond:
                        job.record_skipped_existing(1)
                        job.resolve_issue(work.item_key)
                        cond.notify_all()
                    return

            candidates, search_err = await self.find_marquee_candidates(
                kind=work.kind,
                system=work.raw_system if work.kind != "game" else work.canonical_system,
                query=work.search_query or work.label,
                rom_stem=work.rom_stem,
                lang=cfg.lang or "fr",
                limit=6,
            )
            if job.status == "cancelled":
                return

            if not candidates:
                reason = search_err or f"No marquee or logo found for '{work.label}'"
                cat = classify_failure_category(reason, is_transient_hint=bool(search_err))
                async with cond:
                    job.record_issue(
                        item_key=work.item_key,
                        kind=work.kind,
                        system=work.raw_system,
                        label=work.label,
                        target_relpath=default_target_rel,
                        category=cat,
                        reason=reason,
                        rom_stem=work.rom_stem,
                    )
                    cond.notify_all()
                return

            render_opts = MarqueeRenderOptions(
                width=enc.width,
                height=enc.height,
                strategy=mq_opts.fit_strategy,
            )
            rendered: Optional[RenderedMarqueeAsset] = None
            last_err = ""
            saw_transient = False

            for cand in candidates[:4]:
                if job.status == "cancelled":
                    return
                prefer_scroll = cand.asset_type == "poster"
                asset, err_msg, is_trans = await self.render_marquee_preview(
                    options=render_opts,
                    image_url=cand.url,
                    prefer_scroll_for_poster=prefer_scroll,
                )
                if asset is not None:
                    rendered = asset
                    break
                last_err = err_msg or last_err
                saw_transient = saw_transient or is_trans

            if rendered is None:
                reason = last_err or f"Failed to convert marquee artwork for '{work.label}'"
                cat = classify_failure_category(reason, is_transient_hint=saw_transient)
                async with cond:
                    job.record_issue(
                        item_key=work.item_key,
                        kind=work.kind,
                        system=work.raw_system,
                        label=work.label,
                        target_relpath=default_target_rel,
                        category=cat,
                        reason=reason,
                        rom_stem=work.rom_stem,
                    )
                    cond.notify_all()
                return

            filename = f"{work.target_stem}.{rendered.ext}"
            out_path = scratch_dir / filename
            out_path.write_bytes(rendered.data)
            prev_rel = existing_by_stem.get(stem_key, "")
            new_rel = f"{work.target_rel_dir}/{filename}"
            superseded = prev_rel if (prev_rel and _norm_rel(prev_rel) != _norm_rel(new_rel)) else ""

            async with cond:
                if job.status == "cancelled":
                    return
                job.resolve_issue(work.item_key)
                desc = job.record_artifact_ready(
                    rel_dir=work.target_rel_dir,
                    filename=filename,
                    size_bytes=rendered.file_size_bytes,
                    media_type=rendered.media_type,
                    title=work.label,
                    system=work.raw_system,
                    genre=work.kind,
                    duration_s=0.0 if rendered.ext == "png" else round(rendered.frame_count / 18.0, 1),
                    superseded_relpath=superseded,
                )
                artifact_queue.stage_completed_artifact(
                    job_id=job.job_id,
                    seq=desc.seq,
                    rel_dir=work.target_rel_dir,
                    filename=filename,
                    src_gif_path=out_path,
                )
                cond.notify_all()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("[MARQUEE_PACK] Error on '%s': %s", work.label, exc)
            cat = classify_failure_category(str(exc))
            async with cond:
                job.record_issue(
                    item_key=work.item_key,
                    kind=work.kind,
                    system=work.raw_system,
                    label=work.label,
                    target_relpath=default_target_rel,
                    category=cat,
                    reason=str(exc),
                    rom_stem=work.rom_stem,
                )
                cond.notify_all()
        finally:
            shutil.rmtree(scratch_dir, ignore_errors=True)
            async with cond:
                job.on_worker_exit()
                cond.notify_all()
            persist_fn()

    async def dispatch_marquee_items(
        self,
        job: BatchScrapeJob[BatchScrapeConfig],
        cond: asyncio.Condition,
        artifact_queue: IEphemeralArtifactQueuePort,
        persist_fn: Callable[[], None],
        work_items: Sequence[MarqueeWorkItem],
        in_flight_tasks: Set[asyncio.Task[None]],
        retry_keys: Optional[Set[str]] = None,
    ) -> None:
        """Schedule marquee work items respecting pause, worker limit, spool cap, resume & retry filters."""
        cfg = job.meta
        completed_stems = set(_existing_stem_set(job.completed_relpaths).keys())
        existing_by_stem = _existing_stem_set(list(cfg.existing_relpaths or ()))

        for work in work_items:
            if retry_keys is not None and work.item_key not in retry_keys:
                continue
            if work.item_key in job.abandoned_keys:
                continue

            stem_key = _norm_rel(f"{work.target_rel_dir}/{work.target_stem}")
            async with cond:
                while (
                    job.status == "paused"
                    or (
                        job.status == "running"
                        and (job.active_workers >= job.max_workers or not job.has_spool_capacity())
                    )
                ):
                    await cond.wait()
                if job.status in ("cancelled", "failed"):
                    break

                if retry_keys is None and stem_key in completed_stems:
                    continue
                if retry_keys is None and not cfg.override_existing and stem_key in existing_by_stem:
                    job.record_skipped_existing(1)
                    cond.notify_all()
                    continue

                job.on_worker_enter()
                cond.notify_all()

            task = asyncio.create_task(
                self.process_marquee_work_item(
                    job=job,
                    cond=cond,
                    artifact_queue=artifact_queue,
                    persist_fn=persist_fn,
                    work=work,
                    existing_by_stem=existing_by_stem,
                )
            )
            in_flight_tasks.add(task)
            task.add_done_callback(in_flight_tasks.discard)


def compute_gamelist_total_target(
    cfg: BatchScrapeConfig,
    gamelist_entries: Sequence[GamelistGameEntry],
) -> int:
    """Compute exact total work-item count for a `recalbox_gamelist` job across content modes."""
    content_mode = cfg.effective_gamelist_content_mode()
    if content_mode == "marquee_only":
        return max(1, len(build_marquee_work_items(cfg, gamelist_entries)))
    if content_mode == "both":
        brands = build_marquee_work_items(cfg, gamelist_entries, include_games_override=False)
        return max(1, len(gamelist_entries) + len(brands))
    return max(1, len(gamelist_entries))


async def run_recalbox_gamelist_supervisor(
    job: BatchScrapeJob[BatchScrapeConfig],
    cond: asyncio.Condition,
    gamelist_entries: Sequence[GamelistGameEntry],
    existing_idx: Any,
    already_done_in_job: Set[str],
    used_relpaths: Set[str],
    in_flight_tasks: Set[asyncio.Task[None]],
    target_sig: str,
    artifact_queue: IEphemeralArtifactQueuePort,
    persist_fn: Callable[[], None],
    resolve_candidate_fn: Callable[[GamelistGameEntry, BatchScrapeConfig], Any],
    process_showcase_item_fn: Callable[..., Any],
    marquee_svc: Optional[MarqueePackService] = None,
) -> None:
    """Unified supervisor for `recalbox_gamelist` across `showcase_only`, `marquee_only`, and `both`."""
    svc = marquee_svc or marquee_pack_service
    cfg = job.meta
    is_tate = cfg.encoding.is_tate
    content_mode = cfg.effective_gamelist_content_mode()
    mq_opts = cfg.marquee_options.normalized()
    retry_keys_list = job.pop_pending_retry_keys()
    retry_set: Optional[Set[str]] = set(retry_keys_list) if retry_keys_list else None

    if content_mode == "marquee_only":
        work_items = build_marquee_work_items(cfg, gamelist_entries)
        await svc.dispatch_marquee_items(
            job=job,
            cond=cond,
            artifact_queue=artifact_queue,
            persist_fn=persist_fn,
            work_items=work_items,
            in_flight_tasks=in_flight_tasks,
            retry_keys=retry_set,
        )
        return

    # In `both` mode, generate requested system & Recalbox arcade publisher logos first (fast, zero FFmpeg)
    if content_mode == "both" and (mq_opts.include_systems or mq_opts.include_publishers):
        brand_items = build_marquee_work_items(cfg, gamelist_entries, include_games_override=False)
        if brand_items:
            await svc.dispatch_marquee_items(
                job=job,
                cond=cond,
                artifact_queue=artifact_queue,
                persist_fn=persist_fn,
                work_items=brand_items,
                in_flight_tasks=in_flight_tasks,
                retry_keys=retry_set,
            )

    out_ext = ".dmdz" if cfg.effective_output_format() == "dmdz" else ".gif"
    export_marquee = content_mode == "both"
    for entry in gamelist_entries:
        raw_sys = sanitize_recalbox_folder(entry.recalbox_folder) or entry.system
        stem = FolderNamingPolicy.sanitize_filename_stem(entry.rom_stem, max_len=92)
        item_key = f"game:{raw_sys}:{stem.lower()}"
        if retry_set is not None and item_key not in retry_set:
            continue
        if item_key in job.abandoned_keys:
            continue

        async with cond:
            while (
                job.status == "paused"
                or (
                    job.status == "running"
                    and (job.active_workers >= job.max_workers or not job.has_spool_capacity())
                )
            ):
                await cond.wait()
            if job.status in ("cancelled", "failed"):
                break

            sc_dir, media_name, px_dir = FolderNamingPolicy.resolve_offline_showcase_paths(
                entry.system, entry.rom_stem, is_tate=is_tate, ext=out_ext
            )
            eff_px_dir = f"pixelcade/{raw_sys}" if (mq_opts.preserve_recalbox_folders and raw_sys) else px_dir
            target_rel = _norm_rel(f"{sc_dir}/{media_name}")
            if retry_set is None and target_rel in already_done_in_job:
                continue
            should_skip = False
            superseded_rel = ""
            if retry_set is None:
                should_skip, superseded_rel = existing_idx.evaluate(
                    target_rel, cfg.override_existing, target_sig
                )
            if should_skip:
                job.record_skipped_existing(1)
                cond.notify_all()
                continue

            used_relpaths.add(target_rel)
            job.on_worker_enter()
            cond.notify_all()

        async def _gamelist_worker(
            ge: GamelistGameEntry,
            r_dir: str,
            f_name: str,
            p_dir: str,
            sup_rel: str,
            ikey: str,
            r_sys: str,
        ) -> None:
            cand = await resolve_candidate_fn(ge, cfg)
            comp_rel = (
                f"{p_dir}/{FolderNamingPolicy.sanitize_filename_stem(ge.rom_stem, 92)}.png"
                if export_marquee
                else ""
            )
            await process_showcase_item_fn(
                cand=cand,
                rel_dir=r_dir,
                filename=f_name,
                companion_relpath=comp_rel,
                export_marquee_png=export_marquee,
                superseded_relpath=sup_rel,
                item_key=ikey,
                raw_system=r_sys,
                rom_stem=ge.rom_stem,
            )

        t = asyncio.create_task(
            _gamelist_worker(entry, sc_dir, media_name, eff_px_dir, superseded_rel, item_key, raw_sys)
        )
        in_flight_tasks.add(t)
        t.add_done_callback(in_flight_tasks.discard)


marquee_pack_service = MarqueePackService()
