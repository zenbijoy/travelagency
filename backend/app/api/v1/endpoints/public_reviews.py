"""
Reviews, ratings & travel stories — customer-facing API (Feature 9).

Built on the existing admin_reviews table (verified-booking flag, spam
scores, moderation). Rules enforced here:
  * is_verified_booking is computed server-side from the booking — the
    client cannot set it.
  * One review per user per booking+entity (unique index guards it).
  * Reviews start as pending (or spam when the deterministic spam score
    is >= 70). Only approved reviews are listed publicly.
  * Travel stories follow the same verification + moderation rules.
"""

from datetime import date
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, require_admin
from app.core.exceptions import BadRequestError, NotFoundError
from app.models.customer_experience import TravelStory
from app.models.review import AdminReview
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services.customer_experience_service import (
    create_customer_review,
    create_travel_story,
)

router = APIRouter(prefix="/reviews", tags=["Reviews, Ratings & Travel Stories"])


class CustomerReviewCreateRequest(BaseModel):
    entity_type: str = Field(..., pattern="^(flight|hotel|tour|guide|vehicle|agency|destination)$")
    entity_id: Optional[uuid.UUID] = None
    entity_name: str = Field(..., min_length=1, max_length=200)
    booking_id: Optional[uuid.UUID] = None
    rating: int = Field(..., ge=1, le=5)
    title: Optional[str] = Field(None, max_length=200)
    content: str = Field(..., min_length=1, max_length=5000)
    language: str = Field("bn", pattern="^(bn|en)$")


class TravelStoryCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1, max_length=10000)
    destination: Optional[str] = Field(None, max_length=200)
    trip_date: Optional[date] = None
    booking_id: Optional[uuid.UUID] = None
    photos: List[str] = Field(default_factory=list)
    language: str = Field("bn", pattern="^(bn|en)$")


def _review_dict(r: AdminReview) -> Dict[str, Any]:
    return {
        "id": str(r.id), "entity_type": r.entity_type,
        "entity_id": str(r.entity_id) if r.entity_id else None,
        "entity_name": r.entity_name, "user_name": r.user_name,
        "booking_id": str(r.booking_id) if r.booking_id else None,
        "is_verified_booking": r.is_verified_booking,
        "rating": r.rating, "title": r.title, "content": r.content,
        "photos": r.photos or [], "status": r.status,
        "helpful_count": r.helpful_count, "language": r.language,
        "admin_reply": r.admin_reply,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


def _story_dict(s: TravelStory) -> Dict[str, Any]:
    return {
        "id": str(s.id), "user_name": s.user_name, "title": s.title,
        "content": s.content, "destination": s.destination,
        "trip_date": s.trip_date.isoformat() if s.trip_date else None,
        "booking_id": str(s.booking_id) if s.booking_id else None,
        "is_verified_booking": s.is_verified_booking,
        "photos": s.photos or [], "language": s.language, "status": s.status,
        "likes_count": s.likes_count,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    }


@router.get("/public", response_model=StandardResponse[Dict[str, Any]])
async def list_public_reviews(
    entity_type: str = Query(..., pattern="^(flight|hotel|tour|guide|vehicle|agency|destination)$"),
    entity_id: Optional[uuid.UUID] = None,
    verified_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(AdminReview)
        .where(AdminReview.entity_type == entity_type)
        .where(AdminReview.status == "approved")
    )
    if entity_id is not None:
        stmt = stmt.where(AdminReview.entity_id == entity_id)
    if verified_only:
        stmt = stmt.where(AdminReview.is_verified_booking.is_(True))
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (
        await db.execute(
            stmt.order_by(AdminReview.created_at.desc())
            .offset((page - 1) * page_size).limit(page_size)
        )
    ).scalars().all()
    avg = (
        await db.execute(
            select(func.coalesce(func.avg(AdminReview.rating), 0)).select_from(stmt.subquery())
        )
    ).scalar_one()
    return StandardResponse[Dict[str, Any]](
        success=True, message="Reviews listed",
        data={"items": [_review_dict(r) for r in rows], "total": total,
              "average_rating": round(float(avg), 2), "page": page, "page_size": page_size},
    )


@router.post("", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def submit_review(
    payload: CustomerReviewCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    try:
        review = await create_customer_review(
            db, user_id=current_user.id,
            user_name=current_user.full_name or "Traveler",
            entity_type=payload.entity_type, entity_id=payload.entity_id,
            entity_name=payload.entity_name, booking_id=payload.booking_id,
            rating=payload.rating, title=payload.title, content=payload.content,
            language=payload.language,
        )
    except IntegrityError:
        await db.rollback()
        raise BadRequestError("You have already reviewed this booking")
    await db.commit()
    await db.refresh(review)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Review submitted for moderation" + (" (verified booking)" if review.is_verified_booking else ""),
        data=_review_dict(review),
    )


@router.post("/{review_id}/helpful", response_model=StandardResponse[Dict[str, Any]])
async def mark_helpful(
    review_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    review = await db.get(AdminReview, review_id)
    if review is None or review.status != "approved":
        raise NotFoundError("Review not found")
    review.helpful_count = (review.helpful_count or 0) + 1
    await db.commit()
    await db.refresh(review)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Marked as helpful", data=_review_dict(review)
    )


@router.post("/stories", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def submit_story(
    payload: TravelStoryCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    story = await create_travel_story(
        db, user_id=current_user.id, user_name=current_user.full_name or "Traveler",
        title=payload.title, content=payload.content, destination=payload.destination,
        trip_date=payload.trip_date, booking_id=payload.booking_id,
        photos=payload.photos, language=payload.language,
    )
    await db.commit()
    await db.refresh(story)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Travel story submitted for moderation", data=_story_dict(story)
    )


@router.get("/stories", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_stories(
    destination: Optional[str] = None,
    verified_only: bool = False,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(TravelStory).where(TravelStory.status == "approved")
    if destination:
        stmt = stmt.where(TravelStory.destination == destination)
    if verified_only:
        stmt = stmt.where(TravelStory.is_verified_booking.is_(True))
    rows = (await db.execute(stmt.order_by(TravelStory.created_at.desc()).limit(50))).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Travel stories listed", data=[_story_dict(s) for s in rows]
    )


@router.post("/stories/{story_id}/like", response_model=StandardResponse[Dict[str, Any]])
async def like_story(
    story_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    story = await db.get(TravelStory, story_id)
    if story is None or story.status != "approved":
        raise NotFoundError("Story not found")
    story.likes_count = (story.likes_count or 0) + 1
    await db.commit()
    await db.refresh(story)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Story liked", data=_story_dict(story)
    )
