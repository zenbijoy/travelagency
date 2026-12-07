"""
Platform Admin Customer Directory & CRM Endpoints (/api/v1/admin/users).
Implements Module 2 (Customer Directory, Travel Profile, Booking History, CRM Notes,
Verification/Suspension/Blocking Safeguards & CSV Export) with SHA-256 Audit Logging.
"""

import csv
import io
import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin_permission
from app.api.v1.endpoints.admin_portal import write_admin_audit_log
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models.booking import Booking
from app.models.loyalty import LoyaltyAccount
from app.models.user import AccountProfile, UserProfile
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser

router = APIRouter(prefix="/admin/users", tags=["Admin Customer Management"])


class CustomerCreateRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    first_name: Optional[str] = Field(None, max_length=120)
    last_name: Optional[str] = Field(None, max_length=120)
    display_name: Optional[str] = Field(None, max_length=200)
    phone: Optional[str] = Field(None, max_length=40)
    nationality: Optional[str] = Field(None, max_length=80)
    gender: Optional[str] = Field(None, max_length=40)
    is_verified: bool = False
    vip_tier: Optional[str] = Field(None, max_length=40)


class CustomerUpdateRequest(BaseModel):
    action: Optional[
        Literal["activate", "suspend", "block", "unblock", "verify", "unverify"]
    ] = None
    reason: Optional[str] = Field(None, max_length=500)
    first_name: Optional[str] = Field(None, max_length=120)
    last_name: Optional[str] = Field(None, max_length=120)
    display_name: Optional[str] = Field(None, max_length=200)
    phone: Optional[str] = Field(None, max_length=40)
    nationality: Optional[str] = Field(None, max_length=80)
    gender: Optional[str] = Field(None, max_length=40)
    date_of_birth: Optional[date] = None
    vip_tier: Optional[str] = Field(None, max_length=40)
    crm_note: Optional[str] = Field(None, max_length=1000)
    travel_preferences: Optional[Dict[str, Any]] = None


class CustomerBulkActionRequest(BaseModel):
    user_ids: List[uuid.UUID] = Field(..., min_length=1, max_length=100)
    action: Literal["activate", "suspend", "block", "verify"]
    reason: Optional[str] = Field(None, max_length=500)


def _display_name_for(profile: UserProfile) -> str:
    if profile.display_name:
        return profile.display_name
    joined = f"{profile.first_name or ''} {profile.last_name or ''}".strip()
    return joined or (profile.email or str(profile.id))


def _serialize_customer(
    profile: UserProfile,
    account: Optional[AccountProfile],
    loyalty: Optional[LoyaltyAccount],
    booking_stats: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    meta = dict(profile.profile_metadata or {})
    stats = booking_stats or {"total_bookings": 0, "total_spend_bdt": 0.0, "last_booking_at": None}
    account_status = account.status if account else str(meta.get("account_status") or "active")
    passport_num = profile.passport_number
    masked_passport = (
        f"***{passport_num[-4:]}" if passport_num and len(passport_num) > 4 else passport_num
    )
    return {
        "id": str(profile.id),
        "full_name": _display_name_for(profile),
        "first_name": profile.first_name,
        "last_name": profile.last_name,
        "display_name": profile.display_name,
        "email": profile.email,
        "phone": profile.phone or (account.phone if account else None),
        "avatar_url": profile.avatar_url or (account.avatar_url if account else None),
        "nationality": profile.nationality,
        "gender": profile.gender,
        "date_of_birth": profile.date_of_birth.isoformat() if profile.date_of_birth else None,
        "role": profile.role,
        "status": account_status,
        "is_verified": bool(profile.is_verified),
        "vip_tier": meta.get("vip_tier") or (loyalty.tier if loyalty else "bronze"),
        "loyalty_points": float(loyalty.points_balance) if loyalty else 0.0,
        "total_bookings": stats["total_bookings"],
        "total_spend_bdt": round(float(stats["total_spend_bdt"]), 2),
        "last_booking_at": stats["last_booking_at"],
        "passport_masked": masked_passport,
        "passport_expiry": profile.passport_expiry.isoformat() if profile.passport_expiry else None,
        "travel_preferences": meta.get("travel_preferences", {}),
        "crm_notes": meta.get("crm_notes", []),
        "created_at": profile.created_at.isoformat() if profile.created_at else None,
        "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
    }


async def _load_customer_enrichment(
    db: AsyncSession, user_ids: List[uuid.UUID]
) -> tuple[Dict[uuid.UUID, AccountProfile], Dict[uuid.UUID, LoyaltyAccount], Dict[uuid.UUID, Dict[str, Any]]]:
    if not user_ids:
        return {}, {}, {}

    accounts = {
        a.id: a
        for a in (await db.execute(select(AccountProfile).where(AccountProfile.id.in_(user_ids)))).scalars().all()
    }
    loyalties = {
        l.user_id: l
        for l in (await db.execute(select(LoyaltyAccount).where(LoyaltyAccount.user_id.in_(user_ids)))).scalars().all()
    }
    booking_rows = (
        await db.execute(
            select(
                Booking.user_id,
                func.count(Booking.id).label("cnt"),
                func.coalesce(func.sum(Booking.final_price), 0).label("spend"),
                func.max(Booking.created_at).label("last_at"),
            )
            .where(Booking.user_id.in_(user_ids))
            .group_by(Booking.user_id)
        )
    ).all()
    stats_map: Dict[uuid.UUID, Dict[str, Any]] = {}
    for row in booking_rows:
        stats_map[row.user_id] = {
            "total_bookings": int(row.cnt or 0),
            "total_spend_bdt": float(row.spend or 0.0),
            "last_booking_at": row.last_at.isoformat() if row.last_at else None,
        }
    return accounts, loyalties, stats_map


async def _apply_filtered_query(
    db: AsyncSession,
    *,
    search: Optional[str],
    status_filter: Optional[str],
    country: Optional[str],
    is_verified: Optional[bool],
    sort: str,
):
    stmt = select(UserProfile)
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                UserProfile.email.ilike(term),
                UserProfile.phone.ilike(term),
                UserProfile.display_name.ilike(term),
                UserProfile.first_name.ilike(term),
                UserProfile.last_name.ilike(term),
            )
        )
    if country:
        stmt = stmt.where(UserProfile.nationality.ilike(f"%{country.strip()}%"))
    if is_verified is not None:
        stmt = stmt.where(UserProfile.is_verified.is_(is_verified))

    if sort == "oldest":
        stmt = stmt.order_by(UserProfile.created_at.asc())
    elif sort == "name":
        stmt = stmt.order_by(UserProfile.display_name.asc(), UserProfile.first_name.asc())
    else:
        stmt = stmt.order_by(UserProfile.created_at.desc())

    profiles = (await db.execute(stmt)).scalars().all()
    user_ids = [p.id for p in profiles]
    accounts, loyalties, stats_map = await _load_customer_enrichment(db, user_ids)

    items = [
        _serialize_customer(p, accounts.get(p.id), loyalties.get(p.id), stats_map.get(p.id))
        for p in profiles
    ]
    if status_filter:
        sf = status_filter.strip().lower()
        items = [item for item in items if str(item["status"]).lower() == sf]
    return items


@router.get("", response_model=StandardResponse[dict])
async def list_customers(
    search: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    country: Optional[str] = Query(None),
    is_verified: Optional[bool] = Query(None),
    sort: str = Query("newest", pattern="^(newest|oldest|name)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: CurrentUser = Depends(require_admin_permission("users.view")),
    db: AsyncSession = Depends(get_db),
):
    """List platform customers with enrichment (status, loyalty, bookings, spend)."""
    items = await _apply_filtered_query(
        db,
        search=search,
        status_filter=status_filter,
        country=country,
        is_verified=is_verified,
        sort=sort,
    )
    total = len(items)
    start = (page - 1) * page_size
    paged = items[start : start + page_size]

    summary = {
        "total_customers": total,
        "active_customers": sum(1 for i in items if i["status"] == "active"),
        "verified_customers": sum(1 for i in items if i["is_verified"]),
        "restricted_customers": sum(1 for i in items if i["status"] in ("suspended", "blocked")),
    }
    return StandardResponse[dict](
        success=True,
        message="Customer directory retrieved",
        data={
            "items": paged,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": max(1, -(-total // page_size)),
            "summary": summary,
        },
    )


@router.get("/export.csv")
async def export_customers_csv(
    search: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    country: Optional[str] = Query(None),
    is_verified: Optional[bool] = Query(None),
    current_user: CurrentUser = Depends(require_admin_permission("users.view")),
    db: AsyncSession = Depends(get_db),
):
    """Export filtered customer directory as RFC 4180 CSV."""
    items = await _apply_filtered_query(
        db,
        search=search,
        status_filter=status_filter,
        country=country,
        is_verified=is_verified,
        sort="newest",
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Customer ID",
            "Full Name",
            "Email",
            "Phone",
            "Nationality",
            "Status",
            "Verified",
            "VIP Tier",
            "Total Bookings",
            "Total Spend (BDT)",
            "Created At",
        ]
    )
    for item in items:
        writer.writerow(
            [
                item["id"],
                item["full_name"],
                item["email"] or "",
                item["phone"] or "",
                item["nationality"] or "",
                item["status"],
                "Yes" if item["is_verified"] else "No",
                item["vip_tier"],
                item["total_bookings"],
                item["total_spend_bdt"],
                item["created_at"] or "",
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="customers-export.csv"'},
    )


@router.post("", response_model=StandardResponse[dict], status_code=status.HTTP_201_CREATED)
async def create_customer(
    payload: CustomerCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("users.verify_kyc")),
    db: AsyncSession = Depends(get_db),
):
    """Manually register a customer profile & account record from Admin CRM."""
    normalized_email = payload.email.strip().lower()
    existing = (
        await db.execute(select(UserProfile.id).where(UserProfile.email == normalized_email))
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Customer with email '{normalized_email}' already exists")

    customer_id = uuid.uuid4()
    display = payload.display_name or f"{payload.first_name or ''} {payload.last_name or ''}".strip() or normalized_email
    meta: Dict[str, Any] = {}
    if payload.vip_tier:
        meta["vip_tier"] = payload.vip_tier

    profile = UserProfile(
        id=customer_id,
        email=normalized_email,
        first_name=payload.first_name,
        last_name=payload.last_name,
        display_name=display,
        phone=payload.phone,
        nationality=payload.nationality,
        gender=payload.gender,
        role="user",
        is_verified=payload.is_verified,
        profile_metadata=meta,
    )
    account = AccountProfile(
        id=customer_id,
        display_name=display,
        phone=payload.phone,
        role="user",
        status="active",
        profile_metadata={},
    )
    db.add(profile)
    db.add(account)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="create_customer",
        module="users",
        entity_type="user_profile",
        entity_id=str(customer_id),
        details={"email": normalized_email},
        request=request,
    )
    await db.commit()
    await db.refresh(profile)
    await db.refresh(account)
    return StandardResponse[dict](
        success=True,
        message="Customer created",
        data=_serialize_customer(profile, account, None, None),
    )


@router.post("/bulk-action", response_model=StandardResponse[dict])
async def bulk_customer_action(
    payload: CustomerBulkActionRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("users.suspend")),
    db: AsyncSession = Depends(get_db),
):
    """Apply status/verification safeguards in bulk across customer accounts."""
    profiles = (
        await db.execute(select(UserProfile).where(UserProfile.id.in_(payload.user_ids)))
    ).scalars().all()
    accounts = {
        a.id: a
        for a in (await db.execute(select(AccountProfile).where(AccountProfile.id.in_(payload.user_ids)))).scalars().all()
    }

    updated_count = 0
    for profile in profiles:
        acc = accounts.get(profile.id)
        if not acc:
            acc = AccountProfile(
                id=profile.id,
                display_name=_display_name_for(profile),
                phone=profile.phone,
                role=profile.role,
                status="active",
                profile_metadata={},
            )
            db.add(acc)
            accounts[profile.id] = acc

        if payload.action == "activate":
            acc.status = "active"
        elif payload.action == "suspend":
            acc.status = "suspended"
        elif payload.action == "block":
            acc.status = "blocked"
        elif payload.action == "verify":
            profile.is_verified = True
        updated_count += 1

    await write_admin_audit_log(
        db,
        actor=current_user,
        action=f"bulk_{payload.action}",
        module="users",
        entity_type="user_profile",
        entity_id="bulk",
        details={"count": updated_count, "reason": payload.reason},
        request=request,
    )
    await db.commit()
    return StandardResponse[dict](
        success=True,
        message=f"Bulk action '{payload.action}' applied to {updated_count} customer(s)",
        data={"updated_count": updated_count, "action": payload.action},
    )


@router.get("/{user_id}", response_model=StandardResponse[dict])
async def get_customer_detail(
    user_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("users.view")),
    db: AsyncSession = Depends(get_db),
):
    """Get comprehensive customer 360 profile, travel profile, loyalty & booking history."""
    profile = (
        await db.execute(select(UserProfile).where(UserProfile.id == user_id))
    ).scalar_one_or_none()
    if not profile:
        raise NotFoundError("Customer", user_id)

    account = (
        await db.execute(select(AccountProfile).where(AccountProfile.id == user_id))
    ).scalar_one_or_none()
    loyalty = (
        await db.execute(select(LoyaltyAccount).where(LoyaltyAccount.user_id == user_id))
    ).scalar_one_or_none()

    bookings = (
        await db.execute(
            select(Booking)
            .where(Booking.user_id == user_id)
            .order_by(Booking.created_at.desc())
            .limit(50)
        )
    ).scalars().all()

    total_spend = sum(float(b.final_price or 0.0) for b in bookings if b.status != "cancelled")
    stats = {
        "total_bookings": len(bookings),
        "total_spend_bdt": total_spend,
        "last_booking_at": bookings[0].created_at.isoformat() if bookings and bookings[0].created_at else None,
    }
    base_data = _serialize_customer(profile, account, loyalty, stats)
    base_data["booking_history"] = [
        {
            "id": str(b.id),
            "booking_reference": b.booking_reference,
            "product_type": b.product_type,
            "destination_city": b.destination_city,
            "destination_country": b.destination_country,
            "start_date": b.start_date.isoformat() if b.start_date else None,
            "end_date": b.end_date.isoformat() if b.end_date else None,
            "final_price": float(b.final_price or 0.0),
            "currency": b.currency,
            "status": b.status,
            "created_at": b.created_at.isoformat() if b.created_at else None,
        }
        for b in bookings
    ]
    base_data["booking_summary"] = {
        "total": len(bookings),
        "confirmed": sum(1 for b in bookings if b.status in ("confirmed", "ticketed", "completed")),
        "cancelled": sum(1 for b in bookings if b.status in ("cancelled", "refunded")),
        "total_spend_bdt": round(total_spend, 2),
    }
    return StandardResponse[dict](
        success=True,
        message="Customer detail loaded",
        data=base_data,
    )


@router.patch("/{user_id}", response_model=StandardResponse[dict])
async def update_customer(
    user_id: uuid.UUID,
    payload: CustomerUpdateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("users.suspend")),
    db: AsyncSession = Depends(get_db),
):
    """Update customer profile, append CRM note, or execute lifecycle action."""
    profile = (
        await db.execute(select(UserProfile).where(UserProfile.id == user_id))
    ).scalar_one_or_none()
    if not profile:
        raise NotFoundError("Customer", user_id)

    account = (
        await db.execute(select(AccountProfile).where(AccountProfile.id == user_id))
    ).scalar_one_or_none()
    if not account:
        account = AccountProfile(
            id=user_id,
            display_name=_display_name_for(profile),
            phone=profile.phone,
            role=profile.role,
            status="active",
            profile_metadata={},
        )
        db.add(account)

    meta = dict(profile.profile_metadata or {})
    audit_details: Dict[str, Any] = {}

    if payload.action:
        if payload.action in ("activate", "unblock"):
            account.status = "active"
        elif payload.action == "suspend":
            account.status = "suspended"
        elif payload.action == "block":
            account.status = "blocked"
        elif payload.action == "verify":
            profile.is_verified = True
        elif payload.action == "unverify":
            profile.is_verified = False
        else:
            raise BadRequestError(f"Unsupported action: {payload.action}")
        audit_details["action"] = payload.action
        if payload.reason:
            audit_details["reason"] = payload.reason

    for field in ("first_name", "last_name", "display_name", "phone", "nationality", "gender", "date_of_birth"):
        val = getattr(payload, field)
        if val is not None:
            setattr(profile, field, val)
            audit_details[field] = val.isoformat() if isinstance(val, date) else val

    if payload.display_name is not None:
        account.display_name = payload.display_name
    if payload.phone is not None:
        account.phone = payload.phone
    if payload.vip_tier is not None:
        meta["vip_tier"] = payload.vip_tier
        audit_details["vip_tier"] = payload.vip_tier
    if payload.travel_preferences is not None:
        meta["travel_preferences"] = payload.travel_preferences
        audit_details["travel_preferences_updated"] = True
    if payload.crm_note:
        notes = list(meta.get("crm_notes") or [])
        notes.insert(
            0,
            {
                "id": str(uuid.uuid4()),
                "note": payload.crm_note.strip(),
                "author": current_user.full_name or current_user.email or "Platform Admin",
                "created_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        meta["crm_notes"] = notes[:50]
        audit_details["crm_note_added"] = True

    profile.profile_metadata = meta

    await write_admin_audit_log(
        db,
        actor=current_user,
        action=payload.action or "update_customer",
        module="users",
        entity_type="user_profile",
        entity_id=str(user_id),
        details=audit_details,
        request=request,
    )
    await db.commit()
    await db.refresh(profile)
    await db.refresh(account)

    return StandardResponse[dict](
        success=True,
        message="Customer updated",
        data=_serialize_customer(profile, account, None, None),
    )
