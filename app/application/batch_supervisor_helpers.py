"""
Pure Application Helpers for Batch Scraper (`app/application/batch_supervisor_helpers.py`).

Extracted from `batch_scraper_service.py` to preserve clean single-responsibility modules
well below the 800-line / 750-line class fitness budgets.
"""

from __future__ import annotations

from dataclasses import replace
import time
from typing import Any, Dict, List

from app.domain.batch_scraper_specs import BatchScrapeConfig
from app.domain.entities import FilterCriteria
from app.domain.marquee_pack_specs import classify_failure_category


def build_random_filter_buckets(cfg: BatchScrapeConfig) -> List[FilterCriteria]:
    """Build balanced filter buckets for Mode A (`random_filter`) Clock GIF batch scraping."""
    base = cfg.to_filter_criteria()
    if cfg.domain != "games":
        genres = [g for g in cfg.genres if g and g != "all"]
        return [replace(base, genres=[g]) for g in genres] if genres else [base]

    systems = [s for s in cfg.systems if s and s != "all"] or list(base.systems)
    genres = [g for g in cfg.genres if g and g != "all"]
    buckets: List[FilterCriteria] = []
    if genres and systems:
        for s in systems:
            for g in genres:
                buckets.append(replace(base, systems=[s], genres=[g]))
    elif genres:
        for g in genres:
            buckets.append(replace(base, systems=[], genres=[g]))
    else:
        for s in systems:
            buckets.append(replace(base, systems=[s]))
    return buckets or [base]


def prune_finished_batch_jobs(
    jobs: Dict[str, Any],
    artifact_queue: Any,
    max_kept: int = 8,
    acked_idle_s: float = 3600.0,
    unacked_ttl_s: float = 86400.0,
) -> bool:
    """Evict expired finished jobs from memory & spool; return `True` if any job was removed."""
    now_mono = time.monotonic()
    finished = [
        jid
        for jid, c in jobs.items()
        if c.job.status in ("completed", "cancelled", "failed")
    ]
    pruned_any = False
    for jid in list(finished):
        c = jobs.get(jid)
        if not c or not c.job.finished_at:
            continue
        ttl = unacked_ttl_s if c.job.unacked_count > 0 else acked_idle_s
        if (now_mono - c.job.finished_at) > ttl:
            artifact_queue.purge_job(jid)
            jobs.pop(jid, None)
            finished.remove(jid)
            pruned_any = True
    acked_finished = [jid for jid in finished if jobs.get(jid) and jobs[jid].job.unacked_count == 0]
    while len(jobs) > max_kept and acked_finished:
        old_id = acked_finished.pop(0)
        artifact_queue.purge_job(old_id)
        jobs.pop(old_id, None)
        pruned_any = True
    return pruned_any


def record_showcase_item_failure(
    job: Any,
    item_key: str,
    raw_system: str,
    title: str,
    target_rel: str,
    reason: str,
    rom_stem: str,
    cand_sys: str,
) -> None:
    """Record either a structured `BatchJobIssue` (gamelist item) or a generic failure counter."""
    if item_key:
        job.record_issue(
            item_key=item_key,
            kind="game",
            system=raw_system or cand_sys,
            label=title,
            target_relpath=target_rel,
            category=classify_failure_category(reason),
            reason=reason,
            rom_stem=rom_stem,
        )
    else:
        job.record_failure(reason)
