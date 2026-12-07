"""Agency Analytics service.

A focused, agency-facing companion to the 9-domain enterprise analytics
in ``admin_analytics``: it answers, for one date range, *how much* was
sold, *what* sold best, *who* came back, and *which agency* performed
best — with day / week / month granularity and a CSV export.

All figures are computed live from ``Booking``, ``BookingItem`` and
``AgencyCommission`` rows. Cancelled bookings never count as revenue.
No values are hardcoded: an empty database returns honest zeroes.
"""

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agency import AgencyCommission
from app.models.booking import Booking, BookingItem
from app.models.user import Agency


def _parse_dt_bounds(
    date_from: Optional[date], date_to: Optional[date]
) -> tuple[Optional[datetime], Optional[datetime]]:
    start = (
        datetime.combine(date_from, datetime.min.time(), tzinfo=timezone.utc)
        if date_from
        else None
    )
    end = (
        datetime.combine(date_to, datetime.max.time(), tzinfo=timezone.utc)
        if date_to
        else None
    )
    return start, end


def _in_range(
    moment: Optional[datetime],
    start: Optional[datetime],
    end: Optional[datetime],
) -> bool:
    if moment is None:
        return False
    aware = moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
    if start and aware < start:
        return False
    if end and aware > end:
        return False
    return True


def _bucket_label(moment: datetime, granularity: str) -> str:
    if granularity == "weekly":
        iso = moment.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"
    if granularity == "monthly":
        return moment.strftime("%Y-%m")
    return moment.strftime("%Y-%m-%d")


def _bucket_start(moment: datetime, granularity: str) -> datetime:
    if granularity == "weekly":
        monday = moment.date() - timedelta(days=moment.weekday())
        return datetime.combine(monday, datetime.min.time(), tzinfo=timezone.utc)
    if granularity == "monthly":
        return datetime(moment.year, moment.month, 1, tzinfo=timezone.utc)
    return datetime.combine(moment.date(), datetime.min.time(), tzinfo=timezone.utc)


async def _load(
    db: AsyncSession,
    start: Optional[datetime],
    end: Optional[datetime],
    agency_id: Optional[str] = None,
) -> tuple[List[Booking], List[AgencyCommission], List[BookingItem]]:
    bookings = (await db.execute(select(Booking))).scalars().all()
    bookings = [b for b in bookings if _in_range(b.created_at, start, end)]
    if agency_id:
        bookings = [b for b in bookings if str(b.agency_id or "") == agency_id]
    commissions = (await db.execute(select(AgencyCommission))).scalars().all()
    commissions = [c for c in commissions if _in_range(c.created_at, start, end)]
    if agency_id:
        commissions = [c for c in commissions if str(c.agency_id) == agency_id]
    booking_ids = {b.id for b in bookings}
    items = (await db.execute(select(BookingItem))).scalars().all()
    items = [i for i in items if i.booking_id in booking_ids]
    return bookings, commissions, items


def _active(bookings: List[Booking]) -> List[Booking]:
    return [b for b in bookings if (b.status or "") != "cancelled"]


async def compute_summary(
    db: AsyncSession,
    *,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    granularity: str = "daily",
    agency_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Totals + revenue/commission + a time series for the range."""
    if granularity not in ("daily", "weekly", "monthly"):
        granularity = "daily"
    start, end = _parse_dt_bounds(date_from, date_to)
    bookings, commissions, _items = await _load(db, start, end, agency_id)
    active = _active(bookings)

    gross = round(sum(float(b.final_price or 0.0) for b in active), 2)
    commission = round(
        sum(
            float(c.amount or 0.0)
            for c in commissions
            if (c.status or "") != "reversed"
        ),
        2,
    )
    customers = {b.user_id for b in active if b.user_id}

    series: Dict[str, Dict[str, Any]] = {}
    for b in active:
        if not b.created_at:
            continue
        label = _bucket_label(b.created_at, granularity)
        row = series.setdefault(
            label,
            {"period": label, "bookings": 0, "revenue_bdt": 0.0, "commission_bdt": 0.0},
        )
        row["bookings"] += 1
        row["revenue_bdt"] = round(row["revenue_bdt"] + float(b.final_price or 0.0), 2)
    for c in commissions:
        if (c.status or "") == "reversed" or not c.created_at:
            continue
        label = _bucket_label(c.created_at, granularity)
        row = series.setdefault(
            label,
            {"period": label, "bookings": 0, "revenue_bdt": 0.0, "commission_bdt": 0.0},
        )
        row["commission_bdt"] = round(row["commission_bdt"] + float(c.amount or 0.0), 2)

    ordered = sorted(series.values(), key=lambda r: r["period"])
    return {
        "granularity": granularity,
        "date_from": date_from.isoformat() if date_from else None,
        "date_to": date_to.isoformat() if date_to else None,
        "agency_id": agency_id,
        "total_bookings": len(active),
        "cancelled_bookings": len([b for b in bookings if (b.status or "") == "cancelled"]),
        "gross_revenue_bdt": gross,
        "total_commission_bdt": commission,
        "net_revenue_bdt": round(max(0.0, gross - commission), 2),
        "average_booking_value_bdt": round(gross / len(active), 2) if active else 0.0,
        "unique_customers": len(customers),
        "series": ordered,
    }


async def compute_top_lists(
    db: AsyncSession,
    *,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    agency_id: Optional[str] = None,
    limit: int = 10,
) -> Dict[str, Any]:
    """Top destinations, product types, items, flights and hotels."""
    start, end = _parse_dt_bounds(date_from, date_to)
    bookings, _commissions, items = await _load(db, start, end, agency_id)
    active = _active(bookings)

    def ranked(counter: Counter, revenue: Dict[str, float]) -> List[Dict[str, Any]]:
        out = [
            {
                "name": name,
                "bookings": count,
                "revenue_bdt": round(revenue.get(name, 0.0), 2),
            }
            for name, count in counter.most_common(limit)
        ]
        return out

    dest_count: Counter = Counter()
    dest_revenue: Dict[str, float] = defaultdict(float)
    type_count: Counter = Counter()
    type_revenue: Dict[str, float] = defaultdict(float)
    for b in active:
        dest = (b.destination_city or "Unknown").strip() or "Unknown"
        dest_count[dest] += 1
        dest_revenue[dest] += float(b.final_price or 0.0)
        ptype = (b.product_type or "other").strip() or "other"
        type_count[ptype] += 1
        type_revenue[ptype] += float(b.final_price or 0.0)

    item_count: Counter = Counter()
    item_revenue: Dict[str, float] = defaultdict(float)
    for item in items:
        key = f"{item.product_type}: {item.product_name}"
        item_count[key] += int(item.quantity or 1)
        item_revenue[key] += float(item.line_total or 0.0)

    def _filtered_top(product_type: str) -> List[Dict[str, Any]]:
        sub_count: Counter = Counter()
        sub_revenue: Dict[str, float] = defaultdict(float)
        for item in items:
            if (item.product_type or "") != product_type:
                continue
            sub_count[item.product_name] += int(item.quantity or 1)
            sub_revenue[item.product_name] += float(item.line_total or 0.0)
        return ranked(sub_count, sub_revenue)

    return {
        "top_destinations": ranked(dest_count, dest_revenue),
        "top_product_types": ranked(type_count, type_revenue),
        "top_items": ranked(item_count, item_revenue),
        "top_flights": _filtered_top("flight"),
        "top_hotels": _filtered_top("hotel"),
    }


async def compute_retention(
    db: AsyncSession,
    *,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    agency_id: Optional[str] = None,
) -> Dict[str, Any]:
    """New vs returning customers and the repeat-booking rate.

    A customer is *new* when their first-ever booking falls inside the
    range; *returning* when they booked in the range but first booked
    before it. Customers with no booking in the range are not counted.
    """
    start, end = _parse_dt_bounds(date_from, date_to)
    all_bookings = (await db.execute(select(Booking))).scalars().all()
    if agency_id:
        all_bookings = [b for b in all_bookings if str(b.agency_id or "") == agency_id]
    all_bookings = _active(all_bookings)

    first_seen: Dict[Any, datetime] = {}
    for b in sorted(all_bookings, key=lambda x: x.created_at or datetime.min.replace(tzinfo=timezone.utc)):
        if b.user_id and b.user_id not in first_seen and b.created_at:
            first_seen[b.user_id] = b.created_at

    in_range = [b for b in all_bookings if _in_range(b.created_at, start, end)]
    customers_in_range = {b.user_id for b in in_range if b.user_id}
    new_customers = {
        uid for uid in customers_in_range
        if first_seen.get(uid) is not None and _in_range(first_seen[uid], start, end)
    }
    returning_customers = customers_in_range - new_customers

    per_customer_counts = Counter(b.user_id for b in in_range if b.user_id)
    repeat_customers = {uid for uid, n in per_customer_counts.items() if n > 1}
    total = len(customers_in_range)
    return {
        "total_customers": total,
        "new_customers": len(new_customers),
        "returning_customers": len(returning_customers),
        "repeat_customers_in_range": len(repeat_customers),
        "new_customer_share_pct": round((len(new_customers) / total * 100.0), 2) if total else 0.0,
        "returning_customer_share_pct": round((len(returning_customers) / total * 100.0), 2) if total else 0.0,
        "repeat_booking_rate_pct": round((len(repeat_customers) / total * 100.0), 2) if total else 0.0,
        "bookings_in_range": len(in_range),
    }


async def compute_agency_comparison(
    db: AsyncSession,
    *,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    agency_id: Optional[str] = None,
    limit: int = 20,
) -> Dict[str, Any]:
    """Per-agency totals ranked by revenue, with the top performer flagged."""
    start, end = _parse_dt_bounds(date_from, date_to)
    bookings, commissions, _items = await _load(db, start, end, agency_id)
    active = _active(bookings)
    agencies = {a.id: a for a in (await db.execute(select(Agency))).scalars().all()}

    by_agency: Dict[str, Dict[str, Any]] = {}

    def _row(key: str, name: str) -> Dict[str, Any]:
        return by_agency.setdefault(
            key,
            {
                "agency_id": key if key != "direct" else None,
                "agency_name": name,
                "bookings": 0,
                "revenue_bdt": 0.0,
                "commission_bdt": 0.0,
                "customers": set(),
                "repeat_customers": 0,
            },
        )

    for b in active:
        key = str(b.agency_id) if b.agency_id else "direct"
        name = agencies[b.agency_id].name if b.agency_id in agencies else "Direct / Platform"
        row = _row(key, name)
        row["bookings"] += 1
        row["revenue_bdt"] = round(row["revenue_bdt"] + float(b.final_price or 0.0), 2)
        if b.user_id:
            row["customers"].add(b.user_id)
    for c in commissions:
        if (c.status or "") == "reversed":
            continue
        key = str(c.agency_id)
        name = agencies[c.agency_id].name if c.agency_id in agencies else "Unknown agency"
        row = _row(key, name)
        row["commission_bdt"] = round(row["commission_bdt"] + float(c.amount or 0.0), 2)

    per_agency_counts: Dict[str, Counter] = defaultdict(Counter)
    for b in active:
        if b.user_id:
            per_agency_counts[str(b.agency_id) if b.agency_id else "direct"][b.user_id] += 1

    rows: List[Dict[str, Any]] = []
    for key, row in by_agency.items():
        customers = row.pop("customers")
        repeat = sum(1 for n in per_agency_counts.get(key, {}).values() if n > 1)
        rows.append(
            {
                **row,
                "unique_customers": len(customers),
                "repeat_customers": repeat,
                "average_booking_value_bdt": round(
                    row["revenue_bdt"] / row["bookings"], 2
                ) if row["bookings"] else 0.0,
            }
        )
    rows.sort(key=lambda r: r["revenue_bdt"], reverse=True)
    rows = rows[:limit]
    for idx, row in enumerate(rows, start=1):
        row["rank"] = idx
    return {
        "agencies": rows,
        "best_performer": rows[0] if rows else None,
        "total_agencies": len(rows),
    }
