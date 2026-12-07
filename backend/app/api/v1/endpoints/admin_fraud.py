"""
Admin Fraud Detection, Manual Review Queue, Case Investigation & Rule Builder Endpoints
(/api/v1/admin/fraud/...).
"""

from datetime import datetime, timezone
import logging
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin_permission
from app.api.v1.endpoints.admin_portal import write_admin_audit_log
from app.core.exceptions import BadRequestError, NotFoundError
from app.models.booking import Booking, BookingEvent
from app.models.fraud import (
    FRAUD_CASE_STATUSES,
    FRAUD_RISK_LEVELS,
    FraudCase,
    FraudDetectionLog,
    FraudRule,
    SuspiciousActivity,
)
from app.models.payment import Payment
from app.models.user import AccountProfile, Agency, UserProfile
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services.fraud_engine import FraudEngine, classify_risk_level

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/fraud", tags=["Admin Fraud & Risk Engine"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class FraudCaseCreateRequest(BaseModel):
    entity_type: str = Field(..., pattern="^(booking|payment|user|agency)$")
    entity_id: uuid.UUID
    user_id: Optional[uuid.UUID] = None
    booking_id: Optional[uuid.UUID] = None
    payment_id: Optional[uuid.UUID] = None
    agency_id: Optional[uuid.UUID] = None
    risk_score: Optional[float] = Field(None, ge=0.0, le=100.0)
    summary: str = Field(..., min_length=3, max_length=500)
    status: str = Field("on_hold")
    score_breakdown: Dict[str, Any] = Field(default_factory=dict)


class FraudCaseActionRequest(BaseModel):
    notes: Optional[str] = Field(None, max_length=1000)
    reason: Optional[str] = Field(None, max_length=1000)


class FraudRuleItemInput(BaseModel):
    id: Optional[uuid.UUID] = None
    code: str = Field(..., min_length=2, max_length=100)
    name: str = Field(..., min_length=2, max_length=200)
    category: str = Field(..., pattern="^(booking|payment|account|agency)$")
    description: Optional[str] = None
    condition_config: Dict[str, Any] = Field(default_factory=dict)
    weight: float = Field(15.0, ge=0.0, le=100.0)
    severity: str = Field("medium", pattern="^(low|medium|high|critical)$")
    action_on_trigger: str = Field("manual_review", pattern="^(allow|flag|manual_review|on_hold|escalate)$")
    is_active: bool = True


class FraudEvaluateRequest(BaseModel):
    entity_type: str = Field("booking", pattern="^(booking|payment|user|agency)$")
    entity_id: Optional[uuid.UUID] = None
    user_id: Optional[uuid.UUID] = None
    booking_id: Optional[uuid.UUID] = None
    payment_id: Optional[uuid.UUID] = None
    agency_id: Optional[uuid.UUID] = None
    amount_bdt: float = Field(0.0, ge=0.0)
    discount_bdt: float = Field(0.0, ge=0.0)
    ip_address: Optional[str] = None
    device_fingerprint: Optional[str] = None
    user_agent: Optional[str] = None
    billing_email: Optional[str] = None
    billing_phone: Optional[str] = None
    passengers: List[Dict[str, Any]] = Field(default_factory=list)
    extra_signals: Dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Serializers
# ---------------------------------------------------------------------------

def _serialize_case(c: FraudCase) -> Dict[str, Any]:
    return {
        "id": str(c.id),
        "case_number": c.case_number,
        "entity_type": c.entity_type,
        "entity_id": str(c.entity_id),
        "user_id": str(c.user_id) if c.user_id else None,
        "booking_id": str(c.booking_id) if c.booking_id else None,
        "payment_id": str(c.payment_id) if c.payment_id else None,
        "agency_id": str(c.agency_id) if c.agency_id else None,
        "risk_score": round(float(c.risk_score or 0.0), 2),
        "risk_level": c.risk_level,
        "status": c.status,
        "summary": c.summary,
        "score_breakdown": c.score_breakdown or {},
        "assigned_to": str(c.assigned_to) if c.assigned_to else None,
        "escalation_level": int(c.escalation_level or 0),
        "resolution_notes": c.resolution_notes,
        "decided_by": str(c.decided_by) if c.decided_by else None,
        "decided_at": c.decided_at.isoformat() if c.decided_at else None,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def _serialize_rule(r: FraudRule) -> Dict[str, Any]:
    return {
        "id": str(r.id),
        "code": r.code,
        "name": r.name,
        "category": r.category,
        "description": r.description,
        "condition_config": r.condition_config or {},
        "weight": float(r.weight),
        "severity": r.severity,
        "action_on_trigger": r.action_on_trigger,
        "is_active": bool(r.is_active),
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


# ---------------------------------------------------------------------------
# Alerts & Risk Score Lookup
# ---------------------------------------------------------------------------

@router.get("/alerts", response_model=StandardResponse[Dict[str, Any]])
async def list_fraud_alerts(
    risk_level: Optional[str] = Query(None),
    entity_type: Optional[str] = Query(None),
    user_id: Optional[uuid.UUID] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    current_user: CurrentUser = Depends(require_admin_permission("fraud.view")),
    db: AsyncSession = Depends(get_db),
):
    """Live Fraud Alerts combining `fraud_detection_logs` and `suspicious_activities`."""
    log_stmt = select(FraudDetectionLog).order_by(FraudDetectionLog.created_at.desc()).limit(limit)
    act_stmt = select(SuspiciousActivity).order_by(SuspiciousActivity.created_at.desc()).limit(limit)

    if risk_level and risk_level.lower() != "all":
        if risk_level not in FRAUD_RISK_LEVELS:
            raise BadRequestError(f"Invalid risk_level '{risk_level}'")
        log_stmt = log_stmt.where(FraudDetectionLog.risk_level == risk_level)
        act_stmt = act_stmt.where(SuspiciousActivity.severity == risk_level)

    if entity_type and entity_type.lower() != "all":
        log_stmt = log_stmt.where(FraudDetectionLog.entity_type == entity_type)
        act_stmt = act_stmt.where(SuspiciousActivity.entity_type == entity_type)

    if user_id is not None:
        log_stmt = log_stmt.where(FraudDetectionLog.user_id == user_id)
        act_stmt = act_stmt.where(SuspiciousActivity.user_id == user_id)

    logs = (await db.execute(log_stmt)).scalars().all()
    activities = (await db.execute(act_stmt)).scalars().all()

    open_cases_count = (
        await db.execute(
            select(func.count(FraudCase.id)).where(
                FraudCase.status.in_(["open", "on_hold", "under_investigation", "escalated"])
            )
        )
    ).scalar() or 0
    on_hold_count = (
        await db.execute(select(func.count(FraudCase.id)).where(FraudCase.status == "on_hold"))
    ).scalar() or 0

    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Live fraud alerts retrieved",
        data={
            "summary": {
                "total_logs": len(logs),
                "flagged_logs": sum(1 for l in logs if l.is_flagged),
                "suspicious_activities": len(activities),
                "open_cases": int(open_cases_count),
                "on_hold_queue": int(on_hold_count),
                "critical_alerts": sum(1 for l in logs if l.risk_level == "critical"),
                "high_alerts": sum(1 for l in logs if l.risk_level == "high"),
            },
            "detection_logs": [
                {
                    "id": str(l.id),
                    "entity_type": l.entity_type,
                    "entity_id": str(l.entity_id),
                    "user_id": str(l.user_id) if l.user_id else None,
                    "booking_id": str(l.booking_id) if l.booking_id else None,
                    "payment_id": str(l.payment_id) if l.payment_id else None,
                    "agency_id": str(l.agency_id) if l.agency_id else None,
                    "fraud_score": round(float(l.fraud_score or 0.0), 2),
                    "risk_level": l.risk_level,
                    "booking_risk_score": round(float(l.booking_risk_score or 0.0), 2),
                    "payment_risk_score": round(float(l.payment_risk_score or 0.0), 2),
                    "account_agency_risk_score": round(float(l.account_agency_risk_score or 0.0), 2),
                    "fraud_indicators": l.fraud_indicators or {},
                    "is_flagged": bool(l.is_flagged),
                    "action_taken": l.action_taken,
                    "ip_address": l.ip_address,
                    "device_fingerprint": l.device_fingerprint,
                    "created_at": l.created_at.isoformat() if l.created_at else None,
                }
                for l in logs
            ],
            "suspicious_activities": [
                {
                    "id": str(a.id),
                    "activity_type": a.activity_type,
                    "user_id": str(a.user_id) if a.user_id else None,
                    "agency_id": str(a.agency_id) if a.agency_id else None,
                    "entity_type": a.entity_type,
                    "entity_id": str(a.entity_id) if a.entity_id else None,
                    "description": a.description,
                    "ip_address": a.ip_address,
                    "location": a.location,
                    "device_id": a.device_id,
                    "severity": a.severity,
                    "risk_score": round(float(a.risk_score or 0.0), 2),
                    "indicators": a.indicators or [],
                    "is_investigated": bool(a.is_investigated),
                    "investigation_notes": a.investigation_notes,
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in activities
            ],
        },
    )


@router.get("/users/{user_id}/score", response_model=StandardResponse[Dict[str, Any]])
async def get_user_fraud_score(
    user_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("fraud.view")),
    db: AsyncSession = Depends(get_db),
):
    """Return real computed risk score, risk level, and letter grade for a user."""
    profile = await FraudEngine.get_user_risk_profile(db, user_id)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="User fraud risk score computed",
        data=profile,
    )


@router.post("/evaluate", response_model=StandardResponse[Dict[str, Any]])
async def evaluate_fraud_risk(
    payload: FraudEvaluateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("fraud.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Run the 0-100 risk engine against supplied booking/payment/account/agency signals."""
    entity_id = payload.entity_id or payload.booking_id or payload.payment_id or payload.user_id or uuid.uuid4()
    res = await FraudEngine.evaluate_signals(
        db,
        entity_type=payload.entity_type,
        entity_id=entity_id,
        user_id=payload.user_id,
        booking_id=payload.booking_id,
        payment_id=payload.payment_id,
        agency_id=payload.agency_id,
        amount_bdt=payload.amount_bdt,
        discount_bdt=payload.discount_bdt,
        ip_address=payload.ip_address,
        device_fingerprint=payload.device_fingerprint,
        user_agent=payload.user_agent,
        billing_email=payload.billing_email,
        billing_phone=payload.billing_phone,
        passengers=payload.passengers,
        extra_signals=payload.extra_signals,
        persist_records=True,
    )

    if res.placed_on_hold and payload.booking_id:
        booking = (await db.execute(select(Booking).where(Booking.id == payload.booking_id))).scalar_one_or_none()
        if booking and booking.status not in ("cancelled", "refunded", "completed"):
            now = datetime.now(timezone.utc)
            booking.status = "on_hold"
            booking.held_at = now
            db.add(
                BookingEvent(
                    type="fraud_hold",
                    booking_id=booking.id,
                    actor_id=current_user.id,
                    payload={"fraud_score": res.score, "case_number": res.case_number},
                    created_at=now,
                )
            )

    await db.commit()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Fraud risk evaluation completed",
        data={
            "score": res.score,
            "risk_level": res.risk_level,
            "grade": res.grade,
            "booking_risk_score": res.booking_risk_score,
            "payment_risk_score": res.payment_risk_score,
            "account_agency_risk_score": res.account_agency_risk_score,
            "indicators": res.indicators,
            "triggered_rule_codes": res.triggered_rule_codes,
            "action_taken": res.action_taken,
            "placed_on_hold": res.placed_on_hold,
            "case_id": str(res.case_id) if res.case_id else None,
            "case_number": res.case_number,
            "log_id": str(res.log_id) if res.log_id else None,
        },
    )


# ---------------------------------------------------------------------------
# Cases & Manual Review Queue
# ---------------------------------------------------------------------------

@router.get("/cases", response_model=StandardResponse[Dict[str, Any]])
async def list_fraud_cases(
    status_filter: Optional[str] = Query(None, alias="status"),
    risk_level: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: CurrentUser = Depends(require_admin_permission("fraud.view")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(FraudCase)
    if status_filter and status_filter.lower() != "all":
        if status_filter not in FRAUD_CASE_STATUSES:
            raise BadRequestError(f"Invalid case status '{status_filter}'")
        stmt = stmt.where(FraudCase.status == status_filter)
    if risk_level and risk_level.lower() != "all":
        if risk_level not in FRAUD_RISK_LEVELS:
            raise BadRequestError(f"Invalid risk_level '{risk_level}'")
        stmt = stmt.where(FraudCase.risk_level == risk_level)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        stmt = stmt.where(or_(FraudCase.case_number.ilike(pat), FraudCase.summary.ilike(pat)))

    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar() or 0
    rows = (
        await db.execute(
            stmt.order_by(FraudCase.risk_score.desc(), FraudCase.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()

    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"Retrieved {len(rows)} fraud cases",
        data={
            "items": [_serialize_case(c) for c in rows],
            "total": int(total),
            "page": page,
            "page_size": page_size,
            "total_pages": max(1, (int(total) + page_size - 1) // page_size),
        },
    )


@router.post("/cases", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_fraud_case(
    payload: FraudCaseCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("fraud.manage")),
    db: AsyncSession = Depends(get_db),
):
    if payload.status not in FRAUD_CASE_STATUSES:
        raise BadRequestError(f"Invalid case status '{payload.status}'")

    score = payload.risk_score
    breakdown = dict(payload.score_breakdown or {})
    if score is None:
        eval_res = await FraudEngine.evaluate_signals(
            db,
            entity_type=payload.entity_type,
            entity_id=payload.entity_id,
            user_id=payload.user_id,
            booking_id=payload.booking_id,
            payment_id=payload.payment_id,
            agency_id=payload.agency_id,
            persist_records=False,
        )
        score = eval_res.score
        breakdown = {
            "total_score": eval_res.score,
            "booking_risk": eval_res.booking_risk_score,
            "payment_risk": eval_res.payment_risk_score,
            "account_agency_risk": eval_res.account_agency_risk_score,
            "triggered_rules": eval_res.indicators,
        }

    risk_level = classify_risk_level(float(score))
    case = FraudCase(
        case_number=f"FRD-{datetime.now(timezone.utc).strftime('%y%m%d')}-{uuid.uuid4().hex[:5].upper()}",
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        user_id=payload.user_id,
        booking_id=payload.booking_id,
        payment_id=payload.payment_id,
        agency_id=payload.agency_id,
        risk_score=float(score),
        risk_level=risk_level,
        status=payload.status,
        summary=payload.summary.strip(),
        score_breakdown=breakdown,
        assigned_to=current_user.id,
    )
    db.add(case)
    await db.flush()

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="FRAUD_CASE_CREATED",
        module="FRAUD",
        entity_type="FraudCase",
        entity_id=str(case.id),
        details={"case_number": case.case_number, "risk_score": case.risk_score, "risk_level": risk_level},
        request=request,
    )
    await db.commit()
    await db.refresh(case)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Fraud investigation case created",
        data=_serialize_case(case),
    )


@router.get("/cases/{case_id}", response_model=StandardResponse[Dict[str, Any]])
async def get_fraud_case_detail(
    case_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("fraud.view")),
    db: AsyncSession = Depends(get_db),
):
    case = (await db.execute(select(FraudCase).where(FraudCase.id == case_id))).scalar_one_or_none()
    if not case:
        raise NotFoundError("FraudCase", case_id)

    logs = (
        await db.execute(
            select(FraudDetectionLog)
            .where(FraudDetectionLog.entity_id == case.entity_id)
            .order_by(FraudDetectionLog.created_at.desc())
            .limit(10)
        )
    ).scalars().all()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Fraud case retrieved",
        data={
            **_serialize_case(case),
            "related_logs": [
                {
                    "id": str(l.id),
                    "fraud_score": l.fraud_score,
                    "risk_level": l.risk_level,
                    "action_taken": l.action_taken,
                    "fraud_indicators": l.fraud_indicators,
                    "created_at": l.created_at.isoformat() if l.created_at else None,
                }
                for l in logs
            ],
        },
    )


async def _transition_fraud_case(
    *,
    case_id: uuid.UUID,
    action: str,
    notes: Optional[str],
    actor: CurrentUser,
    request: Request,
    db: AsyncSession,
) -> Dict[str, Any]:
    case = (await db.execute(select(FraudCase).where(FraudCase.id == case_id))).scalar_one_or_none()
    if not case:
        raise NotFoundError("FraudCase", case_id)

    now = datetime.now(timezone.utc)
    note_text = (notes or "").strip()

    if action == "hold":
        case.status = "on_hold"
        if case.booking_id:
            bk = (await db.execute(select(Booking).where(Booking.id == case.booking_id))).scalar_one_or_none()
            if bk:
                bk.status = "on_hold"
                bk.held_at = now
                db.add(
                    BookingEvent(
                        booking_id=bk.id,
                        type="fraud_hold",
                        actor_id=actor.id,
                        payload={"case_number": case.case_number, "notes": note_text},
                        created_at=now,
                    )
                )
    elif action == "approve":
        case.status = "approved"
        case.decided_by = actor.id
        case.decided_at = now
        if case.booking_id:
            bk = (await db.execute(select(Booking).where(Booking.id == case.booking_id))).scalar_one_or_none()
            if bk and bk.status == "on_hold":
                bk.status = "confirmed"
                bk.confirmed_at = bk.confirmed_at or now
                db.add(
                    BookingEvent(
                        booking_id=bk.id,
                        type="fraud_cleared",
                        actor_id=actor.id,
                        payload={"case_number": case.case_number, "notes": note_text},
                        created_at=now,
                    )
                )
    elif action == "reject":
        case.status = "rejected"
        case.decided_by = actor.id
        case.decided_at = now
        if case.booking_id:
            bk = (await db.execute(select(Booking).where(Booking.id == case.booking_id))).scalar_one_or_none()
            if bk:
                bk.status = "cancelled"
                bk.rejected_at = now
                bk.cancelled_at = now
                db.add(
                    BookingEvent(
                        booking_id=bk.id,
                        type="fraud_rejected",
                        actor_id=actor.id,
                        payload={"case_number": case.case_number, "notes": note_text},
                        created_at=now,
                    )
                )
    elif action == "block-payment":
        case.status = "payment_blocked"
        case.decided_by = actor.id
        case.decided_at = now
        if case.payment_id:
            pay = (await db.execute(select(Payment).where(Payment.id == case.payment_id))).scalar_one_or_none()
            if pay:
                pay.status = "failed"
                pay.error_message = note_text or f"Blocked due to fraud case {case.case_number}"
        if case.booking_id:
            bk = (await db.execute(select(Booking).where(Booking.id == case.booking_id))).scalar_one_or_none()
            if bk and bk.status not in ("cancelled", "refunded"):
                bk.status = "on_hold"
                bk.held_at = now
    elif action == "suspend-account":
        case.status = "account_suspended"
        case.decided_by = actor.id
        case.decided_at = now
        if case.user_id:
            acct = (
                await db.execute(select(AccountProfile).where(AccountProfile.id == case.user_id))
            ).scalar_one_or_none()
            if acct:
                acct.status = "suspended"
            prof = (await db.execute(select(UserProfile).where(UserProfile.id == case.user_id))).scalar_one_or_none()
            if prof:
                meta = dict(prof.profile_metadata or {})
                meta["fraud_suspended"] = True
                meta["fraud_case_number"] = case.case_number
                prof.profile_metadata = meta
        if case.agency_id:
            ag = (await db.execute(select(Agency).where(Agency.id == case.agency_id))).scalar_one_or_none()
            if ag:
                ag.status = "suspended"
                ag.verification_status = "suspended"
    elif action == "escalate":
        case.status = "escalated"
        case.escalation_level = int(case.escalation_level or 0) + 1
    else:
        raise BadRequestError(f"Unsupported fraud case action '{action}'")

    if note_text:
        case.resolution_notes = note_text

    await write_admin_audit_log(
        db,
        actor=actor,
        action=f"FRAUD_CASE_{action.upper().replace('-', '_')}",
        module="FRAUD",
        entity_type="FraudCase",
        entity_id=str(case.id),
        details={"case_number": case.case_number, "new_status": case.status, "notes": note_text},
        request=request,
    )
    await db.commit()
    await db.refresh(case)
    return _serialize_case(case)


@router.post("/cases/{case_id}/hold", response_model=StandardResponse[Dict[str, Any]])
async def hold_fraud_case(
    case_id: uuid.UUID,
    request: Request,
    payload: Optional[FraudCaseActionRequest] = None,
    current_user: CurrentUser = Depends(require_admin_permission("fraud.manage")),
    db: AsyncSession = Depends(get_db),
):
    data = await _transition_fraud_case(
        case_id=case_id,
        action="hold",
        notes=(payload.notes or payload.reason) if payload else None,
        actor=current_user,
        request=request,
        db=db,
    )
    return StandardResponse[Dict[str, Any]](success=True, message="Fraud case placed on hold", data=data)


@router.post("/cases/{case_id}/approve", response_model=StandardResponse[Dict[str, Any]])
async def approve_fraud_case(
    case_id: uuid.UUID,
    request: Request,
    payload: Optional[FraudCaseActionRequest] = None,
    current_user: CurrentUser = Depends(require_admin_permission("fraud.manage")),
    db: AsyncSession = Depends(get_db),
):
    data = await _transition_fraud_case(
        case_id=case_id,
        action="approve",
        notes=(payload.notes or payload.reason) if payload else None,
        actor=current_user,
        request=request,
        db=db,
    )
    return StandardResponse[Dict[str, Any]](success=True, message="Fraud case approved and released", data=data)


@router.post("/cases/{case_id}/reject", response_model=StandardResponse[Dict[str, Any]])
async def reject_fraud_case(
    case_id: uuid.UUID,
    request: Request,
    payload: Optional[FraudCaseActionRequest] = None,
    current_user: CurrentUser = Depends(require_admin_permission("fraud.manage")),
    db: AsyncSession = Depends(get_db),
):
    data = await _transition_fraud_case(
        case_id=case_id,
        action="reject",
        notes=(payload.notes or payload.reason) if payload else None,
        actor=current_user,
        request=request,
        db=db,
    )
    return StandardResponse[Dict[str, Any]](success=True, message="Fraud case rejected", data=data)


@router.post("/cases/{case_id}/block-payment", response_model=StandardResponse[Dict[str, Any]])
async def block_payment_fraud_case(
    case_id: uuid.UUID,
    request: Request,
    payload: Optional[FraudCaseActionRequest] = None,
    current_user: CurrentUser = Depends(require_admin_permission("fraud.manage")),
    db: AsyncSession = Depends(get_db),
):
    data = await _transition_fraud_case(
        case_id=case_id,
        action="block-payment",
        notes=(payload.notes or payload.reason) if payload else None,
        actor=current_user,
        request=request,
        db=db,
    )
    return StandardResponse[Dict[str, Any]](success=True, message="Payment blocked for fraud case", data=data)


@router.post("/cases/{case_id}/suspend-account", response_model=StandardResponse[Dict[str, Any]])
async def suspend_account_fraud_case(
    case_id: uuid.UUID,
    request: Request,
    payload: Optional[FraudCaseActionRequest] = None,
    current_user: CurrentUser = Depends(require_admin_permission("fraud.manage")),
    db: AsyncSession = Depends(get_db),
):
    data = await _transition_fraud_case(
        case_id=case_id,
        action="suspend-account",
        notes=(payload.notes or payload.reason) if payload else None,
        actor=current_user,
        request=request,
        db=db,
    )
    return StandardResponse[Dict[str, Any]](success=True, message="Account suspended for fraud case", data=data)


@router.post("/cases/{case_id}/escalate", response_model=StandardResponse[Dict[str, Any]])
async def escalate_fraud_case(
    case_id: uuid.UUID,
    request: Request,
    payload: Optional[FraudCaseActionRequest] = None,
    current_user: CurrentUser = Depends(require_admin_permission("fraud.manage")),
    db: AsyncSession = Depends(get_db),
):
    data = await _transition_fraud_case(
        case_id=case_id,
        action="escalate",
        notes=(payload.notes or payload.reason) if payload else None,
        actor=current_user,
        request=request,
        db=db,
    )
    return StandardResponse[Dict[str, Any]](success=True, message="Fraud case escalated", data=data)


# ---------------------------------------------------------------------------
# Fraud Rule Builder (GET/PUT /admin/fraud/rules)
# ---------------------------------------------------------------------------

@router.get("/rules", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_fraud_rules(
    category: Optional[str] = Query(None),
    current_user: CurrentUser = Depends(require_admin_permission("fraud.view")),
    db: AsyncSession = Depends(get_db),
):
    rules = await FraudEngine.ensure_default_rules(db)
    await db.commit()
    if category and category.lower() != "all":
        rules = [r for r in rules if r.category == category]
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message=f"Retrieved {len(rules)} fraud rules",
        data=[_serialize_rule(r) for r in rules],
    )


@router.put("/rules", response_model=StandardResponse[List[Dict[str, Any]]])
async def upsert_fraud_rules(
    payload: List[FraudRuleItemInput],
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("fraud.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Create or update fraud rules in bulk from the Fraud Rule Builder."""
    await FraudEngine.ensure_default_rules(db)
    updated_rules: List[FraudRule] = []
    for item in payload:
        existing = (
            await db.execute(
                select(FraudRule).where(
                    or_(FraudRule.id == item.id, FraudRule.code == item.code) if item.id else FraudRule.code == item.code
                )
            )
        ).scalar_one_or_none()
        if existing:
            existing.name = item.name
            existing.category = item.category
            existing.description = item.description
            existing.condition_config = item.condition_config
            existing.weight = item.weight
            existing.severity = item.severity
            existing.action_on_trigger = item.action_on_trigger
            existing.is_active = item.is_active
            existing.updated_by = current_user.id
            updated_rules.append(existing)
        else:
            rule = FraudRule(
                code=item.code,
                name=item.name,
                category=item.category,
                description=item.description,
                condition_config=item.condition_config,
                weight=item.weight,
                severity=item.severity,
                action_on_trigger=item.action_on_trigger,
                is_active=item.is_active,
                created_by=current_user.id,
                updated_by=current_user.id,
            )
            db.add(rule)
            updated_rules.append(rule)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="FRAUD_RULES_UPDATED",
        module="FRAUD",
        entity_type="FraudRule",
        entity_id="bulk",
        details={"count": len(updated_rules), "codes": [r.code for r in updated_rules]},
        request=request,
    )
    await db.commit()
    all_rules = (await db.execute(select(FraudRule).order_by(FraudRule.category, FraudRule.code))).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message="Fraud rules updated",
        data=[_serialize_rule(r) for r in all_rules],
    )
