-- Day 9 & 10: Enriched Tour Packages + Fleet Vehicle & Driver Operations Schema

-- 1. Tours Core Table
CREATE TABLE IF NOT EXISTS public.tours (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL DEFAULT 'adventure',
    destination TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT 'Bangladesh',
    duration_days INTEGER NOT NULL DEFAULT 1,
    duration_nights INTEGER NOT NULL DEFAULT 0,
    base_price_bdt NUMERIC(12, 2) NOT NULL DEFAULT 0,
    currency TEXT NOT NULL DEFAULT 'BDT',
    difficulty TEXT NOT NULL DEFAULT 'moderate',
    min_group_size INTEGER NOT NULL DEFAULT 1,
    max_group_size INTEGER NOT NULL DEFAULT 20,
    status TEXT NOT NULL DEFAULT 'draft',
    is_published BOOLEAN NOT NULL DEFAULT false,
    featured_image_url TEXT,
    gallery_urls JSONB NOT NULL DEFAULT '[]'::jsonb,
    map_waypoints JSONB NOT NULL DEFAULT '[]'::jsonb,
    meeting_point TEXT,
    cancellation_policy TEXT,
    highlights JSONB NOT NULL DEFAULT '[]'::jsonb,
    description TEXT,
    created_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_tours_destination ON public.tours (destination);
CREATE INDEX IF NOT EXISTS ix_tours_status ON public.tours (status);

-- 2. Tour Day-by-Day Itinerary
CREATE TABLE IF NOT EXISTS public.tour_itinerary_days (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tour_id UUID NOT NULL REFERENCES public.tours(id) ON DELETE CASCADE,
    day_number INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    activities JSONB NOT NULL DEFAULT '[]'::jsonb,
    meals JSONB NOT NULL DEFAULT '[]'::jsonb,
    accommodation TEXT,
    transport_mode TEXT,
    location_name TEXT,
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    gallery_urls JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tour_id, day_number)
);

CREATE INDEX IF NOT EXISTS ix_tour_itinerary_days_tour_id ON public.tour_itinerary_days (tour_id);

-- 3. Tour Departures (Capacity, Booked Seats, Waitlist)
CREATE TABLE IF NOT EXISTS public.tour_departures (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tour_id UUID NOT NULL REFERENCES public.tours(id) ON DELETE CASCADE,
    departure_date DATE NOT NULL,
    return_date DATE,
    seat_capacity INTEGER NOT NULL DEFAULT 20,
    booked_seats INTEGER NOT NULL DEFAULT 0,
    waitlist_count INTEGER NOT NULL DEFAULT 0,
    price_override_bdt NUMERIC(12, 2),
    status TEXT NOT NULL DEFAULT 'scheduled',
    guide_id UUID,
    vehicle_id UUID,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_tour_departures_tour_date ON public.tour_departures (tour_id, departure_date);

-- 4. Tour Pricing Tiers
CREATE TABLE IF NOT EXISTS public.tour_pricing_tiers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tour_id UUID NOT NULL REFERENCES public.tours(id) ON DELETE CASCADE,
    tier_type TEXT NOT NULL,
    label TEXT NOT NULL,
    price_bdt NUMERIC(12, 2) NOT NULL DEFAULT 0,
    min_pax INTEGER NOT NULL DEFAULT 1,
    max_pax INTEGER,
    season_name TEXT,
    valid_from DATE,
    valid_until DATE,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_tour_pricing_tiers_tour_id ON public.tour_pricing_tiers (tour_id);

-- 5. Tour Inclusions & Exclusions
CREATE TABLE IF NOT EXISTS public.tour_inclusions_exclusions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tour_id UUID NOT NULL REFERENCES public.tours(id) ON DELETE CASCADE,
    item_type TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'general',
    title TEXT NOT NULL,
    description TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_tour_inc_exc_tour_id ON public.tour_inclusions_exclusions (tour_id);

-- 6. Fleet Drivers
CREATE TABLE IF NOT EXISTS public.fleet_drivers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT,
    nid_number TEXT,
    license_number TEXT NOT NULL UNIQUE,
    license_class TEXT NOT NULL DEFAULT 'Professional Medium',
    license_expiry DATE NOT NULL,
    emergency_contact TEXT,
    home_city TEXT NOT NULL DEFAULT 'Dhaka',
    status TEXT NOT NULL DEFAULT 'active',
    rating NUMERIC(3, 2) NOT NULL DEFAULT 5.00,
    total_trips INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 7. Fleet Vehicles
CREATE TABLE IF NOT EXISTS public.fleet_vehicles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    driver_id UUID REFERENCES public.fleet_drivers(id) ON DELETE SET NULL,
    vehicle_type TEXT NOT NULL,
    make_model TEXT NOT NULL,
    registration_number TEXT NOT NULL UNIQUE,
    plate_number TEXT NOT NULL UNIQUE,
    year INTEGER NOT NULL DEFAULT 2024,
    color TEXT,
    seat_capacity INTEGER NOT NULL DEFAULT 4,
    luggage_capacity INTEGER NOT NULL DEFAULT 2,
    fuel_type TEXT NOT NULL DEFAULT 'octane',
    ac_available BOOLEAN NOT NULL DEFAULT true,
    base_daily_rate_bdt NUMERIC(10, 2) NOT NULL DEFAULT 3500.00,
    base_per_km_bdt NUMERIC(8, 2) NOT NULL DEFAULT 25.00,
    home_hub TEXT NOT NULL DEFAULT 'Dhaka',
    status TEXT NOT NULL DEFAULT 'available',
    current_lat DOUBLE PRECISION,
    current_lng DOUBLE PRECISION,
    current_speed_kmh DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    heading DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    last_ping_at TIMESTAMPTZ,
    sos_active BOOLEAN NOT NULL DEFAULT false,
    geofence_alert BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_fleet_vehicles_type_status ON public.fleet_vehicles (vehicle_type, status);

-- 8. Vehicle Compliance Documents
CREATE TABLE IF NOT EXISTS public.vehicle_documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    vehicle_id UUID NOT NULL REFERENCES public.fleet_vehicles(id) ON DELETE CASCADE,
    document_type TEXT NOT NULL,
    document_number TEXT NOT NULL,
    issued_date DATE,
    expiry_date DATE NOT NULL,
    file_url TEXT,
    verification_status TEXT NOT NULL DEFAULT 'pending',
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_vehicle_documents_vehicle_id ON public.vehicle_documents (vehicle_id);

-- 9. Vehicle Availability Slots
CREATE TABLE IF NOT EXISTS public.vehicle_availability_slots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    vehicle_id UUID NOT NULL REFERENCES public.fleet_vehicles(id) ON DELETE CASCADE,
    start_at TIMESTAMPTZ NOT NULL,
    end_at TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL DEFAULT 'blocked',
    booking_id UUID,
    reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_vehicle_availability_vehicle_id ON public.vehicle_availability_slots (vehicle_id, start_at, end_at);

-- 10. Vehicle Bookings (Airport / City / Intercity / Rental)
CREATE TABLE IF NOT EXISTS public.vehicle_bookings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_reference TEXT NOT NULL UNIQUE,
    vehicle_id UUID NOT NULL REFERENCES public.fleet_vehicles(id) ON DELETE CASCADE,
    driver_id UUID REFERENCES public.fleet_drivers(id) ON DELETE SET NULL,
    service_mode TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    customer_phone TEXT NOT NULL,
    pickup_location TEXT NOT NULL,
    dropoff_location TEXT,
    pickup_lat DOUBLE PRECISION,
    pickup_lng DOUBLE PRECISION,
    dropoff_lat DOUBLE PRECISION,
    dropoff_lng DOUBLE PRECISION,
    pickup_at TIMESTAMPTZ NOT NULL,
    return_at TIMESTAMPTZ NOT NULL,
    total_fare_bdt NUMERIC(12, 2) NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_vehicle_bookings_vehicle_id ON public.vehicle_bookings (vehicle_id, pickup_at, return_at);

-- 11. Vehicle Pricing Matrix
CREATE TABLE IF NOT EXISTS public.vehicle_pricing_rules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    vehicle_type TEXT NOT NULL,
    service_mode TEXT NOT NULL,
    base_fare_bdt NUMERIC(10, 2) NOT NULL DEFAULT 500.00,
    per_km_bdt NUMERIC(8, 2) NOT NULL DEFAULT 25.00,
    per_hour_bdt NUMERIC(8, 2) NOT NULL DEFAULT 300.00,
    daily_rate_bdt NUMERIC(10, 2) NOT NULL DEFAULT 3500.00,
    airport_surcharge_bdt NUMERIC(8, 2) NOT NULL DEFAULT 250.00,
    night_multiplier NUMERIC(4, 2) NOT NULL DEFAULT 1.15,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (vehicle_type, service_mode)
);

-- 12. Vehicle Maintenance & Downtime Logs
CREATE TABLE IF NOT EXISTS public.vehicle_maintenance_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    vehicle_id UUID NOT NULL REFERENCES public.fleet_vehicles(id) ON DELETE CASCADE,
    log_type TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    cost_bdt NUMERIC(12, 2) NOT NULL DEFAULT 0,
    odometer_km INTEGER,
    vendor_name TEXT,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    downtime_hours NUMERIC(6, 2) NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'scheduled',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_vehicle_maintenance_vehicle_id ON public.vehicle_maintenance_logs (vehicle_id);

-- 13. Vehicle Live GPS & Geofence Telemetry History
CREATE TABLE IF NOT EXISTS public.vehicle_telemetry_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    vehicle_id UUID NOT NULL REFERENCES public.fleet_vehicles(id) ON DELETE CASCADE,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    speed_kmh DOUBLE PRECISION NOT NULL DEFAULT 0,
    heading DOUBLE PRECISION NOT NULL DEFAULT 0,
    geofence_zone TEXT,
    geofence_breached BOOLEAN NOT NULL DEFAULT false,
    sos_triggered BOOLEAN NOT NULL DEFAULT false,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_vehicle_telemetry_vehicle_time ON public.vehicle_telemetry_history (vehicle_id, recorded_at DESC);

-- Enable RLS & Admin Policies
ALTER TABLE public.tours ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tour_itinerary_days ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tour_departures ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tour_pricing_tiers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tour_inclusions_exclusions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.fleet_drivers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.fleet_vehicles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vehicle_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vehicle_availability_slots ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vehicle_bookings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vehicle_pricing_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vehicle_maintenance_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vehicle_telemetry_history ENABLE ROW LEVEL SECURITY;

DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'tours',
        'tour_itinerary_days',
        'tour_departures',
        'tour_pricing_tiers',
        'tour_inclusions_exclusions',
        'fleet_drivers',
        'fleet_vehicles',
        'vehicle_documents',
        'vehicle_availability_slots',
        'vehicle_bookings',
        'vehicle_pricing_rules',
        'vehicle_maintenance_logs',
        'vehicle_telemetry_history'
    ]
    LOOP
        EXECUTE format('DROP POLICY IF EXISTS "admin_all_%s" ON public.%I;', tbl, tbl);
        EXECUTE format(
            'CREATE POLICY "admin_all_%s" ON public.%I FOR ALL USING (public.is_admin()) WITH CHECK (public.is_admin());',
            tbl, tbl
        );
    END LOOP;
END $$;
