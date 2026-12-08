"""
Feature 7 -- Weather-based packing lists.

Two data sources, kept visibly separate:

* ``forecast`` -- a ``WeatherProvider`` (interface below). Today only a
  deterministic mock is wired in; a live provider is BLOCKED until one is
  configured, and the response says so instead of passing climate off as
  a forecast.
* ``climate`` -- a static monthly baseline for Bangladeshi destinations
  (typical min/max temperature and rainy days). This is what the list
  falls back to, labelled ``source_kind="climate"``.

Packing rules are deterministic functions of the numbers used, and the
snapshot of those numbers is stored on the list.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.packing import PackingItem, PackingList

FORECAST_PROVIDER_CONFIGURED = False
FORECAST_BLOCKED_REASON = (
    "কোনো লাইভ আবহাওয়া প্রোভাইডার কনফিগার করা নেই; পূর্বাভাসের বদলে "
    "জলবায়ু baseline ব্যবহার করা হয়েছে।"
)

# destination (lowercase key) -> month (1-12) -> (temp_min_c, temp_max_c, rainy_days)
CLIMATE_BASELINE: Dict[str, Dict[int, tuple]] = {
    "cox's bazar": {m: (21, 30, 12 if m in (6, 7, 8) else 3) for m in range(1, 13)},
    "saint martin": {m: (21, 30, 10 if m in (6, 7, 8) else 2) for m in range(1, 13)},
    "sajek": {m: (12, 24, 14 if m in (6, 7, 8) else 4) for m in range(1, 13)},
    "bandarban": {m: (14, 27, 13 if m in (6, 7, 8) else 4) for m in range(1, 13)},
    "sylhet": {m: (13, 30, 15 if m in (6, 7, 8) else 4) for m in range(1, 13)},
    "dhaka": {m: (15, 32, 12 if m in (6, 7, 8) else 2) for m in range(1, 13)},
}
DEFAULT_CLIMATE = {m: (18, 30, 8 if m in (6, 7, 8) else 3) for m in range(1, 13)}


class WeatherProvider(Protocol):
    provider_name: str

    async def fetch_forecast(self, destination: str, start_date, end_date) -> Optional[Dict[str, Any]]:
        """Return {temp_min_c, temp_max_c, rain_probability_pct, condition}
        or None when unavailable. Must never fabricate a forecast."""


class MockWeatherProvider:
    """Deterministic canned forecast, labelled mock, for tests and demos."""

    provider_name = "mock"

    async def fetch_forecast(self, destination: str, start_date, end_date) -> Optional[Dict[str, Any]]:
        key = destination.strip().lower()
        baseline = CLIMATE_BASELINE.get(key, DEFAULT_CLIMATE)[start_date.month]
        return {
            "temp_min_c": baseline[0],
            "temp_max_c": baseline[1],
            "rain_probability_pct": 70 if baseline[2] >= 10 else 20,
            "condition": "rain likely" if baseline[2] >= 10 else "mostly dry",
            "is_mock": True,
            "provider": "mock",
        }


def climate_snapshot(destination: str, start_date, end_date) -> Dict[str, Any]:
    key = destination.strip().lower()
    table = CLIMATE_BASELINE.get(key, DEFAULT_CLIMATE)
    months = sorted({d.month for d in (start_date, end_date)})
    mins = [table[m][0] for m in months]
    maxs = [table[m][1] for m in months]
    rainy = max(table[m][2] for m in months)
    return {
        "temp_min_c": min(mins),
        "temp_max_c": max(maxs),
        "rainy_days_in_month": rainy,
        "rain_probability_pct": 70 if rainy >= 10 else 20,
        "condition": "monsoon season" if rainy >= 10 else "mostly dry",
        "is_mock": False,
        "provider": "climate_baseline",
    }


def build_packing_items(snapshot: Dict[str, Any], destination: str) -> List[Dict[str, Any]]:
    """Deterministic rules from the weather numbers actually used."""
    items: List[Dict[str, Any]] = [
        {"name": "পাসপোর্ট / এনআইডি ও টিকিট", "category": "documents",
         "required": True, "reason": "ভ্রমণের জন্য আবশ্যক কাগজপত্র"},
        {"name": "হালকা সুতির পোশাক", "category": "clothing",
         "required": True, "reason": f"সর্বোচ্চ তাপমাত্রা {snapshot['temp_max_c']}°C"},
        {"name": "সানস্ক্রিন ও সানগ্লাস", "category": "health",
         "required": True, "reason": "রোদ থেকে সুরক্ষা"},
        {"name": "পানির বোতল", "category": "gear",
         "required": True, "reason": "হাইড্রেশন"},
    ]
    if snapshot["temp_max_c"] >= 32:
        items.append({"name": "অতিরিক্ত পানি ও ORS", "category": "health",
                      "required": True, "reason": "প্রচণ্ড গরম (≥32°C)"})
    if snapshot["temp_min_c"] <= 15:
        items.append({"name": "গরম কাপড় / জ্যাকেট", "category": "clothing",
                      "required": True, "reason": f"সর্বনিম্ন তাপমাত্রা {snapshot['temp_min_c']}°C"})
    if snapshot.get("rain_probability_pct", 0) >= 40:
        items.append({"name": "রেইনকোট", "category": "rain",
                      "required": True, "reason": "বৃষ্টির সম্ভাবনা ≥40%"})
        items.append({"name": "ছাতা", "category": "rain",
                      "required": True, "reason": "বৃষ্টির সম্ভাবনা ≥40%"})
        items.append({"name": "ওয়াটারপ্রুফ ব্যাগ কভার", "category": "rain",
                      "required": False, "reason": "জিনিসপত্র ভেজা থেকে বাঁচাতে"})
    key = destination.strip().lower()
    if key in ("cox's bazar", "saint martin"):
        items.append({"name": "সৈকতের স্যান্ডেল", "category": "gear",
                      "required": False, "reason": "সমুদ্র সৈকত গন্তব্য"})
    if key in ("sajek", "bandarban"):
        items.append({"name": "ট্রেকিং জুতা", "category": "gear",
                      "required": True, "reason": "পাহাড়ি পথ"})
        items.append({"name": "মশা তাড়ানোর স্প্রে", "category": "health",
                      "required": True, "reason": "পাহাড়ি এলাকা"})
    return items


class PackingService:
    @staticmethod
    async def generate(
        db: AsyncSession, user_id: uuid.UUID, destination: str,
        start_date, end_date, trip_ref=None, use_forecast: bool = False,
    ) -> PackingList:
        source_kind = "climate"
        forecast_status = "climate_only"
        snapshot = climate_snapshot(destination, start_date, end_date)
        if use_forecast:
            if FORECAST_PROVIDER_CONFIGURED:
                provider = MockWeatherProvider()  # replaced by live adapter when configured
                fetched = await provider.fetch_forecast(destination, start_date, end_date)
                if fetched:
                    snapshot = fetched
                    source_kind = "forecast"
                    forecast_status = "ok"
            else:
                forecast_status = "blocked_no_provider"
                snapshot = {
                    **snapshot,
                    "forecast_blocked_reason": FORECAST_BLOCKED_REASON,
                }
        packing_list = PackingList(
            user_id=user_id, trip_ref=trip_ref, destination=destination,
            start_date=start_date, end_date=end_date,
            source_kind=source_kind, forecast_status=forecast_status,
            weather_snapshot=snapshot,
        )
        db.add(packing_list)
        await db.flush()
        for spec in build_packing_items(snapshot, destination):
            db.add(PackingItem(list_id=packing_list.id, checked=False, **spec))
        await db.commit()
        await db.refresh(packing_list)
        return packing_list

    @staticmethod
    async def get_list(db: AsyncSession, list_id: uuid.UUID, user_id: uuid.UUID) -> PackingList:
        packing_list = (
            await db.execute(
                select(PackingList).where(
                    PackingList.id == list_id, PackingList.user_id == user_id
                )
            )
        ).scalar_one_or_none()
        if packing_list is None:
            raise NotFoundError("PackingList", str(list_id))
        return packing_list

    @staticmethod
    async def list_items(db: AsyncSession, list_id: uuid.UUID):
        stmt = select(PackingItem).where(PackingItem.list_id == list_id)
        return list((await db.execute(stmt)).scalars().all())

    @staticmethod
    async def set_checked(
        db: AsyncSession, list_id: uuid.UUID, item_id: uuid.UUID,
        user_id: uuid.UUID, checked: bool,
    ) -> PackingItem:
        await PackingService.get_list(db, list_id, user_id)
        item = (
            await db.execute(
                select(PackingItem).where(
                    PackingItem.id == item_id, PackingItem.list_id == list_id
                )
            )
        ).scalar_one_or_none()
        if item is None:
            raise NotFoundError("PackingItem", str(item_id))
        item.checked = checked
        db.add(item)
        await db.commit()
        await db.refresh(item)
        return item
