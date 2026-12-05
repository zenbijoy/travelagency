"""
Booking API Endpoints and State Machine Lifecycle.
Guarantees double-booking prevention using row-level locking (SELECT ... FOR UPDATE).
"""

import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_tenant_context, require_tenant
from app.core.exceptions import BadRequestError, NotFoundError, PermissionDeniedError
from app.repositories.booking_repository import BookingRepository
from app.schemas.booking import (
    BookingCreateRequest,
    BookingResponse,
    BookingStatus,
    BookingStatusUpdateRequest,
    PublicBookingQuoteRequest,
    PublicBookingQuoteResponse,
)
from app.schemas.common import PaginatedResponse, StandardResponse
from app.schemas.user import CurrentUser, UserRole
from app.services.booking_service import BookingService
from app.schemas.tenant import TenantContext
from app.tasks.ticket_tasks import build_ticket_pdf_buffer

router = APIRouter(prefix="/bookings", tags=["Bookings"])


@router.post("/quotes", response_model=StandardResponse[PublicBookingQuoteResponse], status_code=status.HTTP_201_CREATED)
async def create_booking_quote(
    request: PublicBookingQuoteRequest,
    current_user: CurrentUser = Depends(get_current_user),
    tenant_context: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Generate and persist an authoritative, time-bounded server-side price quote.
    Verifies live catalog inventory and calculates exact integer-paisa totals.
    """
    quote = await BookingService.create_quote(
        db=db,
        user_id=current_user.id,
        request=request,
        tenant_id=tenant_context.tenant_id,
    )
    return StandardResponse[PublicBookingQuoteResponse](
        success=True,
        message="Authoritative quote generated",
        data=quote,
    )


@router.get("/quotes/{quote_id}", response_model=StandardResponse[PublicBookingQuoteResponse])
async def get_booking_quote(
    quote_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve an authenticated user's persisted booking quote."""
    quote = await BookingService.get_quote(
        db=db,
        quote_id=quote_id,
        user_id=current_user.id,
    )
    return StandardResponse[PublicBookingQuoteResponse](
        success=True,
        message="Booking quote retrieved",
        data=quote,
    )


@router.post("", response_model=StandardResponse[BookingResponse], status_code=status.HTTP_201_CREATED)
async def create_booking(
    request: BookingCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    tenant_context: TenantContext = Depends(require_tenant),
    db: AsyncSession = Depends(get_db),
):
    """
    Atomically redeem a server-issued BookingQuote and reserve catalog inventory
    with row-level locks (SELECT ... FOR UPDATE).
    Enforces quote expiration, single-use quote redemption, and idempotency.
    """
    if not request.quote_id:
        raise BadRequestError(
            "A valid server-generated quote_id from POST /api/v1/bookings/quotes is required."
        )

    booking = await BookingService.redeem_quote_and_create_booking(
        db=db,
        user_id=current_user.id,
        request=request,
        tenant_id=tenant_context.tenant_id,
        idempotency_key=request.idempotency_key,
    )
    return StandardResponse[BookingResponse](
        success=True,
        message="Booking successfully created and inventory locked",
        data=booking,
    )


@router.get("", response_model=PaginatedResponse[BookingResponse])
async def list_my_bookings(
    status_filter: Optional[str] = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: CurrentUser = Depends(get_current_user),
    tenant_context: TenantContext = Depends(require_tenant),
    db: AsyncSession = Depends(get_db),
):
    """List authenticated user's travel bookings with pagination.

    Results are strictly scoped to the server-resolved tenant (tenant isolation).
    """
    repo = BookingRepository(db)
    offset = (page - 1) * page_size
    bookings, total = await repo.list_user_bookings(
        user_id=current_user.id,
        status=status_filter,
        offset=offset,
        limit=page_size,
        tenant_id=tenant_context.tenant_id,
    )
    items = [BookingResponse.model_validate(b) for b in bookings]
    total_pages = (total + page_size - 1) // page_size if total > 0 else 1

    return PaginatedResponse[BookingResponse](
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        has_next=page < total_pages,
        has_prev=page > 1,
    )


@router.get("/{booking_id}", response_model=StandardResponse[BookingResponse])
async def get_booking_by_id(
    booking_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    tenant_context: TenantContext = Depends(require_tenant),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve full booking itinerary, passenger manifests, and payments.

    Access is scoped to the server-resolved tenant (tenant isolation).
    """
    repo = BookingRepository(db)
    booking = await repo.get_booking_for_tenant(booking_id, tenant_context.tenant_id)

    if not booking:
        raise NotFoundError("Booking", booking_id)

    # Authorization Check
    is_owner = booking.user_id == current_user.id
    is_admin = current_user.has_admin_permission("bookings.view")
    is_assigned_agency = booking.agency_id and booking.agency_id == current_user.agency_id

    if not (is_owner or is_admin or is_assigned_agency):
        raise PermissionDeniedError("You do not have permission to view this booking")

    return StandardResponse[BookingResponse](
        success=True,
        message="Booking retrieved",
        data=BookingResponse.model_validate(booking),
    )


@router.get("/{booking_id}/ticket")
async def download_booking_ticket(
    booking_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Generate and stream official PDF travel ticket voucher with QR verification code.
    Accessible by booking traveler, agency manager, or admin.
    """
    repo = BookingRepository(db)
    booking = await repo.get_booking_with_details(booking_id)

    if not booking:
        raise NotFoundError("Booking", booking_id)

    is_owner = booking.user_id == current_user.id
    is_admin = current_user.has_admin_permission("bookings.view")
    is_assigned_agency = booking.agency_id and booking.agency_id == current_user.agency_id

    if not (is_owner or is_admin or is_assigned_agency):
        raise PermissionDeniedError("You do not have permission to download this travel voucher")

    passenger_name = "Valued Guest"
    if booking.passengers:
        passenger_name = f"{booking.passengers[0].first_name} {booking.passengers[0].last_name}"

    ticket_data = {
        "booking_reference": booking.booking_reference,
        "passenger_name": passenger_name,
        "destination_city": booking.destination_city,
        "start_date": str(booking.start_date) if booking.start_date else "Flexible",
        "end_date": str(booking.end_date) if booking.end_date else "Flexible",
        "total_price": f"{booking.final_price:.2f}",
        "currency": booking.currency,
        "product_type": booking.product_type,
        "issue_date": (booking.confirmed_at or booking.created_at).strftime("%Y-%m-%d"),
        "status_text": "CONFIRMED & PAID" if booking.status == "confirmed" else booking.status.upper(),
    }

    pdf_bytes = build_ticket_pdf_buffer(ticket_data)

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="ticket-{booking.booking_reference}.pdf"',
            "Content-Length": str(len(pdf_bytes)),
        },
    )


@router.patch("/{booking_id}/status", response_model=StandardResponse[BookingResponse])
async def update_booking_status(
    booking_id: uuid.UUID,
    request: BookingStatusUpdateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Transition booking through state machine.
    Admins can execute forced overrides; users can trigger valid standard transitions.
    """
    repo = BookingRepository(db)
    booking = await repo.get_by_id(booking_id)
    if not booking:
        raise NotFoundError("Booking", booking_id)

    is_owner = booking.user_id == current_user.id
    is_admin = current_user.has_admin_permission("bookings.modify")

    if not (is_owner or is_admin):
        raise PermissionDeniedError("Only the booking owner or an administrator can update booking status")

    # Only admin with bookings.modify permission can request administrative override
    if request.admin_override and not is_admin:
        request.admin_override = False

    updated_booking = await BookingService.transition_status(
        db=db,
        booking_id=booking_id,
        request=request,
    )
    return StandardResponse[BookingResponse](
        success=True,
        message=f"Booking status transitioned to {request.target_status.value}",
        data=updated_booking,
    )


@router.post("/{booking_id}/cancel", response_model=StandardResponse[BookingResponse])
async def cancel_booking(
    booking_id: uuid.UUID,
    cancellation_reason: Optional[str] = None,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Shortcut endpoint for cancelling a booking."""
    return await update_booking_status(
        booking_id=booking_id,
        request=BookingStatusUpdateRequest(
            target_status=BookingStatus.CANCELLED,
            cancellation_reason=cancellation_reason,
        ),
        current_user=current_user,
        db=db,
    )

@router.post("/{booking_id}/scan-ticket", response_model=StandardResponse[BookingResponse])
async def scan_booking_ticket(
    booking_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Scan digital travel ticket voucher at station / hotel / airport counter.
    Atomically transitions booking step and releases escrow funds to agency account.
    """
    booking_repo = BookingRepository(db)
    booking = await booking_repo.lock_booking_for_update(booking_id)
    if not booking:
        raise NotFoundError("Booking", booking_id)

    is_admin = current_user.has_admin_permission("bookings.modify")
    is_agency = booking.agency_id and (booking.agency_id == current_user.agency_id or current_user.role == UserRole.AGENCY)
    is_staff = current_user.role == UserRole.HOTEL_STAFF or UserRole.HOTEL_STAFF.value in current_user.roles
    if not (is_admin or is_agency or is_staff):
        raise PermissionDeniedError("Permission denied: only agency staff, travel staff, or admin can scan tickets")

    from app.services.ledger_service import LedgerService
    await LedgerService.release_to_agency(db=db, booking=booking)

    if booking.flow_step != "completed":
        booking.flow_step = "ticket_scanned"

    await db.commit()
    full_booking = await booking_repo.get_booking_with_details(booking.id)

    return StandardResponse[BookingResponse](
        success=True,
        message="Ticket successfully scanned and agency payout balance released",
        data=BookingResponse.model_validate(full_booking),
    )


@router.post("/{booking_id}/confirmation-dispatch", response_model=StandardResponse[dict])
async def dispatch_booking_confirmation(
    booking_id: uuid.UUID,
    phone_number: Optional[str] = Query(None, description="Recipient phone number"),
    device_push_token: Optional[str] = Query(None, description="FCM / Expo push token"),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Dispatch official Booking Confirmation via local SMS (Grameenphone / Banglalink API)
    and Firebase Cloud Messaging (FCM) push notification with ticket/PNR details.
    """
    booking_repo = BookingRepository(db)
    booking = await booking_repo.get_booking_with_details(booking_id)
    if not booking:
        raise NotFoundError("Booking", booking_id)

    # Resolve phone number
    target_phone = phone_number
    if not target_phone and booking.passengers:
        target_phone = booking.passengers[0].phone
    if not target_phone:
        target_phone = current_user.email  # fallback or phone in profile

    from app.notifications.delivery.sms import SmsDeliveryAdapter, detect_operator, normalize_phone_e164
    from app.notifications.delivery.push import PushDeliveryAdapter
    from app.models.transit import SmsDispatchLog

    sms_adapter = SmsDeliveryAdapter()
    push_adapter = PushDeliveryAdapter()

    sms_status = "skipped"
    push_status = "skipped"
    norm_phone = normalize_phone_e164(target_phone) if target_phone else None

    # 1. Send SMS with booking confirmation
    if norm_phone:
        operator = detect_operator(norm_phone)
        sms_text = (
            f"অভিনন্দন! স্বপ্নযাত্রায় আপনার বুকিং নিশ্চিত হয়েছে। "
            f"রেফারেন্স: {booking.booking_reference}। "
            f"গন্তব্য: {booking.destination_city}। "
            f"মোট ভাড়া: ৳{float(booking.final_price):,.2f}। শুভ যাত্রা!"
        )
        res = await sms_adapter.deliver(
            recipient=norm_phone,
            title="বুকিং কনফার্মেশন",
            body=sms_text,
            sms_text=sms_text,
        )
        sms_status = "sent" if res.success else "failed"

        # Log to sms_dispatch_logs table
        try:
            sms_log = SmsDispatchLog(
                phone_number=norm_phone,
                operator=operator,
                gateway_provider=res.provider or f"{operator}_gateway",
                message_type="booking_confirmation",
                message_body=sms_text,
                status="sent" if res.success else "failed",
                provider_message_id=res.provider_message_id,
            )
            db.add(sms_log)
            await db.commit()
        except Exception:
            pass

    # 2. Send Push Notification via Firebase FCM / Expo
    target_token = device_push_token
    if target_token:
        push_res = await push_adapter.deliver(
            recipient=target_token,
            title="বুকিং কনফার্ম হয়েছে! ✈️🚆",
            body=f"আপনার বুকিং {booking.booking_reference} নিশ্চিত হয়েছে। বিস্তারিত দেখতে ট্যাপ করুন।",
            data={
                "type": "booking_confirmation",
                "booking_id": str(booking.id),
                "booking_reference": booking.booking_reference,
            },
            channel_id="booking_updates",
        )
        push_status = "sent" if push_res.success else "failed"

    return StandardResponse[dict](
        success=True,
        message="বুকিং কনফার্মেশন এসএমএস ও পুশ নোটিফিকেশন সফলভাবে পাঠানো হয়েছে।",
        data={
            "booking_reference": booking.booking_reference,
            "sms_delivery": sms_status,
            "push_delivery": push_status,
            "recipient_phone": norm_phone,
        },
    )



@router.post("/{booking_id}/confirmation-dispatch", response_model=StandardResponse[dict])
async def dispatch_booking_confirmation(
    booking_id: uuid.UUID,
    phone_number: Optional[str] = Query(None, description="Mobile number for SMS notification"),
    device_token: Optional[str] = Query(None, description="FCM / Expo device push token"),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Dispatch real-time booking confirmation notifications via Grameenphone / Banglalink SMS
    and Firebase Cloud Messaging (FCM) Push.
    """
    booking_repo = BookingRepository(db)
    booking = await booking_repo.get_booking_with_details(booking_id)
    if not booking:
        raise NotFoundError("Booking", booking_id)

    recipient_phone = phone_number or getattr(current_user, "phone", None)
    if not recipient_phone and booking.passengers:
        recipient_phone = booking.passengers[0].phone

    pnr_text = ""
    # Check if flight GDS PNR exists
    from app.models.flight_gds import FlightGdsBooking
    from sqlalchemy import select
    gds_stmt = select(FlightGdsBooking).where(FlightGdsBooking.booking_id == booking.id)
    gds_booking = (await db.execute(gds_stmt)).scalar_one_or_none()
    if gds_booking:
        pnr_text = f"এয়ারলাইন PNR: {gds_booking.pnr_code}। "

    sms_text = (
        f"স্বপ্নযাত্রা বুকিং নিশ্চিত! {pnr_text}রেফারেন্স: {booking.booking_reference}। "
        f"গন্তব্য: {booking.destination_city}। মোট: {booking.final_price} {booking.currency}। "
        f"যাত্রা শুভ হোক!"
    )

    from app.notifications.delivery.sms import SmsDeliveryAdapter, detect_operator, normalize_phone_e164
    from app.notifications.delivery.push import PushDeliveryAdapter
    from app.models.transit import SmsDispatchLog

    sms_adapter = SmsDeliveryAdapter()
    push_adapter = PushDeliveryAdapter()
    sms_status = "skipped"
    operator = "unknown"

    if recipient_phone:
        normalized = normalize_phone_e164(recipient_phone)
        if normalized:
            operator = detect_operator(normalized)
            sms_res = await sms_adapter.deliver(
                recipient=normalized,
                title="স্বপ্নযাত্রা টিকিট কনফার্মেশন",
                body=sms_text,
                sms_text=sms_text,
            )
            sms_status = "sent" if sms_res.success else "failed"

            sms_log = SmsDispatchLog(
                phone_number=normalized,
                operator=operator,
                gateway_provider=sms_res.provider or f"{operator}_gateway",
                message_type="booking_confirmation",
                message_body=sms_text,
                status=sms_status,
                provider_message_id=sms_res.provider_message_id,
            )
            db.add(sms_log)
            await db.commit()

    push_status = "skipped"
    target_token = device_token
    if target_token:
        try:
            push_res = await push_adapter.deliver(
                recipient=target_token,
                title="বুকিং কনফার্মেশন (Booking Confirmed)",
                body=f"আপনার ট্রিপ বুকিং {booking.booking_reference} নিশ্চিত হয়েছে!",
                data={
                    "type": "booking",
                    "booking_id": str(booking.id),
                    "booking_reference": booking.booking_reference,
                    "destination": booking.destination_city,
                },
                channel_id="booking_updates",
            )
            push_status = "delivered" if push_res.success else "failed"
        except Exception:
            push_status = "error"

    return StandardResponse[dict](
        success=True,
        message="বুকিং কনফার্মেশন নোটিফিকেশন ও এসএমএস সফলভাবে পাঠানো হয়েছে।",
        data={
            "booking_id": str(booking.id),
            "booking_reference": booking.booking_reference,
            "sms_status": sms_status,
            "sms_operator": operator,
            "push_status": push_status,
            "pnr": gds_booking.pnr_code if gds_booking else None,
        },
    )


