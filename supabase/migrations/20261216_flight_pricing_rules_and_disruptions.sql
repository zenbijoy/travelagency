-- Module 5: Flight Pricing Rules & Live Flight Disruptions
CREATE TABLE IF NOT EXISTS public.flight_pricing_rules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    airline_code TEXT,
    route_pattern TEXT,
    cabin_class TEXT NOT NULL DEFAULT 'all',
    markup_percent NUMERIC(6, 2) NOT NULL DEFAULT 0.0,
    fixed_fee_bdt NUMERIC(10, 2) NOT NULL DEFAULT 0.0,
    cancellation_fee_bdt NUMERIC(10, 2) NOT NULL DEFAULT 500.0,
    priority INTEGER NOT NULL DEFAULT 100,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_flight_pricing_rules_airline_code ON public.flight_pricing_rules(airline_code);

CREATE TABLE IF NOT EXISTS public.flight_disruptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    flight_id UUID REFERENCES public.flights(id) ON DELETE SET NULL,
    flight_number TEXT NOT NULL,
    airline_code TEXT NOT NULL,
    disruption_type TEXT NOT NULL DEFAULT 'delay',
    severity TEXT NOT NULL DEFAULT 'medium',
    delay_minutes INTEGER NOT NULL DEFAULT 0,
    reason TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    affected_passengers INTEGER NOT NULL DEFAULT 0,
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_flight_disruptions_flight_id ON public.flight_disruptions(flight_id);
CREATE INDEX IF NOT EXISTS ix_flight_disruptions_flight_number ON public.flight_disruptions(flight_number);
CREATE INDEX IF NOT EXISTS ix_flight_disruptions_status ON public.flight_disruptions(status);
