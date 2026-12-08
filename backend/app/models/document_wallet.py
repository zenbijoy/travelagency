"""
Document wallet models (Feature 5).

Only metadata is stored here. File bytes live in object storage behind a
signed URL; document numbers / file content are NEVER written to the
audit table or to logs -- audit rows carry only item ids, actions and
non-sensitive counts.
"""

import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy import func, BigInteger, Boolean, Date, DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class DocumentWalletItem(Base, TimestampMixin, UUIDMixin):
    __tablename__ = "document_wallet_items"

    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    doc_type: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    file_key: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    mime_type: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    size_bytes: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    expires_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    metadata_: Mapped[Dict[str, Any]] = mapped_column("metadata", JSON, default=dict)


class DocumentWalletShare(Base, UUIDMixin):
    __tablename__ = "document_wallet_shares"

    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document_wallet_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    shared_by: Mapped[uuid.UUID] = mapped_column(nullable=False)
    shared_with: Mapped[str] = mapped_column(Text, nullable=False)
    token_hash: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(), nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(), nullable=False)


class DocumentWalletAudit(Base, UUIDMixin):
    __tablename__ = "document_wallet_audit"

    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document_wallet_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(), nullable=False)
