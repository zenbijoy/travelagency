"""
Group Trip and Shared Escrow Wallet Domain Models.
Supports Friends Group Tours (Sajek, Cox's Bazar, etc.),
Shared Escrow Wallets, bKash/Nagad Deposits, and Direct Bookings.
"""

import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class GroupTrip(Base, TimestampMixin, UUIDMixin):
    """Corresponds to public.group_trips."""
    __tablename__ = "group_trips"

    owner_id: Mapped[uuid.UUID] = mapped_column(index=True, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    destination: Mapped[str] = mapped_column(Text, default="সাজেক ভ্যালি", nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    target_budget_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    invite_code: Mapped[Optional[str]] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[str] = mapped_column(Text, default="active", nullable=False)

    # Relationships
    members: Mapped[List["GroupMember"]] = relationship(
        "GroupMember", back_populates="trip", cascade="all, delete-orphan"
    )
    wallet: Mapped[Optional["GroupTripWallet"]] = relationship(
        "GroupTripWallet", back_populates="trip", uselist=False, cascade="all, delete-orphan"
    )
    bookings: Mapped[List["GroupTripBooking"]] = relationship(
        "GroupTripBooking", back_populates="trip", cascade="all, delete-orphan"
    )
    expenses: Mapped[List["TripExpense"]] = relationship(
        "TripExpense", back_populates="trip", cascade="all, delete-orphan"
    )


class GroupMember(Base):
    """Corresponds to public.group_members."""
    __tablename__ = "group_members"

    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("group_trips.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, index=True)
    role: Mapped[str] = mapped_column(Text, default="editor", nullable=False)  # owner, editor, viewer
    display_name: Mapped[Optional[str]] = mapped_column(Text)
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )

    trip: Mapped["GroupTrip"] = relationship("GroupTrip", back_populates="members")


class GroupTripWallet(Base, TimestampMixin, UUIDMixin):
    """Corresponds to public.group_trip_wallets."""
    __tablename__ = "group_trip_wallets"

    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("group_trips.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    target_amount_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    balance_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    status: Mapped[str] = mapped_column(Text, default="active", nullable=False)  # active, locked, settled, refunded

    trip: Mapped["GroupTrip"] = relationship("GroupTrip", back_populates="wallet")
    transactions: Mapped[List["GroupWalletTransaction"]] = relationship(
        "GroupWalletTransaction", back_populates="wallet", cascade="all, delete-orphan"
    )


class GroupWalletTransaction(Base, UUIDMixin):
    """Corresponds to public.group_wallet_transactions."""
    __tablename__ = "group_wallet_transactions"

    wallet_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("group_trip_wallets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("group_trips.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    user_name: Mapped[str] = mapped_column(Text, nullable=False)
    transaction_type: Mapped[str] = mapped_column(Text, nullable=False)  # deposit, booking_payment, expense_payout, refund
    payment_method: Mapped[str] = mapped_column(Text, nullable=False)  # bkash, nagad, rocket, bank, wallet, escrow
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    trx_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    phone_number: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default="completed", nullable=False)
    reference_id: Mapped[Optional[uuid.UUID]] = mapped_column(index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )

    wallet: Mapped["GroupTripWallet"] = relationship("GroupTripWallet", back_populates="transactions")


class GroupTripBooking(Base, TimestampMixin, UUIDMixin):
    """Corresponds to public.group_trip_bookings."""
    __tablename__ = "group_trip_bookings"

    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("group_trips.id", ondelete="CASCADE"), nullable=False, index=True
    )
    wallet_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("group_trip_wallets.id", ondelete="CASCADE"), nullable=False
    )
    booking_type: Mapped[str] = mapped_column(Text, nullable=False)  # hotel, vehicle, activity
    destination: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    provider_name: Mapped[str] = mapped_column(Text, nullable=False)
    cost_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    booking_reference: Mapped[str] = mapped_column(Text, nullable=False, unique=True, index=True)
    status: Mapped[str] = mapped_column(Text, default="confirmed", nullable=False)
    paid_from_wallet: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    booked_by: Mapped[uuid.UUID] = mapped_column(nullable=False)
    booked_by_name: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)

    trip: Mapped["GroupTrip"] = relationship("GroupTrip", back_populates="bookings")


class TripExpense(Base, UUIDMixin):
    """Corresponds to public.trip_expenses."""
    __tablename__ = "trip_expenses"

    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("group_trips.id", ondelete="CASCADE"), nullable=False, index=True
    )
    paid_by: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    payer_name: Mapped[Optional[str]] = mapped_column(Text)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    split: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )

    trip: Mapped["GroupTrip"] = relationship("GroupTrip", back_populates="expenses")
