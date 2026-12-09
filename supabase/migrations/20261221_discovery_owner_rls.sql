-- Step 1 (audit V2 P0 fix): owner-only RLS for the discovery tables.
--
-- Verified 2026-12-09 on feature/shopnojatra-45-features @ fef2be35:
--   * public.discovery_wishlist_items and public.discovery_search_history
--     were created by 20261206_ai_travel_discovery_and_planner.sql with NO
--     "ENABLE ROW LEVEL SECURITY" and NO policies, and no later migration
--     (through 20261220_phase1b_growth_commerce.sql) adds any. Until now
--     only the FastAPI service layer filtered by user_id, so any direct
--     PostgREST client could read or write any user's wishlist rows and
--     search-history rows.
--   * public.destinations is NOT touched by this file: it already has RLS
--     plus a public SELECT policy since
--     20260608_comprehensive_travel_platform_schema.sql (L664, L730-731),
--     and public read is required (the mobile app reads it directly via
--     Supabase). Changing its policy could break public discovery.
--
-- Policies below are owner-only: auth.uid() against each table's own
-- user_id column (both tables carry user_id UUID NOT NULL; neither has a
-- tenant column, and the discovery endpoints do not use tenant context).
-- No literal id, email, credential, or URL appears anywhere in this file.
-- service_role bypasses RLS, so backend and admin flows that use the
-- service role key keep working unchanged.
--
-- Pattern follows supabase/migrations/20260604_create_community_module.sql
-- (owner policy: FOR ALL TO authenticated, USING and WITH CHECK both
-- auth.uid() = <owner column>) and the DROP POLICY IF EXISTS guard from
-- 20260608_comprehensive_travel_platform_schema.sql, so re-running this
-- migration is safe.

ALTER TABLE public.discovery_wishlist_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.discovery_search_history ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS discovery_wishlist_items_owner_all ON public.discovery_wishlist_items;
CREATE POLICY discovery_wishlist_items_owner_all ON public.discovery_wishlist_items
  FOR ALL TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS discovery_search_history_owner_all ON public.discovery_search_history;
CREATE POLICY discovery_search_history_owner_all ON public.discovery_search_history
  FOR ALL TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);
