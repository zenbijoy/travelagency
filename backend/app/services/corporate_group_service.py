"""Corporate & Group Travel service.

All money is integer paisa. Approval is a strict state machine so a group
can never jump from ``requested`` straight to ``confirmed``:

    requested -> manager_approved -> agency_approved -> confirmed
    requested / manager_approved / agency_approved -> rejected | cancelled
    confirmed -> cancelled

Tenant / agency isolation is enforced server-side from ``CurrentUser``:
admins see their tenant, agencies see only their own ``agency_id``, and
regular users see only groups they created or belong to as a member.
"""

import uuid
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.models.corporate_group import (
    CorporateGroup,
    CorporateGroupApproval,
    CorporateGroupBooking,
    CorporateGroupInvoice,
    CorporateGroupMember,
    CorporateGroupPayment,
)
from app.models.user import Agency
from app.schemas.user import CurrentUser

# decision -> (allowed from-statuses, to-status)
_DECISIONS: Dict[str, Tuple[List[str], str]] = {
    "approve_manager": (["requested"], "manager_approved"),
    "approve_agency": (["manager_approved"], "agency_approved"),
    "confirm": (["agency_approved"], "confirmed"),
    "reject": (["requested", "manager_approved", "agency_approved"], "rejected"),
    "cancel": (["requested", "manager_approved", "agency_approved", "confirmed"], "cancelled"),
}

_BOOKABLE_STATUSES = ("agency_approved", "confirmed")


def _bdt_to_paisa(amount_bdt: float) -> int:
    return int((Decimal(str(amount_bdt)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _paisa_to_bdt(paisa: int) -> str:
    sign = "-" if paisa < 0 else ""
    value = abs(int(paisa))
    return f"{sign}{value // 100}.{value % 100:02d}"


def _actor_name(user: CurrentUser) -> str:
    return user.full_name or user.email or str(user.id)


# ---------------------------------------------------------------------------
# Visibility / permission helpers
# ---------------------------------------------------------------------------

async def _is_member(db: AsyncSession, group_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    row = await db.execute(
        select(CorporateGroupMember.id).where(
            CorporateGroupMember.group_id == group_id,
            CorporateGroupMember.user_id == user_id,
            CorporateGroupMember.is_active.is_(True),
        )
    )
    return row.scalar_one_or_none() is not None


def _is_admin(user: CurrentUser) -> bool:
    return bool(user.is_active_admin)


def _is_agency(user: CurrentUser) -> bool:
    return user.agency_id is not None


async def _get_group(db: AsyncSession, group_id: uuid.UUID) -> CorporateGroup:
    group = await db.get(CorporateGroup, group_id)
    if group is None:
        raise NotFoundError("Corporate group not found")
    return group


async def _assert_visible(db: AsyncSession, group: CorporateGroup, user: CurrentUser) -> None:
    if _is_admin(user):
        if user.active_tenant_id and group.tenant_id and group.tenant_id != user.active_tenant_id:
            raise PermissionDeniedError("Group belongs to a different tenant")
        return
    if _is_agency(user):
        if group.agency_id != user.agency_id:
            raise PermissionDeniedError("Group belongs to a different agency")
        return
    if group.created_by == user.id:
        return
    if await _is_member(db, group.id, user.id):
        return
    raise PermissionDeniedError("You do not have access to this group")


def _assert_can_manage(db: AsyncSession, group: CorporateGroup, user: CurrentUser) -> None:
    """Create / edit / book / pay: admin, owning agency, or group creator."""
    if _is_admin(user):
        return
    if _is_agency(user) and group.agency_id == user.agency_id:
        return
    if group.created_by == user.id:
        return
    raise PermissionDeniedError("You cannot manage this group")


# ---------------------------------------------------------------------------
# Serialisers (plain dicts; endpoints attach Pydantic response models)
# ---------------------------------------------------------------------------

def _member_dict(m: CorporateGroupMember) -> Dict[str, Any]:
    return {
        "id": m.id,
        "group_id": m.group_id,
        "user_id": m.user_id,
        "full_name": m.full_name,
        "age": m.age,
        "role": m.role,
        "passport_number": m.passport_number,
        "nid_number": m.nid_number,
        "meal_preference": m.meal_preference,
        "special_needs": m.special_needs,
        "phone": m.phone,
        "email": m.email,
        "is_active": m.is_active,
        "created_at": m.created_at,
    }


def _booking_dict(b: CorporateGroupBooking) -> Dict[str, Any]:
    return {
        "id": b.id,
        "group_id": b.group_id,
        "product_type": b.product_type,
        "product_name": b.product_name,
        "provider_name": b.provider_name,
        "per_member_price_paisa": b.per_member_price_paisa,
        "per_member_price_bdt": _paisa_to_bdt(b.per_member_price_paisa),
        "member_count": b.member_count,
        "total_price_paisa": b.total_price_paisa,
        "total_price_bdt": _paisa_to_bdt(b.total_price_paisa),
        "currency": b.currency,
        "booking_reference": b.booking_reference,
        "status": b.status,
        "created_at": b.created_at,
    }


def _approval_dict(a: CorporateGroupApproval) -> Dict[str, Any]:
    return {
        "id": a.id,
        "group_id": a.group_id,
        "decided_by": a.decided_by,
        "decided_by_name": a.decided_by_name,
        "decision": a.decision,
        "from_status": a.from_status,
        "to_status": a.to_status,
        "note": a.note,
        "created_at": a.created_at,
    }


def _invoice_dict(inv: CorporateGroupInvoice) -> Dict[str, Any]:
    return {
        "id": inv.id,
        "group_id": inv.group_id,
        "invoice_number": inv.invoice_number,
        "total_paisa": inv.total_paisa,
        "total_bdt": _paisa_to_bdt(inv.total_paisa),
        "advance_paisa": inv.advance_paisa,
        "advance_bdt": _paisa_to_bdt(inv.advance_paisa),
        "paid_paisa": inv.paid_paisa,
        "paid_bdt": _paisa_to_bdt(inv.paid_paisa),
        "balance_paisa": inv.balance_paisa,
        "balance_bdt": _paisa_to_bdt(inv.balance_paisa),
        "currency": inv.currency,
        "due_date": inv.due_date,
        "status": inv.status,
        "created_at": inv.created_at,
    }


def _payment_dict(p: CorporateGroupPayment) -> Dict[str, Any]:
    shares = {
        str(k): _paisa_to_bdt(int(v)) for k, v in (p.split_shares or {}).items()
    }
    return {
        "id": p.id,
        "group_id": p.group_id,
        "invoice_id": p.invoice_id,
        "paid_by_member_id": p.paid_by_member_id,
        "payment_method": p.payment_method,
        "amount_paisa": p.amount_paisa,
        "amount_bdt": _paisa_to_bdt(p.amount_paisa),
        "currency": p.currency,
        "transaction_reference": p.transaction_reference,
        "status": p.status,
        "split_shares_bdt": shares,
        "created_at": p.created_at,
    }


async def _totals(db: AsyncSession, group_id: uuid.UUID) -> Tuple[int, int, int]:
    booked = await db.execute(
        select(func.coalesce(func.sum(CorporateGroupBooking.total_price_paisa), 0)).where(
            CorporateGroupBooking.group_id == group_id,
            CorporateGroupBooking.status == "confirmed",
        )
    )
    paid = await db.execute(
        select(func.coalesce(func.sum(CorporateGroupPayment.amount_paisa), 0)).where(
            CorporateGroupPayment.group_id == group_id,
            CorporateGroupPayment.status == "completed",
        )
    )
    total = int(booked.scalar_one() or 0)
    paid_amount = int(paid.scalar_one() or 0)
    return total, paid_amount, max(0, total - paid_amount)


async def _group_dict(db: AsyncSession, group: CorporateGroup) -> Dict[str, Any]:
    total, paid, balance = await _totals(db, group.id)
    members_count = await db.execute(
        select(func.count(CorporateGroupMember.id)).where(
            CorporateGroupMember.group_id == group.id,
            CorporateGroupMember.is_active.is_(True),
        )
    )
    return {
        "id": group.id,
        "agency_id": group.agency_id,
        "tenant_id": group.tenant_id,
        "created_by": group.created_by,
        "name": group.name,
        "group_type": group.group_type,
        "organisation_name": group.organisation_name,
        "contact_name": group.contact_name,
        "contact_email": group.contact_email,
        "contact_phone": group.contact_phone,
        "destination": group.destination,
        "start_date": group.start_date,
        "end_date": group.end_date,
        "expected_members": group.expected_members,
        "currency": group.currency,
        "notes": group.notes,
        "status": group.status,
        "members_count": int(members_count.scalar_one() or 0),
        "total_booked_paisa": total,
        "total_booked_bdt": _paisa_to_bdt(total),
        "paid_paisa": paid,
        "paid_bdt": _paisa_to_bdt(paid),
        "balance_paisa": balance,
        "balance_bdt": _paisa_to_bdt(balance),
        "created_at": group.created_at,
        "updated_at": group.updated_at,
    }


async def _detail_dict(db: AsyncSession, group: CorporateGroup) -> Dict[str, Any]:
    base = await _group_dict(db, group)
    members = (await db.execute(
        select(CorporateGroupMember)
        .where(CorporateGroupMember.group_id == group.id)
        .order_by(CorporateGroupMember.created_at)
    )).scalars().all()
    bookings = (await db.execute(
        select(CorporateGroupBooking)
        .where(CorporateGroupBooking.group_id == group.id)
        .order_by(CorporateGroupBooking.created_at.desc())
    )).scalars().all()
    approvals = (await db.execute(
        select(CorporateGroupApproval)
        .where(CorporateGroupApproval.group_id == group.id)
        .order_by(CorporateGroupApproval.created_at)
    )).scalars().all()
    invoices = (await db.execute(
        select(CorporateGroupInvoice)
        .where(CorporateGroupInvoice.group_id == group.id)
        .order_by(CorporateGroupInvoice.created_at)
    )).scalars().all()
    payments = (await db.execute(
        select(CorporateGroupPayment)
        .where(CorporateGroupPayment.group_id == group.id)
        .order_by(CorporateGroupPayment.created_at.desc())
    )).scalars().all()
    base.update(
        {
            "members": [_member_dict(m) for m in members],
            "bookings": [_booking_dict(b) for b in bookings],
            "approvals": [_approval_dict(a) for a in approvals],
            "invoices": [_invoice_dict(i) for i in invoices],
            "payments": [_payment_dict(p) for p in payments],
        }
    )
    return base


async def _latest_invoice(db: AsyncSession, group_id: uuid.UUID) -> CorporateGroupInvoice:
    invoice = (await db.execute(
        select(CorporateGroupInvoice)
        .where(CorporateGroupInvoice.group_id == group_id)
        .order_by(CorporateGroupInvoice.created_at.desc())
        .limit(1)
    )).scalar_one_or_none()
    if invoice is None:
        raise NotFoundError("Invoice not found for this group")
    return invoice


def _refresh_invoice(invoice: CorporateGroupInvoice, total: int, paid: int) -> None:
    invoice.total_paisa = total
    invoice.paid_paisa = paid
    invoice.balance_paisa = max(0, total - paid)
    if total <= 0:
        invoice.status = "unpaid"
    elif paid <= 0:
        invoice.status = "unpaid"
    elif paid >= total:
        invoice.status = "paid"
    else:
        invoice.status = "partially_paid"


# ---------------------------------------------------------------------------
# CRUD / workflow
# ---------------------------------------------------------------------------

async def create_group(db: AsyncSession, user: CurrentUser, data: Any) -> Dict[str, Any]:
    if data.end_date < data.start_date:
        raise BadRequestError("end_date must be on or after start_date")
    agency_id = data.agency_id
    if not _is_admin(user):
        if _is_agency(user):
            agency_id = user.agency_id
        elif agency_id is not None:
            raise PermissionDeniedError("Only agencies can create a group for an agency")
    if agency_id is not None:
        agency = await db.get(Agency, agency_id)
        if agency is None:
            raise NotFoundError("Agency not found")

    group = CorporateGroup(
        agency_id=agency_id,
        tenant_id=user.active_tenant_id,
        created_by=user.id,
        name=data.name,
        group_type=data.group_type,
        organisation_name=data.organisation_name,
        contact_name=data.contact_name,
        contact_email=data.contact_email,
        contact_phone=data.contact_phone,
        destination=data.destination,
        start_date=data.start_date,
        end_date=data.end_date,
        expected_members=data.expected_members,
        currency=data.currency,
        notes=data.notes,
        status="requested",
    )
    db.add(group)
    await db.flush()
    invoice = CorporateGroupInvoice(
        group_id=group.id,
        invoice_number=f"INV-{datetime.now(timezone.utc):%Y%m%d}-{uuid.uuid4().hex[:8].upper()}",
        total_paisa=0,
        advance_paisa=0,
        paid_paisa=0,
        balance_paisa=0,
        currency=data.currency,
        due_date=data.start_date,
        status="unpaid",
    )
    db.add(invoice)
    await db.commit()
    await db.refresh(group)
    return await _detail_dict(db, group)


async def list_groups(
    db: AsyncSession,
    user: CurrentUser,
    *,
    status: Optional[str] = None,
    group_type: Optional[str] = None,
    agency_id: Optional[uuid.UUID] = None,
    search: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> Tuple[List[Dict[str, Any]], int]:
    stmt = select(CorporateGroup)
    if _is_admin(user):
        if user.active_tenant_id:
            stmt = stmt.where(CorporateGroup.tenant_id == user.active_tenant_id)
        if agency_id is not None:
            stmt = stmt.where(CorporateGroup.agency_id == agency_id)
    elif _is_agency(user):
        stmt = stmt.where(CorporateGroup.agency_id == user.agency_id)
    else:
        member_ids = select(CorporateGroupMember.group_id).where(
            CorporateGroupMember.user_id == user.id,
            CorporateGroupMember.is_active.is_(True),
        )
        stmt = stmt.where(
            or_(
                CorporateGroup.created_by == user.id,
                CorporateGroup.id.in_(member_ids),
            )
        )
    if status:
        stmt = stmt.where(CorporateGroup.status == status)
    if group_type:
        stmt = stmt.where(CorporateGroup.group_type == group_type)
    if search:
        like = f"%{search}%"
        stmt = stmt.where(
            or_(
                CorporateGroup.name.ilike(like),
                CorporateGroup.destination.ilike(like),
                CorporateGroup.organisation_name.ilike(like),
            )
        )
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await db.execute(
        stmt.order_by(CorporateGroup.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )).scalars().all()
    return [await _group_dict(db, g) for g in rows], int(total or 0)


async def get_group(db: AsyncSession, user: CurrentUser, group_id: uuid.UUID) -> Dict[str, Any]:
    group = await _get_group(db, group_id)
    await _assert_visible(db, group, user)
    return await _detail_dict(db, group)


async def add_member(
    db: AsyncSession, user: CurrentUser, group_id: uuid.UUID, data: Any
) -> Dict[str, Any]:
    group = await _get_group(db, group_id)
    _assert_can_manage(db, group, user)
    if group.status in ("rejected", "cancelled"):
        raise BadRequestError("Cannot add members to a rejected or cancelled group")
    if data.user_id is not None:
        existing = (await db.execute(
            select(CorporateGroupMember).where(
                CorporateGroupMember.group_id == group_id,
                CorporateGroupMember.user_id == data.user_id,
                CorporateGroupMember.is_active.is_(True),
            )
        )).scalar_one_or_none()
        if existing is not None:
            raise ConflictError("This user is already an active member of the group")
    member = CorporateGroupMember(
        group_id=group_id,
        user_id=data.user_id,
        full_name=data.full_name,
        age=data.age,
        role=data.role,
        passport_number=data.passport_number,
        nid_number=data.nid_number,
        meal_preference=data.meal_preference,
        special_needs=data.special_needs,
        phone=data.phone,
        email=data.email,
        is_active=True,
    )
    db.add(member)
    await db.commit()
    await db.refresh(member)
    return _member_dict(member)


async def remove_member(
    db: AsyncSession, user: CurrentUser, group_id: uuid.UUID, member_id: uuid.UUID
) -> Dict[str, Any]:
    group = await _get_group(db, group_id)
    _assert_can_manage(db, group, user)
    member = await db.get(CorporateGroupMember, member_id)
    if member is None or member.group_id != group_id:
        raise NotFoundError("Group member not found")
    member.is_active = False
    await db.commit()
    await db.refresh(member)
    return _member_dict(member)


async def create_booking(
    db: AsyncSession, user: CurrentUser, group_id: uuid.UUID, data: Any
) -> Dict[str, Any]:
    group = await _get_group(db, group_id)
    _assert_can_manage(db, group, user)
    if group.status not in _BOOKABLE_STATUSES:
        raise BadRequestError(
            "Group bookings can only be made after agency approval "
            f"(current status: {group.status})"
        )
    active_count = (await db.execute(
        select(func.count(CorporateGroupMember.id)).where(
            CorporateGroupMember.group_id == group_id,
            CorporateGroupMember.is_active.is_(True),
        )
    )).scalar_one()
    if int(active_count or 0) < 1:
        raise BadRequestError("Add at least one active member before booking")
    per_member = _bdt_to_paisa(data.per_member_price_bdt)
    total = per_member * int(active_count)
    booking = CorporateGroupBooking(
        group_id=group_id,
        product_type=data.product_type,
        product_name=data.product_name,
        provider_name=data.provider_name,
        per_member_price_paisa=per_member,
        member_count=int(active_count),
        total_price_paisa=total,
        currency=data.currency,
        booking_reference=f"CGRP-{uuid.uuid4().hex[:8].upper()}",
        status="confirmed",
        details=dict(data.details or {}),
        booked_by=user.id,
    )
    db.add(booking)
    await db.flush()
    invoice = await _latest_invoice(db, group_id)
    total_booked, paid, _balance = await _totals(db, group_id)
    _refresh_invoice(invoice, total_booked, paid)
    await db.commit()
    await db.refresh(booking)
    return _booking_dict(booking)


async def decide_approval(
    db: AsyncSession, user: CurrentUser, group_id: uuid.UUID, data: Any
) -> Dict[str, Any]:
    group = await _get_group(db, group_id)
    allowed_from, to_status = _DECISIONS[data.decision]
    if group.status not in allowed_from:
        raise BadRequestError(
            f"Cannot apply '{data.decision}' while group status is '{group.status}'"
        )
    approval = CorporateGroupApproval(
        group_id=group_id,
        decided_by=user.id,
        decided_by_name=_actor_name(user),
        decision=data.decision,
        from_status=group.status,
        to_status=to_status,
        note=data.note,
    )
    db.add(approval)
    group.status = to_status
    if to_status in ("rejected", "cancelled"):
        invoice = await _latest_invoice(db, group_id)
        if invoice.paid_paisa == 0:
            invoice.status = "cancelled"
    await db.commit()
    await db.refresh(group)
    return await _detail_dict(db, group)


async def get_invoice(
    db: AsyncSession, user: CurrentUser, group_id: uuid.UUID
) -> Dict[str, Any]:
    group = await _get_group(db, group_id)
    await _assert_visible(db, group, user)
    invoice = await _latest_invoice(db, group_id)
    if invoice.status != "cancelled":
        total, paid, _balance = await _totals(db, group_id)
        _refresh_invoice(invoice, total, paid)
        await db.commit()
        await db.refresh(invoice)
    return _invoice_dict(invoice)


async def record_payment(
    db: AsyncSession, user: CurrentUser, group_id: uuid.UUID, data: Any
) -> Dict[str, Any]:
    group = await _get_group(db, group_id)
    _assert_can_manage(db, group, user)
    if group.status in ("rejected", "cancelled"):
        raise BadRequestError("Cannot record payments for a rejected or cancelled group")
    invoice = await _latest_invoice(db, group_id)
    total, paid, balance = await _totals(db, group_id)
    amount = _bdt_to_paisa(data.amount_bdt)
    if amount <= 0:
        raise BadRequestError("Payment amount must be greater than zero")
    if amount > balance:
        raise BadRequestError(
            f"Payment of {_paisa_to_bdt(amount)} BDT exceeds the outstanding "
            f"balance of {_paisa_to_bdt(balance)} BDT"
        )
    shares: Dict[str, int] = {}
    if data.split_shares_bdt:
        for member_id, share_bdt in data.split_shares_bdt.items():
            shares[str(member_id)] = _bdt_to_paisa(float(share_bdt))
        if sum(shares.values()) != amount:
            raise BadRequestError("Split shares must add up to the payment amount")
    if data.paid_by_member_id is not None:
        member = await db.get(CorporateGroupMember, data.paid_by_member_id)
        if member is None or member.group_id != group_id:
            raise NotFoundError("Paying member not found in this group")
    payment = CorporateGroupPayment(
        group_id=group_id,
        invoice_id=invoice.id,
        paid_by_member_id=data.paid_by_member_id,
        paid_by_user_id=user.id,
        payment_method=data.payment_method,
        amount_paisa=amount,
        currency="BDT",
        transaction_reference=data.transaction_reference,
        status="completed",
        split_shares=shares,
        note=data.note,
    )
    db.add(payment)
    await db.flush()
    if invoice.advance_paisa == 0:
        invoice.advance_paisa = amount
    total, paid, _balance = await _totals(db, group_id)
    _refresh_invoice(invoice, total, paid)
    await db.commit()
    await db.refresh(payment)
    return _payment_dict(payment)
