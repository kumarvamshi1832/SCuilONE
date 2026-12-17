from __future__ import annotations

import math
import uuid
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.insurance import (
    InsClaim,
    InsCommissionLedger,
    InsCustomer,
    InsPolicy,
    InsPolicyEndorsement,
    InsPolicyMember,
    InsPolicyPayment,
    InsProposal,
)
from app.models.mixins import utcnow_naive
from app.schemas.insurance_day4 import (
    InsCommissionPayoutRequest,
    InsPolicyEndorsementCreate,
    InsPolicyEndorsementDecideRequest,
)
from app.services.audit_service import log_audit

_ALLOWED_CONTACT_FIELDS = {"city", "state", "city_tier", "email", "phone"}
_ALLOWED_RELATIONS = {"self", "spouse", "son", "daughter", "father", "mother"}


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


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


# ─── Commission Ledger ────────────────────────────────────────────────────────
def list_commission_ledger(
    db: Session,
    tenant_id: UUID,
    *,
    agency_id: UUID | None = None,
    policy_id: UUID | None = None,
    status_filter: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(InsCommissionLedger).filter(
        InsCommissionLedger.tenant_id == tenant_id,
        InsCommissionLedger.deleted_at.is_(None),
    )
    if agency_id is not None:
        q = q.filter(InsCommissionLedger.agency_id == agency_id)
    if policy_id is not None:
        q = q.filter(InsCommissionLedger.policy_id == policy_id)
    if status_filter:
        q = q.filter(InsCommissionLedger.status == status_filter)
    q = q.order_by(InsCommissionLedger.created_at.desc())
    return _paginate(q, page, page_size)


def decide_commission_payout(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    ledger_id: UUID,
    payload: InsCommissionPayoutRequest,
) -> InsCommissionLedger:
    entry = (
        db.query(InsCommissionLedger)
        .filter(
            InsCommissionLedger.id == ledger_id,
            InsCommissionLedger.tenant_id == tenant_id,
            InsCommissionLedger.deleted_at.is_(None),
        )
        .first()
    )
    if not entry:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commission ledger entry not found.")

    allowed: dict[str, set[str]] = {
        "pending": {"approved", "rejected"},
        "approved": {"paid", "rejected"},
    }
    if payload.decision not in allowed.get(entry.status, set()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot transition commission ledger from '{entry.status}' to '{payload.decision}'.",
        )

    if payload.decision == "paid":
        if not payload.payout_mode or not payload.payout_reference:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="payout_mode and payout_reference are required when marking commission as paid.",
            )
        entry.payout_mode = payload.payout_mode
        entry.payout_reference = payload.payout_reference.strip()
        entry.paid_at = utcnow_naive()

    entry.status = payload.decision
    entry.approved_by_user_id = user_id
    if payload.notes is not None:
        entry.notes = payload.notes.strip() or None
    entry.updated_at = utcnow_naive()

    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_commission_ledger",
        entry.id,
        f"Commission ledger {entry.id} marked '{entry.status}' ({entry.commission_amount}).",
    )
    db.commit()
    db.refresh(entry)
    return entry


# ─── Policy Endorsements ──────────────────────────────────────────────────────
def list_endorsements(
    db: Session,
    tenant_id: UUID,
    *,
    policy_id: UUID | None = None,
    status_filter: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(InsPolicyEndorsement).filter(
        InsPolicyEndorsement.tenant_id == tenant_id,
        InsPolicyEndorsement.deleted_at.is_(None),
    )
    if policy_id is not None:
        q = q.filter(InsPolicyEndorsement.policy_id == policy_id)
    if status_filter:
        q = q.filter(InsPolicyEndorsement.status == status_filter)
    q = q.order_by(InsPolicyEndorsement.created_at.desc())
    return _paginate(q, page, page_size)


def create_endorsement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    policy_id: UUID,
    payload: InsPolicyEndorsementCreate,
    *,
    portal_user_id: UUID | None = None,
) -> InsPolicyEndorsement:
    policy = (
        db.query(InsPolicy)
        .filter(
            InsPolicy.id == policy_id,
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.deleted_at.is_(None),
        )
        .first()
    )
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found.")

    if policy.status in ("cancelled", "expired", "lapsed") or policy.is_free_look_cancel:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot request an endorsement when policy status is '{policy.status}'.",
        )

    data = dict(payload.request_data or {})
    if payload.endorsement_type == "update_nominee":
        if not str(data.get("nominee_name") or "").strip() or not str(data.get("nominee_relation") or "").strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="nominee_name and nominee_relation are required for update_nominee.",
            )
    elif payload.endorsement_type == "add_member":
        rel = str(data.get("relation") or "").strip().lower()
        if not str(data.get("full_name") or "").strip() or rel not in _ALLOWED_RELATIONS or not data.get("dob"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="full_name, valid relation, and dob (YYYY-MM-DD) are required for add_member.",
            )
        try:
            date.fromisoformat(str(data["dob"]))
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="dob must be in YYYY-MM-DD format.",
            )
    elif payload.endorsement_type == "contact_update":
        if not any(k in _ALLOWED_CONTACT_FIELDS for k in data.keys()):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"At least one allowed contact field is required: {sorted(_ALLOWED_CONTACT_FIELDS)}.",
            )

    end_number = f"INSEND-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    endorsement = InsPolicyEndorsement(
        tenant_id=tenant_id,
        policy_id=policy.id,
        endorsement_number=end_number,
        endorsement_type=payload.endorsement_type,
        request_data=data,
        pro_rata_premium=_q2(payload.pro_rata_premium),
        status="pending",
        requested_by_user_id=user_id,
        requested_by_portal_user_id=portal_user_id,
    )
    db.add(endorsement)
    db.flush()

    log_audit(
        db,
        tenant_id,
        user_id,
        "CREATE",
        "ins_policy_endorsements",
        endorsement.id,
        f"Created {endorsement.endorsement_type} endorsement {endorsement.endorsement_number} on policy {policy.policy_number}.",
    )
    db.commit()
    db.refresh(endorsement)
    return endorsement


def decide_endorsement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    endorsement_id: UUID,
    payload: InsPolicyEndorsementDecideRequest,
) -> InsPolicyEndorsement:
    endorsement = (
        db.query(InsPolicyEndorsement)
        .filter(
            InsPolicyEndorsement.id == endorsement_id,
            InsPolicyEndorsement.tenant_id == tenant_id,
            InsPolicyEndorsement.deleted_at.is_(None),
        )
        .first()
    )
    if not endorsement:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Endorsement not found.")

    if endorsement.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Endorsement is already '{endorsement.status}'.",
        )

    policy = (
        db.query(InsPolicy)
        .filter(
            InsPolicy.id == endorsement.policy_id,
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.deleted_at.is_(None),
        )
        .first()
    )
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found.")

    if payload.decision == "approved":
        data = endorsement.request_data or {}
        if endorsement.endorsement_type == "update_nominee":
            policy.nominee_name = str(data["nominee_name"]).strip()
            policy.nominee_relation = str(data["nominee_relation"]).strip()
            if data.get("nominee_phone") is not None:
                policy.nominee_phone = str(data["nominee_phone"]).strip() or None
            policy.updated_at = utcnow_naive()

        elif endorsement.endorsement_type == "add_member":
            member_dob = date.fromisoformat(str(data["dob"]))
            db.add(
                InsPolicyMember(
                    tenant_id=tenant_id,
                    policy_id=policy.id,
                    member_id=None,
                    full_name=str(data["full_name"]).strip(),
                    relation=str(data["relation"]).strip().lower(),
                    dob=member_dob,
                    gender=str(data["gender"]).strip().lower() if data.get("gender") else None,
                    is_smoker=bool(data.get("is_smoker", False)),
                    conditions_snapshot=[],
                )
            )
            prorata = _q2(Decimal(str(endorsement.pro_rata_premium or 0)))
            if prorata > Decimal("0.00"):
                policy.total_premium = _q2(Decimal(str(policy.total_premium)) + prorata)
                policy.updated_at = utcnow_naive()

        elif endorsement.endorsement_type == "contact_update":
            cust = (
                db.query(InsCustomer)
                .filter(InsCustomer.id == policy.customer_id, InsCustomer.tenant_id == tenant_id)
                .first()
            )
            if cust:
                for field in _ALLOWED_CONTACT_FIELDS:
                    if field in data and data[field] is not None:
                        setattr(cust, field, data[field])
                cust.updated_at = utcnow_naive()

    endorsement.status = payload.decision
    endorsement.decided_by_user_id = user_id
    endorsement.decision_notes = payload.decision_notes.strip() if payload.decision_notes else None
    endorsement.decided_at = utcnow_naive()
    endorsement.updated_at = utcnow_naive()

    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_policy_endorsements",
        endorsement.id,
        f"Endorsement {endorsement.endorsement_number} ({endorsement.endorsement_type}) {endorsement.status}.",
    )
    db.commit()
    db.refresh(endorsement)
    return endorsement


# ─── KPI Analytics Summary ────────────────────────────────────────────────────
def get_insurance_analytics_summary(
    db: Session,
    tenant_id: UUID,
    *,
    as_of: date | None = None,
) -> dict:
    """Deterministic tenant-scoped Health Insurance KPI summary."""
    from sqlalchemy import func

    today = as_of or date.today()
    horizon = today + timedelta(days=30)

    active_policies = (
        db.query(InsPolicy.id)
        .filter(
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.deleted_at.is_(None),
            InsPolicy.status == "active",
        )
        .count()
    )
    pending_payment_policies = (
        db.query(InsPolicy.id)
        .filter(
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.deleted_at.is_(None),
            InsPolicy.status == "pending_payment",
        )
        .count()
    )
    gwp_raw = (
        db.query(func.coalesce(func.sum(InsPolicyPayment.amount), 0))
        .filter(
            InsPolicyPayment.tenant_id == tenant_id,
            InsPolicyPayment.deleted_at.is_(None),
            InsPolicyPayment.verification_status == "verified",
        )
        .scalar()
    )
    pending_underwriting = (
        db.query(InsProposal.id)
        .filter(
            InsProposal.tenant_id == tenant_id,
            InsProposal.deleted_at.is_(None),
            InsProposal.underwriting_status.in_(["submitted", "under_review", "more_info_requested"]),
        )
        .count()
    )
    open_claims = (
        db.query(InsClaim.id)
        .filter(
            InsClaim.tenant_id == tenant_id,
            InsClaim.deleted_at.is_(None),
            InsClaim.status.in_(["submitted", "under_review", "query_raised", "preauth_approved"]),
        )
        .count()
    )
    settled_raw = (
        db.query(func.coalesce(func.sum(InsClaim.settled_amount), 0))
        .filter(
            InsClaim.tenant_id == tenant_id,
            InsClaim.deleted_at.is_(None),
            InsClaim.status == "settled",
        )
        .scalar()
    )
    candidate_renewals = (
        db.query(InsPolicy)
        .filter(
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.deleted_at.is_(None),
            InsPolicy.is_free_look_cancel.is_(False),
            InsPolicy.status.in_(["active", "grace_period"]),
            InsPolicy.end_date.isnot(None),
            InsPolicy.end_date <= horizon,
        )
        .all()
    )
    renewals_due_30_days = sum(
        1
        for p in candidate_renewals
        if (p.grace_period_end_date or (p.end_date + timedelta(days=30))) >= today
    )
    refunds_pending = (
        db.query(InsPolicy.id)
        .filter(
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.deleted_at.is_(None),
            InsPolicy.refund_status == "pending",
        )
        .count()
    )
    refunds_raw = (
        db.query(func.coalesce(func.sum(InsPolicy.refund_amount), 0))
        .filter(
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.deleted_at.is_(None),
            InsPolicy.refund_status == "processed",
        )
        .scalar()
    )
    comm_pending_raw = (
        db.query(func.coalesce(func.sum(InsCommissionLedger.commission_amount), 0))
        .filter(
            InsCommissionLedger.tenant_id == tenant_id,
            InsCommissionLedger.deleted_at.is_(None),
            InsCommissionLedger.status.in_(["pending", "approved"]),
        )
        .scalar()
    )
    comm_paid_raw = (
        db.query(func.coalesce(func.sum(InsCommissionLedger.commission_amount), 0))
        .filter(
            InsCommissionLedger.tenant_id == tenant_id,
            InsCommissionLedger.deleted_at.is_(None),
            InsCommissionLedger.status == "paid",
        )
        .scalar()
    )
    pending_endorsements = (
        db.query(InsPolicyEndorsement.id)
        .filter(
            InsPolicyEndorsement.tenant_id == tenant_id,
            InsPolicyEndorsement.deleted_at.is_(None),
            InsPolicyEndorsement.status == "pending",
        )
        .count()
    )

    return {
        "active_policies": active_policies,
        "pending_payment_policies": pending_payment_policies,
        "total_gwp_collected": _q2(Decimal(str(gwp_raw or 0))),
        "pending_underwriting": pending_underwriting,
        "open_claims": open_claims,
        "settled_claims_amount": _q2(Decimal(str(settled_raw or 0))),
        "renewals_due_30_days": renewals_due_30_days,
        "refunds_pending": refunds_pending,
        "refunds_processed_amount": _q2(Decimal(str(refunds_raw or 0))),
        "commissions_pending_amount": _q2(Decimal(str(comm_pending_raw or 0))),
        "commissions_paid_amount": _q2(Decimal(str(comm_paid_raw or 0))),
        "pending_endorsements": pending_endorsements,
    }
