-- Wave 1 RLS triage (2026-12-09): RLS + policies for the payment, fraud and
-- review tables that had NO row level security at all.
--
-- Verified on feature/shopnojatra-45-features @ fef2be35:
--   * public.payment_gateway_configs was created by
--     20261220_phase1b_growth_commerce.sql with no ENABLE ROW LEVEL
--     SECURITY and no policy. It holds gateway on/off + mock/sandbox
--     switches (the migration itself states NO keys/secrets are stored
--     here; secrets come from env/vault at runtime), but it still decides
--     which gateway is live, so it is admin-only. It is fixed FIRST in
--     this file, before the other tables below.
--   * public.fraud_rules, public.fraud_cases and
--     public.report_export_logs were created by
--     20261215_reviews_support_fraud_reports.sql with no RLS and no
--     policy. Fraud rules encode detection weights, cases carry risk
--     scores and score breakdowns, export logs record who generated
--     which report -- all admin-only. fraud_cases is deliberately NOT
--     owner-readable: score_breakdown is investigation-internal.
--   * public.admin_reviews (same 20261215 file, no RLS, no policy) is
--     the moderated review store: status CHECK is
--     pending/approved/rejected/hidden/flagged/spam, user_id is
--     nullable. Public read is approved rows only; owners manage their
--     own rows; admins manage everything.
--
-- Admin predicate is app_private.is_admin() (SECURITY DEFINER helper
-- from 20260603125206_agency_admin_user_bridge.sql: checks
-- public.admin_users for an active row for auth.uid()). It is the
-- codebase's working admin check -- no JWT role claim is invented and
-- no new helper is introduced here. service_role bypasses RLS on
-- these tables (plain ENABLE, no FORCE), so backend/service flows
-- keep working unchanged.
--
-- No literal id, email, credential, or URL appears anywhere in this
-- file. Every policy carries a DROP POLICY IF EXISTS guard, so
-- re-running this migration is safe. Live DB run: NOT done (see
-- WAVE1_RLS_NOTES.md).

ALTER TABLE public.payment_gateway_configs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.fraud_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.fraud_cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.report_export_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.admin_reviews ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS payment_gateway_configs_admin_all ON public.payment_gateway_configs;
CREATE POLICY payment_gateway_configs_admin_all ON public.payment_gateway_configs
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS fraud_rules_admin_all ON public.fraud_rules;
CREATE POLICY fraud_rules_admin_all ON public.fraud_rules
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS fraud_cases_admin_all ON public.fraud_cases;
CREATE POLICY fraud_cases_admin_all ON public.fraud_cases
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS report_export_logs_admin_all ON public.report_export_logs;
CREATE POLICY report_export_logs_admin_all ON public.report_export_logs
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS admin_reviews_public_read ON public.admin_reviews;
CREATE POLICY admin_reviews_public_read ON public.admin_reviews
  FOR SELECT USING (status = 'approved');

DROP POLICY IF EXISTS admin_reviews_owner_all ON public.admin_reviews;
CREATE POLICY admin_reviews_owner_all ON public.admin_reviews
  FOR ALL TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS admin_reviews_admin_all ON public.admin_reviews;
CREATE POLICY admin_reviews_admin_all ON public.admin_reviews
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());
