"""Term Life Death Claims service (Section 45, 12m Suicide Clause, Rider Payout, Nominee Split & Settlement PDF)."""
from __future__ import annotations

import calendar
import math
import uuid
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.insurance import InsCustomer, InsInsurerProfile
from app.models.term_life import TlDeathClaim, TlDeathClaimHistory, TlPlan, TlPolicy, TlPolicyNominee
from app.schemas.term_life import (
    TlDeathClaimAdjudicateRequest,
    TlDeathClaimCreate,
    TlDeathClaimQueryRequest,
    TlDeathClaimSettleRequest,
)
from app.services.audit_service import log_audit
from app.services.insurance_pdf_service import _build_pdf, _fmt_date, _fmt_money

TWO_DP = Decimal("0.01")

NATURAL_DOCS = ["death_certificate", "policy_document", "nominee_kyc", "nominee_bank_proof", "medical_summary"]
CAUSE_EXTRA_DOCS = {
    "natural": [],
    "accidental": ["fir_copy", "post_mortem_report"],
    "suicide": ["police_report", "post_mortem_report"],
}


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:
        return d.replace(year=d.year + years, day=28)


def _add_months(d: date, months: int) -> date:
    if months <= 0:
        return d
    total = (d.month - 1) + months
    year = d.year + total // 12
    month = total % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _paginate(query, page: int, page_size: int) -> dict:
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    pages = max(1, math.ceil(total / page_size)) if total else 1
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages}


def _record_history(
    db: Session,
    tenant_id: UUID,
    claim_id: UUID,
    from_status: str | None,
    to_status: str,
    user_id: UUID | None,
    note: str | None = None,
) -> None:
    db.add(
        TlDeathClaimHistory(
            tenant_id=tenant_id,
            claim_id=claim_id,
            from_status=from_status,
            to_status=to_status,
            changed_by_user_id=user_id,
            note=note,
        )
    )


def evaluate_death_claim_rules(
    policy: TlPolicy,
    nominees: list[TlPolicyNominee],
    cause_of_death: str,
    date_of_death: date,
) -> dict:
    """Pure deterministic Term Life death claim rule evaluation."""
    if policy.status not in ("active", "grace_period"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Death claim cannot be intimated when policy status is '{policy.status}'.",
        )
    if date_of_death < policy.start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="date_of_death cannot be before policy start_date.",
        )
    if policy.status == "grace_period" and policy.grace_period_end_date and date_of_death > policy.grace_period_end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Policy grace period had expired on date_of_death.",
        )
    if policy.status == "active" and date_of_death > policy.end_date:
        if not (policy.grace_period_end_date and date_of_death <= policy.grace_period_end_date):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="date_of_death is outside policy coverage period.",
            )

    # 1. Section 45 Contestability (default 3 years from effective_or_revival_date)
    contest_cutoff = _add_years(policy.effective_or_revival_date, int(policy.contestability_years or 0))
    if date_of_death < contest_cutoff:
        early_claim_review_required = True
        section_45_protected = False
    else:
        early_claim_review_required = False
        section_45_protected = True

    # 2. Suicide Clause (default 12 months from effective_or_revival_date)
    suicide_months = int(policy.suicide_clause_months or 0)
    suicide_cutoff = _add_months(policy.effective_or_revival_date, suicide_months)
    if cause_of_death == "suicide" and suicide_months > 0 and date_of_death < suicide_cutoff:
        suicide_clause_triggered = True
        base_payout = _q2(Decimal(str(policy.annual_premium)) * Decimal("0.80"))
    else:
        suicide_clause_triggered = False
        base_payout = _q2(Decimal(str(policy.sum_assured)))

    # 3. Accidental Death Rider
    rider_payout = Decimal("0.00")
    if cause_of_death == "accidental" and not suicide_clause_triggered:
        for r in policy.selected_riders or []:
            if r.get("rider_code") == "accidental_death":
                if "payout_amount" in r and r["payout_amount"] is not None:
                    rider_payout = _q2(rider_payout + Decimal(str(r["payout_amount"])))
                elif r.get("payout_type") == "fixed":
                    rider_payout = _q2(rider_payout + Decimal(str(r.get("payout_value", 0))))
                else:
                    rider_payout = _q2(
                        rider_payout
                        + Decimal(str(policy.sum_assured)) * Decimal(str(r.get("payout_value", 0))) / Decimal("100.00")
                    )

    payout_amount = _q2(base_payout + rider_payout)

    # 4. Nominee Payout Split (exact Decimal sum == payout_amount)
    active_nominees = [n for n in nominees if n.deleted_at is None]
    nominee_splits: list[dict] = []
    running = Decimal("0.00")
    for idx, nom in enumerate(active_nominees):
        share_pct = _q2(Decimal(str(nom.share_percent)))
        if idx == len(active_nominees) - 1:
            amt = _q2(payout_amount - running)
        else:
            amt = _q2(payout_amount * share_pct / Decimal("100.00"))
            running = _q2(running + amt)
        nominee_splits.append(
            {
                "nominee_id": str(nom.id),
                "full_name": nom.full_name,
                "relation": nom.relation,
                "share_percent": str(share_pct),
                "payout_amount": str(amt),
                "bank_account_masked": nom.bank_account_masked,
            }
        )

    # 5. Dynamic required_documents
    required_docs = list(NATURAL_DOCS) + list(CAUSE_EXTRA_DOCS.get(cause_of_death, []))

    return {
        "early_claim_review_required": early_claim_review_required,
        "section_45_protected": section_45_protected,
        "suicide_clause_triggered": suicide_clause_triggered,
        "payout_amount": payout_amount,
        "payout_split": {
            "total_payout": str(payout_amount),
            "base_payout": str(base_payout),
            "rider_payout": str(rider_payout),
            "nominees": nominee_splits,
        },
        "required_documents": required_docs,
    }


def _get_claim(db: Session, tenant_id: UUID, claim_id: UUID, *, customer_id: UUID | None = None) -> TlDeathClaim:
    q = db.query(TlDeathClaim).filter(
        TlDeathClaim.id == claim_id,
        TlDeathClaim.tenant_id == tenant_id,
        TlDeathClaim.deleted_at.is_(None),
    )
    if customer_id is not None:
        q = q.join(TlPolicy, TlPolicy.id == TlDeathClaim.policy_id).filter(
            TlPolicy.tenant_id == tenant_id,
            TlPolicy.customer_id == customer_id,
            TlPolicy.deleted_at.is_(None),
        )
    claim = q.first()
    if not claim:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life death claim not found.")
    return claim


def intimate_death_claim(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    payload: TlDeathClaimCreate,
    *,
    reported_via: str,
    customer_id: UUID | None = None,
) -> TlDeathClaim:
    pol_q = db.query(TlPolicy).filter(
        TlPolicy.id == payload.policy_id,
        TlPolicy.tenant_id == tenant_id,
        TlPolicy.deleted_at.is_(None),
    )
    if customer_id is not None:
        pol_q = pol_q.filter(TlPolicy.customer_id == customer_id)
    policy = pol_q.first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life policy not found.")

    nominees = (
        db.query(TlPolicyNominee)
        .filter(
            TlPolicyNominee.tenant_id == tenant_id,
            TlPolicyNominee.policy_id == policy.id,
            TlPolicyNominee.deleted_at.is_(None),
        )
        .order_by(TlPolicyNominee.created_at.asc())
        .all()
    )
    eval_res = evaluate_death_claim_rules(policy, nominees, payload.cause_of_death, payload.date_of_death)

    claim = TlDeathClaim(
        tenant_id=tenant_id,
        claim_number=f"TLCLM-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
        policy_id=policy.id,
        reported_via=reported_via,
        reporter_name=payload.reporter_name.strip(),
        reporter_relation=payload.reporter_relation.strip(),
        reporter_email=payload.reporter_email,
        cause_of_death=payload.cause_of_death,
        date_of_death=payload.date_of_death,
        place_of_death=payload.place_of_death,
        required_documents=eval_res["required_documents"],
        documents=[],
        early_claim_review_required=eval_res["early_claim_review_required"],
        section_45_protected=eval_res["section_45_protected"],
        suicide_clause_triggered=eval_res["suicide_clause_triggered"],
        payout_amount=eval_res["payout_amount"],
        payout_split=eval_res["payout_split"],
        status="intimated",
        created_by_user_id=user_id,
    )
    db.add(claim)
    db.flush()
    _record_history(
        db,
        tenant_id,
        claim.id,
        None,
        "intimated",
        user_id,
        payload.note or f"Death claim intimated via {reported_via}.",
    )
    log_audit(
        db,
        tenant_id,
        user_id,
        "CREATE",
        "tl_death_claims",
        claim.id,
        f"Intimated term life death claim {claim.claim_number} ({reported_via}).",
    )
    db.commit()
    db.refresh(claim)

    from app.services.term_life_email_service import send_term_life_claim_alert

    send_term_life_claim_alert(db, tenant_id, claim, policy, "Claim Intimated")
    return claim


def list_claims(
    db: Session,
    tenant_id: UUID,
    *,
    status_filter: str | None = None,
    policy_id: UUID | None = None,
    customer_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(TlDeathClaim).filter(TlDeathClaim.tenant_id == tenant_id, TlDeathClaim.deleted_at.is_(None))
    if customer_id is not None:
        q = q.join(TlPolicy, TlPolicy.id == TlDeathClaim.policy_id).filter(
            TlPolicy.tenant_id == tenant_id,
            TlPolicy.customer_id == customer_id,
            TlPolicy.deleted_at.is_(None),
        )
    if status_filter:
        q = q.filter(TlDeathClaim.status == status_filter)
    if policy_id:
        q = q.filter(TlDeathClaim.policy_id == policy_id)
    return _paginate(q.order_by(TlDeathClaim.created_at.desc()), page, page_size)


def get_claim(db: Session, tenant_id: UUID, claim_id: UUID, *, customer_id: UUID | None = None) -> TlDeathClaim:
    return _get_claim(db, tenant_id, claim_id, customer_id=customer_id)


def get_claim_timeline(
    db: Session, tenant_id: UUID, claim_id: UUID, *, customer_id: UUID | None = None
) -> list[TlDeathClaimHistory]:
    _get_claim(db, tenant_id, claim_id, customer_id=customer_id)
    return (
        db.query(TlDeathClaimHistory)
        .filter(
            TlDeathClaimHistory.tenant_id == tenant_id,
            TlDeathClaimHistory.claim_id == claim_id,
            TlDeathClaimHistory.deleted_at.is_(None),
        )
        .order_by(TlDeathClaimHistory.created_at.asc())
        .all()
    )


def get_claim_for_upload(
    db: Session, tenant_id: UUID, claim_id: UUID, *, customer_id: UUID | None = None
) -> TlDeathClaim:
    claim = _get_claim(db, tenant_id, claim_id, customer_id=customer_id)
    if claim.status in ("rejected", "settled"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot upload documents to a '{claim.status}' claim.",
        )
    return claim


def add_claim_document(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    claim_id: UUID,
    *,
    doc_type: str,
    file_name: str,
    url: str,
    notes: str | None = None,
    customer_id: UUID | None = None,
) -> TlDeathClaim:
    claim = get_claim_for_upload(db, tenant_id, claim_id, customer_id=customer_id)
    docs = list(claim.documents or [])
    docs.append(
        {
            "id": str(uuid.uuid4()),
            "doc_type": doc_type,
            "file_name": file_name,
            "url": url,
            "notes": notes,
            "uploaded_at": utcnow_naive().isoformat(),
            "verification_status": "pending",
            "verified_by_user_id": None,
            "verified_at": None,
            "rejection_reason": None,
            "ocr_status": "not_run",
            "ocr_summary": None,
        }
    )
    claim.documents = docs
    if claim.status == "intimated":
        prev = claim.status
        claim.status = "documents_submitted"
        _record_history(db, tenant_id, claim.id, prev, "documents_submitted", user_id, f"Uploaded {doc_type}.")
    claim.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "tl_death_claims", claim.id, f"Uploaded document ({doc_type}) on {claim.claim_number}.")
    db.commit()
    db.refresh(claim)
    return claim


def verify_claim_document(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    claim_id: UUID,
    doc_id: str,
    *,
    decision: str,
    rejection_reason: str | None = None,
    ocr_summary: dict | None = None,
) -> TlDeathClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if decision == "rejected" and not (rejection_reason and rejection_reason.strip()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="rejection_reason is required when rejecting a claim document.",
        )

    docs = [dict(d) if isinstance(d, dict) else d for d in (claim.documents or [])]
    target_idx = None
    for idx, d in enumerate(docs):
        if isinstance(d, dict) and d.get("id") and str(d.get("id")) == str(doc_id):
            target_idx = idx
            break
    if target_idx is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim document not found.")

    doc = dict(docs[target_idx])
    doc["verification_status"] = decision
    doc["verified_by_user_id"] = str(user_id)
    doc["verified_at"] = utcnow_naive().isoformat()
    doc["rejection_reason"] = rejection_reason.strip() if (decision == "rejected" and rejection_reason) else None
    if ocr_summary is not None:
        doc["ocr_summary"] = ocr_summary
        doc["ocr_status"] = "completed"
    else:
        doc.setdefault("ocr_status", "not_run")
        doc.setdefault("ocr_summary", None)
    docs[target_idx] = doc
    claim.documents = docs
    claim.updated_at = utcnow_naive()

    _record_history(
        db,
        tenant_id,
        claim.id,
        claim.status,
        claim.status,
        user_id,
        f"Document {doc_id} marked '{decision}'.",
    )
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "tl_death_claims",
        claim.id,
        f"Document {doc_id} verification status set to '{decision}' on {claim.claim_number}.",
    )
    db.commit()
    db.refresh(claim)
    return claim


def raise_claim_query(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    claim_id: UUID,
    payload: TlDeathClaimQueryRequest,
) -> TlDeathClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if claim.status not in ("intimated", "documents_submitted", "under_review"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Query cannot be raised from status '{claim.status}'.",
        )
    prev = claim.status
    claim.status = "query_raised"
    claim.query_message = payload.query_message.strip()
    claim.updated_at = utcnow_naive()
    _record_history(db, tenant_id, claim.id, prev, "query_raised", user_id, "Query raised for additional documents.")
    log_audit(db, tenant_id, user_id, "UPDATE", "tl_death_claims", claim.id, f"Raised query on {claim.claim_number}.")
    db.commit()
    db.refresh(claim)

    from app.services.term_life_email_service import send_term_life_claim_alert

    send_term_life_claim_alert(db, tenant_id, claim, None, "Query Raised")
    return claim


def adjudicate_claim(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    claim_id: UUID,
    payload: TlDeathClaimAdjudicateRequest,
) -> TlDeathClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    allowed_from = {
        "under_review": {"intimated", "documents_submitted", "query_raised"},
        "approved": {"intimated", "documents_submitted", "under_review", "query_raised"},
        "rejected": {"intimated", "documents_submitted", "under_review", "query_raised"},
    }
    if claim.status not in allowed_from.get(payload.decision, set()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid claim transition '{claim.status}' -> '{payload.decision}'.",
        )
    if payload.decision == "rejected" and not (payload.rejection_reason and payload.rejection_reason.strip()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="rejection_reason is required when rejecting a death claim.",
        )

    prev = claim.status
    claim.status = payload.decision
    if payload.decision == "rejected":
        claim.rejection_reason = payload.rejection_reason.strip()
    claim.updated_at = utcnow_naive()
    _record_history(db, tenant_id, claim.id, prev, payload.decision, user_id, payload.note or f"Claim moved to {payload.decision}.")
    log_audit(db, tenant_id, user_id, "UPDATE", "tl_death_claims", claim.id, f"Adjudicated {claim.claim_number}: {prev} -> {payload.decision}.")
    db.commit()
    db.refresh(claim)

    if payload.decision in ("approved", "rejected"):
        from app.services.term_life_email_service import send_term_life_claim_alert

        label = "Claim Approved" if payload.decision == "approved" else "Claim Rejected"
        send_term_life_claim_alert(db, tenant_id, claim, None, label)
    return claim


def settle_claim(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    claim_id: UUID,
    payload: TlDeathClaimSettleRequest,
) -> TlDeathClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if claim.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only 'approved' claims can be settled (current status: '{claim.status}').",
        )
    policy = (
        db.query(TlPolicy)
        .filter(TlPolicy.id == claim.policy_id, TlPolicy.tenant_id == tenant_id, TlPolicy.deleted_at.is_(None))
        .first()
    )
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life policy not found.")

    prev = claim.status
    claim.status = "settled"
    claim.settlement_reference = payload.settlement_reference.strip()
    claim.settled_at = utcnow_naive()
    claim.updated_at = utcnow_naive()
    policy.status = "claimed"
    policy.updated_at = utcnow_naive()

    _record_history(
        db,
        tenant_id,
        claim.id,
        prev,
        "settled",
        user_id,
        payload.note or f"Settled claim (ref: {claim.settlement_reference}).",
    )
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "tl_death_claims",
        claim.id,
        f"Settled claim {claim.claim_number}; policy {policy.policy_number} marked 'claimed'.",
    )

    # Auto-deactivate deceased policyholder's portal account & flag other active family policies
    from app.models.customer_portal import CustomerPortalSession, CustomerPortalUser
    from app.models.insurance import InsPolicy
    from app.models.notification import Notification
    from app.models.user import User

    cust = (
        db.query(InsCustomer)
        .filter(InsCustomer.id == policy.customer_id, InsCustomer.tenant_id == tenant_id)
        .first()
    )
    if cust and cust.contact_id:
        portal_user = (
            db.query(CustomerPortalUser)
            .filter(
                CustomerPortalUser.tenant_id == tenant_id,
                CustomerPortalUser.contact_id == cust.contact_id,
            )
            .first()
        )
        if portal_user and portal_user.status == "Active":
            portal_user.status = "Inactive"
            (
                db.query(CustomerPortalSession)
                .filter(
                    CustomerPortalSession.portal_user_id == portal_user.id,
                    CustomerPortalSession.tenant_id == tenant_id,
                    CustomerPortalSession.revoked.is_(False),
                )
                .update({"revoked": True}, synchronize_session=False)
            )
            log_audit(
                db,
                tenant_id,
                user_id,
                "UPDATE",
                "customer_portal_users",
                portal_user.id,
                f"Auto-deactivated portal user on death claim settlement (reason=policyholder_deceased, claim={claim.claim_number}).",
            )

    other_health = (
        db.query(InsPolicy.policy_number)
        .filter(
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.customer_id == policy.customer_id,
            InsPolicy.status.in_(("active", "grace_period")),
            InsPolicy.deleted_at.is_(None),
        )
        .all()
    )
    other_tl = (
        db.query(TlPolicy.policy_number)
        .filter(
            TlPolicy.tenant_id == tenant_id,
            TlPolicy.customer_id == policy.customer_id,
            TlPolicy.id != policy.id,
            TlPolicy.status.in_(("active", "grace_period")),
            TlPolicy.deleted_at.is_(None),
        )
        .all()
    )
    flagged_numbers = [r[0] for r in other_health] + [r[0] for r in other_tl]
    if flagged_numbers:
        staff_ids = [
            r[0]
            for r in db.query(User.id)
            .filter(User.tenant_id == tenant_id, User.status == "Active")
            .all()
        ]
        joined = ", ".join(flagged_numbers)
        for uid in staff_ids:
            db.add(
                Notification(
                    tenant_id=tenant_id,
                    recipient_user_id=uid,
                    title=f"Policyholder Deceased: Review Other Active Policies ({claim.claim_number})",
                    message=(
                        f"Death claim {claim.claim_number} settled for policy {policy.policy_number}. "
                        f"Review ownership transfer for other active policies: {joined}."
                    ),
                    notification_type="tl_policyholder_deceased_review",
                    related_module="tl_death_claims",
                    related_record_id=claim.id,
                )
            )

    db.commit()
    db.refresh(claim)

    from app.services.term_life_email_service import send_term_life_claim_alert

    send_term_life_claim_alert(db, tenant_id, claim, policy, "Claim Settled")
    return claim


def get_settlement_pdf_bytes(
    db: Session, tenant_id: UUID, claim_id: UUID, *, customer_id: UUID | None = None
) -> tuple[bytes, str]:
    claim = _get_claim(db, tenant_id, claim_id, customer_id=customer_id)
    if claim.status != "settled":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Settlement letter PDF is available only for 'settled' claims (current status: '{claim.status}').",
        )
    policy = db.query(TlPolicy).filter(TlPolicy.id == claim.policy_id, TlPolicy.tenant_id == tenant_id).first()
    plan = db.query(TlPlan).filter(TlPlan.id == policy.plan_id, TlPlan.tenant_id == tenant_id).first() if policy else None
    cust = db.query(InsCustomer).filter(InsCustomer.id == policy.customer_id, InsCustomer.tenant_id == tenant_id).first() if policy else None
    profile = db.query(InsInsurerProfile).filter(InsInsurerProfile.tenant_id == tenant_id).first()

    insurer_name = profile.company_name if profile else "SCuilONE Term Life Insurance"
    split = claim.payout_split or {}
    nominees_rows = []
    for item in split.get("nominees", []):
        nominees_rows.append(
            [
                str(item.get("full_name", "-")),
                str(item.get("relation", "-")),
                f"{item.get('share_percent', '0')}%",
                _fmt_money(item.get("payout_amount", 0)),
                str(item.get("bank_account_masked") or "-"),
            ]
        )
    if not nominees_rows:
        nominees_rows.append(["-", "-", "-", _fmt_money(claim.payout_amount), "-"])

    sections = [
        (
            "Death Claim Settlement Details",
            [
                ("Insurer", insurer_name),
                ("Claim Number", claim.claim_number),
                ("Policy Number", policy.policy_number if policy else "-"),
                ("Plan", f"{plan.name} ({plan.plan_code})" if plan else "-"),
                ("Life Assured", cust.full_name if cust else "-"),
                ("Date of Death", _fmt_date(claim.date_of_death)),
                ("Cause of Death", claim.cause_of_death),
                ("Section 45 Protected", "Yes" if claim.section_45_protected else "No (Early Claim Reviewed)"),
                ("Suicide Clause Triggered", "Yes (80% Premium Refund)" if claim.suicide_clause_triggered else "No"),
                ("Total Payout Settled", _fmt_money(claim.payout_amount)),
                ("Settlement Reference", claim.settlement_reference or "-"),
                ("Settled At", _fmt_date(claim.settled_at)),
            ],
        )
    ]
    tables = [
        ("Nominee Payout Distribution", ["Nominee", "Relation", "Share", "Payout", "Bank Account"], nominees_rows),
    ]
    pdf_bytes = _build_pdf(
        title="Term Life Death Claim Settlement Letter",
        subtitle=f"{insurer_name} — Claim {claim.claim_number}",
        sections=sections,
        tables=tables,
        footer_notes=["This is a system-generated Death Claim Settlement Letter."],
    )
    safe_num = (claim.claim_number or str(claim.id)).replace(" ", "_")
    return pdf_bytes, f"{safe_num}_settlement_letter.pdf"
