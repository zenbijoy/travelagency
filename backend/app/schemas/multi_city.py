"""Schemas for Feature 2: multi-city itineraries."""

import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class MultiCityLegIn(BaseModel):
    seq: int = Field(..., ge=1)
    origin: str = Field(..., min_length=2, max_length=80)
    destination: str = Field(..., min_length=2, max_length=80)
    depart_date: date
    transport_type: str = Field(default="flight")
    transport_price_paisa: int = Field(default=0, ge=0)
    transport_provider: Optional[str] = None
    hotel_name: Optional[str] = None
    hotel_price_paisa_per_night: int = Field(default=0, ge=0)
    nights: int = Field(default=0, ge=0)
    notes: Optional[str] = None


class MultiCityLegOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    trip_id: uuid.UUID
    seq: int
    origin: str
    destination: str
    depart_date: date
    transport_type: str
    transport_price_paisa: int
    transport_provider: Optional[str] = None
    hotel_name: Optional[str] = None
    hotel_price_paisa_per_night: int
    nights: int
    notes: Optional[str] = None


class MultiCityTripCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    currency: str = Field(default="BDT", max_length=3)
    legs: List[MultiCityLegIn] = Field(default_factory=list)


class MultiCityTripUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=200)
    status: Optional[str] = None
    legs: Optional[List[MultiCityLegIn]] = None


class MultiCityTripOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    currency: str
    status: str
    total_price_paisa: int
    version_no: int
    legs: List[MultiCityLegOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class TransportOptionIn(BaseModel):
    leg_seq: int = Field(..., ge=1)
    transport_type: str
    provider: str = Field(..., min_length=1, max_length=80)
    price_paisa: int = Field(..., ge=0)


class OptimizeIn(BaseModel):
    options: List[TransportOptionIn] = Field(..., min_length=1)


class OptimizeOut(BaseModel):
    trip_id: uuid.UUID
    chosen: List[Dict[str, Any]]
    total_transport_paisa: int
    total_price_paisa: int
    currency: str


class TripVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    trip_id: uuid.UUID
    version_no: int
    snapshot: Dict[str, Any]
    created_at: datetime
