"""
Payment Data Access Repository.
Handles payment persistence, replay nonce protection, and idempotency audit logging.
"""

import time
import uuid
from typing import Any, Dict, Optional
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.payment import (
    Payment,
    PaymentSecurityNonce,
    PaymentTransaction,
    PaymentWebhookLog,
)
from app.repositories.base import BaseRepository


class PaymentRepository(BaseRepository[Payment]):

    def __init__(self, db: AsyncSession):
        super().__init__(Payment, db)

    async def get_by_reference(self, reference: str) -> Optional[Payment]:
        """Find payment by booking reference or external reference."""
        stmt = select(Payment).where(Payment.reference == reference.strip())
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    async def get_by_transaction_id(self, tx_id: str) -> Optional[Payment]:
        """Find payment by transaction id."""
        stmt = select(Payment).where(Payment.transaction_id == tx_id.strip())
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    async def get_by_idempotency_key(self, user_id: uuid.UUID, key: str) -> Optional[Payment]:
        """Find recent payment for this user matching idempotency key to prevent double charge."""
        stmt = (
            select(Payment)
            .where(
                Payment.user_id == user_id,
                Payment.reference.ilike(f"%{key}%")
            )
            .order_by(Payment.created_at.desc())
            .limit(1)
        )
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    async def verify_and_record_nonce(
        self,
        nonce: str,
        user_id: Optional[uuid.UUID] = None,
        timestamp_ms: Optional[int] = None,
    ) -> bool:
        """
        Verify single-use cryptographic nonce within a 5-minute time window.
        Returns False if timestamp is stale (>5 min) or if duplicate nonce (replay attack).
        """
        if not nonce or len(nonce.strip()) < settings.NONCE_MIN_LENGTH:
            return False

        current_ms = int(time.time() * 1000)
        ts = timestamp_ms if timestamp_ms else current_ms
        expiry_window_ms = settings.NONCE_EXPIRY_SECONDS * 1000
        if abs(current_ms - ts) > expiry_window_ms:
            return False

        try:
            nonce_record = PaymentSecurityNonce(
                nonce=nonce.strip(),
                user_id=user_id,
                timestamp=ts,
            )
            self.db.add(nonce_record)
            await self.db.flush()
            return True
        except IntegrityError:
            # Duplicate nonce detected
            return False

    async def check_webhook_idempotency(self, idempotency_key: str) -> Optional[PaymentWebhookLog]:
        """Look up existing webhook execution record to prevent duplicate processing."""
        stmt = select(PaymentWebhookLog).where(PaymentWebhookLog.idempotency_key == idempotency_key.strip())
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    async def claim_webhook_log(
        self,
        provider: str,
        provider_transaction_id: Optional[str],
        idempotency_key: str,
        payload_hash: str,
        client_ip: Optional[str] = None,
    ) -> tuple[Optional[PaymentWebhookLog], bool]:
        """Claim a webhook delivery BEFORE any business processing.

        Phase 0: inserts the audit row with status="received" under the
        DB unique constraint on ``idempotency_key``. Returns
        ``(log, True)`` for the first delivery and ``(existing, False)``
        when a concurrent/duplicate delivery already claimed the key —
        the caller must then return the idempotent duplicate response
        WITHOUT re-running confirmation, commission or loyalty. This
        closes the old check-then-insert race where two concurrent
        deliveries both passed ``check_webhook_idempotency`` and both
        confirmed/credited the booking.
        """
        log = PaymentWebhookLog(
            provider=provider,
            provider_transaction_id=provider_transaction_id,
            signature_verified=False,
            idempotency_key=idempotency_key.strip(),
            payload_hash=payload_hash,
            status="received",
            client_ip=client_ip,
        )
        # Phase 0: the claim insert runs inside a SAVEPOINT, not the raw
        # session transaction. A duplicate key then rolls back only the
        # savepoint (the session — and any objects the caller already
        # loaded — stay usable), instead of a full session rollback
        # expiring everything attached to it.
        try:
            async with self.db.begin_nested():
                self.db.add(log)
                await self.db.flush()
        except IntegrityError:
            existing = await self.check_webhook_idempotency(idempotency_key)
            return existing, False
        return log, True

    async def update_webhook_log_status(
        self,
        log: PaymentWebhookLog,
        status: str,
        error_message: Optional[str] = None,
        signature_verified: Optional[bool] = None,
    ) -> PaymentWebhookLog:
        """Move a claimed webhook log to processed/failed/ignored."""
        log.status = status
        if error_message is not None:
            log.error_message = error_message
        if signature_verified is not None:
            log.signature_verified = signature_verified
        if status == "processed":
            from datetime import datetime, timezone

            log.processed_at = datetime.now(timezone.utc)
        await self.db.flush()
        return log

    async def record_webhook_log(
        self,
        provider: str,
        provider_transaction_id: Optional[str],
        signature_verified: bool,
        idempotency_key: Optional[str],
        payload_hash: str,
        status: str,
        error_message: Optional[str] = None,
        client_ip: Optional[str] = None,
    ) -> PaymentWebhookLog:
        """Persist structured audit log for inbound webhook."""
        log = PaymentWebhookLog(
            provider=provider,
            provider_transaction_id=provider_transaction_id,
            signature_verified=signature_verified,
            idempotency_key=idempotency_key,
            payload_hash=payload_hash,
            status=status,
            error_message=error_message,
            client_ip=client_ip,
        )
        self.db.add(log)
        await self.db.flush()
        return log
