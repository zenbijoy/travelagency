"""
Support Center Celery Tasks:
1. Auto-assignment to least-loaded active support agent
2. SLA timer monitoring & breach auto-escalation
3. CSAT survey email dispatch upon ticket resolution/closure
"""

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.models.support import SupportTicket, TicketMessage
from app.models.user import AdminUser, UserProfile
from app.notifications.delivery.email import EmailDeliveryAdapter
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)

# SLA deadlines in minutes by priority
SLA_WINDOWS_MINUTES: Dict[str, Dict[str, int]] = {
    "urgent": {"first_response": 15, "resolution": 240},
    "high": {"first_response": 60, "resolution": 720},
    "normal": {"first_response": 240, "resolution": 1440},
    "low": {"first_response": 720, "resolution": 4320},
}


def compute_sla_deadlines(priority: str, created_at: Optional[datetime] = None) -> tuple[datetime, datetime]:
    base = created_at or datetime.now(timezone.utc)
    cfg = SLA_WINDOWS_MINUTES.get(priority, SLA_WINDOWS_MINUTES["normal"])
    return (
        base + timedelta(minutes=cfg["first_response"]),
        base + timedelta(minutes=cfg["resolution"]),
    )


async def auto_assign_ticket_in_session(db: AsyncSession, ticket: SupportTicket) -> Optional[uuid.UUID]:
    """Assign ticket to the active support/ops admin with the fewest open tickets."""
    if ticket.assigned_to is not None:
        return ticket.assigned_to

    admins = (
        await db.execute(
            select(AdminUser).where(
                AdminUser.status == "active",
                AdminUser.role.in_(["support_admin", "ops_admin", "main_admin", "super_admin"]),
            )
        )
    ).scalars().all()
    if not admins:
        return None

    open_counts_rows = (
        await db.execute(
            select(SupportTicket.assigned_to, func.count(SupportTicket.id))
            .where(
                SupportTicket.assigned_to.is_not(None),
                SupportTicket.status.in_(["open", "in_progress", "waiting_customer", "escalated"]),
            )
            .group_by(SupportTicket.assigned_to)
        )
    ).all()
    load_map: Dict[uuid.UUID, int] = {uid: int(cnt) for uid, cnt in open_counts_rows if uid}

    # Prefer dedicated support_admin first, then lowest active load
    def _rank(a: AdminUser) -> tuple[int, int]:
        role_priority = 0 if a.role == "support_admin" else 1 if a.role == "ops_admin" else 2
        return (load_map.get(a.user_id, 0), role_priority)

    chosen = min(admins, key=_rank)
    profile = (
        await db.execute(select(UserProfile).where(UserProfile.id == chosen.user_id))
    ).scalar_one_or_none()
    agent_name = (
        (profile.display_name or profile.email) if profile else None
    ) or f"{chosen.role.replace('_', ' ').title()}"

    ticket.assigned_to = chosen.user_id
    ticket.assigned_to_name = agent_name
    ticket.assigned_team = chosen.role
    if ticket.status == "open":
        ticket.status = "in_progress"

    db.add(
        TicketMessage(
            ticket_id=ticket.id,
            user_id=chosen.user_id,
            sender_name="Auto-Dispatcher",
            sender_type="system",
            message=f"Ticket auto-assigned to {agent_name} ({chosen.role}).",
            is_internal=True,
        )
    )
    return chosen.user_id


async def check_support_sla_timers_async(db: Optional[AsyncSession] = None) -> Dict[str, Any]:
    """Scan open/active tickets for SLA first-response or resolution breaches."""
    own_session = db is None
    session = db or AsyncSessionLocal()
    now = datetime.now(timezone.utc)
    breached_ids = []
    scanned = 0
    try:
        active_tickets = (
            await session.execute(
                select(SupportTicket).where(
                    SupportTicket.status.in_(["open", "in_progress", "waiting_customer", "escalated"])
                )
            )
        ).scalars().all()
        scanned = len(active_tickets)

        for t in active_tickets:
            first_resp_due = t.sla_first_response_due_at
            res_due = t.sla_resolution_due_at
            if first_resp_due and first_resp_due.tzinfo is None:
                first_resp_due = first_resp_due.replace(tzinfo=timezone.utc)
            if res_due and res_due.tzinfo is None:
                res_due = res_due.replace(tzinfo=timezone.utc)

            first_resp_breach = (
                t.first_responded_at is None and first_resp_due is not None and now > first_resp_due
            )
            resolution_breach = res_due is not None and now > res_due

            if (first_resp_breach or resolution_breach) and not t.sla_breached:
                t.sla_breached = True
                t.sla_breached_at = now
                t.escalation_level = max(int(t.escalation_level or 0) + 1, 1)
                if t.status != "escalated":
                    t.status = "escalated"
                if t.priority in ("low", "normal"):
                    t.priority = "high"
                breach_kind = "First-Response SLA" if first_resp_breach else "Resolution SLA"
                session.add(
                    TicketMessage(
                        ticket_id=t.id,
                        sender_name="SLA Watchdog",
                        sender_type="system",
                        message=f"{breach_kind} breached at {now.isoformat()}. Ticket auto-escalated to level {t.escalation_level}.",
                        is_internal=True,
                    )
                )
                breached_ids.append(str(t.id))

        if own_session:
            await session.commit()
        else:
            await session.flush()
        return {"scanned": scanned, "breached_count": len(breached_ids), "breached_ticket_ids": breached_ids}
    finally:
        if own_session:
            await session.close()


async def send_support_csat_survey_async(ticket_id: str, db: Optional[AsyncSession] = None) -> Dict[str, Any]:
    """Dispatch CSAT feedback survey email when a ticket is closed/resolved."""
    own_session = db is None
    session = db or AsyncSessionLocal()
    try:
        tid = uuid.UUID(str(ticket_id))
        ticket = (await session.execute(select(SupportTicket).where(SupportTicket.id == tid))).scalar_one_or_none()
        if not ticket:
            return {"sent": False, "reason": "ticket_not_found"}

        recipient = ticket.user_email
        if not recipient:
            prof = (await session.execute(select(UserProfile).where(UserProfile.id == ticket.user_id))).scalar_one_or_none()
            recipient = prof.email if prof else None

        survey_url = f"https://shopnojatra.com/support/csat/{ticket.ticket_number}"
        delivered = False
        if recipient:
            adapter = EmailDeliveryAdapter()
            res = await adapter.deliver(
                recipient=recipient,
                title=f"How did we do on ticket #{ticket.ticket_number}?",
                body=(
                    f"Your support ticket '{ticket.subject}' has been resolved.\n"
                    f"Please rate your support experience from 1 to 5 stars at {survey_url}."
                ),
                data={"deep_link": survey_url, "cta": "Rate Support Experience"},
            )
            delivered = bool(res.success)

        ticket.csat_sent = True
        ticket.csat_sent_at = datetime.now(timezone.utc)
        meta = dict(ticket.ticket_metadata or {})
        meta["csat_survey_url"] = survey_url
        ticket.ticket_metadata = meta

        if own_session:
            await session.commit()
        else:
            await session.flush()
        return {"sent": True, "email_delivered": delivered, "survey_url": survey_url}
    finally:
        if own_session:
            await session.close()


@celery_app.task(name="auto_assign_support_ticket_task")
def auto_assign_support_ticket_task(ticket_id: str) -> Dict[str, Any]:
    async def _run() -> Dict[str, Any]:
        async with AsyncSessionLocal() as db:
            ticket = (
                await db.execute(select(SupportTicket).where(SupportTicket.id == uuid.UUID(ticket_id)))
            ).scalar_one_or_none()
            if not ticket:
                return {"assigned": False, "reason": "not_found"}
            agent_id = await auto_assign_ticket_in_session(db, ticket)
            await db.commit()
            return {"assigned": agent_id is not None, "assigned_to": str(agent_id) if agent_id else None}

    return asyncio.run(_run())


@celery_app.task(name="check_support_sla_timers_task")
def check_support_sla_timers_task() -> Dict[str, Any]:
    return asyncio.run(check_support_sla_timers_async())


@celery_app.task(name="send_support_csat_survey_task")
def send_support_csat_survey_task(ticket_id: str) -> Dict[str, Any]:
    return asyncio.run(send_support_csat_survey_async(ticket_id))
