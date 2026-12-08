"""
Feature 6 -- Currency & expenses.

* Amounts are integer minor units; conversion uses Decimal only, never float.
* ``MINOR_PER_UNIT`` maps each currency to its minor units per major unit.
* An expense stores the FX snapshot it was converted with, and
  ``amount_bdt_paisa`` is frozen at creation. Listing / summarising never
  revalues old expenses at the current rate.
* Splits: equal split gives the remainder paisa to the first member
  (members sorted, so the outcome is deterministic); percent splits must
  sum to exactly 100.
* Settlements: greedy minimal-transfer netting of per-member balances.
"""

import uuid
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.models.trip_expense import (
    CustomerExpenseSettlement,
    CustomerExpenseSplit,
    CustomerTripExpense,
    ExchangeRateSnapshot,
)

MINOR_PER_UNIT: Dict[str, int] = {
    "BDT": 100, "USD": 100, "EUR": 100, "GBP": 100, "INR": 100,
    "JPY": 1, "CNY": 100, "AED": 100, "SAR": 100, "THB": 100, "MYR": 100,
}
CATEGORIES = ("transport", "stay", "food", "activity", "other")


def minor_to_bdt_paisa(amount_minor: int, currency: str, rate_bdt_per_unit: Decimal) -> int:
    """Convert integer minor units to integer BDT paisa via Decimal."""
    minor_per_unit = MINOR_PER_UNIT.get(currency.upper())
    if minor_per_unit is None:
        raise BadRequestError(f"Unsupported currency '{currency}'.")
    major = Decimal(amount_minor) / Decimal(minor_per_unit)
    bdt = (major * rate_bdt_per_unit * Decimal(100)).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP
    )
    return int(bdt)


def split_minor(amount_minor: int, members: List[str], percents=None) -> List[int]:
    """Deterministic integer split; remainder goes to the first member."""
    n = len(members)
    if percents is None:
        base, remainder = divmod(amount_minor, n)
        shares = [base] * n
        shares[0] += remainder
        return shares
    if len(percents) != n or sum(percents) != 100:
        raise BadRequestError("Percent split must list one percent per member and sum to 100.")
    raw = [Decimal(amount_minor) * Decimal(p) / Decimal(100) for p in percents]
    shares = [int(r.to_integral_value(rounding=ROUND_HALF_UP)) for r in raw]
    diff = amount_minor - sum(shares)
    shares[0] += diff  # fix rounding drift deterministically
    return shares


def compute_settlements(balances_bdt_paisa: Dict[str, int]) -> List[Dict[str, object]]:
    """Greedy minimal transfers: debtors pay creditors, largest first."""
    debtors = sorted(
        ((m, -b) for m, b in balances_bdt_paisa.items() if b < 0),
        key=lambda x: -x[1],
    )
    creditors = sorted(
        ((m, b) for m, b in balances_bdt_paisa.items() if b > 0),
        key=lambda x: -x[1],
    )
    transfers: List[Dict[str, object]] = []
    i = j = 0
    debtors = [[m, amt] for m, amt in debtors]
    creditors = [[m, amt] for m, amt in creditors]
    while i < len(debtors) and j < len(creditors):
        amount = min(debtors[i][1], creditors[j][1])
        if amount > 0:
            transfers.append(
                {"from_member": debtors[i][0], "to_member": creditors[j][0],
                 "amount_bdt_paisa": amount}
            )
        debtors[i][1] -= amount
        creditors[j][1] -= amount
        if debtors[i][1] == 0:
            i += 1
        if creditors[j][1] == 0:
            j += 1
    return transfers


class CurrencyExpenseService:
    @staticmethod
    async def save_rate(
        db: AsyncSession, currency: str, rate: Decimal, source: str
    ) -> ExchangeRateSnapshot:
        snap = ExchangeRateSnapshot(
            currency=currency.upper(), rate_bdt_per_unit=rate, source=source,
            captured_at=datetime.now(timezone.utc),
        )
        db.add(snap)
        await db.commit()
        await db.refresh(snap)
        return snap

    @staticmethod
    async def latest_rate(db: AsyncSession, currency: str) -> Optional[ExchangeRateSnapshot]:
        if currency.upper() == "BDT":
            return ExchangeRateSnapshot(
                currency="BDT", rate_bdt_per_unit=Decimal("1"), source="base",
                captured_at=datetime.now(timezone.utc),
            )
        stmt = (
            select(ExchangeRateSnapshot)
            .where(ExchangeRateSnapshot.currency == currency.upper())
            .order_by(ExchangeRateSnapshot.captured_at.desc())
            .limit(1)
        )
        return (await db.execute(stmt)).scalars().first()

    @staticmethod
    async def create_expense(
        db: AsyncSession, user_id: uuid.UUID, trip_ref: str, category: str,
        amount_minor: int, currency: str, paid_by: str, note, spent_on,
    ) -> CustomerTripExpense:
        if category not in CATEGORIES:
            raise BadRequestError(f"Unknown category '{category}'.")
        currency = currency.upper()
        rate = await CurrencyExpenseService.latest_rate(db, currency)
        if rate is None:
            raise BadRequestError(
                f"No exchange-rate snapshot for {currency}; save a rate first."
            )
        amount_bdt = minor_to_bdt_paisa(amount_minor, currency, rate.rate_bdt_per_unit)
        expense = CustomerTripExpense(
            trip_ref=trip_ref, user_id=user_id, category=category,
            amount_minor=amount_minor, currency=currency,
            rate_snapshot_id=rate.id if rate.source != "base" else None,
            amount_bdt_paisa=amount_bdt, paid_by=paid_by, note=note, spent_on=spent_on,
        )
        db.add(expense)
        await db.commit()
        await db.refresh(expense)
        return expense

    @staticmethod
    async def trip_expenses(db: AsyncSession, trip_ref: str, user_id: uuid.UUID):
        stmt = (
            select(CustomerTripExpense)
            .where(CustomerTripExpense.trip_ref == trip_ref, CustomerTripExpense.user_id == user_id)
            .order_by(CustomerTripExpense.spent_on.asc())
        )
        return list((await db.execute(stmt)).scalars().all())

    @staticmethod
    async def get_expense(db: AsyncSession, expense_id: uuid.UUID, user_id: uuid.UUID) -> CustomerTripExpense:
        expense = (
            await db.execute(
                select(CustomerTripExpense).where(
                    CustomerTripExpense.id == expense_id, CustomerTripExpense.user_id == user_id
                )
            )
        ).scalar_one_or_none()
        if expense is None:
            raise NotFoundError("TripExpense", str(expense_id))
        return expense

    @staticmethod
    async def split_expense(
        db: AsyncSession, expense: CustomerTripExpense, members: List[str],
        mode: str, percents=None,
    ) -> List[CustomerExpenseSplit]:
        members = sorted(set(members))
        shares_minor = split_minor(expense.amount_minor, members,
                                   percents if mode == "percent" else None)
        rate = Decimal("1")
        if expense.rate_snapshot_id is not None:
            snap = (
                await db.execute(
                    select(ExchangeRateSnapshot).where(
                        ExchangeRateSnapshot.id == expense.rate_snapshot_id
                    )
                )
            ).scalar_one_or_none()
            if snap is not None:
                rate = snap.rate_bdt_per_unit
        rows: List[CustomerExpenseSplit] = []
        for member, share in zip(members, shares_minor):
            row = CustomerExpenseSplit(
                expense_id=expense.id, member=member, share_minor=share,
                share_bdt_paisa=minor_to_bdt_paisa(share, expense.currency, rate),
            )
            db.add(row)
            rows.append(row)
        await db.commit()
        return rows

    @staticmethod
    async def compute_and_store_settlements(
        db: AsyncSession, trip_ref: str, user_id: uuid.UUID
    ) -> List[CustomerExpenseSettlement]:
        expenses = await CurrencyExpenseService.trip_expenses(db, trip_ref, user_id)
        balances: Dict[str, int] = {}
        for expense in expenses:
            splits = (
                await db.execute(
                    select(CustomerExpenseSplit).where(CustomerExpenseSplit.expense_id == expense.id)
                )
            ).scalars().all()
            if splits:
                for split in splits:
                    balances[split.member] = balances.get(split.member, 0) - split.share_bdt_paisa
                balances[expense.paid_by] = (
                    balances.get(expense.paid_by, 0) + expense.amount_bdt_paisa
                )
            else:
                balances[expense.paid_by] = balances.get(expense.paid_by, 0)
        transfers = compute_settlements(balances)
        # Replace previous computation for this trip (idempotent recompute).
        old = (
            await db.execute(
                select(CustomerExpenseSettlement).where(CustomerExpenseSettlement.trip_ref == trip_ref)
            )
        ).scalars().all()
        for row in old:
            await db.delete(row)
        rows: List[CustomerExpenseSettlement] = []
        for transfer in transfers:
            row = CustomerExpenseSettlement(
                trip_ref=trip_ref,
                from_member=str(transfer["from_member"]),
                to_member=str(transfer["to_member"]),
                amount_bdt_paisa=int(transfer["amount_bdt_paisa"]),
                status="pending",
                computed_at=datetime.now(timezone.utc),
            )
            db.add(row)
            rows.append(row)
        await db.commit()
        return rows

    @staticmethod
    async def summary(db: AsyncSession, trip_ref: str, user_id: uuid.UUID) -> dict:
        expenses = await CurrencyExpenseService.trip_expenses(db, trip_ref, user_id)
        by_category: Dict[str, int] = {}
        members = set()
        for expense in expenses:
            by_category[expense.category] = (
                by_category.get(expense.category, 0) + expense.amount_bdt_paisa
            )
            members.add(expense.paid_by)
        settlements = await CurrencyExpenseService.compute_and_store_settlements(
            db, trip_ref, user_id
        )
        return {
            "trip_ref": trip_ref,
            "total_bdt_paisa": sum(e.amount_bdt_paisa for e in expenses),
            "by_category_bdt_paisa": by_category,
            "expense_count": len(expenses),
            "members": sorted(members),
            "settlements": settlements,
        }
