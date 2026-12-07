"""
SuperAdmin Production Monitoring, Incident Command Center & Free Observability Webhooks.

Provides:
1. Live System & Microservices Overview (DB, Redis, Qdrant, Meilisearch, Tour Recommender,
   Prometheus, Grafana, Uptime Kuma, OS/Disk/Memory telemetry).
2. Durable Incident Inbox & Full Crash Diagnostics (`SystemIncident` CRUD + Acknowledge/Resolve).
3. Test Alert Trigger for verifying SuperAdmin notification channels.
4. Automated Webhook Receivers for Prometheus Alertmanager & Uptime Kuma.
"""

from __future__ import annotations

import hmac
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin, require_admin_permission
from app.core.config import settings
from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.core.metrics import collect_runtime_metrics
from app.core.rate_limit import limiter
from app.models.admin_ops import SystemIncident
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services.incident_alert_service import incident_alert_service
from app.tasks.monitoring_tasks import run_system_watchdog_sweep

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/monitoring", tags=["SuperAdmin Monitoring & Crash Alerts"])


class IncidentActionRequest(BaseModel):
    resolution_notes: Optional[str] = Field(None, max_length=1000)


class TestAlertRequest(BaseModel):
    title: str = Field("Test SuperAdmin Crash Alert", max_length=200)
    message: str = Field("Simulated critical service failure for alert pipeline verification.", max_length=1000)
    severity: str = Field("critical", pattern="^(critical|error|warning)$")
    service_name: str = Field("shopno_api", max_length=80)


def _incident_to_dict(inc: SystemIncident, include_traceback: bool = True) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "id": str(inc.id),
        "fingerprint": inc.fingerprint,
        "severity": inc.severity,
        "source": inc.source,
        "status": inc.status,
        "service_name": inc.service_name,
        "title": inc.title,
        "message": inc.message,
        "error_type": inc.error_type,
        "endpoint": inc.endpoint,
        "http_method": inc.http_method,
        "correlation_id": inc.correlation_id,
        "occurrence_count": inc.occurrence_count,
        "system_snapshot": inc.system_snapshot,
        "notified_superadmins": inc.notified_superadmins,
        "last_seen_at": inc.last_seen_at.isoformat() if inc.last_seen_at else None,
        "acknowledged_at": inc.acknowledged_at.isoformat() if inc.acknowledged_at else None,
        "resolved_at": inc.resolved_at.isoformat() if inc.resolved_at else None,
        "resolution_notes": inc.resolution_notes,
        "created_at": inc.created_at.isoformat() if inc.created_at else None,
    }
    if include_traceback:
        data["traceback_text"] = inc.traceback_text
    return data


@router.get("/system-overview", response_model=StandardResponse[Dict[str, Any]])
@limiter.limit("30/minute")
async def get_system_overview(
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("monitoring.view")),
    db: AsyncSession = Depends(get_db),
):
    """Returns full live health status of all microservices, OS telemetry, and open incident counts."""
    watchdog_report = await run_system_watchdog_sweep(db=db, raise_alerts=False)
    open_count = (
        await db.execute(
            select(func.count(SystemIncident.id)).where(SystemIncident.status == "open")
        )
    ).scalar_one() or 0
    critical_open = (
        await db.execute(
            select(func.count(SystemIncident.id)).where(
                SystemIncident.status == "open",
                SystemIncident.severity == "critical",
            )
        )
    ).scalar_one() or 0
    runtime_metrics = await collect_runtime_metrics()
    runtime_metrics["celery"]["dead_letter_count"] = next(
        (
            int(check.get("unresolved_count", 0))
            for check in watchdog_report.get("checks", [])
            if check.get("name") == "notification_dlq"
        ),
        0,
    )

    return StandardResponse(
        success=True,
        message="Production system overview retrieved",
        data={
            **watchdog_report,
            "runtime_metrics": runtime_metrics,
            "open_incidents": int(open_count),
            "critical_open_incidents": int(critical_open),
            "system_snapshot": incident_alert_service.collect_system_snapshot(),
            "observability_stack": {
                "prometheus_url": settings.PROMETHEUS_URL or None,
                "grafana_url": settings.GRAFANA_URL or None,
                "uptime_kuma_url": settings.UPTIME_KUMA_URL or None,
                "ntfy_alerts_configured": bool(settings.NTFY_TOPIC_URL),
                "webhook_alerts_configured": bool(settings.SUPERADMIN_WEBHOOK_URL),
            },
        },
    )


@router.get("/incidents", response_model=StandardResponse[Dict[str, Any]])
@limiter.limit("60/minute")
async def list_incidents(
    request: Request,
    status_filter: Optional[str] = Query(None, alias="status"),
    severity: Optional[str] = Query(None),
    service_name: Optional[str] = Query(None),
    limit: int = Query(30, ge=1, le=100),
    current_user: CurrentUser = Depends(require_admin_permission("monitoring.view")),
    db: AsyncSession = Depends(get_db),
):
    """Lists system crashes and health incidents for SuperAdmin inspection."""
    stmt = select(SystemIncident)
    if status_filter:
        stmt = stmt.where(SystemIncident.status == status_filter)
    if severity:
        stmt = stmt.where(SystemIncident.severity == severity)
    if service_name:
        stmt = stmt.where(SystemIncident.service_name == service_name)
    stmt = stmt.order_by(desc(SystemIncident.last_seen_at)).limit(limit)

    rows = (await db.execute(stmt)).scalars().all()
    return StandardResponse(
        success=True,
        message=f"Retrieved {len(rows)} system incidents",
        data={
            "total": len(rows),
            "items": [_incident_to_dict(r, include_traceback=False) for r in rows],
        },
    )


@router.get("/incidents/{incident_id}", response_model=StandardResponse[Dict[str, Any]])
async def get_incident_detail(
    incident_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("monitoring.view")),
    db: AsyncSession = Depends(get_db),
):
    """Returns full crash traceback, system snapshot, and SuperAdmin notification audit."""
    inc = (
        await db.execute(select(SystemIncident).where(SystemIncident.id == incident_id))
    ).scalars().first()
    if not inc:
        raise NotFoundError("SystemIncident", incident_id)
    return StandardResponse(
        success=True,
        message="Incident diagnostics retrieved",
        data=_incident_to_dict(inc, include_traceback=True),
    )


@router.post("/incidents/{incident_id}/acknowledge", response_model=StandardResponse[Dict[str, Any]])
async def acknowledge_incident(
    incident_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("monitoring.view")),
    db: AsyncSession = Depends(get_db),
):
    inc = (
        await db.execute(select(SystemIncident).where(SystemIncident.id == incident_id))
    ).scalars().first()
    if not inc:
        raise NotFoundError("SystemIncident", incident_id)
    inc.status = "acknowledged"
    inc.acknowledged_by = current_user.id
    inc.acknowledged_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(inc)
    return StandardResponse(
        success=True,
        message="Incident acknowledged",
        data=_incident_to_dict(inc, include_traceback=False),
    )


@router.post("/incidents/{incident_id}/resolve", response_model=StandardResponse[Dict[str, Any]])
async def resolve_incident(
    incident_id: uuid.UUID,
    payload: IncidentActionRequest,
    current_user: CurrentUser = Depends(require_admin_permission("monitoring.view")),
    db: AsyncSession = Depends(get_db),
):
    inc = (
        await db.execute(select(SystemIncident).where(SystemIncident.id == incident_id))
    ).scalars().first()
    if not inc:
        raise NotFoundError("SystemIncident", incident_id)
    inc.status = "resolved"
    inc.resolved_by = current_user.id
    inc.resolved_at = datetime.now(timezone.utc)
    inc.resolution_notes = payload.resolution_notes
    await db.commit()
    await db.refresh(inc)
    return StandardResponse(
        success=True,
        message="Incident marked as resolved",
        data=_incident_to_dict(inc, include_traceback=False),
    )


@router.post("/watchdog/run", response_model=StandardResponse[Dict[str, Any]])
async def trigger_watchdog_sweep(
    current_user: CurrentUser = Depends(require_admin_permission("monitoring.view")),
    db: AsyncSession = Depends(get_db),
):
    """Runs an immediate watchdog sweep across all microservices and alerts SuperAdmin on failures."""
    result = await run_system_watchdog_sweep(db=db, raise_alerts=True)
    return StandardResponse(
        success=True,
        message="Watchdog sweep completed",
        data=result,
    )


@router.post("/test-alert", response_model=StandardResponse[Dict[str, Any]])
async def trigger_test_superadmin_alert(
    payload: TestAlertRequest,
    current_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Triggers a test crash notification across In-App Inbox, WebSocket, Email, and Webhooks."""
    inc = await incident_alert_service.report_incident(
        title=payload.title,
        message=payload.message,
        severity=payload.severity,
        source="superadmin_test",
        service_name=payload.service_name,
        error_type="SimulatedCrashTest",
        endpoint="/api/v1/monitoring/test-alert",
        http_method="POST",
        affected_user_id=current_user.id,
        traceback_text="Simulated stack trace: RuntimeError('SuperAdmin alert verification test')",
        db=db,
        bypass_cooldown=True,
    )
    return StandardResponse(
        success=True,
        message="Test crash alert dispatched to all active SuperAdmins",
        data=_incident_to_dict(inc, include_traceback=True) if inc else {},
    )


@router.post("/webhooks/alertmanager", response_model=StandardResponse[Dict[str, Any]])
async def receive_alertmanager_webhook(
    request: Request,
    x_alertmanager_secret: Optional[str] = Header(None, alias="X-Alertmanager-Secret"),
    db: AsyncSession = Depends(get_db),
):
    """
    Webhook receiver for Prometheus Alertmanager.
    Automatically escalates firing infrastructure/latency/5xx alerts to SuperAdmins.
    """
    expected = (settings.ALERTMANAGER_WEBHOOK_SECRET or "").strip()
    if expected and not hmac.compare_digest(x_alertmanager_secret or "", expected):
        raise PermissionDeniedError("Invalid Alertmanager webhook secret")

    body = await request.json()
    alerts = body.get("alerts") or []
    recorded_ids: List[str] = []

    for alert in alerts:
        status_val = str(alert.get("status", "firing")).lower()
        labels = alert.get("labels") or {}
        annotations = alert.get("annotations") or {}
        alertname = labels.get("alertname", "PrometheusAlert")
        service = labels.get("job") or labels.get("instance") or "cluster"
        sev = str(labels.get("severity", "critical")).lower()
        if sev not in ("critical", "error", "warning"):
            sev = "critical"

        if status_val == "firing":
            inc = await incident_alert_service.report_incident(
                title=f"Prometheus Alert: {alertname}",
                message=annotations.get("description") or annotations.get("summary") or f"Alert {alertname} is firing",
                severity=sev,
                source="prometheus_alertmanager",
                service_name=str(service),
                error_type=alertname,
                extra_context={"labels": labels, "annotations": annotations},
                db=db,
            )
            if inc:
                recorded_ids.append(str(inc.id))

    return StandardResponse(
        success=True,
        message=f"Processed {len(alerts)} Alertmanager events",
        data={"alerts_received": len(alerts), "incidents_recorded": recorded_ids},
    )


@router.post("/webhooks/uptime-kuma", response_model=StandardResponse[Dict[str, Any]])
async def receive_uptime_kuma_webhook(
    request: Request,
    x_uptime_secret: Optional[str] = Header(None, alias="X-Uptime-Secret"),
    db: AsyncSession = Depends(get_db),
):
    """
    Webhook receiver for Uptime Kuma 24/7 health monitor.
    Notifies SuperAdmins immediately when any endpoint or microservice goes DOWN.
    """
    expected = (settings.UPTIME_KUMA_WEBHOOK_SECRET or "").strip()
    if expected and not hmac.compare_digest(x_uptime_secret or "", expected):
        raise PermissionDeniedError("Invalid Uptime Kuma webhook secret")

    body = await request.json()
    heartbeat = body.get("heartbeat") or {}
    monitor = body.get("monitor") or {}
    msg = body.get("msg") or heartbeat.get("msg") or "Uptime Kuma reported service event"
    monitor_name = monitor.get("name") or "monitored_service"
    hb_status = heartbeat.get("status")  # 0 = DOWN, 1 = UP

    inc_id: Optional[str] = None
    if hb_status == 0 or "down" in str(msg).lower():
        inc = await incident_alert_service.report_incident(
            title=f"Uptime Kuma Outage: {monitor_name}",
            message=str(msg),
            severity="critical",
            source="uptime_kuma",
            service_name=str(monitor_name),
            endpoint=monitor.get("url"),
            extra_context={"heartbeat": heartbeat, "monitor": monitor},
            db=db,
        )
        if inc:
            inc_id = str(inc.id)

    return StandardResponse(
        success=True,
        message="Uptime Kuma webhook processed",
        data={"monitor": monitor_name, "incident_id": inc_id},
    )
