"""
Pexels Official REST API Source Adapter (https://api.pexels.com/v1/search).
"""

from __future__ import annotations

from typing import List

import httpx

from app.core.config import settings
from app.services.tourism_image_intelligence.destinations_catalog import DestinationSpec
from app.services.tourism_image_intelligence.sources.base import (
    BaseImageSource,
    DiscoveredImageCandidate,
    SourceFetchResult,
)

PEXELS_SEARCH_URL = "https://api.pexels.com/v1/search"


class PexelsSource(BaseImageSource):
    platform_name = "pexels"

    async def discover(
        self,
        client: httpx.AsyncClient,
        destination: DestinationSpec,
        *,
        limit: int = 12,
    ) -> SourceFetchResult:
        api_key = (settings.PEXELS_API_KEY or "").strip()
        if not api_key:
            return SourceFetchResult(
                source_platform=self.platform_name,
                executed=False,
                skipped_reason="PEXELS_API_KEY not configured",
            )

        query = destination.search_queries[0] if destination.search_queries else f"{destination.name} Bangladesh"
        candidates: List[DiscoveredImageCandidate] = []
        errors: List[str] = []

        try:
            resp = await client.get(
                PEXELS_SEARCH_URL,
                params={"query": query, "per_page": min(20, limit * 2)},
                headers={"Authorization": api_key, "User-Agent": settings.WIKIMEDIA_USER_AGENT},
            )
            resp.raise_for_status()
            photos = resp.json().get("photos", [])
        except Exception as exc:
            errors.append(f"Pexels API query failed: {exc}")
            return SourceFetchResult(
                source_platform=self.platform_name,
                executed=True,
                candidates=[],
                errors=errors,
            )

        for photo in photos:
            alt = (photo.get("alt") or "").strip() or f"{destination.name} Bangladesh"
            src = photo.get("src") or {}
            img_url = src.get("large2x") or src.get("original") or src.get("large") or ""
            thumb_url = src.get("medium") or src.get("small") or img_url
            page_url = photo.get("url") or img_url
            if not img_url:
                continue

            candidates.append(
                DiscoveredImageCandidate(
                    source_platform=self.platform_name,
                    source_item_id=str(photo.get("id") or ""),
                    destination_id=destination.destination_id,
                    title=alt,
                    image_url=img_url,
                    thumbnail_url=thumb_url,
                    original_source_page=page_url,
                    photographer=(photo.get("photographer") or "Pexels Contributor").strip(),
                    raw_license="Pexels License",
                    license_url="https://www.pexels.com/license/",
                    image_width=int(photo.get("width") or 0),
                    image_height=int(photo.get("height") or 0),
                    image_format="JPEG",
                    description=alt,
                    extra_metadata={"photographer_url": photo.get("photographer_url")},
                )
            )
            if len(candidates) >= limit:
                break

        return SourceFetchResult(
            source_platform=self.platform_name,
            executed=True,
            candidates=candidates,
            errors=errors,
        )
