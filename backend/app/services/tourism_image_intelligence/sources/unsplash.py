"""
Unsplash Official REST API Source Adapter (https://api.unsplash.com/search/photos).

Follows Unsplash API terms:
- Preserves original photographer links with UTM referral tags.
- Records download_location for API download tracking compliance.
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

UNSPLASH_SEARCH_URL = "https://api.unsplash.com/search/photos"


class UnsplashSource(BaseImageSource):
    platform_name = "unsplash"

    async def discover(
        self,
        client: httpx.AsyncClient,
        destination: DestinationSpec,
        *,
        limit: int = 12,
    ) -> SourceFetchResult:
        access_key = (settings.UNSPLASH_ACCESS_KEY or "").strip()
        if not access_key:
            return SourceFetchResult(
                source_platform=self.platform_name,
                executed=False,
                skipped_reason="UNSPLASH_ACCESS_KEY not configured",
            )

        query = destination.search_queries[0] if destination.search_queries else f"{destination.name} Bangladesh"
        candidates: List[DiscoveredImageCandidate] = []
        errors: List[str] = []

        try:
            resp = await client.get(
                UNSPLASH_SEARCH_URL,
                params={"query": query, "per_page": min(20, limit * 2)},
                headers={
                    "Authorization": f"Client-ID {access_key}",
                    "Accept-Version": "v1",
                    "User-Agent": settings.WIKIMEDIA_USER_AGENT,
                },
            )
            resp.raise_for_status()
            results = resp.json().get("results", [])
        except Exception as exc:
            errors.append(f"Unsplash API query failed: {exc}")
            return SourceFetchResult(
                source_platform=self.platform_name,
                executed=True,
                candidates=[],
                errors=errors,
            )

        for item in results:
            urls = item.get("urls") or {}
            links = item.get("links") or {}
            user = item.get("user") or {}
            title = (item.get("description") or item.get("alt_description") or f"{destination.name} Bangladesh").strip()
            img_url = urls.get("regular") or urls.get("full") or urls.get("raw") or ""
            thumb_url = urls.get("small") or urls.get("thumb") or img_url
            html_link = links.get("html") or img_url
            if html_link and "utm_source=" not in html_link:
                sep = "&" if "?" in html_link else "?"
                html_link = f"{html_link}{sep}utm_source=shopnojatra&utm_medium=referral"
            if not img_url:
                continue

            candidates.append(
                DiscoveredImageCandidate(
                    source_platform=self.platform_name,
                    source_item_id=str(item.get("id") or ""),
                    destination_id=destination.destination_id,
                    title=title,
                    image_url=img_url,
                    thumbnail_url=thumb_url,
                    original_source_page=html_link,
                    photographer=(user.get("name") or user.get("username") or "Unsplash Contributor").strip(),
                    raw_license="Unsplash License",
                    license_url="https://unsplash.com/license",
                    image_width=int(item.get("width") or 0),
                    image_height=int(item.get("height") or 0),
                    image_format="JPEG",
                    description=title,
                    extra_metadata={
                        "download_location": links.get("download_location"),
                        "photographer_profile": (user.get("links") or {}).get("html"),
                    },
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
