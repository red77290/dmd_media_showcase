"""
Batch Media Finalizer & Embedded Metadata Writer (`app/infrastructure/rendering/batch_media_finalizer.py`).

Encodes assembled `rgb24` chapter sequences into either:
- `.dmdz` (`DMDZ` v2 lossless 16-bit True-RGB565 container + `DMDM` EOF metadata trailer), or
- `.gif` (24-bit `RGB888` GIF via FFmpeg + `GIF89a 0x21 0xFE` Comment Extension metadata).
"""

from __future__ import annotations

import struct
from collections.abc import Callable
from pathlib import Path

import numpy as np

from app.domain.batch_scraper_specs import BatchScrapeConfig, ChapterSelectionSpec, GifEncodingSpec
from app.domain.dmd_media_metadata import (
    DmdMediaMetadata,
    build_dmdz_metadata_trailer,
    inject_gif_metadata_comment,
)
from app.infrastructure.rendering.dmdz_codec import (
    DMDZ_MAGIC,
    DMDZ_VERSION,
    FRAME_DELTA,
    FRAME_KEY,
    FRAME_RAW,
    FRAME_SCROLL,
    FRAME_SCROLL_2D,
    HEADER_FMT,
    detect_scroll_2d,
    encode_frame_ops_v2,
    scrolled_reference,
    scrolled_reference_2d,
)


def build_batch_media_metadata(
    chapters: ChapterSelectionSpec,
    encoding: GifEncodingSpec,
    lang: str = "fr",
) -> DmdMediaMetadata:
    """Build the canonical `DmdMediaMetadata` matching `BatchScrapeConfig.to_filter_criteria()`."""
    norm_enc = encoding.normalized()
    cfg = BatchScrapeConfig(
        lang=lang or "fr",
        chapters=chapters,
        encoding=norm_enc,
    )
    return DmdMediaMetadata.from_criteria(
        norm_enc.to_panel_geometry(),
        cfg.to_filter_criteria(),
    )


def _rgb24_chunk_to_rgb565_le(raw_bytes: bytes, n_frames: int, height: int, width: int) -> np.ndarray:
    arr24 = np.frombuffer(raw_bytes, dtype=np.uint8).reshape(n_frames, height, width, 3)
    r5 = (arr24[:, :, :, 0].astype(np.uint16) >> 3) << 11
    g6 = (arr24[:, :, :, 1].astype(np.uint16) >> 2) << 5
    b5 = arr24[:, :, :, 2].astype(np.uint16) >> 3
    return np.ascontiguousarray(r5 | g6 | b5, dtype="<u2")


def encode_rgb24_file_to_dmdz_with_metadata(
    raw_rgb24_path: Path,
    out_dmdz_path: Path,
    width: int,
    height: int,
    fps: int,
    total_frames: int,
    metadata: DmdMediaMetadata,
    keyframe_interval: int = 0,
) -> bool:
    """
    Stream-encode a raw `rgb24` file into a lossless 16-bit True-RGB565 `DMDZ` v2 file
    with bounded chunked memory (`<= 64` frames at a time) and attach the `DMDM` EOF trailer.
    """
    frame_rgb24_bytes = int(width) * int(height) * 3
    if frame_rgb24_bytes <= 0 or total_frames <= 0 or not raw_rgb24_path.is_file():
        return False

    eff_fps = max(1, min(60, int(fps or 15)))
    frame_dur_ms = max(16, int(round(1000.0 / float(eff_fps))))
    capped_frames = min(65535, int(total_frames))
    raw_565_bytes = int(width) * int(height) * 2
    batch_frames = 64

    tmp_path = out_dmdz_path.with_name(out_dmdz_path.name + ".tmp")
    out_dmdz_path.parent.mkdir(parents=True, exist_ok=True)
    written_frames = 0
    prev: np.ndarray | None = None

    try:
        with raw_rgb24_path.open("rb") as in_f, tmp_path.open("wb") as out_f:
            out_f.write(b"\x00" * 16)
            while written_frames < capped_frames:
                want = min(batch_frames, capped_frames - written_frames)
                raw_chunk = in_f.read(want * frame_rgb24_bytes)
                if not raw_chunk or len(raw_chunk) < frame_rgb24_bytes:
                    break
                got_frames = len(raw_chunk) // frame_rgb24_bytes
                if got_frames <= 0:
                    break
                exact_chunk = raw_chunk[: got_frames * frame_rgb24_bytes]
                frames565 = _rgb24_chunk_to_rgb565_le(exact_chunk, got_frames, height, width)

                for idx in range(got_frames):
                    cur = frames565[idx]
                    raw_fallback = bytes([FRAME_RAW]) + np.ascontiguousarray(cur, dtype="<u2").tobytes()
                    g_idx = written_frames
                    is_key = prev is None or (keyframe_interval > 0 and g_idx % keyframe_interval == 0)
                    if is_key:
                        ops = encode_frame_ops_v2(cur, None, max_bytes=raw_565_bytes)
                        payload = (bytes([FRAME_KEY]) + bytes(ops)) if ops is not None else raw_fallback
                    else:
                        dx, dy = detect_scroll_2d(cur, prev)
                        if dx == 0 and dy == 0:
                            ops = encode_frame_ops_v2(cur, prev, max_bytes=raw_565_bytes)
                            payload = (bytes([FRAME_DELTA]) + bytes(ops)) if ops is not None else raw_fallback
                        elif dx == 0:
                            ref = scrolled_reference(prev, dy)
                            ops = encode_frame_ops_v2(cur, ref, max_bytes=max(0, raw_565_bytes - 1))
                            payload = (
                                (bytes([FRAME_SCROLL, dy & 0xFF]) + bytes(ops))
                                if ops is not None
                                else raw_fallback
                            )
                        else:
                            ref = scrolled_reference_2d(prev, dx, dy)
                            ops = encode_frame_ops_v2(cur, ref, max_bytes=max(0, raw_565_bytes - 2))
                            payload = (
                                (bytes([FRAME_SCROLL_2D, dx & 0xFF, dy & 0xFF]) + bytes(ops))
                                if ops is not None
                                else raw_fallback
                            )
                    out_f.write(struct.pack("<H", len(payload)))
                    out_f.write(payload)
                    prev = cur
                    written_frames += 1

            if written_frames <= 0:
                tmp_path.unlink(missing_ok=True)
                return False

            out_f.write(build_dmdz_metadata_trailer(metadata))
            hdr = struct.pack(
                HEADER_FMT,
                DMDZ_MAGIC,
                DMDZ_VERSION,
                eff_fps,
                width,
                height,
                written_frames,
                frame_dur_ms,
                keyframe_interval,
            )
            out_f.seek(0)
            out_f.write(hdr)

        tmp_path.replace(out_dmdz_path)
        return out_dmdz_path.is_file() and out_dmdz_path.stat().st_size > 16
    except Exception:
        tmp_path.unlink(missing_ok=True)
        out_dmdz_path.unlink(missing_ok=True)
        return False


def embed_gif_metadata_in_place(gif_path: Path, metadata: DmdMediaMetadata) -> None:
    """Atomically inject `DMDMETA:{...}` into `gif_path`'s `GIF89a 0x21 0xFE` Comment Extension."""
    if not gif_path.is_file():
        return
    raw = gif_path.read_bytes()
    updated = inject_gif_metadata_comment(raw, metadata)
    if updated != raw:
        tmp = gif_path.with_name(gif_path.name + ".meta.tmp")
        tmp.write_bytes(updated)
        tmp.replace(gif_path)


def finalize_batch_media_from_rgb24(
    raw_rgb24_path: Path,
    work_path: Path,
    chapters: ChapterSelectionSpec,
    encoding: GifEncodingSpec,
    lang: str,
    total_frames: int,
    chapter_segments_written: int,
    ffmpeg_threads: int,
    encode_gif_fn: Callable[[Path, Path, int, int, int, str, bool, int], bool],
    eval_gif_quality_fn: Callable[[str], dict],
) -> Path | None:
    """
    Finalize a Batch Scraper item into either `.dmdz` (16-bit lossless True-RGB565 + `DMDM` trailer)
    or `.gif` (24-bit `RGB888` GIF + `GIF89a 0x21 0xFE` comment) with embedded metadata.
    """
    norm_enc = encoding.normalized()
    meta = build_batch_media_metadata(chapters, norm_enc, lang=lang)

    if norm_enc.output_format == "dmdz":
        out_dmdz = work_path / "composed.dmdz"
        ok = encode_rgb24_file_to_dmdz_with_metadata(
            raw_rgb24_path=raw_rgb24_path,
            out_dmdz_path=out_dmdz,
            width=norm_enc.width,
            height=norm_enc.height,
            fps=norm_enc.fps,
            total_frames=total_frames,
            metadata=meta,
        )
        return out_dmdz if ok else None

    out_gif = work_path / "composed.gif"
    use_per_scene = bool(
        norm_enc.palette_mode == "per_scene_rgb888" and chapter_segments_written > 1
    )
    ok_gif = encode_gif_fn(
        raw_rgb24_path,
        out_gif,
        norm_enc.width,
        norm_enc.height,
        norm_enc.fps,
        norm_enc.dither,
        use_per_scene,
        ffmpeg_threads,
    )
    if not ok_gif:
        return None
    if norm_enc.reject_threshold > 0:
        q_info = eval_gif_quality_fn(str(out_gif))
        if int(q_info.get("score", 75)) < norm_enc.reject_threshold:
            out_gif.unlink(missing_ok=True)
            return None
    embed_gif_metadata_in_place(out_gif, meta)
    return out_gif
