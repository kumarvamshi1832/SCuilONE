"""Motor / Vehicle Insurance Claims service (Zero-Dep, IDV cap, Doc Verify, Settlement PDF & Alerts)."""
from __future__ import annotations

import math
import uuid
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.insurance import InsInsurerProfile
from app.models.motor import MotorClaim, MotorClaimHistory, MotorPolicy
from app.schemas.motor import (
    MotorClaimAdjudicateRequest,
    MotorClaimCreate,
    MotorClaimQueryRequest,
    MotorClaimSettleRequest,
)
from app.services.audit_service import log_audit
from app.services.insurance_pdf_service import _build_pdf, _fmt_date, _fmt_money
from app.services.motor_email_service import send_motor_claim_alert

TWO_DP = Decimal("0.01")
OD_CLAIM_TYPES = ("accident", "theft", "natural_calamity")

REQUIRED_DOCS_BY_TYPE = {
    "accident": ["rc_copy", "driving_licence", "repair_estimate", "damage_photos", "policy_document"],
    "theft": ["rc_copy", "fir_copy", "untraced_report", "original_keys_note", "policy_document"],
    "third_party": ["rc_copy", "driving_licence", "fir_copy", "third_party_claim_details", "policy_document"],
    "natural_calamity": ["rc_copy", "driving_licence", "repair_estimate", "damage_photos", "weather_report", "policy_document"],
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


def _has_zero_dep(selected_addons: list | None) -> bool:
    for item in selected_addons or []:
        if isinstance(item, str) and item == "zero_dep":
            return True
        if isinstance(item, dict) and item.get("addon_code") == "zero_dep":
            return True
    return False


def evaluate_motor_claim_rules(
    policy: MotorPolicy,
    claim_type: str,
    incident_date: date,
    estimated_repair_amount: Decimal,
    depreciation_deduction: Decimal = Decimal("0.00"),
) -> dict:
    """Pure deterministic Motor claim validation and payout calculation."""
    if policy.status not in ("active", "grace_period"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Motor claims can be filed only on 'active' or 'grace_period' policies (current: '{policy.status}').",
        )
    max_end = policy.grace_period_end_date if policy.status == "grace_period" and policy.grace_period_end_date else policy.end_date
    if incident_date < policy.start_date or incident_date > max_end:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"incident_date must be within policy coverage window ({policy.start_date} to {max_end}).",
        )

    if policy.cover_type == "third_party" and claim_type in OD_CLAIM_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Third-party policy does not cover '{claim_type}' own-damage claims.",
        )
    if policy.cover_type == "own_damage" and claim_type == "third_party":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Own-damage policy does not cover 'third_party' claims.",
        )

    est = _q2(Decimal(str(estimated_repair_amount)))
    idv = _q2(Decimal(str(policy.idv_amount)))
    ded = _q2(Decimal(str(policy.compulsory_deductible or 0)))
    zero_dep = _has_zero_dep(policy.selected_addons)
    dep = Decimal("0.00") if zero_dep else _q2(Decimal(str(depreciation_deduction or 0)))

    if claim_type == "third_party":
        approved = est
        dep_applied = Decimal("0.00")
        ded_applied = Decimal("0.00")
    elif claim_type == "theft":
        approved = max(Decimal("0.00"), _q2(idv - ded))
        dep_applied = Decimal("0.00")
        ded_applied = ded
    else:  # accident / natural_calamity
        capped = min(est, idv)
        approved = max(Decimal("0.00"), _q2(capped - dep - ded))
        dep_applied = dep
        ded_applied = ded

    return {
        "zero_dep_applied": zero_dep,
        "depreciation_deduction": dep_applied,
        "deductible_applied": ded_applied,
        "approved_amount": approved,
        "required_documents": list(REQUIRED_DOCS_BY_TYPE[claim_type]),
    }


def _record_history(db: Session, tenant_id: UUID, claim_id: UUID, from_status: str | None, to_status: str, user_id: UUID | None, note: str | None = None) -> None:
    db.add(
        MotorClaimHistory(
            tenant_id=tenant_id,
            claim_id=claim_id,
            from_status=from_status,
            to_status=to_status,
            changed_by_user_id=user_id,
            note=note,
        )
    )


def _get_policy_or_404(db: Session, tenant_id: UUID, policy_id: UUID, *, customer_id: UUID | None = None) -> MotorPolicy:
    q = db.query(MotorPolicy).filter(MotorPolicy.id == policy_id, MotorPolicy.tenant_id == tenant_id, MotorPolicy.deleted_at.is_(None))
    if customer_id is not None:
        q = q.filter(MotorPolicy.customer_id == customer_id)
    pol = q.first()
    if not pol:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor policy not found.")
    return pol


def _get_claim(db: Session, tenant_id: UUID, claim_id: UUID, *, customer_id: UUID | None = None) -> MotorClaim:
    q = db.query(MotorClaim).filter(MotorClaim.id == claim_id, MotorClaim.tenant_id == tenant_id, MotorClaim.deleted_at.is_(None))
    if customer_id is not None:
        q = q.join(MotorPolicy, MotorPolicy.id == MotorClaim.policy_id).filter(MotorPolicy.customer_id == customer_id)
    claim = q.first()
    if not claim:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor claim not found.")
    return claim


def intimate_claim(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    payload: MotorClaimCreate,
    *,
    reported_via: str,
    customer_id: UUID | None = None,
) -> MotorClaim:
    pol = _get_policy_or_404(db, tenant_id, payload.policy_id, customer_id=customer_id)
    eval_res = evaluate_motor_claim_rules(
        pol,
        payload.claim_type,
        payload.incident_date,
        payload.estimated_repair_amount,
        payload.depreciation_deduction,
    )
    claim = MotorClaim(
        tenant_id=tenant_id,
        claim_number=_gen_number("MTCLM"),
        policy_id=pol.id,
        claim_type=payload.claim_type,
        reported_via=reported_via,
        reporter_name=payload.reporter_name.strip(),
        reporter_relation=payload.reporter_relation.strip(),
        reporter_email=payload.reporter_email,
        incident_date=payload.incident_date,
        incident_location=payload.incident_location,
        incident_description=payload.incident_description,
        garage_name=payload.garage_name,
        is_cashless=payload.is_cashless,
        estimated_repair_amount=_q2(payload.estimated_repair_amount),
        depreciation_deduction=eval_res["depreciation_deduction"],
        deductible_applied=eval_res["deductible_applied"],
        approved_amount=eval_res["approved_amount"],
        required_documents=eval_res["required_documents"],
        documents=[],
        status="intimated",
        created_by_user_id=user_id,
    )
    db.add(claim)
    db.flush()
    _record_history(db, tenant_id, claim.id, None, "intimated", user_id, f"Claim intimated ({reported_via}).")
    log_audit(db, tenant_id, user_id, "CREATE", "motor_claims", claim.id, f"Intimated motor claim {claim.claim_number} ({claim.claim_type}).")
    db.commit()
    db.refresh(claim)
    send_motor_claim_alert(db, tenant_id, claim, pol, "Intimated")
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
    q = db.query(MotorClaim).filter(MotorClaim.tenant_id == tenant_id, MotorClaim.deleted_at.is_(None))
    if customer_id is not None:
        q = q.join(MotorPolicy, MotorPolicy.id == MotorClaim.policy_id).filter(MotorPolicy.customer_id == customer_id)
    if status_filter:
        q = q.filter(MotorClaim.status == status_filter)
    if claim_type:
        q = q.filter(MotorClaim.claim_type == claim_type)
    if policy_id is not None:
        q = q.filter(MotorClaim.policy_id == policy_id)
    return _paginate(q.order_by(MotorClaim.created_at.desc()), page, page_size)


def get_claim(db: Session, tenant_id: UUID, claim_id: UUID, *, customer_id: UUID | None = None) -> MotorClaim:
    return _get_claim(db, tenant_id, claim_id, customer_id=customer_id)


def get_claim_timeline(db: Session, tenant_id: UUID, claim_id: UUID, *, customer_id: UUID | None = None) -> list[MotorClaimHistory]:
    _get_claim(db, tenant_id, claim_id, customer_id=customer_id)
    return (
        db.query(MotorClaimHistory)
        .filter(MotorClaimHistory.tenant_id == tenant_id, MotorClaimHistory.claim_id == claim_id)
        .order_by(MotorClaimHistory.created_at.asc())
        .all()
    )


def get_claim_for_upload(db: Session, tenant_id: UUID, claim_id: UUID, *, customer_id: UUID | None = None) -> MotorClaim:
    claim = _get_claim(db, tenant_id, claim_id, customer_id=customer_id)
    if claim.status in ("rejected", "settled"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot upload documents to a '{claim.status}' claim.")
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
) -> MotorClaim:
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
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_claims", claim.id, f"Uploaded document ({doc_type}) on {claim.claim_number}.")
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
) -> MotorClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if decision == "rejected" and not (rejection_reason or "").strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="rejection_reason is required when rejecting a document.")
    docs = list(claim.documents or [])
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
    claim.updated_at = now
    _record_history(db, tenant_id, claim.id, claim.status, claim.status, user_id, f"Document {doc_id} marked {decision}.")
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_claims", claim.id, f"Verified document on {claim.claim_number}: {decision}.")
    db.commit()
    db.refresh(claim)
    return claim


def raise_claim_query(db: Session, tenant_id: UUID, user_id: UUID, claim_id: UUID, payload: MotorClaimQueryRequest) -> MotorClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if claim.status in ("rejected", "settled"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot raise query on a '{claim.status}' claim.")
    prev = claim.status
    claim.status = "query_raised"
    claim.query_message = payload.query_message.strip()
    claim.updated_at = utcnow_naive()
    _record_history(db, tenant_id, claim.id, prev, "query_raised", user_id, claim.query_message)
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_claims", claim.id, f"Query raised on {claim.claim_number}.")
    db.commit()
    db.refresh(claim)
    pol = _get_policy_or_404(db, tenant_id, claim.policy_id)
    send_motor_claim_alert(db, tenant_id, claim, pol, "Query Raised")
    return claim


def adjudicate_claim(db: Session, tenant_id: UUID, user_id: UUID, claim_id: UUID, payload: MotorClaimAdjudicateRequest) -> MotorClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if claim.status in ("rejected", "settled"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot adjudicate a '{claim.status}' claim.")
    if payload.decision == "rejected" and not (payload.rejection_reason or "").strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="rejection_reason is required when rejecting a claim.")
    prev = claim.status
    claim.status = payload.decision
    if payload.decision == "rejected":
        claim.rejection_reason = payload.rejection_reason.strip()
    if payload.approved_amount is not None:
        claim.approved_amount = _q2(payload.approved_amount)
    claim.updated_at = utcnow_naive()
    _record_history(db, tenant_id, claim.id, prev, payload.decision, user_id, payload.note or payload.rejection_reason)
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_claims", claim.id, f"Adjudicated motor claim {claim.claim_number}: {prev} -> {payload.decision}.")
    db.commit()
    db.refresh(claim)
    if payload.decision in ("approved", "rejected"):
        pol = _get_policy_or_404(db, tenant_id, claim.policy_id)
        send_motor_claim_alert(db, tenant_id, claim, pol, payload.decision.title())
    return claim


def settle_claim(db: Session, tenant_id: UUID, user_id: UUID, claim_id: UUID, payload: MotorClaimSettleRequest) -> MotorClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if claim.status != "approved":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Only 'approved' claims can be settled (current: '{claim.status}').")
    now = utcnow_naive()
    prev = claim.status
    claim.status = "settled"
    claim.settlement_reference = payload.settlement_reference.strip()
    claim.settled_at = now
    claim.updated_at = now
    _record_history(db, tenant_id, claim.id, prev, "settled", user_id, payload.note or f"Settled ref={claim.settlement_reference}")
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_claims", claim.id, f"Settled motor claim {claim.claim_number} (ref={claim.settlement_reference}).")
    db.commit()
    db.refresh(claim)
    pol = _get_policy_or_404(db, tenant_id, claim.policy_id)
    send_motor_claim_alert(db, tenant_id, claim, pol, "Settled")
    return claim


def get_settlement_pdf_bytes(db: Session, tenant_id: UUID, claim_id: UUID, *, customer_id: UUID | None = None) -> tuple[bytes, str]:
    claim = _get_claim(db, tenant_id, claim_id, customer_id=customer_id)
    if claim.status != "settled":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Settlement PDF is available only for settled claims.")
    pol = _get_policy_or_404(db, tenant_id, claim.policy_id)
    profile = db.query(InsInsurerProfile).filter(InsInsurerProfile.tenant_id == tenant_id).first()
    insurer_name = profile.company_name if profile else "SCuilONE Motor Insurance"
    irdai_no = profile.irdai_registration_no if profile else "-"

    sections = [
        (
            "Claim & Policy Summary",
            [
                ("Insurer", f"{insurer_name} (IRDAI: {irdai_no})"),
                ("Claim Number", claim.claim_number),
                ("Policy Number", pol.policy_number),
                ("Claim Type", claim.claim_type),
                ("Vehicle Registration", pol.registration_number),
                ("Make / Model", pol.make_model),
                ("Chassis / Engine (Masked)", f"{pol.chassis_number_masked or '-'} / {pol.engine_number_masked or '-'}"),
                ("Incident Date", _fmt_date(claim.incident_date)),
                ("Settlement Reference", claim.settlement_reference or "-"),
            ],
        ),
        (
            "Settlement Breakdown",
            [
                ("Zero-Dep Applied", "Yes" if _has_zero_dep(pol.selected_addons) else "No"),
                ("Estimated Repair Amount", _fmt_money(claim.estimated_repair_amount)),
                ("Depreciation Deduction", _fmt_money(claim.depreciation_deduction)),
                ("Compulsory Deductible Applied", _fmt_money(claim.deductible_applied)),
                ("Approved / Settled Amount", _fmt_money(claim.approved_amount or 0)),
            ],
        ),
    ]
    pdf_bytes = _build_pdf(
        title="Motor Claim Settlement Letter",
        subtitle=f"{insurer_name} — {claim.claim_number}",
        sections=sections,
        tables=[],
        footer_notes=["System-generated Motor Claim Settlement Letter. Chassis & engine numbers masked."],
    )
    safe_num = (claim.claim_number or str(claim.id)).replace(" ", "_")
    return pdf_bytes, f"{safe_num}_motor_settlement.pdf"


def get_analytics_summary(db: Session, tenant_id: UUID) -> dict:
    from sqlalchemy import func
    from app.models.motor import MotorProposal

    def _pol_count(st: str) -> int:
        return (
            db.query(MotorPolicy.id)
            .filter(MotorPolicy.tenant_id == tenant_id, MotorPolicy.status == st, MotorPolicy.deleted_at.is_(None))
            .count()
        )

    idv_sum, prem_sum = (
        db.query(
            func.coalesce(func.sum(MotorPolicy.idv_amount), 0),
            func.coalesce(func.sum(MotorPolicy.annual_premium), 0),
        )
        .filter(MotorPolicy.tenant_id == tenant_id, MotorPolicy.status == "active", MotorPolicy.deleted_at.is_(None))
        .first()
    )
    pending_uw = (
        db.query(MotorProposal.id)
        .filter(
            MotorProposal.tenant_id == tenant_id,
            MotorProposal.underwriting_status.in_(("submitted", "under_review", "more_info_requested")),
            MotorProposal.deleted_at.is_(None),
        )
        .count()
    )
    open_claims = (
        db.query(MotorClaim.id)
        .filter(
            MotorClaim.tenant_id == tenant_id,
            MotorClaim.status.in_(("intimated", "documents_submitted", "under_review", "query_raised", "approved")),
            MotorClaim.deleted_at.is_(None),
        )
        .count()
    )
    settled_sum = (
        db.query(func.coalesce(func.sum(MotorClaim.approved_amount), 0))
        .filter(MotorClaim.tenant_id == tenant_id, MotorClaim.status == "settled", MotorClaim.deleted_at.is_(None))
        .scalar()
    )
    return {
        "active_policies": _pol_count("active"),
        "pending_payment_policies": _pol_count("pending_payment"),
        "grace_period_policies": _pol_count("grace_period"),
        "lapsed_policies": _pol_count("lapsed"),
        "total_idv_active": _q2(Decimal(str(idv_sum or 0))),
        "total_annual_premium_active": _q2(Decimal(str(prem_sum or 0))),
        "pending_underwriting": int(pending_uw),
        "open_claims": int(open_claims),
        "settled_claims_amount": _q2(Decimal(str(settled_sum or 0))),
    }
