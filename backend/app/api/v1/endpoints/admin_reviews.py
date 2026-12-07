"""
Admin Review & Content Moderation Endpoints (/api/v1/admin/reviews/...).
Supports Flight, Hotel, Tour, Guide, Vehicle, Agency, and Destination reviews,
Verified-booking filtering, moderation actions, admin replies, deletion,
and VibeAnalyzerService 1-5 star + sentiment + spam analytics.
"""

from datetime import datetime, timezone
import logging
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin_permission
from app.api.v1.endpoints.admin_portal import write_admin_audit_log
from app.core.exceptions import BadRequestError, NotFoundError
from app.models.hotel import Hotel, HotelReview
from app.models.marketplace import MarketplaceReviewModel, ProviderProfileModel
from app.models.review import REVIEW_ENTITY_TYPES, REVIEW_STATUSES, AdminReview
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services.vibe_analyzer import VibeAnalyzerService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/reviews", tags=["Admin Reviews & Moderation"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class AdminReviewCreateRequest(BaseModel):
    entity_type: str = Field(..., pattern="^(flight|hotel|tour|guide|vehicle|agency|destination)$")
    entity_id: Optional[uuid.UUID] = None
    entity_name: str = Field(..., min_length=1, max_length=200)
    user_id: Optional[uuid.UUID] = None
    user_name: str = Field("Traveler", min_length=1, max_length=120)
    user_email: Optional[str] = None
    booking_id: Optional[uuid.UUID] = None
    is_verified_booking: bool = False
    rating: int = Field(..., ge=1, le=5)
    title: Optional[str] = Field(None, max_length=200)
    content: str = Field(..., min_length=1, max_length=5000)
    photos: List[str] = Field(default_factory=list)
    status: str = Field("pending", pattern="^(pending|approved|rejected|hidden|flagged|spam)$")


class ReviewModerationActionRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=500)


class ReviewReplyRequest(BaseModel):
    reply_text: str = Field(..., min_length=1, max_length=2000)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _enrich_review_with_vibe(review: AdminReview) -> None:
    """Run VibeAnalyzerService on review text and persist sentiment & spam metrics."""
    analysis = VibeAnalyzerService.analyze_single_review(
        review_id=str(review.id or uuid.uuid4()),
        text=f"{review.title or ''} {review.content}".strip(),
    )
    score = float(analysis.overall_sentiment_score)
    if score >= 62.0:
        label = "positive"
    elif score <= 42.0:
        label = "negative"
    else:
        label = "neutral"

    review.sentiment_score = round(score, 2)
    review.sentiment_label = label
    review.spam_score = round(float(analysis.spam_audit.spam_score), 4)
    review.is_spam = bool(analysis.spam_audit.is_spam)
    review.spam_flags = list(analysis.spam_audit.flags)
    review.vibe_dimensions = {
        k: {
            "score": round(float(v.score), 1),
            "polarity": v.polarity.value,
            "confidence": round(float(v.confidence), 2),
            "mention_count": int(v.mention_count),
        }
        for k, v in analysis.dimensions.items()
    }
    review.vibe_tags = [
        {
            "id": t.id,
            "tag": t.tag,
            "category": t.category.value,
            "sentiment": t.sentiment.value,
            "confidence": round(float(t.confidence), 2),
        }
        for t in analysis.detected_tags
    ]


def _serialize_review(r: AdminReview) -> Dict[str, Any]:
    return {
        "id": str(r.id),
        "entity_type": r.entity_type,
        "entity_id": str(r.entity_id) if r.entity_id else None,
        "entity_name": r.entity_name,
        "user_id": str(r.user_id) if r.user_id else None,
        "user_name": r.user_name,
        "user_email": r.user_email,
        "booking_id": str(r.booking_id) if r.booking_id else None,
        "is_verified_booking": bool(r.is_verified_booking),
        "rating": int(r.rating),
        "title": r.title,
        "content": r.content,
        "photos": r.photos or [],
        "status": r.status,
        "moderation_reason": r.moderation_reason,
        "moderated_by": str(r.moderated_by) if r.moderated_by else None,
        "moderated_at": r.moderated_at.isoformat() if r.moderated_at else None,
        "admin_reply": r.admin_reply,
        "replied_by": str(r.replied_by) if r.replied_by else None,
        "replied_at": r.replied_at.isoformat() if r.replied_at else None,
        "sentiment_score": round(float(r.sentiment_score or 50.0), 2),
        "sentiment_label": r.sentiment_label or "neutral",
        "spam_score": round(float(r.spam_score or 0.0), 4),
        "is_spam": bool(r.is_spam),
        "spam_flags": r.spam_flags or [],
        "vibe_dimensions": r.vibe_dimensions or {},
        "vibe_tags": r.vibe_tags or [],
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


async def _sync_legacy_reviews_into_admin_reviews(db: AsyncSession) -> None:
    """
    Ensure existing HotelReview and MarketplaceReviewModel rows are mirrored into
    `admin_reviews` so Flight/Hotel/Tour/Guide/Vehicle/Agency/Destination views stay unified.
    """
    existing_source_ids = set(
        (
            await db.execute(
                select(AdminReview.source_record_id).where(AdminReview.source_record_id.is_not(None))
            )
        )
        .scalars()
        .all()
    )

    created_any = False

    # 1. HotelReview -> AdminReview
    hotel_rows = (
        await db.execute(
            select(HotelReview, Hotel.name)
            .outerjoin(Hotel, HotelReview.hotel_id == Hotel.id)
            .order_by(HotelReview.created_at.desc())
            .limit(200)
        )
    ).all()
    for hr, hotel_name in hotel_rows:
        if hr.id in existing_source_ids:
            continue
        review = AdminReview(
            entity_type="hotel",
            entity_id=hr.hotel_id,
            entity_name=hotel_name or "Partner Hotel",
            user_id=hr.user_id,
            user_name="Verified Guest" if hr.user_id else "Guest",
            is_verified_booking=bool(hr.user_id),
            rating=max(1, min(5, int(round(float(hr.rating or 5))))),
            content=hr.review_text or "Hotel stay review",
            status="pending",
            source_table="hotel_reviews",
            source_record_id=hr.id,
        )
        _enrich_review_with_vibe(review)
        db.add(review)
        existing_source_ids.add(hr.id)
        created_any = True

    # 2. MarketplaceReviewModel (guide/vehicle/tour providers) -> AdminReview
    mkt_rows = (
        await db.execute(
            select(MarketplaceReviewModel, ProviderProfileModel)
            .outerjoin(ProviderProfileModel, MarketplaceReviewModel.provider_id == ProviderProfileModel.id)
            .order_by(MarketplaceReviewModel.created_at.desc())
            .limit(200)
        )
    ).all()
    for mr, prov in mkt_rows:
        if mr.id in existing_source_ids:
            continue
        cat = (getattr(prov, "provider_type", None) or "guide").lower()
        entity_type = cat if cat in REVIEW_ENTITY_TYPES else "guide"
        review = AdminReview(
            entity_type=entity_type,
            entity_id=mr.provider_id,
            entity_name=getattr(prov, "display_name", None) or "Service Provider",
            user_id=mr.reviewer_id,
            user_name="Verified Traveler",
            booking_id=mr.booking_id,
            is_verified_booking=bool(mr.is_verified_booking),
            rating=max(1, min(5, int(round(float(mr.rating or 5))))),
            title=mr.title,
            content=mr.comment,
            photos=mr.photos or [],
            status="approved" if mr.is_published else "hidden",
            source_table="marketplace_reviews",
            source_record_id=mr.id,
        )
        _enrich_review_with_vibe(review)
        db.add(review)
        existing_source_ids.add(mr.id)
        created_any = True

    if created_any:
        await db.flush()


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("", response_model=StandardResponse[Dict[str, Any]])
async def list_admin_reviews(
    entity_type: str = Query("all"),
    verified: Optional[bool] = Query(None),
    status_filter: str = Query("all", alias="status"),
    rating: Optional[int] = Query(None, ge=1, le=5),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: CurrentUser = Depends(require_admin_permission("reviews.view")),
    db: AsyncSession = Depends(get_db),
):
    """
    List reviews across Flight, Hotel, Tour, Guide, Vehicle, Agency, and Destination
    with Verified Booking, status, rating, and text search filters.
    """
    await _sync_legacy_reviews_into_admin_reviews(db)

    stmt = select(AdminReview)
    if entity_type and entity_type.lower() != "all":
        et = entity_type.lower()
        if et not in REVIEW_ENTITY_TYPES:
            raise BadRequestError(f"Unsupported entity_type '{entity_type}'")
        stmt = stmt.where(AdminReview.entity_type == et)

    if verified is not None:
        stmt = stmt.where(AdminReview.is_verified_booking.is_(verified))

    if status_filter and status_filter.lower() != "all":
        st = status_filter.lower()
        if st not in REVIEW_STATUSES:
            raise BadRequestError(f"Unsupported review status '{status_filter}'")
        stmt = stmt.where(AdminReview.status == st)

    if rating is not None:
        stmt = stmt.where(AdminReview.rating == rating)

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                AdminReview.content.ilike(pattern),
                AdminReview.entity_name.ilike(pattern),
                AdminReview.user_name.ilike(pattern),
                AdminReview.title.ilike(pattern),
            )
        )

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar() or 0

    rows = (
        await db.execute(
            stmt.order_by(AdminReview.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()

    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"Retrieved {len(rows)} reviews",
        data={
            "items": [_serialize_review(r) for r in rows],
            "total": int(total),
            "page": page,
            "page_size": page_size,
            "total_pages": max(1, (int(total) + page_size - 1) // page_size),
        },
    )


@router.post("", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_admin_review(
    payload: AdminReviewCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("reviews.moderate")),
    db: AsyncSession = Depends(get_db),
):
    """Create a review record (scored automatically via VibeAnalyzerService)."""
    review = AdminReview(
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        entity_name=payload.entity_name,
        user_id=payload.user_id,
        user_name=payload.user_name,
        user_email=payload.user_email,
        booking_id=payload.booking_id,
        is_verified_booking=payload.is_verified_booking,
        rating=payload.rating,
        title=payload.title,
        content=payload.content,
        photos=payload.photos,
        status=payload.status,
    )
    _enrich_review_with_vibe(review)
    if review.is_spam and payload.status == "pending":
        review.status = "flagged"

    db.add(review)
    await db.flush()
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="REVIEW_CREATED",
        module="REVIEWS",
        entity_type="AdminReview",
        entity_id=str(review.id),
        details={"entity_type": review.entity_type, "rating": review.rating},
        request=request,
    )
    await db.commit()
    await db.refresh(review)

    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Review created and analyzed",
        data=_serialize_review(review),
    )


@router.get("/analytics", response_model=StandardResponse[Dict[str, Any]])
async def get_reviews_analytics(
    entity_type: str = Query("all"),
    verified: Optional[bool] = Query(None),
    current_user: CurrentUser = Depends(require_admin_permission("reviews.view")),
    db: AsyncSession = Depends(get_db),
):
    """
    1-5 star rating distribution + VibeAnalyzerService sentiment, spam score,
    5-dimension travel aspect breakdown, and synthesized vibe tags.
    """
    await _sync_legacy_reviews_into_admin_reviews(db)

    stmt = select(AdminReview)
    if entity_type and entity_type.lower() != "all":
        stmt = stmt.where(AdminReview.entity_type == entity_type.lower())
    if verified is not None:
        stmt = stmt.where(AdminReview.is_verified_booking.is_(verified))

    reviews = (await db.execute(stmt)).scalars().all()
    total = len(reviews)

    star_counts: Dict[str, int] = {"1": 0, "2": 0, "3": 0, "4": 0, "5": 0}
    status_counts: Dict[str, int] = {s: 0 for s in REVIEW_STATUSES}
    entity_counts: Dict[str, int] = {e: 0 for e in REVIEW_ENTITY_TYPES}
    sentiment_counts: Dict[str, int] = {"positive": 0, "neutral": 0, "negative": 0}

    verified_count = 0
    rating_sum = 0
    vibe_input: List[Dict[str, Any]] = []

    for r in reviews:
        star_key = str(max(1, min(5, int(r.rating))))
        star_counts[star_key] += 1
        rating_sum += int(r.rating)
        if r.status in status_counts:
            status_counts[r.status] += 1
        if r.entity_type in entity_counts:
            entity_counts[r.entity_type] += 1
        if r.is_verified_booking:
            verified_count += 1
        s_label = (r.sentiment_label or "neutral").lower()
        sentiment_counts[s_label] = sentiment_counts.get(s_label, 0) + 1
        vibe_input.append({"id": str(r.id), "text": f"{r.title or ''} {r.content}".strip()})

    agg_vibe = VibeAnalyzerService.aggregate_reviews(
        target_id=entity_type or "all",
        reviews=vibe_input,
        target_type=entity_type or "platform",
    )

    avg_spam_score = (
        round(sum(float(r.spam_score or 0.0) for r in reviews) / total, 4) if total > 0 else 0.0
    )
    avg_sentiment_score = (
        round(sum(float(r.sentiment_score or 50.0) for r in reviews) / total, 2) if total > 0 else 50.0
    )

    star_distribution = [
        {
            "stars": star,
            "count": star_counts[str(star)],
            "percentage": round((star_counts[str(star)] / total) * 100.0, 1) if total > 0 else 0.0,
        }
        for star in (5, 4, 3, 2, 1)
    ]

    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Review analytics and VibeAnalyzerService breakdown computed",
        data={
            "total_reviews": total,
            "verified_reviews": verified_count,
            "verified_percentage": round((verified_count / total) * 100.0, 1) if total > 0 else 0.0,
            "average_rating": round(rating_sum / total, 2) if total > 0 else 0.0,
            "star_distribution": star_distribution,
            "star_counts": star_counts,
            "status_breakdown": status_counts,
            "entity_breakdown": entity_counts,
            "vibe_analyzer": {
                "overall_vibe_score": agg_vibe.overall_vibe_score,
                "overall_sentiment": agg_vibe.overall_sentiment,
                "average_sentiment_score": avg_sentiment_score,
                "average_spam_score": avg_spam_score,
                "sentiment_distribution": sentiment_counts,
                "authentic_reviews_count": agg_vibe.authentic_reviews_count,
                "flagged_spam_count": agg_vibe.flagged_spam_count,
                "bot_percentage": agg_vibe.bot_percentage,
                "summary": agg_vibe.summary,
                "dimensions": {
                    dim_name: {
                        "score": round(float(dim_obj.score), 1),
                        "polarity": dim_obj.polarity.value,
                        "confidence": round(float(dim_obj.confidence), 2),
                        "mention_count": int(dim_obj.mention_count),
                    }
                    for dim_name, dim_obj in agg_vibe.dimensions.items()
                },
                "top_vibe_tags": [
                    {
                        "id": tag.id,
                        "tag": tag.tag,
                        "category": tag.category.value,
                        "sentiment": tag.sentiment.value,
                        "confidence": round(float(tag.confidence), 2),
                    }
                    for tag in agg_vibe.vibe_tags[:12]
                ],
            },
        },
    )


async def _apply_review_moderation(
    *,
    review_id: uuid.UUID,
    target_status: str,
    reason: Optional[str],
    actor: CurrentUser,
    request: Request,
    db: AsyncSession,
) -> Dict[str, Any]:
    review = (
        await db.execute(select(AdminReview).where(AdminReview.id == review_id))
    ).scalar_one_or_none()
    if not review:
        raise NotFoundError("Review", review_id)

    now = datetime.now(timezone.utc)
    review.status = target_status
    review.moderation_reason = reason
    review.moderated_by = actor.id
    review.moderated_at = now
    if target_status == "spam":
        review.is_spam = True
        review.spam_score = max(float(review.spam_score or 0.0), 0.9)

    # Mirror status back to marketplace_reviews if linked
    if review.source_table == "marketplace_reviews" and review.source_record_id:
        mr = (
            await db.execute(
                select(MarketplaceReviewModel).where(MarketplaceReviewModel.id == review.source_record_id)
            )
        ).scalar_one_or_none()
        if mr:
            mr.is_published = target_status == "approved"

    await write_admin_audit_log(
        db,
        actor=actor,
        action=f"REVIEW_{target_status.upper()}",
        module="REVIEWS",
        entity_type="AdminReview",
        entity_id=str(review.id),
        details={"entity_type": review.entity_type, "status": target_status, "reason": reason},
        request=request,
    )
    await db.commit()
    await db.refresh(review)
    return _serialize_review(review)


@router.post("/{review_id}/approve", response_model=StandardResponse[Dict[str, Any]])
async def approve_review(
    review_id: uuid.UUID,
    request: Request,
    payload: Optional[ReviewModerationActionRequest] = None,
    current_user: CurrentUser = Depends(require_admin_permission("reviews.moderate")),
    db: AsyncSession = Depends(get_db),
):
    data = await _apply_review_moderation(
        review_id=review_id,
        target_status="approved",
        reason=payload.reason if payload else None,
        actor=current_user,
        request=request,
        db=db,
    )
    return StandardResponse[Dict[str, Any]](success=True, message="Review approved", data=data)


@router.post("/{review_id}/reject", response_model=StandardResponse[Dict[str, Any]])
async def reject_review(
    review_id: uuid.UUID,
    request: Request,
    payload: Optional[ReviewModerationActionRequest] = None,
    current_user: CurrentUser = Depends(require_admin_permission("reviews.moderate")),
    db: AsyncSession = Depends(get_db),
):
    data = await _apply_review_moderation(
        review_id=review_id,
        target_status="rejected",
        reason=payload.reason if payload else "Rejected by moderator",
        actor=current_user,
        request=request,
        db=db,
    )
    return StandardResponse[Dict[str, Any]](success=True, message="Review rejected", data=data)


@router.post("/{review_id}/hide", response_model=StandardResponse[Dict[str, Any]])
async def hide_review(
    review_id: uuid.UUID,
    request: Request,
    payload: Optional[ReviewModerationActionRequest] = None,
    current_user: CurrentUser = Depends(require_admin_permission("reviews.moderate")),
    db: AsyncSession = Depends(get_db),
):
    data = await _apply_review_moderation(
        review_id=review_id,
        target_status="hidden",
        reason=payload.reason if payload else "Hidden from public listing",
        actor=current_user,
        request=request,
        db=db,
    )
    return StandardResponse[Dict[str, Any]](success=True, message="Review hidden", data=data)


@router.post("/{review_id}/flag", response_model=StandardResponse[Dict[str, Any]])
async def flag_review(
    review_id: uuid.UUID,
    request: Request,
    payload: Optional[ReviewModerationActionRequest] = None,
    current_user: CurrentUser = Depends(require_admin_permission("reviews.moderate")),
    db: AsyncSession = Depends(get_db),
):
    data = await _apply_review_moderation(
        review_id=review_id,
        target_status="flagged",
        reason=payload.reason if payload else "Flagged for compliance review",
        actor=current_user,
        request=request,
        db=db,
    )
    return StandardResponse[Dict[str, Any]](success=True, message="Review flagged", data=data)


@router.post("/{review_id}/spam", response_model=StandardResponse[Dict[str, Any]])
async def mark_review_spam(
    review_id: uuid.UUID,
    request: Request,
    payload: Optional[ReviewModerationActionRequest] = None,
    current_user: CurrentUser = Depends(require_admin_permission("reviews.moderate")),
    db: AsyncSession = Depends(get_db),
):
    data = await _apply_review_moderation(
        review_id=review_id,
        target_status="spam",
        reason=payload.reason if payload else "Marked as spam",
        actor=current_user,
        request=request,
        db=db,
    )
    return StandardResponse[Dict[str, Any]](success=True, message="Review marked as spam", data=data)


@router.post("/{review_id}/reply", response_model=StandardResponse[Dict[str, Any]])
async def reply_to_review(
    review_id: uuid.UUID,
    payload: ReviewReplyRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("reviews.moderate")),
    db: AsyncSession = Depends(get_db),
):
    review = (
        await db.execute(select(AdminReview).where(AdminReview.id == review_id))
    ).scalar_one_or_none()
    if not review:
        raise NotFoundError("Review", review_id)

    review.admin_reply = payload.reply_text.strip()
    review.replied_by = current_user.id
    review.replied_at = datetime.now(timezone.utc)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="REVIEW_REPLIED",
        module="REVIEWS",
        entity_type="AdminReview",
        entity_id=str(review.id),
        details={"reply_preview": review.admin_reply[:120]},
        request=request,
    )
    await db.commit()
    await db.refresh(review)

    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Admin reply posted",
        data=_serialize_review(review),
    )


@router.delete("/{review_id}", response_model=StandardResponse[Dict[str, Any]])
async def delete_review(
    review_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("reviews.moderate")),
    db: AsyncSession = Depends(get_db),
):
    review = (
        await db.execute(select(AdminReview).where(AdminReview.id == review_id))
    ).scalar_one_or_none()
    if not review:
        raise NotFoundError("Review", review_id)

    await write_admin_audit_log(
        db,
        actor=current_user,
        action="REVIEW_DELETED",
        module="REVIEWS",
        entity_type="AdminReview",
        entity_id=str(review.id),
        details={"entity_type": review.entity_type, "entity_name": review.entity_name},
        request=request,
    )
    await db.delete(review)
    await db.commit()

    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Review deleted permanently",
        data={"id": str(review_id)},
    )
