from __future__ import annotations

import math
import uuid
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.insurance import (
    InsMember,
    InsMemberCondition,
    InsPlan,
    InsPlanRequirement,
    InsPlanSuggestion,
    InsPolicy,
    InsPolicyMember,
    InsPolicyPayment,
    InsProposal,
)
from app.models.mixins import utcnow_naive
from app.schemas.insurance_day3 import (
    InsPolicyCancelRequest,
    InsPolicyDocumentAdd,
    InsPolicyIssueRequest,
    InsPolicyPaymentCreate,
    InsPolicyPaymentVerifyRequest,
    InsPolicyRefundRequest,
)
from app.services.audit_service import log_audit


def _paginate(query, page: int, page_size: int) -> dict:
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    pages = max(1, math.ceil(total / page_size)) if total else 1
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
    }


def _add_years_minus_one_day(start: date, years: int) -> date:
    try:
        anniv = start.replace(year=start.year + years)
    except ValueError:
        anniv = date(start.year + years, 2, 28)
    return anniv - timedelta(days=1)


def _generate_policy_number(start_dt: date) -> str:
    return f"INSPOL-{start_dt.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def _serialize_policy(db: Session, tenant_id: UUID, policy: InsPolicy) -> dict:
    members = (
        db.query(InsPolicyMember)
        .filter(InsPolicyMember.tenant_id == tenant_id, InsPolicyMember.policy_id == policy.id)
        .order_by(InsPolicyMember.created_at.asc())
        .all()
    )
    return {
        "id": policy.id,
        "tenant_id": policy.tenant_id,
        "policy_number": policy.policy_number,
        "proposal_id": policy.proposal_id,
        "customer_id": policy.customer_id,
        "plan_id": policy.plan_id,
        "deal_id": policy.deal_id,
        "agency_id": policy.agency_id,
        "sum_insured": policy.sum_insured,
        "remaining_sum_insured": policy.remaining_sum_insured,
        "total_premium": policy.total_premium,
        "loading_percent": policy.loading_percent,
        "exclusions": policy.exclusions or [],
        "deductible_amount": policy.deductible_amount,
        "sub_limits": policy.sub_limits,
        "copay_percent": policy.copay_percent,
        "copay_from_age": policy.copay_from_age,
        "room_rent_cap_percent": policy.room_rent_cap_percent,
        "icu_cap_percent": policy.icu_cap_percent,
        "proportionate_deduction": policy.proportionate_deduction,
        "initial_waiting_days": policy.initial_waiting_days,
        "ped_waiting_months": policy.ped_waiting_months,
        "specific_disease_waiting_months": policy.specific_disease_waiting_months,
        "start_date": policy.start_date,
        "end_date": policy.end_date,
        "free_look_end_date": policy.free_look_end_date,
        "nominee_name": policy.nominee_name,
        "nominee_relation": policy.nominee_relation,
        "nominee_phone": policy.nominee_phone,
        "policy_documents": policy.policy_documents or [],
        "status": policy.status,
        "payment_status": policy.payment_status,
        "is_free_look_cancel": policy.is_free_look_cancel,
        "refund_status": policy.refund_status,
        "refund_amount": policy.refund_amount,
        "refund_mode": policy.refund_mode,
        "refund_reference": policy.refund_reference,
        "refunded_at": policy.refunded_at,
        "members": members,
        "created_at": policy.created_at,
        "updated_at": policy.updated_at,
    }


def list_policies(
    db: Session,
    tenant_id: UUID,
    *,
    status_filter: str | None = None,
    payment_status: str | None = None,
    customer_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    query = db.query(InsPolicy).filter(InsPolicy.tenant_id == tenant_id)
    if status_filter:
        query = query.filter(InsPolicy.status == status_filter)
    if payment_status:
        query = query.filter(InsPolicy.payment_status == payment_status)
    if customer_id:
        query = query.filter(InsPolicy.customer_id == customer_id)
    query = query.order_by(InsPolicy.created_at.desc())
    result = _paginate(query, page, page_size)
    result["items"] = [_serialize_policy(db, tenant_id, p) for p in result["items"]]
    return result


def get_policy(db: Session, tenant_id: UUID, policy_id: UUID) -> InsPolicy:
    policy = (
        db.query(InsPolicy)
        .filter(InsPolicy.id == policy_id, InsPolicy.tenant_id == tenant_id)
        .first()
    )
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance policy not found.")
    return policy


def get_policy_detail(db: Session, tenant_id: UUID, policy_id: UUID) -> dict:
    return _serialize_policy(db, tenant_id, get_policy(db, tenant_id, policy_id))


def issue_policy_from_proposal(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    payload: InsPolicyIssueRequest,
) -> dict:
    proposal = (
        db.query(InsProposal)
        .filter(InsProposal.id == payload.proposal_id, InsProposal.tenant_id == tenant_id)
        .first()
    )
    if not proposal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance proposal not found.")
    if proposal.underwriting_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot issue policy when proposal status is '{proposal.underwriting_status}'; must be 'approved'.",
        )
    if proposal.customer_acceptance_status == "declined":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot issue policy because the customer declined the approved proposal terms.",
        )

    existing = (
        db.query(InsPolicy)
        .filter(InsPolicy.tenant_id == tenant_id, InsPolicy.proposal_id == proposal.id)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A policy has already been issued for this proposal.",
        )

    plan = db.query(InsPlan).filter(InsPlan.id == proposal.plan_id, InsPlan.tenant_id == tenant_id).first()
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance plan not found.")

    req = None
    if proposal.requirement_id:
        req = (
            db.query(InsPlanRequirement)
            .filter(InsPlanRequirement.id == proposal.requirement_id, InsPlanRequirement.tenant_id == tenant_id)
            .first()
        )
    sugg = None
    if proposal.suggestion_id:
        sugg = (
            db.query(InsPlanSuggestion)
            .filter(InsPlanSuggestion.id == proposal.suggestion_id, InsPlanSuggestion.tenant_id == tenant_id)
            .first()
        )

    sum_insured = Decimal("500000.00")
    tenure_years = 1
    if req is not None:
        sum_insured = Decimal(str(req.sum_insured_wanted))
        tenure_years = int(req.tenure_years or 1)
    elif sugg is not None and isinstance(sugg.breakdown_json, dict):
        if sugg.breakdown_json.get("sum_insured"):
            sum_insured = Decimal(str(sugg.breakdown_json["sum_insured"]))
        if sugg.breakdown_json.get("tenure_years"):
            tenure_years = int(sugg.breakdown_json["tenure_years"])

    start_dt = payload.start_date or date.today()
    end_dt = _add_years_minus_one_day(start_dt, tenure_years)
    free_look_dt = start_dt + timedelta(days=15)

    merged_exclusions = list(dict.fromkeys(list(plan.exclusions or []) + list(proposal.exclusions or [])))

    policy = InsPolicy(
        tenant_id=tenant_id,
        policy_number=_generate_policy_number(start_dt),
        proposal_id=proposal.id,
        customer_id=proposal.customer_id,
        plan_id=plan.id,
        deal_id=proposal.deal_id,
        agency_id=proposal.agency_id,
        sum_insured=sum_insured,
        remaining_sum_insured=sum_insured,
        total_premium=proposal.final_payable,
        loading_percent=proposal.loading_percent,
        exclusions=merged_exclusions,
        deductible_amount=Decimal(str(plan.deductible_amount or 0)),
        sub_limits=plan.sub_limits,
        copay_percent=plan.copay_percent,
        copay_from_age=plan.copay_from_age,
        room_rent_cap_percent=plan.room_rent_cap_percent,
        icu_cap_percent=plan.icu_cap_percent,
        proportionate_deduction=plan.proportionate_deduction,
        initial_waiting_days=plan.initial_waiting_days,
        ped_waiting_months=plan.ped_waiting_months,
        specific_disease_waiting_months=plan.specific_disease_waiting_months,
        start_date=start_dt,
        end_date=end_dt,
        free_look_end_date=free_look_dt,
        nominee_name=payload.nominee_name.strip(),
        nominee_relation=payload.nominee_relation.strip(),
        nominee_phone=payload.nominee_phone.strip() if payload.nominee_phone else None,
        policy_documents=list(payload.policy_documents or []),
        status="pending_payment",
        payment_status="pending",
        is_free_look_cancel=False,
    )
    db.add(policy)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A policy has already been issued for this proposal.",
        )

    # Snapshot covered members + medical conditions
    member_uuids: list[UUID] = []
    if req and req.member_ids:
        member_uuids = [UUID(str(mid)) for mid in req.member_ids]
    members_q = db.query(InsMember).filter(
        InsMember.tenant_id == tenant_id,
        InsMember.customer_id == proposal.customer_id,
    )
    if member_uuids:
        members_q = members_q.filter(InsMember.id.in_(member_uuids))
    members = members_q.order_by(InsMember.created_at.asc()).all()

    if members:
        conds = (
            db.query(InsMemberCondition)
            .filter(
                InsMemberCondition.tenant_id == tenant_id,
                InsMemberCondition.member_id.in_([m.id for m in members]),
            )
            .all()
        )
        conds_by_member: dict[UUID, list[dict]] = {}
        for c in conds:
            conds_by_member.setdefault(c.member_id, []).append(
                {
                    "condition_name": c.condition_name,
                    "since_year": c.since_year,
                    "on_medication": c.on_medication,
                }
            )
        for m in members:
            db.add(
                InsPolicyMember(
                    tenant_id=tenant_id,
                    policy_id=policy.id,
                    member_id=m.id,
                    full_name=m.full_name,
                    relation=m.relation,
                    dob=m.dob,
                    gender=m.gender,
                    is_smoker=m.is_smoker,
                    conditions_snapshot=conds_by_member.get(m.id, []),
                )
            )

    log_audit(
        db,
        tenant_id,
        user_id,
        "CREATE",
        "ins_policies",
        policy.id,
        f"Issued policy {policy.policy_number} from proposal {proposal.proposal_number} (status=pending_payment, members={len(members)})",
    )
    db.commit()
    db.refresh(policy)
    return _serialize_policy(db, tenant_id, policy)


def add_policy_document(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    policy_id: UUID,
    payload: InsPolicyDocumentAdd,
) -> dict:
    policy = get_policy(db, tenant_id, policy_id)
    doc_entry = {
        "doc_type": payload.doc_type,
        "file_name": payload.file_name,
        "url": payload.url,
        "notes": payload.notes,
        "uploaded_at": utcnow_naive().isoformat(),
    }
    policy.policy_documents = list(policy.policy_documents or []) + [doc_entry]
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_policies",
        policy.id,
        f"Uploaded document '{payload.doc_type}' to policy {policy.policy_number}",
    )
    db.commit()
    db.refresh(policy)
    return _serialize_policy(db, tenant_id, policy)


def list_policy_payments(db: Session, tenant_id: UUID, policy_id: UUID) -> list[InsPolicyPayment]:
    get_policy(db, tenant_id, policy_id)
    return (
        db.query(InsPolicyPayment)
        .filter(InsPolicyPayment.tenant_id == tenant_id, InsPolicyPayment.policy_id == policy_id)
        .order_by(InsPolicyPayment.created_at.desc())
        .all()
    )


def record_policy_payment(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    policy_id: UUID,
    payload: InsPolicyPaymentCreate,
) -> InsPolicyPayment:
    policy = get_policy(db, tenant_id, policy_id)
    if policy.status in ("cancelled", "expired"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot record payment when policy status is '{policy.status}'.",
        )
    if policy.payment_status == "verified":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Policy premium payment is already verified.",
        )

    payment = InsPolicyPayment(
        tenant_id=tenant_id,
        policy_id=policy.id,
        recorded_by_user_id=user_id,
        amount=payload.amount,
        payment_mode=payload.payment_mode,
        reference_number=payload.reference_number.strip(),
        receipt_url=payload.receipt_url,
        verification_status="under_verification",
        paid_at=payload.paid_at or utcnow_naive(),
    )
    db.add(payment)
    policy.payment_status = "under_verification"
    db.flush()
    log_audit(
        db,
        tenant_id,
        user_id,
        "CREATE",
        "ins_policy_payments",
        payment.id,
        f"Recorded {payment.payment_mode} payment of {payment.amount} for policy {policy.policy_number} (under_verification)",
    )
    db.commit()
    db.refresh(payment)
    return payment


def verify_policy_payment(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    policy_id: UUID,
    payment_id: UUID,
    payload: InsPolicyPaymentVerifyRequest,
) -> InsPolicyPayment:
    policy = get_policy(db, tenant_id, policy_id)
    payment = (
        db.query(InsPolicyPayment)
        .filter(
            InsPolicyPayment.id == payment_id,
            InsPolicyPayment.policy_id == policy.id,
            InsPolicyPayment.tenant_id == tenant_id,
        )
        .first()
    )
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy payment not found.")
    if payment.verification_status != "under_verification":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Payment is already '{payment.verification_status}'.",
        )

    payment.verification_status = payload.decision
    payment.verified_by_user_id = user_id
    payment.verified_at = utcnow_naive()
    payment.verification_notes = payload.verification_notes

    if payload.decision == "verified":
        policy.payment_status = "verified"
        if policy.status == "pending_payment":
            policy.status = "active"
    else:
        policy.payment_status = "rejected"

    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_policy_payments",
        payment.id,
        f"Finance {payload.decision} payment {payment.id} for policy {policy.policy_number} (policy_status={policy.status})",
    )
    db.commit()
    db.refresh(payment)
    return payment


def cancel_policy_free_look(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    policy_id: UUID,
    payload: InsPolicyCancelRequest,
) -> dict:
    policy = get_policy(db, tenant_id, policy_id)
    if policy.status in ("cancelled", "expired"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel policy in status '{policy.status}'.",
        )

    eff_date = payload.cancel_date or date.today()
    if policy.free_look_end_date and eff_date > policy.free_look_end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"15-day free-look cancellation period expired on {policy.free_look_end_date.isoformat()}.",
        )

    verified_total = sum(
        (
            Decimal(str(p.amount))
            for p in db.query(InsPolicyPayment)
            .filter(
                InsPolicyPayment.tenant_id == tenant_id,
                InsPolicyPayment.policy_id == policy.id,
                InsPolicyPayment.verification_status == "verified",
            )
            .all()
        ),
        Decimal("0.00"),
    )
    policy.status = "cancelled"
    policy.is_free_look_cancel = True
    if verified_total > Decimal("0.00"):
        policy.refund_status = "pending"
        policy.refund_amount = verified_total
    else:
        policy.refund_status = "not_applicable"
        policy.refund_amount = None
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_policies",
        policy.id,
        f"Free-look cancelled policy {policy.policy_number}: {payload.reason}",
    )
    db.commit()
    db.refresh(policy)
    return _serialize_policy(db, tenant_id, policy)


def record_policy_refund(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    policy_id: UUID,
    payload: InsPolicyRefundRequest,
) -> dict:
    policy = get_policy(db, tenant_id, policy_id)
    if policy.status != "cancelled" or not policy.is_free_look_cancel:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Refunds are only supported for free-look cancelled policies.",
        )
    if policy.refund_status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Policy refund cannot be processed from refund_status '{policy.refund_status}'.",
        )

    verified_total = sum(
        (
            Decimal(str(p.amount))
            for p in db.query(InsPolicyPayment)
            .filter(
                InsPolicyPayment.tenant_id == tenant_id,
                InsPolicyPayment.policy_id == policy.id,
                InsPolicyPayment.verification_status == "verified",
            )
            .all()
        ),
        Decimal("0.00"),
    )
    refund_amt = payload.refund_amount if payload.refund_amount is not None else verified_total
    if refund_amt <= Decimal("0.00") or refund_amt > verified_total:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"refund_amount must be > 0 and <= verified payments ({verified_total}).",
        )

    policy.refund_amount = refund_amt
    policy.refund_mode = payload.refund_mode
    policy.refund_reference = payload.refund_reference
    policy.refund_status = "processed"
    policy.refunded_at = utcnow_naive()

    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_policies",
        policy.id,
        f"Processed free-look refund of {refund_amt} ({payload.refund_mode}, ref={payload.refund_reference}).",
    )
    db.commit()
    db.refresh(policy)
    return _serialize_policy(db, tenant_id, policy)
