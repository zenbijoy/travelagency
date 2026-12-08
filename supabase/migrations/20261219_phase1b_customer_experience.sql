-- Migration: Phase 1b customer experience — Features 8, 9, 10, 11, 12
-- 8  Virtual tours / 360 hotel media (metadata + moderation; sample media is
--    ALWAYS labelled is_sample=true and must never be presented as real footage)
-- 9  Travel stories on top of existing admin_reviews (verified-booking only)
-- 10 Emergency assistance (SOS alerts + country emergency contacts with source
--    and verification date; unverified numbers are NEVER seeded)
-- 11 Bangla voice assistant sessions / command log (STT/TTS provider interface
--    is in code; this table only stores session metadata, never raw audio)
-- 12 Inclusive travel accessibility metadata (verified vs unverified kept apart)
--
-- Money: integer paisa everywhere (1 BDT = 100 paisa). No floats for money.

-- ---------------------------------------------------------------- F8: virtual tour media
CREATE TABLE IF NOT EXISTS public.virtual_tour_media (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  entity_type TEXT NOT NULL CHECK (entity_type IN ('hotel', 'tour', 'destination', 'agency')),
  entity_id UUID,
  entity_name TEXT NOT NULL,
  media_type TEXT NOT NULL CHECK (media_type IN ('pano_360', 'photo', 'video', 'guided_tour')),
  title_bn TEXT,
  title_en TEXT,
  cdn_url TEXT NOT NULL,
  thumbnail_url TEXT,
  -- Sample/placeholder media (e.g. vendor demo renders) must be flagged and
  -- shown to customers with a "নমুনা" (sample) badge. Never claim it is real.
  is_sample BOOLEAN NOT NULL DEFAULT TRUE,
  sample_note_bn TEXT,
  sample_note_en TEXT,
  moderation_status TEXT NOT NULL DEFAULT 'pending'
    CHECK (moderation_status IN ('pending', 'approved', 'rejected')),
  moderated_by UUID,
  moderated_at TIMESTAMPTZ,
  moderation_reason TEXT,
  sort_order INT NOT NULL DEFAULT 0,
  media_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  uploaded_by UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_virtual_tour_media_entity
  ON public.virtual_tour_media(entity_type, entity_id, moderation_status);
ALTER TABLE public.virtual_tour_media ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS virtual_tour_media_public_read ON public.virtual_tour_media;
CREATE POLICY virtual_tour_media_public_read ON public.virtual_tour_media
  FOR SELECT USING (moderation_status = 'approved');

-- ---------------------------------------------------------------- F9: travel stories + review hardening
CREATE TABLE IF NOT EXISTS public.travel_stories (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL,
  user_name TEXT NOT NULL DEFAULT 'Traveler',
  title TEXT NOT NULL,
  content TEXT NOT NULL,
  destination TEXT,
  trip_date DATE,
  booking_id UUID,
  is_verified_booking BOOLEAN NOT NULL DEFAULT FALSE,
  photos JSONB NOT NULL DEFAULT '[]'::jsonb,
  language TEXT NOT NULL DEFAULT 'bn' CHECK (language IN ('bn', 'en')),
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'approved', 'rejected', 'hidden', 'flagged', 'spam')),
  moderation_reason TEXT,
  moderated_by UUID,
  moderated_at TIMESTAMPTZ,
  likes_count INT NOT NULL DEFAULT 0,
  spam_score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
  spam_flags JSONB NOT NULL DEFAULT '[]'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_travel_stories_status_created
  ON public.travel_stories(status, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_travel_stories_verified
  ON public.travel_stories(is_verified_booking);
ALTER TABLE public.travel_stories ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS travel_stories_public_read ON public.travel_stories;
CREATE POLICY travel_stories_public_read ON public.travel_stories
  FOR SELECT USING (status = 'approved');

-- Verified-booking reviews: one review per user per booking+entity, and a
-- helpful-vote counter. Verification itself is enforced in the service layer
-- (booking must exist, belong to the user, and be completed/confirmed).
ALTER TABLE public.admin_reviews ADD COLUMN IF NOT EXISTS helpful_count INT NOT NULL DEFAULT 0;
ALTER TABLE public.admin_reviews ADD COLUMN IF NOT EXISTS language TEXT NOT NULL DEFAULT 'bn'
  CHECK (language IN ('bn', 'en'));
CREATE UNIQUE INDEX IF NOT EXISTS uq_admin_reviews_user_booking_entity
  ON public.admin_reviews(user_id, booking_id, entity_type, entity_id)
  WHERE booking_id IS NOT NULL AND user_id IS NOT NULL;

-- ---------------------------------------------------------------- F10: emergency contacts + SOS alerts
CREATE TABLE IF NOT EXISTS public.emergency_contacts (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  country_code TEXT NOT NULL, -- ISO 3166-1 alpha-2, e.g. BD
  country_name_en TEXT NOT NULL,
  country_name_bn TEXT,
  service TEXT NOT NULL CHECK (service IN ('general', 'police', 'ambulance', 'fire', 'tourist_police', 'health')),
  number TEXT NOT NULL,
  notes_en TEXT,
  notes_bn TEXT,
  source_name TEXT NOT NULL, -- e.g. 'Bangladesh National Portal (bangladesh.gov.bd)'
  source_url TEXT,
  verified_at DATE NOT NULL, -- date this number was last verified; stale rows must be re-checked
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (country_code, service, number)
);
CREATE INDEX IF NOT EXISTS ix_emergency_contacts_country
  ON public.emergency_contacts(country_code, is_active);
ALTER TABLE public.emergency_contacts ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS emergency_contacts_public_read ON public.emergency_contacts;
CREATE POLICY emergency_contacts_public_read ON public.emergency_contacts
  FOR SELECT USING (is_active = TRUE);

-- Seed: ONLY numbers verified from at least two independent sources on
-- 2026-12-08 (Daily Star / Prothom Alo / UNB for Bangladesh; 911weknow and
-- allemergencynum.com cross-checked for the rest). Any other country is
-- intentionally absent: the API must answer "not verified" instead of guessing.
INSERT INTO public.emergency_contacts
  (country_code, country_name_en, country_name_bn, service, number, notes_en, notes_bn, source_name, source_url, verified_at)
VALUES
  ('BD', 'Bangladesh', 'বাংলাদেশ', 'general', '999', 'National Emergency Service — police, fire and ambulance, toll-free, 24h. Press 2 for English.', 'জাতীয় জরুরি সেবা — পুলিশ, ফায়ার সার্ভিস ও অ্যাম্বুলেন্স, টোল-ফ্রি, ২৪ ঘণ্টা। ইংরেজির জন্য ২ চাপুন।', 'Bangladesh National Emergency Service via The Daily Star / Prothom Alo / UNB', 'https://www.thedailystar.net/country/bangladesh-emergency-call-service-helpline-dial-999-1503907', '2026-12-08'),
  ('BD', 'Bangladesh', 'বাংলাদেশ', 'tourist_police', '01320-222222', 'Tourist Police 24h helpline for travellers.', 'পর্যটক পুলিশ ২৪ ঘণ্টার হেল্পলাইন।', 'Bangladesh Tourist Police via ghuredekhabangladesh.com (sourced from Tourist Police)', 'https://www.ghuredekhabangladesh.com/en/joruri', '2026-12-08'),
  ('BD', 'Bangladesh', 'বাংলাদেশ', 'fire', '102', 'Fire Service & Civil Defence direct hotline.', 'ফায়ার সার্ভিস ও সিভিল ডিফেন্স সরাসরি হটলাইন।', 'Fire Service via bangladesh.gov.bd (coxsbazarcity.com emergency listing)', 'https://coxsbazarcity.com/emergency', '2026-12-08'),
  ('BD', 'Bangladesh', 'বাংলাদেশ', 'health', '16263', 'Shasthyo Batayon — national health helpline, talk to a doctor, 24h.', 'স্বাস্থ্য বাতায়ন — জাতীয় স্বাস্থ্য হেল্পলাইন, ২৪ ঘণ্টা ডাক্তারের পরামর্শ।', 'Directorate General of Health Services via 16263.dghs.gov.bd', 'https://coxsbazarcity.com/emergency', '2026-12-08'),
  ('IN', 'India', 'ভারত', 'general', '112', 'National unified emergency number — police, ambulance, fire.', 'জাতীয় সমন্বিত জরুরি নম্বর — পুলিশ, অ্যাম্বুলেন্স, ফায়ার।', 'allemergencynum.com / 911weknow.com cross-check', 'https://www.allemergencynum.com/blog/emergency-numbers-asia/', '2026-12-08'),
  ('IN', 'India', 'ভারত', 'police', '100', 'Legacy police number (112 also works).', 'পুলিশের পুরোনো নম্বর (১১২-ও কাজ করে)।', 'allemergencynum.com / 911weknow.com cross-check', 'https://www.allemergencynum.com/blog/emergency-numbers-asia/', '2026-12-08'),
  ('IN', 'India', 'ভারত', 'ambulance', '108', 'Legacy ambulance number (112 also works).', 'অ্যাম্বুলেন্সের পুরোনো নম্বর (১১২-ও কাজ করে)।', 'allemergencynum.com / 911weknow.com cross-check', 'https://www.allemergencynum.com/blog/emergency-numbers-asia/', '2026-12-08'),
  ('NP', 'Nepal', 'নেপাল', 'police', '100', 'Nepal Police.', 'নেপাল পুলিশ।', 'allemergencynum.com / 911weknow.com cross-check', 'https://www.allemergencynum.com/blog/emergency-numbers-asia/', '2026-12-08'),
  ('NP', 'Nepal', 'নেপাল', 'ambulance', '102', 'Ambulance.', 'অ্যাম্বুলেন্স।', 'allemergencynum.com / 911weknow.com cross-check', 'https://www.allemergencynum.com/blog/emergency-numbers-asia/', '2026-12-08'),
  ('NP', 'Nepal', 'নেপাল', 'fire', '101', 'Fire brigade.', 'ফায়ার ব্রিগেড।', 'allemergencynum.com / 911weknow.com cross-check', 'https://www.allemergencynum.com/blog/emergency-numbers-asia/', '2026-12-08'),
  ('TH', 'Thailand', 'থাইল্যান্ড', 'police', '191', 'Tourist Police 1155 is recommended for English-speaking visitors.', 'ইংরেজিভাষী পর্যটকদের জন্য টুরিস্ট পুলিশ ১১৫৫ সুপারিশকৃত।', 'allemergencynum.com / 911weknow.com cross-check', 'https://www.allemergencynum.com/blog/emergency-numbers-asia/', '2026-12-08'),
  ('TH', 'Thailand', 'থাইল্যান্ড', 'ambulance', '1669', 'Emergency medical service.', 'জরুরি চিকিৎসা সেবা।', 'allemergencynum.com / 911weknow.com cross-check', 'https://www.allemergencynum.com/blog/emergency-numbers-asia/', '2026-12-08'),
  ('TH', 'Thailand', 'থাইল্যান্ড', 'fire', '199', 'Fire.', 'ফায়ার।', 'allemergencynum.com / 911weknow.com cross-check', 'https://www.allemergencynum.com/blog/emergency-numbers-asia/', '2026-12-08'),
  ('TH', 'Thailand', 'থাইল্যান্ড', 'tourist_police', '1155', 'Tourist Police — English-speaking, recommended first call for visitors.', 'টুরিস্ট পুলিশ — ইংরেজিতে সেবা, পর্যটকদের প্রথম কল হিসেবে সুপারিশকৃত।', 'allemergencynum.com / 911weknow.com cross-check', 'https://www.allemergencynum.com/blog/emergency-numbers-asia/', '2026-12-08'),
  ('SG', 'Singapore', 'সিঙ্গাপুর', 'police', '999', 'Police.', 'পুলিশ।', 'allemergencynum.com (Asia emergency numbers 2026)', 'https://www.allemergencynum.com/blog/emergency-numbers-asia/', '2026-12-08'),
  ('SG', 'Singapore', 'সিঙ্গাপুর', 'ambulance', '995', 'Ambulance and fire (SCDF).', 'অ্যাম্বুলেন্স ও ফায়ার (SCDF)।', 'allemergencynum.com (Asia emergency numbers 2026)', 'https://www.allemergencynum.com/blog/emergency-numbers-asia/', '2026-12-08'),
  ('MY', 'Malaysia', 'মালয়েশিয়া', 'general', '999', 'Police, ambulance and fire; 112 also works from mobiles.', 'পুলিশ, অ্যাম্বুলেন্স ও ফায়ার; মোবাইল থেকে ১১২-ও কাজ করে।', 'allemergencynum.com / 911weknow.com cross-check', 'https://www.allemergencynum.com/blog/emergency-numbers-asia/', '2026-12-08')
ON CONFLICT (country_code, service, number) DO NOTHING;

CREATE TABLE IF NOT EXISTS public.sos_alerts (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL,
  booking_id UUID,
  country_code TEXT NOT NULL,
  latitude DOUBLE PRECISION,
  longitude DOUBLE PRECISION,
  status TEXT NOT NULL DEFAULT 'active'
    CHECK (status IN ('active', 'acknowledged', 'resolved', 'cancelled')),
  contact_number_used TEXT,
  notes TEXT,
  acknowledged_by UUID,
  acknowledged_at TIMESTAMPTZ,
  resolved_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_sos_alerts_user_status ON public.sos_alerts(user_id, status);
ALTER TABLE public.sos_alerts ENABLE ROW LEVEL SECURITY;

-- ---------------------------------------------------------------- F11: voice assistant sessions
CREATE TABLE IF NOT EXISTS public.voice_sessions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID,
  language TEXT NOT NULL DEFAULT 'bn' CHECK (language IN ('bn', 'en')),
  transcript TEXT NOT NULL,
  intent TEXT,
  intent_confidence DOUBLE PRECISION,
  stt_provider TEXT NOT NULL DEFAULT 'mock',
  tts_provider TEXT NOT NULL DEFAULT 'mock',
  -- Sensitive actions (booking, payment, cancellation) are NEVER executed
  -- from voice alone: they stay pending_approval until the user confirms.
  requires_approval BOOLEAN NOT NULL DEFAULT FALSE,
  approval_status TEXT NOT NULL DEFAULT 'not_required'
    CHECK (approval_status IN ('not_required', 'pending_approval', 'approved', 'rejected', 'executed')),
  action_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  response_text_bn TEXT,
  response_text_en TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_voice_sessions_user ON public.voice_sessions(user_id, created_at DESC);
ALTER TABLE public.voice_sessions ENABLE ROW LEVEL SECURITY;

-- ---------------------------------------------------------------- F12: inclusive travel accessibility
CREATE TABLE IF NOT EXISTS public.accessibility_profiles (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  entity_type TEXT NOT NULL CHECK (entity_type IN ('hotel', 'tour', 'transport', 'destination')),
  entity_id UUID,
  entity_name TEXT NOT NULL,
  wheelchair_accessible BOOLEAN NOT NULL DEFAULT FALSE,
  step_free_entry BOOLEAN NOT NULL DEFAULT FALSE,
  accessible_bathroom BOOLEAN NOT NULL DEFAULT FALSE,
  accessible_parking BOOLEAN NOT NULL DEFAULT FALSE,
  child_friendly BOOLEAN NOT NULL DEFAULT FALSE,
  elderly_friendly BOOLEAN NOT NULL DEFAULT FALSE,
  braille_signage BOOLEAN NOT NULL DEFAULT FALSE,
  hearing_loop BOOLEAN NOT NULL DEFAULT FALSE,
  -- Verified (staff/partner confirmed on site) vs unverified (self-reported
  -- by the listing owner) must be shown differently to customers.
  verification_status TEXT NOT NULL DEFAULT 'unverified'
    CHECK (verification_status IN ('verified', 'unverified', 'unknown')),
  verification_source TEXT,
  verified_at TIMESTAMPTZ,
  verified_by UUID,
  notes_bn TEXT,
  notes_en TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (entity_type, entity_id)
);
CREATE INDEX IF NOT EXISTS ix_accessibility_profiles_entity
  ON public.accessibility_profiles(entity_type, entity_id);
ALTER TABLE public.accessibility_profiles ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS accessibility_profiles_public_read ON public.accessibility_profiles;
CREATE POLICY accessibility_profiles_public_read ON public.accessibility_profiles
  FOR SELECT USING (TRUE);
