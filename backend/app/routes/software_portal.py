

from datetime import date
import uuid
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from app.services.software_pdf_service import generate_contract_pdf, generate_estimate_pdf, generate_invoice_pdf
from app.core.rate_limiter import limiter
from app.models.notification import Notification
from app.services.audit_service import log_audit
from app.services.software_notifications import notify_software_staff_with_fallback
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database.connection import SessionLocal
from app.models.software_contract import SoftwareContract
from app.models.software_crm_lifecycle import (
    SoftwareAMC,
    SoftwareChangeRequest,
    SoftwareContractVersion,
    SoftwareProjectFeedback,
    SoftwareProjectHandover,
    SoftwareProjectPhase,
    SoftwareProjectTask,
    SoftwareProjectTaskAttachment,
    SoftwareRequirementAttachment,
    SoftwareRequirementRevision,
    SoftwareTechnicalMilestone,
    SoftwareWarranty,
)
from app.models.software_project import SoftwareProject
from app.models.software_requirement import SoftwareRequirement
from app.routes.customer_portal import require_portal_user
from app.schemas.software_crm_lifecycle import (
    ChangeRequestCreate,
    ChangeRequestDecision,
    ContractSignEvidence,
    ProjectFeedbackCreate,
    PortalSoftwareRequirementCreate,
    RequirementWorkflowAction,
)
from app.services.software_crm_service import (
    build_contract_snapshot,
    compute_project_progress_and_health,
    compute_snapshot_sha256,
    utcnow,
)

router = APIRouter(prefix="/api/v1/customer-portal/software", tags=["Customer Portal - Software CRM"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _portal_owns_project(db: Session, portal: dict, project_id: UUID) -> SoftwareProject:
    """Verify the project belongs to the customer's tenant AND account/contact via its contract."""
    tenant_id = portal["tenant_id"]
    account_id = portal["account_id"]
    contact_id = portal["contact_id"]

    proj = (
        db.query(SoftwareProject)
        .join(SoftwareContract, SoftwareContract.id == SoftwareProject.software_contract_id)
        .filter(
            SoftwareProject.id == project_id,
            SoftwareProject.tenant_id == tenant_id,
            SoftwareContract.tenant_id == tenant_id,
            or_(SoftwareContract.account_id == account_id, SoftwareContract.contact_id == contact_id),
        )
        .first()
    )
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found in your customer portal.")
    return proj


# =============================================================================
# REQUIREMENTS (CUSTOMER-SAFE VIEW + APPROVAL)
# =============================================================================


@router.post("/requirements", status_code=201)
@limiter.limit("15/minute")
def portal_create_requirement(
    request: Request,
    response: Response,
    payload: PortalSoftwareRequirementCreate,
    portal: dict = Depends(require_portal_user),
    db: Session = Depends(get_db),
):
    if payload.min_budget is not None and payload.max_budget is not None and payload.max_budget < payload.min_budget:
        raise HTTPException(status_code=400, detail="max_budget cannot be less than min_budget.")

    req = SoftwareRequirement(
        tenant_id=portal["tenant_id"],
        created_by=None,
        account_id=portal["account_id"],
        contact_id=portal["contact_id"],
        title=payload.title.strip(),
        description=payload.description.strip(),
        software_type=payload.software_type.strip() or "Web App",
        platforms=payload.platforms,
        integrations=payload.integrations,
        min_budget=payload.min_budget,
        max_budget=payload.max_budget,
        currency=payload.currency.upper(),
        target_date=payload.target_date,
        priority=payload.priority,
        status="New",
        approval_status="Draft",
        current_revision=1,
        customer_visible_notes=payload.customer_visible_notes,
    )
    db.add(req)
    db.flush()

    rev = SoftwareRequirementRevision(
        tenant_id=portal["tenant_id"],
        requirement_id=req.id,
        revision_number=1,
        scope_summary=req.description,
        change_notes="Submitted by customer via Customer Portal.",
        created_by=None,
    )
    db.add(rev)

    from app.models.user import User
    staff_users = (
        db.query(User.id)
        .filter(User.tenant_id == portal["tenant_id"], User.status == "Active")
        .limit(5)
        .all()
    )
    for (uid,) in staff_users:
        db.add(
            Notification(
                tenant_id=portal["tenant_id"],
                recipient_user_id=uid,
                title=f"New Customer Requirement: {req.title}",
                message=f"Customer submitted a new software requirement ({req.software_type}, {req.priority} priority).",
                notification_type="software_requirement",
                related_module="software_requirements",
                related_record_id=req.id,
                is_read=False,
            )
        )

    db.commit()
    db.refresh(req)
    return {
        "id": str(req.id),
        "title": req.title,
        "description": req.description,
        "software_type": req.software_type,
        "priority": req.priority,
        "approval_status": req.approval_status,
        "current_revision": req.current_revision,
        "customer_visible_notes": req.customer_visible_notes,
        "target_date": req.target_date,
        "approved_at": req.approved_at,
    }


@router.get("/requirements")
@limiter.limit("30/minute")
def portal_list_requirements(request: Request, response: Response, portal: dict = Depends(require_portal_user), db: Session = Depends(get_db)):
    rows = db.query(SoftwareRequirement).filter(
        SoftwareRequirement.tenant_id == portal["tenant_id"],
        or_(
            SoftwareRequirement.account_id == portal["account_id"],
            SoftwareRequirement.contact_id == portal["contact_id"],
        ),
    ).order_by(SoftwareRequirement.created_at.desc()).all()
    # Explicitly omit internal_notes
    return [
        {
            "id": str(r.id),
            "title": r.title,
            "description": r.description,
            "software_type": r.software_type,
            "priority": r.priority,
            "approval_status": r.approval_status,
            "current_revision": r.current_revision,
            "customer_visible_notes": r.customer_visible_notes,
            "target_date": r.target_date,
            "approved_at": r.approved_at,
        }
        for r in rows
    ]


@router.get("/requirements/{req_id}/revisions")
@limiter.limit("30/minute")
def portal_requirement_revisions(request: Request, response: Response, req_id: UUID, portal: dict = Depends(require_portal_user), db: Session = Depends(get_db)):
    req = db.query(SoftwareRequirement).filter(
        SoftwareRequirement.id == req_id,
        SoftwareRequirement.tenant_id == portal["tenant_id"],
        or_(
            SoftwareRequirement.account_id == portal["account_id"],
            SoftwareRequirement.contact_id == portal["contact_id"],
        ),
    ).first()
    if not req:
        raise HTTPException(status_code=404, detail="Requirement not found.")
    revs = db.query(SoftwareRequirementRevision).filter(
        SoftwareRequirementRevision.tenant_id == portal["tenant_id"],
        SoftwareRequirementRevision.requirement_id == req.id,
    ).order_by(SoftwareRequirementRevision.revision_number.asc()).all()
    atts = db.query(SoftwareRequirementAttachment).filter(
        SoftwareRequirementAttachment.tenant_id == portal["tenant_id"],
        SoftwareRequirementAttachment.requirement_id == req.id,
        SoftwareRequirementAttachment.is_customer_visible.is_(True),
    ).all()
    return {
        "requirement_id": str(req.id),
        "revisions": [
            {
                "revision_number": r.revision_number,
                "status_at_revision": r.status_at_revision,
                "change_summary": r.change_summary,
                "customer_visible_notes": r.customer_visible_notes,
                "created_at": r.created_at,
            }
            for r in revs
        ],
        "attachments": [
            {"id": str(a.id), "file_name": a.file_name, "file_url": a.file_url, "revision_number": a.revision_number}
            for a in atts
        ],
    }


@router.post("/requirements/{req_id}/decision")
@limiter.limit("15/minute")
def portal_decide_requirement(request: Request, response: Response, 
    req_id: UUID,
    payload: RequirementWorkflowAction,
    portal: dict = Depends(require_portal_user),
    db: Session = Depends(get_db),
):
    if payload.target_status not in ("Approved", "Rejected"):
        raise HTTPException(status_code=400, detail="Customers may only Approve or Reject requirements.")
    req = db.query(SoftwareRequirement).filter(
        SoftwareRequirement.id == req_id,
        SoftwareRequirement.tenant_id == portal["tenant_id"],
        or_(
            SoftwareRequirement.account_id == portal["account_id"],
            SoftwareRequirement.contact_id == portal["contact_id"],
        ),
    ).first()
    if not req:
        raise HTTPException(status_code=404, detail="Requirement not found.")
    if req.approval_status != "Customer Review":
        raise HTTPException(status_code=409, detail="Requirement is not awaiting customer review.")

    req.approval_status = payload.target_status
    if payload.target_status == "Approved":
        req.approved_by_portal_user_id = portal["portal_user_id"]
        req.approved_at = utcnow()
        req.rejection_reason = None
    else:
        req.rejection_reason = payload.rejection_reason
    notify_software_staff_with_fallback(
        db,
        tenant_id=portal["tenant_id"],
        candidate_user_ids=[req.assigned_to, req.created_by],
        title=f"Requirement {payload.target_status}: {req.title}",
        message=f"Customer marked requirement '{req.title}' as {payload.target_status}.",
        event_type="software_requirement_decision",
        related_module="software_requirements",
        related_record_id=req.id,
    )
    db.commit()
    return {"requirement_id": str(req.id), "approval_status": req.approval_status, "approved_at": req.approved_at}


# =============================================================================
# PROJECT VISIBILITY, MILESTONE APPROVAL, HANDOVER ACCEPTANCE & FEEDBACK
# =============================================================================


@router.get("/projects/{project_id}/overview")
@limiter.limit("30/minute")
def portal_project_overview(request: Request, response: Response, project_id: UUID, portal: dict = Depends(require_portal_user), db: Session = Depends(get_db)):
    proj = _portal_owns_project(db, portal, project_id)
    tenant_id = portal["tenant_id"]

    phases = db.query(SoftwareProjectPhase).filter(
        SoftwareProjectPhase.tenant_id == tenant_id,
        SoftwareProjectPhase.project_id == proj.id,
        SoftwareProjectPhase.is_customer_visible.is_(True),
    ).order_by(SoftwareProjectPhase.sequence.asc()).all()

    milestones = db.query(SoftwareTechnicalMilestone).filter(
        SoftwareTechnicalMilestone.tenant_id == tenant_id,
        SoftwareTechnicalMilestone.project_id == proj.id,
        SoftwareTechnicalMilestone.is_customer_visible.is_(True),
    ).order_by(SoftwareTechnicalMilestone.sequence.asc()).all()

    tasks = db.query(SoftwareProjectTask).filter(
        SoftwareProjectTask.tenant_id == tenant_id,
        SoftwareProjectTask.project_id == proj.id,
        SoftwareProjectTask.is_customer_visible.is_(True),
    ).order_by(SoftwareProjectTask.created_at.asc()).all()

    deliverables = db.query(SoftwareProjectTaskAttachment).join(
        SoftwareProjectTask, SoftwareProjectTask.id == SoftwareProjectTaskAttachment.task_id
    ).filter(
        SoftwareProjectTaskAttachment.tenant_id == tenant_id,
        SoftwareProjectTask.project_id == proj.id,
        SoftwareProjectTaskAttachment.is_customer_visible.is_(True),
    ).all()

    handover = db.query(SoftwareProjectHandover).filter(
        SoftwareProjectHandover.tenant_id == tenant_id, SoftwareProjectHandover.project_id == proj.id
    ).first()

    health = compute_project_progress_and_health(db, tenant_id, proj)

    return {
        "project": {
            "id": str(proj.id),
            "project_number": proj.project_number,
            "name": proj.name,
            "status": proj.status,
            "start_date": proj.start_date,
            "target_end_date": proj.target_end_date,
            "overall_progress_percent": health["overall_progress_percent"],
            "health": health["health"],
        },
        "phases": [
            {"id": str(p.id), "sequence": p.sequence, "name": p.name, "status": p.status, "progress_percent": float(p.progress_percent)}
            for p in phases
        ],
        "milestones": [
            {
                "id": str(m.id), "name": m.name, "status": m.status, "due_date": m.due_date,
                "completion_date": m.completion_date, "requires_customer_approval": m.requires_customer_approval,
                "customer_approved_at": m.customer_approved_at,
            }
            for m in milestones
        ],
        "tasks": [
            {"id": str(t.id), "title": t.title, "status": t.status, "priority": t.priority, "due_date": t.due_date}
            for t in tasks
        ],
        "deliverables": [
            {"id": str(d.id), "file_name": d.file_name, "file_url": d.file_url}
            for d in deliverables
        ],
        "handover": {
            "status": handover.status,
            "final_deliverables_summary": handover.final_deliverables_summary,
            "deliverable_urls": handover.deliverable_urls,
            "deployment_url": handover.deployment_url,
            "documentation_ref": handover.documentation_ref,
            "credentials_handover_status": handover.credentials_handover_status,
            "warranty_start_date": handover.warranty_start_date,
            "warranty_end_date": handover.warranty_end_date,
            "customer_accepted_at": handover.customer_accepted_at,
        } if handover else None,
    }


@router.post("/projects/{project_id}/milestones/{milestone_id}/approve")
@limiter.limit("15/minute")
def portal_approve_milestone(request: Request, response: Response, 
    project_id: UUID,
    milestone_id: UUID,
    portal: dict = Depends(require_portal_user),
    db: Session = Depends(get_db),
):
    proj = _portal_owns_project(db, portal, project_id)
    ms = db.query(SoftwareTechnicalMilestone).filter(
        SoftwareTechnicalMilestone.id == milestone_id,
        SoftwareTechnicalMilestone.project_id == proj.id,
        SoftwareTechnicalMilestone.tenant_id == portal["tenant_id"],
        SoftwareTechnicalMilestone.is_customer_visible.is_(True),
    ).first()
    if not ms:
        raise HTTPException(status_code=404, detail="Milestone not found.")
    if ms.customer_approved_at:
        raise HTTPException(status_code=409, detail="Milestone is already approved.")
    ms.customer_approved_by_portal_user_id = portal["portal_user_id"]
    ms.customer_approved_at = utcnow()
    ms.status = "Approved"
    notify_software_staff_with_fallback(
        db,
        tenant_id=portal["tenant_id"],
        candidate_user_ids=[ms.created_by, proj.project_manager_id, proj.created_by],
        title=f"Milestone Approved: {ms.name}",
        message=f"Customer approved milestone '{ms.name}' for project {proj.name}.",
        event_type="software_milestone_approved",
        related_module="software_projects",
        related_record_id=proj.id,
    )
    db.commit()
    return {"milestone_id": str(ms.id), "status": ms.status, "customer_approved_at": ms.customer_approved_at}


@router.post("/projects/{project_id}/handover/accept")
@limiter.limit("15/minute")
def portal_accept_handover(request: Request, response: Response, 
    project_id: UUID,
    acceptance_notes: str | None = None,
    portal: dict = Depends(require_portal_user),
    db: Session = Depends(get_db),
):
    proj = _portal_owns_project(db, portal, project_id)
    ho = db.query(SoftwareProjectHandover).filter(
        SoftwareProjectHandover.project_id == proj.id,
        SoftwareProjectHandover.tenant_id == portal["tenant_id"],
    ).first()
    if not ho or ho.status != "Submitted":
        raise HTTPException(status_code=409, detail="Handover is not ready for customer acceptance.")
    ho.status = "Customer Accepted"
    ho.customer_accepted_by_portal_user_id = portal["portal_user_id"]
    ho.customer_accepted_at = utcnow()
    ho.acceptance_notes = acceptance_notes
    notify_software_staff_with_fallback(
        db,
        tenant_id=portal["tenant_id"],
        candidate_user_ids=[ho.created_by, proj.project_manager_id, proj.created_by],
        title=f"Handover Accepted: {proj.name}",
        message=f"Customer accepted project handover for {proj.name}.",
        event_type="software_handover_accepted",
        related_module="software_projects",
        related_record_id=proj.id,
    )
    db.commit()
    return {"handover_id": str(ho.id), "status": ho.status, "customer_accepted_at": ho.customer_accepted_at}


@router.post("/projects/{project_id}/feedback", status_code=201)
@limiter.limit("15/minute")
def portal_submit_feedback(request: Request, response: Response, 
    project_id: UUID,
    payload: ProjectFeedbackCreate,
    portal: dict = Depends(require_portal_user),
    db: Session = Depends(get_db),
):
    proj = _portal_owns_project(db, portal, project_id)
    fb = SoftwareProjectFeedback(
        tenant_id=portal["tenant_id"],
        project_id=proj.id,
        portal_user_id=portal["portal_user_id"],
        category=payload.category,
        rating=payload.rating,
        comments=payload.comments,
    )
    db.add(fb)
    db.flush()
    notify_software_staff_with_fallback(
        db,
        tenant_id=portal["tenant_id"],
        candidate_user_ids=[proj.project_manager_id, proj.created_by],
        title=f"Project Feedback ({fb.rating}/5): {proj.name}",
        message=f"Customer submitted {fb.category} feedback for project {proj.name}.",
        event_type="software_project_feedback",
        related_module="software_projects",
        related_record_id=proj.id,
    )
    db.commit()
    return {"id": str(fb.id), "project_id": str(proj.id), "rating": fb.rating, "created_at": fb.created_at}


# =============================================================================
# CHANGE REQUESTS (CUSTOMER SUBMISSION & APPROVAL)
# =============================================================================


@router.post("/change-requests", status_code=201)
@limiter.limit("15/minute")
def portal_submit_change_request(request: Request, response: Response, 
    payload: ChangeRequestCreate,
    portal: dict = Depends(require_portal_user),
    db: Session = Depends(get_db),
):
    proj = _portal_owns_project(db, portal, payload.project_id)
    cr_num = f"CR-{date.today():%Y%m}-{uuid.uuid4().hex[:6].upper()}"
    cr = SoftwareChangeRequest(
        tenant_id=portal["tenant_id"],
        project_id=proj.id,
        contract_id=proj.software_contract_id,
        account_id=portal["account_id"],
        contact_id=portal["contact_id"],
        request_number=cr_num,
        title=payload.title,
        description=payload.description,
        reason=payload.reason,
        priority=payload.priority,
        attachments=payload.attachments,
        requested_by_portal_user_id=portal["portal_user_id"],
        status="Submitted",
    )
    db.add(cr)
    db.flush()
    notify_software_staff_with_fallback(
        db,
        tenant_id=portal["tenant_id"],
        candidate_user_ids=[proj.project_manager_id, proj.created_by],
        title=f"New Change Request {cr.request_number}: {cr.title}",
        message=f"Customer submitted change request {cr.request_number} for project {proj.name}.",
        event_type="software_cr_submitted",
        related_module="software_change_requests",
        related_record_id=cr.id,
    )
    db.commit()
    db.refresh(cr)
    return {"id": str(cr.id), "request_number": cr.request_number, "status": cr.status}


@router.post("/change-requests/{cr_id}/decision")
@limiter.limit("15/minute")
def portal_decide_change_request(request: Request, response: Response, 
    cr_id: UUID,
    payload: ChangeRequestDecision,
    portal: dict = Depends(require_portal_user),
    db: Session = Depends(get_db),
):
    cr = db.query(SoftwareChangeRequest).filter(
        SoftwareChangeRequest.id == cr_id,
        SoftwareChangeRequest.tenant_id == portal["tenant_id"],
        or_(
            SoftwareChangeRequest.account_id == portal["account_id"],
            SoftwareChangeRequest.contact_id == portal["contact_id"],
        ),
    ).first()
    if not cr:
        raise HTTPException(status_code=404, detail="Change request not found.")
    if cr.status != "Awaiting Customer Approval":
        raise HTTPException(status_code=409, detail="Change request is not awaiting customer approval.")

    cr.customer_decision_by_portal_user_id = portal["portal_user_id"]
    cr.customer_decision_at = utcnow()
    if payload.decision == "Rejected":
        cr.status = "Rejected"
        cr.rejection_reason = payload.rejection_reason
    else:
        cr.status = "Approved"
        cr.approved_at = utcnow()
        if cr.contract_id:
            contract = db.query(SoftwareContract).filter(SoftwareContract.id == cr.contract_id).first()
            if contract:
                next_v = (contract.current_version or 1) + 1
                snap = build_contract_snapshot(contract)
                snap["amendment_change_request"] = cr.request_number
                snap["amendment_additional_cost"] = str(cr.additional_cost)
                amend = SoftwareContractVersion(
                    tenant_id=portal["tenant_id"],
                    contract_id=contract.id,
                    version_number=next_v,
                    change_request_id=cr.id,
                    is_amendment=True,
                    amendment_reason=f"Customer approved {cr.request_number}: {cr.title}",
                    additional_cost=cr.additional_cost,
                    additional_days=cr.timeline_impact_days,
                    contract_snapshot=snap,
                    document_sha256=compute_snapshot_sha256(snap),
                    status="Signed",
                    signed_by_portal_user_id=portal["portal_user_id"],
                    signed_at=utcnow(),
                )
                db.add(amend)
                db.flush()
                contract.current_version = next_v
                cr.contract_amendment_id = amend.id
    cr_proj = db.query(SoftwareProject).filter(SoftwareProject.id == cr.project_id).first()
    notify_software_staff_with_fallback(
        db,
        tenant_id=portal["tenant_id"],
        candidate_user_ids=[
            cr.requested_by_user_id,
            cr_proj.project_manager_id if cr_proj else None,
            cr_proj.created_by if cr_proj else None,
        ],
        title=f"Change Request {cr.status}: {cr.request_number}",
        message=f"Customer {cr.status.lower()} change request {cr.request_number} ({cr.title}).",
        event_type="software_cr_decision",
        related_module="software_change_requests",
        related_record_id=cr.id,
    )
    db.commit()
    return {
        "id": str(cr.id),
        "request_number": cr.request_number,
        "status": cr.status,
        "contract_amendment_id": str(cr.contract_amendment_id) if cr.contract_amendment_id else None,
    }


# =============================================================================
# CONTRACT SIGNING EVIDENCE, WARRANTIES & AMCS
# =============================================================================


@router.post("/contracts/{contract_id}/sign")
@limiter.limit("10/minute")
def portal_sign_contract_with_evidence(request: Request, response: Response, 
    contract_id: UUID,
    payload: ContractSignEvidence,
    portal: dict = Depends(require_portal_user),
    db: Session = Depends(get_db),
):
    contract = db.query(SoftwareContract).filter(
        SoftwareContract.id == contract_id,
        SoftwareContract.tenant_id == portal["tenant_id"],
        or_(
            SoftwareContract.account_id == portal["account_id"],
            SoftwareContract.contact_id == portal["contact_id"],
        ),
    ).with_for_update().first()
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found.")
    if contract.status not in ("Sent", "Under Review"):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot sign contract in status '{contract.status}'. Contract must be 'Sent' or 'Under Review'.",
        )

    now = utcnow()
    snap = build_contract_snapshot(contract)
    sha = compute_snapshot_sha256(snap)
    contract.status = "Signed"
    contract.signed_date = date.today()
    contract.signed_at = now
    contract.signer_name = payload.signer_name
    contract.signer_reference = payload.signer_reference or portal.get("email")
    contract.signed_document_url = payload.document_url
    contract.signed_document_sha256 = sha
    contract.signed_consent_text = payload.consent_text

    db.add(SoftwareContractVersion(
        tenant_id=portal["tenant_id"],
        contract_id=contract.id,
        version_number=contract.current_version or 1,
        is_amendment=False,
        document_url=payload.document_url,
        document_sha256=sha,
        contract_snapshot=snap,
        status="Signed",
        signer_name=payload.signer_name,
        signer_reference=contract.signer_reference,
        signed_by_portal_user_id=portal["portal_user_id"],
        signed_at=now,
        consent_text=payload.consent_text,
    ))
    if contract.payment_milestones:
        first_ms = min(contract.payment_milestones, key=lambda m: m.sequence)
        if first_ms.status == "Pending":
            first_ms.status = "Ready"
    staff_uid = contract.assigned_to or contract.created_by
    if staff_uid:
        db.add(Notification(
            tenant_id=portal["tenant_id"],
            recipient_user_id=staff_uid,
            title=f"Contract Signed: {contract.contract_number}",
            message=f"{payload.signer_name} signed contract {contract.contract_number} via Customer Portal.",
            notification_type="software_contract_signed",
            related_module="software_contracts",
            related_record_id=contract.id,
            is_read=False,
        ))
    log_audit(
        db, portal["tenant_id"], None, "PORTAL_SIGN", "software_contracts", contract.id,
        f"Customer portal user signed contract {contract.contract_number}",
        after_data={"status": "Signed", "signer_name": payload.signer_name, "portal_user_id": str(portal["portal_user_id"])},
    )
    from app.services.software_notifications import notify_software_customer
    from app.services.software_automation import on_software_contract_signed
    notify_software_customer(
        db,
        tenant_id=portal["tenant_id"],
        account_id=contract.account_id,
        contact_id=contract.contact_id,
        title=f"Contract {contract.contract_number} Signed",
        message=f"Confirmation: your signature on contract '{contract.title}' has been recorded.",
        event_type="software_contract_signed",
        related_module="software_contracts",
        related_record_id=contract.id,
    )
    try:
        with db.begin_nested():
            on_software_contract_signed(db, portal["tenant_id"], contract, None)
    except Exception:
        import logging as _logging
        _logging.getLogger("scuilone.software_automation").exception(
            "on_software_contract_signed failed for contract %s", contract.id
        )
    db.commit()
    return {"contract_id": str(contract.id), "status": contract.status, "signed_at": now, "document_sha256": sha}


@router.get("/projects/{project_id}/meetings")
@limiter.limit("30/minute")
def portal_list_project_meetings(
    request: Request,
    response: Response,
    project_id: UUID,
    portal: dict = Depends(require_portal_user),
    db: Session = Depends(get_db),
):
    """Read-only list of meetings marked visible_to_customer for the customer's project."""
    from app.models.software_growth_and_integrations import SoftwareMeeting

    proj = _portal_owns_project(db, portal, project_id)
    rows = (
        db.query(SoftwareMeeting)
        .filter(
            SoftwareMeeting.tenant_id == portal["tenant_id"],
            SoftwareMeeting.project_id == proj.id,
            SoftwareMeeting.visible_to_customer.is_(True),
        )
        .order_by(SoftwareMeeting.scheduled_start.asc())
        .all()
    )
    return {
        "project_id": str(proj.id),
        "items": [
            {
                "id": str(m.id),
                "meeting_type": m.meeting_type,
                "subject": m.subject,
                "scheduled_start": m.scheduled_start.isoformat() if m.scheduled_start else None,
                "scheduled_end": m.scheduled_end.isoformat() if m.scheduled_end else None,
                "location_or_link": m.location_or_link,
                "status": m.status,
                "outcome": m.outcome,
                "next_step": m.next_step,
            }
            for m in rows
        ],
    }


@router.get("/warranties")
@limiter.limit("30/minute")
def portal_list_warranties(request: Request, response: Response, portal: dict = Depends(require_portal_user), db: Session = Depends(get_db)):
    rows = db.query(SoftwareWarranty).filter(
        SoftwareWarranty.tenant_id == portal["tenant_id"],
        or_(SoftwareWarranty.account_id == portal["account_id"], SoftwareWarranty.contact_id == portal["contact_id"]),
    ).all()
    return [
        {"id": str(w.id), "project_id": str(w.project_id), "start_date": w.start_date, "end_date": w.end_date, "covered_services": w.covered_services, "status": w.status}
        for w in rows
    ]


@router.get("/amcs")
@limiter.limit("30/minute")
def portal_list_amcs(request: Request, response: Response, portal: dict = Depends(require_portal_user), db: Session = Depends(get_db)):
    rows = (
        db.query(SoftwareAMC)
        .filter(
            SoftwareAMC.tenant_id == portal["tenant_id"],
            SoftwareAMC.status != "Draft",
            or_(SoftwareAMC.account_id == portal["account_id"], SoftwareAMC.contact_id == portal["contact_id"]),
        )
        .order_by(SoftwareAMC.created_at.desc())
        .all()
    )
    proj_ids = {a.project_id for a in rows if a.project_id}
    proj_map = {}
    if proj_ids:
        for p in db.query(SoftwareProject).filter(SoftwareProject.id.in_(proj_ids)).all():
            proj_map[p.id] = {"name": p.name, "project_code": getattr(p, "project_code", None)}
    return [
        {
            "id": str(a.id),
            "amc_number": a.amc_number,
            "project_id": str(a.project_id),
            "project_name": proj_map.get(a.project_id, {}).get("name"),
            "project_code": proj_map.get(a.project_id, {}).get("project_code"),
            "start_date": a.start_date,
            "end_date": a.end_date,
            "maintenance_frequency": a.maintenance_frequency,
            "contract_amount": float(a.contract_amount),
            "currency": a.currency,
            "covered_services": a.covered_services,
            "status": a.status,
            "customer_accepted_at": a.customer_accepted_at,
        }
        for a in rows
    ]


@router.post("/amcs/{amc_id}/accept")
@limiter.limit("15/minute")
def portal_accept_amc(request: Request, response: Response, amc_id: UUID, portal: dict = Depends(require_portal_user), db: Session = Depends(get_db)):
    amc = db.query(SoftwareAMC).filter(
        SoftwareAMC.id == amc_id,
        SoftwareAMC.tenant_id == portal["tenant_id"],
        or_(SoftwareAMC.account_id == portal["account_id"], SoftwareAMC.contact_id == portal["contact_id"]),
    ).first()
    if not amc:
        raise HTTPException(status_code=404, detail="AMC not found.")
    if amc.status != "Pending Customer Acceptance":
        raise HTTPException(status_code=409, detail="AMC is not awaiting customer acceptance.")
    amc.status = "Active"
    amc.customer_accepted_by_portal_user_id = portal["portal_user_id"]
    amc.customer_accepted_at = utcnow()
    notify_software_staff_with_fallback(
        db,
        tenant_id=portal["tenant_id"],
        candidate_user_ids=[amc.created_by],
        title=f"AMC Accepted: {amc.amc_number}",
        message=f"Customer accepted {amc.maintenance_frequency} AMC {amc.amc_number}.",
        event_type="software_amc_accepted",
        related_module="software_amcs",
        related_record_id=amc.id,
    )
    db.commit()
    return {"id": str(amc.id), "amc_number": amc.amc_number, "status": amc.status}



portal_pdf_router = APIRouter(prefix="/api/v1/customer-portal/software", tags=["Customer Portal - Software CRM"])


@portal_pdf_router.get("/estimates/{estimate_id}/pdf")
@limiter.limit("20/minute")
def portal_download_estimate_pdf(
    request: Request,
    estimate_id: UUID,
    portal: dict = Depends(require_portal_user),
    db: Session = Depends(get_db),
):
    from sqlalchemy.orm import selectinload
    from app.models.account import Account
    from app.models.contact import Contact
    from app.models.software_estimate import SoftwareEstimate
    from app.models.tenant import Tenant

    est = (
        db.query(SoftwareEstimate)
        .options(selectinload(SoftwareEstimate.items))
        .filter(
            SoftwareEstimate.id == estimate_id,
            SoftwareEstimate.tenant_id == portal["tenant_id"],
            SoftwareEstimate.status != "Draft",
            or_(SoftwareEstimate.account_id == portal["account_id"], SoftwareEstimate.contact_id == portal["contact_id"]),
        )
        .first()
    )
    if not est:
        raise HTTPException(status_code=404, detail="Estimate not found in your customer portal.")
    tenant = db.query(Tenant).filter(Tenant.id == portal["tenant_id"]).first()
    acct = db.query(Account).filter(Account.id == est.account_id).first() if est.account_id else None
    cont = db.query(Contact).filter(Contact.id == est.contact_id).first() if est.contact_id else None
    pdf_bytes = generate_estimate_pdf(
        tenant_name=tenant.name if tenant else "SCuilONE",
        estimate=est,
        items=list(est.items or []),
        account_name=acct.name if acct else None,
        contact_name=cont.full_name if cont else None,
    )
    fname = (est.estimate_number or str(est.id)).replace(" ", "_")
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fname}.pdf"'})


@portal_pdf_router.get("/contracts/{contract_id}/pdf")
@limiter.limit("20/minute")
def portal_download_contract_pdf(
    request: Request,
    contract_id: UUID,
    portal: dict = Depends(require_portal_user),
    db: Session = Depends(get_db),
):
    from sqlalchemy.orm import selectinload
    from app.models.account import Account
    from app.models.contact import Contact
    from app.models.tenant import Tenant

    contract = (
        db.query(SoftwareContract)
        .options(selectinload(SoftwareContract.payment_milestones))
        .filter(
            SoftwareContract.id == contract_id,
            SoftwareContract.tenant_id == portal["tenant_id"],
            SoftwareContract.status != "Draft",
            or_(SoftwareContract.account_id == portal["account_id"], SoftwareContract.contact_id == portal["contact_id"]),
        )
        .first()
    )
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found in your customer portal.")
    tenant = db.query(Tenant).filter(Tenant.id == portal["tenant_id"]).first()
    acct = db.query(Account).filter(Account.id == contract.account_id).first() if contract.account_id else None
    cont = db.query(Contact).filter(Contact.id == contract.contact_id).first() if contract.contact_id else None
    pdf_bytes = generate_contract_pdf(
        tenant_name=tenant.name if tenant else "SCuilONE",
        contract=contract,
        milestones=list(contract.payment_milestones or []),
        account_name=acct.name if acct else None,
        contact_name=cont.full_name if cont else None,
    )
    fname = (contract.contract_number or str(contract.id)).replace(" ", "_")
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fname}.pdf"'})


@portal_pdf_router.get("/invoices/{invoice_id}/pdf")
@limiter.limit("20/minute")
def portal_download_invoice_pdf(
    request: Request,
    invoice_id: UUID,
    portal: dict = Depends(require_portal_user),
    db: Session = Depends(get_db),
):
    from sqlalchemy.orm import selectinload
    from app.models.account import Account
    from app.models.contact import Contact
    from app.models.software_invoice import SoftwareInvoice
    from app.models.tenant import Tenant

    inv = (
        db.query(SoftwareInvoice)
        .join(SoftwareContract, SoftwareContract.id == SoftwareInvoice.software_contract_id)
        .options(
            selectinload(SoftwareInvoice.items),
            selectinload(SoftwareInvoice.payments),
            selectinload(SoftwareInvoice.credit_notes),
        )
        .filter(
            SoftwareInvoice.id == invoice_id,
            SoftwareInvoice.tenant_id == portal["tenant_id"],
            SoftwareInvoice.status != "Draft",
            or_(SoftwareContract.account_id == portal["account_id"], SoftwareContract.contact_id == portal["contact_id"]),
        )
        .first()
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found in your customer portal.")
    tenant = db.query(Tenant).filter(Tenant.id == portal["tenant_id"]).first()
    contract = db.query(SoftwareContract).filter(SoftwareContract.id == inv.software_contract_id).first() if inv.software_contract_id else None
    acct_id = getattr(inv, "account_id", None) or (contract.account_id if contract else None)
    cont_id = getattr(inv, "contact_id", None) or (contract.contact_id if contract else None)
    acct = db.query(Account).filter(Account.id == acct_id).first() if acct_id else None
    cont = db.query(Contact).filter(Contact.id == cont_id).first() if cont_id else None
    pdf_bytes = generate_invoice_pdf(
        tenant_name=tenant.name if tenant else "SCuilONE",
        invoice=inv,
        items=list(inv.items or []),
        payments=list(inv.payments or []),
        credit_notes=list(inv.credit_notes or []),
        account_name=acct.name if acct else None,
        contact_name=cont.full_name if cont else None,
    )
    fname = (inv.invoice_number or str(inv.id)).replace(" ", "_")
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fname}.pdf"'})
