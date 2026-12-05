"""
Pydantic Schemas for Bangladesh Tourism Image Intelligence System.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


SceneCategory = Literal[
    "landscape",
    "architecture",
    "beach",
    "mountain",
    "forest",
    "river",
    "heritage",
]

ApprovalStatus = Literal["pending", "approved", "rejected", "needs_attribution_check"]


class ResearchDestinationResponse(BaseModel):
    destination_id: str
    name: str
    bengali_name: Optional[str] = None
    division: str
    district: Optional[str] = None
    primary_scene: str
    scene_tags: List[str] = Field(default_factory=list)
    is_verified_destination: bool = True
    total_images: int = 0
    legal_images: int = 0
    approved_images: int = 0
    pending_images: int = 0


class ResearchImageResponse(BaseModel):
    image_id: str
    destination_id: str
    title: str
    image_url: str
    thumbnail_url: Optional[str] = None
    source_platform: str
    original_source_page: str
    photographer: str
    attribution: str
    license: str
    commercial_use_allowed: bool
    modification_allowed: bool
    image_width: int
    image_height: int
    image_format: str
    retrieval_date: datetime

    scene_category: str
    scene_tags: List[str] = Field(default_factory=list)
    resolution_tier: str
    resolution_passed: bool
    aspect_ratio: Optional[float] = None
    megapixels: Optional[float] = None
    file_size_bytes: Optional[int] = None

    license_verified: bool
    legally_downloadable: bool
    license_url: Optional[str] = None
    legal_notes: Optional[str] = None

    sha256_hash: Optional[str] = None
    perceptual_hash: Optional[str] = None
    is_duplicate: bool
    duplicate_of_image_id: Optional[str] = None

    approval_status: str
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    rejection_reason: Optional[str] = None

    local_file_path: Optional[str] = None
    local_thumbnail_path: Optional[str] = None
    r2_bucket: Optional[str] = None
    r2_key: Optional[str] = None
    r2_thumbnail_key: Optional[str] = None
    r2_url: Optional[str] = None
    r2_thumbnail_url: Optional[str] = None
    r2_uploaded: bool


class ResearchImageListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: List[ResearchImageResponse]


class PipelineRunRequest(BaseModel):
    destination_ids: Optional[List[str]] = Field(
        default=None,
        description="Destination IDs or names to discover. Omit to process all verified destinations.",
    )
    sources: Optional[List[str]] = Field(
        default=None,
        description="Source platforms (wikimedia_commons, openverse, pexels, pixabay, unsplash, flickr, official_tourism).",
    )
    per_source_limit: int = Field(default=8, ge=1, le=25)
    download_permitted_assets: bool = True


class ImageReviewRequest(BaseModel):
    decision: Literal["approved", "rejected", "needs_attribution_check", "pending"]
    reason: Optional[str] = Field(default=None, max_length=500)


class BulkImageReviewRequest(BaseModel):
    image_ids: List[str] = Field(..., min_length=1, max_length=200)
    decision: Literal["approved", "rejected", "needs_attribution_check"]
    reason: Optional[str] = Field(default=None, max_length=500)


class GalleryImageItem(BaseModel):
    image_id: str
    title: str
    scene_category: str
    scene_tags: List[str] = Field(default_factory=list)
    display_url: str
    thumbnail_url: Optional[str] = None
    original_image_url: str
    original_source_page: str
    source_platform: str
    photographer: str
    attribution: str
    license: str
    license_url: Optional[str] = None
    commercial_use_allowed: bool
    modification_allowed: bool
    width: int
    height: int
    format: str
    resolution_tier: str
    approval_status: str
    r2_key: Optional[str] = None
    r2_uploaded: bool


class DestinationGalleryResponse(BaseModel):
    destination_id: str
    destination_name: str
    generated_at: str
    image_count: int
    approved_count: int
    cover_image_id: Optional[str] = None
    r2_manifest_key: Optional[str] = None
    r2_manifest_url: Optional[str] = None
    images: List[GalleryImageItem]


class TourismImageStatsResponse(BaseModel):
    total_destinations: int
    total_images: int
    legal_permitted: int
    license_rejected: int
    duplicates_detected: int
    resolution_passed: int
    downloaded_count: int
    r2_uploaded_count: int
    r2_configured: bool
    r2_bucket: str
    by_status: Dict[str, int]
    by_scene: Dict[str, int]
    by_source: Dict[str, int]
