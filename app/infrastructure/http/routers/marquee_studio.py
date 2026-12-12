"""
FastAPI Router: Pixel-Perfect LED Marquee Studio & Candidate API
(`app/infrastructure/http/routers/marquee_studio.py`).

Exposes reusable multi-resolution marquee endpoints for both Showcase WebUI and
thin companion tools such as `pixelcade_marquee_studio`:
- `GET  /api/v1/marquees/publishers/defaults`
- `POST /api/v1/marquees/candidates`
- `POST /api/v1/marquees/render`
"""

from __future__ import annotations

import base64
from typing import Any, Dict, Literal, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.application.marquee_pack_service import marquee_pack_service
from app.domain.marquee_pack_specs import (
    MarqueeFitStrategy,
    MarqueeTargetKind,
    build_default_publisher_catalog,
)
from app.domain.ports.marquee_ports import MarqueeRenderOptions

router = APIRouter(prefix="/api/v1/marquees", tags=["Batch Scraper & Offline Packs"])


class MarqueeCandidatesRequest(BaseModel):
    kind: MarqueeTargetKind = "game"
    system: str = Field(default="", max_length=80)
    query: str = Field(default="", max_length=200)
    rom_stem: str = Field(default="", max_length=160)
    lang: str = Field(default="fr", max_length=8)
    limit: int = Field(default=8, ge=1, le=20)


class MarqueeRenderRequest(BaseModel):
    image_url: str = Field(default="", max_length=1024)
    image_b64: str = Field(default="", max_length=16_000_000)
    width: int = Field(default=128, ge=16, le=512)
    height: int = Field(default=32, ge=16, le=512)
    strategy: MarqueeFitStrategy = "auto"
    alpha_threshold: int = Field(default=96, ge=1, le=245)
    remove_light_bg: bool = True
    light_bg_threshold: int = Field(default=212, ge=160, le=250)
    trim_dark_threshold: int = Field(default=14, ge=0, le=64)
    led_boost: bool = True
    sharpen: bool = True
    max_colors: int = Field(default=64, ge=0, le=256)
    dither: bool = False
    scroll_fps: int = Field(default=18, ge=8, le=30)
    hold_seconds: float = Field(default=1.1, ge=0.2, le=3.0)
    scroll_style: Literal["pingpong", "loop"] = "pingpong"
    max_gif_bytes: int = Field(default=220_000, ge=32_000, le=1_500_000)
    prefer_scroll_for_poster: bool = False
    return_binary: bool = False


@router.get("/publishers/defaults", summary="List default Recalbox arcade publishers and logo queries")
async def list_default_arcade_publishers() -> Dict[str, Any]:
    pubs = build_default_publisher_catalog()
    return {"ok": True, "count": len(pubs), "publishers": pubs}


@router.post("/candidates", summary="Discover candidate marquee or brand logo URLs")
async def discover_marquee_candidates(req: MarqueeCandidatesRequest) -> Dict[str, Any]:
    if not (req.system.strip() or req.query.strip() or req.rom_stem.strip()):
        raise HTTPException(status_code=400, detail="Provide at least one of system, query, or rom_stem.")
    candidates, transient_err = await marquee_pack_service.find_marquee_candidates(
        kind=req.kind,
        system=req.system,
        query=req.query,
        rom_stem=req.rom_stem,
        lang=req.lang,
        limit=req.limit,
    )
    return {
        "ok": True,
        "kind": req.kind,
        "count": len(candidates),
        "transient_error": transient_err,
        "candidates": [c.to_dict() for c in candidates],
    }


@router.post("/render", summary="Convert an artwork URL or uploaded image into a pixel-perfect LED marquee")
async def render_pixel_perfect_marquee(req: MarqueeRenderRequest) -> Any:
    raw_bytes: Optional[bytes] = None
    if req.image_b64.strip():
        payload_b64 = req.image_b64.strip()
        if "," in payload_b64 and payload_b64.lower().startswith("data:"):
            payload_b64 = payload_b64.split(",", 1)[1]
        try:
            raw_bytes = base64.b64decode(payload_b64, validate=False)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid base64 image payload: {exc}") from exc
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Decoded image payload is empty.")
    elif not req.image_url.strip():
        raise HTTPException(status_code=400, detail="Provide either image_url or image_b64.")

    opts = MarqueeRenderOptions(
        width=req.width,
        height=req.height,
        strategy=req.strategy,
        alpha_threshold=req.alpha_threshold,
        remove_light_bg=req.remove_light_bg,
        light_bg_threshold=req.light_bg_threshold,
        trim_dark_threshold=req.trim_dark_threshold,
        led_boost=req.led_boost,
        sharpen=req.sharpen,
        max_colors=req.max_colors,
        dither=req.dither,
        scroll_fps=req.scroll_fps,
        hold_seconds=req.hold_seconds,
        scroll_style=req.scroll_style,
        max_gif_bytes=req.max_gif_bytes,
    )
    asset, err_msg, is_transient = await marquee_pack_service.render_marquee_preview(
        options=opts,
        image_url=req.image_url.strip(),
        image_bytes=raw_bytes,
        prefer_scroll_for_poster=req.prefer_scroll_for_poster,
    )
    if asset is None:
        status_code = 502 if is_transient else 422
        raise HTTPException(status_code=status_code, detail=err_msg or "Marquee conversion failed.")

    if req.return_binary:
        return Response(
            content=asset.data,
            media_type=asset.media_type,
            headers={
                "X-Marquee-Mode": asset.mode_used,
                "X-Marquee-Ext": asset.ext,
                "X-Marquee-Frames": str(asset.frame_count),
            },
        )

    b64_out = base64.b64encode(asset.data).decode("ascii")
    return {
        "ok": True,
        "meta": asset.metadata_dict(),
        "data_b64": b64_out,
        "data_url": f"data:{asset.media_type};base64,{b64_out}",
    }
