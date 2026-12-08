"""
Feature 4 -- Offline sync.

Server-side version protocol for the on-device encrypted vault (the app
stores ticket / itinerary / hotel / emergency-contact payloads encrypted
locally with a key in expo-secure-store; see ``offlineSyncService.ts``):

* A manifest (per user + device) carries a monotonically increasing version.
* The client pushes changes with the ``client_version`` it based them on.
* If ``client_version == server version`` the change applies and the
  version increments; otherwise it is stored as ``conflicted`` and the
  server version wins -- the client change is preserved, never silently
  dropped or overwritten.
* ``entity_type == "booking"`` (or anything else) is rejected: a live
  booking can never be claimed offline.
"""

import uuid
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.models.offline_sync import OfflineSyncChange, OfflineSyncManifest

ALLOWED_ENTITY_TYPES = ("ticket", "itinerary", "hotel", "emergency_contact")
REJECTED_OFFLINE = (
    "লাইভ বুকিং অফলাইনে করা যায় না -- বুকিংয়ের জন্য ইন্টারনেট লাগবে। "
    "শুধু আগে থেকে বুক করা তথ্য অফলাইনে দেখা ও সিঙ্ক করা যায়।"
)


class OfflineSyncService:
    @staticmethod
    async def get_or_create_manifest(
        db: AsyncSession, user_id: uuid.UUID, device_id: str
    ) -> OfflineSyncManifest:
        manifest = (
            await db.execute(
                select(OfflineSyncManifest).where(
                    OfflineSyncManifest.user_id == user_id,
                    OfflineSyncManifest.device_id == device_id,
                )
            )
        ).scalar_one_or_none()
        if manifest is None:
            manifest = OfflineSyncManifest(user_id=user_id, device_id=device_id, version=1)
            db.add(manifest)
            await db.commit()
            await db.refresh(manifest)
        return manifest

    @staticmethod
    async def apply_changes(
        db: AsyncSession, user_id: uuid.UUID, device_id: str, changes: list
    ) -> dict:
        manifest = await OfflineSyncService.get_or_create_manifest(db, user_id, device_id)
        applied, conflicted = [], []
        for change in changes:
            if change.entity_type not in ALLOWED_ENTITY_TYPES:
                raise BadRequestError(
                    f"entity_type '{change.entity_type}' cannot sync offline. {REJECTED_OFFLINE}"
                )
            if change.operation not in ("upsert", "delete"):
                raise BadRequestError(f"Unknown operation '{change.operation}'.")
            row = OfflineSyncChange(
                manifest_id=manifest.id,
                entity_type=change.entity_type,
                entity_id=change.entity_id,
                operation=change.operation,
                payload=change.payload,
                client_version=change.client_version,
                status="pending",
            )
            if change.client_version == manifest.version:
                row.status = "applied"
                row.server_version = manifest.version + 1
                manifest.version += 1
                applied.append(row)
            else:
                # Server wins; the client change is kept as a conflict record.
                row.status = "conflicted"
                row.server_version = manifest.version
                conflicted.append(row)
            db.add(row)
        db.add(manifest)
        await db.commit()
        for row in applied + conflicted:
            await db.refresh(row)
        await db.refresh(manifest)
        return {"manifest": manifest, "applied": applied, "conflicted": conflicted}

    @staticmethod
    async def pending_changes(
        db: AsyncSession, manifest_id: uuid.UUID
    ) -> List[OfflineSyncChange]:
        stmt = (
            select(OfflineSyncChange)
            .where(
                OfflineSyncChange.manifest_id == manifest_id,
                OfflineSyncChange.status == "pending",
            )
            .order_by(OfflineSyncChange.created_at.asc())
        )
        return list((await db.execute(stmt)).scalars().all())

    @staticmethod
    async def resolve_conflict(
        db: AsyncSession, change_id: uuid.UUID, user_id: uuid.UUID,
        resolution: str, client_version=None,
    ) -> OfflineSyncChange:
        row = (
            await db.execute(
                select(OfflineSyncChange)
                .join(OfflineSyncManifest, OfflineSyncChange.manifest_id == OfflineSyncManifest.id)
                .where(
                    OfflineSyncChange.id == change_id,
                    OfflineSyncManifest.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError("OfflineSyncChange", str(change_id))
        if row.status != "conflicted":
            raise BadRequestError("Only a conflicted change can be resolved.")
        manifest = (
            await db.execute(
                select(OfflineSyncManifest).where(OfflineSyncManifest.id == row.manifest_id)
            )
        ).scalar_one()
        if resolution == "server_wins":
            row.status = "applied"  # acknowledged; server content stands
            row.server_version = manifest.version
        elif resolution == "retry_with_server_version":
            if client_version != manifest.version:
                raise BadRequestError(
                    "Retry requires client_version equal to the current server version."
                )
            row.status = "applied"
            row.server_version = manifest.version + 1
            manifest.version += 1
            db.add(manifest)
        else:
            raise BadRequestError(f"Unknown resolution '{resolution}'.")
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row
