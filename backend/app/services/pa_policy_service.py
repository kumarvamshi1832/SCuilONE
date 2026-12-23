"""Personal Accident (PA) Proposals, Underwriting, Policy Issuance (Multi-Nominee 100%) & Schedule PDF."""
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
from app.models.personal_accident import PaPlan, PaPolicy, PaPolicyNominee, PaPolicyPayment, PaProposal, PaRequirement
from app.schemas.personal_accident import (
    PaPolicyIssueRequest,
    PaPolicyPaymentCreate,
    PaPolicyPaymentVerifyRequest,
    PaPolicyVerifyPaymentRequest,
    PaProposalCreate,
    PaProposalUnderwritingDecisionRequest,
    PaProposalUpdate,
    PaRequirementCreate,
)
from app.services.audit_service import log_audit
from app.services.insurance_pdf_service import _build_pdf, _fmt_date, _fmt_money, _mask_last4
from app.services.pa_quote_service import compute_age, price_pa_plan_from_db

TWO_DP = Decimal("0.01")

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


def _paginate(query, page: int, page_size: int) -> dict:
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    pages = max(1, math.ceil(total / page_size)) if total else 1
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages}


def _gen_number(prefix: str) -> str:
    return f"{prefix}-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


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
    q = db.query(PaProposal).filter(PaProposal.tenant_id == tenant_id, PaProposal.deleted_at.is_(None))
    if underwriting_status:
        q = q.filter(PaProposal.underwriting_status == underwriting_status)
    if customer_id:
        q = q.filter(PaProposal.customer_id == customer_id)
    return _paginate(q.order_by(PaProposal.created_at.desc()), page, page_size)


def get_proposal(db: Session, tenant_id: UUID, proposal_id: UUID) -> PaProposal:
    prop = (
        db.query(PaProposal)
        .filter(PaProposal.id == proposal_id, PaProposal.tenant_id == tenant_id, PaProposal.deleted_at.is_(None))
        .first()
    )
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA proposal not found.")
    return prop


def create_proposal(db: Session, tenant_id: UUID, user_id: UUID, data: PaProposalCreate) -> PaProposal:
    cust = (
        db.query(InsCustomer)
        .filter(InsCustomer.id == data.customer_id, InsCustomer.tenant_id == tenant_id, InsCustomer.deleted_at.is_(None))
        .first()
    )
    if not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance customer not found.")
    if not cust.dob:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Customer date of birth is required to price a PA proposal.",
        )

    age = compute_age(cust.dob, as_of=data.as_of)
    quote = price_pa_plan_from_db(
        db,
        tenant_id=tenant_id,
        plan_id=data.plan_id,
        age=age,
        occupation_class=data.occupation_class,
        sum_insured=data.sum_insured,
    )

    prop = PaProposal(
        tenant_id=tenant_id,
        proposal_number=_gen_number("PAP"),
        customer_id=cust.id,
        plan_id=data.plan_id,
        agency_id=data.agency_id,
        created_by_user_id=user_id,
        occupation_class=data.occupation_class,
        occupation_description=data.occupation_description,
        sum_insured=quote["sum_insured"],
        base_annual_premium=quote["base_annual_premium"],
        final_annual_premium=quote["total_payable"],
        documents=data.documents,
        underwriting_status="draft",
        customer_acceptance_status="pending",
    )
    db.add(prop)
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "pa_proposals", prop.id, f"Created PA proposal {prop.proposal_number}.")
    db.commit()
    db.refresh(prop)
    return prop


def update_proposal(
    db: Session, tenant_id: UUID, user_id: UUID, proposal_id: UUID, data: PaProposalUpdate
) -> PaProposal:
    prop = get_proposal(db, tenant_id, proposal_id)
    if prop.underwriting_status not in ("draft", "more_info_requested"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Proposal cannot be edited in '{prop.underwriting_status}' status.",
        )
    if data.occupation_description is not None:
        prop.occupation_description = data.occupation_description
    if data.documents is not None:
        prop.documents = data.documents
    prop.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_proposals", prop.id, f"Updated PA proposal {prop.proposal_number}.")
    db.commit()
    db.refresh(prop)
    return prop


def submit_proposal(db: Session, tenant_id: UUID, user_id: UUID, proposal_id: UUID) -> PaProposal:
    prop = get_proposal(db, tenant_id, proposal_id)
    if prop.underwriting_status not in ("draft", "more_info_requested"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot submit proposal from '{prop.underwriting_status}' status.",
        )
    prev = prop.underwriting_status
    prop.underwriting_status = "submitted"
    prop.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_proposals", prop.id, f"Submitted PA proposal {prop.proposal_number} ({prev} -> submitted).")
    db.commit()
    db.refresh(prop)
    return prop


def decide_underwriting(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    proposal_id: UUID,
    data: PaProposalUnderwritingDecisionRequest,
) -> PaProposal:
    prop = get_proposal(db, tenant_id, proposal_id)
    prev = prop.underwriting_status
    allowed = UW_ALLOWED_FROM.get(prev, set())
    if data.decision not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid underwriting transition '{prev}' -> '{data.decision}'.",
        )
    if data.decision == "rejected":
        rej = (data.rejection_reason or "").strip()
        if not rej:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="rejection_reason is required when rejecting a proposal.",
            )
        prop.rejection_reason = rej
    prop.underwriting_status = data.decision
    prop.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_proposals", prop.id, f"PA underwriting on {prop.proposal_number}: {prev} -> {data.decision}.")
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
) -> PaProposal:
    prop = get_proposal(db, tenant_id, proposal_id)
    if customer_id is not None and prop.customer_id != customer_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA proposal not found.")
    if prop.underwriting_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Terms can be responded to only after underwriting approval (current: '{prop.underwriting_status}').",
        )
    if decision == "declined":
        reason = (decline_reason or "").strip()
        if not reason:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="decline_reason is required when declining proposal terms.",
            )
        prop.decline_reason = reason
    else:
        prop.decline_reason = None
    prev = prop.customer_acceptance_status
    prop.customer_acceptance_status = decision
    prop.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_proposals", prop.id, f"Customer terms response on {prop.proposal_number}: {prev} -> {decision}.")
    db.commit()
    db.refresh(prop)
    return prop


# ─── Policies ───────────────────────────────────────────────────────────────
def _serialize_policy(db: Session, tenant_id: UUID, pol: PaPolicy) -> dict:
    nominees = (
        db.query(PaPolicyNominee)
        .filter(
            PaPolicyNominee.tenant_id == tenant_id,
            PaPolicyNominee.policy_id == pol.id,
            PaPolicyNominee.deleted_at.is_(None),
        )
        .order_by(PaPolicyNominee.created_at.asc())
        .all()
    )
    return {
        "id": pol.id,
        "tenant_id": pol.tenant_id,
        "policy_number": pol.policy_number,
        "proposal_id": pol.proposal_id,
        "customer_id": pol.customer_id,
        "plan_id": pol.plan_id,
        "agency_id": pol.agency_id,
        "occupation_class": pol.occupation_class,
        "sum_insured": pol.sum_insured,
        "annual_premium": pol.annual_premium,
        "ptd_payout_percent": pol.ptd_payout_percent,
        "ttd_weekly_percent": pol.ttd_weekly_percent,
        "ttd_max_weeks": pol.ttd_max_weeks,
        "ppd_schedule": pol.ppd_schedule,
        "exclusions": pol.exclusions,
        "start_date": pol.start_date,
        "end_date": pol.end_date,
        "free_look_end_date": pol.free_look_end_date,
        "grace_period_end_date": pol.grace_period_end_date,
        "status": pol.status,
        "payment_status": pol.payment_status,
        "policy_documents": pol.policy_documents,
        "nominees": nominees,
        "created_at": pol.created_at,
        "updated_at": pol.updated_at,
    }


def list_policies(
    db: Session,
    tenant_id: UUID,
    *,
    status_filter: str | None = None,
    customer_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(PaPolicy).filter(PaPolicy.tenant_id == tenant_id, PaPolicy.deleted_at.is_(None))
    if status_filter:
        q = q.filter(PaPolicy.status == status_filter)
    if customer_id:
        q = q.filter(PaPolicy.customer_id == customer_id)
    res = _paginate(q.order_by(PaPolicy.created_at.desc()), page, page_size)
    res["items"] = [_serialize_policy(db, tenant_id, p) for p in res["items"]]
    return res


def get_policy(db: Session, tenant_id: UUID, policy_id: UUID, *, customer_id: UUID | None = None) -> PaPolicy:
    q = db.query(PaPolicy).filter(PaPolicy.id == policy_id, PaPolicy.tenant_id == tenant_id, PaPolicy.deleted_at.is_(None))
    if customer_id is not None:
        q = q.filter(PaPolicy.customer_id == customer_id)
    pol = q.first()
    if not pol:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA policy not found.")
    return pol


def get_policy_detail(db: Session, tenant_id: UUID, policy_id: UUID, *, customer_id: UUID | None = None) -> dict:
    return _serialize_policy(db, tenant_id, get_policy(db, tenant_id, policy_id, customer_id=customer_id))


def issue_policy(db: Session, tenant_id: UUID, user_id: UUID, payload: PaPolicyIssueRequest) -> dict:
    prop = get_proposal(db, tenant_id, payload.proposal_id)
    if prop.underwriting_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Proposal must be 'approved' before issuing a policy (current: '{prop.underwriting_status}').",
        )
    if prop.customer_acceptance_status != "accepted":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Customer must accept proposal terms before policy issuance (current: '{prop.customer_acceptance_status}').",
        )
    if db.query(PaPolicy.id).filter(PaPolicy.proposal_id == prop.id, PaPolicy.deleted_at.is_(None)).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A PA policy already exists for this proposal.")

    start_dt = payload.start_date or date.today()
    total_share = sum((_q2(n.share_percent) for n in payload.nominees), Decimal("0.00"))
    if total_share != Decimal("100.00"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Nominee share_percent total must equal 100.00 (got {total_share}).",
        )

    for n in payload.nominees:
        if n.dob is not None:
            nom_age = compute_age(n.dob, as_of=start_dt)
            if nom_age < 18 and not (n.appointee_name and n.appointee_name.strip()):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Minor nominee '{n.full_name}' (age {nom_age}) requires an appointee_name.",
                )

    plan = db.query(PaPlan).filter(PaPlan.id == prop.plan_id, PaPlan.tenant_id == tenant_id).first()
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA plan not found.")

    end_dt = _add_years(start_dt, 1)
    pol = PaPolicy(
        tenant_id=tenant_id,
        policy_number=_gen_number("PAPOL"),
        proposal_id=prop.id,
        customer_id=prop.customer_id,
        plan_id=prop.plan_id,
        agency_id=prop.agency_id,
        occupation_class=prop.occupation_class,
        sum_insured=prop.sum_insured,
        annual_premium=prop.final_annual_premium,
        ptd_payout_percent=plan.ptd_payout_percent,
        ttd_weekly_percent=plan.ttd_weekly_percent,
        ttd_max_weeks=plan.ttd_max_weeks,
        ppd_schedule=dict(plan.ppd_schedule or {}),
        exclusions=payload.exclusions if payload.exclusions is not None else plan.exclusions,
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
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="PA policy already exists for this proposal.")

    for n in payload.nominees:
        masked_acct = _mask_last4(n.bank_account_number) if n.bank_account_number else None
        if masked_acct == "-":
            masked_acct = None
        db.add(
            PaPolicyNominee(
                tenant_id=tenant_id,
                policy_id=pol.id,
                full_name=n.full_name.strip(),
                relation=n.relation.strip(),
                dob=n.dob,
                email=n.email,
                phone=n.phone,
                share_percent=_q2(n.share_percent),
                appointee_name=n.appointee_name.strip() if n.appointee_name else None,
                appointee_relation=n.appointee_relation.strip() if n.appointee_relation else None,
                bank_account_masked=masked_acct,
                bank_ifsc=n.bank_ifsc.strip().upper() if n.bank_ifsc else None,
                bank_verified=bool(n.bank_verified),
            )
        )

    log_audit(db, tenant_id, user_id, "CREATE", "pa_policies", pol.id, f"Issued PA policy {pol.policy_number} with {len(payload.nominees)} nominee(s).")
    db.commit()
    db.refresh(pol)
    return _serialize_policy(db, tenant_id, pol)


def verify_policy_payment(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    policy_id: UUID,
    payload: PaPolicyVerifyPaymentRequest,
) -> dict:
    pol = get_policy(db, tenant_id, policy_id)
    if pol.status in ("cancelled", "claimed"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot verify payment when policy status is '{pol.status}'.")
    if payload.decision == "verified":
        pol.payment_status = "verified"
        if pol.status in ("pending_payment", "grace_period"):
            pol.status = "active"
    else:
        if not (payload.rejection_reason or "").strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="rejection_reason is required when rejecting a payment.",
            )
        pol.payment_status = "rejected"
    pol.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_policies", pol.id, f"Payment {payload.decision} on PA policy {pol.policy_number} (status={pol.status}).")
    db.commit()
    db.refresh(pol)
    return _serialize_policy(db, tenant_id, pol)


# ─── Policy Payments Ledger (Parity Upgrade) ────────────────────────────────
def list_policy_payments(db: Session, tenant_id: UUID, policy_id: UUID) -> list[PaPolicyPayment]:
    get_policy(db, tenant_id, policy_id)
    return (
        db.query(PaPolicyPayment)
        .filter(
            PaPolicyPayment.tenant_id == tenant_id,
            PaPolicyPayment.policy_id == policy_id,
            PaPolicyPayment.deleted_at.is_(None),
        )
        .order_by(PaPolicyPayment.created_at.desc())
        .all()
    )


def record_policy_payment(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    policy_id: UUID,
    payload: PaPolicyPaymentCreate,
    *,
    customer_id: UUID | None = None,
) -> PaPolicyPayment:
    pol = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    if pol.status in ("cancelled", "claimed"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot record payment when policy status is '{pol.status}'.",
        )
    if pol.payment_status == "verified":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Policy payment is already verified.",
        )
    tx_ref = (payload.transaction_reference or "").strip()
    if tx_ref:
        dup = (
            db.query(PaPolicyPayment.id)
            .filter(
                PaPolicyPayment.tenant_id == tenant_id,
                PaPolicyPayment.transaction_reference == tx_ref,
                PaPolicyPayment.status.in_(("under_verification", "verified")),
                PaPolicyPayment.deleted_at.is_(None),
            )
            .first()
        )
        if dup:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Duplicate transaction_reference '{tx_ref}' already exists for this tenant.",
            )
    pmt = PaPolicyPayment(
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
    log_audit(
        db,
        tenant_id,
        user_id,
        "CREATE",
        "pa_policy_payments",
        pmt.id,
        f"Recorded {pmt.payment_mode} payment of {pmt.amount} on PA policy {pol.policy_number}.",
    )
    db.commit()
    db.refresh(pmt)
    return pmt


def verify_payment_entry(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    payment_id: UUID,
    payload: PaPolicyPaymentVerifyRequest,
) -> PaPolicyPayment:
    pmt = (
        db.query(PaPolicyPayment)
        .filter(
            PaPolicyPayment.id == payment_id,
            PaPolicyPayment.tenant_id == tenant_id,
            PaPolicyPayment.deleted_at.is_(None),
        )
        .first()
    )
    if not pmt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA payment not found.")
    if pmt.status != "under_verification":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Payment is already '{pmt.status}'.",
        )
    pol = get_policy(db, tenant_id, pmt.policy_id)
    if payload.decision == "rejected":
        rej = (payload.rejection_reason or "").strip()
        if not rej:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="rejection_reason is required when rejecting a payment.",
            )
        pmt.rejection_reason = rej
        pmt.status = "rejected"
        pol.payment_status = "rejected"
    else:
        pmt.status = "verified"
        pmt.rejection_reason = None
        pol.payment_status = "verified"
        if pol.status in ("pending_payment", "grace_period"):
            pol.status = "active"
        _accrue_pa_commission(db, tenant_id, user_id, pol, pmt)
    pmt.verified_by_user_id = user_id
    pmt.verified_at = utcnow_naive()
    if payload.notes is not None:
        pmt.notes = payload.notes
    pmt.updated_at = utcnow_naive()
    pol.updated_at = utcnow_naive()
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "pa_policy_payments",
        pmt.id,
        f"Payment {payload.decision} on PA policy {pol.policy_number} (status={pol.status}).",
    )
    db.commit()
    db.refresh(pmt)
    return pmt


# ─── Requirements (Walk-in & Portal Parity) ─────────────────────────────────
def create_requirement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    payload: PaRequirementCreate,
    *,
    source: str,
    customer_id_override: UUID | None = None,
) -> PaRequirement:
    cust_id = customer_id_override or payload.customer_id
    if not cust_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="customer_id is required.",
        )
    cust = (
        db.query(InsCustomer.id)
        .filter(
            InsCustomer.id == cust_id,
            InsCustomer.tenant_id == tenant_id,
            InsCustomer.deleted_at.is_(None),
        )
        .first()
    )
    if not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance customer not found.")
    req = PaRequirement(
        tenant_id=tenant_id,
        requirement_number=_gen_number("PAREQ"),
        customer_id=cust_id,
        source=source,
        requested_cover_amount=_q2(payload.requested_cover_amount),
        occupation_class=payload.occupation_class,
        notes=payload.notes,
        status="new",
        created_by_user_id=user_id,
    )
    db.add(req)
    db.flush()
    log_audit(
        db,
        tenant_id,
        user_id,
        "CREATE",
        "pa_requirements",
        req.id,
        f"Created PA requirement {req.requirement_number} (source={source}).",
    )
    db.commit()
    db.refresh(req)
    return req


def list_requirements(
    db: Session,
    tenant_id: UUID,
    *,
    customer_id: UUID | None = None,
    status_filter: str | None = None,
    source_filter: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(PaRequirement).filter(
        PaRequirement.tenant_id == tenant_id,
        PaRequirement.deleted_at.is_(None),
    )
    if customer_id:
        q = q.filter(PaRequirement.customer_id == customer_id)
    if status_filter:
        q = q.filter(PaRequirement.status == status_filter)
    if source_filter:
        q = q.filter(PaRequirement.source == source_filter)
    return _paginate(q.order_by(PaRequirement.created_at.desc()), page, page_size)


def get_policy_schedule_pdf_bytes(
    db: Session,
    tenant_id: UUID,
    policy_id: UUID,
    *,
    customer_id: UUID | None = None,
) -> tuple[bytes, str]:
    pol = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    plan = db.query(PaPlan).filter(PaPlan.id == pol.plan_id, PaPlan.tenant_id == tenant_id).first()
    cust = db.query(InsCustomer).filter(InsCustomer.id == pol.customer_id, InsCustomer.tenant_id == tenant_id).first()
    if not plan or not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy plan or customer not found.")

    nominees = (
        db.query(PaPolicyNominee)
        .filter(PaPolicyNominee.tenant_id == tenant_id, PaPolicyNominee.policy_id == pol.id, PaPolicyNominee.deleted_at.is_(None))
        .order_by(PaPolicyNominee.created_at.asc())
        .all()
    )
    profile = db.query(InsInsurerProfile).filter(InsInsurerProfile.tenant_id == tenant_id).first()
    insurer_name = profile.company_name if profile else "SCuilONE Personal Accident Insurance"
    irdai_no = profile.irdai_registration_no if profile else "-"

    sections = [
        (
            "Insurer & Policy Details",
            [
                ("Insurer", f"{insurer_name} (IRDAI: {irdai_no})"),
                ("Policy Number", pol.policy_number),
                ("Plan", f"{plan.name} ({plan.plan_code})"),
                ("Occupation Class", pol.occupation_class),
                ("Status / Payment", f"{pol.status} / {pol.payment_status}"),
                ("Policyholder", cust.full_name),
                ("Customer ID / PAN", f"{_mask_last4(cust.id_number_masked)} / {_mask_last4(cust.pan)}"),
            ],
        ),
        (
            "Coverage & PA Benefit Terms",
            [
                ("Sum Insured", _fmt_money(pol.sum_insured)),
                ("Annual Premium (incl. GST)", _fmt_money(pol.annual_premium)),
                ("Coverage Period", f"{_fmt_date(pol.start_date)} to {_fmt_date(pol.end_date)}"),
                ("Free-Look End Date", _fmt_date(pol.free_look_end_date)),
                ("Grace Period End Date", _fmt_date(pol.grace_period_end_date)),
                ("Accidental Death Benefit", "100% of Sum Insured"),
                ("PTD Payout Percent", f"{pol.ptd_payout_percent}%"),
                ("TTD Weekly Benefit", f"{pol.ttd_weekly_percent}% per week (max {pol.ttd_max_weeks} weeks)"),
                ("Exclusions", ", ".join(pol.exclusions) if pol.exclusions else "Standard PA policy terms"),
            ],
        ),
    ]

    ppd_rows = [[str(k), f"{v}%"] for k, v in (pol.ppd_schedule or {}).items()] or [["Standard Schedule", "-"]]
    nom_rows = [
        [n.full_name, n.relation, f"{n.share_percent}%", n.appointee_name or "-", n.bank_account_masked or "-"]
        for n in nominees
    ] or [["None", "-", "-", "-", "-"]]

    pdf_bytes = _build_pdf(
        title="Personal Accident Policy Schedule",
        subtitle=f"{insurer_name} — Policy {pol.policy_number}",
        sections=sections,
        tables=[
            ("PPD Injury Schedule", ["Injury Code", "Payout %"], ppd_rows),
            ("Registered Nominees", ["Name", "Relation", "Share", "Appointee", "Bank Account"], nom_rows),
        ],
        footer_notes=["This is a system-generated Personal Accident Policy Schedule."],
    )
    safe_num = (pol.policy_number or str(pol.id)).replace(" ", "_")
    return pdf_bytes, f"{safe_num}_pa_schedule.pdf"


def get_analytics_summary(db: Session, tenant_id: UUID) -> dict:
    from sqlalchemy import func
    from app.models.personal_accident import PaClaim

    def _pol_count(status_val: str) -> int:
        return (
            db.query(PaPolicy.id)
            .filter(PaPolicy.tenant_id == tenant_id, PaPolicy.status == status_val, PaPolicy.deleted_at.is_(None))
            .count()
        )

    sa_sum, prem_sum = (
        db.query(
            func.coalesce(func.sum(PaPolicy.sum_insured), 0),
            func.coalesce(func.sum(PaPolicy.annual_premium), 0),
        )
        .filter(PaPolicy.tenant_id == tenant_id, PaPolicy.status == "active", PaPolicy.deleted_at.is_(None))
        .first()
    )
    pending_underwriting = (
        db.query(PaProposal.id)
        .filter(
            PaProposal.tenant_id == tenant_id,
            PaProposal.underwriting_status.in_(("submitted", "under_review", "more_info_requested")),
            PaProposal.deleted_at.is_(None),
        )
        .count()
    )
    open_claims = (
        db.query(PaClaim.id)
        .filter(
            PaClaim.tenant_id == tenant_id,
            PaClaim.status.in_(("intimated", "documents_submitted", "under_review", "query_raised", "approved")),
            PaClaim.deleted_at.is_(None),
        )
        .count()
    )
    settled_sum = (
        db.query(func.coalesce(func.sum(PaClaim.payout_amount), 0))
        .filter(PaClaim.tenant_id == tenant_id, PaClaim.status == "settled", PaClaim.deleted_at.is_(None))
        .scalar()
    )
    return {
        "active_policies": _pol_count("active"),
        "pending_payment_policies": _pol_count("pending_payment"),
        "grace_period_policies": _pol_count("grace_period"),
        "lapsed_policies": _pol_count("lapsed"),
        "claimed_policies": _pol_count("claimed"),
        "total_sum_insured_active": _q2(Decimal(str(sa_sum or 0))),
        "total_annual_premium_active": _q2(Decimal(str(prem_sum or 0))),
        "pending_underwriting": int(pending_underwriting),
        "open_claims": int(open_claims),
        "settled_claims_amount": _q2(Decimal(str(settled_sum or 0))),
    }


# ─── Matching, Suggestions & Side-by-Side Comparison ────────────────────────
def _get_pa_requirement_or_404(
    db: Session, tenant_id: UUID, requirement_id: UUID, *, customer_id: UUID | None = None
) -> PaRequirement:
    q = db.query(PaRequirement).filter(
        PaRequirement.id == requirement_id,
        PaRequirement.tenant_id == tenant_id,
        PaRequirement.deleted_at.is_(None),
    )
    if customer_id is not None:
        q = q.filter(PaRequirement.customer_id == customer_id)
    req = q.first()
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA requirement not found.")
    return req


def _score_pa_plan(
    db: Session,
    tenant_id: UUID,
    plan: PaPlan,
    cust: InsCustomer,
    req: PaRequirement,
) -> dict:
    reasons: list[str] = []
    score = 0
    age = compute_age(cust.dob) if cust.dob else None
    occ_class = req.occupation_class or "class_1"
    cover = _q2(Decimal(str(req.requested_cover_amount)))

    if age is not None and plan.min_entry_age <= age <= plan.max_entry_age:
        score += 35
        reasons.append(f"Age {age} within entry range ({plan.min_entry_age}-{plan.max_entry_age})")
    allowed_sis = {_q2(Decimal(str(x))) for x in (plan.sum_insured_options or [])}
    if not allowed_sis or cover in allowed_sis:
        score += 35
        reasons.append(f"Sum insured {cover} supported")

    quoted_base = quoted_gst = quoted_total = None
    quote_error = None
    if age is None:
        quote_error = "Customer date of birth is missing."
    else:
        try:
            q = price_pa_plan_from_db(
                db,
                tenant_id=tenant_id,
                plan_id=plan.id,
                age=age,
                occupation_class=occ_class,
                sum_insured=cover,
            )
            quoted_base = q["base_annual_premium"]
            quoted_gst = q["gst_amount"]
            quoted_total = q["total_payable"]
            score += 30
            reasons.append(f"Exact rate card match for {occ_class}")
        except HTTPException as exc:
            quote_error = str(exc.detail)

    return {
        "plan_id": plan.id,
        "plan_code": plan.plan_code,
        "plan_name": plan.name,
        "match_score": min(score, 100),
        "match_reasons": reasons,
        "quoted_base_premium": quoted_base,
        "quoted_gst_amount": quoted_gst,
        "quoted_total_premium": quoted_total,
        "quote_error": quote_error,
    }


def match_plans_for_requirement(db: Session, tenant_id: UUID, requirement_id: UUID) -> list[dict]:
    req = _get_pa_requirement_or_404(db, tenant_id, requirement_id)
    cust = (
        db.query(InsCustomer)
        .filter(InsCustomer.id == req.customer_id, InsCustomer.tenant_id == tenant_id, InsCustomer.deleted_at.is_(None))
        .first()
    )
    if not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance customer not found.")
    plans = (
        db.query(PaPlan)
        .filter(PaPlan.tenant_id == tenant_id, PaPlan.status == "active", PaPlan.is_active.is_(True), PaPlan.deleted_at.is_(None))
        .all()
    )
    scored = [_score_pa_plan(db, tenant_id, p, cust, req) for p in plans]
    scored.sort(key=lambda x: (-x["match_score"], str(x["quoted_total_premium"] or "999999999")))
    return scored


def suggest_plan_for_requirement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    requirement_id: UUID,
    plan_id: UUID,
    *,
    valid_days: int = 30,
):
    from app.models.personal_accident import PaPlanSuggestion

    req = _get_pa_requirement_or_404(db, tenant_id, requirement_id)
    cust = (
        db.query(InsCustomer)
        .filter(InsCustomer.id == req.customer_id, InsCustomer.tenant_id == tenant_id, InsCustomer.deleted_at.is_(None))
        .first()
    )
    if not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance customer not found.")
    if not cust.dob:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Customer DOB is required to suggest a plan.")
    plan = (
        db.query(PaPlan)
        .filter(PaPlan.id == plan_id, PaPlan.tenant_id == tenant_id, PaPlan.deleted_at.is_(None))
        .first()
    )
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA plan not found.")

    scored = _score_pa_plan(db, tenant_id, plan, cust, req)
    quote = price_pa_plan_from_db(
        db,
        tenant_id=tenant_id,
        plan_id=plan.id,
        age=compute_age(cust.dob),
        occupation_class=req.occupation_class or "class_1",
        sum_insured=_q2(Decimal(str(req.requested_cover_amount))),
    )
    sug = PaPlanSuggestion(
        tenant_id=tenant_id,
        requirement_id=req.id,
        plan_id=plan.id,
        customer_id=cust.id,
        quoted_base_premium=quote["base_annual_premium"],
        quoted_gst_amount=quote["gst_amount"],
        quoted_total_premium=quote["total_payable"],
        match_score=scored["match_score"],
        match_reasons=scored["match_reasons"],
        status="suggested",
        expires_at=utcnow_naive() + timedelta(days=valid_days),
        suggested_by_user_id=user_id,
    )
    db.add(sug)
    if req.status == "new":
        req.status = "quoted"
        req.updated_at = utcnow_naive()
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "pa_plan_suggestions", sug.id, f"Suggested PA plan {plan.plan_code} for requirement {req.requirement_number}.")
    db.commit()
    db.refresh(sug)
    return sug


def list_suggestions_for_requirement(
    db: Session,
    tenant_id: UUID,
    requirement_id: UUID,
    *,
    customer_id: UUID | None = None,
) -> list:
    from app.models.personal_accident import PaPlanSuggestion

    _get_pa_requirement_or_404(db, tenant_id, requirement_id, customer_id=customer_id)
    return (
        db.query(PaPlanSuggestion)
        .filter(
            PaPlanSuggestion.tenant_id == tenant_id,
            PaPlanSuggestion.requirement_id == requirement_id,
            PaPlanSuggestion.deleted_at.is_(None),
        )
        .order_by(PaPlanSuggestion.created_at.desc())
        .all()
    )


def decide_suggestion(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    suggestion_id: UUID,
    decision: str,
    decline_reason: str | None = None,
    *,
    customer_id: UUID | None = None,
):
    from app.models.personal_accident import PaPlanSuggestion

    q = db.query(PaPlanSuggestion).filter(
        PaPlanSuggestion.id == suggestion_id,
        PaPlanSuggestion.tenant_id == tenant_id,
        PaPlanSuggestion.deleted_at.is_(None),
    )
    if customer_id is not None:
        q = q.filter(PaPlanSuggestion.customer_id == customer_id)
    sug = q.first()
    if not sug:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA suggestion not found.")
    if sug.status != "suggested":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Suggestion is already '{sug.status}'.")
    now = utcnow_naive()
    if decision == "accepted" and sug.expires_at is not None and sug.expires_at < now:
        sug.status = "expired"
        sug.updated_at = now
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Suggestion has expired and cannot be accepted.")
    if decision == "declined":
        reason = (decline_reason or "").strip()
        if not reason:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="decline_reason is required when declining a suggestion.")
        sug.decline_reason = reason
    else:
        sug.decline_reason = None
        req = _get_pa_requirement_or_404(db, tenant_id, sug.requirement_id)
        if req.status in ("new", "quoted"):
            req.status = "converted"
            req.updated_at = now
    sug.status = decision
    sug.decided_at = now
    sug.updated_at = now
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_plan_suggestions", sug.id, f"PA suggestion decision: {decision}.")
    db.commit()
    db.refresh(sug)
    return sug


def compare_pa_plans(db: Session, tenant_id: UUID, payload) -> dict:
    if payload.age is not None:
        age = payload.age
    elif payload.dob is not None:
        age = compute_age(payload.dob, as_of=payload.as_of)
    else:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Either age or dob is required for plan comparison.")

    items: list[dict] = []
    for pid in payload.plan_ids:
        plan = (
            db.query(PaPlan)
            .filter(PaPlan.id == pid, PaPlan.tenant_id == tenant_id, PaPlan.deleted_at.is_(None))
            .first()
        )
        if not plan:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"PA plan {pid} not found.")
        entry = {
            "plan_id": plan.id,
            "plan_code": plan.plan_code,
            "plan_name": plan.name,
            "status": plan.status,
            "entry_age_min": plan.min_entry_age,
            "entry_age_max": plan.max_entry_age,
            "ptd_payout_percent": _q2(Decimal(str(plan.ptd_payout_percent or 0))),
            "ttd_weekly_percent": _q2(Decimal(str(plan.ttd_weekly_percent or 0))),
            "ttd_max_weeks": int(plan.ttd_max_weeks or 0),
            "ppd_schedule_count": len(plan.ppd_schedule or {}),
            "base_annual_premium": None,
            "gst_percent": _q2(Decimal(str(plan.gst_percent or 0))),
            "gst_amount": None,
            "total_payable": None,
            "error": None,
        }
        try:
            q = price_pa_plan_from_db(
                db,
                tenant_id=tenant_id,
                plan_id=plan.id,
                age=age,
                occupation_class=payload.occupation_class,
                sum_insured=payload.sum_insured,
            )
            entry["base_annual_premium"] = q["base_annual_premium"]
            entry["gst_amount"] = q["gst_amount"]
            entry["total_payable"] = q["total_payable"]
        except HTTPException as exc:
            entry["error"] = str(exc.detail)
        items.append(entry)
    return {"items": items}


def compare_requirement_suggestions(
    db: Session,
    tenant_id: UUID,
    requirement_id: UUID,
    *,
    customer_id: UUID | None = None,
) -> dict:
    """Side-by-side comparison of suggested PA plans for a requirement."""
    from app.models.personal_accident import PaPlanSuggestion

    req = _get_pa_requirement_or_404(db, tenant_id, requirement_id, customer_id=customer_id)
    suggestions = (
        db.query(PaPlanSuggestion)
        .filter(
            PaPlanSuggestion.tenant_id == tenant_id,
            PaPlanSuggestion.requirement_id == req.id,
            PaPlanSuggestion.deleted_at.is_(None),
        )
        .order_by(PaPlanSuggestion.quoted_total_premium.asc(), PaPlanSuggestion.created_at.desc())
        .all()
    )
    if not suggestions:
        return {"requirement_id": str(req.id), "items": []}

    plan_ids = list({s.plan_id for s in suggestions})
    plans_by_id = {
        p.id: p
        for p in db.query(PaPlan).filter(PaPlan.tenant_id == tenant_id, PaPlan.id.in_(plan_ids)).all()
    }
    items = []
    for s in suggestions:
        p = plans_by_id.get(s.plan_id)
        if not p:
            continue
        items.append(
            {
                "suggestion_id": str(s.id),
                "plan_id": str(p.id),
                "plan_code": p.plan_code,
                "plan_name": p.name,
                "status": s.status,
                "match_score": s.match_score,
                "match_reasons": s.match_reasons or [],
                "expires_at": s.expires_at.isoformat() if s.expires_at else None,
                "quoted_base_premium": str(s.quoted_base_premium),
                "quoted_gst_amount": str(s.quoted_gst_amount),
                "quoted_total_premium": str(s.quoted_total_premium),
                "entry_age_min": p.min_entry_age,
                "entry_age_max": p.max_entry_age,
                "ptd_payout_percent": str(p.ptd_payout_percent),
                "ttd_weekly_percent": str(p.ttd_weekly_percent),
                "ttd_max_weeks": int(p.ttd_max_weeks or 0),
                "ppd_schedule_count": len(p.ppd_schedule or {}),
            }
        )
    return {"requirement_id": str(req.id), "items": items}


# ─── Full Parity: Free-Look, Renewals, Endorsements & Commissions ───────────
def _accrue_pa_commission(db: Session, tenant_id: UUID, user_id: UUID | None, pol: PaPolicy, pmt: PaPolicyPayment) -> None:
    if pol.agency_id is None:
        return
    from app.models.personal_accident import PaCommissionLedger

    exists = (
        db.query(PaCommissionLedger.id)
        .filter(
            PaCommissionLedger.tenant_id == tenant_id,
            PaCommissionLedger.payment_id == pmt.id,
            PaCommissionLedger.deleted_at.is_(None),
        )
        .first()
    )
    if exists:
        return
    plan = db.query(PaPlan).filter(PaPlan.id == pol.plan_id, PaPlan.tenant_id == tenant_id).first()
    gst_pct = Decimal(str(plan.gst_percent or 0)) if plan else Decimal("18.00")
    gst_divisor = Decimal("1.00") + (gst_pct / Decimal("100.00"))
    ex_gst = _q2(Decimal(str(pmt.amount)) / gst_divisor)
    rate_pct = Decimal("10.00")
    comm_amt = _q2(ex_gst * (rate_pct / Decimal("100.00")))
    db.add(
        PaCommissionLedger(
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


def free_look_cancel_policy(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    policy_id: UUID,
    reason: str,
    cancel_date: date | None = None,
    *,
    customer_id: UUID | None = None,
) -> dict:
    pol = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Cancellation reason is required.")
    if pol.status != "active":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Free-look cancellation allowed only on 'active' policies (current: '{pol.status}').")
    ref_date = cancel_date or date.today()
    if pol.free_look_end_date is not None and ref_date > pol.free_look_end_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Free-look window ended on {pol.free_look_end_date.isoformat()}.")
    pol.status = "cancelled"
    pol.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_policies", pol.id, f"Free-look cancelled PA policy {pol.policy_number}.")
    db.commit()
    db.refresh(pol)
    return _serialize_policy(db, tenant_id, pol)


def list_renewals_due(db: Session, tenant_id: UUID, *, days: int = 30, as_of: date | None = None) -> list[dict]:
    today = as_of or date.today()
    cutoff = today + timedelta(days=days)
    pols = (
        db.query(PaPolicy)
        .filter(
            PaPolicy.tenant_id == tenant_id,
            PaPolicy.deleted_at.is_(None),
            PaPolicy.status.in_(("active", "grace_period")),
            PaPolicy.end_date <= cutoff,
        )
        .order_by(PaPolicy.end_date.asc())
        .all()
    )
    return [_serialize_policy(db, tenant_id, p) for p in pols]


def renew_policy(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    policy_id: UUID,
    renewal_date: date | None = None,
    *,
    customer_id: UUID | None = None,
) -> dict:
    old = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    if old.status not in ("active", "grace_period"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only 'active' or 'grace_period' PA policies can be renewed (current: '{old.status}').",
        )
    start_dt = renewal_date or (old.end_date + timedelta(days=1))
    end_dt = _add_years(start_dt, 1)
    # Create a lightweight proposal record so uq_pa_policies_proposal remains unique
    new_prop = PaProposal(
        tenant_id=tenant_id,
        proposal_number=_gen_number("PAPREN"),
        customer_id=old.customer_id,
        plan_id=old.plan_id,
        agency_id=old.agency_id,
        created_by_user_id=user_id,
        occupation_class=old.occupation_class,
        sum_insured=old.sum_insured,
        base_annual_premium=old.annual_premium,
        final_annual_premium=old.annual_premium,
        underwriting_status="approved",
        customer_acceptance_status="accepted",
    )
    db.add(new_prop)
    db.flush()

    new_pol = PaPolicy(
        tenant_id=tenant_id,
        policy_number=_gen_number("PAPOL"),
        proposal_id=new_prop.id,
        customer_id=old.customer_id,
        plan_id=old.plan_id,
        agency_id=old.agency_id,
        occupation_class=old.occupation_class,
        sum_insured=old.sum_insured,
        annual_premium=old.annual_premium,
        ptd_payout_percent=old.ptd_payout_percent,
        ttd_weekly_percent=old.ttd_weekly_percent,
        ttd_max_weeks=old.ttd_max_weeks,
        ppd_schedule=dict(old.ppd_schedule or {}),
        exclusions=list(old.exclusions) if old.exclusions else None,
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

    old_noms = (
        db.query(PaPolicyNominee)
        .filter(PaPolicyNominee.tenant_id == tenant_id, PaPolicyNominee.policy_id == old.id, PaPolicyNominee.deleted_at.is_(None))
        .all()
    )
    for n in old_noms:
        db.add(
            PaPolicyNominee(
                tenant_id=tenant_id,
                policy_id=new_pol.id,
                full_name=n.full_name,
                relation=n.relation,
                dob=n.dob,
                email=n.email,
                phone=n.phone,
                share_percent=n.share_percent,
                appointee_name=n.appointee_name,
                appointee_relation=n.appointee_relation,
                bank_account_masked=n.bank_account_masked,
                bank_ifsc=n.bank_ifsc,
                bank_verified=n.bank_verified,
            )
        )
    log_audit(db, tenant_id, user_id, "CREATE", "pa_policies", new_pol.id, f"Renewed PA policy {old.policy_number} -> {new_pol.policy_number}.")
    db.commit()
    db.refresh(new_pol)
    return _serialize_policy(db, tenant_id, new_pol)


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
):
    from app.models.personal_accident import PaPolicyEndorsement

    pol = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    end = PaPolicyEndorsement(
        tenant_id=tenant_id,
        endorsement_number=_gen_number("PAEND"),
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
    log_audit(db, tenant_id, user_id, "CREATE", "pa_policy_endorsements", end.id, f"Created PA endorsement {end.endorsement_number} ({endorsement_type}).")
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
) -> list:
    from app.models.personal_accident import PaPolicyEndorsement

    q = db.query(PaPolicyEndorsement).filter(
        PaPolicyEndorsement.tenant_id == tenant_id,
        PaPolicyEndorsement.deleted_at.is_(None),
    )
    if policy_id is not None:
        q = q.filter(PaPolicyEndorsement.policy_id == policy_id)
    if status_filter:
        q = q.filter(PaPolicyEndorsement.status == status_filter)
    if customer_id is not None:
        q = q.filter(PaPolicyEndorsement.customer_id == customer_id)
    return q.order_by(PaPolicyEndorsement.created_at.desc()).all()


def decide_endorsement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    endorsement_id: UUID,
    decision: str,
    rejection_reason: str | None = None,
):
    from app.models.personal_accident import PaPolicyEndorsement

    end = (
        db.query(PaPolicyEndorsement)
        .filter(
            PaPolicyEndorsement.id == endorsement_id,
            PaPolicyEndorsement.tenant_id == tenant_id,
            PaPolicyEndorsement.deleted_at.is_(None),
        )
        .first()
    )
    if not end:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA endorsement not found.")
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
        if end.endorsement_type == "occupation_change" and end.payload.get("occupation_class"):
            new_cls = str(end.payload["occupation_class"])
            if new_cls not in ("class_1", "class_2", "class_3", "class_4"):
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid occupation_class.")
            pol.occupation_class = new_cls
            pol.updated_at = now
        if end.endorsement_type == "nominee_update" and isinstance(end.payload.get("nominees"), list):
            new_noms = end.payload["nominees"]
            total_share = sum((_q2(Decimal(str(n.get("share_percent", 0)))) for n in new_noms), Decimal("0.00"))
            if total_share != Decimal("100.00"):
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Nominee share_percent total must equal 100.00 (got {total_share}).")
            for n in new_noms:
                raw_dob = n.get("dob")
                if raw_dob:
                    d_obj = date.fromisoformat(raw_dob) if isinstance(raw_dob, str) else raw_dob
                    if compute_age(d_obj) < 18 and not (n.get("appointee_name") and str(n.get("appointee_name")).strip()):
                        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Minor nominee '{n.get('full_name')}' requires an appointee_name.")
            old_noms = (
                db.query(PaPolicyNominee)
                .filter(PaPolicyNominee.tenant_id == tenant_id, PaPolicyNominee.policy_id == end.policy_id, PaPolicyNominee.deleted_at.is_(None))
                .all()
            )
            for on in old_noms:
                on.deleted_at = now
                on.deleted_by = user_id
            for n in new_noms:
                raw_dob = n.get("dob")
                d_obj = date.fromisoformat(raw_dob) if isinstance(raw_dob, str) else raw_dob
                masked = _mask_last4(n.get("bank_account_number")) if n.get("bank_account_number") else n.get("bank_account_masked")
                if masked == "-":
                    masked = None
                db.add(
                    PaPolicyNominee(
                        tenant_id=tenant_id,
                        policy_id=end.policy_id,
                        full_name=str(n["full_name"]).strip(),
                        relation=str(n["relation"]).strip(),
                        dob=d_obj,
                        email=n.get("email"),
                        phone=n.get("phone"),
                        share_percent=_q2(Decimal(str(n["share_percent"]))),
                        appointee_name=str(n["appointee_name"]).strip() if n.get("appointee_name") else None,
                        appointee_relation=str(n["appointee_relation"]).strip() if n.get("appointee_relation") else None,
                        bank_account_masked=masked,
                        bank_ifsc=str(n["bank_ifsc"]).strip().upper() if n.get("bank_ifsc") else None,
                        bank_verified=bool(n.get("bank_verified", False)),
                    )
                )

    end.status = decision
    end.decided_by_user_id = user_id
    end.decided_at = now
    end.updated_at = now
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_policy_endorsements", end.id, f"PA endorsement {end.endorsement_number}: {decision}.")
    db.commit()
    db.refresh(end)
    return end


def list_commission_ledger(
    db: Session,
    tenant_id: UUID,
    *,
    policy_id: UUID | None = None,
    status_filter: str | None = None,
) -> list:
    from app.models.personal_accident import PaCommissionLedger

    q = db.query(PaCommissionLedger).filter(
        PaCommissionLedger.tenant_id == tenant_id,
        PaCommissionLedger.deleted_at.is_(None),
    )
    if policy_id is not None:
        q = q.filter(PaCommissionLedger.policy_id == policy_id)
    if status_filter:
        q = q.filter(PaCommissionLedger.status == status_filter)
    return q.order_by(PaCommissionLedger.created_at.desc()).all()


def payout_commission_ledger(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    ledger_id: UUID,
    payout_reference: str,
):
    from app.models.personal_accident import PaCommissionLedger

    row = (
        db.query(PaCommissionLedger)
        .filter(
            PaCommissionLedger.id == ledger_id,
            PaCommissionLedger.tenant_id == tenant_id,
            PaCommissionLedger.deleted_at.is_(None),
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA commission ledger entry not found.")
    if row.status == "paid":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Commission is already paid.")
    now = utcnow_naive()
    row.status = "paid"
    row.payout_reference = payout_reference.strip()
    row.paid_at = now
    row.updated_at = now
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_commission_ledger", row.id, f"Paid PA commission {row.commission_amount} (ref={row.payout_reference}).")
    db.commit()
    db.refresh(row)
    return row
