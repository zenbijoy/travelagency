"""
Emergency assistance (Feature 10): SOS alerts + verified country numbers.

Numbers come ONLY from the seeded emergency_contacts table (verified
2026-12-08 with sources). If a country has no verified row, the API says
so explicitly (verified=false, contacts=[]) — it NEVER invents a number.
"""

from datetime import datetime, timezone
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, require_admin
from app.core.exceptions import NotFoundError
from app.models.customer_experience import EmergencyContact, SosAlert
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services.customer_experience_service import (
    create_sos_alert,
    list_emergency_contacts,
)

router = APIRouter(prefix="/emergency", tags=["Emergency Assistance (SOS)"])


class SosCreateRequest(BaseModel):
    booking_id: Optional[uuid.UUID] = None
    country_code: str = Field(..., min_length=2, max_length=2)
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    notes: Optional[str] = Field(None, max_length=1000)


class SosStatusRequest(BaseModel):
    status: str = Field(..., pattern="^(acknowledged|resolved|cancelled)$")


def _contact_dict(c: EmergencyContact) -> Dict[str, Any]:
    return {
        "country_code": c.country_code, "country_name_en": c.country_name_en,
        "country_name_bn": c.country_name_bn, "service": c.service,
        "number": c.number, "notes_en": c.notes_en, "notes_bn": c.notes_bn,
        "source_name": c.source_name, "source_url": c.source_url,
        "verified_at": c.verified_at.isoformat() if c.verified_at else None,
    }


def _alert_dict(a: SosAlert) -> Dict[str, Any]:
    return {
        "id": str(a.id), "user_id": str(a.user_id),
        "booking_id": str(a.booking_id) if a.booking_id else None,
        "country_code": a.country_code, "latitude": a.latitude,
        "longitude": a.longitude, "status": a.status,
        "contact_number_used": a.contact_number_used, "notes": a.notes,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


@router.get("/contacts/{country_code}", response_model=StandardResponse[Dict[str, Any]])
async def get_contacts(country_code: str, db: AsyncSession = Depends(get_db)):
    """Verified emergency numbers for a country. verified=false means we
    have NO verified number for this country — do not guess one."""
    contacts = await list_emergency_contacts(db, country_code)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Verified emergency contacts" if contacts else "No verified emergency numbers for this country",
        data={
            "country_code": country_code.upper(),
            "verified": bool(contacts),
            "contacts": [_contact_dict(c) for c in contacts],
            "disclaimer_bn": "নম্বরগুলো শেষ যাচাই ২০২৬-১২-০৮। জরুরি অবস্থায় স্থানীয় কর্তৃপক্ষের নির্দেশনা অনুসরণ করুন।",
            "disclaimer_en": "Numbers last verified 2026-12-08. In an emergency follow local authorities' guidance.",
        },
    )


@router.post("/sos", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def raise_sos(
    payload: SosCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    alert, number = await create_sos_alert(
        db, user_id=current_user.id, booking_id=payload.booking_id,
        country_code=payload.country_code, latitude=payload.latitude,
        longitude=payload.longitude, notes=payload.notes,
    )
    await db.commit()
    await db.refresh(alert)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="SOS alert raised. Call the emergency number now." if number else "SOS alert raised. No verified emergency number for this country — contact local authorities directly.",
        data={**_alert_dict(alert), "call_now": number},
    )


@router.get("/sos/mine", response_model=StandardResponse[List[Dict[str, Any]]])
async def my_sos_alerts(
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    rows = (
        await db.execute(
            select(SosAlert).where(SosAlert.user_id == current_user.id)
            .order_by(SosAlert.created_at.desc()).limit(20)
        )
    ).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="SOS alerts listed", data=[_alert_dict(a) for a in rows]
    )


@router.get("/sos/active", response_model=StandardResponse[List[Dict[str, Any]]])
async def active_sos_alerts(
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(require_admin),
):
    rows = (
        await db.execute(
            select(SosAlert).where(SosAlert.status == "active")
            .order_by(SosAlert.created_at.asc())
        )
    ).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Active SOS alerts listed", data=[_alert_dict(a) for a in rows]
    )


@router.post("/sos/{alert_id}/status", response_model=StandardResponse[Dict[str, Any]])
async def update_sos_status(
    alert_id: uuid.UUID,
    payload: SosStatusRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(require_admin),
):
    alert = await db.get(SosAlert, alert_id)
    if alert is None:
        raise NotFoundError("SOS alert not found")
    now = datetime.now(timezone.utc)
    alert.status = payload.status
    if payload.status == "acknowledged":
        alert.acknowledged_by = current_user.id
        alert.acknowledged_at = now
    elif payload.status == "resolved":
        alert.resolved_at = now
    await db.commit()
    await db.refresh(alert)
    return StandardResponse[Dict[str, Any]](
        success=True, message=f"SOS alert {payload.status}", data=_alert_dict(alert)
    )
