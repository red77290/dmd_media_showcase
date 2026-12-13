"""
Pure Domain Recalbox / Batocera `gamelist.xml` Parser (`app/domain/gamelist_catalog.py`).

Extracts ROM stems, localized descriptions, release years, ratings, and system identifiers
from single or multi-system `gamelist.xml` files with zero external I/O or third-party XML deps.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Dict, List, Set, Tuple
import xml.etree.ElementTree as ET

from app.domain.batch_scraper_specs import FolderNamingPolicy
from app.domain.entities import MediaCandidate
from app.domain.style_specs import parse_hex_rgb
from app.domain.taxonomy.resolver import SYSTEM_RESOLVER, is_arcade_system, resolve_canonical_system
from app.domain.taxonomy.systems import RETRO_SYSTEM_CATALOG

_UNAMBIGUOUS_EXT_TO_SYSTEM: Dict[str, str] = {
    ".32x": "sega32x",
    ".sfc": "snes",
    ".smc": "snes",
    ".nes": "nes",
    ".fds": "nes",
    ".unf": "nes",
    ".md": "megadrive",
    ".gen": "megadrive",
    ".smd": "megadrive",
    ".sms": "mastersystem",
    ".gg": "gamegear",
    ".pce": "pcengine",
    ".sgx": "pcengine",
    ".gb": "gb",
    ".gbc": "gbc",
    ".gba": "gba",
    ".nds": "nds",
    ".n64": "n64",
    ".z64": "n64",
    ".v64": "n64",
    ".ndd": "n64",
    ".gdi": "dreamcast",
    ".a26": "atari2600",
    ".a52": "atari5200",
    ".a78": "atari7800",
    ".lnx": "lynx",
    ".j64": "jaguar",
    ".ws": "wonderswan",
    ".wsc": "wonderswancolor",
    ".ngp": "ngp",
    ".ngc": "ngpc",
    ".vec": "vectrex",
    ".col": "colecovision",
    ".int": "intellivision",
}

_ROM_KNOWN_EXTENSIONS: Set[str] = {
    ".zip",
    ".7z",
    ".rar",
    ".chd",
    ".cue",
    ".bin",
    ".iso",
    ".cso",
    ".pbp",
    ".sfc",
    ".smc",
    ".nes",
    ".fds",
    ".unf",
    ".md",
    ".gen",
    ".smd",
    ".sms",
    ".gg",
    ".32x",
    ".pce",
    ".sgx",
    ".gb",
    ".gbc",
    ".gba",
    ".nds",
    ".n64",
    ".z64",
    ".v64",
    ".ndd",
    ".cdi",
    ".gdi",
    ".m3u",
    ".dsk",
    ".adf",
    ".atr",
    ".a26",
    ".a52",
    ".a78",
    ".lnx",
    ".j64",
    ".ngp",
    ".ngc",
    ".ws",
    ".wsc",
    ".vec",
    ".col",
    ".int",
    ".rom",
    ".prg",
    ".tap",
    ".tzx",
}

_KNOWN_BIOS_STEMS: Set[str] = {
    "neogeo",
    "pgm",
    "skns",
    "naomi",
    "naomi2",
    "awbios",
    "hod2bios",
    "f355bios",
    "airlbios",
    "crysbios",
    "cpzn1",
    "cpzn2",
    "qsound",
    "qsound_hle",
    "ym2608",
    "cvs",
    "decocass",
    "playch10",
    "nss",
    "megatech",
    "megaplay",
    "stvbios",
}

_DOCTYPE_ENTITY_GUARD_RE = re.compile(r"<!ENTITY\b", re.IGNORECASE)
_GAMELIST_AFFIX_RE = re.compile(r"(?:^gamelist[\s._-]+|[\s._-]+gamelist$)", re.IGNORECASE)
_COPY_SUFFIX_RE = re.compile(r"\s*\(\d+\)$")
_GENERIC_GAMELIST_PATH_SEGMENTS: Set[str] = {
    ".",
    "..",
    "roms",
    "share",
    "recalbox",
    "batocera",
    "userdata",
    "retropie",
    "gamelist",
    "gamelists",
    "gamelist.xml",
}


@dataclass(frozen=True)
class GamelistGameEntry:
    """Normalized game entry parsed from a Recalbox / Batocera / EmulationStation `gamelist.xml`."""

    system: str
    rom_path: str
    rom_stem: str
    title: str
    synopsis: str = ""
    year: str = ""
    rating: str = ""
    genre: str = ""
    players: str = ""
    developer: str = ""
    publisher: str = ""
    hidden: bool = False
    raw_system: str = ""

    @property
    def recalbox_folder(self) -> str:
        return (self.raw_system or self.system or "arcade").strip().lower()

    def to_dict(self) -> dict[str, object]:
        return {
            "system": self.system,
            "raw_system": self.raw_system,
            "rom_path": self.rom_path,
            "rom_stem": self.rom_stem,
            "title": self.title,
            "synopsis": self.synopsis,
            "year": self.year,
            "rating": self.rating,
            "genre": self.genre,
            "players": self.players,
            "developer": self.developer,
            "publisher": self.publisher,
            "hidden": self.hidden,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "GamelistGameEntry":
        return cls(
            system=str(data.get("system") or ""),
            raw_system=str(data.get("raw_system") or ""),
            rom_path=str(data.get("rom_path") or ""),
            rom_stem=str(data.get("rom_stem") or ""),
            title=str(data.get("title") or ""),
            synopsis=str(data.get("synopsis") or ""),
            year=str(data.get("year") or ""),
            rating=str(data.get("rating") or ""),
            genre=str(data.get("genre") or ""),
            players=str(data.get("players") or ""),
            developer=str(data.get("developer") or ""),
            publisher=str(data.get("publisher") or ""),
            hidden=bool(data.get("hidden", False)),
        )


def extract_rom_stem(raw_path: str) -> str:
    """
    Extract the exact ROM filename stem from `<path>./Super Mario World (USA).zip</path>`
    or `<path>./cps2/ssf2t.zip</path>`, matching `ArcadeMatrix` `FrontendSyncEngine` resolution.
    """
    norm = (raw_path or "").replace("\\", "/").strip().rstrip("/")
    if not norm:
        return ""
    leaf = norm.split("/")[-1].strip()
    if not leaf or leaf in (".", ".."):
        return ""
    dot_idx = leaf.rfind(".")
    if dot_idx > 0:
        ext = leaf[dot_idx:].lower()
        if ext in _ROM_KNOWN_EXTENSIONS or (2 <= len(ext) <= 5 and ext[1:].isalnum()):
            leaf = leaf[:dot_idx]
    return FolderNamingPolicy.sanitize_filename_stem(leaf, max_len=92)


def infer_system_from_rom_extension(raw_path: str) -> str:
    """Return canonical system ID for unambiguous single-system ROM file extensions (e.g. `.32x`, `.sfc`)."""
    norm = (raw_path or "").replace("\\", "/").strip().rstrip("/")
    if not norm:
        return ""
    leaf = norm.split("/")[-1].strip().lower()
    dot_idx = leaf.rfind(".")
    if dot_idx <= 0:
        return ""
    return _UNAMBIGUOUS_EXT_TO_SYSTEM.get(leaf[dot_idx:], "")


def _clean_gamelist_segment(raw: str) -> str:
    """Strip `.xml`, browser copy suffixes (`(1)`), and leading/trailing `gamelist` affixes."""
    txt = (raw or "").strip()
    if not txt:
        return ""
    if txt.lower().endswith(".xml"):
        txt = txt[:-4].strip()
    txt = _COPY_SUFFIX_RE.sub("", txt).strip()
    while True:
        stripped = _GAMELIST_AFFIX_RE.sub("", txt).strip(" ._-")
        if stripped == txt:
            break
        txt = stripped
    if not txt or txt.lower() in _GENERIC_GAMELIST_PATH_SEGMENTS:
        return ""
    return txt


def infer_system_from_gamelist_context(
    system_hint: str = "",
    source_relpath: str = "",
    provider_system_text: str = "",
    first_rom_path: str = "",
) -> str:
    """Resolve canonical system slug from explicit hint, file path, XML header, or ROM extension."""
    for raw_cand in (system_hint, provider_system_text):
        cleaned = _clean_gamelist_segment(raw_cand) or (raw_cand or "").strip()
        if cleaned:
            resolved = resolve_canonical_system(cleaned)
            if resolved:
                return resolved

    candidates: List[str] = []
    for path_like, drop_leaf in ((source_relpath, False), (first_rom_path, True)):
        norm = (path_like or "").replace("\\", "/").strip("/")
        if not norm:
            continue
        raw_parts = [p for p in norm.split("/") if p]
        if drop_leaf:
            raw_parts = raw_parts[:-1]
        for seg in reversed(raw_parts):
            if seg.lower() in _GENERIC_GAMELIST_PATH_SEGMENTS:
                continue
            cleaned_seg = _clean_gamelist_segment(seg)
            if cleaned_seg:
                candidates.append(cleaned_seg)

    # Pass 1: prefer any segment matching a known canonical system in RETRO_SYSTEM_CATALOG
    for cand in candidates:
        exact = SYSTEM_RESOLVER.resolve_exact(cand)
        if exact:
            return exact

    # Pass 2: fallback to first cleaned non-generic candidate (supports custom unlisted systems)
    for cand in candidates:
        res = resolve_canonical_system(cand)
        if res:
            return res

    # Pass 3: unambiguous single-system ROM extension (e.g., `./Knuckles Chaotix.32x` -> `sega32x`)
    ext_sys = infer_system_from_rom_extension(first_rom_path)
    if ext_sys:
        return ext_sys

    fallback = (system_hint or provider_system_text or "mame").strip().lower()
    return resolve_canonical_system(fallback) or fallback or "mame"


def summarize_gamelist_systems(
    entries: List[GamelistGameEntry],
    is_tate: bool = False,
    lang: str = "en",
) -> List[Dict[str, object]]:
    """Build per-system summary rows (label, game count, target SD folders) for UI selection modal."""
    counts: Dict[str, int] = {}
    for entry in entries:
        sys_id = FolderNamingPolicy.resolve_showcase_system_folder(entry.system)
        counts[sys_id] = counts.get(sys_id, 0) + 1

    lang_key = (lang or "en").strip().lower()[:2]
    details: List[Dict[str, object]] = []
    for sys_id in sorted(counts.keys()):
        meta = RETRO_SYSTEM_CATALOG.get(sys_id) or {}
        labels = meta.get("labels") if isinstance(meta.get("labels"), dict) else {}
        label = str(labels.get(lang_key) or labels.get("en") or sys_id.upper())
        sc_dir, _, px_dir = FolderNamingPolicy.resolve_offline_showcase_paths(
            sys_id, "sample", is_tate=is_tate
        )
        details.append(
            {
                "system": sys_id,
                "label": label,
                "count": counts[sys_id],
                "target_dir": sc_dir,
                "pixelcade_dir": px_dir,
            }
        )
    return details


def _parse_es_release_year(raw_date: str) -> str:
    txt = (raw_date or "").strip()
    if len(txt) >= 4 and txt[:4].isdigit():
        yr = int(txt[:4])
        if 1970 <= yr <= 2035:
            return str(yr)
    m = re.search(r"\b(19[7-9]\d|20[0-3]\d)\b", txt)
    return m.group(1) if m else ""


def _parse_es_rating(raw_rating: str) -> str:
    txt = (raw_rating or "").strip()
    if not txt:
        return ""
    try:
        val = float(txt)
    except ValueError:
        return ""
    if val <= 0.0:
        return ""
    # EmulationStation / Recalbox stores ratings on `[0.0 .. 1.0]`; convert to `[0.0 .. 10.0]`
    scaled = val * 10.0 if val <= 1.0 else min(10.0, val)
    return f"{scaled:.1f}"


def _child_text(elem: ET.Element, tag: str) -> str:
    node = elem.find(tag)
    if node is None or node.text is None:
        return ""
    return node.text.strip()


def is_bios_entry(rom_stem: str, title: str) -> bool:
    stem_low = (rom_stem or "").strip().lower()
    title_low = (title or "").strip().lower()
    if stem_low in _KNOWN_BIOS_STEMS:
        return True
    if "[bios]" in title_low or "(bios)" in title_low or title_low.startswith("bios "):
        return True
    return False


def parse_recalbox_gamelist_xml(
    xml_content: str,
    system_hint: str = "",
    source_relpath: str = "",
    skip_hidden: bool = True,
    skip_bios: bool = True,
) -> List[GamelistGameEntry]:
    """
    Parse a Recalbox / Batocera `gamelist.xml` string into deduplicated `GamelistGameEntry` items.
    Rejects XML entity expansion (`<!ENTITY`) for security.
    """
    if not xml_content or not xml_content.strip():
        return []
    if _DOCTYPE_ENTITY_GUARD_RE.search(xml_content):
        raise ValueError("Disallowed XML entity declaration in gamelist.xml")

    cleaned_xml = xml_content.lstrip("\ufeff").strip()
    root = ET.fromstring(cleaned_xml)

    provider_sys = ""
    prov_node = root.find("provider")
    if prov_node is not None:
        provider_sys = _child_text(prov_node, "System") or _child_text(prov_node, "system")

    game_nodes = list(root.findall("game"))
    sample_path = _child_text(game_nodes[0], "path") if game_nodes else ""
    if sample_path and not infer_system_from_rom_extension(sample_path):
        for probe in game_nodes[1:25]:
            cand_path = _child_text(probe, "path")
            if infer_system_from_rom_extension(cand_path):
                sample_path = cand_path
                break
    resolved_sys = infer_system_from_gamelist_context(
        system_hint=system_hint,
        source_relpath=source_relpath,
        provider_system_text=provider_sys,
        first_rom_path=sample_path,
    )
    raw_dir_seg = ""
    norm_src = (source_relpath or "").replace("\\", "/").strip("/")
    if norm_src:
        seg_parts = [p for p in norm_src.split("/") if p]
        if len(seg_parts) >= 2 and seg_parts[-1].lower().endswith(".xml"):
            cand_raw = _clean_gamelist_segment(seg_parts[-2])
            if cand_raw:
                raw_dir_seg = cand_raw.lower()

    entries: List[GamelistGameEntry] = []
    seen_keys: Set[Tuple[str, str]] = set()

    for gnode in game_nodes:
        raw_path = _child_text(gnode, "path")
        rom_stem = extract_rom_stem(raw_path)
        if not rom_stem:
            continue

        hidden_txt = _child_text(gnode, "hidden").lower()
        is_hidden = hidden_txt in ("true", "1", "yes")
        if skip_hidden and is_hidden:
            continue

        raw_title = _child_text(gnode, "name") or rom_stem
        if skip_bios and is_bios_entry(rom_stem, raw_title):
            continue

        # Support multi-system collections where `<path>` embeds `/roms/<sys>/<rom>.zip`
        item_sys = infer_system_from_gamelist_context(
            system_hint=system_hint or resolved_sys,
            source_relpath="",
            provider_system_text="",
            first_rom_path=raw_path,
        )
        if not system_hint and "/" in raw_path.replace("\\", "/").lstrip("./"):
            sub_sys = infer_system_from_gamelist_context(first_rom_path=raw_path)
            if sub_sys and sub_sys != "mame":
                item_sys = sub_sys

        dedup_key = (item_sys.lower(), rom_stem.lower())
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)

        entries.append(
            GamelistGameEntry(
                system=item_sys,
                raw_system=raw_dir_seg or item_sys,
                rom_path=raw_path,
                rom_stem=rom_stem,
                title=raw_title,
                synopsis=_child_text(gnode, "desc"),
                year=_parse_es_release_year(_child_text(gnode, "releasedate")),
                rating=_parse_es_rating(_child_text(gnode, "rating")),
                genre=_child_text(gnode, "genre"),
                players=_child_text(gnode, "players"),
                developer=_child_text(gnode, "developer"),
                publisher=_child_text(gnode, "publisher"),
                hidden=is_hidden,
            )
        )

    return entries


_NOINTRO_TAGS_RE = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
_TRAILING_ARTICLE_RE = re.compile(r"^(.+),\s*(The|A|An)$", re.IGNORECASE)


def clean_gamelist_search_title(raw: str) -> str:
    """Strip No-Intro/Redump tags `(Europe)`, `(USA)`, `[!]`, `~ Alt`, and normalize `, The`."""
    txt = (raw or "").strip()
    if not txt:
        return ""
    if " ~ " in txt:
        txt = txt.split(" ~ ", 1)[0].strip()
    txt = _NOINTRO_TAGS_RE.sub("", txt).strip()
    txt = txt.replace("_", " ").strip(" -–—:.")
    m = _TRAILING_ARTICLE_RE.match(txt)
    if m:
        txt = f"{m.group(2)} {m.group(1)}".strip()
    return " ".join(txt.split())


def build_ordered_game_search_queries(
    rom_stem: str,
    title: str,
    canonical_system: str,
) -> List[str]:
    """Return ordered, deduplicated search queries optimized for arcade vs home-console titles."""
    clean_title = clean_gamelist_search_title(title)
    clean_rom = clean_gamelist_search_title(rom_stem)
    raw_order = (
        [rom_stem, clean_title, clean_rom, title]
        if canonical_system and is_arcade_system(canonical_system)
        else [clean_title, clean_rom, title, rom_stem]
    )
    queries: List[str] = []
    seen: Set[str] = set()
    for q in raw_order:
        q_s = (q or "").strip()
        q_low = q_s.lower()
        if q_s and q_low not in seen:
            seen.add(q_low)
            queries.append(q_s)
    return queries


def build_gamelist_search_queries(entry: GamelistGameEntry, canonical_system: str) -> List[str]:
    """Return ordered, deduplicated search queries optimized for arcade vs home-console gamelists."""
    return build_ordered_game_search_queries(entry.rom_stem, entry.title, canonical_system)


def _system_display_label(canonical_system: str) -> str:
    if not canonical_system:
        return ""
    meta = RETRO_SYSTEM_CATALOG.get(canonical_system) or {}
    labels = meta.get("labels") if isinstance(meta.get("labels"), dict) else {}
    return str(labels.get("en") or meta.get("badge") or canonical_system.upper())


def build_game_youtube_fallback_query(
    title: str,
    canonical_system: str = "",
    badge: str = "",
) -> str:
    """Build a deterministic `ytsearch1:` gameplay fallback query for a retro game candidate."""
    q_title = clean_gamelist_search_title(title) or (title or "").strip()
    if not q_title:
        return ""
    raw_sys_lbl = _system_display_label(canonical_system) if canonical_system else (badge or "").strip()
    sys_lbl = clean_gamelist_search_title(raw_sys_lbl) or raw_sys_lbl
    parts = [p for p in (q_title, sys_lbl, "gameplay") if p]
    return f"ytsearch1:{' '.join(parts)}"


def apply_canonical_system_identity(
    cand: MediaCandidate,
    canonical_system: str,
) -> MediaCandidate:
    """Enforce the target retro system badge, accent color, palette, and `extra_meta['system']`."""
    if not canonical_system:
        return cand
    smeta = RETRO_SYSTEM_CATALOG.get(canonical_system) or {}
    if smeta.get("badge"):
        cand.badge = str(smeta["badge"])
    if smeta.get("color"):
        cand.badge_color = str(smeta["color"])
    if smeta.get("palette"):
        cand.theme_palette = tuple(smeta["palette"])  # type: ignore[assignment]
    cand.extra_meta = {
        **(cand.extra_meta or {}),
        "system": canonical_system,
    }
    return cand


def ensure_game_candidate_video_fallback(
    cand: MediaCandidate,
    canonical_system: str = "",
    fallback_title: str = "",
) -> MediaCandidate:
    """Populate a `ytsearch1:` gameplay lookup when a game candidate has no video or YouTube URL."""
    if cand.domain != "games":
        return cand
    if not (cand.video_url or "").strip() and not (cand.youtube_url or "").strip():
        cand_sys = canonical_system or str((cand.extra_meta or {}).get("system") or "").strip().lower()
        yt_q = build_game_youtube_fallback_query(
            cand.title or fallback_title,
            canonical_system=cand_sys,
            badge=cand.badge,
        )
        if yt_q:
            cand.youtube_url = yt_q
    return cand


def apply_gamelist_candidate_overrides(
    cand: MediaCandidate,
    entry: GamelistGameEntry,
    canonical_system: str,
) -> MediaCandidate:
    """Preserve curated Recalbox metadata, enforce target system badge/color, and guarantee video search."""
    if entry.synopsis and len(entry.synopsis.strip()) >= 12:
        cand.synopsis = entry.synopsis.strip()
    if entry.year and not cand.year:
        cand.year = entry.year
    if entry.rating and not cand.rating:
        cand.rating = entry.rating
    if entry.title:
        cand.title = clean_gamelist_search_title(entry.title) or entry.title
    apply_canonical_system_identity(cand, canonical_system)
    ensure_game_candidate_video_fallback(
        cand,
        canonical_system=canonical_system,
        fallback_title=entry.title or entry.rom_stem,
    )
    cand.extra_meta = {
        **(cand.extra_meta or {}),
        "system": canonical_system,
        "rom_stem": entry.rom_stem,
        "genre": entry.genre or (cand.extra_meta or {}).get("genre") or "",
    }
    return cand


def build_gamelist_fallback_candidate(
    entry: GamelistGameEntry,
    canonical_system: str,
    lang: str,
) -> MediaCandidate:
    """Create a canonical-styled fallback candidate with YouTube gameplay lookup when scrapers miss."""
    smeta = RETRO_SYSTEM_CATALOG.get(canonical_system) or {}
    badge_hex = str(smeta.get("color") or "#1E88E5")
    badge_txt = str(smeta.get("badge") or canonical_system.upper()[:12])
    palette = tuple(smeta["palette"]) if smeta.get("palette") else parse_hex_rgb(badge_hex)
    clean_title = clean_gamelist_search_title(entry.title or entry.rom_stem) or entry.title or entry.rom_stem
    yt_query = f"ytsearch1:{clean_title} {_system_display_label(canonical_system)} gameplay"
    return MediaCandidate(
        id=f"gamelist_{canonical_system}_{entry.rom_stem}",
        domain="games",
        title=clean_title,
        year=entry.year or "",
        badge=badge_txt,
        badge_color=badge_hex,
        subtitle=entry.genre or entry.publisher or entry.developer,
        rating=entry.rating or "",
        synopsis=entry.synopsis or "",
        lang=lang or "fr",
        youtube_url=yt_query,
        source_id="gamelist_local",
        theme_palette=palette,  # type: ignore[arg-type]
        extra_meta={
            "system": canonical_system,
            "rom_stem": entry.rom_stem,
            "genre": entry.genre,
        },
    )

