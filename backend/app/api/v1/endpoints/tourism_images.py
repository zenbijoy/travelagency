"""
Bangladesh Tourism Image Intelligence API Endpoints (/api/v1/tourism-images/...).

Uses the isolated `get_research_db` session so production hotel inventory is untouched.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse, Response
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.research_db import get_research_db
from app.models.tourism_image_research import (
    ResearchDestination,
    ResearchGallery,
    ResearchImage,
)
from app.schemas.common import StandardResponse
from app.schemas.tourism_images import (
    BulkImageReviewRequest,
    DestinationGalleryResponse,
    ImageReviewRequest,
    PipelineRunRequest,
    ResearchDestinationResponse,
    ResearchImageListResponse,
    ResearchImageResponse,
    SceneCategory,
    TourismImageStatsResponse,
)
from app.schemas.user import CurrentUser
from app.services.tourism_image_intelligence.exporter import (
    build_csv_export,
    build_json_export,
    generate_destination_gallery,
    query_images_for_export,
    serialize_image_record,
)
from app.services.tourism_image_intelligence.pipeline import (
    TourismImagePipeline,
    sync_staged_assets_to_r2,
    sync_verified_destinations,
)
from app.services.tourism_image_intelligence.r2_storage import TourismR2Storage, load_r2_runtime_config

router = APIRouter(prefix="/tourism-images", tags=["Tourism Image Intelligence"])


@router.get("/destinations", response_model=StandardResponse[List[ResearchDestinationResponse]])
async def list_research_destinations(
    db: AsyncSession = Depends(get_research_db),
):
    """List all verified Bangladesh tourist destinations with image intelligence counts."""
    await sync_verified_destinations(db)
    await db.commit()

    dests = (
        await db.execute(select(ResearchDestination).order_by(ResearchDestination.name.asc()))
    ).scalars().all()
    images = (await db.execute(select(ResearchImage))).scalars().all()

    counts: Dict[str, Dict[str, int]] = {}
    for img in images:
        c = counts.setdefault(
            img.destination_id, {"total": 0, "legal": 0, "approved": 0, "pending": 0}
        )
        c["total"] += 1
        if img.legally_downloadable and img.commercial_use_allowed and not img.is_duplicate:
            c["legal"] += 1
        if img.approval_status == "approved":
            c["approved"] += 1
        elif img.approval_status == "pending":
            c["pending"] += 1

    items = [
        ResearchDestinationResponse(
            destination_id=d.destination_id,
            name=d.name,
            bengali_name=d.bengali_name,
            division=d.division,
            district=d.district,
            primary_scene=d.primary_scene,
            scene_tags=list(d.scene_tags or []),
            is_verified_destination=d.is_verified_destination,
            total_images=counts.get(d.destination_id, {}).get("total", 0),
            legal_images=counts.get(d.destination_id, {}).get("legal", 0),
            approved_images=counts.get(d.destination_id, {}).get("approved", 0),
            pending_images=counts.get(d.destination_id, {}).get("pending", 0),
        )
        for d in dests
    ]
    return StandardResponse(
        success=True,
        message=f"Retrieved {len(items)} verified Bangladesh destinations",
        data=items,
    )


@router.get("/stats", response_model=StandardResponse[TourismImageStatsResponse])
async def get_research_stats(
    db: AsyncSession = Depends(get_research_db),
):
    """Summary compliance, resolution, deduplication, approval, and R2 sync metrics."""
    dest_count = (await db.execute(select(func.count()).select_from(ResearchDestination))).scalar() or 0
    imgs = (await db.execute(select(ResearchImage))).scalars().all()
    r2_cfg = load_r2_runtime_config()

    by_status: Dict[str, int] = {}
    by_scene: Dict[str, int] = {}
    by_source: Dict[str, int] = {}
    legal_permitted = 0
    license_rejected = 0
    duplicates = 0
    res_passed = 0
    downloaded = 0
    r2_uploaded = 0

    for img in imgs:
        by_status[img.approval_status] = by_status.get(img.approval_status, 0) + 1
        by_scene[img.scene_category] = by_scene.get(img.scene_category, 0) + 1
        by_source[img.source_platform] = by_source.get(img.source_platform, 0) + 1
        if img.legally_downloadable and img.commercial_use_allowed:
            legal_permitted += 1
        else:
            license_rejected += 1
        if img.is_duplicate:
            duplicates += 1
        if img.resolution_passed:
            res_passed += 1
        if img.local_file_path:
            downloaded += 1
        if img.r2_uploaded:
            r2_uploaded += 1

    return StandardResponse(
        success=True,
        message="Tourism image intelligence metrics retrieved",
        data=TourismImageStatsResponse(
            total_destinations=dest_count,
            total_images=len(imgs),
            legal_permitted=legal_permitted,
            license_rejected=license_rejected,
            duplicates_detected=duplicates,
            resolution_passed=res_passed,
            downloaded_count=downloaded,
            r2_uploaded_count=r2_uploaded,
            r2_configured=r2_cfg.is_configured,
            r2_bucket=r2_cfg.bucket_name,
            by_status=by_status,
            by_scene=by_scene,
            by_source=by_source,
        ),
    )


@router.get("/images", response_model=StandardResponse[ResearchImageListResponse])
async def search_research_images(
    destination_id: Optional[str] = Query(None, description="Filter by destination slug"),
    q: Optional[str] = Query(None, description="Search title, photographer, or license"),
    scene_category: Optional[SceneCategory] = Query(
        None,
        description="Filter by landscape, architecture, beach, mountain, forest, river, or heritage",
    ),
    source_platform: Optional[str] = Query(None),
    approval_status: Optional[str] = Query(None),
    commercial_only: Optional[bool] = Query(None),
    hide_duplicates: bool = Query(False),
    min_width: Optional[int] = Query(None, ge=0),
    min_height: Optional[int] = Query(None, ge=0),
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=100),
    db: AsyncSession = Depends(get_research_db),
):
    """Search and filter discovered tourism images by destination, scene, license, resolution, and status."""
    stmt = select(ResearchImage)
    if destination_id:
        stmt = stmt.where(ResearchImage.destination_id == destination_id)
    if scene_category:
        stmt = stmt.where(
            or_(
                ResearchImage.scene_category == scene_category,
                cast(ResearchImage.scene_tags, String).ilike(f'%"{scene_category}"%'),
            )
        )
    if source_platform:
        stmt = stmt.where(ResearchImage.source_platform == source_platform)
    if approval_status:
        stmt = stmt.where(ResearchImage.approval_status == approval_status)
    if commercial_only is True:
        stmt = stmt.where(
            ResearchImage.commercial_use_allowed == True,  # noqa: E712
            ResearchImage.legally_downloadable == True,  # noqa: E712
        )
    elif commercial_only is False:
        stmt = stmt.where(ResearchImage.commercial_use_allowed == False)  # noqa: E712
    if hide_duplicates:
        stmt = stmt.where(ResearchImage.is_duplicate == False)  # noqa: E712
    if min_width is not None:
        stmt = stmt.where(ResearchImage.image_width >= min_width)
    if min_height is not None:
        stmt = stmt.where(ResearchImage.image_height >= min_height)
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                ResearchImage.title.ilike(pattern),
                ResearchImage.photographer.ilike(pattern),
                ResearchImage.license.ilike(pattern),
                ResearchImage.destination_id.ilike(pattern),
            )
        )

    all_matching = (
        await db.execute(
            stmt.order_by(
                ResearchImage.resolution_passed.desc(),
                ResearchImage.image_width.desc(),
                ResearchImage.retrieval_date.desc(),
            )
        )
    ).scalars().all()
    total = len(all_matching)
    start = (page - 1) * page_size
    sliced = all_matching[start : start + page_size]

    return StandardResponse(
        success=True,
        message=f"Found {total} matching images",
        data=ResearchImageListResponse(
            total=total,
            page=page,
            page_size=page_size,
            items=[ResearchImageResponse.model_validate(serialize_image_record(img)) for img in sliced],
        ),
    )


@router.get("/images/{image_id}", response_model=StandardResponse[ResearchImageResponse])
async def get_research_image_detail(
    image_id: str,
    db: AsyncSession = Depends(get_research_db),
):
    img = (
        await db.execute(select(ResearchImage).where(ResearchImage.image_id == image_id))
    ).scalar_one_or_none()
    if not img:
        raise HTTPException(status_code=404, detail="Research image not found")
    return StandardResponse(
        success=True,
        message="Research image metadata retrieved",
        data=ResearchImageResponse.model_validate(serialize_image_record(img)),
    )


@router.get("/images/{image_id}/preview")
async def preview_staged_thumbnail(
    image_id: str,
    full: bool = Query(False),
    db: AsyncSession = Depends(get_research_db),
):
    """Serve locally staged thumbnail/image bytes for legally downloaded assets during admin review."""
    img = (
        await db.execute(select(ResearchImage).where(ResearchImage.image_id == image_id))
    ).scalar_one_or_none()
    if not img:
        raise HTTPException(status_code=404, detail="Image not found")
    if not (img.legally_downloadable and img.commercial_use_allowed):
        raise HTTPException(status_code=403, detail="Asset is not legally permitted for local preview")
    target = Path(img.local_file_path if full and img.local_file_path else (img.local_thumbnail_path or ""))
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Local staged asset not available")
    media_type = "image/jpeg" if target.suffix.lower() in (".jpg", ".jpeg") else f"image/{target.suffix.lstrip('.')}"
    return FileResponse(path=str(target), media_type=media_type)


@router.post("/pipeline/run", response_model=StandardResponse[Dict[str, Any]])
async def run_discovery_pipeline(
    payload: PipelineRunRequest,
    admin_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_research_db),
):
    """Trigger discovery, license verification, deduplication, download, and R2 sync."""
    pipeline = TourismImagePipeline(per_source_limit=payload.per_source_limit)
    result = await pipeline.run(
        db,
        destination_ids=payload.destination_ids,
        sources=payload.sources,
        per_source_limit=payload.per_source_limit,
        download_permitted_assets=payload.download_permitted_assets,
    )
    return StandardResponse(
        success=True,
        message=(
            f"Discovery pipeline completed by {admin_user.email or admin_user.id}: "
            f"{result['totals']['discovered']} discovered, {result['totals']['legal_permitted']} legal"
        ),
        data=result,
    )


@router.post("/images/{image_id}/review", response_model=StandardResponse[ResearchImageResponse])
async def review_research_image(
    image_id: str,
    payload: ImageReviewRequest,
    admin_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_research_db),
):
    """Approve, reject, or flag an image in the approval dashboard."""
    img = (
        await db.execute(select(ResearchImage).where(ResearchImage.image_id == image_id))
    ).scalar_one_or_none()
    if not img:
        raise HTTPException(status_code=404, detail="Research image not found")

    if payload.decision == "approved":
        if not (img.legally_downloadable and img.commercial_use_allowed and img.license_verified):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Cannot approve image without verified commercial-compatible license.",
            )
        if img.is_duplicate:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Cannot approve duplicate image (duplicate of {img.duplicate_of_image_id}).",
            )
        if not img.resolution_passed:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Cannot approve image that failed minimum resolution check.",
            )

    img.approval_status = payload.decision
    img.reviewed_by = admin_user.email or admin_user.full_name or str(admin_user.id)
    img.reviewed_at = datetime.now(timezone.utc)
    img.rejection_reason = payload.reason if payload.decision != "approved" else None

    await db.flush()
    await generate_destination_gallery(db, img.destination_id, r2_storage=TourismR2Storage())
    await db.commit()

    return StandardResponse(
        success=True,
        message=f"Image '{image_id}' marked as {payload.decision}",
        data=ResearchImageResponse.model_validate(serialize_image_record(img)),
    )


@router.post("/images/bulk-review", response_model=StandardResponse[Dict[str, Any]])
async def bulk_review_research_images(
    payload: BulkImageReviewRequest,
    admin_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_research_db),
):
    """Bulk approve or reject verified images."""
    rows = (
        await db.execute(select(ResearchImage).where(ResearchImage.image_id.in_(payload.image_ids)))
    ).scalars().all()
    updated = 0
    skipped = 0
    touched_dests = set()
    reviewer = admin_user.email or admin_user.full_name or str(admin_user.id)
    now = datetime.now(timezone.utc)

    for img in rows:
        if payload.decision == "approved" and (
            not img.legally_downloadable
            or not img.commercial_use_allowed
            or not img.license_verified
            or img.is_duplicate
            or not img.resolution_passed
        ):
            skipped += 1
            continue
        img.approval_status = payload.decision
        img.reviewed_by = reviewer
        img.reviewed_at = now
        img.rejection_reason = payload.reason if payload.decision != "approved" else None
        updated += 1
        touched_dests.add(img.destination_id)

    await db.flush()
    r2_storage = TourismR2Storage()
    for dest_id in touched_dests:
        await generate_destination_gallery(db, dest_id, r2_storage=r2_storage)
    await db.commit()

    return StandardResponse(
        success=True,
        message=f"Bulk review complete: {updated} updated, {skipped} skipped",
        data={"updated": updated, "skipped": skipped},
    )


@router.get("/galleries", response_model=StandardResponse[List[DestinationGalleryResponse]])
async def list_destination_galleries(
    db: AsyncSession = Depends(get_research_db),
):
    """Retrieve all generated destination image galleries."""
    gals = (
        await db.execute(select(ResearchGallery).order_by(ResearchGallery.destination_name.asc()))
    ).scalars().all()
    items = [
        DestinationGalleryResponse(
            destination_id=g.destination_id,
            destination_name=g.destination_name,
            generated_at=g.generated_at.isoformat() if g.generated_at else "",
            image_count=g.image_count,
            approved_count=g.approved_count,
            cover_image_id=g.cover_image_id,
            r2_manifest_key=g.r2_manifest_key,
            r2_manifest_url=g.r2_manifest_url,
            images=g.gallery_json or [],
        )
        for g in gals
    ]
    return StandardResponse(
        success=True,
        message=f"Retrieved {len(items)} destination galleries",
        data=items,
    )


@router.get("/galleries/{destination_id}", response_model=StandardResponse[DestinationGalleryResponse])
async def get_destination_gallery(
    destination_id: str,
    approved_only: bool = Query(False),
    db: AsyncSession = Depends(get_research_db),
):
    """Generate/return verified image gallery for a specific destination."""
    gallery = await generate_destination_gallery(
        db,
        destination_id,
        include_pending_verified=not approved_only,
        r2_storage=TourismR2Storage(),
    )
    await db.commit()
    return StandardResponse(
        success=True,
        message=f"Gallery ready for {gallery['destination_name']}",
        data=DestinationGalleryResponse.model_validate(gallery),
    )


@router.get("/export/json")
async def export_metadata_json(
    destination_id: Optional[str] = Query(None),
    scene_category: Optional[SceneCategory] = Query(None),
    approval_status: Optional[str] = Query(None),
    legally_only: bool = Query(False),
    exclude_duplicates: bool = Query(False),
    db: AsyncSession = Depends(get_research_db),
):
    """Export discovered/verified image metadata as downloadable JSON."""
    imgs = await query_images_for_export(
        db,
        destination_id=destination_id,
        scene_category=scene_category,
        approval_status=approval_status,
        legally_only=legally_only,
        exclude_duplicates=exclude_duplicates,
    )
    return Response(
        content=build_json_export(imgs),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="bangladesh_tourism_images.json"'},
    )


@router.get("/export/csv")
async def export_metadata_csv(
    destination_id: Optional[str] = Query(None),
    scene_category: Optional[SceneCategory] = Query(None),
    approval_status: Optional[str] = Query(None),
    legally_only: bool = Query(False),
    exclude_duplicates: bool = Query(False),
    db: AsyncSession = Depends(get_research_db),
):
    """Export discovered/verified image metadata as downloadable CSV."""
    imgs = await query_images_for_export(
        db,
        destination_id=destination_id,
        scene_category=scene_category,
        approval_status=approval_status,
        legally_only=legally_only,
        exclude_duplicates=exclude_duplicates,
    )
    return Response(
        content=build_csv_export(imgs),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="bangladesh_tourism_images.csv"'},
    )


@router.post("/r2/sync", response_model=StandardResponse[Dict[str, Any]])
async def sync_to_cloudflare_r2(
    admin_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_research_db),
):
    """Sync all legally permitted staged assets, thumbnails, galleries, and exports to Cloudflare R2."""
    result = await sync_staged_assets_to_r2(db)
    return StandardResponse(
        success=True,
        message=f"R2 sync executed by {admin_user.email or admin_user.id}",
        data=result,
    )
