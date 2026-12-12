"""
Hexagonal Domain Ports for Pixel-Perfect LED Marquee Rendering, Brand Logos & Catalog Checks
(`app/domain/ports/marquee_ports.py`).

100% pure Python (zero PIL, HTTPX, or FastAPI imports).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

from app.domain.marquee_pack_specs import MarqueeFitStrategy, MarqueeTargetKind

ScrollStyle = Literal["pingpong", "loop"]


@dataclass(frozen=True)
class MarqueeRenderOptions:
    """Resolution-independent pixel-perfect LED marquee conversion parameters."""

    width: int = 128
    height: int = 32
    strategy: MarqueeFitStrategy = "auto"
    alpha_threshold: int = 96
    remove_light_bg: bool = True
    light_bg_threshold: int = 212
    trim_dark_threshold: int = 14
    led_boost: bool = True
    sharpen: bool = True
    max_colors: int = 64
    dither: bool = False
    scroll_fps: int = 18
    hold_seconds: float = 1.1
    scroll_style: ScrollStyle = "pingpong"
    max_gif_bytes: int = 220_000

    def normalized(self) -> "MarqueeRenderOptions":
        strat = str(self.strategy or "auto").strip().lower()
        if strat not in ("auto", "static_png", "scroll_v_gif", "scroll_h_gif"):
            strat = "auto"
        style = str(self.scroll_style or "pingpong").strip().lower()
        if style not in ("pingpong", "loop"):
            style = "pingpong"
        w = max(16, min(512, int(self.width or 128)))
        h = max(16, min(512, int(self.height or 32)))
        # Scale GIF size budget slightly for larger HD panels (e.g. 256x64)
        base_budget = int(self.max_gif_bytes or 220_000)
        area_scale = max(1.0, (w * h) / float(128 * 32))
        eff_budget = max(48_000, min(1_500_000, int(round(base_budget * min(4.0, area_scale)))))
        return MarqueeRenderOptions(
            width=w,
            height=h,
            strategy=strat,  # type: ignore[arg-type]
            alpha_threshold=max(1, min(245, int(self.alpha_threshold))),
            remove_light_bg=bool(self.remove_light_bg),
            light_bg_threshold=max(160, min(250, int(self.light_bg_threshold))),
            trim_dark_threshold=max(0, min(64, int(self.trim_dark_threshold))),
            led_boost=bool(self.led_boost),
            sharpen=bool(self.sharpen),
            max_colors=max(0, min(256, int(self.max_colors))),
            dither=bool(self.dither),
            scroll_fps=max(8, min(30, int(self.scroll_fps))),
            hold_seconds=max(0.2, min(3.0, float(self.hold_seconds))),
            scroll_style=style,  # type: ignore[arg-type]
            max_gif_bytes=eff_budget,
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self.normalized())


@dataclass(frozen=True)
class RenderedMarqueeAsset:
    """Binary pixel-perfect LED marquee result produced by `IMarqueeRendererPort`."""

    data: bytes
    ext: Literal["png", "gif"]
    mode_used: str
    width: int
    height: int
    source_size: Tuple[int, int]
    cropped_size: Tuple[int, int]
    cropped_aspect: float
    frame_count: int
    file_size_bytes: int
    fill_ratio: float
    unique_colors: int
    valid_catalog: bool
    warnings: Tuple[str, ...] = ()

    @property
    def media_type(self) -> str:
        return "image/gif" if self.ext == "gif" else "image/png"

    def metadata_dict(self) -> Dict[str, Any]:
        return {
            "ext": self.ext,
            "media_type": self.media_type,
            "mode_used": self.mode_used,
            "width": self.width,
            "height": self.height,
            "source_size": list(self.source_size),
            "cropped_size": list(self.cropped_size),
            "cropped_aspect": round(self.cropped_aspect, 2),
            "frame_count": self.frame_count,
            "file_size_bytes": self.file_size_bytes,
            "fill_ratio": round(self.fill_ratio, 3),
            "unique_colors": self.unique_colors,
            "valid_catalog": self.valid_catalog,
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class MarqueeArtworkCandidate:
    """Candidate source artwork URL for a game marquee, system logo, or arcade publisher logo."""

    url: str
    asset_type: str
    title: str
    source: str
    year: str = ""

    def to_dict(self) -> Dict[str, str]:
        return {
            "url": self.url,
            "asset_type": self.asset_type,
            "title": self.title,
            "source": self.source,
            "year": self.year,
        }


class IMarqueeRendererPort(ABC):
    """Outbound port converting raw PNG/JPG/WebP/GIF artwork into pixel-perfect LED marquees."""

    @abstractmethod
    def render_marquee(
        self,
        raw_image_bytes: bytes,
        options: MarqueeRenderOptions,
        prefer_scroll_for_poster: bool = False,
    ) -> RenderedMarqueeAsset:
        """Convert raw image bytes into a static non-interlaced PNG or scrolling GIF."""


class IBrandLogoSourcePort(ABC):
    """Outbound port searching & downloading official brand logos for systems and arcade publishers."""

    @abstractmethod
    async def search_brand_logos(
        self,
        slug: str,
        kind: MarqueeTargetKind,
        search_query: str = "",
        limit: int = 8,
    ) -> Tuple[List[MarqueeArtworkCandidate], Optional[str]]:
        """Return `(candidates, transient_error_message_or_none)`."""

    @abstractmethod
    async def download_image_bytes(
        self,
        url: str,
    ) -> Tuple[Optional[bytes], str, bool]:
        """Download raw artwork bytes, returning `(bytes_or_none, error_message, is_transient)`."""


class IPixelcadeCatalogPort(ABC):
    """Optional outbound port querying upstream `red77290/pixelcade/_catalog/` to skip existing items."""

    @abstractmethod
    async def has_existing_marquee(
        self,
        kind: MarqueeTargetKind,
        raw_system: str,
        stems: Sequence[str] = (),
    ) -> Optional[bool]:
        """Return `True` if already present in Pixelcade catalog, `False` if missing, `None` on network error."""
