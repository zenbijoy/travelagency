"""
Enterprise Fraud Detection & 0-100 Risk Scoring Engine.
Evaluates Booking Risk, Payment Risk, and Account/Agency Risk across
`fraud_detection_logs`, `suspicious_activities`, `fraud_rules`, and `fraud_cases`.

Automatic Rule:
High-risk (score >= 50: High/Critical) bookings are NEVER auto-cancelled;
they are routed to `on_hold` / `manual_review` state and queued in `fraud_cases`.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin_ops import RefundRequestRecord
from app.models.agency import AgencyCommission
from app.models.booking import Booking, BookingEvent, BookingPassenger
from app.models.fraud import FraudCase, FraudDetectionLog, FraudRule, SuspiciousActivity
from app.models.payment import Payment
from app.models.user import Agency, UserProfile

logger = logging.getLogger(__name__)


DEFAULT_FRAUD_RULES: List[Dict[str, Any]] = [
    {
        "code": "BOOKING_RAPID_VELOCITY",
        "name": "Rapid Bookings from Same Account/Device",
        "category": "booking",
        "description": "Triggers when an account or device submits >= 3 bookings within 15 minutes.",
        "condition_config": {"max_bookings_in_window": 3, "window_minutes": 15},
        "weight": 20.0,
        "severity": "high",
        "action_on_trigger": "on_hold",
    },
    {
        "code": "BOOKING_DUPLICATE_PASSENGER",
        "name": "Duplicate Passenger Identity Across Bookings",
        "category": "booking",
        "description": "Triggers when the same passport or passenger name+phone appears across concurrent bookings.",
        "condition_config": {"lookback_hours": 24, "min_duplicate_count": 2},
        "weight": 15.0,
        "severity": "medium",
        "action_on_trigger": "manual_review",
    },
    {
        "code": "BOOKING_UNUSUAL_AMOUNT",
        "name": "Unusually High Booking Value",
        "category": "booking",
        "description": "Triggers when booking amount exceeds 250,000 BDT or 3x user historical average.",
        "condition_config": {"high_amount_bdt": 250000.0, "avg_multiplier": 3.0},
        "weight": 15.0,
        "severity": "high",
        "action_on_trigger": "on_hold",
    },
    {
        "code": "PAYMENT_FAILED_ATTEMPTS",
        "name": "Multiple Failed Card / Gateway Attempts",
        "category": "payment",
        "description": "Triggers when user has >= 3 failed payment attempts within 30 minutes.",
        "condition_config": {"max_failed_attempts": 3, "window_minutes": 30},
        "weight": 20.0,
        "severity": "high",
        "action_on_trigger": "on_hold",
    },
    {
        "code": "PAYMENT_BILLING_MISMATCH",
        "name": "Mismatched Billing Email / Phone",
        "category": "payment",
        "description": "Triggers when payment contact differs significantly from verified account/passenger profile.",
        "condition_config": {"check_email": True, "check_phone": True},
        "weight": 12.0,
        "severity": "medium",
        "action_on_trigger": "manual_review",
    },
    {
        "code": "PAYMENT_REFUND_CHARGEBACK",
        "name": "Suspicious Refund Velocity / Chargeback History",
        "category": "payment",
        "description": "Triggers on >= 2 recent refund requests or prior chargeback/dispute flag.",
        "condition_config": {"max_refunds_30d": 2},
        "weight": 18.0,
        "severity": "critical",
        "action_on_trigger": "on_hold",
    },
    {
        "code": "ACCOUNT_ATO_BOT_SIGNALS",
        "name": "Account Takeover / Bot Registration Velocity",
        "category": "account",
        "description": "Triggers on brand-new (<24h) unverified account high-value orders or bot signatures.",
        "condition_config": {"new_account_hours": 24, "min_amount_bdt": 50000.0},
        "weight": 15.0,
        "severity": "high",
        "action_on_trigger": "manual_review",
    },
    {
        "code": "ACCOUNT_SUSPICIOUS_IP_GEO",
        "name": "Suspicious IP / Proxy / Impossible Travel",
        "category": "account",
        "description": "Triggers on proxy/VPN/flagged IP or impossible geolocation jump.",
        "condition_config": {"flagged_prefixes": ["185.220.", "45.155.", "198.98."]},
        "weight": 15.0,
        "severity": "high",
        "action_on_trigger": "on_hold",
    },
    {
        "code": "AGENCY_COMMISSION_MANIPULATION",
        "name": "Agency Commission / Price Manipulation",
        "category": "agency",
        "description": "Triggers when agency discount/commission rate anomaly or self-referral loop is detected.",
        "condition_config": {"max_commission_pct": 25.0, "max_discount_ratio": 0.45},
        "weight": 20.0,
        "severity": "critical",
        "action_on_trigger": "on_hold",
    },
]


def classify_risk_level(score: float) -> str:
    if score >= 75.0:
        return "critical"
    if score >= 50.0:
        return "high"
    if score >= 25.0:
        return "medium"
    return "low"


def risk_grade_from_score(score: float) -> str:
    if score < 15.0:
        return "GRADE A"
    if score < 30.0:
        return "GRADE B"
    if score < 50.0:
        return "GRADE C"
    if score < 75.0:
        return "GRADE D"
    return "GRADE F"


@dataclass
class FraudEvaluationResult:
    score: float
    risk_level: str
    grade: str
    booking_risk_score: float
    payment_risk_score: float
    account_agency_risk_score: float
    indicators: List[Dict[str, Any]] = field(default_factory=list)
    triggered_rule_codes: List[str] = field(default_factory=list)
    action_taken: str = "allow"
    placed_on_hold: bool = False
    case_id: Optional[uuid.UUID] = None
    case_number: Optional[str] = None
    log_id: Optional[uuid.UUID] = None


class FraudEngine:
    """0-100 Multi-Domain Risk Scoring & Automated Hold Engine."""

    @staticmethod
    async def ensure_default_rules(db: AsyncSession) -> List[FraudRule]:
        existing = (await db.execute(select(FraudRule))).scalars().all()
        if existing:
            return list(existing)
        created: List[FraudRule] = []
        for item in DEFAULT_FRAUD_RULES:
            rule = FraudRule(**item, is_active=True)
            db.add(rule)
            created.append(rule)
        await db.flush()
        return created

    @classmethod
    async def evaluate_signals(
        cls,
        db: AsyncSession,
        *,
        entity_type: str,
        entity_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
        booking_id: Optional[uuid.UUID] = None,
        payment_id: Optional[uuid.UUID] = None,
        agency_id: Optional[uuid.UUID] = None,
        amount_bdt: float = 0.0,
        discount_bdt: float = 0.0,
        ip_address: Optional[str] = None,
        device_fingerprint: Optional[str] = None,
        user_agent: Optional[str] = None,
        billing_email: Optional[str] = None,
        billing_phone: Optional[str] = None,
        passengers: Optional[List[Dict[str, Any]]] = None,
        extra_signals: Optional[Dict[str, Any]] = None,
        persist_records: bool = True,
    ) -> FraudEvaluationResult:
        rules = await cls.ensure_default_rules(db)
        active_rules = {r.code: r for r in rules if r.is_active}
        now = datetime.now(timezone.utc)
        signals = dict(extra_signals or {})

        booking_risk = 0.0
        payment_risk = 0.0
        account_agency_risk = 0.0
        indicators: List[Dict[str, Any]] = []
        triggered_codes: List[str] = []

        def _trigger(code: str, category: str, reason: str, evidence: Dict[str, Any]) -> None:
            nonlocal booking_risk, payment_risk, account_agency_risk
            rule = active_rules.get(code)
            if not rule:
                return
            w = float(rule.weight)
            triggered_codes.append(code)
            indicators.append(
                {
                    "code": code,
                    "name": rule.name,
                    "category": category,
                    "severity": rule.severity,
                    "weight": w,
                    "reason": reason,
                    "evidence": evidence,
                }
            )
            if category == "booking":
                booking_risk += w
            elif category == "payment":
                payment_risk += w
            else:
                account_agency_risk += w

        # ------------------------------------------------------------------
        # 1. BOOKING RISK
        # ------------------------------------------------------------------
        if "BOOKING_RAPID_VELOCITY" in active_rules and user_id:
            cfg = active_rules["BOOKING_RAPID_VELOCITY"].condition_config or {}
            win_mins = int(cfg.get("window_minutes", 15))
            max_cnt = int(cfg.get("max_bookings_in_window", 3))
            since = now - timedelta(minutes=win_mins)
            recent_count = (
                await db.execute(
                    select(func.count(Booking.id)).where(
                        Booking.user_id == user_id,
                        Booking.created_at >= since,
                    )
                )
            ).scalar() or 0
            if device_fingerprint:
                dev_count = (
                    await db.execute(
                        select(func.count(FraudDetectionLog.id)).where(
                            FraudDetectionLog.device_fingerprint == device_fingerprint,
                            FraudDetectionLog.created_at >= since,
                        )
                    )
                ).scalar() or 0
                recent_count = max(int(recent_count), int(dev_count))
            if int(recent_count) >= max_cnt:
                _trigger(
                    "BOOKING_RAPID_VELOCITY",
                    "booking",
                    f"{recent_count} bookings submitted within {win_mins}m window",
                    {"recent_bookings": int(recent_count), "window_minutes": win_mins},
                )

        if "BOOKING_DUPLICATE_PASSENGER" in active_rules:
            cfg = active_rules["BOOKING_DUPLICATE_PASSENGER"].condition_config or {}
            lookback_h = int(cfg.get("lookback_hours", 24))
            since_p = now - timedelta(hours=lookback_h)
            passports = [
                str(p.get("passport_number")).strip().upper()
                for p in (passengers or [])
                if p.get("passport_number")
            ]
            dup_found = bool(signals.get("duplicate_passenger"))
            dup_count = 0
            if passports:
                dup_count = (
                    await db.execute(
                        select(func.count(BookingPassenger.id)).where(
                            BookingPassenger.passport_number.in_(passports),
                            BookingPassenger.created_at >= since_p,
                        )
                    )
                ).scalar() or 0
                if int(dup_count) >= int(cfg.get("min_duplicate_count", 2)):
                    dup_found = True
            if dup_found:
                _trigger(
                    "BOOKING_DUPLICATE_PASSENGER",
                    "booking",
                    "Duplicate passenger passport/identity detected across concurrent bookings",
                    {"passports": passports, "duplicate_matches": int(dup_count)},
                )

        if "BOOKING_UNUSUAL_AMOUNT" in active_rules and amount_bdt > 0:
            cfg = active_rules["BOOKING_UNUSUAL_AMOUNT"].condition_config or {}
            high_amt = float(cfg.get("high_amount_bdt", 250000.0))
            mult = float(cfg.get("avg_multiplier", 3.0))
            hist_avg = None
            if user_id:
                hist_avg = (
                    await db.execute(
                        select(func.avg(Booking.final_price)).where(
                            Booking.user_id == user_id,
                            Booking.status != "cancelled",
                        )
                    )
                ).scalar()
            is_unusual = amount_bdt >= high_amt or (
                hist_avg is not None and float(hist_avg) > 0 and amount_bdt >= float(hist_avg) * mult
            )
            if is_unusual:
                _trigger(
                    "BOOKING_UNUSUAL_AMOUNT",
                    "booking",
                    f"Booking amount BDT {amount_bdt:,.2f} exceeds anomaly threshold",
                    {
                        "amount_bdt": amount_bdt,
                        "user_avg_bdt": round(float(hist_avg), 2) if hist_avg else None,
                        "threshold_bdt": high_amt,
                    },
                )

        # ------------------------------------------------------------------
        # 2. PAYMENT RISK
        # ------------------------------------------------------------------
        if "PAYMENT_FAILED_ATTEMPTS" in active_rules and user_id:
            cfg = active_rules["PAYMENT_FAILED_ATTEMPTS"].condition_config or {}
            win_mins = int(cfg.get("window_minutes", 30))
            max_fails = int(cfg.get("max_failed_attempts", 3))
            since_pay = now - timedelta(minutes=win_mins)
            fail_count = (
                await db.execute(
                    select(func.count(Payment.id)).where(
                        Payment.user_id == user_id,
                        Payment.status == "failed",
                        Payment.created_at >= since_pay,
                    )
                )
            ).scalar() or 0
            fail_count = max(int(fail_count), int(signals.get("failed_payment_attempts", 0)))
            if fail_count >= max_fails:
                _trigger(
                    "PAYMENT_FAILED_ATTEMPTS",
                    "payment",
                    f"{fail_count} failed card/gateway attempts within {win_mins}m",
                    {"failed_attempts": fail_count, "window_minutes": win_mins},
                )

        profile = None
        if user_id:
            profile = (await db.execute(select(UserProfile).where(UserProfile.id == user_id))).scalar_one_or_none()

        if "PAYMENT_BILLING_MISMATCH" in active_rules:
            email_mismatch = (
                bool(billing_email and profile and profile.email)
                and billing_email.strip().lower() != (profile.email or "").strip().lower()
            )
            phone_mismatch = (
                bool(billing_phone and profile and profile.phone)
                and billing_phone.strip()[-8:] != (profile.phone or "").strip()[-8:]
            )
            if email_mismatch or phone_mismatch or bool(signals.get("billing_mismatch")):
                _trigger(
                    "PAYMENT_BILLING_MISMATCH",
                    "payment",
                    "Billing email/phone mismatches registered account profile",
                    {"email_mismatch": email_mismatch, "phone_mismatch": phone_mismatch},
                )

        if "PAYMENT_REFUND_CHARGEBACK" in active_rules and user_id:
            cfg = active_rules["PAYMENT_REFUND_CHARGEBACK"].condition_config or {}
            max_ref = int(cfg.get("max_refunds_30d", 2))
            since_ref = now - timedelta(days=30)
            ref_count = (
                await db.execute(
                    select(func.count(RefundRequestRecord.id)).where(
                        RefundRequestRecord.user_id == user_id,
                        RefundRequestRecord.created_at >= since_ref,
                    )
                )
            ).scalar() or 0
            if int(ref_count) >= max_ref or bool(signals.get("chargeback_history")):
                _trigger(
                    "PAYMENT_REFUND_CHARGEBACK",
                    "payment",
                    "Elevated refund velocity or prior chargeback flag on account",
                    {"refunds_30d": int(ref_count), "chargeback_history": bool(signals.get("chargeback_history"))},
                )

        # ------------------------------------------------------------------
        # 3. ACCOUNT & AGENCY RISK
        # ------------------------------------------------------------------
        if "ACCOUNT_ATO_BOT_SIGNALS" in active_rules:
            cfg = active_rules["ACCOUNT_ATO_BOT_SIGNALS"].condition_config or {}
            new_hours = int(cfg.get("new_account_hours", 24))
            min_amt = float(cfg.get("min_amount_bdt", 50000.0))
            is_new_high_val = False
            if profile and profile.created_at:
                cr = profile.created_at if profile.created_at.tzinfo else profile.created_at.replace(tzinfo=timezone.utc)
                if (now - cr) <= timedelta(hours=new_hours) and amount_bdt >= min_amt and not profile.is_verified:
                    is_new_high_val = True
            ua_lower = (user_agent or "").lower()
            bot_ua = any(tok in ua_lower for tok in ("headless", "selenium", "puppeteer", "python-requests", "curl"))
            if is_new_high_val or bot_ua or bool(signals.get("ato_suspected")):
                _trigger(
                    "ACCOUNT_ATO_BOT_SIGNALS",
                    "account",
                    "ATO or automated bot registration risk indicator detected",
                    {"new_account_high_value": is_new_high_val, "bot_user_agent": bot_ua},
                )

        if "ACCOUNT_SUSPICIOUS_IP_GEO" in active_rules:
            cfg = active_rules["ACCOUNT_SUSPICIOUS_IP_GEO"].condition_config or {}
            flagged_prefixes = cfg.get("flagged_prefixes", ["185.220.", "45.155.", "198.98."])
            ip_flagged = bool(ip_address and any(ip_address.startswith(pref) for pref in flagged_prefixes))
            if ip_flagged or bool(signals.get("suspicious_ip")) or bool(signals.get("geo_mismatch")):
                _trigger(
                    "ACCOUNT_SUSPICIOUS_IP_GEO",
                    "account",
                    f"Suspicious IP/geolocation anomaly ({ip_address or 'geo-mismatch'})",
                    {"ip_address": ip_address, "geo_mismatch": bool(signals.get("geo_mismatch"))},
                )

        if "AGENCY_COMMISSION_MANIPULATION" in active_rules:
            cfg = active_rules["AGENCY_COMMISSION_MANIPULATION"].condition_config or {}
            max_comm_pct = float(cfg.get("max_commission_pct", 25.0))
            max_disc_ratio = float(cfg.get("max_discount_ratio", 0.45))
            comm_anomaly = False
            self_booking = False
            if agency_id:
                agency = (await db.execute(select(Agency).where(Agency.id == agency_id))).scalar_one_or_none()
                if agency and user_id and agency.owner_user_id == user_id:
                    self_booking = True
                high_comm = (
                    await db.execute(
                        select(func.count(AgencyCommission.id)).where(
                            AgencyCommission.agency_id == agency_id,
                            AgencyCommission.commission_rate > max_comm_pct,
                        )
                    )
                ).scalar() or 0
                if int(high_comm) > 0:
                    comm_anomaly = True
            discount_anomaly = amount_bdt > 0 and (discount_bdt / max(amount_bdt + discount_bdt, 1.0)) >= max_disc_ratio
            if comm_anomaly or self_booking or discount_anomaly or bool(signals.get("commission_manipulation")):
                _trigger(
                    "AGENCY_COMMISSION_MANIPULATION",
                    "agency",
                    "Agency commission override, self-booking loop, or abnormal discount manipulation",
                    {
                        "self_booking": self_booking,
                        "commission_anomaly": comm_anomaly,
                        "discount_anomaly": discount_anomaly,
                    },
                )

        # Normalize & clamp 0-100
        total_score = round(min(100.0, max(0.0, booking_risk + payment_risk + account_agency_risk)), 2)
        risk_level = classify_risk_level(total_score)
        grade = risk_grade_from_score(total_score)
        is_high_risk = total_score >= 50.0  # High or Critical
        action_taken = "manual_review_on_hold" if is_high_risk else ("monitor" if total_score >= 25.0 else "allow")

        case_id: Optional[uuid.UUID] = None
        case_number: Optional[str] = None
        log_id: Optional[uuid.UUID] = None

        if persist_records:
            log = FraudDetectionLog(
                entity_type=entity_type,
                entity_id=entity_id,
                user_id=user_id,
                booking_id=booking_id,
                payment_id=payment_id,
                agency_id=agency_id,
                fraud_score=total_score,
                risk_level=risk_level,
                booking_risk_score=round(min(100.0, booking_risk), 2),
                payment_risk_score=round(min(100.0, payment_risk), 2),
                account_agency_risk_score=round(min(100.0, account_agency_risk), 2),
                fraud_indicators={"triggered_rules": triggered_codes, "details": indicators},
                is_flagged=total_score >= 25.0,
                action_taken=action_taken,
                ip_address=ip_address,
                device_fingerprint=device_fingerprint,
            )
            db.add(log)
            await db.flush()
            log_id = log.id

            if total_score >= 25.0:
                db.add(
                    SuspiciousActivity(
                        activity_type=f"{entity_type}_risk_alert",
                        user_id=user_id,
                        agency_id=agency_id,
                        entity_type=entity_type,
                        entity_id=entity_id,
                        description="; ".join(i["reason"] for i in indicators) or f"Elevated risk score {total_score}",
                        ip_address=ip_address,
                        device_id=device_fingerprint,
                        severity=risk_level,
                        risk_score=total_score,
                        indicators=triggered_codes,
                        is_investigated=False,
                    )
                )

            if is_high_risk:
                case_num = f"FRD-{now.strftime('%y%m%d')}-{uuid.uuid4().hex[:5].upper()}"
                case = FraudCase(
                    case_number=case_num,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    user_id=user_id,
                    booking_id=booking_id,
                    payment_id=payment_id,
                    agency_id=agency_id,
                    risk_score=total_score,
                    risk_level=risk_level,
                    status="on_hold",
                    summary="; ".join(i["name"] for i in indicators) or "High-risk transaction routed to manual review",
                    score_breakdown={
                        "total_score": total_score,
                        "risk_level": risk_level,
                        "booking_risk": round(booking_risk, 2),
                        "payment_risk": round(payment_risk, 2),
                        "account_agency_risk": round(account_agency_risk, 2),
                        "triggered_rules": indicators,
                    },
                )
                db.add(case)
                await db.flush()
                case_id = case.id
                case_number = case.case_number

        return FraudEvaluationResult(
            score=total_score,
            risk_level=risk_level,
            grade=grade,
            booking_risk_score=round(booking_risk, 2),
            payment_risk_score=round(payment_risk, 2),
            account_agency_risk_score=round(account_agency_risk, 2),
            indicators=indicators,
            triggered_rule_codes=triggered_codes,
            action_taken=action_taken,
            placed_on_hold=is_high_risk,
            case_id=case_id,
            case_number=case_number,
            log_id=log_id,
        )

    @classmethod
    async def evaluate_booking(
        cls,
        db: AsyncSession,
        booking: Booking,
        *,
        ip_address: Optional[str] = None,
        device_fingerprint: Optional[str] = None,
        user_agent: Optional[str] = None,
        extra_signals: Optional[Dict[str, Any]] = None,
    ) -> FraudEvaluationResult:
        """
        Evaluate a Booking at creation/checkout time.
        Automatic Rule: High-risk bookings (>= 50) are placed into `on_hold`
        for Manual Review rather than being cancelled directly.
        """
        pax_rows = (
            await db.execute(select(BookingPassenger).where(BookingPassenger.booking_id == booking.id))
        ).scalars().all()
        pax_list = [
            {
                "first_name": p.first_name,
                "last_name": p.last_name,
                "email": p.email,
                "phone": p.phone,
                "passport_number": p.passport_number,
            }
            for p in pax_rows
        ]
        first_pax = pax_list[0] if pax_list else {}

        result = await cls.evaluate_signals(
            db,
            entity_type="booking",
            entity_id=booking.id,
            user_id=booking.user_id,
            booking_id=booking.id,
            agency_id=booking.agency_id,
            amount_bdt=float(booking.final_price or 0.0),
            discount_bdt=float(booking.discount_amount or 0.0),
            ip_address=ip_address,
            device_fingerprint=device_fingerprint,
            user_agent=user_agent,
            billing_email=first_pax.get("email"),
            billing_phone=first_pax.get("phone"),
            passengers=pax_list,
            extra_signals=extra_signals,
            persist_records=True,
        )

        if result.placed_on_hold:
            now = datetime.now(timezone.utc)
            booking.status = "on_hold"
            booking.held_at = now
            meta = dict(booking.booking_metadata or {})
            meta["fraud_review"] = {
                "score": result.score,
                "risk_level": result.risk_level,
                "case_id": str(result.case_id) if result.case_id else None,
                "case_number": result.case_number,
                "placed_on_hold_at": now.isoformat(),
            }
            booking.booking_metadata = meta
            db.add(
                BookingEvent(
                    booking_id=booking.id,
                    type="fraud_hold",
                    actor_id=booking.user_id,
                    payload={
                        "reason": "High-risk fraud score triggered automatic Manual Review / On Hold",
                        "fraud_score": result.score,
                        "risk_level": result.risk_level,
                        "case_number": result.case_number,
                    },
                    created_at=now,
                )
            )

        return result

    @classmethod
    async def get_user_risk_profile(cls, db: AsyncSession, user_id: uuid.UUID) -> Dict[str, Any]:
        """Compute live 0-100 risk score and letter grade for a user (used by UserManagementScreen)."""
        logs = (
            await db.execute(
                select(FraudDetectionLog)
                .where(FraudDetectionLog.user_id == user_id)
                .order_by(FraudDetectionLog.created_at.desc())
                .limit(20)
            )
        ).scalars().all()
        activities = (
            await db.execute(
                select(SuspiciousActivity)
                .where(SuspiciousActivity.user_id == user_id)
                .order_by(SuspiciousActivity.created_at.desc())
                .limit(20)
            )
        ).scalars().all()
        open_cases = (
            await db.execute(
                select(func.count(FraudCase.id)).where(
                    FraudCase.user_id == user_id,
                    FraudCase.status.in_(["open", "on_hold", "under_investigation", "escalated"]),
                )
            )
        ).scalar() or 0

        if logs:
            latest_score = float(logs[0].fraud_score or 0.0)
            max_score = max(float(l.fraud_score or 0.0) for l in logs)
            score = round(min(100.0, (latest_score * 0.7) + (max_score * 0.3)), 1)
        elif activities:
            score = round(min(100.0, max(float(a.risk_score or 25.0) for a in activities)), 1)
        else:
            eval_res = await cls.evaluate_signals(
                db,
                entity_type="user",
                entity_id=user_id,
                user_id=user_id,
                persist_records=False,
            )
            score = eval_res.score

        risk_level = classify_risk_level(score)
        grade = risk_grade_from_score(score)
        return {
            "user_id": str(user_id),
            "risk_score": score,
            "risk_level": risk_level,
            "grade": grade,
            "badge_label": f"{risk_level.upper()} RISK ({grade})",
            "open_cases_count": int(open_cases),
            "recent_alerts_count": len(activities),
        }
