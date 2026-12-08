"""
Phase 0 — Server-side pricing engine (ShopnoJatra).

Single source of truth for money. All amounts are integer paisa
(1 BDT = 100 paisa); Decimal is used only at the boundary when converting
a stored/catalog decimal into paisa, with ROUND_HALF_UP. Floats are never
used for arithmetic — only for display, via :func:`paisa_to_bdt`.

Rules enforced here (and nowhere else):
  * Client-supplied ``unit_price`` / ``total`` / ``final_price`` are NEVER
    an input to any function in this module. Callers pass catalog prices
    (already resolved server-side) or a persisted quote.
  * A quote's totals are immutable once issued: redemption re-reads the
    persisted quote row, it never recomputes from request data.
  * Payment confirmation requires an exact paisa match against the
    booking's ``final_price`` — see :func:`verify_paid_amount_paisa`.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Union

Number = Union[int, str, Decimal, float]

_CENT = Decimal("100")
_ZERO = Decimal("0")


def to_paisa(amount: Number) -> int:
    """Convert a BDT amount to exact integer paisa.

    Accepts Decimal/str/int, and float only as a last resort (converted via
    ``str()`` so ``0.1`` does not become ``10.000000000000002`` paisa).
    Raises ValueError for negative, NaN or infinite inputs.
    """
    dec = Decimal(str(amount)) if not isinstance(amount, Decimal) else amount
    if dec.is_nan() or dec.is_infinite() or dec < 0:
        raise ValueError(f"Invalid monetary amount: {amount!r}")
    return int((dec * _CENT).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def paisa_to_bdt(paisa: int) -> Decimal:
    """Convert integer paisa to a 2-decimal BDT Decimal (display only)."""
    if not isinstance(paisa, int) or paisa < 0:
        raise ValueError(f"Invalid paisa amount: {paisa!r}")
    return (Decimal(paisa) / _CENT).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def paisa_to_bdt_float(paisa: int) -> float:
    """Display helper: paisa -> float BDT. Never use for arithmetic."""
    return float(paisa_to_bdt(paisa))


@dataclass(frozen=True)
class QuoteTotals:
    """Immutable server-computed totals for one quote, in integer paisa."""

    unit_price_paisa: int
    units: int
    subtotal_paisa: int
    tax_paisa: int
    service_fee_paisa: int
    total_paisa: int
    currency: str = "BDT"


def compute_quote_totals(
    unit_price_paisa: int,
    units: int,
    vat_percentage: Number,
    service_fee_bdt: Number,
    currency: str = "BDT",
) -> QuoteTotals:
    """Compute (subtotal, tax, service fee, total) in exact integer paisa.

    ``unit_price_paisa`` must come from the server catalog (hotel room /
    flight / itinerary) or a persisted quote — never from the client.
    Tax is ROUND_HALF_UP on the subtotal; the flat service fee applies
    only when the subtotal is positive.
    """
    if not isinstance(unit_price_paisa, int) or unit_price_paisa <= 0:
        raise ValueError("unit_price_paisa must be a positive integer")
    if not isinstance(units, int) or units < 1:
        raise ValueError("units must be a positive integer")
    vat_rate = Decimal(str(vat_percentage)) / Decimal("100")
    if vat_rate < 0:
        raise ValueError("VAT percentage must not be negative")
    service_fee_paisa = to_paisa(service_fee_bdt)

    subtotal = unit_price_paisa * units
    tax = int((Decimal(subtotal) * vat_rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    fee = service_fee_paisa if subtotal > 0 else 0
    return QuoteTotals(
        unit_price_paisa=unit_price_paisa,
        units=units,
        subtotal_paisa=subtotal,
        tax_paisa=tax,
        service_fee_paisa=fee,
        total_paisa=subtotal + tax + fee,
        currency=currency,
    )


class PaymentAmountMismatchError(ValueError):
    """Raised when a gateway-reported paid amount != booking final price."""

    def __init__(self, expected_paisa: int, paid_paisa: int | None, currency: str = "BDT"):
        self.expected_paisa = expected_paisa
        self.paid_paisa = paid_paisa
        self.currency = currency
        super().__init__(
            f"Paid amount mismatch: expected {expected_paisa} paisa "
            f"({currency}), got {paid_paisa!r} paisa. Booking must NOT be confirmed."
        )


def verify_paid_amount_paisa(
    expected_total_paisa: int,
    amount_paid: Number | None,
    currency: str = "BDT",
) -> int:
    """Verify a gateway/webhook amount against the server total, in paisa.

    Returns the paid amount in paisa on exact match. Raises
    :class:`PaymentAmountMismatchError` when the amount is missing or
    differs by even 1 paisa, and ValueError for a non-positive expected
    total. Callers must NOT confirm a booking when this raises.
    """
    if not isinstance(expected_total_paisa, int) or expected_total_paisa <= 0:
        raise ValueError("expected_total_paisa must be a positive integer")
    if amount_paid is None:
        raise PaymentAmountMismatchError(expected_total_paisa, None, currency)
    paid_paisa = to_paisa(amount_paid)
    if paid_paisa != expected_total_paisa:
        raise PaymentAmountMismatchError(expected_total_paisa, paid_paisa, currency)
    return paid_paisa
