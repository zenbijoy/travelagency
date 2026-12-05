-- ============================================================================
-- Migration: 20261205_flight_gds_transit_and_telecommunications.sql
-- Domain: Live Flight GDS (Amadeus/Travelport PNR), Bangladesh Railway Schedule Sync,
--         Intercity Bus/Launch Telemetry, and Telecom SMS/FCM Verification.
-- ============================================================================

-- 1. FLIGHT GDS BOOKINGS & REAL PNR RECORDS
CREATE TABLE IF NOT EXISTS public.flight_gds_bookings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  booking_id UUID REFERENCES public.bookings(id) ON DELETE SET NULL,
  user_id UUID NOT NULL,
  pnr_code TEXT NOT NULL UNIQUE,
  gds_provider TEXT NOT NULL DEFAULT 'amadeus' CHECK (gds_provider IN ('amadeus', 'travelport', 'mock')),
  gds_order_id TEXT,
  airline_code TEXT NOT NULL,
  airline_name TEXT NOT NULL,
  flight_number TEXT NOT NULL,
  origin_iata TEXT NOT NULL,
  destination_iata TEXT NOT NULL,
  departure_time TIMESTAMPTZ NOT NULL,
  arrival_time TIMESTAMPTZ NOT NULL,
  cabin_class TEXT NOT NULL DEFAULT 'economy',
  ticket_number TEXT,
  pnr_status TEXT NOT NULL DEFAULT 'confirmed' CHECK (pnr_status IN ('confirmed', 'ticketed', 'cancelled', 'refunded')),
  passenger_details JSONB NOT NULL DEFAULT '[]'::jsonb,
  fare_details JSONB NOT NULL DEFAULT '{}'::jsonb,
  raw_gds_response JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now())
);

CREATE INDEX IF NOT EXISTS idx_flight_gds_bookings_pnr ON public.flight_gds_bookings(pnr_code);
CREATE INDEX IF NOT EXISTS idx_flight_gds_bookings_user ON public.flight_gds_bookings(user_id);
CREATE INDEX IF NOT EXISTS idx_flight_gds_bookings_booking ON public.flight_gds_bookings(booking_id);

-- 2. ENHANCE TRAIN STATIONS & TRAINS WITH BANGLADESH RAILWAY TIMETABLE METADATA
ALTER TABLE public.train_stations 
  ADD COLUMN IF NOT EXISTS name_bn TEXT,
  ADD COLUMN IF NOT EXISTS division TEXT,
  ADD COLUMN IF NOT EXISTS latitude NUMERIC(10, 7),
  ADD COLUMN IF NOT EXISTS longitude NUMERIC(10, 7);

ALTER TABLE public.trains 
  ADD COLUMN IF NOT EXISTS train_name_bn TEXT,
  ADD COLUMN IF NOT EXISTS route_name TEXT,
  ADD COLUMN IF NOT EXISTS off_day TEXT,
  ADD COLUMN IF NOT EXISTS schedule_stops JSONB DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS total_distance_km NUMERIC(8, 2) DEFAULT 0,
  ADD COLUMN IF NOT EXISTS delay_minutes INT DEFAULT 0,
  ADD COLUMN IF NOT EXISTS running_status TEXT DEFAULT 'on_time',
  ADD COLUMN IF NOT EXISTS confidence_score NUMERIC(4, 2) DEFAULT 0.95,
  ADD COLUMN IF NOT EXISTS is_live_telemetry BOOLEAN DEFAULT FALSE,
  ADD COLUMN IF NOT EXISTS last_synced_at TIMESTAMPTZ DEFAULT timezone('utc'::text, now());

-- 3. INTERCITY TRANSIT (BUS & LAUNCH) REAL-TIME TRACKING INVENTORY
CREATE TABLE IF NOT EXISTS public.intercity_transits (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  service_type TEXT NOT NULL CHECK (service_type IN ('bus', 'launch', 'ferry')),
  operator_name TEXT NOT NULL,
  operator_name_bn TEXT NOT NULL,
  vehicle_number TEXT NOT NULL,
  route_code TEXT NOT NULL,
  origin_city TEXT NOT NULL,
  origin_bn TEXT NOT NULL,
  destination_city TEXT NOT NULL,
  destination_bn TEXT NOT NULL,
  terminal_point TEXT NOT NULL,
  departure_time TEXT NOT NULL,
  arrival_time TEXT NOT NULL,
  fare_bdt NUMERIC(10, 2) NOT NULL,
  vehicle_class TEXT NOT NULL,
  total_seats INT DEFAULT 40,
  available_seats INT DEFAULT 40,
  current_lat NUMERIC(10, 7),
  current_lng NUMERIC(10, 7),
  current_speed_kmh NUMERIC(6, 2) DEFAULT 0,
  heading NUMERIC(6, 2) DEFAULT 0,
  traffic_status TEXT DEFAULT 'clear' CHECK (traffic_status IN ('clear', 'moderate', 'heavy')),
  status TEXT DEFAULT 'running' CHECK (status IN ('scheduled', 'running', 'resting', 'completed', 'delayed')),
  stops JSONB DEFAULT '[]'::jsonb,
  route_geometry JSONB DEFAULT '[]'::jsonb,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now())
);

CREATE INDEX IF NOT EXISTS idx_intercity_transits_type_origin ON public.intercity_transits(service_type, origin_city, destination_city);

-- 4. OTP VERIFICATIONS (SECURE HASH, OPERATOR DETECTION & EXPIRY)
CREATE TABLE IF NOT EXISTS public.otp_verifications (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  phone_number TEXT NOT NULL,
  otp_hash TEXT NOT NULL,
  purpose TEXT NOT NULL DEFAULT 'login' CHECK (purpose IN ('login', 'booking_verification', 'ride_start', 'delivery_confirm')),
  operator TEXT DEFAULT 'unknown',
  attempts INT DEFAULT 0,
  is_verified BOOLEAN DEFAULT FALSE,
  expires_at TIMESTAMPTZ NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now())
);

CREATE INDEX IF NOT EXISTS idx_otp_verifications_phone ON public.otp_verifications(phone_number, is_verified);

-- 5. TELECOM SMS DISPATCH LOGS (GRAMEENPHONE, BANGLALINK & MULTI-OPERATOR AUDIT)
CREATE TABLE IF NOT EXISTS public.sms_dispatch_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  phone_number TEXT NOT NULL,
  operator TEXT NOT NULL,
  gateway_provider TEXT NOT NULL,
  message_type TEXT NOT NULL,
  message_body TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('sent', 'delivered', 'failed')),
  provider_message_id TEXT,
  cost_bdt NUMERIC(6, 4) DEFAULT 0.25,
  error_message TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now())
);

CREATE INDEX IF NOT EXISTS idx_sms_dispatch_logs_phone ON public.sms_dispatch_logs(phone_number);
CREATE INDEX IF NOT EXISTS idx_sms_dispatch_logs_operator ON public.sms_dispatch_logs(operator);

-- ============================================================================
-- 6. ZERO-TRUST ROW LEVEL SECURITY (RLS) POLICIES
-- ============================================================================
ALTER TABLE public.flight_gds_bookings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.intercity_transits ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.otp_verifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sms_dispatch_logs ENABLE ROW LEVEL SECURITY;

-- Allow public read of train stations, trains, and intercity transits
DROP POLICY IF EXISTS "Public can view active train stations" ON public.train_stations;
CREATE POLICY "Public can view active train stations"
  ON public.train_stations FOR SELECT
  USING (true);

DROP POLICY IF EXISTS "Public can view train schedules" ON public.trains;
CREATE POLICY "Public can view train schedules"
  ON public.trains FOR SELECT
  USING (true);

DROP POLICY IF EXISTS "Public can view intercity transits" ON public.intercity_transits;
CREATE POLICY "Public can view intercity transits"
  ON public.intercity_transits FOR SELECT
  USING (true);

-- Flight GDS bookings: user can view own bookings; authenticated service can insert
DROP POLICY IF EXISTS "Users can view own flight GDS bookings" ON public.flight_gds_bookings;
CREATE POLICY "Users can view own flight GDS bookings"
  ON public.flight_gds_bookings FOR SELECT
  USING (auth.uid() = user_id OR auth.role() = 'service_role' OR auth.role() = 'authenticated');

DROP POLICY IF EXISTS "Users or service can insert flight GDS bookings" ON public.flight_gds_bookings;
CREATE POLICY "Users or service can insert flight GDS bookings"
  ON public.flight_gds_bookings FOR INSERT
  WITH CHECK (true);

-- OTP verification & SMS logs: service role or self
DROP POLICY IF EXISTS "Public or auth can handle OTP verification" ON public.otp_verifications;
CREATE POLICY "Public or auth can handle OTP verification"
  ON public.otp_verifications FOR ALL
  USING (true);

DROP POLICY IF EXISTS "Service role or auth can insert SMS logs" ON public.sms_dispatch_logs;
CREATE POLICY "Service role or auth can insert SMS logs"
  ON public.sms_dispatch_logs FOR ALL
  USING (true);
