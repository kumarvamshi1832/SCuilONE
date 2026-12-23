"""Motor Insurance Proposals, Underwriting, Policies, NCB Renewal, Payments, Commissions, Endorsements & Schedule PDF."""
from __future__ import annotations

import math
import uuid
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.insurance import InsCustomer, InsInsurerProfile
from app.models.motor import (
    MotorClaim,
    MotorCommissionLedger,
    MotorPlan,
    MotorPolicy,
    MotorPolicyEndorsement,
    MotorPolicyPayment,
    MotorProposal,
)
from app.schemas.motor import (
    MotorPolicyIssueRequest,
    MotorPolicyPaymentCreate,
    MotorPolicyPaymentVerifyRequest,
    MotorPolicyVerifyPaymentRequest,
    MotorProposalCreate,
    MotorProposalUnderwritingDecisionRequest,
    MotorProposalUpdate,
)
from app.services.audit_service import log_audit
from app.services.insurance_pdf_service import _build_pdf, _fmt_date, _fmt_money, _mask_last4
from app.services.motor_quote_service import VALID_NCB_VALUES, price_motor_plan_from_db

TWO_DP = Decimal("0.01")
NCB_LADDER = (0, 20, 25, 35, 45, 50)

UW_ALLOWED_FROM = {
    "submitted": {"under_review", "more_info_requested", "approved", "rejected"},
    "under_review": {"more_info_requested", "approved", "rejected"},
    "more_info_requested": {"under_review", "approved", "rejected"},
}


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:
        return d.replace(year=d.year + years, day=28)


def _gen_number(prefix: str) -> str:
    return f"{prefix}-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def _paginate(query, page: int, page_size: int) -> dict:
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    pages = max(1, math.ceil(total / page_size)) if total else 1
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages}


def _mask_secret(raw: str | None) -> str | None:
    if not raw or not raw.strip():
        return None
    m = _mask_last4(raw.strip())
    return None if m == "-" else m


def next_ncb_percent(current_ncb: int, *, has_settled_od_claim: bool) -> int:
    if has_settled_od_claim:
        return 0
    for step in NCB_LADDER:
        if step > current_ncb:
            return step
    return 50


# ─── Proposals ──────────────────────────────────────────────────────────────
def list_proposals(
    db: Session,
    tenant_id: UUID,
    *,
    underwriting_status: str | None = None,
    customer_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(MotorProposal).filter(MotorProposal.tenant_id == tenant_id, MotorProposal.deleted_at.is_(None))
    if underwriting_status:
        q = q.filter(MotorProposal.underwriting_status == underwriting_status)
    if customer_id is not None:
        q = q.filter(MotorProposal.customer_id == customer_id)
    return _paginate(q.order_by(MotorProposal.created_at.desc()), page, page_size)


def get_proposal(db: Session, tenant_id: UUID, proposal_id: UUID, *, customer_id: UUID | None = None) -> MotorProposal:
    q = db.query(MotorProposal).filter(
        MotorProposal.id == proposal_id,
        MotorProposal.tenant_id == tenant_id,
        MotorProposal.deleted_at.is_(None),
    )
    if customer_id is not None:
        q = q.filter(MotorProposal.customer_id == customer_id)
    prop = q.first()
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor proposal not found.")
    return prop


def create_proposal(db: Session, tenant_id: UUID, user_id: UUID, data: MotorProposalCreate) -> MotorProposal:
    cust = (
        db.query(InsCustomer.id)
        .filter(InsCustomer.id == data.customer_id, InsCustomer.tenant_id == tenant_id, InsCustomer.deleted_at.is_(None))
        .first()
    )
    if not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance customer not found.")

    quote = price_motor_plan_from_db(
        db,
        tenant_id=tenant_id,
        plan_id=data.plan_id,
        vehicle_type=data.vehicle_type,
        fuel_type=data.fuel_type,
        engine_cc=data.engine_cc,
        manufacturing_year=data.manufacturing_year,
        zone=data.zone,
        idv_amount=data.idv_amount,
        ncb_percent=data.ncb_percent,
        selected_addon_ids=data.selected_addon_ids,
        as_of=data.as_of,
    )

    prop = MotorProposal(
        tenant_id=tenant_id,
        proposal_number=_gen_number("MTPROP"),
        customer_id=data.customer_id,
        plan_id=data.plan_id,
        agency_id=data.agency_id,
        created_by_user_id=user_id,
        vehicle_type=data.vehicle_type,
        fuel_type=data.fuel_type,
        registration_number=data.registration_number.strip().upper(),
        chassis_number_masked=_mask_secret(data.chassis_number),
        engine_number_masked=_mask_secret(data.engine_number),
        make_model=data.make_model.strip(),
        manufacturing_year=data.manufacturing_year,
        engine_cc=data.engine_cc,
        zone=data.zone,
        idv_amount=quote["idv_amount"],
        ncb_percent=quote["ncb_percent"],
        selected_addons=quote["selected_addons"],
        tp_premium=quote["tp_premium"],
        od_premium=quote["od_premium"],
        ncb_discount_amount=quote["ncb_discount_amount"],
        addons_total=quote["addons_total"],
        gst_amount=quote["gst_amount"],
        final_annual_premium=quote["total_payable"],
        documents=list(data.documents or []),
        underwriting_status="draft",
        customer_acceptance_status="pending",
    )
    db.add(prop)
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "motor_proposals", prop.id, f"Created motor proposal {prop.proposal_number}.")
    db.commit()
    db.refresh(prop)
    return prop


def update_proposal(
    db: Session, tenant_id: UUID, user_id: UUID, proposal_id: UUID, data: MotorProposalUpdate
) -> MotorProposal:
    prop = get_proposal(db, tenant_id, proposal_id)
    if prop.underwriting_status not in ("draft", "more_info_requested"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Proposal cannot be edited in '{prop.underwriting_status}' status.")
    if data.registration_number is not None:
        prop.registration_number = data.registration_number.strip().upper()
    if data.make_model is not None:
        prop.make_model = data.make_model.strip()
    if data.documents is not None:
        prop.documents = list(data.documents)
    prop.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_proposals", prop.id, f"Updated motor proposal {prop.proposal_number}.")
    db.commit()
    db.refresh(prop)
    return prop


def submit_proposal(db: Session, tenant_id: UUID, user_id: UUID, proposal_id: UUID) -> MotorProposal:
    prop = get_proposal(db, tenant_id, proposal_id)
    if prop.underwriting_status not in ("draft", "more_info_requested"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot submit proposal from '{prop.underwriting_status}' status.")
    prev = prop.underwriting_status
    prop.underwriting_status = "submitted"
    prop.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_proposals", prop.id, f"Submitted motor proposal {prop.proposal_number} ({prev} -> submitted).")
    db.commit()
    db.refresh(prop)
    return prop


def decide_underwriting(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    proposal_id: UUID,
    data: MotorProposalUnderwritingDecisionRequest,
) -> MotorProposal:
    prop = get_proposal(db, tenant_id, proposal_id)
    prev = prop.underwriting_status
    allowed = UW_ALLOWED_FROM.get(prev, set())
    if data.decision not in allowed:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid underwriting transition '{prev}' -> '{data.decision}'.")
    if data.decision == "rejected":
        rej = (data.rejection_reason or "").strip()
        if not rej:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="rejection_reason is required when rejecting a proposal.")
        prop.rejection_reason = rej
    prop.underwriting_status = data.decision
    prop.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_proposals", prop.id, f"Motor underwriting on {prop.proposal_number}: {prev} -> {data.decision}.")
    db.commit()
    db.refresh(prop)
    return prop


def respond_proposal_terms(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    proposal_id: UUID,
    decision: str,
    decline_reason: str | None = None,
    *,
    customer_id: UUID | None = None,
) -> MotorProposal:
    prop = get_proposal(db, tenant_id, proposal_id, customer_id=customer_id)
    if prop.underwriting_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Customer decision is not allowed until underwriting approves the proposal. (current: '{prop.underwriting_status}')",
        )
    if decision == "declined":
        reason = (decline_reason or "").strip()
        if not reason:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="decline_reason is required when declining proposal terms.")
        prop.decline_reason = reason
    else:
        prop.decline_reason = None
    prev = prop.customer_acceptance_status
    prop.customer_acceptance_status = decision
    prop.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_proposals", prop.id, f"Customer terms response on {prop.proposal_number}: {prev} -> {decision}.")
    db.commit()
    db.refresh(prop)
    return prop


# ─── Policies ───────────────────────────────────────────────────────────────
def list_policies(
    db: Session,
    tenant_id: UUID,
    *,
    status_filter: str | None = None,
    customer_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(MotorPolicy).filter(MotorPolicy.tenant_id == tenant_id, MotorPolicy.deleted_at.is_(None))
    if status_filter:
        q = q.filter(MotorPolicy.status == status_filter)
    if customer_id is not None:
        q = q.filter(MotorPolicy.customer_id == customer_id)
    return _paginate(q.order_by(MotorPolicy.created_at.desc()), page, page_size)


def get_policy(db: Session, tenant_id: UUID, policy_id: UUID, *, customer_id: UUID | None = None) -> MotorPolicy:
    q = db.query(MotorPolicy).filter(
        MotorPolicy.id == policy_id, MotorPolicy.tenant_id == tenant_id, MotorPolicy.deleted_at.is_(None)
    )
    if customer_id is not None:
        q = q.filter(MotorPolicy.customer_id == customer_id)
    pol = q.first()
    if not pol:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor policy not found.")
    return pol


def list_renewals_due(db: Session, tenant_id: UUID, *, days: int = 30, as_of: date | None = None) -> list[MotorPolicy]:
    cutoff = (as_of or date.today()) + timedelta(days=days)
    return (
        db.query(MotorPolicy)
        .filter(
            MotorPolicy.tenant_id == tenant_id,
            MotorPolicy.deleted_at.is_(None),
            MotorPolicy.status.in_(("active", "grace_period")),
            MotorPolicy.end_date <= cutoff,
        )
        .order_by(MotorPolicy.end_date.asc())
        .all()
    )


def issue_policy(db: Session, tenant_id: UUID, user_id: UUID, payload: MotorPolicyIssueRequest) -> MotorPolicy:
    prop = get_proposal(db, tenant_id, payload.proposal_id)
    if prop.underwriting_status != "approved":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Proposal must be 'approved' before issuing a policy (current: '{prop.underwriting_status}').")
    if prop.customer_acceptance_status != "accepted":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Customer must accept proposal terms before issuance (current: '{prop.customer_acceptance_status}').")
    if db.query(MotorPolicy.id).filter(MotorPolicy.proposal_id == prop.id, MotorPolicy.deleted_at.is_(None)).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A motor policy already exists for this proposal.")

    plan = db.query(MotorPlan).filter(MotorPlan.id == prop.plan_id, MotorPlan.tenant_id == tenant_id).first()
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor plan not found.")

    start_dt = payload.start_date or date.today()
    end_dt = _add_years(start_dt, 1)
    pol = MotorPolicy(
        tenant_id=tenant_id,
        policy_number=_gen_number("MTPOL"),
        proposal_id=prop.id,
        customer_id=prop.customer_id,
        plan_id=prop.plan_id,
        agency_id=prop.agency_id,
        vehicle_type=prop.vehicle_type,
        fuel_type=prop.fuel_type,
        cover_type=plan.cover_type,
        registration_number=prop.registration_number,
        chassis_number_masked=prop.chassis_number_masked,
        engine_number_masked=prop.engine_number_masked,
        make_model=prop.make_model,
        manufacturing_year=prop.manufacturing_year,
        engine_cc=prop.engine_cc,
        zone=prop.zone,
        idv_amount=prop.idv_amount,
        ncb_percent=prop.ncb_percent,
        compulsory_deductible=plan.compulsory_deductible,
        selected_addons=list(prop.selected_addons or []),
        exclusions=payload.exclusions if payload.exclusions is not None else plan.exclusions,
        annual_premium=prop.final_annual_premium,
        start_date=start_dt,
        end_date=end_dt,
        free_look_end_date=start_dt + timedelta(days=15),
        grace_period_end_date=end_dt + timedelta(days=30),
        status="pending_payment",
        payment_status="pending",
        policy_documents=[],
    )
    db.add(pol)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Motor policy already exists for this proposal.")
    log_audit(db, tenant_id, user_id, "CREATE", "motor_policies", pol.id, f"Issued motor policy {pol.policy_number}.")
    db.commit()
    db.refresh(pol)
    return pol


def free_look_cancel_policy(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    policy_id: UUID,
    reason: str,
    cancel_date: date | None = None,
    *,
    customer_id: UUID | None = None,
) -> MotorPolicy:
    pol = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    if not (reason or "").strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Cancellation reason is required.")
    if pol.status != "active":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Free-look cancel allowed only on 'active' policies (current: '{pol.status}').")
    ref_dt = cancel_date or date.today()
    if pol.free_look_end_date is not None and ref_dt > pol.free_look_end_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Free-look window ended on {pol.free_look_end_date.isoformat()}.")
    pol.status = "cancelled"
    pol.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_policies", pol.id, f"Free-look cancelled motor policy {pol.policy_number}.")
    db.commit()
    db.refresh(pol)
    return pol


def renew_policy(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    policy_id: UUID,
    renewal_date: date | None = None,
    idv_amount: Decimal | None = None,
    *,
    customer_id: UUID | None = None,
) -> MotorPolicy:
    old = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    if old.status not in ("active", "grace_period"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Only 'active' or 'grace_period' motor policies can be renewed (current: '{old.status}').")

    # Settled OD claims (accident, theft, natural_calamity) reset NCB; third_party does NOT!
    has_od_claim = (
        db.query(MotorClaim.id)
        .filter(
            MotorClaim.tenant_id == tenant_id,
            MotorClaim.policy_id == old.id,
            MotorClaim.claim_type.in_(("accident", "theft", "natural_calamity")),
            MotorClaim.status == "settled",
            MotorClaim.deleted_at.is_(None),
        )
        .first()
        is not None
    )
    new_ncb = next_ncb_percent(int(old.ncb_percent or 0), has_settled_od_claim=has_od_claim)
    start_dt = renewal_date or (old.end_date + timedelta(days=1))
    end_dt = _add_years(start_dt, 1)
    target_idv = _q2(Decimal(str(idv_amount if idv_amount is not None else old.idv_amount)))

    # Carry forward active add-ons from the expiring policy into the renewal quote
    from app.models.motor import MotorPlanAddon

    carried_addon_ids: list[UUID] = []
    seen_ids: set[UUID] = set()
    active_addons = (
        db.query(MotorPlanAddon)
        .filter(
            MotorPlanAddon.tenant_id == tenant_id,
            MotorPlanAddon.plan_id == old.plan_id,
            MotorPlanAddon.is_active.is_(True),
            MotorPlanAddon.deleted_at.is_(None),
        )
        .all()
    )
    active_by_id = {a.id: a for a in active_addons}
    active_by_code = {a.addon_code: a for a in active_addons}
    for entry in old.selected_addons or []:
        resolved_id: UUID | None = None
        if isinstance(entry, dict):
            raw_id = entry.get("addon_id")
            if raw_id:
                try:
                    cand = UUID(str(raw_id))
                    if cand in active_by_id:
                        resolved_id = cand
                except (ValueError, TypeError):
                    pass
            if resolved_id is None and entry.get("addon_code") in active_by_code:
                resolved_id = active_by_code[entry["addon_code"]].id
        elif isinstance(entry, str) and entry in active_by_code:
            resolved_id = active_by_code[entry].id
        if resolved_id is not None and resolved_id not in seen_ids:
            carried_addon_ids.append(resolved_id)
            seen_ids.add(resolved_id)

    quote = price_motor_plan_from_db(
        db,
        tenant_id=tenant_id,
        plan_id=old.plan_id,
        vehicle_type=old.vehicle_type,
        fuel_type=old.fuel_type,
        engine_cc=old.engine_cc,
        manufacturing_year=old.manufacturing_year,
        zone=old.zone,
        idv_amount=target_idv,
        ncb_percent=new_ncb,
        selected_addon_ids=carried_addon_ids or None,
        as_of=start_dt,
    )

    new_prop = MotorProposal(
        tenant_id=tenant_id,
        proposal_number=_gen_number("MTPREN"),
        customer_id=old.customer_id,
        plan_id=old.plan_id,
        agency_id=old.agency_id,
        created_by_user_id=user_id,
        vehicle_type=old.vehicle_type,
        fuel_type=old.fuel_type,
        registration_number=old.registration_number,
        chassis_number_masked=old.chassis_number_masked,
        engine_number_masked=old.engine_number_masked,
        make_model=old.make_model,
        manufacturing_year=old.manufacturing_year,
        engine_cc=old.engine_cc,
        zone=old.zone,
        idv_amount=target_idv,
        ncb_percent=new_ncb,
        selected_addons=list(quote["selected_addons"]),
        tp_premium=quote["tp_premium"],
        od_premium=quote["od_premium"],
        ncb_discount_amount=quote["ncb_discount_amount"],
        addons_total=quote["addons_total"],
        gst_amount=quote["gst_amount"],
        final_annual_premium=quote["total_payable"],
        underwriting_status="approved",
        customer_acceptance_status="accepted",
    )
    db.add(new_prop)
    db.flush()

    new_pol = MotorPolicy(
        tenant_id=tenant_id,
        policy_number=_gen_number("MTPOL"),
        proposal_id=new_prop.id,
        renewal_of_policy_id=old.id,
        customer_id=old.customer_id,
        plan_id=old.plan_id,
        agency_id=old.agency_id,
        vehicle_type=old.vehicle_type,
        fuel_type=old.fuel_type,
        cover_type=old.cover_type,
        registration_number=old.registration_number,
        chassis_number_masked=old.chassis_number_masked,
        engine_number_masked=old.engine_number_masked,
        make_model=old.make_model,
        manufacturing_year=old.manufacturing_year,
        engine_cc=old.engine_cc,
        zone=old.zone,
        idv_amount=target_idv,
        ncb_percent=new_ncb,
        compulsory_deductible=old.compulsory_deductible,
        selected_addons=list(quote["selected_addons"]),
        exclusions=list(old.exclusions) if old.exclusions else None,
        annual_premium=quote["total_payable"],
        start_date=start_dt,
        end_date=end_dt,
        free_look_end_date=start_dt + timedelta(days=15),
        grace_period_end_date=end_dt + timedelta(days=30),
        status="pending_payment",
        payment_status="pending",
        policy_documents=[],
    )
    db.add(new_pol)
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "motor_policies", new_pol.id, f"Renewed motor policy {old.policy_number} -> {new_pol.policy_number} (ncb={new_ncb}%).")
    db.commit()
    db.refresh(new_pol)
    return new_pol


# ─── Payments & Commissions ─────────────────────────────────────────────────
def _accrue_motor_commission(db: Session, tenant_id: UUID, user_id: UUID | None, pol: MotorPolicy, pmt: MotorPolicyPayment) -> None:
    if pol.agency_id is None:
        return
    exists = (
        db.query(MotorCommissionLedger.id)
        .filter(MotorCommissionLedger.tenant_id == tenant_id, MotorCommissionLedger.payment_id == pmt.id, MotorCommissionLedger.deleted_at.is_(None))
        .first()
    )
    if exists:
        return
    plan = db.query(MotorPlan).filter(MotorPlan.id == pol.plan_id, MotorPlan.tenant_id == tenant_id).first()
    gst_pct = Decimal(str(plan.gst_percent or 0)) if plan else Decimal("18.00")
    ex_gst = _q2(Decimal(str(pmt.amount)) / (Decimal("1.00") + gst_pct / Decimal("100.00")))
    rate_pct = Decimal("10.00")
    comm_amt = _q2(ex_gst * (rate_pct / Decimal("100.00")))
    db.add(
        MotorCommissionLedger(
            tenant_id=tenant_id,
            policy_id=pol.id,
            payment_id=pmt.id,
            agency_id=pol.agency_id,
            commission_rate_percent=rate_pct,
            base_ex_gst_amount=ex_gst,
            commission_amount=comm_amt,
            status="pending",
            created_by_user_id=user_id,
        )
    )


def verify_policy_payment(
    db: Session, tenant_id: UUID, user_id: UUID, policy_id: UUID, payload: MotorPolicyVerifyPaymentRequest
) -> MotorPolicy:
    pol = get_policy(db, tenant_id, policy_id)
    if pol.status == "cancelled":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot verify payment on a cancelled policy.")
    now = utcnow_naive()
    pending_payments = (
        db.query(MotorPolicyPayment)
        .filter(
            MotorPolicyPayment.tenant_id == tenant_id,
            MotorPolicyPayment.policy_id == pol.id,
            MotorPolicyPayment.status == "under_verification",
            MotorPolicyPayment.deleted_at.is_(None),
        )
        .order_by(MotorPolicyPayment.created_at.desc())
        .all()
    )
    if payload.decision == "verified":
        pol.payment_status = "verified"
        if pol.status in ("pending_payment", "grace_period"):
            pol.status = "active"
        for pmt in pending_payments:
            pmt.status = "verified"
            pmt.rejection_reason = None
            pmt.verified_by_user_id = user_id
            pmt.verified_at = now
            pmt.updated_at = now
            _accrue_motor_commission(db, tenant_id, user_id, pol, pmt)
    else:
        rej = (payload.rejection_reason or "").strip()
        if not rej:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="rejection_reason is required when rejecting a payment.")
        pol.payment_status = "rejected"
        for pmt in pending_payments:
            pmt.status = "rejected"
            pmt.rejection_reason = rej
            pmt.verified_by_user_id = user_id
            pmt.verified_at = now
            pmt.updated_at = now
    pol.updated_at = now
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_policies", pol.id, f"Payment {payload.decision} on motor policy {pol.policy_number}.")
    db.commit()
    db.refresh(pol)
    return pol


def list_policy_payments(db: Session, tenant_id: UUID, policy_id: UUID) -> list[MotorPolicyPayment]:
    get_policy(db, tenant_id, policy_id)
    return (
        db.query(MotorPolicyPayment)
        .filter(MotorPolicyPayment.tenant_id == tenant_id, MotorPolicyPayment.policy_id == policy_id, MotorPolicyPayment.deleted_at.is_(None))
        .order_by(MotorPolicyPayment.created_at.desc())
        .all()
    )


def record_policy_payment(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    policy_id: UUID,
    payload: MotorPolicyPaymentCreate,
    *,
    customer_id: UUID | None = None,
) -> MotorPolicyPayment:
    pol = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    if pol.status == "cancelled":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot record payment on a cancelled policy.")
    if pol.payment_status == "verified":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Policy payment is already verified.")
    tx_ref = (payload.transaction_reference or "").strip()
    if tx_ref:
        dup = (
            db.query(MotorPolicyPayment.id)
            .filter(
                MotorPolicyPayment.tenant_id == tenant_id,
                MotorPolicyPayment.transaction_reference == tx_ref,
                MotorPolicyPayment.status.in_(("under_verification", "verified")),
                MotorPolicyPayment.deleted_at.is_(None),
            )
            .first()
        )
        if dup:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Duplicate transaction_reference '{tx_ref}' already exists for this tenant.",
            )
    pmt = MotorPolicyPayment(
        tenant_id=tenant_id,
        policy_id=pol.id,
        amount=_q2(payload.amount),
        currency=(payload.currency or "INR").upper(),
        payment_mode=payload.payment_mode,
        transaction_reference=tx_ref,
        payment_date=payload.payment_date or date.today(),
        receipt_url=payload.receipt_url,
        status="under_verification",
        recorded_by_user_id=user_id,
        notes=payload.notes,
    )
    db.add(pmt)
    pol.payment_status = "under_verification"
    pol.updated_at = utcnow_naive()
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "motor_policy_payments", pmt.id, f"Recorded {pmt.payment_mode} payment on motor policy {pol.policy_number}.")
    db.commit()
    db.refresh(pmt)
    return pmt


def verify_payment_entry(
    db: Session, tenant_id: UUID, user_id: UUID, payment_id: UUID, payload: MotorPolicyPaymentVerifyRequest
) -> MotorPolicyPayment:
    pmt = (
        db.query(MotorPolicyPayment)
        .filter(MotorPolicyPayment.id == payment_id, MotorPolicyPayment.tenant_id == tenant_id, MotorPolicyPayment.deleted_at.is_(None))
        .first()
    )
    if not pmt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor payment not found.")
    if pmt.status != "under_verification":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Payment is already '{pmt.status}'.")
    pol = get_policy(db, tenant_id, pmt.policy_id)
    now = utcnow_naive()
    if payload.decision == "rejected":
        rej = (payload.rejection_reason or "").strip()
        if not rej:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="rejection_reason is required when rejecting a payment.")
        pmt.rejection_reason = rej
        pmt.status = "rejected"
        pol.payment_status = "rejected"
    else:
        pmt.status = "verified"
        pmt.rejection_reason = None
        pol.payment_status = "verified"
        if pol.status in ("pending_payment", "grace_period"):
            pol.status = "active"
        _accrue_motor_commission(db, tenant_id, user_id, pol, pmt)
    pmt.verified_by_user_id = user_id
    pmt.verified_at = now
    if payload.notes is not None:
        pmt.notes = payload.notes
    pmt.updated_at = now
    pol.updated_at = now
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_policy_payments", pmt.id, f"Payment {payload.decision} on motor policy {pol.policy_number}.")
    db.commit()
    db.refresh(pmt)
    return pmt


def list_commission_ledger(
    db: Session, tenant_id: UUID, *, policy_id: UUID | None = None, status_filter: str | None = None
) -> list[MotorCommissionLedger]:
    q = db.query(MotorCommissionLedger).filter(MotorCommissionLedger.tenant_id == tenant_id, MotorCommissionLedger.deleted_at.is_(None))
    if policy_id is not None:
        q = q.filter(MotorCommissionLedger.policy_id == policy_id)
    if status_filter:
        q = q.filter(MotorCommissionLedger.status == status_filter)
    return q.order_by(MotorCommissionLedger.created_at.desc()).all()


def payout_commission_ledger(
    db: Session, tenant_id: UUID, user_id: UUID, ledger_id: UUID, payout_reference: str
) -> MotorCommissionLedger:
    row = (
        db.query(MotorCommissionLedger)
        .filter(MotorCommissionLedger.id == ledger_id, MotorCommissionLedger.tenant_id == tenant_id, MotorCommissionLedger.deleted_at.is_(None))
        .first()
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor commission ledger entry not found.")
    if row.status == "paid":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Commission is already paid.")
    now = utcnow_naive()
    row.status = "paid"
    row.payout_reference = payout_reference.strip()
    row.paid_at = now
    row.updated_at = now
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_commission_ledger", row.id, f"Paid motor commission {row.commission_amount} (ref={row.payout_reference}).")
    db.commit()
    db.refresh(row)
    return row


# ─── Endorsements ───────────────────────────────────────────────────────────
def create_endorsement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    policy_id: UUID,
    endorsement_type: str,
    payload_data: dict,
    *,
    source: str,
    customer_id: UUID | None = None,
) -> MotorPolicyEndorsement:
    pol = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    end = MotorPolicyEndorsement(
        tenant_id=tenant_id,
        endorsement_number=_gen_number("MTEND"),
        policy_id=pol.id,
        customer_id=pol.customer_id,
        source=source,
        endorsement_type=endorsement_type,
        payload=payload_data or {},
        status="requested",
        requested_by_user_id=user_id,
    )
    db.add(end)
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "motor_policy_endorsements", end.id, f"Created motor endorsement {end.endorsement_number} ({endorsement_type}).")
    db.commit()
    db.refresh(end)
    return end


def list_endorsements(
    db: Session,
    tenant_id: UUID,
    *,
    policy_id: UUID | None = None,
    status_filter: str | None = None,
    customer_id: UUID | None = None,
) -> list[MotorPolicyEndorsement]:
    q = db.query(MotorPolicyEndorsement).filter(MotorPolicyEndorsement.tenant_id == tenant_id, MotorPolicyEndorsement.deleted_at.is_(None))
    if policy_id is not None:
        q = q.filter(MotorPolicyEndorsement.policy_id == policy_id)
    if status_filter:
        q = q.filter(MotorPolicyEndorsement.status == status_filter)
    if customer_id is not None:
        q = q.filter(MotorPolicyEndorsement.customer_id == customer_id)
    return q.order_by(MotorPolicyEndorsement.created_at.desc()).all()


def decide_endorsement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    endorsement_id: UUID,
    decision: str,
    rejection_reason: str | None = None,
) -> MotorPolicyEndorsement:
    end = (
        db.query(MotorPolicyEndorsement)
        .filter(MotorPolicyEndorsement.id == endorsement_id, MotorPolicyEndorsement.tenant_id == tenant_id, MotorPolicyEndorsement.deleted_at.is_(None))
        .first()
    )
    if not end:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor endorsement not found.")
    if end.status != "requested":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Endorsement is already '{end.status}'.")
    now = utcnow_naive()
    if decision == "rejected":
        rej = (rejection_reason or "").strip()
        if not rej:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="rejection_reason is required when rejecting an endorsement.")
        end.rejection_reason = rej
    else:
        end.rejection_reason = None
        pol = get_policy(db, tenant_id, end.policy_id)
        if end.endorsement_type == "ncb_correction" and "ncb_percent" in end.payload:
            new_ncb = int(end.payload["ncb_percent"])
            if new_ncb not in VALID_NCB_VALUES:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Invalid ncb_percent '{new_ncb}'.")
            pol.ncb_percent = new_ncb
            pol.updated_at = now
        elif end.endorsement_type == "ownership_transfer" and end.payload.get("new_customer_id"):
            new_cid = UUID(str(end.payload["new_customer_id"]))
            exists = db.query(InsCustomer.id).filter(InsCustomer.id == new_cid, InsCustomer.tenant_id == tenant_id, InsCustomer.deleted_at.is_(None)).first()
            if not exists:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target customer not found.")
            pol.customer_id = new_cid
            pol.updated_at = now
    end.status = decision
    end.decided_by_user_id = user_id
    end.decided_at = now
    end.updated_at = now
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_policy_endorsements", end.id, f"Motor endorsement {end.endorsement_number}: {decision}.")
    db.commit()
    db.refresh(end)
    return end


# ─── Schedule PDF ───────────────────────────────────────────────────────────
def get_policy_schedule_pdf_bytes(
    db: Session, tenant_id: UUID, policy_id: UUID, *, customer_id: UUID | None = None
) -> tuple[bytes, str]:
    pol = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    plan = db.query(MotorPlan).filter(MotorPlan.id == pol.plan_id, MotorPlan.tenant_id == tenant_id).first()
    cust = db.query(InsCustomer).filter(InsCustomer.id == pol.customer_id, InsCustomer.tenant_id == tenant_id).first()
    profile = db.query(InsInsurerProfile).filter(InsInsurerProfile.tenant_id == tenant_id).first()
    insurer_name = profile.company_name if profile else "SCuilONE Motor Insurance"
    irdai_no = profile.irdai_registration_no if profile else "-"

    sections = [
        (
            "Insurer & Policyholder",
            [
                ("Insurer", f"{insurer_name} (IRDAI: {irdai_no})"),
                ("Policy Number", pol.policy_number),
                ("Plan", f"{plan.name} ({plan.plan_code})" if plan else "-"),
                ("Cover Type", pol.cover_type),
                ("Status / Payment", f"{pol.status} / {pol.payment_status}"),
                ("Policyholder", cust.full_name if cust else "-"),
            ],
        ),
        (
            "Vehicle Details",
            [
                ("Registration Number", pol.registration_number),
                ("Make / Model", pol.make_model),
                ("Vehicle Type / Fuel", f"{pol.vehicle_type} / {pol.fuel_type}"),
                ("Manufacturing Year / CC", f"{pol.manufacturing_year} / {pol.engine_cc} cc"),
                ("Zone", pol.zone),
                ("Chassis / Engine (Masked)", f"{pol.chassis_number_masked or '-'} / {pol.engine_number_masked or '-'}"),
            ],
        ),
        (
            "Coverage & Premium Summary",
            [
                ("IDV Amount", _fmt_money(pol.idv_amount)),
                ("NCB Percent", f"{pol.ncb_percent}%"),
                ("Compulsory Deductible", _fmt_money(pol.compulsory_deductible)),
                ("Annual Premium (incl. GST)", _fmt_money(pol.annual_premium)),
                ("Coverage Period", f"{_fmt_date(pol.start_date)} to {_fmt_date(pol.end_date)}"),
                ("Free-Look End Date", _fmt_date(pol.free_look_end_date)),
                ("Grace Period End Date", _fmt_date(pol.grace_period_end_date)),
            ],
        ),
    ]
    addon_rows = [
        [str(a.get("name", "-")), str(a.get("addon_code", "-")), _fmt_money(a.get("amount", 0))]
        for a in (pol.selected_addons or [])
    ] or [["None", "-", "-"]]

    pdf_bytes = _build_pdf(
        title="Motor Insurance Policy Schedule",
        subtitle=f"{insurer_name} — {pol.policy_number}",
        sections=sections,
        tables=[("Selected Add-ons", ["Add-on", "Code", "Amount"], addon_rows)],
        footer_notes=["System-generated Motor Insurance Policy Schedule. Chassis & engine numbers masked."],
    )
    safe_num = (pol.policy_number or str(pol.id)).replace(" ", "_")
    return pdf_bytes, f"{safe_num}_motor_schedule.pdf"
