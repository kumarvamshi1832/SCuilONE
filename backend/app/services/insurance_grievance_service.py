"""Cross-vertical Insurance Grievance & Customer Appeals service."""
from __future__ import annotations

import logging
import math
import uuid
from datetime import date, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.insurance import InsCustomer
from app.models.insurance_grievance import InsGrievance
from app.models.user import User
from app.schemas.insurance_grievance import (
    InsGrievanceCreate,
    InsGrievanceResolveRequest,
    InsGrievanceTransitionRequest,
)
from app.services.audit_service import log_audit
from app.services.email_service import send_notification_email

logger = logging.getLogger(__name__)

DEFAULT_SLA_DAYS = 15


def _gen_complaint_number() -> str:
    return f"GRV-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def _paginate(query, page: int, page_size: int) -> dict:
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    pages = max(1, math.ceil(total / page_size)) if total else 1
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages}


def _send_grievance_email(db: Session, tenant_id: UUID, grv: InsGrievance, event_label: str) -> None:
    """Best-effort grievance status email via send_notification_email. Never raises."""
    cust = (
        db.query(InsCustomer.email)
        .filter(
            InsCustomer.id == grv.customer_id,
            InsCustomer.tenant_id == tenant_id,
            InsCustomer.deleted_at.is_(None),
        )
        .first()
    )
    if not cust or not cust[0]:
        return
    email = str(cust[0]).strip().lower()
    subject = f"Grievance {event_label}: {grv.complaint_number}"
    body = (
        f"Dear Customer,\n\n"
        f"Your grievance update:\n"
        f"- Complaint Number: {grv.complaint_number}\n"
        f"- Vertical: {grv.vertical}\n"
        f"- Category: {grv.category}\n"
        f"- Status: {grv.status}\n"
        f"- Target Resolution Date: {grv.target_resolution_date.isoformat()}\n"
    )
    if grv.escalation_level:
        body += f"- Escalation Level: {grv.escalation_level}\n"
    if grv.resolution_notes and grv.status in ("resolved", "rejected"):
        body += f"- Resolution Notes: {grv.resolution_notes}\n"
    body += "\nPlease log in to the Customer Portal for details.\n"
    try:
        send_notification_email(email, subject, body)
    except Exception as exc:  # pragma: no cover - safety net
        logger.warning("Grievance email failed (%s): %s", event_label, type(exc).__name__)


def _get_grievance(
    db: Session,
    tenant_id: UUID,
    grievance_id: UUID,
    *,
    customer_id: UUID | None = None,
) -> InsGrievance:
    q = db.query(InsGrievance).filter(
        InsGrievance.id == grievance_id,
        InsGrievance.tenant_id == tenant_id,
        InsGrievance.deleted_at.is_(None),
    )
    if customer_id is not None:
        q = q.filter(InsGrievance.customer_id == customer_id)
    grv = q.first()
    if not grv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found.")
    return grv


def create_grievance(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    payload: InsGrievanceCreate,
    *,
    source_override: str | None = None,
    customer_id_override: UUID | None = None,
) -> InsGrievance:
    target_cust_id = customer_id_override or payload.customer_id
    if not target_cust_id:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="customer_id is required.")
    cust = (
        db.query(InsCustomer.id)
        .filter(
            InsCustomer.id == target_cust_id,
            InsCustomer.tenant_id == tenant_id,
            InsCustomer.deleted_at.is_(None),
        )
        .first()
    )
    if not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance customer not found.")

    target_date = payload.target_resolution_date or (date.today() + timedelta(days=DEFAULT_SLA_DAYS))
    grv = InsGrievance(
        tenant_id=tenant_id,
        complaint_number=_gen_complaint_number(),
        customer_id=target_cust_id,
        vertical=payload.vertical,
        policy_id=payload.policy_id,
        claim_id=payload.claim_id,
        category=payload.category,
        description=payload.description.strip(),
        source=source_override or payload.source,
        documents=list(payload.documents or []),
        escalation_level=0,
        target_resolution_date=target_date,
        status="submitted",
    )
    db.add(grv)
    db.flush()
    log_audit(
        db,
        tenant_id,
        user_id,
        "CREATE",
        "ins_grievances",
        grv.id,
        f"Created grievance {grv.complaint_number} ({grv.vertical}/{grv.category}).",
    )
    db.commit()
    db.refresh(grv)
    return grv


def list_grievances(
    db: Session,
    tenant_id: UUID,
    *,
    status_filter: str | None = None,
    vertical: str | None = None,
    category: str | None = None,
    customer_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(InsGrievance).filter(
        InsGrievance.tenant_id == tenant_id,
        InsGrievance.deleted_at.is_(None),
    )
    if status_filter:
        q = q.filter(InsGrievance.status == status_filter)
    if vertical:
        q = q.filter(InsGrievance.vertical == vertical)
    if category:
        q = q.filter(InsGrievance.category == category)
    if customer_id is not None:
        q = q.filter(InsGrievance.customer_id == customer_id)
    return _paginate(q.order_by(InsGrievance.created_at.desc()), page, page_size)


def get_grievance(
    db: Session,
    tenant_id: UUID,
    grievance_id: UUID,
    *,
    customer_id: UUID | None = None,
) -> InsGrievance:
    return _get_grievance(db, tenant_id, grievance_id, customer_id=customer_id)


def assign_officer(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    grievance_id: UUID,
    assigned_officer_id: UUID,
) -> InsGrievance:
    grv = _get_grievance(db, tenant_id, grievance_id)
    if grv.status in ("closed", "resolved", "rejected"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot assign officer to a '{grv.status}' grievance.",
        )
    officer = (
        db.query(User.id)
        .filter(User.id == assigned_officer_id, User.tenant_id == tenant_id, User.status == "Active")
        .first()
    )
    if not officer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assigned officer not found in tenant.")
    grv.assigned_officer_id = assigned_officer_id
    if grv.status in ("submitted", "acknowledged"):
        grv.status = "assigned"
    grv.updated_at = utcnow_naive()
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_grievances",
        grv.id,
        f"Assigned officer to grievance {grv.complaint_number}.",
    )
    db.commit()
    db.refresh(grv)
    return grv


def transition_status(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    grievance_id: UUID,
    payload: InsGrievanceTransitionRequest,
) -> InsGrievance:
    grv = _get_grievance(db, tenant_id, grievance_id)
    if grv.status in ("closed", "resolved", "rejected"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot transition a '{grv.status}' grievance.",
        )
    if payload.status == "escalated":
        reason = (payload.escalation_reason or "").strip()
        if not reason:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="escalation_reason is required when escalating a grievance.",
            )
        grv.escalation_level = int(grv.escalation_level or 0) + 1
        grv.escalation_reason = reason

    prev = grv.status
    grv.status = payload.status
    grv.updated_at = utcnow_naive()
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_grievances",
        grv.id,
        f"Grievance {grv.complaint_number} transitioned {prev} -> {payload.status}.",
    )
    db.commit()
    db.refresh(grv)

    if payload.status == "acknowledged":
        _send_grievance_email(db, tenant_id, grv, "Acknowledged")
    elif payload.status == "escalated":
        _send_grievance_email(db, tenant_id, grv, "Escalated")
    return grv


def resolve_grievance(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    grievance_id: UUID,
    payload: InsGrievanceResolveRequest,
) -> InsGrievance:
    grv = _get_grievance(db, tenant_id, grievance_id)
    if grv.status == "closed":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Grievance is already closed.")
    notes = (payload.resolution_notes or "").strip()
    if not notes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="resolution_notes is required when resolving or rejecting a grievance.",
        )
    now = utcnow_naive()
    grv.status = payload.decision
    grv.resolution_notes = notes
    grv.resolved_at = now
    grv.updated_at = now
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_grievances",
        grv.id,
        f"Grievance {grv.complaint_number} {payload.decision}.",
    )
    db.commit()
    db.refresh(grv)
    _send_grievance_email(db, tenant_id, grv, payload.decision.title())
    return grv


def close_grievance(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    grievance_id: UUID,
) -> InsGrievance:
    grv = _get_grievance(db, tenant_id, grievance_id)
    if grv.status not in ("resolved", "rejected"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only 'resolved' or 'rejected' grievances can be closed (current: '{grv.status}').",
        )
    now = utcnow_naive()
    grv.status = "closed"
    grv.closed_at = now
    grv.updated_at = now
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_grievances",
        grv.id,
        f"Closed grievance {grv.complaint_number}.",
    )
    db.commit()
    db.refresh(grv)
    return grv
