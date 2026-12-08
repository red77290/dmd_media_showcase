"""
Application Policy: Embedded Media Metadata Comparison & Sync Target Resolution
(`app/application/sync_metadata_policy.py`).

Pure Application-layer policy depending exclusively on `app/domain/`:
- Evaluates `if_none_match_sig` on `FrontendSync` On-Demand requests (`< 0.2 ms` short-circuit
  with `status='not_modified'` before any scraper or transcoding worker runs).
- Computes canonical MicroSD target paths (`showcase[_tate]/<sys>/<rom_stem>.dmdz`).
- Evaluates Batch Scraper smart skip/override decisions across `.dmdz` and `.gif` artifacts.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.domain.batch_scraper_specs import FolderNamingPolicy
from app.domain.dmd_media_metadata import compute_canonical_media_signature
from app.domain.entities import DomainType, FilterCriteria, PanelGeometry
from app.domain.gamelist_catalog import extract_rom_stem


def normalize_relpath_key(relpath: str) -> str:
    return (relpath or "").replace("\\", "/").strip("/").lower()


def resolve_sync_target_relpath(
    domain: DomainType,
    raw_systems: Sequence[str] | None,
    raw_query: str,
    geometry: PanelGeometry,
    ext: str = ".dmdz",
) -> str:
    """
    Resolve the canonical MicroSD destination relative path (`showcase[_tate]/<sys>/<rom>.dmdz`)
    for a `FrontendSync` game launch query.
    """
    if domain != "games" or not (raw_query or "").strip():
        return ""
    first_sys = ""
    for s in raw_systems or ():
        txt = str(s or "").strip()
        if txt and txt.lower() != "all":
            first_sys = txt
            break
    rom_stem = extract_rom_stem(raw_query) or raw_query.strip()
    is_tate = int(geometry.height) > int(geometry.width)
    sc_dir, fname, _ = FolderNamingPolicy.resolve_offline_showcase_paths(
        first_sys or "mame",
        rom_stem,
        is_tate=is_tate,
        ext=ext,
    )
    return f"{sc_dir}/{fname}"


def evaluate_if_none_match_short_circuit(
    req: Any,
    domain: DomainType,
    raw_systems: Sequence[str] | None,
    raw_query: str,
    geometry: PanelGeometry,
    criteria: FilterCriteria,
) -> dict[str, Any] | None:
    """
    Return a `< 0.2 ms` `not_modified` response dict when the DMD's local MicroSD file signature
    (`if_none_match_sig`) already matches the resolved effective rendering signature.
    """
    known_sig = str(getattr(req, "if_none_match_sig", "") or "").strip().lower()
    if not known_sig:
        return None
    target_sig = compute_canonical_media_signature(geometry, criteria)
    if known_sig != target_sig.lower():
        return None
    return {
        "status": "not_modified",
        "up_to_date": True,
        "media_signature": target_sig,
        "render_signature": target_sig,
        "target_relpath": resolve_sync_target_relpath(domain, raw_systems, raw_query, geometry),
    }


class BatchExistingMediaIndex:
    """
    Indexes existing files and embedded `DMDMETA` signatures in the user's destination folder
    so Batch Scraper supports both classic resume (`override_existing=False`) and smart
    metadata-mismatch override (`override_existing=True`) across `.dmdz` and `.gif`.
    """

    def __init__(
        self,
        existing_relpaths: Sequence[str],
        existing_signatures: Sequence[tuple[str, str]],
        cross_format_showcase: bool,
    ) -> None:
        self._cross_fmt = bool(cross_format_showcase)
        self.exact_paths: set[str] = set()
        self._stem_to_relpath: dict[str, str] = {}
        self._exact_sigs: dict[str, str] = {}
        self._stem_sigs: dict[str, str] = {}

        for raw_p in existing_relpaths or ():
            norm_p = normalize_relpath_key(raw_p)
            if not norm_p:
                continue
            self.exact_paths.add(norm_p)
            stem = FolderNamingPolicy.strip_showcase_media_ext(norm_p)
            # Prefer `.dmdz` over `.gif` when both exist on disk
            prev = self._stem_to_relpath.get(stem)
            if prev is None or norm_p.endswith(".dmdz"):
                self._stem_to_relpath[stem] = norm_p

        for raw_p, raw_sig in existing_signatures or ():
            norm_p = normalize_relpath_key(raw_p)
            clean_sig = str(raw_sig or "").strip().lower()
            if not norm_p or not clean_sig:
                continue
            self.exact_paths.add(norm_p)
            self._exact_sigs[norm_p] = clean_sig
            stem = FolderNamingPolicy.strip_showcase_media_ext(norm_p)
            if stem not in self._stem_to_relpath or norm_p.endswith(".dmdz"):
                self._stem_to_relpath[stem] = norm_p
            if stem not in self._stem_sigs or norm_p.endswith(".dmdz"):
                self._stem_sigs[stem] = clean_sig

    def evaluate(
        self,
        target_relpath: str,
        override_existing: bool,
        target_sig: str,
    ) -> tuple[bool, str]:
        """
        Return `(should_skip, superseded_relpath)`:
        - `should_skip == True`: existing file satisfies policy -> skip (`0` scraper/CPU work).
        - `should_skip == False`: must scrape/encode; if `superseded_relpath` is non-empty,
          the client worker should remove that older sibling extension after writing the new file.
        """
        norm_target = normalize_relpath_key(target_relpath)
        stem = FolderNamingPolicy.strip_showcase_media_ext(norm_target)

        matched_existing = ""
        if norm_target in self.exact_paths:
            matched_existing = norm_target
        elif self._cross_fmt and stem in self._stem_to_relpath:
            matched_existing = self._stem_to_relpath[stem]

        if not matched_existing:
            return False, ""

        if not override_existing:
            return True, ""

        clean_target_sig = str(target_sig or "").strip().lower()
        existing_sig = self._exact_sigs.get(norm_target, "")
        if not existing_sig and self._cross_fmt and matched_existing == norm_target:
            existing_sig = self._stem_sigs.get(stem, "")

        if matched_existing == norm_target and existing_sig and existing_sig == clean_target_sig:
            return True, ""

        superseded = matched_existing if matched_existing != norm_target else ""
        return False, superseded
