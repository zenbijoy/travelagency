"""
Price-watch evaluation trail (Feature 1).

The existing ``PriceAlert`` / ``PriceSnapshot`` models already store watch
rules and fare samples. This module adds only the missing piece: a durable,
per-evaluation record so cooldown / duplicate suppression is provable
instead of relying on ``last_notified_at`` alone.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy import func, BigInteger, Boolean, DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.core.database import Base
from app.models.base import UUIDMixin


class PriceAlertEvaluation(Base, UUIDMixin):
    """One deterministic evaluation of one alert against one snapshot price."""

    __tablename__ = "price_alert_evaluations"

    alert_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("price_alerts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(), nullable=False)
    snapshot_price_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    median_price_paisa: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    rule_triggered: Mapped[str] = mapped_column(Text, default="none", nullable=False)
    triggered: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    suppressed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    suppress_reason: Mapped[str] = mapped_column(Text, default="none", nullable=False)
    notified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    detail: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(), nullable=False)
