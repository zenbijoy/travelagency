-- ============================================================================
-- System Incidents & Automatic SuperAdmin Crash/Health Alerting Table
-- Migration: 20261208_system_incidents_and_superadmin_alerts.sql
-- ============================================================================

BEGIN;

CREATE TABLE IF NOT EXISTS public.system_incidents (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  fingerprint TEXT NOT NULL,
  severity TEXT NOT NULL DEFAULT 'critical',
  source TEXT NOT NULL DEFAULT 'fastapi_unhandled',
  status TEXT NOT NULL DEFAULT 'open',
  service_name TEXT NOT NULL DEFAULT 'shopno_api',
  title TEXT NOT NULL,
  message TEXT NOT NULL,
  error_type TEXT,
  endpoint TEXT,
  http_method TEXT,
  correlation_id TEXT,
  affected_user_id UUID,
  traceback_text TEXT,
  system_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
  notified_superadmins JSONB NOT NULL DEFAULT '{}'::jsonb,
  occurrence_count INT NOT NULL DEFAULT 1,
  last_seen_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
  acknowledged_by UUID,
  acknowledged_at TIMESTAMPTZ,
  resolved_by UUID,
  resolved_at TIMESTAMPTZ,
  resolution_notes TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now())
);

CREATE INDEX IF NOT EXISTS idx_system_incidents_fingerprint ON public.system_incidents (fingerprint);
CREATE INDEX IF NOT EXISTS idx_system_incidents_status_severity ON public.system_incidents (status, severity);
CREATE INDEX IF NOT EXISTS idx_system_incidents_created_at ON public.system_incidents (created_at DESC);

ALTER TABLE public.system_incidents ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS system_incidents_service_role_all ON public.system_incidents;
CREATE POLICY system_incidents_service_role_all ON public.system_incidents
  FOR ALL TO service_role
  USING (true)
  WITH CHECK (true);

DROP POLICY IF EXISTS system_incidents_admin_select ON public.system_incidents;
CREATE POLICY system_incidents_admin_select ON public.system_incidents
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.admin_users au
      WHERE au.user_id = (SELECT auth.uid())
        AND au.status = 'active'
        AND au.role IN ('super_admin', 'admin', 'support_admin', 'readonly')
    )
  );

COMMIT;
