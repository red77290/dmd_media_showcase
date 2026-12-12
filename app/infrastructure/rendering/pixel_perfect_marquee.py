"""
Pixel-Perfect Multi-Resolution LED Marquee Renderer (`app/infrastructure/rendering/pixel_perfect_marquee.py`).

Implements `IMarqueeRendererPort` for arbitrary HUB75 panel dimensions (`16..512` W × H, YOKO & TATE):
- Hard alpha decontamination onto `#000000` (eliminates gray LED edge halos)
- Smart edge flood-fill light-background removal for opaque studio logos
- Tight auto-trim of black margins
- Crisp LED polish (unsharp mask, saturation/contrast boost, dark-noise crush to `#000000`)
- Adaptive aspect-aware mode selection: static non-interlaced `.png` (`interlace == 0`, `> 100 B`)
  or smooth global-palette vertical/horizontal scrolling `.gif` (`GIF89a`).
"""

from __future__ import annotations

from collections import deque
import io
import struct
from typing import List, Optional, Tuple

from PIL import Image, ImageEnhance, ImageFilter

from app.domain.ports.marquee_ports import (
    IMarqueeRendererPort,
    MarqueeRenderOptions,
    RenderedMarqueeAsset,
)

MAX_CATALOG_DIM = 512
MIN_CATALOG_BYTES = 100


def is_valid_marquee_binary(raw_bytes: bytes, ext: str) -> bool:
    """Validate raw PNG/GIF bytes against Pixelcade/ESP32 binary rules (`>100 B`, `<=512x512`, `interlace==0`)."""
    if not raw_bytes or len(raw_bytes) <= MIN_CATALOG_BYTES:
        return False
    e = ext.lower().lstrip(".")
    if e == "png":
        if len(raw_bytes) < 29 or raw_bytes[:8] != b"\x89PNG\r\n\x1a\n":
            return False
        w, h, _bd, _ct, _comp, _filt, interlace = struct.unpack(">IIBBBBB", raw_bytes[16:29])
        return 1 <= w <= MAX_CATALOG_DIM and 1 <= h <= MAX_CATALOG_DIM and interlace == 0
    if e == "gif":
        if len(raw_bytes) < 10 or raw_bytes[:6] not in (b"GIF87a", b"GIF89a"):
            return False
        w, h = struct.unpack("<HH", raw_bytes[6:10])
        return 1 <= w <= MAX_CATALOG_DIM and 1 <= h <= MAX_CATALOG_DIM
    return False


def _has_meaningful_transparency(rgba: Image.Image) -> bool:
    alpha = rgba.getchannel("A")
    lo, hi = alpha.getextrema()
    return lo < 240 and hi > 20


def _flood_remove_light_background(rgb: Image.Image, threshold: int) -> Image.Image:
    """Flood-fill uniform bright/white outer backgrounds to pure `#000000` without touching interior whites."""
    work = rgb.copy()
    w, h = work.size
    if w > 512 or h > 512:
        work.thumbnail((512, 512), Image.Resampling.LANCZOS)
        w, h = work.size
    px = work.load()

    def _is_light(r: int, g: int, b: int) -> bool:
        lum = (r * 77 + g * 150 + b * 29) >> 8
        spread = max(r, g, b) - min(r, g, b)
        return lum >= threshold and spread <= 36

    border_pts: List[Tuple[int, int]] = []
    for x in range(w):
        border_pts.append((x, 0))
        border_pts.append((x, h - 1))
    for y in range(1, h - 1):
        border_pts.append((0, y))
        border_pts.append((w - 1, y))

    light_border = [pt for pt in border_pts if _is_light(*px[pt[0], pt[1]])]
    if len(light_border) < int(len(border_pts) * 0.68):
        return rgb

    visited = bytearray(w * h)
    q: deque[Tuple[int, int]] = deque()
    for bx, by in light_border:
        idx = by * w + bx
        if not visited[idx]:
            visited[idx] = 1
            q.append((bx, by))

    while q:
        cx, cy = q.popleft()
        px[cx, cy] = (0, 0, 0)
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < w and 0 <= ny < h:
                nidx = ny * w + nx
                if not visited[nidx]:
                    r, g, b = px[nx, ny]
                    if _is_light(r, g, b):
                        visited[nidx] = 1
                        q.append((nx, ny))
    return work


def _rescue_dark_ink_on_transparent(rgba: Image.Image, alpha_threshold: int) -> Image.Image:
    """
    Invert predominantly black/dark-neutral foreground ink on transparent backgrounds
    (such as official Wikipedia/Recalbox SVGs designed for white pages) into crisp bright LED white,
    while preserving any colored accents (e.g. Acclaim's rainbow swoosh or red/gold emblems).
    """
    data = list(rgba.getdata())
    opaque = 0
    dark_neutral = 0
    bright = 0
    for r, g, b, a in data:
        if a < alpha_threshold:
            continue
        opaque += 1
        lum = (r * 77 + g * 150 + b * 29) >> 8
        spread = max(r, g, b) - min(r, g, b)
        if lum < 68 and spread <= 40:
            dark_neutral += 1
        elif lum >= 120 or spread > 60:
            bright += 1

    if opaque == 0 or (dark_neutral / opaque) < 0.35 or (bright / opaque) > 0.55:
        return rgba

    out_px = []
    for r, g, b, a in data:
        if a >= alpha_threshold:
            lum = (r * 77 + g * 150 + b * 29) >> 8
            spread = max(r, g, b) - min(r, g, b)
            if lum < 78 and spread <= 45:
                v = max(232, 255 - lum)
                out_px.append((v, v, v, a))
                continue
        out_px.append((r, g, b, a))

    rescued = Image.new("RGBA", rgba.size)
    rescued.putdata(out_px)
    return rescued


def _clean_and_trim_source(src_img: Image.Image, opts: MarqueeRenderOptions) -> Image.Image:
    """Flatten transparency onto pure `#000000`, rescue black-on-transparent logos, and auto-trim."""
    if getattr(src_img, "is_animated", False):
        src_img.seek(0)

    rgba = src_img.convert("RGBA")
    if _has_meaningful_transparency(rgba):
        w, h = rgba.size
        max_src = max(640, max(opts.width, opts.height) * 4)
        if w > max_src or h > max_src:
            rgba.thumbnail((max_src, max_src), Image.Resampling.LANCZOS)
            w, h = rgba.size
        rgba = _rescue_dark_ink_on_transparent(rgba, opts.alpha_threshold)
        r_ch, g_ch, b_ch, a_ch = rgba.split()
        thr = opts.alpha_threshold
        hi_band = min(255, thr + 48)
        span = max(1, hi_band - thr)
        a_lut = [0 if v < thr else (255 if v >= hi_band else int(((v - thr) * 255) / span)) for v in range(256)]
        clean_a = a_ch.point(a_lut)
        bg = Image.new("RGBA", (w, h), (0, 0, 0, 255))
        fg = Image.merge("RGBA", (r_ch, g_ch, b_ch, clean_a))
        bg.alpha_composite(fg)
        rgb = bg.convert("RGB")
    else:
        rgb = rgba.convert("RGB")
        if opts.remove_light_bg:
            rgb = _flood_remove_light_background(rgb, opts.light_bg_threshold)

    thr_dark = opts.trim_dark_threshold
    r_c, g_c, b_c = rgb.split()
    mask_lut = [255 if v > thr_dark else 0 for v in range(256)]
    mask = Image.new("L", rgb.size, 0)
    mask.paste(255, mask=r_c.point(mask_lut))
    mask.paste(255, mask=g_c.point(mask_lut))
    mask.paste(255, mask=b_c.point(mask_lut))
    bbox = mask.getbbox()
    if bbox:
        x0, y0, x1, y1 = bbox
        if (x1 - x0) >= 8 and (y1 - y0) >= 8:
            rgb = rgb.crop((x0, y0, x1, y1))
    return rgb


def _apply_led_polish(img_rgb: Image.Image, opts: MarqueeRenderOptions) -> Image.Image:
    out = img_rgb
    if opts.sharpen:
        out = out.filter(ImageFilter.UnsharpMask(radius=0.8, percent=115, threshold=3))
    if opts.led_boost:
        out = ImageEnhance.Color(out).enhance(1.18)
        out = ImageEnhance.Contrast(out).enhance(1.10)
    crush = opts.trim_dark_threshold
    if crush > 0:
        lut = [0 if v < crush else v for v in range(256)] * 3
        out = out.point(lut)
    return out


def _choose_resampling(src_size: Tuple[int, int], dst_size: Tuple[int, int]) -> Image.Resampling:
    if src_size[0] <= 320 and src_size[1] <= 240 and dst_size[0] < src_size[0]:
        return Image.Resampling.BOX
    return Image.Resampling.LANCZOS


def _measure_quality(img_rgb: Image.Image, dark_thr: int = 14) -> Tuple[float, int]:
    w, h = img_rgb.size
    total = max(1, w * h)
    colors = img_rgb.getcolors(maxcolors=65536)
    if colors is None:
        return 0.5, 4096
    lit = sum(cnt for cnt, (r, g, b) in colors if r > dark_thr or g > dark_thr or b > dark_thr)
    return lit / float(total), len(colors)


def _encode_static_png(rgb_crop: Image.Image, opts: MarqueeRenderOptions) -> Tuple[bytes, Image.Image]:
    tw, th = opts.width, opts.height
    cw, ch = rgb_crop.size
    scale = min(float(tw) / float(cw), float(th) / float(ch))
    nw = max(1, min(tw, int(round(cw * scale))))
    nh = max(1, min(th, int(round(ch * scale))))
    resamp = _choose_resampling((cw, ch), (nw, nh))
    resized = rgb_crop.resize((nw, nh), resamp)
    polished = _apply_led_polish(resized, opts)

    canvas = Image.new("RGB", (tw, th), (0, 0, 0))
    canvas.paste(polished, ((tw - nw) // 2, (th - nh) // 2))

    buf = io.BytesIO()
    if 4 <= opts.max_colors <= 255:
        dither_flag = Image.Dither.FLOYDSTEINBERG if opts.dither else Image.Dither.NONE
        pal = canvas.quantize(colors=opts.max_colors, method=Image.Quantize.MEDIANCUT, dither=dither_flag)
        pal.save(buf, format="PNG", optimize=True)
        final_rgb = pal.convert("RGB")
        if len(buf.getvalue()) <= MIN_CATALOG_BYTES:
            buf = io.BytesIO()
            final_rgb.save(buf, format="PNG", compress_level=1)
    else:
        canvas.save(buf, format="PNG", optimize=True)
        final_rgb = canvas
        if len(buf.getvalue()) <= MIN_CATALOG_BYTES:
            buf = io.BytesIO()
            final_rgb.save(buf, format="PNG", compress_level=1)
    return buf.getvalue(), final_rgb


def _build_scroll_frames(
    strip_rgb: Image.Image,
    axis: str,
    opts: MarqueeRenderOptions,
    step_px: int,
) -> Tuple[List[Image.Image], List[int]]:
    tw, th = opts.width, opts.height
    sw, sh = strip_rgb.size
    dist = (sw - tw) if axis == "horizontal" else (sh - th)
    if dist <= 0:
        return [strip_rgb.crop((0, 0, tw, th))], [1000]

    step = max(1, int(step_px))
    fwd = list(range(0, dist + 1, step))
    if fwd[-1] != dist:
        fwd.append(dist)

    frame_ms = max(25, int(round(1000.0 / float(opts.scroll_fps))))
    hold_ms = max(200, int(round(opts.hold_seconds * 1000.0)))

    positions: List[int] = [fwd[0]]
    durations: List[int] = [hold_ms]
    for p in fwd[1:-1]:
        positions.append(p)
        durations.append(frame_ms)
    positions.append(fwd[-1])
    durations.append(hold_ms)

    if opts.scroll_style == "pingpong" and len(fwd) > 2:
        for p in reversed(fwd[1:-1]):
            positions.append(p)
            durations.append(frame_ms)

    frames = [
        strip_rgb.crop((pos, 0, pos + tw, th)) if axis == "horizontal" else strip_rgb.crop((0, pos, tw, pos + th))
        for pos in positions
    ]
    return frames, durations


def _encode_scroll_gif(
    rgb_crop: Image.Image,
    axis: str,
    opts: MarqueeRenderOptions,
) -> Tuple[bytes, Image.Image, int]:
    tw, th = opts.width, opts.height
    cw, ch = rgb_crop.size

    if axis == "vertical":
        scale = float(tw) / float(cw)
        sh = int(round(ch * scale))
        min_sh = th + max(12, th // 3)
        max_sh = int(round(th * 3.5))
        sh = max(min_sh, min(max_sh, sh))
        strip = rgb_crop.resize((tw, sh), _choose_resampling((cw, ch), (tw, sh)))
        strip = _apply_led_polish(strip, opts)
    else:
        pad_v = max(1, th // 32)
        target_h = max(12, th - (pad_v * 2))
        scale = float(target_h) / float(ch)
        sw = int(round(cw * scale))
        min_sw = tw + max(16, tw // 6)
        max_sw = int(round(tw * 2.8))
        sw = max(min_sw, min(max_sw, sw))
        scaled = rgb_crop.resize((sw, target_h), _choose_resampling((cw, ch), (sw, target_h)))
        scaled = _apply_led_polish(scaled, opts)
        strip = Image.new("RGB", (sw, th), (0, 0, 0))
        strip.paste(scaled, (0, (th - target_h) // 2))

    colors = opts.max_colors if 8 <= opts.max_colors <= 255 else 96
    dither_flag = Image.Dither.FLOYDSTEINBERG if opts.dither else Image.Dither.NONE
    pal_img = strip.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)

    # Scale initial step gently for high-res 256x64 panels so animations stay smooth & compact
    base_step = max(1, int(round(max(tw, th) / 128.0)))
    step_candidates = sorted({base_step, base_step * 2, base_step * 3, base_step * 4})

    best_bytes = b""
    best_frame0 = strip.crop((0, 0, tw, th))
    best_nframes = 1

    for step_px in step_candidates:
        frames_rgb, durations = _build_scroll_frames(strip, axis, opts, step_px=step_px)
        pal_frames = [fr.quantize(palette=pal_img, dither=dither_flag) for fr in frames_rgb]
        buf = io.BytesIO()
        pal_frames[0].save(
            buf,
            format="GIF",
            save_all=True,
            append_images=pal_frames[1:],
            duration=durations,
            loop=0,
            disposal=2,
            optimize=True,
        )
        raw = buf.getvalue()
        best_bytes = raw
        best_frame0 = pal_frames[0].convert("RGB")
        best_nframes = len(pal_frames)
        if len(raw) <= opts.max_gif_bytes:
            break

    return best_bytes, best_frame0, best_nframes


def choose_auto_marquee_mode(
    cropped_aspect: float,
    panel_width: int,
    panel_height: int,
    prefer_scroll_for_poster: bool = False,
) -> str:
    """Resolution-agnostic aspect heuristic choosing static PNG vs vertical/horizontal scrolling GIF."""
    panel_aspect = float(max(1, panel_width)) / float(max(1, panel_height))
    if panel_height > panel_width:
        # TATE vertical panel: scroll horizontally if artwork is significantly wider than tall
        if cropped_aspect > max(1.15, panel_aspect * 2.1):
            return "scroll_h_gif"
        if cropped_aspect < panel_aspect * 0.42:
            return "scroll_v_gif"
        return "static_png"

    # YOKO or Square panel (matches classic 128x32 thresholds: <1.92 vertical, >6.2 horizontal)
    tall_cutoff = panel_aspect * (0.55 if prefer_scroll_for_poster else 0.48)
    wide_cutoff = panel_aspect * 1.55
    if cropped_aspect < tall_cutoff:
        return "scroll_v_gif"
    if cropped_aspect > wide_cutoff:
        return "scroll_h_gif"
    return "static_png"


class PilMarqueeRendererAdapter(IMarqueeRendererPort):
    """Concrete Pillow adapter implementing `IMarqueeRendererPort`."""

    def render_marquee(
        self,
        raw_image_bytes: bytes,
        options: MarqueeRenderOptions,
        prefer_scroll_for_poster: bool = False,
    ) -> RenderedMarqueeAsset:
        opts = options.normalized()
        with Image.open(io.BytesIO(raw_image_bytes)) as src:
            source_size = src.size
            rgb_crop = _clean_and_trim_source(src, opts)

        cw, ch = rgb_crop.size
        aspect = float(cw) / float(max(1, ch))

        chosen_mode = opts.strategy
        if chosen_mode == "auto":
            chosen_mode = choose_auto_marquee_mode(
                cropped_aspect=aspect,
                panel_width=opts.width,
                panel_height=opts.height,
                prefer_scroll_for_poster=prefer_scroll_for_poster,
            )  # type: ignore[assignment]

        if chosen_mode == "static_png":
            out_bytes, preview_rgb = _encode_static_png(rgb_crop, opts)
            ext = "png"
            frame_count = 1
        elif chosen_mode == "scroll_h_gif":
            out_bytes, preview_rgb, frame_count = _encode_scroll_gif(rgb_crop, "horizontal", opts)
            ext = "gif"
        else:
            chosen_mode = "scroll_v_gif"
            out_bytes, preview_rgb, frame_count = _encode_scroll_gif(rgb_crop, "vertical", opts)
            ext = "gif"

        fill_ratio, unique_colors = _measure_quality(preview_rgb, dark_thr=opts.trim_dark_threshold)
        valid = is_valid_marquee_binary(out_bytes, ext)

        warnings: List[str] = []
        if not valid:
            warnings.append("Binary failed Pixelcade/ESP32 validation rules (interlace=0, <=512px, >100B)")
        if fill_ratio < 0.08:
            warnings.append("Very dark / nearly empty image (< 8% lit LEDs)")
        elif fill_ratio > 0.96:
            warnings.append("Non-black background detected (> 96% lit LEDs)")
        if ext == "gif" and len(out_bytes) > opts.max_gif_bytes:
            warnings.append(f"Large scrolling GIF ({len(out_bytes) // 1024} KB)")

        return RenderedMarqueeAsset(
            data=out_bytes,
            ext=ext,  # type: ignore[arg-type]
            mode_used=chosen_mode,
            width=opts.width,
            height=opts.height,
            source_size=source_size,
            cropped_size=(cw, ch),
            cropped_aspect=aspect,
            frame_count=frame_count,
            file_size_bytes=len(out_bytes),
            fill_ratio=fill_ratio,
            unique_colors=unique_colors,
            valid_catalog=valid,
            warnings=tuple(warnings),
        )


def render_static_marquee_png_bytes(
    raw_image_bytes: bytes,
    width: int = 128,
    height: int = 32,
) -> Optional[bytes]:
    """Convenience helper for upgrading companion marquee `.png` exports to pixel-perfect LED output."""
    if not raw_image_bytes:
        return None
    asset = pil_marquee_renderer.render_marquee(
        raw_image_bytes,
        MarqueeRenderOptions(width=width, height=height, strategy="static_png"),
    )
    return asset.data if asset.valid_catalog else None


pil_marquee_renderer = PilMarqueeRendererAdapter()
