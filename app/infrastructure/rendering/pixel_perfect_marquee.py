"""
Hexagonal Adapter delegating Pixel-Perfect LED Marquee Rendering to `dmd_gif_converter`
(`app/infrastructure/rendering/pixel_perfect_marquee.py`).

All LED image/video conversion lives in `dmd_gif_converter` (`src.engine.conversion.marquee_renderer`),
preserving the Single Source of Truth across CLI, desktop UI, and `dmd_media_showcase`.
"""

from __future__ import annotations

from dmd_gif_converter import (
    DmdMediaProcessor,
    MarqueeRenderConfig,
    choose_auto_marquee_mode,
    is_valid_marquee_binary,
    render_static_marquee_png_bytes,
)

from app.domain.ports.marquee_ports import (
    IMarqueeRendererPort,
    MarqueeRenderOptions,
    RenderedMarqueeAsset,
)

__all__ = [
    "PilMarqueeRendererAdapter",
    "choose_auto_marquee_mode",
    "is_valid_marquee_binary",
    "pil_marquee_renderer",
    "render_static_marquee_png_bytes",
]


class PilMarqueeRendererAdapter(IMarqueeRendererPort):
    """Thin hexagonal adapter delegating marquee conversion to `dmd_gif_converter.DmdMediaProcessor`."""

    def __init__(self, processor: DmdMediaProcessor | None = None) -> None:
        self._processor = processor or DmdMediaProcessor()

    def render_marquee(
        self,
        raw_image_bytes: bytes,
        options: MarqueeRenderOptions,
        prefer_scroll_for_poster: bool = False,
    ) -> RenderedMarqueeAsset:
        opts = options.normalized()
        cfg = MarqueeRenderConfig(
            width=opts.width,
            height=opts.height,
            strategy=opts.strategy,
            alpha_threshold=opts.alpha_threshold,
            remove_light_bg=opts.remove_light_bg,
            light_bg_threshold=opts.light_bg_threshold,
            trim_dark_threshold=opts.trim_dark_threshold,
            led_boost=opts.led_boost,
            sharpen=opts.sharpen,
            max_colors=opts.max_colors,
            dither=opts.dither,
            scroll_fps=opts.scroll_fps,
            hold_seconds=opts.hold_seconds,
            scroll_style=opts.scroll_style,
            max_gif_bytes=opts.max_gif_bytes,
        )
        res = self._processor.process_marquee(
            input_image=raw_image_bytes,
            config=cfg,
            prefer_scroll_for_poster=prefer_scroll_for_poster,
        )
        return RenderedMarqueeAsset(
            data=res.data,
            ext=res.ext,
            mode_used=res.mode_used,
            width=res.width,
            height=res.height,
            source_size=res.source_size,
            cropped_size=res.cropped_size,
            cropped_aspect=res.cropped_aspect,
            frame_count=res.frame_count,
            file_size_bytes=res.file_size_bytes,
            fill_ratio=res.fill_ratio,
            unique_colors=res.unique_colors,
            valid_catalog=res.valid_catalog,
            warnings=res.warnings,
        )


pil_marquee_renderer = PilMarqueeRendererAdapter()
