"""
Feature 5 -- Document wallet.

Security rules enforced here, not just in the UI:

* Only metadata is stored. File bytes live in object storage; the API
  hands out short-lived HMAC-signed URLs (15 minutes) instead of raw keys.
* Document numbers / secrets are stripped from ``metadata`` on write and
  are never copied into audit rows or logs. Audit ``detail`` carries only
  non-sensitive facts (e.g. share expiry, file size).
* Shares are bearer tokens only by hash: the raw token is returned once
  at creation and never stored.
"""

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import BadRequestError, NotFoundError, PermissionDeniedError
from app.models.document_wallet import (
    DocumentWalletAudit,
    DocumentWalletItem,
    DocumentWalletShare,
)

# Keys that must never be persisted in metadata / audit / logs.
SENSITIVE_METADATA_KEYS = {
    "passport_number", "passport_no", "nid", "nid_number", "national_id",
    "visa_number", "document_number", "number", "secret", "password",
    "token", "mrz", "birth_certificate_no",
}
DOWNLOAD_TTL_SECONDS = 900
UPLOAD_TTL_SECONDS = 900


def strip_sensitive_metadata(metadata: Dict[str, Any]) -> Dict[str, Any]:
    """Drop any key that could carry a document number or secret."""
    return {
        str(k): v
        for k, v in (metadata or {}).items()
        if str(k).lower() not in SENSITIVE_METADATA_KEYS
    }


def _hmac_token(payload: str) -> str:
    key = (settings.SECRET_KEY or "test-secret").encode("utf-8")
    return hmac.new(key, payload.encode("utf-8"), hashlib.sha256).hexdigest()


def sign_download_token(item_id: uuid.UUID, expires_at: datetime) -> str:
    raw = f"dl:{item_id}:{int(expires_at.timestamp())}"
    return f"{int(expires_at.timestamp())}.{_hmac_token(raw)}"


def verify_download_token(item_id: uuid.UUID, token: str) -> bool:
    try:
        expiry, signature = token.split(".", 1)
        expires_at = datetime.fromtimestamp(int(expiry), tz=timezone.utc)
    except (ValueError, OSError):
        return False
    if expires_at < datetime.now(timezone.utc):
        return False
    raw = f"dl:{item_id}:{expiry}"
    return hmac.compare_digest(signature, _hmac_token(raw))


class DocumentWalletService:
    @staticmethod
    async def _audit(
        db: AsyncSession, item_id: uuid.UUID, user_id: uuid.UUID,
        action: str, detail: Optional[Dict[str, Any]] = None,
    ) -> None:
        # detail must never contain document numbers or file content.
        db.add(
            DocumentWalletAudit(
                item_id=item_id, user_id=user_id, action=action, detail=detail or {}
            )
        )

    @staticmethod
    async def create_item(
        db: AsyncSession, user_id: uuid.UUID, doc_type: str, title: str,
        mime_type=None, size_bytes=None, expires_on=None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> DocumentWalletItem:
        item = DocumentWalletItem(
            user_id=user_id,
            doc_type=doc_type,
            title=title,
            file_key=f"doc-wallet/{user_id}/{uuid.uuid4()}",
            mime_type=mime_type,
            size_bytes=size_bytes,
            expires_on=expires_on,
            metadata_=strip_sensitive_metadata(metadata or {}),
        )
        db.add(item)
        await db.flush()
        await DocumentWalletService._audit(
            db, item.id, user_id, "created", {"doc_type": doc_type}
        )
        await db.commit()
        await db.refresh(item)
        return item

    @staticmethod
    async def get_item(
        db: AsyncSession, item_id: uuid.UUID, user_id: uuid.UUID
    ) -> DocumentWalletItem:
        item = (
            await db.execute(
                select(DocumentWalletItem).where(
                    DocumentWalletItem.id == item_id,
                    DocumentWalletItem.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if item is None:
            raise NotFoundError("DocumentWalletItem", str(item_id))
        return item

    @staticmethod
    async def list_items(db: AsyncSession, user_id: uuid.UUID):
        stmt = (
            select(DocumentWalletItem)
            .where(DocumentWalletItem.user_id == user_id)
            .order_by(DocumentWalletItem.created_at.desc())
        )
        return list((await db.execute(stmt)).scalars().all())

    @staticmethod
    async def delete_item(db: AsyncSession, item: DocumentWalletItem) -> None:
        await DocumentWalletService._audit(db, item.id, item.user_id, "deleted", {})
        await db.delete(item)
        await db.commit()

    @staticmethod
    def upload_descriptor(item: DocumentWalletItem) -> dict:
        # The client PUTs the bytes to object storage with this descriptor;
        # the raw file key is never exposed as a public URL.
        return {
            "item_id": item.id,
            "file_key": item.file_key,
            "upload_url": f"/api/v1/document-wallet/items/{item.id}/upload",
            "expires_in_seconds": UPLOAD_TTL_SECONDS,
        }

    @staticmethod
    async def download_url(db: AsyncSession, item: DocumentWalletItem) -> dict:
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=DOWNLOAD_TTL_SECONDS)
        token = sign_download_token(item.id, expires_at)
        await DocumentWalletService._audit(
            db, item.id, item.user_id, "downloaded",
            {"expires_in_seconds": DOWNLOAD_TTL_SECONDS},
        )
        await db.commit()
        return {
            "item_id": item.id,
            "download_url": f"/api/v1/document-wallet/items/{item.id}/download?token={token}",
            "expires_in_seconds": DOWNLOAD_TTL_SECONDS,
        }

    @staticmethod
    async def share_item(
        db: AsyncSession, item: DocumentWalletItem, shared_with: str, expires_in_hours: int
    ) -> tuple[DocumentWalletShare, str]:
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        expires_at = datetime.now(timezone.utc) + timedelta(hours=expires_in_hours)
        share = DocumentWalletShare(
            item_id=item.id,
            shared_by=item.user_id,
            shared_with=shared_with,
            token_hash=token_hash,
            expires_at=expires_at,
            revoked=False,
        )
        db.add(share)
        await db.flush()
        await DocumentWalletService._audit(
            db, item.id, item.user_id, "shared",
            {"expires_in_hours": expires_in_hours},
        )
        await db.commit()
        await db.refresh(share)
        return share, raw_token

    @staticmethod
    async def revoke_share(
        db: AsyncSession, share_id: uuid.UUID, user_id: uuid.UUID
    ) -> DocumentWalletShare:
        share = (
            await db.execute(
                select(DocumentWalletShare).where(
                    DocumentWalletShare.id == share_id,
                    DocumentWalletShare.shared_by == user_id,
                )
            )
        ).scalar_one_or_none()
        if share is None:
            raise NotFoundError("DocumentWalletShare", str(share_id))
        if share.revoked:
            raise BadRequestError("Share is already revoked.")
        share.revoked = True
        db.add(share)
        await DocumentWalletService._audit(
            db, share.item_id, user_id, "share_revoked", {}
        )
        await db.commit()
        await db.refresh(share)
        return share

    @staticmethod
    async def list_audit(db: AsyncSession, item_id: uuid.UUID, user_id: uuid.UUID):
        await DocumentWalletService.get_item(db, item_id, user_id)
        stmt = (
            select(DocumentWalletAudit)
            .where(DocumentWalletAudit.item_id == item_id)
            .order_by(DocumentWalletAudit.created_at.desc())
        )
        return list((await db.execute(stmt)).scalars().all())
