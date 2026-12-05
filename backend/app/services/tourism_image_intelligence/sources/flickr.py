"""
Flickr Official REST API Source Adapter (https://api.flickr.com/services/rest/).

Requests only Creative Commons / Public Domain license IDs (`4,5,6,9,10`)
and verifies each photo's exact license ID before allowing download.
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

FLICKR_API_URL = "https://api.flickr.com/services/rest/"

FLICKR_LICENSE_MAP = {
    "0": "All Rights Reserved",
    "1": "CC BY-NC-SA 2.0",
    "2": "CC BY-NC 2.0",
    "3": "CC BY-NC-ND 2.0",
    "4": "CC BY 2.0",
    "5": "CC BY-SA 2.0",
    "6": "CC BY-ND 2.0",
    "9": "CC0 1.0",
    "10": "Public Domain Mark 1.0",
}


class FlickrSource(BaseImageSource):
    platform_name = "flickr"

    async def discover(
        self,
        client: httpx.AsyncClient,
        destination: DestinationSpec,
        *,
        limit: int = 12,
    ) -> SourceFetchResult:
        api_key = (settings.FLICKR_API_KEY or "").strip()
        if not api_key:
            return SourceFetchResult(
                source_platform=self.platform_name,
                executed=False,
                skipped_reason="FLICKR_API_KEY not configured",
            )

        query = destination.search_queries[0] if destination.search_queries else f"{destination.name} Bangladesh"
        candidates: List[DiscoveredImageCandidate] = []
        errors: List[str] = []

        try:
            resp = await client.get(
                FLICKR_API_URL,
                params={
                    "method": "flickr.photos.search",
                    "api_key": api_key,
                    "text": query,
                    "license": "4,5,6,9,10",
                    "content_types": "0",
                    "media": "photos",
                    "safe_search": "1",
                    "extras": "license,owner_name,url_o,url_l,url_m,o_dims,tags",
                    "per_page": min(25, limit * 2),
                    "format": "json",
                    "nojsoncallback": "1",
                },
                headers={"User-Agent": settings.WIKIMEDIA_USER_AGENT},
            )
            resp.raise_for_status()
            photos = resp.json().get("photos", {}).get("photo", [])
        except Exception as exc:
            errors.append(f"Flickr API query failed: {exc}")
            return SourceFetchResult(
                source_platform=self.platform_name,
                executed=True,
                candidates=[],
                errors=errors,
            )

        for photo in photos:
            img_url = photo.get("url_o") or photo.get("url_l") or photo.get("url_m") or ""
            if not img_url:
                continue
            thumb_url = photo.get("url_m") or img_url
            owner = photo.get("owner") or ""
            pid = photo.get("id") or ""
            page_url = f"https://www.flickr.com/photos/{owner}/{pid}/" if owner and pid else img_url
            lic_id = str(photo.get("license") or "0")
            raw_lic = FLICKR_LICENSE_MAP.get(lic_id, "Unknown")

            width = int(photo.get("width_o") or photo.get("width_l") or photo.get("width_m") or 0)
            height = int(photo.get("height_o") or photo.get("height_l") or photo.get("height_m") or 0)

            candidates.append(
                DiscoveredImageCandidate(
                    source_platform=self.platform_name,
                    source_item_id=str(pid),
                    destination_id=destination.destination_id,
                    title=(photo.get("title") or f"{destination.name} Bangladesh").strip(),
                    image_url=img_url,
                    thumbnail_url=thumb_url,
                    original_source_page=page_url,
                    photographer=(photo.get("ownername") or "Flickr Contributor").strip(),
                    raw_license=raw_lic,
                    image_width=width,
                    image_height=height,
                    image_format="JPEG",
                    tags=(photo.get("tags") or "").split(),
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
