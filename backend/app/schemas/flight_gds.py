"""
Pydantic Schemas for Live Flight GDS (Amadeus & Travelport) Integration.
"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional
import uuid
from pydantic import BaseModel, ConfigDict, Field


class GdsPassengerInput(BaseModel):
    title: str = Field(default="MR", description="MR, MRS, MS, MSTR, MISS")
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    date_of_birth: Optional[date] = None
    gender: str = Field(default="MALE", description="MALE or FEMALE")
    passenger_type: str = Field(default="adult", description="adult, child, infant")
    passport_number: Optional[str] = Field(None, max_length=30)
    passport_expiry: Optional[date] = None
    nationality: str = Field(default="BD", max_length=3)
    email: Optional[str] = None
    phone: Optional[str] = None
    seat_preference: Optional[str] = None


class FlightGdsSearchRequest(BaseModel):
    origin: str = Field(..., min_length=3, max_length=3, description="3-letter IATA (e.g. DAC, CXB, CGP, DXB)")
    destination: str = Field(..., min_length=3, max_length=3, description="3-letter IATA (e.g. CXB, DAC, SIN, BKK)")
    departure_date: date = Field(..., description="Flight date YYYY-MM-DD")
    return_date: Optional[date] = Field(None, description="Return date for round-trip")
    adults: int = Field(default=1, ge=1, le=9)
    children: int = Field(default=0, ge=0, le=8)
    infants: int = Field(default=0, ge=0, le=4)
    travel_class: str = Field(default="ECONOMY", description="ECONOMY, PREMIUM_ECONOMY, BUSINESS, FIRST")
    direct_flights_only: bool = Field(default=False)


class FlightGdsSegment(BaseModel):
    carrier_code: str
    airline_name: str
    flight_number: str
    aircraft: str
    origin_iata: str
    destination_iata: str
    departure_time: datetime
    arrival_time: datetime
    duration_text: str
    cabin_class: str
    baggage_allowance: str = "20kg Check-in, 7kg Cabin"


class FlightGdsOffer(BaseModel):
    id: str
    gds_provider: str  # amadeus or travelport
    airline_code: str
    airline_name: str
    flight_number: str
    origin_iata: str
    destination_iata: str
    departure_time: datetime
    arrival_time: datetime
    duration_text: str
    stops: int = 0
    cabin_class: str
    seats_available: int
    base_fare_bdt: float
    tax_bdt: float
    total_fare_bdt: float
    currency: str = "BDT"
    is_refundable: bool = True
    segments: List[FlightGdsSegment]
    raw_offer: Dict[str, Any] = Field(default_factory=dict)


class FlightGdsBookRequest(BaseModel):
    offer_id: str = Field(..., description="Target GDS flight offer ID from search")
    gds_provider: str = Field(default="amadeus")
    passengers: List[GdsPassengerInput] = Field(..., min_length=1)
    contact_email: str
    contact_phone: str
    cabin_class: str = "ECONOMY"
    special_requests: Optional[str] = None
    offer_data: Optional[Dict[str, Any]] = None  # Full offer payload if client passes directly


class FlightGdsBookingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    booking_id: Optional[uuid.UUID]
    pnr_code: str = Field(..., description="6-character airline Passenger Name Record")
    gds_provider: str
    gds_order_id: Optional[str]
    airline_code: str
    airline_name: str
    flight_number: str
    origin_iata: str
    destination_iata: str
    departure_time: datetime
    arrival_time: datetime
    cabin_class: str
    ticket_number: Optional[str] = Field(None, description="IATA 13-digit e-ticket document number")
    pnr_status: str
    passenger_details: List[Dict[str, Any]]
    fare_details: Dict[str, Any]
    created_at: datetime
