"""
CMS, Homepage Sections, Static Pages, Blog Articles & Localization Translation Models.
Supports Module 16 (CMS, SEO, Localization) of the TBMS.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from sqlalchemy import Boolean, DateTime, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class CmsHomepageSection(Base, TimestampMixin, UUIDMixin):
    __tablename__ = "cms_homepage_sections"

    section_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    title_bn: Mapped[Optional[str]] = mapped_column(Text)
    subtitle: Mapped[Optional[str]] = mapped_column(Text)
    section_type: Mapped[str] = mapped_column(Text, default="featured_grid", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_visible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    config_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)


class CmsPage(Base, TimestampMixin, UUIDMixin):
    __tablename__ = "cms_pages"

    slug: Mapped[str] = mapped_column(Text, unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    title_bn: Mapped[Optional[str]] = mapped_column(Text)
    body_markdown: Mapped[str] = mapped_column(Text, default="", nullable=False)
    seo_title: Mapped[Optional[str]] = mapped_column(Text)
    seo_description: Mapped[Optional[str]] = mapped_column(Text)
    og_image_url: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default="published", nullable=False, index=True)  # draft, published
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class CmsBlogArticle(Base, TimestampMixin, UUIDMixin):
    __tablename__ = "cms_blog_articles"

    slug: Mapped[str] = mapped_column(Text, unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    title_bn: Mapped[Optional[str]] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text, default="travel_guide", nullable=False)
    excerpt: Mapped[Optional[str]] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    cover_image_url: Mapped[Optional[str]] = mapped_column(Text)
    tags: Mapped[List[str]] = mapped_column(JSON, default=list)
    seo_keywords: Mapped[List[str]] = mapped_column(JSON, default=list)
    author_name: Mapped[str] = mapped_column(Text, default="ShopnoJatra Editorial", nullable=False)
    status: Mapped[str] = mapped_column(Text, default="published", nullable=False, index=True)  # draft, published, archived
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class CmsTranslation(Base, TimestampMixin, UUIDMixin):
    __tablename__ = "cms_translations"
    __table_args__ = (
        UniqueConstraint("locale", "namespace", "key", name="uq_cms_translation_locale_ns_key"),
    )

    locale: Mapped[str] = mapped_column(Text, default="bn", nullable=False, index=True)  # en, bn
    namespace: Mapped[str] = mapped_column(Text, default="common", nullable=False, index=True)
    key: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
