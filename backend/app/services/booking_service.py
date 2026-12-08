"""
Booking Domain Service & Concurrency Controller.
Enforces double-booking prevention using row-level locks (SELECT ... FOR UPDATE)
and manages the Booking State Machine lifecycle.
"""

import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Tuple
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.exceptions import (
    AppException,
    BadRequestError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.models.booking import (
    Booking,
    BookingEvent,
    BookingItem,
    BookingPassenger,
    BookingPayment,
    BookingQuote,
)
from app.models.flight import Flight, FlightSeat
from app.models.hotel import Hotel, HotelRoom, HotelRoomAvailability
from app.models.itinerary import Itinerary
from app.repositories.booking_repository import BookingRepository
from app.repositories.flight_repository import FlightRepository
from app.repositories.hotel_repository import HotelRepository
from app.schemas.booking import (
    BookingCreateRequest,
    BookingResponse,
    BookingStatus,
    BookingStatusUpdateRequest,
    ProductType,
    PublicBookingQuoteRequest,
    PublicBookingQuoteResponse,
)
from app.services.pricing import to_paisa
from app.tasks.notification_tasks import send_booking_confirmation_email_task
from app.tasks.ticket_tasks import generate_travel_ticket_task

logger = logging.getLogger(__name__)

# Valid state machine transitions
VALID_TRANSITIONS = {
    BookingStatus.DRAFT: {BookingStatus.PENDING_PAYMENT, BookingStatus.CANCELLED},
    BookingStatus.PENDING_PAYMENT: {BookingStatus.CONFIRMED, BookingStatus.CANCELLED},
    BookingStatus.CONFIRMED: {BookingStatus.COMPLETED, BookingStatus.CANCELLED, BookingStatus.REFUNDED},
    BookingStatus.CANCELLED: set(),
    BookingStatus.COMPLETED: set(),
    BookingStatus.REFUNDED: set(),
}


def generate_booking_reference() -> str:
    """Generate unique booking reference code (e.g. SJ-20261106-A4B7)."""
    now = datetime.now(timezone.utc)
    date_str = now.strftime("%Y%m%d")
    random_part = uuid.uuid4().hex[:6].upper()
    return f"SJ-{date_str}-{random_part}"


def _to_paisa(amount: Decimal | float | int) -> int:
    """Convert BDT decimal amount to exact integer paisa (1 BDT = 100 paisa)."""
    return int(
        (Decimal(str(amount)) * Decimal("100")).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )


def _paisa_to_bdt(paisa: int) -> float:
    """Convert exact integer paisa to 2-decimal BDT float representation."""
    return float((Decimal(paisa) / Decimal("100")).quantize(Decimal("0.01")))


def _compute_quote_totals_paisa(
    unit_price_paisa: int, units: int
) -> Tuple[int, int, int, int]:
    """Compute (subtotal_paisa, tax_paisa, service_fee_paisa, total_paisa) in exact integer paisa."""
    subtotal_paisa = unit_price_paisa * units
    vat_rate = Decimal(str(settings.VAT_TAX_PERCENTAGE)) / Decimal("100")
    tax_paisa = int(
        (Decimal(subtotal_paisa) * vat_rate).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )
    service_fee_paisa = _to_paisa(settings.BOOKING_SERVICE_FEE) if subtotal_paisa > 0 else 0
    total_paisa = subtotal_paisa + tax_paisa + service_fee_paisa
    return subtotal_paisa, tax_paisa, service_fee_paisa, total_paisa


def _quote_to_response(quote: BookingQuote) -> PublicBookingQuoteResponse:
    return PublicBookingQuoteResponse(
        quote_id=quote.id,
        product_type=quote.product_type,
        product_id=quote.product_id,
        hotel_id=quote.hotel_id,
        product_name=quote.product_name,
        destination_city=quote.destination_city,
        origin_city=quote.origin_city,
        start_date=quote.start_date,
        end_date=quote.end_date,
        quantity=quote.quantity,
        nights=quote.nights,
        unit_price_paisa=quote.unit_price_paisa,
        subtotal_paisa=quote.subtotal_paisa,
        tax_paisa=quote.tax_paisa,
        service_fee_paisa=quote.service_fee_paisa,
        total_paisa=quote.total_paisa,
        unit_price=_paisa_to_bdt(quote.unit_price_paisa),
        subtotal=_paisa_to_bdt(quote.subtotal_paisa),
        taxes=_paisa_to_bdt(quote.tax_paisa),
        service_fee=_paisa_to_bdt(quote.service_fee_paisa),
        total_price=_paisa_to_bdt(quote.total_paisa),
        currency=quote.currency,
        status=quote.status,
        expires_at=quote.expires_at,
    )


class BookingService:

    @staticmethod
    async def create_quote(
        db: AsyncSession,
        user_id: uuid.UUID,
        request: PublicBookingQuoteRequest,
        tenant_id: Optional[uuid.UUID] = None,
    ) -> PublicBookingQuoteResponse:
        """
        Generate and persist a server-authoritative, time-bounded price quote.
        Verifies live catalog inventory and calculates exact integer-paisa totals.
        """
        if request.start_date and request.end_date and request.end_date <= request.start_date:
            raise BadRequestError("end_date must be after start_date.")

        nights = 1
        hotel_id: Optional[uuid.UUID] = None
        resolved_product_id = request.product_id
        product_name = ""
        destination_city = "Dhaka"
        origin_city: Optional[str] = None
        currency = settings.DEFAULT_CURRENCY
        unit_price_paisa = 0

        if request.product_type == ProductType.HOTEL:
            room: Optional[HotelRoom] = None
            if request.room_id:
                room = (
                    await db.execute(select(HotelRoom).where(HotelRoom.id == request.room_id))
                ).scalar_one_or_none()
            else:
                room = (
                    await db.execute(select(HotelRoom).where(HotelRoom.id == request.product_id))
                ).scalar_one_or_none()
                if not room:
                    room = (
                        await db.execute(
                            select(HotelRoom)
                            .where(
                                HotelRoom.hotel_id == request.product_id,
                                HotelRoom.is_available.is_(True),
                            )
                            .order_by(HotelRoom.base_price_per_night.asc())
                            .limit(1)
                        )
                    ).scalar_one_or_none()

            if not room:
                raise NotFoundError("HotelRoom", request.room_id or request.product_id)

            hotel = await db.get(Hotel, room.hotel_id)
            if not hotel or not hotel.is_active:
                raise ConflictError("Selected hotel property is currently inactive.")
            if not room.is_available:
                raise ConflictError(f"Hotel room '{room.name}' is currently unavailable.")

            if request.start_date and request.end_date:
                nights = max(1, (request.end_date - request.start_date).days)
                avail_stmt = select(HotelRoomAvailability).where(
                    and_(
                        HotelRoomAvailability.room_id == room.id,
                        HotelRoomAvailability.available_date >= request.start_date,
                        HotelRoomAvailability.available_date < request.end_date,
                    )
                )
                avail_rows = (await db.execute(avail_stmt)).scalars().all()
                for rec in avail_rows:
                    if rec.is_blocked or rec.available_count < request.quantity:
                        raise ConflictError(
                            f"Room '{room.name}' has insufficient availability on {rec.available_date}."
                        )

            resolved_product_id = room.id
            hotel_id = hotel.id
            product_name = f"{hotel.name} - {room.name}"
            destination_city = hotel.city or "Dhaka"
            currency = (room.currency or settings.DEFAULT_CURRENCY).upper()
            unit_price_paisa = _to_paisa(room.base_price_per_night)

        elif request.product_type == ProductType.FLIGHT:
            flight = (
                await db.execute(
                    select(Flight)
                    .options(
                        selectinload(Flight.origin_airport),
                        selectinload(Flight.destination_airport),
                    )
                    .where(Flight.id == request.product_id)
                )
            ).scalar_one_or_none()
            if not flight:
                raise NotFoundError("Flight", request.product_id)
            if flight.status == "cancelled":
                raise ConflictError(f"Flight '{flight.flight_number}' is cancelled.")
            if flight.available_seats < request.quantity:
                raise ConflictError(
                    f"Flight '{flight.flight_number}' has only {flight.available_seats} seats remaining."
                )

            resolved_product_id = flight.id
            product_name = f"Flight {flight.flight_number}"
            origin_city = flight.origin_airport.city if flight.origin_airport else None
            destination_city = flight.destination_airport.city if flight.destination_airport else "Dhaka"
            currency = (flight.currency or settings.DEFAULT_CURRENCY).upper()
            unit_price_paisa = _to_paisa(flight.base_price)

        elif request.product_type in (ProductType.TOUR, ProductType.PACKAGE):
            itin = (
                await db.execute(
                    select(Itinerary).where(
                        Itinerary.id == request.product_id,
                        Itinerary.deleted_at.is_(None),
                    )
                )
            ).scalar_one_or_none()
            if not itin:
                raise NotFoundError("Itinerary", request.product_id)

            resolved_product_id = itin.id
            product_name = itin.title
            origin_city = itin.start_location
            destination_city = itin.destination
            currency = (itin.currency or settings.DEFAULT_CURRENCY).upper()
            unit_price_paisa = _to_paisa(itin.estimated_budget)
        else:
            raise BadRequestError(f"Unsupported quotable product_type: {request.product_type.value}")

        if unit_price_paisa <= 0:
            raise BadRequestError("Catalog item does not have a valid positive price.")

        effective_units = request.quantity * (nights if request.product_type == ProductType.HOTEL else 1)
        subtotal_paisa, tax_paisa, service_fee_paisa, total_paisa = _compute_quote_totals_paisa(
            unit_price_paisa, effective_units
        )
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)

        quote = BookingQuote(
            id=uuid.uuid4(),
            user_id=user_id,
            tenant_id=tenant_id,
            product_type=request.product_type.value,
            product_id=resolved_product_id,
            hotel_id=hotel_id,
            product_name=product_name,
            destination_city=destination_city,
            origin_city=origin_city,
            start_date=request.start_date,
            end_date=request.end_date,
            quantity=request.quantity,
            nights=nights,
            unit_price_paisa=unit_price_paisa,
            subtotal_paisa=subtotal_paisa,
            tax_paisa=tax_paisa,
            service_fee_paisa=service_fee_paisa,
            total_paisa=total_paisa,
            currency=currency,
            status="active",
            expires_at=expires_at,
        )
        db.add(quote)
        await db.commit()
        await db.refresh(quote)
        return _quote_to_response(quote)

    @staticmethod
    async def get_quote(
        db: AsyncSession,
        quote_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> PublicBookingQuoteResponse:
        quote = await db.get(BookingQuote, quote_id)
        if not quote:
            raise NotFoundError("BookingQuote", quote_id)
        if quote.user_id != user_id:
            raise PermissionDeniedError("You do not have permission to access this quote.")
        exp = quote.expires_at.replace(tzinfo=timezone.utc) if quote.expires_at.tzinfo is None else quote.expires_at
        if quote.status == "active" and datetime.now(timezone.utc) > exp:
            quote.status = "expired"
            await db.commit()
            await db.refresh(quote)
        return _quote_to_response(quote)

    @staticmethod
    async def redeem_quote_and_create_booking(
        db: AsyncSession,
        user_id: uuid.UUID,
        request: BookingCreateRequest,
        tenant_id: Optional[uuid.UUID] = None,
        idempotency_key: Optional[str] = None,
    ) -> BookingResponse:
        """
        Atomically redeem a server-issued BookingQuote under SELECT ... FOR UPDATE,
        revalidate live inventory, and create an idempotent Booking using exact
        server-calculated integer-paisa totals. Client unit_price is completely ignored.
        """
        if not request.quote_id:
            raise BadRequestError("A valid server-generated quote_id is required to create a booking.")

        booking_repo = BookingRepository(db)
        hotel_repo = HotelRepository(db)
        flight_repo = FlightRepository(db)

        # 1. Idempotency FIRST (before locking or mutating inventory)
        if idempotency_key:
            existing_stmt = select(Booking).where(
                Booking.user_id == user_id,
                Booking.idempotency_key == idempotency_key,
            )
            existing_booking = (await db.execute(existing_stmt)).scalar_one_or_none()
            if existing_booking:
                full_booking = await booking_repo.get_booking_with_details(existing_booking.id)
                return BookingResponse.model_validate(full_booking)

        # 2. Lock BookingQuote atomically to prevent quote replay / double redemption
        quote_stmt = (
            select(BookingQuote)
            .where(BookingQuote.id == request.quote_id)
            .with_for_update()
        )
        quote = (await db.execute(quote_stmt)).scalar_one_or_none()
        if not quote:
            raise NotFoundError("BookingQuote", request.quote_id)

        if quote.user_id != user_id:
            raise PermissionDeniedError("You do not own this booking quote.")

        if quote.tenant_id is not None and tenant_id is not None and quote.tenant_id != tenant_id:
            raise PermissionDeniedError("Booking quote belongs to a different tenant.")

        if quote.status == "redeemed":
            raise ConflictError("Booking quote has already been redeemed.")
        if quote.status == "expired":
            raise AppException(
                status_code=410,
                title="Quote Expired",
                detail="Booking quote has expired. Please request a fresh quote.",
                code="QUOTE_EXPIRED",
            )
        if quote.status != "active":
            raise ConflictError(f"Booking quote is not active (status: {quote.status}).")

        now = datetime.now(timezone.utc)
        expires_at = (
            quote.expires_at.replace(tzinfo=timezone.utc)
            if quote.expires_at.tzinfo is None
            else quote.expires_at
        )
        if now > expires_at:
            # Phase 0: do NOT commit mid-transaction here. The session is
            # rolled back when this exception propagates (see get_db), so
            # persisting "expired" here would also commit nothing else yet
            # — but a commit inside the redemption would break atomicity
            # if inventory had already been touched. Expiry is recomputed
            # from expires_at on every redeem, so the 410 repeats correctly.
            quote.status = "expired"
            await db.flush()
            raise AppException(
                status_code=410,
                title="Quote Expired",
                detail="Booking quote has expired. Please request a fresh quote.",
                code="QUOTE_EXPIRED",
            )

        # 3. Revalidate and lock live catalog inventory atomically
        eff_start = request.start_date or quote.start_date
        eff_end = request.end_date or quote.end_date
        if quote.product_type == ProductType.HOTEL.value:
            room = await hotel_repo.lock_room_for_update(quote.product_id)
            if not room:
                raise NotFoundError("HotelRoom", quote.product_id)
            if not room.is_available:
                raise ConflictError(f"Hotel room '{room.name}' is no longer available.")
            if eff_start and eff_end:
                is_available = await hotel_repo.check_and_reserve_availability(
                    room_id=room.id,
                    start_date=eff_start,
                    end_date=eff_end,
                    quantity=quote.quantity,
                )
                if not is_available:
                    raise ConflictError(
                        f"Room '{room.name}' has insufficient availability for the selected dates."
                    )
        elif quote.product_type == ProductType.FLIGHT.value:
            flight = await flight_repo.lock_flight_for_update(quote.product_id)
            if not flight:
                raise NotFoundError("Flight", quote.product_id)
            if flight.status == "cancelled":
                raise ConflictError(f"Flight '{flight.flight_number}' has been cancelled.")
            if flight.available_seats < quote.quantity:
                raise ConflictError(
                    f"Flight '{flight.flight_number}' has only {flight.available_seats} seats remaining; "
                    f"requested {quote.quantity}."
                )
            flight.available_seats -= quote.quantity
        elif quote.product_type in (ProductType.TOUR.value, ProductType.PACKAGE.value):
            itin = (
                await db.execute(
                    select(Itinerary).where(
                        Itinerary.id == quote.product_id,
                        Itinerary.deleted_at.is_(None),
                    )
                )
            ).scalar_one_or_none()
            if not itin:
                raise ConflictError("Selected tour package is no longer available.")

        for passenger in request.passengers:
            if passenger.seat_id:
                seat = await flight_repo.lock_seat_for_update(passenger.seat_id)
                if not seat:
                    raise NotFoundError("FlightSeat", passenger.seat_id)
                if quote.product_type == ProductType.FLIGHT.value and seat.flight_id != quote.product_id:
                    raise BadRequestError("Selected seat does not belong to the quoted flight.")
                if not seat.is_available:
                    raise ConflictError(f"Seat '{seat.seat_number}' has already been booked by another traveler.")
                seat.is_available = False

        # 4. Create Booking strictly from persisted quote totals (never client unit_price)
        booking_id = uuid.uuid4()
        subtotal_bdt = _paisa_to_bdt(quote.subtotal_paisa)
        tax_bdt = _paisa_to_bdt(quote.tax_paisa)
        service_fee_bdt = _paisa_to_bdt(quote.service_fee_paisa)
        final_bdt = _paisa_to_bdt(quote.total_paisa)

        booking = Booking(
            id=booking_id,
            user_id=user_id,
            agency_id=request.agency_id,
            tenant_id=tenant_id if tenant_id is not None else quote.tenant_id,
            quote_id=quote.id,
            booking_reference=generate_booking_reference(),
            idempotency_key=idempotency_key,
            product_type=quote.product_type,
            status=BookingStatus.PENDING_PAYMENT.value,
            flow_step="payment",
            origin_city=request.origin_city or quote.origin_city,
            destination_city=quote.destination_city or request.destination_city,
            destination_country=request.destination_country or settings.DEFAULT_COUNTRY,
            start_date=eff_start,
            end_date=eff_end,
            number_of_guests=request.number_of_guests,
            total_price=subtotal_bdt,
            discount_amount=0.0,
            tax_amount=tax_bdt,
            service_fee=service_fee_bdt,
            final_price=final_bdt,
            currency=quote.currency,
            special_requests=request.special_requests,
            notes=request.notes,
        )

        booking.items.append(
            BookingItem(
                product_id=quote.product_id,
                product_type=quote.product_type,
                product_name=quote.product_name,
                quantity=quote.quantity * quote.nights,
                unit_price=_paisa_to_bdt(quote.unit_price_paisa),
                line_total=subtotal_bdt,
                item_metadata={
                    "quote_id": str(quote.id),
                    "nights": quote.nights,
                    "unit_price_paisa": quote.unit_price_paisa,
                    "total_paisa": quote.total_paisa,
                },
            )
        )

        for passenger in request.passengers:
            booking.passengers.append(
                BookingPassenger(
                    first_name=passenger.first_name,
                    last_name=passenger.last_name,
                    email=passenger.email,
                    phone=passenger.phone,
                    passenger_type=passenger.passenger_type,
                    passport_number=passenger.passport_number,
                    seat_preference=passenger.seat_preference,
                    seat_id=passenger.seat_id,
                )
            )

        booking.events.append(
            BookingEvent(
                type="created",
                actor_id=user_id,
                payload={
                    "booking_reference": booking.booking_reference,
                    "quote_id": str(quote.id),
                    "status": booking.status,
                    "product_type": booking.product_type,
                    "destination_city": booking.destination_city,
                    "final_price": float(booking.final_price),
                    "total_paisa": quote.total_paisa,
                    "currency": booking.currency,
                },
                created_at=now,
            )
        )

        quote.status = "redeemed"
        quote.redeemed_at = now
        quote.redeemed_booking_id = booking.id

        try:
            await booking_repo.add(booking)
        except IntegrityError:
            # Concurrent duplicate submission with the same idempotency key
            # (or the same quote): the DB unique constraint won the race.
            # Roll back and return the booking the other request created
            # instead of failing or creating a second booking.
            await db.rollback()
            if idempotency_key:
                existing = (
                    await db.execute(
                        select(Booking).where(
                            Booking.user_id == user_id,
                            Booking.idempotency_key == idempotency_key,
                        )
                    )
                ).scalar_one_or_none()
                if existing is not None:
                    logger.info(
                        "[Booking] Idempotency race resolved: returning existing "
                        f"booking {existing.booking_reference} for key {idempotency_key}"
                    )
                    full_existing = await booking_repo.get_booking_with_details(existing.id)
                    return BookingResponse.model_validate(full_existing)
            raise ConflictError("Booking quote has already been redeemed.")

        # Automated Fraud Risk Scoring (High-risk bookings -> Manual Review / On Hold, never auto-cancelled)
        try:
            from app.services.fraud_engine import FraudEngine

            await FraudEngine.evaluate_booking(db=db, booking=booking)
        except Exception as fraud_err:
            logger.warning(f"FraudEngine evaluation skipped during quote booking creation: {fraud_err}")

        try:
            from app.notifications.events.booking import BookingCreatedEvent
            from app.notifications.outbox.publisher import OutboxPublisher

            outbox_event = BookingCreatedEvent(
                booking_id=booking.id,
                booking_reference=booking.booking_reference,
                user_id=user_id,
                product_type=booking.product_type,
                total_price=float(booking.final_price),
                currency=booking.currency,
                destination=booking.destination_city,
            )
            await OutboxPublisher.publish(db, outbox_event)
        except Exception as outbox_err:
            logger.warning(f"Could not stage BookingCreatedEvent into outbox: {outbox_err}")

        await db.commit()
        await db.refresh(booking)

        full_booking = await booking_repo.get_booking_with_details(booking.id)
        return BookingResponse.model_validate(full_booking)

    @staticmethod
    async def create_booking(
        db: AsyncSession,
        user_id: uuid.UUID,
        request: BookingCreateRequest,
        tenant_id: Optional[uuid.UUID] = None,
        idempotency_key: Optional[str] = None,
    ) -> BookingResponse:
        """
        Atomically reserve hotel rooms or flight seats with row-level locks (FOR UPDATE).
        Delegates to quote redemption whenever `quote_id` is supplied.

        Phase 0: the quote-less path prices ONLY from the server catalog
        (hotel room / flight base prices). The old fallback to
        client-supplied ``item.unit_price`` is deleted — without an
        authoritative catalog price this raises instead of inventing a
        price. The HTTP endpoint still requires a quote_id; this method
        remains for internal service callers that already hold catalog
        items.
        """
        if request.quote_id is not None:
            return await BookingService.redeem_quote_and_create_booking(
                db=db,
                user_id=user_id,
                request=request,
                tenant_id=tenant_id,
                idempotency_key=idempotency_key,
            )

        # Phase 0: quote-less creation requires at least one item with an
        # authoritative catalog price. An empty item list would otherwise
        # create a zero-price booking.
        if not request.items:
            raise BadRequestError(
                "At least one catalog item is required to create a booking "
                "without a server-issued quote."
            )

        hotel_repo = HotelRepository(db)
        flight_repo = FlightRepository(db)
        booking_repo = BookingRepository(db)

        # Idempotency check BEFORE any inventory mutation
        if idempotency_key:
            existing_stmt = select(Booking).where(
                Booking.user_id == user_id,
                Booking.idempotency_key == idempotency_key,
            )
            existing_res = await db.execute(existing_stmt)
            existing_booking = existing_res.scalar_one_or_none()
            if existing_booking:
                logger.info(
                    f"[Booking] Idempotent create: returning existing booking "
                    f"{existing_booking.booking_reference} for key {idempotency_key}"
                )
                full_booking = await booking_repo.get_booking_with_details(
                    existing_booking.id
                )
                return BookingResponse.model_validate(full_booking)

        subtotal_paisa = 0
        resolved_unit_prices_paisa: dict[int, int] = {}

        # Verify items, enforce authoritative catalog prices in integer paisa, and acquire locks
        for idx, item in enumerate(request.items):
            authoritative_unit_paisa: Optional[int] = None

            if item.product_type == ProductType.HOTEL:
                room = await hotel_repo.lock_room_for_update(item.product_id)
                if not room:
                    raise NotFoundError("HotelRoom", item.product_id)
                if not room.is_available:
                    raise ConflictError(f"Hotel room '{room.name}' is currently marked unavailable.")
                authoritative_unit_paisa = _to_paisa(room.base_price_per_night)

                if request.start_date and request.end_date:
                    is_available = await hotel_repo.check_and_reserve_availability(
                        room_id=room.id,
                        start_date=request.start_date,
                        end_date=request.end_date,
                        quantity=item.quantity,
                    )
                    if not is_available:
                        raise ConflictError(
                            f"Room '{room.name}' has insufficient availability for the selected dates."
                        )

            elif item.product_type == ProductType.FLIGHT:
                flight = await flight_repo.lock_flight_for_update(item.product_id)
                if not flight:
                    raise NotFoundError("Flight", item.product_id)
                if flight.available_seats < item.quantity:
                    raise ConflictError(
                        f"Flight '{flight.flight_number}' has only {flight.available_seats} seats remaining; "
                        f"requested {item.quantity}."
                    )
                authoritative_unit_paisa = _to_paisa(flight.base_price)
                flight.available_seats -= item.quantity

            elif item.product_type in (ProductType.TOUR, ProductType.PACKAGE):
                itin = (
                    await db.execute(select(Itinerary).where(Itinerary.id == item.product_id))
                ).scalar_one_or_none()
                if itin and itin.estimated_budget is not None and float(itin.estimated_budget) > 0:
                    authoritative_unit_paisa = _to_paisa(itin.estimated_budget)
                else:
                    # Phase 0: no catalog price -> no booking. The old
                    # fallback to client-supplied item.unit_price is
                    # deleted; use a server-issued quote instead.
                    raise BadRequestError(
                        "No authoritative catalog price for this tour/package. "
                        "Create a server-issued quote first (POST /api/v1/bookings/quotes)."
                    )
            else:
                # Phase 0: client-supplied item.unit_price is never trusted.
                # Only catalog-priced hotel/flight items (above) or a
                # server-issued quote may price a booking.
                raise BadRequestError(
                    "No authoritative catalog price for this product type. "
                    "Create a server-issued quote first (POST /api/v1/bookings/quotes)."
                )

            resolved_unit_prices_paisa[idx] = authoritative_unit_paisa
            subtotal_paisa += authoritative_unit_paisa * item.quantity

        # Phase 0: a zero subtotal means the catalog yielded no payable
        # price — never create a free booking from it.
        if subtotal_paisa <= 0:
            raise BadRequestError(
                "No payable catalog price could be resolved for these items. "
                "Create a server-issued quote first (POST /api/v1/bookings/quotes)."
            )

        # Check individual flight seats if passengers selected specific seat UUIDs
        for passenger in request.passengers:
            if passenger.seat_id:
                seat = await flight_repo.lock_seat_for_update(passenger.seat_id)
                if not seat:
                    raise NotFoundError("FlightSeat", passenger.seat_id)
                if not seat.is_available:
                    raise ConflictError(f"Seat '{seat.seat_number}' has already been booked by another traveler.")
                seat.is_available = False

        vat_rate = Decimal(str(settings.VAT_TAX_PERCENTAGE)) / Decimal("100")
        tax_paisa = int(
            (Decimal(subtotal_paisa) * vat_rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )
        service_fee_paisa = _to_paisa(settings.BOOKING_SERVICE_FEE) if subtotal_paisa > 0 else 0
        final_paisa = subtotal_paisa + tax_paisa + service_fee_paisa

        total_price = _paisa_to_bdt(subtotal_paisa)
        discount = 0.0
        tax = _paisa_to_bdt(tax_paisa)
        service_fee = _paisa_to_bdt(service_fee_paisa)
        final_price = _paisa_to_bdt(final_paisa)

        booking_id = uuid.uuid4()
        booking = Booking(
            id=booking_id,
            user_id=user_id,
            agency_id=request.agency_id,
            tenant_id=tenant_id,
            booking_reference=generate_booking_reference(),
            idempotency_key=idempotency_key,
            product_type=request.product_type.value,
            status=BookingStatus.PENDING_PAYMENT.value,
            flow_step="payment",
            origin_city=request.origin_city,
            destination_city=request.destination_city,
            destination_country=request.destination_country or settings.DEFAULT_COUNTRY,
            start_date=request.start_date,
            end_date=request.end_date,
            number_of_guests=request.number_of_guests,
            total_price=total_price,
            discount_amount=discount,
            tax_amount=tax,
            service_fee=service_fee,
            final_price=final_price,
            currency=settings.DEFAULT_CURRENCY,
            special_requests=request.special_requests,
            notes=request.notes,
        )

        for idx, item in enumerate(request.items):
            unit_paisa = resolved_unit_prices_paisa[idx]
            booking.items.append(
                BookingItem(
                    product_id=item.product_id,
                    product_type=item.product_type.value,
                    product_name=item.product_name,
                    description=item.description,
                    quantity=item.quantity,
                    unit_price=_paisa_to_bdt(unit_paisa),
                    line_total=_paisa_to_bdt(unit_paisa * item.quantity),
                    item_metadata=item.item_metadata,
                )
            )

        for passenger in request.passengers:
            booking.passengers.append(
                BookingPassenger(
                    first_name=passenger.first_name,
                    last_name=passenger.last_name,
                    email=passenger.email,
                    phone=passenger.phone,
                    passenger_type=passenger.passenger_type,
                    passport_number=passenger.passport_number,
                    seat_preference=passenger.seat_preference,
                    seat_id=passenger.seat_id,
                )
            )

        # Record booking creation event in the same atomic transaction
        booking.events.append(
            BookingEvent(
                type="created",
                actor_id=user_id,
                payload={
                    "booking_reference": booking.booking_reference,
                    "status": booking.status,
                    "product_type": booking.product_type,
                    "destination_city": booking.destination_city,
                    "final_price": float(booking.final_price),
                    "currency": booking.currency,
                },
                created_at=datetime.now(timezone.utc),
            )
        )

        await booking_repo.add(booking)

        # Automated Fraud Risk Scoring (High-risk bookings -> Manual Review / On Hold, never auto-cancelled)
        try:
            from app.services.fraud_engine import FraudEngine

            await FraudEngine.evaluate_booking(db=db, booking=booking)
        except Exception as fraud_err:
            logger.warning(f"FraudEngine evaluation skipped during booking creation: {fraud_err}")

        # Stage domain event into transactional outbox
        try:
            from app.notifications.events.booking import BookingCreatedEvent
            from app.notifications.outbox.publisher import OutboxPublisher
            outbox_event = BookingCreatedEvent(
                booking_id=booking.id,
                booking_reference=booking.booking_reference,
                user_id=user_id,
                product_type=booking.product_type,
                total_price=float(booking.final_price),
                currency=booking.currency,
                destination=booking.destination_city,
            )
            await OutboxPublisher.publish(db, outbox_event)
        except Exception as outbox_err:
            logger.warning(f"Could not stage BookingCreatedEvent into outbox: {outbox_err}")

        await db.commit()
        await db.refresh(booking)

        logger.info(
            f"Successfully created atomic booking {booking.booking_reference} (ID={booking.id}) "
            f"for user {user_id}. Final amount: {booking.final_price} BDT"
        )

        full_booking = await booking_repo.get_booking_with_details(booking.id)
        return BookingResponse.model_validate(full_booking)

    @staticmethod
    async def transition_status(
        db: AsyncSession,
        booking_id: uuid.UUID,
        request: BookingStatusUpdateRequest,
    ) -> BookingResponse:
        """
        Safely transition booking status through the state machine using row-level locking.
        """
        booking_repo = BookingRepository(db)
        booking = await booking_repo.lock_booking_for_update(booking_id)

        if not booking:
            raise NotFoundError("Booking", booking_id)

        current_status = BookingStatus(booking.status)
        target_status = request.target_status

        # Validate allowed transitions unless administrative override
        if not request.admin_override:
            allowed = VALID_TRANSITIONS.get(current_status, set())
            if target_status not in allowed:
                raise BadRequestError(
                    f"Illegal booking state transition from '{current_status.value}' to '{target_status.value}'. "
                    f"Allowed next states: {[s.value for s in allowed]}"
                )

        # Phase 0: CONFIRMED requires a payment that a gateway webhook
        # (or a verified manual process) has ALREADY recorded as completed,
        # with the exact server amount. This check runs BEFORE any mutation:
        # a caller-supplied transaction id alone never confirms a booking
        # (previously any booking owner could pass an arbitrary id here and
        # get a free CONFIRMED booking with no money moving), and a rejected
        # confirmation must not leave a mutated status behind for a later
        # commit to persist.
        if target_status == BookingStatus.CONFIRMED:
            verified_payment_stmt = select(BookingPayment).where(
                BookingPayment.booking_id == booking.id,
                BookingPayment.payment_status == "completed",
            )
            if request.payment_transaction_id:
                verified_payment_stmt = verified_payment_stmt.where(
                    BookingPayment.transaction_id == request.payment_transaction_id
                )
            verified_payment = (
                await db.execute(verified_payment_stmt)
            ).scalar_one_or_none()
            if verified_payment is None:
                raise ConflictError(
                    "Booking cannot be confirmed: no verified completed "
                    "payment exists for this booking. Confirmations happen "
                    "only after a gateway webhook verifies the exact amount."
                )
            if to_paisa(verified_payment.amount) != to_paisa(booking.final_price):
                raise ConflictError(
                    "Booking cannot be confirmed: verified payment amount "
                    "does not equal the booking final price."
                )

        now = datetime.now(timezone.utc)
        booking.status = target_status.value

        if target_status == BookingStatus.CONFIRMED:
            booking.confirmed_at = now
            booking.flow_step = "voucher_issued"

            # Create offline-capable, tamper-proof signed e-tickets inside transaction
            from app.services.ticket_service import TicketService
            created_tickets = await TicketService.create_tickets_for_booking(db, booking)

            # Enqueue asynchronous Celery tasks for PDF ticket & confirmation email
            ticket_payload = {
                "booking_reference": booking.booking_reference,
                "passenger_name": (
                    f"{booking.passengers[0].first_name} {booking.passengers[0].last_name}"
                    if booking.passengers
                    else "Valued Guest"
                ),
                "destination_city": booking.destination_city,
                "start_date": str(booking.start_date) if booking.start_date else "Flexible",
                "end_date": str(booking.end_date) if booking.end_date else "Flexible",
                "total_price": float(booking.final_price),
                "currency": booking.currency,
                "product_type": booking.product_type,
                "issue_date": now.strftime("%Y-%m-%d"),
            }

            # Stage domain event into transactional outbox
            try:
                from app.notifications.events.booking import BookingConfirmedEvent
                from app.notifications.outbox.publisher import OutboxPublisher
                confirmed_event = BookingConfirmedEvent(
                    booking_id=booking.id,
                    booking_reference=booking.booking_reference,
                    user_id=booking.user_id,
                    customer_name=(
                        f"{booking.passengers[0].first_name} {booking.passengers[0].last_name}"
                        if booking.passengers
                        else "Valued Guest"
                    ),
                    customer_email=booking.passengers[0].email if booking.passengers else None,
                    customer_phone=booking.passengers[0].phone if booking.passengers else None,
                    product_type=booking.product_type,
                    total_paid=float(booking.final_price),
                    currency=booking.currency,
                    start_date=str(booking.start_date) if booking.start_date else None,
                    ticket_ids=[t.id for t in created_tickets if hasattr(t, "id")],
                    headers={"source_service": "booking_service", "causation_id": str(booking.id)},
                )
                await OutboxPublisher.publish(
                    db,
                    confirmed_event,
                    idempotency_key=f"booking_confirmed:{booking.id}",
                )
                if booking.start_date is not None:
                    from app.models.notification import NotificationUserPreference
                    from app.services.scheduled_notification_service import ScheduledNotificationService

                    pref = await db.scalar(
                        select(NotificationUserPreference).where(
                            NotificationUserPreference.user_id == booking.user_id
                        )
                    )
                    if pref is None or bool(getattr(pref, "auto_trip_reminders", True)):
                        offsets = list(
                            getattr(pref, "auto_reminder_offsets_minutes", None)
                            or [1440, 120]
                        )
                        tz_name = str(getattr(pref, "timezone", None) or "Asia/Dhaka")
                        await ScheduledNotificationService.create_booking_preset_reminders(
                            db,
                            booking=booking,
                            offsets_minutes=offsets,
                            channels=["in_app", "push"],
                            timezone_name=tz_name,
                            now_utc=now,
                        )
            except Exception as outbox_err:
                logger.warning(f"Could not stage BookingConfirmedEvent into outbox: {outbox_err}")

            try:
                generate_travel_ticket_task.delay(ticket_payload)
                if booking.passengers and booking.passengers[0].email:
                    send_booking_confirmation_email_task.delay(
                        booking.passengers[0].email,
                        {
                            "booking_reference": booking.booking_reference,
                            "destination_city": booking.destination_city,
                            "final_price": float(booking.final_price),
                            "currency": booking.currency,
                        },
                    )
            except Exception as task_exc:
                logger.warning(f"Could not enqueue background Celery tasks: {task_exc}")

        elif target_status == BookingStatus.CANCELLED:
            booking.cancelled_at = now
            booking.flow_step = "cancelled"

            # Stage domain event into transactional outbox
            try:
                from app.notifications.events.booking import BookingCancelledEvent
                from app.notifications.outbox.publisher import OutboxPublisher
                cancelled_event = BookingCancelledEvent(
                    booking_id=booking.id,
                    booking_reference=booking.booking_reference,
                    user_id=booking.user_id,
                    cancellation_reason=request.cancellation_reason or "Customer requested cancellation",
                    refund_amount=float(booking.final_price),
                    cancellation_fee=0.0,
                    headers={"source_service": "booking_service", "causation_id": str(booking.id)},
                )
                await OutboxPublisher.publish(
                    db,
                    cancelled_event,
                    idempotency_key=f"booking_cancelled:{booking.id}",
                )
            except Exception as outbox_err:
                logger.warning(f"Could not stage BookingCancelledEvent into outbox: {outbox_err}")

        elif target_status == BookingStatus.REFUNDED:
            booking.flow_step = "refunded"
            try:
                from app.notifications.events.base import DomainEvent
                from app.notifications.outbox.publisher import OutboxPublisher

                refunded_event = DomainEvent(
                    event_type="booking.refunded",
                    aggregate_type="booking",
                    aggregate_id=str(booking.id),
                    actor_id=booking.user_id,
                    priority=9,
                    booking_id=booking.id,
                    booking_reference=booking.booking_reference,
                    user_id=booking.user_id,
                    refund_amount=float(booking.final_price),
                    currency=booking.currency,
                    destination=booking.destination_city,
                    product_type=booking.product_type,
                    category="booking",
                    deep_link="/(tabs)/trips",
                    headers={
                        "source_service": "booking_service",
                        "causation_id": str(booking.id),
                    },
                )
                await OutboxPublisher.publish_idempotent(
                    db,
                    refunded_event,
                    idempotency_key=f"refund:{booking.id}",
                )
            except Exception as outbox_err:
                logger.warning(f"Could not stage booking.refunded event into outbox: {outbox_err}")

        elif target_status == BookingStatus.COMPLETED:
            booking.completed_at = now
            booking.flow_step = "completed"

        # Record booking lifecycle event in the same atomic transaction
        status_event_map = {
            BookingStatus.CONFIRMED: "confirmed",
            BookingStatus.CANCELLED: "cancelled",
            BookingStatus.REFUNDED: "refunded",
            BookingStatus.COMPLETED: "checked_in",
            BookingStatus.PENDING_PAYMENT: "created",
        }
        event_type = status_event_map.get(target_status, "confirmed")

        booking_event = BookingEvent(
            booking_id=booking.id,
            type=event_type,
            actor_id=booking.user_id,
            payload={
                "booking_id": str(booking.id),
                "booking_reference": booking.booking_reference,
                "status": target_status.value,
                "previous_status": current_status.value,
                "destination_city": booking.destination_city,
                "product_type": booking.product_type,
                "final_price": float(booking.final_price),
                "currency": booking.currency,
                "payment_transaction_id": request.payment_transaction_id,
            },
            created_at=now,
        )
        db.add(booking_event)

        booking_ref = booking.booking_reference
        booking_id_val = booking.id
        await db.commit()
        full_booking = await booking_repo.get_booking_with_details(booking_id_val)

        logger.info(f"Transitioned booking {booking_ref} to {target_status.value}")
        return BookingResponse.model_validate(full_booking)
