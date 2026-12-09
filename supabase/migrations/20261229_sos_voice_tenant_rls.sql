-- Wave 1 RLS triage (2026-12-09): policies for the priority tables that
-- had RLS enabled but NO policy (deny-all for every role, including
-- authenticated users): SOS alerts, voice sessions, the tenants family,
-- and the Phase 1b growth/commerce owner tables.
--
-- Verified on feature/shopnojatra-45-features @ fef2be35:
--   * public.sos_alerts and public.voice_sessions
--     (20261219_phase1b_customer_experience.sql): both carry user_id
--     (sos_alerts NOT NULL; voice_sessions nullable -- anonymous
--     sessions stay visible to admins only). Owner-only FOR ALL plus
--     admin. SOS alerts must be readable by support staff to respond,
--     which the admin policy covers.
--   * Tenants family (20261127_tenant_organization_memberships.sql and
--     20261127_tenant_registry_cell_assignment.sql): tenants,
--     tenant_memberships, organizations, organization_memberships,
--     cells, tenant_cell_assignments. Membership rows carry user_id +
--     tenant_id/organization_id + role (owner/admin/member/viewer) +
--     status (active/invited/removed). Tenants/organizations are
--     readable by their active members (EXISTS over the membership
--     table) and manageable by their owner; membership rows are
--     readable by the member themselves and by owner/admin members of
--     the same tenant/org; membership WRITES stay admin/server-side
--     (no member INSERT/UPDATE/DELETE policy -- invites and removals
--     are server flows). Cells and cell assignments are platform
--     routing metadata -- admin-only.
--   * public.bundle_purchases, public.gateway_transactions,
--     public.local_experience_bookings, public.waitlist_entries
--     (20261220_phase1b_growth_commerce.sql): all carry user_id
--     (bundle_purchases, gateway_transactions and
--     local_experience_bookings NOT NULL; waitlist_entries nullable
--     because guests can join by email/phone -- anonymous entries stay
--     admin-only). Owner-only FOR ALL plus admin. No anonymous INSERT
--     policy on waitlist_entries: guest signup goes through the
--     backend (service_role bypasses RLS).
--
-- Admin predicate is app_private.is_admin() (SECURITY DEFINER helper
-- from 20260603125206_agency_admin_user_bridge.sql). Member predicates
-- use the membership tables' own verified columns only (user_id,
-- tenant_id, organization_id, role, status). service_role bypasses
-- RLS on these tables (plain ENABLE, no FORCE), so backend/service
-- flows keep working unchanged.
--
-- No literal id, email, credential, or URL appears anywhere in this
-- file. Every policy carries a DROP POLICY IF EXISTS guard, so
-- re-running this migration is safe. Live DB run: NOT done (see
-- WAVE1_RLS_NOTES.md).

-- ---------------------------------------------------------------- SOS
DROP POLICY IF EXISTS sos_alerts_owner_all ON public.sos_alerts;
CREATE POLICY sos_alerts_owner_all ON public.sos_alerts
  FOR ALL TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS sos_alerts_admin_all ON public.sos_alerts;
CREATE POLICY sos_alerts_admin_all ON public.sos_alerts
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

-- ------------------------------------------------------------- voice
DROP POLICY IF EXISTS voice_sessions_owner_all ON public.voice_sessions;
CREATE POLICY voice_sessions_owner_all ON public.voice_sessions
  FOR ALL TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS voice_sessions_admin_all ON public.voice_sessions;
CREATE POLICY voice_sessions_admin_all ON public.voice_sessions
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

-- ----------------------------------------------------------- tenants
DROP POLICY IF EXISTS tenants_member_read ON public.tenants;
CREATE POLICY tenants_member_read ON public.tenants
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.tenant_memberships m
      WHERE m.tenant_id = tenants.id
        AND m.user_id = auth.uid()
        AND m.status = 'active'
    )
  );

DROP POLICY IF EXISTS tenants_admin_all ON public.tenants;
CREATE POLICY tenants_admin_all ON public.tenants
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS tenant_memberships_owner_read ON public.tenant_memberships;
CREATE POLICY tenant_memberships_owner_read ON public.tenant_memberships
  FOR SELECT TO authenticated
  USING (auth.uid() = user_id);

DROP POLICY IF EXISTS tenant_memberships_tenant_admin_read ON public.tenant_memberships;
CREATE POLICY tenant_memberships_tenant_admin_read ON public.tenant_memberships
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.tenant_memberships m
      WHERE m.tenant_id = tenant_memberships.tenant_id
        AND m.user_id = auth.uid()
        AND m.role IN ('owner', 'admin')
        AND m.status = 'active'
    )
  );

DROP POLICY IF EXISTS tenant_memberships_admin_all ON public.tenant_memberships;
CREATE POLICY tenant_memberships_admin_all ON public.tenant_memberships
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS organizations_owner_all ON public.organizations;
CREATE POLICY organizations_owner_all ON public.organizations
  FOR ALL TO authenticated
  USING (auth.uid() = owner_user_id)
  WITH CHECK (auth.uid() = owner_user_id);

DROP POLICY IF EXISTS organizations_member_read ON public.organizations;
CREATE POLICY organizations_member_read ON public.organizations
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.organization_memberships m
      WHERE m.organization_id = organizations.id
        AND m.user_id = auth.uid()
        AND m.status = 'active'
    )
  );

DROP POLICY IF EXISTS organizations_admin_all ON public.organizations;
CREATE POLICY organizations_admin_all ON public.organizations
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS organization_memberships_owner_read ON public.organization_memberships;
CREATE POLICY organization_memberships_owner_read ON public.organization_memberships
  FOR SELECT TO authenticated
  USING (auth.uid() = user_id);

DROP POLICY IF EXISTS organization_memberships_org_admin_read ON public.organization_memberships;
CREATE POLICY organization_memberships_org_admin_read ON public.organization_memberships
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.organization_memberships m
      WHERE m.organization_id = organization_memberships.organization_id
        AND m.user_id = auth.uid()
        AND m.role IN ('owner', 'admin')
        AND m.status = 'active'
    )
  );

DROP POLICY IF EXISTS organization_memberships_admin_all ON public.organization_memberships;
CREATE POLICY organization_memberships_admin_all ON public.organization_memberships
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS cells_admin_all ON public.cells;
CREATE POLICY cells_admin_all ON public.cells
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS tenant_cell_assignments_admin_all ON public.tenant_cell_assignments;
CREATE POLICY tenant_cell_assignments_admin_all ON public.tenant_cell_assignments
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

-- ------------------------------------------- Phase 1b owner tables
DROP POLICY IF EXISTS bundle_purchases_owner_all ON public.bundle_purchases;
CREATE POLICY bundle_purchases_owner_all ON public.bundle_purchases
  FOR ALL TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS bundle_purchases_admin_all ON public.bundle_purchases;
CREATE POLICY bundle_purchases_admin_all ON public.bundle_purchases
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS gateway_transactions_owner_all ON public.gateway_transactions;
CREATE POLICY gateway_transactions_owner_all ON public.gateway_transactions
  FOR ALL TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS gateway_transactions_admin_all ON public.gateway_transactions;
CREATE POLICY gateway_transactions_admin_all ON public.gateway_transactions
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS local_experience_bookings_owner_all ON public.local_experience_bookings;
CREATE POLICY local_experience_bookings_owner_all ON public.local_experience_bookings
  FOR ALL TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS local_experience_bookings_admin_all ON public.local_experience_bookings;
CREATE POLICY local_experience_bookings_admin_all ON public.local_experience_bookings
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS waitlist_entries_owner_all ON public.waitlist_entries;
CREATE POLICY waitlist_entries_owner_all ON public.waitlist_entries
  FOR ALL TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS waitlist_entries_admin_all ON public.waitlist_entries;
CREATE POLICY waitlist_entries_admin_all ON public.waitlist_entries
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());
