"""
Travel Discovery, Wishlist, and Search History Models.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import Boolean, DateTime, Integer, Numeric, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class Destination(Base, TimestampMixin, UUIDMixin):
    """Database-backed destination catalog for public discovery."""

    __tablename__ = "destinations"

    slug: Mapped[str] = mapped_column(Text, unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    bengali_name: Mapped[Optional[str]] = mapped_column(Text)
    country: Mapped[str] = mapped_column(Text, default="Bangladesh", nullable=False, index=True)
    division: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    category: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    categories: Mapped[List[str]] = mapped_column(JSON, default=list)
    tagline: Mapped[str] = mapped_column(Text, nullable=False)
    overview: Mapped[str] = mapped_column(Text, nullable=False)
    best_time_to_visit: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_budget_min: Mapped[float] = mapped_column(Numeric(12, 2), default=0.00)
    estimated_budget_max: Mapped[float] = mapped_column(Numeric(12, 2), default=0.00)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    hero_image: Mapped[str] = mapped_column(Text, nullable=False)
    gallery: Mapped[List[str]] = mapped_column(JSON, default=list)
    highlights: Mapped[List[str]] = mapped_column(JSON, default=list)
    top_attractions: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    activities: Mapped[List[str]] = mapped_column(JSON, default=list)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_popular: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_trending: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    trending_rank: Mapped[Optional[int]] = mapped_column(Integer)
    popularity_score: Mapped[int] = mapped_column(Integer, default=0, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class DiscoveryWishlistItem(Base, UUIDMixin):
    """Persisted user wishlist items across destinations, tours, and itineraries."""

    __tablename__ = "discovery_wishlist_items"
    __table_args__ = (
        UniqueConstraint("user_id", "item_kind", "item_id", name="uq_discovery_wishlist_user_item"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(index=True, nullable=False)
    item_kind: Mapped[str] = mapped_column(Text, nullable=False, index=True)  # destination | tour | itinerary
    item_id: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    subtitle: Mapped[Optional[str]] = mapped_column(Text)
    href: Mapped[str] = mapped_column(Text, nullable=False)
    image: Mapped[Optional[str]] = mapped_column(Text)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class DiscoverySearchHistory(Base, UUIDMixin):
    """Authenticated user search history for personalized discovery."""

    __tablename__ = "discovery_search_history"

    user_id: Mapped[uuid.UUID] = mapped_column(index=True, nullable=False)
    search_type: Mapped[str] = mapped_column(Text, default="tour", nullable=False)  # destination | tour | planner
    query: Mapped[Optional[str]] = mapped_column(Text)
    filters_json: Mapped[Dict[str, Any]] = mapped_column("filters", JSON, default=dict)
    result_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
