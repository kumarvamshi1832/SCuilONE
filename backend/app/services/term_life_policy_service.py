"""Term Life Proposals, Underwriting, Policy Issuance (Multi-Nominee 100% Split) & Schedule PDF."""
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
from app.models.term_life import TlPlan, TlPolicy, TlPolicyNominee, TlPolicyPayment, TlProposal, TlRequirement
from app.schemas.term_life import (
    TlPolicyIssueRequest,
    TlPolicyPaymentCreate,
    TlPolicyPaymentVerifyRequest,
    TlPolicyVerifyPaymentRequest,
    TlProposalCreate,
    TlProposalUnderwritingDecisionRequest,
    TlProposalUpdate,
    TlRequirementCreate,
)
from app.services.audit_service import log_audit
from app.services.insurance_pdf_service import _build_pdf, _fmt_date, _fmt_money, _mask_last4
from app.services.term_life_quote_service import compute_age, price_term_life_plan_from_db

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
        # Handle Feb 29 -> Feb 28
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
    q = db.query(TlProposal).filter(TlProposal.tenant_id == tenant_id, TlProposal.deleted_at.is_(None))
    if underwriting_status:
        q = q.filter(TlProposal.underwriting_status == underwriting_status)
    if customer_id:
        q = q.filter(TlProposal.customer_id == customer_id)
    return _paginate(q.order_by(TlProposal.created_at.desc()), page, page_size)


def get_proposal(db: Session, tenant_id: UUID, proposal_id: UUID) -> TlProposal:
    prop = (
        db.query(TlProposal)
        .filter(
            TlProposal.id == proposal_id,
            TlProposal.tenant_id == tenant_id,
            TlProposal.deleted_at.is_(None),
        )
        .first()
    )
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life proposal not found.")
    return prop


def create_proposal(db: Session, tenant_id: UUID, user_id: UUID, data: TlProposalCreate) -> TlProposal:
    cust = (
        db.query(InsCustomer)
        .filter(
            InsCustomer.id == data.customer_id,
            InsCustomer.tenant_id == tenant_id,
            InsCustomer.deleted_at.is_(None),
        )
        .first()
    )
    if not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance customer not found.")
    if not cust.dob:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Customer date of birth is required to price a term life proposal.",
        )
    gender = (cust.gender or "").strip().lower()
    if gender not in ("male", "female", "other"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Customer gender must be 'male', 'female', or 'other' to price a term life proposal.",
        )

    age = compute_age(cust.dob, as_of=data.as_of)
    quote = price_term_life_plan_from_db(
        db,
        tenant_id=tenant_id,
        plan_id=data.plan_id,
        age=age,
        gender=gender,
        is_smoker=data.is_smoker,
        term_years=data.term_years,
        sum_assured=data.sum_assured,
        selected_rider_ids=data.selected_rider_ids,
    )

    prop = TlProposal(
        tenant_id=tenant_id,
        proposal_number=_gen_number("TLP"),
        customer_id=cust.id,
        plan_id=data.plan_id,
        agency_id=data.agency_id,
        created_by_user_id=user_id,
        term_years=data.term_years,
        sum_assured=quote["sum_assured"],
        is_smoker=data.is_smoker,
        base_annual_premium=quote["base_annual_premium"],
        riders_total=quote["riders_total"],
        loading_percent=Decimal("0.00"),
        loading_amount=Decimal("0.00"),
        final_annual_premium=quote["total_payable"],
        selected_riders=quote["selected_riders"],
        medical_declaration=data.medical_declaration,
        documents=data.documents,
        underwriting_status="draft",
        customer_acceptance_status="pending",
    )
    db.add(prop)
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "tl_proposals", prop.id, f"Created term life proposal {prop.proposal_number}.")
    db.commit()
    db.refresh(prop)
    return prop


def update_proposal(
    db: Session, tenant_id: UUID, user_id: UUID, proposal_id: UUID, data: TlProposalUpdate
) -> TlProposal:
    prop = get_proposal(db, tenant_id, proposal_id)
    if prop.underwriting_status not in ("draft", "more_info_requested"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Proposal cannot be edited in '{prop.underwriting_status}' status.",
        )
    if data.medical_declaration is not None:
        prop.medical_declaration = data.medical_declaration
    if data.documents is not None:
        prop.documents = data.documents
    prop.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "tl_proposals", prop.id, f"Updated term life proposal {prop.proposal_number}.")
    db.commit()
    db.refresh(prop)
    return prop


def submit_proposal(db: Session, tenant_id: UUID, user_id: UUID, proposal_id: UUID) -> TlProposal:
    prop = get_proposal(db, tenant_id, proposal_id)
    if prop.underwriting_status not in ("draft", "more_info_requested"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot submit proposal from '{prop.underwriting_status}' status.",
        )
    prev = prop.underwriting_status
    prop.underwriting_status = "submitted"
    prop.submitted_at = utcnow_naive()
    prop.updated_at = utcnow_naive()
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "tl_proposals",
        prop.id,
        f"Submitted term life proposal {prop.proposal_number} ({prev} -> submitted).",
    )
    db.commit()
    db.refresh(prop)
    return prop


def decide_underwriting(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    proposal_id: UUID,
    data: TlProposalUnderwritingDecisionRequest,
) -> TlProposal:
    prop = get_proposal(db, tenant_id, proposal_id)
    prev = prop.underwriting_status
    allowed = UW_ALLOWED_FROM.get(prev, set())
    if data.decision not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid underwriting transition '{prev}' -> '{data.decision}'.",
        )

    if data.decision == "approved":
        loading_pct = _q2(data.loading_percent)
        if loading_pct > Decimal("0.00") and not (data.loading_reason and data.loading_reason.strip()):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="loading_reason is required when loading_percent > 0.",
            )
        plan = db.query(TlPlan).filter(TlPlan.id == prop.plan_id, TlPlan.tenant_id == tenant_id).first()
        gst_pct = _q2(Decimal(str(plan.gst_percent or 0))) if plan else Decimal("18.00")
        base_plus_riders = _q2(Decimal(str(prop.base_annual_premium)) + Decimal(str(prop.riders_total)))
        loading_amt = _q2(base_plus_riders * loading_pct / Decimal("100.00"))
        taxable = _q2(base_plus_riders + loading_amt)
        gst_amt = _q2(taxable * gst_pct / Decimal("100.00"))
        prop.loading_percent = loading_pct
        prop.loading_amount = loading_amt
        prop.loading_reason = data.loading_reason.strip() if data.loading_reason else None
        prop.final_annual_premium = _q2(taxable + gst_amt)
        prop.decided_at = utcnow_naive()
    elif data.decision == "rejected":
        rej = (data.rejection_reason or "").strip()
        if not rej:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="rejection_reason is required when rejecting a proposal.",
            )
        prop.rejection_reason = rej
        prop.decided_at = utcnow_naive()

    prop.underwriting_status = data.decision
    prop.updated_at = utcnow_naive()
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "tl_proposals",
        prop.id,
        f"Term life underwriting on {prop.proposal_number}: {prev} -> {data.decision}.",
    )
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
) -> TlProposal:
    prop = get_proposal(db, tenant_id, proposal_id)
    if customer_id is not None and prop.customer_id != customer_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life proposal not found.")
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
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "tl_proposals",
        prop.id,
        f"Customer terms response on {prop.proposal_number}: {prev} -> {decision}.",
    )
    db.commit()
    db.refresh(prop)
    return prop


# ─── Policies ───────────────────────────────────────────────────────────────
def _serialize_policy(db: Session, tenant_id: UUID, pol: TlPolicy) -> dict:
    nominees = (
        db.query(TlPolicyNominee)
        .filter(
            TlPolicyNominee.tenant_id == tenant_id,
            TlPolicyNominee.policy_id == pol.id,
            TlPolicyNominee.deleted_at.is_(None),
        )
        .order_by(TlPolicyNominee.created_at.asc())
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
        "sum_assured": pol.sum_assured,
        "term_years": pol.term_years,
        "annual_premium": pol.annual_premium,
        "loading_percent": pol.loading_percent,
        "selected_riders": pol.selected_riders,
        "exclusions": pol.exclusions,
        "start_date": pol.start_date,
        "end_date": pol.end_date,
        "effective_or_revival_date": pol.effective_or_revival_date,
        "free_look_end_date": pol.free_look_end_date,
        "grace_period_end_date": pol.grace_period_end_date,
        "suicide_clause_months": pol.suicide_clause_months,
        "contestability_years": pol.contestability_years,
        "status": pol.status,
        "payment_status": pol.payment_status,
        "is_free_look_cancel": pol.is_free_look_cancel,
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
    q = db.query(TlPolicy).filter(TlPolicy.tenant_id == tenant_id, TlPolicy.deleted_at.is_(None))
    if status_filter:
        q = q.filter(TlPolicy.status == status_filter)
    if customer_id:
        q = q.filter(TlPolicy.customer_id == customer_id)
    res = _paginate(q.order_by(TlPolicy.created_at.desc()), page, page_size)
    res["items"] = [_serialize_policy(db, tenant_id, p) for p in res["items"]]
    return res


def get_policy(db: Session, tenant_id: UUID, policy_id: UUID, *, customer_id: UUID | None = None) -> TlPolicy:
    q = db.query(TlPolicy).filter(
        TlPolicy.id == policy_id,
        TlPolicy.tenant_id == tenant_id,
        TlPolicy.deleted_at.is_(None),
    )
    if customer_id is not None:
        q = q.filter(TlPolicy.customer_id == customer_id)
    pol = q.first()
    if not pol:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life policy not found.")
    return pol


def get_policy_detail(db: Session, tenant_id: UUID, policy_id: UUID, *, customer_id: UUID | None = None) -> dict:
    pol = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    return _serialize_policy(db, tenant_id, pol)


def get_analytics_summary(db: Session, tenant_id: UUID) -> dict:
    from sqlalchemy import func
    from app.models.term_life import TlDeathClaim

    active_policies = (
        db.query(TlPolicy.id)
        .filter(TlPolicy.tenant_id == tenant_id, TlPolicy.status == "active", TlPolicy.deleted_at.is_(None))
        .count()
    )
    pending_payment_policies = (
        db.query(TlPolicy.id)
        .filter(TlPolicy.tenant_id == tenant_id, TlPolicy.status == "pending_payment", TlPolicy.deleted_at.is_(None))
        .count()
    )
    claimed_policies = (
        db.query(TlPolicy.id)
        .filter(TlPolicy.tenant_id == tenant_id, TlPolicy.status == "claimed", TlPolicy.deleted_at.is_(None))
        .count()
    )
    sa_sum, prem_sum = (
        db.query(
            func.coalesce(func.sum(TlPolicy.sum_assured), 0),
            func.coalesce(func.sum(TlPolicy.annual_premium), 0),
        )
        .filter(TlPolicy.tenant_id == tenant_id, TlPolicy.status == "active", TlPolicy.deleted_at.is_(None))
        .first()
    )
    pending_underwriting = (
        db.query(TlProposal.id)
        .filter(
            TlProposal.tenant_id == tenant_id,
            TlProposal.underwriting_status.in_(("submitted", "under_review", "more_info_requested")),
            TlProposal.deleted_at.is_(None),
        )
        .count()
    )
    open_death_claims = (
        db.query(TlDeathClaim.id)
        .filter(
            TlDeathClaim.tenant_id == tenant_id,
            TlDeathClaim.status.in_(("intimated", "documents_submitted", "under_review", "query_raised", "approved")),
            TlDeathClaim.deleted_at.is_(None),
        )
        .count()
    )
    early_claim_reviews_pending = (
        db.query(TlDeathClaim.id)
        .filter(
            TlDeathClaim.tenant_id == tenant_id,
            TlDeathClaim.early_claim_review_required.is_(True),
            TlDeathClaim.status.in_(("intimated", "documents_submitted", "under_review", "query_raised")),
            TlDeathClaim.deleted_at.is_(None),
        )
        .count()
    )
    settled_sum = (
        db.query(func.coalesce(func.sum(TlDeathClaim.payout_amount), 0))
        .filter(
            TlDeathClaim.tenant_id == tenant_id,
            TlDeathClaim.status == "settled",
            TlDeathClaim.deleted_at.is_(None),
        )
        .scalar()
    )
    return {
        "active_policies": int(active_policies),
        "pending_payment_policies": int(pending_payment_policies),
        "claimed_policies": int(claimed_policies),
        "total_sum_assured_active": _q2(Decimal(str(sa_sum or 0))),
        "total_annual_premium_active": _q2(Decimal(str(prem_sum or 0))),
        "pending_underwriting": int(pending_underwriting),
        "open_death_claims": int(open_death_claims),
        "early_claim_reviews_pending": int(early_claim_reviews_pending),
        "settled_death_claims_amount": _q2(Decimal(str(settled_sum or 0))),
    }


def issue_policy(db: Session, tenant_id: UUID, user_id: UUID, payload: TlPolicyIssueRequest) -> dict:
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
    existing = (
        db.query(TlPolicy.id)
        .filter(TlPolicy.proposal_id == prop.id, TlPolicy.deleted_at.is_(None))
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A term life policy has already been issued for this proposal.",
        )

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

    plan = db.query(TlPlan).filter(TlPlan.id == prop.plan_id, TlPlan.tenant_id == tenant_id).first()
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life plan not found.")

    end_dt = _add_years(start_dt, prop.term_years)
    pol = TlPolicy(
        tenant_id=tenant_id,
        policy_number=_gen_number("TLPOL"),
        proposal_id=prop.id,
        customer_id=prop.customer_id,
        plan_id=prop.plan_id,
        agency_id=prop.agency_id,
        sum_assured=prop.sum_assured,
        term_years=prop.term_years,
        annual_premium=prop.final_annual_premium,
        loading_percent=prop.loading_percent,
        selected_riders=list(prop.selected_riders or []),
        exclusions=payload.exclusions if payload.exclusions is not None else plan.exclusions,
        start_date=start_dt,
        end_date=end_dt,
        effective_or_revival_date=start_dt,
        free_look_end_date=start_dt + timedelta(days=15),
        grace_period_end_date=end_dt + timedelta(days=30),
        suicide_clause_months=plan.suicide_clause_months,
        contestability_years=plan.contestability_years,
        status="pending_payment",
        payment_status="pending",
        is_free_look_cancel=False,
        policy_documents=[],
    )
    db.add(pol)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Policy already exists for this proposal.")

    for n in payload.nominees:
        masked_acct = _mask_last4(n.bank_account_number) if n.bank_account_number else None
        if masked_acct == "-":
            masked_acct = None
        db.add(
            TlPolicyNominee(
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

    log_audit(
        db,
        tenant_id,
        user_id,
        "CREATE",
        "tl_policies",
        pol.id,
        f"Issued term life policy {pol.policy_number} with {len(payload.nominees)} nominee(s).",
    )
    db.commit()
    db.refresh(pol)
    return _serialize_policy(db, tenant_id, pol)


def verify_policy_payment(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    policy_id: UUID,
    payload: TlPolicyVerifyPaymentRequest,
) -> dict:
    pol = get_policy(db, tenant_id, policy_id)
    if pol.status in ("cancelled", "claimed", "closed"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot verify payment when policy status is '{pol.status}'.",
        )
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
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "tl_policies",
        pol.id,
        f"Payment {payload.decision} on term life policy {pol.policy_number} (status={pol.status}).",
    )
    db.commit()
    db.refresh(pol)
    return _serialize_policy(db, tenant_id, pol)


# ─── Policy Payments Ledger (Parity Upgrade) ────────────────────────────────
def list_policy_payments(db: Session, tenant_id: UUID, policy_id: UUID) -> list[TlPolicyPayment]:
    get_policy(db, tenant_id, policy_id)
    return (
        db.query(TlPolicyPayment)
        .filter(
            TlPolicyPayment.tenant_id == tenant_id,
            TlPolicyPayment.policy_id == policy_id,
            TlPolicyPayment.deleted_at.is_(None),
        )
        .order_by(TlPolicyPayment.created_at.desc())
        .all()
    )


def record_policy_payment(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    policy_id: UUID,
    payload: TlPolicyPaymentCreate,
    *,
    customer_id: UUID | None = None,
) -> TlPolicyPayment:
    pol = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    if pol.status in ("cancelled", "claimed", "closed"):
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
            db.query(TlPolicyPayment.id)
            .filter(
                TlPolicyPayment.tenant_id == tenant_id,
                TlPolicyPayment.transaction_reference == tx_ref,
                TlPolicyPayment.status.in_(("under_verification", "verified")),
                TlPolicyPayment.deleted_at.is_(None),
            )
            .first()
        )
        if dup:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Duplicate transaction_reference '{tx_ref}' already exists for this tenant.",
            )
    pmt = TlPolicyPayment(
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
        "tl_policy_payments",
        pmt.id,
        f"Recorded {pmt.payment_mode} payment of {pmt.amount} on term life policy {pol.policy_number}.",
    )
    db.commit()
    db.refresh(pmt)
    return pmt


def verify_payment_entry(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    payment_id: UUID,
    payload: TlPolicyPaymentVerifyRequest,
) -> TlPolicyPayment:
    pmt = (
        db.query(TlPolicyPayment)
        .filter(
            TlPolicyPayment.id == payment_id,
            TlPolicyPayment.tenant_id == tenant_id,
            TlPolicyPayment.deleted_at.is_(None),
        )
        .first()
    )
    if not pmt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life payment not found.")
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
        _accrue_tl_commission(db, tenant_id, user_id, pol, pmt)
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
        "tl_policy_payments",
        pmt.id,
        f"Payment {payload.decision} on term life policy {pol.policy_number} (status={pol.status}).",
    )
    db.commit()
    db.refresh(pmt)
    return pmt


# ─── Requirements (Walk-in & Portal Parity) ─────────────────────────────────
def create_requirement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    payload: TlRequirementCreate,
    *,
    source: str,
    customer_id_override: UUID | None = None,
) -> TlRequirement:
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
    req = TlRequirement(
        tenant_id=tenant_id,
        requirement_number=_gen_number("TLREQ"),
        customer_id=cust_id,
        source=source,
        requested_cover_amount=_q2(payload.requested_cover_amount),
        term_years=payload.term_years,
        is_smoker=payload.is_smoker,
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
        "tl_requirements",
        req.id,
        f"Created term life requirement {req.requirement_number} (source={source}).",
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
    q = db.query(TlRequirement).filter(
        TlRequirement.tenant_id == tenant_id,
        TlRequirement.deleted_at.is_(None),
    )
    if customer_id:
        q = q.filter(TlRequirement.customer_id == customer_id)
    if status_filter:
        q = q.filter(TlRequirement.status == status_filter)
    if source_filter:
        q = q.filter(TlRequirement.source == source_filter)
    return _paginate(q.order_by(TlRequirement.created_at.desc()), page, page_size)


def get_policy_schedule_pdf_bytes(
    db: Session,
    tenant_id: UUID,
    policy_id: UUID,
    *,
    customer_id: UUID | None = None,
) -> tuple[bytes, str]:
    q = db.query(TlPolicy).filter(
        TlPolicy.id == policy_id,
        TlPolicy.tenant_id == tenant_id,
        TlPolicy.deleted_at.is_(None),
    )
    if customer_id is not None:
        q = q.filter(TlPolicy.customer_id == customer_id)
    pol = q.first()
    if not pol:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life policy not found.")

    plan = db.query(TlPlan).filter(TlPlan.id == pol.plan_id, TlPlan.tenant_id == tenant_id).first()
    cust = db.query(InsCustomer).filter(InsCustomer.id == pol.customer_id, InsCustomer.tenant_id == tenant_id).first()
    if not plan or not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy plan or customer not found.")

    nominees = (
        db.query(TlPolicyNominee)
        .filter(
            TlPolicyNominee.tenant_id == tenant_id,
            TlPolicyNominee.policy_id == pol.id,
            TlPolicyNominee.deleted_at.is_(None),
        )
        .order_by(TlPolicyNominee.created_at.asc())
        .all()
    )
    profile = db.query(InsInsurerProfile).filter(InsInsurerProfile.tenant_id == tenant_id).first()
    insurer_name = profile.company_name if profile else "SCuilONE Term Life Insurance"
    irdai_no = profile.irdai_registration_no if profile else "-"

    sections = [
        (
            "Insurer & Policy Details",
            [
                ("Insurer", f"{insurer_name} (IRDAI: {irdai_no})"),
                ("Policy Number", pol.policy_number),
                ("Plan", f"{plan.name} ({plan.plan_code})"),
                ("Status / Payment", f"{pol.status} / {pol.payment_status}"),
                ("Policyholder", cust.full_name),
                ("Customer ID / PAN", f"{_mask_last4(cust.id_number_masked)} / {_mask_last4(cust.pan)}"),
            ],
        ),
        (
            "Coverage, Premium & Statutory Terms",
            [
                ("Sum Assured", _fmt_money(pol.sum_assured)),
                ("Policy Term", f"{pol.term_years} Years"),
                ("Annual Premium (incl. GST)", _fmt_money(pol.annual_premium)),
                ("Underwriting Loading", f"{pol.loading_percent}%"),
                ("Coverage Period", f"{_fmt_date(pol.start_date)} to {_fmt_date(pol.end_date)}"),
                ("Effective / Revival Date", _fmt_date(pol.effective_or_revival_date)),
                ("Free-Look End Date", _fmt_date(pol.free_look_end_date)),
                ("Grace Period End Date", _fmt_date(pol.grace_period_end_date)),
                ("Suicide Clause", f"{pol.suicide_clause_months} months from effective/revival date"),
                ("Section 45 Contestability", f"{pol.contestability_years} years from effective/revival date"),
                ("Exclusions", ", ".join(pol.exclusions) if pol.exclusions else "Standard policy terms"),
            ],
        ),
    ]

    rider_rows = []
    for r in pol.selected_riders or []:
        rider_rows.append(
            [
                str(r.get("name", "-")),
                str(r.get("rider_code", "-")),
                _fmt_money(r.get("payout_amount", 0)),
                _fmt_money(r.get("premium_amount", 0)),
            ]
        )
    if not rider_rows:
        rider_rows.append(["None", "-", "-", "-"])

    nominee_rows = []
    for n in nominees:
        nominee_rows.append(
            [
                n.full_name,
                n.relation,
                f"{n.share_percent}%",
                n.appointee_name or "-",
                n.bank_account_masked or "-",
            ]
        )
    if not nominee_rows:
        nominee_rows.append(["None", "-", "-", "-", "-"])

    tables = [
        ("Selected Riders", ["Rider", "Code", "Payout", "Annual Premium"], rider_rows),
        ("Registered Nominees", ["Name", "Relation", "Share", "Appointee", "Bank Account"], nominee_rows),
    ]

    pdf_bytes = _build_pdf(
        title="Term Life Policy Schedule",
        subtitle=f"{insurer_name} — Policy {pol.policy_number}",
        sections=sections,
        tables=tables,
        footer_notes=[
            "This is a system-generated Term Life Policy Schedule.",
            f"Claims Support: {profile.claims_phone if profile and profile.claims_phone else '-'} | {profile.claims_email if profile and profile.claims_email else '-'}",
        ],
    )
    safe_num = (pol.policy_number or str(pol.id)).replace(" ", "_")
    return pdf_bytes, f"{safe_num}_term_life_schedule.pdf"


# ─── Matching, Suggestions & Side-by-Side Comparison ────────────────────────
def _get_tl_requirement_or_404(
    db: Session, tenant_id: UUID, requirement_id: UUID, *, customer_id: UUID | None = None
) -> TlRequirement:
    q = db.query(TlRequirement).filter(
        TlRequirement.id == requirement_id,
        TlRequirement.tenant_id == tenant_id,
        TlRequirement.deleted_at.is_(None),
    )
    if customer_id is not None:
        q = q.filter(TlRequirement.customer_id == customer_id)
    req = q.first()
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life requirement not found.")
    return req


def _score_tl_plan(
    db: Session,
    tenant_id: UUID,
    plan: TlPlan,
    cust: InsCustomer,
    req: TlRequirement,
) -> dict:
    reasons: list[str] = []
    score = 0
    age = compute_age(cust.dob) if cust.dob else None
    gender = (cust.gender or "male").strip().lower()
    if gender not in ("male", "female", "other"):
        gender = "male"
    term_years = req.term_years or plan.term_min_years
    is_smoker = bool(req.is_smoker) if req.is_smoker is not None else False
    cover = _q2(Decimal(str(req.requested_cover_amount)))

    if age is not None and plan.min_entry_age <= age <= plan.max_entry_age:
        score += 25
        reasons.append(f"Age {age} within entry range ({plan.min_entry_age}-{plan.max_entry_age})")
    if plan.term_min_years <= term_years <= plan.term_max_years:
        score += 25
        reasons.append(f"Term {term_years}y within range ({plan.term_min_years}-{plan.term_max_years}y)")
    allowed_sas = {_q2(Decimal(str(x))) for x in (plan.sum_assured_options or [])}
    if not allowed_sas or cover in allowed_sas:
        score += 25
        reasons.append(f"Sum assured {cover} supported")

    quoted_base = quoted_gst = quoted_total = None
    quote_error = None
    if age is None:
        quote_error = "Customer date of birth is missing."
    else:
        try:
            q = price_term_life_plan_from_db(
                db,
                tenant_id=tenant_id,
                plan_id=plan.id,
                age=age,
                gender=gender,
                is_smoker=is_smoker,
                term_years=term_years,
                sum_assured=cover,
            )
            quoted_base = q["base_annual_premium"]
            quoted_gst = q["gst_amount"]
            quoted_total = q["total_payable"]
            score += 25
            reasons.append("Exact rate card match found")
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
    req = _get_tl_requirement_or_404(db, tenant_id, requirement_id)
    cust = (
        db.query(InsCustomer)
        .filter(InsCustomer.id == req.customer_id, InsCustomer.tenant_id == tenant_id, InsCustomer.deleted_at.is_(None))
        .first()
    )
    if not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance customer not found.")
    plans = (
        db.query(TlPlan)
        .filter(TlPlan.tenant_id == tenant_id, TlPlan.status == "active", TlPlan.is_active.is_(True), TlPlan.deleted_at.is_(None))
        .all()
    )
    scored = [_score_tl_plan(db, tenant_id, p, cust, req) for p in plans]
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
    selected_rider_ids: list[UUID] | None = None,
):
    from app.models.term_life import TlPlanSuggestion

    req = _get_tl_requirement_or_404(db, tenant_id, requirement_id)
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
        db.query(TlPlan)
        .filter(TlPlan.id == plan_id, TlPlan.tenant_id == tenant_id, TlPlan.deleted_at.is_(None))
        .first()
    )
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life plan not found.")

    scored = _score_tl_plan(db, tenant_id, plan, cust, req)
    gender = (cust.gender or "male").strip().lower()
    if gender not in ("male", "female", "other"):
        gender = "male"
    quote = price_term_life_plan_from_db(
        db,
        tenant_id=tenant_id,
        plan_id=plan.id,
        age=compute_age(cust.dob),
        gender=gender,
        is_smoker=bool(req.is_smoker) if req.is_smoker is not None else False,
        term_years=req.term_years or plan.term_min_years,
        sum_assured=_q2(Decimal(str(req.requested_cover_amount))),
        selected_rider_ids=selected_rider_ids,
    )
    sug = TlPlanSuggestion(
        tenant_id=tenant_id,
        requirement_id=req.id,
        plan_id=plan.id,
        customer_id=cust.id,
        quoted_base_premium=_q2(quote["base_annual_premium"] + quote["riders_total"]),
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
    log_audit(db, tenant_id, user_id, "CREATE", "tl_plan_suggestions", sug.id, f"Suggested TL plan {plan.plan_code} for requirement {req.requirement_number}.")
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
    from app.models.term_life import TlPlanSuggestion

    _get_tl_requirement_or_404(db, tenant_id, requirement_id, customer_id=customer_id)
    return (
        db.query(TlPlanSuggestion)
        .filter(
            TlPlanSuggestion.tenant_id == tenant_id,
            TlPlanSuggestion.requirement_id == requirement_id,
            TlPlanSuggestion.deleted_at.is_(None),
        )
        .order_by(TlPlanSuggestion.created_at.desc())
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
    from app.models.term_life import TlPlanSuggestion

    q = db.query(TlPlanSuggestion).filter(
        TlPlanSuggestion.id == suggestion_id,
        TlPlanSuggestion.tenant_id == tenant_id,
        TlPlanSuggestion.deleted_at.is_(None),
    )
    if customer_id is not None:
        q = q.filter(TlPlanSuggestion.customer_id == customer_id)
    sug = q.first()
    if not sug:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life suggestion not found.")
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
        req = _get_tl_requirement_or_404(db, tenant_id, sug.requirement_id)
        if req.status in ("new", "quoted"):
            req.status = "converted"
            req.updated_at = now
    sug.status = decision
    sug.decided_at = now
    sug.updated_at = now
    log_audit(db, tenant_id, user_id, "UPDATE", "tl_plan_suggestions", sug.id, f"TL suggestion decision: {decision}.")
    db.commit()
    db.refresh(sug)
    return sug


def compare_tl_plans(db: Session, tenant_id: UUID, payload) -> dict:
    from app.models.term_life import TlPlanRider

    if payload.age is not None:
        age = payload.age
    elif payload.dob is not None:
        age = compute_age(payload.dob, as_of=payload.as_of)
    else:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Either age or dob is required for plan comparison.")

    items: list[dict] = []
    for pid in payload.plan_ids:
        plan = (
            db.query(TlPlan)
            .filter(TlPlan.id == pid, TlPlan.tenant_id == tenant_id, TlPlan.deleted_at.is_(None))
            .first()
        )
        if not plan:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Term life plan {pid} not found.")
        riders = (
            db.query(TlPlanRider)
            .filter(TlPlanRider.plan_id == plan.id, TlPlanRider.tenant_id == tenant_id, TlPlanRider.is_active.is_(True), TlPlanRider.deleted_at.is_(None))
            .all()
        )
        entry = {
            "plan_id": plan.id,
            "plan_code": plan.plan_code,
            "plan_name": plan.name,
            "status": plan.status,
            "entry_age_min": plan.min_entry_age,
            "entry_age_max": plan.max_entry_age,
            "term_min_years": plan.term_min_years,
            "term_max_years": plan.term_max_years,
            "suicide_clause_months": plan.suicide_clause_months,
            "contestability_years": plan.contestability_years,
            "riders_count": len(riders),
            "riders": [{"name": r.name, "rider_code": r.rider_code, "is_mandatory": bool(r.is_mandatory)} for r in riders],
            "base_annual_premium": None,
            "riders_total": None,
            "gst_percent": _q2(Decimal(str(plan.gst_percent or 0))),
            "gst_amount": None,
            "total_payable": None,
            "error": None,
        }
        try:
            q = price_term_life_plan_from_db(
                db,
                tenant_id=tenant_id,
                plan_id=plan.id,
                age=age,
                gender=payload.gender,
                is_smoker=payload.is_smoker,
                term_years=payload.term_years,
                sum_assured=payload.sum_assured,
            )
            entry["base_annual_premium"] = q["base_annual_premium"]
            entry["riders_total"] = q["riders_total"]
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
    """Side-by-side comparison of suggested Term Life plans for a requirement."""
    from app.models.term_life import TlPlanRider, TlPlanSuggestion

    req = _get_tl_requirement_or_404(db, tenant_id, requirement_id, customer_id=customer_id)
    suggestions = (
        db.query(TlPlanSuggestion)
        .filter(
            TlPlanSuggestion.tenant_id == tenant_id,
            TlPlanSuggestion.requirement_id == req.id,
            TlPlanSuggestion.deleted_at.is_(None),
        )
        .order_by(TlPlanSuggestion.quoted_total_premium.asc(), TlPlanSuggestion.created_at.desc())
        .all()
    )
    if not suggestions:
        return {"requirement_id": str(req.id), "items": []}

    plan_ids = list({s.plan_id for s in suggestions})
    plans_by_id = {
        p.id: p
        for p in db.query(TlPlan).filter(TlPlan.tenant_id == tenant_id, TlPlan.id.in_(plan_ids)).all()
    }
    riders_by_plan: dict[UUID, list] = {}
    for r in (
        db.query(TlPlanRider)
        .filter(
            TlPlanRider.tenant_id == tenant_id,
            TlPlanRider.plan_id.in_(plan_ids),
            TlPlanRider.is_active.is_(True),
            TlPlanRider.deleted_at.is_(None),
        )
        .all()
    ):
        riders_by_plan.setdefault(r.plan_id, []).append(
            {"name": r.name, "rider_code": r.rider_code, "is_mandatory": bool(r.is_mandatory)}
        )

    items = []
    for s in suggestions:
        p = plans_by_id.get(s.plan_id)
        if not p:
            continue
        p_riders = riders_by_plan.get(p.id, [])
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
                "term_min_years": p.term_min_years,
                "term_max_years": p.term_max_years,
                "suicide_clause_months": p.suicide_clause_months,
                "contestability_years": p.contestability_years,
                "riders_count": len(p_riders),
                "riders": p_riders,
            }
        )
    return {"requirement_id": str(req.id), "items": items}


# ─── Full Parity: Free-Look, Renewals Due, Revival, 80C PDF, Endorsements & Commissions ───
def _accrue_tl_commission(db: Session, tenant_id: UUID, user_id: UUID | None, pol: TlPolicy, pmt: TlPolicyPayment) -> None:
    if pol.agency_id is None:
        return
    from app.models.term_life import TlCommissionLedger

    exists = (
        db.query(TlCommissionLedger.id)
        .filter(
            TlCommissionLedger.tenant_id == tenant_id,
            TlCommissionLedger.payment_id == pmt.id,
            TlCommissionLedger.deleted_at.is_(None),
        )
        .first()
    )
    if exists:
        return
    plan = db.query(TlPlan).filter(TlPlan.id == pol.plan_id, TlPlan.tenant_id == tenant_id).first()
    gst_pct = Decimal(str(plan.gst_percent or 0)) if plan else Decimal("18.00")
    gst_divisor = Decimal("1.00") + (gst_pct / Decimal("100.00"))
    ex_gst = _q2(Decimal(str(pmt.amount)) / gst_divisor)
    rate_pct = Decimal("10.00")
    comm_amt = _q2(ex_gst * (rate_pct / Decimal("100.00")))
    db.add(
        TlCommissionLedger(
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
    pol.is_free_look_cancel = True
    pol.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "tl_policies", pol.id, f"Free-look cancelled TL policy {pol.policy_number}.")
    db.commit()
    db.refresh(pol)
    return _serialize_policy(db, tenant_id, pol)


def list_renewals_due(db: Session, tenant_id: UUID, *, days: int = 30, as_of: date | None = None) -> list[dict]:
    today = as_of or date.today()
    cutoff = today + timedelta(days=days)
    pols = (
        db.query(TlPolicy)
        .filter(
            TlPolicy.tenant_id == tenant_id,
            TlPolicy.deleted_at.is_(None),
            TlPolicy.status.in_(("active", "grace_period")),
            TlPolicy.end_date <= cutoff,
        )
        .order_by(TlPolicy.end_date.asc())
        .all()
    )
    return [_serialize_policy(db, tenant_id, p) for p in pols]


def revive_policy(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    policy_id: UUID,
    revival_date: date,
) -> dict:
    pol = get_policy(db, tenant_id, policy_id)
    if pol.status != "lapsed":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Only 'lapsed' policies can be revived (current: '{pol.status}').")
    pol.status = "active"
    pol.effective_or_revival_date = revival_date
    pol.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "tl_policies", pol.id, f"Revived TL policy {pol.policy_number} effective {revival_date.isoformat()}.")
    db.commit()
    db.refresh(pol)
    return _serialize_policy(db, tenant_id, pol)


def get_tax_certificate_pdf_bytes(
    db: Session,
    tenant_id: UUID,
    policy_id: UUID,
    *,
    customer_id: UUID | None = None,
) -> tuple[bytes, str]:
    pol = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    if pol.payment_status != "verified":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Section 80C Tax Certificate requires verified payment.",
        )
    plan = db.query(TlPlan).filter(TlPlan.id == pol.plan_id, TlPlan.tenant_id == tenant_id).first()
    cust = db.query(InsCustomer).filter(InsCustomer.id == pol.customer_id, InsCustomer.tenant_id == tenant_id).first()
    profile = db.query(InsInsurerProfile).filter(InsInsurerProfile.tenant_id == tenant_id).first()
    insurer_name = profile.company_name if profile else "SCuilONE Term Life Insurance"
    irdai_no = profile.irdai_registration_no if profile else "-"

    gst_pct = Decimal(str(plan.gst_percent or 0)) if plan else Decimal("18.00")
    total_paid = _q2(Decimal(str(pol.annual_premium)))
    ex_gst = _q2(total_paid / (Decimal("1.00") + gst_pct / Decimal("100.00")))
    gst_amt = _q2(total_paid - ex_gst)
    fy_start = pol.start_date.year if pol.start_date.month >= 4 else pol.start_date.year - 1
    fy_label = f"FY {fy_start}-{str(fy_start + 1)[-2:]}"

    sections = [
        (
            "Section 80C Certificate — Term Life Insurance",
            [
                ("Insurer", f"{insurer_name} (IRDAI: {irdai_no})"),
                ("Policy Number", pol.policy_number),
                ("Plan", f"{plan.name} ({plan.plan_code})" if plan else "-"),
                ("Policyholder", cust.full_name if cust else "-"),
                ("Financial Year", fy_label),
                ("Coverage Period", f"{_fmt_date(pol.start_date)} to {_fmt_date(pol.end_date)}"),
                ("Sum Assured", _fmt_money(pol.sum_assured)),
            ],
        ),
        (
            "Verified Premium Breakdown",
            [
                ("Base Premium (Excl. GST)", _fmt_money(ex_gst)),
                (f"GST ({gst_pct}%)", _fmt_money(gst_amt)),
                ("Total Premium Paid", _fmt_money(total_paid)),
                ("Payment Status", pol.payment_status),
            ],
        ),
    ]
    pdf_bytes = _build_pdf(
        title="Section 80C Tax Certificate",
        subtitle=f"{insurer_name} — {pol.policy_number} ({fy_label})",
        sections=sections,
        tables=[],
        footer_notes=["System-generated certificate for Section 80C tax filing. No sensitive IDs included."],
    )
    safe_num = (pol.policy_number or str(pol.id)).replace(" ", "_")
    return pdf_bytes, f"{safe_num}_80c_certificate.pdf"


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
    from app.models.term_life import TlPolicyEndorsement

    pol = get_policy(db, tenant_id, policy_id, customer_id=customer_id)
    end = TlPolicyEndorsement(
        tenant_id=tenant_id,
        endorsement_number=_gen_number("TLEND"),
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
    log_audit(db, tenant_id, user_id, "CREATE", "tl_policy_endorsements", end.id, f"Created TL endorsement {end.endorsement_number} ({endorsement_type}).")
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
    from app.models.term_life import TlPolicyEndorsement

    q = db.query(TlPolicyEndorsement).filter(
        TlPolicyEndorsement.tenant_id == tenant_id,
        TlPolicyEndorsement.deleted_at.is_(None),
    )
    if policy_id is not None:
        q = q.filter(TlPolicyEndorsement.policy_id == policy_id)
    if status_filter:
        q = q.filter(TlPolicyEndorsement.status == status_filter)
    if customer_id is not None:
        q = q.filter(TlPolicyEndorsement.customer_id == customer_id)
    return q.order_by(TlPolicyEndorsement.created_at.desc()).all()


def decide_endorsement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    endorsement_id: UUID,
    decision: str,
    rejection_reason: str | None = None,
):
    from app.models.term_life import TlPolicyEndorsement

    end = (
        db.query(TlPolicyEndorsement)
        .filter(
            TlPolicyEndorsement.id == endorsement_id,
            TlPolicyEndorsement.tenant_id == tenant_id,
            TlPolicyEndorsement.deleted_at.is_(None),
        )
        .first()
    )
    if not end:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="TL endorsement not found.")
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
                db.query(TlPolicyNominee)
                .filter(TlPolicyNominee.tenant_id == tenant_id, TlPolicyNominee.policy_id == end.policy_id, TlPolicyNominee.deleted_at.is_(None))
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
                    TlPolicyNominee(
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
    log_audit(db, tenant_id, user_id, "UPDATE", "tl_policy_endorsements", end.id, f"TL endorsement {end.endorsement_number}: {decision}.")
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
    from app.models.term_life import TlCommissionLedger

    q = db.query(TlCommissionLedger).filter(
        TlCommissionLedger.tenant_id == tenant_id,
        TlCommissionLedger.deleted_at.is_(None),
    )
    if policy_id is not None:
        q = q.filter(TlCommissionLedger.policy_id == policy_id)
    if status_filter:
        q = q.filter(TlCommissionLedger.status == status_filter)
    return q.order_by(TlCommissionLedger.created_at.desc()).all()


def payout_commission_ledger(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    ledger_id: UUID,
    payout_reference: str,
):
    from app.models.term_life import TlCommissionLedger

    row = (
        db.query(TlCommissionLedger)
        .filter(
            TlCommissionLedger.id == ledger_id,
            TlCommissionLedger.tenant_id == tenant_id,
            TlCommissionLedger.deleted_at.is_(None),
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="TL commission ledger entry not found.")
    if row.status == "paid":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Commission is already paid.")
    now = utcnow_naive()
    row.status = "paid"
    row.payout_reference = payout_reference.strip()
    row.paid_at = now
    row.updated_at = now
    log_audit(db, tenant_id, user_id, "UPDATE", "tl_commission_ledger", row.id, f"Paid TL commission {row.commission_amount} (ref={row.payout_reference}).")
    db.commit()
    db.refresh(row)
    return row
