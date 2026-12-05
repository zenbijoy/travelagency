"""
Official Bangladesh Tourism Websites Compliance Adapter.

Inspects official Bangladesh tourism portals (e.g. tourismboard.gov.bd, beautifulbangladesh.gov.bd)
ONLY when permitted by robots.txt, and strictly enforces the rule:
- Never assume free-to-view means free-to-use.
- Never download copyrighted images without explicit permission or open license.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import List
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

from app.core.config import settings
from app.services.tourism_image_intelligence.destinations_catalog import DestinationSpec
from app.services.tourism_image_intelligence.sources.base import (
    BaseImageSource,
    DiscoveredImageCandidate,
    SourceFetchResult,
)

_IMG_SRC_RE = re.compile(r'<img[^>]+src=["\']([^"\']+)["\'][^>]*>', re.IGNORECASE)
_ALT_RE = re.compile(r'alt=["\']([^"\']*)["\']', re.IGNORECASE)


class OfficialTourismWebsiteSource(BaseImageSource):
    platform_name = "official_tourism"

    def __init__(self) -> None:
        self._robots_cache: dict[str, bool] = {}

    async def _is_allowed_by_robots(self, client: httpx.AsyncClient, page_url: str) -> bool:
        parsed = urlparse(page_url)
        domain_key = f"{parsed.scheme}://{parsed.netloc}"
        if domain_key in self._robots_cache:
            return self._robots_cache[domain_key]
        robots_url = f"{domain_key}/robots.txt"
        try:
            resp = await client.get(robots_url, timeout=5.0)
            if resp.status_code in (401, 403):
                self._robots_cache[domain_key] = False
                return False
            if resp.status_code == 404:
                self._robots_cache[domain_key] = True
                return True
            rp = RobotFileParser()
            rp.parse(resp.text.splitlines())
            allowed = rp.can_fetch(settings.WIKIMEDIA_USER_AGENT, page_url)
            self._robots_cache[domain_key] = allowed
            return allowed
        except Exception:
            # Fail closed on uncertain robots/transport checks for third-party sites
            self._robots_cache[domain_key] = False
            return False

    async def discover(
        self,
        client: httpx.AsyncClient,
        destination: DestinationSpec,
        *,
        limit: int = 8,
    ) -> SourceFetchResult:
        candidates: List[DiscoveredImageCandidate] = []
        errors: List[str] = []

        if not destination.official_urls:
            return SourceFetchResult(
                source_platform=self.platform_name,
                executed=True,
                candidates=[],
            )

        for site_url in destination.official_urls[:2]:
            allowed = await self._is_allowed_by_robots(client, site_url)
            if not allowed:
                errors.append(f"Skipped {site_url}: disallowed or unreachable per robots.txt compliance check.")
                continue

            try:
                resp = await client.get(
                    site_url,
                    headers={"User-Agent": settings.WIKIMEDIA_USER_AGENT},
                    follow_redirects=True,
                    timeout=10.0,
                )
                if resp.status_code >= 400:
                    errors.append(f"{site_url} returned HTTP {resp.status_code}")
                    continue
                html_text = resp.text
            except Exception as exc:
                errors.append(f"Fetch failed for {site_url}: {exc}")
                continue

            # Check if page declares an explicit Creative Commons license
            lower_html = html_text.lower()
            has_cc_license = "creativecommons.org/licenses/" in lower_html or "cc by" in lower_html
            raw_license = (
                "CC BY 4.0"
                if "creativecommons.org/licenses/by/4.0" in lower_html
                else "Copyright / Permission Required (Official Portal)"
            )

            for match in _IMG_SRC_RE.finditer(html_text):
                src = match.group(1).strip()
                if not src or src.startswith("data:"):
                    continue
                full_url = urljoin(site_url, src)
                if full_url.lower().endswith((".svg", ".ico", ".gif")):
                    continue
                tag_html = match.group(0)
                alt_match = _ALT_RE.search(tag_html)
                alt_text = (alt_match.group(1).strip() if alt_match else "") or Path(urlparse(full_url).path).name
                haystack = f"{alt_text} {full_url}".lower()
                if destination.relevance_keywords and not any(
                    kw in haystack for kw in destination.relevance_keywords
                ):
                    continue

                candidates.append(
                    DiscoveredImageCandidate(
                        source_platform=self.platform_name,
                        source_item_id=str(abs(hash(full_url))),
                        destination_id=destination.destination_id,
                        title=alt_text,
                        image_url=full_url,
                        thumbnail_url=full_url,
                        original_source_page=site_url,
                        photographer="Bangladesh Tourism Board / Official Portal",
                        raw_license=raw_license,
                        copyrighted_flag=None if has_cc_license else "true",
                        image_width=0,
                        image_height=0,
                        image_format="JPEG" if full_url.lower().endswith((".jpg", ".jpeg")) else "UNKNOWN",
                        description=f"Official portal reference discovered on {site_url}",
                        extra_metadata={"robots_checked": True, "explicit_cc_found": has_cc_license},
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
