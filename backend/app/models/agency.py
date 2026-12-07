"""
Agency Financials and Commissions Models.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class AgencyCommission(Base, TimestampMixin, UUIDMixin):
    """
    Corresponds to public.agency_commissions.
    Tracks commissions credited to partner agencies upon confirmed bookings.
    """
    __tablename__ = "agency_commissions"

    agency_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True)
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    commission_rate: Mapped[float] = mapped_column(Numeric(5, 2), default=5.0)
    currency: Mapped[str] = mapped_column(Text, default="BDT")
    status: Mapped[str] = mapped_column(Text, default="credited", index=True)  # pending, credited, paid_out, reversed
    transaction_reference: Mapped[Optional[str]] = mapped_column(Text, unique=True)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column("metadata", JSON, default=dict)


class AgencyBankAccount(Base, TimestampMixin, UUIDMixin):
    """Corresponds to public.agency_bank_accounts."""
    __tablename__ = "agency_bank_accounts"

    agency_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True)
    bank_name: Mapped[str] = mapped_column(Text, nullable=False)
    branch_name: Mapped[Optional[str]] = mapped_column(Text)
    account_number: Mapped[str] = mapped_column(Text, nullable=False)
    routing_number: Mapped[Optional[str]] = mapped_column(Text)
    is_primary: Mapped[bool] = mapped_column(default=True)


class CommissionRule(Base, TimestampMixin, UUIDMixin):
    """
    Versioned commission rule supporting global, agency, service, destination,
    seasonal, and promotional rules with priority ordering & min/max caps.
    """
    __tablename__ = "commission_rules"

    name: Mapped[str] = mapped_column(Text, nullable=False)
    rule_scope: Mapped[str] = mapped_column(Text, nullable=False, default="global", index=True)
    agency_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("agencies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    service_type: Mapped[Optional[str]] = mapped_column(Text, nullable=True, index=True)
    destination: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    season_tag: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    promo_code: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    commission_mode: Mapped[str] = mapped_column(Text, nullable=False, default="percentage")
    percentage_rate: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=5.0)
    fixed_amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    min_commission_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    max_commission_paisa: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100, index=True)
    effective_from: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    effective_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)

    versions: Mapped[List["CommissionRuleVersion"]] = relationship(
        "CommissionRuleVersion",
        back_populates="rule",
        cascade="all, delete-orphan",
        order_by="CommissionRuleVersion.version.desc()",
    )


class CommissionRuleVersion(Base, UUIDMixin):
    """Immutable snapshot history for commission rule edits."""
    __tablename__ = "commission_rule_versions"

    rule_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("commission_rules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    change_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    changed_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    rule: Mapped["CommissionRule"] = relationship("CommissionRule", back_populates="versions")
