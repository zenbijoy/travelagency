"""Schemas for Feature 6: currency & expenses (Decimal, frozen FX)."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class ExchangeRateIn(BaseModel):
    currency: str = Field(..., min_length=3, max_length=3)
    rate_bdt_per_unit: Decimal = Field(..., gt=0)
    source: str = Field(default="manual", max_length=80)


class ExchangeRateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    currency: str
    rate_bdt_per_unit: Decimal
    source: str
    captured_at: datetime


class ExpenseCreate(BaseModel):
    trip_ref: str = Field(..., min_length=2, max_length=120)
    category: str = Field(default="other")
    amount_minor: int = Field(..., gt=0)
    currency: str = Field(default="BDT", min_length=3, max_length=3)
    paid_by: str = Field(default="me", max_length=80)
    note: Optional[str] = None
    spent_on: date


class ExpenseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    trip_ref: str
    category: str
    amount_minor: int
    currency: str
    rate_snapshot_id: Optional[uuid.UUID] = None
    amount_bdt_paisa: int
    paid_by: str
    note: Optional[str] = None
    spent_on: date


class SplitIn(BaseModel):
    members: List[str] = Field(..., min_length=1, max_length=20)
    mode: str = Field(default="equal", pattern="^(equal|percent)$")
    percents: Optional[List[int]] = None  # required when mode == percent; must sum to 100


class SplitOut(BaseModel):
    expense_id: uuid.UUID
    member: str
    share_minor: int
    share_bdt_paisa: int


class SettlementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    trip_ref: str
    from_member: str
    to_member: str
    amount_bdt_paisa: int
    status: str


class TripSummaryOut(BaseModel):
    trip_ref: str
    total_bdt_paisa: int
    by_category_bdt_paisa: dict
    expense_count: int
    members: List[str]
    settlements: List[SettlementOut]
