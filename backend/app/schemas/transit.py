"""
Pydantic schemas for Bangladesh Railway schedules and Intercity Bus & Launch tracking.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class StationStopSchema(BaseModel):
    station_code: str
    station_name_en: str
    station_name_bn: str
    arrival_time: str
    departure_time: str
    halt_minutes: int
    distance_km: float
    platform: Optional[str] = "1"


class TrainScheduleResponse(BaseModel):
    id: str
    train_number: str
    train_name: str
    train_name_bn: str
    train_type: str
    origin_city: str
    destination_city: str
    departure_time: str
    arrival_time: str
    duration_text: str
    off_day: Optional[str] = None
    total_distance_km: float
    base_price: float
    currency: str = "BDT"
    available_seats: int
    classes: List[str]
    delay_minutes: int = 0
    running_status: str = "on_time"
    confidence_score: float = 0.95
    is_live_telemetry: bool = False
    schedule_stops: List[StationStopSchema] = []
    last_synced_at: Optional[str] = None


class TrainLiveStatusResponse(BaseModel):
    train_number: str
    train_name: str
    train_name_bn: str
    origin_city: str
    destination_city: str
    current_station: str
    next_station: str
    eta_next_station: str
    speed_kmh: float
    delay_minutes: int
    running_status: str
    platform: str
    latitude: float
    longitude: float
    confidence_score: float
    data_source: str
    last_updated: str


class IntercityTransitResponse(BaseModel):
    id: str
    service_type: str  # bus, launch, ferry
    operator_name: str
    operator_name_bn: str
    vehicle_number: str
    route_code: str
    origin_city: str
    origin_bn: str
    destination_city: str
    destination_bn: str
    terminal_point: str
    departure_time: str
    arrival_time: str
    fare_bdt: float
    vehicle_class: str
    total_seats: int
    available_seats: int
    current_lat: Optional[float] = None
    current_lng: Optional[float] = None
    current_speed_kmh: float = 0.0
    heading: float = 0.0
    traffic_status: str = "clear"
    status: str = "running"
    stops: List[Dict[str, Any]] = []


class LiveVehicleTelemetry(BaseModel):
    vehicle_id: str
    service_type: str
    operator_name: str
    latitude: float
    longitude: float
    speed_kmh: float
    heading: float
    next_stop_name: str
    eta_minutes: int
    traffic_status: str
    delay_minutes: int = 0
    recorded_at: str
