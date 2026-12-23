"""Travel Insurance Claims service (trip-date guard, deductible, sum-insured cap, doc verify, Settlement PDF & KPIs)."""
from __future__ import annotations

import math
import uuid
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.timeutils import utcnow_naive
from app.models.insurance import InsInsurerProfile
from app.models.travel import (
    TrvAuditLog,
    TrvClaim,
    TrvCommission,
    TrvPolicy,
    TrvProposal,
)
from app.schemas.travel import (
    TrvClaimAdjudicateRequest,
    TrvClaimCreate,
    TrvClaimSettleRequest,
)
from app.services.audit_service import log_audit
from app.services.insurance_pdf_service import _build_pdf, _fmt_date, _fmt_money
from app.services.travel_email_service import send_travel_claim_alert

TWO_DP = Decimal("0.01")

REQUIRED_DOCS_BY_TYPE: dict[str, list[str]] = {
    "medical": ["boarding_pass", "passport_copy", "hospital_bills", "medical_summary", "policy_document"],
    "evacuation": ["boarding_pass", "passport_copy", "evacuation_report", "hospital_bills", "policy_document"],
    "trip_cancellation": ["booking_confirmation", "cancellation_invoice", "cancellation_reason_proof", "policy_document"],
    "flight_delay": ["boarding_pass", "airline_delay_certificate", "expense_receipts", "policy_document"],
    "baggage_loss": ["boarding_pass", "baggage_tag", "airline_pir", "item_list_valuation", "policy_document"],
    "baggage_delay": ["boarding_pass", "baggage_tag", "airline_pir", "essential_purchase_receipts", "policy_document"],
    "passport_loss": ["police_report", "embassy_emergency_certificate", "old_passport_copy", "expense_receipts", "policy_document"],
    "personal_liability": ["incident_report", "third_party_claim_details", "police_report", "policy_document"],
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


def _trv_audit(
    db: Session,
    tenant_id: UUID,
    actor_user_id: UUID | None,
    action: str,
    entity_type: str,
    entity_id: UUID | None,
    note: str,
) -> None:
    db.add(
        TrvAuditLog(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            note=note,
        )
    )
    log_audit(db, tenant_id, actor_user_id, action, entity_type, entity_id, note)


def _remaining_sum_insured(
    db: Session,
    tenant_id: UUID,
    policy: TrvPolicy,
    *,
    exclude_claim_id: UUID | None = None,
) -> Decimal:
    q = db.query(func.coalesce(func.sum(TrvClaim.approved_amount), 0)).filter(
        TrvClaim.tenant_id == tenant_id,
        TrvClaim.policy_id == policy.id,
        TrvClaim.status.in_(("approved", "settled")),
        TrvClaim.deleted_at.is_(None),
    )
    if exclude_claim_id is not None:
        q = q.filter(TrvClaim.id != exclude_claim_id)
    used = _q2(Decimal(str(q.scalar() or 0)))
    si = _q2(Decimal(str(policy.sum_insured_amount)))
    return max(Decimal("0.00"), _q2(si - used))


def evaluate_travel_claim_rules(
    policy: TrvPolicy,
    claim_type: str,
    incident_date: date,
    claimed_amount: Decimal,
    *,
    remaining_sum_insured: Decimal | None = None,
) -> dict:
    """Pure deterministic Travel claim validation and payout calculation."""
    if policy.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Travel claims can be filed only on 'active' policies (current: '{policy.status}').",
        )
    if incident_date < policy.trip_start_date or incident_date > policy.trip_end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"incident_date must be within trip dates ({policy.trip_start_date} to {policy.trip_end_date}).",
        )

    claimed = _q2(Decimal(str(claimed_amount)))
    ded = _q2(Decimal(str(policy.deductible_amount or 0)))
    cap = (
        max(Decimal("0.00"), _q2(Decimal(str(remaining_sum_insured))))
        if remaining_sum_insured is not None
        else _q2(Decimal(str(policy.sum_insured_amount)))
    )
    net = max(Decimal("0.00"), _q2(claimed - ded))
    approved = min(net, cap)

    return {
        "deductible_applied": ded,
        "approved_amount": approved,
        "required_documents": list(REQUIRED_DOCS_BY_TYPE[claim_type]),
    }


def _get_policy_or_404(
    db: Session,
    tenant_id: UUID,
    policy_id: UUID,
    *,
    customer_id: UUID | None = None,
) -> TrvPolicy:
    q = db.query(TrvPolicy).filter(
        TrvPolicy.id == policy_id,
        TrvPolicy.tenant_id == tenant_id,
        TrvPolicy.deleted_at.is_(None),
    )
    if customer_id is not None:
        q = q.filter(TrvPolicy.customer_id == customer_id)
    pol = q.first()
    if not pol:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel policy not found.")
    return pol


def _get_claim(
    db: Session,
    tenant_id: UUID,
    claim_id: UUID,
    *,
    customer_id: UUID | None = None,
) -> TrvClaim:
    q = db.query(TrvClaim).filter(
        TrvClaim.id == claim_id,
        TrvClaim.tenant_id == tenant_id,
        TrvClaim.deleted_at.is_(None),
    )
    if customer_id is not None:
        q = q.join(TrvPolicy, TrvPolicy.id == TrvClaim.policy_id).filter(TrvPolicy.customer_id == customer_id)
    claim = q.first()
    if not claim:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel claim not found.")
    return claim


def intimate_claim(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    payload: TrvClaimCreate,
    *,
    reported_via: str,
    customer_id: UUID | None = None,
) -> TrvClaim:
    pol = _get_policy_or_404(db, tenant_id, payload.policy_id, customer_id=customer_id)
    remaining_si = _remaining_sum_insured(db, tenant_id, pol)
    eval_res = evaluate_travel_claim_rules(
        pol,
        payload.claim_type,
        payload.incident_date,
        payload.claimed_amount,
        remaining_sum_insured=remaining_si,
    )
    claim = TrvClaim(
        tenant_id=tenant_id,
        claim_number=_gen_number("TRCLM"),
        policy_id=pol.id,
        claim_type=payload.claim_type,
        incident_date=payload.incident_date,
        incident_country=payload.incident_country,
        reported_via=reported_via,
        reporter_name=payload.reporter_name.strip(),
        reporter_relation=payload.reporter_relation.strip(),
        claimed_amount=_q2(payload.claimed_amount),
        deductible_applied=eval_res["deductible_applied"],
        approved_amount=eval_res["approved_amount"],
        required_documents=eval_res["required_documents"],
        documents=[],
        status="intimated",
        created_by_user_id=user_id,
    )
    db.add(claim)
    db.flush()
    _trv_audit(
        db,
        tenant_id,
        user_id,
        "CREATE",
        "trv_claims",
        claim.id,
        f"Intimated travel claim {claim.claim_number} ({claim.claim_type}, via={reported_via}).",
    )
    db.commit()
    db.refresh(claim)
    send_travel_claim_alert(db, tenant_id, claim, pol, "Intimated")
    return claim


def list_claims(
    db: Session,
    tenant_id: UUID,
    *,
    status_filter: str | None = None,
    claim_type: str | None = None,
    policy_id: UUID | None = None,
    customer_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(TrvClaim).filter(TrvClaim.tenant_id == tenant_id, TrvClaim.deleted_at.is_(None))
    if customer_id is not None:
        q = q.join(TrvPolicy, TrvPolicy.id == TrvClaim.policy_id).filter(TrvPolicy.customer_id == customer_id)
    if status_filter:
        q = q.filter(TrvClaim.status == status_filter)
    if claim_type:
        q = q.filter(TrvClaim.claim_type == claim_type)
    if policy_id is not None:
        q = q.filter(TrvClaim.policy_id == policy_id)
    return _paginate(q.order_by(TrvClaim.created_at.desc()), page, page_size)


def get_claim(db: Session, tenant_id: UUID, claim_id: UUID, *, customer_id: UUID | None = None) -> TrvClaim:
    return _get_claim(db, tenant_id, claim_id, customer_id=customer_id)


def get_claim_for_upload(
    db: Session,
    tenant_id: UUID,
    claim_id: UUID,
    *,
    customer_id: UUID | None = None,
) -> TrvClaim:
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
) -> TrvClaim:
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
    flag_modified(claim, "documents")
    if claim.status == "intimated":
        claim.status = "documents_submitted"
    claim.updated_at = utcnow_naive()
    _trv_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "trv_claims",
        claim.id,
        f"Uploaded document ({doc_type}) on {claim.claim_number}.",
    )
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
) -> TrvClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if decision == "rejected" and not (rejection_reason or "").strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="rejection_reason is required when rejecting a document.",
        )
    docs = [dict(d) for d in (claim.documents or [])]
    found = False
    now = utcnow_naive()
    for d in docs:
        if str(d.get("id")) == str(doc_id):
            d["verification_status"] = decision
            d["verified_by_user_id"] = str(user_id)
            d["verified_at"] = now.isoformat()
            d["rejection_reason"] = rejection_reason.strip() if decision == "rejected" and rejection_reason else None
            if ocr_summary is not None:
                d["ocr_summary"] = ocr_summary
            found = True
            break
    if not found:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim document not found.")
    claim.documents = docs
    flag_modified(claim, "documents")
    claim.updated_at = now
    _trv_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "trv_claims",
        claim.id,
        f"Verified document on {claim.claim_number}: {decision}.",
    )
    db.commit()
    db.refresh(claim)
    return claim


def adjudicate_claim(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    claim_id: UUID,
    payload: TrvClaimAdjudicateRequest,
) -> TrvClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if claim.status in ("rejected", "settled"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot adjudicate a '{claim.status}' claim.",
        )
    if payload.decision == "rejected" and not (payload.rejection_reason or "").strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="rejection_reason is required when rejecting a claim.",
        )
    if payload.decision == "query_raised" and not (payload.query_message or "").strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="query_message is required when raising a query.",
        )

    pol = _get_policy_or_404(db, tenant_id, claim.policy_id)
    prev = claim.status
    target_status = "approved" if payload.decision == "partial_approved" else payload.decision
    claim.status = target_status

    if payload.decision == "rejected":
        claim.rejection_reason = payload.rejection_reason.strip()
    elif payload.decision == "query_raised":
        claim.query_message = payload.query_message.strip()

    if payload.approved_amount is not None:
        remaining_si = _remaining_sum_insured(db, tenant_id, pol, exclude_claim_id=claim.id)
        claim.approved_amount = min(_q2(payload.approved_amount), remaining_si)

    claim.updated_at = utcnow_naive()
    _trv_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "trv_claims",
        claim.id,
        f"Adjudicated travel claim {claim.claim_number}: {prev} -> {payload.decision}.",
    )
    db.commit()
    db.refresh(claim)

    label = {
        "approved": "Approved",
        "partial_approved": "Partially Approved",
        "rejected": "Rejected",
        "query_raised": "Query Raised",
    }[payload.decision]
    send_travel_claim_alert(db, tenant_id, claim, pol, label)
    return claim


def settle_claim(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    claim_id: UUID,
    payload: TrvClaimSettleRequest,
) -> TrvClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if claim.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only 'approved' claims can be settled (current: '{claim.status}').",
        )
    now = utcnow_naive()
    claim.status = "settled"
    claim.settlement_reference = payload.settlement_reference.strip()
    claim.settled_at = now
    claim.updated_at = now
    _trv_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "trv_claims",
        claim.id,
        f"Settled travel claim {claim.claim_number} (ref={claim.settlement_reference}).",
    )
    db.commit()
    db.refresh(claim)
    pol = _get_policy_or_404(db, tenant_id, claim.policy_id)
    send_travel_claim_alert(db, tenant_id, claim, pol, "Settled")
    return claim


def get_settlement_pdf_bytes(
    db: Session,
    tenant_id: UUID,
    claim_id: UUID,
    *,
    customer_id: UUID | None = None,
) -> tuple[bytes, str]:
    claim = _get_claim(db, tenant_id, claim_id, customer_id=customer_id)
    if claim.status != "settled":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Settlement PDF is available only for settled claims.",
        )
    pol = _get_policy_or_404(db, tenant_id, claim.policy_id)
    profile = db.query(InsInsurerProfile).filter(InsInsurerProfile.tenant_id == tenant_id).first()
    insurer_name = profile.company_name if profile else "SCuilONE Travel Insurance"
    irdai_no = profile.irdai_registration_no if profile else "-"

    traveler_rows = [
        [
            t.get("full_name", "-"),
            str(t.get("age", "-")),
            t.get("passport_number_masked") or "-",
        ]
        for t in (pol.travelers or [])
    ]

    sections = [
        (
            "Claim & Policy Summary",
            [
                ("Insurer", f"{insurer_name} (IRDAI: {irdai_no})"),
                ("Claim Number", claim.claim_number),
                ("Policy Number", pol.policy_number),
                ("Claim Type", claim.claim_type),
                ("Destination", pol.destination_country),
                ("Trip Window", f"{_fmt_date(pol.trip_start_date)} to {_fmt_date(pol.trip_end_date)}"),
                ("Incident Date", _fmt_date(claim.incident_date)),
                ("Incident Country", claim.incident_country or "-"),
                ("Settlement Reference", claim.settlement_reference or "-"),
            ],
        ),
        (
            "Settlement Breakdown",
            [
                ("Currency", pol.currency),
                ("Sum Insured", _fmt_money(pol.sum_insured_amount)),
                ("Claimed Amount", _fmt_money(claim.claimed_amount)),
                ("Deductible Applied", _fmt_money(claim.deductible_applied)),
                ("Approved / Settled Amount", _fmt_money(claim.approved_amount or 0)),
            ],
        ),
    ]
    tables = [("Insured Travelers (Passport Masked)", ["Name", "Age", "Passport"], traveler_rows)] if traveler_rows else []
    pdf_bytes = _build_pdf(
        title="Travel Claim Settlement Letter",
        subtitle=f"{insurer_name} — {claim.claim_number}",
        sections=sections,
        tables=tables,
        footer_notes=["System-generated Travel Claim Settlement Letter. Passport numbers are masked."],
    )
    safe_num = (claim.claim_number or str(claim.id)).replace(" ", "_")
    return pdf_bytes, f"{safe_num}_travel_settlement.pdf"


def get_analytics_summary(db: Session, tenant_id: UUID) -> dict:
    def _pol_count(st: str) -> int:
        return (
            db.query(TrvPolicy.id)
            .filter(TrvPolicy.tenant_id == tenant_id, TrvPolicy.status == st, TrvPolicy.deleted_at.is_(None))
            .count()
        )

    prem_sum = (
        db.query(func.coalesce(func.sum(TrvPolicy.total_premium), 0))
        .filter(TrvPolicy.tenant_id == tenant_id, TrvPolicy.status == "active", TrvPolicy.deleted_at.is_(None))
        .scalar()
    )
    pending_proposals = (
        db.query(TrvProposal.id)
        .filter(
            TrvProposal.tenant_id == tenant_id,
            TrvProposal.underwriting_status.in_(("submitted", "under_review", "more_info_requested")),
            TrvProposal.deleted_at.is_(None),
        )
        .count()
    )
    claim_rows = (
        db.query(TrvClaim.status, func.count(TrvClaim.id))
        .filter(TrvClaim.tenant_id == tenant_id, TrvClaim.deleted_at.is_(None))
        .group_by(TrvClaim.status)
        .all()
    )
    claims_by_status = {str(st): int(cnt) for st, cnt in claim_rows}

    settled_total = (
        db.query(func.coalesce(func.sum(TrvClaim.approved_amount), 0))
        .filter(TrvClaim.tenant_id == tenant_id, TrvClaim.status == "settled", TrvClaim.deleted_at.is_(None))
        .scalar()
    )
    comm_accrued = (
        db.query(func.coalesce(func.sum(TrvCommission.commission_amount), 0))
        .filter(TrvCommission.tenant_id == tenant_id, TrvCommission.deleted_at.is_(None))
        .scalar()
    )
    comm_paid = (
        db.query(func.coalesce(func.sum(TrvCommission.commission_amount), 0))
        .filter(
            TrvCommission.tenant_id == tenant_id,
            TrvCommission.status == "paid",
            TrvCommission.deleted_at.is_(None),
        )
        .scalar()
    )

    return {
        "active_policies": _pol_count("active"),
        "pending_payment_policies": _pol_count("pending_payment"),
        "expired_policies": _pol_count("expired"),
        "cancelled_policies": _pol_count("cancelled"),
        "pending_proposals": int(pending_proposals),
        "claims_by_status": claims_by_status,
        "settled_claims_total": _q2(Decimal(str(settled_total or 0))),
        "total_premium_active": _q2(Decimal(str(prem_sum or 0))),
        "commissions_accrued": _q2(Decimal(str(comm_accrued or 0))),
        "commissions_paid": _q2(Decimal(str(comm_paid or 0))),
    }
