"""
Phase 0 — Server-side payment (gateway) verification interface.

Problem this closes: before Phase 0, webhook handlers trusted the
gateway-reported ``amount``/``status`` in the callback payload (after HMAC
only) and ``PaymentService._execute_atomic_payment_confirmation`` never
compared ``amount_paid`` with the booking's ``final_price`` at all. A
signed-but-tampered or replayed callback claiming a smaller amount could
confirm a booking.

Two layers now:
  1. Amount check (always on, no credentials needed): the webhook amount
     must equal the booking's server-side ``final_price`` to the paisa —
     see ``app.services.pricing.verify_paid_amount_paisa``. This is
     enforced inside ``PaymentService``.
  2. Live gateway re-query (BLOCKED without provider credentials): the
     only proof that money actually moved is asking the gateway itself
     (bKash query/execute, Nagad verify, SSLCommerz validation, Stripe
     PaymentIntent retrieve). That is this module's ``GatewayVerifier``
     protocol. No live implementation ships in Phase 0, because no
     provider sandbox/live credentials were available to this agent and
     a verifier that returns "success" without calling the gateway would
     be a lie. ``LiveGatewayVerifier`` therefore raises
     ``GatewayVerificationBlocked`` instead of fabricating a result.

Wiring: ``PaymentService.set_gateway_verifier(verifier)`` (class-level,
set once at app startup from settings). When a verifier is configured,
every webhook confirmation re-queries the gateway first; a mismatch or
a failed re-query rejects the confirmation. When none is configured,
confirmation proceeds on HMAC + exact-amount check only, and the
webhook log records ``gateway_reverified=False`` — the residual risk is
documented in docs/implementation/MASTER_IMPLEMENTATION_PLAN.md and must
not be described as "verified with the gateway".
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional, Protocol

logger = logging.getLogger(__name__)


class GatewayVerificationBlocked(RuntimeError):
    """Live gateway re-query is unavailable (no credentials / no client).

    Raised — never swallowed into a success — by any verifier that cannot
    actually reach the provider. Callers must treat this as "cannot prove
    payment", not as "payment failed" and never as "payment succeeded".
    """


@dataclass(frozen=True)
class GatewayVerificationResult:
    provider: str
    transaction_id: str
    amount_paisa: int
    currency: str
    status: str  # e.g. "completed" / "success"
    reverified_via_api: bool
    raw: dict | None = None


class GatewayVerifier(Protocol):
    """Re-query the payment provider for one transaction, server-side."""

    async def verify(
        self,
        provider: str,
        transaction_id: str,
        expected_amount_paisa: int,
        currency: str = "BDT",
    ) -> GatewayVerificationResult:
        """Return the provider's own record for ``transaction_id``.

        Must raise ``GatewayVerificationBlocked`` when it cannot reach
        the provider, and ``ValueError`` (or a subclass) when the
        provider's amount/status does not match the expected booking
        total. Must never return a success it did not obtain from the
        provider's API.
        """
        ...


class LiveGatewayVerifier:
    """Placeholder for the real per-provider clients (BLOCKED in Phase 0).

    Each provider needs its own client + credentials before this can do
    anything real:
      * bKash: token grant -> ``/checkout/execute`` or query payment by
        ``paymentID``; compare ``amount`` + ``transactionStatus``.
      * Nagad: ``/api/dfs/verify/payment`` with the merchant callback data.
      * Rocket (DBBL): provider callback verification per DBBL spec.
      * Stripe: ``PaymentIntent.retrieve`` / ``Checkout Session.retrieve``,
        compare ``amount_received`` (minor units) + ``status``.
      * Card/SSLCommerz: ``/validator/api/validationserverAPI.php`` with
        ``val_id``, compare ``amount`` + ``status == "VALID"``.
    Until those clients + sandbox credentials exist, every call raises.
    """

    SUPPORTED_PROVIDERS = ("bkash", "nagad", "rocket", "stripe", "card")

    def __init__(self, provider: str):
        if provider not in self.SUPPORTED_PROVIDERS:
            raise ValueError(f"Unsupported gateway provider: {provider!r}")
        self.provider = provider

    async def verify(
        self,
        provider: str,
        transaction_id: str,
        expected_amount_paisa: int,
        currency: str = "BDT",
    ) -> GatewayVerificationResult:
        raise GatewayVerificationBlocked(
            f"Live {provider} re-query is BLOCKED in Phase 0: no provider "
            f"credentials/client are configured, so the gateway cannot be "
            f"asked about transaction {transaction_id!r}. Do not confirm "
            f"the booking on gateway data alone."
        )


class FakeGatewayVerifier:
    """Test-only verifier. Returns a canned provider record.

    ``amount_paisa=None`` simulates "provider has no such transaction"
    (raises ValueError). Never use outside tests.
    """

    def __init__(self, amount_paisa: Optional[int] = 0, status: str = "completed"):
        self.amount_paisa = amount_paisa
        self.status = status
        self.calls: list[dict] = []

    async def verify(
        self,
        provider: str,
        transaction_id: str,
        expected_amount_paisa: int,
        currency: str = "BDT",
    ) -> GatewayVerificationResult:
        self.calls.append(
            {
                "provider": provider,
                "transaction_id": transaction_id,
                "expected_amount_paisa": expected_amount_paisa,
                "currency": currency,
            }
        )
        if self.amount_paisa is None:
            raise ValueError(f"Provider {provider} has no transaction {transaction_id!r}")
        if self.amount_paisa != expected_amount_paisa:
            raise ValueError(
                f"Gateway amount {self.amount_paisa} paisa != expected "
                f"{expected_amount_paisa} paisa for {transaction_id!r}"
            )
        return GatewayVerificationResult(
            provider=provider,
            transaction_id=transaction_id,
            amount_paisa=self.amount_paisa,
            currency=currency,
            status=self.status,
            reverified_via_api=True,
            raw={"fake": True},
        )
