"""
Waitlist (Feature 45): join the waitlist for sold-out inventory and let
admins notify the next people in line (FIFO by created_at).
"""

import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_optional_user, require_admin
from app.core.exceptions import BadRequestError, NotFoundError
from app.models.growth_commerce import WaitlistEntry
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services.growth_service import notify_next_waitlist

router = APIRouter(prefix="/waitlist", tags=["Waitlist"])


class WaitlistJoinRequest(BaseModel):
    entity_type: str = Field(..., pattern="^(tour|hotel|flight|package|bundle|experience)$")
    entity_id: Optional[uuid.UUID] = None
    entity_name: str = Field(..., min_length=1, max_length=200)
    email: Optional[str] = Field(None, max_length=200)
    phone: Optional[str] = Field(None, max_length=20)
    party_size: int = Field(1, ge=1)


def _to_dict(w: WaitlistEntry) -> Dict[str, Any]:
    return {
        "id": str(w.id), "entity_type": w.entity_type,
        "entity_id": str(w.entity_id) if w.entity_id else None,
        "entity_name": w.entity_name,
        "email": w.email, "phone": w.phone, "party_size": w.party_size,
        "status": w.status,
        "notified_at": w.notified_at.isoformat() if w.notified_at else None,
        "created_at": w.created_at.isoformat() if w.created_at else None,
    }


@router.post("", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def join_waitlist(
    payload: WaitlistJoinRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[CurrentUser] = Depends(get_optional_user),
):
    if current_user is None and not payload.email and not payload.phone:
        raise BadRequestError("Sign in, or provide an email or phone to join the waitlist")
    # Idempotency: same user (or same email) on the same entity stays one entry.
    stmt = select(WaitlistEntry).where(WaitlistEntry.entity_type == payload.entity_type)
    if payload.entity_id is not None:
        stmt = stmt.where(WaitlistEntry.entity_id == payload.entity_id)
    if current_user is not None:
        stmt = stmt.where(WaitlistEntry.user_id == current_user.id)
    elif payload.email:
        stmt = stmt.where(WaitlistEntry.email == payload.email)
    existing = (await db.execute(stmt.where(WaitlistEntry.status == "waiting"))).scalar_one_or_none()
    if existing is not None:
        return StandardResponse[Dict[str, Any]](
            success=True, message="Already on the waitlist", data=_to_dict(existing)
        )
    entry = WaitlistEntry(
        entity_type=payload.entity_type, entity_id=payload.entity_id,
        entity_name=payload.entity_name,
        user_id=current_user.id if current_user else None,
        email=payload.email or (current_user.email if current_user else None),
        phone=payload.phone, party_size=payload.party_size, status="waiting",
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Added to the waitlist", data=_to_dict(entry)
    )


@router.get("/mine", response_model=StandardResponse[List[Dict[str, Any]]])
async def my_waitlist(
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    rows = (
        await db.execute(
            select(WaitlistEntry).where(WaitlistEntry.user_id == current_user.id)
            .order_by(WaitlistEntry.created_at.desc())
        )
    ).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Waitlist entries listed", data=[_to_dict(w) for w in rows]
    )


@router.get("/admin", response_model=StandardResponse[List[Dict[str, Any]]])
async def admin_waitlist(
    entity_type: Optional[str] = Query(None, pattern="^(tour|hotel|flight|package|bundle|experience)$"),
    entity_id: Optional[uuid.UUID] = None,
    status_filter: Optional[str] = Query(None, pattern="^(waiting|notified|converted|expired)$"),
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(require_admin),
):
    stmt = select(WaitlistEntry).order_by(WaitlistEntry.created_at.asc())
    if entity_type:
        stmt = stmt.where(WaitlistEntry.entity_type == entity_type)
    if entity_id is not None:
        stmt = stmt.where(WaitlistEntry.entity_id == entity_id)
    if status_filter:
        stmt = stmt.where(WaitlistEntry.status == status_filter)
    rows = (await db.execute(stmt.limit(100))).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Waitlist listed", data=[_to_dict(w) for w in rows]
    )


@router.post("/notify-next", response_model=StandardResponse[List[Dict[str, Any]]])
async def notify_next(
    entity_type: str = Query(..., pattern="^(tour|hotel|flight|package|bundle|experience)$"),
    entity_id: Optional[uuid.UUID] = None,
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(require_admin),
):
    entries = await notify_next_waitlist(
        db, entity_type=entity_type, entity_id=entity_id, limit=limit
    )
    await db.commit()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message=f"{len(entries)} waitlist entries notified (FIFO)",
        data=[_to_dict(w) for w in entries],
    )


@router.post("/{entry_id}/convert", response_model=StandardResponse[Dict[str, Any]])
async def convert_entry(
    entry_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(require_admin),
):
    from datetime import datetime, timezone

    entry = await db.get(WaitlistEntry, entry_id)
    if entry is None:
        raise NotFoundError("Waitlist entry not found")
    entry.status = "converted"
    entry.converted_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(entry)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Waitlist entry converted", data=_to_dict(entry)
    )
