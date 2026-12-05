-- Migration: 20261207_saas_subscriptions_and_entitlements.sql
-- Phase 2 & 3 of SaaS Monetization: Tenant Subscriptions, Audit Logs, Entitlement Overrides, and Usage Metering.

BEGIN;

-- 1. Tenant Subscriptions (Lifecycle State Machine)
CREATE TABLE IF NOT EXISTS public.tenant_subscriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    plan_id UUID NOT NULL REFERENCES public.subscription_plans(id) ON DELETE RESTRICT,
    plan_version_id UUID NOT NULL REFERENCES public.plan_versions(id) ON DELETE RESTRICT,
    billing_cycle TEXT NOT NULL DEFAULT 'monthly' CHECK (billing_cycle IN ('monthly', 'annual')),
    status TEXT NOT NULL DEFAULT 'trialing' CHECK (
        status IN ('trialing', 'active', 'past_due', 'suspended', 'cancelled', 'expired')
    ),
    trial_starts_at TIMESTAMPTZ,
    trial_ends_at TIMESTAMPTZ,
    current_period_start TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
    current_period_end TIMESTAMPTZ NOT NULL,
    cancel_at_period_end BOOLEAN NOT NULL DEFAULT FALSE,
    cancelled_at TIMESTAMPTZ,
    idempotency_key TEXT UNIQUE,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now())
);

CREATE INDEX IF NOT EXISTS idx_tenant_subscriptions_tenant ON public.tenant_subscriptions(tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_tenant_subscriptions_period_end ON public.tenant_subscriptions(current_period_end);

-- 2. Subscription Audit Logs (Immutable state transition history)
CREATE TABLE IF NOT EXISTS public.subscription_audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    subscription_id UUID NOT NULL REFERENCES public.tenant_subscriptions(id) ON DELETE CASCADE,
    tenant_id UUID NOT NULL,
    actor_id UUID NOT NULL,
    action TEXT NOT NULL,
    from_status TEXT,
    to_status TEXT NOT NULL,
    from_plan_id UUID,
    to_plan_id UUID,
    reason TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now())
);

CREATE INDEX IF NOT EXISTS idx_subscription_audit_sub ON public.subscription_audit_logs(subscription_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_subscription_audit_tenant ON public.subscription_audit_logs(tenant_id, created_at DESC);

-- 3. Tenant Entitlement Overrides (Database-driven feature flags & quota overrides)
CREATE TABLE IF NOT EXISTS public.tenant_entitlement_overrides (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    feature_key TEXT NOT NULL,
    enabled BOOLEAN,
    limit_value INTEGER,
    effective_from TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
    effective_until TIMESTAMPTZ,
    reason TEXT,
    created_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
    CONSTRAINT uq_tenant_entitlement_override UNIQUE (tenant_id, feature_key)
);

CREATE INDEX IF NOT EXISTS idx_tenant_entitlement_overrides_lookup
    ON public.tenant_entitlement_overrides(tenant_id, feature_key);

-- 4. Usage Meter Events (Idempotent period-based usage ingestion)
CREATE TABLE IF NOT EXISTS public.usage_meter_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    subscription_id UUID REFERENCES public.tenant_subscriptions(id) ON DELETE SET NULL,
    metric_key TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    idempotency_key TEXT UNIQUE NOT NULL,
    period_start TIMESTAMPTZ NOT NULL,
    period_end TIMESTAMPTZ NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now())
);

CREATE INDEX IF NOT EXISTS idx_usage_meter_tenant_metric
    ON public.usage_meter_events(tenant_id, metric_key, period_start, period_end);

-- 5. RLS & Permissions
ALTER TABLE public.tenant_subscriptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.subscription_audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tenant_entitlement_overrides ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.usage_meter_events ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Service role full access on tenant_subscriptions"
    ON public.tenant_subscriptions FOR ALL TO service_role USING (true) WITH CHECK (true);

CREATE POLICY "Service role full access on subscription_audit_logs"
    ON public.subscription_audit_logs FOR ALL TO service_role USING (true) WITH CHECK (true);

CREATE POLICY "Service role full access on tenant_entitlement_overrides"
    ON public.tenant_entitlement_overrides FOR ALL TO service_role USING (true) WITH CHECK (true);

CREATE POLICY "Service role full access on usage_meter_events"
    ON public.usage_meter_events FOR ALL TO service_role USING (true) WITH CHECK (true);

COMMIT;
