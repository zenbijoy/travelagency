"""
Virtual tours / 360 hotel media (Feature 8).

Public: list approved media for an entity. Sample media (is_sample=true)
is ALWAYS returned with is_sample=true and a sample note — the frontend
must render a "নমুনা" badge and never present it as real footage.
Admin/agency: upload metadata + moderate (approve/reject).
"""

from datetime import datetime, timezone
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, require_admin
from app.core.exceptions import NotFoundError
from app.models.customer_experience import VirtualTourMedia
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser

router = APIRouter(prefix="/virtual-tours", tags=["Virtual Tours & 360 Media"])


class VirtualTourCreateRequest(BaseModel):
    entity_type: str = Field(..., pattern="^(hotel|tour|destination|agency)$")
    entity_id: Optional[uuid.UUID] = None
    entity_name: str = Field(..., min_length=1, max_length=200)
    media_type: str = Field(..., pattern="^(pano_360|photo|video|guided_tour)$")
    title_bn: Optional[str] = None
    title_en: Optional[str] = None
    cdn_url: str = Field(..., min_length=1, max_length=1000)
    thumbnail_url: Optional[str] = None
    is_sample: bool = True
    sample_note_bn: Optional[str] = None
    sample_note_en: Optional[str] = None
    media_metadata: Dict[str, Any] = Field(default_factory=dict)


class ModerationRequest(BaseModel):
    action: str = Field(..., pattern="^(approve|reject)$")
    reason: Optional[str] = Field(None, max_length=500)


def _to_dict(m: VirtualTourMedia) -> Dict[str, Any]:
    return {
        "id": str(m.id),
        "entity_type": m.entity_type,
        "entity_id": str(m.entity_id) if m.entity_id else None,
        "entity_name": m.entity_name,
        "media_type": m.media_type,
        "title_bn": m.title_bn,
        "title_en": m.title_en,
        "cdn_url": m.cdn_url,
        "thumbnail_url": m.thumbnail_url,
        # Sample flag is part of the contract: clients must badge sample media.
        "is_sample": m.is_sample,
        "sample_note_bn": m.sample_note_bn or ("নমুনা মিডিয়া — আসল ছবি/ভিডিও নয়" if m.is_sample else None),
        "sample_note_en": m.sample_note_en or ("Sample media — not real footage" if m.is_sample else None),
        "moderation_status": m.moderation_status,
        "sort_order": m.sort_order,
        "media_metadata": m.media_metadata or {},
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


@router.get("", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_virtual_tours(
    entity_type: str = Query(..., pattern="^(hotel|tour|destination|agency)$"),
    entity_id: Optional[uuid.UUID] = None,
    db: AsyncSession = Depends(get_db),
):
    """Public: approved media only. Unmoderated / rejected media is hidden."""
    stmt = (
        select(VirtualTourMedia)
        .where(VirtualTourMedia.entity_type == entity_type)
        .where(VirtualTourMedia.moderation_status == "approved")
        .order_by(VirtualTourMedia.sort_order.asc(), VirtualTourMedia.created_at.asc())
    )
    if entity_id is not None:
        stmt = stmt.where(VirtualTourMedia.entity_id == entity_id)
    rows = (await db.execute(stmt)).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Virtual tour media listed", data=[_to_dict(r) for r in rows]
    )


@router.post("", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def upload_virtual_tour(
    payload: VirtualTourCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Upload media metadata. Starts as pending — nothing is public until
    an admin approves it. is_sample defaults to True (safe default)."""
    media = VirtualTourMedia(
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        entity_name=payload.entity_name,
        media_type=payload.media_type,
        title_bn=payload.title_bn,
        title_en=payload.title_en,
        cdn_url=payload.cdn_url,
        thumbnail_url=payload.thumbnail_url,
        is_sample=payload.is_sample,
        sample_note_bn=payload.sample_note_bn,
        sample_note_en=payload.sample_note_en,
        media_metadata=payload.media_metadata,
        moderation_status="pending",
        uploaded_by=current_user.id,
    )
    db.add(media)
    await db.commit()
    await db.refresh(media)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Virtual tour media submitted for moderation", data=_to_dict(media)
    )


@router.get("/moderation/queue", response_model=StandardResponse[List[Dict[str, Any]]])
async def moderation_queue(
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(require_admin),
):
    rows = (
        await db.execute(
            select(VirtualTourMedia)
            .where(VirtualTourMedia.moderation_status == "pending")
            .order_by(VirtualTourMedia.created_at.asc())
        )
    ).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Moderation queue listed", data=[_to_dict(r) for r in rows]
    )


@router.post("/{media_id}/moderate", response_model=StandardResponse[Dict[str, Any]])
async def moderate_media(
    media_id: uuid.UUID,
    payload: ModerationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(require_admin),
):
    media = await db.get(VirtualTourMedia, media_id)
    if media is None:
        raise NotFoundError("Virtual tour media not found")
    media.moderation_status = "approved" if payload.action == "approve" else "rejected"
    media.moderated_by = current_user.id
    media.moderated_at = datetime.now(timezone.utc)
    media.moderation_reason = payload.reason
    await db.commit()
    await db.refresh(media)
    return StandardResponse[Dict[str, Any]](
        success=True, message=f"Media {payload.action}d", data=_to_dict(media)
    )
