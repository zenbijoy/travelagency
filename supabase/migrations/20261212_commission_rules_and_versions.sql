-- Migration: Versioned Commission Rules Engine & Rule History

BEGIN;

CREATE TABLE IF NOT EXISTS public.commission_rules (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  rule_scope TEXT NOT NULL CHECK (
    rule_scope IN ('global', 'agency', 'service', 'destination', 'seasonal', 'promotional')
  ),
  agency_id UUID REFERENCES public.agencies(id) ON DELETE CASCADE,
  service_type TEXT,
  destination TEXT,
  season_tag TEXT,
  promo_code TEXT,
  commission_mode TEXT NOT NULL DEFAULT 'percentage' CHECK (commission_mode IN ('percentage', 'fixed')),
  percentage_rate NUMERIC(5, 2) NOT NULL DEFAULT 5.00 CHECK (percentage_rate >= 0 AND percentage_rate <= 100),
  fixed_amount_paisa BIGINT NOT NULL DEFAULT 0 CHECK (fixed_amount_paisa >= 0),
  min_commission_paisa BIGINT NOT NULL DEFAULT 0 CHECK (min_commission_paisa >= 0),
  max_commission_paisa BIGINT CHECK (max_commission_paisa IS NULL OR max_commission_paisa >= 0),
  priority INTEGER NOT NULL DEFAULT 100,
  effective_from TIMESTAMPTZ,
  effective_until TIMESTAMPTZ,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  version INTEGER NOT NULL DEFAULT 1,
  notes TEXT,
  created_by UUID,
  updated_by UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_commission_rules_scope_active ON public.commission_rules (rule_scope, is_active, priority DESC);
CREATE INDEX IF NOT EXISTS idx_commission_rules_agency ON public.commission_rules (agency_id);
CREATE INDEX IF NOT EXISTS idx_commission_rules_service ON public.commission_rules (service_type);

CREATE TABLE IF NOT EXISTS public.commission_rule_versions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  rule_id UUID NOT NULL REFERENCES public.commission_rules(id) ON DELETE CASCADE,
  version INTEGER NOT NULL,
  snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
  change_reason TEXT,
  changed_by UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_commission_rule_versions_rule ON public.commission_rule_versions (rule_id, version DESC);

ALTER TABLE public.commission_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.commission_rule_versions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS commission_rules_admin_all ON public.commission_rules;
CREATE POLICY commission_rules_admin_all ON public.commission_rules
  FOR ALL TO authenticated
  USING (public.is_admin())
  WITH CHECK (public.is_admin());

DROP POLICY IF EXISTS commission_rule_versions_admin_all ON public.commission_rule_versions;
CREATE POLICY commission_rule_versions_admin_all ON public.commission_rule_versions
  FOR ALL TO authenticated
  USING (public.is_admin())
  WITH CHECK (public.is_admin());

COMMIT;
