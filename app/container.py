"""
Composition Root (`app/container.py`).

Wires concrete Infrastructure Adapters to Domain Ports (`default_port_registry`) using
lazy per-port factories so `app/domain/` and `app/application/` remain 100% pure of
`app.infrastructure.*` imports without circular initialization cycles.
"""

from __future__ import annotations

from typing import Any

from app.domain.ports.default_ports import default_port_registry


def _resolve_mqtt_gateway() -> Any:
    from app.infrastructure.mqtt.showcase_mqtt_gateway import showcase_mqtt_gateway

    return showcase_mqtt_gateway


def _resolve_profile_repository() -> Any:
    from app.infrastructure.persistence.dmd_profile_store import dmd_profile_store

    return dmd_profile_store


def _resolve_seen_repository() -> Any:
    from app.infrastructure.persistence.json_seen_repository import seen_repository

    return seen_repository


def _resolve_card_preview_renderer() -> Any:
    from app.infrastructure.rendering.card_layout_engine import pil_card_preview_renderer

    return pil_card_preview_renderer


def _resolve_scraper_registry() -> Any:
    from app.infrastructure.scrapers.registry import scraper_registry

    return scraper_registry


def _resolve_frame_streamer() -> Any:
    from app.infrastructure.streaming.ffmpeg_udp_streamer import udp_clock_streamer

    return udp_clock_streamer


def _resolve_media_transcoder() -> Any:
    from app.infrastructure.transcoder.dmd_converter_adapter import dmd_transcoder_adapter

    return dmd_transcoder_adapter


def _resolve_http_client_factory() -> Any:
    from app.infrastructure.scrapers.http_utils import create_async_http_client

    return create_async_http_client


def _resolve_on_demand_cache() -> Any:
    from app.infrastructure.persistence.on_demand_cache_store import on_demand_cache_store

    return on_demand_cache_store


def _resolve_batch_gif_composer() -> Any:
    from app.infrastructure.rendering.gif_chapter_composer import gif_chapter_composer_adapter

    return gif_chapter_composer_adapter


def _resolve_batch_artifact_queue() -> Any:
    from app.infrastructure.persistence.ephemeral_batch_queue import ephemeral_batch_queue

    return ephemeral_batch_queue


def _resolve_batch_job_repository() -> Any:
    from app.infrastructure.persistence.json_batch_job_repository import json_batch_job_repository

    return json_batch_job_repository


def _resolve_marquee_renderer() -> Any:
    from app.infrastructure.rendering.pixel_perfect_marquee import pil_marquee_renderer

    return pil_marquee_renderer


def _resolve_brand_logo_source() -> Any:
    from app.infrastructure.scrapers.marquee_sources import wikimedia_brand_logo_adapter

    return wikimedia_brand_logo_adapter


def _resolve_pixelcade_catalog() -> Any:
    from app.infrastructure.scrapers.marquee_sources import github_pixelcade_catalog_adapter

    return github_pixelcade_catalog_adapter


def register_default_ports() -> None:
    """Bind all default Infrastructure singletons into `default_port_registry`."""
    default_port_registry.register("mqtt_gateway", _resolve_mqtt_gateway)
    default_port_registry.register("profile_repository", _resolve_profile_repository)
    default_port_registry.register("seen_repository", _resolve_seen_repository)
    default_port_registry.register("card_preview_renderer", _resolve_card_preview_renderer)
    default_port_registry.register("scraper_registry", _resolve_scraper_registry)
    default_port_registry.register("frame_streamer", _resolve_frame_streamer)
    default_port_registry.register("media_transcoder", _resolve_media_transcoder)
    default_port_registry.register("http_client_factory", _resolve_http_client_factory)
    default_port_registry.register("on_demand_cache", _resolve_on_demand_cache)
    default_port_registry.register("batch_gif_composer", _resolve_batch_gif_composer)
    default_port_registry.register("batch_artifact_queue", _resolve_batch_artifact_queue)
    default_port_registry.register("batch_job_repository", _resolve_batch_job_repository)
    default_port_registry.register("marquee_renderer", _resolve_marquee_renderer)
    default_port_registry.register("brand_logo_source", _resolve_brand_logo_source)
    default_port_registry.register("pixelcade_catalog", _resolve_pixelcade_catalog)


register_default_ports()
