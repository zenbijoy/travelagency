"""
FastAPI Endpoints for Machine Learning & Multi-Stage Hybrid Recommendation Engine (v4.0).
Features rate limiting, Pydantic v2 validation, SIMD ORJSON serialization,
free OSS microservice orchestration (Qdrant, Meilisearch, Open-Meteo, Photon),
and optional remote tour_recommender microservice delegation with circuit-breaker fallback.
"""

import logging
from typing import Any, Dict, List

import httpx
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin
from app.schemas.user import CurrentUser
from app.core.config import settings
from app.core.rate_limit import limiter
from app.schemas.common import StandardResponse
from app.schemas.ml import (
    BanditArmState,
    BanditFeedbackRequest,
    CatalogItemType,
    LinUCBArmState,
    MicroservicesHealthResponse,
    RecommendationFeatureTaxonomy,
    RecommendationRequest,
    RecommendationResponse,
)
from app.services.ml_service import ml_recommendation_service
from app.services.recommendation_microservices import MicroserviceCircuitBreaker

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ml", tags=["Machine Learning Recommendations"])
_remote_recommender_breaker = MicroserviceCircuitBreaker("tour-recommender-ms", failure_threshold=3, recovery_seconds=30.0)


async def _recommend_with_microservice_delegation(rec_request: RecommendationRequest) -> RecommendationResponse:
    """
    Delegates to the standalone `tour_recommender` microservice if `RECOMMENDER_MICROSERVICE_URL`
    is configured and healthy; falls back seamlessly to in-process v4.0 engine.
    """
    ms_url = (settings.RECOMMENDER_MICROSERVICE_URL or "").strip().rstrip("/")
    if ms_url and not _remote_recommender_breaker.is_open():
        try:
            async with httpx.AsyncClient(timeout=settings.RECOMMENDER_TIMEOUT_SECONDS) as client:
                resp = await client.post(f"{ms_url}/recommend", json=rec_request.model_dump(mode="json"))
                if resp.status_code == 200:
                    payload = resp.json()
                    data = payload.get("data", payload)
                    _remote_recommender_breaker.record_success()
                    parsed = RecommendationResponse.model_validate(data)
                    if "tour-recommender-microservice" not in parsed.microservices_used:
                        parsed.microservices_used.append("tour-recommender-microservice")
                    return parsed
        except Exception as exc:
            logger.debug(f"Remote tour_recommender microservice fallback to in-process: {exc}")
            _remote_recommender_breaker.record_failure()

    return await ml_recommendation_service.get_recommendations(rec_request)


@router.post("/recommend", response_model=StandardResponse[RecommendationResponse])
@limiter.limit("60/minute")
async def get_recommendations(
    request: Request,
    rec_request: RecommendationRequest,
):
    """
    Score destinations, hotels, and tours across 40 behavioral/contextual parameters,
    64D semantic embeddings, BM25+ lexical matching, LinUCB & Thompson Sampling bandits,
    and Open-Meteo weather/marine safety enrichment.
    """
    response = await _recommend_with_microservice_delegation(rec_request)
    return StandardResponse[RecommendationResponse](
        success=True,
        message="Recommendations scored and retrieved successfully",
        data=response,
    )


@router.post("/tours/recommend", response_model=StandardResponse[RecommendationResponse])
@limiter.limit("60/minute")
async def get_tour_recommendations(
    request: Request,
    rec_request: RecommendationRequest,
):
    """
    Dedicated multi-stage Tour Recommendation endpoint.
    Automatically targets CatalogItemType.TOUR with bilingual Banglish/English NLP parsing,
    live Open-Meteo weather & marine safety guardrails, Haversine distance, LinUCB, and MMR diversity.
    """
    tour_req = rec_request.model_copy(update={"item_type": CatalogItemType.TOUR})
    response = await _recommend_with_microservice_delegation(tour_req)
    return StandardResponse[RecommendationResponse](
        success=True,
        message="Tour recommendations scored via multi-stage hybrid engine",
        data=response,
    )


@router.post("/cold-start", response_model=StandardResponse[RecommendationResponse])
@limiter.limit("60/minute")
async def get_cold_start_recommendations(
    request: Request,
    item_type: CatalogItemType = Query(CatalogItemType.DESTINATION, description="Catalog item type"),
    limit: int = Query(6, ge=1, le=20),
):
    """
    Cold-start recommendation endpoint powered by Thompson Sampling multi-armed bandit.
    Samples regional posterior probabilities (Cox's Bazar, Sylhet, Sajek, Sundarbans).
    """
    rec_request = RecommendationRequest(
        item_type=item_type,
        limit=limit,
        is_cold_start=True,
    )
    response = await _recommend_with_microservice_delegation(rec_request)
    return StandardResponse[RecommendationResponse](
        success=True,
        message="Cold-start recommendations generated via Thompson Sampling bandit",
        data=response,
    )


@router.post("/feedback", response_model=StandardResponse[Dict[str, Any]])
@limiter.limit("120/minute")
async def record_bandit_feedback(
    request: Request,
    feedback: BanditFeedbackRequest,
):
    """
    Record user interaction feedback to update Thompson Sampling Beta distributions
    and Disjoint LinUCB contextual ridge parameters.
    """
    result = await ml_recommendation_service.record_feedback(feedback)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Bandit feedback updated successfully",
        data=result,
    )


@router.get("/bandit-arms", response_model=StandardResponse[List[BanditArmState]])
@limiter.limit("60/minute")
async def get_bandit_arm_states(
    request: Request,
    current_user: CurrentUser = Depends(require_admin),
):
    """Retrieve live states of Thompson Sampling regional bandit arms."""
    states = ml_recommendation_service.get_bandit_diagnostic_states()
    return StandardResponse[List[BanditArmState]](
        success=True,
        message="Bandit arm diagnostic states retrieved",
        data=states,
    )


@router.get("/linucb-arms", response_model=StandardResponse[List[LinUCBArmState]])
@limiter.limit("60/minute")
async def get_linucb_arm_states(request: Request):
    """Retrieve live feature weights of Contextual LinUCB bandit arms."""
    states = ml_recommendation_service.get_linucb_diagnostic_states()
    return StandardResponse[List[LinUCBArmState]](
        success=True,
        message="Contextual LinUCB arm states retrieved",
        data=states,
    )


@router.post("/sync-catalog", response_model=StandardResponse[Dict[str, Any]])
@limiter.limit("10/minute")
async def sync_catalog_and_indexes(
    request: Request,
    current_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Hydrates live DB tours/destinations and pushes vectors/docs to Qdrant & Meilisearch."""
    added = await ml_recommendation_service.hydrate_from_db(db)
    sync_status = await ml_recommendation_service.sync_external_search_indexes()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Catalog hydrated and synced to free search microservices",
        data={"db_items_added": added, **sync_status},
    )


@router.get("/microservices/health", response_model=StandardResponse[MicroservicesHealthResponse])
@limiter.limit("60/minute")
async def get_ml_microservices_health(request: Request):
    """Inspects health and fallback readiness of Qdrant, Meilisearch, Open-Meteo, Photon, and Core Ranker."""
    health = await ml_recommendation_service.get_microservices_health()
    return StandardResponse[MicroservicesHealthResponse](
        success=True,
        message="Recommendation microservices health retrieved",
        data=health,
    )


@router.get("/metrics/summary", response_model=StandardResponse[Dict[str, Any]])
@limiter.limit("60/minute")
async def get_ml_metrics_summary(
    request: Request,
    current_user: CurrentUser = Depends(require_admin),
):
    """Retrieve recommendation engine latency, cache hit rate, and microservice usage metrics."""
    summary = ml_recommendation_service.get_metrics_summary()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="ML recommendation engine metrics retrieved",
        data=summary,
    )


@router.post("/vectorize", response_model=StandardResponse[Dict[str, Any]])
@limiter.limit("60/minute")
async def vectorize_taxonomy(
    request: Request,
    taxonomy: RecommendationFeatureTaxonomy,
):
    """Validates and vectorizes the 40-parameter taxonomy into a normalized float64 vector."""
    vec = taxonomy.to_vector()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="40-parameter taxonomy serialized into vector",
        data={
            "dimension": len(vec),
            "vector": vec.tolist(),
            "parameter_keys": RecommendationFeatureTaxonomy.get_parameter_keys(),
        },
    )
