"""
Domain Ports (Interfaces) for the Hexagonal Architecture (`app/domain/ports`).
"""

from app.domain.ports.batch_scraper_ports import (
    ComposedGifResult,
    IBatchGifComposerPort,
    IBatchJobRepositoryPort,
    IEphemeralArtifactQueuePort,
    StagedBatchFiles,
)
from app.domain.ports.card_renderer import ICardPreviewRendererPort
from app.domain.ports.control_gateway import IMqttControlGatewayPort
from app.domain.ports.default_ports import PortProviderRegistry, default_port_registry
from app.domain.ports.frame_streamer import IFrameStreamerPort
from app.domain.ports.marquee_ports import (
    IBrandLogoSourcePort,
    IMarqueeRendererPort,
    IPixelcadeCatalogPort,
    MarqueeArtworkCandidate,
    MarqueeRenderOptions,
    RenderedMarqueeAsset,
)
from app.domain.ports.media_transcoder import ConversionAbortedError, IMediaTranscoderPort
from app.domain.ports.on_demand_cache import CachedOnDemandPackage, IOnDemandCachePort
from app.domain.ports.profile_repository import IDmdProfileRepository
from app.domain.ports.referential_strategy import IScraperReferentialStrategy
from app.domain.ports.scraper_registry_port import IScraperRegistryPort
from app.domain.ports.scraper_source import IScraperSource
from app.domain.ports.seen_repository import ISeenHistoryRepository

__all__ = [
    "CachedOnDemandPackage",
    "ComposedGifResult",
    "ConversionAbortedError",
    "IBatchGifComposerPort",
    "IBatchJobRepositoryPort",
    "IBrandLogoSourcePort",
    "ICardPreviewRendererPort",
    "IDmdProfileRepository",
    "IEphemeralArtifactQueuePort",
    "IFrameStreamerPort",
    "IMarqueeRendererPort",
    "IMediaTranscoderPort",
    "IMqttControlGatewayPort",
    "IOnDemandCachePort",
    "IPixelcadeCatalogPort",
    "IScraperReferentialStrategy",
    "IScraperRegistryPort",
    "IScraperSource",
    "ISeenHistoryRepository",
    "MarqueeArtworkCandidate",
    "MarqueeRenderOptions",
    "PortProviderRegistry",
    "RenderedMarqueeAsset",
    "StagedBatchFiles",
    "default_port_registry",
]
