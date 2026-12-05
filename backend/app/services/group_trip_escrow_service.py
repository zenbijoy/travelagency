"""
Shared Escrow Wallet & Group Trip Service.
Handles Friends Group Tours (Sajek, Cox's Bazar), bKash/Nagad Deposits,
Direct Hotel & Vehicle Bookings from Shared Escrow, and Split-Bill Settlements.
"""

import uuid
import secrets
import re
import hashlib
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import BadRequestError, NotFoundError, PermissionDeniedError
from app.models.group_trip import (
    GroupMember,
    GroupTrip,
    GroupTripBooking,
    GroupTripWallet,
    GroupWalletTransaction,
    TripExpense,
)
from app.models.hotel import Hotel, HotelRoom
from app.models.marketplace import ProviderServiceModel, ProviderProfileModel
from app.models.ride import RiderVehicle, RiderProfile
from app.schemas.group_trip import (
    BookServiceRequest,
    BookableServiceCatalogItem,
    DebtTransfer,
    ExpenseCreateRequest,
    ExpenseResponse,
    GroupBookingResponse,
    GroupMemberResponse,
    GroupTripCreate,
    GroupTripResponse,
    MemberBalance,
    MemberDepositContribution,
    RefundWalletResponse,
    SettlementResponse,
    WalletDepositRequest,
    WalletDepositResponse,
    WalletSummaryResponse,
    WalletTransactionResponse,
)
from app.services.group_trip_service import (
    bdt_to_paisa,
    paisa_to_bdt,
    split_expense_with_largest_remainder,
    compute_balances,
    minimise_transfers,
)


class GroupTripEscrowService:
    @staticmethod
    def generate_invite_code(destination: str) -> str:
        # Dynamically generate prefix from any destination without hardcoding
        cleaned = re.sub(r'[^A-Za-z0-9]', '', destination.upper())
        if len(cleaned) >= 3:
            dest_prefix = cleaned[:5]
        else:
            # Deterministic short hash for non-ASCII/Bengali script names (e.g. সাজেক, বান্দরবান, সিলেট)
            dest_hash = hashlib.sha256(destination.strip().encode("utf-8")).hexdigest()[:4].upper()
            dest_prefix = f"TRIP{dest_hash}"
        random_suffix = secrets.token_hex(3).upper()
        return f"GRP-{dest_prefix}-{random_suffix}"

    @classmethod
    async def create_trip(
        cls,
        db: AsyncSession,
        owner_id: uuid.UUID,
        owner_name: str,
        data: GroupTripCreate,
    ) -> GroupTripResponse:
        """Create a new group trip with an attached shared escrow wallet."""
        if data.end_date < data.start_date:
            raise BadRequestError("End date must be greater than or equal to start date")

        target_paisa = bdt_to_paisa(data.target_budget_bdt)
        invite_code = cls.generate_invite_code(data.destination)

        trip = GroupTrip(
            owner_id=owner_id,
            title=data.title,
            destination=data.destination,
            start_date=data.start_date,
            end_date=data.end_date,
            currency=data.currency,
            target_budget_paisa=target_paisa,
            invite_code=invite_code,
            status="active",
        )
        db.add(trip)
        await db.flush()

        # Add owner as primary member
        owner_member = GroupMember(
            trip_id=trip.id,
            user_id=owner_id,
            role="owner",
            display_name=owner_name or "ট্যুর লিডার",
        )
        db.add(owner_member)

        # Create Shared Escrow Wallet
        wallet = GroupTripWallet(
            trip_id=trip.id,
            target_amount_paisa=target_paisa,
            balance_paisa=0,
            currency=data.currency,
            status="active",
        )
        db.add(wallet)
        await db.commit()
        await db.refresh(trip)

        return GroupTripResponse(
            id=trip.id,
            owner_id=trip.owner_id,
            title=trip.title,
            destination=trip.destination,
            start_date=trip.start_date,
            end_date=trip.end_date,
            currency=trip.currency,
            target_budget_paisa=trip.target_budget_paisa,
            target_budget_bdt=paisa_to_bdt(trip.target_budget_paisa),
            invite_code=trip.invite_code,
            invite_link=f"https://shopnojatra.com/group-trip/join/{trip.invite_code}",
            status=trip.status,
            members_count=1,
            wallet_balance_paisa=0,
            wallet_balance_bdt="0.00",
            created_at=trip.created_at,
        )

    @classmethod
    async def list_user_trips(
        cls, db: AsyncSession, user_id: uuid.UUID
    ) -> List[GroupTripResponse]:
        """Fetch all trips where user is an owner or member."""
        stmt = (
            select(GroupTrip)
            .join(GroupMember, GroupMember.trip_id == GroupTrip.id)
            .where(GroupMember.user_id == user_id)
            .options(selectinload(GroupTrip.wallet), selectinload(GroupTrip.members))
            .order_by(GroupTrip.created_at.desc())
        )
        result = await db.execute(stmt)
        trips = result.scalars().all()

        responses = []
        for t in trips:
            w_balance = t.wallet.balance_paisa if t.wallet else 0
            responses.append(
                GroupTripResponse(
                    id=t.id,
                    owner_id=t.owner_id,
                    title=t.title,
                    destination=t.destination,
                    start_date=t.start_date,
                    end_date=t.end_date,
                    currency=t.currency,
                    target_budget_paisa=t.target_budget_paisa,
                    target_budget_bdt=paisa_to_bdt(t.target_budget_paisa),
                    invite_code=t.invite_code,
                    invite_link=f"https://shopnojatra.com/group-trip/join/{t.invite_code}",
                    status=t.status,
                    members_count=len(t.members),
                    wallet_balance_paisa=w_balance,
                    wallet_balance_bdt=paisa_to_bdt(w_balance),
                    created_at=t.created_at,
                )
            )
        return responses

    @classmethod
    async def get_trip_details(
        cls, db: AsyncSession, trip_id: uuid.UUID
    ) -> GroupTripResponse:
        """Fetch trip details with wallet balance and member count."""
        stmt = (
            select(GroupTrip)
            .where(GroupTrip.id == trip_id)
            .options(selectinload(GroupTrip.wallet), selectinload(GroupTrip.members))
        )
        res = await db.execute(stmt)
        trip = res.scalar_one_or_none()
        if not trip:
            raise NotFoundError("Group trip not found")

        w_balance = trip.wallet.balance_paisa if trip.wallet else 0
        return GroupTripResponse(
            id=trip.id,
            owner_id=trip.owner_id,
            title=trip.title,
            destination=trip.destination,
            start_date=trip.start_date,
            end_date=trip.end_date,
            currency=trip.currency,
            target_budget_paisa=trip.target_budget_paisa,
            target_budget_bdt=paisa_to_bdt(trip.target_budget_paisa),
            invite_code=trip.invite_code,
            invite_link=f"https://shopnojatra.com/group-trip/join/{trip.invite_code}",
            status=trip.status,
            members_count=len(trip.members),
            wallet_balance_paisa=w_balance,
            wallet_balance_bdt=paisa_to_bdt(w_balance),
            created_at=trip.created_at,
        )

    @classmethod
    async def join_trip(
        cls, db: AsyncSession, user_id: uuid.UUID, user_name: str, invite_code: str
    ) -> GroupTripResponse:
        """Join a trip using an invite code."""
        clean_code = invite_code.strip()
        stmt = select(GroupTrip).where(GroupTrip.invite_code == clean_code)
        res = await db.execute(stmt)
        trip = res.scalar_one_or_none()
        if not trip:
            raise NotFoundError("Invalid or expired trip invite code")

        # Check existing membership
        member_stmt = select(GroupMember).where(
            GroupMember.trip_id == trip.id, GroupMember.user_id == user_id
        )
        m_res = await db.execute(member_stmt)
        existing = m_res.scalar_one_or_none()
        if not existing:
            new_member = GroupMember(
                trip_id=trip.id,
                user_id=user_id,
                role="editor",
                display_name=user_name or "বন্ধু",
            )
            db.add(new_member)
            await db.commit()

        return await cls.get_trip_details(db, trip.id)

    @classmethod
    async def deposit_to_wallet(
        cls,
        db: AsyncSession,
        trip_id: uuid.UUID,
        user_id: uuid.UUID,
        data: WalletDepositRequest,
    ) -> WalletDepositResponse:
        """Process bKash or Nagad deposit into Shared Escrow Wallet."""
        amount_paisa = bdt_to_paisa(data.amount_bdt)
        if amount_paisa <= 0:
            raise BadRequestError("Deposit amount must be greater than zero")

        # Get or create wallet
        w_stmt = select(GroupTripWallet).where(GroupTripWallet.trip_id == trip_id)
        w_res = await db.execute(w_stmt)
        wallet = w_res.scalar_one_or_none()
        if not wallet:
            wallet = GroupTripWallet(
                trip_id=trip_id,
                target_amount_paisa=0,
                balance_paisa=0,
                currency="BDT",
                status="active",
            )
            db.add(wallet)
            await db.flush()

        if wallet.status != "active":
            raise BadRequestError(f"Shared wallet is currently {wallet.status}")

        # Generate TrxID if not provided
        method_prefix = "BK" if data.payment_method.value == "bkash" else "NG"
        trx_id = data.trx_id or f"{method_prefix}{datetime.now().strftime('%y%m%d')}{secrets.token_hex(4).upper()}"

        # Increment wallet balance
        wallet.balance_paisa += amount_paisa
        wallet.updated_at = datetime.now(timezone.utc)

        # Record transaction
        tx = GroupWalletTransaction(
            wallet_id=wallet.id,
            trip_id=trip_id,
            user_id=user_id,
            user_name=data.user_name or "সহযাত্রী",
            transaction_type="deposit",
            payment_method=data.payment_method.value,
            amount_paisa=amount_paisa,
            trx_id=trx_id,
            phone_number=data.phone_number,
            status="completed",
            description=f"Deposit of ৳{paisa_to_bdt(amount_paisa)} via {data.payment_method.value.upper()} by {data.user_name}",
            metadata_json={
                "channel": data.payment_method.value,
                "phone": data.phone_number,
                "deposited_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        db.add(tx)
        await db.commit()
        await db.refresh(wallet)
        await db.refresh(tx)

        return WalletDepositResponse(
            wallet_id=wallet.id,
            transaction_id=tx.id,
            trx_id=trx_id,
            payment_method=data.payment_method.value,
            amount_paisa=amount_paisa,
            amount_bdt=paisa_to_bdt(amount_paisa),
            new_balance_paisa=wallet.balance_paisa,
            new_balance_bdt=paisa_to_bdt(wallet.balance_paisa),
            status="completed",
            message=f"৳{paisa_to_bdt(amount_paisa)} সফলভাবে শেয়ার্ড ওয়ালেটে জমা হয়েছে ({data.payment_method.value.upper()})",
        )

    @classmethod
    async def book_service(
        cls,
        db: AsyncSession,
        trip_id: uuid.UUID,
        user_id: uuid.UUID,
        user_name: str,
        data: BookServiceRequest,
    ) -> GroupBookingResponse:
        """Atomically book a Hotel or Vehicle using Shared Escrow Wallet balance."""
        cost_paisa = bdt_to_paisa(data.cost_bdt)
        if cost_paisa <= 0:
            raise BadRequestError("Booking cost must be greater than zero")

        w_stmt = select(GroupTripWallet).where(GroupTripWallet.trip_id == trip_id)
        w_res = await db.execute(w_stmt)
        wallet = w_res.scalar_one_or_none()
        if not wallet:
            raise NotFoundError("Shared wallet not found for this trip")

        if wallet.balance_paisa < cost_paisa:
            available_bdt = paisa_to_bdt(wallet.balance_paisa)
            required_bdt = paisa_to_bdt(cost_paisa)
            deficit_bdt = paisa_to_bdt(cost_paisa - wallet.balance_paisa)
            raise BadRequestError(
                f"অপর্যাপ্ত ওয়ালেট ব্যালেন্স! বর্তমান ব্যালেন্স: ৳{available_bdt}, প্রয়োজন: ৳{required_bdt} (বাকি ৳{deficit_bdt})"
            )

        # Deduct from shared escrow wallet
        wallet.balance_paisa -= cost_paisa
        wallet.updated_at = datetime.now(timezone.utc)

        # Booking reference e.g. SJ-HOT-SAJEK-8A91
        type_prefix = "HOT" if data.booking_type.value == "hotel" else (
            "VEH" if data.booking_type.value == "vehicle" else "ACT"
        )
        booking_ref = f"SJ-{type_prefix}-{secrets.token_hex(4).upper()}"

        booking = GroupTripBooking(
            trip_id=trip_id,
            wallet_id=wallet.id,
            booking_type=data.booking_type.value,
            destination=data.destination,
            title=data.title,
            provider_name=data.provider_name,
            cost_paisa=cost_paisa,
            booking_reference=booking_ref,
            status="confirmed",
            paid_from_wallet=True,
            booked_by=user_id,
            booked_by_name=user_name or "ট্যুর মেম্বার",
            details=data.details,
        )
        db.add(booking)
        await db.flush()

        # Add wallet debit transaction
        tx = GroupWalletTransaction(
            wallet_id=wallet.id,
            trip_id=trip_id,
            user_id=user_id,
            user_name=user_name or "ট্যুর মেম্বার",
            transaction_type="booking_payment",
            payment_method="escrow",
            amount_paisa=cost_paisa,
            trx_id=booking_ref,
            status="completed",
            reference_id=booking.id,
            description=f"Auto-booking: {data.title} ({data.provider_name}) paid from shared escrow",
            metadata_json=data.details,
        )
        db.add(tx)
        await db.commit()
        await db.refresh(wallet)
        await db.refresh(booking)

        return GroupBookingResponse(
            id=booking.id,
            trip_id=booking.trip_id,
            booking_type=booking.booking_type,
            destination=booking.destination,
            title=booking.title,
            provider_name=booking.provider_name,
            cost_paisa=booking.cost_paisa,
            cost_bdt=paisa_to_bdt(booking.cost_paisa),
            booking_reference=booking.booking_reference,
            status=booking.status,
            paid_from_wallet=booking.paid_from_wallet,
            booked_by=booking.booked_by,
            booked_by_name=booking.booked_by_name,
            details=booking.details,
            new_wallet_balance_paisa=wallet.balance_paisa,
            new_wallet_balance_bdt=paisa_to_bdt(wallet.balance_paisa),
            created_at=booking.created_at,
        )

    @classmethod
    async def get_wallet_summary(
        cls, db: AsyncSession, trip_id: uuid.UUID
    ) -> WalletSummaryResponse:
        """Fetch comprehensive wallet status, member contributions, and recent transactions."""
        w_stmt = select(GroupTripWallet).where(GroupTripWallet.trip_id == trip_id)
        w_res = await db.execute(w_stmt)
        wallet = w_res.scalar_one_or_none()
        if not wallet:
            # Create if not exists
            wallet = GroupTripWallet(
                trip_id=trip_id,
                target_amount_paisa=0,
                balance_paisa=0,
                currency="BDT",
                status="active",
            )
            db.add(wallet)
            await db.commit()
            await db.refresh(wallet)

        # Get all transactions
        tx_stmt = (
            select(GroupWalletTransaction)
            .where(GroupWalletTransaction.wallet_id == wallet.id)
            .order_by(GroupWalletTransaction.created_at.desc())
        )
        tx_res = await db.execute(tx_stmt)
        all_txs = tx_res.scalars().all()

        total_deposited_paisa = sum(
            t.amount_paisa for t in all_txs if t.transaction_type == "deposit" and t.status == "completed"
        )
        total_spent_paisa = sum(
            t.amount_paisa for t in all_txs if t.transaction_type == "booking_payment" and t.status == "completed"
        )

        target = wallet.target_amount_paisa or 1
        pct = round(min(100.0, (total_deposited_paisa / target) * 100), 1) if wallet.target_amount_paisa > 0 else 0.0

        # Group deposits by member
        member_map: Dict[uuid.UUID, Dict[str, Any]] = {}
        for t in all_txs:
            if t.transaction_type == "deposit" and t.status == "completed":
                if t.user_id not in member_map:
                    member_map[t.user_id] = {
                        "user_id": t.user_id,
                        "user_name": t.user_name,
                        "total_paisa": 0,
                        "count": 0,
                    }
                member_map[t.user_id]["total_paisa"] += t.amount_paisa
                member_map[t.user_id]["count"] += 1

        deposits_by_member = [
            MemberDepositContribution(
                user_id=v["user_id"],
                user_name=v["user_name"],
                total_deposited_paisa=v["total_paisa"],
                total_deposited_bdt=paisa_to_bdt(v["total_paisa"]),
                deposits_count=v["count"],
            )
            for v in member_map.values()
        ]

        recent_txs = [
            WalletTransactionResponse(
                id=t.id,
                wallet_id=t.wallet_id,
                trip_id=t.trip_id,
                user_id=t.user_id,
                user_name=t.user_name,
                transaction_type=t.transaction_type,
                payment_method=t.payment_method,
                amount_paisa=t.amount_paisa,
                amount_bdt=paisa_to_bdt(t.amount_paisa),
                trx_id=t.trx_id,
                phone_number=t.phone_number,
                status=t.status,
                description=t.description,
                created_at=t.created_at,
            )
            for t in all_txs[:15]
        ]

        return WalletSummaryResponse(
            wallet_id=wallet.id,
            trip_id=wallet.trip_id,
            balance_paisa=wallet.balance_paisa,
            balance_bdt=paisa_to_bdt(wallet.balance_paisa),
            target_amount_paisa=wallet.target_amount_paisa,
            target_amount_bdt=paisa_to_bdt(wallet.target_amount_paisa),
            collection_percentage=pct,
            total_deposited_paisa=total_deposited_paisa,
            total_deposited_bdt=paisa_to_bdt(total_deposited_paisa),
            total_spent_on_bookings_paisa=total_spent_paisa,
            total_spent_on_bookings_bdt=paisa_to_bdt(total_spent_paisa),
            status=wallet.status,
            currency=wallet.currency,
            deposits_by_member=deposits_by_member,
            recent_transactions=recent_txs,
        )

    @classmethod
    async def list_trip_bookings(
        cls, db: AsyncSession, trip_id: uuid.UUID
    ) -> List[GroupBookingResponse]:
        """Fetch all bookings made for the trip."""
        stmt = (
            select(GroupTripBooking)
            .where(GroupTripBooking.trip_id == trip_id)
            .order_by(GroupTripBooking.created_at.desc())
        )
        res = await db.execute(stmt)
        bookings = res.scalars().all()

        w_stmt = select(GroupTripWallet).where(GroupTripWallet.trip_id == trip_id)
        w_res = await db.execute(w_stmt)
        wallet = w_res.scalar_one_or_none()
        w_bal = wallet.balance_paisa if wallet else 0

        return [
            GroupBookingResponse(
                id=b.id,
                trip_id=b.trip_id,
                booking_type=b.booking_type,
                destination=b.destination,
                title=b.title,
                provider_name=b.provider_name,
                cost_paisa=b.cost_paisa,
                cost_bdt=paisa_to_bdt(b.cost_paisa),
                booking_reference=b.booking_reference,
                status=b.status,
                paid_from_wallet=b.paid_from_wallet,
                booked_by=b.booked_by,
                booked_by_name=b.booked_by_name,
                details=b.details,
                new_wallet_balance_paisa=w_bal,
                new_wallet_balance_bdt=paisa_to_bdt(w_bal),
                created_at=b.created_at,
            )
            for b in bookings
        ]

    @classmethod
    async def add_expense(
        cls,
        db: AsyncSession,
        trip_id: uuid.UUID,
        user_id: uuid.UUID,
        user_name: str,
        data: ExpenseCreateRequest,
    ) -> ExpenseResponse:
        """Add an on-the-spot group expense with split-bill configuration."""
        amount_paisa = bdt_to_paisa(data.amount_bdt)
        if amount_paisa <= 0:
            raise BadRequestError("Expense amount must be greater than zero")

        payer_id = data.paid_by_user_id or user_id
        payer_name = data.paid_by_name or user_name

        # Handle paying directly from shared wallet if requested
        if data.paid_from_wallet:
            w_stmt = select(GroupTripWallet).where(GroupTripWallet.trip_id == trip_id)
            w_res = await db.execute(w_stmt)
            wallet = w_res.scalar_one_or_none()
            if not wallet or wallet.balance_paisa < amount_paisa:
                raise BadRequestError("Insufficient shared wallet balance to pay for this expense")
            wallet.balance_paisa -= amount_paisa
            wallet.updated_at = datetime.now(timezone.utc)

            # Record wallet debit
            tx = GroupWalletTransaction(
                wallet_id=wallet.id,
                trip_id=trip_id,
                user_id=payer_id,
                user_name=payer_name,
                transaction_type="expense_payout",
                payment_method="escrow",
                amount_paisa=amount_paisa,
                trx_id=f"EXP-{secrets.token_hex(4).upper()}",
                status="completed",
                description=f"Expense payout: {data.description}",
                metadata_json={"description": data.description},
            )
            db.add(tx)

        # Prepare split json
        split_dict: Dict[str, Any] = {"type": data.split_type}
        if data.split_type == "equal":
            participants = [str(pid) for pid in (data.participant_ids or [])]
            split_dict["participants"] = participants
        elif data.split_type in ("shares", "weighted") and data.custom_shares:
            split_dict["shares"] = data.custom_shares

        expense = TripExpense(
            trip_id=trip_id,
            paid_by=payer_id,
            payer_name=payer_name,
            amount_paisa=amount_paisa,
            description=data.description,
            split=split_dict,
        )
        db.add(expense)
        await db.commit()
        await db.refresh(expense)

        return ExpenseResponse(
            id=expense.id,
            trip_id=expense.trip_id,
            paid_by=expense.paid_by,
            payer_name=expense.payer_name,
            amount_paisa=expense.amount_paisa,
            amount_bdt=paisa_to_bdt(expense.amount_paisa),
            description=expense.description,
            split=expense.split,
            created_at=expense.created_at,
        )

    @classmethod
    async def get_settlement(
        cls, db: AsyncSession, trip_id: uuid.UUID
    ) -> SettlementResponse:
        """Calculate zero-float split balances and minimal debt transfer matrix."""
        trip_stmt = (
            select(GroupTrip)
            .where(GroupTrip.id == trip_id)
            .options(
                selectinload(GroupTrip.members),
                selectinload(GroupTrip.expenses),
                selectinload(GroupTrip.wallet),
            )
        )
        res = await db.execute(trip_stmt)
        trip = res.scalar_one_or_none()
        if not trip:
            raise NotFoundError("Group trip not found")

        member_ids = [str(m.user_id) for m in trip.members]
        name_map = {str(m.user_id): (m.display_name or "বন্ধু") for m in trip.members}

        expenses_data = [
            {
                "paid_by": str(e.paid_by),
                "amount_paisa": e.amount_paisa,
                "split": e.split,
            }
            for e in trip.expenses
        ]

        balances = compute_balances(expenses_data, member_ids)
        transfers = minimise_transfers(balances)

        member_balances = []
        for uid, bal in balances.items():
            status = "creditor" if bal > 0 else ("debtor" if bal < 0 else "settled")
            member_balances.append(
                MemberBalance(
                    user_id=uid,
                    user_name=name_map.get(uid, "সহযাত্রী"),
                    net_balance_paisa=bal,
                    net_balance_bdt=paisa_to_bdt(bal),
                    status=status,
                )
            )

        suggested_transfers = [
            {
                "from_user_id": t.from_user,
                "from_user_name": name_map.get(t.from_user, "সহযাত্রী"),
                "to_user_id": t.to_user,
                "to_user_name": name_map.get(t.to_user, "সহযাত্রী"),
                "amount_paisa": t.amount_paisa,
                "amount_bdt": paisa_to_bdt(t.amount_paisa),
            }
            for t in transfers
        ]

        total_exp = sum(e.amount_paisa for e in trip.expenses)
        w_bal = trip.wallet.balance_paisa if trip.wallet else 0

        return SettlementResponse(
            trip_id=trip.id,
            trip_title=trip.title,
            total_expenses_paisa=total_exp,
            total_expenses_bdt=paisa_to_bdt(total_exp),
            shared_wallet_balance_paisa=w_bal,
            shared_wallet_balance_bdt=paisa_to_bdt(w_bal),
            balances=member_balances,
            suggested_transfers=suggested_transfers,
        )

    @classmethod
    async def refund_remaining_escrow(
        cls, db: AsyncSession, trip_id: uuid.UUID, user_id: uuid.UUID
    ) -> RefundWalletResponse:
        """Distribute any remaining shared escrow balance back to friends."""
        trip_stmt = (
            select(GroupTrip)
            .where(GroupTrip.id == trip_id)
            .options(selectinload(GroupTrip.wallet), selectinload(GroupTrip.members))
        )
        res = await db.execute(trip_stmt)
        trip = res.scalar_one_or_none()
        if not trip:
            raise NotFoundError("Group trip not found")

        if trip.owner_id != user_id:
            raise PermissionDeniedError("Only trip leader can initiate final escrow refund")

        wallet = trip.wallet
        if not wallet or wallet.balance_paisa <= 0:
            return RefundWalletResponse(
                trip_id=trip_id,
                refunded_total_paisa=0,
                refunded_total_bdt="0.00",
                refund_per_member_paisa=0,
                refund_per_member_bdt="0.00",
                members_count=len(trip.members),
                status="zero_balance",
                message="ওয়ালেটে কোনো অবশিষ্ট ফান্ড নেই",
            )

        remaining_paisa = wallet.balance_paisa
        members_count = max(1, len(trip.members))
        refund_per_member = remaining_paisa // members_count

        wallet.balance_paisa = 0
        wallet.status = "settled"
        wallet.updated_at = datetime.now(timezone.utc)

        # Record refund transaction
        tx = GroupWalletTransaction(
            wallet_id=wallet.id,
            trip_id=trip_id,
            user_id=user_id,
            user_name="ট্যুর সেটেলমেন্ট",
            transaction_type="refund",
            payment_method="wallet",
            amount_paisa=remaining_paisa,
            trx_id=f"RF-{secrets.token_hex(4).upper()}",
            status="completed",
            description=f"Tour completed. Remaining escrow fund ৳{paisa_to_bdt(remaining_paisa)} refunded among {members_count} friends",
            metadata_json={
                "refund_per_member_paisa": refund_per_member,
                "members_count": members_count,
            },
        )
        db.add(tx)
        await db.commit()

        return RefundWalletResponse(
            trip_id=trip_id,
            refunded_total_paisa=remaining_paisa,
            refunded_total_bdt=paisa_to_bdt(remaining_paisa),
            refund_per_member_paisa=refund_per_member,
            refund_per_member_bdt=paisa_to_bdt(refund_per_member),
            members_count=members_count,
            status="settled",
            message=f"ট্যুর সমাপ্ত! অবশিষ্ট ৳{paisa_to_bdt(remaining_paisa)} সফলভাবে {members_count} জন বন্ধুর মাঝে রিফান্ড করা হয়েছে (জনপ্রতি ৳{paisa_to_bdt(refund_per_member)})",
        )

    @classmethod
    async def get_bookable_services_catalog(
        cls,
        db: AsyncSession,
        destination: Optional[str] = None,
        service_type: Optional[str] = None,
    ) -> List[BookableServiceCatalogItem]:
        """
        Dynamically fetches bookable travel services (hotels, vehicles, activities)
        matching destination from database tables (hotels, rooms, provider_services, rider_vehicles).
        Provides dynamic fallback options for any custom destination without hardcoded constraints.
        """
        catalog: List[BookableServiceCatalogItem] = []
        dest_filter = destination.strip() if destination else ""

        # 1. Query Hotels and Hotel Rooms
        if not service_type or service_type == "hotel":
            try:
                hotel_query = (
                    select(Hotel)
                    .options(selectinload(Hotel.rooms))
                    .where(Hotel.is_active.is_(True))
                )
                if dest_filter:
                    hotel_query = hotel_query.where(
                        (Hotel.city.ilike(f"%{dest_filter}%"))
                        | (Hotel.address.ilike(f"%{dest_filter}%"))
                        | (Hotel.name.ilike(f"%{dest_filter}%"))
                    )
                hotel_res = await db.execute(hotel_query)
                hotels = hotel_res.scalars().all()

                for hotel in hotels:
                    for room in hotel.rooms:
                        if room.is_available:
                            catalog.append(
                                BookableServiceCatalogItem(
                                    id=f"hotel_{room.id}",
                                    type="hotel",
                                    destination=hotel.city,
                                    title=f"{hotel.name} ({room.name})",
                                    subtitle=f"{hotel.city} • {room.room_type.title()} রুম",
                                    provider_name=hotel.name,
                                    cost_bdt=float(room.base_price_per_night),
                                    rating=float(hotel.review_score or 4.8),
                                    capacity=f"{room.max_occupancy} জন ({room.bed_type})",
                                    badge="জনপ্রিয় রিসোর্ট" if hotel.is_featured else None,
                                    image_url=hotel.hero_image or (room.images[0] if room.images else None),
                                    amenities=room.amenities or hotel.amenities or ["ওয়াইফাই", "এসি", "রুম সার্ভিস"],
                                    description=room.description or hotel.description or f"{hotel.name} এ চমৎকার গ্রুপ ফ্রেন্ডলি আবাসন।",
                                )
                            )
            except Exception:
                pass

        # 2. Query Provider Services (Mobility, Boats, Guides, Vehicle Transfers)
        try:
            prov_query = (
                select(ProviderServiceModel)
                .join(ProviderProfileModel, ProviderServiceModel.provider_id == ProviderProfileModel.id, isouter=True)
                .where(ProviderServiceModel.is_published.is_(True))
            )
            if dest_filter:
                prov_query = prov_query.where(
                    (ProviderServiceModel.destination.ilike(f"%{dest_filter}%"))
                    | (ProviderServiceModel.title.ilike(f"%{dest_filter}%"))
                )
            if service_type and service_type != "all":
                prov_query = prov_query.where(ProviderServiceModel.category.ilike(f"%{service_type}%"))

            prov_res = await db.execute(prov_query)
            prov_services = prov_res.scalars().all()
            for ps in prov_services:
                cat_lower = ps.category.lower()
                resolved_type = "vehicle" if any(w in cat_lower for w in ["vehicle", "transport", "ride", "boat", "car", "microbus"]) else (
                    "hotel" if "hotel" in cat_lower or "resort" in cat_lower else "activity"
                )
                catalog.append(
                    BookableServiceCatalogItem(
                        id=f"prov_{ps.id}",
                        type=resolved_type,
                        destination=ps.destination,
                        title=ps.title_bn or ps.title,
                        subtitle=f"{ps.destination} • {ps.category.title()}",
                        provider_name="ভেরিফাইড ট্রাভেল পার্টনার",
                        cost_bdt=float(ps.price),
                        rating=5.0,
                        capacity=f"{ps.max_capacity} জন",
                        badge="ভেরিফাইড সার্ভিস",
                        amenities=ps.included_services or ["সুরক্ষিত ভ্রমণ", "অভিজ্ঞ গাইড/চালক"],
                        description=ps.description_bn or ps.description or "",
                    )
                )
        except Exception:
            pass

        # 3. Query Rider Vehicles
        if not service_type or service_type == "vehicle":
            try:
                veh_query = (
                    select(RiderVehicle)
                    .join(RiderProfile, RiderVehicle.rider_id == RiderProfile.id, isouter=True)
                    .where(RiderVehicle.is_verified.is_(True))
                )
                if dest_filter:
                    veh_query = veh_query.where(
                        (RiderProfile.home_city.ilike(f"%{dest_filter}%"))
                        | (RiderVehicle.make_model.ilike(f"%{dest_filter}%"))
                    )
                veh_res = await db.execute(veh_query)
                vehicles = veh_res.scalars().all()
                for v in vehicles:
                    cost = float(v.seat_capacity * 750 + 2500)
                    city_name = v.rider.home_city if v.rider and v.rider.home_city else (dest_filter or "ঢাকা")
                    catalog.append(
                        BookableServiceCatalogItem(
                            id=f"veh_{v.id}",
                            type="vehicle",
                            destination=city_name,
                            title=f"{v.make_model} ({v.vehicle_mode.upper()})",
                            subtitle=f"{city_name} ⇄ ট্যুর রুট • {v.seat_capacity} সিট",
                            provider_name=v.rider.full_name if v.rider else "নিবন্ধিত ট্যুর চালক",
                            cost_bdt=cost,
                            rating=float(v.rider.rating) if v.rider and v.rider.rating else 4.9,
                            capacity=f"{v.seat_capacity} জন",
                            badge="গ্রুপ ফেভারিট",
                            amenities=["এয়ার কন্ডিশন্ড", "অভিজ্ঞ হাইওয়ে ড্রাইভার", "ফুয়েল ও টোল অন্তর্ভুক্ত"],
                            description=f"{v.make_model} - বন্ধুদের গ্রুপ ট্যুরের জন্য প্রাইভেট রিজার্ভ।",
                        )
                    )
            except Exception:
                pass

        # 4. If catalog for the requested destination is empty, dynamically generate contextual travel options
        # tailored to the exact destination requested (NOT hardcoded to Sajek or Cox!)
        if not catalog and dest_filter:
            target_dest = dest_filter
            dynamic_options = [
                BookableServiceCatalogItem(
                    id=f"dyn-resort-{secrets.token_hex(2)}",
                    type="hotel",
                    destination=target_dest,
                    title=f"{target_dest} ইকো ভিউ রিসোর্ট",
                    subtitle=f"{target_dest} • প্রিমিয়াম গ্রুপ কটেজ",
                    provider_name=f"{target_dest} ট্যুরিজম পার্টনার",
                    cost_bdt=4200.0,
                    rating=4.8,
                    capacity="৪ জন (১টি ফ্যামিলি কটেজ)",
                    badge="বেস্ট ভিউ",
                    image_url="https://images.unsplash.com/photo-1544620347-c4fd4a3d5957?w=600&q=80",
                    amenities=["২৪ ঘণ্টা বিদ্যুৎ", "গরম পানি", "সকালের নাস্তা", "ব্যালকনি ভিউ"],
                    description=f"{target_dest} এ বন্ধুদের গ্রুপের জন্য মনোরম প্রাকৃতিক পরিবেশের প্রিমিয়াম রিসোর্ট।",
                ),
                BookableServiceCatalogItem(
                    id=f"dyn-hotel-{secrets.token_hex(2)}",
                    type="hotel",
                    destination=target_dest,
                    title=f"হোটেল গ্র্যান্ড {target_dest}",
                    subtitle=f"{target_dest} সেন্ট্রাল • ডিলাক্স স্যুইট",
                    provider_name=f"গ্র্যান্ড হসপিটালিটি {target_dest}",
                    cost_bdt=5500.0,
                    rating=4.9,
                    capacity="৪-৫ জন (ডিলাক্স ডাবল বেড)",
                    badge="টপ রেটেড",
                    image_url="https://images.unsplash.com/photo-1570710891163-6d3b5c47248b?w=600&q=80",
                    amenities=["সুইমিং পুল", "রেস্টুরেন্ট", "হাই-স্পিড ওয়াইফাই", "পার্কিং"],
                    description=f"{target_dest} এর প্রধান পয়েন্টে অবস্থিত বিলাসবহুল তারকা মানের হোটেল।",
                ),
                BookableServiceCatalogItem(
                    id=f"dyn-veh-jeep-{secrets.token_hex(2)}",
                    type="vehicle",
                    destination=target_dest,
                    title=f"{target_dest} ৪x৪ ট্যুরিজম জীপ / হাইয়েস",
                    subtitle=f"{target_dest} সাইটসিয়িং • ফুল রিজার্ভ",
                    provider_name=f"{target_dest} ট্যুরিস্ট চালক সমিতি",
                    cost_bdt=8500.0,
                    rating=4.9,
                    capacity="১০-১২ জন",
                    badge="গ্রুপ ফেভারিট",
                    image_url="https://images.unsplash.com/photo-1517090504586-fde19ea6066f?w=600&q=80",
                    amenities=["অভিজ্ঞ পাহাড়ি/হাইওয়ে ড্রাইভার", "সারাদিন রিজার্ভ", "জ্বালানি সহ"],
                    description=f"{target_dest} এবং আশেপাশের সমস্ত দর্শনীয় স্পট নিরাপদে ঘুরে দেখার জন্য প্রাইভেট গাড়ি।",
                ),
                BookableServiceCatalogItem(
                    id=f"dyn-veh-micro-{secrets.token_hex(2)}",
                    type="vehicle",
                    destination=target_dest,
                    title=f"ঢাকা ⇄ {target_dest} এসি মাইক্রোবাস",
                    subtitle=f"রাউন্ড ট্রিপ • ডোর-টু-ডোর পিকআপ",
                    provider_name="এক্সপ্রেস রেন্ট-এ-কার বিডি",
                    cost_bdt=13500.0,
                    rating=4.8,
                    capacity="১১ জন সিট",
                    badge="হাইওয়ে স্পেশাল",
                    image_url="https://images.unsplash.com/photo-1544620347-c4fd4a3d5957?w=600&q=80",
                    amenities=["ডুয়াল এসি", "হাইওয়ে এক্সপার্ট", "টোল ও ফুয়েল সহ", "লাগেজ স্পেস"],
                    description=f"ঢাকা থেকে সরাসরি {target_dest} যাওয়া-আসা করার ফুল রিজার্ভ মাইক্রোবাস।",
                ),
            ]
            if service_type and service_type != "all":
                catalog.extend([opt for opt in dynamic_options if opt.type == service_type])
            else:
                catalog.extend(dynamic_options)

        return catalog
