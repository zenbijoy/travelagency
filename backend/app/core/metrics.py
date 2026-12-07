"""
Prometheus Observability, Latency Histograms & Performance Metrics.
Exposes real-time throughput, p50/p95/p99 latencies, cache ratios, and connection pool telemetry.
"""

import asyncio
import os
import time

import psutil
from fastapi import Request, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from redis.exceptions import RedisError
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.config import settings
from app.core.redis import get_redis

# 1. Latency Histogram (p50, p90, p95, p99 monitoring)
HTTP_REQUEST_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint", "status_code"],
    buckets=[0.002, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0],
)

# 2. Total Request Throughput Counter
HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests processed",
    ["method", "endpoint", "status_code"],
)

# 3. Hybrid Cache Telemetry
CACHE_OPERATIONS = Counter(
    "cache_operations_total",
    "Cache lookups partitioned by tier and outcome",
    ["tier", "operation", "status"],  # tier: l1, l2 | status: hit, miss, set
)

# 4. Fintech Webhook Settlement Latency
PAYMENT_SETTLEMENT_DURATION = Histogram(
    "payment_webhook_settlement_seconds",
    "Latency of atomic webhook processing (booking + commission + loyalty)",
    ["provider", "status"],
    buckets=[0.01, 0.025, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0],
)

# 5. Active Database Pool Gauges
DB_POOL_ACTIVE_CONNECTIONS = Gauge(
    "db_pool_active_connections",
    "Current active database connections checked out from asyncpg pool",
)


class PrometheusMetricsMiddleware(BaseHTTPMiddleware):
    """Measures latency and throughput across every incoming request."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Skip metrics endpoint to avoid self-measurement loop
        if request.url.path == "/metrics":
            return await call_next(request)

        start_time = time.perf_counter()
        status_code = 500

        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            duration = time.perf_counter() - start_time
            # Normalize path for high-cardinality protection
            endpoint = request.url.path
            if endpoint.startswith("/api/v1/bookings/"):
                endpoint = "/api/v1/bookings/{id}"
            elif endpoint.startswith("/api/v1/hotels/"):
                endpoint = "/api/v1/hotels/{id}"
            elif endpoint.startswith("/api/v1/flights/"):
                endpoint = "/api/v1/flights/{id}"

            HTTP_REQUEST_DURATION.labels(
                method=request.method,
                endpoint=endpoint,
                status_code=status_code,
            ).observe(duration)

            HTTP_REQUESTS_TOTAL.labels(
                method=request.method,
                endpoint=endpoint,
                status_code=status_code,
            ).inc()


def metrics_endpoint() -> Response:
    """FastAPI endpoint serving Prometheus text format."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


def _host_resource_metrics() -> dict:
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(os.getcwd())
    return {
        "cpu_percent": round(psutil.cpu_percent(interval=0.1), 2),
        "memory_percent": round(memory.percent, 2),
        "memory_used_bytes": memory.used,
        "memory_total_bytes": memory.total,
        "disk_percent": round(disk.percent, 2),
        "disk_used_bytes": disk.used,
        "disk_total_bytes": disk.total,
    }


def _http_request_metrics() -> dict:
    request_count = 0.0
    error_count = 0.0
    duration_sum = 0.0
    duration_count = 0.0
    buckets: dict[float, float] = {}

    for metric in REGISTRY.collect():
        for sample in metric.samples:
            if sample.name == "http_requests_total":
                request_count += sample.value
                if int(sample.labels.get("status_code", "0")) >= 500:
                    error_count += sample.value
            elif sample.name == "http_request_duration_seconds_sum":
                duration_sum += sample.value
            elif sample.name == "http_request_duration_seconds_count":
                duration_count += sample.value
            elif sample.name == "http_request_duration_seconds_bucket":
                bound = sample.labels.get("le")
                if bound is not None:
                    buckets[float(bound)] = buckets.get(float(bound), 0.0) + sample.value

    p95_latency_ms = 0.0
    if duration_count:
        target = duration_count * 0.95
        finite_bounds = [bound for bound in buckets if bound != float("inf")]
        for bound, count in sorted(buckets.items()):
            if bound != float("inf") and count >= target:
                p95_latency_ms = round(bound * 1000, 2)
                break
        else:
            if finite_bounds:
                p95_latency_ms = round(max(finite_bounds) * 1000, 2)

    return {
        "request_count": int(request_count),
        "error_count": int(error_count),
        "error_rate_percent": round(error_count / request_count * 100, 2) if request_count else 0.0,
        "average_latency_ms": round(duration_sum / duration_count * 1000, 2) if duration_count else 0.0,
        "p95_latency_ms": p95_latency_ms,
    }


async def collect_runtime_metrics() -> dict:
    """Collect live host, Redis, Celery broker, and Prometheus HTTP telemetry."""
    host = await asyncio.to_thread(_host_resource_metrics)
    redis_metrics = {"status": "disabled", "latency_ms": None, "used_memory_bytes": None, "connected_clients": None}
    cache_redis = None

    cache_redis = await get_redis()
    if cache_redis is not None:
        started = time.perf_counter()
        try:
            await cache_redis.ping()
            info = await cache_redis.info("memory")
            clients = await cache_redis.info("clients")
            redis_metrics = {
                "status": "healthy",
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                "used_memory_bytes": info.get("used_memory"),
                "connected_clients": clients.get("connected_clients"),
            }
        except RedisError as exc:
            redis_metrics = {
                "status": "unavailable",
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                "error": type(exc).__name__,
            }
    elif settings.REDIS_URL:
        redis_metrics["status"] = "unavailable"

    celery_metrics = {"status": "unavailable", "queue_depths": {}, "total_queue_depth": 0}
    broker = None
    try:
        import redis.asyncio as redis

        from app.tasks.celery_app import celery_app

        broker = redis.from_url(
            settings.CELERY_BROKER_URL,
            socket_connect_timeout=0.75,
            socket_timeout=0.75,
            decode_responses=True,
        )
        queue_names = {
            str(celery_app.conf.task_default_queue or "celery"),
            "default",
            "celery",
        }
        queue_depths = {name: int(await broker.llen(name)) for name in sorted(queue_names)}
        celery_metrics = {
            "status": "healthy",
            "queue_depths": queue_depths,
            "total_queue_depth": sum(queue_depths.values()),
        }
    except (RedisError, ValueError) as exc:
        celery_metrics["error"] = type(exc).__name__
    finally:
        if broker is not None:
            await broker.aclose()

    return {
        "server": host,
        "redis": redis_metrics,
        "celery": celery_metrics,
        "api": _http_request_metrics(),
    }
