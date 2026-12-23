"""Read-only Cross-Vertical Insurance Reports & CSV Export service.

Covers all 5 insurance verticals: health, term_life, personal_accident, motor, travel.
Uses Decimal (ROUND_HALF_UP), strict tenant_id scoping, and never exposes raw PII/PAN/
Aadhaar/bank/chassis/engine/passport values.
"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, time
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.insurance import (
    InsClaim,
    InsCommissionLedger,
    InsCustomer,
    InsPlan,
    InsPolicy,
    InsPolicyPayment,
    InsProposal,
)
from app.models.motor import (
    MotorClaim,
    MotorCommissionLedger,
    MotorPlan,
    MotorPolicy,
    MotorPolicyPayment,
    MotorProposal,
)
from app.models.personal_accident import (
    PaClaim,
    PaCommissionLedger,
    PaPlan,
    PaPolicy,
    PaPolicyPayment,
    PaProposal,
)
from app.models.term_life import (
    TlCommissionLedger,
    TlDeathClaim,
    TlPlan,
    TlPolicy,
    TlPolicyPayment,
    TlProposal,
)
from app.models.travel import (
    TrvClaim,
    TrvCommission,
    TrvPlan,
    TrvPolicy,
    TrvPolicyPayment,
    TrvProposal,
)

TWO_DP = Decimal("0.01")
ALL_VERTICALS = ("health", "term_life", "personal_accident", "motor", "travel")
CLOSED_CLAIM_STATUSES = ("rejected", "settled")
LAPSED_CANCELLED_STATUSES = ("lapsed", "cancelled")


def _q2(val: Decimal | int | float | str | None) -> Decimal:
    if val is None:
        return Decimal("0.00")
    return Decimal(str(val)).quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _validate_vertical(vertical: str | None) -> list[str]:
    if not vertical:
        return list(ALL_VERTICALS)
    v = vertical.strip().lower()
    if v not in ALL_VERTICALS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid vertical '{vertical}'. Must be one of: {', '.join(ALL_VERTICALS)}.",
        )
    return [v]


def _dt_bounds(date_from: date | None, date_to: date | None) -> tuple[datetime | None, datetime | None]:
    dt_from = datetime.combine(date_from, time.min) if date_from else None
    dt_to = datetime.combine(date_to, time.max) if date_to else None
    return dt_from, dt_to


def _apply_dt_range(query, col, dt_from: datetime | None, dt_to: datetime | None):
    if dt_from is not None:
        query = query.filter(col >= dt_from)
    if dt_to is not None:
        query = query.filter(col <= dt_to)
    return query


def _vertical_spec(vertical: str) -> dict:
    if vertical == "health":
        return {
            "plan": InsPlan,
            "proposal": InsProposal,
            "policy": InsPolicy,
            "policy_premium": "total_premium",
            "policy_start": "start_date",
            "policy_end": "end_date",
            "payment": InsPolicyPayment,
            "payment_status_col": "verification_status",
            "claim": InsClaim,
            "claim_amount_col": "settled_amount",
            "claim_fallback_col": "approved_amount",
            "commission": InsCommissionLedger,
        }
    if vertical == "term_life":
        return {
            "plan": TlPlan,
            "proposal": TlProposal,
            "policy": TlPolicy,
            "policy_premium": "annual_premium",
            "policy_start": "start_date",
            "policy_end": "end_date",
            "payment": TlPolicyPayment,
            "payment_status_col": "status",
            "claim": TlDeathClaim,
            "claim_amount_col": "payout_amount",
            "claim_fallback_col": None,
            "commission": TlCommissionLedger,
        }
    if vertical == "personal_accident":
        return {
            "plan": PaPlan,
            "proposal": PaProposal,
            "policy": PaPolicy,
            "policy_premium": "annual_premium",
            "policy_start": "start_date",
            "policy_end": "end_date",
            "payment": PaPolicyPayment,
            "payment_status_col": "status",
            "claim": PaClaim,
            "claim_amount_col": "payout_amount",
            "claim_fallback_col": None,
            "commission": PaCommissionLedger,
        }
    if vertical == "motor":
        return {
            "plan": MotorPlan,
            "proposal": MotorProposal,
            "policy": MotorPolicy,
            "policy_premium": "annual_premium",
            "policy_start": "start_date",
            "policy_end": "end_date",
            "payment": MotorPolicyPayment,
            "payment_status_col": "status",
            "claim": MotorClaim,
            "claim_amount_col": "approved_amount",
            "claim_fallback_col": None,
            "commission": MotorCommissionLedger,
        }
    # travel
    return {
        "plan": TrvPlan,
        "proposal": TrvProposal,
        "policy": TrvPolicy,
        "policy_premium": "total_premium",
        "policy_start": "trip_start_date",
        "policy_end": "trip_end_date",
        "payment": TrvPolicyPayment,
        "payment_status_col": "status",
        "claim": TrvClaim,
        "claim_amount_col": "approved_amount",
        "claim_fallback_col": None,
        "commission": TrvCommission,
    }


def _pct(num: int, den: int) -> Decimal:
    if den <= 0:
        return Decimal("0.00")
    return _q2((Decimal(num) * Decimal("100")) / Decimal(den))


def get_insurance_reports_summary(
    db: Session,
    tenant_id: UUID,
    vertical: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict:
    """Return tenant-scoped sales, premium, renewal, claims, and commission KPIs."""
    verticals = _validate_vertical(vertical)
    dt_from, dt_to = _dt_bounds(date_from, date_to)

    by_vertical: list[dict] = []

    tot_proposals = 0
    tot_proposals_approved = 0
    tot_policies_issued = 0
    tot_booked_premium = Decimal("0.00")
    tot_verified_collected = Decimal("0.00")
    tot_active = 0
    tot_expired = 0
    tot_lapsed_cancelled = 0
    tot_claims = 0
    tot_claims_open = 0
    tot_claims_settled = 0
    tot_settled_amount = Decimal("0.00")
    tot_comm_accrued = Decimal("0.00")
    tot_comm_paid = Decimal("0.00")

    for v in verticals:
        spec = _vertical_spec(v)
        prop_m = spec["proposal"]
        pol_m = spec["policy"]
        pay_m = spec["payment"]
        clm_m = spec["claim"]
        comm_m = spec["commission"]

        props_q = _apply_dt_range(
            db.query(prop_m).filter(prop_m.tenant_id == tenant_id, prop_m.deleted_at.is_(None)),
            prop_m.created_at,
            dt_from,
            dt_to,
        )
        props = props_q.all()
        v_proposals_total = len(props)
        v_proposals_approved = sum(1 for p in props if p.underwriting_status == "approved")

        pols_q = _apply_dt_range(
            db.query(pol_m).filter(pol_m.tenant_id == tenant_id, pol_m.deleted_at.is_(None)),
            pol_m.created_at,
            dt_from,
            dt_to,
        )
        pols = pols_q.all()
        v_policies_issued = len(pols)
        v_booked_premium = _q2(sum((_q2(getattr(p, spec["policy_premium"])) for p in pols), Decimal("0.00")))
        v_active = sum(1 for p in pols if p.status == "active")
        v_expired = sum(1 for p in pols if p.status == "expired")
        v_lapsed_cancelled = sum(1 for p in pols if p.status in LAPSED_CANCELLED_STATUSES)

        pays_q = _apply_dt_range(
            db.query(pay_m).filter(pay_m.tenant_id == tenant_id, pay_m.deleted_at.is_(None)),
            pay_m.created_at,
            dt_from,
            dt_to,
        )
        pays = pays_q.all()
        pay_status_col = spec["payment_status_col"]
        v_verified_collected = _q2(
            sum((_q2(py.amount) for py in pays if getattr(py, pay_status_col) == "verified"), Decimal("0.00"))
        )
        v_outstanding = max(Decimal("0.00"), _q2(v_booked_premium - v_verified_collected))

        clms_q = _apply_dt_range(
            db.query(clm_m).filter(clm_m.tenant_id == tenant_id, clm_m.deleted_at.is_(None)),
            clm_m.created_at,
            dt_from,
            dt_to,
        )
        clms = clms_q.all()
        v_claims_total = len(clms)
        v_claims_open = sum(1 for c in clms if c.status not in CLOSED_CLAIM_STATUSES)
        v_claims_settled = sum(1 for c in clms if c.status == "settled")
        v_settled_amount = Decimal("0.00")
        for c in clms:
            if c.status == "settled":
                amt = getattr(c, spec["claim_amount_col"])
                if amt is None and spec["claim_fallback_col"]:
                    amt = getattr(c, spec["claim_fallback_col"])
                v_settled_amount += _q2(amt)
        v_settled_amount = _q2(v_settled_amount)

        comms_q = _apply_dt_range(
            db.query(comm_m).filter(comm_m.tenant_id == tenant_id, comm_m.deleted_at.is_(None)),
            comm_m.created_at,
            dt_from,
            dt_to,
        )
        comms = comms_q.all()
        v_comm_accrued = _q2(sum((_q2(cm.commission_amount) for cm in comms), Decimal("0.00")))
        v_comm_paid = _q2(
            sum((_q2(cm.commission_amount) for cm in comms if cm.status == "paid"), Decimal("0.00"))
        )

        by_vertical.append(
            {
                "vertical": v,
                "sales": {
                    "proposals_total": v_proposals_total,
                    "proposals_approved": v_proposals_approved,
                    "policies_issued": v_policies_issued,
                    "conversion_rate_percent": str(_pct(v_policies_issued, v_proposals_total)),
                },
                "premium": {
                    "total_booked_premium": str(v_booked_premium),
                    "total_verified_collected": str(v_verified_collected),
                    "outstanding_premium": str(v_outstanding),
                },
                "renewals": {
                    "active_policies": v_active,
                    "expired_policies": v_expired,
                    "lapsed_or_cancelled": v_lapsed_cancelled,
                },
                "claims": {
                    "claims_total": v_claims_total,
                    "claims_open": v_claims_open,
                    "claims_settled": v_claims_settled,
                    "total_settled_amount": str(v_settled_amount),
                },
                "commissions": {
                    "total_accrued": str(v_comm_accrued),
                    "total_paid": str(v_comm_paid),
                },
            }
        )

        tot_proposals += v_proposals_total
        tot_proposals_approved += v_proposals_approved
        tot_policies_issued += v_policies_issued
        tot_booked_premium = _q2(tot_booked_premium + v_booked_premium)
        tot_verified_collected = _q2(tot_verified_collected + v_verified_collected)
        tot_active += v_active
        tot_expired += v_expired
        tot_lapsed_cancelled += v_lapsed_cancelled
        tot_claims += v_claims_total
        tot_claims_open += v_claims_open
        tot_claims_settled += v_claims_settled
        tot_settled_amount = _q2(tot_settled_amount + v_settled_amount)
        tot_comm_accrued = _q2(tot_comm_accrued + v_comm_accrued)
        tot_comm_paid = _q2(tot_comm_paid + v_comm_paid)

    tot_outstanding = max(Decimal("0.00"), _q2(tot_booked_premium - tot_verified_collected))

    return {
        "filters": {
            "vertical": vertical.strip().lower() if vertical else None,
            "date_from": date_from.isoformat() if date_from else None,
            "date_to": date_to.isoformat() if date_to else None,
        },
        "sales": {
            "proposals_total": tot_proposals,
            "proposals_approved": tot_proposals_approved,
            "policies_issued": tot_policies_issued,
            "conversion_rate_percent": str(_pct(tot_policies_issued, tot_proposals)),
        },
        "premium": {
            "total_booked_premium": str(tot_booked_premium),
            "total_verified_collected": str(tot_verified_collected),
            "outstanding_premium": str(tot_outstanding),
        },
        "renewals": {
            "active_policies": tot_active,
            "expired_policies": tot_expired,
            "lapsed_or_cancelled": tot_lapsed_cancelled,
        },
        "claims": {
            "claims_total": tot_claims,
            "claims_open": tot_claims_open,
            "claims_settled": tot_claims_settled,
            "total_settled_amount": str(tot_settled_amount),
        },
        "commissions": {
            "total_accrued": str(tot_comm_accrued),
            "total_paid": str(tot_comm_paid),
        },
        "by_vertical": by_vertical,
    }


def export_policies_csv(
    db: Session,
    tenant_id: UUID,
    vertical: str | None = None,
    status_filter: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> str:
    """Export safe tenant-scoped policies as UTF-8 CSV across selected vertical(s)."""
    verticals = _validate_vertical(vertical)
    dt_from, dt_to = _dt_bounds(date_from, date_to)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "vertical",
        "policy_number",
        "customer_name",
        "plan_name",
        "status",
        "payment_status",
        "premium",
        "start_date",
        "end_date",
    ])

    for v in verticals:
        spec = _vertical_spec(v)
        pol_m = spec["policy"]
        plan_m = spec["plan"]

        q = _apply_dt_range(
            db.query(pol_m).filter(pol_m.tenant_id == tenant_id, pol_m.deleted_at.is_(None)),
            pol_m.created_at,
            dt_from,
            dt_to,
        )
        if status_filter:
            q = q.filter(pol_m.status == status_filter)
        pols = q.order_by(pol_m.created_at.desc()).all()
        if not pols:
            continue

        cust_ids = {p.customer_id for p in pols}
        plan_ids = {p.plan_id for p in pols}
        cust_names = {
            r[0]: r[1]
            for r in db.query(InsCustomer.id, InsCustomer.full_name)
            .filter(InsCustomer.tenant_id == tenant_id, InsCustomer.id.in_(cust_ids))
            .all()
        }
        plan_names = {
            r[0]: r[1]
            for r in db.query(plan_m.id, plan_m.name)
            .filter(plan_m.tenant_id == tenant_id, plan_m.id.in_(plan_ids))
            .all()
        }

        for p in pols:
            sdate = getattr(p, spec["policy_start"])
            edate = getattr(p, spec["policy_end"])
            writer.writerow([
                v,
                p.policy_number,
                cust_names.get(p.customer_id, ""),
                plan_names.get(p.plan_id, ""),
                p.status,
                p.payment_status,
                str(_q2(getattr(p, spec["policy_premium"]))),
                sdate.isoformat() if sdate else "",
                edate.isoformat() if edate else "",
            ])

    return buf.getvalue()
