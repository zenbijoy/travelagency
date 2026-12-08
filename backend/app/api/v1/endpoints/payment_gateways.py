"""
Payment gateways (Feature 28): bKash / Nagad / SSLCommerz adapter API.

Everything here runs through the MOCK adapter (mode='mock') until a real
provider SDK is wired with vault credentials. No endpoint here can move
real money. Production readiness is explicitly NOT claimed.
"""

import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, require_admin
from app.core.exceptions import BadRequestError, NotFoundError
from app.models.growth_commerce import GatewayTransaction, PaymentGatewayConfig
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services.payment_gateway_service import SUPPORTED_PROVIDERS, get_adapter

router = APIRouter(prefix="/payment-gateways", tags=["Payment Gateways (bKash/Nagad/SSLCommerz)"])


class GatewayChargeRequest(BaseModel):
    provider: str = Field(..., pattern="^(bkash|nagad|sslcommerz)$")
    amount_paisa: int = Field(..., gt=0)
    currency: str = Field("BDT", pattern="^BDT$")
    booking_id: Optional[uuid.UUID] = None
    phone: Optional[str] = Field(None, max_length=20)
    idempotency_key: str = Field(..., min_length=8, max_length=100)


def _config_dict(c: PaymentGatewayConfig) -> Dict[str, Any]:
    return {
        "provider": c.provider, "environment": c.environment,
        "is_enabled": c.is_enabled, "is_mock": c.is_mock,
        "display_name_bn": c.display_name_bn, "display_name_en": c.display_name_en,
        "note": "Mock/sandbox adapter — no real money is moved." if c.is_mock else "Real adapter (review credentials before enabling).",
    }


def _tx_dict(t: GatewayTransaction) -> Dict[str, Any]:
    return {
        "id": str(t.id), "provider": t.provider,
        "booking_id": str(t.booking_id) if t.booking_id else None,
        "amount_paisa": t.amount_paisa, "currency": t.currency,
        "status": t.status, "provider_ref": t.provider_ref, "mode": t.mode,
        "idempotency_key": t.idempotency_key,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


@router.get("", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_gateways(db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(
            select(PaymentGatewayConfig).order_by(PaymentGatewayConfig.provider.asc())
        )
    ).scalars().all()
    # Seed rows if the migration has not run yet (dev/test convenience).
    if not rows:
        for provider in SUPPORTED_PROVIDERS:
            db.add(PaymentGatewayConfig(
                provider=provider, environment="sandbox", is_enabled=True, is_mock=True,
                display_name_en=f"{provider} (sandbox / mock)",
            ))
        await db.commit()
        rows = (
            await db.execute(
                select(PaymentGatewayConfig).order_by(PaymentGatewayConfig.provider.asc())
            )
        ).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Payment gateways listed (mock/sandbox only)",
        data=[_config_dict(c) for c in rows],
    )


@router.post("/charge", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def charge(
    payload: GatewayChargeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    config = (
        await db.execute(
            select(PaymentGatewayConfig)
            .where(PaymentGatewayConfig.provider == payload.provider)
            .where(PaymentGatewayConfig.environment == "sandbox")
        )
    ).scalar_one_or_none()
    if config is None or not config.is_enabled:
        raise BadRequestError(f"Gateway {payload.provider} is not enabled")
    if not config.is_mock:
        raise BadRequestError(
            f"Real {payload.provider} adapter is not implemented — refusing to charge"
        )
    existing = (
        await db.execute(
            select(GatewayTransaction).where(
                GatewayTransaction.idempotency_key == payload.idempotency_key
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return StandardResponse[Dict[str, Any]](
            success=True, message="Duplicate charge — returning original (idempotent)",
            data=_tx_dict(existing),
        )
    adapter = get_adapter(payload.provider, is_mock=True)
    result = await adapter.create_payment(
        amount_paisa=payload.amount_paisa, currency=payload.currency,
        booking_id=payload.booking_id, user_id=current_user.id,
        idempotency_key=payload.idempotency_key, phone=payload.phone,
    )
    tx = GatewayTransaction(
        provider=payload.provider, booking_id=payload.booking_id,
        user_id=current_user.id, amount_paisa=payload.amount_paisa,
        currency=payload.currency, status=result.status,
        provider_ref=result.provider_ref, mode=result.mode,
        provider_response=result.raw, idempotency_key=payload.idempotency_key,
    )
    db.add(tx)
    await db.commit()
    await db.refresh(tx)
    return StandardResponse[Dict[str, Any]](
        success=True, message=result.message, data=_tx_dict(tx)
    )


@router.post("/transactions/{tx_id}/verify", response_model=StandardResponse[Dict[str, Any]])
async def verify_transaction(
    tx_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    tx = await db.get(GatewayTransaction, tx_id)
    if tx is None or tx.user_id != current_user.id:
        raise NotFoundError("Gateway transaction not found")
    adapter = get_adapter(tx.provider, is_mock=True)
    result = await adapter.verify_payment(provider_ref=tx.provider_ref or "")
    tx.status = result.status
    await db.commit()
    await db.refresh(tx)
    return StandardResponse[Dict[str, Any]](
        success=True, message=result.message, data=_tx_dict(tx)
    )
