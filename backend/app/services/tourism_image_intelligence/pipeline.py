"""
Bangladesh Tourism Image Intelligence Pipeline Orchestrator.

Coordinates:
1. Seeding verified destinations into the isolated research database.
2. Multi-source image discovery (Wikimedia Commons, Openverse, Pexels, Pixabay, Unsplash, Flickr, Official Portals).
3. Strict license verification (never assuming free-to-view == free-to-use).
4. Non-photo exclusion, scene classification, and resolution checks.
5. Legal-only download + true image byte inspection + thumbnail generation + Unsplash download tracking.
6. Exact (URL & SHA-256) and perceptual (64-bit dHash) duplicate detection.
7. Staging & Cloudflare R2 storage for legally permitted assets only.
8. Destination gallery generation and JSON/CSV metadata exports.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.tourism_image_research import (
    ResearchDestination,
    ResearchDiscoveryRun,
    ResearchImage,
)
from app.services.tourism_image_intelligence.destinations_catalog import (
    DestinationSpec,
    VERIFIED_DESTINATIONS,
    resolve_destination_ids,
)
from app.services.tourism_image_intelligence.exporter import (
    export_all_artifacts_to_r2,
    generate_destination_gallery,
)
from app.services.tourism_image_intelligence.license_verifier import (
    build_attribution_text,
    verify_license,
)
from app.services.tourism_image_intelligence.quality_and_dedup import (
    assess_resolution,
    classify_scene,
    compute_dhash,
    compute_sha256,
    create_thumbnail_jpeg,
    hamming_distance_hex,
    hash_canonical_url,
    inspect_image_bytes,
    is_likely_non_photo_asset,
)
from app.services.tourism_image_intelligence.r2_storage import TourismR2Storage
from app.services.tourism_image_intelligence.sources import DEFAULT_SOURCE_ORDER, SOURCE_REGISTRY
from app.services.tourism_image_intelligence.sources.base import DiscoveredImageCandidate

logger = logging.getLogger(__name__)


async def sync_verified_destinations(db: AsyncSession) -> int:
    """Upsert all verified Bangladesh tourist destinations into the research database."""
    existing = {
        row.destination_id: row
        for row in (await db.execute(select(ResearchDestination))).scalars().all()
    }
    count = 0
    for spec in VERIFIED_DESTINATIONS:
        row = existing.get(spec.destination_id)
        if row:
            row.name = spec.name
            row.bengali_name = spec.bengali_name
            row.division = spec.division
            row.district = spec.district
            row.primary_scene = spec.primary_scene
            row.scene_tags = list(spec.scene_tags)
            row.search_queries = list(spec.search_queries)
            row.wikimedia_categories = list(spec.wikimedia_categories)
            row.official_urls = list(spec.official_urls)
            row.is_verified_destination = True
        else:
            db.add(
                ResearchDestination(
                    destination_id=spec.destination_id,
                    name=spec.name,
                    bengali_name=spec.bengali_name,
                    division=spec.division,
                    district=spec.district,
                    primary_scene=spec.primary_scene,
                    scene_tags=list(spec.scene_tags),
                    search_queries=list(spec.search_queries),
                    wikimedia_categories=list(spec.wikimedia_categories),
                    official_urls=list(spec.official_urls),
                    is_verified_destination=True,
                )
            )
            count += 1
    await db.flush()
    return count


def _make_deterministic_image_id(source_platform: str, source_item_id: str, original_source_page: str) -> str:
    seed = f"{source_platform}:{source_item_id or original_source_page}"
    return f"{source_platform[:4]}-{uuid.uuid5(uuid.NAMESPACE_URL, seed).hex[:16]}"


class TourismImagePipeline:
    """End-to-end discovery, compliance verification, deduplication, and R2 sync pipeline."""

    def __init__(
        self,
        *,
        r2_storage: TourismR2Storage | None = None,
        per_source_limit: int = 8,
        dhash_threshold: int = 6,
    ) -> None:
        self.r2_storage = r2_storage or TourismR2Storage()
        self.per_source_limit = per_source_limit
        self.dhash_threshold = dhash_threshold

    async def _download_permitted_bytes(
        self,
        client: httpx.AsyncClient,
        candidate: DiscoveredImageCandidate,
    ) -> Optional[bytes]:
        # Respect Unsplash API download_location tracking if applicable
        dl_loc = (candidate.extra_metadata or {}).get("download_location")
        if candidate.source_platform == "unsplash" and dl_loc and settings.UNSPLASH_ACCESS_KEY:
            try:
                await client.get(
                    dl_loc,
                    headers={"Authorization": f"Client-ID {settings.UNSPLASH_ACCESS_KEY}"},
                    timeout=8.0,
                )
            except Exception:
                pass

        from urllib.parse import urlparse

        urls_to_try = [candidate.image_url]
        if candidate.thumbnail_url and candidate.thumbnail_url != candidate.image_url:
            # Only add thumbnail fallback if on a different CDN host or original is likely huge
            if urlparse(candidate.thumbnail_url).netloc != urlparse(candidate.image_url).netloc:
                urls_to_try.append(candidate.thumbnail_url)

        for target_url in urls_to_try:
            try:
                resp = await client.get(
                    target_url,
                    headers={"User-Agent": settings.WIKIMEDIA_USER_AGENT},
                    follow_redirects=True,
                    timeout=httpx.Timeout(6.0, connect=4.0),
                )
                resp.raise_for_status()
                ct = (resp.headers.get("content-type") or "").lower()
                if ct and not ct.startswith("image/"):
                    continue
                if len(resp.content) > 15 * 1024 * 1024:
                    continue
                return resp.content
            except httpx.TimeoutException as exc:
                logger.debug(f"Download timed out for {target_url}: {exc}")
                # If this host timed out, avoid immediately hammering the same host again
                continue
            except Exception as exc:
                logger.debug(f"Download failed for {target_url}: {exc}")
        return None

    async def run(
        self,
        db: AsyncSession,
        *,
        destination_ids: Optional[List[str]] = None,
        sources: Optional[List[str]] = None,
        per_source_limit: Optional[int] = None,
        download_permitted_assets: bool = True,
        progress_callback: Optional[Callable[[int, int, Dict[str, Any]], None]] = None,
    ) -> Dict[str, Any]:
        await sync_verified_destinations(db)

        target_destinations: List[DestinationSpec] = resolve_destination_ids(destination_ids)
        if not target_destinations:
            raise ValueError("No matching verified Bangladesh destinations found.")

        requested_sources = [s for s in (sources or DEFAULT_SOURCE_ORDER) if s in SOURCE_REGISTRY]
        limit = per_source_limit or self.per_source_limit

        run_record = ResearchDiscoveryRun(
            destination_ids=[d.destination_id for d in target_destinations],
            sources_requested=requested_sources,
            sources_executed=[],
            sources_skipped={},
            status="running",
        )
        db.add(run_record)
        await db.flush()

        # Preload existing hashes for cross-run duplicate detection
        existing_rows = (await db.execute(select(ResearchImage))).scalars().all()
        url_hash_index: Dict[str, str] = {r.canonical_url_hash: r.image_id for r in existing_rows}
        sha_index: Dict[str, str] = {r.sha256_hash: r.image_id for r in existing_rows if r.sha256_hash}
        dhash_index: List[tuple[str, str]] = [
            (r.image_id, r.perceptual_hash) for r in existing_rows if r.perceptual_hash
        ]
        platform_page_seen = {(r.source_platform, r.original_source_page): r.image_id for r in existing_rows}

        executed_sources_set = set()
        skipped_sources: Dict[str, str] = {}
        destination_summaries: Dict[str, Dict[str, Any]] = {}

        totals = {
            "discovered": 0,
            "legal_permitted": 0,
            "rejected_license": 0,
            "rejected_resolution": 0,
            "duplicates": 0,
            "downloaded": 0,
            "r2_uploaded": 0,
        }

        total_destinations = len(target_destinations)
        async with httpx.AsyncClient(timeout=20.0) as client:
            for idx, dest in enumerate(target_destinations, start=1):
                dest_stats = {
                    "destination_id": dest.destination_id,
                    "name": dest.name,
                    "discovered": 0,
                    "legal_permitted": 0,
                    "rejected_license": 0,
                    "rejected_resolution": 0,
                    "duplicates": 0,
                    "downloaded": 0,
                    "r2_uploaded": 0,
                    "by_source": {},
                }

                # 1. Discover from all requested sources concurrently for this destination
                source_results = await asyncio.gather(
                    *(SOURCE_REGISTRY[src_name].discover(client, dest, limit=limit) for src_name in requested_sources)
                )

                # 2. Pre-evaluate licenses, scene tags, and URL-level duplicates
                prepared_items = []
                seen_in_dest_batch = set()
                for src_name, fetch_res in zip(requested_sources, source_results):
                    if not fetch_res.executed:
                        skipped_sources[src_name] = fetch_res.skipped_reason or "Skipped"
                        continue
                    executed_sources_set.add(src_name)
                    dest_stats["by_source"][src_name] = {
                        "fetched": len(fetch_res.candidates),
                        "errors": fetch_res.errors,
                    }

                    for cand in fetch_res.candidates:
                        key_pair = (cand.source_platform, cand.original_source_page)
                        if key_pair in platform_page_seen or key_pair in seen_in_dest_batch:
                            continue
                        if is_likely_non_photo_asset(cand.title, cand.description):
                            continue
                        seen_in_dest_batch.add(key_pair)

                        image_id = _make_deterministic_image_id(
                            cand.source_platform, cand.source_item_id, cand.original_source_page
                        )
                        url_hash = hash_canonical_url(cand.image_url)
                        lic = verify_license(
                            cand.raw_license,
                            source_platform=cand.source_platform,
                            license_url=cand.license_url,
                            copyrighted_flag=cand.copyrighted_flag,
                        )
                        res_check = assess_resolution(
                            cand.image_width,
                            cand.image_height,
                            cand.image_format,
                            min_width=settings.TOURISM_IMAGE_MIN_WIDTH,
                            min_height=settings.TOURISM_IMAGE_MIN_HEIGHT,
                            high_width=settings.TOURISM_IMAGE_HIGH_RES_WIDTH,
                            high_height=settings.TOURISM_IMAGE_HIGH_RES_HEIGHT,
                        )
                        url_dup_of = url_hash_index.get(url_hash)
                        can_attempt_download = (
                            download_permitted_assets
                            and lic.legally_downloadable
                            and lic.commercial_use_allowed
                            and url_dup_of is None
                            and (res_check.passed or (cand.image_width == 0 and cand.image_height == 0))
                        )
                        prepared_items.append((cand, image_id, url_hash, lic, res_check, url_dup_of, can_attempt_download))

                # 3. Concurrently download ONLY legally permitted candidate bytes
                dl_sem = asyncio.Semaphore(6)

                async def _bounded_download(c: DiscoveredImageCandidate, allow: bool) -> Optional[bytes]:
                    if not allow:
                        return None
                    async with dl_sem:
                        return await self._download_permitted_bytes(client, c)

                downloaded_payloads = await asyncio.gather(
                    *(_bounded_download(item[0], item[6]) for item in prepared_items)
                )

                # 4. Deterministic hash/perceptual dedup, thumbnailing, R2 storage, and DB staging
                for (cand, image_id, url_hash, lic, res_check, url_dup_of, _), raw_bytes in zip(
                    prepared_items, downloaded_payloads
                ):
                    totals["discovered"] += 1
                    dest_stats["discovered"] += 1

                    attribution_text = build_attribution_text(
                        title=cand.title,
                        photographer=cand.photographer,
                        source_platform=cand.source_platform,
                        normalized_license=lic.normalized_license,
                        original_source_page=cand.original_source_page,
                        license_url=lic.license_url,
                    )
                    scene_category, scene_tags = classify_scene(
                        title=cand.title,
                        description=cand.description,
                        tags=cand.tags,
                        destination_primary_scene=dest.primary_scene,
                        destination_scene_tags=dest.scene_tags,
                    )

                    is_dup = url_dup_of is not None
                    dup_of: Optional[str] = url_dup_of
                    if not is_dup and url_hash in url_hash_index:
                        is_dup = True
                        dup_of = url_hash_index[url_hash]

                    sha_hash: Optional[str] = None
                    d_hash: Optional[str] = None
                    file_size: Optional[int] = None
                    local_file_path: Optional[str] = None
                    local_thumb_path: Optional[str] = None
                    r2_bucket: Optional[str] = None
                    r2_key: Optional[str] = None
                    r2_thumb_key: Optional[str] = None
                    r2_url: Optional[str] = None
                    r2_thumb_url: Optional[str] = None
                    r2_uploaded = False

                    actual_w = cand.image_width
                    actual_h = cand.image_height
                    actual_fmt = cand.image_format

                    if raw_bytes and not is_dup:
                        try:
                            actual_w, actual_h, actual_fmt = inspect_image_bytes(raw_bytes)
                            res_check = assess_resolution(
                                actual_w,
                                actual_h,
                                actual_fmt,
                                min_width=settings.TOURISM_IMAGE_MIN_WIDTH,
                                min_height=settings.TOURISM_IMAGE_MIN_HEIGHT,
                                high_width=settings.TOURISM_IMAGE_HIGH_RES_WIDTH,
                                high_height=settings.TOURISM_IMAGE_HIGH_RES_HEIGHT,
                            )
                            file_size = len(raw_bytes)
                            sha_hash = compute_sha256(raw_bytes)
                            d_hash = compute_dhash(raw_bytes)

                            if sha_hash in sha_index:
                                is_dup = True
                                dup_of = sha_index[sha_hash]
                            elif d_hash:
                                for prev_id, prev_dhash in dhash_index:
                                    if hamming_distance_hex(d_hash, prev_dhash) <= self.dhash_threshold:
                                        is_dup = True
                                        dup_of = prev_id
                                        break

                            if res_check.passed and not is_dup:
                                thumb_bytes = create_thumbnail_jpeg(raw_bytes)
                                stored = self.r2_storage.store_permitted_image_asset(
                                    destination_id=dest.destination_id,
                                    image_id=image_id,
                                    image_bytes=raw_bytes,
                                    thumbnail_bytes=thumb_bytes,
                                    image_format=actual_fmt,
                                    legally_downloadable=lic.legally_downloadable,
                                    commercial_use_allowed=lic.commercial_use_allowed,
                                )
                                local_file_path = stored["local_file_path"]
                                local_thumb_path = stored["local_thumbnail_path"]
                                r2_bucket = stored["r2_bucket"]
                                r2_key = stored["r2_key"]
                                r2_thumb_key = stored["r2_thumbnail_key"]
                                r2_url = stored["r2_url"]
                                r2_thumb_url = stored["r2_thumbnail_url"]
                                r2_uploaded = bool(stored["r2_uploaded"])
                                totals["downloaded"] += 1
                                dest_stats["downloaded"] += 1
                                if r2_uploaded:
                                    totals["r2_uploaded"] += 1
                                    dest_stats["r2_uploaded"] += 1
                        except Exception as exc:
                            logger.debug(f"Byte inspection failed for {cand.image_url}: {exc}")

                    approval_status = "pending"
                    rejection_reason: Optional[str] = None
                    if not lic.legally_downloadable:
                        approval_status = "rejected"
                        rejection_reason = lic.legal_notes
                        totals["rejected_license"] += 1
                        dest_stats["rejected_license"] += 1
                    else:
                        totals["legal_permitted"] += 1
                        dest_stats["legal_permitted"] += 1
                        if is_dup:
                            approval_status = "rejected"
                            rejection_reason = f"Duplicate of {dup_of}"
                            totals["duplicates"] += 1
                            dest_stats["duplicates"] += 1
                        elif not res_check.passed:
                            approval_status = "rejected"
                            rejection_reason = res_check.reason
                            totals["rejected_resolution"] += 1
                            dest_stats["rejected_resolution"] += 1

                    record = ResearchImage(
                        image_id=image_id,
                        destination_id=dest.destination_id,
                        title=cand.title,
                        image_url=cand.image_url,
                        thumbnail_url=cand.thumbnail_url,
                        source_platform=cand.source_platform,
                        original_source_page=cand.original_source_page,
                        photographer=cand.photographer,
                        attribution=attribution_text,
                        license=lic.normalized_license,
                        commercial_use_allowed=lic.commercial_use_allowed,
                        modification_allowed=lic.modification_allowed,
                        image_width=actual_w,
                        image_height=actual_h,
                        image_format=actual_fmt,
                        retrieval_date=datetime.now(timezone.utc),
                        scene_category=scene_category,
                        scene_tags=scene_tags,
                        resolution_tier=res_check.tier,
                        resolution_passed=res_check.passed,
                        aspect_ratio=res_check.aspect_ratio,
                        megapixels=res_check.megapixels,
                        file_size_bytes=file_size,
                        license_verified=lic.license_verified,
                        legally_downloadable=lic.legally_downloadable,
                        license_url=lic.license_url,
                        legal_notes=lic.legal_notes,
                        canonical_url_hash=url_hash,
                        sha256_hash=sha_hash,
                        perceptual_hash=d_hash,
                        is_duplicate=is_dup,
                        duplicate_of_image_id=dup_of,
                        approval_status=approval_status,
                        rejection_reason=rejection_reason,
                        local_file_path=local_file_path,
                        local_thumbnail_path=local_thumb_path,
                        r2_bucket=r2_bucket,
                        r2_key=r2_key,
                        r2_thumbnail_key=r2_thumb_key,
                        r2_url=r2_url,
                        r2_thumbnail_url=r2_thumb_url,
                        r2_uploaded=r2_uploaded,
                        metadata_json=cand.extra_metadata,
                    )
                    db.add(record)
                    platform_page_seen[(cand.source_platform, cand.original_source_page)] = image_id
                    if not is_dup:
                        url_hash_index.setdefault(url_hash, image_id)
                        if sha_hash:
                            sha_index.setdefault(sha_hash, image_id)
                        if d_hash:
                            dhash_index.append((image_id, d_hash))

                await db.flush()
                gallery = await generate_destination_gallery(
                    db,
                    dest.destination_id,
                    include_pending_verified=True,
                    r2_storage=self.r2_storage,
                )
                dest_stats["gallery_image_count"] = gallery["image_count"]
                destination_summaries[dest.destination_id] = dest_stats

                # Commit incrementally after each destination so progress is durable one-by-one
                run_record.sources_executed = sorted(executed_sources_set)
                run_record.sources_skipped = skipped_sources
                run_record.total_discovered = totals["discovered"]
                run_record.total_legal_permitted = totals["legal_permitted"]
                run_record.total_rejected_license = totals["rejected_license"]
                run_record.total_rejected_resolution = totals["rejected_resolution"]
                run_record.total_duplicates = totals["duplicates"]
                run_record.total_downloaded = totals["downloaded"]
                run_record.total_r2_uploaded = totals["r2_uploaded"]
                await db.commit()

                if progress_callback is not None:
                    progress_callback(idx, total_destinations, dest_stats)

        export_result = await export_all_artifacts_to_r2(db, r2_storage=self.r2_storage)

        run_record.sources_executed = sorted(executed_sources_set)
        run_record.sources_skipped = skipped_sources
        run_record.total_discovered = totals["discovered"]
        run_record.total_legal_permitted = totals["legal_permitted"]
        run_record.total_rejected_license = totals["rejected_license"]
        run_record.total_rejected_resolution = totals["rejected_resolution"]
        run_record.total_duplicates = totals["duplicates"]
        run_record.total_downloaded = totals["downloaded"]
        run_record.total_r2_uploaded = totals["r2_uploaded"]
        run_record.status = "completed"
        run_record.completed_at = datetime.now(timezone.utc)
        run_record.summary_json = {
            "destinations": destination_summaries,
            "r2_configured": self.r2_storage.cfg.is_configured,
            "r2_bucket": self.r2_storage.cfg.bucket_name,
            "exports": export_result,
        }
        await db.commit()

        return {
            "run_id": run_record.run_id,
            "status": "completed",
            "r2_configured": self.r2_storage.cfg.is_configured,
            "r2_bucket": self.r2_storage.cfg.bucket_name,
            "r2_staging_dir": self.r2_storage.staging_root.as_posix(),
            "sources_executed": run_record.sources_executed,
            "sources_skipped": skipped_sources,
            "totals": totals,
            "destinations": destination_summaries,
            "exports": export_result,
        }


async def sync_staged_assets_to_r2(db: AsyncSession, r2_storage: TourismR2Storage | None = None) -> Dict[str, Any]:
    """Upload all legally permitted, locally staged assets + exports to Cloudflare R2."""
    storage = r2_storage or TourismR2Storage()
    if not storage.cfg.is_configured:
        return {
            "r2_configured": False,
            "uploaded_assets": 0,
            "message": (
                "Cloudflare R2 credentials (R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY) "
                "are not configured. Assets remain safely staged in local R2 layout."
            ),
            "staging_dir": storage.staging_root.as_posix(),
        }

    stmt = select(ResearchImage).where(
        ResearchImage.legally_downloadable == True,  # noqa: E712
        ResearchImage.commercial_use_allowed == True,  # noqa: E712
        ResearchImage.r2_uploaded == False,  # noqa: E712
        ResearchImage.local_file_path.is_not(None),
    )
    rows = (await db.execute(stmt)).scalars().all()
    uploaded = 0
    failed = 0
    for img in rows:
        img_path = Path(img.local_file_path) if img.local_file_path else None
        if not img_path or not img_path.exists():
            continue
        thumb_path = Path(img.local_thumbnail_path) if img.local_thumbnail_path else None
        thumb_bytes = thumb_path.read_bytes() if (thumb_path and thumb_path.exists()) else create_thumbnail_jpeg(img_path.read_bytes())
        stored = storage.store_permitted_image_asset(
            destination_id=img.destination_id,
            image_id=img.image_id,
            image_bytes=img_path.read_bytes(),
            thumbnail_bytes=thumb_bytes,
            image_format=img.image_format,
            legally_downloadable=img.legally_downloadable,
            commercial_use_allowed=img.commercial_use_allowed,
        )
        if stored["r2_uploaded"]:
            img.r2_bucket = stored["r2_bucket"]
            img.r2_key = stored["r2_key"]
            img.r2_thumbnail_key = stored["r2_thumbnail_key"]
            img.r2_url = stored["r2_url"]
            img.r2_thumbnail_url = stored["r2_thumbnail_url"]
            img.r2_uploaded = True
            uploaded += 1
        else:
            failed += 1

    exports = await export_all_artifacts_to_r2(db, r2_storage=storage)
    await db.commit()
    return {
        "r2_configured": True,
        "r2_bucket": storage.cfg.bucket_name,
        "uploaded_assets": uploaded,
        "failed_assets": failed,
        "exports": exports,
    }


async def backfill_missing_downloads(
    db: AsyncSession,
    *,
    destination_ids: Optional[List[str]] = None,
    r2_storage: TourismR2Storage | None = None,
    dhash_threshold: int = 6,
) -> Dict[str, Any]:
    """
    Retry downloading legally permitted, non-duplicate images whose binary download
    previously timed out (e.g., transient CDN throttling), then update hashes, galleries, and exports.
    """
    storage = r2_storage or TourismR2Storage()
    existing_rows = (await db.execute(select(ResearchImage))).scalars().all()
    sha_index: Dict[str, str] = {r.sha256_hash: r.image_id for r in existing_rows if r.sha256_hash}
    dhash_index: List[tuple[str, str]] = [
        (r.image_id, r.perceptual_hash) for r in existing_rows if r.perceptual_hash
    ]

    targets = [
        r
        for r in existing_rows
        if r.legally_downloadable
        and r.commercial_use_allowed
        and not r.is_duplicate
        and r.resolution_passed
        and not r.local_file_path
        and (not destination_ids or r.destination_id in destination_ids)
    ]

    attempted = len(targets)
    downloaded = 0
    duplicates_caught = 0
    rejected_resolution = 0
    failed = 0
    touched_dests = set()

    sem = asyncio.Semaphore(3)

    async def _fetch_one(client: httpx.AsyncClient, img: ResearchImage) -> tuple[ResearchImage, Optional[bytes]]:
        urls = [img.image_url]
        if img.thumbnail_url and img.thumbnail_url != img.image_url:
            urls.append(img.thumbnail_url)
        async with sem:
            for u in urls:
                try:
                    resp = await client.get(
                        u,
                        headers={"User-Agent": settings.WIKIMEDIA_USER_AGENT},
                        follow_redirects=True,
                        timeout=httpx.Timeout(12.0, connect=5.0),
                    )
                    if resp.status_code == 429:
                        await asyncio.sleep(1.5)
                        continue
                    resp.raise_for_status()
                    ct = (resp.headers.get("content-type") or "").lower()
                    if ct and not ct.startswith("image/"):
                        continue
                    if len(resp.content) > 15 * 1024 * 1024:
                        continue
                    return img, resp.content
                except Exception:
                    continue
        return img, None

    async with httpx.AsyncClient(timeout=15.0) as client:
        for i in range(0, len(targets), 12):
            batch = targets[i : i + 12]
            results = await asyncio.gather(*(_fetch_one(client, img) for img in batch))
            for img, raw_bytes in results:
                if not raw_bytes:
                    failed += 1
                    continue
                try:
                    w, h, fmt = inspect_image_bytes(raw_bytes)
                    res_check = assess_resolution(
                        w,
                        h,
                        fmt,
                        min_width=settings.TOURISM_IMAGE_MIN_WIDTH,
                        min_height=settings.TOURISM_IMAGE_MIN_HEIGHT,
                        high_width=settings.TOURISM_IMAGE_HIGH_RES_WIDTH,
                        high_height=settings.TOURISM_IMAGE_HIGH_RES_HEIGHT,
                    )
                    sha = compute_sha256(raw_bytes)
                    dhash = compute_dhash(raw_bytes)

                    dup_of: Optional[str] = sha_index.get(sha)
                    if not dup_of and dhash:
                        for prev_id, prev_d in dhash_index:
                            if hamming_distance_hex(dhash, prev_d) <= dhash_threshold:
                                dup_of = prev_id
                                break

                    img.image_width = w
                    img.image_height = h
                    img.image_format = fmt
                    img.resolution_tier = res_check.tier
                    img.resolution_passed = res_check.passed
                    img.aspect_ratio = res_check.aspect_ratio
                    img.megapixels = res_check.megapixels
                    img.file_size_bytes = len(raw_bytes)
                    img.sha256_hash = sha
                    img.perceptual_hash = dhash

                    if dup_of:
                        img.is_duplicate = True
                        img.duplicate_of_image_id = dup_of
                        img.approval_status = "rejected"
                        img.rejection_reason = f"Duplicate of {dup_of}"
                        duplicates_caught += 1
                        touched_dests.add(img.destination_id)
                        continue

                    if not res_check.passed:
                        img.approval_status = "rejected"
                        img.rejection_reason = res_check.reason
                        rejected_resolution += 1
                        touched_dests.add(img.destination_id)
                        continue

                    stored = storage.store_permitted_image_asset(
                        destination_id=img.destination_id,
                        image_id=img.image_id,
                        image_bytes=raw_bytes,
                        thumbnail_bytes=create_thumbnail_jpeg(raw_bytes),
                        image_format=fmt,
                        legally_downloadable=img.legally_downloadable,
                        commercial_use_allowed=img.commercial_use_allowed,
                    )
                    img.local_file_path = stored["local_file_path"]
                    img.local_thumbnail_path = stored["local_thumbnail_path"]
                    img.r2_bucket = stored["r2_bucket"]
                    img.r2_key = stored["r2_key"]
                    img.r2_thumbnail_key = stored["r2_thumbnail_key"]
                    img.r2_url = stored["r2_url"]
                    img.r2_thumbnail_url = stored["r2_thumbnail_url"]
                    img.r2_uploaded = bool(stored["r2_uploaded"])
                    sha_index[sha] = img.image_id
                    if dhash:
                        dhash_index.append((img.image_id, dhash))
                    downloaded += 1
                    touched_dests.add(img.destination_id)
                except Exception:
                    failed += 1
            await db.commit()

    for dest_id in sorted(touched_dests):
        await generate_destination_gallery(db, dest_id, include_pending_verified=True, r2_storage=storage)
    exports = await export_all_artifacts_to_r2(db, r2_storage=storage)
    await db.commit()
    return {
        "attempted": attempted,
        "downloaded": downloaded,
        "duplicates_caught": duplicates_caught,
        "rejected_resolution": rejected_resolution,
        "failed": failed,
        "exports": exports,
    }
