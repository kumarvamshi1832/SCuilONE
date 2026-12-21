"""Service layer for Health Insurance Proposals & Underwriting Queue (Day 3 Phase 2)."""
from __future__ import annotations

import math
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.insurance import InsPlanRequirement, InsPlanSuggestion, InsProposal
from app.schemas.insurance_day3 import (
    InsProposalCreate,
    InsProposalDocumentAdd,
    InsProposalUpdate,
    UnderwritingDecisionRequest,
)
from app.services.audit_service import log_audit
from app.services.document_numbers import next_document_number

TWO_PLACES = Decimal("0.01")
HUNDRED = Decimal("100")

UNDERWRITING_ALLOWED_FROM = {
    "submitted": {"under_review", "more_info_requested", "approved", "rejected"},
    "under_review": {"more_info_requested", "approved", "rejected"},
    "more_info_requested": {"under_review", "approved", "rejected"},
}


def _q2(value: Decimal | int | str) -> Decimal:
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _paginate(query, page: int, page_size: int) -> dict:
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
    }


def _get_proposal_or_404(db: Session, tenant_id: UUID, proposal_id: UUID) -> InsProposal:
    prop = (
        db.query(InsProposal)
        .filter(InsProposal.id == proposal_id, InsProposal.tenant_id == tenant_id)
        .first()
    )
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance proposal not found.")
    return prop


def list_proposals(
    db: Session,
    tenant_id: UUID,
    *,
    underwriting_status: str | None = None,
    customer_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(InsProposal).filter(InsProposal.tenant_id == tenant_id)
    if underwriting_status:
        q = q.filter(InsProposal.underwriting_status == underwriting_status)
    if customer_id is not None:
        q = q.filter(InsProposal.customer_id == customer_id)
    return _paginate(q.order_by(InsProposal.created_at.desc()), page, page_size)


def get_proposal(db: Session, tenant_id: UUID, proposal_id: UUID) -> InsProposal:
    return _get_proposal_or_404(db, tenant_id, proposal_id)


def create_proposal(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    data: InsProposalCreate,
) -> InsProposal:
    row = (
        db.query(InsPlanSuggestion, InsPlanRequirement)
        .join(InsPlanRequirement, InsPlanRequirement.id == InsPlanSuggestion.requirement_id)
        .filter(
            InsPlanSuggestion.id == data.suggestion_id,
            InsPlanSuggestion.tenant_id == tenant_id,
            InsPlanRequirement.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan suggestion not found.")

    suggestion, req = row
    if suggestion.customer_decision != "interested":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Proposal can only be created from a suggestion marked 'interested'.",
        )
    if suggestion.valid_until is not None and suggestion.valid_until < utcnow_naive():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot create a proposal from an expired plan suggestion.",
        )

    existing = (
        db.query(InsProposal)
        .filter(InsProposal.tenant_id == tenant_id, InsProposal.suggestion_id == suggestion.id)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A proposal already exists for this suggestion.",
        )

    base_payable = _q2(suggestion.total_payable)
    riders_snap = []
    if isinstance(suggestion.breakdown_json, dict) and isinstance(suggestion.breakdown_json.get("riders"), list):
        riders_snap = list(suggestion.breakdown_json["riders"])
    prop_number = next_document_number(db, tenant_id, "INSP")
    prop = InsProposal(
        tenant_id=tenant_id,
        proposal_number=prop_number,
        customer_id=req.customer_id,
        requirement_id=req.id,
        suggestion_id=suggestion.id,
        plan_id=suggestion.plan_id,
        deal_id=data.deal_id or req.deal_id,
        agency_id=data.agency_id,
        created_by_user_id=user_id,
        base_payable=base_payable,
        loading_percent=Decimal("0.00"),
        loading_amount=Decimal("0.00"),
        final_payable=base_payable,
        form_data=dict(data.form_data or {}),
        medical_declaration=dict(data.medical_declaration or {}),
        documents=list(data.documents or []),
        exclusions=[],
        selected_riders=riders_snap,
        underwriting_status="draft",
    )
    db.add(prop)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Proposal number conflict.")

    log_audit(
        db,
        tenant_id,
        user_id,
        "CREATE",
        "ins_proposals",
        prop.id,
        f"Created insurance proposal {prop.proposal_number}.",
    )
    db.commit()
    db.refresh(prop)
    return prop


def update_proposal(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    proposal_id: UUID,
    data: InsProposalUpdate,
) -> InsProposal:
    prop = _get_proposal_or_404(db, tenant_id, proposal_id)
    if prop.underwriting_status not in ("draft", "more_info_requested"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot edit proposal in '{prop.underwriting_status}' status.",
        )
    changes = data.model_dump(exclude_unset=True)
    for field, val in changes.items():
        if val is not None:
            setattr(prop, field, val)
    prop.updated_at = utcnow_naive()
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_proposals",
        prop.id,
        f"Updated insurance proposal {prop.proposal_number}.",
    )
    db.commit()
    db.refresh(prop)
    return prop


def add_proposal_document(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    proposal_id: UUID,
    doc: InsProposalDocumentAdd,
) -> InsProposal:
    prop = _get_proposal_or_404(db, tenant_id, proposal_id)
    if prop.underwriting_status in ("approved", "rejected"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot attach documents to a '{prop.underwriting_status}' proposal.",
        )
    docs = list(prop.documents or [])
    docs.append(
        {
            "doc_type": doc.doc_type,
            "file_name": doc.file_name,
            "url": doc.url,
            "notes": doc.notes,
            "uploaded_at": utcnow_naive().isoformat(),
        }
    )
    prop.documents = docs
    prop.updated_at = utcnow_naive()
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_proposals",
        prop.id,
        f"Uploaded document ({doc.doc_type}) on proposal {prop.proposal_number}.",
    )
    db.commit()
    db.refresh(prop)
    return prop


def submit_proposal(db: Session, tenant_id: UUID, user_id: UUID, proposal_id: UUID) -> InsProposal:
    prop = _get_proposal_or_404(db, tenant_id, proposal_id)
    if prop.underwriting_status not in ("draft", "more_info_requested"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only 'draft' or 'more_info_requested' proposals can be submitted (current: '{prop.underwriting_status}').",
        )
    prev = prop.underwriting_status
    prop.underwriting_status = "submitted"
    prop.submitted_at = utcnow_naive()
    if prev == "more_info_requested":
        prop.more_info_request = None
    prop.updated_at = utcnow_naive()
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_proposals",
        prop.id,
        f"Submitted proposal {prop.proposal_number} for underwriting ({prev} -> submitted).",
    )
    db.commit()
    db.refresh(prop)
    return prop


def list_underwriting_queue(
    db: Session,
    tenant_id: UUID,
    *,
    status_filter: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(InsProposal).filter(InsProposal.tenant_id == tenant_id)
    if status_filter:
        q = q.filter(InsProposal.underwriting_status == status_filter)
    else:
        q = q.filter(InsProposal.underwriting_status.in_(("submitted", "under_review", "more_info_requested")))
    return _paginate(q.order_by(InsProposal.submitted_at.asc(), InsProposal.created_at.desc()), page, page_size)


def decide_underwriting(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    proposal_id: UUID,
    data: UnderwritingDecisionRequest,
) -> InsProposal:
    prop = _get_proposal_or_404(db, tenant_id, proposal_id)
    prev = prop.underwriting_status
    allowed = UNDERWRITING_ALLOWED_FROM.get(prev, set())
    if data.decision not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid underwriting transition '{prev}' -> '{data.decision}'.",
        )

    if data.decision == "more_info_requested":
        if not data.more_info_request or not data.more_info_request.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="more_info_request message is required when requesting more info.",
            )
        prop.more_info_request = data.more_info_request.strip()

    elif data.decision == "rejected":
        if not data.rejection_reason or not data.rejection_reason.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="rejection_reason is required when rejecting a proposal.",
            )
        prop.rejection_reason = data.rejection_reason.strip()
        prop.decided_at = utcnow_naive()

    elif data.decision == "approved":
        loading_pct = _q2(data.loading_percent)
        if loading_pct > Decimal("0.00"):
            reason_val = (data.loading_reason or data.underwriter_notes or "").strip()
            if not reason_val:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="loading_reason (or underwriter_notes) is required when loading_percent > 0.",
                )
            prop.loading_reason = reason_val
        elif data.loading_reason is not None:
            prop.loading_reason = data.loading_reason.strip() or None
        base_pay = _q2(prop.base_payable)
        loading_amt = _q2(base_pay * (loading_pct / HUNDRED))
        final_pay = _q2(base_pay + loading_amt)
        prop.loading_percent = loading_pct
        prop.loading_amount = loading_amt
        prop.final_payable = final_pay
        if data.exclusions is not None:
            prop.exclusions = list(data.exclusions)
        prop.decided_at = utcnow_naive()

    if data.underwriter_notes is not None:
        prop.underwriter_notes = data.underwriter_notes.strip() if data.underwriter_notes.strip() else None

    prop.underwriter_user_id = user_id
    prop.underwriting_status = data.decision
    prop.updated_at = utcnow_naive()

    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_proposals",
        prop.id,
        f"Underwriting decision on proposal {prop.proposal_number}: {prev} -> {data.decision}.",
    )
    db.commit()
    db.refresh(prop)

    if data.decision == "more_info_requested":
        from app.services.insurance_email_service import get_customer_email, send_insurance_email_alert

        recipient = get_customer_email(db, tenant_id, prop.customer_id)
        if recipient:
            send_insurance_email_alert(
                recipient,
                f"Additional Information Requested: Proposal {prop.proposal_number}",
                (
                    f"Dear Customer,\n\n"
                    f"Our underwriting team has requested additional information or documents for "
                    f"your proposal {prop.proposal_number}.\n"
                    f"Please log in to the Customer Portal to view the request and submit the required details.\n"
                ),
            )
    return prop


def respond_proposal_terms(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    proposal_id: UUID,
    decision: str,
    note: str | None = None,
    decline_reason: str | None = None,
) -> InsProposal:
    prop = _get_proposal_or_404(db, tenant_id, proposal_id)
    if prop.underwriting_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Customer can respond to terms only after underwriting approval (current status: '{prop.underwriting_status}').",
        )
    effective_reason = (decline_reason or note or "").strip()
    if decision == "declined" and not effective_reason:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="decline_reason is required when declining proposal terms.",
        )
    prev = prop.customer_acceptance_status
    prop.customer_acceptance_status = decision
    prop.customer_accepted_at = utcnow_naive()
    if decision == "declined":
        prop.decline_reason = effective_reason
    else:
        prop.decline_reason = None
    prop.updated_at = utcnow_naive()
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_proposals",
        prop.id,
        f"Customer terms decision on proposal {prop.proposal_number}: {prev} -> {decision}."
        + (f" Note: {note.strip()}" if note and note.strip() else ""),
    )
    db.commit()
    db.refresh(prop)
    return prop
