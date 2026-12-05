"""
Scheduled & Automatic User Notification Service.

Manages user-configured timed/recurring notifications (`ScheduledNotification`),
booking-linked countdown reminders, and automatic trip reminder synchronization,
staging due occurrences idempotently into `notification_outbox`.
"""

from __future__ import annotations

import calendar
from datetime import datetime, time, timedelta, timezone
import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple
import uuid

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking
from app.models.notification import (
    NotificationOutbox,
    NotificationUserPreference,
    ScheduledNotification,
)
from app.notifications.ai.factual_validator import FactualValidator
from app.notifications.events.user import UserScheduledReminderEvent
from app.notifications.outbox.publisher import OutboxPublisher
from app.notifications.rules.engine import resolve_timezone

logger = logging.getLogger(__name__)


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_offset_label(offset_minutes: int) -> str:
    if offset_minutes >= 1440 and offset_minutes % 1440 == 0:
        days = offset_minutes // 1440
        return f"{days} day{'s' if days != 1 else ''}"
    if offset_minutes >= 60 and offset_minutes % 60 == 0:
        hours = offset_minutes // 60
        return f"{hours} hour{'s' if hours != 1 else ''}"
    return f"{offset_minutes} minute{'s' if offset_minutes != 1 else ''}"


def compute_next_occurrence(
    *,
    schedule_type: str,
    anchor_utc: datetime,
    after_utc: datetime,
    tz_name: str = "Asia/Dhaka",
    interval_minutes: Optional[int] = None,
    days_of_week: Optional[Sequence[int]] = None,
) -> Optional[datetime]:
    """
    Compute the next UTC execution timestamp strictly after `after_utc`
    for recurring schedules, or return None for one-time schedules.
    """
    anchor = _ensure_utc(anchor_utc) or after_utc
    ref = _ensure_utc(after_utc) or datetime.now(timezone.utc)
    st = (schedule_type or "once").strip().lower()

    if st == "once":
        return None

    tz = resolve_timezone(tz_name)
    anchor_local = anchor.astimezone(tz)
    ref_local = ref.astimezone(tz)

    if st == "custom_interval":
        step = timedelta(minutes=max(5, int(interval_minutes or 60)))
        cand = anchor
        if cand <= ref:
            elapsed = (ref - cand).total_seconds()
            steps_needed = int(elapsed // step.total_seconds()) + 1
            cand = cand + step * steps_needed
        return _ensure_utc(cand)

    if st == "daily":
        cand_local = ref_local.replace(
            hour=anchor_local.hour,
            minute=anchor_local.minute,
            second=anchor_local.second,
            microsecond=0,
        )
        if cand_local <= ref_local:
            cand_local = cand_local + timedelta(days=1)
        return cand_local.astimezone(timezone.utc)

    if st == "weekly":
        allowed_days = sorted({int(d) % 7 for d in (days_of_week or [])})
        if not allowed_days:
            allowed_days = [anchor_local.weekday()]
        for day_offset in range(0, 15):
            cand_date = (ref_local + timedelta(days=day_offset)).date()
            if cand_date.weekday() not in allowed_days:
                continue
            cand_local = datetime.combine(
                cand_date,
                anchor_local.timetz().replace(tzinfo=None),
            )
            if hasattr(tz, "localize"):
                cand_local = tz.localize(cand_local)
            else:
                cand_local = cand_local.replace(tzinfo=tz)
            if cand_local > ref_local:
                return cand_local.astimezone(timezone.utc)
        return (ref_local + timedelta(days=7)).astimezone(timezone.utc)

    if st == "monthly":
        target_day = anchor_local.day
        year = ref_local.year
        month = ref_local.month
        for _ in range(0, 24):
            max_day = calendar.monthrange(year, month)[1]
            clamped_day = min(target_day, max_day)
            cand_local = datetime(
                year,
                month,
                clamped_day,
                anchor_local.hour,
                anchor_local.minute,
                anchor_local.second,
                tzinfo=tz,
            )
            if cand_local > ref_local:
                return cand_local.astimezone(timezone.utc)
            month += 1
            if month > 12:
                month = 1
                year += 1
        return (ref_local + timedelta(days=30)).astimezone(timezone.utc)

    return None


def sanitize_deep_link(deep_link: Optional[str], fallback: str = "/(tabs)/trips") -> str:
    if not deep_link:
        return fallback
    ok, _ = FactualValidator.validate_deep_link(deep_link)
    return deep_link.strip() if ok else fallback


class ScheduledNotificationService:
    """Service layer for user timed reminders and automatic reminder sync."""

    @staticmethod
    async def create_scheduled_notification(
        db: AsyncSession,
        *,
        user_id: uuid.UUID,
        title: str,
        message: str,
        scheduled_for: datetime,
        reminder_type: str = "custom",
        category: str = "booking",
        schedule_type: str = "once",
        timezone_name: str = "Asia/Dhaka",
        interval_minutes: Optional[int] = None,
        days_of_week: Optional[List[int]] = None,
        channels: Optional[List[str]] = None,
        priority: int = 7,
        bypass_quiet_hours: bool = False,
        booking_id: Optional[uuid.UUID] = None,
        offset_minutes: Optional[int] = None,
        deep_link: Optional[str] = None,
        max_occurrences: Optional[int] = None,
        expires_at: Optional[datetime] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ScheduledNotification:
        # Validate timezone resolves cleanly
        resolve_timezone(timezone_name)
        scheduled_utc = _ensure_utc(scheduled_for) or datetime.now(timezone.utc)
        expires_utc = _ensure_utc(expires_at)

        safe_link = sanitize_deep_link(deep_link, "/(tabs)/trips")
        clean_channels = list(dict.fromkeys(channels or ["in_app", "push"]))

        record = ScheduledNotification(
            user_id=user_id,
            title=title.strip(),
            message=message.strip(),
            reminder_type=reminder_type,
            category=category,
            schedule_type=schedule_type,
            scheduled_for=scheduled_utc,
            next_run_at=scheduled_utc,
            timezone=timezone_name or "Asia/Dhaka",
            interval_minutes=interval_minutes,
            days_of_week=list(days_of_week or []),
            channels=clean_channels,
            priority=priority,
            bypass_quiet_hours=bool(bypass_quiet_hours),
            booking_id=booking_id,
            offset_minutes=offset_minutes,
            deep_link=safe_link,
            data=dict(metadata or {}),
            status="active",
            trigger_count=0,
            max_occurrences=max_occurrences,
            expires_at=expires_utc,
        )
        db.add(record)
        await db.flush()
        return record

    @staticmethod
    async def create_booking_preset_reminders(
        db: AsyncSession,
        *,
        booking: Booking,
        offsets_minutes: Sequence[int] = (1440, 120),
        channels: Sequence[str] = ("in_app", "push"),
        bypass_quiet_hours: bool = False,
        timezone_name: str = "Asia/Dhaka",
        now_utc: Optional[datetime] = None,
    ) -> Tuple[List[ScheduledNotification], int]:
        """
        Create non-duplicate timed reminders relative to a booking's departure/check-in date.
        Returns (created_items, skipped_past_count).
        """
        now = _ensure_utc(now_utc) or datetime.now(timezone.utc)
        tz = resolve_timezone(timezone_name)

        # Anchor at 09:00 local time on booking.start_date
        anchor_local = datetime.combine(booking.start_date, time(9, 0), tzinfo=tz)
        anchor_utc = anchor_local.astimezone(timezone.utc)

        existing_rows = list(
            (
                await db.scalars(
                    select(ScheduledNotification).where(
                        ScheduledNotification.user_id == booking.user_id,
                        ScheduledNotification.booking_id == booking.id,
                        ScheduledNotification.status.in_(["active", "paused"]),
                    )
                )
            ).all()
        )
        existing_offsets = {
            r.offset_minutes for r in existing_rows if r.offset_minutes is not None
        }

        created: List[ScheduledNotification] = []
        skipped_past = 0

        for raw_offset in offsets_minutes:
            offset_min = max(5, int(raw_offset))
            if offset_min in existing_offsets:
                continue

            remind_at = anchor_utc - timedelta(minutes=offset_min)
            if remind_at <= now:
                skipped_past += 1
                continue

            label = _format_offset_label(offset_min)
            dest = booking.destination_city or "your destination"
            prod = (booking.product_type or "trip").lower()
            rem_type = (
                "hotel_checkin"
                if prod == "hotel"
                else ("flight_checkin" if prod == "flight" else "trip_departure")
            )
            title = f"Upcoming {prod.title()} Reminder ({label}): {dest}"
            message = (
                f"Your {prod} booking ({booking.booking_reference}) to {dest} starts in {label}. "
                "Review your e-ticket, ID, and check-in timing in Trips."
            )

            item = await ScheduledNotificationService.create_scheduled_notification(
                db,
                user_id=booking.user_id,
                title=title,
                message=message,
                scheduled_for=remind_at,
                reminder_type=rem_type,
                category="booking",
                schedule_type="once",
                timezone_name=timezone_name,
                channels=list(channels),
                priority=8 if offset_min <= 180 else 7,
                bypass_quiet_hours=bypass_quiet_hours,
                booking_id=booking.id,
                offset_minutes=offset_min,
                deep_link="/(tabs)/trips",
                metadata={
                    "booking_reference": booking.booking_reference,
                    "destination": dest,
                    "product_type": prod,
                    "auto_generated": True,
                },
            )
            created.append(item)
            existing_offsets.add(offset_min)

        return created, skipped_past

    @staticmethod
    async def sync_user_automatic_reminders(
        db: AsyncSession,
        *,
        user_id: uuid.UUID,
        now_utc: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """
        Scan the user's upcoming confirmed/paid bookings and ensure automatic
        countdown reminders exist according to their preferences.
        """
        now = _ensure_utc(now_utc) or datetime.now(timezone.utc)
        today = now.date()

        pref = await db.scalar(
            select(NotificationUserPreference).where(
                NotificationUserPreference.user_id == user_id
            )
        )
        tz_name = str(getattr(pref, "timezone", None) or "Asia/Dhaka")
        auto_trip = bool(getattr(pref, "auto_trip_reminders", True)) if pref else True
        offsets = list(
            getattr(pref, "auto_reminder_offsets_minutes", None)
            or [1440, 120]
        )

        bookings = list(
            (
                await db.scalars(
                    select(Booking).where(
                        Booking.user_id == user_id,
                        Booking.status.in_(["confirmed", "paid", "checked_in"]),
                        Booking.start_date >= today,
                    )
                )
            ).all()
        )

        created_total = 0
        if auto_trip and bookings:
            channels = ["in_app"]
            if pref is None or pref.push_enabled:
                channels.append("push")
            if pref is not None and pref.email_enabled:
                channels.append("email")

            for booking in bookings:
                created_items, _ = await ScheduledNotificationService.create_booking_preset_reminders(
                    db,
                    booking=booking,
                    offsets_minutes=offsets,
                    channels=channels,
                    bypass_quiet_hours=False,
                    timezone_name=tz_name,
                    now_utc=now,
                )
                created_total += len(created_items)

        return {
            "bookings_scanned": len(bookings),
            "created_count": created_total,
            "outbox_staged_count": 0,
        }

    @staticmethod
    async def trigger_scheduled_notification_now(
        db: AsyncSession,
        rem: ScheduledNotification,
        *,
        now_utc: Optional[datetime] = None,
        advance_schedule: bool = False,
    ) -> Tuple[NotificationOutbox, bool]:
        """Stage a ScheduledNotification into `notification_outbox` idempotently."""
        now = _ensure_utc(now_utc) or datetime.now(timezone.utc)
        run_key = (
            f"scheduled:{rem.id}:{rem.trigger_count + 1}"
            if advance_schedule
            else f"scheduled_manual:{rem.id}:{int(now.timestamp())}:{uuid.uuid4().hex[:8]}"
        )
        deep_link = sanitize_deep_link(rem.deep_link, "/(tabs)/trips")
        event = UserScheduledReminderEvent(
            aggregate_id=str(rem.id),
            actor_id=rem.user_id,
            priority=int(rem.priority or 7),
            payload={
                **(rem.data or {}),
                "user_id": str(rem.user_id),
                "recipient_id": str(rem.user_id),
                "scheduled_notification_id": str(rem.id),
                "booking_id": str(rem.booking_id) if rem.booking_id else None,
                "reminder_type": rem.reminder_type,
                "schedule_type": rem.schedule_type,
                "category": rem.category or "booking",
                "title": rem.title,
                "body": rem.message,
                "message": rem.message,
                "channels": list(rem.channels or ["in_app", "push"]),
                "deep_link": deep_link,
                "bypass_quiet_hours": bool(rem.bypass_quiet_hours),
                "is_user_authored_reminder": True,
            },
            headers={
                "source_service": "scheduled_notification_service",
                "causation_id": str(rem.id),
            },
        )
        entry, created = await OutboxPublisher.publish_idempotent(
            db,
            event,
            idempotency_key=run_key,
            scheduled_at=now,
        )

        if advance_schedule:
            rem.trigger_count = int(rem.trigger_count or 0) + 1
            rem.last_run_at = now
            reached_max = (
                rem.max_occurrences is not None
                and rem.trigger_count >= int(rem.max_occurrences)
            )
            expires_utc = _ensure_utc(rem.expires_at)
            if rem.schedule_type == "once" or reached_max:
                rem.status = "completed"
                rem.next_run_at = None
            else:
                next_at = compute_next_occurrence(
                    schedule_type=rem.schedule_type,
                    anchor_utc=rem.scheduled_for,
                    after_utc=now,
                    tz_name=rem.timezone,
                    interval_minutes=rem.interval_minutes,
                    days_of_week=rem.days_of_week,
                )
                if next_at is None or (expires_utc is not None and next_at > expires_utc):
                    rem.status = "completed"
                    rem.next_run_at = None
                else:
                    rem.next_run_at = next_at

        await db.flush()
        return entry, created

    @staticmethod
    async def process_due_scheduled_notifications(
        db: AsyncSession,
        *,
        now_utc: Optional[datetime] = None,
        limit: int = 100,
    ) -> Dict[str, Any]:
        """
        Claim due active `ScheduledNotification` rows, stage them into `notification_outbox`,
        and advance or complete their schedules atomically.
        """
        now = _ensure_utc(now_utc) or datetime.now(timezone.utc)
        batch_limit = max(1, min(int(limit), 500))

        stmt = (
            select(ScheduledNotification)
            .where(
                ScheduledNotification.status == "active",
                ScheduledNotification.next_run_at.is_not(None),
                ScheduledNotification.next_run_at <= now,
            )
            .order_by(ScheduledNotification.priority.desc(), ScheduledNotification.next_run_at.asc())
            .limit(batch_limit)
        )
        try:
            bind = db.get_bind()
            if bind is not None and bind.dialect.name == "postgresql":
                stmt = stmt.with_for_update(skip_locked=True)
        except Exception:
            pass

        due_items = list((await db.scalars(stmt)).all())
        staged = 0
        deduplicated = 0
        expired_completed = 0

        for rem in due_items:
            exp = _ensure_utc(rem.expires_at)
            if exp is not None and exp <= now:
                rem.status = "completed"
                rem.next_run_at = None
                expired_completed += 1
                continue

            _, created = await ScheduledNotificationService.trigger_scheduled_notification_now(
                db,
                rem,
                now_utc=now,
                advance_schedule=True,
            )
            if created:
                staged += 1
            else:
                deduplicated += 1

        await db.flush()
        return {
            "status": "success",
            "scanned": len(due_items),
            "staged": staged,
            "deduplicated": deduplicated,
            "expired_completed": expired_completed,
        }
