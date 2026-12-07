"""
Celery Scheduled Email Reports Worker.
Builds scheduled reports (CSV / Excel .xlsx / PDF) and delivers them via EmailDeliveryAdapter.
"""

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.admin_analytics import ReportBuildRequest, build_custom_report_data
from app.core.database import AsyncSessionLocal
from app.core.exceptions import NotFoundError
from app.models.analytics_report import ReportExportLog, ScheduledReport
from app.notifications.delivery.email import EmailDeliveryAdapter
from app.services.report_export_service import (
    build_csv_bytes,
    build_excel_xlsx_bytes,
    build_pdf_bytes,
)
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _run_single_schedule(session: AsyncSession, sched: ScheduledReport) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    cfg = dict(sched.config or {})
    req = ReportBuildRequest(
        dataset=sched.report_type,
        name=sched.name,
        dimensions=cfg.get("dimensions", []),
        metrics=cfg.get("metrics", []),
        filters=cfg.get("filters", {}),
        limit=int(cfg.get("limit", 500)),
    )
    report = await build_custom_report_data(session, req)
    fmt = (sched.export_format or "csv").lower()

    if fmt == "csv":
        payload_bytes = build_csv_bytes(report["columns"], report["rows"], title=report["title"])
    elif fmt in ("excel", "xlsx"):
        payload_bytes = build_excel_xlsx_bytes(
            report["columns"], report["rows"], sheet_name=sched.report_type, title=report["title"]
        )
    else:
        payload_bytes = build_pdf_bytes(
            report["columns"], report["rows"], title=report["title"], summary=report["summary"]
        )

    adapter = EmailDeliveryAdapter()
    delivered_to: List[str] = []
    failed_to: List[str] = []

    summary_lines = [f"{k}: {v}" for k, v in (report.get("summary") or {}).items()]
    body_text = (
        f"Scheduled Report: {sched.name}\n"
        f"Dataset: {sched.report_type} | Format: {fmt.upper()} | Rows: {report['row_count']} | Bytes: {len(payload_bytes)}\n\n"
        + "\n".join(summary_lines)
    )

    for recipient in sched.recipients or []:
        res = await adapter.deliver(
            recipient=recipient,
            title=f"[Shopno Jatra Report] {sched.name}",
            body=body_text,
        )
        if res.success:
            delivered_to.append(recipient)
        else:
            failed_to.append(recipient)

    delta = timedelta(days=1 if sched.frequency == "daily" else 7 if sched.frequency == "weekly" else 30)
    sched.last_run_at = now
    sched.next_run_at = now + delta
    sched.last_status = "sent" if delivered_to and not failed_to else ("partial" if delivered_to else "failed")

    session.add(
        ReportExportLog(
            report_name=f"{sched.name} (Scheduled)",
            report_type=sched.report_type,
            export_format=fmt,
            row_count=report["row_count"],
            config={"schedule_id": str(sched.id), "delivered_to": delivered_to},
            generated_by=sched.created_by,
        )
    )

    return {
        "schedule_id": str(sched.id),
        "name": sched.name,
        "row_count": report["row_count"],
        "bytes": len(payload_bytes),
        "delivered_to": delivered_to,
        "failed_to": failed_to,
        "status": sched.last_status,
    }


async def execute_scheduled_report_async(schedule_id: str, db: Optional[AsyncSession] = None) -> Dict[str, Any]:
    own_session = db is None
    session = db or AsyncSessionLocal()
    try:
        sid = uuid.UUID(str(schedule_id))
        sched = (await session.execute(select(ScheduledReport).where(ScheduledReport.id == sid))).scalar_one_or_none()
        if not sched:
            raise NotFoundError("ScheduledReport", sid)
        res = await _run_single_schedule(session, sched)
        if own_session:
            await session.commit()
        else:
            await session.flush()
        return res
    finally:
        if own_session:
            await session.close()


async def dispatch_due_scheduled_reports_async(db: Optional[AsyncSession] = None) -> Dict[str, Any]:
    own_session = db is None
    session = db or AsyncSessionLocal()
    now = datetime.now(timezone.utc)
    results: List[Dict[str, Any]] = []
    try:
        schedules = (
            await session.execute(select(ScheduledReport).where(ScheduledReport.is_active.is_(True)))
        ).scalars().all()

        for sched in schedules:
            due = sched.next_run_at
            if due is not None:
                aware_due = due if due.tzinfo else due.replace(tzinfo=timezone.utc)
                if aware_due > now:
                    continue
            results.append(await _run_single_schedule(session, sched))

        if own_session:
            await session.commit()
        else:
            await session.flush()
        return {"processed": len(results), "results": results}
    finally:
        if own_session:
            await session.close()


@celery_app.task(name="dispatch_scheduled_reports_task")
def dispatch_scheduled_reports_task() -> Dict[str, Any]:
    return asyncio.run(dispatch_due_scheduled_reports_async())
