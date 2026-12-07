"""
Platform Admin Local Guide & Boatman Management + Live Safety Console (/api/v1/admin/guides).
Implements Module 8 of the Travel Business Management System (TBMS) over
ProviderProfileModel, ProviderDocumentModel, ProviderServiceModel, MarketplaceBookingModel,
TripSessionModel & TripEmergencyEventModel with SHA-256 audit logging.
"""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin_permission
from app.api.v1.endpoints.admin_portal import write_admin_audit_log
from app.core.exceptions import ConflictError, NotFoundError
from app.models.marketplace import (
    MarketplaceBookingModel,
    ProviderDocumentModel,
    ProviderProfileModel,
    ProviderServiceModel,
    TripEmergencyEventModel,
    TripSessionModel,
)
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser

router = APIRouter(prefix="/admin/guides", tags=["Admin Guide Management"])


class GuideCreateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=5, max_length=30)
    email: Optional[str] = Field(None, max_length=100)
    provider_category: Literal["local_guide", "boatman", "translator", "tour_escort"] = "local_guide"
    primary_destination: str = Field(..., min_length=2, max_length=50)
    covered_destinations: List[str] = Field(default_factory=list)
    languages: List[str] = Field(default_factory=lambda: ["Bangla", "English"])
    specialties: List[str] = Field(default_factory=list)
    daily_rate: float = Field(default=1500.0, gt=0)
    hourly_rate: float = Field(default=250.0, gt=0)
    experience_years: int = Field(default=1, ge=0, le=60)
    verification_status: Literal["draft", "pending", "verified", "rejected", "suspended"] = "verified"
    bio: str = Field(default="Verified ShopnoJatra local guide.", max_length=1500)


class GuideUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=120)
    phone: Optional[str] = Field(None, max_length=30)
    email: Optional[str] = None
    primary_destination: Optional[str] = None
    covered_destinations: Optional[List[str]] = None
    languages: Optional[List[str]] = None
    daily_rate: Optional[float] = Field(None, gt=0)
    hourly_rate: Optional[float] = Field(None, gt=0)
    badge: Optional[str] = None
    is_available: Optional[bool] = None
    verification_status: Optional[Literal["draft", "pending", "verified", "rejected", "suspended"]] = None
    nid_verified: Optional[bool] = None
    license_verified: Optional[bool] = None
    police_clearance_verified: Optional[bool] = None
    admin_notes: Optional[str] = None
    rejection_reason: Optional[str] = None


class SosActionRequest(BaseModel):
    notes: Optional[str] = Field(None, max_length=500)


def _serialize_guide(p: ProviderProfileModel) -> Dict[str, Any]:
    return {
        "id": str(p.id),
        "user_id": str(p.user_id),
        "provider_category": p.provider_category,
        "full_name": p.full_name,
        "business_name": p.business_name,
        "phone": p.phone,
        "emergency_phone": p.emergency_phone,
        "email": p.email,
        "primary_destination": p.primary_destination,
        "covered_destinations": p.covered_destinations or [],
        "languages": p.languages or [],
        "specialties": p.specialties or [],
        "daily_rate": float(p.daily_rate or 0),
        "hourly_rate": float(p.hourly_rate or 0),
        "experience_years": p.experience_years,
        "badge": p.badge,
        "verification_status": p.verification_status,
        "nid_verified": p.nid_verified,
        "license_verified": p.license_verified,
        "boat_permit_verified": p.boat_permit_verified,
        "police_clearance_verified": p.police_clearance_verified,
        "is_available": p.is_available,
        "rating": float(p.rating or 5.0),
        "reviews_count": p.reviews_count,
        "total_trips": p.total_trips,
        "admin_notes": p.admin_notes,
        "verified_at": p.verified_at.isoformat() if p.verified_at else None,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


@router.get("/analytics", response_model=StandardResponse[Dict[str, Any]])
async def get_guide_analytics(
    current_user: CurrentUser = Depends(require_admin_permission("marketplace.view")),
    db: AsyncSession = Depends(get_db),
):
    guides = (await db.execute(select(ProviderProfileModel))).scalars().all()
    bookings = (await db.execute(select(MarketplaceBookingModel))).scalars().all()
    active_sos = (
        await db.execute(
            select(func.count(TripEmergencyEventModel.id)).where(TripEmergencyEventModel.status == "active")
        )
    ).scalar() or 0

    gmv_bdt = sum(float(b.total_price or 0) for b in bookings if b.status != "cancelled")
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Guide operations analytics computed",
        data={
            "total_guides": len(guides),
            "verified_guides": sum(1 for g in guides if g.verification_status == "verified"),
            "pending_guides": sum(1 for g in guides if g.verification_status == "pending"),
            "available_guides": sum(1 for g in guides if g.is_available),
            "total_bookings": len(bookings),
            "guide_revenue_bdt": round(gmv_bdt, 2),
            "active_sos_alerts": active_sos,
        },
    )


@router.get("/sos", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_guide_sos_alerts(
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: CurrentUser = Depends(require_admin_permission("marketplace.view")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(TripEmergencyEventModel).order_by(TripEmergencyEventModel.triggered_at.desc())
    if status_filter:
        stmt = stmt.where(TripEmergencyEventModel.status == status_filter)
    events = (await db.execute(stmt)).scalars().all()

    session_ids = [e.session_id for e in events]
    sessions = {
        s.id: s
        for s in (
            await db.execute(select(TripSessionModel).where(TripSessionModel.id.in_(session_ids)))
        ).scalars().all()
    } if session_ids else {}
    provider_ids = [s.provider_id for s in sessions.values()]
    providers = {
        p.id: p
        for p in (
            await db.execute(select(ProviderProfileModel).where(ProviderProfileModel.id.in_(provider_ids)))
        ).scalars().all()
    } if provider_ids else {}

    out = []
    for e in events:
        sess = sessions.get(e.session_id)
        prov = providers.get(sess.provider_id) if sess else None
        out.append(
            {
                "id": str(e.id),
                "session_id": str(e.session_id),
                "provider_id": str(prov.id) if prov else None,
                "provider_name": prov.full_name if prov else "Unknown Provider",
                "provider_phone": prov.phone if prov else None,
                "event_type": e.event_type,
                "latitude": e.latitude,
                "longitude": e.longitude,
                "address_context": e.address_context,
                "status": e.status,
                "notes": e.notes,
                "dispatch_target": e.dispatch_target,
                "triggered_at": e.triggered_at.isoformat() if e.triggered_at else None,
                "resolved_at": e.resolved_at.isoformat() if e.resolved_at else None,
            }
        )
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="SOS emergency events retrieved", data=out
    )


@router.post("/sos/{event_id}/{action}", response_model=StandardResponse[Dict[str, Any]])
async def handle_sos_event(
    event_id: uuid.UUID,
    action: Literal["acknowledge", "resolve"],
    payload: SosActionRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("marketplace.verify")),
    db: AsyncSession = Depends(get_db),
):
    event = (
        await db.execute(select(TripEmergencyEventModel).where(TripEmergencyEventModel.id == event_id))
    ).scalar_one_or_none()
    if not event:
        raise NotFoundError("TripEmergencyEvent", event_id)

    now = datetime.now(timezone.utc)
    if action == "acknowledge":
        event.status = "acknowledged"
        event.acknowledged_by = current_user.id
        event.acknowledged_at = now
    else:
        event.status = "resolved"
        event.resolved_by = current_user.id
        event.resolved_at = now

    if payload.notes:
        event.notes = payload.notes

    await write_admin_audit_log(
        db,
        actor=current_user,
        action=f"sos_{action}",
        module="guides",
        entity_type="trip_emergency_event",
        entity_id=str(event.id),
        details={"notes": payload.notes},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"SOS alert {action}d",
        data={"id": str(event.id), "status": event.status},
    )


@router.get("/bookings", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_guide_bookings(
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: CurrentUser = Depends(require_admin_permission("marketplace.view")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(MarketplaceBookingModel).order_by(MarketplaceBookingModel.created_at.desc()).limit(100)
    if status_filter:
        stmt = stmt.where(MarketplaceBookingModel.status == status_filter)
    bookings = (await db.execute(stmt)).scalars().all()
    provider_ids = list({b.provider_id for b in bookings})
    providers = {
        p.id: p
        for p in (
            await db.execute(select(ProviderProfileModel).where(ProviderProfileModel.id.in_(provider_ids)))
        ).scalars().all()
    } if provider_ids else {}

    data = [
        {
            "id": str(b.id),
            "booking_reference": b.booking_reference,
            "provider_id": str(b.provider_id),
            "provider_name": providers[b.provider_id].full_name if b.provider_id in providers else "Provider",
            "tour_date": b.tour_date.isoformat() if b.tour_date else None,
            "duration_days": b.duration_days,
            "number_of_guests": b.number_of_guests,
            "total_price": float(b.total_price or 0),
            "provider_earnings": float(b.provider_earnings or 0),
            "status": b.status,
            "meeting_point": b.meeting_point,
        }
        for b in bookings
    ]
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Guide bookings retrieved", data=data
    )


@router.post("/bookings/{booking_id}/{action}", response_model=StandardResponse[Dict[str, Any]])
async def update_guide_booking_status(
    booking_id: uuid.UUID,
    action: Literal["confirm", "start", "complete", "cancel"],
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("marketplace.verify")),
    db: AsyncSession = Depends(get_db),
):
    booking = (
        await db.execute(select(MarketplaceBookingModel).where(MarketplaceBookingModel.id == booking_id))
    ).scalar_one_or_none()
    if not booking:
        raise NotFoundError("MarketplaceBooking", booking_id)

    mapping = {
        "confirm": "confirmed",
        "start": "in_progress",
        "complete": "completed",
        "cancel": "cancelled",
    }
    booking.status = mapping[action]

    await write_admin_audit_log(
        db,
        actor=current_user,
        action=f"guide_booking_{action}",
        module="guides",
        entity_type="marketplace_booking",
        entity_id=str(booking.id),
        details={"booking_reference": booking.booking_reference, "status": booking.status},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"Guide booking updated to {booking.status}",
        data={"id": str(booking.id), "status": booking.status},
    )


@router.get("", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_guides(
    search: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    verification_status: Optional[str] = Query(None),
    destination: Optional[str] = Query(None),
    current_user: CurrentUser = Depends(require_admin_permission("marketplace.view")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(ProviderProfileModel).order_by(ProviderProfileModel.created_at.desc())
    if category:
        stmt = stmt.where(ProviderProfileModel.provider_category == category)
    if verification_status:
        stmt = stmt.where(ProviderProfileModel.verification_status == verification_status)
    if destination:
        stmt = stmt.where(ProviderProfileModel.primary_destination.ilike(f"%{destination.strip()}%"))

    rows = (await db.execute(stmt)).scalars().all()
    if search:
        q = search.strip().lower()
        rows = [
            p
            for p in rows
            if q in p.full_name.lower()
            or q in p.phone.lower()
            or q in p.primary_destination.lower()
            or (p.email and q in p.email.lower())
        ]
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message=f"Retrieved {len(rows)} local guide(s)",
        data=[_serialize_guide(p) for p in rows],
    )


@router.post("", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_guide(
    payload: GuideCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("marketplace.verify")),
    db: AsyncSession = Depends(get_db),
):
    if payload.email:
        existing = (
            await db.execute(select(ProviderProfileModel.id).where(ProviderProfileModel.email == payload.email))
        ).scalar_one_or_none()
        if existing:
            raise ConflictError(f"Guide with email '{payload.email}' already exists")

    now = datetime.now(timezone.utc)
    guide = ProviderProfileModel(
        user_id=uuid.uuid4(),
        provider_category=payload.provider_category,
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip(),
        email=payload.email,
        bio=payload.bio,
        experience_years=payload.experience_years,
        daily_rate=Decimal(str(payload.daily_rate)),
        hourly_rate=Decimal(str(payload.hourly_rate)),
        primary_destination=payload.primary_destination.strip(),
        covered_destinations=payload.covered_destinations or [payload.primary_destination.strip()],
        languages=payload.languages,
        specialties=payload.specialties,
        verification_status=payload.verification_status,
        verified_at=now if payload.verification_status == "verified" else None,
        is_available=True,
    )
    db.add(guide)
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="create_guide",
        module="guides",
        entity_type="provider_profile",
        entity_id=str(guide.id),
        details={"full_name": guide.full_name, "destination": guide.primary_destination},
        request=request,
    )
    await db.commit()
    await db.refresh(guide)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Local guide registered", data=_serialize_guide(guide)
    )


@router.get("/{provider_id}", response_model=StandardResponse[Dict[str, Any]])
async def get_guide_detail(
    provider_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("marketplace.view")),
    db: AsyncSession = Depends(get_db),
):
    guide = (
        await db.execute(select(ProviderProfileModel).where(ProviderProfileModel.id == provider_id))
    ).scalar_one_or_none()
    if not guide:
        raise NotFoundError("Guide", provider_id)

    docs = (
        await db.execute(select(ProviderDocumentModel).where(ProviderDocumentModel.provider_id == provider_id))
    ).scalars().all()
    services = (
        await db.execute(select(ProviderServiceModel).where(ProviderServiceModel.provider_id == provider_id))
    ).scalars().all()

    data = _serialize_guide(guide)
    data["documents"] = [
        {
            "id": str(d.id),
            "document_type": d.document_type,
            "document_number": d.document_number,
            "file_url": d.file_url,
            "verification_status": d.verification_status,
            "expiry_date": d.expiry_date.isoformat() if d.expiry_date else None,
        }
        for d in docs
    ]
    data["services"] = [
        {
            "id": str(s.id),
            "title": s.title,
            "category": s.category,
            "destination": s.destination,
            "price_model": s.price_model,
            "price": float(s.price or 0),
            "is_published": s.is_published,
        }
        for s in services
    ]
    return StandardResponse[Dict[str, Any]](success=True, message="Guide profile loaded", data=data)


@router.patch("/{provider_id}", response_model=StandardResponse[Dict[str, Any]])
async def update_guide(
    provider_id: uuid.UUID,
    payload: GuideUpdateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("marketplace.verify")),
    db: AsyncSession = Depends(get_db),
):
    guide = (
        await db.execute(select(ProviderProfileModel).where(ProviderProfileModel.id == provider_id))
    ).scalar_one_or_none()
    if not guide:
        raise NotFoundError("Guide", provider_id)

    updates = payload.model_dump(exclude_unset=True)
    for field, val in updates.items():
        if field in ("daily_rate", "hourly_rate") and val is not None:
            val = Decimal(str(val))
        setattr(guide, field, val)
    if updates.get("verification_status") == "verified" and not guide.verified_at:
        guide.verified_at = datetime.now(timezone.utc)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="update_guide",
        module="guides",
        entity_type="provider_profile",
        entity_id=str(guide.id),
        details={k: (float(v) if isinstance(v, Decimal) else v) for k, v in updates.items()},
        request=request,
    )
    await db.commit()
    await db.refresh(guide)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Guide profile updated", data=_serialize_guide(guide)
    )
