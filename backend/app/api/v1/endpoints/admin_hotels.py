"""Administrative hotel catalog, inventory, pricing, policy, and reservation APIs."""

import re
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db, require_admin_permission
from app.api.v1.endpoints.admin_portal import write_admin_audit_log
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models.booking import Booking, BookingEvent, BookingItem, BookingQuote
from app.models.hotel import Hotel, HotelRoom, HotelRoomAvailability
from app.models.hotel_channel_manager import HotelAiPricingRule
from app.models.hotel_pms import HotelRateRule, HotelRoomUnit
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services.booking_pdf_service import build_booking_voucher_pdf

router = APIRouter(prefix="/admin/hotels", tags=["Admin Hotel Management"])

PRICING_CATEGORIES = {
    "weekend": "long_weekend",
    "seasonal": "seasonal",
    "holiday": "custom",
    "dynamic": "occupancy_demand",
}
AI_PRICING_TYPES = {
    "long_weekend": "weekend",
    "seasonal": "seasonal",
    "eid_holiday": "holiday",
    "puja_holiday": "holiday",
    "pohela_boishakh": "holiday",
    "custom": "holiday",
    "occupancy_demand": "dynamic",
    "last_minute": "dynamic",
}


class HotelCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    city: str = Field(..., min_length=1, max_length=120)
    country: str = Field("Bangladesh", min_length=1, max_length=100)
    description: Optional[str] = None
    address: Optional[str] = None
    postal_code: Optional[str] = None
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    star_rating: int = Field(3, ge=1, le=5)
    hero_image: Optional[str] = None
    images: List[str] = Field(default_factory=list, max_length=50)
    videos: List[str] = Field(default_factory=list, max_length=20)
    amenities: List[str] = Field(default_factory=list, max_length=100)
    check_in_time: str = Field("14:00", pattern=r"^\d{2}:\d{2}$")
    check_out_time: str = Field("12:00", pattern=r"^\d{2}:\d{2}$")
    policies: Dict[str, Any] = Field(default_factory=dict)
    slug: Optional[str] = Field(None, max_length=200)


class HotelUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=200)
    city: Optional[str] = Field(None, min_length=1, max_length=120)
    country: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    address: Optional[str] = None
    postal_code: Optional[str] = None
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    star_rating: Optional[int] = Field(None, ge=1, le=5)
    hero_image: Optional[str] = None
    images: Optional[List[str]] = Field(None, max_length=50)
    videos: Optional[List[str]] = Field(None, max_length=20)
    amenities: Optional[List[str]] = Field(None, max_length=100)
    check_in_time: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")
    check_out_time: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")
    slug: Optional[str] = Field(None, max_length=200)


class RoomCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    room_type: Literal["standard", "deluxe", "suite"] = "standard"
    description: Optional[str] = None
    max_occupancy: int = Field(2, ge=1, le=20)
    bed_type: str = Field("Queen", max_length=60)
    size_sqm: Optional[int] = Field(None, ge=1, le=1000)
    base_price_per_night: Decimal = Field(..., gt=0, max_digits=12, decimal_places=2)
    currency: str = Field("BDT", min_length=3, max_length=3)
    images: List[str] = Field(default_factory=list, max_length=30)
    amenities: List[str] = Field(default_factory=list, max_length=100)
    inventory_count: int = Field(1, ge=0, le=500)
    inventory_start: date = Field(default_factory=date.today)
    inventory_end: Optional[date] = None

    @model_validator(mode="after")
    def validate_inventory_window(self):
        if self.inventory_end is not None:
            if self.inventory_end < self.inventory_start:
                raise ValueError("inventory_end must not precede inventory_start")
            if (self.inventory_end - self.inventory_start).days > 365:
                raise ValueError("inventory window cannot exceed 366 dates")
        return self


class RoomUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=120)
    room_type: Optional[Literal["standard", "deluxe", "suite"]] = None
    description: Optional[str] = None
    max_occupancy: Optional[int] = Field(None, ge=1, le=20)
    bed_type: Optional[str] = Field(None, max_length=60)
    size_sqm: Optional[int] = Field(None, ge=1, le=1000)
    base_price_per_night: Optional[Decimal] = Field(None, gt=0, max_digits=12, decimal_places=2)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    images: Optional[List[str]] = Field(None, max_length=30)
    amenities: Optional[List[str]] = Field(None, max_length=100)
    is_available: Optional[bool] = None


class InventoryDateUpdate(BaseModel):
    available_date: date
    available_count: int = Field(..., ge=0, le=500)
    status: Literal["available", "blocked", "maintenance"] = "available"
    price_modifier: Decimal = Field(Decimal("1.0"), ge=0.1, le=10, max_digits=5, decimal_places=2)


class InventoryUpdate(BaseModel):
    dates: List[InventoryDateUpdate] = Field(..., min_length=1, max_length=366)

    @model_validator(mode="after")
    def require_unique_dates(self):
        if len({item.available_date for item in self.dates}) != len(self.dates):
            raise ValueError("Inventory dates must be unique")
        return self


class PricingRuleInput(BaseModel):
    rule_name: str = Field(..., min_length=2, max_length=120)
    rule_type: Literal["weekend", "seasonal", "holiday", "dynamic"]
    multiplier: Decimal = Field(Decimal("1.0"), ge=0.5, le=3.0, max_digits=5, decimal_places=3)
    flat_adjustment_bdt: Decimal = Field(Decimal("0"), ge=-1000000, le=1000000)
    room_type_id: Optional[uuid.UUID] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    days_of_week: List[int] = Field(default_factory=list, max_length=7)
    is_active: bool = True

    @model_validator(mode="after")
    def validate_rule_window(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must not precede start_date")
        if any(day < 0 or day > 6 for day in self.days_of_week):
            raise ValueError("days_of_week values must be between 0 and 6")
        return self


class PricingUpdate(BaseModel):
    rules: List[PricingRuleInput] = Field(default_factory=list, max_length=200)


class PolicyUpdate(BaseModel):
    policies: Dict[str, Any]


class ReservationAction(BaseModel):
    action: Literal["check_in", "check_out", "no_show"]
    note: Optional[str] = Field(None, max_length=1000)


def _hotel_slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    if not slug:
        raise BadRequestError("Hotel slug must contain at least one letter or number")
    return slug[:200]


def _hotel_payload(hotel: Hotel) -> Dict[str, Any]:
    policies = dict(hotel.policies or {})
    return {
        "id": str(hotel.id),
        "name": hotel.name,
        "slug": hotel.slug,
        "description": hotel.description,
        "address": hotel.address,
        "city": hotel.city,
        "country": hotel.country,
        "postal_code": hotel.postal_code,
        "latitude": float(hotel.latitude) if hotel.latitude is not None else None,
        "longitude": float(hotel.longitude) if hotel.longitude is not None else None,
        "star_rating": hotel.star_rating,
        "review_score": float(hotel.review_score or 0),
        "review_count": hotel.review_count,
        "hero_image": hotel.hero_image,
        "images": hotel.images or [],
        "videos": policies.get("videos", []),
        "amenities": hotel.amenities or [],
        "check_in_time": hotel.check_in_time,
        "check_out_time": hotel.check_out_time,
        "policies": policies,
        "is_featured": hotel.is_featured,
        "is_active": hotel.is_active,
        "created_at": hotel.created_at,
        "updated_at": hotel.updated_at,
    }


async def _get_hotel(db: AsyncSession, hotel_id: uuid.UUID) -> Hotel:
    hotel = await db.get(Hotel, hotel_id)
    if not hotel:
        raise NotFoundError("Hotel", hotel_id)
    return hotel


async def _get_room(db: AsyncSession, hotel_id: uuid.UUID, room_id: uuid.UUID) -> HotelRoom:
    room = await db.get(HotelRoom, room_id)
    if not room or room.hotel_id != hotel_id:
        raise NotFoundError("HotelRoom", room_id)
    return room


@router.post("", response_model=StandardResponse[dict], status_code=status.HTTP_201_CREATED)
async def create_admin_hotel(
    payload: HotelCreate,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("hotels.manage")),
    db: AsyncSession = Depends(get_db),
):
    slug = _hotel_slug(payload.slug or payload.name)
    if (await db.execute(select(Hotel.id).where(Hotel.slug == slug))).scalar_one_or_none():
        raise ConflictError("A hotel with this slug already exists")
    policies = dict(payload.policies)
    policies["videos"] = payload.videos
    hotel = Hotel(
        **payload.model_dump(exclude={"slug", "videos", "policies"}),
        slug=slug,
        policies=policies,
    )
    db.add(hotel)
    await db.flush()
    await write_admin_audit_log(
        db, actor=current_user, action="HOTEL_CREATED", module="HOTEL",
        entity_type="Hotel", entity_id=str(hotel.id),
        details={"name": hotel.name, "city": hotel.city}, request=request,
    )
    await db.commit()
    await db.refresh(hotel)
    return StandardResponse(data=_hotel_payload(hotel), message="Hotel created")


@router.get("/{hotel_id}", response_model=StandardResponse[dict])
async def get_admin_hotel(
    hotel_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("hotels.view")),
    db: AsyncSession = Depends(get_db),
):
    hotel = await _get_hotel(db, hotel_id)
    return StandardResponse(data=_hotel_payload(hotel))


@router.patch("/{hotel_id}", response_model=StandardResponse[dict])
async def update_admin_hotel(
    hotel_id: uuid.UUID,
    payload: HotelUpdate,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("hotels.manage")),
    db: AsyncSession = Depends(get_db),
):
    hotel = await _get_hotel(db, hotel_id)
    values = payload.model_dump(exclude_unset=True)
    policies = dict(hotel.policies or {})
    if "videos" in values:
        policies["videos"] = values.pop("videos")
    if "slug" in values and values["slug"] is not None:
        values["slug"] = _hotel_slug(values["slug"])
        duplicate = (
            await db.execute(select(Hotel.id).where(Hotel.slug == values["slug"], Hotel.id != hotel_id))
        ).scalar_one_or_none()
        if duplicate:
            raise ConflictError("A hotel with this slug already exists")
    for key, value in values.items():
        setattr(hotel, key, value)
    hotel.policies = policies
    await write_admin_audit_log(
        db, actor=current_user, action="HOTEL_UPDATED", module="HOTEL",
        entity_type="Hotel", entity_id=str(hotel.id),
        details={"fields": sorted(values)}, request=request,
    )
    await db.commit()
    await db.refresh(hotel)
    return StandardResponse(data=_hotel_payload(hotel), message="Hotel updated")


@router.delete("/{hotel_id}", response_model=StandardResponse[dict])
async def archive_admin_hotel(
    hotel_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("hotels.manage")),
    db: AsyncSession = Depends(get_db),
):
    hotel = await _get_hotel(db, hotel_id)
    hotel.is_active = False
    await write_admin_audit_log(
        db, actor=current_user, action="HOTEL_ARCHIVED", module="HOTEL",
        entity_type="Hotel", entity_id=str(hotel.id),
        details={"name": hotel.name}, request=request,
    )
    await db.commit()
    return StandardResponse(data={"id": str(hotel.id), "is_active": False}, message="Hotel archived")


@router.get("/{hotel_id}/rooms", response_model=StandardResponse[list])
async def list_admin_hotel_rooms(
    hotel_id: uuid.UUID,
    from_date: date = Query(default_factory=date.today),
    to_date: Optional[date] = None,
    current_user: CurrentUser = Depends(require_admin_permission("hotels.view")),
    db: AsyncSession = Depends(get_db),
):
    await _get_hotel(db, hotel_id)
    end_date = to_date or from_date + timedelta(days=30)
    if end_date < from_date or (end_date - from_date).days > 366:
        raise BadRequestError("Inventory date range must be between 0 and 366 days")
    rooms = list((await db.execute(
        select(HotelRoom).where(HotelRoom.hotel_id == hotel_id).order_by(HotelRoom.name)
    )).scalars().all())
    room_ids = [room.id for room in rooms]
    units = list((await db.execute(
        select(HotelRoomUnit).where(HotelRoomUnit.hotel_id == hotel_id, HotelRoomUnit.is_active.is_(True))
    )).scalars().all()) if room_ids else []
    inventory = list((await db.execute(
        select(HotelRoomAvailability).where(
            HotelRoomAvailability.room_id.in_(room_ids),
            HotelRoomAvailability.available_date >= from_date,
            HotelRoomAvailability.available_date <= end_date,
        ).order_by(HotelRoomAvailability.available_date)
    )).scalars().all()) if room_ids else []
    unit_counts: Dict[uuid.UUID, int] = {}
    for unit in units:
        unit_counts[unit.room_type_id] = unit_counts.get(unit.room_type_id, 0) + 1
    inventory_by_room: Dict[uuid.UUID, list] = {}
    for row in inventory:
        inventory_by_room.setdefault(row.room_id, []).append({
            "date": row.available_date,
            "available_count": row.available_count,
            "status": row.block_type if row.is_blocked else "available",
            "price_modifier": float(row.price_modifier or 1),
        })
    return StandardResponse(data=[
        {
            "id": str(room.id),
            "hotel_id": str(room.hotel_id),
            "name": room.name,
            "room_type": room.room_type,
            "description": room.description,
            "max_occupancy": room.max_occupancy,
            "bed_type": room.bed_type,
            "size_sqm": room.size_sqm,
            "base_price_per_night": float(room.base_price_per_night),
            "currency": room.currency,
            "images": room.images or [],
            "amenities": room.amenities or [],
            "is_available": room.is_available,
            "inventory_count": unit_counts.get(room.id, 0),
            "calendar": inventory_by_room.get(room.id, []),
        }
        for room in rooms
    ])


@router.post("/{hotel_id}/rooms", response_model=StandardResponse[dict], status_code=status.HTTP_201_CREATED)
async def create_admin_hotel_room(
    hotel_id: uuid.UUID,
    payload: RoomCreate,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("hotels.manage")),
    db: AsyncSession = Depends(get_db),
):
    await _get_hotel(db, hotel_id)
    room = HotelRoom(
        hotel_id=hotel_id,
        name=payload.name,
        room_type=payload.room_type,
        description=payload.description,
        max_occupancy=payload.max_occupancy,
        bed_type=payload.bed_type,
        size_sqm=payload.size_sqm,
        base_price_per_night=payload.base_price_per_night,
        currency=payload.currency.upper(),
        images=payload.images,
        amenities=payload.amenities,
        is_available=True,
    )
    db.add(room)
    await db.flush()

    unit_number_prefix = f"{hotel_id.hex[:4]}-{re.sub(r'[^A-Z0-9]+', '-', payload.name.upper()).strip('-')[:8]}"
    existing_numbers = set((await db.execute(
        select(HotelRoomUnit.room_number).where(HotelRoomUnit.hotel_id == hotel_id)
    )).scalars().all())
    next_number = 1
    units_to_add = []
    while len(units_to_add) < payload.inventory_count:
        room_number = f"{unit_number_prefix}-{next_number:03d}"
        next_number += 1
        if room_number in existing_numbers:
            continue
        existing_numbers.add(room_number)
        units_to_add.append(HotelRoomUnit(
            hotel_id=hotel_id,
            room_type_id=room.id,
            room_number=room_number,
            base_nightly_rate_bdt=payload.base_price_per_night,
        ))
    db.add_all(units_to_add)

    if payload.inventory_count:
        last_date = payload.inventory_end or payload.inventory_start + timedelta(days=89)
        if (last_date - payload.inventory_start).days > 365:
            raise BadRequestError("Inventory window cannot exceed 366 dates")
        db.add_all([
            HotelRoomAvailability(
                room_id=room.id,
                available_date=payload.inventory_start + timedelta(days=offset),
                check_in_date=payload.inventory_start + timedelta(days=offset),
                check_out_date=payload.inventory_start + timedelta(days=offset + 1),
                available_count=payload.inventory_count,
                price=room.base_price_per_night,
                price_modifier=1,
                is_blocked=False,
                block_type="blocked",
            )
            for offset in range((last_date - payload.inventory_start).days + 1)
        ])
    await write_admin_audit_log(
        db, actor=current_user, action="HOTEL_ROOM_CREATED", module="HOTEL",
        entity_type="HotelRoom", entity_id=str(room.id),
        details={"hotel_id": str(hotel_id), "room_type": room.room_type, "unit_count": payload.inventory_count},
        request=request,
    )
    await db.commit()
    await db.refresh(room)
    return StandardResponse(data={
        "id": str(room.id), "hotel_id": str(hotel_id), "name": room.name,
        "room_type": room.room_type, "inventory_count": payload.inventory_count,
    }, message="Room category and inventory created")


@router.patch("/{hotel_id}/rooms/{room_id}", response_model=StandardResponse[dict])
async def update_admin_hotel_room(
    hotel_id: uuid.UUID,
    room_id: uuid.UUID,
    payload: RoomUpdate,
    current_user: CurrentUser = Depends(require_admin_permission("hotels.manage")),
    db: AsyncSession = Depends(get_db),
):
    room = await _get_room(db, hotel_id, room_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(room, key, value)
    if payload.base_price_per_night is not None:
        units = (await db.execute(
            select(HotelRoomUnit).where(HotelRoomUnit.room_type_id == room_id)
        )).scalars().all()
        for unit in units:
            unit.base_nightly_rate_bdt = payload.base_price_per_night
    await db.commit()
    await db.refresh(room)
    return StandardResponse(data={"id": str(room.id), "name": room.name, "is_available": room.is_available})


@router.patch("/{hotel_id}/rooms/{room_id}/inventory", response_model=StandardResponse[dict])
async def update_admin_room_inventory(
    hotel_id: uuid.UUID,
    room_id: uuid.UUID,
    payload: InventoryUpdate,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("hotels.manage")),
    db: AsyncSession = Depends(get_db),
):
    room = await _get_room(db, hotel_id, room_id)
    dates = [item.available_date for item in payload.dates]
    if len(set(dates)) != len(dates):
        raise BadRequestError("Inventory dates must be unique")
    existing = list((await db.execute(
        select(HotelRoomAvailability).where(
            HotelRoomAvailability.room_id == room_id,
            HotelRoomAvailability.available_date.in_(dates),
        ).with_for_update()
    )).scalars().all())
    existing_by_date = {row.available_date: row for row in existing}
    for item in payload.dates:
        row = existing_by_date.get(item.available_date)
        if row is None:
            row = HotelRoomAvailability(room_id=room_id, available_date=item.available_date)
            db.add(row)
        row.check_in_date = item.available_date
        row.check_out_date = item.available_date + timedelta(days=1)
        row.available_count = item.available_count
        row.price_modifier = item.price_modifier
        row.price = Decimal(room.base_price_per_night) * item.price_modifier
        row.is_blocked = item.status != "available"
        row.block_type = item.status if item.status != "available" else "blocked"
    await write_admin_audit_log(
        db, actor=current_user, action="HOTEL_INVENTORY_UPDATED", module="HOTEL",
        entity_type="HotelRoom", entity_id=str(room_id),
        details={"hotel_id": str(hotel_id), "dates": len(payload.dates)}, request=request,
    )
    await db.commit()
    return StandardResponse(data={"room_id": str(room_id), "updated_dates": len(payload.dates)})


@router.get("/{hotel_id}/pricing", response_model=StandardResponse[list])
async def get_admin_hotel_pricing(
    hotel_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("hotels.view")),
    db: AsyncSession = Depends(get_db),
):
    await _get_hotel(db, hotel_id)
    rules: List[Dict[str, Any]] = []
    ai_rules = (await db.execute(
        select(HotelAiPricingRule).where(HotelAiPricingRule.hotel_id == hotel_id)
        .order_by(HotelAiPricingRule.created_at.desc())
    )).scalars().all()
    for rule in ai_rules:
        rules.append({
            "id": str(rule.id), "rule_name": rule.rule_name,
            "rule_type": AI_PRICING_TYPES.get(rule.rule_category, "dynamic"),
            "room_type_id": str(rule.room_type_id) if rule.room_type_id else None,
            "multiplier": float(rule.multiplier),
            "flat_adjustment_bdt": float(rule.flat_adjustment_bdt),
            "start_date": rule.start_date, "end_date": rule.end_date,
            "days_of_week": rule.days_of_week or [], "is_active": rule.is_active,
        })
    legacy_rules = (await db.execute(
        select(HotelRateRule).where(HotelRateRule.hotel_id == hotel_id)
        .order_by(HotelRateRule.priority, HotelRateRule.created_at.desc())
    )).scalars().all()
    for rule in legacy_rules:
        rules.append({
            "id": str(rule.id), "rule_name": rule.rule_name,
            "rule_type": "dynamic" if rule.rule_type == "occupancy_surge" else rule.rule_type,
            "room_type_id": str(rule.room_type_id) if rule.room_type_id else None,
            "multiplier": float(rule.multiplier),
            "flat_adjustment_bdt": float(rule.flat_adjustment_bdt),
            "start_date": rule.start_date, "end_date": rule.end_date,
            "days_of_week": rule.days_of_week or [], "is_active": rule.is_active,
        })
    return StandardResponse(data=rules)


@router.put("/{hotel_id}/pricing", response_model=StandardResponse[list])
async def replace_admin_hotel_pricing(
    hotel_id: uuid.UUID,
    payload: PricingUpdate,
    current_user: CurrentUser = Depends(require_admin_permission("hotels.manage")),
    db: AsyncSession = Depends(get_db),
):
    await _get_hotel(db, hotel_id)
    for rule in payload.rules:
        if rule.room_type_id:
            await _get_room(db, hotel_id, rule.room_type_id)
    managed_categories = list(AI_PRICING_TYPES.keys())
    await db.execute(
        HotelAiPricingRule.__table__.delete().where(
            HotelAiPricingRule.hotel_id == hotel_id,
            HotelAiPricingRule.rule_category.in_(managed_categories),
        )
    )
    await db.execute(
        HotelRateRule.__table__.delete().where(
            HotelRateRule.hotel_id == hotel_id,
            HotelRateRule.rule_type.in_(("weekend", "seasonal", "occupancy_surge")),
        )
    )
    for rule in payload.rules:
        db.add(HotelAiPricingRule(
            hotel_id=hotel_id,
            room_type_id=rule.room_type_id,
            rule_name=rule.rule_name,
            rule_category=PRICING_CATEGORIES[rule.rule_type],
            multiplier=rule.multiplier,
            flat_adjustment_bdt=rule.flat_adjustment_bdt,
            start_date=rule.start_date,
            end_date=rule.end_date,
            days_of_week=rule.days_of_week,
            is_active=rule.is_active,
            auto_apply=True,
            auto_sync_channels=True,
        ))
    await db.commit()
    return StandardResponse(data=[rule.model_dump(mode="json") for rule in payload.rules], message="Pricing rules saved")


@router.get("/{hotel_id}/policies", response_model=StandardResponse[dict])
async def get_admin_hotel_policies(
    hotel_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("hotels.view")),
    db: AsyncSession = Depends(get_db),
):
    hotel = await _get_hotel(db, hotel_id)
    return StandardResponse(data={
        "check_in_time": hotel.check_in_time,
        "check_out_time": hotel.check_out_time,
        "policies": hotel.policies or {},
    })


@router.put("/{hotel_id}/policies", response_model=StandardResponse[dict])
async def update_admin_hotel_policies(
    hotel_id: uuid.UUID,
    payload: PolicyUpdate,
    current_user: CurrentUser = Depends(require_admin_permission("hotels.manage")),
    db: AsyncSession = Depends(get_db),
):
    hotel = await _get_hotel(db, hotel_id)
    policies = dict(hotel.policies or {})
    policies.update(payload.policies)
    hotel.policies = policies
    if "check_in_time" in payload.policies:
        hotel.check_in_time = payload.policies["check_in_time"]
    if "check_out_time" in payload.policies:
        hotel.check_out_time = payload.policies["check_out_time"]
    await db.commit()
    return StandardResponse(data={"policies": hotel.policies})


async def _hotel_bookings(db: AsyncSession, hotel_id: uuid.UUID, from_date: Optional[date], to_date: Optional[date]):
    room_ids = list((await db.execute(
        select(HotelRoom.id).where(HotelRoom.hotel_id == hotel_id)
    )).scalars().all())
    stmt = (
        select(Booking)
        .outerjoin(BookingQuote, Booking.quote_id == BookingQuote.id)
        .outerjoin(BookingItem, BookingItem.booking_id == Booking.id)
        .where(
            Booking.product_type == "hotel",
            or_(
                BookingQuote.hotel_id == hotel_id,
                BookingItem.product_id.in_(room_ids) if room_ids else False,
            ),
        )
        .options(selectinload(Booking.passengers), selectinload(Booking.items))
        .distinct()
        .order_by(Booking.start_date.asc(), Booking.created_at.desc())
        .limit(500)
    )
    if from_date:
        stmt = stmt.where(Booking.start_date >= from_date)
    if to_date:
        stmt = stmt.where(Booking.start_date <= to_date)
    return list((await db.execute(stmt)).scalars().all())


@router.get("/{hotel_id}/reservations", response_model=StandardResponse[list])
async def list_admin_hotel_reservations(
    hotel_id: uuid.UUID,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
    current_user: CurrentUser = Depends(require_admin_permission("hotels.view")),
    db: AsyncSession = Depends(get_db),
):
    await _get_hotel(db, hotel_id)
    bookings = await _hotel_bookings(db, hotel_id, from_date, to_date)
    return StandardResponse(data=[
        {
            "id": str(booking.id),
            "booking_reference": booking.booking_reference,
            "status": booking.status,
            "hotel_status": (booking.booking_metadata or {}).get("hotel_ops", {}).get("status"),
            "check_in": booking.start_date,
            "check_out": booking.end_date,
            "guest_name": (
                f"{booking.passengers[0].first_name} {booking.passengers[0].last_name}"
                if booking.passengers else None
            ),
            "total_price": float(booking.final_price or booking.total_price or 0),
            "currency": booking.currency,
        }
        for booking in bookings
    ])


@router.post("/{hotel_id}/reservations/{booking_id}/actions", response_model=StandardResponse[dict])
async def update_hotel_reservation(
    hotel_id: uuid.UUID,
    booking_id: uuid.UUID,
    payload: ReservationAction,
    current_user: CurrentUser = Depends(require_admin_permission("hotels.manage")),
    db: AsyncSession = Depends(get_db),
):
    await _get_hotel(db, hotel_id)
    booking = (await db.execute(
        select(Booking)
        .outerjoin(BookingQuote, Booking.quote_id == BookingQuote.id)
        .outerjoin(BookingItem, BookingItem.booking_id == Booking.id)
        .where(
            Booking.id == booking_id,
            Booking.product_type == "hotel",
            or_(
                BookingQuote.hotel_id == hotel_id,
                BookingItem.product_id.in_(select(HotelRoom.id).where(HotelRoom.hotel_id == hotel_id)),
            ),
        )
        .options(selectinload(Booking.passengers), selectinload(Booking.items))
    )).scalars().first()
    if not booking:
        raise NotFoundError("HotelReservation", booking_id)
    if booking.status in {"cancelled", "refunded", "no_show"}:
        raise ConflictError("This reservation cannot be changed in its current status")
    now = datetime.now(timezone.utc)
    metadata = dict(booking.booking_metadata or {})
    hotel_ops = dict(metadata.get("hotel_ops") or {})
    if payload.action == "check_in":
        if hotel_ops.get("status") in {"checked_in", "checked_out"}:
            raise ConflictError("Reservation is already checked in or checked out")
        hotel_ops.update({"status": "checked_in", "checked_in_at": now.isoformat()})
        booking.status = "checked_in"
        event_type = "hotel_check_in"
    elif payload.action == "check_out":
        if hotel_ops.get("status") != "checked_in":
            raise ConflictError("Only checked-in reservations can be checked out")
        hotel_ops.update({"status": "checked_out", "checked_out_at": now.isoformat()})
        booking.status = "completed"
        event_type = "hotel_check_out"
    else:
        if hotel_ops.get("status") == "checked_in":
            raise ConflictError("A checked-in reservation cannot be marked no-show")
        hotel_ops.update({"status": "no_show", "no_show_at": now.isoformat()})
        booking.status = "no_show"
        event_type = "hotel_no_show"
    if payload.note:
        hotel_ops["note"] = payload.note
    metadata["hotel_ops"] = hotel_ops
    booking.booking_metadata = metadata
    db.add(BookingEvent(
        booking_id=booking.id,
        type=event_type,
        actor_id=current_user.id,
        payload={"hotel_id": str(hotel_id), "note": payload.note},
    ))
    await db.commit()
    return StandardResponse(data={
        "booking_id": str(booking.id), "status": booking.status,
        "hotel_status": hotel_ops["status"],
    })


@router.get("/{hotel_id}/reservations/{booking_id}/voucher")
async def get_hotel_reservation_voucher(
    hotel_id: uuid.UUID,
    booking_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("hotels.view")),
    db: AsyncSession = Depends(get_db),
):
    await _get_hotel(db, hotel_id)
    booking = (await db.execute(
        select(Booking)
        .outerjoin(BookingQuote, Booking.quote_id == BookingQuote.id)
        .outerjoin(BookingItem, BookingItem.booking_id == Booking.id)
        .where(
            Booking.id == booking_id,
            Booking.product_type == "hotel",
            or_(
                BookingQuote.hotel_id == hotel_id,
                BookingItem.product_id.in_(select(HotelRoom.id).where(HotelRoom.hotel_id == hotel_id)),
            ),
        )
        .options(
            selectinload(Booking.passengers),
            selectinload(Booking.items),
            selectinload(Booking.payments),
        )
    )).scalars().first()
    if not booking:
        raise NotFoundError("HotelReservation", booking_id)
    passenger = booking.passengers[0] if booking.passengers else None
    document = build_booking_voucher_pdf(
        booking,
        customer_name=f"{passenger.first_name} {passenger.last_name}" if passenger else "Hotel Guest",
        customer_phone=passenger.phone if passenger else "N/A",
    )
    return Response(
        content=document,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="voucher-{booking.booking_reference}.pdf"'},
    )
