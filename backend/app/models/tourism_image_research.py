"""
SQLAlchemy 2.0 Models for the Separate Bangladesh Tourism Image Research Database.

Stored in `ResearchBase` (isolated from production `hotels` / `bookings` inventory).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.core.research_db import ResearchBase


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ResearchDestination(ResearchBase):
    """Verified Bangladesh tourist destinations cataloged for image intelligence."""

    __tablename__ = "research_destinations"

    destination_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    bengali_name: Mapped[Optional[str]] = mapped_column(String(160))
    division: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    district: Mapped[Optional[str]] = mapped_column(String(80))
    primary_scene: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    scene_tags: Mapped[List[str]] = mapped_column(JSON, default=list)
    search_queries: Mapped[List[str]] = mapped_column(JSON, default=list)
    wikimedia_categories: Mapped[List[str]] = mapped_column(JSON, default=list)
    official_urls: Mapped[List[str]] = mapped_column(JSON, default=list)
    is_verified_destination: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class ResearchImage(ResearchBase):
    """Discovered, verified, deduplicated, and approval-tracked destination image record."""

    __tablename__ = "research_images"
    __table_args__ = (
        UniqueConstraint("source_platform", "original_source_page", name="uq_research_img_platform_page"),
    )

    # Core 16 required fields
    image_id: Mapped[str] = mapped_column(String(80), primary_key=True, default=lambda: str(uuid.uuid4()))
    destination_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("research_destinations.destination_id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    image_url: Mapped[str] = mapped_column(Text, nullable=False)
    thumbnail_url: Mapped[Optional[str]] = mapped_column(Text)
    source_platform: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    original_source_page: Mapped[str] = mapped_column(Text, nullable=False)
    photographer: Mapped[str] = mapped_column(String(255), default="Unknown", nullable=False)
    attribution: Mapped[str] = mapped_column(Text, default="", nullable=False)
    license: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    commercial_use_allowed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    modification_allowed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    image_width: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    image_height: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    image_format: Mapped[str] = mapped_column(String(20), default="UNKNOWN", nullable=False)
    retrieval_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    # Classification & Quality Assessment
    scene_category: Mapped[str] = mapped_column(String(40), default="landscape", nullable=False, index=True)
    scene_tags: Mapped[List[str]] = mapped_column(JSON, default=list)
    resolution_tier: Mapped[str] = mapped_column(String(20), default="unknown", nullable=False, index=True)
    resolution_passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    aspect_ratio: Mapped[Optional[float]] = mapped_column(Float)
    megapixels: Mapped[Optional[float]] = mapped_column(Float)
    file_size_bytes: Mapped[Optional[int]] = mapped_column(Integer)

    # Legal Compliance Verification
    license_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    legally_downloadable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    license_url: Mapped[Optional[str]] = mapped_column(Text)
    legal_notes: Mapped[Optional[str]] = mapped_column(Text)

    # Duplicate Detection (URL + SHA-256 + Perceptual dHash)
    canonical_url_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    sha256_hash: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    perceptual_hash: Mapped[Optional[str]] = mapped_column(String(32), index=True)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    duplicate_of_image_id: Mapped[Optional[str]] = mapped_column(String(80), index=True)

    # Human Approval Workflow
    approval_status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False, index=True)
    reviewed_by: Mapped[Optional[str]] = mapped_column(String(160))
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text)

    # Local Staging & Cloudflare R2 Storage (populated ONLY for legally permitted downloaded assets)
    local_file_path: Mapped[Optional[str]] = mapped_column(Text)
    local_thumbnail_path: Mapped[Optional[str]] = mapped_column(Text)
    r2_bucket: Mapped[Optional[str]] = mapped_column(String(120))
    r2_key: Mapped[Optional[str]] = mapped_column(Text)
    r2_thumbnail_key: Mapped[Optional[str]] = mapped_column(Text)
    r2_url: Mapped[Optional[str]] = mapped_column(Text)
    r2_thumbnail_url: Mapped[Optional[str]] = mapped_column(Text)
    r2_uploaded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class ResearchDiscoveryRun(ResearchBase):
    """Audit trail of image discovery & verification pipeline runs."""

    __tablename__ = "research_discovery_runs"

    run_id: Mapped[str] = mapped_column(String(80), primary_key=True, default=lambda: str(uuid.uuid4()))
    destination_ids: Mapped[List[str]] = mapped_column(JSON, default=list)
    sources_requested: Mapped[List[str]] = mapped_column(JSON, default=list)
    sources_executed: Mapped[List[str]] = mapped_column(JSON, default=list)
    sources_skipped: Mapped[Dict[str, str]] = mapped_column(JSON, default=dict)
    total_discovered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_legal_permitted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_rejected_license: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_rejected_resolution: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_duplicates: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_downloaded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_r2_uploaded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="completed", nullable=False)
    summary_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class ResearchGallery(ResearchBase):
    """Generated verified gallery snapshot per destination."""

    __tablename__ = "research_galleries"

    destination_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("research_destinations.destination_id", ondelete="CASCADE"), primary_key=True
    )
    destination_name: Mapped[str] = mapped_column(String(160), nullable=False)
    cover_image_id: Mapped[Optional[str]] = mapped_column(String(80))
    image_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    approved_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    gallery_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    r2_manifest_key: Mapped[Optional[str]] = mapped_column(Text)
    r2_manifest_url: Mapped[Optional[str]] = mapped_column(Text)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
