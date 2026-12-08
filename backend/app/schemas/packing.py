"""Schemas for Feature 7: weather-based packing lists."""

import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class PackingGenerateIn(BaseModel):
    destination: str = Field(..., min_length=2, max_length=120)
    start_date: date
    end_date: date
    trip_ref: Optional[str] = None
    use_forecast: bool = False  # True asks the weather provider; falls back to climate


class PackingItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    list_id: uuid.UUID
    name: str
    category: str
    required: bool
    checked: bool
    reason: Optional[str] = None


class PackingListOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    user_id: uuid.UUID
    trip_ref: Optional[str] = None
    destination: str
    start_date: date
    end_date: date
    source_kind: str
    forecast_status: str
    weather_snapshot: Dict[str, Any]
    items: List[PackingItemOut] = Field(default_factory=list)
    created_at: datetime


class PackingCheckIn(BaseModel):
    checked: bool
