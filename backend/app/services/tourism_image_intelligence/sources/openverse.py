"""
Openverse Official REST API Deep Source Adapter (https://api.openverse.org/v1/images/).

Queries across all destination search queries with pagination while preserving
explicit license metadata, creator attribution, original landing page, and dimensions.
"""

from __future__ import annotations

from typing import List, Optional

import httpx

from app.core.config import settings
from app.services.tourism_image_intelligence.destinations_catalog import DestinationSpec
from app.services.tourism_image_intelligence.sources.base import (
    BaseImageSource,
    DiscoveredImageCandidate,
    SourceFetchResult,
)

OPENVERSE_API_URL = "https://api.openverse.org/v1/images/"
OPENVERSE_TOKEN_URL = "https://api.openverse.org/v1/auth_tokens/token/"


def _guess_format_from_url(url: str, filetype: str | None = None) -> str:
    ft = (filetype or "").upper().strip()
    if ft in ("JPG", "JPEG", "PNG", "WEBP", "GIF", "SVG"):
        return "JPEG" if ft == "JPG" else ft
    lower = (url or "").lower().split("?")[0]
    if lower.endswith((".jpg", ".jpeg")):
        return "JPEG"
    if lower.endswith(".png"):
        return "PNG"
    if lower.endswith(".webp"):
        return "WEBP"
    if lower.endswith(".svg"):
        return "SVG"
    return "UNKNOWN"


class OpenverseSource(BaseImageSource):
    platform_name = "openverse"

    async def _get_token(self, client: httpx.AsyncClient) -> Optional[str]:
        if not (settings.OPENVERSE_CLIENT_ID and settings.OPENVERSE_CLIENT_SECRET):
            return None
        try:
            resp = await client.post(
                OPENVERSE_TOKEN_URL,
                data={
                    "client_id": settings.OPENVERSE_CLIENT_ID,
                    "client_secret": settings.OPENVERSE_CLIENT_SECRET,
                    "grant_type": "client_credentials",
                },
            )
            if resp.status_code == 200:
                return resp.json().get("access_token")
        except Exception:
            return None
        return None

    async def discover(
        self,
        client: httpx.AsyncClient,
        destination: DestinationSpec,
        *,
        limit: int = 20,
    ) -> SourceFetchResult:
        headers = {"User-Agent": settings.WIKIMEDIA_USER_AGENT}
        token = await self._get_token(client)
        if token:
            headers["Authorization"] = f"Bearer {token}"

        queries = list(destination.search_queries or [f"{destination.name} Bangladesh"])
        errors: List[str] = []
        candidates: List[DiscoveredImageCandidate] = []
        seen_ids = set()

        for query in queries[:3]:
            if len(candidates) >= limit:
                break
            for page in (1, 2):
                if len(candidates) >= limit:
                    break
                try:
                    resp = await client.get(
                        OPENVERSE_API_URL,
                        params={
                            "q": query,
                            "page": page,
                            "page_size": 20,
                            "mature": "false",
                        },
                        headers=headers,
                    )
                    if resp.status_code == 429:
                        errors.append(f"Openverse rate-limited on '{query}' page {page}")
                        break
                    resp.raise_for_status()
                    payload = resp.json()
                    results = payload.get("results", [])
                    if not results:
                        break
                except Exception as exc:
                    errors.append(f"Openverse query '{query}' page {page} failed: {exc}")
                    break

                for item in results:
                    item_id = str(item.get("id") or "")
                    if not item_id or item_id in seen_ids:
                        continue
                    title = (item.get("title") or "").strip() or f"{destination.name} photograph"
                    tags = [t.get("name", "") for t in (item.get("tags") or []) if isinstance(t, dict)]
                    haystack = f"{title} {' '.join(tags)}".lower()

                    if destination.relevance_keywords and not any(
                        kw in haystack for kw in destination.relevance_keywords
                    ):
                        continue

                    lic = (item.get("license") or "").strip().lower()
                    lic_ver = (item.get("license_version") or "").strip()
                    raw_license = (
                        f"CC {lic.upper()} {lic_ver}".strip()
                        if lic not in ("cc0", "pdm")
                        else lic.upper()
                    )

                    img_url = item.get("url") or ""
                    landing = item.get("foreign_landing_url") or img_url
                    if not img_url or not landing:
                        continue

                    fmt = _guess_format_from_url(img_url, item.get("filetype"))
                    if fmt == "SVG":
                        continue

                    seen_ids.add(item_id)
                    candidates.append(
                        DiscoveredImageCandidate(
                            source_platform=self.platform_name,
                            source_item_id=item_id,
                            destination_id=destination.destination_id,
                            title=title,
                            image_url=img_url,
                            thumbnail_url=item.get("thumbnail") or img_url,
                            original_source_page=landing,
                            photographer=(item.get("creator") or "Unknown").strip(),
                            raw_license=raw_license,
                            license_url=item.get("license_url"),
                            image_width=int(item.get("width") or 0),
                            image_height=int(item.get("height") or 0),
                            image_format=fmt,
                            tags=tags,
                            explicit_attribution=item.get("attribution"),
                            extra_metadata={
                                "upstream_provider": item.get("provider"),
                                "upstream_source": item.get("source"),
                                "category": item.get("category"),
                            },
                        )
                    )
                    if len(candidates) >= limit:
                        break

                if not payload.get("next"):
                    break

        return SourceFetchResult(
            source_platform=self.platform_name,
            executed=True,
            candidates=candidates,
            errors=errors,
        )
