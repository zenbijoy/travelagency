"""Schemas for Feature 3: live trip tracking."""

import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class ProviderStatusOut(BaseModel):
    configured: bool
    status: str  # BLOCKED | MOCK_ONLY | LIVE
    provider: Optional[str] = None
    reason: str
    mock_available: bool = True


class LiveTripSubscribeIn(BaseModel):
    trip_ref: Optional[str] = None
    flight_number: str = Field(..., min_length=2, max_length=12)
    depart_date: date
    provider: str = Field(default="mock")


class LiveTripSubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    user_id: uuid.UUID
    trip_ref: Optional[str] = None
    flight_number: str
    depart_date: date
    provider: str
    status: str
    last_polled_at: Optional[datetime] = None


class LiveTripEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    subscription_id: uuid.UUID
    event_key: str
    event_type: str
    occurred_at: datetime
    payload: Dict[str, Any]
    is_mock: bool


class PollOut(BaseModel):
    subscription_id: uuid.UUID
    provider: str
    is_mock: bool
    events_new: int
    events_total: int
    notifications: List[Dict[str, Any]]
    latest_status: Optional[Dict[str, Any]] = None
