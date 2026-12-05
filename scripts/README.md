# Maintenance & Tooling Scripts

This directory contains repository maintenance, database migration helpers, and tooling utilities for ShopnoJatra.

## Directory Structure
- `archive/legacy_patches/`: Archived one-off migration and fix scripts from historical development phases (retained for audit trail).
- `sync_competitor_intel_to_r2.py`: Downloads extracted competitor website image assets into `storage/competitor_intel/` and uploads JSON + media assets to Cloudflare R2 when `R2_*` credentials are configured.
- `run_tourism_image_pipeline.py`: Runs the Bangladesh Tourism Image Intelligence discovery, license verification, deduplication, gallery generation, JSON/CSV export, and Cloudflare R2 storage pipeline into the isolated research database `storage/tourism_research/tourism_images_research.db`.
- Any future persistent CI, deployment, or seed scripts should be documented here before addition.
