"""
Fraud Detection, Risk Scoring, Suspicious Activities, Rules & Case Investigation Models.
Maps to `fraud_detection_logs`, `suspicious_activities`, `fraud_rules`, and `fraud_cases`.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    Index,
    Integer,
    JSON,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


FRAUD_RISK_LEVELS = ("low", "medium", "high", "critical")
FRAUD_CASE_STATUSES = (
    "open",
    "on_hold",
    "under_investigation",
    "approved",
    "rejected",
    "payment_blocked",
    "account_suspended",
    "escalated",
    "resolved",
)


class FraudDetectionLog(Base, UUIDMixin):
    """Corresponds to public.fraud_detection_logs."""

    __tablename__ = "fraud_detection_logs"
    __table_args__ = (
        CheckConstraint(
            "risk_level IN ('low', 'medium', 'high', 'critical')",
            name="chk_fraud_detection_logs_risk_level",
        ),
        Index("ix_fraud_logs_entity", "entity_type", "entity_id"),
        Index("ix_fraud_logs_risk_flagged", "risk_level", "is_flagged"),
    )

    entity_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)  # booking, payment, user, agency
    entity_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    booking_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    payment_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    agency_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)

    fraud_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False, index=True)
    risk_level: Mapped[str] = mapped_column(Text, default="low", nullable=False, index=True)
    booking_risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    payment_risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    account_agency_risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    fraud_indicators: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_flagged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    action_taken: Mapped[str] = mapped_column(Text, default="allow", nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    device_fingerprint: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )


class SuspiciousActivity(Base, UUIDMixin):
    """Corresponds to public.suspicious_activities."""

    __tablename__ = "suspicious_activities"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')",
            name="chk_suspicious_activities_severity",
        ),
        Index("ix_suspicious_activities_sev_created", "severity", "created_at"),
    )

    activity_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    admin_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    agency_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    entity_type: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    entity_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    location: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    device_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    severity: Mapped[str] = mapped_column(Text, default="medium", nullable=False, index=True)
    risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    indicators: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    is_investigated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    investigation_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )


class FraudRule(Base, UUIDMixin, TimestampMixin):
    """Configurable rule definition for the 0-100 risk scoring engine (`fraud_rules`)."""

    __tablename__ = "fraud_rules"
    __table_args__ = (
        CheckConstraint(
            "category IN ('booking', 'payment', 'account', 'agency')",
            name="chk_fraud_rules_category",
        ),
        CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')",
            name="chk_fraud_rules_severity",
        ),
    )

    code: Mapped[str] = mapped_column(Text, unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    condition_config: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    weight: Mapped[float] = mapped_column(Float, default=15.0, nullable=False)
    severity: Mapped[str] = mapped_column(Text, default="medium", nullable=False)
    action_on_trigger: Mapped[str] = mapped_column(
        Text, default="manual_review", nullable=False
    )  # allow, flag, manual_review, on_hold, escalate
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)


class FraudCase(Base, UUIDMixin, TimestampMixin):
    """Investigation & manual review queue case (`fraud_cases`)."""

    __tablename__ = "fraud_cases"
    __table_args__ = (
        CheckConstraint(
            "risk_level IN ('low', 'medium', 'high', 'critical')",
            name="chk_fraud_cases_risk_level",
        ),
        CheckConstraint(
            "status IN ('open', 'on_hold', 'under_investigation', 'approved', 'rejected', "
            "'payment_blocked', 'account_suspended', 'escalated', 'resolved')",
            name="chk_fraud_cases_status",
        ),
        Index("ix_fraud_cases_status_risk", "status", "risk_level"),
    )

    case_number: Mapped[str] = mapped_column(Text, unique=True, nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    booking_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    payment_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    agency_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)

    risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False, index=True)
    risk_level: Mapped[str] = mapped_column(Text, default="medium", nullable=False, index=True)
    status: Mapped[str] = mapped_column(Text, default="on_hold", nullable=False, index=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    score_breakdown: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    assigned_to: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    escalation_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    resolution_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    decided_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
