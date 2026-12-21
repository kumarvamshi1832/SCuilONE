from __future__ import annotations

import math
import uuid
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.agency import CompanyAgencyConnection
from app.models.insurance import (
    InsAgencyPlanCommission,
    InsClaim,
    InsCommissionLedger,
    InsCustomer,
    InsInsurerProfile,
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
    InsPolicyRenewRequest,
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
        "renewal_of_policy_id": policy.renewal_of_policy_id,
        "cumulative_bonus_percent": policy.cumulative_bonus_percent,
        "sum_insured": policy.sum_insured,
        "remaining_sum_insured": policy.remaining_sum_insured,
        "total_premium": policy.total_premium,
        "loading_percent": policy.loading_percent,
        "exclusions": policy.exclusions or [],
        "selected_riders": policy.selected_riders or [],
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
        "grace_period_end_date": policy.grace_period_end_date,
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
        selected_riders=list(getattr(proposal, "selected_riders", None) or []),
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
        grace_period_end_date=end_dt + timedelta(days=30),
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

    if payload.decision == "rejected":
        reject_reason = (payload.rejection_reason or payload.verification_notes or "").strip()
        if not reject_reason:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="rejection_reason is required when rejecting a payment.",
            )
        payment.verification_notes = reject_reason
    else:
        payment.verification_notes = payload.verification_notes

    payment.verification_status = payload.decision
    payment.verified_by_user_id = user_id
    payment.verified_at = utcnow_naive()

    if payload.decision == "verified":
        policy.payment_status = "verified"
        if policy.status == "pending_payment":
            policy.status = "active"
        # Auto-create commission ledger entry for partner agency if active rule exists
        if policy.agency_id is not None:
            existing_comm = (
                db.query(InsCommissionLedger.id)
                .filter(
                    InsCommissionLedger.payment_id == payment.id,
                    InsCommissionLedger.deleted_at.is_(None),
                )
                .first()
            )
            if not existing_comm:
                conn = (
                    db.query(CompanyAgencyConnection)
                    .filter(
                        CompanyAgencyConnection.company_tenant_id == tenant_id,
                        CompanyAgencyConnection.agency_id == policy.agency_id,
                        CompanyAgencyConnection.status == "Active",
                    )
                    .first()
                )
                if conn is not None:
                    payment_date = payment.paid_at.date() if payment.paid_at else date.today()
                    rule = (
                        db.query(InsAgencyPlanCommission)
                        .filter(
                            InsAgencyPlanCommission.tenant_id == tenant_id,
                            InsAgencyPlanCommission.company_agency_connection_id == conn.id,
                            InsAgencyPlanCommission.plan_id == policy.plan_id,
                            InsAgencyPlanCommission.is_active.is_(True),
                            InsAgencyPlanCommission.deleted_at.is_(None),
                            InsAgencyPlanCommission.effective_from <= payment_date,
                            or_(
                                InsAgencyPlanCommission.effective_to.is_(None),
                                InsAgencyPlanCommission.effective_to >= payment_date,
                            ),
                        )
                        .order_by(InsAgencyPlanCommission.effective_from.desc())
                        .first()
                    )
                    if rule is not None:
                        comm_type = "renewal" if policy.renewal_of_policy_id is not None else "new"
                        comm_pct = Decimal(
                            str(rule.renewal_percent if comm_type == "renewal" else rule.first_year_percent)
                        )
                        plan_obj = (
                            db.query(InsPlan)
                            .filter(InsPlan.id == policy.plan_id, InsPlan.tenant_id == tenant_id)
                            .first()
                        )
                        gst_pct = Decimal(str(plan_obj.gst_percent or 0)) if plan_obj else Decimal("0.00")
                        gst_divisor = Decimal("1.00") + (gst_pct / Decimal("100.00"))
                        # Proportional ex-GST share works identically for full and partial payments
                        prem_amt = _q2(Decimal(str(payment.amount)) / gst_divisor)
                        comm_amt = _q2(prem_amt * (comm_pct / Decimal("100.00")))
                        db.add(
                            InsCommissionLedger(
                                tenant_id=tenant_id,
                                policy_id=policy.id,
                                payment_id=payment.id,
                                agency_id=policy.agency_id,
                                agent_user_id=user_id,
                                commission_rule_id=rule.id,
                                commission_type=comm_type,
                                premium_amount=prem_amt,
                                commission_percent=_q2(comm_pct),
                                commission_amount=comm_amt,
                                status="pending",
                            )
                        )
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

    if payload.decision == "verified":
        from app.services.insurance_email_service import get_customer_email, send_insurance_email_alert

        recipient = get_customer_email(db, tenant_id, policy.customer_id)
        if recipient:
            send_insurance_email_alert(
                recipient,
                f"Policy Activated: {policy.policy_number}",
                (
                    f"Dear Customer,\n\n"
                    f"Your premium payment of INR {payment.amount} for policy {policy.policy_number} "
                    f"has been verified.\n"
                    f"Policy Status: {policy.status}\n"
                    f"Coverage Period: {policy.start_date.isoformat()} to {policy.end_date.isoformat()}\n\n"
                    f"You can download your Policy Schedule, Health E-Card, and Section 80D Tax Certificate "
                    f"from the Customer Portal.\n"
                ),
            )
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


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def list_renewals_due(
    db: Session,
    tenant_id: UUID,
    *,
    days: int = 30,
    as_of: date | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    """List policies expiring within `days` or currently inside their 30-day grace period."""
    today = as_of or date.today()
    horizon = today + timedelta(days=days)
    rows = (
        db.query(InsPolicy)
        .filter(
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.deleted_at.is_(None),
            InsPolicy.is_free_look_cancel.is_(False),
            InsPolicy.status.in_(["active", "grace_period"]),
            InsPolicy.end_date.isnot(None),
            InsPolicy.end_date <= horizon,
        )
        .order_by(InsPolicy.end_date.asc())
        .all()
    )
    due_items = []
    for p in rows:
        grace_end = p.grace_period_end_date or (p.end_date + timedelta(days=30))
        if grace_end < today:
            continue
        due_items.append(
            {
                "policy_id": p.id,
                "policy_number": p.policy_number,
                "customer_id": p.customer_id,
                "plan_id": p.plan_id,
                "status": p.status,
                "end_date": p.end_date,
                "grace_period_end_date": grace_end,
                "days_to_expiry": (p.end_date - today).days,
                "in_grace_period": today > p.end_date,
                "sum_insured": p.sum_insured,
                "cumulative_bonus_percent": p.cumulative_bonus_percent,
                "total_premium": p.total_premium,
            }
        )
    total = len(due_items)
    start_idx = (page - 1) * page_size
    page_items = due_items[start_idx : start_idx + page_size]
    pages = max(1, math.ceil(total / page_size)) if total else 1
    return {
        "items": page_items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
    }


def renew_policy(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    policy_id: UUID,
    payload: InsPolicyRenewRequest,
) -> dict:
    """Renew a policy within its 30-day grace period with NCB, age-band repricing & waiting-period continuity."""
    from app.services.insurance_quote_service import price_plan_from_db

    old_policy = (
        db.query(InsPolicy)
        .filter(
            InsPolicy.id == policy_id,
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.deleted_at.is_(None),
        )
        .first()
    )
    if not old_policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found.")

    if old_policy.status == "cancelled" or old_policy.is_free_look_cancel:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cancelled policies cannot be renewed.",
        )

    existing_renewal = (
        db.query(InsPolicy)
        .filter(
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.renewal_of_policy_id == old_policy.id,
            InsPolicy.deleted_at.is_(None),
        )
        .first()
    )
    if existing_renewal:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This policy has already been renewed.",
        )

    if not old_policy.end_date or not old_policy.start_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Policy must have valid start and end dates before renewal.",
        )

    renewal_dt = payload.renewal_date or date.today()
    grace_end = old_policy.grace_period_end_date or (old_policy.end_date + timedelta(days=30))

    if renewal_dt > grace_end:
        old_policy.status = "lapsed"
        old_policy.updated_at = utcnow_naive()
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Policy has lapsed beyond the 30-day grace period; a fresh proposal is required.",
        )

    # Continuous vs grace-period start date
    if renewal_dt <= old_policy.end_date + timedelta(days=1):
        new_start = old_policy.end_date + timedelta(days=1)
    else:
        new_start = renewal_dt
    new_end = _add_years_minus_one_day(new_start, payload.tenure_years)
    new_grace_end = new_end + timedelta(days=30)

    # Claim-free Cumulative Bonus (NCB)
    has_claim = (
        db.query(InsClaim.id)
        .filter(
            InsClaim.tenant_id == tenant_id,
            InsClaim.policy_id == old_policy.id,
            InsClaim.deleted_at.is_(None),
            InsClaim.status.in_(["preauth_approved", "approved", "settled"]),
        )
        .first()
        is not None
    )
    old_cb = _q2(Decimal(str(old_policy.cumulative_bonus_percent or 0)))
    max_cb = min(_q2(payload.max_ncb_percent), Decimal("100.00"))
    if has_claim:
        new_cb = old_cb
    else:
        new_cb = min(max_cb, _q2(old_cb + payload.ncb_increment_percent))

    # Recover base sum insured before prior cumulative bonus
    if old_cb > Decimal("0.00"):
        base_si = _q2(Decimal(str(old_policy.sum_insured)) / (Decimal("1.00") + old_cb / Decimal("100.00")))
    else:
        base_si = _q2(Decimal(str(old_policy.sum_insured)))
    new_si = _q2(base_si * (Decimal("1.00") + new_cb / Decimal("100.00")))

    # Waiting-period continuity
    elapsed_days = max(0, (new_start - old_policy.start_date).days)
    elapsed_months = elapsed_days // 30
    new_initial_wait = max(0, int(old_policy.initial_waiting_days or 0) - elapsed_days)
    new_ped_wait = max(0, int(old_policy.ped_waiting_months or 0) - elapsed_months)
    new_spec_wait = max(0, int(old_policy.specific_disease_waiting_months or 0) - elapsed_months)

    # Members snapshot
    old_members = (
        db.query(InsPolicyMember)
        .filter(
            InsPolicyMember.tenant_id == tenant_id,
            InsPolicyMember.policy_id == old_policy.id,
            InsPolicyMember.deleted_at.is_(None),
        )
        .order_by(InsPolicyMember.created_at.asc())
        .all()
    )

    # Age-band premium recalculation (if linked InsMember rows and active rates exist)
    cust = (
        db.query(InsCustomer)
        .filter(InsCustomer.id == old_policy.customer_id, InsCustomer.tenant_id == tenant_id)
        .first()
    )
    city_tier = int(cust.city_tier or 1) if cust and cust.city_tier else 1
    member_ids = [m.member_id for m in old_members if m.member_id is not None]
    rider_ids: set[UUID] = set()
    for r in (old_policy.selected_riders or []):
        if isinstance(r, dict) and r.get("rider_id"):
            try:
                rider_ids.add(UUID(str(r["rider_id"])))
            except (ValueError, TypeError):
                pass

    base_payable = _q2(Decimal(str(old_policy.total_premium)))
    if member_ids:
        try:
            quote = price_plan_from_db(
                db,
                tenant_id=tenant_id,
                plan_id=old_policy.plan_id,
                member_ids=member_ids,
                city_tier=city_tier,
                sum_insured=base_si,
                tenure_years=payload.tenure_years,
                selected_rider_ids=rider_ids or None,
                as_of=new_start,
            )
            base_payable = _q2(Decimal(str(quote["total_payable"])))
        except HTTPException:
            # Keep prior premium if tariff table has no matching row for renewal age band
            base_payable = _q2(Decimal(str(old_policy.total_premium)))

    loading_pct = _q2(Decimal(str(old_policy.loading_percent or 0)))
    loading_amt = _q2(base_payable * (loading_pct / Decimal("100.00")))
    final_payable = _q2(base_payable + loading_amt)

    # Linked renewal proposal (satisfies uq_ins_policies_proposal_active)
    ren_prop = InsProposal(
        tenant_id=tenant_id,
        proposal_number=f"INSP-REN-{new_start.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
        customer_id=old_policy.customer_id,
        plan_id=old_policy.plan_id,
        deal_id=old_policy.deal_id,
        agency_id=old_policy.agency_id,
        created_by_user_id=user_id,
        base_payable=base_payable,
        loading_percent=loading_pct,
        loading_amount=loading_amt,
        final_payable=final_payable,
        form_data={"renewal_of_policy_id": str(old_policy.id), "renewal_date": renewal_dt.isoformat()},
        medical_declaration={},
        documents=[],
        exclusions=list(old_policy.exclusions or []),
        selected_riders=list(old_policy.selected_riders or []),
        underwriting_status="approved",
        customer_acceptance_status="accepted",
        customer_accepted_at=utcnow_naive(),
        submitted_at=utcnow_naive(),
        decided_at=utcnow_naive(),
    )
    db.add(ren_prop)
    db.flush()

    new_policy = InsPolicy(
        tenant_id=tenant_id,
        policy_number=_generate_policy_number(new_start),
        proposal_id=ren_prop.id,
        customer_id=old_policy.customer_id,
        plan_id=old_policy.plan_id,
        deal_id=old_policy.deal_id,
        agency_id=old_policy.agency_id,
        renewal_of_policy_id=old_policy.id,
        cumulative_bonus_percent=new_cb,
        sum_insured=new_si,
        remaining_sum_insured=new_si,
        total_premium=final_payable,
        loading_percent=loading_pct,
        exclusions=list(old_policy.exclusions or []),
        selected_riders=list(old_policy.selected_riders or []),
        deductible_amount=Decimal(str(old_policy.deductible_amount or 0)),
        sub_limits=old_policy.sub_limits,
        copay_percent=old_policy.copay_percent,
        copay_from_age=old_policy.copay_from_age,
        room_rent_cap_percent=old_policy.room_rent_cap_percent,
        icu_cap_percent=old_policy.icu_cap_percent,
        proportionate_deduction=old_policy.proportionate_deduction,
        initial_waiting_days=new_initial_wait,
        ped_waiting_months=new_ped_wait,
        specific_disease_waiting_months=new_spec_wait,
        start_date=new_start,
        end_date=new_end,
        free_look_end_date=new_start + timedelta(days=15),
        grace_period_end_date=new_grace_end,
        nominee_name=(payload.nominee_name.strip() if payload.nominee_name else old_policy.nominee_name),
        nominee_relation=(payload.nominee_relation.strip() if payload.nominee_relation else old_policy.nominee_relation),
        nominee_phone=(payload.nominee_phone.strip() if payload.nominee_phone else old_policy.nominee_phone),
        policy_documents=[],
        status="pending_payment",
        payment_status="pending",
        is_free_look_cancel=False,
    )
    db.add(new_policy)
    db.flush()

    for m in old_members:
        db.add(
            InsPolicyMember(
                tenant_id=tenant_id,
                policy_id=new_policy.id,
                member_id=m.member_id,
                full_name=m.full_name,
                relation=m.relation,
                dob=m.dob,
                gender=m.gender,
                is_smoker=m.is_smoker,
                conditions_snapshot=list(m.conditions_snapshot or []),
            )
        )

    old_policy.status = "expired" if renewal_dt >= old_policy.end_date else old_policy.status
    old_policy.updated_at = utcnow_naive()

    log_audit(
        db,
        tenant_id,
        user_id,
        "RENEW",
        "ins_policies",
        new_policy.id,
        f"Renewed policy {old_policy.policy_number} into {new_policy.policy_number} (NCB {new_cb}%).",
    )
    db.commit()
    db.refresh(new_policy)
    return _serialize_policy(db, tenant_id, new_policy)


def get_policy_pdf_bytes(
    db: Session,
    tenant_id: UUID,
    policy_id: UUID,
    *,
    kind: str,
    customer_id: UUID | None = None,
) -> tuple[bytes, str]:
    """Generate Policy Schedule or Health E-Card PDF bytes (returns (bytes, filename))."""
    from app.services.insurance_pdf_service import generate_health_ecard_pdf, generate_policy_schedule_pdf

    q = db.query(InsPolicy).filter(InsPolicy.id == policy_id, InsPolicy.tenant_id == tenant_id)
    if customer_id is not None:
        q = q.filter(InsPolicy.customer_id == customer_id)
    policy = q.first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance policy not found.")

    plan = db.query(InsPlan).filter(InsPlan.id == policy.plan_id, InsPlan.tenant_id == tenant_id).first()
    customer = (
        db.query(InsCustomer)
        .filter(InsCustomer.id == policy.customer_id, InsCustomer.tenant_id == tenant_id)
        .first()
    )
    if not plan or not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy plan or customer not found.")

    members = (
        db.query(InsPolicyMember)
        .filter(InsPolicyMember.tenant_id == tenant_id, InsPolicyMember.policy_id == policy.id)
        .order_by(InsPolicyMember.created_at.asc())
        .all()
    )
    insurer_profile = (
        db.query(InsInsurerProfile).filter(InsInsurerProfile.tenant_id == tenant_id).first()
    )

    safe_num = (policy.policy_number or str(policy.id)).replace(" ", "_")
    if kind == "ecard":
        return generate_health_ecard_pdf(policy, customer, members, insurer_profile), f"{safe_num}_ecard.pdf"
    return generate_policy_schedule_pdf(policy, plan, customer, members, insurer_profile), f"{safe_num}_schedule.pdf"


def get_policy_tax_certificate_pdf_bytes(
    db: Session,
    tenant_id: UUID,
    policy_id: UUID,
    *,
    customer_id: UUID | None = None,
) -> tuple[bytes, str]:
    """Generate Section 80D Tax Certificate PDF bytes (requires verified payment)."""
    from app.services.insurance_pdf_service import generate_80d_tax_certificate_pdf

    q = db.query(InsPolicy).filter(InsPolicy.id == policy_id, InsPolicy.tenant_id == tenant_id)
    if customer_id is not None:
        q = q.filter(InsPolicy.customer_id == customer_id)
    policy = q.first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance policy not found.")

    verified_payment = (
        db.query(InsPolicyPayment)
        .filter(
            InsPolicyPayment.tenant_id == tenant_id,
            InsPolicyPayment.policy_id == policy.id,
            InsPolicyPayment.verification_status == "verified",
        )
        .order_by(
            InsPolicyPayment.verified_at.desc(),
            InsPolicyPayment.paid_at.desc(),
            InsPolicyPayment.created_at.desc(),
        )
        .first()
    )
    if not verified_payment:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Section 80D tax certificate requires a verified premium payment.",
        )

    plan = db.query(InsPlan).filter(InsPlan.id == policy.plan_id, InsPlan.tenant_id == tenant_id).first()
    customer = (
        db.query(InsCustomer)
        .filter(InsCustomer.id == policy.customer_id, InsCustomer.tenant_id == tenant_id)
        .first()
    )
    if not plan or not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy plan or customer not found.")

    members = (
        db.query(InsPolicyMember)
        .filter(InsPolicyMember.tenant_id == tenant_id, InsPolicyMember.policy_id == policy.id)
        .order_by(InsPolicyMember.created_at.asc())
        .all()
    )
    insurer_profile = (
        db.query(InsInsurerProfile).filter(InsInsurerProfile.tenant_id == tenant_id).first()
    )

    safe_num = (policy.policy_number or str(policy.id)).replace(" ", "_")
    return (
        generate_80d_tax_certificate_pdf(policy, plan, customer, members, verified_payment, insurer_profile),
        f"{safe_num}_80d_tax_certificate.pdf",
    )
