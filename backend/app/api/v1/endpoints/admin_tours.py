"""
Platform Admin Tour Package Operations Endpoints (/api/v1/admin/tours/...).
Supports:
- Full CRUD, Duplicate, Publish/Unpublish
- Day-by-Day Itinerary Builder (activities, meals, coordinates, map & gallery)
- Departures (seat capacity, booked seats, waitlist) & Pricing Tiers
- Participant Roster & Guide/Vehicle Assignment
- ReportLab Itinerary & Package PDF Generation
- Tour Analytics Summary
"""

from datetime import date, datetime, timezone
from decimal import Decimal
import io
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import BaseModel, Field
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db, require_admin_permission
from app.api.v1.endpoints.admin_portal import write_admin_audit_log
from app.core.exceptions import BadRequestError, NotFoundError
from app.models.booking import Booking, BookingEvent, BookingItem, BookingPassenger
from app.models.tour import (
    Tour,
    TourDeparture,
    TourInclusionExclusion,
    TourItineraryDay,
    TourPricingTier,
)
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser

router = APIRouter(prefix="/admin/tours", tags=["Admin Tour Management"])

PRICING_TIER_TYPES = (
    "adult",
    "child",
    "infant",
    "group",
    "private",
    "single_supplement",
    "seasonal",
)


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------

class ItineraryDayInput(BaseModel):
    day_number: int = Field(..., ge=1, le=90)
    title: str = Field(..., min_length=2, max_length=200)
    description: Optional[str] = None
    activities: List[str] = Field(default_factory=list)
    meals: List[str] = Field(default_factory=list)
    accommodation: Optional[str] = None
    transport_mode: Optional[str] = None
    location_name: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    gallery_urls: List[str] = Field(default_factory=list)


class PricingTierInput(BaseModel):
    tier_type: str = Field("adult", pattern="^(adult|child|infant|group|private|single_supplement|seasonal)$")
    label: str = Field(..., min_length=2, max_length=120)
    price_bdt: float = Field(..., ge=0)
    min_pax: int = Field(1, ge=1)
    max_pax: Optional[int] = Field(None, ge=1)
    season_name: Optional[str] = None
    valid_from: Optional[date] = None
    valid_until: Optional[date] = None
    is_active: bool = True


class InclusionExclusionInput(BaseModel):
    item_type: str = Field(..., pattern="^(inclusion|exclusion)$")
    category: str = "general"
    title: str = Field(..., min_length=2, max_length=200)
    description: Optional[str] = None
    sort_order: int = 0


class DepartureInput(BaseModel):
    id: Optional[uuid.UUID] = None
    departure_date: date
    return_date: Optional[date] = None
    seat_capacity: int = Field(20, ge=1, le=500)
    booked_seats: int = Field(0, ge=0)
    waitlist_count: int = Field(0, ge=0)
    price_override_bdt: Optional[float] = Field(None, ge=0)
    status: str = Field("scheduled", pattern="^(scheduled|open|full|departed|completed|cancelled)$")
    guide_id: Optional[uuid.UUID] = None
    vehicle_id: Optional[uuid.UUID] = None
    notes: Optional[str] = None


class AdminTourCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    slug: Optional[str] = None
    category: str = "adventure"
    destination: str = Field(..., min_length=2, max_length=120)
    country: str = "Bangladesh"
    duration_days: int = Field(1, ge=1, le=90)
    duration_nights: int = Field(0, ge=0, le=90)
    base_price_bdt: float = Field(0.0, ge=0)
    difficulty: str = "moderate"
    min_group_size: int = Field(1, ge=1)
    max_group_size: int = Field(20, ge=1)
    status: str = Field("draft", pattern="^(draft|published|archived)$")
    is_published: bool = False
    featured_image_url: Optional[str] = None
    gallery_urls: List[str] = Field(default_factory=list)
    map_waypoints: List[Dict[str, Any]] = Field(default_factory=list)
    meeting_point: Optional[str] = None
    cancellation_policy: Optional[str] = None
    highlights: List[str] = Field(default_factory=list)
    description: Optional[str] = None
    itinerary_days: List[ItineraryDayInput] = Field(default_factory=list)
    pricing_tiers: List[PricingTierInput] = Field(default_factory=list)
    inclusions_exclusions: List[InclusionExclusionInput] = Field(default_factory=list)
    departures: List[DepartureInput] = Field(default_factory=list)


class AdminTourUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=200)
    category: Optional[str] = None
    destination: Optional[str] = None
    country: Optional[str] = None
    duration_days: Optional[int] = Field(None, ge=1, le=90)
    duration_nights: Optional[int] = Field(None, ge=0, le=90)
    base_price_bdt: Optional[float] = Field(None, ge=0)
    difficulty: Optional[str] = None
    min_group_size: Optional[int] = Field(None, ge=1)
    max_group_size: Optional[int] = Field(None, ge=1)
    status: Optional[str] = Field(None, pattern="^(draft|published|archived)$")
    is_published: Optional[bool] = None
    featured_image_url: Optional[str] = None
    gallery_urls: Optional[List[str]] = None
    map_waypoints: Optional[List[Dict[str, Any]]] = None
    meeting_point: Optional[str] = None
    cancellation_policy: Optional[str] = None
    highlights: Optional[List[str]] = None
    description: Optional[str] = None
    pricing_tiers: Optional[List[PricingTierInput]] = None
    inclusions_exclusions: Optional[List[InclusionExclusionInput]] = None


class TourPublishRequest(BaseModel):
    is_published: bool


class TourItineraryUpsertRequest(BaseModel):
    days: List[ItineraryDayInput] = Field(default_factory=list)
    replace_existing: bool = True


class TourBookingAssignRequest(BaseModel):
    guide_id: Optional[uuid.UUID] = None
    vehicle_id: Optional[uuid.UUID] = None
    departure_id: Optional[uuid.UUID] = None
    note: Optional[str] = None


# ---------------------------------------------------------------------------
# Helpers & Serializers
# ---------------------------------------------------------------------------

def _slugify(title: str) -> str:
    clean = "".join(ch.lower() if ch.isalnum() else "-" for ch in title)
    parts = [p for p in clean.split("-") if p]
    base = "-".join(parts)[:60] or "tour"
    return f"{base}-{uuid.uuid4().hex[:6]}"


def _serialize_day(d: TourItineraryDay) -> Dict[str, Any]:
    return {
        "id": str(d.id),
        "tour_id": str(d.tour_id),
        "day_number": d.day_number,
        "title": d.title,
        "description": d.description,
        "activities": d.activities or [],
        "meals": d.meals or [],
        "accommodation": d.accommodation,
        "transport_mode": d.transport_mode,
        "location_name": d.location_name,
        "latitude": d.latitude,
        "longitude": d.longitude,
        "gallery_urls": d.gallery_urls or [],
    }


def _serialize_departure(dep: TourDeparture) -> Dict[str, Any]:
    available = max(0, (dep.seat_capacity or 0) - (dep.booked_seats or 0))
    return {
        "id": str(dep.id),
        "tour_id": str(dep.tour_id),
        "departure_date": dep.departure_date.isoformat(),
        "return_date": dep.return_date.isoformat() if dep.return_date else None,
        "seat_capacity": dep.seat_capacity,
        "booked_seats": dep.booked_seats,
        "available_seats": available,
        "waitlist_count": dep.waitlist_count,
        "price_override_bdt": float(dep.price_override_bdt) if dep.price_override_bdt is not None else None,
        "status": dep.status,
        "guide_id": str(dep.guide_id) if dep.guide_id else None,
        "vehicle_id": str(dep.vehicle_id) if dep.vehicle_id else None,
        "notes": dep.notes,
    }


def _serialize_tier(t: TourPricingTier) -> Dict[str, Any]:
    return {
        "id": str(t.id),
        "tour_id": str(t.tour_id),
        "tier_type": t.tier_type,
        "label": t.label,
        "price_bdt": float(t.price_bdt),
        "min_pax": t.min_pax,
        "max_pax": t.max_pax,
        "season_name": t.season_name,
        "valid_from": t.valid_from.isoformat() if t.valid_from else None,
        "valid_until": t.valid_until.isoformat() if t.valid_until else None,
        "is_active": t.is_active,
    }


def _serialize_inc_exc(ie: TourInclusionExclusion) -> Dict[str, Any]:
    return {
        "id": str(ie.id),
        "tour_id": str(ie.tour_id),
        "item_type": ie.item_type,
        "category": ie.category,
        "title": ie.title,
        "description": ie.description,
        "sort_order": ie.sort_order,
    }


def _serialize_tour(t: Tour, include_nested: bool = True) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "id": str(t.id),
        "title": t.title,
        "slug": t.slug,
        "category": t.category,
        "destination": t.destination,
        "country": t.country,
        "duration_days": t.duration_days,
        "duration_nights": t.duration_nights,
        "base_price_bdt": float(t.base_price_bdt or 0),
        "currency": t.currency,
        "difficulty": t.difficulty,
        "min_group_size": t.min_group_size,
        "max_group_size": t.max_group_size,
        "status": t.status,
        "is_published": t.is_published,
        "featured_image_url": t.featured_image_url,
        "gallery_urls": t.gallery_urls or [],
        "map_waypoints": t.map_waypoints or [],
        "meeting_point": t.meeting_point,
        "cancellation_policy": t.cancellation_policy,
        "highlights": t.highlights or [],
        "description": t.description,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }
    if include_nested:
        deps = list(t.departures or [])
        payload["itinerary_days"] = [_serialize_day(d) for d in (t.itinerary_days or [])]
        payload["departures"] = [_serialize_departure(dep) for dep in deps]
        payload["pricing_tiers"] = [_serialize_tier(tier) for tier in (t.pricing_tiers or [])]
        payload["inclusions_exclusions"] = [_serialize_inc_exc(ie) for ie in (t.inclusions_exclusions or [])]
        payload["total_capacity"] = sum(d.seat_capacity for d in deps)
        payload["total_booked"] = sum(d.booked_seats for d in deps)
        payload["total_waitlist"] = sum(d.waitlist_count for d in deps)
    return payload


async def _load_tour_or_404(db: AsyncSession, tour_id: uuid.UUID) -> Tour:
    stmt = (
        select(Tour)
        .options(
            selectinload(Tour.itinerary_days),
            selectinload(Tour.departures),
            selectinload(Tour.pricing_tiers),
            selectinload(Tour.inclusions_exclusions),
        )
        .execution_options(populate_existing=True)
        .where(Tour.id == tour_id)
    )
    tour = (await db.execute(stmt)).scalar_one_or_none()
    if not tour:
        raise NotFoundError("Tour", tour_id)
    return tour


def _build_tour_itinerary_pdf(tour: Tour) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.55 * inch,
        leftMargin=0.55 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TourTitle", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=18, textColor=colors.HexColor("#0F172A")
    )
    sub_style = ParagraphStyle(
        "TourSub", parent=styles["Normal"], fontName="Helvetica", fontSize=10, textColor=colors.HexColor("#475569")
    )
    sec_style = ParagraphStyle(
        "TourSec", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=12, textColor=colors.HexColor("#047857"), spaceBefore=10, spaceAfter=4
    )
    body_style = ParagraphStyle(
        "TourBody", parent=styles["Normal"], fontName="Helvetica", fontSize=9.5, leading=13, textColor=colors.HexColor("#1E293B")
    )

    story: List[Any] = [
        Paragraph("Shopno Jatra — Official Tour Itinerary & Package Brief", sub_style),
        Paragraph(tour.title, title_style),
        Paragraph(
            f"Destination: {tour.destination}, {tour.country} | Duration: {tour.duration_days}D/{tour.duration_nights}N | "
            f"Base Fare: BDT {float(tour.base_price_bdt or 0):,.2f} | Category: {tour.category}",
            sub_style,
        ),
        Spacer(1, 6),
        HRFlowable(width="100%", thickness=1, color=colors.HexColor("#CBD5E1")),
        Spacer(1, 8),
    ]

    if tour.description:
        story.append(Paragraph("Overview", sec_style))
        story.append(Paragraph(tour.description, body_style))

    if tour.meeting_point:
        story.append(Paragraph(f"<b>Meeting Point:</b> {tour.meeting_point}", body_style))

    if tour.pricing_tiers:
        story.append(Paragraph("Pricing Tiers", sec_style))
        tier_rows = [["Tier Type", "Label", "Pax Range", "Price (BDT)"]]
        for tr in tour.pricing_tiers:
            pax_range = f"{tr.min_pax}+" if not tr.max_pax else f"{tr.min_pax}-{tr.max_pax}"
            tier_rows.append([tr.tier_type.replace("_", " ").title(), tr.label, pax_range, f"{float(tr.price_bdt):,.2f}"])
        tbl = Table(tier_rows, colWidths=[1.5 * inch, 2.5 * inch, 1.2 * inch, 1.5 * inch])
        tbl.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 5),
            ])
        )
        story.append(tbl)

    story.append(Paragraph("Day-by-Day Itinerary", sec_style))
    if not tour.itinerary_days:
        story.append(Paragraph("Detailed daily schedule pending.", body_style))
    else:
        for d in sorted(tour.itinerary_days, key=lambda x: x.day_number):
            story.append(
                Paragraph(
                    f"<b>Day {d.day_number}: {d.title}</b>"
                    + (f" ({d.location_name})" if d.location_name else ""),
                    body_style,
                )
            )
            if d.description:
                story.append(Paragraph(d.description, body_style))
            meta_bits = []
            if d.meals:
                meta_bits.append(f"Meals: {', '.join(d.meals)}")
            if d.accommodation:
                meta_bits.append(f"Stay: {d.accommodation}")
            if d.transport_mode:
                meta_bits.append(f"Transport: {d.transport_mode}")
            if meta_bits:
                story.append(Paragraph(" | ".join(meta_bits), sub_style))
            story.append(Spacer(1, 4))

    inc = [i.title for i in (tour.inclusions_exclusions or []) if i.item_type == "inclusion"]
    exc = [i.title for i in (tour.inclusions_exclusions or []) if i.item_type == "exclusion"]
    if inc or exc:
        story.append(Paragraph("Inclusions & Exclusions", sec_style))
        if inc:
            story.append(Paragraph("<b>Included:</b> " + "; ".join(inc), body_style))
        if exc:
            story.append(Paragraph("<b>Excluded:</b> " + "; ".join(exc), body_style))

    if tour.cancellation_policy:
        story.append(Paragraph("Cancellation Policy", sec_style))
        story.append(Paragraph(tour.cancellation_policy, body_style))

    doc.build(story)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Endpoints (Static paths BEFORE /{tour_id})
# ---------------------------------------------------------------------------

@router.get("/analytics", response_model=StandardResponse[Dict[str, Any]])
async def get_tour_analytics(
    current_user: CurrentUser = Depends(require_admin_permission("tours.view")),
    db: AsyncSession = Depends(get_db),
):
    """Aggregate KPIs across tour packages, departures, seat fill rate, and bookings."""
    tours = list(
        (
            await db.execute(
                select(Tour)
                .options(selectinload(Tour.departures), selectinload(Tour.pricing_tiers))
                .execution_options(populate_existing=True)
            )
        )
        .scalars()
        .all()
    )
    tour_bookings = list(
        (
            await db.execute(
                select(Booking).where(Booking.product_type.in_(["tour", "package"]))
            )
        )
        .scalars()
        .all()
    )

    total_capacity = sum(d.seat_capacity for t in tours for d in (t.departures or []))
    total_booked = sum(d.booked_seats for t in tours for d in (t.departures or []))
    total_waitlist = sum(d.waitlist_count for t in tours for d in (t.departures or []))
    occupancy_pct = round((total_booked / total_capacity) * 100, 1) if total_capacity > 0 else 0.0

    by_dest: Dict[str, Dict[str, Any]] = {}
    for t in tours:
        entry = by_dest.setdefault(
            t.destination,
            {"destination": t.destination, "packages": 0, "departures": 0, "booked_seats": 0},
        )
        entry["packages"] += 1
        entry["departures"] += len(t.departures or [])
        entry["booked_seats"] += sum(d.booked_seats for d in (t.departures or []))

    gmv_bdt = sum(float(b.final_price or 0) for b in tour_bookings if b.status != "cancelled")

    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Tour analytics generated",
        data={
            "total_tours": len(tours),
            "published_tours": sum(1 for t in tours if t.is_published),
            "draft_tours": sum(1 for t in tours if t.status == "draft"),
            "total_departures": sum(len(t.departures or []) for t in tours),
            "total_seat_capacity": total_capacity,
            "total_booked_seats": total_booked,
            "total_waitlist": total_waitlist,
            "occupancy_rate_pct": occupancy_pct,
            "total_tour_bookings": len(tour_bookings),
            "tour_revenue_bdt": round(gmv_bdt, 2),
            "top_destinations": sorted(by_dest.values(), key=lambda x: x["packages"], reverse=True)[:10],
        },
    )


@router.post("/bookings/{booking_id}/assign", response_model=StandardResponse[Dict[str, Any]])
async def assign_guide_vehicle_to_tour_booking(
    booking_id: uuid.UUID,
    payload: TourBookingAssignRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("tours.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Assign a local guide and/or fleet vehicle to a tour booking."""
    booking = (await db.execute(select(Booking).where(Booking.id == booking_id))).scalar_one_or_none()
    if not booking:
        raise NotFoundError("Booking", booking_id)

    if payload.guide_id is not None:
        booking.assigned_guide_id = payload.guide_id
    if payload.vehicle_id is not None:
        booking.assigned_vehicle_id = payload.vehicle_id

    meta = dict(booking.booking_metadata or {})
    if payload.departure_id is not None:
        meta["departure_id"] = str(payload.departure_id)
    if payload.note:
        meta["assignment_note"] = payload.note
    booking.booking_metadata = meta

    db.add(
        BookingEvent(
            booking_id=booking.id,
            type="tour_resources_assigned",
            actor_id=current_user.id,
            payload={
                "description": payload.note or "Assigned guide and vehicle to tour booking",
                "guide_id": str(payload.guide_id) if payload.guide_id else None,
                "vehicle_id": str(payload.vehicle_id) if payload.vehicle_id else None,
                "departure_id": str(payload.departure_id) if payload.departure_id else None,
            },
        )
    )
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="TOUR_BOOKING_RESOURCES_ASSIGNED",
        module="TOUR",
        entity_type="Booking",
        entity_id=str(booking.id),
        details={
            "booking_reference": booking.booking_reference,
            "guide_id": str(payload.guide_id) if payload.guide_id else None,
            "vehicle_id": str(payload.vehicle_id) if payload.vehicle_id else None,
        },
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Guide & vehicle assigned to tour booking",
        data={
            "booking_id": str(booking.id),
            "booking_reference": booking.booking_reference,
            "assigned_guide_id": str(booking.assigned_guide_id) if booking.assigned_guide_id else None,
            "assigned_vehicle_id": str(booking.assigned_vehicle_id) if booking.assigned_vehicle_id else None,
        },
    )


@router.get("", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_admin_tours(
    search: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    category: Optional[str] = Query(None),
    destination: Optional[str] = Query(None),
    current_user: CurrentUser = Depends(require_admin_permission("tours.view")),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(Tour)
        .options(
            selectinload(Tour.itinerary_days),
            selectinload(Tour.departures),
            selectinload(Tour.pricing_tiers),
            selectinload(Tour.inclusions_exclusions),
        )
        .execution_options(populate_existing=True)
        .order_by(Tour.created_at.desc())
    )
    if status_filter and status_filter != "all":
        stmt = stmt.where(Tour.status == status_filter)
    if category and category != "all":
        stmt = stmt.where(Tour.category == category)
    if destination:
        stmt = stmt.where(Tour.destination.ilike(f"%{destination.strip()}%"))

    tours = list((await db.execute(stmt)).scalars().all())
    if search:
        q = search.strip().lower()
        tours = [t for t in tours if q in t.title.lower() or q in t.destination.lower() or q in t.slug.lower()]

    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message=f"Retrieved {len(tours)} tour package(s)",
        data=[_serialize_tour(t) for t in tours],
    )


@router.post("", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_admin_tour(
    payload: AdminTourCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("tours.manage")),
    db: AsyncSession = Depends(get_db),
):
    tour = Tour(
        id=uuid.uuid4(),
        title=payload.title,
        slug=payload.slug or _slugify(payload.title),
        category=payload.category,
        destination=payload.destination,
        country=payload.country,
        duration_days=payload.duration_days,
        duration_nights=payload.duration_nights,
        base_price_bdt=Decimal(str(payload.base_price_bdt)),
        difficulty=payload.difficulty,
        min_group_size=payload.min_group_size,
        max_group_size=payload.max_group_size,
        status="published" if payload.is_published else payload.status,
        is_published=payload.is_published or payload.status == "published",
        featured_image_url=payload.featured_image_url,
        gallery_urls=payload.gallery_urls,
        map_waypoints=payload.map_waypoints,
        meeting_point=payload.meeting_point,
        cancellation_policy=payload.cancellation_policy,
        highlights=payload.highlights,
        description=payload.description,
        created_by=current_user.id,
    )
    db.add(tour)
    await db.flush()

    for d in payload.itinerary_days:
        db.add(TourItineraryDay(id=uuid.uuid4(), tour_id=tour.id, **d.model_dump()))
    for tier in payload.pricing_tiers:
        data = tier.model_dump()
        data["price_bdt"] = Decimal(str(data["price_bdt"]))
        db.add(TourPricingTier(id=uuid.uuid4(), tour_id=tour.id, **data))
    for ie in payload.inclusions_exclusions:
        db.add(TourInclusionExclusion(id=uuid.uuid4(), tour_id=tour.id, **ie.model_dump()))
    for dep in payload.departures:
        d_data = dep.model_dump(exclude={"id"})
        if d_data["price_override_bdt"] is not None:
            d_data["price_override_bdt"] = Decimal(str(d_data["price_override_bdt"]))
        db.add(TourDeparture(id=uuid.uuid4(), tour_id=tour.id, **d_data))

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="TOUR_CREATED",
        module="TOUR",
        entity_type="Tour",
        entity_id=str(tour.id),
        details={"title": tour.title, "destination": tour.destination, "duration_days": tour.duration_days},
        request=request,
    )
    await db.commit()
    loaded = await _load_tour_or_404(db, tour.id)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"Tour '{loaded.title}' created",
        data=_serialize_tour(loaded),
    )


@router.get("/{tour_id}", response_model=StandardResponse[Dict[str, Any]])
async def get_admin_tour(
    tour_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("tours.view")),
    db: AsyncSession = Depends(get_db),
):
    tour = await _load_tour_or_404(db, tour_id)
    return StandardResponse[Dict[str, Any]](success=True, message="Tour retrieved", data=_serialize_tour(tour))


@router.patch("/{tour_id}", response_model=StandardResponse[Dict[str, Any]])
async def update_admin_tour(
    tour_id: uuid.UUID,
    payload: AdminTourUpdateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("tours.manage")),
    db: AsyncSession = Depends(get_db),
):
    tour = await _load_tour_or_404(db, tour_id)
    data = payload.model_dump(exclude_unset=True)

    pricing_tiers = data.pop("pricing_tiers", None)
    inc_exc = data.pop("inclusions_exclusions", None)

    for key, val in data.items():
        if key == "base_price_bdt" and val is not None:
            val = Decimal(str(val))
        setattr(tour, key, val)

    if payload.is_published is True:
        tour.status = "published"
    elif payload.status == "published":
        tour.is_published = True
    elif payload.status in ("draft", "archived"):
        tour.is_published = False

    if pricing_tiers is not None:
        tour.pricing_tiers.clear()
        await db.flush()
        for t in pricing_tiers:
            t["price_bdt"] = Decimal(str(t["price_bdt"]))
            tour.pricing_tiers.append(TourPricingTier(id=uuid.uuid4(), tour_id=tour.id, **t))

    if inc_exc is not None:
        tour.inclusions_exclusions.clear()
        await db.flush()
        for ie in inc_exc:
            tour.inclusions_exclusions.append(TourInclusionExclusion(id=uuid.uuid4(), tour_id=tour.id, **ie))

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="TOUR_UPDATED",
        module="TOUR",
        entity_type="Tour",
        entity_id=str(tour.id),
        details={"title": tour.title, "updated_fields": list(data.keys())},
        request=request,
    )
    await db.commit()
    loaded = await _load_tour_or_404(db, tour.id)
    return StandardResponse[Dict[str, Any]](success=True, message="Tour updated", data=_serialize_tour(loaded))


@router.delete("/{tour_id}", response_model=StandardResponse[Dict[str, Any]])
async def delete_admin_tour(
    tour_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("tours.manage")),
    db: AsyncSession = Depends(get_db),
):
    tour = await _load_tour_or_404(db, tour_id)
    title = tour.title
    await db.delete(tour)
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="TOUR_DELETED",
        module="TOUR",
        entity_type="Tour",
        entity_id=str(tour_id),
        details={"title": title},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](success=True, message=f"Tour '{title}' deleted", data={"id": str(tour_id)})


@router.post("/{tour_id}/duplicate", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def duplicate_admin_tour(
    tour_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("tours.manage")),
    db: AsyncSession = Depends(get_db),
):
    src = await _load_tour_or_404(db, tour_id)
    clone = Tour(
        id=uuid.uuid4(),
        title=f"{src.title} (Copy)",
        slug=_slugify(f"{src.title}-copy"),
        category=src.category,
        destination=src.destination,
        country=src.country,
        duration_days=src.duration_days,
        duration_nights=src.duration_nights,
        base_price_bdt=src.base_price_bdt,
        currency=src.currency,
        difficulty=src.difficulty,
        min_group_size=src.min_group_size,
        max_group_size=src.max_group_size,
        status="draft",
        is_published=False,
        featured_image_url=src.featured_image_url,
        gallery_urls=list(src.gallery_urls or []),
        map_waypoints=list(src.map_waypoints or []),
        meeting_point=src.meeting_point,
        cancellation_policy=src.cancellation_policy,
        highlights=list(src.highlights or []),
        description=src.description,
        created_by=current_user.id,
    )
    db.add(clone)
    await db.flush()

    for d in src.itinerary_days:
        db.add(
            TourItineraryDay(
                id=uuid.uuid4(),
                tour_id=clone.id,
                day_number=d.day_number,
                title=d.title,
                description=d.description,
                activities=list(d.activities or []),
                meals=list(d.meals or []),
                accommodation=d.accommodation,
                transport_mode=d.transport_mode,
                location_name=d.location_name,
                latitude=d.latitude,
                longitude=d.longitude,
                gallery_urls=list(d.gallery_urls or []),
            )
        )
    for t in src.pricing_tiers:
        db.add(
            TourPricingTier(
                id=uuid.uuid4(),
                tour_id=clone.id,
                tier_type=t.tier_type,
                label=t.label,
                price_bdt=t.price_bdt,
                min_pax=t.min_pax,
                max_pax=t.max_pax,
                season_name=t.season_name,
                valid_from=t.valid_from,
                valid_until=t.valid_until,
                is_active=t.is_active,
            )
        )
    for ie in src.inclusions_exclusions:
        db.add(
            TourInclusionExclusion(
                id=uuid.uuid4(),
                tour_id=clone.id,
                item_type=ie.item_type,
                category=ie.category,
                title=ie.title,
                description=ie.description,
                sort_order=ie.sort_order,
            )
        )

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="TOUR_DUPLICATED",
        module="TOUR",
        entity_type="Tour",
        entity_id=str(clone.id),
        details={"source_tour_id": str(src.id), "title": clone.title},
        request=request,
    )
    await db.commit()
    loaded = await _load_tour_or_404(db, clone.id)
    return StandardResponse[Dict[str, Any]](success=True, message="Tour duplicated", data=_serialize_tour(loaded))


@router.patch("/{tour_id}/publish", response_model=StandardResponse[Dict[str, Any]])
async def publish_admin_tour(
    tour_id: uuid.UUID,
    payload: TourPublishRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("tours.manage")),
    db: AsyncSession = Depends(get_db),
):
    tour = await _load_tour_or_404(db, tour_id)
    tour.is_published = payload.is_published
    tour.status = "published" if payload.is_published else "draft"
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="TOUR_PUBLISH_TOGGLED",
        module="TOUR",
        entity_type="Tour",
        entity_id=str(tour.id),
        details={"is_published": payload.is_published},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"Tour {'published' if payload.is_published else 'unpublished'}",
        data=_serialize_tour(tour),
    )


@router.get("/{tour_id}/itinerary", response_model=StandardResponse[List[Dict[str, Any]]])
async def get_tour_itinerary(
    tour_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("tours.view")),
    db: AsyncSession = Depends(get_db),
):
    tour = await _load_tour_or_404(db, tour_id)
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message=f"Loaded {len(tour.itinerary_days)} itinerary day(s)",
        data=[_serialize_day(d) for d in sorted(tour.itinerary_days, key=lambda x: x.day_number)],
    )


@router.post("/{tour_id}/itinerary", response_model=StandardResponse[List[Dict[str, Any]]])
async def save_tour_itinerary(
    tour_id: uuid.UUID,
    payload: TourItineraryUpsertRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("tours.manage")),
    db: AsyncSession = Depends(get_db),
):
    tour = await _load_tour_or_404(db, tour_id)
    if payload.replace_existing:
        tour.itinerary_days.clear()
        await db.flush()
    existing_by_num = {d.day_number: d for d in tour.itinerary_days}
    for d in payload.days:
        if d.day_number in existing_by_num:
            rec = existing_by_num[d.day_number]
            for k, v in d.model_dump().items():
                setattr(rec, k, v)
        else:
            tour.itinerary_days.append(TourItineraryDay(id=uuid.uuid4(), tour_id=tour.id, **d.model_dump()))

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="TOUR_ITINERARY_SAVED",
        module="TOUR",
        entity_type="Tour",
        entity_id=str(tour.id),
        details={"day_count": len(payload.days)},
        request=request,
    )
    await db.commit()
    loaded = await _load_tour_or_404(db, tour.id)
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message="Tour itinerary saved",
        data=[_serialize_day(d) for d in sorted(loaded.itinerary_days, key=lambda x: x.day_number)],
    )


@router.get("/{tour_id}/departures", response_model=StandardResponse[List[Dict[str, Any]]])
async def get_tour_departures(
    tour_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("tours.view")),
    db: AsyncSession = Depends(get_db),
):
    tour = await _load_tour_or_404(db, tour_id)
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message=f"Loaded {len(tour.departures)} departure(s)",
        data=[_serialize_departure(d) for d in sorted(tour.departures, key=lambda x: x.departure_date)],
    )


@router.post("/{tour_id}/departures", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def upsert_tour_departure(
    tour_id: uuid.UUID,
    payload: DepartureInput,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("tours.manage")),
    db: AsyncSession = Depends(get_db),
):
    tour = await _load_tour_or_404(db, tour_id)
    if payload.booked_seats > payload.seat_capacity:
        raise BadRequestError("booked_seats cannot exceed seat_capacity")

    dep: Optional[TourDeparture] = None
    if payload.id:
        dep = (
            await db.execute(
                select(TourDeparture).where(TourDeparture.id == payload.id, TourDeparture.tour_id == tour.id)
            )
        ).scalar_one_or_none()
        if not dep:
            raise NotFoundError("TourDeparture", payload.id)
        for k, v in payload.model_dump(exclude={"id"}).items():
            if k == "price_override_bdt" and v is not None:
                v = Decimal(str(v))
            setattr(dep, k, v)
    else:
        data = payload.model_dump(exclude={"id"})
        if data["price_override_bdt"] is not None:
            data["price_override_bdt"] = Decimal(str(data["price_override_bdt"]))
        dep = TourDeparture(id=uuid.uuid4(), tour_id=tour.id, **data)
        db.add(dep)

    if dep.booked_seats >= dep.seat_capacity and dep.status in ("scheduled", "open"):
        dep.status = "full"

    await db.flush()
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="TOUR_DEPARTURE_UPSERTED",
        module="TOUR",
        entity_type="TourDeparture",
        entity_id=str(dep.id),
        details={"tour_id": str(tour.id), "departure_date": dep.departure_date.isoformat(), "seat_capacity": dep.seat_capacity},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](success=True, message="Departure saved", data=_serialize_departure(dep))


@router.get("/{tour_id}/participants", response_model=StandardResponse[Dict[str, Any]])
async def get_tour_participants(
    tour_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("tours.view")),
    db: AsyncSession = Depends(get_db),
):
    tour = await _load_tour_or_404(db, tour_id)
    bookings = list(
        (
            await db.execute(
                select(Booking)
                .options(selectinload(Booking.passengers), selectinload(Booking.items))
                .where(Booking.product_type.in_(["tour", "package"]))
                .order_by(Booking.created_at.desc())
            )
        )
        .scalars()
        .all()
    )

    matched_bookings = []
    participants = []
    for b in bookings:
        meta = b.booking_metadata if isinstance(b.booking_metadata, dict) else {}
        item_matches = any(it.product_id == tour.id for it in (b.items or []))
        meta_matches = str(meta.get("tour_id", "")) == str(tour.id) or tour.title.lower() in (b.notes or "").lower()
        if not (item_matches or meta_matches):
            continue
        matched_bookings.append({
            "booking_id": str(b.id),
            "booking_reference": b.booking_reference,
            "status": b.status,
            "guests": b.number_of_guests,
            "final_price_bdt": float(b.final_price or 0),
            "assigned_guide_id": str(b.assigned_guide_id) if b.assigned_guide_id else None,
            "assigned_vehicle_id": str(b.assigned_vehicle_id) if b.assigned_vehicle_id else None,
            "departure_id": meta.get("departure_id"),
        })
        for p in b.passengers or []:
            participants.append({
                "passenger_id": str(p.id),
                "booking_id": str(b.id),
                "booking_reference": b.booking_reference,
                "full_name": f"{p.first_name} {p.last_name}".strip(),
                "passenger_type": p.passenger_type,
                "phone": p.phone,
                "email": p.email,
                "passport_number": p.passport_number,
                "booking_status": b.status,
            })

    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"Retrieved {len(matched_bookings)} tour booking(s) and {len(participants)} participant(s)",
        data={
            "tour_id": str(tour.id),
            "tour_title": tour.title,
            "bookings": matched_bookings,
            "participants": participants,
            "departures_summary": [_serialize_departure(d) for d in tour.departures],
        },
    )


@router.get("/{tour_id}/itinerary.pdf")
async def download_tour_itinerary_pdf(
    tour_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("tours.view")),
    db: AsyncSession = Depends(get_db),
):
    tour = await _load_tour_or_404(db, tour_id)
    pdf_bytes = _build_tour_itinerary_pdf(tour)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="tour-itinerary-{tour.slug}.pdf"',
            "Content-Length": str(len(pdf_bytes)),
        },
    )
