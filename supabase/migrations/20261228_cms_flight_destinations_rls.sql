-- Wave 1 RLS triage (2026-12-09): RLS + policies for the flight-pricing,
-- disruption and CMS tables that had NO row level security at all, plus
-- the destinations public-read fix.
--
-- Verified on feature/shopnojatra-45-features @ fef2be35:
--   * public.flight_pricing_rules and public.flight_disruptions were
--     created by 20261216_flight_pricing_rules_and_disruptions.sql with
--     no RLS and no policy. Pricing rules carry markups and fees
--     (commercial internals) -- admin-only. Disruptions are traveller
--     information: public read is active rows only (status defaults to
--     'active'); resolved/retired rows stay hidden.
--   * public.cms_homepage_sections and public.cms_translations were
--     created by 20261217_cms_pages_blogs_sections_translations.sql
--     with no RLS and no policy. Homepage sections are public content
--     gated by is_visible; translations are UI strings, public in full
--     (mirrors the locale_strings_public_read USING (TRUE) policy from
--     20261220_phase1b_growth_commerce.sql).
--   * public.destinations already has RLS plus the public policy
--     "Public can view destinations" FOR SELECT USING (true) since
--     20260608_comprehensive_travel_platform_schema.sql (L664, L730-731).
--     The is_active column EXISTS: added by
--     20261206_ai_travel_discovery_and_planner.sql (L28 in the CREATE,
--     L55 ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL
--     DEFAULT TRUE). Until now the public policy also exposed inactive
--     rows; this file narrows it to is_active = TRUE only. The policy
--     keeps its name and stays public -- the mobile app reads
--     destinations directly via Supabase, so public read must not break.
--
-- Admin predicate is app_private.is_admin() (SECURITY DEFINER helper
-- from 20260603125206_agency_admin_user_bridge.sql). service_role
-- bypasses RLS on these tables (plain ENABLE, no FORCE), so
-- backend/service flows keep working unchanged.
--
-- No literal id, email, credential, or URL appears anywhere in this
-- file. Every policy carries a DROP POLICY IF EXISTS guard, so
-- re-running this migration is safe. Live DB run: NOT done (see
-- WAVE1_RLS_NOTES.md).

ALTER TABLE public.flight_pricing_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.flight_disruptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.cms_homepage_sections ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.cms_translations ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS flight_pricing_rules_admin_all ON public.flight_pricing_rules;
CREATE POLICY flight_pricing_rules_admin_all ON public.flight_pricing_rules
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS flight_disruptions_public_read ON public.flight_disruptions;
CREATE POLICY flight_disruptions_public_read ON public.flight_disruptions
  FOR SELECT USING (status = 'active');

DROP POLICY IF EXISTS flight_disruptions_admin_all ON public.flight_disruptions;
CREATE POLICY flight_disruptions_admin_all ON public.flight_disruptions
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS cms_homepage_sections_public_read ON public.cms_homepage_sections;
CREATE POLICY cms_homepage_sections_public_read ON public.cms_homepage_sections
  FOR SELECT USING (is_visible = TRUE);

DROP POLICY IF EXISTS cms_homepage_sections_admin_all ON public.cms_homepage_sections;
CREATE POLICY cms_homepage_sections_admin_all ON public.cms_homepage_sections
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS cms_translations_public_read ON public.cms_translations;
CREATE POLICY cms_translations_public_read ON public.cms_translations
  FOR SELECT USING (TRUE);

DROP POLICY IF EXISTS cms_translations_admin_all ON public.cms_translations;
CREATE POLICY cms_translations_admin_all ON public.cms_translations
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS "Public can view destinations" ON public.destinations;
CREATE POLICY "Public can view destinations" ON public.destinations
  FOR SELECT USING (is_active = TRUE);
