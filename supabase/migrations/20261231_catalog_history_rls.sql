-- Wave 1 RLS triage (2026-12-09): policies for the public-catalog and
-- own-history tables from 20260605_create_admin_panel.sql that had RLS
-- (FORCE) enabled but NO policy (deny-all for every role via PostgREST).
--
-- Verified on feature/shopnojatra-45-features @ fef2be35:
--   * Public catalog (read-only for anonymous visitors, managed by
--     admins): destination_categories, destination_tags,
--     destination_media, destination_attractions, destination_events
--     (no visibility flag exists on these -- they are catalog rows by
--     design); destination_cms (status is the destination_status enum
--     'active'/'inactive'/'archived' from the same file -- public read
--     is active only); travel_guides (is_published = TRUE);
--     package_addons (no flag -- package-page content); package_special_offers
--     (start_date/end_date DATE columns -- public read inside the
--     offer window only); system_localization (is_active = TRUE).
--   * cms_pages and cms_blog_articles: the LIVE columns are the
--     20260605 versions (is_published BOOLEAN), NOT the 20261217
--     re-CREATE (status TEXT) -- the 20261217 CREATE TABLE IF NOT
--     EXISTS is a no-op because the tables already exist since
--     20260605, and no later migration adds a status column. Public
--     read is is_published = TRUE. The two definitions disagree; that
--     drift is recorded in WAVE1_RLS_NOTES.md.
--   * Own history (read-only for the owner, managed by admins):
--     user_login_history, user_device_history, user_reward_history --
--     each carries user_id; owners read their own rows (login/device
--     history is a user security feature). INSERT stays backend-only:
--     login/device events are written server-side, so there is no
--     owner INSERT/UPDATE/DELETE policy here.
--
-- These tables carry FORCE RLS (20260609 blanket loop). The admin
-- policy uses app_private.is_admin() (SECURITY DEFINER helper from
-- 20260603125206_agency_admin_user_bridge.sql); it permits interactive
-- admins. service_role via PostgREST stays denied on these tables --
-- that is the PRE-EXISTING state (no policy at all until now) and is
-- unchanged by this file; backend direct-DB access is unaffected.
-- If the admin portal needs service_role PostgREST access here, add
-- explicit TO service_role policies (20261207 pattern) as a follow-up.
--
-- No literal id, email, credential, or URL appears anywhere in this
-- file. Every policy carries a DROP POLICY IF EXISTS guard, so
-- re-running this migration is safe. Live DB run: NOT done (see
-- WAVE1_RLS_NOTES.md).

-- ------------------------------------------------------- destination
DROP POLICY IF EXISTS destination_cms_public_read ON public.destination_cms;
CREATE POLICY destination_cms_public_read ON public.destination_cms
  FOR SELECT USING (status = 'active');

DROP POLICY IF EXISTS destination_cms_admin_all ON public.destination_cms;
CREATE POLICY destination_cms_admin_all ON public.destination_cms
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS destination_categories_public_read ON public.destination_categories;
CREATE POLICY destination_categories_public_read ON public.destination_categories
  FOR SELECT USING (TRUE);

DROP POLICY IF EXISTS destination_categories_admin_all ON public.destination_categories;
CREATE POLICY destination_categories_admin_all ON public.destination_categories
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS destination_tags_public_read ON public.destination_tags;
CREATE POLICY destination_tags_public_read ON public.destination_tags
  FOR SELECT USING (TRUE);

DROP POLICY IF EXISTS destination_tags_admin_all ON public.destination_tags;
CREATE POLICY destination_tags_admin_all ON public.destination_tags
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS destination_media_public_read ON public.destination_media;
CREATE POLICY destination_media_public_read ON public.destination_media
  FOR SELECT USING (TRUE);

DROP POLICY IF EXISTS destination_media_admin_all ON public.destination_media;
CREATE POLICY destination_media_admin_all ON public.destination_media
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS destination_attractions_public_read ON public.destination_attractions;
CREATE POLICY destination_attractions_public_read ON public.destination_attractions
  FOR SELECT USING (TRUE);

DROP POLICY IF EXISTS destination_attractions_admin_all ON public.destination_attractions;
CREATE POLICY destination_attractions_admin_all ON public.destination_attractions
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS destination_events_public_read ON public.destination_events;
CREATE POLICY destination_events_public_read ON public.destination_events
  FOR SELECT USING (TRUE);

DROP POLICY IF EXISTS destination_events_admin_all ON public.destination_events;
CREATE POLICY destination_events_admin_all ON public.destination_events
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS travel_guides_public_read ON public.travel_guides;
CREATE POLICY travel_guides_public_read ON public.travel_guides
  FOR SELECT USING (is_published = TRUE);

DROP POLICY IF EXISTS travel_guides_admin_all ON public.travel_guides;
CREATE POLICY travel_guides_admin_all ON public.travel_guides
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

-- ---------------------------------------------------------- packages
DROP POLICY IF EXISTS package_addons_public_read ON public.package_addons;
CREATE POLICY package_addons_public_read ON public.package_addons
  FOR SELECT USING (TRUE);

DROP POLICY IF EXISTS package_addons_admin_all ON public.package_addons;
CREATE POLICY package_addons_admin_all ON public.package_addons
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS package_special_offers_public_read ON public.package_special_offers;
CREATE POLICY package_special_offers_public_read ON public.package_special_offers
  FOR SELECT USING (
    (start_date IS NULL OR start_date <= CURRENT_DATE)
    AND (end_date IS NULL OR end_date >= CURRENT_DATE)
  );

DROP POLICY IF EXISTS package_special_offers_admin_all ON public.package_special_offers;
CREATE POLICY package_special_offers_admin_all ON public.package_special_offers
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

-- --------------------------------------------------------------- CMS
DROP POLICY IF EXISTS cms_pages_public_read ON public.cms_pages;
CREATE POLICY cms_pages_public_read ON public.cms_pages
  FOR SELECT USING (is_published = TRUE);

DROP POLICY IF EXISTS cms_pages_admin_all ON public.cms_pages;
CREATE POLICY cms_pages_admin_all ON public.cms_pages
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS cms_blog_articles_public_read ON public.cms_blog_articles;
CREATE POLICY cms_blog_articles_public_read ON public.cms_blog_articles
  FOR SELECT USING (is_published = TRUE);

DROP POLICY IF EXISTS cms_blog_articles_admin_all ON public.cms_blog_articles;
CREATE POLICY cms_blog_articles_admin_all ON public.cms_blog_articles
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS system_localization_public_read ON public.system_localization;
CREATE POLICY system_localization_public_read ON public.system_localization
  FOR SELECT USING (is_active = TRUE);

DROP POLICY IF EXISTS system_localization_admin_all ON public.system_localization;
CREATE POLICY system_localization_admin_all ON public.system_localization
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

-- -------------------------------------------------------- own history
DROP POLICY IF EXISTS user_login_history_owner_read ON public.user_login_history;
CREATE POLICY user_login_history_owner_read ON public.user_login_history
  FOR SELECT TO authenticated
  USING (auth.uid() = user_id);

DROP POLICY IF EXISTS user_login_history_admin_all ON public.user_login_history;
CREATE POLICY user_login_history_admin_all ON public.user_login_history
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS user_device_history_owner_read ON public.user_device_history;
CREATE POLICY user_device_history_owner_read ON public.user_device_history
  FOR SELECT TO authenticated
  USING (auth.uid() = user_id);

DROP POLICY IF EXISTS user_device_history_admin_all ON public.user_device_history;
CREATE POLICY user_device_history_admin_all ON public.user_device_history
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS user_reward_history_owner_read ON public.user_reward_history;
CREATE POLICY user_reward_history_owner_read ON public.user_reward_history
  FOR SELECT TO authenticated
  USING (auth.uid() = user_id);

DROP POLICY IF EXISTS user_reward_history_admin_all ON public.user_reward_history;
CREATE POLICY user_reward_history_admin_all ON public.user_reward_history
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());
