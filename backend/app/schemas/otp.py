"""
Pydantic Schemas for Telecom OTP and Booking Confirmation Dispatch.
"""

from datetime import datetime
from typing import Optional
import uuid
from pydantic import BaseModel, Field


class OtpSendRequest(BaseModel):
    phone_number: str = Field(..., description="Mobile number (e.g. '01712345678' or '+8801712345678')")
    purpose: str = Field(default="login", description="login, booking_verification, ride_start, delivery_confirm")
    device_token: Optional[str] = Field(None, description="FCM / Expo push token for dual-channel push dispatch")


class OtpSendResponse(BaseModel):
    success: bool
    phone_number: str
    operator: str
    message: str
    expires_in_seconds: int = 300
    dispatch_channels: list[str] = Field(default_factory=lambda: ["sms"])


class OtpVerifyRequest(BaseModel):
    phone_number: str = Field(..., description="Mobile number")
    otp_code: str = Field(..., min_length=4, max_length=6, description="4-to-6 digit OTP code")
    purpose: str = Field(default="login")


class OtpVerifyResponse(BaseModel):
    verified: bool
    phone_number: str
    message: str
    session_token: Optional[str] = None


class BookingConfirmationDispatchRequest(BaseModel):
    booking_id: uuid.UUID
    recipient_phone: Optional[str] = None
    recipient_device_token: Optional[str] = None
    service_type: Optional[str] = None  # flight, train, bus, launch, hotel
