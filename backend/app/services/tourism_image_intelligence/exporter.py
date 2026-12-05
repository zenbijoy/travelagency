"""
Metadata Exporter (JSON & CSV) and Destination Image Gallery Generator.
"""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tourism_image_research import (
    ResearchDestination,
    ResearchGallery,
    ResearchImage,
)
from app.services.tourism_image_intelligence.r2_storage import TourismR2Storage


EXPORT_FIELDS = [
    "image_id",
    "destination_id",
    "title",
    "image_url",
    "thumbnail_url",
    "source_platform",
    "original_source_page",
    "photographer",
    "attribution",
    "license",
    "commercial_use_allowed",
    "modification_allowed",
    "image_width",
    "image_height",
    "image_format",
    "retrieval_date",
    "scene_category",
    "scene_tags",
    "resolution_tier",
    "resolution_passed",
    "license_verified",
    "legally_downloadable",
    "is_duplicate",
    "duplicate_of_image_id",
    "sha256_hash",
    "perceptual_hash",
    "approval_status",
    "r2_bucket",
    "r2_key",
    "r2_thumbnail_key",
    "r2_url",
    "r2_thumbnail_url",
    "r2_uploaded",
]


def serialize_image_record(img: ResearchImage) -> Dict[str, Any]:
    return {
        "image_id": img.image_id,
        "destination_id": img.destination_id,
        "title": img.title,
        "image_url": img.image_url,
        "thumbnail_url": img.thumbnail_url,
        "source_platform": img.source_platform,
        "original_source_page": img.original_source_page,
        "photographer": img.photographer,
        "attribution": img.attribution,
        "license": img.license,
        "commercial_use_allowed": img.commercial_use_allowed,
        "modification_allowed": img.modification_allowed,
        "image_width": img.image_width,
        "image_height": img.image_height,
        "image_format": img.image_format,
        "retrieval_date": img.retrieval_date.isoformat() if img.retrieval_date else None,
        "scene_category": img.scene_category,
        "scene_tags": list(img.scene_tags or []),
        "resolution_tier": img.resolution_tier,
        "resolution_passed": img.resolution_passed,
        "aspect_ratio": img.aspect_ratio,
        "megapixels": img.megapixels,
        "file_size_bytes": img.file_size_bytes,
        "license_verified": img.license_verified,
        "legally_downloadable": img.legally_downloadable,
        "license_url": img.license_url,
        "legal_notes": img.legal_notes,
        "sha256_hash": img.sha256_hash,
        "perceptual_hash": img.perceptual_hash,
        "is_duplicate": img.is_duplicate,
        "duplicate_of_image_id": img.duplicate_of_image_id,
        "approval_status": img.approval_status,
        "reviewed_by": img.reviewed_by,
        "reviewed_at": img.reviewed_at.isoformat() if img.reviewed_at else None,
        "rejection_reason": img.rejection_reason,
        "local_file_path": img.local_file_path,
        "local_thumbnail_path": img.local_thumbnail_path,
        "r2_bucket": img.r2_bucket,
        "r2_key": img.r2_key,
        "r2_thumbnail_key": img.r2_thumbnail_key,
        "r2_url": img.r2_url,
        "r2_thumbnail_url": img.r2_thumbnail_url,
        "r2_uploaded": img.r2_uploaded,
    }


async def query_images_for_export(
    db: AsyncSession,
    *,
    destination_id: Optional[str] = None,
    scene_category: Optional[str] = None,
    approval_status: Optional[str] = None,
    legally_only: bool = False,
    exclude_duplicates: bool = False,
) -> List[ResearchImage]:
    stmt = select(ResearchImage)
    if destination_id:
        stmt = stmt.where(ResearchImage.destination_id == destination_id)
    if scene_category:
        stmt = stmt.where(ResearchImage.scene_category == scene_category)
    if approval_status:
        stmt = stmt.where(ResearchImage.approval_status == approval_status)
    if legally_only:
        stmt = stmt.where(
            ResearchImage.legally_downloadable == True,  # noqa: E712
            ResearchImage.commercial_use_allowed == True,  # noqa: E712
        )
    if exclude_duplicates:
        stmt = stmt.where(ResearchImage.is_duplicate == False)  # noqa: E712
    stmt = stmt.order_by(ResearchImage.destination_id.asc(), ResearchImage.image_width.desc())
    res = await db.execute(stmt)
    return list(res.scalars().all())


def build_json_export(images: List[ResearchImage]) -> str:
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_images": len(images),
        "images": [serialize_image_record(img) for img in images],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def build_csv_export(images: List[ResearchImage]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=EXPORT_FIELDS, extrasaction="ignore")
    writer.writeheader()
    for img in images:
        row = serialize_image_record(img)
        row["scene_tags"] = "|".join(row.get("scene_tags") or [])
        writer.writerow(row)
    return buf.getvalue()


async def generate_destination_gallery(
    db: AsyncSession,
    destination_id: str,
    *,
    include_pending_verified: bool = True,
    r2_storage: TourismR2Storage | None = None,
) -> Dict[str, Any]:
    """
    Generate a verified destination gallery containing ONLY non-duplicate,
    resolution-passing, legally verified commercial-use images.
    """
    dest_res = await db.execute(
        select(ResearchDestination).where(ResearchDestination.destination_id == destination_id)
    )
    dest = dest_res.scalar_one_or_none()
    dest_name = dest.name if dest else destination_id

    allowed_statuses = ["approved", "pending"] if include_pending_verified else ["approved"]
    stmt = (
        select(ResearchImage)
        .where(
            ResearchImage.destination_id == destination_id,
            ResearchImage.license_verified == True,  # noqa: E712
            ResearchImage.legally_downloadable == True,  # noqa: E712
            ResearchImage.commercial_use_allowed == True,  # noqa: E712
            ResearchImage.resolution_passed == True,  # noqa: E712
            ResearchImage.is_duplicate == False,  # noqa: E712
            ResearchImage.approval_status.in_(allowed_statuses),
        )
        .order_by(
            # Approved images first, then high-resolution first
            (ResearchImage.approval_status == "approved").desc(),
            ResearchImage.image_width.desc(),
        )
    )
    res = await db.execute(stmt)
    imgs = list(res.scalars().all())

    gallery_items: List[Dict[str, Any]] = []
    approved_count = 0
    for img in imgs:
        if img.approval_status == "approved":
            approved_count += 1
        gallery_items.append(
            {
                "image_id": img.image_id,
                "title": img.title,
                "scene_category": img.scene_category,
                "scene_tags": list(img.scene_tags or []),
                "display_url": img.r2_url or img.image_url,
                "thumbnail_url": img.r2_thumbnail_url or img.thumbnail_url or img.image_url,
                "original_image_url": img.image_url,
                "original_source_page": img.original_source_page,
                "source_platform": img.source_platform,
                "photographer": img.photographer,
                "attribution": img.attribution,
                "license": img.license,
                "license_url": img.license_url,
                "commercial_use_allowed": img.commercial_use_allowed,
                "modification_allowed": img.modification_allowed,
                "width": img.image_width,
                "height": img.image_height,
                "format": img.image_format,
                "resolution_tier": img.resolution_tier,
                "approval_status": img.approval_status,
                "r2_key": img.r2_key,
                "r2_uploaded": img.r2_uploaded,
            }
        )

    cover_id = gallery_items[0]["image_id"] if gallery_items else None
    manifest_payload = {
        "destination_id": destination_id,
        "destination_name": dest_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "image_count": len(gallery_items),
        "approved_count": approved_count,
        "cover_image_id": cover_id,
        "images": gallery_items,
    }

    r2_info = {"r2_key": None, "r2_url": None}
    if r2_storage is not None:
        r2_info = r2_storage.store_artifact_bytes(
            relative_key=f"galleries/{destination_id}.json",
            payload=json.dumps(manifest_payload, indent=2, ensure_ascii=False).encode("utf-8"),
            content_type="application/json; charset=utf-8",
        )

    existing_gal = (
        await db.execute(select(ResearchGallery).where(ResearchGallery.destination_id == destination_id))
    ).scalar_one_or_none()
    if existing_gal:
        existing_gal.destination_name = dest_name
        existing_gal.cover_image_id = cover_id
        existing_gal.image_count = len(gallery_items)
        existing_gal.approved_count = approved_count
        existing_gal.gallery_json = gallery_items
        existing_gal.r2_manifest_key = r2_info.get("r2_key")
        existing_gal.r2_manifest_url = r2_info.get("r2_url")
        existing_gal.generated_at = datetime.now(timezone.utc)
    else:
        db.add(
            ResearchGallery(
                destination_id=destination_id,
                destination_name=dest_name,
                cover_image_id=cover_id,
                image_count=len(gallery_items),
                approved_count=approved_count,
                gallery_json=gallery_items,
                r2_manifest_key=r2_info.get("r2_key"),
                r2_manifest_url=r2_info.get("r2_url"),
            )
        )
    await db.flush()
    return {
        **manifest_payload,
        "r2_manifest_key": r2_info.get("r2_key"),
        "r2_manifest_url": r2_info.get("r2_url"),
    }


async def export_all_artifacts_to_r2(
    db: AsyncSession,
    *,
    r2_storage: TourismR2Storage,
) -> Dict[str, Any]:
    """Export combined JSON & CSV metadata snapshots to staging/R2."""
    all_images = await query_images_for_export(db)
    json_str = build_json_export(all_images)
    csv_str = build_csv_export(all_images)

    json_res = r2_storage.store_artifact_bytes(
        relative_key="exports/tourism_images_metadata.json",
        payload=json_str.encode("utf-8"),
        content_type="application/json; charset=utf-8",
    )
    csv_res = r2_storage.store_artifact_bytes(
        relative_key="exports/tourism_images_metadata.csv",
        payload=csv_str.encode("utf-8"),
        content_type="text/csv; charset=utf-8",
    )
    return {"json_export": json_res, "csv_export": csv_res, "exported_count": len(all_images)}
