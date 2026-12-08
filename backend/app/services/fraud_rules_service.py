"""
Deterministic fraud evaluation (Feature 18).

Pure rule evaluation over explicit inputs — no ML, no hidden model, no
randomness. Each rule has a fixed weight; the total is capped at 100 and
mapped to low / medium / high / critical. The result is explainable: every
triggered rule is listed with its weight.

IMPORTANT SAFETY RULE (matches the existing fraud engine): a high score
NEVER auto-cancels a booking or blocks a payment by itself. The caller
routes high/critical scores to manual review / on_hold via the existing
fraud_cases flow.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List


@dataclass(frozen=True)
class FraudRuleSpec:
    code: str
    weight: float
    severity: str
    description: str


@dataclass
class FraudEvaluation:
    risk_score: float
    risk_level: str
    triggered_rules: List[Dict[str, Any]] = field(default_factory=list)
    evaluated_at: str = ""


# Deterministic rule set. Thresholds are the same as the seeded fraud_rules
# rows (migration 20261220) plus the pre-existing DEFAULT_FRAUD_RULES.
RULES: List[FraudRuleSpec] = [
    FraudRuleSpec("PAYMENT_REPEATED_FAILURES", 25.0, "high",
                  ">= 3 failed payments in 10 minutes"),
    FraudRuleSpec("BOOKING_RAPID_VELOCITY", 20.0, "high",
                  ">= 3 bookings in 15 minutes"),
    FraudRuleSpec("ACCOUNT_NEW_HIGH_VALUE", 20.0, "high",
                  "Account < 24h old and booking > 50,000 BDT"),
    FraudRuleSpec("BOOKING_LAST_MINUTE_HIGH_VALUE", 15.0, "medium",
                  "Booking < 24h before travel and value > 100,000 BDT"),
    FraudRuleSpec("BOOKING_DUPLICATE_PASSENGER", 15.0, "medium",
                  "Same passenger identity across concurrent bookings"),
    FraudRuleSpec("BOOKING_UNUSUAL_AMOUNT", 15.0, "high",
                  "Booking amount > 250,000 BDT or 3x user average"),
    FraudRuleSpec("REVIEW_SPAM_VELOCITY", 15.0, "medium",
                  ">= 5 reviews in 1 hour"),
]


def risk_level_for(score: float) -> str:
    if score >= 70:
        return "critical"
    if score >= 50:
        return "high"
    if score >= 25:
        return "medium"
    return "low"


def evaluate_fraud_signals(signals: Dict[str, Any]) -> FraudEvaluation:
    """Evaluate a dict of pre-computed, auditable signals.

    Expected keys (all optional, defaults are the safe / non-triggering value):
      failed_payments_10m (int), bookings_15m (int),
      account_age_hours (float), booking_amount_bdt (float),
      hours_before_travel (float), duplicate_passenger_count (int),
      user_avg_booking_bdt (float), reviews_1h (int)
    """
    triggered: List[Dict[str, Any]] = []
    total = 0.0

    def fire(spec: FraudRuleSpec, evidence: str) -> None:
        nonlocal total
        total += spec.weight
        triggered.append({
            "code": spec.code, "weight": spec.weight,
            "severity": spec.severity, "evidence": evidence,
        })

    by_code = {r.code: r for r in RULES}
    if int(signals.get("failed_payments_10m", 0)) >= 3:
        fire(by_code["PAYMENT_REPEATED_FAILURES"],
             f"{signals['failed_payments_10m']} failed payments in 10 minutes")
    if int(signals.get("bookings_15m", 0)) >= 3:
        fire(by_code["BOOKING_RAPID_VELOCITY"],
             f"{signals['bookings_15m']} bookings in 15 minutes")
    if (float(signals.get("account_age_hours", 9999)) < 24
            and float(signals.get("booking_amount_bdt", 0)) > 50000):
        fire(by_code["ACCOUNT_NEW_HIGH_VALUE"],
             f"account age {signals['account_age_hours']}h, amount {signals['booking_amount_bdt']} BDT")
    if (float(signals.get("hours_before_travel", 9999)) < 24
            and float(signals.get("booking_amount_bdt", 0)) > 100000):
        fire(by_code["BOOKING_LAST_MINUTE_HIGH_VALUE"],
             f"{signals['hours_before_travel']}h before travel, amount {signals['booking_amount_bdt']} BDT")
    if int(signals.get("duplicate_passenger_count", 0)) >= 2:
        fire(by_code["BOOKING_DUPLICATE_PASSENGER"],
             f"{signals['duplicate_passenger_count']} bookings share a passenger identity")
    amount = float(signals.get("booking_amount_bdt", 0))
    avg = float(signals.get("user_avg_booking_bdt", 0))
    if amount > 250000 or (avg > 0 and amount > 3 * avg):
        fire(by_code["BOOKING_UNUSUAL_AMOUNT"],
             f"amount {amount} BDT vs user average {avg} BDT")
    if int(signals.get("reviews_1h", 0)) >= 5:
        fire(by_code["REVIEW_SPAM_VELOCITY"],
             f"{signals['reviews_1h']} reviews in 1 hour")

    score = min(100.0, total)
    return FraudEvaluation(
        risk_score=score,
        risk_level=risk_level_for(score),
        triggered_rules=triggered,
        evaluated_at=datetime.now(timezone.utc).isoformat(),
    )
