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
from app.models.term_life import TlPlan, TlPolicy, TlPolicyNominee, TlProposal
from app.schemas.term_life import (
    TlPolicyIssueRequest,
    TlPolicyVerifyPaymentRequest,
    TlProposalCreate,
    TlProposalUnderwritingDecisionRequest,
    TlProposalUpdate,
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
) -> TlProposal:
    prop = get_proposal(db, tenant_id, proposal_id)
    if prop.underwriting_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Terms can be responded to only after underwriting approval (current: '{prop.underwriting_status}').",
        )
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
