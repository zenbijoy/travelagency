"""
Platform Admin Operational Models & Hotel Payout Requests.
Provides server-side immutable audit logging (SHA-256 chain),
refund workflow state tracking, and hotel payout disbursement requests.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, Numeric, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class AdminAuditLog(Base, UUIDMixin):
    """Server-side immutable administrative audit log with SHA-256 integrity hash."""
    __tablename__ = "admin_audit_logs"

    actor_id: Mapped[uuid.UUID] = mapped_column(index=True, nullable=False)
    actor_name: Mapped[str] = mapped_column(Text, nullable=False)
    actor_role: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    module: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    details: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    ip_address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    integrity_hash: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
        index=True,
    )


class RefundRequestRecord(Base, TimestampMixin, UUIDMixin):
    """Persisted refund request & resolution workflow linked to bookings."""
    __tablename__ = "refund_requests"

    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(index=True, nullable=False)
    customer_name: Mapped[str] = mapped_column(Text, nullable=False)
    customer_email: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    requested_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    refund_fee: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0, nullable=False)
    net_refund_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    gateway: Mapped[str] = mapped_column(Text, default="bkash", nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, default="requested", nullable=False, index=True)
    decision_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    decided_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class HotelPayoutRequest(Base, TimestampMixin, UUIDMixin):
    """Persisted hotel property payout withdrawal requests."""
    __tablename__ = "hotel_payout_requests"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    requested_by: Mapped[uuid.UUID] = mapped_column(nullable=False)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    channel: Mapped[str] = mapped_column(Text, nullable=False)
    account_reference: Mapped[str] = mapped_column(Text, nullable=False)
    payout_reference: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    status: Mapped[str] = mapped_column(Text, default="processing", nullable=False, index=True)
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class AdminRole(Base, TimestampMixin, UUIDMixin):
    """Custom admin role definition for granular RBAC."""
    __tablename__ = "admin_roles"

    name: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    slug: Mapped[str] = mapped_column(Text, unique=True, nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    permissions: Mapped[list["AdminRolePermission"]] = relationship(
        "AdminRolePermission", back_populates="role", cascade="all, delete-orphan"
    )


class AdminRolePermission(Base, TimestampMixin, UUIDMixin):
    """Permission granted to an admin role."""
    __tablename__ = "admin_role_permissions"

    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("admin_roles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    permission: Mapped[str] = mapped_column(Text, nullable=False, index=True)

    role: Mapped["AdminRole"] = relationship("AdminRole", back_populates="permissions")


class SystemIncident(Base, TimestampMixin, UUIDMixin):
    """
    Durable System Crash, Microservice Failure & Watchdog Incident Record.
    Automatically triggers multi-channel SuperAdmin notifications with full diagnostics.
    """
    __tablename__ = "system_incidents"

    fingerprint: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    severity: Mapped[str] = mapped_column(Text, default="critical", nullable=False, index=True)
    source: Mapped[str] = mapped_column(Text, default="fastapi_unhandled", nullable=False, index=True)
    status: Mapped[str] = mapped_column(Text, default="open", nullable=False, index=True)
    service_name: Mapped[str] = mapped_column(Text, default="shopno_api", nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    error_type: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    endpoint: Mapped[Optional[str]] = mapped_column(Text, nullable=True, index=True)
    http_method: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    correlation_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True, index=True)
    affected_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    traceback_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    system_snapshot: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    notified_superadmins: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    occurrence_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    acknowledged_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
