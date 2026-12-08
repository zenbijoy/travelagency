"""
Payment Gateway Webhook Processing & Ledger Service.
Handles HMAC-SHA256 verification and atomic post-payment orchestration:
Confirms booking, credits agency commission, awards loyalty points in a single atomic transaction.
"""

import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import (
    AppException,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.models.payment import PaymentWebhookLog
from app.services.payment_verification import (
    GatewayVerificationBlocked,
    GatewayVerifier,
)
from app.services.pricing import PaymentAmountMismatchError, to_paisa, verify_paid_amount_paisa
from app.core.security import (
    verify_bkash_webhook_signature,
    verify_card_webhook_signature,
    verify_nagad_webhook_signature,
    verify_rocket_webhook_signature,
    verify_stripe_webhook_signature,
)
from app.models.booking import Booking, BookingEvent, BookingPayment
from app.models.payment import Payment
from app.repositories.agency_repository import AgencyRepository
from app.repositories.booking_repository import BookingRepository
from app.repositories.loyalty_repository import LoyaltyRepository
from app.repositories.payment_repository import PaymentRepository
from app.schemas.booking import BookingStatus
from app.schemas.payment import (
    BkashWebhookPayload,
    CardWebhookPayload,
    NagadWebhookPayload,
    PaymentInitiateRequest,
    PaymentResponse,
    RocketWebhookPayload,
    StripeWebhookPayload,
    WebhookResponse,
)
from app.tasks.notification_tasks import send_booking_confirmation_email_task
from app.tasks.ticket_tasks import generate_travel_ticket_task

logger = logging.getLogger(__name__)


class PaymentService:

    # Optional live gateway re-query client (see payment_verification.py).
    # None by default: live re-query is BLOCKED in Phase 0 (no provider
    # credentials). Set once at startup via set_gateway_verifier().
    # Confirmation never depends on this being set: HMAC + exact-amount
    # check below always run. When set, a failed/mismatched re-query
    # rejects the confirmation.
    gateway_verifier: GatewayVerifier | None = None

    @classmethod
    def set_gateway_verifier(cls, verifier: GatewayVerifier | None) -> None:
        cls.gateway_verifier = verifier

    @staticmethod
    async def initiate_payment(
        db: AsyncSession,
        user_id: uuid.UUID,
        request: PaymentInitiateRequest,
    ) -> PaymentResponse:
        """
        Create a pending payment transaction.
        Verifies single-use security nonce if supplied to prevent replay attacks.
        """
        payment_repo = PaymentRepository(db)
        booking_repo = BookingRepository(db)

        # Idempotency check: prevent duplicate charges / multiple submits
        idem_key = request.idempotency_key
        if idem_key:
            existing_payment = await payment_repo.get_by_idempotency_key(user_id, idem_key)
            if existing_payment:
                logger.info(f"Duplicate payment request de-duplicated with idempotency key: {idem_key}")
                redirect_url = f"https://payment.shopnojatra.com/checkout/{existing_payment.id}?tx={existing_payment.transaction_id}"
                return PaymentResponse(
                    id=existing_payment.id,
                    amount=float(existing_payment.amount),
                    currency=existing_payment.currency,
                    method=existing_payment.method,
                    status=existing_payment.status,
                    transaction_id=existing_payment.transaction_id,
                    reference=existing_payment.reference,
                    redirect_url=redirect_url,
                )

        # Nonce verification
        if request.nonce:
            valid_nonce = await payment_repo.verify_and_record_nonce(
                nonce=request.nonce,
                user_id=user_id,
                timestamp_ms=request.timestamp_ms,
            )
            if not valid_nonce:
                raise BadRequestError("Invalid or expired payment security nonce (potential replay attack)")

        booking: Optional[Booking] = None
        authoritative_amount = float(request.amount)
        authoritative_currency = request.currency
        if request.booking_id:
            booking = await booking_repo.get_booking_with_details(request.booking_id)
            if not booking:
                raise NotFoundError("Booking", request.booking_id)
            if booking.user_id != user_id:
                raise PermissionDeniedError("You do not have permission to initiate payment for this booking")
            if booking.status != BookingStatus.PENDING_PAYMENT.value:
                raise BadRequestError(f"Booking cannot be paid in '{booking.status}' status")
            authoritative_amount = float(
                Decimal(str(booking.final_price)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            )
            authoritative_currency = booking.currency or request.currency

        tx_id = f"TXN-{uuid.uuid4().hex[:12].upper()}"
        payment = Payment(
            user_id=user_id,
            amount=authoritative_amount,
            original_amount=authoritative_amount,
            fee=0.0,
            currency=authoritative_currency,
            method=request.method,
            phone=request.phone,
            email=request.email,
            reference=request.reference or (booking.booking_reference if booking else None),
            status="pending",
            transaction_id=tx_id,
            gateway_response={"initiated_at": datetime.now(timezone.utc).isoformat()},
        )
        await payment_repo.add(payment)
        await db.commit()
        await db.refresh(payment)

        # Mock gateway redirect URL for sandbox/development
        redirect_url = f"https://payment.shopnojatra.com/checkout/{payment.id}?tx={tx_id}"

        return PaymentResponse(
            id=payment.id,
            amount=float(payment.amount),
            currency=payment.currency,
            method=payment.method,
            status=payment.status,
            transaction_id=payment.transaction_id,
            reference=payment.reference,
            redirect_url=redirect_url,
        )

    @staticmethod
    async def _execute_atomic_payment_confirmation(
        db: AsyncSession,
        provider: str,
        transaction_id: str,
        booking_reference: Optional[str],
        amount_paid: Optional[float],
        gateway_payload: Dict[str, Any],
    ) -> Tuple[Optional[Booking], Optional[float], Optional[float]]:
        """
        Atomically executes the critical post-payment business logic in a SINGLE transaction:
        1. Confirms the booking
        2. Records/completes payment
        3. Credits agency commission
        4. Awards user loyalty points
        """
        booking_repo = BookingRepository(db)
        loyalty_repo = LoyaltyRepository(db)
        agency_repo = AgencyRepository(db)

        booking: Optional[Booking] = None
        if booking_reference:
            booking = await booking_repo.get_by_reference(booking_reference)

        if not booking:
            # Check by booking UUID
            try:
                b_uuid = uuid.UUID(booking_reference)
                booking = await booking_repo.get_booking_with_details(b_uuid)
            except (ValueError, TypeError) as uuid_err:
                logger.debug(f"Reference '{booking_reference}' is not a UUID: {uuid_err}")

        if not booking:
            logger.warning(f"No booking matched reference '{booking_reference}' for provider {provider}")
            return None, None, None

        # Lock booking row for safe state transition
        locked_booking = await booking_repo.lock_booking_for_update(booking.id)
        now = datetime.now(timezone.utc)

        # Phase 0 guards — these run BEFORE any money/points move:
        #  * cancelled/refunded bookings are terminal: never (re)confirm.
        #  * already-confirmed/completed bookings are a replay: return
        #    idempotently WITHOUT re-crediting commission, re-awarding
        #    loyalty points, or re-recording ledger entries. (Previously
        #    commission + loyalty ran on every call, even replays.)
        if locked_booking.status in (BookingStatus.CANCELLED.value, BookingStatus.REFUNDED.value):
            raise ConflictError(
                f"Booking {locked_booking.booking_reference} is "
                f"'{locked_booking.status}' and cannot be confirmed by a payment."
            )
        if locked_booking.status in (BookingStatus.CONFIRMED.value, BookingStatus.COMPLETED.value):
            logger.info(
                f"[Payment] Replay for already-{locked_booking.status} booking "
                f"{locked_booking.booking_reference} (tx {transaction_id}): "
                "no commission/loyalty/ledger side effects."
            )
            return locked_booking, None, None

        # Phase 0 — server-side amount verification (the critical fix):
        # the gateway-reported amount must equal the booking's server-side
        # final_price to the paisa. ``amount_paid`` was previously accepted
        # as a parameter and then IGNORED, so a callback claiming 1 BDT
        # could confirm a 100,000 BDT booking.
        expected_paisa = to_paisa(locked_booking.final_price)
        try:
            verify_paid_amount_paisa(expected_paisa, amount_paid, locked_booking.currency)
        except PaymentAmountMismatchError as exc:
            raise ConflictError(
                f"Payment amount mismatch for booking "
                f"{locked_booking.booking_reference}: {exc}"
            ) from exc

        # Phase 0 — optional live gateway re-query (BLOCKED by default).
        if PaymentService.gateway_verifier is not None:
            try:
                await PaymentService.gateway_verifier.verify(
                    provider=provider,
                    transaction_id=transaction_id,
                    expected_amount_paisa=expected_paisa,
                    currency=locked_booking.currency,
                )
            except GatewayVerificationBlocked as exc:
                raise ConflictError(
                    "Payment cannot be confirmed: live gateway verification "
                    f"is unavailable ({exc})"
                ) from exc
            except ValueError as exc:
                raise ConflictError(
                    "Payment cannot be confirmed: gateway record does not "
                    f"match this booking ({exc})"
                ) from exc

        transitioned_to_confirmed = True
        created_tickets = []

        # If already confirmed, ensure idempotent completion
        if transitioned_to_confirmed:
            locked_booking.status = BookingStatus.CONFIRMED.value
            locked_booking.confirmed_at = now
            locked_booking.flow_step = "voucher_issued"

            # Create or complete payment record
            payment_record = BookingPayment(
                id=uuid.uuid4(),
                booking_id=locked_booking.id,
                payment_method=provider,
                payment_status="completed",
                amount=locked_booking.final_price,
                currency=locked_booking.currency,
                transaction_id=transaction_id,
                payment_gateway=provider,
                gateway_response=gateway_payload,
                processed_at=now,
            )
            db.add(payment_record)

            # Record booking paid and confirmed event in atomic transaction
            booking_event = BookingEvent(
                booking_id=locked_booking.id,
                type="paid",
                actor_id=locked_booking.user_id,
                payload={
                    "booking_id": str(locked_booking.id),
                    "booking_reference": locked_booking.booking_reference,
                    "status": BookingStatus.CONFIRMED.value,
                    "previous_status": BookingStatus.PENDING_PAYMENT.value,
                    "provider": provider,
                    "transaction_id": transaction_id,
                    "final_price": float(locked_booking.final_price),
                    "amount": float(locked_booking.final_price),
                    "currency": locked_booking.currency,
                    "payment_status": "completed",
                },
                created_at=now,
            )
            db.add(booking_event)

            # Double-entry ledger: record inbound payment into gateway & escrow hold
            from app.services.ledger_service import LedgerService
            await LedgerService.record_payment(
                db=db,
                payment={
                    "id": payment_record.id,
                    "booking_id": locked_booking.id,
                    "amount": locked_booking.final_price,
                    "currency": locked_booking.currency,
                    "agency_id": locked_booking.agency_id,
                },
                booking=locked_booking,
            )

            # Create offline-capable, tamper-proof signed e-tickets inside transaction
            from app.services.ticket_service import TicketService
            created_tickets = await TicketService.create_tickets_for_booking(db, locked_booking)

        # Phase 0: commission + loyalty are side effects of the FIRST
        # confirmation only. They now live inside the
        # `transitioned_to_confirmed` guard; replays return early
        # above and never reach this code, so points/commission
        # cannot double.
            commission_amount: Optional[float] = None
            # Credit agency commission if booking was booked through a partner agency
            if locked_booking.agency_id:
                comm_rate = settings.AGENCY_COMMISSION_PERCENTAGE
                commission_amount = round(float(locked_booking.final_price) * (comm_rate / 100.0), 2)
                await agency_repo.credit_commission(
                    agency_id=locked_booking.agency_id,
                    booking_id=locked_booking.id,
                    amount=commission_amount,
                    commission_rate=comm_rate,
                    currency=locked_booking.currency,
                    reference=f"COMM-{transaction_id}",
                )
                logger.info(
                    f"Credited commission {commission_amount} {locked_booking.currency} to agency {locked_booking.agency_id} "
                    f"for booking {locked_booking.booking_reference}"
                )

            # Award loyalty points using parameterized points per currency spent
            points_to_award = round(
                float(locked_booking.final_price) * settings.LOYALTY_POINTS_PER_CURRENCY_SPENT, 2
            )
            await loyalty_repo.award_points(
                user_id=locked_booking.user_id,
                points=points_to_award,
                description=f"Reward for completed booking {locked_booking.booking_reference}",
                reference_id=transaction_id,
            )
            logger.info(
                f"Awarded {points_to_award} loyalty points to user {locked_booking.user_id} "
                f"for booking {locked_booking.booking_reference}"
            )

        # Stage PaymentSucceededEvent and BookingConfirmedEvent idempotently into transactional outbox
        try:
            from app.notifications.events.booking import BookingConfirmedEvent, PaymentSucceededEvent
            from app.notifications.outbox.publisher import OutboxPublisher

            if transitioned_to_confirmed:
                loaded_passengers = locked_booking.__dict__.get("passengers") or []
                customer_name = (
                    f"{loaded_passengers[0].first_name} {loaded_passengers[0].last_name}"
                    if loaded_passengers
                    else "Valued Guest"
                )
                confirmed_event = BookingConfirmedEvent(
                    booking_id=locked_booking.id,
                    booking_reference=locked_booking.booking_reference,
                    user_id=locked_booking.user_id,
                    customer_name=customer_name,
                    product_type=locked_booking.product_type,
                    destination=locked_booking.destination_city,
                    total_paid=float(locked_booking.final_price),
                    currency=locked_booking.currency,
                    start_date=str(locked_booking.start_date) if locked_booking.start_date else None,
                    ticket_ids=[str(t.id) for t in created_tickets if hasattr(t, "id")],
                    headers={"source_service": "payment_service", "causation_id": transaction_id},
                )
                await OutboxPublisher.publish_idempotent(
                    db,
                    confirmed_event,
                    idempotency_key=f"booking_confirmed:{locked_booking.id}",
                )

            succeeded_event = PaymentSucceededEvent(
                payment_id=(
                    payment_record.id
                    if "payment_record" in locals() and getattr(payment_record, "id", None) is not None
                    else uuid.uuid4()
                ),
                booking_id=locked_booking.id,
                user_id=locked_booking.user_id,
                amount=float(locked_booking.final_price),
                currency=locked_booking.currency,
                gateway=provider,
                gateway_transaction_id=transaction_id,
                invoice_url=f"/invoices/{transaction_id}",
                headers={"source_service": "payment_service", "causation_id": transaction_id},
            )
            await OutboxPublisher.publish_idempotent(
                db,
                succeeded_event,
                idempotency_key=f"payment_succeeded:{locked_booking.id}:{transaction_id}",
            )
        except Exception as outbox_err:
            logger.warning(f"Could not stage PaymentSucceededEvent into outbox: {outbox_err}")

        await db.commit()
        await db.refresh(locked_booking)

        # Real-time WebSocket push to listening mobile clients
        try:
            from app.websockets.connection_manager import ws_manager
            await ws_manager.broadcast_to_channel(
                f"booking:{locked_booking.id}",
                {
                    "event": "booking_confirmed",
                    "booking_id": str(locked_booking.id),
                    "booking_reference": locked_booking.booking_reference,
                    "status": "confirmed",
                    "transaction_id": transaction_id,
                    "commission_credited": commission_amount,
                    "loyalty_points_awarded": points_to_award,
                },
            )
        except Exception as ws_err:
            logger.warning(f"WebSocket broadcast non-fatal exception: {ws_err}")

        # Enqueue async Celery tasks
        try:
            ticket_payload = {
                "booking_reference": locked_booking.booking_reference,
                "passenger_name": (
                    f"{locked_booking.passengers[0].first_name} {locked_booking.passengers[0].last_name}"
                    if locked_booking.passengers
                    else "Valued Traveler"
                ),
                "destination_city": locked_booking.destination_city,
                "start_date": str(locked_booking.start_date) if locked_booking.start_date else "N/A",
                "end_date": str(locked_booking.end_date) if locked_booking.end_date else "N/A",
                "total_price": float(locked_booking.final_price),
                "currency": locked_booking.currency,
                "product_type": locked_booking.product_type,
                "issue_date": now.strftime("%Y-%m-%d"),
            }
            generate_travel_ticket_task.delay(ticket_payload)

            if locked_booking.passengers and locked_booking.passengers[0].email:
                send_booking_confirmation_email_task.delay(
                    locked_booking.passengers[0].email,
                    {
                        "booking_reference": locked_booking.booking_reference,
                        "destination_city": locked_booking.destination_city,
                        "final_price": float(locked_booking.final_price),
                        "currency": locked_booking.currency,
                    },
                )
        except Exception as task_err:
            logger.warning(f"Background task dispatch non-fatal failure: {task_err}")

        return locked_booking, commission_amount, points_to_award

    @staticmethod
    async def process_payment_confirmation(
        db: AsyncSession,
        provider: str,
        transaction_id: str,
        booking_reference: Optional[str] = None,
        amount_paid: Optional[float] = None,
        gateway_payload: Optional[Dict[str, Any]] = None,
        is_success: bool = True,
        failure_reason: Optional[str] = None,
        user_id: Optional[uuid.UUID] = None,
        booking_id: Optional[uuid.UUID] = None,
    ) -> Tuple[Optional[Booking], Optional[float], Optional[float]]:
        """
        Processes payment confirmation or failure, staging the appropriate domain event (PaymentSucceededEvent or PaymentFailedEvent)
        into the transactional outbox table.
        """
        payload = gateway_payload or {}
        if is_success:
            return await PaymentService._execute_atomic_payment_confirmation(
                db=db,
                provider=provider,
                transaction_id=transaction_id,
                booking_reference=booking_reference,
                amount_paid=amount_paid,
                gateway_payload=payload,
            )
        else:
            # Payment failed: stage PaymentFailedEvent into transactional outbox
            try:
                from app.notifications.events.booking import PaymentFailedEvent
                from app.notifications.outbox.publisher import OutboxPublisher
                failed_event = PaymentFailedEvent(
                    payment_id=uuid.uuid4(),
                    booking_id=booking_id or uuid.uuid4(),
                    user_id=user_id or uuid.uuid4(),
                    amount=amount_paid or 0.0,
                    failure_reason=failure_reason or "Payment failed or declined by gateway",
                    retry_url=f"/checkout/{booking_reference or ''}",
                )
                await OutboxPublisher.publish(db, failed_event)
            except Exception as outbox_err:
                logger.warning(f"Could not stage PaymentFailedEvent into outbox: {outbox_err}")
            return None, None, None

    @staticmethod
    async def _claim_webhook(
        db: AsyncSession,
        provider: str,
        provider_transaction_id: str | None,
        idempotency_key: str,
        payload_hash: str,
        client_ip: str | None,
    ) -> tuple[PaymentWebhookLog | None, str]:
        """Claim one webhook delivery before any business processing.

        Returns ``(log, action)`` where action is:
          * ``"proceed"`` — first delivery (or a retry after a previous
            attempt failed); process it and finalise the claimed row.
          * ``"duplicate"`` — this key already processed successfully;
            return the idempotent duplicate response, process nothing.
          * ``"retry_later"`` — another worker is processing this key
            right now (row stuck at "received"); the caller raises
            409 so the gateway retries later instead of double-processing.
        """
        payment_repo = PaymentRepository(db)
        log, claimed = await payment_repo.claim_webhook_log(
            provider=provider,
            provider_transaction_id=provider_transaction_id,
            idempotency_key=idempotency_key,
            payload_hash=payload_hash,
            client_ip=client_ip,
        )
        if claimed:
            return log, "proceed"
        if log is None:
            return None, "retry_later"
        if log.status == "processed":
            return log, "duplicate"
        if log.status == "received":
            return log, "retry_later"
        # "failed"/"ignored": a previous attempt died before processing.
        # Reuse the row so a gateway retry can still be processed.
        log.status = "received"
        log.payload_hash = payload_hash
        log.error_message = None
        await db.flush()
        return log, "proceed"

    @staticmethod
    async def _fail_claimed_webhook(
        db: AsyncSession, webhook_log: PaymentWebhookLog | None, error_message: str
    ) -> None:
        """Mark a claimed webhook row failed (so a retry may proceed) and commit."""
        if webhook_log is None:
            return
        payment_repo = PaymentRepository(db)
        await payment_repo.update_webhook_log_status(webhook_log, "failed", error_message=error_message)
        await db.commit()

    @staticmethod
    async def process_bkash_webhook(
        db: AsyncSession,
        raw_body: bytes,
        signature: Optional[str],
        payload: BkashWebhookPayload,
        client_ip: Optional[str] = None,
    ) -> WebhookResponse:
        """bKash webhook handler with HMAC-SHA256 and atomic multi-ledger update."""
        payment_repo = PaymentRepository(db)
        payload_hash = hashlib.sha256(raw_body).hexdigest()
        idempotency_key = f"bkash:{payload.paymentID}:{payload.trxID or ''}"

        # 1. Phase 0 claim-first idempotency: the audit row is inserted NOW
        # under the DB unique key, before signature checks or processing.
        webhook_log, _claim_action = await PaymentService._claim_webhook(
            db=db,
            provider="bkash",
            provider_transaction_id=payload.trxID or payload.paymentID,
            idempotency_key=idempotency_key,
            payload_hash=payload_hash,
            client_ip=client_ip,
        )
        if _claim_action == "duplicate":
            logger.info(f"Duplicate bKash webhook ignored idempotently: {idempotency_key}")
            return WebhookResponse(
                success=True,
                message="Duplicate webhook ignored; already processed successfully",
                status="completed",
                transaction_id=payload.trxID or payload.paymentID,
            )
        if _claim_action == "retry_later":
            raise ConflictError("bKash webhook delivery is already being processed; retry later.")

        # 2. Strict HMAC-SHA256 Signature Verification
        if not verify_bkash_webhook_signature(raw_body, signature):
            await PaymentService._fail_claimed_webhook(
                db, webhook_log, "Invalid HMAC-SHA256 signature"
            )
            raise AuthenticationError("Invalid bKash webhook HMAC signature")

        # 3. Process Status
        status_str = (payload.transactionStatus or "").lower()
        if status_str in ("completed", "success"):
            try:
                booking, comm, points = await PaymentService._execute_atomic_payment_confirmation(
                    db=db,
                    provider="bkash",
                    transaction_id=payload.trxID or payload.paymentID,
                    booking_reference=payload.merchantInvoiceNumber,
                    amount_paid=float(payload.amount) if payload.amount else None,
                    gateway_payload=payload.model_dump(),
                )
            except AppException as exc:
                # Amount mismatch / terminal booking / gateway re-query
                # failure: mark the claim failed so a corrected gateway
                # retry can still be processed; never confirm the booking.
                await PaymentService._fail_claimed_webhook(db, webhook_log, str(exc))
                raise
            await payment_repo.update_webhook_log_status(
                webhook_log, "processed", signature_verified=True
            )
            await db.commit()

            return WebhookResponse(
                success=True,
                message="bKash payment successfully verified and booking confirmed",
                booking_id=booking.id if booking else None,
                booking_reference=booking.booking_reference if booking else None,
                status="completed",
                transaction_id=payload.trxID or payload.paymentID,
                commission_credited=comm,
                loyalty_points_awarded=points,
            )
        else:
            await payment_repo.update_webhook_log_status(
                webhook_log, "ignored", signature_verified=True
            )
            await db.commit()
            return WebhookResponse(
                success=False,
                message=f"bKash transaction status is {payload.transactionStatus}",
                status=status_str or "failed",
                transaction_id=payload.trxID,
            )

    @staticmethod
    async def process_nagad_webhook(
        db: AsyncSession,
        raw_body: bytes,
        signature: Optional[str],
        payload: NagadWebhookPayload,
        client_ip: Optional[str] = None,
    ) -> WebhookResponse:
        """Nagad payment webhook with HMAC-SHA256 and atomic multi-ledger update."""
        payment_repo = PaymentRepository(db)
        payload_hash = hashlib.sha256(raw_body).hexdigest()
        idempotency_key = f"nagad:{payload.orderId}:{payload.paymentRefId or ''}"

        webhook_log, _claim_action = await PaymentService._claim_webhook(
            db=db,
            provider="nagad",
            provider_transaction_id=payload.paymentRefId or payload.orderId,
            idempotency_key=idempotency_key,
            payload_hash=payload_hash,
            client_ip=client_ip,
        )
        if _claim_action == "duplicate":
            return WebhookResponse(
                success=True,
                message="Duplicate Nagad webhook ignored; already processed",
                status="completed",
                transaction_id=payload.paymentRefId or payload.orderId,
            )
        if _claim_action == "retry_later":
            raise ConflictError("Nagad webhook delivery is already being processed; retry later.")

        if not verify_nagad_webhook_signature(raw_body, signature):
            await PaymentService._fail_claimed_webhook(
                db, webhook_log, "Invalid HMAC-SHA256 signature"
            )
            raise AuthenticationError("Invalid Nagad webhook HMAC signature")

        status_str = (payload.status or "").lower()
        if status_str in ("success", "completed"):
            try:
                booking, comm, points = await PaymentService._execute_atomic_payment_confirmation(
                    db=db,
                    provider="nagad",
                    transaction_id=payload.paymentRefId or payload.orderId,
                    booking_reference=payload.orderId,
                    amount_paid=float(payload.amount) if payload.amount else None,
                    gateway_payload=payload.model_dump(),
                )
            except AppException as exc:
                await PaymentService._fail_claimed_webhook(db, webhook_log, str(exc))
                raise
            await payment_repo.update_webhook_log_status(
                webhook_log, "processed", signature_verified=True
            )
            await db.commit()

            return WebhookResponse(
                success=True,
                message="Nagad payment successfully verified and booking confirmed",
                booking_id=booking.id if booking else None,
                booking_reference=booking.booking_reference if booking else None,
                status="completed",
                transaction_id=payload.paymentRefId or payload.orderId,
                commission_credited=comm,
                loyalty_points_awarded=points,
            )
        else:
            await payment_repo.update_webhook_log_status(
                webhook_log, "ignored", signature_verified=True
            )
            await db.commit()
            return WebhookResponse(
                success=False,
                message=f"Nagad transaction status is {payload.status}",
                status=status_str or "failed",
                transaction_id=payload.paymentRefId,
            )

    @staticmethod
    async def process_rocket_webhook(
        db: AsyncSession,
        raw_body: bytes,
        signature: Optional[str],
        payload: RocketWebhookPayload,
        client_ip: Optional[str] = None,
    ) -> WebhookResponse:
        """DBBL Rocket payment webhook with HMAC-SHA256 and atomic multi-ledger update."""
        payment_repo = PaymentRepository(db)
        payload_hash = hashlib.sha256(raw_body).hexdigest()
        idempotency_key = f"rocket:{payload.rocketTransactionId}"

        webhook_log, _claim_action = await PaymentService._claim_webhook(
            db=db,
            provider="rocket",
            provider_transaction_id=payload.rocketTransactionId,
            idempotency_key=idempotency_key,
            payload_hash=payload_hash,
            client_ip=client_ip,
        )
        if _claim_action == "duplicate":
            return WebhookResponse(
                success=True,
                message="Duplicate Rocket webhook ignored",
                status="completed",
                transaction_id=payload.rocketTransactionId,
            )
        if _claim_action == "retry_later":
            raise ConflictError("Rocket webhook delivery is already being processed; retry later.")

        if not verify_rocket_webhook_signature(raw_body, signature):
            await PaymentService._fail_claimed_webhook(
                db, webhook_log, "Invalid Rocket HMAC signature"
            )
            raise AuthenticationError("Invalid Rocket webhook HMAC signature")

        if payload.status.upper() == "SUCCESS":
            try:
                booking, comm, points = await PaymentService._execute_atomic_payment_confirmation(
                    db=db,
                    provider="rocket",
                    transaction_id=payload.rocketTransactionId,
                    booking_reference=payload.invoiceNumber,
                    amount_paid=payload.amount,
                    gateway_payload=payload.model_dump(),
                )
            except AppException as exc:
                await PaymentService._fail_claimed_webhook(db, webhook_log, str(exc))
                raise
            await payment_repo.update_webhook_log_status(
                webhook_log, "processed", signature_verified=True
            )
            await db.commit()

            return WebhookResponse(
                success=True,
                message="Rocket payment successfully verified and booking confirmed",
                booking_id=booking.id if booking else None,
                booking_reference=booking.booking_reference if booking else None,
                status="completed",
                transaction_id=payload.rocketTransactionId,
                commission_credited=comm,
                loyalty_points_awarded=points,
            )
        else:
            await payment_repo.update_webhook_log_status(
                webhook_log, "ignored", signature_verified=True
            )
            await db.commit()
            return WebhookResponse(
                success=False,
                message=f"Rocket status: {payload.status}",
                status=payload.status.lower(),
                transaction_id=payload.rocketTransactionId,
            )

    @staticmethod
    async def process_stripe_webhook(
        db: AsyncSession,
        raw_body: bytes,
        signature: Optional[str],
        payload: StripeWebhookPayload,
        client_ip: Optional[str] = None,
    ) -> WebhookResponse:
        """Stripe webhook with HMAC signature verification and atomic multi-ledger update."""
        payment_repo = PaymentRepository(db)
        payload_hash = hashlib.sha256(raw_body).hexdigest()
        idempotency_key = f"stripe:{payload.id}"

        webhook_log, _claim_action = await PaymentService._claim_webhook(
            db=db,
            provider="stripe",
            provider_transaction_id=payload.id,
            idempotency_key=idempotency_key,
            payload_hash=payload_hash,
            client_ip=client_ip,
        )
        if _claim_action == "duplicate":
            return WebhookResponse(
                success=True,
                message="Duplicate Stripe webhook ignored",
                status="completed",
                transaction_id=payload.id,
            )
        if _claim_action == "retry_later":
            raise ConflictError("Stripe webhook delivery is already being processed; retry later.")

        if not verify_stripe_webhook_signature(raw_body, signature):
            await PaymentService._fail_claimed_webhook(
                db, webhook_log, "Invalid Stripe webhook signature"
            )
            raise AuthenticationError("Invalid Stripe webhook HMAC signature")

        if payload.type in ("payment_intent.succeeded", "checkout.session.completed"):
            obj = payload.data.get("object", {})
            metadata = obj.get("metadata", {})
            booking_ref = metadata.get("booking_reference") or obj.get("client_reference_id")
            amount_cents = obj.get("amount_received") or obj.get("amount_total")
            amount_paid = float(amount_cents) / 100.0 if amount_cents else None

            try:
                booking, comm, points = await PaymentService._execute_atomic_payment_confirmation(
                    db=db,
                    provider="stripe",
                    transaction_id=payload.id,
                    booking_reference=booking_ref,
                    amount_paid=amount_paid,
                    gateway_payload=payload.model_dump(),
                )
            except AppException as exc:
                await PaymentService._fail_claimed_webhook(db, webhook_log, str(exc))
                raise
            await payment_repo.update_webhook_log_status(
                webhook_log, "processed", signature_verified=True
            )
            await db.commit()

            return WebhookResponse(
                success=True,
                message="Stripe payment successfully verified and booking confirmed",
                booking_id=booking.id if booking else None,
                booking_reference=booking.booking_reference if booking else None,
                status="completed",
                transaction_id=payload.id,
                commission_credited=comm,
                loyalty_points_awarded=points,
            )
        else:
            await payment_repo.update_webhook_log_status(
                webhook_log, "ignored", signature_verified=True
            )
            await db.commit()
            return WebhookResponse(
                success=True,
                message=f"Stripe event {payload.type} received (no action needed)",
                status="ignored",
                transaction_id=payload.id,
            )

    @staticmethod
    async def process_card_webhook(
        db: AsyncSession,
        raw_body: bytes,
        signature: Optional[str],
        payload: CardWebhookPayload,
        client_ip: Optional[str] = None,
    ) -> WebhookResponse:
        """Card gateway (SSLCommerz / CyberSource) webhook with HMAC-SHA256."""
        payment_repo = PaymentRepository(db)
        payload_hash = hashlib.sha256(raw_body).hexdigest()
        idempotency_key = f"card:{payload.tran_id}:{payload.val_id or ''}"

        webhook_log, _claim_action = await PaymentService._claim_webhook(
            db=db,
            provider="card",
            provider_transaction_id=payload.val_id or payload.tran_id,
            idempotency_key=idempotency_key,
            payload_hash=payload_hash,
            client_ip=client_ip,
        )
        if _claim_action == "duplicate":
            return WebhookResponse(
                success=True,
                message="Duplicate card webhook ignored",
                status="completed",
                transaction_id=payload.val_id or payload.tran_id,
            )
        if _claim_action == "retry_later":
            raise ConflictError("Card webhook delivery is already being processed; retry later.")

        if not verify_card_webhook_signature(raw_body, signature):
            await PaymentService._fail_claimed_webhook(
                db, webhook_log, "Invalid card HMAC signature"
            )
            raise AuthenticationError("Invalid card webhook HMAC signature")

        if payload.status.upper() == "VALID":
            try:
                booking, comm, points = await PaymentService._execute_atomic_payment_confirmation(
                    db=db,
                    provider="card",
                    transaction_id=payload.val_id or payload.tran_id,
                    booking_reference=payload.tran_id,
                    amount_paid=payload.amount,
                    gateway_payload=payload.model_dump(),
                )
            except AppException as exc:
                await PaymentService._fail_claimed_webhook(db, webhook_log, str(exc))
                raise
            await payment_repo.update_webhook_log_status(
                webhook_log, "processed", signature_verified=True
            )
            await db.commit()

            return WebhookResponse(
                success=True,
                message="Card payment successfully verified and booking confirmed",
                booking_id=booking.id if booking else None,
                booking_reference=booking.booking_reference if booking else None,
                status="completed",
                transaction_id=payload.val_id or payload.tran_id,
                commission_credited=comm,
                loyalty_points_awarded=points,
            )
        else:
            await payment_repo.update_webhook_log_status(
                webhook_log, "ignored", signature_verified=True
            )
            await db.commit()
            return WebhookResponse(
                success=False,
                message=f"Card transaction status: {payload.status}",
                status=payload.status.lower(),
                transaction_id=payload.tran_id,
            )
