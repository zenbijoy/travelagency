"""Pydantic schemas for Corporate & Group Travel Management."""

import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


GROUP_TYPES = ("office", "school", "family", "other")
GROUP_STATUSES = (
    "requested",
    "manager_approved",
    "agency_approved",
    "confirmed",
    "rejected",
    "cancelled",
)
APPROVAL_DECISIONS = ("approve_manager", "approve_agency", "confirm", "reject", "cancel")
PRODUCT_TYPES = ("flight", "hotel", "package", "tour", "train")
PAYMENT_METHODS = ("bkash", "nagad", "rocket", "bank", "card", "cash")


class CorporateGroupCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    group_type: str = Field("office", pattern="^(office|school|family|other)$")
    organisation_name: Optional[str] = Field(None, max_length=200)
    contact_name: Optional[str] = Field(None, max_length=150)
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = Field(None, max_length=20)
    agency_id: Optional[uuid.UUID] = None
    destination: str = Field(..., min_length=2, max_length=150)
    start_date: date
    end_date: date
    expected_members: int = Field(1, ge=1, le=500)
    currency: str = Field("BDT", max_length=3)
    notes: Optional[str] = Field(None, max_length=2000)


class CorporateGroupMemberCreate(BaseModel):
    user_id: Optional[uuid.UUID] = None
    full_name: str = Field(..., min_length=2, max_length=150)
    age: Optional[int] = Field(None, ge=0, le=120)
    role: str = Field("member", pattern="^(member|lead)$")
    passport_number: Optional[str] = Field(None, max_length=50)
    nid_number: Optional[str] = Field(None, max_length=50)
    meal_preference: Optional[str] = Field(None, max_length=100)
    special_needs: Optional[str] = Field(None, max_length=500)
    phone: Optional[str] = Field(None, max_length=20)
    email: Optional[str] = None


class CorporateGroupMemberResponse(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    user_id: Optional[uuid.UUID] = None
    full_name: str
    age: Optional[int] = None
    role: str
    passport_number: Optional[str] = None
    nid_number: Optional[str] = None
    meal_preference: Optional[str] = None
    special_needs: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CorporateGroupBookingCreate(BaseModel):
    product_type: str = Field(..., pattern="^(flight|hotel|package|tour|train)$")
    product_name: str = Field(..., min_length=2, max_length=200)
    provider_name: Optional[str] = Field(None, max_length=200)
    per_member_price_bdt: float = Field(..., gt=0)
    currency: str = Field("BDT", max_length=3)
    details: Dict[str, Any] = Field(default_factory=dict)


class CorporateGroupBookingResponse(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    product_type: str
    product_name: str
    provider_name: Optional[str] = None
    per_member_price_paisa: int
    per_member_price_bdt: str
    member_count: int
    total_price_paisa: int
    total_price_bdt: str
    currency: str
    booking_reference: str
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CorporateGroupApprovalCreate(BaseModel):
    decision: str = Field(..., pattern="^(approve_manager|approve_agency|confirm|reject|cancel)$")
    note: Optional[str] = Field(None, max_length=1000)


class CorporateGroupApprovalResponse(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    decided_by: uuid.UUID
    decided_by_name: Optional[str] = None
    decision: str
    from_status: str
    to_status: str
    note: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CorporateGroupPaymentCreate(BaseModel):
    amount_bdt: float = Field(..., gt=0)
    payment_method: str = Field(..., pattern="^(bkash|nagad|rocket|bank|card|cash)$")
    paid_by_member_id: Optional[uuid.UUID] = None
    transaction_reference: Optional[str] = Field(None, max_length=100)
    # member id (str) -> share in BDT; empty dict = equal split across members.
    split_shares_bdt: Dict[str, float] = Field(default_factory=dict)
    note: Optional[str] = Field(None, max_length=500)


class CorporateGroupPaymentResponse(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    invoice_id: uuid.UUID
    paid_by_member_id: Optional[uuid.UUID] = None
    payment_method: str
    amount_paisa: int
    amount_bdt: str
    currency: str
    transaction_reference: Optional[str] = None
    status: str
    split_shares_bdt: Dict[str, str] = Field(default_factory=dict)
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CorporateGroupInvoiceResponse(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    invoice_number: str
    total_paisa: int
    total_bdt: str
    advance_paisa: int
    advance_bdt: str
    paid_paisa: int
    paid_bdt: str
    balance_paisa: int
    balance_bdt: str
    currency: str
    due_date: Optional[date] = None
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CorporateGroupResponse(BaseModel):
    id: uuid.UUID
    agency_id: Optional[uuid.UUID] = None
    tenant_id: Optional[uuid.UUID] = None
    created_by: uuid.UUID
    name: str
    group_type: str
    organisation_name: Optional[str] = None
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    destination: str
    start_date: date
    end_date: date
    expected_members: int
    currency: str
    notes: Optional[str] = None
    status: str
    members_count: int = 0
    total_booked_paisa: int = 0
    total_booked_bdt: str = "0.00"
    paid_paisa: int = 0
    paid_bdt: str = "0.00"
    balance_paisa: int = 0
    balance_bdt: str = "0.00"
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CorporateGroupDetailResponse(CorporateGroupResponse):
    members: List[CorporateGroupMemberResponse] = Field(default_factory=list)
    bookings: List[CorporateGroupBookingResponse] = Field(default_factory=list)
    approvals: List[CorporateGroupApprovalResponse] = Field(default_factory=list)
    invoices: List[CorporateGroupInvoiceResponse] = Field(default_factory=list)
    payments: List[CorporateGroupPaymentResponse] = Field(default_factory=list)
