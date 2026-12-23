"""Travel Insurance Proposals, Underwriting, Policies, Payments, Commissions, Endorsements & Schedule PDF."""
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
from app.models.travel import (
    TrvAuditLog,
    TrvCommission,
    TrvPlan,
    TrvPlanAddon,
    TrvPolicy,
    TrvPolicyEndorsement,
    TrvPolicyPayment,
    TrvProposal,
)
from app.schemas.travel import (
    TrvPolicyIssueRequest,
    TrvPolicyPaymentCreate,
    TrvPolicyPaymentVerifyRequest,
    TrvProposalCreate,
    TrvProposalUnderwritingDecisionRequest,
    TrvProposalUpdate,
)
from app.services.audit_service import log_audit
from app.services.insurance_pdf_service import _build_pdf, _fmt_date, _fmt_money
from app.services.travel_quote_service import mask_passport, price_travel_plan_from_db

TWO_DP = Decimal("0.01")

UW_ALLOWED_FROM = {
    "submitted": {"under_review", "more_info_requested", "approved", "rejected"},
    "under_review": {"more_info_requested", "approved", "rejected"},
    "more_info_requested": {"under_review", "approved", "rejected"},
}


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _gen_number(prefix: str) -> str:
    return f"{prefix}-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def _paginate(query, page: int, page_size: int) -> dict:
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    pages = max(1, math.ceil(total / page_size)) if total else 1
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages}


def _trv_audit(db: Session, tenant_id: UUID, actor_user_id: UUID | None, action: str, entity_type: str, entity_id: UUID | None, note: str) -> None:
    db.add(TrvAuditLog(tenant_id=tenant_id, actor_user_id=actor_user_id, action=action, entity_type=entity_type, entity_id=entity_id, note=note))
    log_audit(db, tenant_id, actor_user_id, action, entity_type, entity_id, note)


def _mask_travelers(raw_list: list) -> list[dict]:
    out: list[dict] = []
    for t in raw_list:
        d = t.model_dump() if hasattr(t, "model_dump") else dict(t)
        raw_pass = d.pop("passport_number", None)
        masked = mask_passport(raw_pass) if raw_pass else d.get("passport_number_masked")
        out.append(
            {
                "full_name": str(d.get("full_name", "")).strip(),
                "age": int(d.get("age", 0)),
                "passport_number_masked": masked,
                "dob": d["dob"].isoformat() if isinstance(d.get("dob"), date) else d.get("dob"),
                "gender": d.get("gender"),
            }
        )
    return out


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
    q = db.query(TrvProposal).filter(TrvProposal.tenant_id == tenant_id, TrvProposal.deleted_at.is_(None))
    if underwriting_status:
        q = q.filter(TrvProposal.underwriting_status == underwriting_status)
    if customer_id is not None:
        q = q.filter(TrvProposal.customer_id == customer_id)
    return _paginate(q.order_by(TrvProposal.created_at.desc()), page, page_size)


def get_proposal(db: Session, tenant_id: UUID, proposal_id: UUID, *, customer_id: UUID | None = None) -> TrvProposal:
    q = db.query(TrvProposal).filter(TrvProposal.id == proposal_id, TrvProposal.tenant_id == tenant_id, TrvProposal.deleted_at.is_(None))
    if customer_id is not None:
        q = q.filter(TrvProposal.customer_id == customer_id)
    prop = q.first()
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel proposal not found.")
    return prop


def create_proposal(db: Session, tenant_id: UUID, user_id: UUID, data: TrvProposalCreate) -> TrvProposal:
    cust = db.query(InsCustomer.id).filter(InsCustomer.id == data.customer_id, InsCustomer.tenant_id == tenant_id, InsCustomer.deleted_at.is_(None)).first()
    if not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance customer not found.")

    ages = [t.age for t in data.travelers]
    quote = price_travel_plan_from_db(
        db, tenant_id=tenant_id, plan_id=data.plan_id,
        trip_type=data.trip_type, region=data.region,
        trip_start_date=data.trip_start_date, trip_end_date=data.trip_end_date,
        traveler_ages=ages, selected_addon_ids=data.selected_addon_ids, as_of=data.as_of,
    )

    prop = TrvProposal(
        tenant_id=tenant_id,
        proposal_number=_gen_number("TRPROP"),
        customer_id=data.customer_id,
        plan_id=data.plan_id,
        agency_id=data.agency_id,
        created_by_user_id=user_id,
        trip_type=data.trip_type,
        region=data.region,
        destination_country=data.destination_country.strip(),
        trip_start_date=data.trip_start_date,
        trip_end_date=data.trip_end_date,
        trip_days=quote["trip_days"],
        travelers=_mask_travelers(data.travelers),
        selected_addons=quote["selected_addons"],
        base_premium=quote["base_premium"],
        addons_total=quote["addons_total"],
        gst_amount=quote["gst_amount"],
        final_premium=quote["total_payable"],
        documents=list(data.documents or []),
        underwriting_status="draft",
        customer_acceptance_status="pending",
    )
    db.add(prop)
    db.flush()
    _trv_audit(db, tenant_id, user_id, "CREATE", "trv_proposals", prop.id, f"Created travel proposal {prop.proposal_number}.")
    db.commit()
    db.refresh(prop)
    return prop


def update_proposal(db: Session, tenant_id: UUID, user_id: UUID, proposal_id: UUID, data: TrvProposalUpdate) -> TrvProposal:
    prop = get_proposal(db, tenant_id, proposal_id)
    if prop.underwriting_status not in ("draft", "more_info_requested"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Proposal cannot be edited in '{prop.underwriting_status}' status.")
    if data.destination_country is not None:
        prop.destination_country = data.destination_country.strip()
    if data.documents is not None:
        prop.documents = list(data.documents)
    prop.updated_at = utcnow_naive()
    _trv_audit(db, tenant_id, user_id, "UPDATE", "trv_proposals", prop.id, f"Updated travel proposal {prop.proposal_number}.")
    db.commit()
    db.refresh(prop)
    return prop


def submit_proposal(db: Session, tenant_id: UUID, user_id: UUID, proposal_id: UUID) -> TrvProposal:
    prop = get_proposal(db, tenant_id, proposal_id)
    if prop.underwriting_status not in ("draft", "more_info_requested"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot submit proposal from '{prop.underwriting_status}' status.")
    prev = prop.underwriting_status
    prop.underwriting_status = "submitted"
    prop.updated_at = utcnow_naive()
    _trv_audit(db, tenant_id, user_id, "UPDATE", "trv_proposals", prop.id, f"Submitted travel proposal {prop.proposal_number} ({prev} -> submitted).")
    db.commit()
    db.refresh(prop)
    return prop


def decide_underwriting(db: Session, tenant_id: UUID, user_id: UUID, proposal_id: UUID, data: TrvProposalUnderwritingDecisionRequest) -> TrvProposal:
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
    _trv_audit(db, tenant_id, user_id, "UPDATE", "trv_proposals", prop.id, f"Travel underwriting on {prop.proposal_number}: {prev} -> {data.decision}.")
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
) -> TrvProposal:
    prop = get_proposal(db, tenant_id, proposal_id, customer_id=customer_id)
    if prop.underwriting_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Customer decision is not allowed until underwriting approves the proposal.",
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
    _trv_audit(db, tenant_id, user_id, "UPDATE", "trv_proposals", prop.id, f"Customer terms response on {prop.proposal_number}: {prev} -> {decision}.")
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
    q = db.query(TrvPolicy).filter(TrvPolicy.tenant_id == tenant_id, TrvPolicy.deleted_at.is_(None))
    if status_filter:
        q = q.filter(TrvPolicy.status == status_filter)
    if customer_id is not None:
        q = q.filter(TrvPolicy.customer_id == customer_id)
    return _paginate(q.order_by(TrvPolicy.created_at.desc()), page, page_size)


def get_policy(db: Session, tenant_id: UUID, policy_id: UUID, *, customer_id: UUID | None = None) -> TrvPolicy:
    q = db.query(TrvPolicy).filter(TrvPolicy.id == policy_id, TrvPolicy.tenant_id == tenant_id, TrvPolicy.deleted_at.is_(None))
    if customer_id is not None:
        q = q.filter(TrvPolicy.customer_id == customer_id)
    pol = q.first()
    if not pol:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel policy not found.")
    return pol


def issue_policy(db: Session, tenant_id: UUID, user_id: UUID, payload: TrvPolicyIssueRequest) -> TrvPolicy:
    prop = get_proposal(db, tenant_id, payload.proposal_id)
    if prop.underwriting_status != "approved":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Proposal must be 'approved' before policy issuance (current: '{prop.underwriting_status}').")
    if prop.customer_acceptance_status != "accepted":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Customer must accept proposal terms before issuance (current: '{prop.customer_acceptance_status}').")
    if db.query(TrvPolicy.id).filter(TrvPolicy.proposal_id == prop.id, TrvPolicy.deleted_at.is_(None)).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A travel policy already exists for this proposal.")

    plan = db.query(TrvPlan).filter(TrvPlan.id == prop.plan_id, TrvPlan.tenant_id == tenant_id).first()
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel plan not found.")

    pol = TrvPolicy(
        tenant_id=tenant_id,
        policy_number=_gen_number("TRPOL"),
        proposal_id=prop.id,
        customer_id=prop.customer_id,
        plan_id=prop.plan_id,
        agency_id=prop.agency_id,
        trip_type=prop.trip_type,
        region=prop.region,
        destination_country=prop.destination_country,
        trip_start_date=prop.trip_start_date,
        trip_end_date=prop.trip_end_date,
        trip_days=prop.trip_days,
        currency=plan.currency,
        sum_insured_amount=plan.sum_insured_amount,
        deductible_amount=plan.deductible_amount,
        travelers=list(prop.travelers or []),
        selected_addons=list(prop.selected_addons or []),
        total_premium=prop.final_premium,
        free_look_end_date=date.today() + timedelta(days=payload.free_look_days),
        status="pending_payment",
        payment_status="pending",
        policy_documents=[],
    )
    db.add(pol)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Travel policy already exists for this proposal.")
    _trv_audit(db, tenant_id, user_id, "CREATE", "trv_policies", pol.id, f"Issued travel policy {pol.policy_number}.")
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
) -> TrvPolicy:
    pol = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    if not (reason or "").strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Cancellation reason is required.")
    if pol.status != "active":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Free-look cancel allowed only on 'active' policies (current: '{pol.status}').")
    ref_dt = cancel_date or date.today()
    if pol.free_look_end_date is not None and ref_dt > pol.free_look_end_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Free-look window ended on {pol.free_look_end_date.isoformat()}.")
    if ref_dt >= pol.trip_start_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Free-look cancellation must be requested before trip_start_date.")
    pol.status = "cancelled"
    pol.updated_at = utcnow_naive()
    _trv_audit(db, tenant_id, user_id, "UPDATE", "trv_policies", pol.id, f"Free-look cancelled travel policy {pol.policy_number}.")
    db.commit()
    db.refresh(pol)
    return pol


# ─── Payments & Commissions ─────────────────────────────────────────────────
def _accrue_travel_commission(db: Session, tenant_id: UUID, user_id: UUID | None, pol: TrvPolicy, pmt: TrvPolicyPayment) -> None:
    if pol.agency_id is None:
        return
    exists = db.query(TrvCommission.id).filter(TrvCommission.tenant_id == tenant_id, TrvCommission.payment_id == pmt.id, TrvCommission.deleted_at.is_(None)).first()
    if exists:
        return
    plan = db.query(TrvPlan).filter(TrvPlan.id == pol.plan_id, TrvPlan.tenant_id == tenant_id).first()
    gst_pct = Decimal(str(plan.gst_percent or 0)) if plan else Decimal("18.00")
    ex_gst = _q2(Decimal(str(pmt.amount)) / (Decimal("1.00") + gst_pct / Decimal("100.00")))
    rate_pct = Decimal("10.00")
    comm_amt = _q2(ex_gst * (rate_pct / Decimal("100.00")))
    db.add(
        TrvCommission(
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


def list_policy_payments(db: Session, tenant_id: UUID, policy_id: UUID) -> list[TrvPolicyPayment]:
    get_policy(db, tenant_id, policy_id)
    return (
        db.query(TrvPolicyPayment)
        .filter(TrvPolicyPayment.tenant_id == tenant_id, TrvPolicyPayment.policy_id == policy_id, TrvPolicyPayment.deleted_at.is_(None))
        .order_by(TrvPolicyPayment.created_at.desc())
        .all()
    )


def record_policy_payment(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    policy_id: UUID,
    payload: TrvPolicyPaymentCreate,
    *,
    customer_id: UUID | None = None,
) -> TrvPolicyPayment:
    pol = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    if pol.status == "cancelled":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot record payment on a cancelled policy.")
    if pol.payment_status == "verified":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Policy payment is already verified.")
    tx_ref = (payload.transaction_reference or "").strip()
    if tx_ref:
        dup = (
            db.query(TrvPolicyPayment.id)
            .filter(
                TrvPolicyPayment.tenant_id == tenant_id,
                TrvPolicyPayment.transaction_reference == tx_ref,
                TrvPolicyPayment.status.in_(("under_verification", "verified")),
                TrvPolicyPayment.deleted_at.is_(None),
            )
            .first()
        )
        if dup:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Duplicate transaction_reference '{tx_ref}' already exists for this tenant.",
            )
    pmt = TrvPolicyPayment(
        tenant_id=tenant_id,
        policy_id=pol.id,
        amount=_q2(payload.amount),
        currency=(payload.currency or pol.currency or "INR").upper(),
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
    _trv_audit(db, tenant_id, user_id, "CREATE", "trv_policy_payments", pmt.id, f"Recorded {pmt.payment_mode} payment on travel policy {pol.policy_number}.")
    db.commit()
    db.refresh(pmt)
    return pmt


def verify_payment_entry(db: Session, tenant_id: UUID, user_id: UUID, payment_id: UUID, payload: TrvPolicyPaymentVerifyRequest) -> TrvPolicyPayment:
    pmt = db.query(TrvPolicyPayment).filter(TrvPolicyPayment.id == payment_id, TrvPolicyPayment.tenant_id == tenant_id, TrvPolicyPayment.deleted_at.is_(None)).first()
    if not pmt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel payment not found.")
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
        if pol.status == "pending_payment":
            pol.status = "active"
        _accrue_travel_commission(db, tenant_id, user_id, pol, pmt)
    pmt.verified_by_user_id = user_id
    pmt.verified_at = now
    if payload.notes is not None:
        pmt.notes = payload.notes
    pmt.updated_at = now
    pol.updated_at = now
    _trv_audit(db, tenant_id, user_id, "UPDATE", "trv_policy_payments", pmt.id, f"Payment {payload.decision} on travel policy {pol.policy_number}.")
    db.commit()
    db.refresh(pmt)
    return pmt


def list_commissions(db: Session, tenant_id: UUID, *, policy_id: UUID | None = None, status_filter: str | None = None) -> list[TrvCommission]:
    q = db.query(TrvCommission).filter(TrvCommission.tenant_id == tenant_id, TrvCommission.deleted_at.is_(None))
    if policy_id is not None:
        q = q.filter(TrvCommission.policy_id == policy_id)
    if status_filter:
        q = q.filter(TrvCommission.status == status_filter)
    return q.order_by(TrvCommission.created_at.desc()).all()


def payout_commission(db: Session, tenant_id: UUID, user_id: UUID, commission_id: UUID, payout_reference: str) -> TrvCommission:
    row = db.query(TrvCommission).filter(TrvCommission.id == commission_id, TrvCommission.tenant_id == tenant_id, TrvCommission.deleted_at.is_(None)).first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel commission not found.")
    if row.status == "paid":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Commission is already paid.")
    now = utcnow_naive()
    row.status = "paid"
    row.payout_reference = payout_reference.strip()
    row.paid_at = now
    row.updated_at = now
    _trv_audit(db, tenant_id, user_id, "UPDATE", "trv_commissions", row.id, f"Paid travel commission {row.commission_amount} (ref={row.payout_reference}).")
    db.commit()
    db.refresh(row)
    return row


# ─── Endorsements ───────────────────────────────────────────────────────────
def _carry_forward_addon_ids(db: Session, tenant_id: UUID, plan_id: UUID, selected_addons: list | None) -> list[UUID]:
    active_addons = (
        db.query(TrvPlanAddon)
        .filter(TrvPlanAddon.tenant_id == tenant_id, TrvPlanAddon.plan_id == plan_id, TrvPlanAddon.is_active.is_(True), TrvPlanAddon.deleted_at.is_(None))
        .all()
    )
    by_id = {a.id: a for a in active_addons}
    by_code = {a.addon_code: a for a in active_addons}
    out: list[UUID] = []
    seen: set[UUID] = set()
    for entry in selected_addons or []:
        rid: UUID | None = None
        if isinstance(entry, dict):
            if entry.get("addon_id"):
                try:
                    c = UUID(str(entry["addon_id"]))
                    if c in by_id:
                        rid = c
                except (ValueError, TypeError):
                    pass
            if rid is None and entry.get("addon_code") in by_code:
                rid = by_code[entry["addon_code"]].id
        elif isinstance(entry, str) and entry in by_code:
            rid = by_code[entry].id
        if rid is not None and rid not in seen:
            out.append(rid)
            seen.add(rid)
    return out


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
) -> TrvPolicyEndorsement:
    pol = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    end = TrvPolicyEndorsement(
        tenant_id=tenant_id,
        endorsement_number=_gen_number("TREND"),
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
    _trv_audit(db, tenant_id, user_id, "CREATE", "trv_policy_endorsements", end.id, f"Created travel endorsement {end.endorsement_number} ({endorsement_type}).")
    db.commit()
    db.refresh(end)
    return end


def list_endorsements(
    db: Session, tenant_id: UUID, *, policy_id: UUID | None = None, status_filter: str | None = None, customer_id: UUID | None = None
) -> list[TrvPolicyEndorsement]:
    q = db.query(TrvPolicyEndorsement).filter(TrvPolicyEndorsement.tenant_id == tenant_id, TrvPolicyEndorsement.deleted_at.is_(None))
    if policy_id is not None:
        q = q.filter(TrvPolicyEndorsement.policy_id == policy_id)
    if status_filter:
        q = q.filter(TrvPolicyEndorsement.status == status_filter)
    if customer_id is not None:
        q = q.filter(TrvPolicyEndorsement.customer_id == customer_id)
    return q.order_by(TrvPolicyEndorsement.created_at.desc()).all()


def decide_endorsement(db: Session, tenant_id: UUID, user_id: UUID, endorsement_id: UUID, decision: str, rejection_reason: str | None = None) -> TrvPolicyEndorsement:
    end = db.query(TrvPolicyEndorsement).filter(TrvPolicyEndorsement.id == endorsement_id, TrvPolicyEndorsement.tenant_id == tenant_id, TrvPolicyEndorsement.deleted_at.is_(None)).first()
    if not end:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel endorsement not found.")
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
        if end.endorsement_type == "trip_extension" and end.payload.get("new_trip_end_date"):
            raw_end = end.payload["new_trip_end_date"]
            new_end = date.fromisoformat(raw_end) if isinstance(raw_end, str) else raw_end
            ages = [int(t.get("age", 30)) for t in (pol.travelers or [])] or [30]
            carried_ids = _carry_forward_addon_ids(db, tenant_id, pol.plan_id, pol.selected_addons)
            quote = price_travel_plan_from_db(
                db, tenant_id=tenant_id, plan_id=pol.plan_id,
                trip_type=pol.trip_type, region=pol.region,
                trip_start_date=pol.trip_start_date, trip_end_date=new_end,
                traveler_ages=ages, selected_addon_ids=carried_ids or None,
                as_of=pol.trip_start_date,
            )
            pol.trip_end_date = new_end
            pol.trip_days = quote["trip_days"]
            pol.selected_addons = list(quote["selected_addons"])
            pol.total_premium = quote["total_payable"]
            pol.updated_at = now
        elif end.endorsement_type == "traveler_fix" and isinstance(end.payload.get("travelers"), list):
            pol.travelers = _mask_travelers(end.payload["travelers"])
            pol.updated_at = now
    end.status = decision
    end.decided_by_user_id = user_id
    end.decided_at = now
    end.updated_at = now
    _trv_audit(db, tenant_id, user_id, "UPDATE", "trv_policy_endorsements", end.id, f"Travel endorsement {end.endorsement_number}: {decision}.")
    db.commit()
    db.refresh(end)
    return end


# ─── Schedule PDF ───────────────────────────────────────────────────────────
def get_policy_schedule_pdf_bytes(db: Session, tenant_id: UUID, policy_id: UUID, *, customer_id: UUID | None = None) -> tuple[bytes, str]:
    pol = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    plan = db.query(TrvPlan).filter(TrvPlan.id == pol.plan_id, TrvPlan.tenant_id == tenant_id).first()
    cust = db.query(InsCustomer).filter(InsCustomer.id == pol.customer_id, InsCustomer.tenant_id == tenant_id).first()
    profile = db.query(InsInsurerProfile).filter(InsInsurerProfile.tenant_id == tenant_id).first()
    insurer_name = profile.company_name if profile else "SCuilONE Travel Insurance"
    irdai_no = profile.irdai_registration_no if profile else "-"

    sections = [
        (
            "Insurer & Policy Details",
            [
                ("Insurer", f"{insurer_name} (IRDAI: {irdai_no})"),
                ("Policy Number", pol.policy_number),
                ("Plan", f"{plan.name} ({plan.plan_code})" if plan else "-"),
                ("Trip Type / Region", f"{pol.trip_type} / {pol.region}"),
                ("Destination", pol.destination_country),
                ("Status / Payment", f"{pol.status} / {pol.payment_status}"),
                ("Policyholder", cust.full_name if cust else "-"),
            ],
        ),
        (
            "Coverage & Trip Summary",
            [
                ("Trip Dates", f"{_fmt_date(pol.trip_start_date)} to {_fmt_date(pol.trip_end_date)} ({pol.trip_days} days)"),
                ("Sum Insured", f"{pol.currency} {pol.sum_insured_amount:,.2f}"),
                ("Deductible", f"{pol.currency} {pol.deductible_amount:,.2f}"),
                ("Total Premium (incl. GST)", _fmt_money(pol.total_premium)),
                ("Free-Look End Date", _fmt_date(pol.free_look_end_date)),
            ],
        ),
    ]
    traveler_rows = [
        [str(t.get("full_name", "-")), str(t.get("age", "-")), str(t.get("passport_number_masked") or "-")]
        for t in (pol.travelers or [])
    ] or [["-", "-", "-"]]
    addon_rows = [
        [str(a.get("name", "-")), str(a.get("addon_code", "-")), _fmt_money(a.get("amount", 0))]
        for a in (pol.selected_addons or [])
    ] or [["None", "-", "-"]]

    pdf_bytes = _build_pdf(
        title="Travel Insurance Policy Schedule",
        subtitle=f"{insurer_name} — {pol.policy_number}",
        sections=sections,
        tables=[
            ("Insured Travelers", ["Name", "Age", "Passport (Masked)"], traveler_rows),
            ("Selected Add-ons", ["Add-on", "Code", "Amount"], addon_rows),
        ],
        footer_notes=["System-generated Travel Insurance Policy Schedule. Passport numbers masked."],
    )
    safe_num = (pol.policy_number or str(pol.id)).replace(" ", "_")
    return pdf_bytes, f"{safe_num}_travel_schedule.pdf"
