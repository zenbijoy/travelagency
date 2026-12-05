-- Migration: 20261128_hotel_channel_manager_dynamic_pricing.sql
-- Description: Multi-channel inventory synchronization (Booking.com, Airbnb, ShopnoJatra),
-- double-booking protection locks, and AI Dynamic Pricing engine with festival/holiday surge logic.

BEGIN;

-- 1. Extend hotel_ota_connections provider constraint if needed
ALTER TABLE IF EXISTS public.hotel_ota_connections 
  DROP CONSTRAINT IF EXISTS hotel_ota_connections_provider_check;

ALTER TABLE IF EXISTS public.hotel_ota_connections
  ADD CONSTRAINT hotel_ota_connections_provider_check 
  CHECK (provider IN ('booking_com', 'airbnb', 'shopnojatra', 'agoda', 'expedia', 'ical', 'other'));

ALTER TABLE IF EXISTS public.hotel_ota_connections
  ADD COLUMN IF NOT EXISTS auto_sync_enabled BOOLEAN NOT NULL DEFAULT true,
  ADD COLUMN IF NOT EXISTS sync_interval_minutes INTEGER NOT NULL DEFAULT 5,
  ADD COLUMN IF NOT EXISTS sync_direction TEXT NOT NULL DEFAULT 'two_way' CHECK (sync_direction IN ('two_way', 'push_only', 'pull_only'));

-- 2. Channel Mappings (Mapping physical rooms & room types to OTA listings)
CREATE TABLE IF NOT EXISTS public.hotel_channel_mappings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  hotel_id UUID NOT NULL REFERENCES public.hotels(id) ON DELETE CASCADE,
  connection_id UUID NOT NULL REFERENCES public.hotel_ota_connections(id) ON DELETE CASCADE,
  room_unit_id UUID REFERENCES public.hotel_room_units(id) ON DELETE CASCADE,
  room_type_id UUID REFERENCES public.hotel_rooms(id) ON DELETE CASCADE,
  channel_room_id TEXT NOT NULL,
  channel_room_name TEXT,
  channel_rate_code TEXT DEFAULT 'STANDARD',
  price_multiplier NUMERIC(5, 3) NOT NULL DEFAULT 1.000 CHECK (price_multiplier >= 0.500 AND price_multiplier <= 2.500),
  is_synced BOOLEAN NOT NULL DEFAULT true,
  last_synced_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
  UNIQUE (connection_id, channel_room_id)
);

-- 3. Double Booking Real-Time Prevention Locks (Cross-OTA Instant Atomic Inventory Locks)
CREATE TABLE IF NOT EXISTS public.hotel_double_booking_locks (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  hotel_id UUID NOT NULL REFERENCES public.hotels(id) ON DELETE CASCADE,
  room_unit_id UUID NOT NULL REFERENCES public.hotel_room_units(id) ON DELETE CASCADE,
  check_in_date DATE NOT NULL,
  check_out_date DATE NOT NULL,
  locked_by_channel TEXT NOT NULL CHECK (locked_by_channel IN ('booking_com', 'airbnb', 'shopnojatra', 'agoda', 'expedia', 'direct_frontdesk', 'other')),
  external_booking_ref TEXT NOT NULL,
  guest_name TEXT,
  guest_contact TEXT,
  total_amount_bdt NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
  lock_status TEXT NOT NULL DEFAULT 'active' CHECK (lock_status IN ('active', 'released', 'cancelled')),
  instant_broadcast_status JSONB NOT NULL DEFAULT '{"booking_com": "pending", "airbnb": "pending", "shopnojatra": "pending"}'::jsonb,
  locked_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
  released_at TIMESTAMPTZ,
  notes TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now())
);

CREATE INDEX IF NOT EXISTS idx_double_booking_locks_lookup 
  ON public.hotel_double_booking_locks(room_unit_id, check_in_date, check_out_date, lock_status);

-- 4. AI Dynamic Pricing Rules (Festivals, High Season, Occupancy Surge)
CREATE TABLE IF NOT EXISTS public.hotel_ai_pricing_rules (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  hotel_id UUID NOT NULL REFERENCES public.hotels(id) ON DELETE CASCADE,
  room_type_id UUID REFERENCES public.hotel_rooms(id) ON DELETE CASCADE,
  rule_name TEXT NOT NULL,
  rule_category TEXT NOT NULL CHECK (rule_category IN (
    'eid_holiday', 'puja_holiday', 'pohela_boishakh', 'long_weekend', 
    'occupancy_demand', 'seasonal', 'last_minute', 'custom'
  )),
  multiplier NUMERIC(5, 3) NOT NULL DEFAULT 1.150 CHECK (multiplier >= 0.500 AND multiplier <= 3.000),
  flat_adjustment_bdt NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
  min_price_floor_bdt NUMERIC(10, 2),
  max_price_ceiling_bdt NUMERIC(10, 2),
  occupancy_trigger_pct NUMERIC(5, 2),
  start_date DATE,
  end_date DATE,
  days_of_week JSONB DEFAULT '[]'::jsonb,
  auto_apply BOOLEAN NOT NULL DEFAULT true,
  auto_sync_channels BOOLEAN NOT NULL DEFAULT true,
  is_active BOOLEAN NOT NULL DEFAULT true,
  ai_reasoning_bn TEXT,
  ai_reasoning_en TEXT,
  projected_revenue_lift_pct NUMERIC(5, 2) DEFAULT 0.00,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now())
);

-- 5. Dynamic Pricing Execution Logs
CREATE TABLE IF NOT EXISTS public.hotel_dynamic_pricing_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  hotel_id UUID NOT NULL REFERENCES public.hotels(id) ON DELETE CASCADE,
  room_type_id UUID REFERENCES public.hotel_rooms(id) ON DELETE CASCADE,
  room_unit_id UUID REFERENCES public.hotel_room_units(id) ON DELETE SET NULL,
  stay_date DATE NOT NULL,
  base_price_bdt NUMERIC(10, 2) NOT NULL,
  calculated_price_bdt NUMERIC(10, 2) NOT NULL,
  applied_multiplier NUMERIC(5, 3) NOT NULL,
  trigger_event TEXT NOT NULL,
  broadcast_channels JSONB DEFAULT '["booking_com", "airbnb", "shopnojatra"]'::jsonb,
  extra_revenue_projected_bdt NUMERIC(10, 2) DEFAULT 0.00,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now())
);

-- 6. iCal Feeds (Bi-directional iCalendar subscription URLs for Airbnb and Booking.com)
CREATE TABLE IF NOT EXISTS public.hotel_ical_feeds (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  hotel_id UUID NOT NULL REFERENCES public.hotels(id) ON DELETE CASCADE,
  room_unit_id UUID REFERENCES public.hotel_room_units(id) ON DELETE CASCADE,
  feed_token TEXT UNIQUE NOT NULL,
  feed_direction TEXT NOT NULL CHECK (feed_direction IN ('export', 'import')),
  channel_name TEXT NOT NULL CHECK (channel_name IN ('booking_com', 'airbnb', 'shopnojatra', 'generic')),
  remote_url TEXT,
  last_polled_at TIMESTAMPTZ,
  last_sync_status TEXT DEFAULT 'ok',
  sync_error_message TEXT,
  is_active BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now())
);

-- 7. Configurable Festival & Holiday Calendar (Database-driven, zero hardcoding)
CREATE TABLE IF NOT EXISTS public.hotel_holiday_events (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  hotel_id UUID REFERENCES public.hotels(id) ON DELETE CASCADE,
  name_bn TEXT NOT NULL,
  name_en TEXT NOT NULL,
  category TEXT NOT NULL CHECK (category IN ('eid_holiday', 'puja_holiday', 'pohela_boishakh', 'national_holiday', 'seasonal', 'local_festival', 'custom')),
  start_date DATE NOT NULL,
  end_date DATE NOT NULL,
  default_multiplier NUMERIC(5, 3) NOT NULL DEFAULT 1.300 CHECK (default_multiplier >= 0.500 AND default_multiplier <= 3.000),
  description_bn TEXT,
  description_en TEXT,
  is_active BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now())
);

-- RLS & Permissions
ALTER TABLE public.hotel_channel_mappings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.hotel_double_booking_locks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.hotel_ai_pricing_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.hotel_dynamic_pricing_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.hotel_ical_feeds ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.hotel_holiday_events ENABLE ROW LEVEL SECURITY;

GRANT SELECT, INSERT, UPDATE, DELETE ON public.hotel_channel_mappings TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.hotel_double_booking_locks TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.hotel_ai_pricing_rules TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.hotel_dynamic_pricing_logs TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.hotel_ical_feeds TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.hotel_holiday_events TO authenticated;

COMMIT;
