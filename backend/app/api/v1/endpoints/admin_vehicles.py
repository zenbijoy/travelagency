"""
Platform Admin Vehicle Fleet, Drivers, Compliance, Availability, Bookings,
Pricing, Maintenance & Live Spatial/WebSocket GPS Endpoints (/api/v1/admin/vehicles/...).
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import math
import uuid
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db, require_admin_permission
from app.api.v1.endpoints.admin_portal import write_admin_audit_log
from app.core.config import settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.models.fleet import (
    FleetDriver,
    FleetVehicle,
    VehicleAvailabilitySlot,
    VehicleBooking,
    VehicleDocument,
    VehicleMaintenanceLog,
    VehiclePricingRule,
    VehicleTelemetryHistory,
)
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.websockets.connection_manager import ws_manager

router = APIRouter(prefix="/admin/vehicles", tags=["Admin Vehicles & Live Fleet"])

HUB_COORDINATES: Dict[str, tuple[float, float]] = {
    "Dhaka": (23.8103, 90.4125),
    "Chattogram": (22.3569, 91.7832),
    "Cox's Bazar": (21.4272, 92.0058),
    "Sylhet": (24.8949, 91.8687),
    "Khulna": (22.8456, 89.5403),
    "Rajshahi": (24.3745, 88.6042),
    "Rangamati": (22.7324, 92.2985),
    "Sajek": (23.3818, 92.2939),
}


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------

class DriverCreateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    phone: str = Field(..., min_length=5, max_length=40)
    email: Optional[str] = None
    nid_number: Optional[str] = None
    license_number: str = Field(..., min_length=3, max_length=80)
    license_class: str = "Professional Medium"
    license_expiry: date
    emergency_contact: Optional[str] = None
    home_city: str = "Dhaka"
    status: str = Field("active", pattern="^(active|on_trip|off_duty|suspended)$")
    notes: Optional[str] = None


class DriverUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    license_class: Optional[str] = None
    license_expiry: Optional[date] = None
    emergency_contact: Optional[str] = None
    home_city: Optional[str] = None
    status: Optional[str] = Field(None, pattern="^(active|on_trip|off_duty|suspended)$")
    notes: Optional[str] = None


class VehicleCreateRequest(BaseModel):
    driver_id: Optional[uuid.UUID] = None
    vehicle_type: str = Field(..., pattern="^(car|microbus|bus|suv|jeep|boat|motorcycle)$")
    make_model: str = Field(..., min_length=2, max_length=150)
    registration_number: str = Field(..., min_length=2, max_length=80)
    plate_number: str = Field(..., min_length=2, max_length=80)
    year: int = Field(2024, ge=1980, le=2035)
    color: Optional[str] = None
    seat_capacity: int = Field(4, ge=1, le=120)
    luggage_capacity: int = Field(2, ge=0, le=200)
    fuel_type: str = "octane"
    ac_available: bool = True
    base_daily_rate_bdt: float = Field(3500.0, ge=0)
    base_per_km_bdt: float = Field(25.0, ge=0)
    home_hub: str = "Dhaka"
    status: str = Field("available", pattern="^(available|booked|maintenance|inactive)$")
    current_lat: Optional[float] = None
    current_lng: Optional[float] = None


class VehicleUpdateRequest(BaseModel):
    driver_id: Optional[uuid.UUID] = None
    vehicle_type: Optional[str] = Field(None, pattern="^(car|microbus|bus|suv|jeep|boat|motorcycle)$")
    make_model: Optional[str] = None
    color: Optional[str] = None
    seat_capacity: Optional[int] = Field(None, ge=1, le=120)
    luggage_capacity: Optional[int] = Field(None, ge=0, le=200)
    fuel_type: Optional[str] = None
    ac_available: Optional[bool] = None
    base_daily_rate_bdt: Optional[float] = Field(None, ge=0)
    base_per_km_bdt: Optional[float] = Field(None, ge=0)
    home_hub: Optional[str] = None
    status: Optional[str] = Field(None, pattern="^(available|booked|maintenance|inactive)$")


class VehicleDocumentCreateRequest(BaseModel):
    document_type: str = Field(..., pattern="^(registration|fitness|insurance|tax_token|route_permit)$")
    document_number: str = Field(..., min_length=2, max_length=100)
    issued_date: Optional[date] = None
    expiry_date: date
    file_url: Optional[str] = None
    verification_status: str = Field("verified", pattern="^(pending|verified|expired|rejected)$")
    notes: Optional[str] = None


class VehicleAvailabilityRequest(BaseModel):
    start_at: datetime
    end_at: datetime
    status: str = Field("blocked", pattern="^(blocked|maintenance|reserved|available)$")
    reason: Optional[str] = None
    allow_override: bool = False


class VehicleBookingCreateRequest(BaseModel):
    vehicle_id: uuid.UUID
    driver_id: Optional[uuid.UUID] = None
    service_mode: str = Field(..., pattern="^(airport|city|intercity|rental)$")
    customer_name: str = Field(..., min_length=2, max_length=150)
    customer_phone: str = Field(..., min_length=5, max_length=40)
    pickup_location: str = Field(..., min_length=2, max_length=200)
    dropoff_location: Optional[str] = None
    pickup_lat: Optional[float] = None
    pickup_lng: Optional[float] = None
    dropoff_lat: Optional[float] = None
    dropoff_lng: Optional[float] = None
    pickup_at: datetime
    return_at: datetime
    total_fare_bdt: Optional[float] = Field(None, ge=0)
    notes: Optional[str] = None


class VehiclePricingRuleInput(BaseModel):
    vehicle_type: str = Field(..., pattern="^(car|microbus|bus|suv|jeep|boat|motorcycle)$")
    service_mode: str = Field(..., pattern="^(airport|city|intercity|rental)$")
    base_fare_bdt: float = Field(500.0, ge=0)
    per_km_bdt: float = Field(25.0, ge=0)
    per_hour_bdt: float = Field(300.0, ge=0)
    daily_rate_bdt: float = Field(3500.0, ge=0)
    airport_surcharge_bdt: float = Field(250.0, ge=0)
    night_multiplier: float = Field(1.15, ge=1.0, le=5.0)
    is_active: bool = True


class VehiclePricingMatrixUpdateRequest(BaseModel):
    rules: List[VehiclePricingRuleInput] = Field(..., min_length=1)


class VehicleMaintenanceCreateRequest(BaseModel):
    log_type: str = Field(..., pattern="^(service|fuel|repair|accident|downtime)$")
    title: str = Field(..., min_length=2, max_length=200)
    description: Optional[str] = None
    cost_bdt: float = Field(0.0, ge=0)
    odometer_km: Optional[int] = Field(None, ge=0)
    vendor_name: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    downtime_hours: float = Field(0.0, ge=0)
    status: str = Field("scheduled", pattern="^(scheduled|in_progress|completed)$")


class VehicleTelemetryPingRequest(BaseModel):
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    speed_kmh: float = Field(0.0, ge=0.0, le=300.0)
    heading: float = Field(0.0, ge=0.0, le=360.0)
    geofence_zone: Optional[str] = None
    sos_triggered: bool = False
    geofence_radius_km: float = Field(65.0, ge=1.0, le=1000.0)


# ---------------------------------------------------------------------------
# Helpers & Serializers
# ---------------------------------------------------------------------------

def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _doc_alert_level(expiry: date) -> str:
    today = date.today()
    if expiry < today:
        return "expired"
    if expiry <= today + timedelta(days=30):
        return "expiring_soon"
    return "valid"


def _serialize_driver(d: FleetDriver) -> Dict[str, Any]:
    return {
        "id": str(d.id),
        "full_name": d.full_name,
        "phone": d.phone,
        "email": d.email,
        "nid_number": d.nid_number,
        "license_number": d.license_number,
        "license_class": d.license_class,
        "license_expiry": d.license_expiry.isoformat(),
        "license_alert": _doc_alert_level(d.license_expiry),
        "emergency_contact": d.emergency_contact,
        "home_city": d.home_city,
        "status": d.status,
        "rating": float(d.rating or 5.0),
        "total_trips": d.total_trips,
        "notes": d.notes,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }


def _serialize_doc(doc: VehicleDocument) -> Dict[str, Any]:
    return {
        "id": str(doc.id),
        "vehicle_id": str(doc.vehicle_id),
        "document_type": doc.document_type,
        "document_number": doc.document_number,
        "issued_date": doc.issued_date.isoformat() if doc.issued_date else None,
        "expiry_date": doc.expiry_date.isoformat(),
        "alert_level": _doc_alert_level(doc.expiry_date),
        "file_url": doc.file_url,
        "verification_status": doc.verification_status,
        "notes": doc.notes,
    }


def _serialize_vehicle(v: FleetVehicle, include_docs: bool = True) -> Dict[str, Any]:
    docs = list(v.documents or []) if include_docs else []
    expired_docs = sum(1 for d in docs if _doc_alert_level(d.expiry_date) == "expired")
    expiring_docs = sum(1 for d in docs if _doc_alert_level(d.expiry_date) == "expiring_soon")
    return {
        "id": str(v.id),
        "driver_id": str(v.driver_id) if v.driver_id else None,
        "driver_name": v.driver.full_name if v.driver else None,
        "driver_phone": v.driver.phone if v.driver else None,
        "vehicle_type": v.vehicle_type,
        "make_model": v.make_model,
        "registration_number": v.registration_number,
        "plate_number": v.plate_number,
        "year": v.year,
        "color": v.color,
        "seat_capacity": v.seat_capacity,
        "luggage_capacity": v.luggage_capacity,
        "fuel_type": v.fuel_type,
        "ac_available": v.ac_available,
        "base_daily_rate_bdt": float(v.base_daily_rate_bdt or 0),
        "base_per_km_bdt": float(v.base_per_km_bdt or 0),
        "home_hub": v.home_hub,
        "status": v.status,
        "current_lat": v.current_lat,
        "current_lng": v.current_lng,
        "current_speed_kmh": v.current_speed_kmh,
        "heading": v.heading,
        "last_ping_at": v.last_ping_at.isoformat() if v.last_ping_at else None,
        "sos_active": v.sos_active,
        "geofence_alert": v.geofence_alert,
        "expired_documents_count": expired_docs,
        "expiring_documents_count": expiring_docs,
        "documents": [_serialize_doc(d) for d in docs] if include_docs else [],
        "created_at": v.created_at.isoformat() if v.created_at else None,
    }


def _serialize_booking(b: VehicleBooking) -> Dict[str, Any]:
    return {
        "id": str(b.id),
        "booking_reference": b.booking_reference,
        "vehicle_id": str(b.vehicle_id),
        "driver_id": str(b.driver_id) if b.driver_id else None,
        "service_mode": b.service_mode,
        "customer_name": b.customer_name,
        "customer_phone": b.customer_phone,
        "pickup_location": b.pickup_location,
        "dropoff_location": b.dropoff_location,
        "pickup_at": b.pickup_at.isoformat(),
        "return_at": b.return_at.isoformat(),
        "total_fare_bdt": float(b.total_fare_bdt or 0),
        "status": b.status,
        "notes": b.notes,
        "created_at": b.created_at.isoformat() if b.created_at else None,
    }


async def _find_availability_conflicts(
    db: AsyncSession, vehicle_id: uuid.UUID, start_at: datetime, end_at: datetime
) -> List[Dict[str, Any]]:
    s_utc, e_utc = _as_utc(start_at), _as_utc(end_at)
    conflicts: List[Dict[str, Any]] = []

    slots = list(
        (
            await db.execute(
                select(VehicleAvailabilitySlot).where(
                    VehicleAvailabilitySlot.vehicle_id == vehicle_id,
                    VehicleAvailabilitySlot.status.in_(["blocked", "maintenance", "reserved"]),
                )
            )
        )
        .scalars()
        .all()
    )
    for sl in slots:
        if _as_utc(sl.start_at) < e_utc and _as_utc(sl.end_at) > s_utc:
            conflicts.append({
                "source": "availability_slot",
                "id": str(sl.id),
                "status": sl.status,
                "start_at": sl.start_at.isoformat(),
                "end_at": sl.end_at.isoformat(),
                "reason": sl.reason,
            })

    bookings = list(
        (
            await db.execute(
                select(VehicleBooking).where(
                    VehicleBooking.vehicle_id == vehicle_id,
                    VehicleBooking.status.in_(["pending", "confirmed", "assigned", "in_progress"]),
                )
            )
        )
        .scalars()
        .all()
    )
    for bk in bookings:
        if _as_utc(bk.pickup_at) < e_utc and _as_utc(bk.return_at) > s_utc:
            conflicts.append({
                "source": "vehicle_booking",
                "id": str(bk.id),
                "booking_reference": bk.booking_reference,
                "status": bk.status,
                "start_at": bk.pickup_at.isoformat(),
                "end_at": bk.return_at.isoformat(),
                "reason": f"{bk.service_mode} charter for {bk.customer_name}",
            })
    return conflicts


# ---------------------------------------------------------------------------
# Drivers Endpoints (/admin/drivers alongside /admin/vehicles/drivers alias)
# ---------------------------------------------------------------------------

async def _list_drivers_impl(
    search: Optional[str], status_filter: Optional[str], db: AsyncSession
) -> List[Dict[str, Any]]:
    stmt = select(FleetDriver).order_by(FleetDriver.created_at.desc())
    if status_filter and status_filter != "all":
        stmt = stmt.where(FleetDriver.status == status_filter)
    drivers = list((await db.execute(stmt)).scalars().all())
    if search:
        q = search.strip().lower()
        drivers = [
            d for d in drivers
            if q in d.full_name.lower() or q in d.phone.lower() or q in d.license_number.lower()
        ]
    return [_serialize_driver(d) for d in drivers]


# ---------------------------------------------------------------------------
# Static / Prefix-specific Vehicle Endpoints (Declared BEFORE /{vehicle_id})
# ---------------------------------------------------------------------------

@router.get("/live-telemetry", response_model=StandardResponse[Dict[str, Any]])
async def get_live_fleet_telemetry(
    vehicle_id: Optional[uuid.UUID] = Query(None),
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.view")),
    db: AsyncSession = Depends(get_db),
):
    """Return live fleet GPS positions, geofence breach alerts, SOS flags, and recent route history."""
    vehicles = list(
        (
            await db.execute(
                select(FleetVehicle).options(selectinload(FleetVehicle.driver), selectinload(FleetVehicle.documents))
            )
        )
        .scalars()
        .all()
    )
    history_stmt = select(VehicleTelemetryHistory).order_by(VehicleTelemetryHistory.recorded_at.desc()).limit(250)
    if vehicle_id:
        history_stmt = history_stmt.where(VehicleTelemetryHistory.vehicle_id == vehicle_id)
    history_rows = list((await db.execute(history_stmt)).scalars().all())

    routes_by_vehicle: Dict[str, List[Dict[str, Any]]] = {}
    for h in reversed(history_rows):
        routes_by_vehicle.setdefault(str(h.vehicle_id), []).append({
            "latitude": h.latitude,
            "longitude": h.longitude,
            "speed_kmh": h.speed_kmh,
            "heading": h.heading,
            "geofence_zone": h.geofence_zone,
            "geofence_breached": h.geofence_breached,
            "sos_triggered": h.sos_triggered,
            "recorded_at": h.recorded_at.isoformat(),
        })

    serialized = []
    for v in vehicles:
        hub_coords = HUB_COORDINATES.get(v.home_hub, HUB_COORDINATES["Dhaka"])
        row = _serialize_vehicle(v)
        row["display_lat"] = v.current_lat if v.current_lat is not None else hub_coords[0]
        row["display_lng"] = v.current_lng if v.current_lng is not None else hub_coords[1]
        row["route_history"] = routes_by_vehicle.get(str(v.id), [])
        serialized.append(row)

    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Live fleet telemetry retrieved",
        data={
            "ws_path": "/ws/fleet/live",
            "total_vehicles": len(vehicles),
            "sos_alerts": [v for v in serialized if v["sos_active"]],
            "geofence_alerts": [v for v in serialized if v["geofence_alert"]],
            "vehicles": serialized,
        },
    )


@router.get("/bookings", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_vehicle_bookings(
    service_mode: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.view")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(VehicleBooking).order_by(VehicleBooking.pickup_at.desc())
    if service_mode and service_mode != "all":
        stmt = stmt.where(VehicleBooking.service_mode == service_mode)
    if status_filter and status_filter != "all":
        stmt = stmt.where(VehicleBooking.status == status_filter)
    rows = list((await db.execute(stmt)).scalars().all())
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message=f"Retrieved {len(rows)} vehicle booking(s)",
        data=[_serialize_booking(r) for r in rows],
    )


@router.post("/bookings", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_vehicle_booking(
    payload: VehicleBookingCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.manage")),
    db: AsyncSession = Depends(get_db),
):
    if _as_utc(payload.return_at) <= _as_utc(payload.pickup_at):
        raise BadRequestError("return_at must be after pickup_at")

    vehicle = (await db.execute(select(FleetVehicle).where(FleetVehicle.id == payload.vehicle_id))).scalar_one_or_none()
    if not vehicle:
        raise NotFoundError("FleetVehicle", payload.vehicle_id)

    conflicts = await _find_availability_conflicts(db, vehicle.id, payload.pickup_at, payload.return_at)
    if conflicts:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"message": "Vehicle schedule conflict detected", "conflicts": conflicts},
        )

    assigned_driver_id = payload.driver_id or vehicle.driver_id
    fare = payload.total_fare_bdt
    if fare is None:
        days = max(1, math.ceil((_as_utc(payload.return_at) - _as_utc(payload.pickup_at)).total_seconds() / 86400))
        fare = float(vehicle.base_daily_rate_bdt or 3500) * days

    ref = f"VEH-{uuid.uuid4().hex[:8].upper()}"
    booking = VehicleBooking(
        id=uuid.uuid4(),
        booking_reference=ref,
        vehicle_id=vehicle.id,
        driver_id=assigned_driver_id,
        service_mode=payload.service_mode,
        customer_name=payload.customer_name,
        customer_phone=payload.customer_phone,
        pickup_location=payload.pickup_location,
        dropoff_location=payload.dropoff_location,
        pickup_lat=payload.pickup_lat,
        pickup_lng=payload.pickup_lng,
        dropoff_lat=payload.dropoff_lat,
        dropoff_lng=payload.dropoff_lng,
        pickup_at=payload.pickup_at,
        return_at=payload.return_at,
        total_fare_bdt=Decimal(str(fare)),
        status="assigned" if assigned_driver_id else "confirmed",
        notes=payload.notes,
    )
    db.add(booking)
    await db.flush()

    db.add(
        VehicleAvailabilitySlot(
            id=uuid.uuid4(),
            vehicle_id=vehicle.id,
            start_at=payload.pickup_at,
            end_at=payload.return_at,
            status="reserved",
            booking_id=booking.id,
            reason=f"Booking {ref} ({payload.service_mode})",
        )
    )
    if vehicle.status == "available":
        vehicle.status = "booked"

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="VEHICLE_BOOKING_CREATED",
        module="VEHICLE",
        entity_type="VehicleBooking",
        entity_id=str(booking.id),
        details={"reference": ref, "vehicle_id": str(vehicle.id), "service_mode": payload.service_mode},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](success=True, message=f"Vehicle booking {ref} created", data=_serialize_booking(booking))


@router.get("/pricing", response_model=StandardResponse[List[Dict[str, Any]]])
async def get_vehicle_pricing_matrix(
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.view")),
    db: AsyncSession = Depends(get_db),
):
    rows = list((await db.execute(select(VehiclePricingRule).order_by(VehiclePricingRule.vehicle_type, VehiclePricingRule.service_mode))).scalars().all())
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message=f"Loaded {len(rows)} vehicle pricing rule(s)",
        data=[
            {
                "id": str(r.id),
                "vehicle_type": r.vehicle_type,
                "service_mode": r.service_mode,
                "base_fare_bdt": float(r.base_fare_bdt),
                "per_km_bdt": float(r.per_km_bdt),
                "per_hour_bdt": float(r.per_hour_bdt),
                "daily_rate_bdt": float(r.daily_rate_bdt),
                "airport_surcharge_bdt": float(r.airport_surcharge_bdt),
                "night_multiplier": float(r.night_multiplier),
                "is_active": r.is_active,
            }
            for r in rows
        ],
    )


@router.put("/pricing", response_model=StandardResponse[List[Dict[str, Any]]])
async def update_vehicle_pricing_matrix(
    payload: VehiclePricingMatrixUpdateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.manage")),
    db: AsyncSession = Depends(get_db),
):
    updated_rows = []
    for item in payload.rules:
        existing = (
            await db.execute(
                select(VehiclePricingRule).where(
                    VehiclePricingRule.vehicle_type == item.vehicle_type,
                    VehiclePricingRule.service_mode == item.service_mode,
                )
            )
        ).scalar_one_or_none()
        if existing:
            existing.base_fare_bdt = Decimal(str(item.base_fare_bdt))
            existing.per_km_bdt = Decimal(str(item.per_km_bdt))
            existing.per_hour_bdt = Decimal(str(item.per_hour_bdt))
            existing.daily_rate_bdt = Decimal(str(item.daily_rate_bdt))
            existing.airport_surcharge_bdt = Decimal(str(item.airport_surcharge_bdt))
            existing.night_multiplier = Decimal(str(item.night_multiplier))
            existing.is_active = item.is_active
            rec = existing
        else:
            rec = VehiclePricingRule(
                id=uuid.uuid4(),
                vehicle_type=item.vehicle_type,
                service_mode=item.service_mode,
                base_fare_bdt=Decimal(str(item.base_fare_bdt)),
                per_km_bdt=Decimal(str(item.per_km_bdt)),
                per_hour_bdt=Decimal(str(item.per_hour_bdt)),
                daily_rate_bdt=Decimal(str(item.daily_rate_bdt)),
                airport_surcharge_bdt=Decimal(str(item.airport_surcharge_bdt)),
                night_multiplier=Decimal(str(item.night_multiplier)),
                is_active=item.is_active,
            )
            db.add(rec)
        await db.flush()
        updated_rows.append(rec)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="VEHICLE_PRICING_MATRIX_UPDATED",
        module="VEHICLE",
        entity_type="VehiclePricingRule",
        entity_id="matrix",
        details={"rules_updated": len(updated_rows)},
        request=request,
    )
    await db.commit()
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message=f"Updated {len(updated_rows)} pricing rule(s)",
        data=[
            {
                "id": str(r.id),
                "vehicle_type": r.vehicle_type,
                "service_mode": r.service_mode,
                "base_fare_bdt": float(r.base_fare_bdt),
                "per_km_bdt": float(r.per_km_bdt),
                "per_hour_bdt": float(r.per_hour_bdt),
                "daily_rate_bdt": float(r.daily_rate_bdt),
                "airport_surcharge_bdt": float(r.airport_surcharge_bdt),
                "night_multiplier": float(r.night_multiplier),
                "is_active": r.is_active,
            }
            for r in updated_rows
        ],
    )


# ---------------------------------------------------------------------------
# Vehicle CRUD & Sub-Resources
# ---------------------------------------------------------------------------

@router.get("", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_admin_vehicles(
    vehicle_type: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.view")),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(FleetVehicle)
        .options(selectinload(FleetVehicle.driver), selectinload(FleetVehicle.documents))
        .order_by(FleetVehicle.created_at.desc())
    )
    if vehicle_type and vehicle_type != "all":
        stmt = stmt.where(FleetVehicle.vehicle_type == vehicle_type)
    if status_filter and status_filter != "all":
        stmt = stmt.where(FleetVehicle.status == status_filter)
    vehicles = list((await db.execute(stmt)).scalars().all())
    if search:
        q = search.strip().lower()
        vehicles = [
            v for v in vehicles
            if q in v.make_model.lower()
            or q in v.plate_number.lower()
            or q in v.registration_number.lower()
            or q in v.home_hub.lower()
        ]
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message=f"Retrieved {len(vehicles)} vehicle(s)",
        data=[_serialize_vehicle(v) for v in vehicles],
    )


@router.post("", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_admin_vehicle(
    payload: VehicleCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.manage")),
    db: AsyncSession = Depends(get_db),
):
    hub_coords = HUB_COORDINATES.get(payload.home_hub, HUB_COORDINATES["Dhaka"])
    vehicle = FleetVehicle(
        id=uuid.uuid4(),
        driver_id=payload.driver_id,
        vehicle_type=payload.vehicle_type,
        make_model=payload.make_model,
        registration_number=payload.registration_number,
        plate_number=payload.plate_number,
        year=payload.year,
        color=payload.color,
        seat_capacity=payload.seat_capacity,
        luggage_capacity=payload.luggage_capacity,
        fuel_type=payload.fuel_type,
        ac_available=payload.ac_available,
        base_daily_rate_bdt=Decimal(str(payload.base_daily_rate_bdt)),
        base_per_km_bdt=Decimal(str(payload.base_per_km_bdt)),
        home_hub=payload.home_hub,
        status=payload.status,
        current_lat=payload.current_lat if payload.current_lat is not None else hub_coords[0],
        current_lng=payload.current_lng if payload.current_lng is not None else hub_coords[1],
    )
    db.add(vehicle)
    await db.flush()
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="VEHICLE_CREATED",
        module="VEHICLE",
        entity_type="FleetVehicle",
        entity_id=str(vehicle.id),
        details={"plate": vehicle.plate_number, "type": vehicle.vehicle_type, "capacity": vehicle.seat_capacity},
        request=request,
    )
    await db.commit()
    loaded = (
        await db.execute(
            select(FleetVehicle)
            .options(selectinload(FleetVehicle.driver), selectinload(FleetVehicle.documents))
            .where(FleetVehicle.id == vehicle.id)
        )
    ).scalar_one()
    return StandardResponse[Dict[str, Any]](success=True, message="Vehicle added to fleet", data=_serialize_vehicle(loaded))


@router.patch("/{vehicle_id}", response_model=StandardResponse[Dict[str, Any]])
async def update_admin_vehicle(
    vehicle_id: uuid.UUID,
    payload: VehicleUpdateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.manage")),
    db: AsyncSession = Depends(get_db),
):
    vehicle = (
        await db.execute(
            select(FleetVehicle)
            .options(selectinload(FleetVehicle.driver), selectinload(FleetVehicle.documents))
            .where(FleetVehicle.id == vehicle_id)
        )
    ).scalar_one_or_none()
    if not vehicle:
        raise NotFoundError("FleetVehicle", vehicle_id)

    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        if k in ("base_daily_rate_bdt", "base_per_km_bdt") and v is not None:
            v = Decimal(str(v))
        setattr(vehicle, k, v)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="VEHICLE_UPDATED",
        module="VEHICLE",
        entity_type="FleetVehicle",
        entity_id=str(vehicle.id),
        details={"updated_fields": list(data.keys())},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](success=True, message="Vehicle updated", data=_serialize_vehicle(vehicle))


@router.delete("/{vehicle_id}", response_model=StandardResponse[Dict[str, Any]])
async def delete_admin_vehicle(
    vehicle_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.manage")),
    db: AsyncSession = Depends(get_db),
):
    vehicle = (await db.execute(select(FleetVehicle).where(FleetVehicle.id == vehicle_id))).scalar_one_or_none()
    if not vehicle:
        raise NotFoundError("FleetVehicle", vehicle_id)
    plate = vehicle.plate_number
    await db.delete(vehicle)
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="VEHICLE_DELETED",
        module="VEHICLE",
        entity_type="FleetVehicle",
        entity_id=str(vehicle_id),
        details={"plate": plate},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](success=True, message=f"Vehicle '{plate}' removed", data={"id": str(vehicle_id)})


@router.get("/{vehicle_id}/documents", response_model=StandardResponse[Dict[str, Any]])
async def list_vehicle_documents(
    vehicle_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.view")),
    db: AsyncSession = Depends(get_db),
):
    vehicle = (await db.execute(select(FleetVehicle).where(FleetVehicle.id == vehicle_id))).scalar_one_or_none()
    if not vehicle:
        raise NotFoundError("FleetVehicle", vehicle_id)
    docs = list(
        (await db.execute(select(VehicleDocument).where(VehicleDocument.vehicle_id == vehicle_id).order_by(VehicleDocument.expiry_date.asc())))
        .scalars()
        .all()
    )
    serialized = [_serialize_doc(d) for d in docs]
    alerts = [d for d in serialized if d["alert_level"] in ("expired", "expiring_soon")]
    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"Retrieved {len(docs)} document(s) ({len(alerts)} expiry alerts)",
        data={"vehicle_id": str(vehicle_id), "documents": serialized, "expiry_alerts": alerts},
    )


@router.post("/{vehicle_id}/documents", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def add_vehicle_document(
    vehicle_id: uuid.UUID,
    payload: VehicleDocumentCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.manage")),
    db: AsyncSession = Depends(get_db),
):
    vehicle = (await db.execute(select(FleetVehicle).where(FleetVehicle.id == vehicle_id))).scalar_one_or_none()
    if not vehicle:
        raise NotFoundError("FleetVehicle", vehicle_id)

    doc = VehicleDocument(
        id=uuid.uuid4(),
        vehicle_id=vehicle.id,
        document_type=payload.document_type,
        document_number=payload.document_number,
        issued_date=payload.issued_date,
        expiry_date=payload.expiry_date,
        file_url=payload.file_url,
        verification_status=payload.verification_status,
        notes=payload.notes,
    )
    db.add(doc)
    await db.flush()
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="VEHICLE_DOCUMENT_ADDED",
        module="VEHICLE",
        entity_type="VehicleDocument",
        entity_id=str(doc.id),
        details={"vehicle_id": str(vehicle_id), "document_type": doc.document_type, "expiry_date": doc.expiry_date.isoformat()},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](success=True, message="Vehicle compliance document added", data=_serialize_doc(doc))


@router.get("/{vehicle_id}/availability", response_model=StandardResponse[Dict[str, Any]])
async def get_vehicle_availability(
    vehicle_id: uuid.UUID,
    start_at: Optional[datetime] = Query(None),
    end_at: Optional[datetime] = Query(None),
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.view")),
    db: AsyncSession = Depends(get_db),
):
    vehicle = (await db.execute(select(FleetVehicle).where(FleetVehicle.id == vehicle_id))).scalar_one_or_none()
    if not vehicle:
        raise NotFoundError("FleetVehicle", vehicle_id)

    slots = list(
        (await db.execute(select(VehicleAvailabilitySlot).where(VehicleAvailabilitySlot.vehicle_id == vehicle_id).order_by(VehicleAvailabilitySlot.start_at.asc())))
        .scalars()
        .all()
    )
    conflicts = (
        await _find_availability_conflicts(db, vehicle_id, start_at, end_at)
        if start_at and end_at
        else []
    )
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Availability & conflict check loaded",
        data={
            "vehicle_id": str(vehicle_id),
            "vehicle_status": vehicle.status,
            "is_available": len(conflicts) == 0 and vehicle.status == "available",
            "conflicts": conflicts,
            "slots": [
                {
                    "id": str(s.id),
                    "start_at": s.start_at.isoformat(),
                    "end_at": s.end_at.isoformat(),
                    "status": s.status,
                    "booking_id": str(s.booking_id) if s.booking_id else None,
                    "reason": s.reason,
                }
                for s in slots
            ],
        },
    )


@router.put("/{vehicle_id}/availability", response_model=StandardResponse[Dict[str, Any]])
async def set_vehicle_availability(
    vehicle_id: uuid.UUID,
    payload: VehicleAvailabilityRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.manage")),
    db: AsyncSession = Depends(get_db),
):
    if _as_utc(payload.end_at) <= _as_utc(payload.start_at):
        raise BadRequestError("end_at must be after start_at")

    vehicle = (await db.execute(select(FleetVehicle).where(FleetVehicle.id == vehicle_id))).scalar_one_or_none()
    if not vehicle:
        raise NotFoundError("FleetVehicle", vehicle_id)

    conflicts = await _find_availability_conflicts(db, vehicle_id, payload.start_at, payload.end_at)
    if conflicts and not payload.allow_override and payload.status != "available":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"message": "Availability slot conflicts with existing bookings/blocks", "conflicts": conflicts},
        )

    slot = VehicleAvailabilitySlot(
        id=uuid.uuid4(),
        vehicle_id=vehicle.id,
        start_at=payload.start_at,
        end_at=payload.end_at,
        status=payload.status,
        reason=payload.reason,
    )
    db.add(slot)
    await db.flush()
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="VEHICLE_AVAILABILITY_UPDATED",
        module="VEHICLE",
        entity_type="VehicleAvailabilitySlot",
        entity_id=str(slot.id),
        details={"vehicle_id": str(vehicle_id), "status": payload.status, "override": payload.allow_override},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Vehicle availability slot saved",
        data={
            "id": str(slot.id),
            "vehicle_id": str(vehicle.id),
            "start_at": slot.start_at.isoformat(),
            "end_at": slot.end_at.isoformat(),
            "status": slot.status,
            "reason": slot.reason,
            "conflicts_detected": conflicts,
        },
    )


@router.get("/{vehicle_id}/maintenance", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_vehicle_maintenance(
    vehicle_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.view")),
    db: AsyncSession = Depends(get_db),
):
    vehicle = (await db.execute(select(FleetVehicle).where(FleetVehicle.id == vehicle_id))).scalar_one_or_none()
    if not vehicle:
        raise NotFoundError("FleetVehicle", vehicle_id)
    logs = list(
        (await db.execute(select(VehicleMaintenanceLog).where(VehicleMaintenanceLog.vehicle_id == vehicle_id).order_by(VehicleMaintenanceLog.started_at.desc())))
        .scalars()
        .all()
    )
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message=f"Retrieved {len(logs)} maintenance record(s)",
        data=[
            {
                "id": str(m.id),
                "vehicle_id": str(m.vehicle_id),
                "log_type": m.log_type,
                "title": m.title,
                "description": m.description,
                "cost_bdt": float(m.cost_bdt or 0),
                "odometer_km": m.odometer_km,
                "vendor_name": m.vendor_name,
                "started_at": m.started_at.isoformat(),
                "completed_at": m.completed_at.isoformat() if m.completed_at else None,
                "downtime_hours": float(m.downtime_hours or 0),
                "status": m.status,
            }
            for m in logs
        ],
    )


@router.post("/{vehicle_id}/maintenance", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_vehicle_maintenance(
    vehicle_id: uuid.UUID,
    payload: VehicleMaintenanceCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.manage")),
    db: AsyncSession = Depends(get_db),
):
    vehicle = (await db.execute(select(FleetVehicle).where(FleetVehicle.id == vehicle_id))).scalar_one_or_none()
    if not vehicle:
        raise NotFoundError("FleetVehicle", vehicle_id)

    rec = VehicleMaintenanceLog(
        id=uuid.uuid4(),
        vehicle_id=vehicle.id,
        log_type=payload.log_type,
        title=payload.title,
        description=payload.description,
        cost_bdt=Decimal(str(payload.cost_bdt)),
        odometer_km=payload.odometer_km,
        vendor_name=payload.vendor_name,
        started_at=payload.started_at or datetime.now(timezone.utc),
        completed_at=payload.completed_at,
        downtime_hours=Decimal(str(payload.downtime_hours)),
        status=payload.status,
    )
    db.add(rec)
    if payload.log_type in ("repair", "accident", "downtime") and payload.status == "in_progress":
        vehicle.status = "maintenance"
    elif payload.status == "completed" and vehicle.status == "maintenance":
        vehicle.status = "available"

    await db.flush()
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="VEHICLE_MAINTENANCE_LOGGED",
        module="VEHICLE",
        entity_type="VehicleMaintenanceLog",
        entity_id=str(rec.id),
        details={"vehicle_id": str(vehicle_id), "log_type": rec.log_type, "cost_bdt": payload.cost_bdt},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Maintenance record logged",
        data={
            "id": str(rec.id),
            "vehicle_id": str(rec.vehicle_id),
            "log_type": rec.log_type,
            "title": rec.title,
            "cost_bdt": float(rec.cost_bdt),
            "downtime_hours": float(rec.downtime_hours),
            "status": rec.status,
            "vehicle_status": vehicle.status,
        },
    )


@router.post("/{vehicle_id}/telemetry", response_model=StandardResponse[Dict[str, Any]])
async def record_vehicle_telemetry_ping(
    vehicle_id: uuid.UUID,
    payload: VehicleTelemetryPingRequest,
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Ingest live GPS ping, evaluate hub geofence + SOS state, broadcast via /ws/fleet/live, and optionally relay to spatial-engine."""
    vehicle = (await db.execute(select(FleetVehicle).where(FleetVehicle.id == vehicle_id))).scalar_one_or_none()
    if not vehicle:
        raise NotFoundError("FleetVehicle", vehicle_id)

    hub_lat, hub_lng = HUB_COORDINATES.get(vehicle.home_hub, HUB_COORDINATES["Dhaka"])
    dist_km = _haversine_km(hub_lat, hub_lng, payload.latitude, payload.longitude)
    geofence_breached = dist_km > payload.geofence_radius_km
    now = datetime.now(timezone.utc)

    vehicle.current_lat = payload.latitude
    vehicle.current_lng = payload.longitude
    vehicle.current_speed_kmh = payload.speed_kmh
    vehicle.heading = payload.heading
    vehicle.last_ping_at = now
    vehicle.sos_active = payload.sos_triggered
    vehicle.geofence_alert = geofence_breached

    hist = VehicleTelemetryHistory(
        id=uuid.uuid4(),
        vehicle_id=vehicle.id,
        latitude=payload.latitude,
        longitude=payload.longitude,
        speed_kmh=payload.speed_kmh,
        heading=payload.heading,
        geofence_zone=payload.geofence_zone or f"{vehicle.home_hub} ({round(dist_km, 1)} km)",
        geofence_breached=geofence_breached,
        sos_triggered=payload.sos_triggered,
        recorded_at=now,
    )
    db.add(hist)
    await db.commit()

    event_payload = {
        "type": "sos_alert" if payload.sos_triggered else ("geofence_alert" if geofence_breached else "fleet_ping"),
        "vehicle_id": str(vehicle.id),
        "plate_number": vehicle.plate_number,
        "make_model": vehicle.make_model,
        "latitude": payload.latitude,
        "longitude": payload.longitude,
        "speed_kmh": payload.speed_kmh,
        "heading": payload.heading,
        "geofence_alert": geofence_breached,
        "sos_active": payload.sos_triggered,
        "geofence_zone": hist.geofence_zone,
        "distance_from_hub_km": round(dist_km, 2),
        "server_time": now.isoformat(),
    }
    await ws_manager.broadcast_to_channel("fleet:live", event_payload)

    # Best-effort relay to spatial-engine Spatial BFF (/v1/fleet/ping) if configured
    spatial_url = getattr(settings, "SPATIAL_BFF_URL", None)
    if spatial_url:
        try:
            async with httpx.AsyncClient(timeout=1.5) as client_http:
                await client_http.post(
                    f"{spatial_url.rstrip('/')}/v1/fleet/ping",
                    json={
                        "driver_id": str(vehicle.driver_id or vehicle.id),
                        "lat": payload.latitude,
                        "lng": payload.longitude,
                        "speed": payload.speed_kmh,
                        "bearing": payload.heading,
                    },
                )
        except Exception:
            pass

    return StandardResponse[Dict[str, Any]](success=True, message="Telemetry ping recorded & broadcast", data=event_payload)


# Separate Drivers Router for /api/v1/admin/drivers
drivers_router = APIRouter(prefix="/admin/drivers", tags=["Admin Drivers Management"])


@drivers_router.get("", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_admin_drivers(
    search: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.view")),
    db: AsyncSession = Depends(get_db),
):
    rows = await _list_drivers_impl(search, status_filter, db)
    return StandardResponse[List[Dict[str, Any]]](success=True, message=f"Retrieved {len(rows)} driver(s)", data=rows)


@drivers_router.post("", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_admin_driver(
    payload: DriverCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.manage")),
    db: AsyncSession = Depends(get_db),
):
    driver = FleetDriver(id=uuid.uuid4(), **payload.model_dump())
    db.add(driver)
    await db.flush()
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="DRIVER_CREATED",
        module="VEHICLE",
        entity_type="FleetDriver",
        entity_id=str(driver.id),
        details={"full_name": driver.full_name, "license_number": driver.license_number},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](success=True, message="Driver onboarded", data=_serialize_driver(driver))


@drivers_router.patch("/{driver_id}", response_model=StandardResponse[Dict[str, Any]])
async def update_admin_driver(
    driver_id: uuid.UUID,
    payload: DriverUpdateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("vehicles.manage")),
    db: AsyncSession = Depends(get_db),
):
    driver = (await db.execute(select(FleetDriver).where(FleetDriver.id == driver_id))).scalar_one_or_none()
    if not driver:
        raise NotFoundError("FleetDriver", driver_id)
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(driver, k, v)
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="DRIVER_UPDATED",
        module="VEHICLE",
        entity_type="FleetDriver",
        entity_id=str(driver.id),
        details={"updated_fields": list(data.keys())},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](success=True, message="Driver updated", data=_serialize_driver(driver))
