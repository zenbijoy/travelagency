-- Migration: 20261206_harden_channel_manager_and_telecom_rls.sql
-- Description: Adds property-scoped RLS policies for Hotel Channel Manager & AI Dynamic Pricing tables
--              and tightens OTP/SMS dispatch tables to service_role only.

BEGIN;

-- 1. Hotel Channel Manager & AI Dynamic Pricing tables: scope to active hotel_staff or active admin_users
DO $$
DECLARE
  tbl TEXT;
BEGIN
  FOREACH tbl IN ARRAY ARRAY[
    'hotel_channel_mappings',
    'hotel_double_booking_locks',
    'hotel_ai_pricing_rules',
    'hotel_dynamic_pricing_logs',
    'hotel_ical_feeds',
    'hotel_holiday_events'
  ]
  LOOP
    EXECUTE format('DROP POLICY IF EXISTS "%s_staff_access" ON public.%I;', tbl, tbl);
    EXECUTE format($pol$
      CREATE POLICY "%s_staff_access"
      ON public.%I
      FOR ALL
      TO authenticated
      USING (
        EXISTS (
          SELECT 1 FROM public.hotel_staff hs
          WHERE hs.hotel_id = %I.hotel_id
            AND hs.user_id = auth.uid()
            AND hs.status = 'active'
        )
        OR EXISTS (
          SELECT 1 FROM public.admin_users au
          WHERE au.user_id = auth.uid()
            AND au.status = 'active'
        )
      )
      WITH CHECK (
        EXISTS (
          SELECT 1 FROM public.hotel_staff hs
          WHERE hs.hotel_id = %I.hotel_id
            AND hs.user_id = auth.uid()
            AND hs.status = 'active'
        )
        OR EXISTS (
          SELECT 1 FROM public.admin_users au
          WHERE au.user_id = auth.uid()
            AND au.status = 'active'
        )
      );
    $pol$, tbl, tbl, tbl, tbl);
  END LOOP;
END $$;

-- 2. Tighten OTP & SMS dispatch logs: server-side service_role only (remove permissive USING (true))
DROP POLICY IF EXISTS "Public or auth can handle OTP verification" ON public.otp_verifications;
CREATE POLICY "Service role manages OTP verifications"
  ON public.otp_verifications
  FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);

DROP POLICY IF EXISTS "Service role or auth can insert SMS logs" ON public.sms_dispatch_logs;
CREATE POLICY "Service role manages SMS dispatch logs"
  ON public.sms_dispatch_logs
  FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);

COMMIT;
