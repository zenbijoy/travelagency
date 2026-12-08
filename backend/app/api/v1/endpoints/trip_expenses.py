"""Feature 6 endpoints -- currency & expenses (Decimal, frozen FX)."""

import uuid
from typing import List
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.schemas.trip_expense import (
    ExchangeRateIn,
    ExchangeRateOut,
    ExpenseCreate,
    ExpenseOut,
    SettlementOut,
    SplitIn,
    SplitOut,
    TripSummaryOut,
)
from app.schemas.user import CurrentUser
from app.services.currency_expense_service import CurrencyExpenseService

router = APIRouter(tags=["Trip Expenses"])


@router.post("/trip-expenses/rates", response_model=ExchangeRateOut,
             status_code=status.HTTP_201_CREATED)
async def save_rate(
    payload: ExchangeRateIn,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExchangeRateOut:
    snap = await CurrencyExpenseService.save_rate(
        db, payload.currency, payload.rate_bdt_per_unit, payload.source
    )
    return ExchangeRateOut.model_validate(snap)


@router.get("/trip-expenses/rates/latest", response_model=ExchangeRateOut)
async def latest_rate(
    currency: str = Query(...),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExchangeRateOut:
    rate = await CurrencyExpenseService.latest_rate(db, currency)
    if rate is None:
        from app.core.exceptions import NotFoundError
        raise NotFoundError("ExchangeRateSnapshot", currency)
    return ExchangeRateOut.model_validate(rate)


@router.post("/trip-expenses/expenses", response_model=ExpenseOut,
             status_code=status.HTTP_201_CREATED)
async def create_expense(
    payload: ExpenseCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExpenseOut:
    expense = await CurrencyExpenseService.create_expense(
        db, current_user.id, payload.trip_ref, payload.category,
        payload.amount_minor, payload.currency, payload.paid_by,
        payload.note, payload.spent_on,
    )
    return ExpenseOut.model_validate(expense)


@router.get("/trip-expenses/trips/{trip_ref}/expenses", response_model=List[ExpenseOut])
async def list_expenses(
    trip_ref: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[ExpenseOut]:
    rows = await CurrencyExpenseService.trip_expenses(db, trip_ref, current_user.id)
    return [ExpenseOut.model_validate(r) for r in rows]


@router.post("/trip-expenses/expenses/{expense_id}/split", response_model=List[SplitOut])
async def split_expense(
    expense_id: uuid.UUID,
    payload: SplitIn,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[SplitOut]:
    expense = await CurrencyExpenseService.get_expense(db, expense_id, current_user.id)
    rows = await CurrencyExpenseService.split_expense(
        db, expense, payload.members, payload.mode, payload.percents
    )
    return [
        SplitOut(expense_id=r.expense_id, member=r.member,
                 share_minor=r.share_minor, share_bdt_paisa=r.share_bdt_paisa)
        for r in rows
    ]


@router.get("/trip-expenses/trips/{trip_ref}/summary", response_model=TripSummaryOut)
async def trip_summary(
    trip_ref: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TripSummaryOut:
    result = await CurrencyExpenseService.summary(db, trip_ref, current_user.id)
    return TripSummaryOut(
        trip_ref=result["trip_ref"],
        total_bdt_paisa=result["total_bdt_paisa"],
        by_category_bdt_paisa=result["by_category_bdt_paisa"],
        expense_count=result["expense_count"],
        members=result["members"],
        settlements=[SettlementOut.model_validate(s) for s in result["settlements"]],
    )
