"""
Customer Support Ticket, Message Thread, SLA Timer, and CSAT Survey Models.
Supports all 12 operational support categories, R2 attachments, merging,
forwarding, escalation, and real-time WebSocket live chat.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


SUPPORT_CATEGORIES = (
    "booking_issue",
    "payment_billing",
    "refund_cancellation",
    "flight_change",
    "hotel_check_in",
    "tour_package",
    "vehicle_transport",
    "account_kyc",
    "agency_partner",
    "technical_bug",
    "safety_emergency",
    "general_inquiry",
)

SUPPORT_PRIORITIES = ("low", "normal", "high", "urgent")
SUPPORT_STATUSES = ("open", "in_progress", "waiting_customer", "escalated", "resolved", "closed")


class SupportTicket(Base, UUIDMixin, TimestampMixin):
    """Corresponds to public.support_tickets with full enterprise SLA & CSAT fields."""

    __tablename__ = "support_tickets"
    __table_args__ = (
        CheckConstraint(
            "category IN ('booking_issue', 'payment_billing', 'refund_cancellation', "
            "'flight_change', 'hotel_check_in', 'tour_package', 'vehicle_transport', "
            "'account_kyc', 'agency_partner', 'technical_bug', 'safety_emergency', 'general_inquiry')",
            name="chk_support_tickets_category",
        ),
        CheckConstraint(
            "priority IN ('low', 'normal', 'high', 'urgent')",
            name="chk_support_tickets_priority",
        ),
        CheckConstraint(
            "status IN ('open', 'in_progress', 'waiting_customer', 'escalated', 'resolved', 'closed')",
            name="chk_support_tickets_status",
        ),
        Index("ix_support_tickets_status_priority", "status", "priority"),
        Index("ix_support_tickets_category_status", "category", "status"),
        Index("ix_support_tickets_sla_due", "sla_resolution_due_at"),
    )

    ticket_number: Mapped[str] = mapped_column(Text, unique=True, nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(index=True, nullable=False)
    user_name: Mapped[str] = mapped_column(Text, default="Customer", nullable=False)
    user_email: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    booking_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("bookings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    subject: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(Text, default="general_inquiry", nullable=False, index=True)
    priority: Mapped[str] = mapped_column(Text, default="normal", nullable=False, index=True)
    status: Mapped[str] = mapped_column(Text, default="open", nullable=False, index=True)

    assigned_to: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    assigned_to_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    assigned_team: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    escalation_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    escalated_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    merged_into_ticket_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    forwarded_to: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # SLA tracking
    sla_first_response_due_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    sla_resolution_due_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    first_responded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    sla_breached: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    sla_breached_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # CSAT survey
    csat_sent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    csat_sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    csat_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    csat_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    csat_submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    tags: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    ticket_metadata: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    messages: Mapped[List["TicketMessage"]] = relationship(
        "TicketMessage",
        back_populates="ticket",
        cascade="all, delete-orphan",
        order_by="TicketMessage.created_at.asc()",
    )


class TicketMessage(Base, UUIDMixin):
    """Corresponds to public.ticket_messages (public replies, internal notes, system events, R2 attachments)."""

    __tablename__ = "ticket_messages"

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    sender_name: Mapped[str] = mapped_column(Text, default="Support Agent", nullable=False)
    sender_type: Mapped[str] = mapped_column(Text, default="agent", nullable=False)  # user, agent, system
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_internal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    attachments: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )

    ticket: Mapped["SupportTicket"] = relationship("SupportTicket", back_populates="messages")
