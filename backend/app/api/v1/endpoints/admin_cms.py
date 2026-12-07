"""
Platform Admin Full CMS, Destination Editorial, Blogs, SEO & EN/BN Localization (/api/v1/admin/cms).
Implements Module 16 of the Travel Business Management System (TBMS) with SHA-256 audit logging.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin_permission
from app.api.v1.endpoints.admin_portal import write_admin_audit_log
from app.core.exceptions import ConflictError, NotFoundError
from app.models.cms import CmsBlogArticle, CmsHomepageSection, CmsPage, CmsTranslation
from app.models.discovery import Destination
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser

router = APIRouter(prefix="/admin/cms", tags=["Admin CMS & Localization"])


class SectionUpsertRequest(BaseModel):
    section_key: str = Field(..., min_length=2, max_length=80)
    title: str = Field(..., min_length=2, max_length=150)
    title_bn: Optional[str] = None
    subtitle: Optional[str] = None
    section_type: str = Field(default="featured_grid", max_length=60)
    sort_order: int = Field(default=0, ge=0)
    is_visible: bool = True
    config_json: Dict[str, Any] = Field(default_factory=dict)


class PageCreateRequest(BaseModel):
    slug: str = Field(..., min_length=2, max_length=100)
    title: str = Field(..., min_length=2, max_length=180)
    title_bn: Optional[str] = None
    body_markdown: str = Field(default="")
    seo_title: Optional[str] = None
    seo_description: Optional[str] = None
    og_image_url: Optional[str] = None
    status: Literal["draft", "published"] = "published"


class PageUpdateRequest(BaseModel):
    title: Optional[str] = None
    title_bn: Optional[str] = None
    body_markdown: Optional[str] = None
    seo_title: Optional[str] = None
    seo_description: Optional[str] = None
    og_image_url: Optional[str] = None
    status: Optional[Literal["draft", "published"]] = None


class BlogCreateRequest(BaseModel):
    slug: str = Field(..., min_length=2, max_length=120)
    title: str = Field(..., min_length=2, max_length=200)
    title_bn: Optional[str] = None
    category: str = Field(default="travel_guide", max_length=60)
    excerpt: Optional[str] = None
    content: str = Field(default="")
    cover_image_url: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    seo_keywords: List[str] = Field(default_factory=list)
    author_name: str = Field(default="ShopnoJatra Editorial", max_length=100)
    status: Literal["draft", "published", "archived"] = "published"


class BlogUpdateRequest(BaseModel):
    title: Optional[str] = None
    title_bn: Optional[str] = None
    category: Optional[str] = None
    excerpt: Optional[str] = None
    content: Optional[str] = None
    cover_image_url: Optional[str] = None
    tags: Optional[List[str]] = None
    seo_keywords: Optional[List[str]] = None
    status: Optional[Literal["draft", "published", "archived"]] = None


class DestinationUpsertRequest(BaseModel):
    slug: str = Field(..., min_length=2, max_length=100)
    name: str = Field(..., min_length=2, max_length=120)
    bengali_name: Optional[str] = None
    country: str = Field(default="Bangladesh", max_length=80)
    division: str = Field(default="Chattogram", max_length=80)
    category: str = Field(default="beach", max_length=60)
    tagline: str = Field(default="Explore Bangladesh", max_length=200)
    overview: str = Field(default="", max_length=3000)
    best_time_to_visit: str = Field(default="November - March", max_length=120)
    hero_image: str = Field(default="/images/destinations/coxs-bazar.jpg")
    is_featured: bool = False
    is_trending: bool = False
    is_active: bool = True


class TranslationUpsertRequest(BaseModel):
    locale: Literal["en", "bn"] = "bn"
    namespace: str = Field(default="common", max_length=60)
    key: str = Field(..., min_length=1, max_length=150)
    value: str = Field(..., min_length=1, max_length=2000)


# ---------------------------------------------------------------------------
# Homepage Sections
# ---------------------------------------------------------------------------

@router.get("/sections", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_cms_sections(
    current_user: CurrentUser = Depends(require_admin_permission("destinations.view")),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(select(CmsHomepageSection).order_by(CmsHomepageSection.sort_order.asc()))
    ).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message="Homepage sections retrieved",
        data=[
            {
                "id": str(s.id),
                "section_key": s.section_key,
                "title": s.title,
                "title_bn": s.title_bn,
                "subtitle": s.subtitle,
                "section_type": s.section_type,
                "sort_order": s.sort_order,
                "is_visible": s.is_visible,
                "config_json": s.config_json or {},
            }
            for s in rows
        ],
    )


@router.post("/sections", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def upsert_cms_section(
    payload: SectionUpsertRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("destinations.manage")),
    db: AsyncSession = Depends(get_db),
):
    existing = (
        await db.execute(
            select(CmsHomepageSection).where(CmsHomepageSection.section_key == payload.section_key.strip())
        )
    ).scalar_one_or_none()
    if existing:
        existing.title = payload.title
        existing.title_bn = payload.title_bn
        existing.subtitle = payload.subtitle
        existing.section_type = payload.section_type
        existing.sort_order = payload.sort_order
        existing.is_visible = payload.is_visible
        existing.config_json = payload.config_json
        section = existing
    else:
        section = CmsHomepageSection(**payload.model_dump())
        db.add(section)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="upsert_cms_section",
        module="cms",
        entity_type="cms_homepage_section",
        entity_id=payload.section_key,
        details={"title": payload.title, "sort_order": payload.sort_order, "is_visible": payload.is_visible},
        request=request,
    )
    await db.commit()
    await db.refresh(section)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Homepage section saved",
        data={
            "id": str(section.id),
            "section_key": section.section_key,
            "title": section.title,
            "title_bn": section.title_bn,
            "subtitle": section.subtitle,
            "section_type": section.section_type,
            "sort_order": section.sort_order,
            "is_visible": section.is_visible,
        },
    )


# ---------------------------------------------------------------------------
# Static Pages & SEO
# ---------------------------------------------------------------------------

@router.get("/pages", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_cms_pages(
    current_user: CurrentUser = Depends(require_admin_permission("destinations.view")),
    db: AsyncSession = Depends(get_db),
):
    rows = (await db.execute(select(CmsPage).order_by(CmsPage.updated_at.desc()))).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message="CMS pages retrieved",
        data=[
            {
                "id": str(p.id),
                "slug": p.slug,
                "title": p.title,
                "title_bn": p.title_bn,
                "body_markdown": p.body_markdown,
                "seo_title": p.seo_title,
                "seo_description": p.seo_description,
                "og_image_url": p.og_image_url,
                "status": p.status,
                "version": p.version,
                "updated_at": p.updated_at.isoformat() if p.updated_at else None,
            }
            for p in rows
        ],
    )


@router.post("/pages", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_cms_page(
    payload: PageCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("destinations.manage")),
    db: AsyncSession = Depends(get_db),
):
    slug = payload.slug.strip().lower()
    existing = (await db.execute(select(CmsPage.id).where(CmsPage.slug == slug))).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Page slug '{slug}' already exists")

    page = CmsPage(
        slug=slug,
        title=payload.title,
        title_bn=payload.title_bn,
        body_markdown=payload.body_markdown,
        seo_title=payload.seo_title or payload.title,
        seo_description=payload.seo_description,
        og_image_url=payload.og_image_url,
        status=payload.status,
        version=1,
    )
    db.add(page)
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="create_cms_page",
        module="cms",
        entity_type="cms_page",
        entity_id=slug,
        details={"title": payload.title, "status": payload.status},
        request=request,
    )
    await db.commit()
    await db.refresh(page)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="CMS page created",
        data={
            "id": str(page.id),
            "slug": page.slug,
            "title": page.title,
            "title_bn": page.title_bn,
            "seo_title": page.seo_title,
            "status": page.status,
            "version": page.version,
        },
    )


@router.patch("/pages/{page_id}", response_model=StandardResponse[Dict[str, Any]])
async def update_cms_page(
    page_id: uuid.UUID,
    payload: PageUpdateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("destinations.manage")),
    db: AsyncSession = Depends(get_db),
):
    page = (await db.execute(select(CmsPage).where(CmsPage.id == page_id))).scalar_one_or_none()
    if not page:
        raise NotFoundError("CmsPage", page_id)

    updates = payload.model_dump(exclude_unset=True)
    for field, val in updates.items():
        setattr(page, field, val)
    page.version += 1

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="update_cms_page",
        module="cms",
        entity_type="cms_page",
        entity_id=page.slug,
        details={"version": page.version, "fields": list(updates.keys())},
        request=request,
    )
    await db.commit()
    await db.refresh(page)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="CMS page updated",
        data={"id": str(page.id), "slug": page.slug, "title": page.title, "status": page.status, "version": page.version},
    )


# ---------------------------------------------------------------------------
# Blog Articles
# ---------------------------------------------------------------------------

@router.get("/blogs", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_cms_blogs(
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: CurrentUser = Depends(require_admin_permission("destinations.view")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(CmsBlogArticle).order_by(CmsBlogArticle.created_at.desc())
    if status_filter:
        stmt = stmt.where(CmsBlogArticle.status == status_filter)
    rows = (await db.execute(stmt)).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message="Blog articles retrieved",
        data=[
            {
                "id": str(b.id),
                "slug": b.slug,
                "title": b.title,
                "title_bn": b.title_bn,
                "category": b.category,
                "excerpt": b.excerpt,
                "content": b.content,
                "tags": b.tags or [],
                "seo_keywords": b.seo_keywords or [],
                "author_name": b.author_name,
                "status": b.status,
                "published_at": b.published_at.isoformat() if b.published_at else None,
            }
            for b in rows
        ],
    )


@router.post("/blogs", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_cms_blog(
    payload: BlogCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("destinations.manage")),
    db: AsyncSession = Depends(get_db),
):
    slug = payload.slug.strip().lower()
    existing = (await db.execute(select(CmsBlogArticle.id).where(CmsBlogArticle.slug == slug))).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Blog slug '{slug}' already exists")

    blog = CmsBlogArticle(
        slug=slug,
        title=payload.title,
        title_bn=payload.title_bn,
        category=payload.category,
        excerpt=payload.excerpt,
        content=payload.content,
        cover_image_url=payload.cover_image_url,
        tags=payload.tags,
        seo_keywords=payload.seo_keywords,
        author_name=payload.author_name,
        status=payload.status,
        published_at=datetime.now(timezone.utc) if payload.status == "published" else None,
    )
    db.add(blog)
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="create_cms_blog",
        module="cms",
        entity_type="cms_blog_article",
        entity_id=slug,
        details={"title": payload.title, "status": payload.status},
        request=request,
    )
    await db.commit()
    await db.refresh(blog)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Blog article created",
        data={"id": str(blog.id), "slug": blog.slug, "title": blog.title, "status": blog.status},
    )


@router.patch("/blogs/{blog_id}", response_model=StandardResponse[Dict[str, Any]])
async def update_cms_blog(
    blog_id: uuid.UUID,
    payload: BlogUpdateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("destinations.manage")),
    db: AsyncSession = Depends(get_db),
):
    blog = (await db.execute(select(CmsBlogArticle).where(CmsBlogArticle.id == blog_id))).scalar_one_or_none()
    if not blog:
        raise NotFoundError("CmsBlogArticle", blog_id)

    updates = payload.model_dump(exclude_unset=True)
    for field, val in updates.items():
        setattr(blog, field, val)
    if updates.get("status") == "published" and not blog.published_at:
        blog.published_at = datetime.now(timezone.utc)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="update_cms_blog",
        module="cms",
        entity_type="cms_blog_article",
        entity_id=blog.slug,
        details={"fields": list(updates.keys())},
        request=request,
    )
    await db.commit()
    await db.refresh(blog)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Blog article updated",
        data={"id": str(blog.id), "slug": blog.slug, "title": blog.title, "status": blog.status},
    )


# ---------------------------------------------------------------------------
# Destinations Editorial Sync & Localization (EN / BN)
# ---------------------------------------------------------------------------

@router.get("/destinations", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_cms_destinations(
    current_user: CurrentUser = Depends(require_admin_permission("destinations.view")),
    db: AsyncSession = Depends(get_db),
):
    rows = (await db.execute(select(Destination).order_by(Destination.popularity_score.desc()))).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message="Destinations catalog retrieved",
        data=[
            {
                "id": str(d.id),
                "slug": d.slug,
                "name": d.name,
                "bengali_name": d.bengali_name,
                "country": d.country,
                "division": d.division,
                "category": d.category,
                "tagline": d.tagline,
                "is_featured": d.is_featured,
                "is_trending": d.is_trending,
                "is_active": d.is_active,
            }
            for d in rows
        ],
    )


@router.post("/destinations", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def upsert_cms_destination(
    payload: DestinationUpsertRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("destinations.manage")),
    db: AsyncSession = Depends(get_db),
):
    slug = payload.slug.strip().lower()
    existing = (await db.execute(select(Destination).where(Destination.slug == slug))).scalar_one_or_none()
    if existing:
        for field, val in payload.model_dump().items():
            if field != "slug":
                setattr(existing, field, val)
        dest = existing
    else:
        dest = Destination(**{**payload.model_dump(), "slug": slug})
        db.add(dest)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="upsert_destination",
        module="cms",
        entity_type="destination",
        entity_id=slug,
        details={"name": payload.name, "is_featured": payload.is_featured},
        request=request,
    )
    await db.commit()
    await db.refresh(dest)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Destination saved",
        data={"id": str(dest.id), "slug": dest.slug, "name": dest.name, "is_featured": dest.is_featured},
    )


@router.get("/translations", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_cms_translations(
    locale: Optional[str] = Query(None),
    namespace: Optional[str] = Query(None),
    current_user: CurrentUser = Depends(require_admin_permission("destinations.view")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(CmsTranslation).order_by(CmsTranslation.namespace.asc(), CmsTranslation.key.asc())
    if locale:
        stmt = stmt.where(CmsTranslation.locale == locale)
    if namespace:
        stmt = stmt.where(CmsTranslation.namespace == namespace)
    rows = (await db.execute(stmt)).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message="Translations retrieved",
        data=[
            {
                "id": str(t.id),
                "locale": t.locale,
                "namespace": t.namespace,
                "key": t.key,
                "value": t.value,
            }
            for t in rows
        ],
    )


@router.post("/translations", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def upsert_cms_translation(
    payload: TranslationUpsertRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("destinations.manage")),
    db: AsyncSession = Depends(get_db),
):
    existing = (
        await db.execute(
            select(CmsTranslation).where(
                CmsTranslation.locale == payload.locale,
                CmsTranslation.namespace == payload.namespace,
                CmsTranslation.key == payload.key,
            )
        )
    ).scalar_one_or_none()
    if existing:
        existing.value = payload.value
        tr = existing
    else:
        tr = CmsTranslation(**payload.model_dump())
        db.add(tr)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="upsert_translation",
        module="cms",
        entity_type="cms_translation",
        entity_id=f"{payload.locale}:{payload.namespace}:{payload.key}",
        details={"value_len": len(payload.value)},
        request=request,
    )
    await db.commit()
    await db.refresh(tr)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Translation saved",
        data={"id": str(tr.id), "locale": tr.locale, "namespace": tr.namespace, "key": tr.key, "value": tr.value},
    )
