"""
FastAPI Endpoints for Friends Group Tour, Shared Escrow Wallet,
bKash/Nagad Deposits, Direct Hotel & Vehicle Bookings, and Split-Bill Settlements.
"""

import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.schemas.group_trip import (
    BookServiceRequest,
    BookableServiceCatalogItem,
    ExpenseCreateRequest,
    ExpenseResponse,
    GroupBookingResponse,
    GroupTripCreate,
    GroupTripResponse,
    JoinTripRequest,
    RefundWalletResponse,
    SettlementResponse,
    WalletDepositRequest,
    WalletDepositResponse,
    WalletSummaryResponse,
)
from app.schemas.user import CurrentUser
from app.services.group_trip_escrow_service import GroupTripEscrowService

router = APIRouter(prefix="/group-trips", tags=["Friends Group Trips & Shared Escrow Wallet"])


@router.post(
    "",
    response_model=GroupTripResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new Friends Group Tour with Shared Escrow Wallet",
)
async def create_group_trip(
    trip_in: GroupTripCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Creates a new group trip (e.g. Sajek or Cox's Bazar), initializes its shared
    escrow wallet, and generates a shareable invite link & code.
    """
    user_name = (
        current_user.metadata.get("full_name")
        or (current_user.email.split("@")[0] if current_user.email else "ট্যুর লিডার")
    )
    return await GroupTripEscrowService.create_trip(
        db=db,
        owner_id=current_user.id,
        owner_name=user_name,
        data=trip_in,
    )


@router.get(
    "",
    response_model=List[GroupTripResponse],
    summary="List all trips the user belongs to",
)
async def list_user_group_trips(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Returns all group trips where the authenticated user is either owner or member."""
    return await GroupTripEscrowService.list_user_trips(db=db, user_id=current_user.id)


@router.get(
    "/services/catalog",
    response_model=List[BookableServiceCatalogItem],
    summary="Get dynamic catalog of bookable travel services for destination",
)
async def get_bookable_services_catalog(
    destination: Optional[str] = Query(None, description="Tour destination e.g. সাজেক, কক্সবাজার, বান্দরবান, সিলেট"),
    service_type: Optional[str] = Query(None, alias="type", description="Service category: hotel | vehicle | all"),
    db: AsyncSession = Depends(get_db),
):
    """
    Returns dynamically queried hotels, rooms, and vehicles matching the destination.
    Zero hardcoded values.
    """
    return await GroupTripEscrowService.get_bookable_services_catalog(
        db=db, destination=destination, service_type=service_type
    )


@router.get(
    "/{trip_id}",
    response_model=GroupTripResponse,
    summary="Get group trip details and wallet status",
)
async def get_group_trip(
    trip_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fetch trip details, destination, members count, and shared escrow balance."""
    return await GroupTripEscrowService.get_trip_details(db=db, trip_id=trip_id)


@router.post(
    "/join",
    response_model=GroupTripResponse,
    summary="Join group trip using invite code or link",
)
async def join_group_trip(
    join_in: JoinTripRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Allows a friend to join a group trip using its unique invite code."""
    user_name = (
        join_in.display_name
        or current_user.metadata.get("full_name")
        or (current_user.email.split("@")[0] if current_user.email else "বন্ধু")
    )
    return await GroupTripEscrowService.join_trip(
        db=db,
        user_id=current_user.id,
        user_name=user_name,
        invite_code=join_in.invite_code,
    )


@router.get(
    "/{trip_id}/wallet",
    response_model=WalletSummaryResponse,
    summary="Get Shared Escrow Wallet summary & deposits breakdown",
)
async def get_wallet_summary(
    trip_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Returns shared escrow wallet balance (in BDT & integer paisa), target collection percentage,
    per-member deposits (bKash/Nagad), and recent transaction history.
    """
    return await GroupTripEscrowService.get_wallet_summary(db=db, trip_id=trip_id)


@router.post(
    "/{trip_id}/wallet/deposit",
    response_model=WalletDepositResponse,
    summary="Deposit funds into Shared Escrow Wallet via bKash or Nagad",
)
async def deposit_funds(
    trip_id: uuid.UUID,
    deposit_in: WalletDepositRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Deposits funds from user's bKash or Nagad account into the group's shared escrow wallet.
    Records transaction with generated or verified TrxID and updates balance atomically.
    """
    user_name = (
        deposit_in.user_name
        or current_user.metadata.get("full_name")
        or (current_user.email.split("@")[0] if current_user.email else "সহযাত্রী")
    )
    deposit_in.user_name = user_name
    return await GroupTripEscrowService.deposit_to_wallet(
        db=db,
        trip_id=trip_id,
        user_id=current_user.id,
        data=deposit_in,
    )


@router.post(
    "/{trip_id}/wallet/book",
    response_model=GroupBookingResponse,
    summary="Directly book a Hotel or Vehicle using Shared Escrow Wallet funds",
)
async def book_from_shared_wallet(
    trip_id: uuid.UUID,
    book_in: BookServiceRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Deducts cost directly from the group's shared escrow wallet to book hotel (e.g. Sajek Resort)
    or transportation (e.g. Chander Gari / Hiace). Ensures sufficient balance before confirming.
    """
    user_name = (
        current_user.metadata.get("full_name")
        or (current_user.email.split("@")[0] if current_user.email else "ট্যুর মেম্বার")
    )
    return await GroupTripEscrowService.book_service(
        db=db,
        trip_id=trip_id,
        user_id=current_user.id,
        user_name=user_name,
        data=book_in,
    )


@router.get(
    "/{trip_id}/bookings",
    response_model=List[GroupBookingResponse],
    summary="List all bookings (hotels & vehicles) made from shared fund",
)
async def list_trip_bookings(
    trip_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Returns all confirmed bookings made from the group trip shared wallet."""
    return await GroupTripEscrowService.list_trip_bookings(db=db, trip_id=trip_id)


@router.post(
    "/{trip_id}/expenses",
    response_model=ExpenseResponse,
    summary="Add an on-the-spot group expense with split configuration",
)
async def add_group_expense(
    trip_id: uuid.UUID,
    expense_in: ExpenseCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Records an expense during the tour (e.g. BBQ party, fuel, tickets) and stores
    the split breakdown (equal split among friends or custom shares).
    """
    user_name = (
        current_user.metadata.get("full_name")
        or (current_user.email.split("@")[0] if current_user.email else "সহযাত্রী")
    )
    return await GroupTripEscrowService.add_expense(
        db=db,
        trip_id=trip_id,
        user_id=current_user.id,
        user_name=user_name,
        data=expense_in,
    )


@router.get(
    "/{trip_id}/settlement",
    response_model=SettlementResponse,
    summary="Get Split-Bill settlement report & debt minimisation transfers",
)
async def get_settlement_report(
    trip_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Calculates zero-float integer paisa net balances for each member and computes
    minimal suggested debt transfers (e.g. 'Friend A owes Friend B ৳500').
    """
    return await GroupTripEscrowService.get_settlement(db=db, trip_id=trip_id)


@router.post(
    "/{trip_id}/wallet/refund",
    response_model=RefundWalletResponse,
    summary="Refund remaining escrow balance back to friends at tour end",
)
async def refund_remaining_escrow(
    trip_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Trip Leader triggers tour completion and automatically refunds any leftover shared
    escrow fund equally back to friends' bKash/Nagad accounts.
    """
    return await GroupTripEscrowService.refund_remaining_escrow(
        db=db,
        trip_id=trip_id,
        user_id=current_user.id,
    )
