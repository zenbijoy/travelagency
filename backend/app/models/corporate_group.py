"""Corporate & Group Travel Management Domain Models.

Distinct from the friends escrow ``GroupTrip`` (``group_trips``): these
tables cover office tours, school trips and large family groups that need
a formal approval workflow (requested -> manager -> agency -> confirmed),
per-member identity details, group bookings priced per member, and a
single group invoice with advance / balance / split payments.

Money is stored as integer paisa (1 BDT = 100 paisa) everywhere, exactly
like the group-trip escrow wallet. Passport / NID values are stored as
supplied by the operator; in production they must be encrypted at rest
before this table holds real customer documents.
"""

import uuid
from datetime import date, datetime, timezone
from typing import List, Optional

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


class CorporateGroup(Base, TimestampMixin, UUIDMixin):
    """Corresponds to public.corporate_groups."""

    __tablename__ = "corporate_groups"

    # Who owns / operates the group. agency_id is None for direct platform groups.
    agency_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("agencies.id", ondelete="SET NULL"), index=True, nullable=True
    )
    tenant_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("tenants.id", ondelete="SET NULL"), index=True, nullable=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(index=True, nullable=False)

    name: Mapped[str] = mapped_column(Text, nullable=False)
    # office | school | family | other
    group_type: Mapped[str] = mapped_column(Text, default="office", nullable=False)
    organisation_name: Mapped[Optional[str]] = mapped_column(Text)
    contact_name: Mapped[Optional[str]] = mapped_column(Text)
    contact_email: Mapped[Optional[str]] = mapped_column(Text)
    contact_phone: Mapped[Optional[str]] = mapped_column(Text)

    destination: Mapped[str] = mapped_column(Text, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_members: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text)

    # requested | manager_approved | agency_approved | confirmed | rejected | cancelled
    status: Mapped[str] = mapped_column(Text, default="requested", nullable=False, index=True)

    members: Mapped[List["CorporateGroupMember"]] = relationship(
        "CorporateGroupMember", back_populates="group", cascade="all, delete-orphan"
    )
    bookings: Mapped[List["CorporateGroupBooking"]] = relationship(
        "CorporateGroupBooking", back_populates="group", cascade="all, delete-orphan"
    )
    approvals: Mapped[List["CorporateGroupApproval"]] = relationship(
        "CorporateGroupApproval",
        back_populates="group",
        cascade="all, delete-orphan",
        order_by="CorporateGroupApproval.created_at",
    )
    invoices: Mapped[List["CorporateGroupInvoice"]] = relationship(
        "CorporateGroupInvoice", back_populates="group", cascade="all, delete-orphan"
    )
    payments: Mapped[List["CorporateGroupPayment"]] = relationship(
        "CorporateGroupPayment", back_populates="group", cascade="all, delete-orphan"
    )


class CorporateGroupMember(Base, TimestampMixin, UUIDMixin):
    """One traveller inside a corporate / group trip.

    Corresponds to public.corporate_group_members. ``user_id`` is optional:
    school children and family members often have no platform account.
    """

    __tablename__ = "corporate_group_members"

    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("corporate_groups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(index=True, nullable=True)
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    age: Mapped[Optional[int]] = mapped_column(Integer)
    # member | lead
    role: Mapped[str] = mapped_column(Text, default="member", nullable=False)
    passport_number: Mapped[Optional[str]] = mapped_column(Text)
    nid_number: Mapped[Optional[str]] = mapped_column(Text)
    meal_preference: Mapped[Optional[str]] = mapped_column(Text)
    special_needs: Mapped[Optional[str]] = mapped_column(Text)
    phone: Mapped[Optional[str]] = mapped_column(Text)
    email: Mapped[Optional[str]] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    group: Mapped["CorporateGroup"] = relationship(
        "CorporateGroup", back_populates="members"
    )


class CorporateGroupBooking(Base, TimestampMixin, UUIDMixin):
    """A flight / hotel / package / tour / train booked for the whole group.

    Corresponds to public.corporate_group_bookings. Pricing is per member
    at booking time; ``member_count`` is snapshotted so later member
    changes never rewrite a confirmed booking total.
    """

    __tablename__ = "corporate_group_bookings"

    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("corporate_groups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # flight | hotel | package | tour | train
    product_type: Mapped[str] = mapped_column(Text, nullable=False)
    product_name: Mapped[str] = mapped_column(Text, nullable=False)
    provider_name: Mapped[Optional[str]] = mapped_column(Text)
    per_member_price_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    member_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_price_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    booking_reference: Mapped[str] = mapped_column(Text, unique=True, nullable=False, index=True)
    # confirmed | cancelled
    status: Mapped[str] = mapped_column(Text, default="confirmed", nullable=False, index=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    booked_by: Mapped[uuid.UUID] = mapped_column(nullable=False)

    group: Mapped["CorporateGroup"] = relationship(
        "CorporateGroup", back_populates="bookings"
    )


class CorporateGroupApproval(Base, UUIDMixin):
    """Immutable approval-history row for one status transition.

    Corresponds to public.corporate_group_approvals.
    """

    __tablename__ = "corporate_group_approvals"

    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("corporate_groups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    decided_by: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    decided_by_name: Mapped[Optional[str]] = mapped_column(Text)
    # approve_manager | approve_agency | confirm | reject | cancel
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    from_status: Mapped[str] = mapped_column(Text, nullable=False)
    to_status: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )

    group: Mapped["CorporateGroup"] = relationship(
        "CorporateGroup", back_populates="approvals"
    )


class CorporateGroupInvoice(Base, TimestampMixin, UUIDMixin):
    """Single invoice per group. Totals are recomputed from bookings/payments.

    Corresponds to public.corporate_group_invoices.
    """

    __tablename__ = "corporate_group_invoices"

    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("corporate_groups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invoice_number: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    total_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    advance_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    paid_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    balance_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    due_date: Mapped[Optional[date]] = mapped_column(Date)
    # unpaid | partially_paid | paid | cancelled
    status: Mapped[str] = mapped_column(Text, default="unpaid", nullable=False, index=True)

    group: Mapped["CorporateGroup"] = relationship(
        "CorporateGroup", back_populates="invoices"
    )
    payments: Mapped[List["CorporateGroupPayment"]] = relationship(
        "CorporateGroupPayment", back_populates="invoice"
    )


class CorporateGroupPayment(Base, UUIDMixin):
    """One payment against a group invoice, optionally split per member.

    Corresponds to public.corporate_group_payments. ``split_shares`` maps
    member id (str) -> paisa when the payment is split unevenly; empty
    means an equal split across active members.
    """

    __tablename__ = "corporate_group_payments"

    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("corporate_groups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("corporate_group_invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    paid_by_member_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("corporate_group_members.id", ondelete="SET NULL"), nullable=True
    )
    paid_by_user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    # bkash | nagad | rocket | bank | card | cash
    payment_method: Mapped[str] = mapped_column(Text, nullable=False)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    transaction_reference: Mapped[Optional[str]] = mapped_column(Text, index=True)
    # completed | failed | refunded
    status: Mapped[str] = mapped_column(Text, default="completed", nullable=False)
    split_shares: Mapped[dict] = mapped_column(JSON, default=dict)
    note: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )

    group: Mapped["CorporateGroup"] = relationship(
        "CorporateGroup", back_populates="payments"
    )
    invoice: Mapped["CorporateGroupInvoice"] = relationship(
        "CorporateGroupInvoice", back_populates="payments"
    )
