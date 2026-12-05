"""
Comprehensive tests for the improved User Notification System:
- User-set Timed & Recurring Notifications (CRUD, pause/resume, trigger-now, timezone recurrence, quiet-hours bypass)
- Inbox Improvements (summary, search `q`, snooze + outbox wake-up, archive/unarchive, delete, test notification)
- Booking-linked Countdown Reminders & Automatic Sync
- Scheduled & Automatic Background Tasks (`process_scheduled_notifications_async`, `process_notification_outbox_async`, `dispatch_automatic_notifications_async`)
- Celery Beat Schedule registration
"""

from datetime import date, datetime, timedelta, timezone
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking
from app.models.notification import (
    Notification,
    NotificationOutbox,
    NotificationUserPreference,
    ScheduledNotification,
)
from app.models.personalization import UserPersonalizationProfile
from app.models.user import AccountProfile, UserProfile
from app.tasks.celery_app import celery_app
from app.tasks.notification_tasks import process_notification_outbox_async
from app.tasks.travel_automation_tasks import (
    detect_hotel_checkin_checkout_reminders_async,
    detect_trip_preparation_reminders_async,
    dispatch_automatic_notifications_async,
    process_scheduled_notifications_async,
)
from tests.conftest import make_test_jwt


async def _seed_user(db: AsyncSession, *, email: str = "notif_user@shopnojatra.com") -> tuple[uuid.UUID, dict[str, str]]:
    uid = uuid.uuid4()
    db.add(AccountProfile(id=uid, status="active", role="user", display_name="Traveler Test"))
    db.add(UserProfile(id=uid, email=email, first_name="Traveler", last_name="Test", display_name="Traveler Test", role="user"))
    await db.commit()
    token = make_test_jwt(uid, email=email, role="user")
    return uid, {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_timed_notification_crud_lifecycle_and_ownership(
    client: AsyncClient,
    db_session: AsyncSession,
):
    user_id, headers = await _seed_user(db_session, email="owner@shopnojatra.com")
    _, other_headers = await _seed_user(db_session, email="other@shopnojatra.com")

    future_dt = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()
    past_dt = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()

    # Reject past one-time schedule
    bad_resp = await client.post(
        "/api/v1/notifications/scheduled",
        json={
            "title": "Past Reminder",
            "message": "Should be rejected",
            "schedule_type": "once",
            "scheduled_for": past_dt,
        },
        headers=headers,
    )
    assert bad_resp.status_code == 400

    # Create valid one-time timed notification
    create_resp = await client.post(
        "/api/v1/notifications/scheduled",
        json={
            "title": "Pack Passport & Chargers",
            "message": "Flight leaves tomorrow morning from DAC.",
            "reminder_type": "packing",
            "schedule_type": "once",
            "scheduled_for": future_dt,
            "channels": ["in_app", "push"],
            "bypass_quiet_hours": True,
        },
        headers=headers,
    )
    assert create_resp.status_code == 201, create_resp.text
    created = create_resp.json()
    rem_id = created["id"]
    assert created["status"] == "active"
    assert created["user_id"] == str(user_id)
    assert created["bypass_quiet_hours"] is True

    # Ownership enforcement: other user cannot access, pause, or delete
    assert (await client.get(f"/api/v1/notifications/scheduled/{rem_id}", headers=other_headers)).status_code == 404
    assert (await client.post(f"/api/v1/notifications/scheduled/{rem_id}/pause", headers=other_headers)).status_code == 404
    assert (await client.delete(f"/api/v1/notifications/scheduled/{rem_id}", headers=other_headers)).status_code == 404

    # List & filter
    list_resp = await client.get("/api/v1/notifications/scheduled", headers=headers)
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
    assert list_resp.json()["active_count"] == 1

    # Update title & schedule type to daily
    patch_resp = await client.patch(
        f"/api/v1/notifications/scheduled/{rem_id}",
        json={"title": "Updated Packing Check", "schedule_type": "daily"},
        headers=headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["title"] == "Updated Packing Check"
    assert patch_resp.json()["schedule_type"] == "daily"

    # Pause & Resume
    pause_resp = await client.post(f"/api/v1/notifications/scheduled/{rem_id}/pause", headers=headers)
    assert pause_resp.status_code == 200
    assert pause_resp.json()["status"] == "paused"

    resume_resp = await client.post(f"/api/v1/notifications/scheduled/{rem_id}/resume", headers=headers)
    assert resume_resp.status_code == 200
    assert resume_resp.json()["status"] == "active"

    # Trigger Now -> delivers immediately into in-app inbox preserving custom text
    trig_resp = await client.post(f"/api/v1/notifications/scheduled/{rem_id}/trigger-now", headers=headers)
    assert trig_resp.status_code == 200, trig_resp.text
    assert trig_resp.json()["success"] is True

    inbox_resp = await client.get("/api/v1/notifications", headers=headers)
    assert inbox_resp.status_code == 200
    items = inbox_resp.json()["items"]
    assert any(it["title"] == "Updated Packing Check" for it in items)

    # Delete
    del_resp = await client.delete(f"/api/v1/notifications/scheduled/{rem_id}", headers=headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True


@pytest.mark.asyncio
async def test_due_timed_notifications_worker_and_recurrence(
    db_session: AsyncSession,
):
    user_id, _ = await _seed_user(db_session, email="worker_rem@shopnojatra.com")
    # Enable quiet hours 22:00 - 07:00 Asia/Dhaka (16:00 - 01:00 UTC)
    db_session.add(
        NotificationUserPreference(
            user_id=user_id,
            quiet_hours_enabled=True,
            quiet_hours_start="22:00",
            quiet_hours_end="07:00",
            timezone="Asia/Dhaka",
            push_enabled=True,
            in_app_enabled=True,
        )
    )

    due_at = datetime(2026, 12, 10, 17, 30, tzinfo=timezone.utc)  # 23:30 Asia/Dhaka (quiet hours)
    one_time = ScheduledNotification(
        user_id=user_id,
        title="Urgent Gate Check",
        message="Confirm boarding gate at 23:30.",
        reminder_type="flight_checkin",
        category="booking",
        schedule_type="once",
        scheduled_for=due_at,
        next_run_at=due_at,
        timezone="Asia/Dhaka",
        channels=["in_app"],
        priority=7,
        bypass_quiet_hours=True,
        status="active",
    )
    recurring = ScheduledNotification(
        user_id=user_id,
        title="Daily Trip Check",
        message="Review itinerary updates.",
        reminder_type="custom",
        category="booking",
        schedule_type="daily",
        scheduled_for=due_at,
        next_run_at=due_at,
        timezone="Asia/Dhaka",
        channels=["in_app"],
        priority=7,
        bypass_quiet_hours=True,
        max_occurrences=2,
        status="active",
    )
    db_session.add_all([one_time, recurring])
    await db_session.commit()

    # 1. Process due scheduled notifications at due_at + 1 minute
    tick1 = due_at + timedelta(minutes=1)
    sched_res = await process_scheduled_notifications_async(session=db_session, now_utc=tick1)
    assert sched_res["staged"] == 2

    await db_session.refresh(one_time)
    await db_session.refresh(recurring)
    assert one_time.status == "completed"
    assert one_time.next_run_at is None
    assert one_time.trigger_count == 1

    assert recurring.status == "active"
    assert recurring.trigger_count == 1
    assert recurring.next_run_at is not None
    expected_next = due_at + timedelta(days=1)
    assert abs((recurring.next_run_at.replace(tzinfo=timezone.utc) - expected_next).total_seconds()) < 5

    # 2. Drain outbox through OutboxWorkerProcessor
    outbox_res = await process_notification_outbox_async(session=db_session, now_utc=tick1)
    assert outbox_res["delivered_count"] >= 2

    notifs = list(
        (await db_session.scalars(select(Notification).where(Notification.user_id == user_id))).all()
    )
    titles = {n.title for n in notifs}
    assert "Urgent Gate Check" in titles
    assert "Daily Trip Check" in titles

    # 3. Second occurrence hits max_occurrences=2 and completes
    tick2 = expected_next + timedelta(minutes=1)
    sched_res2 = await process_scheduled_notifications_async(session=db_session, now_utc=tick2)
    assert sched_res2["staged"] == 1
    await db_session.refresh(recurring)
    assert recurring.trigger_count == 2
    assert recurring.status == "completed"


@pytest.mark.asyncio
async def test_inbox_snooze_archive_search_delete_summary_and_test_alert(
    client: AsyncClient,
    db_session: AsyncSession,
):
    user_id, headers = await _seed_user(db_session, email="inbox_ops@shopnojatra.com")
    n1 = Notification(
        user_id=user_id,
        title="Cox's Bazar Flight Ready",
        message="Your flight BG-435 is scheduled for tomorrow.",
        type="booking",
        priority="high",
        channels=["in_app"],
        is_read=False,
    )
    n2 = Notification(
        user_id=user_id,
        title="Sylhet Resort Deal",
        message="Explore serene tea garden stays in Sylhet.",
        type="marketing",
        priority="normal",
        channels=["in_app"],
        is_read=False,
    )
    db_session.add_all([n1, n2])
    await db_session.commit()

    # Search filter
    search_resp = await client.get("/api/v1/notifications?q=Sylhet", headers=headers)
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] == 1
    assert search_resp.json()["items"][0]["id"] == str(n2.id)

    # Snooze n1 for 60 minutes -> hides from active inbox & stages wake-up event in outbox
    snooze_resp = await client.post(
        f"/api/v1/notifications/{n1.id}/snooze",
        json={"snooze_minutes": 60},
        headers=headers,
    )
    assert snooze_resp.status_code == 200
    assert snooze_resp.json()["outbox_id"] is not None

    active_inbox = await client.get("/api/v1/notifications", headers=headers)
    assert active_inbox.status_code == 200
    active_ids = {item["id"] for item in active_inbox.json()["items"]}
    assert str(n1.id) not in active_ids
    assert str(n2.id) in active_ids

    # Archive n2 -> moves to archived view
    arch_resp = await client.post(f"/api/v1/notifications/{n2.id}/archive", headers=headers)
    assert arch_resp.status_code == 200
    assert arch_resp.json()["archived"] is True

    archived_list = await client.get("/api/v1/notifications?archived_only=true", headers=headers)
    assert archived_list.status_code == 200
    assert len(archived_list.json()["items"]) == 1

    # Summary check
    summary_resp = await client.get("/api/v1/notifications/summary", headers=headers)
    assert summary_resp.status_code == 200
    summary_data = summary_resp.json()
    assert summary_data["snoozed_count"] == 1
    assert summary_data["archived_count"] == 1
    assert summary_data["auto_notifications_enabled_count"] == 6

    # Unarchive & delete n2
    unarch_resp = await client.post(f"/api/v1/notifications/{n2.id}/unarchive", headers=headers)
    assert unarch_resp.status_code == 200
    assert unarch_resp.json()["archived"] is False

    del_resp = await client.delete(f"/api/v1/notifications/{n2.id}", headers=headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True

    # Self-test notification
    test_resp = await client.post(
        "/api/v1/notifications/test",
        json={"channels": ["in_app"], "bypass_quiet_hours": True},
        headers=headers,
    )
    assert test_resp.status_code == 200, test_resp.text
    assert "in_app" in test_resp.json()["dispatched_channels"]


@pytest.mark.asyncio
async def test_automatic_notification_toggles_and_booking_sync(
    client: AsyncClient,
    db_session: AsyncSession,
):
    user_id, headers = await _seed_user(db_session, email="auto_sync@shopnojatra.com")
    db_session.add(UserPersonalizationProfile(user_id=user_id, preferred_language="en"))

    start_date = date.today() + timedelta(days=5)
    booking = Booking(
        booking_reference=f"SJ-{uuid.uuid4().hex[:6].upper()}",
        user_id=user_id,
        product_type="flight",
        status="confirmed",
        flow_step="confirmed",
        origin_city="Dhaka",
        destination_city="Cox's Bazar",
        start_date=start_date,
        number_of_guests=1,
        total_price=5000.0,
        final_price=5000.0,
        currency="BDT",
    )
    db_session.add(booking)
    await db_session.commit()

    # 1. Create booking preset reminders via API
    preset_resp = await client.post(
        f"/api/v1/notifications/scheduled/from-booking/{booking.id}",
        json={"offsets_minutes": [1440, 120], "channels": ["in_app", "push"]},
        headers=headers,
    )
    assert preset_resp.status_code == 201, preset_resp.text
    assert preset_resp.json()["created_count"] == 2

    # Idempotent sync does not duplicate existing offsets
    sync_resp = await client.post("/api/v1/notifications/automations/sync-my-reminders", headers=headers)
    assert sync_resp.status_code == 200
    assert sync_resp.json()["bookings_scanned"] == 1
    assert sync_resp.json()["created_count"] == 0

    # 2. Disable auto_trip_reminders via preferences API -> trip prep detector respects opt-out
    pref_put = await client.put(
        "/api/v1/notifications/preferences",
        json={"auto_trip_reminders": False, "auto_checkin_reminders": False},
        headers=headers,
    )
    assert pref_put.status_code == 200
    assert pref_put.json()["notification_preferences"]["auto_trip_reminders"] is False
    assert pref_put.json()["notification_preferences"]["auto_checkin_reminders"] is False

    # Run trip preparation detector at 3d before start_date -> suppressed by auto_trip_reminders=False
    sim_now = datetime.combine(start_date - timedelta(days=3), datetime.min.time(), tzinfo=timezone.utc)
    prep_res = await detect_trip_preparation_reminders_async(session=db_session, now_utc=sim_now)
    assert prep_res["suppressed"] >= 1
    assert prep_res["staged"] == 0

    # Run automatic personalized sweep (A-J)
    auto_res = await dispatch_automatic_notifications_async(
        session=db_session,
        automation_keys=("A",),
        limit_per_key=10,
    )
    assert auto_res["status"] == "success"
    assert auto_res["staged"] >= 1


def test_celery_beat_registers_outbox_scheduled_and_automatic_tasks():
    beat = celery_app.conf.beat_schedule
    assert "process-notification-outbox-every-minute" in beat
    assert "process-scheduled-notifications-every-minute" in beat
    assert "dispatch-automatic-personalized-notifications-hourly" in beat
