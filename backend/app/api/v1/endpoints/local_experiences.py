"""
Local experience marketplace (Feature 42): food, craft, guide,
performance, workshop and homestay experiences from local hosts.

Hosts are verified explicitly (is_verified_host). Unverified hosts are
shown as such; only 'active' experiences are public.
"""

from datetime import date
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, require_admin
from app.core.exceptions import BadRequestError, NotFoundError
from app.models.growth_commerce import LocalExperience, LocalExperienceBooking
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser

router = APIRouter(prefix="/local-experiences", tags=["Local Experience Marketplace"])


class LocalExperienceCreateRequest(BaseModel):
    title_bn: str = Field(..., min_length=1, max_length=200)
    title_en: Optional[str] = None
    description_bn: Optional[str] = None
    description_en: Optional[str] = None
    category: str = Field(..., pattern="^(food|craft|guide|performance|workshop|homestay)$")
    location: str = Field(..., min_length=1, max_length=200)
    price_paisa: int = Field(..., ge=0)
    duration_minutes: Optional[int] = Field(None, ge=1)
    max_guests: int = Field(1, ge=1)


class LocalExperienceBookRequest(BaseModel):
    experience_date: date
    guests: int = Field(1, ge=1)


def _to_dict(e: LocalExperience) -> Dict[str, Any]:
    return {
        "id": str(e.id), "host_name": e.host_name,
        "title_bn": e.title_bn, "title_en": e.title_en,
        "description_bn": e.description_bn, "description_en": e.description_en,
        "category": e.category, "location": e.location,
        "price_paisa": e.price_paisa, "currency": e.currency,
        "duration_minutes": e.duration_minutes, "max_guests": e.max_guests,
        "is_verified_host": e.is_verified_host,
        "verification_note": e.verification_note, "status": e.status,
    }


@router.get("", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_experiences(
    category: Optional[str] = Query(None, pattern="^(food|craft|guide|performance|workshop|homestay)$"),
    location: Optional[str] = None,
    verified_hosts_only: bool = False,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(LocalExperience).where(LocalExperience.status == "active")
    if category:
        stmt = stmt.where(LocalExperience.category == category)
    if location:
        stmt = stmt.where(LocalExperience.location.ilike(f"%{location}%"))
    if verified_hosts_only:
        stmt = stmt.where(LocalExperience.is_verified_host.is_(True))
    rows = (await db.execute(stmt.order_by(LocalExperience.created_at.desc()))).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Local experiences listed", data=[_to_dict(e) for e in rows]
    )


@router.post("", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_experience(
    payload: LocalExperienceCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    exp = LocalExperience(
        host_id=current_user.id, host_name=current_user.full_name or "Local host",
        title_bn=payload.title_bn, title_en=payload.title_en,
        description_bn=payload.description_bn, description_en=payload.description_en,
        category=payload.category, location=payload.location,
        price_paisa=payload.price_paisa, duration_minutes=payload.duration_minutes,
        max_guests=payload.max_guests, status="pending", is_verified_host=False,
    )
    db.add(exp)
    await db.commit()
    await db.refresh(exp)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Experience submitted for review", data=_to_dict(exp)
    )


@router.post("/{experience_id}/activate", response_model=StandardResponse[Dict[str, Any]])
async def activate_experience(
    experience_id: uuid.UUID,
    verify_host: bool = Query(False),
    verification_note: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(require_admin),
):
    exp = await db.get(LocalExperience, experience_id)
    if exp is None:
        raise NotFoundError("Experience not found")
    exp.status = "active"
    if verify_host:
        exp.is_verified_host = True
        exp.verification_note = verification_note
    await db.commit()
    await db.refresh(exp)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Experience activated", data=_to_dict(exp)
    )


@router.post("/{experience_id}/book", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def book_experience(
    experience_id: uuid.UUID,
    payload: LocalExperienceBookRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    exp = await db.get(LocalExperience, experience_id)
    if exp is None or exp.status != "active":
        raise NotFoundError("Experience not available")
    if payload.guests > exp.max_guests:
        raise BadRequestError(f"Max {exp.max_guests} guests for this experience")
    booking = LocalExperienceBooking(
        experience_id=exp.id, user_id=current_user.id,
        experience_date=payload.experience_date, guests=payload.guests,
        amount_paisa=exp.price_paisa * payload.guests, currency=exp.currency,
        status="pending",
    )
    db.add(booking)
    await db.commit()
    await db.refresh(booking)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Experience booking created (pending payment)",
        data={"id": str(booking.id), "experience_id": str(booking.experience_id),
              "experience_date": booking.experience_date.isoformat(),
              "guests": booking.guests, "amount_paisa": booking.amount_paisa,
              "currency": booking.currency, "status": booking.status},
    )
