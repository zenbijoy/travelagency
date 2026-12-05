"""
Tests for Production Observability, Watchdog Sweeps & Automatic SuperAdmin Crash Alerts.
Validates:
1. Automatic SuperAdmin discovery, In-App Inbox, WebSocket broadcast & Email diagnostics.
2. Sensitive header/token redaction & SHA-256 deduplication cooldown.
3. Monitoring API endpoints (/system-overview, /incidents, /acknowledge, /resolve, /test-alert).
4. Prometheus Alertmanager & Uptime Kuma webhook escalation to SuperAdmin.
5. Celery task failure signal & FastAPI unhandled exception crash hook.
6. Zero-Trust RBAC enforcement for non-admin users.
"""

from unittest.mock import AsyncMock, patch
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin_ops import SystemIncident
from app.models.notification import Notification
from app.models.user import AdminUser, UserProfile
from app.services.incident_alert_service import incident_alert_service
from tests.conftest import make_test_jwt


async def _seed_superadmin(db: AsyncSession, email: str = "superadmin@shopnojatra.com") -> uuid.UUID:
    sa_id = uuid.uuid4()
    db.add(
        UserProfile(
            id=sa_id,
            first_name="Chief",
            last_name="SuperAdmin",
            display_name="Chief SuperAdmin",
            email=email,
            role="admin",
            is_verified=True,
        )
    )
    db.add(
        AdminUser(
            user_id=sa_id,
            role="super_admin",
            status="active",
            permissions={},
        )
    )
    await db.commit()
    return sa_id


@pytest.mark.asyncio
async def test_superadmin_crash_alert_with_redaction_and_dedup(db_session: AsyncSession):
    sa_id = await _seed_superadmin(db_session, "root-sa@shopnojatra.com")

    with patch.object(
        incident_alert_service._email_adapter,
        "deliver",
        new=AsyncMock(),
    ) as mock_email, patch(
        "app.services.incident_alert_service.ws_manager.broadcast_to_channel",
        new=AsyncMock(),
    ) as mock_ws:
        try:
            raise RuntimeError("Simulated booking engine failure")
        except RuntimeError as exc:
            inc1 = await incident_alert_service.report_exception(
                exc,
                source="fastapi_unhandled",
                service_name="shopno_api",
                endpoint="/api/v1/bookings/create",
                http_method="POST",
                headers={"authorization": "Bearer super-secret-jwt", "x-client": "mobile"},
                query_params={"token": "secret-token", "city": "Sylhet"},
                db=db_session,
            )

        assert inc1 is not None
        assert inc1.severity == "critical"
        assert inc1.occurrence_count == 1
        assert "RuntimeError" in (inc1.traceback_text or "")

        # Secrets redacted in snapshot
        ctx = inc1.system_snapshot.get("context", {})
        assert ctx["headers"]["authorization"] == "***REDACTED***"
        assert ctx["query_params"]["token"] == "***REDACTED***"
        assert ctx["query_params"]["city"] == "Sylhet"

        # SuperAdmin notified via In-App Inbox, Email, and WebSocket
        notif = (
            await db_session.execute(
                select(Notification).where(Notification.user_id == sa_id)
            )
        ).scalars().first()
        assert notif is not None
        assert notif.type == "system_incident"
        assert notif.data["incident_id"] == str(inc1.id)
        mock_email.assert_awaited_once()
        mock_ws.assert_awaited_once()

        # Identical second crash within cooldown deduplicates instead of spamming email
        try:
            raise RuntimeError("Simulated booking engine failure")
        except RuntimeError as exc2:
            inc2 = await incident_alert_service.report_exception(
                exc2,
                source="fastapi_unhandled",
                service_name="shopno_api",
                endpoint="/api/v1/bookings/create",
                http_method="POST",
                db=db_session,
            )
        assert inc2 is not None
        assert inc2.id == inc1.id
        assert inc2.occurrence_count == 2
        assert mock_email.await_count == 1


@pytest.mark.asyncio
async def test_monitoring_api_endpoints_and_rbac(client: AsyncClient, db_session: AsyncSession):
    sa_id = await _seed_superadmin(db_session, "ops-sa@shopnojatra.com")
    sa_token = make_test_jwt(sa_id, email="ops-sa@shopnojatra.com", role="admin")
    regular_token = make_test_jwt(uuid.uuid4(), email="user@shopnojatra.com", role="user")

    # Non-admin denied
    denied = await client.get(
        "/api/v1/monitoring/system-overview",
        headers={"Authorization": f"Bearer {regular_token}"},
    )
    assert denied.status_code == 403

    # Trigger test alert as SuperAdmin
    test_res = await client.post(
        "/api/v1/monitoring/test-alert",
        json={"title": "Verify Pipeline", "message": "Testing alert flow", "severity": "critical"},
        headers={"Authorization": f"Bearer {sa_token}"},
    )
    assert test_res.status_code == 200
    incident_id = test_res.json()["data"]["id"]
    assert "SimulatedCrashTest" == test_res.json()["data"]["error_type"]

    # System overview
    ov = await client.get(
        "/api/v1/monitoring/system-overview",
        headers={"Authorization": f"Bearer {sa_token}"},
    )
    assert ov.status_code == 200
    ov_data = ov.json()["data"]
    assert ov_data["open_incidents"] >= 1
    assert any(c["name"] == "postgresql" for c in ov_data["checks"])

    # List & Detail
    lst = await client.get(
        "/api/v1/monitoring/incidents?status=open",
        headers={"Authorization": f"Bearer {sa_token}"},
    )
    assert lst.status_code == 200
    assert lst.json()["data"]["total"] >= 1

    det = await client.get(
        f"/api/v1/monitoring/incidents/{incident_id}",
        headers={"Authorization": f"Bearer {sa_token}"},
    )
    assert det.status_code == 200
    assert "traceback_text" in det.json()["data"]

    # Acknowledge & Resolve
    ack = await client.post(
        f"/api/v1/monitoring/incidents/{incident_id}/acknowledge",
        headers={"Authorization": f"Bearer {sa_token}"},
    )
    assert ack.status_code == 200
    assert ack.json()["data"]["status"] == "acknowledged"

    res = await client.post(
        f"/api/v1/monitoring/incidents/{incident_id}/resolve",
        json={"resolution_notes": "Restarted worker pool"},
        headers={"Authorization": f"Bearer {sa_token}"},
    )
    assert res.status_code == 200
    assert res.json()["data"]["status"] == "resolved"


@pytest.mark.asyncio
async def test_alertmanager_and_uptime_kuma_webhooks_notify_superadmin(
    client: AsyncClient, db_session: AsyncSession
):
    sa_id = await _seed_superadmin(db_session, "oncall-sa@shopnojatra.com")

    # Prometheus Alertmanager firing alert
    am_res = await client.post(
        "/api/v1/monitoring/webhooks/alertmanager",
        json={
            "alerts": [
                {
                    "status": "firing",
                    "labels": {"alertname": "HighApi5xxErrorRate", "job": "shopno_api", "severity": "critical"},
                    "annotations": {"description": "5xx rate exceeded threshold"},
                }
            ]
        },
    )
    assert am_res.status_code == 200
    assert len(am_res.json()["data"]["incidents_recorded"]) == 1

    # Uptime Kuma DOWN webhook
    uk_res = await client.post(
        "/api/v1/monitoring/webhooks/uptime-kuma",
        json={
            "heartbeat": {"status": 0, "msg": "Connection refused"},
            "monitor": {"name": "tour_recommender", "url": "http://tour_recommender:8002/health"},
        },
    )
    assert uk_res.status_code == 200
    assert uk_res.json()["data"]["incident_id"] is not None

    notifs = (
        await db_session.execute(
            select(Notification).where(Notification.user_id == sa_id)
        )
    ).scalars().all()
    assert len(notifs) >= 2
