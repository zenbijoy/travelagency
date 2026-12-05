"""
Entitlement Engine & Usage Metering Service.
Resolves effective tenant features and quota limits from active plan version + tenant overrides,
and ingests idempotent usage meter events.
"""

from datetime import datetime, timedelta, timezone
from typing import Dict, Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.subscription_plan import SubscriptionPlan, SubscriptionPlanVersion
from app.models.tenant_subscription import (
    TenantEntitlementOverride,
    TenantSubscription,
    UsageMeterEvent,
)
from app.schemas.subscription_lifecycle import (
    EntitlementCheckResponse,
    EntitlementOverrideRequest,
    TenantEntitlementsSummaryResponse,
    UsageRecordRequest,
    UsageRecordResponse,
)


class EntitlementService:
    """Database-driven entitlement & usage metering engine."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def _get_active_sub_and_version(
        self, tenant_id: uuid.UUID
    ) -> tuple[Optional[TenantSubscription], Optional[SubscriptionPlan], Optional[SubscriptionPlanVersion]]:
        sub = (
            await self.db.execute(
                select(TenantSubscription)
                .where(
                    TenantSubscription.tenant_id == tenant_id,
                    TenantSubscription.status.in_(["trialing", "active"]),
                )
                .order_by(TenantSubscription.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if not sub:
            return None, None, None

        plan = (
            await self.db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == sub.plan_id))
        ).scalar_one_or_none()
        version = (
            await self.db.execute(
                select(SubscriptionPlanVersion).where(SubscriptionPlanVersion.id == sub.plan_version_id)
            )
        ).scalar_one_or_none()
        return sub, plan, version

    async def _get_period_usage_map(
        self, tenant_id: uuid.UUID, period_start: datetime, period_end: datetime
    ) -> Dict[str, int]:
        rows = (
            await self.db.execute(
                select(UsageMeterEvent.metric_key, func.coalesce(func.sum(UsageMeterEvent.quantity), 0))
                .where(
                    UsageMeterEvent.tenant_id == tenant_id,
                    UsageMeterEvent.created_at >= period_start,
                    UsageMeterEvent.created_at <= period_end,
                )
                .group_by(UsageMeterEvent.metric_key)
            )
        ).all()
        return {str(k): int(v) for k, v in rows}

    async def get_summary(self, tenant_id: uuid.UUID) -> TenantEntitlementsSummaryResponse:
        now = datetime.now(timezone.utc)
        sub, plan, version = await self._get_active_sub_and_version(tenant_id)

        features: Dict[str, bool] = {}
        limits: Dict[str, Optional[int]] = {}
        if version:
            for k, v in (version.features or {}).items():
                features[str(k)] = bool(v)
            for k, v in (version.limits or {}).items():
                limits[str(k)] = int(v) if v is not None else None

        overrides = (
            await self.db.execute(
                select(TenantEntitlementOverride).where(
                    TenantEntitlementOverride.tenant_id == tenant_id,
                    TenantEntitlementOverride.effective_from <= now,
                )
            )
        ).scalars().all()
        for ov in overrides:
            if ov.effective_until and ov.effective_until < now:
                continue
            if ov.enabled is not None:
                features[ov.feature_key] = bool(ov.enabled)
            if ov.limit_value is not None:
                limits[ov.feature_key] = int(ov.limit_value)

        p_start = sub.current_period_start if sub else (now - timedelta(days=30))
        p_end = sub.current_period_end if sub else now
        usage = await self._get_period_usage_map(tenant_id, p_start, p_end)

        return TenantEntitlementsSummaryResponse(
            tenant_id=tenant_id,
            subscription_status=sub.status if sub else None,
            plan_slug=plan.slug if plan else None,
            features=features,
            limits=limits,
            usage=usage,
        )

    async def check_entitlement(
        self, tenant_id: uuid.UUID, feature_key: str
    ) -> EntitlementCheckResponse:
        now = datetime.now(timezone.utc)
        summary = await self.get_summary(tenant_id)

        override = (
            await self.db.execute(
                select(TenantEntitlementOverride).where(
                    TenantEntitlementOverride.tenant_id == tenant_id,
                    TenantEntitlementOverride.feature_key == feature_key,
                    TenantEntitlementOverride.effective_from <= now,
                )
            )
        ).scalar_one_or_none()
        has_active_override = bool(
            override and (override.effective_until is None or override.effective_until >= now)
        )

        enabled = summary.features.get(feature_key, False)
        limit_val = summary.limits.get(feature_key)
        used_val = summary.usage.get(feature_key, 0)

        if has_active_override:
            source = "override"
        elif feature_key in summary.features or feature_key in summary.limits:
            source = "plan"
        else:
            source = "none"

        remaining = max(0, limit_val - used_val) if limit_val is not None else None
        allowed = bool(enabled) and (limit_val is None or used_val < limit_val)

        return EntitlementCheckResponse(
            tenant_id=tenant_id,
            feature_key=feature_key,
            allowed=allowed,
            enabled=bool(enabled),
            limit_value=limit_val,
            used_value=used_val,
            remaining=remaining,
            source=source,
        )

    async def upsert_override(
        self,
        tenant_id: uuid.UUID,
        actor_id: uuid.UUID,
        payload: EntitlementOverrideRequest,
    ) -> TenantEntitlementOverride:
        existing = (
            await self.db.execute(
                select(TenantEntitlementOverride).where(
                    TenantEntitlementOverride.tenant_id == tenant_id,
                    TenantEntitlementOverride.feature_key == payload.feature_key,
                )
            )
        ).scalar_one_or_none()

        now = datetime.now(timezone.utc)
        if existing:
            existing.enabled = payload.enabled
            existing.limit_value = payload.limit_value
            existing.effective_from = payload.effective_from or now
            existing.effective_until = payload.effective_until
            existing.reason = payload.reason
            existing.created_by = actor_id
            ov = existing
        else:
            ov = TenantEntitlementOverride(
                tenant_id=tenant_id,
                feature_key=payload.feature_key,
                enabled=payload.enabled,
                limit_value=payload.limit_value,
                effective_from=payload.effective_from or now,
                effective_until=payload.effective_until,
                reason=payload.reason,
                created_by=actor_id,
            )
            self.db.add(ov)

        await self.db.commit()
        await self.db.refresh(ov)
        return ov

    async def record_usage(
        self, tenant_id: uuid.UUID, payload: UsageRecordRequest
    ) -> UsageRecordResponse:
        existing = (
            await self.db.execute(
                select(UsageMeterEvent).where(
                    UsageMeterEvent.idempotency_key == payload.idempotency_key
                )
            )
        ).scalar_one_or_none()

        sub, _, _ = await self._get_active_sub_and_version(tenant_id)
        now = datetime.now(timezone.utc)
        p_start = sub.current_period_start if sub else (now - timedelta(days=30))
        p_end = sub.current_period_end if sub else (now + timedelta(days=1))

        if existing:
            usage_map = await self._get_period_usage_map(tenant_id, p_start, p_end)
            return UsageRecordResponse(
                id=existing.id,
                tenant_id=tenant_id,
                metric_key=existing.metric_key,
                quantity=existing.quantity,
                total_period_usage=usage_map.get(existing.metric_key, existing.quantity),
                idempotency_key=existing.idempotency_key,
            )

        event = UsageMeterEvent(
            tenant_id=tenant_id,
            subscription_id=sub.id if sub else None,
            metric_key=payload.metric_key,
            quantity=payload.quantity,
            idempotency_key=payload.idempotency_key,
            period_start=p_start,
            period_end=p_end,
            extra_metadata=payload.metadata,
        )
        self.db.add(event)
        await self.db.commit()
        await self.db.refresh(event)

        usage_map = await self._get_period_usage_map(tenant_id, p_start, p_end)
        return UsageRecordResponse(
            id=event.id,
            tenant_id=tenant_id,
            metric_key=event.metric_key,
            quantity=event.quantity,
            total_period_usage=usage_map.get(event.metric_key, event.quantity),
            idempotency_key=event.idempotency_key,
        )
