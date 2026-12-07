"""
Platform Admin Flight Management, Airlines, Fare Rules, PNR Ops & Disruptions (/api/v1/admin/flights).
Implements Module 5 of the Travel Business Management System (TBMS).
"""

import secrets
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db, require_admin_permission
from app.api.v1.endpoints.admin_portal import write_admin_audit_log
from app.core.exceptions import ConflictError, NotFoundError
from app.models.flight import Airline, Airport, Flight, FlightDisruption, FlightPricingRule
from app.models.flight_gds import FlightGdsBooking
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser

router = APIRouter(prefix="/admin/flights", tags=["Admin Flight Management"])


class AirlineCreateRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=6)
    name: str = Field(..., min_length=2, max_length=120)
    country: str = Field(default="Bangladesh", max_length=80)
    logo_url: Optional[str] = None
    is_active: bool = True


class AirlineUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=120)
    country: Optional[str] = Field(None, max_length=80)
    logo_url: Optional[str] = None
    is_active: Optional[bool] = None


class AirportCreateRequest(BaseModel):
    code: str = Field(..., min_length=3, max_length=4)
    name: str = Field(..., min_length=2, max_length=150)
    city: str = Field(..., min_length=2, max_length=100)
    country: str = Field(default="Bangladesh", max_length=80)
    timezone: str = Field(default="Asia/Dhaka", max_length=60)


class FlightCreateRequest(BaseModel):
    flight_number: str = Field(..., min_length=2, max_length=20)
    airline_id: uuid.UUID
    origin_airport_id: uuid.UUID
    destination_airport_id: uuid.UUID
    departure_time: datetime
    arrival_time: datetime
    duration_minutes: int = Field(..., ge=15, le=2000)
    aircraft_type: str = Field(default="Boeing 737", max_length=80)
    base_price: float = Field(..., gt=0)
    currency: str = Field(default="BDT", max_length=8)
    baggage_allowance: str = Field(default="20kg Check-in, 7kg Cabin", max_length=120)
    total_seats: int = Field(default=180, ge=1, le=900)
    available_seats: Optional[int] = Field(None, ge=0, le=900)
    status: str = Field(default="scheduled", pattern="^(scheduled|delayed|cancelled|departed)$")
    is_refundable: bool = True


class FlightUpdateRequest(BaseModel):
    flight_number: Optional[str] = Field(None, min_length=2, max_length=20)
    departure_time: Optional[datetime] = None
    arrival_time: Optional[datetime] = None
    duration_minutes: Optional[int] = Field(None, ge=15, le=2000)
    aircraft_type: Optional[str] = None
    base_price: Optional[float] = Field(None, gt=0)
    baggage_allowance: Optional[str] = None
    total_seats: Optional[int] = Field(None, ge=1, le=900)
    available_seats: Optional[int] = Field(None, ge=0, le=900)
    status: Optional[str] = Field(None, pattern="^(scheduled|delayed|cancelled|departed)$")
    is_refundable: Optional[bool] = None


class FlightPricingRuleInput(BaseModel):
    id: Optional[uuid.UUID] = None
    name: str = Field(..., min_length=2, max_length=120)
    airline_code: Optional[str] = Field(None, max_length=6)
    route_pattern: Optional[str] = Field(None, max_length=40)
    cabin_class: str = Field(default="all", pattern="^(all|economy|premium_economy|business)$")
    markup_percent: float = Field(default=0.0, ge=0, le=100)
    fixed_fee_bdt: float = Field(default=0.0, ge=0)
    cancellation_fee_bdt: float = Field(default=500.0, ge=0)
    priority: int = Field(default=100, ge=1, le=1000)
    is_active: bool = True


class FlightPricingRuleReplaceRequest(BaseModel):
    rules: List[FlightPricingRuleInput]


class FlightDisruptionCreateRequest(BaseModel):
    flight_id: Optional[uuid.UUID] = None
    flight_number: str = Field(..., min_length=2, max_length=20)
    airline_code: str = Field(..., min_length=2, max_length=6)
    disruption_type: Literal["delay", "cancellation", "gate_change", "diversion"] = "delay"
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    delay_minutes: int = Field(default=0, ge=0, le=2880)
    reason: Optional[str] = Field(None, max_length=500)
    affected_passengers: int = Field(default=0, ge=0)


class FlightDisruptionUpdateRequest(BaseModel):
    status: Literal["active", "resolved"]
    reason: Optional[str] = Field(None, max_length=500)
    delay_minutes: Optional[int] = Field(None, ge=0, le=2880)


class PnrActionRequest(BaseModel):
    action: Literal["issue", "reissue", "reschedule", "cancel"]
    new_departure_time: Optional[datetime] = None
    new_arrival_time: Optional[datetime] = None
    note: Optional[str] = Field(None, max_length=300)


def _serialize_airline(a: Airline) -> Dict[str, Any]:
    return {
        "id": str(a.id),
        "code": a.code,
        "name": a.name,
        "logo_url": a.logo_url,
        "country": a.country,
        "is_active": a.is_active,
    }


def _serialize_airport(ap: Airport) -> Dict[str, Any]:
    return {
        "id": str(ap.id),
        "code": ap.code,
        "name": ap.name,
        "city": ap.city,
        "country": ap.country,
        "timezone": ap.timezone,
    }


def _serialize_flight(f: Flight) -> Dict[str, Any]:
    return {
        "id": str(f.id),
        "flight_number": f.flight_number,
        "airline_id": str(f.airline_id),
        "airline_code": f.airline.code if f.airline else None,
        "airline_name": f.airline.name if f.airline else None,
        "origin_airport_id": str(f.origin_airport_id),
        "origin_code": f.origin_airport.code if f.origin_airport else None,
        "origin_city": f.origin_airport.city if f.origin_airport else None,
        "destination_airport_id": str(f.destination_airport_id),
        "destination_code": f.destination_airport.code if f.destination_airport else None,
        "destination_city": f.destination_airport.city if f.destination_airport else None,
        "departure_time": f.departure_time.isoformat() if f.departure_time else None,
        "arrival_time": f.arrival_time.isoformat() if f.arrival_time else None,
        "duration_minutes": f.duration_minutes,
        "aircraft_type": f.aircraft_type,
        "base_price": float(f.base_price or 0.0),
        "currency": f.currency,
        "baggage_allowance": f.baggage_allowance,
        "total_seats": f.total_seats,
        "available_seats": f.available_seats,
        "status": f.status,
        "is_refundable": f.is_refundable,
        "created_at": f.created_at.isoformat() if f.created_at else None,
    }


def _serialize_rule(r: FlightPricingRule) -> Dict[str, Any]:
    return {
        "id": str(r.id),
        "name": r.name,
        "airline_code": r.airline_code,
        "route_pattern": r.route_pattern,
        "cabin_class": r.cabin_class,
        "markup_percent": float(r.markup_percent or 0.0),
        "fixed_fee_bdt": float(r.fixed_fee_bdt or 0.0),
        "cancellation_fee_bdt": float(r.cancellation_fee_bdt or 0.0),
        "priority": r.priority,
        "is_active": r.is_active,
    }


def _serialize_disruption(d: FlightDisruption) -> Dict[str, Any]:
    return {
        "id": str(d.id),
        "flight_id": str(d.flight_id) if d.flight_id else None,
        "flight_number": d.flight_number,
        "airline_code": d.airline_code,
        "disruption_type": d.disruption_type,
        "severity": d.severity,
        "delay_minutes": d.delay_minutes,
        "reason": d.reason,
        "status": d.status,
        "affected_passengers": d.affected_passengers,
        "resolved_at": d.resolved_at.isoformat() if d.resolved_at else None,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }


def _serialize_pnr(p: FlightGdsBooking) -> Dict[str, Any]:
    return {
        "id": str(p.id),
        "booking_id": str(p.booking_id) if p.booking_id else None,
        "pnr_code": p.pnr_code,
        "gds_provider": p.gds_provider,
        "airline_code": p.airline_code,
        "airline_name": p.airline_name,
        "flight_number": p.flight_number,
        "origin_iata": p.origin_iata,
        "destination_iata": p.destination_iata,
        "departure_time": p.departure_time.isoformat() if p.departure_time else None,
        "arrival_time": p.arrival_time.isoformat() if p.arrival_time else None,
        "cabin_class": p.cabin_class,
        "ticket_number": p.ticket_number,
        "pnr_status": p.pnr_status,
        "passenger_count": len(p.passenger_details or []),
        "fare_details": p.fare_details or {},
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


# ---------------------------------------------------------------------------
# Static / Sub-resource routes BEFORE /{flight_id}
# ---------------------------------------------------------------------------

@router.get("/analytics", response_model=StandardResponse[Dict[str, Any]])
async def get_flight_analytics(
    current_user: CurrentUser = Depends(require_admin_permission("flights.view")),
    db: AsyncSession = Depends(get_db),
):
    total_airlines = (await db.execute(select(func.count(Airline.id)))).scalar() or 0
    active_airlines = (
        await db.execute(select(func.count(Airline.id)).where(Airline.is_active.is_(True)))
    ).scalar() or 0
    flights = (await db.execute(select(Flight))).scalars().all()
    pnrs = (await db.execute(select(FlightGdsBooking))).scalars().all()
    active_disruptions = (
        await db.execute(
            select(func.count(FlightDisruption.id)).where(FlightDisruption.status == "active")
        )
    ).scalar() or 0

    gds_revenue = sum(
        float((p.fare_details or {}).get("total_bdt") or 0)
        for p in pnrs
        if p.pnr_status != "cancelled"
    )
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Flight operations analytics computed",
        data={
            "total_airlines": total_airlines,
            "active_airlines": active_airlines,
            "total_flights": len(flights),
            "scheduled_flights": sum(1 for f in flights if f.status == "scheduled"),
            "delayed_flights": sum(1 for f in flights if f.status == "delayed"),
            "cancelled_flights": sum(1 for f in flights if f.status == "cancelled"),
            "total_pnrs": len(pnrs),
            "ticketed_pnrs": sum(1 for p in pnrs if p.pnr_status == "ticketed"),
            "active_disruptions": active_disruptions,
            "gds_revenue_bdt": round(gds_revenue, 2),
        },
    )


@router.get("/airlines", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_airlines(
    current_user: CurrentUser = Depends(require_admin_permission("flights.view")),
    db: AsyncSession = Depends(get_db),
):
    rows = (await db.execute(select(Airline).order_by(Airline.code.asc()))).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Airlines retrieved", data=[_serialize_airline(a) for a in rows]
    )


@router.post("/airlines", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_airline(
    payload: AirlineCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("flights.manage")),
    db: AsyncSession = Depends(get_db),
):
    code = payload.code.strip().upper()
    existing = (await db.execute(select(Airline.id).where(Airline.code == code))).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Airline '{code}' already exists")

    airline = Airline(
        code=code,
        name=payload.name.strip(),
        country=payload.country.strip(),
        logo_url=payload.logo_url,
        is_active=payload.is_active,
    )
    db.add(airline)
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="create_airline",
        module="flights",
        entity_type="airline",
        entity_id=str(airline.id),
        details={"code": code, "name": airline.name},
        request=request,
    )
    await db.commit()
    await db.refresh(airline)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Airline created", data=_serialize_airline(airline)
    )


@router.patch("/airlines/{airline_id}", response_model=StandardResponse[Dict[str, Any]])
async def update_airline(
    airline_id: uuid.UUID,
    payload: AirlineUpdateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("flights.manage")),
    db: AsyncSession = Depends(get_db),
):
    airline = (await db.execute(select(Airline).where(Airline.id == airline_id))).scalar_one_or_none()
    if not airline:
        raise NotFoundError("Airline", airline_id)

    updates = payload.model_dump(exclude_unset=True)
    for field, val in updates.items():
        setattr(airline, field, val)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="update_airline",
        module="flights",
        entity_type="airline",
        entity_id=str(airline.id),
        details=updates,
        request=request,
    )
    await db.commit()
    await db.refresh(airline)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Airline updated", data=_serialize_airline(airline)
    )


@router.get("/airports", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_airports(
    current_user: CurrentUser = Depends(require_admin_permission("flights.view")),
    db: AsyncSession = Depends(get_db),
):
    rows = (await db.execute(select(Airport).order_by(Airport.code.asc()))).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Airports retrieved", data=[_serialize_airport(ap) for ap in rows]
    )


@router.post("/airports", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_airport(
    payload: AirportCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("flights.manage")),
    db: AsyncSession = Depends(get_db),
):
    code = payload.code.strip().upper()
    existing = (await db.execute(select(Airport.id).where(Airport.code == code))).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Airport '{code}' already exists")

    airport = Airport(
        code=code,
        name=payload.name.strip(),
        city=payload.city.strip(),
        country=payload.country.strip(),
        timezone=payload.timezone.strip(),
    )
    db.add(airport)
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="create_airport",
        module="flights",
        entity_type="airport",
        entity_id=str(airport.id),
        details={"code": code},
        request=request,
    )
    await db.commit()
    await db.refresh(airport)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Airport created", data=_serialize_airport(airport)
    )


@router.get("/pricing-rules", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_flight_pricing_rules(
    current_user: CurrentUser = Depends(require_admin_permission("flights.view")),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(select(FlightPricingRule).order_by(FlightPricingRule.priority.asc()))
    ).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Flight pricing rules retrieved", data=[_serialize_rule(r) for r in rows]
    )


@router.put("/pricing-rules", response_model=StandardResponse[List[Dict[str, Any]]])
async def replace_flight_pricing_rules(
    payload: FlightPricingRuleReplaceRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("flights.manage")),
    db: AsyncSession = Depends(get_db),
):
    existing = (await db.execute(select(FlightPricingRule))).scalars().all()
    for row in existing:
        await db.delete(row)
    await db.flush()

    created: List[FlightPricingRule] = []
    for item in payload.rules:
        rule = FlightPricingRule(
            name=item.name.strip(),
            airline_code=item.airline_code.strip().upper() if item.airline_code else None,
            route_pattern=item.route_pattern.strip().upper() if item.route_pattern else None,
            cabin_class=item.cabin_class,
            markup_percent=item.markup_percent,
            fixed_fee_bdt=item.fixed_fee_bdt,
            cancellation_fee_bdt=item.cancellation_fee_bdt,
            priority=item.priority,
            is_active=item.is_active,
        )
        db.add(rule)
        created.append(rule)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="save_pricing_rules",
        module="flights",
        entity_type="flight_pricing_rule",
        entity_id="matrix",
        details={"rule_count": len(created)},
        request=request,
    )
    await db.commit()
    for rule in created:
        await db.refresh(rule)

    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message=f"Saved {len(created)} flight pricing rule(s)",
        data=[_serialize_rule(r) for r in created],
    )


@router.get("/disruptions", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_flight_disruptions(
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: CurrentUser = Depends(require_admin_permission("flights.view")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(FlightDisruption).order_by(FlightDisruption.created_at.desc())
    if status_filter:
        stmt = stmt.where(FlightDisruption.status == status_filter)
    rows = (await db.execute(stmt)).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message="Flight disruptions retrieved",
        data=[_serialize_disruption(d) for d in rows],
    )


@router.post("/disruptions", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_flight_disruption(
    payload: FlightDisruptionCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("flights.manage")),
    db: AsyncSession = Depends(get_db),
):
    linked_flight: Optional[Flight] = None
    if payload.flight_id:
        linked_flight = (
            await db.execute(select(Flight).where(Flight.id == payload.flight_id))
        ).scalar_one_or_none()
        if linked_flight:
            if payload.disruption_type == "cancellation":
                linked_flight.status = "cancelled"
            elif payload.disruption_type == "delay":
                linked_flight.status = "delayed"

    disruption = FlightDisruption(
        flight_id=linked_flight.id if linked_flight else payload.flight_id,
        flight_number=payload.flight_number.strip().upper(),
        airline_code=payload.airline_code.strip().upper(),
        disruption_type=payload.disruption_type,
        severity=payload.severity,
        delay_minutes=payload.delay_minutes,
        reason=payload.reason,
        affected_passengers=payload.affected_passengers,
        status="active",
    )
    db.add(disruption)
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="log_disruption",
        module="flights",
        entity_type="flight_disruption",
        entity_id=str(disruption.id),
        details={
            "flight_number": disruption.flight_number,
            "type": disruption.disruption_type,
            "severity": disruption.severity,
        },
        request=request,
    )
    await db.commit()
    await db.refresh(disruption)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Flight disruption alert logged", data=_serialize_disruption(disruption)
    )


@router.patch("/disruptions/{disruption_id}", response_model=StandardResponse[Dict[str, Any]])
async def update_flight_disruption(
    disruption_id: uuid.UUID,
    payload: FlightDisruptionUpdateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("flights.manage")),
    db: AsyncSession = Depends(get_db),
):
    disruption = (
        await db.execute(select(FlightDisruption).where(FlightDisruption.id == disruption_id))
    ).scalar_one_or_none()
    if not disruption:
        raise NotFoundError("FlightDisruption", disruption_id)

    disruption.status = payload.status
    if payload.reason is not None:
        disruption.reason = payload.reason
    if payload.delay_minutes is not None:
        disruption.delay_minutes = payload.delay_minutes
    if payload.status == "resolved":
        disruption.resolved_at = datetime.now(timezone.utc)
        if disruption.flight_id:
            flight = (
                await db.execute(select(Flight).where(Flight.id == disruption.flight_id))
            ).scalar_one_or_none()
            if flight and flight.status == "delayed":
                flight.status = "scheduled"

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="update_disruption",
        module="flights",
        entity_type="flight_disruption",
        entity_id=str(disruption.id),
        details={"status": payload.status},
        request=request,
    )
    await db.commit()
    await db.refresh(disruption)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Flight disruption updated", data=_serialize_disruption(disruption)
    )


@router.get("/pnr", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_gds_pnrs(
    search: Optional[str] = Query(None),
    pnr_status: Optional[str] = Query(None, alias="status"),
    current_user: CurrentUser = Depends(require_admin_permission("flights.view")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(FlightGdsBooking).order_by(FlightGdsBooking.created_at.desc())
    if pnr_status:
        stmt = stmt.where(FlightGdsBooking.pnr_status == pnr_status)
    rows = (await db.execute(stmt)).scalars().all()
    if search:
        q = search.strip().lower()
        rows = [
            p
            for p in rows
            if q in p.pnr_code.lower()
            or q in p.flight_number.lower()
            or q in p.airline_code.lower()
            or (p.ticket_number and q in p.ticket_number.lower())
        ]
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="GDS PNR records retrieved", data=[_serialize_pnr(p) for p in rows]
    )


@router.post("/pnr/{pnr_code}/action", response_model=StandardResponse[Dict[str, Any]])
async def execute_pnr_operation(
    pnr_code: str,
    payload: PnrActionRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("flights.manage")),
    db: AsyncSession = Depends(get_db),
):
    pnr = (
        await db.execute(select(FlightGdsBooking).where(FlightGdsBooking.pnr_code == pnr_code.upper()))
    ).scalar_one_or_none()
    if not pnr:
        raise NotFoundError("FlightGdsBooking", pnr_code)

    if payload.action == "issue":
        pnr.pnr_status = "ticketed"
        if not pnr.ticket_number:
            pnr.ticket_number = f"997-{secrets.randbelow(9000000000) + 1000000000}"
    elif payload.action == "reissue":
        pnr.pnr_status = "ticketed"
        pnr.ticket_number = f"997-{secrets.randbelow(9000000000) + 1000000000}"
    elif payload.action == "reschedule":
        if payload.new_departure_time:
            pnr.departure_time = payload.new_departure_time
        if payload.new_arrival_time:
            pnr.arrival_time = payload.new_arrival_time
        pnr.pnr_status = "confirmed"
    elif payload.action == "cancel":
        pnr.pnr_status = "cancelled"

    await write_admin_audit_log(
        db,
        actor=current_user,
        action=f"pnr_{payload.action}",
        module="flights",
        entity_type="flight_gds_booking",
        entity_id=str(pnr.id),
        details={"pnr_code": pnr.pnr_code, "ticket_number": pnr.ticket_number, "note": payload.note},
        request=request,
    )
    await db.commit()
    await db.refresh(pnr)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"PNR {pnr.pnr_code} {payload.action} completed",
        data=_serialize_pnr(pnr),
    )


# ---------------------------------------------------------------------------
# Flight Inventory CRUD
# ---------------------------------------------------------------------------

@router.get("", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_admin_flights(
    search: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    airline_code: Optional[str] = Query(None),
    current_user: CurrentUser = Depends(require_admin_permission("flights.view")),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(Flight)
        .options(
            selectinload(Flight.airline),
            selectinload(Flight.origin_airport),
            selectinload(Flight.destination_airport),
        )
        .execution_options(populate_existing=True)
        .order_by(Flight.departure_time.asc())
    )
    if status_filter:
        stmt = stmt.where(Flight.status == status_filter)
    flights = (await db.execute(stmt)).scalars().all()

    if airline_code:
        ac = airline_code.strip().upper()
        flights = [f for f in flights if f.airline and f.airline.code == ac]
    if search:
        q = search.strip().lower()
        flights = [
            f
            for f in flights
            if q in f.flight_number.lower()
            or (f.airline and (q in f.airline.name.lower() or q in f.airline.code.lower()))
            or (f.origin_airport and q in f.origin_airport.code.lower())
            or (f.destination_airport and q in f.destination_airport.code.lower())
        ]
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message=f"Retrieved {len(flights)} flight(s)",
        data=[_serialize_flight(f) for f in flights],
    )


@router.post("", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_admin_flight(
    payload: FlightCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("flights.manage")),
    db: AsyncSession = Depends(get_db),
):
    airline = (await db.execute(select(Airline).where(Airline.id == payload.airline_id))).scalar_one_or_none()
    if not airline:
        raise NotFoundError("Airline", payload.airline_id)

    origin = (
        await db.execute(select(Airport).where(Airport.id == payload.origin_airport_id))
    ).scalar_one_or_none()
    dest = (
        await db.execute(select(Airport).where(Airport.id == payload.destination_airport_id))
    ).scalar_one_or_none()
    if not origin or not dest:
        raise NotFoundError("Airport", payload.origin_airport_id if not origin else payload.destination_airport_id)

    flight = Flight(
        flight_number=payload.flight_number.strip().upper(),
        airline_id=payload.airline_id,
        origin_airport_id=payload.origin_airport_id,
        destination_airport_id=payload.destination_airport_id,
        departure_time=payload.departure_time,
        arrival_time=payload.arrival_time,
        duration_minutes=payload.duration_minutes,
        aircraft_type=payload.aircraft_type,
        base_price=payload.base_price,
        currency=payload.currency,
        baggage_allowance=payload.baggage_allowance,
        total_seats=payload.total_seats,
        available_seats=payload.available_seats if payload.available_seats is not None else payload.total_seats,
        status=payload.status,
        is_refundable=payload.is_refundable,
    )
    db.add(flight)
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="create_flight",
        module="flights",
        entity_type="flight",
        entity_id=str(flight.id),
        details={"flight_number": flight.flight_number, "route": f"{origin.code}-{dest.code}"},
        request=request,
    )
    await db.commit()
    loaded = (
        await db.execute(
            select(Flight)
            .options(
                selectinload(Flight.airline),
                selectinload(Flight.origin_airport),
                selectinload(Flight.destination_airport),
            )
            .execution_options(populate_existing=True)
            .where(Flight.id == flight.id)
        )
    ).scalar_one()
    return StandardResponse[Dict[str, Any]](
        success=True, message="Flight schedule created", data=_serialize_flight(loaded)
    )


@router.patch("/{flight_id}", response_model=StandardResponse[Dict[str, Any]])
async def update_admin_flight(
    flight_id: uuid.UUID,
    payload: FlightUpdateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("flights.manage")),
    db: AsyncSession = Depends(get_db),
):
    flight = (await db.execute(select(Flight).where(Flight.id == flight_id))).scalar_one_or_none()
    if not flight:
        raise NotFoundError("Flight", flight_id)

    updates = payload.model_dump(exclude_unset=True)
    for field, val in updates.items():
        if field == "flight_number" and val:
            val = val.strip().upper()
        setattr(flight, field, val)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="update_flight",
        module="flights",
        entity_type="flight",
        entity_id=str(flight.id),
        details={k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in updates.items()},
        request=request,
    )
    await db.commit()
    loaded = (
        await db.execute(
            select(Flight)
            .options(
                selectinload(Flight.airline),
                selectinload(Flight.origin_airport),
                selectinload(Flight.destination_airport),
            )
            .execution_options(populate_existing=True)
            .where(Flight.id == flight.id)
        )
    ).scalar_one()
    return StandardResponse[Dict[str, Any]](
        success=True, message="Flight schedule updated", data=_serialize_flight(loaded)
    )


@router.delete("/{flight_id}", response_model=StandardResponse[dict])
async def delete_admin_flight(
    flight_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("flights.manage")),
    db: AsyncSession = Depends(get_db),
):
    flight = (await db.execute(select(Flight).where(Flight.id == flight_id))).scalar_one_or_none()
    if not flight:
        raise NotFoundError("Flight", flight_id)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="delete_flight",
        module="flights",
        entity_type="flight",
        entity_id=str(flight.id),
        details={"flight_number": flight.flight_number},
        request=request,
    )
    await db.delete(flight)
    await db.commit()
    return StandardResponse[dict](success=True, message="Flight deleted", data={})
