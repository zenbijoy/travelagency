"""
Versioned Commission Rules Engine & Financial Reporting Service.
Supports Global, Agency, Service, Destination, Seasonal, and Promotional rules
with priority resolution, min/max paisa bounds, version history snapshots, and reporting.
"""

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.models.agency import AgencyCommission, CommissionRule, CommissionRuleVersion
from app.models.booking import Booking
from app.models.ledger import Payout
from app.models.user import Agency
from app.services.ledger_service import LedgerService

RULE_SCOPES = ("global", "agency", "service", "destination", "seasonal", "promotional")
COMMISSION_MODES = ("percentage", "fixed")


def _rule_snapshot(rule: CommissionRule) -> Dict[str, Any]:
    return {
        "id": str(rule.id),
        "name": rule.name,
        "rule_scope": rule.rule_scope,
        "agency_id": str(rule.agency_id) if rule.agency_id else None,
        "service_type": rule.service_type,
        "destination": rule.destination,
        "season_tag": rule.season_tag,
        "promo_code": rule.promo_code,
        "commission_mode": rule.commission_mode,
        "percentage_rate": float(rule.percentage_rate or 0),
        "fixed_amount_paisa": int(rule.fixed_amount_paisa or 0),
        "min_commission_paisa": int(rule.min_commission_paisa or 0),
        "max_commission_paisa": int(rule.max_commission_paisa) if rule.max_commission_paisa is not None else None,
        "priority": int(rule.priority),
        "effective_from": rule.effective_from.isoformat() if rule.effective_from else None,
        "effective_until": rule.effective_until.isoformat() if rule.effective_until else None,
        "is_active": bool(rule.is_active),
        "version": int(rule.version),
        "notes": rule.notes,
    }


def serialize_commission_rule(rule: CommissionRule, agency_name: Optional[str] = None) -> Dict[str, Any]:
    data = _rule_snapshot(rule)
    data.update({
        "agency_name": agency_name,
        "fixed_amount_bdt": round((rule.fixed_amount_paisa or 0) / 100.0, 2),
        "min_commission_bdt": round((rule.min_commission_paisa or 0) / 100.0, 2),
        "max_commission_bdt": round(rule.max_commission_paisa / 100.0, 2) if rule.max_commission_paisa is not None else None,
        "created_at": rule.created_at.isoformat(),
        "updated_at": rule.updated_at.isoformat(),
    })
    return data


class CommissionService:
    @staticmethod
    async def list_rules(
        db: AsyncSession,
        *,
        scope: Optional[str] = None,
        service_type: Optional[str] = None,
        agency_id: Optional[uuid.UUID] = None,
        active_only: Optional[bool] = None,
    ) -> List[Dict[str, Any]]:
        stmt = select(CommissionRule).order_by(CommissionRule.priority.desc(), CommissionRule.updated_at.desc())
        if scope and scope != "all":
            stmt = stmt.where(CommissionRule.rule_scope == scope.lower())
        if service_type and service_type != "all":
            stmt = stmt.where(CommissionRule.service_type == service_type.lower())
        if agency_id:
            stmt = stmt.where(CommissionRule.agency_id == agency_id)
        if active_only is not None:
            stmt = stmt.where(CommissionRule.is_active.is_(active_only))

        rules = list((await db.execute(stmt)).scalars().all())
        agency_ids = {r.agency_id for r in rules if r.agency_id}
        agency_names: Dict[uuid.UUID, str] = {}
        if agency_ids:
            for a in (await db.execute(select(Agency).where(Agency.id.in_(list(agency_ids))))).scalars().all():
                agency_names[a.id] = a.name

        return [serialize_commission_rule(r, agency_names.get(r.agency_id) if r.agency_id else None) for r in rules]

    @staticmethod
    async def create_rule(
        db: AsyncSession,
        *,
        data: Dict[str, Any],
        actor_id: uuid.UUID,
    ) -> Dict[str, Any]:
        scope = str(data.get("rule_scope", "global")).lower()
        if scope not in RULE_SCOPES:
            raise BadRequestError(f"Invalid rule_scope '{scope}'. Allowed: {', '.join(RULE_SCOPES)}")
        mode = str(data.get("commission_mode", "percentage")).lower()
        if mode not in COMMISSION_MODES:
            raise BadRequestError(f"Invalid commission_mode '{mode}'. Allowed: {', '.join(COMMISSION_MODES)}")

        agency_id = data.get("agency_id")
        agency_name = None
        if agency_id:
            agency = (await db.execute(select(Agency).where(Agency.id == agency_id))).scalar_one_or_none()
            if not agency:
                raise NotFoundError("Agency", agency_id)
            agency_name = agency.name

        min_p = int(data.get("min_commission_paisa") or 0)
        max_p = data.get("max_commission_paisa")
        if max_p is not None and int(max_p) < min_p:
            raise BadRequestError("max_commission_paisa cannot be less than min_commission_paisa")

        rule = CommissionRule(
            id=uuid.uuid4(),
            name=data["name"],
            rule_scope=scope,
            agency_id=agency_id,
            service_type=data.get("service_type").lower() if data.get("service_type") else None,
            destination=data.get("destination"),
            season_tag=data.get("season_tag"),
            promo_code=data.get("promo_code").upper() if data.get("promo_code") else None,
            commission_mode=mode,
            percentage_rate=float(data.get("percentage_rate", 5.0)),
            fixed_amount_paisa=int(data.get("fixed_amount_paisa") or 0),
            min_commission_paisa=min_p,
            max_commission_paisa=int(max_p) if max_p is not None else None,
            priority=int(data.get("priority", 100)),
            effective_from=data.get("effective_from"),
            effective_until=data.get("effective_until"),
            is_active=bool(data.get("is_active", True)),
            version=1,
            notes=data.get("notes"),
            created_by=actor_id,
            updated_by=actor_id,
        )
        db.add(rule)
        await db.flush()

        db.add(
            CommissionRuleVersion(
                id=uuid.uuid4(),
                rule_id=rule.id,
                version=1,
                snapshot=_rule_snapshot(rule),
                change_reason=data.get("change_reason") or "Initial rule version created",
                changed_by=actor_id,
            )
        )
        await db.flush()
        return serialize_commission_rule(rule, agency_name)

    @staticmethod
    async def update_rule(
        db: AsyncSession,
        *,
        rule_id: uuid.UUID,
        data: Dict[str, Any],
        actor_id: uuid.UUID,
    ) -> Dict[str, Any]:
        rule = (await db.execute(select(CommissionRule).where(CommissionRule.id == rule_id))).scalar_one_or_none()
        if not rule:
            raise NotFoundError("CommissionRule", rule_id)

        updatable = [
            "name", "rule_scope", "agency_id", "service_type", "destination",
            "season_tag", "promo_code", "commission_mode", "percentage_rate",
            "fixed_amount_paisa", "min_commission_paisa", "max_commission_paisa",
            "priority", "effective_from", "effective_until", "is_active", "notes",
        ]
        for field in updatable:
            if field in data and data[field] is not None:
                val = data[field]
                if field == "rule_scope":
                    val = str(val).lower()
                    if val not in RULE_SCOPES:
                        raise BadRequestError(f"Invalid rule_scope '{val}'")
                elif field == "commission_mode":
                    val = str(val).lower()
                    if val not in COMMISSION_MODES:
                        raise BadRequestError(f"Invalid commission_mode '{val}'")
                elif field == "service_type":
                    val = str(val).lower()
                elif field == "promo_code":
                    val = str(val).upper()
                setattr(rule, field, val)

        if rule.max_commission_paisa is not None and rule.max_commission_paisa < rule.min_commission_paisa:
            raise BadRequestError("max_commission_paisa cannot be less than min_commission_paisa")

        rule.version = (rule.version or 1) + 1
        rule.updated_by = actor_id
        await db.flush()

        db.add(
            CommissionRuleVersion(
                id=uuid.uuid4(),
                rule_id=rule.id,
                version=rule.version,
                snapshot=_rule_snapshot(rule),
                change_reason=data.get("change_reason") or f"Updated to version {rule.version}",
                changed_by=actor_id,
            )
        )
        await db.flush()

        agency_name = None
        if rule.agency_id:
            ag = (await db.execute(select(Agency).where(Agency.id == rule.agency_id))).scalar_one_or_none()
            agency_name = ag.name if ag else None
        return serialize_commission_rule(rule, agency_name)

    @staticmethod
    async def get_rule_versions(db: AsyncSession, rule_id: uuid.UUID) -> List[Dict[str, Any]]:
        rule = (
            await db.execute(
                select(CommissionRule)
                .options(selectinload(CommissionRule.versions))
                .where(CommissionRule.id == rule_id)
            )
        ).scalar_one_or_none()
        if not rule:
            raise NotFoundError("CommissionRule", rule_id)
        return [
            {
                "id": str(v.id),
                "rule_id": str(v.rule_id),
                "version": v.version,
                "snapshot": v.snapshot,
                "change_reason": v.change_reason,
                "changed_by": str(v.changed_by) if v.changed_by else None,
                "created_at": v.created_at.isoformat(),
            }
            for v in rule.versions
        ]

    @staticmethod
    async def resolve_commission_paisa(
        db: AsyncSession,
        *,
        base_amount_paisa: int,
        service_type: str,
        agency_id: Optional[uuid.UUID] = None,
        destination: Optional[str] = None,
        season_tag: Optional[str] = None,
        promo_code: Optional[str] = None,
        at_time: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Resolve highest-priority active commission rule and compute exact integer-paisa commission."""
        now = at_time or datetime.now(timezone.utc)
        svc = service_type.strip().lower()
        dest_l = destination.strip().lower() if destination else None
        season_l = season_tag.strip().lower() if season_tag else None
        promo_u = promo_code.strip().upper() if promo_code else None

        rules = list(
            (
                await db.execute(
                    select(CommissionRule)
                    .where(CommissionRule.is_active.is_(True))
                    .order_by(CommissionRule.priority.desc(), CommissionRule.version.desc())
                )
            )
            .scalars()
            .all()
        )

        matched: Optional[CommissionRule] = None
        for r in rules:
            eff_from = r.effective_from.replace(tzinfo=timezone.utc) if r.effective_from and r.effective_from.tzinfo is None else r.effective_from
            eff_until = r.effective_until.replace(tzinfo=timezone.utc) if r.effective_until and r.effective_until.tzinfo is None else r.effective_until
            if eff_from and now < eff_from:
                continue
            if eff_until and now > eff_until:
                continue
            if r.agency_id and r.agency_id != agency_id:
                continue
            if r.service_type and r.service_type.lower() != svc:
                continue
            if r.destination and (not dest_l or r.destination.lower() not in dest_l):
                continue
            if r.season_tag and (not season_l or r.season_tag.lower() != season_l):
                continue
            if r.promo_code and (not promo_u or r.promo_code.upper() != promo_u):
                continue
            matched = r
            break

        if matched:
            if matched.commission_mode == "fixed":
                raw_paisa = int(matched.fixed_amount_paisa or 0)
            else:
                rate = Decimal(str(matched.percentage_rate or 0)) / Decimal("100")
                raw_paisa = int((Decimal(base_amount_paisa) * rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

            bounded = max(int(matched.min_commission_paisa or 0), raw_paisa)
            if matched.max_commission_paisa is not None:
                bounded = min(int(matched.max_commission_paisa), bounded)

            return {
                "commission_paisa": bounded,
                "commission_bdt": round(bounded / 100.0, 2),
                "applied_rule_id": str(matched.id),
                "applied_rule_name": matched.name,
                "applied_rule_version": matched.version,
                "rule_scope": matched.rule_scope,
                "commission_mode": matched.commission_mode,
                "effective_rate": float(matched.percentage_rate or 0),
            }

        # Fallback to agency profile commission_rate or platform default
        fallback_pct = settings.AGENCY_COMMISSION_PERCENTAGE
        if agency_id:
            ag = (await db.execute(select(Agency).where(Agency.id == agency_id))).scalar_one_or_none()
            if ag and isinstance(ag.settings, dict) and ag.settings.get("commission_rate") is not None:
                fallback_pct = float(ag.settings["commission_rate"])

        raw_paisa = int(
            (Decimal(base_amount_paisa) * (Decimal(str(fallback_pct)) / Decimal("100"))).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
        )
        return {
            "commission_paisa": raw_paisa,
            "commission_bdt": round(raw_paisa / 100.0, 2),
            "applied_rule_id": None,
            "applied_rule_name": "Default Platform/Agency Rate",
            "applied_rule_version": 1,
            "rule_scope": "default",
            "commission_mode": "percentage",
            "effective_rate": fallback_pct,
        }

    @staticmethod
    async def get_commission_reports(
        db: AsyncSession,
        *,
        agency_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        comm_stmt = select(AgencyCommission)
        if agency_id:
            comm_stmt = comm_stmt.where(AgencyCommission.agency_id == agency_id)
        commissions = list((await db.execute(comm_stmt)).scalars().all())

        agencies = list((await db.execute(select(Agency))).scalars().all())
        agencies_map = {a.id: a for a in agencies}

        booking_ids = list({c.booking_id for c in commissions})
        bookings_map: Dict[uuid.UUID, Booking] = {}
        if booking_ids:
            for b in (await db.execute(select(Booking).where(Booking.id.in_(booking_ids)))).scalars().all():
                bookings_map[b.id] = b

        total_earned = sum(float(c.amount or 0) for c in commissions if c.status in ("credited", "paid_out"))
        pending_amt = sum(float(c.amount or 0) for c in commissions if c.status == "pending")
        paid_amt = sum(float(c.amount or 0) for c in commissions if c.status == "paid_out")
        reversed_amt = sum(float(c.amount or 0) for c in commissions if c.status == "reversed")
        available_amt = sum(float(c.amount or 0) for c in commissions if c.status == "credited")

        # Supplement ledger payouts if commissions table is sparse
        payouts_stmt = select(Payout)
        if agency_id:
            payouts_stmt = payouts_stmt.where(Payout.agency_id == agency_id)
        payouts = list((await db.execute(payouts_stmt)).scalars().all())
        ledger_paid_bdt = sum((p.amount_paisa or 0) / 100.0 for p in payouts if p.status == "paid")

        by_agency_acc: Dict[str, Dict[str, Any]] = {}
        by_service_acc: Dict[str, Dict[str, Any]] = {}
        by_month_acc: Dict[str, Dict[str, Any]] = {}

        for c in commissions:
            aid = str(c.agency_id)
            ag = agencies_map.get(c.agency_id)
            bk = bookings_map.get(c.booking_id)
            svc = (bk.product_type if bk else "unknown").lower()
            month_key = c.created_at.strftime("%Y-%m")
            amt = float(c.amount or 0)

            ag_entry = by_agency_acc.setdefault(
                aid,
                {
                    "agency_id": aid,
                    "agency_name": ag.name if ag else "Unknown Agency",
                    "total_commission_bdt": 0.0,
                    "credited_bdt": 0.0,
                    "paid_out_bdt": 0.0,
                    "pending_bdt": 0.0,
                    "reversed_bdt": 0.0,
                    "bookings_count": 0,
                },
            )
            ag_entry["bookings_count"] += 1
            if c.status in ("credited", "paid_out"):
                ag_entry["total_commission_bdt"] += amt
            if c.status == "credited":
                ag_entry["credited_bdt"] += amt
            elif c.status == "paid_out":
                ag_entry["paid_out_bdt"] += amt
            elif c.status == "pending":
                ag_entry["pending_bdt"] += amt
            elif c.status == "reversed":
                ag_entry["reversed_bdt"] += amt

            svc_entry = by_service_acc.setdefault(
                svc, {"service_type": svc, "total_commission_bdt": 0.0, "count": 0}
            )
            svc_entry["count"] += 1
            if c.status != "reversed":
                svc_entry["total_commission_bdt"] += amt

            m_entry = by_month_acc.setdefault(
                month_key, {"month": month_key, "total_commission_bdt": 0.0, "paid_bdt": 0.0, "count": 0}
            )
            m_entry["count"] += 1
            if c.status != "reversed":
                m_entry["total_commission_bdt"] += amt
            if c.status == "paid_out":
                m_entry["paid_bdt"] += amt

        # Also include ledger balances for verified agencies
        ledger_available_total = 0.0
        for ag in agencies:
            if agency_id and ag.id != agency_id:
                continue
            bal = await LedgerService.get_agency_balances(db, ag.id)
            avail_bdt = bal.get("available_paisa", 0) / 100.0
            pending_bdt_bal = bal.get("pending_paisa", 0) / 100.0
            paid_bdt_bal = bal.get("paid_paisa", 0) / 100.0
            ledger_available_total += avail_bdt
            aid = str(ag.id)
            if aid not in by_agency_acc and (bal.get("available_paisa", 0) > 0 or bal.get("pending_paisa", 0) > 0):
                by_agency_acc[aid] = {
                    "agency_id": aid,
                    "agency_name": ag.name,
                    "total_commission_bdt": round(avail_bdt + paid_bdt_bal, 2),
                    "credited_bdt": round(avail_bdt, 2),
                    "paid_out_bdt": round(paid_bdt_bal, 2),
                    "pending_bdt": round(pending_bdt_bal, 2),
                    "reversed_bdt": 0.0,
                    "bookings_count": 0,
                }

        return {
            "summary": {
                "total_earned_bdt": round(total_earned, 2),
                "available_bdt": round(max(available_amt, ledger_available_total), 2),
                "pending_bdt": round(pending_amt, 2),
                "paid_bdt": round(max(paid_amt, ledger_paid_bdt), 2),
                "reversed_bdt": round(reversed_amt, 2),
                "total_records": len(commissions),
            },
            "by_agency": sorted(by_agency_acc.values(), key=lambda x: x["total_commission_bdt"], reverse=True),
            "by_service": sorted(by_service_acc.values(), key=lambda x: x["total_commission_bdt"], reverse=True),
            "by_month": sorted(by_month_acc.values(), key=lambda x: x["month"]),
        }
