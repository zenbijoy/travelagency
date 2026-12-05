-- Separate Research Schema for Bangladesh Tourism Image Intelligence System
-- Strictly isolated from public.hotels and production booking inventory.

CREATE SCHEMA IF NOT EXISTS tourism_research;

CREATE TABLE IF NOT EXISTS tourism_research.research_destinations (
    destination_id VARCHAR(80) PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    bengali_name VARCHAR(160),
    division VARCHAR(80) NOT NULL,
    district VARCHAR(80),
    primary_scene VARCHAR(40) NOT NULL,
    scene_tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    search_queries JSONB NOT NULL DEFAULT '[]'::jsonb,
    wikimedia_categories JSONB NOT NULL DEFAULT '[]'::jsonb,
    official_urls JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_verified_destination BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tourism_research.research_images (
    image_id VARCHAR(80) PRIMARY KEY,
    destination_id VARCHAR(80) NOT NULL REFERENCES tourism_research.research_destinations(destination_id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    image_url TEXT NOT NULL,
    thumbnail_url TEXT,
    source_platform VARCHAR(50) NOT NULL,
    original_source_page TEXT NOT NULL,
    photographer VARCHAR(255) NOT NULL DEFAULT 'Unknown',
    attribution TEXT NOT NULL DEFAULT '',
    license VARCHAR(120) NOT NULL,
    commercial_use_allowed BOOLEAN NOT NULL DEFAULT FALSE,
    modification_allowed BOOLEAN NOT NULL DEFAULT FALSE,
    image_width INTEGER NOT NULL DEFAULT 0,
    image_height INTEGER NOT NULL DEFAULT 0,
    image_format VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    retrieval_date TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    scene_category VARCHAR(40) NOT NULL DEFAULT 'landscape',
    scene_tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    resolution_tier VARCHAR(20) NOT NULL DEFAULT 'unknown',
    resolution_passed BOOLEAN NOT NULL DEFAULT FALSE,
    aspect_ratio DOUBLE PRECISION,
    megapixels DOUBLE PRECISION,
    file_size_bytes INTEGER,

    license_verified BOOLEAN NOT NULL DEFAULT FALSE,
    legally_downloadable BOOLEAN NOT NULL DEFAULT FALSE,
    license_url TEXT,
    legal_notes TEXT,

    canonical_url_hash VARCHAR(64) NOT NULL,
    sha256_hash VARCHAR(64),
    perceptual_hash VARCHAR(32),
    is_duplicate BOOLEAN NOT NULL DEFAULT FALSE,
    duplicate_of_image_id VARCHAR(80),

    approval_status VARCHAR(30) NOT NULL DEFAULT 'pending',
    reviewed_by VARCHAR(160),
    reviewed_at TIMESTAMPTZ,
    rejection_reason TEXT,

    local_file_path TEXT,
    local_thumbnail_path TEXT,
    r2_bucket VARCHAR(120),
    r2_key TEXT,
    r2_thumbnail_key TEXT,
    r2_url TEXT,
    r2_thumbnail_url TEXT,
    r2_uploaded BOOLEAN NOT NULL DEFAULT FALSE,

    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_research_img_platform_page UNIQUE (source_platform, original_source_page)
);

CREATE INDEX IF NOT EXISTS idx_research_images_dest_scene
    ON tourism_research.research_images (destination_id, scene_category, approval_status);
CREATE INDEX IF NOT EXISTS idx_research_images_legal_dup
    ON tourism_research.research_images (legally_downloadable, commercial_use_allowed, is_duplicate);
CREATE INDEX IF NOT EXISTS idx_research_images_hashes
    ON tourism_research.research_images (canonical_url_hash, sha256_hash, perceptual_hash);

CREATE TABLE IF NOT EXISTS tourism_research.research_discovery_runs (
    run_id VARCHAR(80) PRIMARY KEY,
    destination_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    sources_requested JSONB NOT NULL DEFAULT '[]'::jsonb,
    sources_executed JSONB NOT NULL DEFAULT '[]'::jsonb,
    sources_skipped JSONB NOT NULL DEFAULT '{}'::jsonb,
    total_discovered INTEGER NOT NULL DEFAULT 0,
    total_legal_permitted INTEGER NOT NULL DEFAULT 0,
    total_rejected_license INTEGER NOT NULL DEFAULT 0,
    total_rejected_resolution INTEGER NOT NULL DEFAULT 0,
    total_duplicates INTEGER NOT NULL DEFAULT 0,
    total_downloaded INTEGER NOT NULL DEFAULT 0,
    total_r2_uploaded INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(30) NOT NULL DEFAULT 'completed',
    summary_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS tourism_research.research_galleries (
    destination_id VARCHAR(80) PRIMARY KEY REFERENCES tourism_research.research_destinations(destination_id) ON DELETE CASCADE,
    destination_name VARCHAR(160) NOT NULL,
    cover_image_id VARCHAR(80),
    image_count INTEGER NOT NULL DEFAULT 0,
    approved_count INTEGER NOT NULL DEFAULT 0,
    gallery_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    r2_manifest_key TEXT,
    r2_manifest_url TEXT,
    generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
