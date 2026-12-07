"""
Celery Task Queue Configuration for Background Workers & Periodic Beat Schedules.
Uses Redis broker and result backend.
"""

import asyncio
import logging
import os
from celery import Celery
from celery.schedules import crontab
from celery.signals import task_failure

from app.core.config import settings

logger = logging.getLogger(__name__)

celery_app = Celery(
    "shopno_jatra_tasks",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "app.tasks.ticket_tasks",
        "app.tasks.notification_tasks",
        "app.tasks.price_alert_tasks",
        "app.tasks.ledger_tasks",
        "app.tasks.kyc_tasks",
        "app.tasks.travel_automation_tasks",
        "app.tasks.monitoring_tasks",
        "app.tasks.backup_tasks",
        "app.tasks.support_tasks",
        "app.tasks.report_tasks",
    ],
)

# Celery tuning for low-latency background execution & Celery Beat Schedule
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,  # 5 minutes
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    broker_connection_retry_on_startup=False,
    broker_connection_timeout=1.0,
    broker_transport_options={"max_retries": 1},
    beat_schedule={
        # 1. Sample prices every 30 minutes for routes with active alerts
        "sample-prices-active-routes-every-30-mins": {
            "task": "sample_prices_active_routes_task",
            "schedule": crontab(minute="*/30"),
            "options": {"queue": "default"},
        },
        # 2. Sample prices hourly for hot routes in settings.HOT_FLIGHT_ROUTES
        "sample-prices-hot-routes-hourly": {
            "task": "sample_prices_hot_routes_task",
            "schedule": crontab(minute=0),
            "options": {"queue": "default"},
        },
        # 3. Expire alerts the day after travel_date (daily at 00:05 UTC)
        "expire-outdated-alerts-daily": {
            "task": "expire_outdated_alerts_task",
            "schedule": crontab(hour=0, minute=5),
            "options": {"queue": "default"},
        },
        # 4. Release matured escrowed bookings every hour
        "release-matured-escrow-hourly": {
            "task": "release_matured_bookings_task",
            "schedule": crontab(minute=15),
            "options": {"queue": "default"},
        },
        # 5. Weekly automated agency payout batch creation (Sundays at 00:00 UTC)
        "weekly-create-payout-batch": {
            "task": "weekly_create_payout_batch_task",
            "schedule": crontab(day_of_week=0, hour=0, minute=0),
            "options": {"queue": "default"},
        },
        # 6. Nightly double-entry ledger balance integrity audit (02:00 UTC)
        "nightly-ledger-integrity-check": {
            "task": "nightly_ledger_integrity_check_task",
            "schedule": crontab(hour=2, minute=0),
            "options": {"queue": "default"},
        },
        # 7. Celery beat reminder: check documents expiring within 30 days (daily at 03:00 UTC)
        "daily-check-expiring-kyc-documents": {
            "task": "check_expiring_kyc_documents_task",
            "schedule": crontab(hour=3, minute=0),
            "options": {"queue": "default"},
        },
        # 8. Trip preparation reminders (7d/3d/1d before departure, daily at 02:30 UTC)
        "daily-trip-preparation-reminders": {
            "task": "detect_trip_preparation_reminders_task",
            "schedule": crontab(hour=2, minute=30),
            "options": {"queue": "default"},
        },
        # 9. Hotel check-in and check-out reminders (daily at 03:30 UTC)
        "daily-hotel-checkin-checkout-reminders": {
            "task": "detect_hotel_checkin_checkout_reminders_task",
            "schedule": crontab(hour=3, minute=30),
            "options": {"queue": "default"},
        },
        # 10. Incomplete booking recovery scan with cooldown & suppression (hourly)
        "hourly-incomplete-booking-recovery": {
            "task": "detect_incomplete_booking_recovery_task",
            "schedule": crontab(minute=45),
            "options": {"queue": "default"},
        },
        # 11. Disruption monitoring & refund state-change sweep (every 15 minutes)
        "periodic-disruption-and-refund-alerts": {
            "task": "detect_disruption_and_refund_alerts_task",
            "schedule": crontab(minute="*/15"),
            "options": {"queue": "default"},
        },
        # 12. Continuous Production Health Watchdog (every 1 minute)
        "system-watchdog-sweep-every-minute": {
            "task": "system_watchdog_sweep_task",
            "schedule": crontab(minute="*/1"),
            "options": {"queue": "default"},
        },
        # 13. Transactional Outbox Delivery Worker (every 1 minute)
        "process-notification-outbox-every-minute": {
            "task": "process_notification_outbox_task",
            "schedule": crontab(minute="*/1"),
            "options": {"queue": "default"},
        },
        # 14. User-Set Timed & Recurring Notifications Processor (every 1 minute)
        "process-scheduled-notifications-every-minute": {
            "task": "process_scheduled_notifications_task",
            "schedule": crontab(minute="*/1"),
            "options": {"queue": "default"},
        },
        # 16. Encrypted PostgreSQL backup to Cloudflare R2 (daily at 02:15 UTC)
        "daily-encrypted-postgresql-backup": {
            "task": "backup_database_task",
            "schedule": crontab(hour=2, minute=15),
            "options": {"queue": "default"},
        },
        # 15. Personalized Automatic Travel Notifications Sweep (hourly at :20)
        "dispatch-automatic-personalized-notifications-hourly": {
            "task": "dispatch_automatic_notifications_task",
            "schedule": crontab(minute=20),
            "options": {"queue": "default"},
        },
        # 17. Support Ticket SLA Timer Watchdog (every 5 minutes)
        "support-sla-timer-sweep-every-5-mins": {
            "task": "check_support_sla_timers_task",
            "schedule": crontab(minute="*/5"),
            "options": {"queue": "default"},
        },
        # 18. Scheduled Analytics Email Reports Sweep (hourly at :05)
        "dispatch-scheduled-analytics-reports-hourly": {
            "task": "dispatch_scheduled_reports_task",
            "schedule": crontab(minute=5),
            "options": {"queue": "default"},
        },
    },
)


@task_failure.connect
def notify_superadmin_on_celery_failure(
    sender=None,
    task_id=None,
    exception=None,
    args=None,
    kwargs=None,
    einfo=None,
    **extra,
):
    """Automatically notifies SuperAdmins with full traceback whenever a Celery background task crashes."""
    try:
        from app.services.incident_alert_service import incident_alert_service

        task_name = getattr(sender, "name", str(sender or "unknown_task"))
        tb_text = getattr(einfo, "traceback", None) or repr(exception)

        async def _send() -> None:
            await incident_alert_service.report_incident(
                title=f"Celery Task Crash: {task_name}",
                message=str(exception) or "Background worker task raised an unhandled exception",
                severity="critical",
                source="celery_task",
                service_name="shopno_celery_worker",
                error_type=type(exception).__name__ if exception else "TaskFailure",
                endpoint=f"celery://{task_name}",
                traceback_text=tb_text,
                extra_context={
                    "task_id": task_id,
                    "args": str(args)[:300],
                    "kwargs": str(kwargs)[:300],
                },
            )

        try:
            loop = asyncio.get_running_loop()
            loop.create_task(_send())
        except RuntimeError:
            asyncio.run(_send())
    except Exception as signal_err:
        logger.debug(f"Celery failure SuperAdmin alert skipped: {signal_err}")
