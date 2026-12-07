"""
Coupon / Promo Code Validation Engine.
DB-backed replacement for ride_service.PROMO_CATALOG. Enforces all promo
restrictions: start/expiry, total & per-user limits, new/existing user,
agency/service/destination/country/payment-method targeting, minimum order
value & passenger count, stacking rules.
"""

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple
import uuid

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models.coupon import CouponRedemption, MarketingCampaign, PromoCode
from app.schemas.coupon import (
    BulkGenerateRequest,
    BulkGenerateResult,
    DiscountBreakdown,
    PromoCodeValidateRequest,
    PromoCodeValidateResult,
)


def _round_paisa(val: Decimal) -> int:
    return int(val.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _now() -> datetime:
    return datetime.now(timezone.utc)


class CouponService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ------------------------------------------------------------------
    # Core validation
    # ------------------------------------------------------------------
    async def validate_promo_code(
        self, request: PromoCodeValidateRequest
    ) -> PromoCodeValidateResult:
        """Fully validate a promo code against every restriction."""
        now = _now()
        code = request.code.strip().upper()

        promo = (
            await self.db.execute(
                select(PromoCode).where(PromoCode.code == code).with_for_update()
            )
        ).scalar_one_or_none()
        if not promo:
            return PromoCodeValidateResult(
                valid=False, code=code, reason="Promo code not found"
            )

        # Active flag
        if not promo.is_active:
            return PromoCodeValidateResult(
                valid=False, code=code, reason="Promo code is inactive"
            )

        # Validity window
        if promo.starts_at > now:
            return PromoCodeValidateResult(
                valid=False, code=code, reason="Promo code not yet active"
            )
        if promo.expires_at is not None and promo.expires_at <= now:
            return PromoCodeValidateResult(
                valid=False, code=code, reason="Promo code has expired"
            )

        # Total usage limit
        if promo.max_uses_total is not None and promo.redeemed_count >= promo.max_uses_total:
            return PromoCodeValidateResult(
                valid=False, code=code, reason="Promo code usage limit reached"
            )

        # Per-user usage limit
        user_uses = (
            await self.db.execute(
                select(func.count(CouponRedemption.id)).where(
                    CouponRedemption.promo_code_id == promo.id,
                    CouponRedemption.user_id == request.user_id,
                )
            )
        ).scalar() or 0
        if user_uses >= promo.max_uses_per_user:
            return PromoCodeValidateResult(
                valid=False,
                code=code,
                reason="You have already used this promo code the maximum number of times",
                user_uses_remaining=0,
            )

        # New vs existing user
        if promo.applicable_user_type == "new" and not request.is_new_user:
            return PromoCodeValidateResult(
                valid=False, code=code, reason="Promo code is for new users only"
            )
        if promo.applicable_user_type == "existing" and request.is_new_user:
            return PromoCodeValidateResult(
                valid=False, code=code, reason="Promo code is for existing users only"
            )

        # Minimum order value
        if request.order_value_paisa < promo.min_order_value_paisa:
            return PromoCodeValidateResult(
                valid=False,
                code=code,
                reason=f"Minimum order value of {promo.min_order_value_paisa} paisa not met",
            )

        # Minimum passenger count
        if request.passenger_count < promo.min_passenger_count:
            return PromoCodeValidateResult(
                valid=False,
                code=code,
                reason=f"Minimum {promo.min_passenger_count} passenger(s) required",
            )

        # Service targeting
        if request.service and promo.applicable_services:
            if request.service not in promo.applicable_services:
                return PromoCodeValidateResult(
                    valid=False, code=code, reason="Promo code not valid for this service"
                )

        # Agency targeting
        if request.agency_id is not None and promo.applicable_agencies:
            if str(request.agency_id) not in promo.applicable_agencies:
                return PromoCodeValidateResult(
                    valid=False, code=code, reason="Promo code not valid for this agency"
                )

        # Destination targeting
        if request.destination_slug and promo.applicable_destinations:
            if request.destination_slug not in promo.applicable_destinations:
                return PromoCodeValidateResult(
                    valid=False, code=code, reason="Promo code not valid for this destination"
                )

        # Country targeting
        if request.country_code and promo.applicable_countries:
            if request.country_code.upper() not in [c.upper() for c in promo.applicable_countries]:
                return PromoCodeValidateResult(
                    valid=False, code=code, reason="Promo code not valid for this country"
                )

        # Payment method targeting
        if request.payment_method and promo.applicable_payment_methods:
            if request.payment_method not in promo.applicable_payment_methods:
                return PromoCodeValidateResult(
                    valid=False, code=code, reason="Promo code not valid for this payment method"
                )

        # Stacking rules
        if request.stack_group_id is not None and not promo.stacking_allowed:
            return PromoCodeValidateResult(
                valid=False, code=code, reason="Promo code cannot be stacked with other offers"
            )
        if promo.stacking_allowed and request.stack_group_id is not None:
            stack_count = (
                await self.db.execute(
                    select(func.count(CouponRedemption.id)).where(
                        CouponRedemption.stack_group_id == request.stack_group_id
                    )
                )
            ).scalar() or 0
            if stack_count >= promo.max_stack_count:
                return PromoCodeValidateResult(
                    valid=False, code=code, reason="Maximum stacked offers reached"
                )

        # Compute discount
        discount_paisa, capped = self._compute_discount(promo, request.order_value_paisa)

        uses_remaining_total: Optional[int] = None
        if promo.max_uses_total is not None:
            uses_remaining_total = max(0, promo.max_uses_total - promo.redeemed_count)

        return PromoCodeValidateResult(
            valid=True,
            code=code,
            discount_paisa=discount_paisa,
            breakdown=[
                DiscountBreakdown(
                    promo_code=code,
                    discount_type=promo.discount_type,
                    discount_amount=promo.discount_amount,
                    applied_discount_paisa=discount_paisa,
                    capped_at_max=capped,
                )
            ],
            max_uses_total=promo.max_uses_total,
            uses_remaining=uses_remaining_total,
            max_uses_per_user=promo.max_uses_per_user,
            user_uses_remaining=max(0, promo.max_uses_per_user - user_uses),
            expires_at=promo.expires_at,
        )

    # ------------------------------------------------------------------
    # Discount computation
    # ------------------------------------------------------------------
    def _compute_discount(
        self, promo: PromoCode, order_value_paisa: int
    ) -> Tuple[int, bool]:
        if promo.discount_type == "percentage":
            raw_disc = _round_paisa(
                Decimal(order_value_paisa) * promo.discount_amount / Decimal("100")
            )
            applied = min(order_value_paisa, raw_disc)
            capped = False
            if promo.max_discount_paisa is not None and applied > promo.max_discount_paisa:
                applied = promo.max_discount_paisa
                capped = True
            return applied, capped
        # fixed
        fixed_paisa = _round_paisa(promo.discount_amount * Decimal("100"))
        applied = min(order_value_paisa, fixed_paisa)
        capped = promo.max_discount_paisa is not None and applied > promo.max_discount_paisa
        if capped:
            applied = promo.max_discount_paisa
        return applied, capped

    # ------------------------------------------------------------------
    # Redemption recording
    # ------------------------------------------------------------------
    async def record_redemption(
        self,
        *,
        promo_code_id: uuid.UUID,
        campaign_id: Optional[uuid.UUID],
        user_id: uuid.UUID,
        booking_id: Optional[uuid.UUID],
        ride_request_id: Optional[uuid.UUID],
        discount_paisa: int,
        stack_group_id: Optional[uuid.UUID] = None,
    ) -> CouponRedemption:
        redemption = CouponRedemption(
            promo_code_id=promo_code_id,
            campaign_id=campaign_id,
            user_id=user_id,
            booking_id=booking_id,
            ride_request_id=ride_request_id,
            discount_paisa=discount_paisa,
            stack_group_id=stack_group_id,
        )
        self.db.add(redemption)

        # Increment redeemed counter on promo code
        promo = (
            await self.db.execute(select(PromoCode).where(PromoCode.id == promo_code_id))
        ).scalar_one()
        promo.redeemed_count += 1

        await self.db.flush()
        await self.db.refresh(redemption)
        return redemption

    # ------------------------------------------------------------------
    # Bulk code generator
    # ------------------------------------------------------------------
    async def bulk_generate_codes(
        self, request: BulkGenerateRequest, created_by: Optional[uuid.UUID]
    ) -> BulkGenerateResult:
        """Generate N unique promo codes with shared restrictions."""
        import secrets
        import string

        alphabet = string.ascii_uppercase + string.digits
        prefix = (request.prefix or "").upper()
        generated: List[str] = []
        attempts = 0
        max_attempts = request.count * 50

        while len(generated) < request.count and attempts < max_attempts:
            attempts += 1
            suffix = "".join(secrets.choice(alphabet) for _ in range(request.length))
            code = f"{prefix}{suffix}" if prefix else suffix
            if len(code) > 32:
                continue
            exists = (
                await self.db.execute(select(PromoCode.id).where(PromoCode.code == code))
            ).scalar_one_or_none()
            if exists:
                continue
            generated.append(code)

        if len(generated) < request.count:
            raise ConflictError(
                f"Could only generate {len(generated)} unique codes after {max_attempts} attempts"
            )

        now = _now()
        for code in generated:
            promo = PromoCode(
                code=code,
                discount_type=request.discount_type.value,
                discount_amount=request.discount_amount,
                max_discount_paisa=request.max_discount_paisa,
                min_order_value_paisa=request.min_order_value_paisa,
                max_uses_total=request.max_uses_total,
                max_uses_per_user=request.max_uses_per_user,
                applicable_user_type=request.applicable_user_type.value,
                starts_at=request.starts_at,
                expires_at=request.expires_at,
                is_active=request.is_active,
                created_by=created_by,
                campaign_id=request.campaign_id,
            )
            self.db.add(promo)

        await self.db.flush()
        return BulkGenerateResult(generated=len(generated), codes=generated)

    # ------------------------------------------------------------------
    # Campaign spend tracking
    # ------------------------------------------------------------------
    async def record_campaign_spend(
        self, campaign_id: uuid.UUID, amount_paisa: int
    ) -> MarketingCampaign:
        campaign = (
            await self.db.execute(
                select(MarketingCampaign).where(MarketingCampaign.id == campaign_id)
            )
        ).scalar_one_or_none()
        if not campaign:
            raise NotFoundError("MarketingCampaign", campaign_id)
        campaign.spent_paisa += amount_paisa
        await self.db.flush()
        await self.db.refresh(campaign)
        return campaign
