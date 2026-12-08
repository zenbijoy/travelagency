"""
Payment gateway adapters (Feature 28): bKash, Nagad, SSLCommerz.

Contract: every provider implements PaymentGatewayAdapter with
create_payment / verify_payment / refund. Amounts are integer paisa.

SAFETY — read this before wiring a real provider:
  * The shipped adapters are MOCK adapters. They return canned, clearly
    labelled sandbox responses and NEVER contact a real gateway.
  * `mode` is always 'mock' unless a gateway config row has is_mock=false
    AND is_enabled=true AND the required credentials are present in the
    environment / vault. Credentials are NEVER stored in the database.
  * This module is therefore NOT production-ready for real money movement.
    Claiming otherwise would be false; real provider SDK calls must be added
    behind the same interface with credential handling reviewed separately.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass
from typing import Any, Dict, Optional, Protocol

logger = logging.getLogger(__name__)

SUPPORTED_PROVIDERS = ("bkash", "nagad", "sslcommerz")


@dataclass
class GatewayChargeResult:
    provider: str
    status: str  # initiated | pending | success | failed | cancelled
    provider_ref: str
    mode: str  # mock | sandbox | production
    amount_paisa: int
    currency: str
    message: str
    raw: Dict[str, Any]


class PaymentGatewayAdapter(Protocol):
    provider: str

    async def create_payment(
        self, *, amount_paisa: int, currency: str, booking_id: Optional[uuid.UUID],
        user_id: uuid.UUID, idempotency_key: str, phone: Optional[str] = None,
    ) -> GatewayChargeResult: ...

    async def verify_payment(self, *, provider_ref: str) -> GatewayChargeResult: ...

    async def refund(self, *, provider_ref: str, amount_paisa: int) -> GatewayChargeResult: ...


def _mock_ref(provider: str, idempotency_key: str) -> str:
    digest = hashlib.sha256(f"{provider}:{idempotency_key}".encode()).hexdigest()[:12]
    return f"MOCK-{provider.upper()}-{digest}"


@dataclass
class MockGatewayAdapter:
    """Canned sandbox adapter shared by bkash / nagad / sslcommerz.

    Every response carries mode='mock' and a MOCK- provider_ref so a mock
    charge can never be mistaken for a real payment.
    """

    provider: str

    async def create_payment(self, *, amount_paisa, currency, booking_id, user_id, idempotency_key, phone=None):
        if amount_paisa <= 0:
            raise ValueError("amount_paisa must be positive")
        ref = _mock_ref(self.provider, idempotency_key)
        return GatewayChargeResult(
            provider=self.provider,
            status="pending",
            provider_ref=ref,
            mode="mock",
            amount_paisa=amount_paisa,
            currency=currency,
            message=f"Mock {self.provider} payment created (sandbox — no real money moved).",
            raw={"mock": True, "provider": self.provider, "booking_id": str(booking_id) if booking_id else None},
        )

    async def verify_payment(self, *, provider_ref: str):
        if not provider_ref.startswith("MOCK-"):
            return GatewayChargeResult(
                provider=self.provider, status="failed", provider_ref=provider_ref,
                mode="mock", amount_paisa=0, currency="BDT",
                message="Unknown provider reference for mock adapter.",
                raw={"mock": True, "error": "unknown_ref"},
            )
        return GatewayChargeResult(
            provider=self.provider, status="success", provider_ref=provider_ref,
            mode="mock", amount_paisa=0, currency="BDT",
            message="Mock payment verified (sandbox — no real money moved).",
            raw={"mock": True},
        )

    async def refund(self, *, provider_ref: str, amount_paisa: int):
        return GatewayChargeResult(
            provider=self.provider, status="success", provider_ref=provider_ref,
            mode="mock", amount_paisa=amount_paisa, currency="BDT",
            message="Mock refund accepted (sandbox — no real money moved).",
            raw={"mock": True, "refunded_paisa": amount_paisa},
        )


def get_adapter(provider: str, *, is_mock: bool = True) -> PaymentGatewayAdapter:
    """Return the adapter for a provider. Today every provider resolves to
    the mock adapter; a real adapter is added here only when its credentials
    and SDK integration are reviewed and is_mock is explicitly False."""
    if provider not in SUPPORTED_PROVIDERS:
        raise ValueError(f"Unsupported gateway provider: {provider}")
    if not is_mock:
        raise RuntimeError(
            f"Real {provider} adapter is not implemented yet — refusing to "
            "charge. Keep is_mock=true (sandbox) until the provider SDK is wired."
        )
    return MockGatewayAdapter(provider=provider)
