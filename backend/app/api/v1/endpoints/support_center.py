"""
Support centre (Feature 20): customer-facing ticket API on top of the
existing support_tickets / ticket_messages tables (SLA + CSAT columns
already exist). Admin management stays in /admin/support.
"""

import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.exceptions import BadRequestError, NotFoundError
from app.models.support import SUPPORT_CATEGORIES, SupportTicket, TicketMessage
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services.support_service import (
    add_message,
    check_sla_breach,
    create_ticket,
    submit_csat,
)

router = APIRouter(prefix="/support", tags=["Support Centre (Customer)"])


class TicketCreateRequest(BaseModel):
    subject: str = Field(..., min_length=1, max_length=300)
    description: Optional[str] = Field(None, max_length=5000)
    booking_id: Optional[uuid.UUID] = None
    category: str = Field("general_inquiry")
    priority: str = Field("normal", pattern="^(low|normal|high|urgent)$")


class TicketReplyRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=5000)


class CsatRequest(BaseModel):
    score: int = Field(..., ge=1, le=5)
    comment: Optional[str] = Field(None, max_length=1000)


def _ticket_dict(t: SupportTicket) -> Dict[str, Any]:
    return {
        "id": str(t.id), "ticket_number": t.ticket_number,
        "subject": t.subject, "description": t.description,
        "booking_id": str(t.booking_id) if t.booking_id else None,
        "category": t.category, "priority": t.priority, "status": t.status,
        "assigned_to_name": t.assigned_to_name, "assigned_team": t.assigned_team,
        "escalation_level": t.escalation_level,
        "sla_first_response_due_at": t.sla_first_response_due_at.isoformat() if t.sla_first_response_due_at else None,
        "sla_resolution_due_at": t.sla_resolution_due_at.isoformat() if t.sla_resolution_due_at else None,
        "sla_breached": t.sla_breached,
        "csat_score": t.csat_score,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


def _message_dict(m: TicketMessage) -> Dict[str, Any]:
    return {
        "id": str(m.id), "sender_name": m.sender_name, "sender_type": m.sender_type,
        "message": m.message,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


async def _own_ticket(db: AsyncSession, ticket_id: uuid.UUID, user_id: uuid.UUID) -> SupportTicket:
    ticket = await db.get(SupportTicket, ticket_id)
    if ticket is None or ticket.user_id != user_id:
        raise NotFoundError("Ticket not found")
    return ticket


@router.get("/categories", response_model=StandardResponse[List[str]])
async def list_categories():
    return StandardResponse[List[str]](
        success=True, message="Support categories", data=list(SUPPORT_CATEGORIES)
    )


@router.post("/tickets", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def open_ticket(
    payload: TicketCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    if payload.category not in SUPPORT_CATEGORIES:
        raise BadRequestError(f"Unknown category: {payload.category}")
    ticket = await create_ticket(
        db, user_id=current_user.id, user_name=current_user.full_name or "Customer",
        user_email=current_user.email, booking_id=payload.booking_id,
        subject=payload.subject, description=payload.description,
        category=payload.category, priority=payload.priority,
    )
    await db.commit()
    await db.refresh(ticket)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Support ticket opened", data=_ticket_dict(ticket)
    )


@router.get("/tickets", response_model=StandardResponse[List[Dict[str, Any]]])
async def my_tickets(
    status_filter: Optional[str] = Query(None, pattern="^(open|in_progress|waiting_customer|escalated|resolved|closed)$"),
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    stmt = select(SupportTicket).where(SupportTicket.user_id == current_user.id)
    if status_filter:
        stmt = stmt.where(SupportTicket.status == status_filter)
    rows = (await db.execute(stmt.order_by(SupportTicket.created_at.desc()).limit(50))).scalars().all()
    for t in rows:
        await check_sla_breach(db, t)
    await db.commit()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Tickets listed", data=[_ticket_dict(t) for t in rows]
    )


@router.get("/tickets/{ticket_id}", response_model=StandardResponse[Dict[str, Any]])
async def get_ticket(
    ticket_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    ticket = await _own_ticket(db, ticket_id, current_user.id)
    await check_sla_breach(db, ticket)
    await db.commit()
    messages = (
        await db.execute(
            select(TicketMessage).where(TicketMessage.ticket_id == ticket.id)
            .where(TicketMessage.is_internal.is_(False))
            .order_by(TicketMessage.created_at.asc())
        )
    ).scalars().all()
    data = _ticket_dict(ticket)
    data["messages"] = [_message_dict(m) for m in messages]
    return StandardResponse[Dict[str, Any]](
        success=True, message="Ticket found", data=data
    )


@router.post("/tickets/{ticket_id}/replies", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def reply_to_ticket(
    ticket_id: uuid.UUID,
    payload: TicketReplyRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    ticket = await _own_ticket(db, ticket_id, current_user.id)
    if ticket.status in ("resolved", "closed"):
        raise BadRequestError("Ticket is resolved/closed — open a new ticket instead")
    msg = await add_message(
        db, ticket=ticket, user_id=current_user.id,
        sender_name=current_user.full_name or "Customer", sender_type="user",
        message=payload.message,
    )
    if ticket.status == "waiting_customer":
        ticket.status = "in_progress"
    await db.commit()
    await db.refresh(msg)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Reply added", data=_message_dict(msg)
    )


@router.post("/tickets/{ticket_id}/csat", response_model=StandardResponse[Dict[str, Any]])
async def rate_ticket(
    ticket_id: uuid.UUID,
    payload: CsatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    ticket = await _own_ticket(db, ticket_id, current_user.id)
    try:
        ticket = await submit_csat(db, ticket=ticket, score=payload.score, comment=payload.comment)
    except ValueError as exc:
        raise BadRequestError(str(exc)) from exc
    await db.commit()
    await db.refresh(ticket)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Thank you for your feedback", data=_ticket_dict(ticket)
    )
