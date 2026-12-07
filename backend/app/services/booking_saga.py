"""
Unified Multi-Service Booking Orchestrator & Saga Execution Engine.
Coordinates atomic multi-vendor bookings (Flight, Hotel, Rail, Bus, Guide, Vehicle, Tour, Visa, Insurance)
with durable saga idempotency, real inventory/supplier reservations, async provider confirmation
callbacks, and reverse-order compensating rollbacks.
"""

from datetime import datetime, timezone
import hashlib
import hmac
import logging
from typing import Any, Dict, List, Optional
import uuid
import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.booking import Booking, BookingEvent, BookingItem, BookingSagaExecution
from app.models.flight import Flight
from app.models.hotel import HotelRoom, HotelRoomAvailability
from app.models.marketplace import ProviderProfileModel
from app.models.ride import RiderVehicle

logger = logging.getLogger(__name__)


class BookingSagaStepResult:
    def __init__(
        self,
        service_type: str,
        provider_code: str,
        success: bool,
        reference: Optional[str] = None,
        error: Optional[str] = None,
        callback_status: str = "confirmed",
        reservation_meta: Optional[Dict[str, Any]] = None,
    ):
        self.service_type = service_type
        self.provider_code = provider_code
        self.success = success
        self.reference = reference
        self.error = error
        self.callback_status = callback_status
        self.reservation_meta = reservation_meta or {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.service_type,
            "provider_code": self.provider_code,
            "success": self.success,
            "reference": self.reference,
            "error": self.error,
            "callback_status": self.callback_status,
            "reservation_meta": self.reservation_meta,
        }


def compute_saga_callback_signature(saga_id: str, item_ref: str) -> str:
    """Compute HMAC-SHA256 signature authenticating supplier confirmation callbacks."""
    secret = (settings.SECRET_KEY or settings.SUPABASE_JWT_SECRET or "shopnojatra-saga").encode("utf-8")
    msg = f"{saga_id}:{item_ref}".encode("utf-8")
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


class BookingSagaOrchestrator:
    """
    Executes a durable Multi-Vendor Travel Booking Saga with real DB inventory locking,
    external supplier webhook callback handshakes, and reverse-order compensation.
    """

    @classmethod
    async def _reserve_provider_step(
        cls,
        session: AsyncSession,
        saga_id: uuid.UUID,
        booking_ref: str,
        svc: Dict[str, Any],
    ) -> BookingSagaStepResult:
        svc_type = str(svc.get("service_type") or svc.get("type") or "tour").lower()
        provider = str(svc.get("provider", "SHOPNOJATRA_CORE"))
        qty = max(1, int(svc.get("quantity", 1)))
        raw_product_id = svc.get("product_id")
        product_uuid: Optional[uuid.UUID] = None
        if raw_product_id:
            try:
                product_uuid = uuid.UUID(str(raw_product_id))
            except ValueError:
                return BookingSagaStepResult(
                    service_type=svc_type,
                    provider_code=provider,
                    success=False,
                    error=f"Invalid product_id '{raw_product_id}' for {svc_type}",
                    callback_status="rejected",
                )

        item_ref = f"SUP-{svc_type[:3].upper()}-{uuid.uuid4().hex[:6].upper()}"
        reservation_meta: Dict[str, Any] = {
            "provider": provider,
            "provider_reference": item_ref,
            "product_id": str(product_uuid) if product_uuid else None,
            "quantity": qty,
            "provider_cancel_url": svc.get("provider_cancel_url"),
            "compensated": False,
        }

        # 1. Real Database Inventory / Availability Checks & Locks
        if svc_type == "flight" and product_uuid:
            flight = (
                await session.execute(
                    select(Flight).where(Flight.id == product_uuid).with_for_update()
                )
            ).scalar_one_or_none()
            if not flight:
                return BookingSagaStepResult(
                    service_type=svc_type, provider_code=provider, success=False,
                    error="Target flight schedule not found.", callback_status="rejected"
                )
            if flight.status == "cancelled" or flight.available_seats < qty:
                return BookingSagaStepResult(
                    service_type=svc_type, provider_code=provider, success=False,
                    error="Flight seat inventory depleted or cancelled.", callback_status="rejected"
                )
            flight.available_seats -= qty
            reservation_meta["inventory_table"] = "flights"
            reservation_meta["inventory_id"] = str(flight.id)

        elif svc_type == "hotel" and product_uuid:
            room = (
                await session.execute(
                    select(HotelRoom).where(HotelRoom.id == product_uuid).with_for_update()
                )
            ).scalar_one_or_none()
            if not room or not room.is_available:
                return BookingSagaStepResult(
                    service_type=svc_type, provider_code=provider, success=False,
                    error="Target hotel room is unavailable.", callback_status="rejected"
                )
            avail_rows = (
                await session.execute(
                    select(HotelRoomAvailability)
                    .where(
                        HotelRoomAvailability.room_id == product_uuid,
                        HotelRoomAvailability.is_blocked.is_(False),
                    )
                    .with_for_update()
                )
            ).scalars().all()
            if avail_rows:
                for row in avail_rows:
                    if row.available_count < qty:
                        return BookingSagaStepResult(
                            service_type=svc_type, provider_code=provider, success=False,
                            error="Hotel room allotment depleted for requested dates.", callback_status="rejected"
                        )
                for row in avail_rows:
                    row.available_count -= qty
                reservation_meta["inventory_table"] = "hotel_room_availability"
                reservation_meta["availability_ids"] = [str(r.id) for r in avail_rows]

        elif svc_type == "guide" and product_uuid:
            guide = (
                await session.execute(
                    select(ProviderProfileModel).where(ProviderProfileModel.id == product_uuid).with_for_update()
                )
            ).scalar_one_or_none()
            if not guide or not guide.is_available or guide.verification_status not in ("verified", "approved"):
                return BookingSagaStepResult(
                    service_type=svc_type, provider_code=provider, success=False,
                    error="Assigned local guide is unavailable or unverified.", callback_status="rejected"
                )
            reservation_meta["inventory_table"] = "provider_profiles"
            reservation_meta["inventory_id"] = str(guide.id)

        elif svc_type in ("vehicle", "car") and product_uuid:
            vehicle = (
                await session.execute(
                    select(RiderVehicle).where(RiderVehicle.id == product_uuid).with_for_update()
                )
            ).scalar_one_or_none()
            if not vehicle or not vehicle.is_verified:
                return BookingSagaStepResult(
                    service_type=svc_type, provider_code=provider, success=False,
                    error="Assigned vehicle is unverified or unavailable.", callback_status="rejected"
                )
            reservation_meta["inventory_table"] = "rider_vehicles"
            reservation_meta["inventory_id"] = str(vehicle.id)

        # 2. Real External Supplier Reservation & Callback Handshake
        callback_url = svc.get("provider_callback_url")
        callback_status = "confirmed"
        if callback_url:
            callback_token = compute_saga_callback_signature(str(saga_id), item_ref)
            reservation_meta["callback_token"] = callback_token
            payload = {
                "saga_id": str(saga_id),
                "booking_reference": booking_ref,
                "service_type": svc_type,
                "provider": provider,
                "item_reference": item_ref,
                "quantity": qty,
                "callback_endpoint": "/api/v1/admin/bookings/saga/provider-callback",
                "callback_signature": callback_token,
            }
            try:
                async with httpx.AsyncClient(timeout=8.0) as http_client:
                    resp = await http_client.post(str(callback_url), json=payload)
                if resp.status_code >= 400:
                    return BookingSagaStepResult(
                        service_type=svc_type,
                        provider_code=provider,
                        success=False,
                        error=f"Supplier webhook rejected reservation ({resp.status_code}).",
                        callback_status="rejected",
                        reservation_meta=reservation_meta,
                    )
                resp_json = resp.json() if resp.content else {}
                ext_ref = resp_json.get("provider_reference") or resp_json.get("pnr")
                if ext_ref:
                    item_ref = str(ext_ref)
                    reservation_meta["provider_reference"] = item_ref
                if resp_json.get("accepted") is False or resp_json.get("status") == "rejected":
                    return BookingSagaStepResult(
                        service_type=svc_type,
                        provider_code=provider,
                        success=False,
                        error=resp_json.get("error") or "Supplier declined reservation request.",
                        callback_status="rejected",
                        reservation_meta=reservation_meta,
                    )
                if resp_json.get("status") in ("pending", "awaiting_callback"):
                    callback_status = "awaiting_callback"
            except httpx.HTTPError as exc:
                return BookingSagaStepResult(
                    service_type=svc_type,
                    provider_code=provider,
                    success=False,
                    error=f"Supplier communication failed: {exc}",
                    callback_status="rejected",
                    reservation_meta=reservation_meta,
                )

        return BookingSagaStepResult(
            service_type=svc_type,
            provider_code=provider,
            success=True,
            reference=item_ref,
            callback_status=callback_status,
            reservation_meta=reservation_meta,
        )

    @classmethod
    async def _compensate_reserved_steps(
        cls,
        session: AsyncSession,
        booking: Booking,
        reserved_items: List[BookingItem],
        reason: str,
    ) -> List[Dict[str, Any]]:
        """Execute reverse-order compensating rollbacks on previously reserved supplier steps."""
        compensation_log: List[Dict[str, Any]] = []
        for item in reversed(reserved_items):
            meta = dict(item.item_metadata or {})
            if meta.get("compensated"):
                continue

            table = meta.get("inventory_table")
            qty = int(item.quantity or 1)
            if table == "flights" and meta.get("inventory_id"):
                flight = (
                    await session.execute(
                        select(Flight).where(Flight.id == uuid.UUID(meta["inventory_id"])).with_for_update()
                    )
                ).scalar_one_or_none()
                if flight:
                    flight.available_seats += qty

            elif table == "hotel_room_availability" and meta.get("availability_ids"):
                for av_id in meta["availability_ids"]:
                    av_row = (
                        await session.execute(
                            select(HotelRoomAvailability)
                            .where(HotelRoomAvailability.id == uuid.UUID(av_id))
                            .with_for_update()
                        )
                    ).scalar_one_or_none()
                    if av_row:
                        av_row.available_count += qty

            cancel_url = meta.get("provider_cancel_url")
            webhook_released = None
            if cancel_url:
                try:
                    async with httpx.AsyncClient(timeout=5.0) as http_client:
                        r = await http_client.post(
                            str(cancel_url),
                            json={
                                "booking_reference": booking.booking_reference,
                                "provider_reference": meta.get("provider_reference"),
                                "reason": reason,
                            },
                        )
                        webhook_released = r.status_code < 400
                except httpx.HTTPError:
                    webhook_released = False

            meta["compensated"] = True
            meta["compensated_at"] = datetime.now(timezone.utc).isoformat()
            meta["compensation_reason"] = reason
            meta["webhook_released"] = webhook_released
            item.item_metadata = meta
            compensation_log.append({
                "item_id": str(item.id),
                "product_type": item.product_type,
                "provider_reference": meta.get("provider_reference"),
                "compensated": True,
                "webhook_released": webhook_released,
            })

        return compensation_log

    @classmethod
    async def execute_trip_booking_saga(
        cls,
        session: AsyncSession,
        user_id: uuid.UUID,
        idempotency_key: str,
        clone_id: Optional[uuid.UUID],
        services_to_book: List[Dict[str, Any]],
        total_amount: float,
        payment_method: str = "bkash",
    ) -> Dict[str, Any]:
        """
        Execute a durable Multi-Vendor Travel Booking Saga with idempotency,
        real inventory/provider reservations, callback tracking, and compensation.
        """
        now = datetime.now(timezone.utc)

        # 1. Durable idempotency check in booking_saga_executions
        existing_saga = (
            await session.execute(
                select(BookingSagaExecution).where(BookingSagaExecution.idempotency_key == idempotency_key)
            )
        ).scalar_one_or_none()
        if existing_saga:
            existing_booking = None
            if existing_saga.trip_booking_id:
                existing_booking = (
                    await session.execute(select(Booking).where(Booking.id == existing_saga.trip_booking_id))
                ).scalar_one_or_none()
            return {
                "saga_id": str(existing_saga.id),
                "booking_id": str(existing_booking.id) if existing_booking else None,
                "booking_reference": existing_booking.booking_reference if existing_booking else None,
                "status": existing_saga.current_step,
                "message": "Idempotent replay: returning existing saga execution state.",
                "step_results": existing_saga.step_states.get("steps", []),
                "requires_action": existing_saga.current_step in ("PARTIALLY_CONFIRMED", "COMPENSATED", "AWAITING_CALLBACK"),
                "idempotent_replay": True,
            }

        # 2. Validate service pricing
        for svc in services_to_book:
            price = float(svc.get("price", 0))
            if price < 0:
                raise ValueError(f"Invalid price for service {svc.get('title')}")

        saga_id = uuid.uuid4()
        booking_ref = f"SJ-TRIP-{uuid.uuid4().hex[:8].upper()}"

        # 3. Create parent booking & durable saga execution record
        parent_booking = Booking(
            id=uuid.uuid4(),
            user_id=user_id,
            booking_reference=booking_ref,
            product_type="package",
            status="reserving",
            flow_step="confirmation",
            origin_city=services_to_book[0].get("origin", "Dhaka") if services_to_book else "Dhaka",
            destination_city=services_to_book[0].get("destination", "Cox's Bazar") if services_to_book else "Cox's Bazar",
            total_price=total_amount,
            final_price=total_amount,
            currency="BDT",
            idempotency_key=idempotency_key,
            notes=f"Multi-Service Saga Booking ({len(services_to_book)} items)",
            booking_metadata={"saga_id": str(saga_id), "payment_method": payment_method, "clone_id": str(clone_id) if clone_id else None},
        )
        session.add(parent_booking)
        await session.flush()

        saga_exec = BookingSagaExecution(
            id=saga_id,
            idempotency_key=idempotency_key,
            trip_booking_id=parent_booking.id,
            user_id=user_id,
            current_step="RESERVING",
            services_payload=services_to_book,
            total_amount=total_amount,
            currency="BDT",
            step_states={"steps": [], "booking_reference": booking_ref},
        )
        session.add(saga_exec)
        await session.flush()

        step_results: List[BookingSagaStepResult] = []
        created_items: List[BookingItem] = []
        has_failure = False
        awaiting_callback = False

        # 4. Reserve each supplier step
        for svc in services_to_book:
            res = await cls._reserve_provider_step(session, saga_id, booking_ref, svc)
            step_results.append(res)
            if not res.success:
                has_failure = True
                break

            if res.callback_status == "awaiting_callback":
                awaiting_callback = True

            qty = max(1, int(svc.get("quantity", 1)))
            unit_price = float(svc.get("price", 0))
            b_item = BookingItem(
                id=uuid.uuid4(),
                booking_id=parent_booking.id,
                product_id=uuid.UUID(res.reservation_meta["product_id"]) if res.reservation_meta.get("product_id") else None,
                product_type=res.service_type,
                product_name=svc.get("title", f"{res.service_type.title()} Service"),
                description=f"Provider: {res.provider_code}. Ref: {res.reference}",
                quantity=qty,
                unit_price=unit_price,
                line_total=unit_price * qty,
                item_metadata={**res.reservation_meta, "callback_status": res.callback_status},
            )
            session.add(b_item)
            created_items.append(b_item)

        await session.flush()

        # 5. Execute reverse-order compensation if any step failed
        if has_failure:
            failed_reason = next((r.error for r in step_results if not r.success), "Provider reservation failed")
            compensation_log = await cls._compensate_reserved_steps(
                session, parent_booking, created_items, failed_reason or "Saga step failure"
            )
            parent_booking.status = "cancelled" if created_items else "failed"
            parent_booking.cancelled_at = now
            parent_booking.notes = (parent_booking.notes or "") + f" | Compensated: {failed_reason}"

            saga_exec.current_step = "COMPENSATED"
            saga_exec.error_details = failed_reason
            saga_exec.step_states = {
                "booking_reference": booking_ref,
                "steps": [r.to_dict() for r in step_results],
                "compensations": compensation_log,
            }
            session.add(
                BookingEvent(
                    booking_id=parent_booking.id,
                    type="saga_compensated",
                    actor_id=user_id,
                    payload={"reason": failed_reason, "compensations": compensation_log},
                )
            )
            try:
                from app.notifications.events.booking import BookingCancelledEvent
                from app.notifications.outbox.publisher import OutboxPublisher

                saga_cancel_event = BookingCancelledEvent(
                    booking_id=parent_booking.id,
                    booking_reference=booking_ref,
                    user_id=user_id,
                    cancellation_reason=f"Supplier reservation failure; compensation rollback completed: {failed_reason}",
                    refund_amount=float(total_amount),
                    cancellation_fee=0.0,
                    deep_link="/(tabs)/trips",
                    headers={"source_service": "booking_saga", "causation_id": idempotency_key},
                )
                await OutboxPublisher.publish_idempotent(
                    session, saga_cancel_event, idempotency_key=f"saga_cancelled:{parent_booking.id}"
                )
            except Exception as outbox_err:
                logger.warning(f"Could not stage BookingCancelledEvent for saga failure: {outbox_err}")

            await session.commit()
            return {
                "saga_id": str(saga_id),
                "booking_id": str(parent_booking.id),
                "booking_reference": booking_ref,
                "status": "COMPENSATED",
                "message": "Provider reservation failed; compensating rollbacks executed.",
                "step_results": [r.to_dict() for r in step_results],
                "compensations": compensation_log,
                "requires_action": True,
            }

        # 6. Handle asynchronous provider confirmation pending vs immediate confirmation
        if awaiting_callback:
            parent_booking.status = "processing"
            saga_exec.current_step = "AWAITING_CALLBACK"
            saga_exec.step_states = {
                "booking_reference": booking_ref,
                "steps": [r.to_dict() for r in step_results],
            }
            session.add(
                BookingEvent(
                    booking_id=parent_booking.id,
                    type="saga_awaiting_provider_callback",
                    actor_id=user_id,
                    payload={"saga_id": str(saga_id)},
                )
            )
            await session.commit()
            return {
                "saga_id": str(saga_id),
                "booking_id": str(parent_booking.id),
                "booking_reference": booking_ref,
                "status": "AWAITING_CALLBACK",
                "message": "Reservations submitted; awaiting asynchronous supplier confirmation callback.",
                "total_amount": total_amount,
                "currency": "BDT",
                "step_results": [r.to_dict() for r in step_results],
                "requires_action": True,
            }

        # 7. All steps synchronously confirmed
        parent_booking.status = "confirmed"
        parent_booking.confirmed_at = now
        saga_exec.current_step = "CONFIRMED"
        saga_exec.step_states = {
            "booking_reference": booking_ref,
            "steps": [r.to_dict() for r in step_results],
        }
        session.add(
            BookingEvent(
                booking_id=parent_booking.id,
                type="confirmed",
                actor_id=user_id,
                payload={"saga_id": str(saga_id), "steps": len(step_results)},
            )
        )
        try:
            from app.notifications.events.booking import BookingConfirmedEvent
            from app.notifications.outbox.publisher import OutboxPublisher

            saga_confirmed_event = BookingConfirmedEvent(
                booking_id=parent_booking.id,
                booking_reference=booking_ref,
                user_id=user_id,
                customer_name="Valued Traveler",
                product_type="itinerary",
                destination=parent_booking.destination_city,
                total_paid=float(total_amount),
                currency="BDT",
                deep_link="/(tabs)/trips",
                headers={"source_service": "booking_saga", "causation_id": idempotency_key},
            )
            await OutboxPublisher.publish_idempotent(
                session, saga_confirmed_event, idempotency_key=f"booking_confirmed:{parent_booking.id}"
            )
        except Exception as outbox_err:
            logger.warning(f"Could not stage BookingConfirmedEvent for saga: {outbox_err}")

        await session.commit()
        return {
            "saga_id": str(saga_id),
            "booking_id": str(parent_booking.id),
            "booking_reference": booking_ref,
            "status": "CONFIRMED",
            "message": "All itinerary services successfully reserved and confirmed!",
            "total_amount": total_amount,
            "currency": "BDT",
            "step_results": [r.to_dict() for r in step_results],
            "confirmed_at": now.isoformat(),
        }

    @classmethod
    async def handle_provider_callback(
        cls,
        session: AsyncSession,
        *,
        saga_id: uuid.UUID,
        item_reference: str,
        status: str,
        provider_reference: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Process an asynchronous supplier confirmation/rejection callback.
        If rejected, triggers compensating rollback across all reserved items in the saga.
        """
        saga = (
            await session.execute(
                select(BookingSagaExecution).where(BookingSagaExecution.id == saga_id).with_for_update()
            )
        ).scalar_one_or_none()
        if not saga:
            raise ValueError("Saga execution not found")

        booking = (
            await session.execute(
                select(Booking).where(Booking.id == saga.trip_booking_id).with_for_update()
            )
        ).scalar_one_or_none()
        if not booking:
            raise ValueError("Associated booking not found")

        items = list(
            (await session.execute(select(BookingItem).where(BookingItem.booking_id == booking.id))).scalars().all()
        )
        now = datetime.now(timezone.utc)
        normalized_status = status.lower()

        matched_item = next(
            (i for i in items if (i.item_metadata or {}).get("provider_reference") == item_reference),
            None,
        )
        if not matched_item:
            raise ValueError(f"Item reference {item_reference} not found in saga")

        meta = dict(matched_item.item_metadata or {})
        meta["callback_status"] = normalized_status
        meta["callback_received_at"] = now.isoformat()
        if provider_reference:
            meta["external_confirmation_code"] = provider_reference
        matched_item.item_metadata = meta

        if normalized_status == "rejected":
            comp_log = await cls._compensate_reserved_steps(
                session, booking, items, reason or f"Async supplier rejection on {item_reference}"
            )
            booking.status = "cancelled"
            booking.cancelled_at = now
            saga.current_step = "COMPENSATED"
            saga.error_details = reason or f"Supplier rejected {item_reference}"
            step_states = dict(saga.step_states or {})
            step_states["compensations"] = comp_log
            saga.step_states = step_states
            session.add(
                BookingEvent(
                    booking_id=booking.id,
                    type="saga_callback_rejected_compensated",
                    payload={"item_reference": item_reference, "reason": reason, "compensations": comp_log},
                )
            )
            await session.commit()
            return {
                "saga_id": str(saga.id),
                "booking_id": str(booking.id),
                "status": "COMPENSATED",
                "compensations": comp_log,
            }

        all_confirmed = all(
            (i.item_metadata or {}).get("callback_status", "confirmed") == "confirmed" for i in items
        )
        if all_confirmed:
            booking.status = "confirmed"
            booking.confirmed_at = now
            saga.current_step = "CONFIRMED"
            session.add(
                BookingEvent(
                    booking_id=booking.id,
                    type="confirmed",
                    payload={"saga_id": str(saga.id), "via": "provider_callback"},
                )
            )

        await session.commit()
        return {
            "saga_id": str(saga.id),
            "booking_id": str(booking.id),
            "status": saga.current_step,
            "all_confirmed": all_confirmed,
        }
