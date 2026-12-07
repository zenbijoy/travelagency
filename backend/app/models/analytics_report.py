"""
Scheduled Analytics Reports & Export Audit Models.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import Boolean, DateTime, Integer, JSON, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class ScheduledReport(Base, UUIDMixin, TimestampMixin):
    """Persisted Celery scheduled email report configuration."""

    __tablename__ = "scheduled_reports"

    name: Mapped[str] = mapped_column(Text, nullable=False)
    report_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    export_format: Mapped[str] = mapped_column(Text, default="csv", nullable=False)  # csv, excel, pdf
    frequency: Mapped[str] = mapped_column(Text, default="weekly", nullable=False)  # daily, weekly, monthly
    recipients: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    config: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)


class ReportExportLog(Base, UUIDMixin):
    """Export history record for generated CSV, Excel, and PDF reports."""

    __tablename__ = "report_export_logs"

    report_name: Mapped[str] = mapped_column(Text, nullable=False)
    report_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    export_format: Mapped[str] = mapped_column(Text, nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    config: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    generated_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )
