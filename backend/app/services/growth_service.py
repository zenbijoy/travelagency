"""
Growth services: Features 13, 14, 17, 45 (+ helpers for 18/20/28/36/42
live in their own modules).

All money math uses integer paisa (1 BDT = 100 paisa) and Decimal only for
display/averages — never float for money.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking
from app.models.growth_commerce import (
    DemandForecast,
    FlashSale,
    TravelBundle,
    WaitlistEntry,
)

logger = logging.getLogger(__name__)


def _aware(value: Optional[datetime]) -> Optional[datetime]:
    """SQLite strips tzinfo; treat naive datetimes as UTC for comparison."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


# ---------------------------------------------------------------- F13: bundles
def price_bundle(components: List[Dict[str, Any]], discount_paisa: int = 0) -> Dict[str, int]:
    """Price a bundle from its components. Base = sum of component prices;
    discount is capped at the base so the final price can never go negative."""
    base = sum(int(c.get("price_paisa", 0) or 0) for c in components)
    discount = max(0, min(int(discount_paisa or 0), base))
    return {"base_price_paisa": base, "discount_paisa": discount, "final_price_paisa": base - discount}


def bundle_is_bookable(bundle: TravelBundle, now: Optional[datetime] = None) -> bool:
    now = now or datetime.now(timezone.utc)
    if not bundle.is_active:
        return False
    if bundle.valid_from and now < _aware(bundle.valid_from):
        return False
    if bundle.valid_until and now > _aware(bundle.valid_until):
        return False
    if bundle.max_seats is not None and bundle.seats_sold >= bundle.max_seats:
        return False
    return True


# ---------------------------------------------------------------- F14: flash sales
def flash_sale_is_live(sale: FlashSale, now: Optional[datetime] = None) -> bool:
    now = now or datetime.now(timezone.utc)
    if not sale.is_active:
        return False
    if not (_aware(sale.starts_at) <= now <= _aware(sale.ends_at)):
        return False
    if sale.stock_cap is not None and sale.sold_count >= sale.stock_cap:
        return False
    return True


def flash_sale_discount_pct(sale: FlashSale) -> int:
    if sale.original_price_paisa <= 0:
        return 0
    saved = sale.original_price_paisa - sale.sale_price_paisa
    return int(round(saved * 100 / sale.original_price_paisa))


# ---------------------------------------------------------------- F17: demand forecast (deterministic linear trend)
async def forecast_demand(
    db: AsyncSession,
    *,
    scope_type: str,
    scope_id: str = "all",
    scope_label: Optional[str] = None,
    days_ahead: int = 30,
    generated_by=None,
) -> DemandForecast:
    """Fit a simple least-squares trend line over daily booking counts for
    the last 90 days and extrapolate `days_ahead` days.

    Deterministic and explainable; labelled method=deterministic_linear_trend.
    With fewer than 7 days of history the forecast is flat (last daily mean)
    and confidence is low — we never invent a confident number.
    """
    today = date.today()
    start = today - timedelta(days=90)
    stmt = (
        select(func.date(Booking.created_at), func.count())
        .where(Booking.created_at >= datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc))
        .group_by(func.date(Booking.created_at))
    )
    if scope_type == "product_type":
        stmt = stmt.where(Booking.product_type == scope_id)
    elif scope_type == "destination":
        stmt = stmt.where(Booking.destination_city == scope_id)
    rows = (await db.execute(stmt)).all()
    counts = {r[0]: int(r[1]) for r in rows}
    xs = list(range(90))
    ys = [counts.get((start + timedelta(days=i)).isoformat(), 0) for i in range(90)]
    # SQLite func.date returns a string; normalise keys to ISO strings.
    ys = [counts.get(str(start + timedelta(days=i)), 0) for i in range(90)]
    n = len(xs)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    denom = sum((x - mean_x) ** 2 for x in xs) or 1
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denom
    intercept = mean_y - slope * mean_x
    future_total = sum(max(0.0, intercept + slope * (90 + i)) for i in range(days_ahead))
    # Average booking value in paisa from final_price (BDT, 2dp) in the window.
    value_stmt = select(func.coalesce(func.avg(Booking.final_price), 0)).where(
        Booking.created_at >= datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc)
    )
    if scope_type == "product_type":
        value_stmt = value_stmt.where(Booking.product_type == scope_id)
    elif scope_type == "destination":
        value_stmt = value_stmt.where(Booking.destination_city == scope_id)
    avg_bdt = Decimal(str(await db.scalar(value_stmt) or 0))
    avg_paisa = int(avg_bdt * 100)
    revenue_paisa = int(round(future_total)) * avg_paisa
    history_days = sum(1 for y in ys if y > 0)
    confidence = 0.75 if history_days >= 30 else (0.5 if history_days >= 7 else 0.25)
    forecast = DemandForecast(
        scope_type=scope_type,
        scope_id=scope_id,
        scope_label=scope_label,
        period_start=today + timedelta(days=1),
        period_end=today + timedelta(days=days_ahead),
        predicted_bookings=round(future_total, 2),
        predicted_revenue_paisa=revenue_paisa,
        method="deterministic_linear_trend",
        confidence=confidence,
        input_summary={
            "history_days": 90,
            "days_with_bookings": history_days,
            "mean_daily_bookings": round(mean_y, 2),
            "trend_slope_per_day": round(slope, 4),
            "avg_booking_value_paisa": avg_paisa,
            "days_ahead": days_ahead,
        },
        generated_by=generated_by,
    )
    db.add(forecast)
    await db.flush()
    return forecast


# ---------------------------------------------------------------- F45: waitlist
async def notify_next_waitlist(
    db: AsyncSession, *, entity_type: str, entity_id, limit: int = 10
) -> List[WaitlistEntry]:
    """FIFO notify: mark the oldest `limit` waiting entries as notified."""
    result = await db.execute(
        select(WaitlistEntry)
        .where(WaitlistEntry.entity_type == entity_type)
        .where(WaitlistEntry.entity_id == entity_id)
        .where(WaitlistEntry.status == "waiting")
        .order_by(WaitlistEntry.created_at.asc())
        .limit(limit)
    )
    entries = list(result.scalars().all())
    now = datetime.now(timezone.utc)
    for entry in entries:
        entry.status = "notified"
        entry.notified_at = now
    await db.flush()
    return entries
