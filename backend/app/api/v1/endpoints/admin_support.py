"""
Admin Support Center & Live Chat Workspace Endpoints (/api/v1/admin/support/...).
Supports all 12 operational categories, priorities, statuses, R2 file attachments,
auto-assignment, SLA timers, CSAT surveys, WebSocket live broadcast, and analytics.
"""

from datetime import datetime, timezone
import logging
import os
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db, require_admin_permission
from app.api.v1.endpoints.admin_portal import write_admin_audit_log
from app.core.config import settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.models.support import (
    SUPPORT_CATEGORIES,
    SUPPORT_PRIORITIES,
    SUPPORT_STATUSES,
    SupportTicket,
    TicketMessage,
)
from app.models.user import AdminUser, UserProfile
from app.schemas.common import StandardResponse
from app.schemas.storage import AllowedEntityType, PresignedUploadRequest
from app.schemas.user import CurrentUser
from app.services.storage_service import StorageService
from app.tasks.support_tasks import (
    auto_assign_ticket_in_session,
    check_support_sla_timers_async,
    compute_sla_deadlines,
    send_support_csat_survey_async,
)
from app.websockets.connection_manager import ws_manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/support", tags=["Admin Support Center"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class AttachmentItem(BaseModel):
    key: str
    file_name: str
    mime_type: str = "application/octet-stream"
    size_bytes: int = 0
    url: Optional[str] = None


class SupportTicketCreateRequest(BaseModel):
    user_id: Optional[uuid.UUID] = None
    user_name: str = Field("Customer", min_length=1, max_length=150)
    user_email: Optional[str] = None
    booking_id: Optional[uuid.UUID] = None
    subject: str = Field(..., min_length=2, max_length=300)
    description: Optional[str] = Field(None, max_length=5000)
    category: str = Field("general_inquiry")
    priority: str = Field("normal")
    status: str = Field("open")
    assigned_to: Optional[uuid.UUID] = None
    auto_assign: bool = True
    tags: List[str] = Field(default_factory=list)
    attachments: List[AttachmentItem] = Field(default_factory=list)


class TicketAssignRequest(BaseModel):
    assigned_to: Optional[uuid.UUID] = None
    assigned_team: Optional[str] = None
    auto_assign: bool = False


class TicketMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=5000)
    attachments: List[AttachmentItem] = Field(default_factory=list)


class TicketMergeRequest(BaseModel):
    target_ticket_id: uuid.UUID
    note: Optional[str] = Field(None, max_length=500)


class TicketForwardRequest(BaseModel):
    forward_to: str = Field(..., min_length=2, max_length=200)
    note: Optional[str] = Field(None, max_length=1000)


class TicketEscalateRequest(BaseModel):
    reason: str = Field(..., min_length=2, max_length=500)
    priority: Optional[str] = Field(None)


class TicketCloseRequest(BaseModel):
    resolution_note: Optional[str] = Field(None, max_length=1000)
    send_csat: bool = True


class TicketReopenRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=500)


class TicketCsatRequest(BaseModel):
    score: int = Field(..., ge=1, le=5)
    comment: Optional[str] = Field(None, max_length=1000)


# ---------------------------------------------------------------------------
# Serialization & Helpers
# ---------------------------------------------------------------------------

def _generate_ticket_number() -> str:
    stamp = datetime.now(timezone.utc).strftime("%y%m%d")
    return f"TKT-{stamp}-{uuid.uuid4().hex[:5].upper()}"


def _serialize_message(m: TicketMessage) -> Dict[str, Any]:
    return {
        "id": str(m.id),
        "ticket_id": str(m.ticket_id),
        "user_id": str(m.user_id) if m.user_id else None,
        "sender_name": m.sender_name,
        "sender_type": m.sender_type,
        "message": m.message,
        "is_internal": bool(m.is_internal),
        "attachments": m.attachments or [],
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


def _compute_sla_remaining_minutes(due: Optional[datetime]) -> Optional[int]:
    if not due:
        return None
    target = due if due.tzinfo else due.replace(tzinfo=timezone.utc)
    delta = (target - datetime.now(timezone.utc)).total_seconds() / 60.0
    return int(round(delta))


def _serialize_ticket(t: SupportTicket, include_messages: bool = False) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    res_due = t.sla_resolution_due_at
    if res_due and res_due.tzinfo is None:
        res_due = res_due.replace(tzinfo=timezone.utc)
    first_due = t.sla_first_response_due_at
    if first_due and first_due.tzinfo is None:
        first_due = first_due.replace(tzinfo=timezone.utc)

    is_active = t.status not in ("resolved", "closed")
    live_breached = bool(t.sla_breached) or (
        is_active
        and (
            (t.first_responded_at is None and first_due is not None and now > first_due)
            or (res_due is not None and now > res_due)
        )
    )

    payload: Dict[str, Any] = {
        "id": str(t.id),
        "ticket_number": t.ticket_number,
        "user_id": str(t.user_id),
        "user_name": t.user_name,
        "user_email": t.user_email,
        "booking_id": str(t.booking_id) if t.booking_id else None,
        "subject": t.subject,
        "description": t.description,
        "category": t.category,
        "priority": t.priority,
        "status": t.status,
        "assigned_to": str(t.assigned_to) if t.assigned_to else None,
        "assigned_to_name": t.assigned_to_name,
        "assigned_team": t.assigned_team,
        "escalation_level": int(t.escalation_level or 0),
        "escalated_reason": t.escalated_reason,
        "merged_into_ticket_id": str(t.merged_into_ticket_id) if t.merged_into_ticket_id else None,
        "forwarded_to": t.forwarded_to,
        "sla_first_response_due_at": t.sla_first_response_due_at.isoformat() if t.sla_first_response_due_at else None,
        "sla_resolution_due_at": t.sla_resolution_due_at.isoformat() if t.sla_resolution_due_at else None,
        "sla_remaining_minutes": _compute_sla_remaining_minutes(t.sla_resolution_due_at) if is_active else 0,
        "first_responded_at": t.first_responded_at.isoformat() if t.first_responded_at else None,
        "sla_breached": live_breached,
        "sla_breached_at": t.sla_breached_at.isoformat() if t.sla_breached_at else None,
        "csat_sent": bool(t.csat_sent),
        "csat_sent_at": t.csat_sent_at.isoformat() if t.csat_sent_at else None,
        "csat_score": t.csat_score,
        "csat_comment": t.csat_comment,
        "csat_submitted_at": t.csat_submitted_at.isoformat() if t.csat_submitted_at else None,
        "tags": t.tags or [],
        "metadata": t.ticket_metadata or {},
        "resolved_at": t.resolved_at.isoformat() if t.resolved_at else None,
        "closed_at": t.closed_at.isoformat() if t.closed_at else None,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }
    if include_messages:
        payload["messages"] = [_serialize_message(m) for m in (t.messages or [])]
    return payload


async def _broadcast_ticket_event(ticket_id: uuid.UUID, event_type: str, data: Dict[str, Any]) -> None:
    try:
        channel = f"support_ticket:{ticket_id}"
        await ws_manager.broadcast_to_channel(
            channel,
            {
                "type": event_type,
                "ticket_id": str(ticket_id),
                "data": data,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )
    except Exception as exc:
        logger.debug(f"Support WS broadcast skipped: {exc}")


# ---------------------------------------------------------------------------
# Ticket Listing & Creation
# ---------------------------------------------------------------------------

@router.get("/categories", response_model=StandardResponse[List[str]])
async def list_support_categories(
    current_user: CurrentUser = Depends(require_admin_permission("support.view")),
):
    return StandardResponse[List[str]](
        success=True,
        message="Supported ticket categories retrieved",
        data=list(SUPPORT_CATEGORIES),
    )


@router.get("/tickets", response_model=StandardResponse[Dict[str, Any]])
async def list_support_tickets(
    category: Optional[str] = Query(None),
    priority: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    assigned_to: Optional[uuid.UUID] = Query(None),
    sla_breached: Optional[bool] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: CurrentUser = Depends(require_admin_permission("support.view")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(SupportTicket)
    if category and category.lower() != "all":
        if category not in SUPPORT_CATEGORIES:
            raise BadRequestError(f"Unsupported support category '{category}'")
        stmt = stmt.where(SupportTicket.category == category)
    if priority and priority.lower() != "all":
        if priority not in SUPPORT_PRIORITIES:
            raise BadRequestError(f"Unsupported priority '{priority}'")
        stmt = stmt.where(SupportTicket.priority == priority)
    if status_filter and status_filter.lower() != "all":
        if status_filter not in SUPPORT_STATUSES:
            raise BadRequestError(f"Unsupported status '{status_filter}'")
        stmt = stmt.where(SupportTicket.status == status_filter)
    if assigned_to is not None:
        stmt = stmt.where(SupportTicket.assigned_to == assigned_to)
    if sla_breached is not None:
        stmt = stmt.where(SupportTicket.sla_breached.is_(sla_breached))
    if search and search.strip():
        pat = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                SupportTicket.ticket_number.ilike(pat),
                SupportTicket.subject.ilike(pat),
                SupportTicket.user_name.ilike(pat),
                SupportTicket.user_email.ilike(pat),
            )
        )

    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar() or 0
    rows = (
        await db.execute(
            stmt.options(selectinload(SupportTicket.messages))
            .order_by(SupportTicket.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()

    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"Retrieved {len(rows)} support tickets",
        data={
            "items": [_serialize_ticket(t, include_messages=True) for t in rows],
            "total": int(total),
            "page": page,
            "page_size": page_size,
            "total_pages": max(1, (int(total) + page_size - 1) // page_size),
            "categories": list(SUPPORT_CATEGORIES),
        },
    )


@router.post("/tickets", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_support_ticket(
    payload: SupportTicketCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("support.manage")),
    db: AsyncSession = Depends(get_db),
):
    if payload.category not in SUPPORT_CATEGORIES:
        raise BadRequestError(f"Invalid category '{payload.category}'. Must be one of {SUPPORT_CATEGORIES}")
    if payload.priority not in SUPPORT_PRIORITIES:
        raise BadRequestError(f"Invalid priority '{payload.priority}'")
    if payload.status not in SUPPORT_STATUSES:
        raise BadRequestError(f"Invalid status '{payload.status}'")

    now = datetime.now(timezone.utc)
    first_due, res_due = compute_sla_deadlines(payload.priority, now)

    ticket = SupportTicket(
        ticket_number=_generate_ticket_number(),
        user_id=payload.user_id or current_user.id,
        user_name=payload.user_name,
        user_email=payload.user_email,
        booking_id=payload.booking_id,
        subject=payload.subject.strip(),
        description=payload.description,
        category=payload.category,
        priority=payload.priority,
        status=payload.status,
        assigned_to=payload.assigned_to,
        sla_first_response_due_at=first_due,
        sla_resolution_due_at=res_due,
        tags=payload.tags,
    )
    db.add(ticket)
    await db.flush()

    if payload.description or payload.attachments:
        db.add(
            TicketMessage(
                ticket_id=ticket.id,
                user_id=ticket.user_id,
                sender_name=payload.user_name,
                sender_type="user",
                message=payload.description or payload.subject,
                is_internal=False,
                attachments=[a.model_dump() for a in payload.attachments],
            )
        )

    if payload.assigned_to is None and payload.auto_assign:
        await auto_assign_ticket_in_session(db, ticket)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="SUPPORT_TICKET_CREATED",
        module="SUPPORT",
        entity_type="SupportTicket",
        entity_id=str(ticket.id),
        details={"ticket_number": ticket.ticket_number, "category": ticket.category, "priority": ticket.priority},
        request=request,
    )
    await db.commit()

    created = (
        await db.execute(
            select(SupportTicket)
            .options(selectinload(SupportTicket.messages))
            .where(SupportTicket.id == ticket.id)
        )
    ).scalar_one()

    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Support ticket created",
        data=_serialize_ticket(created, include_messages=True),
    )


@router.get("/analytics", response_model=StandardResponse[Dict[str, Any]])
async def get_support_analytics(
    current_user: CurrentUser = Depends(require_admin_permission("support.view")),
    db: AsyncSession = Depends(get_db),
):
    """Comprehensive Support Center KPIs: 12 categories, SLA compliance, CSAT, and agent workload."""
    tickets = (await db.execute(select(SupportTicket))).scalars().all()
    total = len(tickets)

    by_category: Dict[str, int] = {c: 0 for c in SUPPORT_CATEGORIES}
    by_priority: Dict[str, int] = {p: 0 for p in SUPPORT_PRIORITIES}
    by_status: Dict[str, int] = {s: 0 for s in SUPPORT_STATUSES}
    csat_scores: List[int] = []
    first_response_mins: List[float] = []
    resolution_hours: List[float] = []
    sla_breached_count = 0
    agent_load: Dict[str, Dict[str, Any]] = {}

    for t in tickets:
        by_category[t.category] = by_category.get(t.category, 0) + 1
        by_priority[t.priority] = by_priority.get(t.priority, 0) + 1
        by_status[t.status] = by_status.get(t.status, 0) + 1
        if t.sla_breached:
            sla_breached_count += 1
        if t.csat_score is not None:
            csat_scores.append(int(t.csat_score))
        if t.first_responded_at and t.created_at:
            fr = t.first_responded_at if t.first_responded_at.tzinfo else t.first_responded_at.replace(tzinfo=timezone.utc)
            cr = t.created_at if t.created_at.tzinfo else t.created_at.replace(tzinfo=timezone.utc)
            first_response_mins.append(max(0.0, (fr - cr).total_seconds() / 60.0))
        if t.resolved_at and t.created_at:
            rs = t.resolved_at if t.resolved_at.tzinfo else t.resolved_at.replace(tzinfo=timezone.utc)
            cr = t.created_at if t.created_at.tzinfo else t.created_at.replace(tzinfo=timezone.utc)
            resolution_hours.append(max(0.0, (rs - cr).total_seconds() / 3600.0))
        if t.assigned_to:
            aid = str(t.assigned_to)
            bucket = agent_load.setdefault(
                aid,
                {
                    "agent_id": aid,
                    "agent_name": t.assigned_to_name or aid[:8],
                    "total_tickets": 0,
                    "open_tickets": 0,
                    "resolved_tickets": 0,
                },
            )
            bucket["total_tickets"] += 1
            if t.status in ("resolved", "closed"):
                bucket["resolved_tickets"] += 1
            else:
                bucket["open_tickets"] += 1

    sla_compliance_pct = (
        round(((total - sla_breached_count) / total) * 100.0, 1) if total > 0 else 100.0
    )
    csat_avg = round(sum(csat_scores) / len(csat_scores), 2) if csat_scores else 0.0
    csat_distribution = {str(s): csat_scores.count(s) for s in range(1, 6)}

    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Support center analytics retrieved",
        data={
            "total_tickets": total,
            "open_count": by_status["open"] + by_status["in_progress"] + by_status["waiting_customer"],
            "escalated_count": by_status["escalated"],
            "resolved_count": by_status["resolved"] + by_status["closed"],
            "sla_breached_count": sla_breached_count,
            "sla_compliance_percent": sla_compliance_pct,
            "avg_first_response_minutes": round(sum(first_response_mins) / len(first_response_mins), 1)
            if first_response_mins
            else 0.0,
            "avg_resolution_hours": round(sum(resolution_hours) / len(resolution_hours), 2)
            if resolution_hours
            else 0.0,
            "csat_average": csat_avg,
            "csat_responses": len(csat_scores),
            "csat_distribution": csat_distribution,
            "by_category": by_category,
            "by_priority": by_priority,
            "by_status": by_status,
            "agent_workload": list(agent_load.values()),
        },
    )


@router.get("/tickets/{ticket_id}", response_model=StandardResponse[Dict[str, Any]])
async def get_support_ticket_detail(
    ticket_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("support.view")),
    db: AsyncSession = Depends(get_db),
):
    ticket = (
        await db.execute(
            select(SupportTicket)
            .options(selectinload(SupportTicket.messages))
            .where(SupportTicket.id == ticket_id)
        )
    ).scalar_one_or_none()
    if not ticket:
        raise NotFoundError("SupportTicket", ticket_id)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Support ticket retrieved",
        data=_serialize_ticket(ticket, include_messages=True),
    )


# ---------------------------------------------------------------------------
# R2 Attachment Upload (Presigned URL & Direct Multipart Upload)
# ---------------------------------------------------------------------------

@router.post("/tickets/{ticket_id}/attachments/presign", response_model=StandardResponse[Dict[str, Any]])
async def presign_ticket_attachment(
    ticket_id: uuid.UUID,
    payload: PresignedUploadRequest,
    current_user: CurrentUser = Depends(require_admin_permission("support.manage")),
    db: AsyncSession = Depends(get_db),
):
    ticket = (await db.execute(select(SupportTicket).where(SupportTicket.id == ticket_id))).scalar_one_or_none()
    if not ticket:
        raise NotFoundError("SupportTicket", ticket_id)

    req = PresignedUploadRequest(
        file_name=payload.file_name,
        mime_type=payload.mime_type,
        size_bytes=payload.size_bytes,
        entity_type=AllowedEntityType.TICKET_ATTACHMENT,
        entity_id=str(ticket_id),
    )
    presigned = StorageService.generate_presigned_upload_url(request=req, user_id=current_user.id)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="R2 presigned attachment upload URL generated",
        data=presigned.model_dump(),
    )


@router.post("/tickets/{ticket_id}/attachments/upload", response_model=StandardResponse[Dict[str, Any]])
async def upload_ticket_attachment_to_r2(
    ticket_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: CurrentUser = Depends(require_admin_permission("support.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Upload a support ticket attachment directly to Cloudflare R2 (or mock bucket in dev/test)."""
    ticket = (await db.execute(select(SupportTicket).where(SupportTicket.id == ticket_id))).scalar_one_or_none()
    if not ticket:
        raise NotFoundError("SupportTicket", ticket_id)

    content = await file.read()
    size_bytes = len(content)
    if size_bytes == 0:
        raise BadRequestError("Attachment file is empty")
    if size_bytes > settings.MAX_UPLOAD_SIZE_BYTES:
        raise BadRequestError("Attachment exceeds maximum 5MB file size limit")

    mime = (file.content_type or "application/octet-stream").lower().strip()
    allowed = set(settings.ALLOWED_UPLOAD_MIME_TYPES) | {"text/plain", "application/zip"}
    if mime not in allowed:
        raise BadRequestError(f"Unsupported attachment MIME type '{mime}'")

    ext = os.path.splitext(file.filename or "attachment")[1].lower().strip(".") or "bin"
    key = f"ticket_attachment/{ticket_id}/{int(datetime.now(timezone.utc).timestamp())}-{uuid.uuid4().hex[:8]}.{ext}"

    if not settings.R2_ACCESS_KEY_ID or settings.R2_ACCESS_KEY_ID in ("mock-r2-access-key", "mock-key-id"):
        StorageService._mock_storage_bucket[key] = content
    else:
        s3 = StorageService._get_s3_client()
        s3.put_object(Bucket=settings.R2_BUCKET_NAME, Key=key, Body=content, ContentType=mime)

    public_url = (
        f"https://{settings.R2_PUBLIC_DOMAIN}/{key}"
        if settings.R2_PUBLIC_DOMAIN
        else f"https://{settings.R2_BUCKET_NAME}.{settings.R2_ACCOUNT_ID}.r2.cloudflarestorage.com/{key}"
    )

    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Attachment uploaded to R2 storage",
        data={
            "key": key,
            "file_name": file.filename or os.path.basename(key),
            "mime_type": mime,
            "size_bytes": size_bytes,
            "url": public_url,
        },
    )


# ---------------------------------------------------------------------------
# Ticket Lifecycle Actions
# ---------------------------------------------------------------------------

@router.post("/tickets/{ticket_id}/assign", response_model=StandardResponse[Dict[str, Any]])
async def assign_support_ticket(
    ticket_id: uuid.UUID,
    payload: TicketAssignRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("support.manage")),
    db: AsyncSession = Depends(get_db),
):
    ticket = (
        await db.execute(
            select(SupportTicket).options(selectinload(SupportTicket.messages)).where(SupportTicket.id == ticket_id)
        )
    ).scalar_one_or_none()
    if not ticket:
        raise NotFoundError("SupportTicket", ticket_id)

    if payload.auto_assign and payload.assigned_to is None:
        ticket.assigned_to = None
        assigned_id = await auto_assign_ticket_in_session(db, ticket)
        if not assigned_id:
            ticket.assigned_to = current_user.id
            ticket.assigned_to_name = current_user.full_name or current_user.email or "Support Agent"
            ticket.assigned_team = current_user.admin_role or "support_admin"
    else:
        target_uid = payload.assigned_to or current_user.id
        prof = (await db.execute(select(UserProfile).where(UserProfile.id == target_uid))).scalar_one_or_none()
        adm = (await db.execute(select(AdminUser).where(AdminUser.user_id == target_uid))).scalar_one_or_none()
        ticket.assigned_to = target_uid
        ticket.assigned_to_name = (
            (prof.display_name or prof.email) if prof else current_user.full_name
        ) or "Support Agent"
        ticket.assigned_team = payload.assigned_team or (adm.role if adm else "support_admin")
        if ticket.status == "open":
            ticket.status = "in_progress"
        db.add(
            TicketMessage(
                ticket_id=ticket.id,
                user_id=current_user.id,
                sender_name=current_user.full_name or "Admin",
                sender_type="system",
                message=f"Assigned ticket to {ticket.assigned_to_name}.",
                is_internal=True,
            )
        )

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="SUPPORT_TICKET_ASSIGNED",
        module="SUPPORT",
        entity_type="SupportTicket",
        entity_id=str(ticket.id),
        details={"assigned_to": str(ticket.assigned_to), "assigned_team": ticket.assigned_team},
        request=request,
    )
    await db.commit()
    refreshed = (
        await db.execute(
            select(SupportTicket).options(selectinload(SupportTicket.messages)).where(SupportTicket.id == ticket.id)
        )
    ).scalar_one()
    data = _serialize_ticket(refreshed, include_messages=True)
    await _broadcast_ticket_event(ticket.id, "ticket_updated", data)
    return StandardResponse[Dict[str, Any]](success=True, message="Ticket assigned", data=data)


@router.post("/tickets/{ticket_id}/reply", response_model=StandardResponse[Dict[str, Any]])
async def reply_support_ticket(
    ticket_id: uuid.UUID,
    payload: TicketMessageRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("support.manage")),
    db: AsyncSession = Depends(get_db),
):
    ticket = (
        await db.execute(
            select(SupportTicket).options(selectinload(SupportTicket.messages)).where(SupportTicket.id == ticket_id)
        )
    ).scalar_one_or_none()
    if not ticket:
        raise NotFoundError("SupportTicket", ticket_id)

    now = datetime.now(timezone.utc)
    if ticket.first_responded_at is None:
        ticket.first_responded_at = now
    if ticket.status == "open":
        ticket.status = "in_progress"

    msg = TicketMessage(
        ticket_id=ticket.id,
        user_id=current_user.id,
        sender_name=current_user.full_name or current_user.email or "Support Agent",
        sender_type="agent",
        message=payload.message.strip(),
        is_internal=False,
        attachments=[a.model_dump() for a in payload.attachments],
    )
    db.add(msg)
    await db.flush()

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="SUPPORT_TICKET_REPLIED",
        module="SUPPORT",
        entity_type="SupportTicket",
        entity_id=str(ticket.id),
        details={"message_id": str(msg.id), "attachments_count": len(payload.attachments)},
        request=request,
    )
    await db.commit()

    serialized_msg = _serialize_message(msg)
    await _broadcast_ticket_event(ticket.id, "new_message", serialized_msg)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Reply sent to customer",
        data=serialized_msg,
    )


@router.post("/tickets/{ticket_id}/internal-note", response_model=StandardResponse[Dict[str, Any]])
async def add_internal_note(
    ticket_id: uuid.UUID,
    payload: TicketMessageRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("support.manage")),
    db: AsyncSession = Depends(get_db),
):
    ticket = (await db.execute(select(SupportTicket).where(SupportTicket.id == ticket_id))).scalar_one_or_none()
    if not ticket:
        raise NotFoundError("SupportTicket", ticket_id)

    msg = TicketMessage(
        ticket_id=ticket.id,
        user_id=current_user.id,
        sender_name=current_user.full_name or current_user.email or "Support Agent",
        sender_type="agent",
        message=payload.message.strip(),
        is_internal=True,
        attachments=[a.model_dump() for a in payload.attachments],
    )
    db.add(msg)
    await db.flush()

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="SUPPORT_INTERNAL_NOTE_ADDED",
        module="SUPPORT",
        entity_type="SupportTicket",
        entity_id=str(ticket.id),
        details={"message_id": str(msg.id)},
        request=request,
    )
    await db.commit()

    serialized_msg = _serialize_message(msg)
    await _broadcast_ticket_event(ticket.id, "internal_note", serialized_msg)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Internal note saved",
        data=serialized_msg,
    )


@router.post("/tickets/{ticket_id}/merge", response_model=StandardResponse[Dict[str, Any]])
async def merge_support_ticket(
    ticket_id: uuid.UUID,
    payload: TicketMergeRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("support.manage")),
    db: AsyncSession = Depends(get_db),
):
    if ticket_id == payload.target_ticket_id:
        raise BadRequestError("Cannot merge a ticket into itself")

    source = (
        await db.execute(
            select(SupportTicket).options(selectinload(SupportTicket.messages)).where(SupportTicket.id == ticket_id)
        )
    ).scalar_one_or_none()
    target = (
        await db.execute(
            select(SupportTicket)
            .options(selectinload(SupportTicket.messages))
            .where(SupportTicket.id == payload.target_ticket_id)
        )
    ).scalar_one_or_none()
    if not source or not target:
        raise NotFoundError("SupportTicket", ticket_id if not source else payload.target_ticket_id)

    now = datetime.now(timezone.utc)
    for m in list(source.messages or []):
        db.add(
            TicketMessage(
                ticket_id=target.id,
                user_id=m.user_id,
                sender_name=f"{m.sender_name} (merged from #{source.ticket_number})",
                sender_type=m.sender_type,
                message=m.message,
                is_internal=m.is_internal,
                attachments=m.attachments or [],
                created_at=m.created_at,
            )
        )

    db.add(
        TicketMessage(
            ticket_id=target.id,
            user_id=current_user.id,
            sender_name="System",
            sender_type="system",
            message=f"Ticket #{source.ticket_number} merged into this ticket. {payload.note or ''}".strip(),
            is_internal=True,
        )
    )
    source.merged_into_ticket_id = target.id
    source.status = "closed"
    source.closed_at = now
    db.add(
        TicketMessage(
            ticket_id=source.id,
            user_id=current_user.id,
            sender_name="System",
            sender_type="system",
            message=f"Merged into ticket #{target.ticket_number} and closed.",
            is_internal=True,
        )
    )

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="SUPPORT_TICKET_MERGED",
        module="SUPPORT",
        entity_type="SupportTicket",
        entity_id=str(source.id),
        details={"merged_into": str(target.id), "target_ticket_number": target.ticket_number},
        request=request,
    )
    await db.commit()

    refreshed_target = (
        await db.execute(
            select(SupportTicket).options(selectinload(SupportTicket.messages)).where(SupportTicket.id == target.id)
        )
    ).scalar_one()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"Ticket #{source.ticket_number} merged into #{target.ticket_number}",
        data=_serialize_ticket(refreshed_target, include_messages=True),
    )


@router.post("/tickets/{ticket_id}/forward", response_model=StandardResponse[Dict[str, Any]])
async def forward_support_ticket(
    ticket_id: uuid.UUID,
    payload: TicketForwardRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("support.manage")),
    db: AsyncSession = Depends(get_db),
):
    ticket = (
        await db.execute(
            select(SupportTicket).options(selectinload(SupportTicket.messages)).where(SupportTicket.id == ticket_id)
        )
    ).scalar_one_or_none()
    if not ticket:
        raise NotFoundError("SupportTicket", ticket_id)

    ticket.forwarded_to = payload.forward_to.strip()
    if ticket.status == "open":
        ticket.status = "in_progress"
    db.add(
        TicketMessage(
            ticket_id=ticket.id,
            user_id=current_user.id,
            sender_name=current_user.full_name or "Admin",
            sender_type="system",
            message=f"Forwarded to {ticket.forwarded_to}. {payload.note or ''}".strip(),
            is_internal=True,
        )
    )

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="SUPPORT_TICKET_FORWARDED",
        module="SUPPORT",
        entity_type="SupportTicket",
        entity_id=str(ticket.id),
        details={"forward_to": ticket.forwarded_to, "note": payload.note},
        request=request,
    )
    await db.commit()
    refreshed = (
        await db.execute(
            select(SupportTicket).options(selectinload(SupportTicket.messages)).where(SupportTicket.id == ticket.id)
        )
    ).scalar_one()
    data = _serialize_ticket(refreshed, include_messages=True)
    await _broadcast_ticket_event(ticket.id, "ticket_updated", data)
    return StandardResponse[Dict[str, Any]](success=True, message="Ticket forwarded", data=data)


@router.post("/tickets/{ticket_id}/escalate", response_model=StandardResponse[Dict[str, Any]])
async def escalate_support_ticket(
    ticket_id: uuid.UUID,
    payload: TicketEscalateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("support.manage")),
    db: AsyncSession = Depends(get_db),
):
    ticket = (
        await db.execute(
            select(SupportTicket).options(selectinload(SupportTicket.messages)).where(SupportTicket.id == ticket_id)
        )
    ).scalar_one_or_none()
    if not ticket:
        raise NotFoundError("SupportTicket", ticket_id)

    ticket.status = "escalated"
    ticket.escalation_level = int(ticket.escalation_level or 0) + 1
    ticket.escalated_reason = payload.reason.strip()
    if payload.priority and payload.priority in SUPPORT_PRIORITIES:
        ticket.priority = payload.priority
    elif ticket.priority in ("low", "normal"):
        ticket.priority = "high"

    db.add(
        TicketMessage(
            ticket_id=ticket.id,
            user_id=current_user.id,
            sender_name=current_user.full_name or "Admin",
            sender_type="system",
            message=f"Escalated to Level {ticket.escalation_level} ({ticket.priority}): {ticket.escalated_reason}",
            is_internal=True,
        )
    )

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="SUPPORT_TICKET_ESCALATED",
        module="SUPPORT",
        entity_type="SupportTicket",
        entity_id=str(ticket.id),
        details={"escalation_level": ticket.escalation_level, "reason": ticket.escalated_reason},
        request=request,
    )
    await db.commit()
    refreshed = (
        await db.execute(
            select(SupportTicket).options(selectinload(SupportTicket.messages)).where(SupportTicket.id == ticket.id)
        )
    ).scalar_one()
    data = _serialize_ticket(refreshed, include_messages=True)
    await _broadcast_ticket_event(ticket.id, "ticket_updated", data)
    return StandardResponse[Dict[str, Any]](success=True, message="Ticket escalated", data=data)


@router.post("/tickets/{ticket_id}/close", response_model=StandardResponse[Dict[str, Any]])
async def close_support_ticket(
    ticket_id: uuid.UUID,
    request: Request,
    payload: Optional[TicketCloseRequest] = None,
    current_user: CurrentUser = Depends(require_admin_permission("support.manage")),
    db: AsyncSession = Depends(get_db),
):
    ticket = (
        await db.execute(
            select(SupportTicket).options(selectinload(SupportTicket.messages)).where(SupportTicket.id == ticket_id)
        )
    ).scalar_one_or_none()
    if not ticket:
        raise NotFoundError("SupportTicket", ticket_id)

    now = datetime.now(timezone.utc)
    ticket.status = "closed"
    ticket.resolved_at = ticket.resolved_at or now
    ticket.closed_at = now

    note = payload.resolution_note if payload and payload.resolution_note else "Ticket resolved and closed by support."
    db.add(
        TicketMessage(
            ticket_id=ticket.id,
            user_id=current_user.id,
            sender_name=current_user.full_name or "Admin",
            sender_type="system",
            message=note,
            is_internal=False,
        )
    )

    csat_result: Dict[str, Any] = {}
    if payload is None or payload.send_csat:
        csat_result = await send_support_csat_survey_async(str(ticket.id), db=db)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="SUPPORT_TICKET_CLOSED",
        module="SUPPORT",
        entity_type="SupportTicket",
        entity_id=str(ticket.id),
        details={"resolution_note": note, "csat": csat_result},
        request=request,
    )
    await db.commit()
    refreshed = (
        await db.execute(
            select(SupportTicket).options(selectinload(SupportTicket.messages)).where(SupportTicket.id == ticket.id)
        )
    ).scalar_one()
    data = _serialize_ticket(refreshed, include_messages=True)
    await _broadcast_ticket_event(ticket.id, "ticket_closed", data)
    return StandardResponse[Dict[str, Any]](success=True, message="Ticket closed & CSAT survey queued", data=data)


@router.post("/tickets/{ticket_id}/reopen", response_model=StandardResponse[Dict[str, Any]])
async def reopen_support_ticket(
    ticket_id: uuid.UUID,
    request: Request,
    payload: Optional[TicketReopenRequest] = None,
    current_user: CurrentUser = Depends(require_admin_permission("support.manage")),
    db: AsyncSession = Depends(get_db),
):
    ticket = (
        await db.execute(
            select(SupportTicket).options(selectinload(SupportTicket.messages)).where(SupportTicket.id == ticket_id)
        )
    ).scalar_one_or_none()
    if not ticket:
        raise NotFoundError("SupportTicket", ticket_id)

    ticket.status = "in_progress" if ticket.assigned_to else "open"
    ticket.closed_at = None
    reason = payload.reason if payload and payload.reason else "Ticket reopened by support administrator."
    db.add(
        TicketMessage(
            ticket_id=ticket.id,
            user_id=current_user.id,
            sender_name=current_user.full_name or "Admin",
            sender_type="system",
            message=f"Ticket reopened: {reason}",
            is_internal=True,
        )
    )

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="SUPPORT_TICKET_REOPENED",
        module="SUPPORT",
        entity_type="SupportTicket",
        entity_id=str(ticket.id),
        details={"reason": reason},
        request=request,
    )
    await db.commit()
    refreshed = (
        await db.execute(
            select(SupportTicket).options(selectinload(SupportTicket.messages)).where(SupportTicket.id == ticket.id)
        )
    ).scalar_one()
    data = _serialize_ticket(refreshed, include_messages=True)
    await _broadcast_ticket_event(ticket.id, "ticket_reopened", data)
    return StandardResponse[Dict[str, Any]](success=True, message="Ticket reopened", data=data)


@router.post("/tickets/{ticket_id}/csat", response_model=StandardResponse[Dict[str, Any]])
async def record_ticket_csat(
    ticket_id: uuid.UUID,
    payload: TicketCsatRequest,
    current_user: CurrentUser = Depends(require_admin_permission("support.manage")),
    db: AsyncSession = Depends(get_db),
):
    ticket = (await db.execute(select(SupportTicket).where(SupportTicket.id == ticket_id))).scalar_one_or_none()
    if not ticket:
        raise NotFoundError("SupportTicket", ticket_id)

    ticket.csat_score = payload.score
    ticket.csat_comment = payload.comment
    ticket.csat_submitted_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(ticket)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="CSAT feedback recorded",
        data=_serialize_ticket(ticket, include_messages=False),
    )


@router.post("/sla/sweep", response_model=StandardResponse[Dict[str, Any]])
async def trigger_sla_timer_sweep(
    current_user: CurrentUser = Depends(require_admin_permission("support.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Run SLA timer check immediately (also scheduled via Celery beat)."""
    summary = await check_support_sla_timers_async(db=db)
    await db.commit()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="SLA timer sweep completed",
        data=summary,
    )
