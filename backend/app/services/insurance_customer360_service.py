"""Read-only Cross-Vertical Customer 360° Insurance Dashboard service.

Aggregates Health (ins_*), Term Life (tl_*), PA (pa_*), Motor (motor_*),
and Travel (trv_*) records for a single InsCustomer within a tenant.
Never returns raw PAN, Aadhaar, bank, chassis, engine, or passport numbers.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.insurance import (
    InsClaim,
    InsCustomer,
    InsPlan,
    InsPolicy,
    InsPolicyPayment,
    InsProposal,
)
from app.models.motor import (
    MotorClaim,
    MotorPlan,
    MotorPolicy,
    MotorPolicyPayment,
    MotorProposal,
)
from app.models.personal_accident import (
    PaClaim,
    PaPlan,
    PaPolicy,
    PaPolicyPayment,
    PaProposal,
)
from app.models.term_life import (
    TlDeathClaim,
    TlPlan,
    TlPolicy,
    TlPolicyPayment,
    TlProposal,
)
from app.models.travel import (
    TrvClaim,
    TrvPlan,
    TrvPolicy,
    TrvPolicyPayment,
    TrvProposal,
)

TWO_DP = Decimal("0.01")
PENDING_PROPOSAL_STATUSES = ("draft", "submitted", "under_review", "more_info_requested")
CLOSED_CLAIM_STATUSES = ("rejected", "settled")
MAX_TIMELINE_ITEMS = 50


def _q2(val: Decimal | int | float | str | None) -> Decimal:
    if val is None:
        return Decimal("0.00")
    return Decimal(str(val)).quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _mask_pan(raw_pan: str | None) -> str | None:
    if not raw_pan:
        return None
    s = str(raw_pan).strip()
    if not s:
        return None
    if len(s) <= 4:
        return "****"
    return f"{'*' * (len(s) - 4)}{s[-4:]}"


def _iso_dt(val: datetime | date | None) -> str | None:
    if val is None:
        return None
    return val.isoformat()


def _sort_key(ts: datetime | date | None) -> str:
    if ts is None:
        return ""
    if isinstance(ts, datetime):
        return ts.isoformat()
    return f"{ts.isoformat()}T00:00:00"


def _plan_name_map(db: Session, tenant_id: UUID, model, plan_ids: set[UUID]) -> dict[UUID, str]:
    if not plan_ids:
        return {}
    rows = (
        db.query(model.id, model.name)
        .filter(model.tenant_id == tenant_id, model.id.in_(plan_ids))
        .all()
    )
    return {row[0]: row[1] for row in rows}


def get_customer_360(db: Session, tenant_id: UUID, customer_id: UUID) -> dict:
    """Return a safe, tenant-scoped Customer 360° snapshot across all 5 insurance verticals."""
    customer = (
        db.query(InsCustomer)
        .filter(
            InsCustomer.id == customer_id,
            InsCustomer.tenant_id == tenant_id,
            InsCustomer.deleted_at.is_(None),
        )
        .first()
    )
    if not customer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Insurance customer not found.",
        )

    customer_profile = {
        "id": str(customer.id),
        "full_name": customer.full_name,
        "dob": _iso_dt(customer.dob),
        "gender": customer.gender,
        "email": customer.email,
        "phone": customer.phone,
        "city": customer.city,
        "state": customer.state,
        "pincode": customer.pincode,
        "city_tier": customer.city_tier,
        "pan_masked": _mask_pan(customer.pan),
        "id_type": customer.id_type,
        "id_number_masked": customer.id_number_masked,
        "kyc_status": customer.kyc_status,
        "contact_id": str(customer.contact_id) if customer.contact_id else None,
        "account_id": str(customer.account_id) if customer.account_id else None,
        "deal_id": str(customer.deal_id) if customer.deal_id else None,
    }

    policies: list[dict] = []
    proposals: list[dict] = []
    claims: list[dict] = []
    payments: list[dict] = []
    timeline: list[dict] = []

    def _add_timeline(vertical: str, event_type: str, reference: str, event_status: str, ts: datetime | date | None, summary: str) -> None:
        timeline.append(
            {
                "vertical": vertical,
                "event_type": event_type,
                "reference": reference,
                "status": event_status,
                "timestamp": _iso_dt(ts),
                "summary": summary,
                "_sort": _sort_key(ts),
            }
        )

    # ── 1. Health (ins_*) ──────────────────────────────────────────────────
    ins_props = (
        db.query(InsProposal)
        .filter(InsProposal.tenant_id == tenant_id, InsProposal.customer_id == customer_id, InsProposal.deleted_at.is_(None))
        .all()
    )
    ins_pols = (
        db.query(InsPolicy)
        .filter(InsPolicy.tenant_id == tenant_id, InsPolicy.customer_id == customer_id, InsPolicy.deleted_at.is_(None))
        .all()
    )
    ins_pol_ids = [p.id for p in ins_pols]
    ins_plan_names = _plan_name_map(db, tenant_id, InsPlan, {p.plan_id for p in ins_pols} | {p.plan_id for p in ins_props})

    for pr in ins_props:
        proposals.append(
            {
                "id": str(pr.id),
                "vertical": "health",
                "proposal_number": pr.proposal_number,
                "plan_name": ins_plan_names.get(pr.plan_id),
                "underwriting_status": pr.underwriting_status,
                "customer_acceptance_status": pr.customer_acceptance_status,
                "quoted_premium": str(_q2(pr.final_payable)),
                "created_at": _iso_dt(pr.created_at),
            }
        )
        _add_timeline("health", "proposal", pr.proposal_number, pr.underwriting_status, pr.created_at, f"Health proposal {pr.proposal_number} ({pr.underwriting_status})")

    for pol in ins_pols:
        policies.append(
            {
                "id": str(pol.id),
                "vertical": "health",
                "policy_number": pol.policy_number,
                "plan_name": ins_plan_names.get(pol.plan_id),
                "status": pol.status,
                "payment_status": pol.payment_status,
                "sum_insured_or_assured": str(_q2(pol.sum_insured)),
                "premium": str(_q2(pol.total_premium)),
                "start_date": _iso_dt(pol.start_date),
                "end_date": _iso_dt(pol.end_date),
            }
        )
        _add_timeline("health", "policy", pol.policy_number, pol.status, pol.created_at, f"Health policy {pol.policy_number} ({pol.status})")

    if ins_pol_ids:
        for pay in (
            db.query(InsPolicyPayment)
            .filter(InsPolicyPayment.tenant_id == tenant_id, InsPolicyPayment.policy_id.in_(ins_pol_ids), InsPolicyPayment.deleted_at.is_(None))
            .all()
        ):
            pdate = pay.paid_at.date() if isinstance(pay.paid_at, datetime) else pay.paid_at
            payments.append(
                {
                    "id": str(pay.id),
                    "vertical": "health",
                    "policy_id": str(pay.policy_id),
                    "amount": str(_q2(pay.amount)),
                    "mode": pay.payment_mode,
                    "status": pay.verification_status,
                    "transaction_reference": pay.reference_number,
                    "payment_date": _iso_dt(pdate),
                }
            )
            _add_timeline("health", "payment", pay.reference_number, pay.verification_status, pay.paid_at or pay.created_at, f"Health payment {pay.reference_number} ({pay.verification_status})")

        for clm in (
            db.query(InsClaim)
            .filter(InsClaim.tenant_id == tenant_id, InsClaim.policy_id.in_(ins_pol_ids), InsClaim.deleted_at.is_(None))
            .all()
        ):
            settled_ts = clm.updated_at if clm.status == "settled" else None
            amt = clm.settled_amount if clm.settled_amount is not None else clm.approved_amount
            claims.append(
                {
                    "id": str(clm.id),
                    "vertical": "health",
                    "policy_id": str(clm.policy_id),
                    "claim_number": clm.claim_number,
                    "claim_type": clm.claim_type,
                    "status": clm.status,
                    "approved_amount": str(_q2(amt)) if amt is not None else None,
                    "settled_at": _iso_dt(settled_ts),
                }
            )
            _add_timeline("health", "claim", clm.claim_number, clm.status, settled_ts or clm.created_at, f"Health claim {clm.claim_number} ({clm.status})")

    # ── 2. Term Life (tl_*) ────────────────────────────────────────────────
    tl_props = (
        db.query(TlProposal)
        .filter(TlProposal.tenant_id == tenant_id, TlProposal.customer_id == customer_id, TlProposal.deleted_at.is_(None))
        .all()
    )
    tl_pols = (
        db.query(TlPolicy)
        .filter(TlPolicy.tenant_id == tenant_id, TlPolicy.customer_id == customer_id, TlPolicy.deleted_at.is_(None))
        .all()
    )
    tl_pol_ids = [p.id for p in tl_pols]
    tl_plan_names = _plan_name_map(db, tenant_id, TlPlan, {p.plan_id for p in tl_pols} | {p.plan_id for p in tl_props})

    for pr in tl_props:
        proposals.append(
            {
                "id": str(pr.id),
                "vertical": "term_life",
                "proposal_number": pr.proposal_number,
                "plan_name": tl_plan_names.get(pr.plan_id),
                "underwriting_status": pr.underwriting_status,
                "customer_acceptance_status": pr.customer_acceptance_status,
                "quoted_premium": str(_q2(pr.final_annual_premium)),
                "created_at": _iso_dt(pr.created_at),
            }
        )
        _add_timeline("term_life", "proposal", pr.proposal_number, pr.underwriting_status, pr.created_at, f"Term Life proposal {pr.proposal_number} ({pr.underwriting_status})")

    for pol in tl_pols:
        policies.append(
            {
                "id": str(pol.id),
                "vertical": "term_life",
                "policy_number": pol.policy_number,
                "plan_name": tl_plan_names.get(pol.plan_id),
                "status": pol.status,
                "payment_status": pol.payment_status,
                "sum_insured_or_assured": str(_q2(pol.sum_assured)),
                "premium": str(_q2(pol.annual_premium)),
                "start_date": _iso_dt(pol.start_date),
                "end_date": _iso_dt(pol.end_date),
            }
        )
        _add_timeline("term_life", "policy", pol.policy_number, pol.status, pol.created_at, f"Term Life policy {pol.policy_number} ({pol.status})")

    if tl_pol_ids:
        for pay in (
            db.query(TlPolicyPayment)
            .filter(TlPolicyPayment.tenant_id == tenant_id, TlPolicyPayment.policy_id.in_(tl_pol_ids), TlPolicyPayment.deleted_at.is_(None))
            .all()
        ):
            payments.append(
                {
                    "id": str(pay.id),
                    "vertical": "term_life",
                    "policy_id": str(pay.policy_id),
                    "amount": str(_q2(pay.amount)),
                    "mode": pay.payment_mode,
                    "status": pay.status,
                    "transaction_reference": pay.transaction_reference,
                    "payment_date": _iso_dt(pay.payment_date),
                }
            )
            _add_timeline("term_life", "payment", pay.transaction_reference, pay.status, pay.created_at or pay.payment_date, f"Term Life payment {pay.transaction_reference} ({pay.status})")

        for clm in (
            db.query(TlDeathClaim)
            .filter(TlDeathClaim.tenant_id == tenant_id, TlDeathClaim.policy_id.in_(tl_pol_ids), TlDeathClaim.deleted_at.is_(None))
            .all()
        ):
            claims.append(
                {
                    "id": str(clm.id),
                    "vertical": "term_life",
                    "policy_id": str(clm.policy_id),
                    "claim_number": clm.claim_number,
                    "claim_type": "death",
                    "status": clm.status,
                    "approved_amount": str(_q2(clm.payout_amount)) if clm.payout_amount is not None else None,
                    "settled_at": _iso_dt(clm.settled_at),
                }
            )
            _add_timeline("term_life", "claim", clm.claim_number, clm.status, clm.settled_at or clm.created_at, f"Term Life death claim {clm.claim_number} ({clm.status})")

    # ── 3. Personal Accident (pa_*) ────────────────────────────────────────
    pa_props = (
        db.query(PaProposal)
        .filter(PaProposal.tenant_id == tenant_id, PaProposal.customer_id == customer_id, PaProposal.deleted_at.is_(None))
        .all()
    )
    pa_pols = (
        db.query(PaPolicy)
        .filter(PaPolicy.tenant_id == tenant_id, PaPolicy.customer_id == customer_id, PaPolicy.deleted_at.is_(None))
        .all()
    )
    pa_pol_ids = [p.id for p in pa_pols]
    pa_plan_names = _plan_name_map(db, tenant_id, PaPlan, {p.plan_id for p in pa_pols} | {p.plan_id for p in pa_props})

    for pr in pa_props:
        proposals.append(
            {
                "id": str(pr.id),
                "vertical": "personal_accident",
                "proposal_number": pr.proposal_number,
                "plan_name": pa_plan_names.get(pr.plan_id),
                "underwriting_status": pr.underwriting_status,
                "customer_acceptance_status": pr.customer_acceptance_status,
                "quoted_premium": str(_q2(pr.final_annual_premium)),
                "created_at": _iso_dt(pr.created_at),
            }
        )
        _add_timeline("personal_accident", "proposal", pr.proposal_number, pr.underwriting_status, pr.created_at, f"PA proposal {pr.proposal_number} ({pr.underwriting_status})")

    for pol in pa_pols:
        policies.append(
            {
                "id": str(pol.id),
                "vertical": "personal_accident",
                "policy_number": pol.policy_number,
                "plan_name": pa_plan_names.get(pol.plan_id),
                "status": pol.status,
                "payment_status": pol.payment_status,
                "sum_insured_or_assured": str(_q2(pol.sum_insured)),
                "premium": str(_q2(pol.annual_premium)),
                "start_date": _iso_dt(pol.start_date),
                "end_date": _iso_dt(pol.end_date),
            }
        )
        _add_timeline("personal_accident", "policy", pol.policy_number, pol.status, pol.created_at, f"PA policy {pol.policy_number} ({pol.status})")

    if pa_pol_ids:
        for pay in (
            db.query(PaPolicyPayment)
            .filter(PaPolicyPayment.tenant_id == tenant_id, PaPolicyPayment.policy_id.in_(pa_pol_ids), PaPolicyPayment.deleted_at.is_(None))
            .all()
        ):
            payments.append(
                {
                    "id": str(pay.id),
                    "vertical": "personal_accident",
                    "policy_id": str(pay.policy_id),
                    "amount": str(_q2(pay.amount)),
                    "mode": pay.payment_mode,
                    "status": pay.status,
                    "transaction_reference": pay.transaction_reference,
                    "payment_date": _iso_dt(pay.payment_date),
                }
            )
            _add_timeline("personal_accident", "payment", pay.transaction_reference, pay.status, pay.created_at or pay.payment_date, f"PA payment {pay.transaction_reference} ({pay.status})")

        for clm in (
            db.query(PaClaim)
            .filter(PaClaim.tenant_id == tenant_id, PaClaim.policy_id.in_(pa_pol_ids), PaClaim.deleted_at.is_(None))
            .all()
        ):
            claims.append(
                {
                    "id": str(clm.id),
                    "vertical": "personal_accident",
                    "policy_id": str(clm.policy_id),
                    "claim_number": clm.claim_number,
                    "claim_type": clm.claim_type,
                    "status": clm.status,
                    "approved_amount": str(_q2(clm.payout_amount)) if clm.payout_amount is not None else None,
                    "settled_at": _iso_dt(clm.settled_at),
                }
            )
            _add_timeline("personal_accident", "claim", clm.claim_number, clm.status, clm.settled_at or clm.created_at, f"PA claim {clm.claim_number} ({clm.status})")

    # ── 4. Motor (motor_*) ─────────────────────────────────────────────────
    mt_props = (
        db.query(MotorProposal)
        .filter(MotorProposal.tenant_id == tenant_id, MotorProposal.customer_id == customer_id, MotorProposal.deleted_at.is_(None))
        .all()
    )
    mt_pols = (
        db.query(MotorPolicy)
        .filter(MotorPolicy.tenant_id == tenant_id, MotorPolicy.customer_id == customer_id, MotorPolicy.deleted_at.is_(None))
        .all()
    )
    mt_pol_ids = [p.id for p in mt_pols]
    mt_plan_names = _plan_name_map(db, tenant_id, MotorPlan, {p.plan_id for p in mt_pols} | {p.plan_id for p in mt_props})

    for pr in mt_props:
        proposals.append(
            {
                "id": str(pr.id),
                "vertical": "motor",
                "proposal_number": pr.proposal_number,
                "plan_name": mt_plan_names.get(pr.plan_id),
                "underwriting_status": pr.underwriting_status,
                "customer_acceptance_status": pr.customer_acceptance_status,
                "quoted_premium": str(_q2(pr.final_annual_premium)),
                "created_at": _iso_dt(pr.created_at),
            }
        )
        _add_timeline("motor", "proposal", pr.proposal_number, pr.underwriting_status, pr.created_at, f"Motor proposal {pr.proposal_number} ({pr.underwriting_status})")

    for pol in mt_pols:
        policies.append(
            {
                "id": str(pol.id),
                "vertical": "motor",
                "policy_number": pol.policy_number,
                "plan_name": mt_plan_names.get(pol.plan_id),
                "status": pol.status,
                "payment_status": pol.payment_status,
                "sum_insured_or_assured": str(_q2(pol.idv_amount)),
                "premium": str(_q2(pol.annual_premium)),
                "start_date": _iso_dt(pol.start_date),
                "end_date": _iso_dt(pol.end_date),
            }
        )
        _add_timeline("motor", "policy", pol.policy_number, pol.status, pol.created_at, f"Motor policy {pol.policy_number} ({pol.status})")

    if mt_pol_ids:
        for pay in (
            db.query(MotorPolicyPayment)
            .filter(MotorPolicyPayment.tenant_id == tenant_id, MotorPolicyPayment.policy_id.in_(mt_pol_ids), MotorPolicyPayment.deleted_at.is_(None))
            .all()
        ):
            payments.append(
                {
                    "id": str(pay.id),
                    "vertical": "motor",
                    "policy_id": str(pay.policy_id),
                    "amount": str(_q2(pay.amount)),
                    "mode": pay.payment_mode,
                    "status": pay.status,
                    "transaction_reference": pay.transaction_reference,
                    "payment_date": _iso_dt(pay.payment_date),
                }
            )
            _add_timeline("motor", "payment", pay.transaction_reference, pay.status, pay.created_at or pay.payment_date, f"Motor payment {pay.transaction_reference} ({pay.status})")

        for clm in (
            db.query(MotorClaim)
            .filter(MotorClaim.tenant_id == tenant_id, MotorClaim.policy_id.in_(mt_pol_ids), MotorClaim.deleted_at.is_(None))
            .all()
        ):
            claims.append(
                {
                    "id": str(clm.id),
                    "vertical": "motor",
                    "policy_id": str(clm.policy_id),
                    "claim_number": clm.claim_number,
                    "claim_type": clm.claim_type,
                    "status": clm.status,
                    "approved_amount": str(_q2(clm.approved_amount)) if clm.approved_amount is not None else None,
                    "settled_at": _iso_dt(clm.settled_at),
                }
            )
            _add_timeline("motor", "claim", clm.claim_number, clm.status, clm.settled_at or clm.created_at, f"Motor claim {clm.claim_number} ({clm.status})")

    # ── 5. Travel (trv_*) ──────────────────────────────────────────────────
    tr_props = (
        db.query(TrvProposal)
        .filter(TrvProposal.tenant_id == tenant_id, TrvProposal.customer_id == customer_id, TrvProposal.deleted_at.is_(None))
        .all()
    )
    tr_pols = (
        db.query(TrvPolicy)
        .filter(TrvPolicy.tenant_id == tenant_id, TrvPolicy.customer_id == customer_id, TrvPolicy.deleted_at.is_(None))
        .all()
    )
    tr_pol_ids = [p.id for p in tr_pols]
    tr_plan_names = _plan_name_map(db, tenant_id, TrvPlan, {p.plan_id for p in tr_pols} | {p.plan_id for p in tr_props})

    for pr in tr_props:
        proposals.append(
            {
                "id": str(pr.id),
                "vertical": "travel",
                "proposal_number": pr.proposal_number,
                "plan_name": tr_plan_names.get(pr.plan_id),
                "underwriting_status": pr.underwriting_status,
                "customer_acceptance_status": pr.customer_acceptance_status,
                "quoted_premium": str(_q2(pr.final_premium)),
                "created_at": _iso_dt(pr.created_at),
            }
        )
        _add_timeline("travel", "proposal", pr.proposal_number, pr.underwriting_status, pr.created_at, f"Travel proposal {pr.proposal_number} ({pr.underwriting_status})")

    for pol in tr_pols:
        policies.append(
            {
                "id": str(pol.id),
                "vertical": "travel",
                "policy_number": pol.policy_number,
                "plan_name": tr_plan_names.get(pol.plan_id),
                "status": pol.status,
                "payment_status": pol.payment_status,
                "sum_insured_or_assured": str(_q2(pol.sum_insured_amount)),
                "premium": str(_q2(pol.total_premium)),
                "start_date": _iso_dt(pol.trip_start_date),
                "end_date": _iso_dt(pol.trip_end_date),
            }
        )
        _add_timeline("travel", "policy", pol.policy_number, pol.status, pol.created_at, f"Travel policy {pol.policy_number} ({pol.status})")

    if tr_pol_ids:
        for pay in (
            db.query(TrvPolicyPayment)
            .filter(TrvPolicyPayment.tenant_id == tenant_id, TrvPolicyPayment.policy_id.in_(tr_pol_ids), TrvPolicyPayment.deleted_at.is_(None))
            .all()
        ):
            payments.append(
                {
                    "id": str(pay.id),
                    "vertical": "travel",
                    "policy_id": str(pay.policy_id),
                    "amount": str(_q2(pay.amount)),
                    "mode": pay.payment_mode,
                    "status": pay.status,
                    "transaction_reference": pay.transaction_reference,
                    "payment_date": _iso_dt(pay.payment_date),
                }
            )
            _add_timeline("travel", "payment", pay.transaction_reference, pay.status, pay.created_at or pay.payment_date, f"Travel payment {pay.transaction_reference} ({pay.status})")

        for clm in (
            db.query(TrvClaim)
            .filter(TrvClaim.tenant_id == tenant_id, TrvClaim.policy_id.in_(tr_pol_ids), TrvClaim.deleted_at.is_(None))
            .all()
        ):
            claims.append(
                {
                    "id": str(clm.id),
                    "vertical": "travel",
                    "policy_id": str(clm.policy_id),
                    "claim_number": clm.claim_number,
                    "claim_type": clm.claim_type,
                    "status": clm.status,
                    "approved_amount": str(_q2(clm.approved_amount)) if clm.approved_amount is not None else None,
                    "settled_at": _iso_dt(clm.settled_at),
                }
            )
            _add_timeline("travel", "claim", clm.claim_number, clm.status, clm.settled_at or clm.created_at, f"Travel claim {clm.claim_number} ({clm.status})")

    # ── Summary totals (Decimal, ROUND_HALF_UP) ────────────────────────────
    active_policies = sum(1 for p in policies if p["status"] == "active")
    total_booked_premium = _q2(sum((Decimal(p["premium"]) for p in policies), Decimal("0.00")))
    total_verified_payments = _q2(
        sum((Decimal(pay["amount"]) for pay in payments if pay["status"] == "verified"), Decimal("0.00"))
    )
    total_settled_claims = _q2(
        sum(
            (Decimal(c["approved_amount"]) for c in claims if c["status"] == "settled" and c["approved_amount"] is not None),
            Decimal("0.00"),
        )
    )
    pending_proposals = sum(1 for pr in proposals if pr["underwriting_status"] in PENDING_PROPOSAL_STATUSES)
    open_claims = sum(1 for c in claims if c["status"] not in CLOSED_CLAIM_STATUSES)

    # Sort timeline newest-first and cap at 50 items
    timeline.sort(key=lambda item: item["_sort"], reverse=True)
    clean_timeline = [{k: v for k, v in item.items() if k != "_sort"} for item in timeline[:MAX_TIMELINE_ITEMS]]

    return {
        "customer": customer_profile,
        "summary": {
            "active_policies": active_policies,
            "total_booked_premium": str(total_booked_premium),
            "total_verified_payments": str(total_verified_payments),
            "total_settled_claims": str(total_settled_claims),
            "pending_proposals": pending_proposals,
            "open_claims": open_claims,
        },
        "policies": policies,
        "proposals": proposals,
        "claims": claims,
        "payments": payments,
        "timeline": clean_timeline,
    }
