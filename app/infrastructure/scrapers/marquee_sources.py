"""
Brand Logo Source (Wikimedia Commons SVG->PNG) & Pixelcade Catalog Check Adapters
(`app/infrastructure/scrapers/marquee_sources.py`).

Implements `IBrandLogoSourcePort` and `IPixelcadeCatalogPort` using async `httpx`
with transient-vs-permanent error classification and bounded TTL caching.
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import time
from typing import Dict, FrozenSet, List, Optional, Sequence, Tuple

import httpx

from app.domain.marquee_pack_specs import (
    MarqueeTargetKind,
    resolve_brand_label_and_query,
    sanitize_recalbox_folder,
)
from app.domain.ports.marquee_ports import (
    IBrandLogoSourcePort,
    IPixelcadeCatalogPort,
    MarqueeArtworkCandidate,
)
from app.infrastructure.scrapers.http_utils import create_async_http_client

logger = logging.getLogger("dmd_showcase.marquee_sources")

USER_AGENT = "DmdMediaShowcase/1.3 (https://github.com/red77290/dmd_media_showcase)"
MAX_IMAGE_BYTES = 12 * 1024 * 1024
PIXELCADE_RAW_CATALOG_BASE = "https://raw.githubusercontent.com/red77290/pixelcade/master/_catalog"


def _rasterize_svg_bytes(svg_bytes: bytes, target_width: int = 512) -> Optional[bytes]:
    try:
        import cairosvg  # type: ignore

        return cairosvg.svg2png(bytestring=svg_bytes, output_width=target_width)
    except Exception:
        pass
    rsvg = shutil.which("rsvg-convert")
    if rsvg:
        try:
            proc = subprocess.run(
                [rsvg, "-w", str(target_width), "-f", "png"],
                input=svg_bytes,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=15,
            )
            if proc.returncode == 0 and proc.stdout.startswith(b"\x89PNG"):
                return proc.stdout
        except Exception:
            pass
    return None


RECALBOX_THEMES_API = "https://gitlab.com/api/v4/projects/recalbox%2Frecalbox-themes/repository/tree"
RECALBOX_THEMES_RAW_BASE = (
    "https://gitlab.com/recalbox/recalbox-themes/-/raw/master/themes/recalbox-next/data/arts/systems_logos"
)


class WikimediaBrandLogoAdapter(IBrandLogoSourcePort):
    """
    Discovers official system & Recalbox arcade publisher logos:
    1. Official Recalbox `recalbox-next` transparent PNG logos (`systems_logos/*.png` & `auto-arcade-*.png`)
    2. Wikimedia Commons official vector/PNG logos (server-rendered 512px PNG thumbnails).
    """

    _RECALBOX_TTL_S = 1800.0

    def __init__(self) -> None:
        self._recalbox_index: Dict[str, str] = {}
        self._recalbox_fetched_at: float = 0.0

    async def _get_recalbox_logo_index(self) -> Dict[str, str]:
        now = time.monotonic()
        if self._recalbox_index and (now - self._recalbox_fetched_at) < self._RECALBOX_TTL_S:
            return self._recalbox_index

        found: Dict[str, str] = {}
        try:
            async with create_async_http_client(timeout=10.0) as client:
                for page in (1, 2, 3):
                    resp = await client.get(
                        RECALBOX_THEMES_API,
                        params={
                            "path": "themes/recalbox-next/data/arts/systems_logos",
                            "per_page": "100",
                            "page": str(page),
                        },
                        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                    )
                    if resp.status_code != 200:
                        break
                    rows = resp.json()
                    if not isinstance(rows, list) or not rows:
                        break
                    for row in rows:
                        name = str((row or {}).get("name") or "")
                        if name.lower().endswith(".png"):
                            found[name[:-4].lower()] = name
                    if len(rows) < 100:
                        break
        except Exception as exc:
            logger.debug("Recalbox themes logo index fetch skipped: %s", exc)
            return self._recalbox_index

        if found:
            self._recalbox_index = found
            self._recalbox_fetched_at = now
        return self._recalbox_index

    def _match_recalbox_theme_logo(
        self,
        index: Dict[str, str],
        slug: str,
        kind: MarqueeTargetKind,
    ) -> Optional[MarqueeArtworkCandidate]:
        raw = re.sub(r"[^a-z0-9_-]+", "", (slug or "").strip().lower())
        if not raw:
            return None
        compact = raw.replace("_", "").replace("-", "")
        dashed = raw.replace("_", "-")
        keys: List[str] = []
        if kind == "publisher":
            keys.extend([f"auto-arcade-{raw}", f"auto-arcade-{dashed}", f"auto-arcade-{compact}", raw, dashed, compact])
        else:
            keys.extend([raw, dashed, compact, f"auto-arcade-{raw}", f"auto-arcade-{dashed}"])
        for k in keys:
            fname = index.get(k)
            if fname:
                return MarqueeArtworkCandidate(
                    url=f"{RECALBOX_THEMES_RAW_BASE}/{fname}",
                    asset_type="logo_png",
                    title=f"Recalbox Official ({fname})",
                    source="recalbox-themes",
                )
        return None

    async def search_brand_logos(
        self,
        slug: str,
        kind: MarqueeTargetKind,
        search_query: str = "",
        limit: int = 8,
    ) -> Tuple[List[MarqueeArtworkCandidate], Optional[str]]:
        recalbox_cands: List[MarqueeArtworkCandidate] = []
        if slug:
            idx = await self._get_recalbox_logo_index()
            matched = self._match_recalbox_theme_logo(idx, slug, kind)
            if matched is not None:
                recalbox_cands.append(matched)

        _label, default_q = resolve_brand_label_and_query(slug, kind)
        q = (search_query or default_q or slug).strip()
        if not q:
            return recalbox_cands[:limit], None

        params = {
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrsearch": q,
            "gsrlimit": str(max(4, min(16, limit * 2))),
            "prop": "imageinfo",
            "iiprop": "url|size|mime",
            "iiurlwidth": "512",
        }
        try:
            async with create_async_http_client(timeout=15.0) as client:
                resp = await client.get(
                    "https://commons.wikimedia.org/w/api.php",
                    params=params,
                    headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                )
            if resp.status_code in (429, 500, 502, 503, 504):
                if recalbox_cands:
                    return recalbox_cands[:limit], None
                return [], f"Wikimedia HTTP {resp.status_code} (temporary error)"
            if resp.status_code != 200:
                return recalbox_cands[:limit], None
            data = resp.json()
        except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError) as exc:
            if recalbox_cands:
                return recalbox_cands[:limit], None
            return [], f"Wikimedia network timeout: {exc}"
        except Exception as exc:
            logger.debug("Wikimedia search error for %s: %s", slug, exc)
            return recalbox_cands[:limit], None

        pages = (data.get("query") or {}).get("pages") or {}
        slug_tok = re.sub(r"[^a-z0-9]", "", (slug or "").lower())
        scored: List[Tuple[int, MarqueeArtworkCandidate]] = []

        for page in pages.values():
            if not isinstance(page, dict):
                continue
            title = str(page.get("title") or "")
            infos = page.get("imageinfo") or []
            if not infos or not isinstance(infos[0], dict):
                continue
            info = infos[0]
            mime = str(info.get("mime") or "").lower()
            if not any(m in mime for m in ("svg", "png", "webp", "jpeg")):
                continue
            img_url = str(info.get("thumburl") or info.get("url") or "").strip()
            if not img_url:
                continue

            tl = title.lower()
            score = 0
            if "svg" in mime or tl.endswith(".svg"):
                score += 45
            elif "png" in mime or tl.endswith(".png"):
                score += 30
            if "logo" in tl or "wordmark" in tl:
                score += 35
            if slug_tok and slug_tok in re.sub(r"[^a-z0-9]", "", tl):
                score += 25
            if any(
                bad in tl
                for bad in ("cabinet", "pcb", "photo", "building", "headquarters", "controller", "motherboard")
            ):
                score -= 40

            scored.append(
                (
                    score,
                    MarqueeArtworkCandidate(
                        url=img_url,
                        asset_type="logo_svg" if "svg" in mime else "logo_png",
                        title=title.replace("File:", ""),
                        source="wikimedia",
                    ),
                )
            )

        scored.sort(key=lambda pair: pair[0], reverse=True)
        merged = list(recalbox_cands) + [cand for _, cand in scored]
        return merged[:limit], None

    async def download_image_bytes(self, url: str) -> Tuple[Optional[bytes], str, bool]:
        clean_url = (url or "").strip()
        if not clean_url.lower().startswith(("http://", "https://")):
            return None, "URL must start with http:// or https://", False
        try:
            async with create_async_http_client(timeout=18.0) as client:
                resp = await client.get(
                    clean_url,
                    headers={"User-Agent": USER_AGENT, "Accept": "image/*,*/*;q=0.8"},
                    follow_redirects=True,
                )
            if resp.status_code in (429, 500, 502, 503, 504):
                return None, f"Image download HTTP {resp.status_code}", True
            if resp.status_code != 200:
                return None, f"Image download HTTP {resp.status_code}", False
            raw = resp.content
            if not raw:
                return None, "Empty image response", False
            if len(raw) > MAX_IMAGE_BYTES:
                return None, f"Image exceeds {MAX_IMAGE_BYTES // (1024 * 1024)} MB limit", False
            ctype = str(resp.headers.get("content-type") or "").lower()
            head = raw[:256].lstrip()
            if "svg" in ctype or clean_url.lower().endswith(".svg") or head.startswith((b"<svg", b"<?xml")):
                png = _rasterize_svg_bytes(raw)
                if png:
                    return png, "", False
                return None, "SVG received without rasterizer", False
            return raw, "", False
        except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError) as exc:
            return None, f"Image download network error: {exc}", True
        except Exception as exc:
            return None, str(exc), False


class GitHubPixelcadeCatalogAdapter(IPixelcadeCatalogPort):
    """Fetches & TTL-caches `red77290/pixelcade/_catalog/*.txt` manifests for optional missing-only filtering."""

    _TTL_S = 900.0

    def __init__(self, base_url: str = PIXELCADE_RAW_CATALOG_BASE) -> None:
        self._base_url = base_url.rstrip("/")
        self._cache: Dict[str, Tuple[float, FrozenSet[str]]] = {}

    async def _fetch_folder_stems(self, folder: str) -> Optional[FrozenSet[str]]:
        clean = sanitize_recalbox_folder(folder)
        if not clean:
            return frozenset()
        now = time.monotonic()
        cached = self._cache.get(clean)
        if cached is not None and (now - cached[0]) < self._TTL_S:
            return cached[1]
        url = f"{self._base_url}/{clean}.txt"
        try:
            async with create_async_http_client(timeout=10.0) as client:
                resp = await client.get(url, headers={"User-Agent": USER_AGENT})
            if resp.status_code == 404:
                stems: FrozenSet[str] = frozenset()
                self._cache[clean] = (now, stems)
                return stems
            if resp.status_code in (429, 500, 502, 503, 504):
                return None
            if resp.status_code != 200:
                return None
            out: set[str] = set()
            for line in resp.text.splitlines():
                ln = line.strip().lower()
                if not ln:
                    continue
                if ln.endswith((".png", ".gif")):
                    out.add(ln[:-4])
                out.add(ln)
            frozen = frozenset(out)
            self._cache[clean] = (now, frozen)
            return frozen
        except Exception:
            return None

    async def has_existing_marquee(
        self,
        kind: MarqueeTargetKind,
        raw_system: str,
        stems: Sequence[str] = (),
    ) -> Optional[bool]:
        folder = "console" if kind in ("system", "publisher") else sanitize_recalbox_folder(raw_system)
        catalog_stems = await self._fetch_folder_stems(folder)
        if catalog_stems is None:
            return None
        for st in stems:
            low = (st or "").strip().lower()
            if not low:
                continue
            if low in catalog_stems:
                return True
            if kind in ("system", "publisher") and f"default-{low}" in catalog_stems:
                return True
        return False


wikimedia_brand_logo_adapter = WikimediaBrandLogoAdapter()
github_pixelcade_catalog_adapter = GitHubPixelcadeCatalogAdapter()
