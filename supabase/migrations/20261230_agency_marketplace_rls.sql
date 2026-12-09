-- Wave 1 RLS triage (2026-12-09): policies for the agency tables
-- (20260608) and the verified-marketplace / itinerary-marketplace
-- tables (20260616) that had RLS enabled but NO policy (deny-all for
-- every role, including authenticated users).
--
-- Verified on feature/shopnojatra-45-features @ fef2be35:
--   * Agency tables carry agency_id + user_id. Agency-side reads use
--     app_private.is_agency_member(agency_id) (SECURITY DEFINER helper
--     from 20260603125206_agency_admin_user_bridge.sql: agency owner or
--     an active agency_team_members row). agency_reviews has NO
--     moderation/status column, so there is deliberately NO public
--     read on it -- the moderated store is admin_reviews (20261227);
--     agency_reviews stays owner + agency + admin.
--   * Marketplace joins reuse predicates already proven in the same
--     files: provider_profiles (verification_status = 'approved',
--     user_id), provider_services (is_published = TRUE),
--     marketplace_bookings (traveler_id, provider_id),
--     itineraries (visibility = 'public' AND deleted_at IS NULL,
--     creator_id), trip_bookings (user_id) and service_bookings
--     (trip_booking_id). No new join shape is invented here.
--   * marketplace_reviews is public only where is_published = TRUE.
--     marketplace_payouts carries payout_account (financial) -- the
--     provider reads only their own rows, via the provider_profiles
--     join. marketplace_booking_participants carries phone and
--     emergency-contact PII -- booking parties read-only, no writes
--     through PostgREST. trip_sessions carries live location -- trip
--     parties read-only; live updates go through the backend.
--
-- These tables have plain ENABLE (no FORCE), so service_role bypasses
-- RLS and backend/service flows keep working unchanged. Admin
-- predicate is app_private.is_admin().
--
-- No literal id, email, credential, or URL appears anywhere in this
-- file. Every policy carries a DROP POLICY IF EXISTS guard, so
-- re-running this migration is safe. Live DB run: NOT done (see
-- WAVE1_RLS_NOTES.md).

-- ------------------------------------------------- agency (20260608)
DROP POLICY IF EXISTS agency_reviews_owner_all ON public.agency_reviews;
CREATE POLICY agency_reviews_owner_all ON public.agency_reviews
  FOR ALL TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS agency_reviews_agency_read ON public.agency_reviews;
CREATE POLICY agency_reviews_agency_read ON public.agency_reviews
  FOR SELECT TO authenticated
  USING (app_private.is_agency_member(agency_id));

DROP POLICY IF EXISTS agency_reviews_admin_all ON public.agency_reviews;
CREATE POLICY agency_reviews_admin_all ON public.agency_reviews
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS agency_enquiries_owner_all ON public.agency_enquiries;
CREATE POLICY agency_enquiries_owner_all ON public.agency_enquiries
  FOR ALL TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS agency_enquiries_agency_read ON public.agency_enquiries;
CREATE POLICY agency_enquiries_agency_read ON public.agency_enquiries
  FOR SELECT TO authenticated
  USING (app_private.is_agency_member(agency_id));

DROP POLICY IF EXISTS agency_enquiries_admin_all ON public.agency_enquiries;
CREATE POLICY agency_enquiries_admin_all ON public.agency_enquiries
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS agency_follows_owner_all ON public.agency_follows;
CREATE POLICY agency_follows_owner_all ON public.agency_follows
  FOR ALL TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS agency_follows_admin_all ON public.agency_follows;
CREATE POLICY agency_follows_admin_all ON public.agency_follows
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS trip_plans_owner_all ON public.trip_plans;
CREATE POLICY trip_plans_owner_all ON public.trip_plans
  FOR ALL TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS trip_plans_admin_all ON public.trip_plans;
CREATE POLICY trip_plans_admin_all ON public.trip_plans
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS agency_admin_details_agency_read ON public.agency_admin_details;
CREATE POLICY agency_admin_details_agency_read ON public.agency_admin_details
  FOR SELECT TO authenticated
  USING (app_private.is_agency_member(agency_id));

DROP POLICY IF EXISTS agency_admin_details_admin_all ON public.agency_admin_details;
CREATE POLICY agency_admin_details_admin_all ON public.agency_admin_details
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS agency_performance_metrics_agency_read ON public.agency_performance_metrics;
CREATE POLICY agency_performance_metrics_agency_read ON public.agency_performance_metrics
  FOR SELECT TO authenticated
  USING (app_private.is_agency_member(agency_id));

DROP POLICY IF EXISTS agency_performance_metrics_admin_all ON public.agency_performance_metrics;
CREATE POLICY agency_performance_metrics_admin_all ON public.agency_performance_metrics
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

-- ------------------------------------------- itinerary marketplace
DROP POLICY IF EXISTS creator_analytics_creator_read ON public.creator_analytics;
CREATE POLICY creator_analytics_creator_read ON public.creator_analytics
  FOR SELECT TO authenticated
  USING (auth.uid() = creator_id);

DROP POLICY IF EXISTS creator_analytics_admin_all ON public.creator_analytics;
CREATE POLICY creator_analytics_admin_all ON public.creator_analytics
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS creator_attributions_creator_read ON public.creator_attributions;
CREATE POLICY creator_attributions_creator_read ON public.creator_attributions
  FOR SELECT TO authenticated
  USING (auth.uid() = creator_id);

DROP POLICY IF EXISTS creator_attributions_admin_all ON public.creator_attributions;
CREATE POLICY creator_attributions_admin_all ON public.creator_attributions
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS itinerary_media_public_read ON public.itinerary_media;
CREATE POLICY itinerary_media_public_read ON public.itinerary_media
  FOR SELECT USING (
    EXISTS (
      SELECT 1 FROM public.itineraries i
      WHERE i.id = itinerary_media.itinerary_id
        AND i.visibility = 'public'
        AND i.deleted_at IS NULL
    )
  );

DROP POLICY IF EXISTS itinerary_media_creator_all ON public.itinerary_media;
CREATE POLICY itinerary_media_creator_all ON public.itinerary_media
  FOR ALL TO authenticated
  USING (auth.uid() IN (SELECT creator_id FROM public.itineraries WHERE id = itinerary_media.itinerary_id))
  WITH CHECK (auth.uid() IN (SELECT creator_id FROM public.itineraries WHERE id = itinerary_media.itinerary_id));

DROP POLICY IF EXISTS itinerary_media_admin_all ON public.itinerary_media;
CREATE POLICY itinerary_media_admin_all ON public.itinerary_media
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS itinerary_quotes_owner_all ON public.itinerary_quotes;
CREATE POLICY itinerary_quotes_owner_all ON public.itinerary_quotes
  FOR ALL TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS itinerary_quotes_admin_all ON public.itinerary_quotes;
CREATE POLICY itinerary_quotes_admin_all ON public.itinerary_quotes
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS itinerary_quote_items_quote_owner_read ON public.itinerary_quote_items;
CREATE POLICY itinerary_quote_items_quote_owner_read ON public.itinerary_quote_items
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.itinerary_quotes q
      WHERE q.id = itinerary_quote_items.quote_id
        AND q.user_id = auth.uid()
    )
  );

DROP POLICY IF EXISTS itinerary_quote_items_admin_all ON public.itinerary_quote_items;
CREATE POLICY itinerary_quote_items_admin_all ON public.itinerary_quote_items
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS booking_compensations_trip_owner_read ON public.booking_compensations;
CREATE POLICY booking_compensations_trip_owner_read ON public.booking_compensations
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.trip_bookings tb
      WHERE tb.id = booking_compensations.trip_booking_id
        AND tb.user_id = auth.uid()
    )
    OR EXISTS (
      SELECT 1 FROM public.service_bookings sb
      JOIN public.trip_bookings tb ON tb.id = sb.trip_booking_id
      WHERE sb.id = booking_compensations.service_booking_id
        AND tb.user_id = auth.uid()
    )
  );

DROP POLICY IF EXISTS booking_compensations_admin_all ON public.booking_compensations;
CREATE POLICY booking_compensations_admin_all ON public.booking_compensations
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

-- ---------------------------------------------- verified marketplace
DROP POLICY IF EXISTS provider_licenses_public_read ON public.provider_licenses;
CREATE POLICY provider_licenses_public_read ON public.provider_licenses
  FOR SELECT USING (
    is_verified = TRUE
    AND EXISTS (
      SELECT 1 FROM public.provider_profiles p
      WHERE p.id = provider_licenses.provider_id
        AND p.verification_status = 'approved'
    )
  );

DROP POLICY IF EXISTS provider_licenses_provider_read ON public.provider_licenses;
CREATE POLICY provider_licenses_provider_read ON public.provider_licenses
  FOR SELECT TO authenticated
  USING (auth.uid() IN (SELECT user_id FROM public.provider_profiles WHERE id = provider_licenses.provider_id));

DROP POLICY IF EXISTS provider_licenses_admin_all ON public.provider_licenses;
CREATE POLICY provider_licenses_admin_all ON public.provider_licenses
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS provider_service_media_public_read ON public.provider_service_media;
CREATE POLICY provider_service_media_public_read ON public.provider_service_media
  FOR SELECT USING (
    EXISTS (
      SELECT 1 FROM public.provider_services s
      WHERE s.id = provider_service_media.service_id
        AND s.is_published = TRUE
    )
  );

DROP POLICY IF EXISTS provider_service_media_provider_all ON public.provider_service_media;
CREATE POLICY provider_service_media_provider_all ON public.provider_service_media
  FOR ALL TO authenticated
  USING (auth.uid() IN (SELECT p.user_id FROM public.provider_profiles p JOIN public.provider_services s ON s.provider_id = p.id WHERE s.id = provider_service_media.service_id))
  WITH CHECK (auth.uid() IN (SELECT p.user_id FROM public.provider_profiles p JOIN public.provider_services s ON s.provider_id = p.id WHERE s.id = provider_service_media.service_id));

DROP POLICY IF EXISTS provider_service_media_admin_all ON public.provider_service_media;
CREATE POLICY provider_service_media_admin_all ON public.provider_service_media
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS provider_portfolio_public_read ON public.provider_portfolio;
CREATE POLICY provider_portfolio_public_read ON public.provider_portfolio
  FOR SELECT USING (
    EXISTS (
      SELECT 1 FROM public.provider_profiles p
      WHERE p.id = provider_portfolio.provider_id
        AND p.verification_status = 'approved'
    )
  );

DROP POLICY IF EXISTS provider_portfolio_provider_all ON public.provider_portfolio;
CREATE POLICY provider_portfolio_provider_all ON public.provider_portfolio
  FOR ALL TO authenticated
  USING (auth.uid() IN (SELECT user_id FROM public.provider_profiles WHERE id = provider_portfolio.provider_id))
  WITH CHECK (auth.uid() IN (SELECT user_id FROM public.provider_profiles WHERE id = provider_portfolio.provider_id));

DROP POLICY IF EXISTS provider_portfolio_admin_all ON public.provider_portfolio;
CREATE POLICY provider_portfolio_admin_all ON public.provider_portfolio
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS marketplace_reviews_public_read ON public.marketplace_reviews;
CREATE POLICY marketplace_reviews_public_read ON public.marketplace_reviews
  FOR SELECT USING (is_published = TRUE);

DROP POLICY IF EXISTS marketplace_reviews_admin_all ON public.marketplace_reviews;
CREATE POLICY marketplace_reviews_admin_all ON public.marketplace_reviews
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS marketplace_disputes_party_read ON public.marketplace_disputes;
CREATE POLICY marketplace_disputes_party_read ON public.marketplace_disputes
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.marketplace_bookings b
      WHERE b.id = marketplace_disputes.booking_id
        AND (
          b.traveler_id = auth.uid()
          OR auth.uid() IN (SELECT user_id FROM public.provider_profiles WHERE id = b.provider_id)
        )
    )
  );

DROP POLICY IF EXISTS marketplace_disputes_admin_all ON public.marketplace_disputes;
CREATE POLICY marketplace_disputes_admin_all ON public.marketplace_disputes
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS marketplace_payouts_provider_read ON public.marketplace_payouts;
CREATE POLICY marketplace_payouts_provider_read ON public.marketplace_payouts
  FOR SELECT TO authenticated
  USING (auth.uid() IN (SELECT user_id FROM public.provider_profiles WHERE id = marketplace_payouts.provider_id));

DROP POLICY IF EXISTS marketplace_payouts_admin_all ON public.marketplace_payouts;
CREATE POLICY marketplace_payouts_admin_all ON public.marketplace_payouts
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS marketplace_booking_participants_party_read ON public.marketplace_booking_participants;
CREATE POLICY marketplace_booking_participants_party_read ON public.marketplace_booking_participants
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.marketplace_bookings b
      WHERE b.id = marketplace_booking_participants.booking_id
        AND (
          b.traveler_id = auth.uid()
          OR auth.uid() IN (SELECT user_id FROM public.provider_profiles WHERE id = b.provider_id)
        )
    )
  );

DROP POLICY IF EXISTS marketplace_booking_participants_admin_all ON public.marketplace_booking_participants;
CREATE POLICY marketplace_booking_participants_admin_all ON public.marketplace_booking_participants
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS trip_sessions_party_read ON public.trip_sessions;
CREATE POLICY trip_sessions_party_read ON public.trip_sessions
  FOR SELECT TO authenticated
  USING (
    auth.uid() = traveler_id
    OR auth.uid() IN (SELECT user_id FROM public.provider_profiles WHERE id = trip_sessions.provider_id)
  );

DROP POLICY IF EXISTS trip_sessions_admin_all ON public.trip_sessions;
CREATE POLICY trip_sessions_admin_all ON public.trip_sessions
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());

DROP POLICY IF EXISTS saved_providers_owner_all ON public.saved_providers;
CREATE POLICY saved_providers_owner_all ON public.saved_providers
  FOR ALL TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS saved_providers_admin_all ON public.saved_providers;
CREATE POLICY saved_providers_admin_all ON public.saved_providers
  FOR ALL TO authenticated
  USING (app_private.is_admin())
  WITH CHECK (app_private.is_admin());
