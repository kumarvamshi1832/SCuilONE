"""Personal Accident (PA) Claims service: AD/PTD/PPD/TTD calculator, doc verification, nominee split & Settlement PDF."""
from __future__ import annotations

import math
import uuid
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.insurance import InsCustomer, InsInsurerProfile
from app.models.personal_accident import PaClaim, PaClaimHistory, PaPlan, PaPolicy, PaPolicyNominee
from app.schemas.personal_accident import (
    PaClaimAdjudicateRequest,
    PaClaimCreate,
    PaClaimQueryRequest,
    PaClaimSettleRequest,
)
from app.services.audit_service import log_audit
from app.services.insurance_pdf_service import _build_pdf, _fmt_date, _fmt_money

TWO_DP = Decimal("0.01")

REQUIRED_DOCS_BY_TYPE = {
    "accidental_death": [
        "death_certificate",
        "fir_copy",
        "post_mortem_report",
        "policy_document",
        "nominee_kyc",
        "nominee_bank_proof",
    ],
    "ptd": ["medical_summary", "disability_certificate", "fir_copy", "policy_document", "kyc", "bank_proof"],
    "ppd": ["medical_summary", "disability_certificate", "fir_copy", "policy_document", "kyc", "bank_proof"],
    "ttd": ["medical_summary", "doctor_fitness_certificate", "fir_copy", "policy_document", "kyc", "bank_proof"],
}


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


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
        PaClaimHistory(
            tenant_id=tenant_id,
            claim_id=claim_id,
            from_status=from_status,
            to_status=to_status,
            changed_by_user_id=user_id,
            note=note,
        )
    )


def evaluate_pa_claim_rules(
    policy: PaPolicy,
    nominees: list[PaPolicyNominee],
    claim_type: str,
    accident_date: date,
    *,
    injury_code: str | None = None,
    disability_weeks: int | None = None,
) -> dict:
    """Pure deterministic PA benefit calculator & eligibility check."""
    if policy.status not in ("active", "grace_period"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"PA claim cannot be intimated when policy status is '{policy.status}'.",
        )
    if accident_date < policy.start_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="accident_date cannot be before policy start_date.",
        )
    if policy.status == "grace_period":
        if policy.grace_period_end_date and accident_date > policy.grace_period_end_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Policy grace period had expired on accident_date.",
            )
    elif accident_date > policy.end_date:
        if not (policy.grace_period_end_date and accident_date <= policy.grace_period_end_date):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="accident_date is outside policy coverage period.",
            )

    si = _q2(Decimal(str(policy.sum_insured)))
    calc_meta: dict = {"claim_type": claim_type, "sum_insured": str(si)}

    if claim_type == "accidental_death":
        payout_amount = si
    elif claim_type == "ptd":
        ptd_pct = _q2(Decimal(str(policy.ptd_payout_percent or 100)))
        payout_amount = _q2(si * ptd_pct / Decimal("100.00"))
        calc_meta["ptd_payout_percent"] = str(ptd_pct)
    elif claim_type == "ppd":
        schedule = policy.ppd_schedule or {}
        if not injury_code or injury_code not in schedule:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Unknown or missing injury_code '{injury_code}' for policy PPD schedule.",
            )
        ppd_pct = _q2(Decimal(str(schedule[injury_code])))
        payout_amount = _q2(si * ppd_pct / Decimal("100.00"))
        calc_meta["injury_code"] = injury_code
        calc_meta["ppd_payout_percent"] = str(ppd_pct)
    elif claim_type == "ttd":
        if disability_weeks is None or disability_weeks < 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="disability_weeks >= 1 is required for TTD claims.",
            )
        max_weeks = int(policy.ttd_max_weeks or 100)
        capped_weeks = min(int(disability_weeks), max_weeks)
        weekly_pct = _q2(Decimal(str(policy.ttd_weekly_percent or 1)))
        payout_amount = _q2(si * (weekly_pct / Decimal("100.00")) * Decimal(capped_weeks))
        calc_meta["requested_weeks"] = int(disability_weeks)
        calc_meta["capped_weeks"] = capped_weeks
        calc_meta["ttd_weekly_percent"] = str(weekly_pct)
    else:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Unsupported claim_type '{claim_type}'.")

    nominee_splits: list[dict] = []
    if claim_type == "accidental_death":
        active_nominees = [n for n in nominees if n.deleted_at is None]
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

    return {
        "payout_amount": payout_amount,
        "payout_split": {
            "total_payout": str(payout_amount),
            "calculation": calc_meta,
            "nominees": nominee_splits,
        },
        "required_documents": list(REQUIRED_DOCS_BY_TYPE[claim_type]),
    }


def _get_claim(db: Session, tenant_id: UUID, claim_id: UUID, *, customer_id: UUID | None = None) -> PaClaim:
    q = db.query(PaClaim).filter(PaClaim.id == claim_id, PaClaim.tenant_id == tenant_id, PaClaim.deleted_at.is_(None))
    if customer_id is not None:
        q = q.join(PaPolicy, PaPolicy.id == PaClaim.policy_id).filter(
            PaPolicy.tenant_id == tenant_id,
            PaPolicy.customer_id == customer_id,
            PaPolicy.deleted_at.is_(None),
        )
    claim = q.first()
    if not claim:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA claim not found.")
    return claim


def intimate_claim(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    payload: PaClaimCreate,
    *,
    reported_via: str,
    customer_id: UUID | None = None,
) -> PaClaim:
    pol_q = db.query(PaPolicy).filter(
        PaPolicy.id == payload.policy_id,
        PaPolicy.tenant_id == tenant_id,
        PaPolicy.deleted_at.is_(None),
    )
    if customer_id is not None:
        pol_q = pol_q.filter(PaPolicy.customer_id == customer_id)
    policy = pol_q.first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA policy not found.")

    nominees = (
        db.query(PaPolicyNominee)
        .filter(
            PaPolicyNominee.tenant_id == tenant_id,
            PaPolicyNominee.policy_id == policy.id,
            PaPolicyNominee.deleted_at.is_(None),
        )
        .order_by(PaPolicyNominee.created_at.asc())
        .all()
    )
    eval_res = evaluate_pa_claim_rules(
        policy,
        nominees,
        payload.claim_type,
        payload.accident_date,
        injury_code=payload.injury_code,
        disability_weeks=payload.disability_weeks,
    )

    claim = PaClaim(
        tenant_id=tenant_id,
        claim_number=f"PACLM-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
        policy_id=policy.id,
        claim_type=payload.claim_type,
        reported_via=reported_via,
        reporter_name=payload.reporter_name.strip(),
        reporter_relation=payload.reporter_relation.strip(),
        reporter_email=payload.reporter_email,
        accident_date=payload.accident_date,
        accident_location=payload.accident_location,
        accident_description=payload.accident_description,
        injury_code=payload.injury_code,
        disability_weeks=payload.disability_weeks,
        required_documents=eval_res["required_documents"],
        documents=[],
        payout_amount=eval_res["payout_amount"],
        payout_split=eval_res["payout_split"],
        status="intimated",
        created_by_user_id=user_id,
    )
    db.add(claim)
    db.flush()
    _record_history(db, tenant_id, claim.id, None, "intimated", user_id, payload.note or f"PA claim intimated via {reported_via}.")
    log_audit(db, tenant_id, user_id, "CREATE", "pa_claims", claim.id, f"Intimated PA claim {claim.claim_number} ({payload.claim_type}, {reported_via}).")
    db.commit()
    db.refresh(claim)

    from app.services.pa_email_service import send_pa_claim_alert

    send_pa_claim_alert(db, tenant_id, claim, policy, "Claim Intimated")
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
    q = db.query(PaClaim).filter(PaClaim.tenant_id == tenant_id, PaClaim.deleted_at.is_(None))
    if customer_id is not None:
        q = q.join(PaPolicy, PaPolicy.id == PaClaim.policy_id).filter(
            PaPolicy.tenant_id == tenant_id,
            PaPolicy.customer_id == customer_id,
            PaPolicy.deleted_at.is_(None),
        )
    if status_filter:
        q = q.filter(PaClaim.status == status_filter)
    if claim_type:
        q = q.filter(PaClaim.claim_type == claim_type)
    if policy_id:
        q = q.filter(PaClaim.policy_id == policy_id)
    return _paginate(q.order_by(PaClaim.created_at.desc()), page, page_size)


def get_claim(db: Session, tenant_id: UUID, claim_id: UUID, *, customer_id: UUID | None = None) -> PaClaim:
    return _get_claim(db, tenant_id, claim_id, customer_id=customer_id)


def get_claim_timeline(
    db: Session, tenant_id: UUID, claim_id: UUID, *, customer_id: UUID | None = None
) -> list[PaClaimHistory]:
    _get_claim(db, tenant_id, claim_id, customer_id=customer_id)
    return (
        db.query(PaClaimHistory)
        .filter(PaClaimHistory.tenant_id == tenant_id, PaClaimHistory.claim_id == claim_id, PaClaimHistory.deleted_at.is_(None))
        .order_by(PaClaimHistory.created_at.asc())
        .all()
    )


def get_claim_for_upload(
    db: Session, tenant_id: UUID, claim_id: UUID, *, customer_id: UUID | None = None
) -> PaClaim:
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
) -> PaClaim:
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
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_claims", claim.id, f"Uploaded document ({doc_type}) on {claim.claim_number}.")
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
) -> PaClaim:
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

    _record_history(db, tenant_id, claim.id, claim.status, claim.status, user_id, f"Document {doc_id} marked '{decision}'.")
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_claims", claim.id, f"Document {doc_id} verification status set to '{decision}' on {claim.claim_number}.")
    db.commit()
    db.refresh(claim)
    return claim


def raise_claim_query(
    db: Session, tenant_id: UUID, user_id: UUID, claim_id: UUID, payload: PaClaimQueryRequest
) -> PaClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if claim.status not in ("intimated", "documents_submitted", "under_review"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Query cannot be raised from status '{claim.status}'.")
    prev = claim.status
    claim.status = "query_raised"
    claim.query_message = payload.query_message.strip()
    claim.updated_at = utcnow_naive()
    _record_history(db, tenant_id, claim.id, prev, "query_raised", user_id, "Query raised for additional documents.")
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_claims", claim.id, f"Raised query on {claim.claim_number}.")
    db.commit()
    db.refresh(claim)

    from app.services.pa_email_service import send_pa_claim_alert

    send_pa_claim_alert(db, tenant_id, claim, None, "Query Raised")
    return claim


def adjudicate_claim(
    db: Session, tenant_id: UUID, user_id: UUID, claim_id: UUID, payload: PaClaimAdjudicateRequest
) -> PaClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    allowed_from = {
        "under_review": {"intimated", "documents_submitted", "query_raised"},
        "approved": {"intimated", "documents_submitted", "under_review", "query_raised"},
        "rejected": {"intimated", "documents_submitted", "under_review", "query_raised"},
    }
    if claim.status not in allowed_from.get(payload.decision, set()):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid claim transition '{claim.status}' -> '{payload.decision}'.")
    if payload.decision == "rejected" and not (payload.rejection_reason and payload.rejection_reason.strip()):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="rejection_reason is required when rejecting a PA claim.")

    prev = claim.status
    claim.status = payload.decision
    if payload.decision == "rejected":
        claim.rejection_reason = payload.rejection_reason.strip()
    claim.updated_at = utcnow_naive()
    _record_history(db, tenant_id, claim.id, prev, payload.decision, user_id, payload.note or f"Claim moved to {payload.decision}.")
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_claims", claim.id, f"Adjudicated {claim.claim_number}: {prev} -> {payload.decision}.")
    db.commit()
    db.refresh(claim)

    if payload.decision in ("approved", "rejected"):
        from app.services.pa_email_service import send_pa_claim_alert

        label = "Claim Approved" if payload.decision == "approved" else "Claim Rejected"
        send_pa_claim_alert(db, tenant_id, claim, None, label)
    return claim


def settle_claim(
    db: Session, tenant_id: UUID, user_id: UUID, claim_id: UUID, payload: PaClaimSettleRequest
) -> PaClaim:
    claim = _get_claim(db, tenant_id, claim_id)
    if claim.status != "approved":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Only 'approved' claims can be settled (current: '{claim.status}').")
    policy = (
        db.query(PaPolicy)
        .filter(PaPolicy.id == claim.policy_id, PaPolicy.tenant_id == tenant_id, PaPolicy.deleted_at.is_(None))
        .first()
    )
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA policy not found.")

    prev = claim.status
    claim.status = "settled"
    claim.settlement_reference = payload.settlement_reference.strip()
    claim.settled_at = utcnow_naive()
    claim.updated_at = utcnow_naive()
    if claim.claim_type == "accidental_death":
        policy.status = "claimed"
        policy.updated_at = utcnow_naive()

    _record_history(db, tenant_id, claim.id, prev, "settled", user_id, payload.note or f"Settled claim (ref: {claim.settlement_reference}).")
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_claims", claim.id, f"Settled PA claim {claim.claim_number} ({claim.claim_type}).")

    # Auto-deactivate portal account & flag other active policies ONLY on accidental_death
    if claim.claim_type == "accidental_death":
        from app.models.customer_portal import CustomerPortalSession, CustomerPortalUser
        from app.models.insurance import InsPolicy
        from app.models.notification import Notification
        from app.models.term_life import TlPolicy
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
                    f"Auto-deactivated portal user on PA accidental death settlement (reason=policyholder_deceased, claim={claim.claim_number}).",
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
                TlPolicy.status.in_(("active", "grace_period")),
                TlPolicy.deleted_at.is_(None),
            )
            .all()
        )
        other_pa = (
            db.query(PaPolicy.policy_number)
            .filter(
                PaPolicy.tenant_id == tenant_id,
                PaPolicy.customer_id == policy.customer_id,
                PaPolicy.id != policy.id,
                PaPolicy.status.in_(("active", "grace_period")),
                PaPolicy.deleted_at.is_(None),
            )
            .all()
        )
        flagged_numbers = [r[0] for r in other_health] + [r[0] for r in other_tl] + [r[0] for r in other_pa]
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
                            f"PA accidental death claim {claim.claim_number} settled for policy {policy.policy_number}. "
                            f"Review ownership transfer for other active policies: {joined}."
                        ),
                        notification_type="pa_policyholder_deceased_review",
                        related_module="pa_claims",
                        related_record_id=claim.id,
                    )
                )

    db.commit()
    db.refresh(claim)

    from app.services.pa_email_service import send_pa_claim_alert

    send_pa_claim_alert(db, tenant_id, claim, policy, "Claim Settled")
    return claim


def get_settlement_pdf_bytes(
    db: Session, tenant_id: UUID, claim_id: UUID, *, customer_id: UUID | None = None
) -> tuple[bytes, str]:
    claim = _get_claim(db, tenant_id, claim_id, customer_id=customer_id)
    if claim.status != "settled":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Settlement letter PDF is available only for 'settled' claims (current: '{claim.status}').",
        )
    policy = db.query(PaPolicy).filter(PaPolicy.id == claim.policy_id, PaPolicy.tenant_id == tenant_id).first()
    plan = db.query(PaPlan).filter(PaPlan.id == policy.plan_id, PaPlan.tenant_id == tenant_id).first() if policy else None
    cust = db.query(InsCustomer).filter(InsCustomer.id == policy.customer_id, InsCustomer.tenant_id == tenant_id).first() if policy else None
    profile = db.query(InsInsurerProfile).filter(InsInsurerProfile.tenant_id == tenant_id).first()

    insurer_name = profile.company_name if profile else "SCuilONE Personal Accident Insurance"
    split = claim.payout_split or {}
    nom_rows = [
        [
            str(item.get("full_name", "-")),
            str(item.get("relation", "-")),
            f"{item.get('share_percent', '0')}%",
            _fmt_money(item.get("payout_amount", 0)),
            str(item.get("bank_account_masked") or "-"),
        ]
        for item in split.get("nominees", [])
    ] or [["Policyholder", "self", "100%", _fmt_money(claim.payout_amount), "-"]]

    sections = [
        (
            "Personal Accident Claim Settlement Details",
            [
                ("Insurer", insurer_name),
                ("Claim Number", claim.claim_number),
                ("Policy Number", policy.policy_number if policy else "-"),
                ("Plan", f"{plan.name} ({plan.plan_code})" if plan else "-"),
                ("Insured", cust.full_name if cust else "-"),
                ("Benefit / Claim Type", claim.claim_type),
                ("Accident Date", _fmt_date(claim.accident_date)),
                ("Total Payout Settled", _fmt_money(claim.payout_amount)),
                ("Settlement Reference", claim.settlement_reference or "-"),
                ("Settled At", _fmt_date(claim.settled_at)),
            ],
        )
    ]
    pdf_bytes = _build_pdf(
        title="Personal Accident Claim Settlement Letter",
        subtitle=f"{insurer_name} — Claim {claim.claim_number}",
        sections=sections,
        tables=[("Payout Distribution", ["Recipient", "Relation", "Share", "Payout", "Bank Account"], nom_rows)],
        footer_notes=["This is a system-generated Personal Accident Claim Settlement Letter."],
    )
    safe_num = (claim.claim_number or str(claim.id)).replace(" ", "_")
    return pdf_bytes, f"{safe_num}_pa_settlement_letter.pdf"
