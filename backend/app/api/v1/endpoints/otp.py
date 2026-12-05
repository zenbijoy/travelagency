"""
Authentication & Transactional OTP Endpoints (/api/v1/auth/otp/...).
Integrated with Grameenphone & Banglalink SMS Gateways and Firebase Cloud Messaging (FCM).
"""

import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.exceptions import BadRequestError
from app.core.rate_limit import limiter
from app.models.transit import OtpVerification, SmsDispatchLog
from app.notifications.delivery.push import PushDeliveryAdapter
from app.notifications.delivery.sms import SmsDeliveryAdapter, detect_operator, normalize_phone_e164
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser

router = APIRouter(prefix="/auth/otp", tags=["OTP & SMS Gateways"])
logger = logging.getLogger(__name__)

sms_adapter = SmsDeliveryAdapter()
push_adapter = PushDeliveryAdapter()


class SendOtpRequest(BaseModel):
    phone_number: str = Field(..., description="Bangladesh mobile number, e.g. 01712345678 or +8801712345678")
    purpose: str = Field("login", description="login, booking_verification, ride_start, or delivery_confirm")
    device_push_token: Optional[str] = Field(None, description="Optional FCM or Expo push token")


class VerifyOtpRequest(BaseModel):
    phone_number: str = Field(..., description="Mobile number used to request OTP")
    otp: str = Field(..., min_length=4, max_length=6, description="6-digit OTP code")
    purpose: str = Field("login")


def _hash_otp(otp: str) -> str:
    return hashlib.sha256(otp.encode("utf-8")).hexdigest()


@router.post(
    "/send",
    response_model=StandardResponse[Dict[str, Any]],
    status_code=status.HTTP_200_OK,
    summary="Send Secure OTP via Grameenphone / Banglalink SMS & FCM Push",
)
@limiter.limit("10/minute")
async def send_otp_sms_and_push(
    request: Request,
    payload: SendOtpRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Generates a secure 6-digit OTP, detects mobile operator (Grameenphone, Banglalink, Robi, Teletalk),
    saves hashed challenge with 5-minute TTL, and dispatches via local SMS Gateway & Firebase FCM.
    """
    normalized_phone = normalize_phone_e164(payload.phone_number)
    if not normalized_phone:
        raise BadRequestError(f"অকার্যকর মোবাইল নম্বর: {payload.phone_number}")

    operator = detect_operator(normalized_phone)

    # Cryptographically secure 6-digit OTP
    otp_code = f"{secrets.randbelow(900000) + 100000}"
    otp_hash = _hash_otp(otp_code)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=5)

    # 1. Save in database
    otp_record = OtpVerification(
        phone_number=normalized_phone,
        otp_hash=otp_hash,
        purpose=payload.purpose,
        operator=operator,
        attempts=0,
        is_verified=False,
        expires_at=expires_at,
    )
    db.add(otp_record)
    await db.commit()

    # 2. Dispatch via Grameenphone / Banglalink SMS Gateway
    sms_body = (
        f"স্বপ্নযাত্রা ভেরিফিকেশন কোড: {otp_code}। "
        f"মেয়াদ ৫ মিনিট। নিরাপদে থাকুন, ওটিপি কাউকে শেয়ার করবেন না।"
    )
    sms_result = await sms_adapter.deliver(
        recipient=normalized_phone,
        title="স্বপ্নযাত্রা ওটিপি",
        body=sms_body,
        sms_text=sms_body,
    )

    # 3. Log SMS dispatch to database audit table
    sms_log = SmsDispatchLog(
        phone_number=normalized_phone,
        operator=operator,
        gateway_provider=sms_result.provider or f"{operator}_gateway",
        message_type="otp",
        message_body=sms_body,
        status="sent" if sms_result.success else "failed",
        provider_message_id=sms_result.provider_message_id,
        error_message=sms_result.error_message,
    )
    db.add(sms_log)
    await db.commit()

    # 4. Also send via Firebase Cloud Messaging if token is supplied
    if payload.device_push_token:
        try:
            await push_adapter.deliver(
                recipient=payload.device_push_token,
                title="আপনার ওটিপি (OTP) কোড",
                body=f"আপনার স্বপ্নযাত্রা ভেরিফিকেশন ওটিপি: {otp_code}",
                data={"type": "otp", "code": otp_code},
                channel_id="otp_alerts",
            )
        except Exception as push_err:
            logger.debug(f"Push dispatch error on OTP: {push_err}")

    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"{operator.capitalize()} অপারেটরে ওটিপি এসএমএস পাঠানো হয়েছে।",
        data={
            "phone_number": normalized_phone,
            "operator": operator,
            "purpose": payload.purpose,
            "expires_in_seconds": 300,
            "delivery_status": "sent" if sms_result.success else "simulated",
            "provider": sms_result.provider,
            # Return demo code in development/mock mode for automated UI tests
            "demo_otp": otp_code if sms_adapter.mock_mode else None,
        },
    )


@router.post(
    "/verify",
    response_model=StandardResponse[Dict[str, Any]],
    status_code=status.HTTP_200_OK,
    summary="Verify 6-Digit OTP Code",
)
async def verify_otp_code(
    payload: VerifyOtpRequest,
    db: AsyncSession = Depends(get_db),
):
    """Verifies user-submitted OTP against stored SHA256 hash within TTL window."""
    normalized_phone = normalize_phone_e164(payload.phone_number)
    if not normalized_phone:
        raise BadRequestError(f"অকার্যকর মোবাইল নম্বর: {payload.phone_number}")

    now = datetime.now(timezone.utc)
    stmt = (
        select(OtpVerification)
        .where(
            OtpVerification.phone_number == normalized_phone,
            OtpVerification.purpose == payload.purpose,
            OtpVerification.is_verified == False,
            OtpVerification.expires_at > now,
        )
        .order_by(OtpVerification.created_at.desc())
        .limit(1)
    )
    record = (await db.execute(stmt)).scalar_one_or_none()

    if not record:
        raise BadRequestError("ওটিপি কোডটি পাওয়া যায়নি বা মেয়াদোত্তীর্ণ হয়ে গেছে। নতুন ওটিপি অনুরোধ করুন।")

    # Increment attempts
    record.attempts += 1
    if record.attempts > 5:
        await db.commit()
        raise BadRequestError("অতিরিক্ত ভুল চেষ্টা করা হয়েছে। অনুগ্রহ করে নতুন ওটিপি পাঠান।")

    expected_hash = _hash_otp(payload.otp.strip())
    if record.otp_hash != expected_hash:
        await db.commit()
        raise BadRequestError("ভুল ওটিপি কোড। অনুগ্রহ করে সঠিক কোড দিন।")

    # Mark verified
    record.is_verified = True
    await db.commit()

    return StandardResponse[Dict[str, Any]](
        success=True,
        message="ওটিপি কোড সফলভাবে যাচাই সম্পন্ন হয়েছে!",
        data={
            "phone_number": normalized_phone,
            "is_verified": True,
            "verified_at": now.isoformat(),
        },
    )
