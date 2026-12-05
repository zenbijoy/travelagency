"""
Shopno Jatra Standalone Tour Recommendation Microservice (Port 8002).
Runs independently from the core booking API so ML vector ranking, Qdrant retrieval,
Meilisearch lexical search, Open-Meteo weather/marine enrichment, and LinUCB bandit updates
scale horizontally with zero coupling.
"""

from contextlib import asynccontextmanager
import logging
from typing import Any, Dict

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware

from app.core.metrics import PrometheusMetricsMiddleware, metrics_endpoint
from app.core.redis import close_redis_pool, init_redis_pool
from app.schemas.ml import (
    BanditFeedbackRequest,
    MicroservicesHealthResponse,
    RecommendationRequest,
    RecommendationResponse,
)
from app.services.ml_service import ml_recommendation_service

logger = logging.getLogger("tour_recommender_ms")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_redis_pool()
    try:
        await ml_recommendation_service.sync_external_search_indexes()
    except Exception as exc:
        logger.warning(f"Initial external search index sync skipped: {exc}")
    yield
    await close_redis_pool()


app = FastAPI(
    title="Shopno Jatra Tour Recommender Microservice",
    version="4.0.0",
    description="Dedicated multi-stage hybrid tour recommendation microservice (BLAS + Qdrant + Meilisearch + Open-Meteo + LinUCB)",
    lifespan=lifespan,
)
app.add_middleware(PrometheusMetricsMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=512)


@app.get("/metrics")
async def metrics():
    return metrics_endpoint()


@app.get("/health")
async def health() -> Dict[str, Any]:
    ms_health = await ml_recommendation_service.get_microservices_health()
    return {
        "status": "healthy",
        "service": "tour-recommender-microservice",
        "engine_version": "4.0.0-multi-stage-hybrid",
        "dependencies": ms_health.model_dump(),
    }


@app.get("/microservices/health", response_model=MicroservicesHealthResponse)
async def dependencies_health() -> MicroservicesHealthResponse:
    return await ml_recommendation_service.get_microservices_health()


@app.post("/recommend", response_model=RecommendationResponse)
async def recommend(payload: RecommendationRequest) -> RecommendationResponse:
    return await ml_recommendation_service.get_recommendations(payload)


@app.post("/feedback")
async def feedback(payload: BanditFeedbackRequest) -> Dict[str, Any]:
    return await ml_recommendation_service.record_feedback(payload)


@app.post("/index/sync")
async def sync_indexes() -> Dict[str, bool]:
    return await ml_recommendation_service.sync_external_search_indexes()


@app.get("/metrics/summary")
async def metrics_summary() -> Dict[str, Any]:
    return ml_recommendation_service.get_metrics_summary()
