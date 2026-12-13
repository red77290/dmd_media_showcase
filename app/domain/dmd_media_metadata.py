"""
Pure Domain Embedded Media Metadata & Canonical Render Signature (`app/domain/dmd_media_metadata.py`).

100% pure Python (zero infrastructure, HTTP, Pillow, OpenCV, or filesystem imports).
Unifies deterministic render signatures (`12-hex` SHA-256) and zero-sidecar in-file binary metadata framing across:
- `.dmdz` (`DMDZ` v2 lossless 16-bit True-RGB565 streams via `DMDM` EOF trailer), and
- `.gif` (`GIF89a` `0x21 0xFE` Comment Extension right after the Global Color Table).
"""

from __future__ import annotations

import hashlib
import json
import struct
from dataclasses import dataclass
from typing import Any

from app.domain.entities import FilterCriteria, PanelGeometry
from app.domain.on_demand_cache_key import STREAM_PIPELINE_VERSION
from app.domain.style_specs import (
    normalize_card_layout_token,
    normalize_card_theme_token,
    normalize_scroll_speed_token,
)

DMDMETA_PREFIX = "DMDMETA:"
DMDMETA_PREFIX_BYTES = b"DMDMETA:"
DMDM_TRAILER_MAGIC = b"DMDM"
DMDM_TRAILER_READ_WINDOW = 384
GIF_HEADER_READ_WINDOW = 1024


def _normalize_color_boost_token(raw: object) -> str:
    if isinstance(raw, bool):
        return "auto" if raw else "cinema"
    txt = str(raw or "auto").strip().lower()
    if txt in ("", "true", "1", "yes", "on", "auto"):
        return "auto"
    if txt in ("false", "0", "no", "off", "none"):
        return "cinema"
    if txt in ("pixel_art", "anime", "cinema"):
        return txt
    return "auto"


def _normalize_video_mode_token(raw: object) -> str:
    txt = str(raw or "auto_action").strip().lower()
    if txt in ("auto_action", "panorama", "center_crop"):
        return txt
    return "auto_action"


def compute_canonical_media_signature(
    geometry: PanelGeometry,
    criteria: FilterCriteria,
) -> str:
    """
    Compute a deterministic `12-hex` SHA-256 signature over the effective visual output
    of a standalone Showcase sequence (shared 1:1 between Batch Scraper and FrontendSync streaming).
    """
    eff_card = bool(criteria.include_card_intro)
    eff_syn = bool(eff_card and criteria.include_synopsis)
    eff_any_pan = bool(
        criteria.jacket_panorama
        or criteria.marquee_panorama
        or int(criteria.snapshot_panorama_count or 0) > 0
    )
    eff_video = bool(criteria.include_video)
    norm_lang = str(criteria.lang or "fr").strip().lower() or "fr"
    norm_vtype = str(criteria.video_type or "any").strip().lower() or "any"
    if norm_vtype not in ("any", "opening", "ending", "pv", "trailer"):
        norm_vtype = "any"

    payload = {
        "w": int(geometry.width),
        "h": int(geometry.height),
        "lang": norm_lang,
        "card": eff_card,
        "layout": normalize_card_layout_token(criteria.card_layout) if eff_card else "-",
        "theme": normalize_card_theme_token(criteria.card_theme) if eff_card else "-",
        "font": str(criteria.card_font or "arcade_pixel").strip().lower() if eff_card else "-",
        "accent": (str(criteria.card_accent_color or "auto").strip().lower() or "auto") if eff_card else "-",
        "badge": bool(criteria.show_badge) if eff_card else False,
        "year": bool(criteria.show_year) if eff_card else False,
        "rating": bool(criteria.show_rating) if eff_card else False,
        "hold_s": round(float(criteria.card_hold_s or 0.9), 2) if eff_card else 0.0,
        "poster": bool(criteria.include_poster) if eff_card else False,
        "synopsis": eff_syn,
        "scroll": normalize_scroll_speed_token(criteria.text_scroll_speed) if eff_syn else "-",
        "jpan": bool(criteria.jacket_panorama),
        "mpan": bool(criteria.marquee_panorama),
        "snaps": max(0, min(5, int(criteria.snapshot_panorama_count or 0))),
        "pan_dur": round(float(criteria.panorama_duration_s or 4.0), 2) if eff_any_pan else 0.0,
        "video": eff_video,
        "vdur": round(float(criteria.video_max_duration_s or 8.0), 2) if eff_video else 0.0,
        "vmode": _normalize_video_mode_token(criteria.video_mode) if eff_video else "-",
        "vtype": norm_vtype if eff_video else "-",
        "fps": max(6, min(60, int(criteria.video_fps or 15))),
        "cboost": _normalize_color_boost_token(criteria.color_boost),
        "pipe": STREAM_PIPELINE_VERSION,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:12]


@dataclass(frozen=True)
class DmdMediaMetadata:
    """Compact self-describing metadata embedded inside `.dmdz` and `.gif` files (`<= 240 B`)."""

    sig: str
    w: int
    h: int
    lang: str = "fr"
    layout: str = "classic_split"
    theme: str = "tinted"
    card: int = 1
    poster: int = 1
    syn: int = 1
    jpan: int = 1
    mpan: int = 0
    snaps: int = 0
    video: int = 1
    vdur: float = 8.0
    fps: int = 15
    vmode: str = "auto_action"
    cboost: str = "auto"
    v: int = 1

    @classmethod
    def from_criteria(cls, geometry: PanelGeometry, criteria: FilterCriteria) -> DmdMediaMetadata:
        eff_card = bool(criteria.include_card_intro)
        sig = compute_canonical_media_signature(geometry, criteria)
        vdur_val = round(float(criteria.video_max_duration_s or 8.0), 1)
        if vdur_val.is_integer():
            vdur_out: float = int(vdur_val)
        else:
            vdur_out = vdur_val
        return cls(
            v=1,
            sig=sig,
            w=int(geometry.width),
            h=int(geometry.height),
            lang=(str(criteria.lang or "fr").strip().lower() or "fr")[:6],
            layout=str(criteria.card_layout or "classic_split").strip().lower()[:20],
            theme=str(criteria.card_theme or "tinted").strip().lower()[:18],
            card=1 if eff_card else 0,
            poster=1 if (eff_card and criteria.include_poster) else 0,
            syn=1 if (eff_card and criteria.include_synopsis) else 0,
            jpan=1 if criteria.jacket_panorama else 0,
            mpan=1 if criteria.marquee_panorama else 0,
            snaps=max(0, min(5, int(criteria.snapshot_panorama_count or 0))),
            video=1 if criteria.include_video else 0,
            vdur=vdur_out,
            fps=max(6, min(60, int(criteria.video_fps or 15))),
            vmode=_normalize_video_mode_token(criteria.video_mode)[:14],
            cboost=_normalize_color_boost_token(criteria.color_boost)[:12],
        )

    def to_compact_dict(self) -> dict[str, Any]:
        return {
            "v": int(self.v),
            "sig": str(self.sig),
            "w": int(self.w),
            "h": int(self.h),
            "lang": str(self.lang),
            "layout": str(self.layout),
            "theme": str(self.theme),
            "card": int(self.card),
            "poster": int(self.poster),
            "syn": int(self.syn),
            "jpan": int(self.jpan),
            "mpan": int(self.mpan),
            "snaps": int(self.snaps),
            "video": int(self.video),
            "vdur": self.vdur,
            "fps": int(self.fps),
            "vmode": str(self.vmode),
            "cboost": str(self.cboost),
        }

    def to_marker_string(self) -> str:
        body = json.dumps(self.to_compact_dict(), separators=(",", ":"), ensure_ascii=True)
        return f"{DMDMETA_PREFIX}{body}"

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> DmdMediaMetadata | None:
        sig = str(raw.get("sig") or "").strip().lower()
        if not sig:
            return None
        try:
            return cls(
                v=int(raw.get("v") or 1),
                sig=sig[:24],
                w=max(1, int(raw.get("w") or 128)),
                h=max(1, int(raw.get("h") or 32)),
                lang=str(raw.get("lang") or "fr"),
                layout=str(raw.get("layout") or "classic_split"),
                theme=str(raw.get("theme") or "tinted"),
                card=int(raw.get("card", 1)),
                poster=int(raw.get("poster", 1)),
                syn=int(raw.get("syn", 1)),
                jpan=int(raw.get("jpan", 1)),
                mpan=int(raw.get("mpan", 0)),
                snaps=int(raw.get("snaps", 0)),
                video=int(raw.get("video", 1)),
                vdur=float(raw.get("vdur", 8.0)),
                fps=int(raw.get("fps", 15)),
                vmode=str(raw.get("vmode") or "auto_action"),
                cboost=str(raw.get("cboost") or "auto"),
            )
        except (TypeError, ValueError):
            return None


def strip_dmdz_metadata_trailer(dmdz_bytes: bytes) -> bytes:
    """Remove any existing `DMDM` trailer from a `DMDZ` v2 byte buffer cleanly."""
    if len(dmdz_bytes) < 24 or dmdz_bytes[-4:] != DMDM_TRAILER_MAGIC:
        return dmdz_bytes
    (marker_len,) = struct.unpack_from("<H", dmdz_bytes, len(dmdz_bytes) - 6)
    trailer_total = 2 + marker_len + 2 + 4
    if marker_len <= 0 or marker_len > 1024 or trailer_total + 16 > len(dmdz_bytes):
        return dmdz_bytes
    start = len(dmdz_bytes) - trailer_total
    if dmdz_bytes[start : start + 2] != b"\x00\x00":
        return dmdz_bytes
    if not dmdz_bytes[start + 2 : start + 2 + len(DMDMETA_PREFIX_BYTES)].startswith(DMDMETA_PREFIX_BYTES):
        return dmdz_bytes
    return dmdz_bytes[:start]


def build_dmdz_metadata_trailer(meta: DmdMediaMetadata) -> bytes:
    """
    Build the backward-compatible `DMDM` EOF trailer appended after `total_frames`:
    `[u16 0x0000 sentinel] + "DMDMETA:{...}" + [u16 marker_len] + "DMDM"`.
    """
    marker = meta.to_marker_string().encode("ascii")
    return b"\x00\x00" + marker + struct.pack("<H", len(marker)) + DMDM_TRAILER_MAGIC


def append_dmdz_metadata_trailer(dmdz_bytes: bytes, meta: DmdMediaMetadata) -> bytes:
    """Idempotently attach `meta` as a `DMDM` trailer at the end of a `DMDZ` v2 buffer."""
    clean = strip_dmdz_metadata_trailer(dmdz_bytes)
    return clean + build_dmdz_metadata_trailer(meta)


def _gif_comment_insertion_offset(gif_bytes: bytes) -> int | None:
    if len(gif_bytes) < 14 or gif_bytes[:6] not in (b"GIF87a", b"GIF89a"):
        return None
    packed = gif_bytes[10]
    gct_bytes = (3 * (1 << ((packed & 0x07) + 1))) if (packed & 0x80) else 0
    off = 13 + gct_bytes
    return off if off < len(gif_bytes) else None


def inject_gif_metadata_comment(gif_bytes: bytes, meta: DmdMediaMetadata) -> bytes:
    """
    Embed `DMDMETA:{...}` as a standard `GIF89a Comment Extension` (`0x21 0xFE`) right after
    the Global Color Table (inside the first 1 KB for `O(1)` extraction without full-file scan).
    """
    off = _gif_comment_insertion_offset(gif_bytes)
    if off is None:
        return gif_bytes

    # Strip an existing DMDMETA comment block at `off` if present
    tail_off = off
    if tail_off + 4 < len(gif_bytes) and gif_bytes[tail_off : tail_off + 2] == b"\x21\xfe":
        cur = tail_off + 2
        collected = bytearray()
        valid_ext = False
        while cur < len(gif_bytes):
            sub_len = gif_bytes[cur]
            cur += 1
            if sub_len == 0:
                valid_ext = True
                break
            if cur + sub_len > len(gif_bytes):
                break
            collected.extend(gif_bytes[cur : cur + sub_len])
            cur += sub_len
        if valid_ext and collected.startswith(DMDMETA_PREFIX_BYTES):
            tail_off = cur

    marker = meta.to_marker_string().encode("ascii")
    ext = bytearray(b"\x21\xfe")
    pos = 0
    while pos < len(marker):
        chunk = marker[pos : pos + 254]
        ext.append(len(chunk))
        ext.extend(chunk)
        pos += len(chunk)
    ext.append(0)

    header_fixed = b"GIF89a" + gif_bytes[6:off]
    return header_fixed + bytes(ext) + gif_bytes[tail_off:]


def extract_metadata_from_bytes(buf: bytes) -> DmdMediaMetadata | None:
    """
    Extract `DmdMediaMetadata` in `O(1)` from either:
    - a `.dmdz` file or its final `<= 384`-byte tail (`DMDM` trailer), or
    - a `.gif` file or its initial `<= 1024`-byte header (`GIF89a 0x21 0xFE` comment).
    """
    if not buf:
        return None

    # 1. Fast O(1) check for `.dmdz` `DMDM` EOF trailer
    if len(buf) >= 12 and buf[-4:] == DMDM_TRAILER_MAGIC:
        (marker_len,) = struct.unpack_from("<H", buf, len(buf) - 6)
        start = len(buf) - 6 - marker_len
        if 0 < marker_len <= 1024 and start >= 0:
            candidate = buf[start : len(buf) - 6]
            if candidate.startswith(DMDMETA_PREFIX_BYTES):
                try:
                    raw_obj = json.loads(candidate[len(DMDMETA_PREFIX_BYTES) :].decode("utf-8"))
                    if isinstance(raw_obj, dict):
                        parsed = DmdMediaMetadata.from_dict(raw_obj)
                        if parsed is not None:
                            return parsed
                except Exception:
                    pass

    # 2. Substring scan for `"DMDMETA:{"` (handles `.gif` head slice or raw marker slices)
    idx = buf.find(DMDMETA_PREFIX_BYTES)
    if idx < 0:
        return None
    json_start = idx + len(DMDMETA_PREFIX_BYTES)
    json_end = buf.find(b"}", json_start)
    if json_end < 0 or (json_end - json_start) > 1024:
        return None
    try:
        raw_obj = json.loads(buf[json_start : json_end + 1].decode("utf-8"))
        if isinstance(raw_obj, dict):
            return DmdMediaMetadata.from_dict(raw_obj)
    except Exception:
        return None
    return None


def extract_render_sig_from_bytes(buf: bytes) -> str:
    """Return the `12-hex` `sig` embedded in `buf`, or `""` when no valid metadata exists."""
    meta = extract_metadata_from_bytes(buf)
    return meta.sig if meta is not None else ""
