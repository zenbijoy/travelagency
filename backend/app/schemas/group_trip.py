"""
Pydantic Schemas for Friends Group Tour, Shared Escrow Wallet,
bKash/Nagad Deposits, Direct Bookings, and Split-Bill Settlements.
"""

import uuid
from datetime import date, datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class PaymentMethod(str, Enum):
    BKASH = "bkash"
    NAGAD = "nagad"
    ROCKET = "rocket"
    BANK = "bank"
    WALLET = "wallet"
    ESCROW = "escrow"


class BookingType(str, Enum):
    HOTEL = "hotel"
    VEHICLE = "vehicle"
    ACTIVITY = "activity"


class GroupMemberRole(str, Enum):
    OWNER = "owner"
    EDITOR = "editor"
    VIEWER = "viewer"


# 1. Trip Models
class GroupTripCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=120, description="Tour name e.g. ফ্রেন্ডস গ্রুপ ট্যুর")
    destination: str = Field(..., min_length=2, max_length=100, description="Destination: সাজেক ভ্যালি, কক্সবাজার, বান্দরবান, সিলেট, etc.")
    start_date: date
    end_date: date
    target_budget_bdt: float = Field(default=0.0, ge=0, description="Target total budget in BDT")
    currency: str = Field(default="BDT")


class GroupMemberResponse(BaseModel):
    trip_id: uuid.UUID
    user_id: uuid.UUID
    role: str
    display_name: Optional[str] = None
    joined_at: datetime
    total_deposited_paisa: int = 0
    total_deposited_bdt: str = "0.00"

    model_config = ConfigDict(from_attributes=True)


class GroupTripResponse(BaseModel):
    id: uuid.UUID
    owner_id: uuid.UUID
    title: str
    destination: str
    start_date: date
    end_date: date
    currency: str
    target_budget_paisa: int
    target_budget_bdt: str
    invite_code: Optional[str]
    invite_link: Optional[str] = None
    status: str
    members_count: int = 0
    wallet_balance_paisa: int = 0
    wallet_balance_bdt: str = "0.00"
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class JoinTripRequest(BaseModel):
    invite_code: str = Field(..., min_length=4, description="Trip invite code or token")
    display_name: Optional[str] = Field(default=None, description="Friend's display name")


# 2. Shared Escrow Wallet Models
class WalletDepositRequest(BaseModel):
    amount_bdt: float = Field(..., gt=0, description="Deposit amount in BDT e.g. 5000.00")
    payment_method: PaymentMethod = Field(default=PaymentMethod.BKASH, description="bkash or nagad")
    phone_number: str = Field(..., min_length=11, max_length=15, description="MFS Account Phone e.g. 01711000000")
    user_name: Optional[str] = Field(default="সহযাত্রী", description="Depositor friend name")
    trx_id: Optional[str] = Field(default=None, description="Optional custom TrxID or auto-generated")


class WalletDepositResponse(BaseModel):
    wallet_id: uuid.UUID
    transaction_id: uuid.UUID
    trx_id: str
    payment_method: str
    amount_paisa: int
    amount_bdt: str
    new_balance_paisa: int
    new_balance_bdt: str
    status: str
    message: str


class WalletTransactionResponse(BaseModel):
    id: uuid.UUID
    wallet_id: uuid.UUID
    trip_id: uuid.UUID
    user_id: uuid.UUID
    user_name: str
    transaction_type: str
    payment_method: str
    amount_paisa: int
    amount_bdt: str
    trx_id: str
    phone_number: Optional[str] = None
    status: str
    description: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MemberDepositContribution(BaseModel):
    user_id: uuid.UUID
    user_name: str
    total_deposited_paisa: int
    total_deposited_bdt: str
    deposits_count: int


class WalletSummaryResponse(BaseModel):
    wallet_id: uuid.UUID
    trip_id: uuid.UUID
    balance_paisa: int
    balance_bdt: str
    target_amount_paisa: int
    target_amount_bdt: str
    collection_percentage: float
    total_deposited_paisa: int
    total_deposited_bdt: str
    total_spent_on_bookings_paisa: int
    total_spent_on_bookings_bdt: str
    status: str
    currency: str
    deposits_by_member: List[MemberDepositContribution] = []
    recent_transactions: List[WalletTransactionResponse] = []


# 3. Direct Hotel & Vehicle Booking from Shared Wallet
class BookServiceRequest(BaseModel):
    booking_type: BookingType = Field(..., description="hotel, vehicle, or activity")
    destination: str = Field(default="সাজেক ভ্যালি", description="Destination city/region")
    title: str = Field(..., description="E.g. মেঘ মাচাং রিসোর্ট or মহিন্দ্রা চাঁদের গাড়ি")
    provider_name: str = Field(..., description="E.g. সাজেক ইকো রিসোর্ট লিমিটেড or খাগড়াছড়ি জীপ সমিতি")
    cost_bdt: float = Field(..., gt=0, description="Total booking cost in BDT")
    details: Dict[str, Any] = Field(default_factory=dict, description="Metadata: check-in, room type, seats, etc.")


class GroupBookingResponse(BaseModel):
    id: uuid.UUID
    trip_id: uuid.UUID
    booking_type: str
    destination: str
    title: str
    provider_name: str
    cost_paisa: int
    cost_bdt: str
    booking_reference: str
    status: str
    paid_from_wallet: bool
    booked_by: uuid.UUID
    booked_by_name: str
    details: Dict[str, Any]
    new_wallet_balance_paisa: int
    new_wallet_balance_bdt: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# 4. Split-Bill and Settlement
class ExpenseCreateRequest(BaseModel):
    description: str = Field(..., min_length=2, description="Expense name e.g. রাতের বারবিকিউ পার্টি")
    amount_bdt: float = Field(..., gt=0, description="Amount in BDT")
    paid_by_user_id: Optional[uuid.UUID] = Field(default=None, description="Payer UUID or defaults to current user")
    paid_by_name: Optional[str] = Field(default=None, description="Payer name")
    paid_from_wallet: bool = Field(default=False, description="Whether paid directly from shared escrow wallet")
    split_type: str = Field(default="equal", description="equal or shares")
    participant_ids: Optional[List[uuid.UUID]] = Field(default=None, description="Participants to split between")
    custom_shares: Optional[Dict[str, int]] = Field(default=None, description="Weight/shares per user")


class ExpenseResponse(BaseModel):
    id: uuid.UUID
    trip_id: uuid.UUID
    paid_by: uuid.UUID
    payer_name: Optional[str]
    amount_paisa: int
    amount_bdt: str
    description: str
    split: Dict[str, Any]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DebtTransfer(BaseModel):
    from_user_id: str
    from_user_name: str
    to_user_id: str
    to_user_name: str
    amount_paisa: int
    amount_bdt: str


class MemberBalance(BaseModel):
    user_id: str
    user_name: str
    net_balance_paisa: int
    net_balance_bdt: str
    status: str  # creditor, debtor, settled


class SettlementResponse(BaseModel):
    trip_id: uuid.UUID
    trip_title: str
    total_expenses_paisa: int
    total_expenses_bdt: str
    shared_wallet_balance_paisa: int
    shared_wallet_balance_bdt: str
    balances: List[MemberBalance]
    suggested_transfers: List[DebtTransfer]


class RefundWalletResponse(BaseModel):
    trip_id: uuid.UUID
    refunded_total_paisa: int
    refunded_total_bdt: str
    refund_per_member_paisa: int
    refund_per_member_bdt: str
    members_count: int
    status: str
    message: str


# 5. Dynamic Bookable Services Catalog
class BookableServiceCatalogItem(BaseModel):
    id: str
    type: str  # "hotel" | "vehicle" | "activity"
    destination: str
    title: str
    subtitle: str
    provider_name: str
    cost_bdt: float
    rating: float = 4.8
    capacity: Optional[str] = None
    badge: Optional[str] = None
    image_url: Optional[str] = None
    amenities: List[str] = Field(default_factory=list)
    description: str = ""
