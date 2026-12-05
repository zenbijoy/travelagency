"""
Pixabay Official REST API Source Adapter (https://pixabay.com/api/).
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

PIXABAY_API_URL = "https://pixabay.com/api/"


class PixabaySource(BaseImageSource):
    platform_name = "pixabay"

    async def discover(
        self,
        client: httpx.AsyncClient,
        destination: DestinationSpec,
        *,
        limit: int = 12,
    ) -> SourceFetchResult:
        api_key = (settings.PIXABAY_API_KEY or "").strip()
        if not api_key:
            return SourceFetchResult(
                source_platform=self.platform_name,
                executed=False,
                skipped_reason="PIXABAY_API_KEY not configured",
            )

        query = destination.search_queries[0] if destination.search_queries else f"{destination.name} Bangladesh"
        candidates: List[DiscoveredImageCandidate] = []
        errors: List[str] = []

        try:
            resp = await client.get(
                PIXABAY_API_URL,
                params={
                    "key": api_key,
                    "q": query,
                    "image_type": "photo",
                    "safesearch": "true",
                    "per_page": min(25, max(limit * 2, 10)),
                },
                headers={"User-Agent": settings.WIKIMEDIA_USER_AGENT},
            )
            resp.raise_for_status()
            hits = resp.json().get("hits", [])
        except Exception as exc:
            errors.append(f"Pixabay API query failed: {exc}")
            return SourceFetchResult(
                source_platform=self.platform_name,
                executed=True,
                candidates=[],
                errors=errors,
            )

        for hit in hits:
            tags_raw = hit.get("tags") or ""
            tags = [t.strip() for t in tags_raw.split(",") if t.strip()]
            img_url = hit.get("largeImageURL") or hit.get("fullHDURL") or hit.get("webformatURL") or ""
            thumb_url = hit.get("previewURL") or hit.get("webformatURL") or img_url
            page_url = hit.get("pageURL") or img_url
            if not img_url:
                continue

            candidates.append(
                DiscoveredImageCandidate(
                    source_platform=self.platform_name,
                    source_item_id=str(hit.get("id") or ""),
                    destination_id=destination.destination_id,
                    title=", ".join(tags) if tags else f"{destination.name} Bangladesh",
                    image_url=img_url,
                    thumbnail_url=thumb_url,
                    original_source_page=page_url,
                    photographer=(hit.get("user") or "Pixabay Contributor").strip(),
                    raw_license="Pixabay License",
                    license_url="https://pixabay.com/service/license-summary/",
                    image_width=int(hit.get("imageWidth") or hit.get("webformatWidth") or 0),
                    image_height=int(hit.get("imageHeight") or hit.get("webformatHeight") or 0),
                    image_format="JPEG",
                    tags=tags,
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
