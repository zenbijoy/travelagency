-- AI-Powered Travel Discovery & Smart Trip Planner Schema Migration

CREATE TABLE IF NOT EXISTS public.destinations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    bengali_name TEXT,
    country TEXT NOT NULL DEFAULT 'Bangladesh',
    division TEXT NOT NULL,
    category TEXT NOT NULL,
    categories JSONB NOT NULL DEFAULT '[]'::jsonb,
    tagline TEXT NOT NULL,
    overview TEXT NOT NULL,
    best_time_to_visit TEXT NOT NULL,
    estimated_budget_min NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    estimated_budget_max NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    currency TEXT NOT NULL DEFAULT 'BDT',
    hero_image TEXT NOT NULL,
    gallery JSONB NOT NULL DEFAULT '[]'::jsonb,
    highlights JSONB NOT NULL DEFAULT '[]'::jsonb,
    top_attractions JSONB NOT NULL DEFAULT '[]'::jsonb,
    activities JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_featured BOOLEAN NOT NULL DEFAULT FALSE,
    is_popular BOOLEAN NOT NULL DEFAULT FALSE,
    is_trending BOOLEAN NOT NULL DEFAULT FALSE,
    trending_rank INTEGER,
    popularity_score INTEGER NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE public.destinations
    ADD COLUMN IF NOT EXISTS bengali_name TEXT,
    ADD COLUMN IF NOT EXISTS country TEXT NOT NULL DEFAULT 'Bangladesh',
    ADD COLUMN IF NOT EXISTS division TEXT NOT NULL DEFAULT 'Dhaka',
    ADD COLUMN IF NOT EXISTS category TEXT NOT NULL DEFAULT 'Nature',
    ADD COLUMN IF NOT EXISTS categories JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS tagline TEXT NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS overview TEXT NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS best_time_to_visit TEXT NOT NULL DEFAULT 'November - March',
    ADD COLUMN IF NOT EXISTS estimated_budget_min NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    ADD COLUMN IF NOT EXISTS estimated_budget_max NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    ADD COLUMN IF NOT EXISTS currency TEXT NOT NULL DEFAULT 'BDT',
    ADD COLUMN IF NOT EXISTS hero_image TEXT NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS gallery JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS highlights JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS top_attractions JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS activities JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS is_featured BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS is_popular BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS is_trending BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS trending_rank INTEGER,
    ADD COLUMN IF NOT EXISTS popularity_score INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW();

UPDATE public.destinations
SET
    division = COALESCE(NULLIF(division, ''), NULLIF(city, ''), 'Dhaka'),
    overview = CASE WHEN overview = '' AND description IS NOT NULL THEN description ELSE overview END,
    tagline = CASE WHEN tagline = '' AND description IS NOT NULL THEN left(description, 140) ELSE tagline END,
    hero_image = CASE WHEN hero_image = '' AND image_url IS NOT NULL THEN image_url ELSE hero_image END;

CREATE INDEX IF NOT EXISTS idx_destinations_slug ON public.destinations(slug);
CREATE INDEX IF NOT EXISTS idx_destinations_category ON public.destinations(category);
CREATE INDEX IF NOT EXISTS idx_destinations_division ON public.destinations(division);
CREATE INDEX IF NOT EXISTS idx_destinations_featured ON public.destinations(is_featured) WHERE is_active = TRUE;

CREATE TABLE IF NOT EXISTS public.discovery_wishlist_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    item_kind TEXT NOT NULL CHECK (item_kind IN ('destination', 'tour', 'itinerary')),
    item_id TEXT NOT NULL,
    title TEXT NOT NULL,
    subtitle TEXT,
    href TEXT NOT NULL,
    image TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_discovery_wishlist_user_item UNIQUE (user_id, item_kind, item_id)
);

CREATE INDEX IF NOT EXISTS idx_discovery_wishlist_user_id ON public.discovery_wishlist_items(user_id);

CREATE TABLE IF NOT EXISTS public.discovery_search_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    search_type TEXT NOT NULL DEFAULT 'tour',
    query TEXT,
    filters JSONB NOT NULL DEFAULT '{}'::jsonb,
    result_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_discovery_search_history_user_id ON public.discovery_search_history(user_id, created_at DESC);

-- Backward-compatible extensions to trip_plans for Smart Trip Planner sharing & preferences
ALTER TABLE public.trip_plans
    ADD COLUMN IF NOT EXISTS travelers_count INTEGER NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS travel_style TEXT,
    ADD COLUMN IF NOT EXISTS accommodation_preference TEXT,
    ADD COLUMN IF NOT EXISTS transportation_preference TEXT,
    ADD COLUMN IF NOT EXISTS is_public BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS share_token TEXT UNIQUE;

CREATE INDEX IF NOT EXISTS idx_trip_plans_share_token ON public.trip_plans(share_token) WHERE is_public = TRUE;
