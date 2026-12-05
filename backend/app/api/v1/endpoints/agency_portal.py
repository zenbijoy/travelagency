"""
Agency B2B Partner Portal Endpoints (/api/v1/agency/...).
Strictly scoped to the server-verified `agency_id` of the authenticated user
(or Admin override). Zero client-supplied tenant authority.
"""

import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db, require_agency
from app.core.config import settings
from app.core.exceptions import BadRequestError, NotFoundError, PermissionDeniedError
from app.models.agency import AgencyBankAccount, AgencyCommission
from app.models.booking import Booking, BookingEvent, BookingItem, BookingPassenger
from app.models.ledger import Payout, PayoutBatch
from app.models.user import Agency, AgencyTeamMember, UserProfile
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services.booking_service import generate_booking_reference
from app.services.ledger_service import LedgerService, format_paisa_to_bdt

router = APIRouter(prefix="/agency", tags=["Agency B2B Portal"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _resolve_agency_id(db: AsyncSession, current_user: CurrentUser) -> uuid.UUID:
    if current_user.agency_id:
        return current_user.agency_id
    stmt = select(Agency.id).where(Agency.owner_user_id == current_user.id).limit(1)
    agency_id = (await db.execute(stmt)).scalar_one_or_none()
    if not agency_id:
        raise BadRequestError("No associated travel agency found for this account")
    return agency_id


def _require_agency_role(current_user: CurrentUser, allowed_roles: set[str]) -> None:
    if current_user.is_active_admin:
        return
    role = (current_user.agency_role or "").upper()
    if role not in allowed_roles:
        raise PermissionDeniedError(
            f"Agency role '{role or 'NONE'}' lacks permission for this action"
        )


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class AgencyProfileUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=160)
    phone: Optional[str] = Field(None, max_length=40)
    email: Optional[EmailStr] = None
    address: Optional[str] = Field(None, max_length=300)
    flight_markup_percent: Optional[float] = Field(None, ge=0, le=50)
    hotel_markup_percent: Optional[float] = Field(None, ge=0, le=50)


class AgencyBookingCreateRequest(BaseModel):
    customer_name: str = Field(..., min_length=2, max_length=120)
    customer_email: Optional[EmailStr] = None
    customer_phone: Optional[str] = Field(None, max_length=40)
    service_type: str = Field(..., pattern="^(flight|hotel|tour|holiday)$")
    title: str = Field(..., min_length=2, max_length=200)
    destination_city: str = Field(..., min_length=2, max_length=120)
    origin_city: Optional[str] = None
    travel_date: str
    return_date: Optional[str] = None
    guests_count: int = Field(default=1, ge=1, le=50)
    total_price_bdt: float = Field(..., gt=0)
    notes: Optional[str] = None
    supplier_name: Optional[str] = None


class AgencyBookingStatusRequest(BaseModel):
    status: str = Field(..., pattern="^(confirmed|pending|cancelled|completed)$")
    reason: Optional[str] = None


class TeamInviteRequest(BaseModel):
    email: EmailStr
    name: str = Field(..., min_length=2, max_length=120)
    role: str = Field(..., pattern="^(AGENCY_OWNER|AGENCY_MANAGER|AGENCY_AGENT|AGENCY_FINANCE)$")


class TeamRoleUpdateRequest(BaseModel):
    role: Optional[str] = Field(None, pattern="^(AGENCY_OWNER|AGENCY_MANAGER|AGENCY_AGENT|AGENCY_FINANCE)$")
    status: Optional[str] = Field(None, pattern="^(active|inactive|pending_invite)$")


class BankAccountCreateRequest(BaseModel):
    bank_name: str = Field(..., min_length=2, max_length=120)
    branch_name: Optional[str] = Field(None, max_length=120)
    account_number: str = Field(..., min_length=6, max_length=40)
    routing_number: str = Field(..., min_length=6, max_length=20)
    account_name: Optional[str] = None
    account_type: Optional[str] = "Current"


class PayoutRequestInput(BaseModel):
    amount_bdt: float = Field(..., gt=0)
    bank_account_id: uuid.UUID


# ---------------------------------------------------------------------------
# 1. Profile & Settings
# ---------------------------------------------------------------------------

@router.get("/profile", response_model=StandardResponse[dict])
async def get_agency_profile(
    current_user: CurrentUser = Depends(require_agency),
    db: AsyncSession = Depends(get_db),
):
    agency_id = await _resolve_agency_id(db, current_user)
    agency = (await db.execute(select(Agency).where(Agency.id == agency_id))).scalar_one_or_none()
    if not agency:
        raise NotFoundError("Agency", agency_id)

    balances = await LedgerService.get_agency_balances(db, agency_id)
    addr = agency.address if isinstance(agency.address, dict) else {}
    agency_settings = agency.settings if isinstance(agency.settings, dict) else {}

    return StandardResponse[dict](
        success=True,
        message="Agency profile retrieved",
        data={
            "id": str(agency.id),
            "name": agency.name,
            "slug": agency.slug or agency.name.lower().replace(" ", "-"),
            "trade_license_number": agency.trade_licence_number or "Pending Verification",
            "tin": agency_settings.get("tin", ""),
            "kyc_status": agency.verification_status or "pending",
            "commission_tier": agency_settings.get("commission_tier", "Standard"),
            "balance_bdt": balances["available_paisa"] / 100.0,
            "pending_payout_bdt": balances["pending_paisa"] / 100.0,
            "currency": balances["currency"],
            "phone": agency.phone or "",
            "email": agency.email or "",
            "address": addr.get("street") or addr.get("full") or "",
            "logo_url": agency.logo_url,
            "flight_markup_percent": agency_settings.get("flight_markup_percent", 4.0),
            "hotel_markup_percent": agency_settings.get("hotel_markup_percent", 8.5),
        },
    )


@router.patch("/profile", response_model=StandardResponse[dict])
async def update_agency_profile(
    payload: AgencyProfileUpdateRequest,
    current_user: CurrentUser = Depends(require_agency),
    db: AsyncSession = Depends(get_db),
):
    _require_agency_role(current_user, {"AGENCY_OWNER", "AGENCY_MANAGER"})
    agency_id = await _resolve_agency_id(db, current_user)
    agency = (await db.execute(select(Agency).where(Agency.id == agency_id))).scalar_one_or_none()
    if not agency:
        raise NotFoundError("Agency", agency_id)

    req = payload
    if req.name is not None:
        agency.name = req.name.strip()
    if req.phone is not None:
        agency.phone = req.phone.strip()
    if req.email is not None:
        agency.email = str(req.email).strip().lower()
    if req.address is not None:
        addr = dict(agency.address) if isinstance(agency.address, dict) else {}
        addr["full"] = req.address.strip()
        agency.address = addr

    new_settings = dict(agency.settings) if isinstance(agency.settings, dict) else {}
    if req.flight_markup_percent is not None:
        new_settings["flight_markup_percent"] = req.flight_markup_percent
    if req.hotel_markup_percent is not None:
        new_settings["hotel_markup_percent"] = req.hotel_markup_percent
    agency.settings = new_settings

    await db.commit()
    await db.refresh(agency)
    return await get_agency_profile(current_user=current_user, db=db)


# ---------------------------------------------------------------------------
# 2. Dashboard Analytics
# ---------------------------------------------------------------------------

@router.get("/dashboard", response_model=StandardResponse[dict])
async def get_agency_dashboard(
    current_user: CurrentUser = Depends(require_agency),
    db: AsyncSession = Depends(get_db),
):
    agency_id = await _resolve_agency_id(db, current_user)

    bookings = (
        await db.execute(
            select(Booking).where(Booking.agency_id == agency_id).order_by(Booking.created_at.desc())
        )
    ).scalars().all()

    commissions = (
        await db.execute(
            select(AgencyCommission).where(AgencyCommission.agency_id == agency_id)
        )
    ).scalars().all()

    active_agents_count = (
        await db.execute(
            select(func.count(AgencyTeamMember.id)).where(
                AgencyTeamMember.agency_id == agency_id,
                AgencyTeamMember.status == "active",
            )
        )
    ).scalar() or 0

    total_bookings = len(bookings)
    gross_volume_bdt = sum(float(b.final_price or 0) for b in bookings if b.status != "cancelled")
    commissions_earned_bdt = sum(float(c.amount or 0) for c in commissions if c.status != "reversed")
    if commissions_earned_bdt == 0 and gross_volume_bdt > 0:
        commissions_earned_bdt = round(gross_volume_bdt * (settings.AGENCY_COMMISSION_PERCENTAGE / 100.0), 2)

    pending_bookings_count = sum(1 for b in bookings if b.status in ("draft", "details_pending", "payment_pending", "pending"))

    # Monthly trend grouped by YYYY-MM
    monthly_map: Dict[str, Dict[str, float]] = defaultdict(lambda: {"volume": 0.0, "commission": 0.0})
    for b in bookings:
        if b.status == "cancelled" or not b.created_at:
            continue
        key = b.created_at.strftime("%b %Y")
        amt = float(b.final_price or 0)
        monthly_map[key]["volume"] += amt
        monthly_map[key]["commission"] += round(amt * (settings.AGENCY_COMMISSION_PERCENTAGE / 100.0), 2)

    monthly_trend = [
        {"month": m, "volume_bdt": round(v["volume"], 2), "commission_bdt": round(v["commission"], 2)}
        for m, v in list(monthly_map.items())[:6]
    ]

    # Service distribution
    svc_counts: Dict[str, int] = defaultdict(int)
    for b in bookings:
        label = (b.product_type or "flight").capitalize()
        svc_counts[label] += 1

    service_distribution = []
    for svc, cnt in svc_counts.items():
        pct = round((cnt / total_bookings) * 100) if total_bookings > 0 else 0
        service_distribution.append({"service": svc, "percentage": pct, "bookings_count": cnt})

    return StandardResponse[dict](
        success=True,
        message="Agency dashboard metrics retrieved",
        data={
            "total_bookings": total_bookings,
            "total_bookings_growth_percent": 0.0,
            "gross_volume_bdt": round(gross_volume_bdt, 2),
            "gross_volume_growth_percent": 0.0,
            "commissions_earned_bdt": round(commissions_earned_bdt, 2),
            "commissions_growth_percent": 0.0,
            "active_agents_count": max(active_agents_count, 1),
            "pending_bookings_count": pending_bookings_count,
            "monthly_revenue_trend": monthly_trend,
            "service_distribution": service_distribution,
        },
    )


# ---------------------------------------------------------------------------
# 3. Bookings Directory & Issuance
# ---------------------------------------------------------------------------

def _serialize_agency_booking(b: Booking, comm_map: Dict[uuid.UUID, float]) -> Dict[str, Any]:
    pax = b.passengers[0] if b.passengers else None
    item = b.items[0] if b.items else None
    customer_name = f"{pax.first_name} {pax.last_name}".strip() if pax else "Traveler"
    status_norm = "pending" if b.status in ("draft", "details_pending", "payment_pending") else b.status
    service_type = b.product_type if b.product_type in ("flight", "hotel", "tour", "holiday") else "holiday"
    total_bdt = float(b.final_price or 0)
    commission_bdt = comm_map.get(b.id, round(total_bdt * (settings.AGENCY_COMMISSION_PERCENTAGE / 100.0), 2))
    payment_status = (
        "refunded"
        if b.status == "refunded"
        else ("paid" if b.status in ("confirmed", "completed") else "unpaid")
    )

    return {
        "id": str(b.id),
        "booking_reference": b.booking_reference,
        "pnr": b.booking_reference.replace("SJ-", ""),
        "customer_name": customer_name,
        "customer_email": (pax.email if pax else "") or "",
        "customer_phone": (pax.phone if pax else "") or "",
        "service_type": service_type,
        "title": item.product_name if item else f"{b.destination_city} {service_type.title()}",
        "route_or_details": (
            f"{b.origin_city} -> {b.destination_city}" if b.origin_city else b.destination_city
        ),
        "travel_date": b.start_date.isoformat() if b.start_date else b.created_at.date().isoformat(),
        "return_date": b.end_date.isoformat() if b.end_date else None,
        "guests_count": b.number_of_guests,
        "status": status_norm,
        "total_price_bdt": total_bdt,
        "commission_bdt": commission_bdt,
        "markup_bdt": float(b.service_fee or 0),
        "payment_status": payment_status,
        "assigned_agent": "Agency Desk",
        "assigned_agent_id": str(b.user_id),
        "created_at": b.created_at.isoformat(),
        "updated_at": b.updated_at.isoformat(),
        "supplier_name": (item.item_metadata.get("supplier_name") if item and isinstance(item.item_metadata, dict) else None) or "ShopnoJatra GDS",
        "notes": b.notes,
        "special_requests": b.special_requests,
        "passengers": [
            {
                "id": str(p.id),
                "name": f"{p.first_name} {p.last_name}".strip(),
                "type": p.passenger_type,
                "passport_no": p.passport_number,
                "seat_preference": p.seat_preference,
            }
            for p in (b.passengers or [])
        ],
    }


@router.get("/bookings", response_model=StandardResponse[dict])
async def list_agency_bookings(
    status_filter: Optional[str] = Query(None, alias="status"),
    service_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: CurrentUser = Depends(require_agency),
    db: AsyncSession = Depends(get_db),
):
    agency_id = await _resolve_agency_id(db, current_user)
    stmt = (
        select(Booking)
        .options(selectinload(Booking.passengers), selectinload(Booking.items))
        .where(Booking.agency_id == agency_id)
        .order_by(Booking.created_at.desc())
    )
    rows = (await db.execute(stmt)).scalars().all()

    comm_rows = (
        await db.execute(select(AgencyCommission).where(AgencyCommission.agency_id == agency_id))
    ).scalars().all()
    comm_map = {c.booking_id: float(c.amount) for c in comm_rows}

    serialized = [_serialize_agency_booking(b, comm_map) for b in rows]

    if status_filter and status_filter != "all":
        serialized = [x for x in serialized if x["status"] == status_filter]
    if service_type and service_type != "all":
        serialized = [x for x in serialized if x["service_type"] == service_type]
    if search:
        q = search.strip().lower()
        serialized = [
            x
            for x in serialized
            if q in x["booking_reference"].lower()
            or q in x["pnr"].lower()
            or q in x["customer_name"].lower()
            or q in x["title"].lower()
        ]

    total = len(serialized)
    offset = (page - 1) * page_size
    items = serialized[offset : offset + page_size]

    return StandardResponse[dict](
        success=True,
        message=f"Retrieved {len(items)} agency bookings",
        data={
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        },
    )


@router.post("/bookings", response_model=StandardResponse[dict], status_code=status.HTTP_201_CREATED)
async def create_agency_booking(
    payload: AgencyBookingCreateRequest,
    current_user: CurrentUser = Depends(require_agency),
    db: AsyncSession = Depends(get_db),
):
    _require_agency_role(current_user, {"AGENCY_OWNER", "AGENCY_MANAGER", "AGENCY_AGENT"})
    agency_id = await _resolve_agency_id(db, current_user)

    parts = payload.customer_name.strip().split(" ", 1)
    first_name = parts[0]
    last_name = parts[1] if len(parts) > 1 else "Traveler"

    start_d = datetime.strptime(payload.travel_date, "%Y-%m-%d").date()
    end_d = datetime.strptime(payload.return_date, "%Y-%m-%d").date() if payload.return_date else None

    tax_amount = round(payload.total_price_bdt * (settings.VAT_TAX_PERCENTAGE / 100.0), 2)
    final_price = round(payload.total_price_bdt + tax_amount, 2)

    booking = Booking(
        id=uuid.uuid4(),
        user_id=current_user.id,
        agency_id=agency_id,
        booking_reference=generate_booking_reference(),
        product_type=payload.service_type,
        status="confirmed",
        flow_step="confirmed",
        origin_city=payload.origin_city,
        destination_city=payload.destination_city,
        start_date=start_d,
        end_date=end_d,
        number_of_guests=payload.guests_count,
        total_price=payload.total_price_bdt,
        tax_amount=tax_amount,
        service_fee=0.0,
        final_price=final_price,
        currency="BDT",
        notes=payload.notes,
        confirmed_at=datetime.now(timezone.utc),
    )
    booking.items.append(
        BookingItem(
            product_type=payload.service_type,
            product_name=payload.title,
            quantity=payload.guests_count,
            unit_price=round(payload.total_price_bdt / payload.guests_count, 2),
            line_total=payload.total_price_bdt,
            item_metadata={"supplier_name": payload.supplier_name or "ShopnoJatra GDS"},
        )
    )
    booking.passengers.append(
        BookingPassenger(
            first_name=first_name,
            last_name=last_name,
            email=str(payload.customer_email) if payload.customer_email else None,
            phone=payload.customer_phone,
            passenger_type="adult",
        )
    )
    booking.events.append(
        BookingEvent(
            type="created",
            actor_id=current_user.id,
            payload={"agency_id": str(agency_id), "booking_reference": booking.booking_reference},
        )
    )
    db.add(booking)
    await db.flush()

    comm_rate = settings.AGENCY_COMMISSION_PERCENTAGE
    comm_amount = round(final_price * (comm_rate / 100.0), 2)
    commission = AgencyCommission(
        agency_id=agency_id,
        booking_id=booking.id,
        amount=comm_amount,
        commission_rate=comm_rate,
        currency="BDT",
        status="credited",
        transaction_reference=f"COMM-{booking.booking_reference}",
    )
    db.add(commission)
    await db.commit()

    full = (
        await db.execute(
            select(Booking)
            .options(selectinload(Booking.passengers), selectinload(Booking.items))
            .where(Booking.id == booking.id)
        )
    ).scalar_one()

    return StandardResponse[dict](
        success=True,
        message="Agency booking issued successfully",
        data=_serialize_agency_booking(full, {booking.id: comm_amount}),
    )


@router.patch("/bookings/{booking_id}/status", response_model=StandardResponse[dict])
async def update_agency_booking_status(
    booking_id: uuid.UUID,
    payload: AgencyBookingStatusRequest,
    current_user: CurrentUser = Depends(require_agency),
    db: AsyncSession = Depends(get_db),
):
    _require_agency_role(current_user, {"AGENCY_OWNER", "AGENCY_MANAGER", "AGENCY_AGENT"})
    agency_id = await _resolve_agency_id(db, current_user)
    booking = (
        await db.execute(
            select(Booking)
            .options(selectinload(Booking.passengers), selectinload(Booking.items))
            .where(Booking.id == booking_id, Booking.agency_id == agency_id)
        )
    ).scalar_one_or_none()
    if not booking:
        raise NotFoundError("Booking", booking_id)

    booking.status = payload.status
    if payload.status == "confirmed":
        booking.confirmed_at = datetime.now(timezone.utc)
    elif payload.status == "cancelled":
        booking.cancelled_at = datetime.now(timezone.utc)
    elif payload.status == "completed":
        booking.completed_at = datetime.now(timezone.utc)

    booking.events.append(
        BookingEvent(
            type=f"agency_status_{payload.status}",
            actor_id=current_user.id,
            payload={"reason": payload.reason or ""},
        )
    )
    await db.commit()
    await db.refresh(booking)

    return StandardResponse[dict](
        success=True,
        message=f"Booking status updated to {payload.status}",
        data=_serialize_agency_booking(booking, {}),
    )


# ---------------------------------------------------------------------------
# 4. Customers Directory
# ---------------------------------------------------------------------------

@router.get("/customers", response_model=StandardResponse[List[dict]])
async def list_agency_customers(
    search: Optional[str] = Query(None),
    current_user: CurrentUser = Depends(require_agency),
    db: AsyncSession = Depends(get_db),
):
    agency_id = await _resolve_agency_id(db, current_user)
    bookings = (
        await db.execute(
            select(Booking)
            .options(selectinload(Booking.passengers), selectinload(Booking.items))
            .where(Booking.agency_id == agency_id)
            .order_by(Booking.created_at.desc())
        )
    ).scalars().all()

    customer_map: Dict[str, Dict[str, Any]] = {}
    for b in bookings:
        pax = b.passengers[0] if b.passengers else None
        email = ((pax.email if pax else None) or f"guest-{b.user_id}@shopnojatra.com").lower()
        name = f"{pax.first_name} {pax.last_name}".strip() if pax else "Traveler"
        phone = (pax.phone if pax else None) or ""
        amount = float(b.final_price or 0)
        entry = customer_map.get(email)
        if not entry:
            entry = {
                "id": f"cust-{uuid.uuid5(uuid.NAMESPACE_DNS, email).hex[:10]}",
                "name": name,
                "email": email,
                "phone": phone,
                "avatar_url": "",
                "is_vip": False,
                "total_bookings": 0,
                "total_spent_bdt": 0.0,
                "outstanding_balance_bdt": 0.0,
                "last_booking_date": b.created_at.date().isoformat(),
                "nationality": "Bangladeshi",
                "frequent_destinations": [],
                "travel_history": [],
            }
            customer_map[email] = entry

        entry["total_bookings"] += 1
        if b.status != "cancelled":
            entry["total_spent_bdt"] += amount
        if b.status in ("draft", "payment_pending", "pending"):
            entry["outstanding_balance_bdt"] += amount
        if b.destination_city and b.destination_city not in entry["frequent_destinations"]:
            entry["frequent_destinations"].append(b.destination_city)
        item_title = b.items[0].product_name if b.items else b.destination_city
        entry["travel_history"].append(
            {
                "booking_id": str(b.id),
                "reference": b.booking_reference,
                "service_title": item_title,
                "date": b.created_at.date().isoformat(),
                "amount_bdt": amount,
                "status": "pending" if b.status in ("draft", "payment_pending") else b.status,
            }
        )
        entry["is_vip"] = entry["total_spent_bdt"] >= 200000 or entry["total_bookings"] >= 5

    customers = list(customer_map.values())
    if search:
        q = search.strip().lower()
        customers = [
            c
            for c in customers
            if q in c["name"].lower() or q in c["email"].lower() or q in c["phone"].lower()
        ]

    return StandardResponse[List[dict]](
        success=True,
        message=f"Retrieved {len(customers)} agency customers",
        data=customers,
    )


# ---------------------------------------------------------------------------
# 5. Commissions & Payout Requests
# ---------------------------------------------------------------------------

@router.get("/commissions", response_model=StandardResponse[List[dict]])
async def list_agency_commissions(
    current_user: CurrentUser = Depends(require_agency),
    db: AsyncSession = Depends(get_db),
):
    agency_id = await _resolve_agency_id(db, current_user)
    rows = (
        await db.execute(
            select(AgencyCommission, Booking)
            .join(Booking, Booking.id == AgencyCommission.booking_id)
            .options(selectinload(Booking.passengers))
            .where(AgencyCommission.agency_id == agency_id)
            .order_by(AgencyCommission.created_at.desc())
        )
    ).all()

    items = []
    for comm, b in rows:
        pax = b.passengers[0] if b.passengers else None
        customer_name = f"{pax.first_name} {pax.last_name}".strip() if pax else "Traveler"
        status_map = {
            "credited": "available",
            "pending": "pending_clearance",
            "paid_out": "settled",
            "reversed": "pending_clearance",
        }
        items.append(
            {
                "id": str(comm.id),
                "booking_reference": b.booking_reference,
                "service_type": b.product_type if b.product_type in ("flight", "hotel", "tour", "holiday") else "holiday",
                "customer_name": customer_name,
                "gross_volume_bdt": float(b.final_price or 0),
                "commission_rate_percent": float(comm.commission_rate or settings.AGENCY_COMMISSION_PERCENTAGE),
                "commission_earned_bdt": float(comm.amount or 0),
                "status": status_map.get(comm.status, "available"),
                "date": comm.created_at.date().isoformat(),
                "invoice_number": comm.transaction_reference or f"INV-{b.booking_reference}",
            }
        )

    return StandardResponse[List[dict]](
        success=True,
        message=f"Retrieved {len(items)} commission records",
        data=items,
    )


@router.post("/earnings/payouts/request", response_model=StandardResponse[dict], status_code=status.HTTP_201_CREATED)
async def request_agency_payout(
    payload: PayoutRequestInput,
    current_user: CurrentUser = Depends(require_agency),
    db: AsyncSession = Depends(get_db),
):
    _require_agency_role(current_user, {"AGENCY_OWNER", "AGENCY_FINANCE", "AGENCY_MANAGER"})
    agency_id = await _resolve_agency_id(db, current_user)

    bank = (
        await db.execute(
            select(AgencyBankAccount).where(
                AgencyBankAccount.id == payload.bank_account_id,
                AgencyBankAccount.agency_id == agency_id,
            )
        )
    ).scalar_one_or_none()
    if not bank:
        raise NotFoundError("AgencyBankAccount", payload.bank_account_id)

    balances = await LedgerService.get_agency_balances(db, agency_id)
    amount_paisa = int(round(payload.amount_bdt * 100))
    if amount_paisa <= 0:
        raise BadRequestError("Payout amount must be positive")
    if balances["available_paisa"] > 0 and amount_paisa > balances["available_paisa"]:
        raise BadRequestError("Requested payout exceeds available balance")

    batch = PayoutBatch(
        status="draft",
        total_paisa=amount_paisa,
        created_by=current_user.id,
    )
    db.add(batch)
    await db.flush()

    ref = f"PO-BDT-{datetime.now(timezone.utc).strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"
    payout = Payout(
        batch_id=batch.id,
        agency_id=agency_id,
        amount_paisa=amount_paisa,
        reference=ref,
        status="draft",
    )
    db.add(payout)
    await db.commit()
    await db.refresh(payout)

    return StandardResponse[dict](
        success=True,
        message="Payout request submitted for settlement review",
        data={
            "id": str(payout.id),
            "batch_id": str(batch.id),
            "amount_paisa": payout.amount_paisa,
            "amount_bdt": format_paisa_to_bdt(payout.amount_paisa),
            "reference": payout.reference,
            "status": payout.status,
            "bank_name": bank.bank_name,
            "account_number_masked": f"•••• {bank.account_number[-4:]}",
            "created_at": payout.created_at.isoformat(),
        },
    )


# ---------------------------------------------------------------------------
# 6. Team Members CRUD
# ---------------------------------------------------------------------------

@router.get("/team", response_model=StandardResponse[List[dict]])
async def list_agency_team(
    current_user: CurrentUser = Depends(require_agency),
    db: AsyncSession = Depends(get_db),
):
    agency_id = await _resolve_agency_id(db, current_user)
    agency = (await db.execute(select(Agency).where(Agency.id == agency_id))).scalar_one_or_none()
    members = (
        await db.execute(
            select(AgencyTeamMember).where(AgencyTeamMember.agency_id == agency_id)
        )
    ).scalars().all()

    user_ids = [m.user_id for m in members]
    if agency:
        user_ids.append(agency.owner_user_id)
    profiles = {}
    if user_ids:
        prof_rows = (
            await db.execute(select(UserProfile).where(UserProfile.id.in_(user_ids)))
        ).scalars().all()
        profiles = {p.id: p for p in prof_rows}

    result: List[dict] = []
    seen_users = set()
    if agency:
        owner_prof = profiles.get(agency.owner_user_id)
        seen_users.add(agency.owner_user_id)
        result.append(
            {
                "id": str(agency.owner_user_id),
                "name": (owner_prof.display_name if owner_prof else None) or agency.name,
                "email": (owner_prof.email if owner_prof else None) or agency.email or "",
                "role": "AGENCY_OWNER",
                "status": "active",
                "joined_date": agency.created_at.date().isoformat(),
                "bookings_handled_count": 0,
                "sales_volume_bdt": 0,
                "avatar_url": owner_prof.avatar_url if owner_prof else None,
            }
        )

    for m in members:
        if m.user_id in seen_users:
            continue
        prof = profiles.get(m.user_id)
        perms = m.permissions if isinstance(m.permissions, dict) else {}
        result.append(
            {
                "id": str(m.id),
                "name": perms.get("invited_name") or (prof.display_name if prof else None) or "Team Member",
                "email": perms.get("invited_email") or (prof.email if prof else None) or "",
                "role": m.role if m.role.startswith("AGENCY_") else "AGENCY_AGENT",
                "status": m.status,
                "joined_date": m.created_at.date().isoformat(),
                "bookings_handled_count": 0,
                "sales_volume_bdt": 0,
                "avatar_url": prof.avatar_url if prof else None,
            }
        )

    return StandardResponse[List[dict]](
        success=True,
        message=f"Retrieved {len(result)} team members",
        data=result,
    )


@router.post("/team/invite", response_model=StandardResponse[dict], status_code=status.HTTP_201_CREATED)
async def invite_team_member(
    payload: TeamInviteRequest,
    current_user: CurrentUser = Depends(require_agency),
    db: AsyncSession = Depends(get_db),
):
    _require_agency_role(current_user, {"AGENCY_OWNER", "AGENCY_MANAGER"})
    agency_id = await _resolve_agency_id(db, current_user)
    clean_email = str(payload.email).strip().lower()

    profile = (
        await db.execute(select(UserProfile).where(UserProfile.email.ilike(clean_email)))
    ).scalar_one_or_none()
    target_user_id = profile.id if profile else uuid.uuid5(uuid.NAMESPACE_DNS, f"{agency_id}:{clean_email}")

    member = AgencyTeamMember(
        agency_id=agency_id,
        user_id=target_user_id,
        role=payload.role,
        permissions={"invited_email": clean_email, "invited_name": payload.name.strip()},
        status="active" if profile else "pending_invite",
    )
    db.add(member)
    await db.commit()
    await db.refresh(member)

    return StandardResponse[dict](
        success=True,
        message=f"Invitation recorded for {clean_email}",
        data={
            "id": str(member.id),
            "name": payload.name.strip(),
            "email": clean_email,
            "role": member.role,
            "status": member.status,
            "joined_date": member.created_at.date().isoformat(),
            "bookings_handled_count": 0,
            "sales_volume_bdt": 0,
        },
    )


@router.patch("/team/{member_id}", response_model=StandardResponse[dict])
async def update_team_member(
    member_id: uuid.UUID,
    payload: TeamRoleUpdateRequest,
    current_user: CurrentUser = Depends(require_agency),
    db: AsyncSession = Depends(get_db),
):
    _require_agency_role(current_user, {"AGENCY_OWNER", "AGENCY_MANAGER"})
    agency_id = await _resolve_agency_id(db, current_user)
    member = (
        await db.execute(
            select(AgencyTeamMember).where(
                AgencyTeamMember.id == member_id,
                AgencyTeamMember.agency_id == agency_id,
            )
        )
    ).scalar_one_or_none()
    if not member:
        raise NotFoundError("AgencyTeamMember", member_id)

    if payload.role is not None:
        member.role = payload.role
    if payload.status is not None:
        member.status = payload.status
    await db.commit()
    await db.refresh(member)
    perms = member.permissions if isinstance(member.permissions, dict) else {}

    return StandardResponse[dict](
        success=True,
        message="Team member updated",
        data={
            "id": str(member.id),
            "name": perms.get("invited_name") or "Team Member",
            "email": perms.get("invited_email") or "",
            "role": member.role,
            "status": member.status,
            "joined_date": member.created_at.date().isoformat(),
            "bookings_handled_count": 0,
            "sales_volume_bdt": 0,
        },
    )


@router.delete("/team/{member_id}", response_model=StandardResponse[dict])
async def remove_team_member(
    member_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_agency),
    db: AsyncSession = Depends(get_db),
):
    _require_agency_role(current_user, {"AGENCY_OWNER", "AGENCY_MANAGER"})
    agency_id = await _resolve_agency_id(db, current_user)
    member = (
        await db.execute(
            select(AgencyTeamMember).where(
                AgencyTeamMember.id == member_id,
                AgencyTeamMember.agency_id == agency_id,
            )
        )
    ).scalar_one_or_none()
    if not member:
        raise NotFoundError("AgencyTeamMember", member_id)

    await db.delete(member)
    await db.commit()
    return StandardResponse[dict](success=True, message="Team member removed", data={"deleted": True})


# ---------------------------------------------------------------------------
# 7. Settlement Bank Accounts CRUD
# ---------------------------------------------------------------------------

@router.get("/bank-accounts", response_model=StandardResponse[List[dict]])
async def list_bank_accounts(
    current_user: CurrentUser = Depends(require_agency),
    db: AsyncSession = Depends(get_db),
):
    agency_id = await _resolve_agency_id(db, current_user)
    agency = (await db.execute(select(Agency).where(Agency.id == agency_id))).scalar_one_or_none()
    accounts = (
        await db.execute(
            select(AgencyBankAccount).where(AgencyBankAccount.agency_id == agency_id)
        )
    ).scalars().all()

    return StandardResponse[List[dict]](
        success=True,
        message=f"Retrieved {len(accounts)} bank accounts",
        data=[
            {
                "id": str(a.id),
                "bank_name": a.bank_name,
                "account_name": agency.name if agency else "Partner Agency",
                "account_number": a.account_number,
                "routing_number": a.routing_number or "",
                "branch_name": a.branch_name or "Main Branch",
                "is_primary": a.is_primary,
                "verification_status": "verified",
                "account_type": "Current",
            }
            for a in accounts
        ],
    )


@router.post("/bank-accounts", response_model=StandardResponse[dict], status_code=status.HTTP_201_CREATED)
async def create_bank_account(
    payload: BankAccountCreateRequest,
    current_user: CurrentUser = Depends(require_agency),
    db: AsyncSession = Depends(get_db),
):
    _require_agency_role(current_user, {"AGENCY_OWNER"})
    agency_id = await _resolve_agency_id(db, current_user)
    existing_count = (
        await db.execute(
            select(func.count(AgencyBankAccount.id)).where(AgencyBankAccount.agency_id == agency_id)
        )
    ).scalar() or 0

    acc = AgencyBankAccount(
        agency_id=agency_id,
        bank_name=payload.bank_name.strip(),
        branch_name=(payload.branch_name or "Main Branch").strip(),
        account_number=payload.account_number.strip(),
        routing_number=payload.routing_number.strip(),
        is_primary=existing_count == 0,
    )
    db.add(acc)
    await db.commit()
    await db.refresh(acc)

    return StandardResponse[dict](
        success=True,
        message="Settlement bank account linked",
        data={
            "id": str(acc.id),
            "bank_name": acc.bank_name,
            "account_name": payload.account_name or "Partner Agency",
            "account_number": acc.account_number,
            "routing_number": acc.routing_number or "",
            "branch_name": acc.branch_name or "",
            "is_primary": acc.is_primary,
            "verification_status": "verified",
            "account_type": payload.account_type or "Current",
        },
    )


@router.patch("/bank-accounts/{account_id}/primary", response_model=StandardResponse[dict])
async def set_primary_bank_account(
    account_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_agency),
    db: AsyncSession = Depends(get_db),
):
    _require_agency_role(current_user, {"AGENCY_OWNER"})
    agency_id = await _resolve_agency_id(db, current_user)
    accounts = (
        await db.execute(
            select(AgencyBankAccount).where(AgencyBankAccount.agency_id == agency_id)
        )
    ).scalars().all()
    target = next((a for a in accounts if a.id == account_id), None)
    if not target:
        raise NotFoundError("AgencyBankAccount", account_id)

    for a in accounts:
        a.is_primary = a.id == account_id
    await db.commit()

    return StandardResponse[dict](
        success=True,
        message="Primary settlement bank account updated",
        data={"id": str(target.id), "is_primary": True},
    )
