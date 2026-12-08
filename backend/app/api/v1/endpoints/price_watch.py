"""
Feature 1 endpoints -- price watch.

Builds on the existing ``/price-alerts`` CRUD (alerts are created there):
this module adds fare-snapshot ingest, the honest moving-average forecast,
on-demand deterministic evaluation (with cooldown / duplicate suppression),
and the evaluation trail.
"""

import uuid
from datetime import date
from typing import List
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.price_watch import PriceAlertEvaluation
from app.schemas.price_watch import (
    AlertEvaluationOut,
    EvaluateAlertIn,
    EvaluateAlertOut,
    FareSnapshotIn,
    FareSnapshotOut,
    PriceForecastOut,
)
from app.schemas.user import CurrentUser
from app.services.price_watch_service import PriceWatchService

router = APIRouter(tags=["Price Watch"])


@router.post("/price-watch/snapshots", response_model=FareSnapshotOut, status_code=201)
async def record_snapshot(
    payload: FareSnapshotIn,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FareSnapshotOut:
    snap = await PriceWatchService.record_snapshot(
        db, payload.route_key, payload.travel_date,
        payload.lowest_price_paisa, payload.source,
    )
    return FareSnapshotOut.model_validate(snap)


@router.get("/price-watch/forecast", response_model=PriceForecastOut)
async def get_forecast(
    route_key: str = Query(...),
    travel_date: date = Query(...),
    current_price_paisa: int = Query(..., gt=0),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PriceForecastOut:
    result = await PriceWatchService.forecast(db, route_key, travel_date, current_price_paisa)
    return PriceForecastOut(**result)


@router.post("/price-watch/alerts/{alert_id}/evaluate", response_model=EvaluateAlertOut)
async def evaluate_alert(
    alert_id: uuid.UUID,
    payload: EvaluateAlertIn,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EvaluateAlertOut:
    alert = await PriceWatchService.get_alert_or_404(db, alert_id, current_user.id)
    evaluation = await PriceWatchService.evaluate_alert(
        db, alert, payload.current_price_paisa, now=payload.now
    )
    queued = bool(evaluation.triggered and not evaluation.suppressed)
    message = (
        "সতর্কবার্তা পাঠানো হয়েছে।" if queued
        else "সতর্কবার্তা পাঠানো হয়নি (নিয়ম মেলেনি / cooldown / ডুপ্লিকেট / নীরব সময়)।"
        if evaluation.triggered
        else "দামের নিয়ম মেলেনি -- কোনো সতর্কবার্তা নেই।"
    )
    return EvaluateAlertOut(
        evaluation=AlertEvaluationOut.model_validate(evaluation),
        notification_queued=queued,
        message=message,
    )


@router.get("/price-watch/alerts/{alert_id}/evaluations", response_model=List[AlertEvaluationOut])
async def list_evaluations(
    alert_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[AlertEvaluationOut]:
    await PriceWatchService.get_alert_or_404(db, alert_id, current_user.id)
    stmt = (
        select(PriceAlertEvaluation)
        .where(PriceAlertEvaluation.alert_id == alert_id)
        .order_by(PriceAlertEvaluation.evaluated_at.desc())
        .limit(100)
    )
    rows = list((await db.execute(stmt)).scalars().all())
    return [AlertEvaluationOut.model_validate(r) for r in rows]
