"""
Base interfaces and normalized candidate models for Tourism Image Intelligence sources.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx

from app.services.tourism_image_intelligence.destinations_catalog import DestinationSpec


@dataclass
class DiscoveredImageCandidate:
    source_platform: str
    source_item_id: str
    destination_id: str
    title: str
    image_url: str
    thumbnail_url: Optional[str]
    original_source_page: str
    photographer: str
    raw_license: str
    license_url: Optional[str] = None
    copyrighted_flag: Optional[str] = None
    image_width: int = 0
    image_height: int = 0
    image_format: str = "UNKNOWN"
    description: str = ""
    tags: List[str] = field(default_factory=list)
    explicit_attribution: Optional[str] = None
    extra_metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SourceFetchResult:
    source_platform: str
    executed: bool
    skipped_reason: Optional[str] = None
    candidates: List[DiscoveredImageCandidate] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


class BaseImageSource(ABC):
    platform_name: str

    @abstractmethod
    async def discover(
        self,
        client: httpx.AsyncClient,
        destination: DestinationSpec,
        *,
        limit: int = 12,
    ) -> SourceFetchResult:
        """Discover candidate images for a verified destination."""
        raise NotImplementedError
