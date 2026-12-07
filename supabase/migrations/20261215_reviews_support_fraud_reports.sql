-- Migration: Reviews, Support Center (12 categories + SLA + CSAT), Fraud Risk Engine, Scheduled Reports

CREATE TABLE IF NOT EXISTS public.admin_reviews (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  entity_type TEXT NOT NULL CHECK (entity_type IN ('flight', 'hotel', 'tour', 'guide', 'vehicle', 'agency', 'destination')),
  entity_id UUID,
  entity_name TEXT NOT NULL,
  user_id UUID,
  user_name TEXT NOT NULL DEFAULT 'Traveler',
  user_email TEXT,
  booking_id UUID,
  is_verified_booking BOOLEAN NOT NULL DEFAULT FALSE,
  rating INT NOT NULL CHECK (rating >= 1 AND rating <= 5),
  title TEXT,
  content TEXT NOT NULL,
  photos JSONB NOT NULL DEFAULT '[]'::jsonb,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected', 'hidden', 'flagged', 'spam')),
  moderation_reason TEXT,
  moderated_by UUID,
  moderated_at TIMESTAMPTZ,
  admin_reply TEXT,
  replied_by UUID,
  replied_at TIMESTAMPTZ,
  sentiment_score DOUBLE PRECISION NOT NULL DEFAULT 50.0,
  sentiment_label TEXT NOT NULL DEFAULT 'neutral',
  spam_score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
  is_spam BOOLEAN NOT NULL DEFAULT FALSE,
  spam_flags JSONB NOT NULL DEFAULT '[]'::jsonb,
  vibe_dimensions JSONB NOT NULL DEFAULT '{}'::jsonb,
  vibe_tags JSONB NOT NULL DEFAULT '[]'::jsonb,
  source_table TEXT,
  source_record_id UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_admin_reviews_entity_type_status ON public.admin_reviews(entity_type, status);
CREATE INDEX IF NOT EXISTS ix_admin_reviews_verified ON public.admin_reviews(is_verified_booking);

ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS user_name TEXT NOT NULL DEFAULT 'Customer';
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS user_email TEXT;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS description TEXT;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS assigned_to_name TEXT;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS assigned_team TEXT;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS escalation_level INT NOT NULL DEFAULT 0;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS escalated_reason TEXT;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS merged_into_ticket_id UUID;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS forwarded_to TEXT;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS sla_first_response_due_at TIMESTAMPTZ;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS sla_resolution_due_at TIMESTAMPTZ;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS first_responded_at TIMESTAMPTZ;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS sla_breached BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS sla_breached_at TIMESTAMPTZ;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS csat_sent BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS csat_sent_at TIMESTAMPTZ;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS csat_score INT;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS csat_comment TEXT;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS csat_submitted_at TIMESTAMPTZ;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS tags JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS ticket_metadata JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE public.support_tickets ADD COLUMN IF NOT EXISTS closed_at TIMESTAMPTZ;

ALTER TABLE public.ticket_messages ADD COLUMN IF NOT EXISTS sender_name TEXT NOT NULL DEFAULT 'Support Agent';
ALTER TABLE public.ticket_messages ADD COLUMN IF NOT EXISTS is_internal BOOLEAN NOT NULL DEFAULT FALSE;

CREATE TABLE IF NOT EXISTS public.fraud_rules (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  category TEXT NOT NULL CHECK (category IN ('booking', 'payment', 'account', 'agency')),
  description TEXT,
  condition_config JSONB NOT NULL DEFAULT '{}'::jsonb,
  weight DOUBLE PRECISION NOT NULL DEFAULT 15.0,
  severity TEXT NOT NULL DEFAULT 'medium' CHECK (severity IN ('low', 'medium', 'high', 'critical')),
  action_on_trigger TEXT NOT NULL DEFAULT 'manual_review',
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_by UUID,
  updated_by UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.fraud_cases (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  case_number TEXT NOT NULL UNIQUE,
  entity_type TEXT NOT NULL,
  entity_id UUID NOT NULL,
  user_id UUID,
  booking_id UUID,
  payment_id UUID,
  agency_id UUID,
  risk_score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
  risk_level TEXT NOT NULL DEFAULT 'medium' CHECK (risk_level IN ('low', 'medium', 'high', 'critical')),
  status TEXT NOT NULL DEFAULT 'on_hold' CHECK (status IN ('open', 'on_hold', 'under_investigation', 'approved', 'rejected', 'payment_blocked', 'account_suspended', 'escalated', 'resolved')),
  summary TEXT NOT NULL,
  score_breakdown JSONB NOT NULL DEFAULT '{}'::jsonb,
  assigned_to UUID,
  escalation_level INT NOT NULL DEFAULT 0,
  resolution_notes TEXT,
  decided_by UUID,
  decided_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE public.fraud_detection_logs ADD COLUMN IF NOT EXISTS user_id UUID;
ALTER TABLE public.fraud_detection_logs ADD COLUMN IF NOT EXISTS booking_id UUID;
ALTER TABLE public.fraud_detection_logs ADD COLUMN IF NOT EXISTS payment_id UUID;
ALTER TABLE public.fraud_detection_logs ADD COLUMN IF NOT EXISTS agency_id UUID;
ALTER TABLE public.fraud_detection_logs ADD COLUMN IF NOT EXISTS risk_level TEXT NOT NULL DEFAULT 'low';
ALTER TABLE public.fraud_detection_logs ADD COLUMN IF NOT EXISTS booking_risk_score DOUBLE PRECISION NOT NULL DEFAULT 0.0;
ALTER TABLE public.fraud_detection_logs ADD COLUMN IF NOT EXISTS payment_risk_score DOUBLE PRECISION NOT NULL DEFAULT 0.0;
ALTER TABLE public.fraud_detection_logs ADD COLUMN IF NOT EXISTS account_agency_risk_score DOUBLE PRECISION NOT NULL DEFAULT 0.0;
ALTER TABLE public.fraud_detection_logs ADD COLUMN IF NOT EXISTS ip_address TEXT;
ALTER TABLE public.fraud_detection_logs ADD COLUMN IF NOT EXISTS device_fingerprint TEXT;

ALTER TABLE public.suspicious_activities ADD COLUMN IF NOT EXISTS agency_id UUID;
ALTER TABLE public.suspicious_activities ADD COLUMN IF NOT EXISTS entity_type TEXT;
ALTER TABLE public.suspicious_activities ADD COLUMN IF NOT EXISTS entity_id UUID;
ALTER TABLE public.suspicious_activities ADD COLUMN IF NOT EXISTS location TEXT;
ALTER TABLE public.suspicious_activities ADD COLUMN IF NOT EXISTS device_id TEXT;
ALTER TABLE public.suspicious_activities ADD COLUMN IF NOT EXISTS risk_score DOUBLE PRECISION NOT NULL DEFAULT 0.0;
ALTER TABLE public.suspicious_activities ADD COLUMN IF NOT EXISTS indicators JSONB NOT NULL DEFAULT '[]'::jsonb;

CREATE TABLE IF NOT EXISTS public.scheduled_reports (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  report_type TEXT NOT NULL,
  export_format TEXT NOT NULL DEFAULT 'csv',
  frequency TEXT NOT NULL DEFAULT 'weekly',
  recipients JSONB NOT NULL DEFAULT '[]'::jsonb,
  config JSONB NOT NULL DEFAULT '{}'::jsonb,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  last_run_at TIMESTAMPTZ,
  next_run_at TIMESTAMPTZ,
  last_status TEXT,
  created_by UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.report_export_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  report_name TEXT NOT NULL,
  report_type TEXT NOT NULL,
  export_format TEXT NOT NULL,
  row_count INT NOT NULL DEFAULT 0,
  config JSONB NOT NULL DEFAULT '{}'::jsonb,
  generated_by UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
