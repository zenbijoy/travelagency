"""
Customer support centre (Feature 20) — customer-facing ticket API on top of
the existing support_tickets / ticket_messages tables (which already carry
SLA + CSAT columns from migration 20261215).

SLA policy (documented, deterministic):
  urgent -> first response 1h, resolution 8h
  high   -> first response 4h, resolution 24h
  normal -> first response 12h, resolution 72h
  low    -> first response 24h, resolution 120h
SLA breach is computed from these deadlines; it is never edited by hand.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.support import SupportTicket, TicketMessage

logger = logging.getLogger(__name__)

SLA_POLICY = {
    "urgent": {"first_response_hours": 1, "resolution_hours": 8},
    "high": {"first_response_hours": 4, "resolution_hours": 24},
    "normal": {"first_response_hours": 12, "resolution_hours": 72},
    "low": {"first_response_hours": 24, "resolution_hours": 120},
}


def sla_deadlines(priority: str, now: Optional[datetime] = None):
    now = now or datetime.now(timezone.utc)
    policy = SLA_POLICY.get(priority, SLA_POLICY["normal"])
    return (
        now + timedelta(hours=policy["first_response_hours"]),
        now + timedelta(hours=policy["resolution_hours"]),
    )


def _ticket_number() -> str:
    return f"SJ-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


async def create_ticket(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    user_name: str,
    user_email: Optional[str],
    booking_id: Optional[uuid.UUID],
    subject: str,
    description: Optional[str],
    category: str,
    priority: str,
) -> SupportTicket:
    first_due, resolution_due = sla_deadlines(priority)
    ticket = SupportTicket(
        ticket_number=_ticket_number(),
        user_id=user_id,
        user_name=user_name,
        user_email=user_email,
        booking_id=booking_id,
        subject=subject,
        description=description,
        category=category,
        priority=priority,
        status="open",
        sla_first_response_due_at=first_due,
        sla_resolution_due_at=resolution_due,
    )
    db.add(ticket)
    await db.flush()
    return ticket


async def add_message(
    db: AsyncSession,
    *,
    ticket: SupportTicket,
    user_id: Optional[uuid.UUID],
    sender_name: str,
    sender_type: str,
    message: str,
    is_internal: bool = False,
) -> TicketMessage:
    msg = TicketMessage(
        ticket_id=ticket.id,
        user_id=user_id,
        sender_name=sender_name,
        sender_type=sender_type,
        message=message,
        is_internal=is_internal,
    )
    db.add(msg)
    # First agent reply stops the first-response SLA clock.
    if sender_type == "agent" and ticket.first_responded_at is None:
        ticket.first_responded_at = datetime.now(timezone.utc)
        if ticket.status == "open":
            ticket.status = "in_progress"
    await db.flush()
    return msg


async def submit_csat(
    db: AsyncSession, *, ticket: SupportTicket, score: int, comment: Optional[str]
) -> SupportTicket:
    if ticket.status not in ("resolved", "closed"):
        raise ValueError("CSAT can only be submitted for resolved or closed tickets")
    if not 1 <= score <= 5:
        raise ValueError("CSAT score must be between 1 and 5")
    ticket.csat_score = score
    ticket.csat_comment = comment
    ticket.csat_submitted_at = datetime.now(timezone.utc)
    ticket.csat_sent = True
    await db.flush()
    return ticket


async def check_sla_breach(db: AsyncSession, ticket: SupportTicket) -> bool:
    """Recompute breach state from deadlines; returns True if breached."""
    now = datetime.now(timezone.utc)
    breached = (
        ticket.status not in ("resolved", "closed")
        and ticket.sla_resolution_due_at is not None
        and now > ticket.sla_resolution_due_at
    )
    if breached and not ticket.sla_breached:
        ticket.sla_breached = True
        ticket.sla_breached_at = now
        await db.flush()
    return breached
