"""Schemas for Feature 1: price watch (evaluation + honest forecast)."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class FareSnapshotIn(BaseModel):
    route_key: str = Field(..., min_length=2, max_length=120)
    travel_date: date
    lowest_price_paisa: int = Field(..., gt=0)
    source: str = Field(default="internal_inventory", max_length=80)


class FareSnapshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    route_key: str
    travel_date: date
    lowest_price_paisa: int
    source: str
    captured_at: datetime


class PriceForecastOut(BaseModel):
    """Moving-average / seasonal-baseline estimate. Never a guarantee."""

    route_key: str
    travel_date: date
    current_price_paisa: int
    estimated_price_paisa: Optional[int] = None
    lower_bound_paisa: Optional[int] = None
    upper_bound_paisa: Optional[int] = None
    moving_average_paisa: Optional[int] = None
    seasonal_baseline_paisa: Optional[int] = None
    median_price_paisa: Optional[int] = None
    samples_used: int = 0
    verdict: str = "insufficient_data"  # WAIT | STABLE | BUY_NOW | insufficient_data
    confidence: str = "none"  # none | low | medium
    disclaimer: str = (
        "এটি অতীত ভাড়ার moving-average ও seasonal baseline থেকে একটি "
        "পরিসংখ্যানগত অনুমান; দাম কমবে বা বাড়বে তার নিশ্চয়তা দেয় না।"
    )


class AlertEvaluationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    alert_id: uuid.UUID
    evaluated_at: datetime
    snapshot_price_paisa: int
    median_price_paisa: Optional[int] = None
    rule_triggered: str
    triggered: bool
    suppressed: bool
    suppress_reason: str
    notified_at: Optional[datetime] = None


class EvaluateAlertIn(BaseModel):
    current_price_paisa: int = Field(..., gt=0)
    now: Optional[datetime] = None  # tests / backfill; defaults to server time


class EvaluateAlertOut(BaseModel):
    evaluation: AlertEvaluationOut
    notification_queued: bool
    message: str
