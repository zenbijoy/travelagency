"""
Platform Admin Booking Management & Automated Operations Endpoints (/api/v1/admin/bookings/...).
Supports all 9+ travel verticals, 16-status lifecycle, manual booking creation,
controlled edits, agency/agent/guide/vehicle assignments, bulk actions, document uploads,
real ReportLab PDF invoices/vouchers, and BookingSaga provider callbacks.
"""

from datetime import date, datetime, timezone
import hmac
import logging
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db, get_optional_user, require_admin_permission
from app.api.v1.endpoints.admin_portal import write_admin_audit_log
from app.core.exceptions import BadRequestError, NotFoundError, PermissionDeniedError
from app.models.booking import (
    Booking,
    BookingDocument,
    BookingEvent,
    BookingItem,
    BookingPassenger,
    BookingPayment,
    BookingSagaExecution,
)
from app.models.marketplace import ProviderProfileModel
from app.models.ride import RiderVehicle
from app.models.ticket import Ticket
from app.models.user import AdminUser, Agency, UserProfile
from app.schemas.common import StandardResponse
from app.schemas.storage import AllowedEntityType, PresignedUploadRequest, PresignedUploadResponse
from app.schemas.user import CurrentUser
from app.services.booking_pdf_service import build_booking_invoice_pdf, build_booking_voucher_pdf
from app.services.booking_saga import BookingSagaOrchestrator, compute_saga_callback_signature
from app.services.booking_service import generate_booking_reference
from app.services.storage_service import StorageService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/bookings", tags=["Admin Booking Operations"])

ALL_VERTICALS = (
    "flight",
    "hotel",
    "tour",
    "package",
    "bus",
    "train",
    "launch",
    "guide",
    "vehicle",
    "car",
    "insurance",
    "visa",
    "transport",
)

ALL_STATUSES = (
    "draft",
    "pending",
    "details_pending",
    "awaiting_payment",
    "payment_pending",
    "payment_processing",
    "paid",
    "processing",
    "reserving",
    "confirmed",
    "partially_confirmed",
    "ticketed",
    "completed",
    "cancellation_requested",
    "cancelled",
    "refund_requested",
    "partially_refunded",
    "refunded",
    "failed",
    "on_hold",
)


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------

class ManualBookingItemInput(BaseModel):
    product_type: str = Field(..., min_length=2, max_length=40)
    product_name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    quantity: int = Field(1, ge=1)
    unit_price: float = Field(0.0, ge=0.0)
    product_id: Optional[uuid.UUID] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ManualBookingPassengerInput(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    email: Optional[str] = None
    phone: Optional[str] = None
    passenger_type: str = Field("adult", pattern="^(adult|child|infant)$")
    passport_number: Optional[str] = None
    seat_preference: Optional[str] = None


class AdminManualBookingCreateRequest(BaseModel):
    customer_id: Optional[uuid.UUID] = None
    customer_name: str = Field(..., min_length=1, max_length=150)
    customer_email: Optional[str] = None
    customer_phone: Optional[str] = None
    product_type: str = Field(..., min_length=2, max_length=40)
    status: str = Field("confirmed")
    origin_city: Optional[str] = None
    destination_city: str = Field(..., min_length=1, max_length=120)
    destination_country: str = Field("Bangladesh", max_length=100)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    number_of_guests: int = Field(1, ge=1)
    total_price: float = Field(..., ge=0.0)
    discount_amount: float = Field(0.0, ge=0.0)
    tax_amount: float = Field(0.0, ge=0.0)
    service_fee: float = Field(0.0, ge=0.0)
    commission_amount: float = Field(0.0, ge=0.0)
    currency: str = Field("BDT", max_length=10)
    agency_id: Optional[uuid.UUID] = None
    assigned_agent_id: Optional[uuid.UUID] = None
    assigned_guide_id: Optional[uuid.UUID] = None
    assigned_vehicle_id: Optional[uuid.UUID] = None
    payment_method: Optional[str] = None
    payment_status: Optional[str] = None
    notes: Optional[str] = None
    special_requests: Optional[str] = None
    items: List[ManualBookingItemInput] = Field(default_factory=list)
    passengers: List[ManualBookingPassengerInput] = Field(default_factory=list)


class AdminBookingEditRequest(BaseModel):
    origin_city: Optional[str] = None
    destination_city: Optional[str] = None
    destination_country: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    number_of_guests: Optional[int] = Field(None, ge=1)
    total_price: Optional[float] = Field(None, ge=0.0)
    discount_amount: Optional[float] = Field(None, ge=0.0)
    tax_amount: Optional[float] = Field(None, ge=0.0)
    service_fee: Optional[float] = Field(None, ge=0.0)
    commission_amount: Optional[float] = Field(None, ge=0.0)
    currency: Optional[str] = None
    notes: Optional[str] = None
    special_requests: Optional[str] = None
    edit_reason: str = Field(..., min_length=2, max_length=500)


class BookingActionNoteRequest(BaseModel):
    reason: str = Field(..., min_length=2, max_length=500)


class BookingRescheduleRequest(BaseModel):
    start_date: date
    end_date: Optional[date] = None
    reason: str = Field(..., min_length=2, max_length=500)


class BookingAssignRequest(BaseModel):
    agency_id: Optional[uuid.UUID] = None
    assigned_agent_id: Optional[uuid.UUID] = None
    assigned_guide_id: Optional[uuid.UUID] = None
    assigned_vehicle_id: Optional[uuid.UUID] = None
    note: Optional[str] = Field(None, max_length=500)


class BookingInternalNoteRequest(BaseModel):
    note: str = Field(..., min_length=1, max_length=2000)


class BookingDocumentAttachRequest(BaseModel):
    document_type: str = Field("document", min_length=2, max_length=80)
    title: str = Field(..., min_length=1, max_length=200)
    document_url: Optional[str] = None
    document_path: Optional[str] = Field(None, max_length=500)
    mime_type: Optional[str] = None
    size_bytes: Optional[int] = Field(None, ge=0)
    notes: Optional[str] = None


class BookingDocumentPresignRequest(BaseModel):
    file_name: str = Field(..., min_length=1, max_length=255)
    mime_type: str = Field(..., min_length=3, max_length=120)
    size_bytes: int = Field(..., gt=0, le=5 * 1024 * 1024)


class ResendConfirmationRequest(BaseModel):
    channel: str = Field("email", pattern="^(email|sms|both)$")
    recipient: Optional[str] = None


class BulkBookingActionRequest(BaseModel):
    booking_ids: List[uuid.UUID] = Field(..., min_length=1, max_length=100)
    action: str = Field(..., pattern="^(confirm|hold|cancel|reject|mark_ticketed|assign_agency)$")
    reason: str = Field(..., min_length=2, max_length=500)
    agency_id: Optional[uuid.UUID] = None


class SagaProviderCallbackRequest(BaseModel):
    saga_id: uuid.UUID
    item_reference: str
    status: str = Field(..., pattern="^(confirmed|rejected)$")
    provider_reference: Optional[str] = None
    reason: Optional[str] = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _validate_vertical(vertical: str) -> str:
    v = vertical.strip().lower()
    if v not in ALL_VERTICALS:
        raise BadRequestError(f"Unsupported booking vertical '{vertical}'. Allowed: {', '.join(ALL_VERTICALS)}")
    return v


def _validate_status(st: str) -> str:
    s = st.strip().lower()
    if s not in ALL_STATUSES:
        raise BadRequestError(f"Unsupported booking status '{st}'. Allowed: {', '.join(ALL_STATUSES)}")
    return s


def _compute_final_price(total_price: float, discount: float, tax: float, service_fee: float) -> float:
    return round(max(0.0, float(total_price) - float(discount) + float(tax) + float(service_fee)), 2)


async def _load_booking_full(db: AsyncSession, booking_id: uuid.UUID) -> Booking:
    stmt = (
        select(Booking)
        .options(
            selectinload(Booking.items),
            selectinload(Booking.passengers),
            selectinload(Booking.payments),
            selectinload(Booking.events),
            selectinload(Booking.documents),
        )
        .where(Booking.id == booking_id)
        .execution_options(populate_existing=True)
    )
    booking = (await db.execute(stmt)).scalar_one_or_none()
    if not booking:
        raise NotFoundError("Booking", booking_id)
    return booking


def _resolve_customer_contact(booking: Booking, profile: Optional[UserProfile]) -> Dict[str, str]:
    meta_contact = (booking.booking_metadata or {}).get("customer_contact", {})
    first_pax = booking.passengers[0] if booking.passengers else None

    full_name = (
        meta_contact.get("name")
        or (f"{first_pax.first_name} {first_pax.last_name}".strip() if first_pax else None)
        or (profile.display_name if profile and profile.display_name else None)
        or (f"{profile.first_name or ''} {profile.last_name or ''}".strip() if profile else "")
        or "Valued Traveler"
    )
    email = meta_contact.get("email") or (first_pax.email if first_pax else None) or (profile.email if profile else None) or "N/A"
    phone = meta_contact.get("phone") or (first_pax.phone if first_pax else None) or (profile.phone if profile else None) or "N/A"
    return {"name": full_name, "email": email, "phone": phone}


def _serialize_booking_summary(
    b: Booking,
    *,
    profile: Optional[UserProfile] = None,
    agency: Optional[Agency] = None,
    guide: Optional[ProviderProfileModel] = None,
    vehicle: Optional[RiderVehicle] = None,
) -> Dict[str, Any]:
    contact = _resolve_customer_contact(b, profile)
    payments = list(b.payments or [])
    latest_payment = sorted(payments, key=lambda p: p.created_at, reverse=True)[0] if payments else None
    meta = b.booking_metadata or {}
    commission_amount = float(meta.get("commission_amount", 0.0) or 0.0)

    return {
        "id": str(b.id),
        "booking_reference": b.booking_reference,
        "product_type": b.product_type,
        "status": b.status,
        "flow_step": b.flow_step,
        "origin_city": b.origin_city,
        "destination_city": b.destination_city,
        "destination_country": b.destination_country or "Bangladesh",
        "start_date": b.start_date.isoformat() if b.start_date else None,
        "end_date": b.end_date.isoformat() if b.end_date else None,
        "number_of_guests": b.number_of_guests,
        "total_price": float(b.total_price or 0),
        "discount_amount": float(b.discount_amount or 0),
        "tax_amount": float(b.tax_amount or 0),
        "service_fee": float(b.service_fee or 0),
        "commission_amount": commission_amount,
        "final_price": float(b.final_price or 0),
        "currency": b.currency,
        "payment_status": latest_payment.payment_status if latest_payment else ("paid" if b.status in ("paid", "confirmed", "ticketed", "completed") else "pending"),
        "payment_method": latest_payment.payment_method if latest_payment else meta.get("payment_method"),
        "customer_id": str(b.user_id),
        "customer_name": contact["name"],
        "customer_email": contact["email"],
        "customer_phone": contact["phone"],
        "agency_id": str(b.agency_id) if b.agency_id else None,
        "agency_name": agency.name if agency else None,
        "assigned_agent_id": str(b.assigned_agent_id) if b.assigned_agent_id else None,
        "assigned_guide_id": str(b.assigned_guide_id) if b.assigned_guide_id else None,
        "assigned_guide_name": guide.full_name if guide else None,
        "assigned_vehicle_id": str(b.assigned_vehicle_id) if b.assigned_vehicle_id else None,
        "assigned_vehicle_label": f"{vehicle.make_model} ({vehicle.plate_number})" if vehicle else None,
        "items_count": len(b.items or []),
        "passengers_count": len(b.passengers or []),
        "created_at": b.created_at.isoformat(),
        "updated_at": b.updated_at.isoformat(),
        "confirmed_at": b.confirmed_at.isoformat() if b.confirmed_at else None,
        "cancelled_at": b.cancelled_at.isoformat() if b.cancelled_at else None,
        "completed_at": b.completed_at.isoformat() if b.completed_at else None,
    }


async def _serialize_booking_detail(db: AsyncSession, b: Booking) -> Dict[str, Any]:
    profile = (await db.execute(select(UserProfile).where(UserProfile.id == b.user_id))).scalar_one_or_none()
    agency = (await db.execute(select(Agency).where(Agency.id == b.agency_id))).scalar_one_or_none() if b.agency_id else None
    guide = (await db.execute(select(ProviderProfileModel).where(ProviderProfileModel.id == b.assigned_guide_id))).scalar_one_or_none() if b.assigned_guide_id else None
    vehicle = (await db.execute(select(RiderVehicle).where(RiderVehicle.id == b.assigned_vehicle_id))).scalar_one_or_none() if b.assigned_vehicle_id else None
    agent_profile = (await db.execute(select(UserProfile).where(UserProfile.id == b.assigned_agent_id))).scalar_one_or_none() if b.assigned_agent_id else None
    tickets = list((await db.execute(select(Ticket).where(Ticket.booking_id == b.id))).scalars().all())
    saga = (await db.execute(select(BookingSagaExecution).where(BookingSagaExecution.trip_booking_id == b.id))).scalar_one_or_none()

    base = _serialize_booking_summary(b, profile=profile, agency=agency, guide=guide, vehicle=vehicle)
    base.update({
        "notes": b.notes,
        "special_requests": b.special_requests,
        "cancellation_policy": b.cancellation_policy or {},
        "booking_metadata": b.booking_metadata or {},
        "rejected_at": b.rejected_at.isoformat() if b.rejected_at else None,
        "held_at": b.held_at.isoformat() if b.held_at else None,
        "rescheduled_at": b.rescheduled_at.isoformat() if b.rescheduled_at else None,
        "assigned_agent_name": (
            agent_profile.display_name or f"{agent_profile.first_name or ''} {agent_profile.last_name or ''}".strip()
            if agent_profile
            else None
        ),
        "items": [
            {
                "id": str(it.id),
                "product_id": str(it.product_id) if it.product_id else None,
                "product_type": it.product_type,
                "product_name": it.product_name,
                "description": it.description,
                "quantity": it.quantity,
                "unit_price": float(it.unit_price or 0),
                "line_total": float(it.line_total or 0),
                "metadata": it.item_metadata or {},
            }
            for it in (b.items or [])
        ],
        "passengers": [
            {
                "id": str(p.id),
                "first_name": p.first_name,
                "last_name": p.last_name,
                "email": p.email,
                "phone": p.phone,
                "passenger_type": p.passenger_type,
                "passport_number": p.passport_number,
                "seat_preference": p.seat_preference,
            }
            for p in (b.passengers or [])
        ],
        "payments": [
            {
                "id": str(pm.id),
                "payment_method": pm.payment_method,
                "payment_status": pm.payment_status,
                "amount": float(pm.amount or 0),
                "currency": pm.currency,
                "transaction_id": pm.transaction_id,
                "payment_gateway": pm.payment_gateway,
                "processed_at": pm.processed_at.isoformat() if pm.processed_at else None,
                "created_at": pm.created_at.isoformat(),
            }
            for pm in (b.payments or [])
        ],
        "documents": [
            {
                "id": str(d.id),
                "document_type": d.document_type,
                "title": d.title or d.document_type,
                "document_url": d.document_url,
                "document_path": d.document_path,
                "mime_type": d.mime_type,
                "size_bytes": d.size_bytes,
                "notes": d.notes,
                "created_at": d.created_at.isoformat(),
            }
            for d in sorted((b.documents or []), key=lambda x: x.created_at, reverse=True)
        ],
        "tickets": [
            {
                "id": str(t.id),
                "passenger_name": t.passenger_name,
                "service_type": t.service_type,
                "seat": t.seat,
                "status": t.status,
                "valid_from": t.valid_from.isoformat(),
                "valid_to": t.valid_to.isoformat(),
            }
            for t in tickets
        ],
        "timeline": [
            {
                "id": str(ev.id),
                "type": ev.type,
                "actor_id": str(ev.actor_id) if ev.actor_id else None,
                "payload": ev.payload or {},
                "created_at": ev.created_at.isoformat(),
            }
            for ev in sorted((b.events or []), key=lambda x: x.created_at, reverse=True)
        ],
        "saga_execution": (
            {
                "id": str(saga.id),
                "current_step": saga.current_step,
                "step_states": saga.step_states,
                "error_details": saga.error_details,
                "updated_at": saga.updated_at.isoformat(),
            }
            if saga
            else None
        ),
    })
    return base


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/assignment-options", response_model=StandardResponse[Dict[str, Any]])
async def get_booking_assignment_options(
    current_user: CurrentUser = Depends(require_admin_permission("bookings.view")),
    db: AsyncSession = Depends(get_db),
):
    """Return live Agencies, Admin Agents, Verified Guides, and Vehicles for booking assignment dropdowns."""
    agencies = (await db.execute(select(Agency).order_by(Agency.name.asc()).limit(100))).scalars().all()
    admin_rows = (await db.execute(select(AdminUser).where(AdminUser.status == "active"))).scalars().all()
    admin_user_ids = [a.user_id for a in admin_rows]
    agent_profiles = {}
    if admin_user_ids:
        for p in (await db.execute(select(UserProfile).where(UserProfile.id.in_(admin_user_ids)))).scalars().all():
            agent_profiles[p.id] = p

    guides = (
        await db.execute(select(ProviderProfileModel).order_by(ProviderProfileModel.full_name.asc()).limit(100))
    ).scalars().all()
    vehicles = (
        await db.execute(select(RiderVehicle).order_by(RiderVehicle.make_model.asc()).limit(100))
    ).scalars().all()

    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Assignment options loaded",
        data={
            "agencies": [{"id": str(a.id), "name": a.name, "status": a.verification_status} for a in agencies],
            "agents": [
                {
                    "id": str(a.user_id),
                    "name": (
                        agent_profiles[a.user_id].display_name
                        or f"{agent_profiles[a.user_id].first_name or ''} {agent_profiles[a.user_id].last_name or ''}".strip()
                        or agent_profiles[a.user_id].email
                        or str(a.user_id)[:8]
                    )
                    if a.user_id in agent_profiles
                    else f"Admin ({a.role})",
                    "role": a.role,
                }
                for a in admin_rows
            ],
            "guides": [
                {"id": str(g.id), "name": g.full_name, "destination": g.primary_destination, "verified": g.verification_status}
                for g in guides
            ],
            "vehicles": [
                {"id": str(v.id), "label": f"{v.make_model} ({v.plate_number})", "mode": v.vehicle_mode, "verified": v.is_verified}
                for v in vehicles
            ],
        },
    )


@router.get("", response_model=StandardResponse[Dict[str, Any]])
async def list_admin_bookings(
    vertical: Optional[str] = Query(None, description="All 9+ verticals or 'all'"),
    status_filter: Optional[str] = Query(None, alias="status", description="Any of the 16 statuses or 'all'"),
    payment_status: Optional[str] = Query(None),
    agency_id: Optional[uuid.UUID] = Query(None),
    country: Optional[str] = Query(None),
    destination: Optional[str] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    travel_date_from: Optional[date] = Query(None),
    travel_date_to: Optional[date] = Query(None),
    search: Optional[str] = Query(None),
    sort_by: str = Query("created_at", pattern="^(created_at|start_date|final_price|status|booking_reference)$"),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: CurrentUser = Depends(require_admin_permission("bookings.view")),
    db: AsyncSession = Depends(get_db),
):
    """
    List all platform bookings with multi-vertical, 16-status, date, country,
    agency, payment-status, and search filtering.
    """
    stmt = select(Booking).options(
        selectinload(Booking.items),
        selectinload(Booking.passengers),
        selectinload(Booking.payments),
    )

    if vertical and vertical.lower() != "all":
        v = _validate_vertical(vertical)
        if v == "tour":
            stmt = stmt.where(Booking.product_type.in_(["tour", "package"]))
        elif v == "vehicle":
            stmt = stmt.where(Booking.product_type.in_(["vehicle", "car"]))
        else:
            stmt = stmt.where(Booking.product_type == v)

    if status_filter and status_filter.lower() != "all":
        s = _validate_status(status_filter)
        if s == "awaiting_payment":
            stmt = stmt.where(Booking.status.in_(["awaiting_payment", "payment_pending"]))
        else:
            stmt = stmt.where(Booking.status == s)

    if agency_id:
        stmt = stmt.where(Booking.agency_id == agency_id)

    if country and country.lower() != "all":
        stmt = stmt.where(Booking.destination_country.ilike(f"%{country.strip()}%"))

    if destination:
        stmt = stmt.where(
            or_(
                Booking.destination_city.ilike(f"%{destination.strip()}%"),
                Booking.origin_city.ilike(f"%{destination.strip()}%"),
            )
        )

    if date_from:
        stmt = stmt.where(Booking.created_at >= datetime.combine(date_from, datetime.min.time(), tzinfo=timezone.utc))
    if date_to:
        stmt = stmt.where(Booking.created_at <= datetime.combine(date_to, datetime.max.time(), tzinfo=timezone.utc))
    if travel_date_from:
        stmt = stmt.where(Booking.start_date >= travel_date_from)
    if travel_date_to:
        stmt = stmt.where(Booking.start_date <= travel_date_to)

    sort_col = {
        "created_at": Booking.created_at,
        "start_date": Booking.start_date,
        "final_price": Booking.final_price,
        "status": Booking.status,
        "booking_reference": Booking.booking_reference,
    }[sort_by]
    stmt = stmt.order_by(sort_col.asc() if sort_dir == "asc" else sort_col.desc())

    all_matching = list((await db.execute(stmt)).scalars().all())

    # Batch hydrate related profiles, agencies, guides, and vehicles
    user_ids = {b.user_id for b in all_matching}
    agency_ids = {b.agency_id for b in all_matching if b.agency_id}
    guide_ids = {b.assigned_guide_id for b in all_matching if b.assigned_guide_id}
    vehicle_ids = {b.assigned_vehicle_id for b in all_matching if b.assigned_vehicle_id}

    profiles_map: Dict[uuid.UUID, UserProfile] = {}
    if user_ids:
        for p in (await db.execute(select(UserProfile).where(UserProfile.id.in_(list(user_ids))))).scalars().all():
            profiles_map[p.id] = p

    agencies_map: Dict[uuid.UUID, Agency] = {}
    if agency_ids:
        for a in (await db.execute(select(Agency).where(Agency.id.in_(list(agency_ids))))).scalars().all():
            agencies_map[a.id] = a

    guides_map: Dict[uuid.UUID, ProviderProfileModel] = {}
    if guide_ids:
        for g in (await db.execute(select(ProviderProfileModel).where(ProviderProfileModel.id.in_(list(guide_ids))))).scalars().all():
            guides_map[g.id] = g

    vehicles_map: Dict[uuid.UUID, RiderVehicle] = {}
    if vehicle_ids:
        for v in (await db.execute(select(RiderVehicle).where(RiderVehicle.id.in_(list(vehicle_ids))))).scalars().all():
            vehicles_map[v.id] = v

    serialized = [
        _serialize_booking_summary(
            b,
            profile=profiles_map.get(b.user_id),
            agency=agencies_map.get(b.agency_id) if b.agency_id else None,
            guide=guides_map.get(b.assigned_guide_id) if b.assigned_guide_id else None,
            vehicle=vehicles_map.get(b.assigned_vehicle_id) if b.assigned_vehicle_id else None,
        )
        for b in all_matching
    ]

    if payment_status and payment_status.lower() != "all":
        ps = payment_status.strip().lower()
        serialized = [row for row in serialized if (row.get("payment_status") or "").lower() == ps]

    if search and search.strip():
        q = search.strip().lower()
        serialized = [
            row
            for row in serialized
            if q in row["id"].lower()
            or q in row["booking_reference"].lower()
            or q in (row["destination_city"] or "").lower()
            or q in (row["origin_city"] or "").lower()
            or q in (row["customer_name"] or "").lower()
            or q in (row["customer_email"] or "").lower()
            or q in (row["customer_phone"] or "").lower()
            or q in (row["agency_name"] or "").lower()
        ]

    total = len(serialized)
    total_pages = max(1, (total + page_size - 1) // page_size)
    start = (page - 1) * page_size
    page_items = serialized[start : start + page_size]

    summary = {
        "total": total,
        "confirmed": sum(1 for r in serialized if r["status"] in ("confirmed", "ticketed", "completed")),
        "pending": sum(1 for r in serialized if r["status"] in ("draft", "pending", "awaiting_payment", "payment_pending", "payment_processing", "processing", "on_hold")),
        "cancelled": sum(1 for r in serialized if r["status"] in ("cancelled", "cancellation_requested", "failed")),
        "refunded": sum(1 for r in serialized if r["status"] in ("refunded", "refund_requested", "partially_refunded")),
        "total_gmv_bdt": round(sum(r["final_price"] for r in serialized if r["status"] not in ("cancelled", "failed")), 2),
    }

    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"Loaded {len(page_items)} of {total} bookings",
        data={
            "items": page_items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_prev": page > 1,
            "summary": summary,
        },
    )


@router.post("", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_manual_booking(
    payload: AdminManualBookingCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.modify")),
    db: AsyncSession = Depends(get_db),
):
    """Create a manual booking across any vertical with passengers, line items, and audit trail."""
    product_type = _validate_vertical(payload.product_type)
    target_status = _validate_status(payload.status)

    target_user_id = payload.customer_id
    if not target_user_id and payload.customer_email:
        prof = (
            await db.execute(select(UserProfile).where(UserProfile.email == payload.customer_email))
        ).scalar_one_or_none()
        if prof:
            target_user_id = prof.id
    if not target_user_id:
        target_user_id = current_user.id

    if payload.agency_id:
        agency = (await db.execute(select(Agency).where(Agency.id == payload.agency_id))).scalar_one_or_none()
        if not agency:
            raise NotFoundError("Agency", payload.agency_id)

    final_price = _compute_final_price(
        payload.total_price, payload.discount_amount, payload.tax_amount, payload.service_fee
    )
    now = datetime.now(timezone.utc)
    booking_ref = generate_booking_reference()

    booking = Booking(
        id=uuid.uuid4(),
        user_id=target_user_id,
        agency_id=payload.agency_id,
        assigned_agent_id=payload.assigned_agent_id,
        assigned_guide_id=payload.assigned_guide_id,
        assigned_vehicle_id=payload.assigned_vehicle_id,
        booking_reference=booking_ref,
        product_type=product_type,
        status=target_status,
        flow_step="confirmed" if target_status in ("confirmed", "ticketed", "completed") else "payment",
        origin_city=payload.origin_city,
        destination_city=payload.destination_city,
        destination_country=payload.destination_country,
        start_date=payload.start_date,
        end_date=payload.end_date,
        number_of_guests=payload.number_of_guests,
        total_price=payload.total_price,
        discount_amount=payload.discount_amount,
        tax_amount=payload.tax_amount,
        service_fee=payload.service_fee,
        final_price=final_price,
        currency=payload.currency,
        notes=payload.notes,
        special_requests=payload.special_requests,
        confirmed_at=now if target_status in ("confirmed", "ticketed", "completed") else None,
        booking_metadata={
            "created_by_admin": str(current_user.id),
            "manual_booking": True,
            "commission_amount": payload.commission_amount,
            "customer_contact": {
                "name": payload.customer_name,
                "email": payload.customer_email,
                "phone": payload.customer_phone,
            },
        },
    )
    db.add(booking)
    await db.flush()

    if payload.items:
        for it in payload.items:
            db.add(
                BookingItem(
                    id=uuid.uuid4(),
                    booking_id=booking.id,
                    product_id=it.product_id,
                    product_type=_validate_vertical(it.product_type),
                    product_name=it.product_name,
                    description=it.description,
                    quantity=it.quantity,
                    unit_price=it.unit_price,
                    line_total=round(it.unit_price * it.quantity, 2),
                    item_metadata=it.metadata,
                )
            )
    else:
        db.add(
            BookingItem(
                id=uuid.uuid4(),
                booking_id=booking.id,
                product_type=product_type,
                product_name=f"{product_type.title()} — {payload.destination_city}",
                description="Manual Admin Booking",
                quantity=payload.number_of_guests,
                unit_price=payload.total_price,
                line_total=payload.total_price,
            )
        )

    if payload.passengers:
        for p in payload.passengers:
            db.add(
                BookingPassenger(
                    id=uuid.uuid4(),
                    booking_id=booking.id,
                    first_name=p.first_name,
                    last_name=p.last_name,
                    email=p.email or payload.customer_email,
                    phone=p.phone or payload.customer_phone,
                    passenger_type=p.passenger_type,
                    passport_number=p.passport_number,
                    seat_preference=p.seat_preference,
                )
            )
    else:
        parts = payload.customer_name.strip().split(" ", 1)
        db.add(
            BookingPassenger(
                id=uuid.uuid4(),
                booking_id=booking.id,
                first_name=parts[0],
                last_name=parts[1] if len(parts) > 1 else "Traveler",
                email=payload.customer_email,
                phone=payload.customer_phone,
                passenger_type="adult",
            )
        )

    if payload.payment_method:
        p_status = payload.payment_status or ("completed" if target_status in ("paid", "confirmed", "ticketed", "completed") else "pending")
        db.add(
            BookingPayment(
                id=uuid.uuid4(),
                booking_id=booking.id,
                payment_method=payload.payment_method,
                payment_status=p_status,
                amount=final_price,
                currency=payload.currency,
                transaction_id=f"MAN-{uuid.uuid4().hex[:10].upper()}",
                payment_gateway="manual_admin",
                processed_at=now if p_status == "completed" else None,
            )
        )

    db.add(
        BookingEvent(
            booking_id=booking.id,
            type="manual_booking_created",
            actor_id=current_user.id,
            payload={"reference": booking_ref, "status": target_status, "final_price": final_price},
        )
    )
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="BOOKING_MANUAL_CREATED",
        module="BOOKING",
        entity_type="booking",
        entity_id=str(booking.id),
        details={"reference": booking_ref, "product_type": product_type, "final_price": final_price},
        request=request,
    )
    await db.commit()

    full_booking = await _load_booking_full(db, booking.id)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"Manual booking {booking_ref} created",
        data=await _serialize_booking_detail(db, full_booking),
    )


@router.post("/bulk", response_model=StandardResponse[Dict[str, Any]])
async def bulk_operate_bookings(
    payload: BulkBookingActionRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.modify")),
    db: AsyncSession = Depends(get_db),
):
    """Execute bulk status transitions or agency assignment across multiple bookings."""
    if payload.action == "cancel" and not current_user.has_admin_permission("bookings.cancel"):
        raise PermissionDeniedError("Missing bookings.cancel permission for bulk cancellation")

    if payload.action == "assign_agency":
        if not payload.agency_id:
            raise BadRequestError("agency_id is required for assign_agency bulk action")
        agency = (await db.execute(select(Agency).where(Agency.id == payload.agency_id))).scalar_one_or_none()
        if not agency:
            raise NotFoundError("Agency", payload.agency_id)

    now = datetime.now(timezone.utc)
    updated_ids: List[str] = []
    failed_ids: List[str] = []

    for bid in payload.booking_ids:
        booking = (await db.execute(select(Booking).where(Booking.id == bid))).scalar_one_or_none()
        if not booking:
            failed_ids.append(str(bid))
            continue

        prev_status = booking.status
        if payload.action == "confirm":
            booking.status = "confirmed"
            booking.confirmed_at = now
        elif payload.action == "hold":
            booking.status = "on_hold"
            booking.held_at = now
        elif payload.action == "cancel":
            booking.status = "cancelled"
            booking.cancelled_at = now
        elif payload.action == "reject":
            booking.status = "failed"
            booking.rejected_at = now
        elif payload.action == "mark_ticketed":
            booking.status = "ticketed"
        elif payload.action == "assign_agency":
            booking.agency_id = payload.agency_id

        db.add(
            BookingEvent(
                booking_id=booking.id,
                type=f"bulk_{payload.action}",
                actor_id=current_user.id,
                payload={"previous_status": prev_status, "new_status": booking.status, "reason": payload.reason},
            )
        )
        updated_ids.append(str(bid))

    await write_admin_audit_log(
        db,
        actor=current_user,
        action=f"BOOKING_BULK_{payload.action.upper()}",
        module="BOOKING",
        entity_type="booking_batch",
        entity_id=",".join(updated_ids[:5]) or "none",
        details={"action": payload.action, "updated_count": len(updated_ids), "failed_count": len(failed_ids), "reason": payload.reason},
        request=request,
    )
    await db.commit()

    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"Bulk action '{payload.action}' applied to {len(updated_ids)} booking(s)",
        data={"updated_count": len(updated_ids), "updated_ids": updated_ids, "failed_ids": failed_ids},
    )


@router.post("/saga/provider-callback", response_model=StandardResponse[Dict[str, Any]])
async def receive_saga_provider_callback(
    payload: SagaProviderCallbackRequest,
    x_saga_signature: Optional[str] = Header(None, alias="X-Saga-Signature"),
    current_user: Optional[CurrentUser] = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Process asynchronous supplier confirmation/rejection callbacks for BookingSagaOrchestrator.
    Secured via HMAC X-Saga-Signature or authenticated administrator permission.
    """
    expected_sig = compute_saga_callback_signature(str(payload.saga_id), payload.item_reference)
    sig_ok = bool(x_saga_signature and hmac.compare_digest(x_saga_signature.strip(), expected_sig))
    admin_ok = bool(current_user and current_user.is_active_admin and current_user.has_admin_permission("bookings.modify"))
    if not (sig_ok or admin_ok):
        raise PermissionDeniedError("Invalid saga provider callback signature or missing admin authorization")

    try:
        result = await BookingSagaOrchestrator.handle_provider_callback(
            db,
            saga_id=payload.saga_id,
            item_reference=payload.item_reference,
            status=payload.status,
            provider_reference=payload.provider_reference,
            reason=payload.reason,
        )
    except ValueError as exc:
        raise NotFoundError("SagaExecution", str(exc))

    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"Saga callback processed ({result.get('status')})",
        data=result,
    )


@router.get("/{booking_id}", response_model=StandardResponse[Dict[str, Any]])
async def get_admin_booking_detail(
    booking_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.view")),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve complete 360-degree booking details for admin operations."""
    booking = await _load_booking_full(db, booking_id)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Booking details retrieved",
        data=await _serialize_booking_detail(db, booking),
    )


@router.patch("/{booking_id}", response_model=StandardResponse[Dict[str, Any]])
async def edit_admin_booking(
    booking_id: uuid.UUID,
    payload: AdminBookingEditRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.modify")),
    db: AsyncSession = Depends(get_db),
):
    """Controlled administrative edit of booking dates, itinerary info, and pricing breakdown."""
    booking = await _load_booking_full(db, booking_id)
    changes: Dict[str, Any] = {}

    fields = [
        "origin_city", "destination_city", "destination_country",
        "start_date", "end_date", "number_of_guests",
        "total_price", "discount_amount", "tax_amount", "service_fee",
        "currency", "notes", "special_requests",
    ]
    for f in fields:
        new_val = getattr(payload, f)
        if new_val is not None:
            old_val = getattr(booking, f)
            if old_val != new_val:
                changes[f] = {"before": str(old_val), "after": str(new_val)}
                setattr(booking, f, new_val)

    meta = dict(booking.booking_metadata or {})
    if payload.commission_amount is not None:
        changes["commission_amount"] = {
            "before": meta.get("commission_amount", 0.0),
            "after": payload.commission_amount,
        }
        meta["commission_amount"] = payload.commission_amount
        booking.booking_metadata = meta

    booking.final_price = _compute_final_price(
        float(booking.total_price or 0),
        float(booking.discount_amount or 0),
        float(booking.tax_amount or 0),
        float(booking.service_fee or 0),
    )

    db.add(
        BookingEvent(
            booking_id=booking.id,
            type="admin_edited",
            actor_id=current_user.id,
            payload={"reason": payload.edit_reason, "changes": changes},
        )
    )
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="BOOKING_EDITED",
        module="BOOKING",
        entity_type="booking",
        entity_id=str(booking.id),
        details={"reason": payload.edit_reason, "changes": changes},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Booking updated",
        data=await _serialize_booking_detail(db, await _load_booking_full(db, booking.id)),
    )


async def _transition_admin_booking(
    db: AsyncSession,
    *,
    booking_id: uuid.UUID,
    target_status: str,
    action_name: str,
    reason: str,
    current_user: CurrentUser,
    request: Request,
) -> Dict[str, Any]:
    booking = await _load_booking_full(db, booking_id)
    prev_status = booking.status
    now = datetime.now(timezone.utc)
    booking.status = target_status

    if target_status == "confirmed":
        booking.confirmed_at = now
        booking.flow_step = "confirmed"
    elif target_status == "cancelled":
        booking.cancelled_at = now
        booking.flow_step = "cancelled"
    elif target_status == "on_hold":
        booking.held_at = now
    elif target_status == "failed":
        booking.rejected_at = now
    elif target_status == "completed":
        booking.completed_at = now
        booking.flow_step = "completed"

    db.add(
        BookingEvent(
            booking_id=booking.id,
            type=f"admin_{action_name.lower()}",
            actor_id=current_user.id,
            payload={"previous_status": prev_status, "new_status": target_status, "reason": reason},
        )
    )
    await write_admin_audit_log(
        db,
        actor=current_user,
        action=f"BOOKING_{action_name.upper()}",
        module="BOOKING",
        entity_type="booking",
        entity_id=str(booking.id),
        details={"previous_status": prev_status, "new_status": target_status, "reason": reason},
        request=request,
    )
    await db.commit()
    return await _serialize_booking_detail(db, await _load_booking_full(db, booking.id))


@router.post("/{booking_id}/confirm", response_model=StandardResponse[Dict[str, Any]])
async def confirm_admin_booking(
    booking_id: uuid.UUID,
    payload: BookingActionNoteRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.modify")),
    db: AsyncSession = Depends(get_db),
):
    data = await _transition_admin_booking(
        db, booking_id=booking_id, target_status="confirmed", action_name="confirmed",
        reason=payload.reason, current_user=current_user, request=request
    )
    return StandardResponse[Dict[str, Any]](success=True, message="Booking confirmed", data=data)


@router.post("/{booking_id}/reject", response_model=StandardResponse[Dict[str, Any]])
async def reject_admin_booking(
    booking_id: uuid.UUID,
    payload: BookingActionNoteRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.modify")),
    db: AsyncSession = Depends(get_db),
):
    data = await _transition_admin_booking(
        db, booking_id=booking_id, target_status="failed", action_name="rejected",
        reason=payload.reason, current_user=current_user, request=request
    )
    return StandardResponse[Dict[str, Any]](success=True, message="Booking rejected", data=data)


@router.post("/{booking_id}/hold", response_model=StandardResponse[Dict[str, Any]])
async def hold_admin_booking(
    booking_id: uuid.UUID,
    payload: BookingActionNoteRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.modify")),
    db: AsyncSession = Depends(get_db),
):
    data = await _transition_admin_booking(
        db, booking_id=booking_id, target_status="on_hold", action_name="held",
        reason=payload.reason, current_user=current_user, request=request
    )
    return StandardResponse[Dict[str, Any]](success=True, message="Booking placed on hold", data=data)


@router.post("/{booking_id}/cancel", response_model=StandardResponse[Dict[str, Any]])
async def cancel_admin_booking(
    booking_id: uuid.UUID,
    payload: BookingActionNoteRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.cancel")),
    db: AsyncSession = Depends(get_db),
):
    data = await _transition_admin_booking(
        db, booking_id=booking_id, target_status="cancelled", action_name="cancelled",
        reason=payload.reason, current_user=current_user, request=request
    )
    return StandardResponse[Dict[str, Any]](success=True, message="Booking cancelled", data=data)


@router.post("/{booking_id}/reschedule", response_model=StandardResponse[Dict[str, Any]])
async def reschedule_admin_booking(
    booking_id: uuid.UUID,
    payload: BookingRescheduleRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.modify")),
    db: AsyncSession = Depends(get_db),
):
    """Reschedule booking travel dates with audit trail and timeline entry."""
    if payload.end_date and payload.end_date < payload.start_date:
        raise BadRequestError("end_date cannot be earlier than start_date")

    booking = await _load_booking_full(db, booking_id)
    prev_dates = {
        "start_date": booking.start_date.isoformat() if booking.start_date else None,
        "end_date": booking.end_date.isoformat() if booking.end_date else None,
    }
    booking.start_date = payload.start_date
    booking.end_date = payload.end_date or payload.start_date
    booking.rescheduled_at = datetime.now(timezone.utc)

    db.add(
        BookingEvent(
            booking_id=booking.id,
            type="rescheduled",
            actor_id=current_user.id,
            payload={
                "previous_dates": prev_dates,
                "new_dates": {
                    "start_date": booking.start_date.isoformat(),
                    "end_date": booking.end_date.isoformat(),
                },
                "reason": payload.reason,
            },
        )
    )
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="BOOKING_RESCHEDULED",
        module="BOOKING",
        entity_type="booking",
        entity_id=str(booking.id),
        details={"previous_dates": prev_dates, "reason": payload.reason},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Booking rescheduled",
        data=await _serialize_booking_detail(db, await _load_booking_full(db, booking.id)),
    )


@router.post("/{booking_id}/assign", response_model=StandardResponse[Dict[str, Any]])
async def assign_booking_resources(
    booking_id: uuid.UUID,
    payload: BookingAssignRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.modify")),
    db: AsyncSession = Depends(get_db),
):
    """Assign Agency, Admin Agent, Local Guide, or Vehicle to a booking."""
    booking = await _load_booking_full(db, booking_id)
    assigned: Dict[str, Optional[str]] = {}

    if payload.agency_id is not None:
        agency = (await db.execute(select(Agency).where(Agency.id == payload.agency_id))).scalar_one_or_none()
        if not agency:
            raise NotFoundError("Agency", payload.agency_id)
        booking.agency_id = payload.agency_id
        assigned["agency_id"] = str(payload.agency_id)

    if payload.assigned_agent_id is not None:
        booking.assigned_agent_id = payload.assigned_agent_id
        assigned["assigned_agent_id"] = str(payload.assigned_agent_id)

    if payload.assigned_guide_id is not None:
        guide = (
            await db.execute(select(ProviderProfileModel).where(ProviderProfileModel.id == payload.assigned_guide_id))
        ).scalar_one_or_none()
        if not guide:
            raise NotFoundError("Guide", payload.assigned_guide_id)
        booking.assigned_guide_id = payload.assigned_guide_id
        assigned["assigned_guide_id"] = str(payload.assigned_guide_id)

    if payload.assigned_vehicle_id is not None:
        vehicle = (
            await db.execute(select(RiderVehicle).where(RiderVehicle.id == payload.assigned_vehicle_id))
        ).scalar_one_or_none()
        if not vehicle:
            raise NotFoundError("Vehicle", payload.assigned_vehicle_id)
        booking.assigned_vehicle_id = payload.assigned_vehicle_id
        assigned["assigned_vehicle_id"] = str(payload.assigned_vehicle_id)

    db.add(
        BookingEvent(
            booking_id=booking.id,
            type="resources_assigned",
            actor_id=current_user.id,
            payload={"assigned": assigned, "note": payload.note},
        )
    )
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="BOOKING_RESOURCES_ASSIGNED",
        module="BOOKING",
        entity_type="booking",
        entity_id=str(booking.id),
        details={"assigned": assigned, "note": payload.note},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Operational resources assigned to booking",
        data=await _serialize_booking_detail(db, await _load_booking_full(db, booking.id)),
    )


@router.post("/{booking_id}/notes", response_model=StandardResponse[Dict[str, Any]])
async def add_booking_internal_note(
    booking_id: uuid.UUID,
    payload: BookingInternalNoteRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.modify")),
    db: AsyncSession = Depends(get_db),
):
    """Append an internal operational note to booking timeline and metadata."""
    booking = await _load_booking_full(db, booking_id)
    meta = dict(booking.booking_metadata or {})
    notes_list = list(meta.get("internal_notes", []))
    notes_list.append({
        "id": str(uuid.uuid4()),
        "author_id": str(current_user.id),
        "author_name": current_user.full_name or current_user.email or "Admin",
        "note": payload.note,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
    meta["internal_notes"] = notes_list
    booking.booking_metadata = meta

    db.add(
        BookingEvent(
            booking_id=booking.id,
            type="admin_internal_note",
            actor_id=current_user.id,
            payload={"note": payload.note, "author": current_user.full_name or current_user.email},
        )
    )
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="BOOKING_NOTE_ADDED",
        module="BOOKING",
        entity_type="booking",
        entity_id=str(booking.id),
        details={"note": payload.note},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Internal note recorded",
        data=await _serialize_booking_detail(db, await _load_booking_full(db, booking.id)),
    )


@router.post("/{booking_id}/documents/presign", response_model=StandardResponse[PresignedUploadResponse])
async def presign_booking_document_upload(
    booking_id: uuid.UUID,
    payload: BookingDocumentPresignRequest,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.modify")),
    db: AsyncSession = Depends(get_db),
):
    """Generate a Cloudflare R2/S3 presigned upload URL for a booking attachment."""
    await _load_booking_full(db, booking_id)
    presign_req = PresignedUploadRequest(
        file_name=payload.file_name,
        mime_type=payload.mime_type,
        size_bytes=payload.size_bytes,
        entity_type=AllowedEntityType.TICKET_ATTACHMENT,
        entity_id=str(booking_id),
    )
    res = StorageService.generate_presigned_upload_url(request=presign_req, user_id=current_user.id)
    return StandardResponse[PresignedUploadResponse](
        success=True,
        message="Booking document upload URL generated",
        data=res,
    )


@router.post("/{booking_id}/documents", response_model=StandardResponse[Dict[str, Any]])
async def attach_booking_document(
    booking_id: uuid.UUID,
    payload: BookingDocumentAttachRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.modify")),
    db: AsyncSession = Depends(get_db),
):
    """Attach an uploaded document (visa, passport, voucher, itinerary) to a booking."""
    booking = await _load_booking_full(db, booking_id)
    doc = BookingDocument(
        id=uuid.uuid4(),
        booking_id=booking.id,
        document_type=payload.document_type,
        title=payload.title,
        document_url=payload.document_url,
        document_path=payload.document_path,
        mime_type=payload.mime_type,
        size_bytes=payload.size_bytes,
        uploaded_by=current_user.id,
        notes=payload.notes,
    )
    db.add(doc)
    db.add(
        BookingEvent(
            booking_id=booking.id,
            type="document_uploaded",
            actor_id=current_user.id,
            payload={"document_type": payload.document_type, "title": payload.title},
        )
    )
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="BOOKING_DOCUMENT_UPLOADED",
        module="BOOKING",
        entity_type="booking",
        entity_id=str(booking.id),
        details={"document_type": payload.document_type, "title": payload.title},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Document attached to booking",
        data=await _serialize_booking_detail(db, await _load_booking_full(db, booking.id)),
    )


@router.post("/{booking_id}/resend-confirmation", response_model=StandardResponse[Dict[str, Any]])
async def resend_booking_confirmation(
    booking_id: uuid.UUID,
    payload: ResendConfirmationRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.modify")),
    db: AsyncSession = Depends(get_db),
):
    """Resend booking confirmation & voucher link via Notification Outbox."""
    booking = await _load_booking_full(db, booking_id)
    profile = (await db.execute(select(UserProfile).where(UserProfile.id == booking.user_id))).scalar_one_or_none()
    contact = _resolve_customer_contact(booking, profile)

    try:
        from app.notifications.events.booking import BookingConfirmedEvent
        from app.notifications.outbox.publisher import OutboxPublisher

        ev = BookingConfirmedEvent(
            booking_id=booking.id,
            booking_reference=booking.booking_reference,
            user_id=booking.user_id,
            customer_name=contact["name"],
            product_type=booking.product_type,
            destination=booking.destination_city,
            total_paid=float(booking.final_price or 0),
            currency=booking.currency or "BDT",
            deep_link="/(tabs)/trips",
            headers={
                "source_service": "admin_bookings",
                "channel_override": payload.channel,
                "recipient_override": payload.recipient,
            },
        )
        await OutboxPublisher.publish_idempotent(
            db,
            ev,
            idempotency_key=f"resend_confirm:{booking.id}:{datetime.now(timezone.utc).timestamp()}",
        )
    except Exception as outbox_err:
        logger.warning(f"Could not stage resend confirmation outbox event: {outbox_err}")

    db.add(
        BookingEvent(
            booking_id=booking.id,
            type="confirmation_resent",
            actor_id=current_user.id,
            payload={"channel": payload.channel, "recipient": payload.recipient or contact["email"]},
        )
    )
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="BOOKING_CONFIRMATION_RESENT",
        module="BOOKING",
        entity_type="booking",
        entity_id=str(booking.id),
        details={"channel": payload.channel, "recipient": payload.recipient or contact["email"]},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"Booking confirmation queued via {payload.channel}",
        data={"booking_id": str(booking.id), "channel": payload.channel},
    )


@router.get("/{booking_id}/invoice.pdf")
async def download_booking_invoice_pdf(
    booking_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.view")),
    db: AsyncSession = Depends(get_db),
):
    """Generate and stream a real commercial Tax Invoice PDF for the booking."""
    booking = await _load_booking_full(db, booking_id)
    profile = (await db.execute(select(UserProfile).where(UserProfile.id == booking.user_id))).scalar_one_or_none()
    agency = (await db.execute(select(Agency).where(Agency.id == booking.agency_id))).scalar_one_or_none() if booking.agency_id else None
    contact = _resolve_customer_contact(booking, profile)

    pdf_bytes = build_booking_invoice_pdf(
        booking,
        customer_name=contact["name"],
        customer_email=contact["email"],
        customer_phone=contact["phone"],
        agency_name=agency.name if agency else None,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="invoice-{booking.booking_reference}.pdf"',
            "Content-Length": str(len(pdf_bytes)),
        },
    )


@router.get("/{booking_id}/voucher.pdf")
async def download_booking_voucher_pdf(
    booking_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.view")),
    db: AsyncSession = Depends(get_db),
):
    """Generate and stream a real Official E-Ticket / Travel Voucher PDF with QR verification."""
    booking = await _load_booking_full(db, booking_id)
    profile = (await db.execute(select(UserProfile).where(UserProfile.id == booking.user_id))).scalar_one_or_none()
    agency = (await db.execute(select(Agency).where(Agency.id == booking.agency_id))).scalar_one_or_none() if booking.agency_id else None
    guide = (await db.execute(select(ProviderProfileModel).where(ProviderProfileModel.id == booking.assigned_guide_id))).scalar_one_or_none() if booking.assigned_guide_id else None
    vehicle = (await db.execute(select(RiderVehicle).where(RiderVehicle.id == booking.assigned_vehicle_id))).scalar_one_or_none() if booking.assigned_vehicle_id else None
    contact = _resolve_customer_contact(booking, profile)

    pdf_bytes = build_booking_voucher_pdf(
        booking,
        customer_name=contact["name"],
        customer_phone=contact["phone"],
        agency_name=agency.name if agency else None,
        guide_name=guide.full_name if guide else None,
        vehicle_label=f"{vehicle.make_model} ({vehicle.plate_number})" if vehicle else None,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="voucher-{booking.booking_reference}.pdf"',
            "Content-Length": str(len(pdf_bytes)),
        },
    )
