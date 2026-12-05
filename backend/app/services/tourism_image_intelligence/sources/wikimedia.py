"""
Wikimedia Commons + Wikipedia MediaWiki API Deep Source Adapter.

Uses official MediaWiki APIs only (no HTML scraping):
1. `action=query&list=categorymembers` on destination categories (`cmtype=file` and 1-level `cmtype=subcat`).
2. `en.wikipedia.org/w/api.php` `prop=images` on verified destination Wikipedia articles (resolves to Commons `File:` metadata).
3. `action=query&list=search` across all `destination.search_queries` in File namespace (`srnamespace=6`).
4. Batched `prop=imageinfo` (`iiprop=url|size|mime|extmetadata`) for complete license, attribution, and dimension inspection.
"""

from __future__ import annotations

import html
import re
from typing import Any, List

import httpx

from app.core.config import settings
from app.services.tourism_image_intelligence.destinations_catalog import DestinationSpec
from app.services.tourism_image_intelligence.quality_and_dedup import is_likely_non_photo_asset
from app.services.tourism_image_intelligence.sources.base import (
    BaseImageSource,
    DiscoveredImageCandidate,
    SourceFetchResult,
)

WIKIMEDIA_API_URL = "https://commons.wikimedia.org/w/api.php"
WIKIPEDIA_API_URL = "https://en.wikipedia.org/w/api.php"
_HTML_TAG_RE = re.compile(r"<[^>]+>")

_EXCLUDED_SUBCAT_TERMS = (
    "map",
    "people",
    "politician",
    "election",
    "flag",
    "coat of arms",
    "logo",
    "newspaper",
    "upazila",
    "union",
    "school",
    "college",
    "hospital",
    "grave",
    "cemetery",
)

WIKIPEDIA_ARTICLE_MAP = {
    "coxs-bazar": ["Cox's Bazar", "Inani Beach", "Himchari National Park"],
    "sajek-valley": ["Sajek Valley"],
    "saint-martin": ["St. Martin's Island"],
    "sundarbans": ["Sundarbans", "Sundarbans National Park"],
    "bandarban": ["Bandarban District", "Nilgiri Hills (Bandarban)", "Boga Lake", "Buddha Dhatu Jadi"],
    "rangamati": ["Rangamati", "Kaptai Lake"],
    "khagrachari": ["Khagrachhari District", "Alutila Cave"],
    "sylhet": ["Sylhet", "Malnicherra Tea Estate"],
    "jaflong": ["Jaflong"],
    "ratargul": ["Ratargul Swamp Forest"],
    "bisnakandi": ["Bichnakandi"],
    "lalakhal": ["Lalakhal"],
    "kuakata": ["Kuakata", "Kuakata Sea Beach"],
    "sreemangal": ["Sreemangal Upazila", "Lawachara National Park"],
    "madhabkunda": ["Madhabkunda waterfall"],
    "tanguar-haor": ["Tanguar Haor"],
    "sonargaon": ["Sonargaon", "Panam Nagar"],
    "paharpur": ["Somapura Mahavihara"],
    "mahasthangarh": ["Mahasthangarh"],
    "bagerhat-sixty-dome": ["Sixty Dome Mosque", "Mosque City of Bagerhat"],
    "sada-pathor": ["Bholaganj"],
    "nikli-haor": ["Nikli Upazila"],
    "kantajew-temple": ["Kantajew Temple"],
    "lalbagh-fort": ["Lalbagh Fort"],
}


def _clean_html(raw: Any) -> str:
    if raw is None:
        return ""
    text = html.unescape(str(raw))
    text = _HTML_TAG_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def _mime_to_format(mime: str) -> str:
    m = (mime or "").lower().strip()
    if m in ("image/jpeg", "image/jpg"):
        return "JPEG"
    if m == "image/png":
        return "PNG"
    if m == "image/webp":
        return "WEBP"
    if m == "image/svg+xml":
        return "SVG"
    if m == "image/gif":
        return "GIF"
    if m == "image/tiff":
        return "TIFF"
    return m.split("/")[-1].upper() if "/" in m else "UNKNOWN"


class WikimediaCommonsSource(BaseImageSource):
    platform_name = "wikimedia_commons"

    async def _fetch_category_files(
        self,
        client: httpx.AsyncClient,
        category: str,
        headers: dict[str, str],
        *,
        cmlimit: int = 35,
    ) -> List[str]:
        resp = await client.get(
            WIKIMEDIA_API_URL,
            params={
                "action": "query",
                "list": "categorymembers",
                "cmtitle": category,
                "cmtype": "file",
                "cmlimit": cmlimit,
                "format": "json",
            },
            headers=headers,
        )
        resp.raise_for_status()
        return [m.get("title") for m in resp.json().get("query", {}).get("categorymembers", []) if m.get("title")]

    async def _fetch_subcategories(
        self,
        client: httpx.AsyncClient,
        category: str,
        headers: dict[str, str],
        *,
        max_subcats: int = 6,
    ) -> List[str]:
        resp = await client.get(
            WIKIMEDIA_API_URL,
            params={
                "action": "query",
                "list": "categorymembers",
                "cmtitle": category,
                "cmtype": "subcat",
                "cmlimit": 20,
                "format": "json",
            },
            headers=headers,
        )
        resp.raise_for_status()
        subcats: List[str] = []
        for m in resp.json().get("query", {}).get("categorymembers", []):
            title = m.get("title") or ""
            low = title.lower()
            if title and not any(bad in low for bad in _EXCLUDED_SUBCAT_TERMS):
                subcats.append(title)
            if len(subcats) >= max_subcats:
                break
        return subcats

    async def _fetch_wikipedia_images(
        self,
        client: httpx.AsyncClient,
        article_titles: List[str],
        headers: dict[str, str],
    ) -> List[str]:
        if not article_titles:
            return []
        resp = await client.get(
            WIKIPEDIA_API_URL,
            params={
                "action": "query",
                "titles": "|".join(article_titles),
                "prop": "images",
                "imlimit": 50,
                "redirects": 1,
                "format": "json",
            },
            headers=headers,
        )
        resp.raise_for_status()
        pages = resp.json().get("query", {}).get("pages", {})
        files: List[str] = []
        for page in pages.values():
            for img in page.get("images") or []:
                t = img.get("title") or ""
                if t and not t.lower().endswith((".svg", ".ogg", ".ogv", ".webm", ".pdf")):
                    files.append(t)
        return files

    async def discover(
        self,
        client: httpx.AsyncClient,
        destination: DestinationSpec,
        *,
        limit: int = 20,
    ) -> SourceFetchResult:
        headers = {"User-Agent": settings.WIKIMEDIA_USER_AGENT}
        titles: List[str] = []
        seen_titles = set()
        errors: List[str] = []
        target_pool = max(limit * 3, 45)

        def _add_titles(new_titles: List[str]) -> None:
            for t in new_titles:
                if not t or t in seen_titles:
                    continue
                if t.lower().endswith((".svg", ".pdf", ".ogv", ".webm", ".ogg", ".tif", ".tiff")):
                    continue
                if is_likely_non_photo_asset(t):
                    continue
                seen_titles.add(t)
                titles.append(t)

        # 1. Curated Wikipedia article images (high landmark precision)
        wiki_articles = WIKIPEDIA_ARTICLE_MAP.get(destination.destination_id, [destination.name])
        try:
            wiki_files = await self._fetch_wikipedia_images(client, wiki_articles, headers)
            _add_titles(wiki_files)
        except Exception as exc:
            errors.append(f"Wikipedia article images query failed: {exc}")

        # 2. Primary Wikimedia Commons categories + 1-level subcategory traversal
        for cat in destination.wikimedia_categories:
            if len(titles) >= target_pool:
                break
            try:
                _add_titles(await self._fetch_category_files(client, cat, headers, cmlimit=35))
                if len(titles) < target_pool:
                    subcats = await self._fetch_subcategories(client, cat, headers, max_subcats=5)
                    for sub in subcats:
                        if len(titles) >= target_pool:
                            break
                        try:
                            _add_titles(await self._fetch_category_files(client, sub, headers, cmlimit=20))
                        except Exception as sub_exc:
                            errors.append(f"Subcategory {sub} failed: {sub_exc}")
            except Exception as exc:
                errors.append(f"Category {cat} query failed: {exc}")

        # 3. Multi-query MediaWiki File search across all search queries
        for query in destination.search_queries:
            if len(titles) >= target_pool:
                break
            try:
                resp = await client.get(
                    WIKIMEDIA_API_URL,
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": query,
                        "srnamespace": 6,
                        "srlimit": 25,
                        "format": "json",
                    },
                    headers=headers,
                )
                resp.raise_for_status()
                hits = resp.json().get("query", {}).get("search", [])
                _add_titles([h.get("title") for h in hits if h.get("title")])
            except Exception as exc:
                errors.append(f"Search query '{query}' failed: {exc}")

        if not titles:
            return SourceFetchResult(
                source_platform=self.platform_name,
                executed=True,
                candidates=[],
                errors=errors,
            )

        candidates: List[DiscoveredImageCandidate] = []
        for i in range(0, min(len(titles), target_pool), 20):
            batch = titles[i : i + 20]
            try:
                resp = await client.get(
                    WIKIMEDIA_API_URL,
                    params={
                        "action": "query",
                        "titles": "|".join(batch),
                        "prop": "imageinfo|categories",
                        "iiprop": "url|size|mime|extmetadata",
                        "iiurlwidth": 1280,
                        "cllimit": 10,
                        "format": "json",
                    },
                    headers=headers,
                )
                resp.raise_for_status()
                pages = resp.json().get("query", {}).get("pages", {})
            except Exception as exc:
                errors.append(f"imageinfo batch failed: {exc}")
                continue

            for page_id, page in pages.items():
                if str(page_id).startswith("-"):
                    continue
                infos = page.get("imageinfo") or []
                if not infos:
                    continue
                info = infos[0]
                mime = (info.get("mime") or "").lower()
                if not mime.startswith("image/") or "svg" in mime or "tiff" in mime or "gif" in mime:
                    continue

                ext = info.get("extmetadata") or {}
                raw_title = (page.get("title") or "").replace("File:", "", 1).rsplit(".", 1)[0]
                obj_name = _clean_html((ext.get("ObjectName") or {}).get("value"))
                display_title = obj_name or raw_title.replace("_", " ")

                artist = _clean_html((ext.get("Artist") or {}).get("value")) or "Wikimedia Commons Contributor"
                if len(artist) > 180:
                    artist = artist[:177] + "..."

                license_short = _clean_html((ext.get("LicenseShortName") or {}).get("value"))
                license_url = _clean_html((ext.get("LicenseUrl") or {}).get("value")) or None
                copyrighted_flag = _clean_html((ext.get("Copyrighted") or {}).get("value"))
                description = _clean_html((ext.get("ImageDescription") or {}).get("value"))
                explicit_attr = _clean_html((ext.get("Attribution") or {}).get("value")) or None
                cats = [
                    c.get("title", "").replace("Category:", "")
                    for c in (page.get("categories") or [])
                ]

                candidates.append(
                    DiscoveredImageCandidate(
                        source_platform=self.platform_name,
                        source_item_id=str(page_id),
                        destination_id=destination.destination_id,
                        title=display_title,
                        image_url=info.get("url") or "",
                        thumbnail_url=info.get("thumburl") or info.get("url"),
                        original_source_page=info.get("descriptionurl")
                        or f"https://commons.wikimedia.org/wiki/{page.get('title', '').replace(' ', '_')}",
                        photographer=artist,
                        raw_license=license_short,
                        license_url=license_url,
                        copyrighted_flag=copyrighted_flag,
                        image_width=int(info.get("width") or 0),
                        image_height=int(info.get("height") or 0),
                        image_format=_mime_to_format(mime),
                        description=description[:500],
                        tags=cats,
                        explicit_attribution=explicit_attr,
                        extra_metadata={
                            "media_type": info.get("mediatype"),
                            "mime": mime,
                            "wikimedia_title": page.get("title"),
                        },
                    )
                )
                if len(candidates) >= limit:
                    break
            if len(candidates) >= limit:
                break

        return SourceFetchResult(
            source_platform=self.platform_name,
            executed=True,
            candidates=candidates,
            errors=errors,
        )
