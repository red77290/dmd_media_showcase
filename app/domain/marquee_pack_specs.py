"""
Pure Domain Specifications for Custom-Resolution Pixel-Perfect Marquee Packs
(`app/domain/marquee_pack_specs.py`).

100% pure Python (zero FastAPI, HTTP, Pillow, OpenCV, or filesystem I/O imports).
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Dict, List, Literal, Mapping, Optional, Sequence, Tuple

MarqueeFitStrategy = Literal["auto", "static_png", "scroll_v_gif", "scroll_h_gif"]
MarqueeTargetKind = Literal["game", "system", "publisher"]
IssueCategory = Literal["transient_error", "not_found", "abandoned"]

_UNSAFE_SEGMENT_RE = re.compile(r"[^a-z0-9_-]+")
_MULTI_UNDERSCORE_RE = re.compile(r"_+")
_TRANSIENT_HINTS: Tuple[str, ...] = (
    "429",
    "too many requests",
    "rate limit",
    "cooldown",
    "quota",
    "timeout",
    "timed out",
    "500",
    "502",
    "503",
    "504",
    "bad gateway",
    "service unavailable",
    "gateway timeout",
    "connection reset",
    "connection refused",
    "connection aborted",
    "network",
    "temporarily unavailable",
    "dns",
    "eof",
    "ssl",
    "http 5",
)

# Curated Recalbox / Batocera arcade publishers & manufacturers
KNOWN_ARCADE_PUBLISHERS: Tuple[Dict[str, str], ...] = (
    {"slug": "toaplan", "label": "Toaplan", "search": "Toaplan logo"},
    {"slug": "psikyo", "label": "Psikyo", "search": "Psikyo logo"},
    {"slug": "banpresto", "label": "Banpresto", "search": "Banpresto logo"},
    {"slug": "jaleco", "label": "Jaleco", "search": "Jaleco logo"},
    {"slug": "kaneko", "label": "Kaneko", "search": "Kaneko company logo"},
    {"slug": "nichibutsu", "label": "Nichibutsu", "search": "Nichibutsu logo"},
    {"slug": "raizing", "label": "Raizing / Eighting", "search": "Eighting Raizing logo"},
    {"slug": "seibu", "label": "Seibu Kaihatsu", "search": "Seibu Kaihatsu logo"},
    {"slug": "seta", "label": "SETA Corporation", "search": "Seta Corporation logo"},
    {"slug": "sunsoft", "label": "Sunsoft", "search": "Sunsoft logo"},
    {"slug": "acclaim", "label": "Acclaim Entertainment", "search": "Acclaim Entertainment logo"},
    {"slug": "atlus", "label": "Atlus", "search": "Atlus logo"},
    {"slug": "video_system", "label": "Video System", "search": "Video System company logo"},
    {"slug": "tecmo", "label": "Tecmo", "search": "Tecmo logo"},
    {"slug": "nmk", "label": "NMK", "search": "NMK video game company logo"},
    {"slug": "igs", "label": "IGS (International Games System)", "search": "International Games System IGS logo"},
    {"slug": "gaelco", "label": "Gaelco", "search": "Gaelco logo"},
    {"slug": "bally", "label": "Bally", "search": "Bally Manufacturing logo"},
    {"slug": "gottlieb", "label": "Gottlieb", "search": "Gottlieb pinball logo"},
    {"slug": "stern", "label": "Stern Electronics", "search": "Stern Electronics logo"},
    {"slug": "universal", "label": "Universal Entertainment", "search": "Universal Entertainment logo"},
    {"slug": "exidy", "label": "Exidy", "search": "Exidy logo"},
    {"slug": "cinematronics", "label": "Cinematronics", "search": "Cinematronics logo"},
    {"slug": "adk", "label": "ADK (Alpha Denshi)", "search": "ADK Corporation logo"},
    {"slug": "mitchell", "label": "Mitchell Corporation", "search": "Mitchell Corporation logo"},
    {"slug": "tad", "label": "TAD Corporation", "search": "TAD Corporation arcade logo"},
    {"slug": "capcom", "label": "Capcom", "search": "Capcom logo"},
    {"slug": "sega", "label": "SEGA", "search": "Sega logo"},
    {"slug": "snk", "label": "SNK", "search": "SNK logo"},
    {"slug": "konami", "label": "Konami", "search": "Konami logo"},
    {"slug": "namco", "label": "Namco", "search": "Namco logo"},
    {"slug": "taito", "label": "Taito", "search": "Taito logo"},
    {"slug": "irem", "label": "Irem", "search": "Irem logo"},
    {"slug": "dataeast", "label": "Data East", "search": "Data East logo"},
    {"slug": "midway", "label": "Midway", "search": "Midway Games logo"},
    {"slug": "cave", "label": "CAVE", "search": "Cave video game company logo"},
    {"slug": "technos", "label": "Technos Japan", "search": "Technos Japan logo"},
    {"slug": "atari", "label": "Atari", "search": "Atari logo"},
    {"slug": "nintendo", "label": "Nintendo", "search": "Nintendo logo"},
    {"slug": "williams", "label": "Williams Electronics", "search": "Williams Electronics logo"},
    {"slug": "sammy", "label": "Sammy", "search": "Sammy Corporation logo"},
    {"slug": "visco", "label": "Visco", "search": "Visco Corporation logo"},
)

KNOWN_SYSTEM_BRAND_QUERIES: Dict[str, Tuple[str, str]] = {
    "mame": ("MAME", "MAME emulator logo"),
    "fbneo": ("FinalBurn Neo", "FinalBurn Neo logo"),
    "neogeo": ("SNK Neo Geo", "Neo Geo logo"),
    "cps1": ("Capcom Play System 1", "Capcom Play System logo"),
    "cps2": ("Capcom Play System 2", "CP System II logo"),
    "cps3": ("Capcom Play System 3", "CP System III logo"),
    "naomi": ("Sega NAOMI", "Sega NAOMI logo"),
    "naomi2": ("Sega NAOMI 2", "Sega NAOMI 2 logo"),
    "atomiswave": ("Sammy Atomiswave", "Atomiswave logo"),
    "model2": ("Sega Model 2", "Sega Model 2 logo"),
    "model3": ("Sega Model 3", "Sega Model 3 logo"),
    "stv": ("Sega ST-V", "Sega Titan Video logo"),
    "daphne": ("Daphne Laserdisc", "Daphne arcade logo"),
    "nes": ("Nintendo NES", "Nintendo Entertainment System logo"),
    "famicom": ("Nintendo Famicom", "Famicom logo"),
    "fds": ("Famicom Disk System", "Famicom Disk System logo"),
    "snes": ("Super Nintendo", "Super Nintendo Entertainment System logo"),
    "sfc": ("Super Famicom", "Super Famicom logo"),
    "satellaview": ("Satellaview", "Satellaview logo"),
    "sufami": ("SuFami Turbo", "SuFami Turbo logo"),
    "n64": ("Nintendo 64", "Nintendo 64 logo"),
    "gc": ("Nintendo GameCube", "Nintendo GameCube logo"),
    "gamecube": ("Nintendo GameCube", "Nintendo GameCube logo"),
    "wii": ("Nintendo Wii", "Nintendo Wii logo"),
    "gb": ("Game Boy", "Game Boy logo"),
    "gbc": ("Game Boy Color", "Game Boy Color logo"),
    "gba": ("Game Boy Advance", "Game Boy Advance logo"),
    "nds": ("Nintendo DS", "Nintendo DS logo"),
    "virtualboy": ("Virtual Boy", "Virtual Boy logo"),
    "gw": ("Game & Watch", "Game & Watch logo"),
    "mastersystem": ("Sega Master System", "Sega Master System logo"),
    "megadrive": ("Sega Mega Drive", "Sega Mega Drive logo"),
    "genesis": ("Sega Genesis", "Sega Genesis logo"),
    "segacd": ("Sega CD / Mega-CD", "Sega CD logo"),
    "sega32x": ("Sega 32X", "Sega 32X logo"),
    "saturn": ("Sega Saturn", "Sega Saturn logo"),
    "dreamcast": ("Sega Dreamcast", "Dreamcast logo"),
    "gamegear": ("Sega Game Gear", "Game Gear logo"),
    "sg1000": ("Sega SG-1000", "SG-1000 logo"),
    "psx": ("Sony PlayStation", "PlayStation logo"),
    "ps2": ("Sony PlayStation 2", "PlayStation 2 logo"),
    "psp": ("Sony PSP", "PlayStation Portable logo"),
    "pcengine": ("NEC PC Engine", "PC Engine logo"),
    "pcenginecd": ("PC Engine CD", "PC Engine CD-ROM logo"),
    "supergrafx": ("NEC SuperGrafx", "SuperGrafx logo"),
    "pcfx": ("NEC PC-FX", "PC-FX logo"),
    "neogeocd": ("SNK Neo Geo CD", "Neo Geo CD logo"),
    "ngp": ("Neo Geo Pocket", "Neo Geo Pocket logo"),
    "ngpc": ("Neo Geo Pocket Color", "Neo Geo Pocket Color logo"),
    "wswan": ("Bandai WonderSwan", "WonderSwan logo"),
    "wswanc": ("Bandai WonderSwan Color", "WonderSwan Color logo"),
    "atari2600": ("Atari 2600", "Atari 2600 logo"),
    "atari5200": ("Atari 5200", "Atari 5200 logo"),
    "atari7800": ("Atari 7800", "Atari 7800 logo"),
    "atari800": ("Atari 800", "Atari 8-bit logo"),
    "atarist": ("Atari ST", "Atari ST logo"),
    "lynx": ("Atari Lynx", "Atari Lynx logo"),
    "atarilynx": ("Atari Lynx", "Atari Lynx logo"),
    "jaguar": ("Atari Jaguar", "Atari Jaguar logo"),
    "atarijaguar": ("Atari Jaguar", "Atari Jaguar logo"),
    "colecovision": ("ColecoVision", "ColecoVision logo"),
    "intellivision": ("Intellivision", "Intellivision logo"),
    "vectrex": ("Vectrex", "Vectrex logo"),
    "odyssey2": ("Odyssey 2 / Videopac", "Magnavox Odyssey 2 logo"),
    "3do": ("3DO Interactive Multiplayer", "3DO logo"),
    "cdi": ("Philips CD-i", "Philips CD-i logo"),
    "amiga500": ("Commodore Amiga 500", "Amiga logo"),
    "amiga1200": ("Commodore Amiga 1200", "Amiga 1200 logo"),
    "amigacd32": ("Amiga CD32", "Amiga CD32 logo"),
    "amiga": ("Commodore Amiga", "Amiga logo"),
    "c64": ("Commodore 64", "Commodore 64 logo"),
    "vic20": ("Commodore VIC-20", "Commodore VIC-20 logo"),
    "amstradcpc": ("Amstrad CPC", "Amstrad CPC logo"),
    "gx4000": ("Amstrad GX4000", "Amstrad GX4000 logo"),
    "msx": ("MSX", "MSX logo"),
    "msx1": ("MSX", "MSX logo"),
    "msx2": ("MSX2", "MSX2 logo"),
    "zxspectrum": ("Sinclair ZX Spectrum", "ZX Spectrum logo"),
    "zx81": ("Sinclair ZX81", "Sinclair ZX81 logo"),
    "thomson": ("Thomson MO5 / TO8", "Thomson computer logo"),
    "oricatmos": ("Oric Atmos", "Oric Atmos logo"),
    "x68000": ("Sharp X68000", "Sharp X68000 logo"),
    "pc88": ("NEC PC-8801", "PC-8801 logo"),
    "pc98": ("NEC PC-9801", "PC-9801 logo"),
    "fmtowns": ("Fujitsu FM Towns", "FM Towns logo"),
    "dos": ("MS-DOS", "MS-DOS logo"),
    "scummvm": ("ScummVM", "ScummVM logo"),
    "pico8": ("PICO-8", "PICO-8 logo"),
    "tic80": ("TIC-80", "TIC-80 logo"),
    "openbor": ("OpenBOR", "OpenBOR logo"),
    "channelf": ("Fairchild Channel F", "Fairchild Channel F logo"),
    "supervision": ("Watara Supervision", "Watara Supervision logo"),
    "apple2": ("Apple II", "Apple II logo"),
    "bbcmicro": ("BBC Micro", "BBC Micro logo"),
}

_PUBLISHER_LOOKUP: Dict[str, Dict[str, str]] = {
    row["slug"]: row for row in KNOWN_ARCADE_PUBLISHERS
}


@dataclass(frozen=True)
class MarqueePackOptions:
    """Configuration specific to custom-resolution pixel-perfect marquee pack jobs."""

    include_games: bool = True
    include_systems: bool = False
    include_publishers: bool = False
    fit_strategy: MarqueeFitStrategy = "auto"
    only_missing_from_pixelcade: bool = False
    preserve_recalbox_folders: bool = True
    publishers: Tuple[str, ...] = ()

    def normalized(self) -> "MarqueePackOptions":
        strat = str(self.fit_strategy or "auto").strip().lower()
        if strat not in ("auto", "static_png", "scroll_v_gif", "scroll_h_gif"):
            strat = "auto"
        inc_g = bool(self.include_games)
        inc_s = bool(self.include_systems)
        inc_p = bool(self.include_publishers)
        if not (inc_g or inc_s or inc_p):
            inc_g = True
        clean_pubs: List[str] = []
        seen: set[str] = set()
        for raw_p in self.publishers:
            slug = sanitize_recalbox_folder(raw_p)
            if slug and slug not in seen:
                seen.add(slug)
                clean_pubs.append(slug)
        return MarqueePackOptions(
            include_games=inc_g,
            include_systems=inc_s,
            include_publishers=inc_p,
            fit_strategy=strat,  # type: ignore[arg-type]
            only_missing_from_pixelcade=bool(self.only_missing_from_pixelcade),
            preserve_recalbox_folders=bool(self.preserve_recalbox_folders),
            publishers=tuple(clean_pubs),
        )

    def to_dict(self) -> Dict[str, object]:
        norm = self.normalized()
        return {
            "include_games": norm.include_games,
            "include_systems": norm.include_systems,
            "include_publishers": norm.include_publishers,
            "fit_strategy": norm.fit_strategy,
            "only_missing_from_pixelcade": norm.only_missing_from_pixelcade,
            "preserve_recalbox_folders": norm.preserve_recalbox_folders,
            "publishers": list(norm.publishers),
        }

    @classmethod
    def from_dict(cls, raw: Optional[Mapping[str, Any]]) -> "MarqueePackOptions":
        if not isinstance(raw, Mapping):
            return cls()
        pubs = raw.get("publishers")
        pub_tuple = tuple(str(p) for p in pubs) if isinstance(pubs, (list, tuple)) else ()
        return cls(
            include_games=bool(raw.get("include_games", True)),
            include_systems=bool(raw.get("include_systems", False)),
            include_publishers=bool(raw.get("include_publishers", False)),
            fit_strategy=str(raw.get("fit_strategy") or "auto"),  # type: ignore[arg-type]
            only_missing_from_pixelcade=bool(raw.get("only_missing_from_pixelcade", False)),
            preserve_recalbox_folders=bool(raw.get("preserve_recalbox_folders", True)),
            publishers=pub_tuple,
        ).normalized()


def sanitize_recalbox_folder(raw_system: str) -> str:
    """Sanitize a Recalbox/Batocera system or publisher folder name while preserving exact IDs."""
    txt = (raw_system or "").strip().lower()
    txt = txt.replace(" ", "_")
    txt = _UNSAFE_SEGMENT_RE.sub("_", txt)
    txt = _MULTI_UNDERSCORE_RE.sub("_", txt).strip("._- ")
    return txt


def parse_recalbox_conf_manufacturers(conf_text: str) -> List[str]:
    """
    Parse `emulationstation.arcade.manufacturers=...` from a Recalbox `recalbox.conf` file.
    Handles comma-separated manufacturer tokens and virtual `manufacturer\\<name>` prefixes.
    """
    if not conf_text:
        return []
    found: List[str] = []
    seen: set[str] = set()
    for raw_line in conf_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        if key.strip().lower() != "emulationstation.arcade.manufacturers":
            continue
        for token in val.split(","):
            item = token.strip()
            if "\\" in item:
                item = item.split("\\")[-1].strip()
            if "/" in item:
                item = item.split("/")[-1].strip()
            slug = sanitize_recalbox_folder(item)
            if slug and slug not in seen:
                seen.add(slug)
                found.append(slug)
    return found


def resolve_brand_label_and_query(slug: str, kind: MarqueeTargetKind = "system") -> Tuple[str, str]:
    """Return `(display_label, search_query)` for a system or arcade publisher slug."""
    norm = sanitize_recalbox_folder(slug)
    if kind == "publisher" and norm in _PUBLISHER_LOOKUP:
        row = _PUBLISHER_LOOKUP[norm]
        return row["label"], row["search"]
    if norm in KNOWN_SYSTEM_BRAND_QUERIES:
        return KNOWN_SYSTEM_BRAND_QUERIES[norm]
    if norm in _PUBLISHER_LOOKUP:
        row = _PUBLISHER_LOOKUP[norm]
        return row["label"], row["search"]
    pretty = norm.replace("_", " ").replace("-", " ").title() or slug
    suffix = "video game company logo" if kind == "publisher" else "video game console logo"
    return pretty, f"{pretty} {suffix}"


def classify_failure_category(reason: str, is_transient_hint: Optional[bool] = None) -> Literal["transient_error", "not_found"]:
    """Classify a batch scrape failure as retryable (`transient_error`) vs genuinely missing (`not_found`)."""
    if is_transient_hint is True:
        return "transient_error"
    low = (reason or "").strip().lower()
    if any(tok in low for tok in _TRANSIENT_HINTS):
        return "transient_error"
    return "not_found"


def build_marquee_pack_target(
    kind: MarqueeTargetKind,
    raw_system: str,
    rom_stem: str = "",
    ext: str = "png",
    fallback_folder: str = "",
    preserve_recalbox_folders: bool = True,
) -> Tuple[str, str]:
    """
    Build deterministic `(rel_dir, filename)` inside `pixelcade/` for zero-fallback local SD lookup:
    - Systems & publishers: `("pixelcade/console", "default-<slug>.<png|gif>")`
    - Games: `("pixelcade/<exact_recalbox_sys>", "<rom_stem>.<png|gif>")`
    """
    clean_ext = "gif" if str(ext or "png").strip().lower().lstrip(".") == "gif" else "png"
    if kind in ("system", "publisher"):
        slug = sanitize_recalbox_folder(raw_system) or "custom"
        return "pixelcade/console", f"default-{slug}.{clean_ext}"

    folder = (
        sanitize_recalbox_folder(raw_system)
        if preserve_recalbox_folders
        else sanitize_recalbox_folder(fallback_folder or raw_system)
    ) or "arcade"
    stem = (rom_stem or "game").strip() or "game"
    return f"pixelcade/{folder}", f"{stem}.{clean_ext}"


def build_default_publisher_catalog(extra_publishers: Sequence[str] = ()) -> List[Dict[str, str]]:
    """Return merged default + console-detected Recalbox arcade publisher metadata."""
    out: List[Dict[str, str]] = [dict(r) for r in KNOWN_ARCADE_PUBLISHERS]
    seen = {r["slug"] for r in out}
    for raw_p in extra_publishers:
        slug = sanitize_recalbox_folder(raw_p)
        if slug and slug not in seen:
            seen.add(slug)
            label, query = resolve_brand_label_and_query(slug, "publisher")
            out.append({"slug": slug, "label": label, "search": query})
    return out
