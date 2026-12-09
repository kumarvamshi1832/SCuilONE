
from datetime import date
import uuid
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.permissions import require_permission
from app.database.connection import SessionLocal
from datetime import timedelta
from app.models.account import Account
from app.models.contact import Contact
from app.models.software_contract import SoftwareContract
from app.models.user import User
from app.models.software_crm_lifecycle import (
    SoftwareAMC,
    SoftwareSLAPolicy,
    SoftwareWarranty,
)
from app.models.software_project import SoftwareProject
from app.models.support_ticket import SupportTicket
from app.schemas.software_crm_lifecycle import (
    AMCCreate,
    AMCRenewRequest,
    SLAPolicyCreate,
    SoftwareSupportTicketCreate,
    WarrantyCreate,
)
from app.services.audit_service import log_audit
from app.services.software_crm_service import (
    add_business_minutes,
    apply_sla_policy_to_ticket,
    utcnow,
)

router = APIRouter(prefix="/api/v1/software-support", tags=["Software Support, Warranty, AMC & SLA"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ids(current_user: dict) -> tuple[UUID, UUID]:
    return UUID(str(current_user["tenant_id"])), UUID(str(current_user["user_id"]))


# =============================================================================
# WARRANTIES
# =============================================================================


@router.post("/warranties", status_code=201, dependencies=[Depends(require_permission("software_project.update"))])
def create_warranty(
    payload: WarrantyCreate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    proj = db.query(SoftwareProject).filter(
        SoftwareProject.id == payload.project_id, SoftwareProject.tenant_id == tenant_id
    ).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Software project not found.")
    contract = (
        db.query(SoftwareContract).filter(
            SoftwareContract.id == (payload.contract_id or proj.software_contract_id),
            SoftwareContract.tenant_id == tenant_id,
        ).first()
        if (payload.contract_id or proj.software_contract_id) else None
    )
    w = SoftwareWarranty(
        tenant_id=tenant_id,
        project_id=proj.id,
        contract_id=contract.id if contract else None,
        account_id=contract.account_id if contract else None,
        contact_id=contract.contact_id if contract else None,
        start_date=payload.start_date,
        end_date=payload.end_date,
        covered_services=payload.covered_services,
        excluded_services=payload.excluded_services,
        status="Expired" if payload.end_date < date.today() else "Active",
        created_by=user_id,
    )
    db.add(w)
    log_audit(db, tenant_id, user_id, "CREATE", "software_warranties", w.id, f"Created warranty for project {proj.id}")
    db.commit()
    db.refresh(w)
    return {"id": str(w.id), "project_id": str(proj.id), "status": w.status, "start_date": w.start_date, "end_date": w.end_date}


@router.get("/warranties", dependencies=[Depends(require_permission("software_project.view"))])
def list_warranties(
    project_id: UUID | None = Query(default=None),
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = _ids(current_user)
    q = db.query(SoftwareWarranty).filter(SoftwareWarranty.tenant_id == tenant_id)
    if project_id:
        q = q.filter(SoftwareWarranty.project_id == project_id)
    return [
        {
            "id": str(w.id),
            "project_id": str(w.project_id),
            "contract_id": str(w.contract_id) if w.contract_id else None,
            "start_date": w.start_date,
            "end_date": w.end_date,
            "covered_services": w.covered_services,
            "excluded_services": w.excluded_services,
            "status": w.status,
        }
        for w in q.order_by(SoftwareWarranty.end_date.desc()).all()
    ]


# =============================================================================
# AMC — ANNUAL MAINTENANCE CONTRACTS
# =============================================================================


@router.post("/amcs", status_code=201, dependencies=[Depends(require_permission("software_contract.create"))])
def create_amc(
    payload: AMCCreate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    proj = db.query(SoftwareProject).filter(
        SoftwareProject.id == payload.project_id, SoftwareProject.tenant_id == tenant_id
    ).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Software project not found.")
    contract = (
        db.query(SoftwareContract).filter(
            SoftwareContract.id == (payload.contract_id or proj.software_contract_id),
            SoftwareContract.tenant_id == tenant_id,
        ).first()
        if (payload.contract_id or proj.software_contract_id) else None
    )
    amc_num = f"AMC-{date.today():%Y%m}-{uuid.uuid4().hex[:6].upper()}"
    amc = SoftwareAMC(
        tenant_id=tenant_id,
        project_id=proj.id,
        contract_id=contract.id if contract else None,
        account_id=contract.account_id if contract else None,
        contact_id=contract.contact_id if contract else None,
        amc_number=amc_num,
        start_date=payload.start_date,
        end_date=payload.end_date,
        covered_services=payload.covered_services,
        maintenance_frequency=payload.maintenance_frequency,
        contract_amount=payload.contract_amount,
        currency=payload.currency,
        status="Pending Customer Acceptance" if payload.send_to_customer else "Draft",
        created_by=user_id,
    )
    db.add(amc)
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "software_amcs", amc.id, f"Created AMC {amc_num}")
    if payload.send_to_customer and (amc.account_id or amc.contact_id):
        from app.services.software_notifications import notify_software_customer
        notify_software_customer(
            db,
            tenant_id=tenant_id,
            account_id=amc.account_id,
            contact_id=amc.contact_id,
            title=f"AMC Offer Ready: {amc_num}",
            message=f"Annual Maintenance Contract {amc_num} for '{proj.name}' ({amc.currency} {amc.contract_amount:,.2f}) is ready for your acceptance.",
            event_type="software_amc_sent",
            related_module="software_amcs",
            related_record_id=amc.id,
        )
    db.commit()
    db.refresh(amc)
    return {
        "id": str(amc.id),
        "amc_number": amc.amc_number,
        "status": amc.status,
        "contract_amount": float(amc.contract_amount),
        "start_date": amc.start_date,
        "end_date": amc.end_date,
    }


@router.get("/amcs", dependencies=[Depends(require_permission("software_contract.view"))])
def list_amcs(
    project_id: UUID | None = Query(default=None),
    status: str | None = Query(default=None),
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = _ids(current_user)
    q = db.query(SoftwareAMC).filter(SoftwareAMC.tenant_id == tenant_id)
    if project_id:
        q = q.filter(SoftwareAMC.project_id == project_id)
    if status:
        q = q.filter(SoftwareAMC.status == status)
    return [
        {
            "id": str(a.id),
            "amc_number": a.amc_number,
            "project_id": str(a.project_id),
            "start_date": a.start_date,
            "end_date": a.end_date,
            "maintenance_frequency": a.maintenance_frequency,
            "contract_amount": float(a.contract_amount),
            "currency": a.currency,
            "status": a.status,
            "parent_amc_id": str(a.parent_amc_id) if a.parent_amc_id else None,
        }
        for a in q.order_by(SoftwareAMC.end_date.desc()).all()
    ]


@router.post("/amcs/{amc_id}/renew", status_code=201, dependencies=[Depends(require_permission("software_contract.create"))])
def renew_amc(
    amc_id: UUID,
    payload: AMCRenewRequest,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    orig = db.query(SoftwareAMC).filter(SoftwareAMC.id == amc_id, SoftwareAMC.tenant_id == tenant_id).first()
    if not orig:
        raise HTTPException(status_code=404, detail="AMC not found.")
    new_num = f"AMC-REN-{date.today():%Y%m}-{uuid.uuid4().hex[:5].upper()}"
    renewed = SoftwareAMC(
        tenant_id=tenant_id,
        project_id=orig.project_id,
        contract_id=orig.contract_id,
        account_id=orig.account_id,
        contact_id=orig.contact_id,
        amc_number=new_num,
        start_date=payload.new_start_date,
        end_date=payload.new_end_date,
        covered_services=payload.covered_services or orig.covered_services,
        maintenance_frequency=orig.maintenance_frequency,
        contract_amount=payload.contract_amount,
        currency=orig.currency,
        status="Pending Customer Acceptance",
        parent_amc_id=orig.id,
        created_by=user_id,
    )
    orig.status = "Renewed"
    db.add(renewed)
    log_audit(db, tenant_id, user_id, "RENEW", "software_amcs", orig.id, f"Renewed AMC {orig.amc_number} -> {new_num}")
    db.commit()
    db.refresh(renewed)
    return {"original_amc_id": str(orig.id), "renewed_amc_id": str(renewed.id), "amc_number": renewed.amc_number, "status": renewed.status}


# =============================================================================
# SLA POLICIES & ENHANCED SUPPORT TICKETS
# =============================================================================


@router.post("/sla-policies", status_code=201, dependencies=[Depends(require_permission("support_ticket.update"))])
def create_sla_policy(
    payload: SLAPolicyCreate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = _ids(current_user)
    dup = db.query(SoftwareSLAPolicy).filter(
        SoftwareSLAPolicy.tenant_id == tenant_id,
        SoftwareSLAPolicy.priority == payload.priority,
        SoftwareSLAPolicy.severity == payload.severity,
    ).first()
    if dup:
        raise HTTPException(status_code=409, detail="An SLA policy already exists for this priority and severity.")
    if payload.escalation_user_id is not None:
        if not db.query(User.id).filter(User.id == payload.escalation_user_id, User.tenant_id == tenant_id).first():
            raise HTTPException(status_code=400, detail='Escalation user does not belong to this tenant.')
    policy = SoftwareSLAPolicy(tenant_id=tenant_id, **payload.model_dump())
    db.add(policy)
    db.commit()
    db.refresh(policy)
    return {
        "id": str(policy.id),
        "name": policy.name,
        "priority": policy.priority,
        "severity": policy.severity,
        "first_response_minutes": policy.first_response_minutes,
        "resolution_minutes": policy.resolution_minutes,
    }


@router.get("/sla-policies", dependencies=[Depends(require_permission("support_ticket.view"))])
def list_sla_policies(
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = _ids(current_user)
    return [
        {
            "id": str(p.id),
            "name": p.name,
            "priority": p.priority,
            "severity": p.severity,
            "first_response_minutes": p.first_response_minutes,
            "resolution_minutes": p.resolution_minutes,
            "business_hours_start": p.business_hours_start,
            "business_hours_end": p.business_hours_end,
            "business_days": p.business_days,
            "is_active": p.is_active,
        }
        for p in db.query(SoftwareSLAPolicy).filter(SoftwareSLAPolicy.tenant_id == tenant_id).all()
    ]


@router.post("/tickets", status_code=201, dependencies=[Depends(require_permission("support_ticket.create"))])
def create_software_support_ticket(
    payload: SoftwareSupportTicketCreate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    if payload.software_project_id is not None:
        if not db.query(SoftwareProject.id).filter(SoftwareProject.id == payload.software_project_id, SoftwareProject.tenant_id == tenant_id).first():
            raise HTTPException(status_code=400, detail="Referenced project does not belong to this tenant.")
    if payload.software_contract_id is not None:
        if not db.query(SoftwareContract.id).filter(SoftwareContract.id == payload.software_contract_id, SoftwareContract.tenant_id == tenant_id).first():
            raise HTTPException(status_code=400, detail="Referenced contract does not belong to this tenant.")
    if payload.warranty_id is not None:
        w_row = db.query(SoftwareWarranty).filter(SoftwareWarranty.id == payload.warranty_id, SoftwareWarranty.tenant_id == tenant_id).first()
        if not w_row or (payload.software_project_id and w_row.project_id != payload.software_project_id):
            raise HTTPException(status_code=400, detail="Referenced warranty does not belong to this tenant/project.")
    if payload.amc_id is not None:
        a_row = db.query(SoftwareAMC).filter(SoftwareAMC.id == payload.amc_id, SoftwareAMC.tenant_id == tenant_id).first()
        if not a_row or (payload.software_project_id and a_row.project_id != payload.software_project_id):
            raise HTTPException(status_code=400, detail="Referenced AMC does not belong to this tenant/project.")
    if payload.account_id is not None:
        if not db.query(Account.id).filter(Account.id == payload.account_id, Account.tenant_id == tenant_id).first():
            raise HTTPException(status_code=400, detail="Referenced account does not belong to this tenant.")
    contact_row = None
    if payload.contact_id is not None:
        contact_row = db.query(Contact).filter(Contact.id == payload.contact_id, Contact.tenant_id == tenant_id).first()
        if not contact_row:
            raise HTTPException(status_code=400, detail="Referenced contact does not belong to this tenant.")
    requester_name = (
        (contact_row.full_name if contact_row and getattr(contact_row, "full_name", None) else None)
        or current_user.get("full_name")
        or current_user.get("email")
        or "CRM Staff"
    )
    requester_email = (
        (contact_row.email if contact_row and getattr(contact_row, "email", None) else None)
        or current_user.get("email")
    )
    ticket_num = f"SW-TKT-{date.today():%Y%m}-{uuid.uuid4().hex[:6].upper()}"
    ticket = SupportTicket(
        tenant_id=tenant_id,
        ticket_number=ticket_num,
        requester_name=requester_name,
        requester_email=requester_email,
        subject=payload.subject,
        description=payload.description,
        category=payload.ticket_type,
        ticket_type=payload.ticket_type,
        priority=payload.priority,
        severity=payload.severity,
        status="Open",
        source="CRM",
        software_project_id=payload.software_project_id,
        software_contract_id=payload.software_contract_id,
        warranty_id=payload.warranty_id,
        amc_id=payload.amc_id,
        account_id=payload.account_id,
        contact_id=payload.contact_id,
        created_by=user_id,
    )
    apply_sla_policy_to_ticket(db, ticket)
    db.add(ticket)
    log_audit(db, tenant_id, user_id, "CREATE", "support_tickets", ticket.id, f"Created software ticket {ticket_num}")
    db.commit()
    db.refresh(ticket)
    return {
        "id": str(ticket.id),
        "ticket_number": ticket.ticket_number,
        "ticket_type": ticket.ticket_type,
        "priority": ticket.priority,
        "severity": ticket.severity,
        "sla_policy_id": str(ticket.sla_policy_id) if ticket.sla_policy_id else None,
        "first_response_due_at": ticket.first_response_due_at,
        "resolution_due_at": ticket.resolution_due_at,
    }


@router.post("/tickets/{ticket_id}/sla/pause", dependencies=[Depends(require_permission("support_ticket.update"))])
def pause_ticket_sla(
    ticket_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    t = db.query(SupportTicket).filter(SupportTicket.id == ticket_id, SupportTicket.tenant_id == tenant_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Support ticket not found.")
    if t.sla_paused_at is not None:
        raise HTTPException(status_code=409, detail="Ticket SLA is already paused.")
    t.sla_paused_at = utcnow()
    log_audit(db, tenant_id, user_id, "SLA_PAUSE", "support_tickets", t.id, f"Paused SLA on {t.ticket_number}")
    db.commit()
    return {"ticket_id": str(t.id), "sla_paused_at": t.sla_paused_at}


@router.post("/tickets/{ticket_id}/sla/resume", dependencies=[Depends(require_permission("support_ticket.update"))])
def resume_ticket_sla(
    ticket_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    t = db.query(SupportTicket).filter(SupportTicket.id == ticket_id, SupportTicket.tenant_id == tenant_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Support ticket not found.")
    if t.sla_paused_at is None:
        raise HTTPException(status_code=409, detail="Ticket SLA is not paused.")

    now = utcnow()
    paused_at = t.sla_paused_at if t.sla_paused_at.tzinfo else t.sla_paused_at.replace(tzinfo=now.tzinfo)
    delta_mins = max(1, int((now - paused_at).total_seconds() // 60))
    t.sla_paused_minutes = (t.sla_paused_minutes or 0) + delta_mins
    t.sla_paused_at = None

    policy = db.query(SoftwareSLAPolicy).filter(SoftwareSLAPolicy.id == t.sla_policy_id).first() if t.sla_policy_id else None
    if t.first_responded_at is None and t.first_response_due_at is not None:
        if policy:
            t.first_response_due_at = add_business_minutes(
                t.first_response_due_at, delta_mins, policy.business_hours_start, policy.business_hours_end, policy.business_days
            )
        else:
            t.first_response_due_at = t.first_response_due_at + timedelta(minutes=delta_mins)

    if t.resolution_due_at is not None:
        if policy:
            t.resolution_due_at = add_business_minutes(
                t.resolution_due_at, delta_mins, policy.business_hours_start, policy.business_hours_end, policy.business_days
            )
        else:
            t.resolution_due_at = t.resolution_due_at + timedelta(minutes=delta_mins)

    log_audit(db, tenant_id, user_id, "SLA_RESUME", "support_tickets", t.id, f"Resumed SLA (+{delta_mins}m) on {t.ticket_number}")
    db.commit()
    return {
        "ticket_id": str(t.id),
        "sla_paused_minutes": t.sla_paused_minutes,
        "first_response_due_at": t.first_response_due_at,
        "resolution_due_at": t.resolution_due_at,
    }


@router.post("/tickets/{ticket_id}/first-response", dependencies=[Depends(require_permission("support_ticket.update"))])
def record_ticket_first_response(
    ticket_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    t = db.query(SupportTicket).filter(SupportTicket.id == ticket_id, SupportTicket.tenant_id == tenant_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Support ticket not found.")
    if t.first_responded_at is not None:
        return {"ticket_id": str(t.id), "first_responded_at": t.first_responded_at, "already_recorded": True}
    now = utcnow()
    t.first_responded_at = now
    if t.first_response_due_at is not None:
        due = t.first_response_due_at if t.first_response_due_at.tzinfo else t.first_response_due_at.replace(tzinfo=now.tzinfo)
        if now > due:
            t.first_response_breached = True
    log_audit(db, tenant_id, user_id, "FIRST_RESPONSE", "support_tickets", t.id, f"Recorded first response on {t.ticket_number}")
    db.commit()
    return {"ticket_id": str(t.id), "first_responded_at": t.first_responded_at, "first_response_breached": t.first_response_breached}


@router.post("/tickets/{ticket_id}/escalate", dependencies=[Depends(require_permission("support_ticket.update"))])
def escalate_ticket(
    ticket_id: UUID,
    escalate_to_user_id: UUID | None = Query(default=None),
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    t = db.query(SupportTicket).filter(SupportTicket.id == ticket_id, SupportTicket.tenant_id == tenant_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Support ticket not found.")
    policy = db.query(SoftwareSLAPolicy).filter(SoftwareSLAPolicy.id == t.sla_policy_id).first() if t.sla_policy_id else None
    if escalate_to_user_id is not None:
        if not db.query(User.id).filter(User.id == escalate_to_user_id, User.tenant_id == tenant_id).first():
            raise HTTPException(status_code=400, detail='Escalation target user does not belong to this tenant.')
    target_user = escalate_to_user_id or (policy.escalation_user_id if policy else None)
    t.escalated_at = utcnow()
    t.escalated_to_user_id = target_user
    t.sla_breached = True
    log_audit(db, tenant_id, user_id, "ESCALATE", "support_tickets", t.id, f"Escalated ticket {t.ticket_number}")
    db.commit()
    return {"ticket_id": str(t.id), "escalated_at": t.escalated_at, "escalated_to_user_id": str(target_user) if target_user else None}


@router.post("/tickets/{ticket_id}/reopen", dependencies=[Depends(require_permission("support_ticket.update"))])
def reopen_ticket(
    ticket_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    t = db.query(SupportTicket).filter(SupportTicket.id == ticket_id, SupportTicket.tenant_id == tenant_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Support ticket not found.")
    t.status = "Open"
    t.reopen_count = (t.reopen_count or 0) + 1
    t.closed_at = None
    t.resolved_at = None
    log_audit(db, tenant_id, user_id, "REOPEN", "support_tickets", t.id, f"Reopened ticket {t.ticket_number} (count={t.reopen_count})")
    db.commit()
    return {"ticket_id": str(t.id), "status": t.status, "reopen_count": t.reopen_count}
