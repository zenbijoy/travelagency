"""
SaaS Subscription Lifecycle Service.
Manages tenant subscription state machine (trialing -> active -> past_due/suspended/cancelled/expired),
row-level locking, idempotency keys, and immutable audit trail.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models.subscription_plan import SubscriptionPlan, SubscriptionPlanVersion
from app.models.tenant_subscription import SubscriptionAuditLog, TenantSubscription
from app.schemas.subscription_lifecycle import (
    CancelSubscriptionRequest,
    ChangePlanRequest,
    StartSubscriptionRequest,
    TenantSubscriptionResponse,
)


class SubscriptionLifecycleService:
    """State-machine orchestrator for tenant SaaS subscriptions."""

    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def _period_end(start: datetime, billing_cycle: str) -> datetime:
        days = 365 if billing_cycle == "annual" else 30
        return start + timedelta(days=days)

    async def _get_plan_and_version(
        self, plan_id: uuid.UUID
    ) -> tuple[SubscriptionPlan, SubscriptionPlanVersion]:
        plan = (
            await self.db.execute(
                select(SubscriptionPlan).where(SubscriptionPlan.id == plan_id)
            )
        ).scalar_one_or_none()
        if not plan or plan.status != "active":
            raise NotFoundError("Active SubscriptionPlan", plan_id)

        version = (
            await self.db.execute(
                select(SubscriptionPlanVersion)
                .where(SubscriptionPlanVersion.plan_id == plan.id)
                .order_by(SubscriptionPlanVersion.version.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if not version:
            raise BadRequestError(f"Subscription plan {plan.slug} has no active version snapshot.")
        return plan, version

    async def _to_response(
        self, sub: TenantSubscription, plan: Optional[SubscriptionPlan] = None
    ) -> TenantSubscriptionResponse:
        if plan is None:
            plan = (
                await self.db.execute(
                    select(SubscriptionPlan).where(SubscriptionPlan.id == sub.plan_id)
                )
            ).scalar_one_or_none()
        return TenantSubscriptionResponse(
            id=sub.id,
            tenant_id=sub.tenant_id,
            plan_id=sub.plan_id,
            plan_version_id=sub.plan_version_id,
            plan_name=plan.name if plan else None,
            plan_slug=plan.slug if plan else None,
            billing_cycle=sub.billing_cycle,
            status=sub.status,
            trial_starts_at=sub.trial_starts_at,
            trial_ends_at=sub.trial_ends_at,
            current_period_start=sub.current_period_start,
            current_period_end=sub.current_period_end,
            cancel_at_period_end=sub.cancel_at_period_end,
            cancelled_at=sub.cancelled_at,
            created_at=sub.created_at,
            updated_at=sub.updated_at,
        )

    async def get_current_subscription(
        self, tenant_id: uuid.UUID
    ) -> Optional[TenantSubscriptionResponse]:
        sub = (
            await self.db.execute(
                select(TenantSubscription)
                .where(TenantSubscription.tenant_id == tenant_id)
                .order_by(TenantSubscription.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if not sub:
            return None
        return await self._to_response(sub)

    async def start_subscription(
        self,
        tenant_id: uuid.UUID,
        actor_id: uuid.UUID,
        payload: StartSubscriptionRequest,
    ) -> TenantSubscriptionResponse:
        if payload.idempotency_key:
            existing = (
                await self.db.execute(
                    select(TenantSubscription).where(
                        TenantSubscription.idempotency_key == payload.idempotency_key
                    )
                )
            ).scalar_one_or_none()
            if existing:
                return await self._to_response(existing)

        active_existing = (
            await self.db.execute(
                select(TenantSubscription).where(
                    TenantSubscription.tenant_id == tenant_id,
                    TenantSubscription.status.in_(["trialing", "active", "past_due"]),
                )
            )
        ).scalar_one_or_none()
        if active_existing:
            raise ConflictError("Tenant already has an active or trialing subscription.")

        plan, version = await self._get_plan_and_version(payload.plan_id)
        now = datetime.now(timezone.utc)
        use_trial = payload.start_trial and plan.trial_duration_days > 0
        status = "trialing" if use_trial else "active"
        trial_end = now + timedelta(days=plan.trial_duration_days) if use_trial else None
        period_end = trial_end if use_trial and trial_end else self._period_end(now, payload.billing_cycle)

        sub = TenantSubscription(
            tenant_id=tenant_id,
            plan_id=plan.id,
            plan_version_id=version.id,
            billing_cycle=payload.billing_cycle,
            status=status,
            trial_starts_at=now if use_trial else None,
            trial_ends_at=trial_end,
            current_period_start=now,
            current_period_end=period_end,
            idempotency_key=payload.idempotency_key,
            extra_metadata=payload.metadata,
        )
        self.db.add(sub)
        await self.db.flush()

        self.db.add(
            SubscriptionAuditLog(
                subscription_id=sub.id,
                tenant_id=tenant_id,
                actor_id=actor_id,
                action="start_trial" if use_trial else "activate",
                from_status=None,
                to_status=status,
                to_plan_id=plan.id,
            )
        )
        await self.db.commit()
        await self.db.refresh(sub)
        return await self._to_response(sub, plan)

    async def change_plan(
        self,
        tenant_id: uuid.UUID,
        actor_id: uuid.UUID,
        payload: ChangePlanRequest,
    ) -> TenantSubscriptionResponse:
        sub = (
            await self.db.execute(
                select(TenantSubscription)
                .where(
                    TenantSubscription.tenant_id == tenant_id,
                    TenantSubscription.status.in_(["trialing", "active"]),
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if not sub:
            raise NotFoundError("Active TenantSubscription", tenant_id)

        old_plan = (
            await self.db.execute(
                select(SubscriptionPlan).where(SubscriptionPlan.id == sub.plan_id)
            )
        ).scalar_one_or_none()
        new_plan, new_version = await self._get_plan_and_version(payload.new_plan_id)

        old_price = old_plan.price_monthly_cents if old_plan else 0
        action = "upgrade" if new_plan.price_monthly_cents >= old_price else "downgrade"

        old_plan_id = sub.plan_id
        sub.plan_id = new_plan.id
        sub.plan_version_id = new_version.id
        if payload.billing_cycle:
            sub.billing_cycle = payload.billing_cycle
        if sub.status == "trialing":
            sub.status = "active"
            now = datetime.now(timezone.utc)
            sub.current_period_start = now
            sub.current_period_end = self._period_end(now, sub.billing_cycle)

        self.db.add(
            SubscriptionAuditLog(
                subscription_id=sub.id,
                tenant_id=tenant_id,
                actor_id=actor_id,
                action=action,
                from_status="trialing" if action == "upgrade" else sub.status,
                to_status=sub.status,
                from_plan_id=old_plan_id,
                to_plan_id=new_plan.id,
            )
        )
        await self.db.commit()
        await self.db.refresh(sub)
        return await self._to_response(sub, new_plan)

    async def cancel_subscription(
        self,
        tenant_id: uuid.UUID,
        actor_id: uuid.UUID,
        payload: CancelSubscriptionRequest,
    ) -> TenantSubscriptionResponse:
        sub = (
            await self.db.execute(
                select(TenantSubscription)
                .where(
                    TenantSubscription.tenant_id == tenant_id,
                    TenantSubscription.status.in_(["trialing", "active", "past_due"]),
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if not sub:
            raise NotFoundError("Active TenantSubscription", tenant_id)

        from_status = sub.status
        now = datetime.now(timezone.utc)
        sub.cancelled_at = now
        if payload.immediate:
            sub.status = "cancelled"
            sub.cancel_at_period_end = False
        else:
            sub.cancel_at_period_end = True

        self.db.add(
            SubscriptionAuditLog(
                subscription_id=sub.id,
                tenant_id=tenant_id,
                actor_id=actor_id,
                action="cancel",
                from_status=from_status,
                to_status=sub.status,
                reason=payload.reason,
            )
        )
        await self.db.commit()
        await self.db.refresh(sub)
        return await self._to_response(sub)

    async def reactivate_subscription(
        self, tenant_id: uuid.UUID, actor_id: uuid.UUID
    ) -> TenantSubscriptionResponse:
        sub = (
            await self.db.execute(
                select(TenantSubscription)
                .where(TenantSubscription.tenant_id == tenant_id)
                .order_by(TenantSubscription.created_at.desc())
                .limit(1)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if not sub:
            raise NotFoundError("TenantSubscription", tenant_id)
        if sub.status == "expired":
            raise BadRequestError("Expired subscriptions cannot be reactivated; start a new subscription.")

        from_status = sub.status
        sub.status = "active"
        sub.cancel_at_period_end = False
        sub.cancelled_at = None

        self.db.add(
            SubscriptionAuditLog(
                subscription_id=sub.id,
                tenant_id=tenant_id,
                actor_id=actor_id,
                action="reactivate",
                from_status=from_status,
                to_status="active",
            )
        )
        await self.db.commit()
        await self.db.refresh(sub)
        return await self._to_response(sub)
