"""Administrator endpoints for encrypted database backup history and verification."""

from __future__ import annotations

import logging
import uuid
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.concurrency import run_in_threadpool

from app.api.deps import require_admin_permission
from app.core.rate_limit import limiter
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.tasks.backup_tasks import (
    backup_database_task,
    list_backups,
    mark_backup_queue_failed,
    mark_backup_queued,
    mark_verification_queue_failed,
    mark_verification_queued,
    verify_backup_task,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/backups", tags=["Admin Backups & Recovery"])


@router.get("", response_model=StandardResponse[Dict[str, Any]])
@limiter.limit("30/minute")
async def get_backup_history(
    request: Request,
    limit: int = Query(50, ge=1, le=200),
    current_user: CurrentUser = Depends(require_admin_permission("monitoring.view")),
):
    try:
        backups = await run_in_threadpool(list_backups, limit)
    except Exception as exc:
        logger.exception("Could not retrieve backup history from Cloudflare R2.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Backup storage is unavailable; backup history could not be loaded.",
        ) from exc
    return StandardResponse(
        success=True,
        message=f"Retrieved {len(backups)} database backups",
        data={"items": backups, "total": len(backups)},
    )


@router.post("/trigger", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_202_ACCEPTED)
@limiter.limit("3/hour")
async def trigger_database_backup(
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("rbac.manage")),
):
    backup_id = str(uuid.uuid4())
    try:
        await run_in_threadpool(mark_backup_queued, backup_id, str(current_user.id))
    except Exception as exc:
        logger.exception("Could not register manual database backup %s in Cloudflare R2.", backup_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Backup storage is unavailable; the backup was not queued.",
        ) from exc
    try:
        backup_database_task.apply_async(
            task_id=backup_id,
            kwargs={"triggered_by": str(current_user.id), "trigger": "manual"},
            queue="default",
        )
    except Exception as exc:
        logger.exception("Could not enqueue manual database backup %s.", backup_id)
        try:
            await run_in_threadpool(mark_backup_queue_failed, backup_id)
        except Exception:
            logger.exception("Could not mark backup %s as failed after queue submission failed.", backup_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Backup worker is unavailable; the backup was not started.",
        ) from exc

    return StandardResponse(
        success=True,
        message="Database backup queued",
        data={"id": backup_id, "task_id": backup_id, "status": "queued"},
    )


@router.post(
    "/{backup_id}/verify",
    response_model=StandardResponse[Dict[str, Any]],
    status_code=status.HTTP_202_ACCEPTED,
)
@limiter.limit("10/hour")
async def verify_database_backup(
    request: Request,
    backup_id: str,
    current_user: CurrentUser = Depends(require_admin_permission("rbac.manage")),
):
    try:
        await run_in_threadpool(mark_verification_queued, backup_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Could not queue backup verification for %s.", backup_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Backup storage is unavailable; verification was not queued.",
        ) from exc

    try:
        result = verify_backup_task.apply_async(args=[backup_id], queue="default")
    except Exception as exc:
        logger.exception("Could not enqueue backup verification for %s.", backup_id)
        try:
            await run_in_threadpool(mark_verification_queue_failed, backup_id)
        except Exception:
            logger.exception("Could not mark verification for backup %s as failed.", backup_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Backup worker is unavailable; verification was not started.",
        ) from exc

    return StandardResponse(
        success=True,
        message="Backup integrity verification queued",
        data={"id": backup_id, "task_id": result.id, "status": "queued"},
    )
