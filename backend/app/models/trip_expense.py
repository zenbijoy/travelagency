"""
Currency & expense models (Feature 6).

Money rule: amounts are integer minor units (paisa for BDT, cents for
USD/EUR, yen for JPY) plus the FX snapshot they were converted with.
``amount_bdt_paisa`` is frozen at creation time -- an old expense is
never revalued at today's rate.
"""

import uuid
from datetime import date, datetime, timezone
from typing import Optional
from decimal import Decimal
from sqlalchemy import func, BigInteger, Date, DateTime, ForeignKey, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class ExchangeRateSnapshot(Base, UUIDMixin):
    """BDT per 1 unit of ``currency`` at capture time. BDT itself is 1."""

    __tablename__ = "exchange_rate_snapshots"

    currency: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    rate_bdt_per_unit: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    source: Mapped[str] = mapped_column(Text, default="manual", nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(), nullable=False)


class CustomerTripExpense(Base, UUIDMixin):
    __tablename__ = "customer_trip_expenses"

    trip_ref: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    category: Mapped[str] = mapped_column(Text, default="other", nullable=False)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    rate_snapshot_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("exchange_rate_snapshots.id", ondelete="SET NULL"), nullable=True
    )
    amount_bdt_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    paid_by: Mapped[str] = mapped_column(Text, default="me", nullable=False)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    spent_on: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(), nullable=False)


class CustomerExpenseSplit(Base, UUIDMixin):
    __tablename__ = "customer_expense_splits"

    expense_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("customer_trip_expenses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    member: Mapped[str] = mapped_column(Text, nullable=False)
    share_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    share_bdt_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)


class CustomerExpenseSettlement(Base, UUIDMixin):
    __tablename__ = "customer_expense_settlements"

    trip_ref: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    from_member: Mapped[str] = mapped_column(Text, nullable=False)
    to_member: Mapped[str] = mapped_column(Text, nullable=False)
    amount_bdt_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(Text, default="pending", nullable=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(), nullable=False)
