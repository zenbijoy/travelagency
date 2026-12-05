"""
SMS Delivery Adapter (Bangladesh E.164 Normalization / Gateway / Grameenphone & Banglalink API).
Zero external credentials required in test and local development modes.
Supports intelligent operator routing:
- Grameenphone (017, 013) -> GP Corporate ECMS Gateway
- Banglalink (019, 014) -> Banglalink Enterprise VAS Gateway
- Robi / Airtel (018, 016) & Teletalk (015) -> Interoperable fallback
"""

import logging
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings
from app.notifications.delivery.base import BaseDeliveryAdapter, DeliveryResult

logger = logging.getLogger(__name__)

_E164_RE = re.compile(r"^\+[1-9]\d{7,14}$")


def normalize_phone_e164(phone: str, default_country_code: str = "+880") -> Optional[str]:
    """
    Normalize Bangladesh local mobile numbers (e.g. '01712345678' -> '+8801712345678')
    and international E.164 phone numbers. Returns None if invalid.
    """
    raw = re.sub(r"[\s\-().]", "", (phone or "").strip())
    if not raw:
        return None
    if raw.startswith("00"):
        raw = "+" + raw[2:]
    if not raw.startswith("+"):
        if raw.startswith("880") and len(raw) == 13:
            raw = "+" + raw
        elif raw.startswith("01") and len(raw) == 11 and default_country_code == "+880":
            raw = "+880" + raw[1:]
        elif raw.startswith("1") and len(raw) == 10 and default_country_code == "+880":
            raw = "+880" + raw
        else:
            raw = "+" + raw
    if not _E164_RE.match(raw):
        return None
    return raw


def detect_operator(phone: str) -> str:
    """
    Detect Bangladesh telecom operator from phone number prefix.
    Returns: 'grameenphone', 'banglalink', 'robi', 'teletalk', or 'unknown'.
    """
    normalized = normalize_phone_e164(phone) or phone
    clean = re.sub(r"^\+880", "0", normalized)
    if clean.startswith(("017", "013")):
        return "grameenphone"
    elif clean.startswith(("019", "014")):
        return "banglalink"
    elif clean.startswith(("018", "016")):
        return "robi"
    elif clean.startswith("015"):
        return "teletalk"
    return "unknown"


class SmsDeliveryAdapter(BaseDeliveryAdapter):
    """
    Multi-operator SMS gateway adapter supporting Grameenphone Corporate SMS API,
    Banglalink Enterprise VAS Gateway, custom injected drivers, and dev mocking.
    """

    channel = "sms"
    provider_name = "sms_gateway"

    def __init__(
        self,
        driver: Optional[Any] = None,
        mock_mode: Optional[bool] = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        self.driver = driver
        if mock_mode is not None:
            self.mock_mode = mock_mode
        else:
            env = (settings.ENVIRONMENT or "development").lower()
            no_creds = (
                not settings.SMS_GATEWAY_API_KEY
                or settings.SMS_GATEWAY_API_KEY in ("mock-sms-gateway-key", "your-sms-gateway-key")
            )
            has_gp = bool(settings.GP_SMS_USERNAME and settings.GP_SMS_PASSWORD)
            has_bl = bool(settings.BANGLALINK_SMS_USER and settings.BANGLALINK_SMS_PASSWORD)
            self.mock_mode = env in ("test", "testing") or (no_creds and not has_gp and not has_bl)
        self.timeout_seconds = timeout_seconds
        self.dispatches: List[Dict[str, Any]] = []
        self._healthy = True

    def is_healthy(self) -> bool:
        return self._healthy

    async def deliver(
        self,
        recipient: str,
        title: str,
        body: str,
        data: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> DeliveryResult:
        t0 = time.perf_counter()
        normalized = normalize_phone_e164(recipient)
        if not normalized:
            return DeliveryResult(
                success=False,
                channel=self.channel,
                provider="mock_sms_gateway" if self.mock_mode else self.provider_name,
                recipient=str(recipient or ""),
                status="failed",
                latency_ms=self._elapsed_ms(t0),
                error_code="INVALID_PHONE_NUMBER",
                error_message=f"Invalid E.164 phone number: {recipient!r}",
            )

        operator = detect_operator(normalized)
        payload_data = dict(data or {})
        sms_text = kwargs.get("sms_text") or payload_data.get("sms_text")
        if not sms_text:
            sms_text = f"{title}: {body}" if title and title not in body else (body or title)
        sms_text = str(sms_text).strip()[:480]

        # 1. Custom injected driver (for unit tests)
        if self.driver is not None:
            try:
                msg_id = await self.driver.send(normalized, sms_text)
                now = datetime.now(timezone.utc)
                return DeliveryResult(
                    success=True,
                    channel=self.channel,
                    provider="custom_sms_driver",
                    recipient=normalized,
                    provider_message_id=str(msg_id),
                    status="delivered",
                    latency_ms=self._elapsed_ms(t0),
                    sent_at=now,
                    delivered_at=now,
                    metadata={"operator": operator},
                )
            except Exception as exc:
                logger.error(f"SMS driver failure for {normalized}: {exc}")
                return DeliveryResult(
                    success=False,
                    channel=self.channel,
                    provider="custom_sms_driver",
                    recipient=normalized,
                    status="failed",
                    latency_ms=self._elapsed_ms(t0),
                    error_code=type(exc).__name__,
                    error_message=str(exc),
                )

        # 2. Safe Dev/Test Mock (logs operator detected & exact SMS text)
        if self.mock_mode:
            now = datetime.now(timezone.utc)
            msg_id = f"sms-{operator[:2]}-{uuid.uuid4().hex[:10]}"
            self.dispatches.append({
                "message_id": msg_id,
                "phone": normalized,
                "operator": operator,
                "message": sms_text,
                "data": payload_data,
                "timestamp": now,
            })
            logger.info(f"[{operator.upper()} SMS MOCK] Sent to {normalized}: '{sms_text}' (ID: {msg_id})")
            return DeliveryResult(
                success=True,
                channel=self.channel,
                provider=f"{operator}_api_mock" if operator != "unknown" else "mock_sms_gateway",
                recipient=normalized,
                provider_message_id=msg_id,
                status="delivered",
                latency_ms=self._elapsed_ms(t0),
                sent_at=now,
                delivered_at=now,
                metadata={"mock": True, "operator": operator},
            )

        # 3. Live Grameenphone Corporate SMS API Dispatch
        if operator == "grameenphone" and settings.GP_SMS_USERNAME and settings.GP_SMS_PASSWORD:
            try:
                gp_payload = {
                    "username": settings.GP_SMS_USERNAME,
                    "password": settings.GP_SMS_PASSWORD,
                    "apicode": "1",
                    "msisdn": normalized.replace("+", ""),
                    "countrycode": "880",
                    "cli": settings.GP_SMS_SENDER_ID,
                    "messagetype": "1",
                    "message": sms_text,
                    "messageid": str(uuid.uuid4().int)[:10],
                }
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    resp = await client.post(settings.GP_SMS_API_URL, json=gp_payload)
                now = datetime.now(timezone.utc)
                if resp.status_code in (200, 201):
                    data = resp.json() if resp.content else {}
                    msg_id = str(data.get("messageid") or f"gp-{uuid.uuid4().hex[:10]}")
                    return DeliveryResult(
                        success=True,
                        channel=self.channel,
                        provider="grameenphone_api",
                        recipient=normalized,
                        provider_message_id=msg_id,
                        status="sent",
                        latency_ms=self._elapsed_ms(t0),
                        sent_at=now,
                        metadata={"operator": operator},
                    )
            except Exception as exc:
                logger.warning(f"Grameenphone API dispatch failed, trying fallback: {exc}")

        # 4. Live Banglalink Enterprise VAS Gateway Dispatch
        if operator == "banglalink" and settings.BANGLALINK_SMS_USER and settings.BANGLALINK_SMS_PASSWORD:
            try:
                bl_params = {
                    "userID": settings.BANGLALINK_SMS_USER,
                    "passwd": settings.BANGLALINK_SMS_PASSWORD,
                    "msisdn": normalized.replace("+", ""),
                    "message": sms_text,
                    "sid": settings.BANGLALINK_SMS_SID,
                }
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    resp = await client.get(settings.BANGLALINK_SMS_API_URL, params=bl_params)
                now = datetime.now(timezone.utc)
                if resp.status_code == 200:
                    msg_id = f"bl-{uuid.uuid4().hex[:10]}"
                    return DeliveryResult(
                        success=True,
                        channel=self.channel,
                        provider="banglalink_api",
                        recipient=normalized,
                        provider_message_id=msg_id,
                        status="sent",
                        latency_ms=self._elapsed_ms(t0),
                        sent_at=now,
                        metadata={"operator": operator},
                    )
            except Exception as exc:
                logger.warning(f"Banglalink API dispatch failed, trying fallback: {exc}")

        # 5. Unified Gateway Fallback
        try:
            payload = {
                "api_key": settings.SMS_GATEWAY_API_KEY,
                "sender_id": settings.SMS_SENDER_ID,
                "recipient": normalized,
                "message": sms_text,
                "operator": operator,
            }
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(settings.SMS_GATEWAY_URL, json=payload)
            now = datetime.now(timezone.utc)
            if resp.status_code in (200, 201):
                resp_data = resp.json() if resp.content else {}
                msg_id = str(resp_data.get("message_id") or f"sms-{uuid.uuid4().hex[:12]}")
                return DeliveryResult(
                    success=True,
                    channel=self.channel,
                    provider=self.provider_name,
                    recipient=normalized,
                    provider_message_id=msg_id,
                    status="sent",
                    latency_ms=self._elapsed_ms(t0),
                    sent_at=now,
                    metadata={"operator": operator},
                )
            return DeliveryResult(
                success=False,
                channel=self.channel,
                provider=self.provider_name,
                recipient=normalized,
                status="failed",
                latency_ms=self._elapsed_ms(t0),
                error_code=f"HTTP_{resp.status_code}",
                error_message=resp.text[:300],
            )
        except Exception as exc:
            logger.error(f"SMS gateway dispatch failed for {normalized}: {exc}")
            return DeliveryResult(
                success=False,
                channel=self.channel,
                provider=self.provider_name,
                recipient=normalized,
                status="failed",
                latency_ms=self._elapsed_ms(t0),
                error_code=type(exc).__name__,
                error_message=str(exc),
            )
