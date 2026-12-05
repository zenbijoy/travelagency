"""
Continuous Production Health Watchdog Tasks (Celery Beat + On-Demand).
Monitors PostgreSQL, Redis, Qdrant, Meilisearch, Tour Recommender, Notification DLQ,
and disk thresholds, automatically alerting SuperAdmins on degradation or crash.
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import time
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine
from app.core.redis import get_redis
from app.models.notification import NotificationDLQ
from app.services.incident_alert_service import incident_alert_service
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _probe_http_service(name: str, url: str, timeout: float = 1.5) -> Dict[str, Any]:
    if not url:
        return {"name": name, "status": "not_configured", "healthy": True}
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(url)
            lat = round((time.perf_counter() - t0) * 1000, 2)
            ok = 200 <= resp.status_code < 400
            return {
                "name": name,
                "url": url,
                "status": "healthy" if ok else f"http_{resp.status_code}",
                "healthy": ok,
                "latency_ms": lat,
            }
    except Exception as exc:
        return {
            "name": name,
            "url": url,
            "status": "unreachable",
            "healthy": False,
            "error": str(exc),
        }


async def run_system_watchdog_sweep(
    db: Optional[AsyncSession] = None,
    *,
    raise_alerts: bool = True,
) -> Dict[str, Any]:
    """
    Executes a comprehensive health sweep across core databases, caches,
    free microservices, DLQ backlog, and disk capacity.
    """
    owns_session = db is None
    session = db or AsyncSessionLocal()
    checks: List[Dict[str, Any]] = []
    incidents_triggered: List[str] = []

    try:
        # 1. PostgreSQL / Primary DB check
        t0 = time.perf_counter()
        try:
            await session.execute(text("SELECT 1"))
            checks.append({
                "name": "postgresql",
                "status": "healthy",
                "healthy": True,
                "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            })
        except Exception as db_err:
            checks.append({
                "name": "postgresql",
                "status": "down",
                "healthy": False,
                "error": str(db_err),
            })
            if raise_alerts:
                inc = await incident_alert_service.report_incident(
                    title="PostgreSQL Primary Database Unreachable",
                    message=f"Watchdog DB ping failed: {db_err}",
                    severity="critical",
                    source="watchdog",
                    service_name="postgres",
                    error_type=type(db_err).__name__,
                    db=session if not owns_session else None,
                )
                if inc:
                    incidents_triggered.append(str(inc.id))

        # 2. Redis check
        redis_client = await get_redis()
        if settings.REDIS_URL:
            if redis_client:
                try:
                    t1 = time.perf_counter()
                    await redis_client.ping()
                    checks.append({
                        "name": "redis",
                        "status": "healthy",
                        "healthy": True,
                        "latency_ms": round((time.perf_counter() - t1) * 1000, 2),
                    })
                except Exception as r_err:
                    checks.append({"name": "redis", "status": "degraded", "healthy": False, "error": str(r_err)})
                    if raise_alerts:
                        inc = await incident_alert_service.report_incident(
                            title="Redis Cache & Broker Degraded",
                            message=f"Redis ping failed: {r_err}",
                            severity="error",
                            source="watchdog",
                            service_name="redis",
                            error_type=type(r_err).__name__,
                            db=session if not owns_session else None,
                        )
                        if inc:
                            incidents_triggered.append(str(inc.id))
            else:
                checks.append({"name": "redis", "status": "disconnected_l1_fallback", "healthy": False})
        else:
            checks.append({"name": "redis", "status": "local_l1_mode", "healthy": True})

        # 3. Free OSS Microservices (HTTP probes)
        http_probes = await asyncio.gather(
            _probe_http_service("tour_recommender", f"{settings.RECOMMENDER_MICROSERVICE_URL.rstrip('/')}/health" if settings.RECOMMENDER_MICROSERVICE_URL else ""),
            _probe_http_service("qdrant", f"{settings.QDRANT_URL.rstrip('/')}/healthz" if settings.QDRANT_URL else ""),
            _probe_http_service("meilisearch", f"{settings.MEILISEARCH_URL.rstrip('/')}/health" if settings.MEILISEARCH_URL else ""),
            _probe_http_service("prometheus", f"{settings.PROMETHEUS_URL.rstrip('/')}/-/healthy" if settings.PROMETHEUS_URL else ""),
            _probe_http_service("grafana", f"{settings.GRAFANA_URL.rstrip('/')}/api/health" if settings.GRAFANA_URL else ""),
            _probe_http_service("uptime_kuma", settings.UPTIME_KUMA_URL or ""),
        )
        for probe in http_probes:
            checks.append(probe)
            if not probe["healthy"] and raise_alerts:
                inc = await incident_alert_service.report_incident(
                    title=f"Microservice Down: {probe['name']}",
                    message=f"Health probe to {probe.get('url')} failed ({probe.get('error') or probe.get('status')})",
                    severity="error",
                    source="watchdog",
                    service_name=probe["name"],
                    endpoint=probe.get("url"),
                    db=session if not owns_session else None,
                )
                if inc:
                    incidents_triggered.append(str(inc.id))

        # 4. Unresolved Notification DLQ backlog check
        try:
            dlq_count = (
                await session.execute(
                    select(func.count(NotificationDLQ.id)).where(
                        NotificationDLQ.resolution_status == "unresolved"
                    )
                )
            ).scalar_one() or 0
            checks.append({"name": "notification_dlq", "unresolved_count": int(dlq_count), "healthy": dlq_count < 25})
            if dlq_count >= 25 and raise_alerts:
                inc = await incident_alert_service.report_incident(
                    title="Notification DLQ Backlog Threshold Exceeded",
                    message=f"{dlq_count} unresolved notification deliveries in Dead-Letter Queue.",
                    severity="warning",
                    source="watchdog",
                    service_name="notification_worker",
                    db=session if not owns_session else None,
                )
                if inc:
                    incidents_triggered.append(str(inc.id))
        except Exception:
            pass

        # 5. Disk saturation check (>90%)
        try:
            usage = shutil.disk_usage(os.getcwd())
            used_pct = round((usage.used / max(1, usage.total)) * 100.0, 2)
            disk_ok = used_pct < 90.0
            checks.append({"name": "disk_space", "used_percent": used_pct, "healthy": disk_ok})
            if not disk_ok and raise_alerts:
                inc = await incident_alert_service.report_incident(
                    title="High Disk Usage Alert (>90%)",
                    message=f"Host disk utilization is at {used_pct}%.",
                    severity="critical",
                    source="watchdog",
                    service_name="host_infra",
                    db=session if not owns_session else None,
                )
                if inc:
                    incidents_triggered.append(str(inc.id))
        except Exception:
            pass

        overall_healthy = all(c.get("healthy", True) for c in checks)
        return {
            "overall_status": "healthy" if overall_healthy else "degraded",
            "checks": checks,
            "incidents_triggered": incidents_triggered,
        }
    finally:
        if owns_session:
            await session.close()


@celery_app.task(name="system_watchdog_sweep_task")
def system_watchdog_sweep_task() -> Dict[str, Any]:
    """Celery Beat periodic task running every 60 seconds to detect crashes & outages."""
    try:
        loop = asyncio.get_running_loop()
        return loop.run_until_complete(run_system_watchdog_sweep())
    except RuntimeError:
        return asyncio.run(run_system_watchdog_sweep())
