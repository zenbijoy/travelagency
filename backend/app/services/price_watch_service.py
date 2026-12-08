"""
Feature 1 -- Price watch: deterministic evaluation + honest forecast.

Rules (mirrors the existing Celery task thresholds in
``app/tasks/price_alert_tasks.py`` so on-demand and scheduled evaluation
agree: 24h dedupe/cooldown, Dhaka quiet hours 22:00-07:00):

* target rule: current price <= target_price_paisa
* drop_percent rule: current price <= median * (1 - drop_percent/100)
* median rule: current price < median of recent snapshots
* A triggered alert is NOT notified again inside the 24h cooldown, and an
  identical (alert, price, rule) evaluation inside 24h is a duplicate.
* Forecast uses ONLY a 7-day moving average + a same-weekday seasonal
  baseline over the last 28 days. It is an estimate with a range, never a
  promise. Fewer than 3 snapshots -> insufficient_data.

All money is integer paisa; statistics use Decimal.
"""

import statistics
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.price_alert import PriceAlert, PriceSnapshot
from app.models.price_watch import PriceAlertEvaluation
from app.repositories.price_alert_repository import build_route_key

COOLDOWN_HOURS = 24
DEDUPE_WINDOW_HOURS = 24
QUIET_START_HOUR = 22  # Asia/Dhaka
QUIET_END_HOUR = 7
MA_WINDOW = 7
SEASONAL_DAYS = 28
MIN_FORECAST_SAMPLES = 3
DHAKA = ZoneInfo("Asia/Dhaka")

DISCLAIMER = (
    "এটি অতীত ভাড়ার moving-average ও seasonal baseline থেকে একটি "
    "পরিসংখ্যানগত অনুমান; দাম কমবে বা বাড়বে তার নিশ্চয়তা দেয় না।"
)


def _ensure_utc(value: Optional[datetime]) -> Optional[datetime]:
    """Attach UTC when a datetime came back naive (e.g. SQLite storage)."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _to_int_paisa(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def moving_average_paisa(prices_paisa: List[int], window: int = MA_WINDOW) -> Optional[int]:
    """Simple moving average of the most recent ``window`` snapshot prices."""
    if not prices_paisa:
        return None
    recent = prices_paisa[-window:]
    return _to_int_paisa(Decimal(sum(recent)) / Decimal(len(recent)))


def median_paisa(prices_paisa: List[int]) -> Optional[int]:
    if not prices_paisa:
        return None
    return _to_int_paisa(Decimal(str(statistics.median(prices_paisa))))


def seasonal_baseline_paisa(
    snapshots: List[PriceSnapshot], target_date, days: int = SEASONAL_DAYS
) -> Optional[int]:
    """Mean price of snapshots taken on the same weekday in the last ``days``."""
    weekday = target_date.weekday()
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    same_weekday = [
        s.lowest_price_paisa
        for s in snapshots
        if s.captured_at is not None
        and _ensure_utc(s.captured_at) >= cutoff
        and _ensure_utc(s.captured_at).weekday() == weekday
    ]
    if len(same_weekday) < 2:
        return None
    return _to_int_paisa(Decimal(sum(same_weekday)) / Decimal(len(same_weekday)))


def forecast_from_snapshots(
    snapshots: List[PriceSnapshot], route_key: str, travel_date, current_price_paisa: int
) -> dict:
    """Honest forecast: moving average blended with the seasonal baseline."""
    prices = [s.lowest_price_paisa for s in sorted(snapshots, key=lambda s: s.captured_at)]
    result = {
        "route_key": route_key,
        "travel_date": travel_date,
        "current_price_paisa": current_price_paisa,
        "estimated_price_paisa": None,
        "lower_bound_paisa": None,
        "upper_bound_paisa": None,
        "moving_average_paisa": moving_average_paisa(prices),
        "seasonal_baseline_paisa": seasonal_baseline_paisa(snapshots, travel_date),
        "median_price_paisa": median_paisa(prices),
        "samples_used": len(prices),
        "verdict": "insufficient_data",
        "confidence": "none",
        "disclaimer": DISCLAIMER,
    }
    if len(prices) < MIN_FORECAST_SAMPLES:
        return result
    ma = Decimal(result["moving_average_paisa"])
    baseline = result["seasonal_baseline_paisa"]
    estimate = ma if baseline is None else (ma * Decimal("0.6") + Decimal(baseline) * Decimal("0.4"))
    spread = Decimal(str(statistics.pstdev(prices))) if len(prices) > 1 else Decimal(0)
    margin = (spread * Decimal("1.96")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    result["estimated_price_paisa"] = _to_int_paisa(estimate)
    result["lower_bound_paisa"] = max(1, _to_int_paisa(estimate - margin))
    result["upper_bound_paisa"] = _to_int_paisa(estimate + margin)
    current = Decimal(current_price_paisa)
    if estimate <= current * Decimal("0.95"):
        result["verdict"] = "WAIT"
    elif estimate >= current * Decimal("1.05"):
        result["verdict"] = "BUY_NOW"
    else:
        result["verdict"] = "STABLE"
    result["confidence"] = "medium" if len(prices) >= 14 else "low"
    return result


def is_in_quiet_hours(now: Optional[datetime] = None) -> bool:
    dhaka_now = (now or datetime.now(timezone.utc)).astimezone(DHAKA)
    hour = dhaka_now.hour
    return hour >= QUIET_START_HOUR or hour < QUIET_END_HOUR


def decide_rule(
    alert: PriceAlert, current_price_paisa: int, median_price: Optional[int]
) -> Tuple[str, bool]:
    """Pure rule decision. Returns (rule_name, triggered)."""
    if alert.target_price_paisa is not None and current_price_paisa <= alert.target_price_paisa:
        return "target", True
    if alert.drop_percent is not None and median_price:
        threshold = Decimal(median_price) * (Decimal(1) - Decimal(str(alert.drop_percent)) / Decimal(100))
        if Decimal(current_price_paisa) <= threshold:
            return "drop_percent", True
    if median_price and current_price_paisa < median_price:
        return "median", True
    return "none", False


class PriceWatchService:
    @staticmethod
    async def load_snapshots(
        db: AsyncSession, route_key: str, travel_date, limit: int = 60
    ) -> List[PriceSnapshot]:
        stmt = (
            select(PriceSnapshot)
            .where(
                PriceSnapshot.route_key == route_key,
                PriceSnapshot.travel_date == travel_date,
            )
            .order_by(PriceSnapshot.captured_at.asc())
            .limit(limit)
        )
        return list((await db.execute(stmt)).scalars().all())

    @staticmethod
    async def record_snapshot(
        db: AsyncSession, route_key: str, travel_date, lowest_price_paisa: int, source: str
    ) -> PriceSnapshot:
        snap = PriceSnapshot(
            route_key=route_key,
            travel_date=travel_date,
            lowest_price_paisa=lowest_price_paisa,
            source=source,
            captured_at=datetime.now(timezone.utc),
        )
        db.add(snap)
        await db.commit()
        await db.refresh(snap)
        return snap

    @staticmethod
    async def forecast(
        db: AsyncSession, route_key: str, travel_date, current_price_paisa: int
    ) -> dict:
        snapshots = await PriceWatchService.load_snapshots(db, route_key, travel_date)
        return forecast_from_snapshots(snapshots, route_key, travel_date, current_price_paisa)

    @staticmethod
    async def evaluate_alert(
        db: AsyncSession,
        alert: PriceAlert,
        current_price_paisa: int,
        now: Optional[datetime] = None,
    ) -> PriceAlertEvaluation:
        """Evaluate one alert, persist the trail, enforce cooldown/duplicate."""
        now = _ensure_utc(now or datetime.now(timezone.utc))
        route_key = build_route_key(alert.service_type, alert.origin, alert.destination)
        snapshots = await PriceWatchService.load_snapshots(db, route_key, alert.travel_date)
        med = median_paisa([s.lowest_price_paisa for s in snapshots])
        rule, triggered = decide_rule(alert, current_price_paisa, med)

        suppressed = False
        reason = "none"
        notified_at = None
        if triggered:
            # Duplicate: same alert + price + rule evaluated inside 24h.
            # Compared in Python (not in SQL) so naive/aware storage
            # differences between SQLite and Postgres cannot hide a dup.
            recent_stmt = select(PriceAlertEvaluation).where(
                PriceAlertEvaluation.alert_id == alert.id,
                PriceAlertEvaluation.triggered.is_(True),
            )
            recent = list((await db.execute(recent_stmt)).scalars().all())
            window_start = now - timedelta(hours=DEDUPE_WINDOW_HOURS)
            duplicate = any(
                _ensure_utc(e.evaluated_at) >= window_start
                and e.snapshot_price_paisa == current_price_paisa
                and e.rule_triggered == rule
                for e in recent
            )
            if duplicate:
                suppressed, reason = True, "duplicate"
            elif alert.last_notified_at and (
                now - _ensure_utc(alert.last_notified_at)
                < timedelta(hours=COOLDOWN_HOURS)
            ):
                suppressed, reason = True, "cooldown"
            elif is_in_quiet_hours(now):
                suppressed, reason = True, "quiet_hours"
            else:
                notified_at = now

        evaluation = PriceAlertEvaluation(
            alert_id=alert.id,
            user_id=alert.user_id,
            evaluated_at=now,
            snapshot_price_paisa=current_price_paisa,
            median_price_paisa=med,
            rule_triggered=rule,
            triggered=triggered,
            suppressed=suppressed,
            suppress_reason=reason,
            notified_at=notified_at,
            detail={"route_key": route_key, "snapshots_used": len(snapshots)},
            created_at=now,
        )
        db.add(evaluation)
        if triggered and not suppressed:
            alert.last_notified_at = now
            alert.status = "triggered"
            db.add(alert)
        await db.commit()
        await db.refresh(evaluation)
        return evaluation

    @staticmethod
    async def get_alert_or_404(db: AsyncSession, alert_id: uuid.UUID, user_id: uuid.UUID) -> PriceAlert:
        alert = (
            await db.execute(
                select(PriceAlert).where(PriceAlert.id == alert_id, PriceAlert.user_id == user_id)
            )
        ).scalar_one_or_none()
        if alert is None:
            raise NotFoundError("PriceAlert", str(alert_id))
        return alert
