"""
Inclusive travel (Feature 12): accessibility metadata for hotels, tours,
transport and destinations.

Verified (on-site confirmed) and unverified (self-reported) profiles are
stored apart via verification_status and MUST be rendered differently in
the UI — an unverified claim is never shown as a verified fact.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, require_admin
from app.core.exceptions import NotFoundError
from app.models.customer_experience import AccessibilityProfile
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser

router = APIRouter(prefix="/accessibility", tags=["Inclusive Travel"])


class AccessibilityUpsertRequest(BaseModel):
    entity_type: str = Field(..., pattern="^(hotel|tour|transport|destination)$")
    entity_id: Optional[uuid.UUID] = None
    entity_name: str = Field(..., min_length=1, max_length=200)
    wheelchair_accessible: bool = False
    step_free_entry: bool = False
    accessible_bathroom: bool = False
    accessible_parking: bool = False
    child_friendly: bool = False
    elderly_friendly: bool = False
    braille_signage: bool = False
    hearing_loop: bool = False
    notes_bn: Optional[str] = None
    notes_en: Optional[str] = None


class AccessibilityVerifyRequest(BaseModel):
    verification_source: str = Field(..., min_length=1, max_length=500)


def _to_dict(p: AccessibilityProfile) -> Dict[str, Any]:
    return {
        "id": str(p.id), "entity_type": p.entity_type,
        "entity_id": str(p.entity_id) if p.entity_id else None,
        "entity_name": p.entity_name,
        "wheelchair_accessible": p.wheelchair_accessible,
        "step_free_entry": p.step_free_entry,
        "accessible_bathroom": p.accessible_bathroom,
        "accessible_parking": p.accessible_parking,
        "child_friendly": p.child_friendly,
        "elderly_friendly": p.elderly_friendly,
        "braille_signage": p.braille_signage,
        "hearing_loop": p.hearing_loop,
        "verification_status": p.verification_status,
        "verification_source": p.verification_source,
        "verified_at": p.verified_at.isoformat() if p.verified_at else None,
        "notes_bn": p.notes_bn, "notes_en": p.notes_en,
    }


@router.get("", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_accessibility(
    entity_type: Optional[str] = Query(None, pattern="^(hotel|tour|transport|destination)$"),
    entity_id: Optional[uuid.UUID] = None,
    wheelchair_only: bool = False,
    verified_only: bool = False,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(AccessibilityProfile)
    if entity_type:
        stmt = stmt.where(AccessibilityProfile.entity_type == entity_type)
    if entity_id is not None:
        stmt = stmt.where(AccessibilityProfile.entity_id == entity_id)
    if wheelchair_only:
        stmt = stmt.where(AccessibilityProfile.wheelchair_accessible.is_(True))
    if verified_only:
        stmt = stmt.where(AccessibilityProfile.verification_status == "verified")
    rows = (await db.execute(stmt.order_by(AccessibilityProfile.entity_name.asc()))).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Accessibility profiles listed", data=[_to_dict(p) for p in rows]
    )


@router.post("", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def upsert_accessibility(
    payload: AccessibilityUpsertRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Create or replace a profile. New/updated claims are ALWAYS
    'unverified' until an admin verifies them on site."""
    existing = None
    if payload.entity_id is not None:
        existing = (
            await db.execute(
                select(AccessibilityProfile)
                .where(AccessibilityProfile.entity_type == payload.entity_type)
                .where(AccessibilityProfile.entity_id == payload.entity_id)
            )
        ).scalar_one_or_none()
    if existing is None:
        profile = AccessibilityProfile(
            entity_type=payload.entity_type, entity_id=payload.entity_id,
            entity_name=payload.entity_name, verification_status="unverified",
        )
        db.add(profile)
    else:
        profile = existing
        profile.verification_status = "unverified"  # re-reporting resets verification
        profile.verified_at = None
        profile.verification_source = None
    for field_name in (
        "wheelchair_accessible", "step_free_entry", "accessible_bathroom",
        "accessible_parking", "child_friendly", "elderly_friendly",
        "braille_signage", "hearing_loop",
    ):
        setattr(profile, field_name, getattr(payload, field_name))
    profile.entity_name = payload.entity_name
    profile.notes_bn = payload.notes_bn
    profile.notes_en = payload.notes_en
    await db.commit()
    await db.refresh(profile)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Accessibility profile saved as unverified — pending verification",
        data=_to_dict(profile),
    )


@router.post("/{profile_id}/verify", response_model=StandardResponse[Dict[str, Any]])
async def verify_accessibility(
    profile_id: uuid.UUID,
    payload: AccessibilityVerifyRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(require_admin),
):
    profile = await db.get(AccessibilityProfile, profile_id)
    if profile is None:
        raise NotFoundError("Accessibility profile not found")
    profile.verification_status = "verified"
    profile.verification_source = payload.verification_source
    profile.verified_at = datetime.now(timezone.utc)
    profile.verified_by = current_user.id
    await db.commit()
    await db.refresh(profile)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Accessibility profile verified", data=_to_dict(profile)
    )
