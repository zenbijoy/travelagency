"""
Fraud detection (Feature 18): deterministic rule evaluation endpoint.

POST /fraud-evaluate takes explicit, auditable signals (counts and amounts
the caller measured) and returns an explainable score + triggered rules.
It does NOT cancel bookings or block payments — high/critical results must
be routed to manual review / on_hold through the existing fraud_cases flow.
"""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import require_admin
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services.fraud_rules_service import RULES, evaluate_fraud_signals

router = APIRouter(prefix="/fraud-evaluate", tags=["Fraud Detection (Deterministic Rules)"])


class FraudSignalsRequest(BaseModel):
    failed_payments_10m: int = Field(0, ge=0)
    bookings_15m: int = Field(0, ge=0)
    account_age_hours: float = Field(9999.0, ge=0)
    booking_amount_bdt: float = Field(0.0, ge=0)
    hours_before_travel: float = Field(9999.0, ge=0)
    duplicate_passenger_count: int = Field(0, ge=0)
    user_avg_booking_bdt: float = Field(0.0, ge=0)
    reviews_1h: int = Field(0, ge=0)


@router.get("/rules", response_model=StandardResponse[Dict[str, Any]])
async def list_rules(current_user: CurrentUser = Depends(require_admin)):
    return StandardResponse[Dict[str, Any]](
        success=True, message="Deterministic fraud rules",
        data={"rules": [
            {"code": r.code, "weight": r.weight, "severity": r.severity,
             "description": r.description} for r in RULES
        ]},
    )


@router.post("", response_model=StandardResponse[Dict[str, Any]])
async def evaluate_fraud(
    payload: FraudSignalsRequest,
    current_user: CurrentUser = Depends(require_admin),
):
    result = evaluate_fraud_signals(payload.model_dump())
    return StandardResponse[Dict[str, Any]](
        success=True, message="Fraud signals evaluated (deterministic rules)",
        data={
            "risk_score": result.risk_score,
            "risk_level": result.risk_level,
            "triggered_rules": result.triggered_rules,
            "evaluated_at": result.evaluated_at,
            "action": (
                "route_to_manual_review"
                if result.risk_level in ("high", "critical")
                else "no_action"
            ),
            "note": "High risk never auto-cancels a booking; it routes to manual review.",
        },
    )
