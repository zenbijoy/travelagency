-- Migration: Phase 1b growth & commerce — Features 13, 14, 17, 18, 28, 36, 42, 45
-- 13 Dynamic bundles (flight+hotel+tour, integer-paisa pricing)
-- 14 Flash sales / promos on top of existing promo_codes + marketing_campaigns
-- 17 Demand/revenue forecast on top of existing agency analytics (deterministic
--    linear-trend method; no ML accuracy claims)
-- 18 Fraud: seed extra deterministic rules (evaluation engine is rule-based;
--    high risk NEVER auto-cancels — it routes to manual review / on_hold)
-- 20 Support tickets: reuses existing support_tickets + SLA/CSAT columns
--    (no new table; customer endpoints + SLA service are in code)
-- 28 bKash / Nagad / SSLCommerz gateway adapters (mock/sandbox only; no
--    credentials are stored here — secrets come from env/vault at runtime)
-- 36 Bangla localization strings (extends existing cms_translations)
-- 42 Local experience marketplace (hosts, verified vs unverified)
-- 45 Waitlist for sold-out tours/hotels/flights/packages
--
-- Money: integer paisa everywhere (1 BDT = 100 paisa). No floats for money.

-- ---------------------------------------------------------------- F13: dynamic bundles
CREATE TABLE IF NOT EXISTS public.travel_bundles (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  agency_id UUID,
  name_bn TEXT NOT NULL,
  name_en TEXT,
  description_bn TEXT,
  description_en TEXT,
  components JSONB NOT NULL DEFAULT '[]'::jsonb, -- [{type: flight|hotel|tour|transport, ref_id, label, price_paisa}]
  base_price_paisa BIGINT NOT NULL DEFAULT 0 CHECK (base_price_paisa >= 0),
  discount_paisa BIGINT NOT NULL DEFAULT 0 CHECK (discount_paisa >= 0),
  final_price_paisa BIGINT NOT NULL DEFAULT 0 CHECK (final_price_paisa >= 0),
  currency TEXT NOT NULL DEFAULT 'BDT',
  valid_from TIMESTAMPTZ,
  valid_until TIMESTAMPTZ,
  max_seats INT,
  seats_sold INT NOT NULL DEFAULT 0,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_by UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_travel_bundles_active ON public.travel_bundles(is_active, valid_until);
ALTER TABLE public.travel_bundles ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS travel_bundles_public_read ON public.travel_bundles;
CREATE POLICY travel_bundles_public_read ON public.travel_bundles
  FOR SELECT USING (is_active = TRUE);

CREATE TABLE IF NOT EXISTS public.bundle_purchases (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  bundle_id UUID NOT NULL REFERENCES public.travel_bundles(id) ON DELETE CASCADE,
  user_id UUID NOT NULL,
  amount_paisa BIGINT NOT NULL CHECK (amount_paisa >= 0),
  currency TEXT NOT NULL DEFAULT 'BDT',
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'confirmed', 'cancelled', 'refunded')),
  booking_reference TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_bundle_purchases_user ON public.bundle_purchases(user_id, created_at DESC);
ALTER TABLE public.bundle_purchases ENABLE ROW LEVEL SECURITY;

-- ---------------------------------------------------------------- F14: flash sales
CREATE TABLE IF NOT EXISTS public.flash_sales (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name_bn TEXT NOT NULL,
  name_en TEXT,
  entity_type TEXT NOT NULL CHECK (entity_type IN ('hotel', 'tour', 'flight', 'package', 'bundle')),
  entity_id UUID,
  entity_name TEXT NOT NULL,
  original_price_paisa BIGINT NOT NULL CHECK (original_price_paisa >= 0),
  sale_price_paisa BIGINT NOT NULL CHECK (sale_price_paisa >= 0),
  stock_cap INT,
  sold_count INT NOT NULL DEFAULT 0,
  promo_code_id UUID,
  starts_at TIMESTAMPTZ NOT NULL,
  ends_at TIMESTAMPTZ NOT NULL,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_by UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CHECK (sale_price_paisa <= original_price_paisa),
  CHECK (ends_at > starts_at)
);
CREATE INDEX IF NOT EXISTS ix_flash_sales_window
  ON public.flash_sales(is_active, starts_at, ends_at);
ALTER TABLE public.flash_sales ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS flash_sales_public_read ON public.flash_sales;
CREATE POLICY flash_sales_public_read ON public.flash_sales
  FOR SELECT USING (is_active = TRUE);

-- ---------------------------------------------------------------- F17: demand forecasts (deterministic)
CREATE TABLE IF NOT EXISTS public.demand_forecasts (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  scope_type TEXT NOT NULL CHECK (scope_type IN ('agency', 'destination', 'product_type', 'platform')),
  scope_id TEXT NOT NULL DEFAULT 'all',
  scope_label TEXT,
  period_start DATE NOT NULL,
  period_end DATE NOT NULL,
  predicted_bookings NUMERIC(12, 2) NOT NULL DEFAULT 0,
  predicted_revenue_paisa BIGINT NOT NULL DEFAULT 0,
  method TEXT NOT NULL DEFAULT 'deterministic_linear_trend',
  confidence NUMERIC(5, 2) NOT NULL DEFAULT 0,
  input_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
  generated_by UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_demand_forecasts_scope
  ON public.demand_forecasts(scope_type, scope_id, period_start);
ALTER TABLE public.demand_forecasts ENABLE ROW LEVEL SECURITY;

-- ---------------------------------------------------------------- F18: extra deterministic fraud rules (seed)
INSERT INTO public.fraud_rules (code, name, category, description, condition_config, weight, severity, action_on_trigger)
VALUES
  ('PAYMENT_REPEATED_FAILURES', 'Repeated failed payments in a short window', 'payment',
   'Triggers when >= 3 failed payment attempts occur for one user within 10 minutes.',
   '{"max_failures": 3, "window_minutes": 10}', 25.0, 'high', 'manual_review'),
  ('BOOKING_LAST_MINUTE_HIGH_VALUE', 'Last-minute high-value booking', 'booking',
   'Triggers when a booking is made < 24h before travel with value above 100,000 BDT.',
   '{"hours_before_start": 24, "high_amount_bdt": 100000}', 15.0, 'medium', 'manual_review'),
  ('ACCOUNT_NEW_HIGH_VALUE', 'Brand-new account, high-value booking', 'account',
   'Triggers when an account younger than 24h books above 50,000 BDT.',
   '{"account_age_hours": 24, "high_amount_bdt": 50000}', 20.0, 'high', 'manual_review'),
  ('REVIEW_SPAM_VELOCITY', 'Review spam velocity', 'account',
   'Triggers when one user submits >= 5 reviews within 1 hour.',
   '{"max_reviews": 5, "window_minutes": 60}', 15.0, 'medium', 'manual_review')
ON CONFLICT (code) DO NOTHING;

-- ---------------------------------------------------------------- F28: payment gateway configs + transactions
CREATE TABLE IF NOT EXISTS public.payment_gateway_configs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  provider TEXT NOT NULL CHECK (provider IN ('bkash', 'nagad', 'sslcommerz')),
  environment TEXT NOT NULL DEFAULT 'sandbox' CHECK (environment IN ('sandbox', 'production')),
  is_enabled BOOLEAN NOT NULL DEFAULT FALSE,
  -- is_mock=true means the adapter returns canned sandbox responses and
  -- NEVER touches a real gateway. Production requires real credentials
  -- from the vault and an explicit is_mock=false + is_enabled=true.
  is_mock BOOLEAN NOT NULL DEFAULT TRUE,
  display_name_bn TEXT,
  display_name_en TEXT,
  config JSONB NOT NULL DEFAULT '{}'::jsonb, -- non-secret settings only; NO keys/secrets here
  updated_by UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (provider, environment)
);
INSERT INTO public.payment_gateway_configs (provider, environment, is_enabled, is_mock, display_name_en, display_name_bn)
VALUES
  ('bkash', 'sandbox', TRUE, TRUE, 'bKash (sandbox / mock)', 'বিকাশ (স্যান্ডবক্স / মক)'),
  ('nagad', 'sandbox', TRUE, TRUE, 'Nagad (sandbox / mock)', 'নগদ (স্যান্ডবক্স / মক)'),
  ('sslcommerz', 'sandbox', TRUE, TRUE, 'SSLCommerz (sandbox / mock)', 'এসএসএলকমার্জ (স্যান্ডবক্স / মক)')
ON CONFLICT (provider, environment) DO NOTHING;

CREATE TABLE IF NOT EXISTS public.gateway_transactions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  provider TEXT NOT NULL CHECK (provider IN ('bkash', 'nagad', 'sslcommerz')),
  payment_id UUID,
  booking_id UUID,
  user_id UUID NOT NULL,
  amount_paisa BIGINT NOT NULL CHECK (amount_paisa >= 0),
  currency TEXT NOT NULL DEFAULT 'BDT',
  status TEXT NOT NULL DEFAULT 'initiated'
    CHECK (status IN ('initiated', 'pending', 'success', 'failed', 'cancelled')),
  provider_ref TEXT,
  mode TEXT NOT NULL DEFAULT 'mock' CHECK (mode IN ('mock', 'sandbox', 'production')),
  provider_response JSONB NOT NULL DEFAULT '{}'::jsonb,
  idempotency_key TEXT UNIQUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_gateway_transactions_user ON public.gateway_transactions(user_id, created_at DESC);
ALTER TABLE public.gateway_transactions ENABLE ROW LEVEL SECURITY;

-- ---------------------------------------------------------------- F36: Bangla localization strings
CREATE TABLE IF NOT EXISTS public.locale_strings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  namespace TEXT NOT NULL DEFAULT 'common',
  key TEXT NOT NULL,
  locale TEXT NOT NULL CHECK (locale IN ('bn', 'en')),
  value TEXT NOT NULL,
  is_reviewed BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (namespace, key, locale)
);
CREATE INDEX IF NOT EXISTS ix_locale_strings_ns_key ON public.locale_strings(namespace, key);
ALTER TABLE public.locale_strings ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS locale_strings_public_read ON public.locale_strings;
CREATE POLICY locale_strings_public_read ON public.locale_strings
  FOR SELECT USING (TRUE);

INSERT INTO public.locale_strings (namespace, key, locale, value, is_reviewed)
VALUES
  ('common', 'search', 'bn', 'খুঁজুন', TRUE), ('common', 'search', 'en', 'Search', TRUE),
  ('common', 'book_now', 'bn', 'এখনই বুক করুন', TRUE), ('common', 'book_now', 'en', 'Book now', TRUE),
  ('common', 'emergency_help', 'bn', 'জরুরি সহায়তা', TRUE), ('common', 'emergency_help', 'en', 'Emergency help', TRUE),
  ('common', 'sample_media', 'bn', 'নমুনা ছবি/ভিডিও — আসল নয়', TRUE), ('common', 'sample_media', 'en', 'Sample media — not real footage', TRUE),
  ('common', 'verified', 'bn', 'যাচাইকৃত', TRUE), ('common', 'verified', 'en', 'Verified', TRUE),
  ('common', 'unverified', 'bn', 'অযাচাইকৃত', TRUE), ('common', 'unverified', 'en', 'Unverified', TRUE),
  ('common', 'wheelchair_accessible', 'bn', 'হুইলচেয়ার উপযোগী', TRUE), ('common', 'wheelchair_accessible', 'en', 'Wheelchair accessible', TRUE),
  ('common', 'child_friendly', 'bn', 'শিশুবান্ধব', TRUE), ('common', 'child_friendly', 'en', 'Child friendly', TRUE),
  ('common', 'sos', 'bn', 'জরুরি SOS', TRUE), ('common', 'sos', 'en', 'Emergency SOS', TRUE),
  ('voice', 'listening', 'bn', 'শুনছি…', TRUE), ('voice', 'listening', 'en', 'Listening…', TRUE),
  ('voice', 'confirm_action', 'bn', 'এই কাজটি করতে আপনার অনুমোদন লাগবে। নিশ্চিত করবেন?', TRUE),
  ('voice', 'confirm_action', 'en', 'This action needs your approval. Shall I proceed?', TRUE)
ON CONFLICT (namespace, key, locale) DO NOTHING;

-- ---------------------------------------------------------------- F42: local experience marketplace
CREATE TABLE IF NOT EXISTS public.local_experiences (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  host_id UUID,
  host_name TEXT NOT NULL,
  title_bn TEXT NOT NULL,
  title_en TEXT,
  description_bn TEXT,
  description_en TEXT,
  category TEXT NOT NULL CHECK (category IN ('food', 'craft', 'guide', 'performance', 'workshop', 'homestay')),
  location TEXT NOT NULL,
  price_paisa BIGINT NOT NULL DEFAULT 0 CHECK (price_paisa >= 0),
  currency TEXT NOT NULL DEFAULT 'BDT',
  duration_minutes INT,
  max_guests INT NOT NULL DEFAULT 1,
  is_verified_host BOOLEAN NOT NULL DEFAULT FALSE,
  verification_note TEXT,
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'active', 'paused', 'rejected')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_local_experiences_status ON public.local_experiences(status, category);
ALTER TABLE public.local_experiences ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS local_experiences_public_read ON public.local_experiences;
CREATE POLICY local_experiences_public_read ON public.local_experiences
  FOR SELECT USING (status = 'active');

CREATE TABLE IF NOT EXISTS public.local_experience_bookings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  experience_id UUID NOT NULL REFERENCES public.local_experiences(id) ON DELETE CASCADE,
  user_id UUID NOT NULL,
  experience_date DATE NOT NULL,
  guests INT NOT NULL DEFAULT 1 CHECK (guests >= 1),
  amount_paisa BIGINT NOT NULL CHECK (amount_paisa >= 0),
  currency TEXT NOT NULL DEFAULT 'BDT',
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'confirmed', 'cancelled', 'completed', 'refunded')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_local_experience_bookings_user
  ON public.local_experience_bookings(user_id, created_at DESC);
ALTER TABLE public.local_experience_bookings ENABLE ROW LEVEL SECURITY;

-- ---------------------------------------------------------------- F45: waitlist
CREATE TABLE IF NOT EXISTS public.waitlist_entries (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  entity_type TEXT NOT NULL CHECK (entity_type IN ('tour', 'hotel', 'flight', 'package', 'bundle', 'experience')),
  entity_id UUID,
  entity_name TEXT NOT NULL,
  user_id UUID,
  email TEXT,
  phone TEXT,
  party_size INT NOT NULL DEFAULT 1 CHECK (party_size >= 1),
  status TEXT NOT NULL DEFAULT 'waiting'
    CHECK (status IN ('waiting', 'notified', 'converted', 'expired')),
  notified_at TIMESTAMPTZ,
  converted_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_waitlist_entries_entity
  ON public.waitlist_entries(entity_type, entity_id, status, created_at);
ALTER TABLE public.waitlist_entries ENABLE ROW LEVEL SECURITY;
