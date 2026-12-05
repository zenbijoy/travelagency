"""
Automatic Crash, Incident & Watchdog Alerting Service for SuperAdmins.

Whenever an unhandled exception, database fault, Celery worker failure,
microservice crash, Prometheus Alertmanager webhook, or Uptime Kuma downtime
occurs, this service:
1. Captures full sanitized diagnostics (traceback, endpoint, correlation ID,
   OS/disk/memory snapshot, microservice states) with secrets redacted.
2. Deduplicates alert storms via SHA-256 fingerprinting & cooldown windows.
3. Persists a durable `SystemIncident` record.
4. Automatically notifies ALL active `super_admin` users across free channels:
   - Real-time WebSocket push (`superadmin:incidents`)
   - Persistent In-App Notification Inbox (`notifications` table)
   - HTML Diagnostics Email (`EmailDeliveryAdapter`)
   - Free Webhook / Push (`ntfy.sh` / Discord / Slack / Telegram via `NTFY_TOPIC_URL` & `SUPERADMIN_WEBHOOK_URL`)
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import logging
import os
import platform
import shutil
import socket
import time
import traceback as tb_module
from typing import Any, Dict, List, Optional, Sequence
import uuid

import httpx
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.logging import get_correlation_id
from app.models.admin_ops import SystemIncident
from app.models.notification import Notification
from app.models.user import AdminUser, UserProfile
from app.notifications.delivery.email import EmailDeliveryAdapter
from app.websockets.connection_manager import ws_manager

logger = logging.getLogger(__name__)

SENSITIVE_KEYS = {
    "authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "password",
    "secret",
    "token",
    "access_token",
    "refresh_token",
    "private_key",
    "webhook_secret",
}


class IncidentAlertService:
    """Centralized crash & health-degradation alerting service for SuperAdmins."""

    def __init__(self) -> None:
        self._cooldown_cache: Dict[str, float] = {}
        self._email_adapter = EmailDeliveryAdapter()

    @staticmethod
    def compute_fingerprint(
        source: str,
        service_name: str,
        endpoint: Optional[str],
        error_type: Optional[str],
        title: str,
    ) -> str:
        raw = f"{source}|{service_name}|{endpoint or '-'}|{error_type or '-'}|{title[:120]}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def sanitize_mapping(data: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        if not data:
            return {}
        clean: Dict[str, Any] = {}
        for k, v in data.items():
            key_lower = str(k).lower()
            if any(s in key_lower for s in SENSITIVE_KEYS):
                clean[str(k)] = "***REDACTED***"
            elif isinstance(v, dict):
                clean[str(k)] = IncidentAlertService.sanitize_mapping(v)
            else:
                clean[str(k)] = str(v)[:500] if v is not None else None
        return clean

    @staticmethod
    def collect_system_snapshot(extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Collects lightweight OS, disk, memory, and runtime telemetry with zero external deps."""
        disk_info: Dict[str, Any] = {}
        try:
            usage = shutil.disk_usage(os.getcwd())
            disk_info = {
                "total_gb": round(usage.total / (1024 ** 3), 2),
                "used_gb": round(usage.used / (1024 ** 3), 2),
                "free_gb": round(usage.free / (1024 ** 3), 2),
                "used_percent": round((usage.used / max(1, usage.total)) * 100.0, 2),
            }
        except Exception:
            pass

        mem_info: Dict[str, Any] = {}
        try:
            if os.path.exists("/proc/meminfo"):
                with open("/proc/meminfo", "r", encoding="utf-8") as f:
                    lines = {
                        line.split(":")[0]: int(line.split(":")[1].strip().split()[0])
                        for line in f
                        if ":" in line
                    }
                total_kb = lines.get("MemTotal", 0)
                avail_kb = lines.get("MemAvailable", 0)
                if total_kb > 0:
                    used_kb = max(0, total_kb - avail_kb)
                    mem_info = {
                        "total_mb": round(total_kb / 1024.0, 1),
                        "available_mb": round(avail_kb / 1024.0, 1),
                        "used_percent": round((used_kb / total_kb) * 100.0, 2),
                    }
        except Exception:
            pass

        snapshot: Dict[str, Any] = {
            "hostname": socket.gethostname(),
            "pid": os.getpid(),
            "environment": settings.ENVIRONMENT,
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "captured_at_utc": datetime.now(timezone.utc).isoformat(),
            "disk": disk_info,
            "memory": mem_info,
        }
        if extra:
            snapshot["context"] = IncidentAlertService.sanitize_mapping(extra)
        return snapshot

    async def _discover_superadmins(self, db: AsyncSession) -> List[Dict[str, Any]]:
        """
        Discovers all active `super_admin` recipients (user_id + email + name).
        Falls back to active `admin` accounts if no explicit `super_admin` row exists,
        and merges `settings.SUPERADMIN_ALERT_EMAILS`.
        """
        recipients: List[Dict[str, Any]] = []
        seen_ids: set[uuid.UUID] = set()
        seen_emails: set[str] = set()

        stmt = (
            select(AdminUser, UserProfile)
            .outerjoin(UserProfile, AdminUser.user_id == UserProfile.id)
            .where(
                AdminUser.status == "active",
                AdminUser.role.in_(["super_admin"]),
            )
        )
        rows = (await db.execute(stmt)).all()

        if not rows:
            fallback_stmt = (
                select(AdminUser, UserProfile)
                .outerjoin(UserProfile, AdminUser.user_id == UserProfile.id)
                .where(
                    AdminUser.status == "active",
                    AdminUser.role == "admin",
                )
            )
            rows = (await db.execute(fallback_stmt)).all()

        for admin_row, profile_row in rows:
            if admin_row.user_id in seen_ids:
                continue
            seen_ids.add(admin_row.user_id)
            email = profile_row.email if profile_row else None
            name = (
                (profile_row.display_name or profile_row.first_name)
                if profile_row
                else "SuperAdmin"
            )
            if email:
                seen_emails.add(email.lower())
            recipients.append(
                {
                    "user_id": admin_row.user_id,
                    "email": email,
                    "name": name or "SuperAdmin",
                    "role": admin_row.role,
                }
            )

        for cfg_email in settings.SUPERADMIN_ALERT_EMAILS or []:
            e_clean = (cfg_email or "").strip()
            if e_clean and e_clean.lower() not in seen_emails:
                seen_emails.add(e_clean.lower())
                recipients.append(
                    {
                        "user_id": None,
                        "email": e_clean,
                        "name": "Configured SuperAdmin",
                        "role": "super_admin",
                    }
                )

        return recipients

    async def _dispatch_external_webhooks(self, payload: Dict[str, Any]) -> Dict[str, str]:
        """Sends free push alerts to ntfy.sh / Discord / Slack / Telegram if configured."""
        results: Dict[str, str] = {}
        if settings.ENVIRONMENT.lower() == "testing":
            return results

        summary_text = (
            f"[{payload['severity'].upper()}] {payload['service_name']}: {payload['title']}\n"
            f"Source: {payload['source']}\n"
            f"Endpoint: {payload.get('http_method') or ''} {payload.get('endpoint') or 'N/A'}\n"
            f"Correlation ID: {payload.get('correlation_id') or 'N/A'}\n"
            f"Details: {payload['message'][:400]}"
        )

        async with httpx.AsyncClient(timeout=2.5) as client:
            if settings.NTFY_TOPIC_URL:
                try:
                    r = await client.post(
                        settings.NTFY_TOPIC_URL,
                        content=summary_text.encode("utf-8"),
                        headers={
                            "Title": f"ShopnoJatra {payload['severity'].upper()}: {payload['title'][:80]}",
                            "Priority": "urgent" if payload["severity"] == "critical" else "high",
                            "Tags": "rotating_light,warning",
                        },
                    )
                    results["ntfy"] = f"http_{r.status_code}"
                except Exception as exc:
                    results["ntfy"] = f"failed:{exc}"

            if settings.SUPERADMIN_WEBHOOK_URL:
                try:
                    webhook_body = {
                        "content": summary_text,  # Discord compatible
                        "text": summary_text,     # Slack compatible
                        "incident": payload,
                    }
                    r = await client.post(settings.SUPERADMIN_WEBHOOK_URL, json=webhook_body)
                    results["webhook"] = f"http_{r.status_code}"
                except Exception as exc:
                    results["webhook"] = f"failed:{exc}"

        return results

    async def report_incident(
        self,
        *,
        title: str,
        message: str,
        severity: str = "critical",
        source: str = "fastapi_unhandled",
        service_name: str = "shopno_api",
        error_type: Optional[str] = None,
        endpoint: Optional[str] = None,
        http_method: Optional[str] = None,
        correlation_id: Optional[str] = None,
        affected_user_id: Optional[uuid.UUID] = None,
        traceback_text: Optional[str] = None,
        extra_context: Optional[Dict[str, Any]] = None,
        db: Optional[AsyncSession] = None,
        bypass_cooldown: bool = False,
    ) -> Optional[SystemIncident]:
        """
        Records a system incident and automatically dispatches full diagnostic alerts
        to all active SuperAdmins via In-App Inbox, WebSocket, Email, and Webhooks.
        """
        if not settings.ENABLE_AUTO_SUPERADMIN_ALERTS:
            return None

        corr_id = correlation_id or get_correlation_id()
        fingerprint = self.compute_fingerprint(source, service_name, endpoint, error_type, title)
        now = datetime.now(timezone.utc)
        snapshot = self.collect_system_snapshot(extra_context)
        truncated_tb = traceback_text[-6000:] if traceback_text else None

        owns_session = db is None
        session: Optional[AsyncSession] = db
        try:
            if owns_session:
                session = AsyncSessionLocal()

            assert session is not None
            cooldown_secs = max(10, int(settings.INCIDENT_ALERT_COOLDOWN_SECONDS or 300))
            cutoff = now - timedelta(seconds=cooldown_secs)

            existing = (
                await session.execute(
                    select(SystemIncident)
                    .where(
                        SystemIncident.fingerprint == fingerprint,
                        SystemIncident.status == "open",
                        SystemIncident.last_seen_at >= cutoff,
                    )
                    .order_by(desc(SystemIncident.created_at))
                )
            ).scalars().first()

            if existing and not bypass_cooldown:
                existing.occurrence_count += 1
                existing.last_seen_at = now
                existing.system_snapshot = snapshot
                if truncated_tb:
                    existing.traceback_text = truncated_tb
                await session.commit()
                await session.refresh(existing)

                await ws_manager.broadcast_to_channel(
                    "superadmin:incidents",
                    {
                        "type": "incident_recurred",
                        "incident_id": str(existing.id),
                        "severity": existing.severity,
                        "service_name": existing.service_name,
                        "title": existing.title,
                        "occurrence_count": existing.occurrence_count,
                        "correlation_id": corr_id,
                        "timestamp": now.isoformat(),
                    },
                )
                return existing

            superadmins = await self._discover_superadmins(session)
            notified_summary: Dict[str, Any] = {
                "in_app_user_ids": [],
                "emails": [],
                "websocket_channel": "superadmin:incidents",
                "external_webhooks": {},
            }

            incident = SystemIncident(
                fingerprint=fingerprint,
                severity=severity,
                source=source,
                status="open",
                service_name=service_name,
                title=title[:240],
                message=message[:2000],
                error_type=error_type,
                endpoint=endpoint,
                http_method=http_method,
                correlation_id=corr_id,
                affected_user_id=affected_user_id,
                traceback_text=truncated_tb,
                system_snapshot=snapshot,
                notified_superadmins=notified_summary,
                occurrence_count=1,
                last_seen_at=now,
            )
            session.add(incident)
            await session.flush()

            diag_body = (
                f"Severity: {severity.upper()} | Service: {service_name} | Source: {source}\n"
                f"Endpoint: {http_method or '-'} {endpoint or 'N/A'}\n"
                f"Error Type: {error_type or 'N/A'}\n"
                f"Correlation ID: {corr_id}\n"
                f"Host: {snapshot.get('hostname')} (PID {snapshot.get('pid')})\n"
                f"Message: {message}\n"
            )
            if truncated_tb:
                diag_body += f"\nTraceback (tail):\n{truncated_tb[-1800:]}"

            # 1. Persistent In-App Inbox Notification for each active SuperAdmin
            for sa in superadmins:
                uid = sa.get("user_id")
                if uid is not None:
                    notif = Notification(
                        user_id=uid,
                        recipient_id=uid,
                        title=f"[{severity.upper()}] {service_name}: {title[:120]}",
                        message=diag_body[:1500],
                        type="system_incident",
                        priority="urgent" if severity == "critical" else "high",
                        channels=["in_app", "email", "websocket"],
                        data={
                            "incident_id": str(incident.id),
                            "severity": severity,
                            "source": source,
                            "service_name": service_name,
                            "endpoint": endpoint,
                            "http_method": http_method,
                            "error_type": error_type,
                            "correlation_id": corr_id,
                            "system_snapshot": snapshot,
                            "traceback_preview": (truncated_tb or "")[-1000:],
                        },
                    )
                    session.add(notif)
                    notified_summary["in_app_user_ids"].append(str(uid))

                # 2. Email alert with full diagnostic details
                email_addr = sa.get("email")
                if email_addr:
                    try:
                        await self._email_adapter.deliver(
                            recipient=email_addr,
                            title=f"[ShopnoJatra {severity.upper()}] {service_name}: {title[:100]}",
                            body=diag_body,
                            data={
                                "cta_label": "Open SuperAdmin Incident Console",
                                "deep_link": f"/admin/monitoring/incidents/{incident.id}",
                            },
                        )
                        notified_summary["emails"].append(email_addr)
                    except Exception as mail_err:
                        logger.warning(f"SuperAdmin email alert error: {mail_err}")

            # 3. External free webhook / ntfy.sh push
            ws_payload = {
                "type": "system_incident",
                "incident_id": str(incident.id),
                "severity": severity,
                "source": source,
                "service_name": service_name,
                "title": title,
                "message": message,
                "error_type": error_type,
                "endpoint": endpoint,
                "http_method": http_method,
                "correlation_id": corr_id,
                "traceback_preview": (truncated_tb or "")[-1000:],
                "system_snapshot": snapshot,
                "timestamp": now.isoformat(),
            }
            notified_summary["external_webhooks"] = await self._dispatch_external_webhooks(ws_payload)
            incident.notified_superadmins = notified_summary

            await session.commit()
            await session.refresh(incident)

            # 4. Real-Time WebSocket Broadcast to SuperAdmin Dashboard
            await ws_manager.broadcast_to_channel("superadmin:incidents", ws_payload)
            return incident
        except Exception as exc:
            logger.error(f"IncidentAlertService failed to record incident safely: {exc}", exc_info=True)
            if session is not None and owns_session:
                try:
                    await session.rollback()
                except Exception:
                    pass
            return None
        finally:
            if session is not None and owns_session:
                await session.close()

    async def report_exception(
        self,
        exc: BaseException,
        *,
        source: str = "fastapi_unhandled",
        service_name: str = "shopno_api",
        severity: str = "critical",
        endpoint: Optional[str] = None,
        http_method: Optional[str] = None,
        headers: Optional[Dict[str, Any]] = None,
        query_params: Optional[Dict[str, Any]] = None,
        correlation_id: Optional[str] = None,
        db: Optional[AsyncSession] = None,
    ) -> Optional[SystemIncident]:
        tb_str = "".join(tb_module.format_exception(type(exc), exc, exc.__traceback__))
        return await self.report_incident(
            title=f"{type(exc).__name__} on {endpoint or service_name}",
            message=str(exc) or repr(exc),
            severity=severity,
            source=source,
            service_name=service_name,
            error_type=type(exc).__name__,
            endpoint=endpoint,
            http_method=http_method,
            correlation_id=correlation_id,
            traceback_text=tb_str,
            extra_context={
                "headers": headers or {},
                "query_params": query_params or {},
            },
            db=db,
        )


incident_alert_service = IncidentAlertService()
