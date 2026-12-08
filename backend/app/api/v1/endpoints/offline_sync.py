"""Feature 4 endpoints -- offline sync (already-booked artefacts only)."""

import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.schemas.offline_sync import (
    ManifestIn,
    ManifestOut,
    ResolveConflictIn,
    SyncChangeOut,
    SyncChangesIn,
    SyncResultOut,
)
from app.schemas.user import CurrentUser
from app.services.offline_sync_service import OfflineSyncService

router = APIRouter(tags=["Offline Sync"])


@router.post("/offline-sync/manifest", response_model=ManifestOut)
async def get_manifest(
    payload: ManifestIn,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ManifestOut:
    manifest = await OfflineSyncService.get_or_create_manifest(
        db, current_user.id, payload.device_id
    )
    return ManifestOut.model_validate(manifest)


@router.post("/offline-sync/changes", response_model=SyncResultOut)
async def push_changes(
    payload: SyncChangesIn,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SyncResultOut:
    result = await OfflineSyncService.apply_changes(
        db, current_user.id, payload.device_id, payload.changes
    )
    return SyncResultOut(
        manifest=ManifestOut.model_validate(result["manifest"]),
        applied=[SyncChangeOut.model_validate(r) for r in result["applied"]],
        conflicted=[SyncChangeOut.model_validate(r) for r in result["conflicted"]],
    )


@router.post("/offline-sync/resolve-conflict", response_model=SyncChangeOut)
async def resolve_conflict(
    payload: ResolveConflictIn,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SyncChangeOut:
    row = await OfflineSyncService.resolve_conflict(
        db, payload.change_id, current_user.id,
        payload.resolution, payload.client_version,
    )
    return SyncChangeOut.model_validate(row)
