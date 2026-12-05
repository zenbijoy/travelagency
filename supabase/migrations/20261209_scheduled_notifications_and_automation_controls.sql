-- ============================================================================
-- Migration: 20261209_scheduled_notifications_and_automation_controls.sql
-- Description: Adds user-configurable Timed / Scheduled Notifications,
--              Inbox Archive & Snooze columns, and Automatic Notification controls.
-- ============================================================================

BEGIN;

-- 1. Inbox archive & snooze columns on public.notifications
ALTER TABLE public.notifications
  ADD COLUMN IF NOT EXISTS archived_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS snoozed_until TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_notifications_user_active_feed
  ON public.notifications(user_id, created_at DESC)
  WHERE archived_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_notifications_snoozed_until
  ON public.notifications(snoozed_until)
  WHERE snoozed_until IS NOT NULL;

-- 2. Automatic notification toggles on public.notification_user_preferences
ALTER TABLE public.notification_user_preferences
  ADD COLUMN IF NOT EXISTS auto_trip_reminders BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS auto_checkin_reminders BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS auto_price_drop_alerts BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS auto_abandoned_search BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS auto_weather_alerts BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS auto_digest_enabled BOOLEAN NOT NULL DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS auto_reminder_offsets_minutes JSONB NOT NULL DEFAULT '[10080, 4320, 1440, 120]'::jsonb;

-- 3. User-set Timed & Recurring Notifications table
CREATE TABLE IF NOT EXISTS public.user_scheduled_notifications (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  message TEXT NOT NULL,
  reminder_type TEXT NOT NULL DEFAULT 'custom',
  category TEXT NOT NULL DEFAULT 'booking',
  schedule_type TEXT NOT NULL DEFAULT 'once' CHECK (schedule_type IN ('once', 'daily', 'weekly', 'monthly', 'custom_interval')),
  scheduled_for TIMESTAMPTZ NOT NULL,
  next_run_at TIMESTAMPTZ,
  last_run_at TIMESTAMPTZ,
  timezone TEXT NOT NULL DEFAULT 'Asia/Dhaka',
  interval_minutes INT,
  days_of_week JSONB NOT NULL DEFAULT '[]'::jsonb,
  channels TEXT[] NOT NULL DEFAULT '{"in_app","push"}',
  priority INT NOT NULL DEFAULT 7 CHECK (priority BETWEEN 1 AND 10),
  bypass_quiet_hours BOOLEAN NOT NULL DEFAULT FALSE,
  booking_id UUID,
  offset_minutes INT,
  deep_link TEXT,
  data JSONB NOT NULL DEFAULT '{}'::jsonb,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'completed', 'cancelled')),
  trigger_count INT NOT NULL DEFAULT 0,
  max_occurrences INT,
  expires_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now())
);

CREATE INDEX IF NOT EXISTS idx_user_scheduled_notifs_user_status
  ON public.user_scheduled_notifications(user_id, status, next_run_at ASC);

CREATE INDEX IF NOT EXISTS idx_user_scheduled_notifs_due
  ON public.user_scheduled_notifications(next_run_at ASC)
  WHERE status = 'active' AND next_run_at IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_user_scheduled_notifs_booking
  ON public.user_scheduled_notifications(booking_id)
  WHERE booking_id IS NOT NULL;

DROP TRIGGER IF EXISTS trg_user_scheduled_notifs_updated_at ON public.user_scheduled_notifications;
CREATE TRIGGER trg_user_scheduled_notifs_updated_at
  BEFORE UPDATE ON public.user_scheduled_notifications
  FOR EACH ROW EXECUTE FUNCTION public.trg_notification_set_updated_at();

ALTER TABLE public.user_scheduled_notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_scheduled_notifications FORCE ROW LEVEL SECURITY;
REVOKE ALL ON public.user_scheduled_notifications FROM anon, PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.user_scheduled_notifications TO authenticated;
GRANT ALL ON public.user_scheduled_notifications TO service_role;

DROP POLICY IF EXISTS user_scheduled_notifs_owner_all ON public.user_scheduled_notifications;
CREATE POLICY user_scheduled_notifs_owner_all ON public.user_scheduled_notifications
  FOR ALL TO authenticated
  USING ((SELECT auth.uid()) = user_id OR (SELECT public.is_admin()))
  WITH CHECK ((SELECT auth.uid()) = user_id OR (SELECT public.is_admin()));

COMMIT;
