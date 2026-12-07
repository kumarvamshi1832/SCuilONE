
from datetime import date, timedelta
from decimal import Decimal
import uuid
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.permissions import require_permission
from app.database.connection import SessionLocal
from app.models.activity import Activity
from app.models.software_contract import SoftwareContract
from app.models.software_sprint import SoftwareSprint
from app.models.user import User
from app.services.project_work import activity_belongs_to_project
from app.models.software_crm_lifecycle import (
    SoftwareChangeRequest,
    SoftwareContractVersion,
    SoftwareProjectExpense,
    SoftwareProjectHandover,
    SoftwareProjectPhase,
    SoftwareProjectTask,
    SoftwareProjectTaskAttachment,
    SoftwareProjectTaskComment,
    SoftwareProjectTaskDependency,
    SoftwareRequirementAttachment,
    SoftwareRequirementRevision,
    SoftwareTechnicalMilestone,
    SoftwareWarranty,
)
from app.models.software_estimate import SoftwareEstimate
from app.models.software_project import SoftwareProject
from app.models.software_requirement import SoftwareRequirement
from app.models.software_time_entry import SoftwareTimeEntry
from app.schemas.software_crm_lifecycle import (
    ChangeRequestCreate,
    ChangeRequestDecision,
    ChangeRequestImpactUpdate,
    ContractAmendmentCreate,
    ContractRenewalCreate,
    ContractSignEvidence,
    ContractTerminationRequest,
    ProjectExpenseCreate,
    ProjectExpenseDecision,
    ProjectHandoverUpsert,
    ProjectPhaseCreate,
    ProjectPhaseUpdate,
    ProjectTaskCreate,
    ProjectTaskUpdate,
    RequirementAttachmentCreate,
    RequirementConvertToEstimateRequest,
    RequirementRevisionUpdate,
    RequirementWorkflowAction,
    TaskAttachmentCreate,
    TaskCommentCreate,
    TaskDependencyCreate,
    TechnicalMilestoneCreate,
    TechnicalMilestoneUpdate,
)
from app.services.audit_service import log_audit
from app.services.software_crm_service import (
    build_contract_snapshot,
    build_requirement_snapshot,
    compute_project_financial_summary,
    compute_project_progress_and_health,
    compute_revision_diff,
    compute_snapshot_sha256,
    record_requirement_revision,
    utcnow,
    validate_no_dependency_cycle,
)

router = APIRouter(tags=["Software CRM Lifecycle"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ids(current_user: dict) -> tuple[UUID, UUID]:
    return UUID(str(current_user["tenant_id"])), UUID(str(current_user["user_id"]))


def _get_requirement(db: Session, tenant_id: UUID, req_id: UUID) -> SoftwareRequirement:
    req = db.query(SoftwareRequirement).filter(
        SoftwareRequirement.id == req_id, SoftwareRequirement.tenant_id == tenant_id
    ).first()
    if not req:
        raise HTTPException(status_code=404, detail="Software requirement not found.")
    return req


def _get_project(db: Session, tenant_id: UUID, project_id: UUID) -> SoftwareProject:
    proj = db.query(SoftwareProject).filter(
        SoftwareProject.id == project_id, SoftwareProject.tenant_id == tenant_id
    ).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Software project not found.")
    return proj


def _get_contract(db: Session, tenant_id: UUID, contract_id: UUID) -> SoftwareContract:
    row = db.query(SoftwareContract).filter(
        SoftwareContract.id == contract_id, SoftwareContract.tenant_id == tenant_id
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="Software contract not found.")
    return row

def _validate_tenant_user(db: Session, tenant_id: UUID, user_id: UUID | None, label: str = "User") -> None:
    if user_id is None:
        return
    exists = db.query(User.id).filter(User.id == user_id, User.tenant_id == tenant_id).first()
    if not exists:
        raise HTTPException(status_code=400, detail=f"{label} does not belong to this tenant.")


def _validate_project_phase(db: Session, tenant_id: UUID, project_id: UUID, phase_id: UUID | None) -> None:
    if phase_id is None:
        return
    exists = db.query(SoftwareProjectPhase.id).filter(
        SoftwareProjectPhase.id == phase_id,
        SoftwareProjectPhase.tenant_id == tenant_id,
        SoftwareProjectPhase.project_id == project_id,
    ).first()
    if not exists:
        raise HTTPException(status_code=400, detail="Referenced phase does not belong to this project and tenant.")


def _validate_project_sprint(db: Session, tenant_id: UUID, project_id: UUID, sprint_id: UUID | None) -> None:
    if sprint_id is None:
        return
    exists = db.query(SoftwareSprint.id).filter(
        SoftwareSprint.id == sprint_id,
        SoftwareSprint.tenant_id == tenant_id,
        SoftwareSprint.software_project_id == project_id,
    ).first()
    if not exists:
        raise HTTPException(status_code=400, detail="Referenced sprint does not belong to this project and tenant.")


def _validate_project_task(db: Session, tenant_id: UUID, project_id: UUID, task_id: UUID | None, self_id: UUID | None = None) -> None:
    if task_id is None:
        return
    if self_id is not None and task_id == self_id:
        raise HTTPException(status_code=400, detail="A task cannot be its own parent.")
    exists = db.query(SoftwareProjectTask.id).filter(
        SoftwareProjectTask.id == task_id,
        SoftwareProjectTask.tenant_id == tenant_id,
        SoftwareProjectTask.project_id == project_id,
    ).first()
    if not exists:
        raise HTTPException(status_code=400, detail="Referenced parent task does not belong to this project and tenant.")


def _validate_project_cr(db: Session, tenant_id: UUID, project_id: UUID, cr_id: UUID | None) -> None:
    if cr_id is None:
        return
    exists = db.query(SoftwareChangeRequest.id).filter(
        SoftwareChangeRequest.id == cr_id,
        SoftwareChangeRequest.tenant_id == tenant_id,
        SoftwareChangeRequest.project_id == project_id,
    ).first()
    if not exists:
        raise HTTPException(status_code=400, detail="Referenced change request does not belong to this project and tenant.")


def _validate_project_activity(db: Session, tenant_id: UUID, project_id: UUID, activity_id: UUID | None) -> None:
    if activity_id is None:
        return
    act = db.query(Activity.id).filter(Activity.id == activity_id, Activity.tenant_id == tenant_id).first()
    if not act or not activity_belongs_to_project(db, tenant_id, activity_id, project_id):
        raise HTTPException(status_code=400, detail="Referenced activity does not belong to this project and tenant.")



# =============================================================================
# PHASE 1 — REQUIREMENT VERSIONING, WORKFLOW, ATTACHMENTS & CONVERSION
# =============================================================================


@router.post(
    "/api/v1/software-requirements/{req_id}/revisions",
    status_code=201,
    dependencies=[Depends(require_permission("software_requirement.update"))],
)
def update_requirement_with_revision(
    req_id: UUID,
    payload: RequirementRevisionUpdate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    req = _get_requirement(db, tenant_id, req_id)
    prev_snapshot = build_requirement_snapshot(req)

    # Ensure revision 1 exists before recording subsequent revisions
    existing_rev1 = db.query(SoftwareRequirementRevision).filter(
        SoftwareRequirementRevision.requirement_id == req.id,
        SoftwareRequirementRevision.revision_number == req.current_revision,
    ).first()
    if not existing_rev1:
        record_requirement_revision(db, req, req.created_by, None, "Initial baseline snapshot")

    _validate_tenant_user(db, tenant_id, payload.assigned_to, 'Assigned user')
    updates = payload.model_dump(exclude_unset=True, exclude={"change_summary"})
    for field, value in updates.items():
        if field in ("platforms", "integrations") and isinstance(value, list):
            value = ", ".join(value)
        setattr(req, field, value)

    # Business rule: modifying an Approved/Converted requirement creates a new revision and re-enters Draft
    req.current_revision = (req.current_revision or 1) + 1
    if req.approval_status in ("Approved", "Converted"):
        req.approval_status = "Draft"
    req.modified_by = user_id

    rev = record_requirement_revision(db, req, user_id, prev_snapshot, payload.change_summary)
    log_audit(
        db, tenant_id, user_id, "UPDATE", "software_requirements", req.id,
        f"Created requirement revision v{req.current_revision}",
        before_data=prev_snapshot, after_data=rev.snapshot,
    )
    db.commit()
    db.refresh(rev)
    return {
        "requirement_id": str(req.id),
        "revision_number": rev.revision_number,
        "approval_status": req.approval_status,
        "changes_diff": rev.changes_diff,
        "snapshot": rev.snapshot,
        "created_at": rev.created_at,
    }


@router.get(
    "/api/v1/software-requirements/{req_id}/revisions",
    dependencies=[Depends(require_permission("software_requirement.view"))],
)
def list_requirement_revisions(
    req_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = _ids(current_user)
    req = _get_requirement(db, tenant_id, req_id)
    rows = db.query(SoftwareRequirementRevision).filter(
        SoftwareRequirementRevision.tenant_id == tenant_id,
        SoftwareRequirementRevision.requirement_id == req.id,
    ).order_by(SoftwareRequirementRevision.revision_number.asc()).all()
    return [
        {
            "id": str(r.id),
            "revision_number": r.revision_number,
            "status_at_revision": r.status_at_revision,
            "change_summary": r.change_summary,
            "changes_diff": r.changes_diff,
            "internal_notes": r.internal_notes,
            "customer_visible_notes": r.customer_visible_notes,
            "snapshot": r.snapshot,
            "created_by": str(r.created_by) if r.created_by else None,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get(
    "/api/v1/software-requirements/{req_id}/revisions/compare",
    dependencies=[Depends(require_permission("software_requirement.view"))],
)
def compare_requirement_revisions(
    req_id: UUID,
    from_rev: int = Query(..., ge=1),
    to_rev: int = Query(..., ge=1),
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = _ids(current_user)
    req = _get_requirement(db, tenant_id, req_id)
    r1 = db.query(SoftwareRequirementRevision).filter(
        SoftwareRequirementRevision.tenant_id == tenant_id,
        SoftwareRequirementRevision.requirement_id == req.id,
        SoftwareRequirementRevision.revision_number == from_rev,
    ).first()
    r2 = db.query(SoftwareRequirementRevision).filter(
        SoftwareRequirementRevision.tenant_id == tenant_id,
        SoftwareRequirementRevision.requirement_id == req.id,
        SoftwareRequirementRevision.revision_number == to_rev,
    ).first()
    if not r1 or not r2:
        raise HTTPException(status_code=404, detail="One or both requirement revisions were not found.")
    return {
        "requirement_id": str(req.id),
        "from_revision": from_rev,
        "to_revision": to_rev,
        "diff": compute_revision_diff(r1.snapshot, r2.snapshot),
    }


@router.post(
    "/api/v1/software-requirements/{req_id}/workflow",
    dependencies=[Depends(require_permission("software_requirement.update"))],
)
def transition_requirement_workflow(
    req_id: UUID,
    payload: RequirementWorkflowAction,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    req = _get_requirement(db, tenant_id, req_id)
    allowed = {
        "Draft": {"Internal Review", "Customer Review"},
        "Internal Review": {"Draft", "Customer Review", "Approved", "Rejected"},
        "Customer Review": {"Approved", "Rejected", "Internal Review"},
        "Rejected": {"Draft", "Internal Review"},
        "Approved": {"Customer Review"},
    }
    cur = req.approval_status or "Draft"
    if payload.target_status not in allowed.get(cur, set()):
        raise HTTPException(status_code=409, detail=f"Cannot transition requirement from '{cur}' to '{payload.target_status}'.")

    before = cur
    req.approval_status = payload.target_status
    req.modified_by = user_id
    if payload.target_status == "Approved":
        req.approved_by_user_id = user_id
        req.approved_at = utcnow()
        req.rejection_reason = None
    elif payload.target_status == "Rejected":
        req.rejection_reason = payload.rejection_reason

    if payload.target_status == "Customer Review":
        from app.services.software_notifications import notify_software_customer
        notify_software_customer(
            db, tenant_id=tenant_id, account_id=req.account_id, contact_id=req.contact_id,
            title=f"Requirement '{req.title}' Ready for Review",
            message=f"Requirement '{req.title}' (v{req.current_revision}) is ready for your review and approval.",
            event_type="software_requirement_review", related_module="software_requirements", related_record_id=req.id,
        )
    log_audit(
        db, tenant_id, user_id, "WORKFLOW_TRANSITION", "software_requirements", req.id,
        f"Requirement approval status changed from {before} to {req.approval_status}",
        before_data={"approval_status": before}, after_data={"approval_status": req.approval_status},
    )
    db.commit()
    return {
        "id": str(req.id),
        "approval_status": req.approval_status,
        "current_revision": req.current_revision,
        "approved_at": req.approved_at,
    }


@router.post(
    "/api/v1/software-requirements/{req_id}/attachments",
    status_code=201,
    dependencies=[Depends(require_permission("software_requirement.update"))],
)
def add_requirement_attachment(
    req_id: UUID,
    payload: RequirementAttachmentCreate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    req = _get_requirement(db, tenant_id, req_id)
    att = SoftwareRequirementAttachment(
        tenant_id=tenant_id,
        requirement_id=req.id,
        revision_number=req.current_revision or 1,
        file_name=payload.file_name,
        file_url=payload.file_url,
        mime_type=payload.mime_type,
        file_size=payload.file_size,
        is_customer_visible=payload.is_customer_visible,
        uploaded_by=user_id,
    )
    db.add(att)
    db.commit()
    db.refresh(att)
    return {
        "id": str(att.id),
        "requirement_id": str(req.id),
        "revision_number": att.revision_number,
        "file_name": att.file_name,
        "file_url": att.file_url,
        "is_customer_visible": att.is_customer_visible,
        "created_at": att.created_at,
    }


@router.post(
    "/api/v1/software-requirements/{req_id}/convert-to-estimate",
    status_code=201,
    dependencies=[Depends(require_permission("software_estimate.create"))],
)
def convert_requirement_to_estimate(
    req_id: UUID,
    payload: RequirementConvertToEstimateRequest,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    req = _get_requirement(db, tenant_id, req_id)
    if req.approval_status != "Approved":
        raise HTTPException(status_code=409, detail="Requirement must be Approved before converting to an estimate.")
    if req.linked_estimate_id:
        raise HTTPException(status_code=409, detail="An estimate has already been created from this requirement.")

    est_num = f"EST-{date.today():%Y%m}-{uuid.uuid4().hex[:6].upper()}"
    estimate = SoftwareEstimate(
        tenant_id=tenant_id,
        created_by=user_id,
        software_requirement_id=req.id,
        revision_number=1,
        deal_id=req.deal_id,
        lead_id=req.lead_id,
        account_id=req.account_id,
        contact_id=req.contact_id,
        assigned_to=req.assigned_to or user_id,
        estimate_number=est_num,
        title=payload.title or f"Estimate — {req.title}",
        description=req.description,
        billing_type=payload.billing_type,
        hourly_rate=payload.hourly_rate,
        retainer_amount=payload.retainer_amount,
        included_hours=payload.included_hours,
        overage_hourly_rate=payload.overage_hourly_rate,
        billing_cycle=payload.billing_cycle,
        unused_hours_policy=payload.unused_hours_policy or ("Expire" if payload.billing_type == "Monthly Retainer" else None),
        currency=payload.currency or req.currency or "INR",
        issue_date=date.today(),
        expiry_date=payload.expiry_date or (date.today() + timedelta(days=30)),
        subtotal=req.max_budget or req.min_budget or Decimal("0.00"),
        discount_amount=Decimal("0.00"),
        tax_amount=Decimal("0.00"),
        total_amount=req.max_budget or req.min_budget or Decimal("0.00"),
        status="Draft",
        terms_and_conditions=payload.terms_and_conditions,
    )
    db.add(estimate)
    db.flush()

    req.linked_estimate_id = estimate.id
    req.approval_status = "Converted"
    log_audit(
        db, tenant_id, user_id, "CONVERT", "software_requirements", req.id,
        f"Converted requirement to estimate {est_num}",
        after_data={"estimate_id": str(estimate.id), "estimate_number": est_num},
    )
    db.commit()
    db.refresh(estimate)
    return {
        "requirement_id": str(req.id),
        "estimate_id": str(estimate.id),
        "estimate_number": estimate.estimate_number,
        "status": estimate.status,
        "total_amount": float(estimate.total_amount),
    }


# =============================================================================
# PHASE 2 — PHASES, TECHNICAL MILESTONES, TASKS, HEALTH & HANDOVER
# =============================================================================


@router.post(
    "/api/v1/software-projects/{project_id}/phases",
    status_code=201,
    dependencies=[Depends(require_permission("software_project.update"))],
)
def create_project_phase(
    project_id: UUID,
    payload: ProjectPhaseCreate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    proj = _get_project(db, tenant_id, project_id)
    dup = db.query(SoftwareProjectPhase).filter(
        SoftwareProjectPhase.project_id == proj.id, SoftwareProjectPhase.sequence == payload.sequence
    ).first()
    if dup:
        raise HTTPException(status_code=409, detail=f"Phase sequence {payload.sequence} already exists in this project.")

    _validate_tenant_user(db, tenant_id, payload.assigned_user_id, 'Assigned user')
    phase = SoftwareProjectPhase(
        tenant_id=tenant_id,
        project_id=proj.id,
        created_by=user_id,
        **payload.model_dump(),
    )
    db.add(phase)
    db.commit()
    db.refresh(phase)
    return {
        "id": str(phase.id),
        "project_id": str(proj.id),
        "sequence": phase.sequence,
        "name": phase.name,
        "status": phase.status,
        "progress_percent": float(phase.progress_percent),
        "is_customer_visible": phase.is_customer_visible,
    }


@router.get(
    "/api/v1/software-projects/{project_id}/phases",
    dependencies=[Depends(require_permission("software_project.view"))],
)
def list_project_phases(
    project_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = _ids(current_user)
    proj = _get_project(db, tenant_id, project_id)
    rows = db.query(SoftwareProjectPhase).filter(
        SoftwareProjectPhase.tenant_id == tenant_id, SoftwareProjectPhase.project_id == proj.id
    ).order_by(SoftwareProjectPhase.sequence.asc()).all()
    return [
        {
            "id": str(p.id),
            "sequence": p.sequence,
            "name": p.name,
            "description": p.description,
            "status": p.status,
            "progress_percent": float(p.progress_percent),
            "planned_start_date": p.planned_start_date,
            "planned_end_date": p.planned_end_date,
            "actual_start_date": p.actual_start_date,
            "actual_completion_date": p.actual_completion_date,
            "assigned_user_id": str(p.assigned_user_id) if p.assigned_user_id else None,
            "is_customer_visible": p.is_customer_visible,
            "completion_notes": p.completion_notes,
        }
        for p in rows
    ]


@router.patch(
    "/api/v1/software-projects/{project_id}/phases/{phase_id}",
    dependencies=[Depends(require_permission("software_project.update"))],
)
def update_project_phase(
    project_id: UUID,
    phase_id: UUID,
    payload: ProjectPhaseUpdate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = _ids(current_user)
    phase = db.query(SoftwareProjectPhase).filter(
        SoftwareProjectPhase.id == phase_id,
        SoftwareProjectPhase.project_id == project_id,
        SoftwareProjectPhase.tenant_id == tenant_id,
    ).first()
    if not phase:
        raise HTTPException(status_code=404, detail="Project phase not found.")
    _validate_tenant_user(db, tenant_id, payload.assigned_user_id, 'Assigned user')
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(phase, k, v)
    if phase.status == "Completed":
        phase.progress_percent = Decimal("100.00")
        phase.actual_completion_date = phase.actual_completion_date or date.today()
    db.commit()
    db.refresh(phase)
    return {"id": str(phase.id), "status": phase.status, "progress_percent": float(phase.progress_percent)}


@router.get(
    "/api/v1/software-projects/{project_id}/technical-milestones",
    dependencies=[Depends(require_permission("software_project.view"))],
)
def list_technical_milestones(
    project_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = _ids(current_user)
    proj = _get_project(db, tenant_id, project_id)
    rows = db.query(SoftwareTechnicalMilestone).filter(
        SoftwareTechnicalMilestone.tenant_id == tenant_id, SoftwareTechnicalMilestone.project_id == proj.id
    ).order_by(SoftwareTechnicalMilestone.sequence.asc(), SoftwareTechnicalMilestone.created_at.asc()).all()
    return [
        {
            "id": str(m.id),
            "sequence": m.sequence,
            "name": m.name,
            "phase_id": str(m.phase_id) if m.phase_id else None,
            "status": m.status,
            "due_date": m.due_date,
            "completion_date": m.completion_date,
            "completion_condition": m.completion_condition,
            "deliverables": m.deliverables,
            "responsible_user_id": str(m.responsible_user_id) if m.responsible_user_id else None,
            "requires_customer_approval": m.requires_customer_approval,
            "customer_approved_at": m.customer_approved_at,
            "is_customer_visible": m.is_customer_visible,
            "delay_reason": m.delay_reason,
        }
        for m in rows
    ]


@router.post(
    "/api/v1/software-projects/{project_id}/technical-milestones",
    status_code=201,
    dependencies=[Depends(require_permission("software_project.update"))],
)
def create_technical_milestone(
    project_id: UUID,
    payload: TechnicalMilestoneCreate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    proj = _get_project(db, tenant_id, project_id)
    _validate_project_phase(db, tenant_id, proj.id, payload.phase_id)
    _validate_tenant_user(db, tenant_id, payload.responsible_user_id, 'Responsible user')
    ms = SoftwareTechnicalMilestone(
        tenant_id=tenant_id,
        project_id=proj.id,
        created_by=user_id,
        **payload.model_dump(),
    )
    db.add(ms)
    db.commit()
    db.refresh(ms)
    return {
        "id": str(ms.id),
        "project_id": str(proj.id),
        "name": ms.name,
        "status": ms.status,
        "due_date": ms.due_date,
        "requires_customer_approval": ms.requires_customer_approval,
        "is_customer_visible": ms.is_customer_visible,
    }


@router.patch(
    "/api/v1/software-projects/{project_id}/technical-milestones/{milestone_id}",
    dependencies=[Depends(require_permission("software_project.update"))],
)
def update_technical_milestone(
    project_id: UUID,
    milestone_id: UUID,
    payload: TechnicalMilestoneUpdate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    ms = db.query(SoftwareTechnicalMilestone).filter(
        SoftwareTechnicalMilestone.id == milestone_id,
        SoftwareTechnicalMilestone.project_id == project_id,
        SoftwareTechnicalMilestone.tenant_id == tenant_id,
    ).first()
    if not ms:
        raise HTTPException(status_code=404, detail="Technical milestone not found.")
    _validate_tenant_user(db, tenant_id, payload.responsible_user_id, 'Responsible user')
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(ms, k, v)
    if ms.status == "Completed":
        if ms.requires_customer_approval and not ms.customer_approved_at:
            raise HTTPException(status_code=409, detail="This milestone requires customer approval before completion.")
        ms.completion_date = ms.completion_date or date.today()
    if ms.status == "Awaiting Approval":
        from app.services.software_notifications import notify_software_customer
        proj_c = db.query(SoftwareProject).filter(SoftwareProject.id == ms.project_id, SoftwareProject.tenant_id == tenant_id).first()
        con_c = db.query(SoftwareContract).filter(SoftwareContract.id == proj_c.software_contract_id).first() if proj_c and proj_c.software_contract_id else None
        if con_c:
            notify_software_customer(
                db, tenant_id=tenant_id, account_id=con_c.account_id, contact_id=con_c.contact_id,
                title=f"Milestone Ready for Approval: {ms.name}",
                message=f"Technical milestone '{ms.name}' is ready for your acceptance in the Customer Portal.",
                event_type="software_milestone_approval", related_module="software_technical_milestones", related_record_id=ms.id,
            )
    log_audit(db, tenant_id, user_id, "UPDATE", "software_technical_milestones", ms.id, f"Milestone '{ms.name}' updated to {ms.status}")
    db.commit()
    db.refresh(ms)
    return {"id": str(ms.id), "status": ms.status, "completion_date": ms.completion_date}


@router.post(
    "/api/v1/software-projects/{project_id}/tasks",
    status_code=201,
    dependencies=[Depends(require_permission("software_project.update"))],
)
def create_project_task(
    project_id: UUID,
    payload: ProjectTaskCreate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    proj = _get_project(db, tenant_id, project_id)
    _validate_project_phase(db, tenant_id, proj.id, payload.phase_id)
    _validate_project_sprint(db, tenant_id, proj.id, payload.sprint_id)
    _validate_project_task(db, tenant_id, proj.id, payload.parent_task_id)
    _validate_project_cr(db, tenant_id, proj.id, payload.change_request_id)
    _validate_project_activity(db, tenant_id, proj.id, payload.activity_id)
    _validate_tenant_user(db, tenant_id, payload.assigned_user_id, 'Assigned user')
    task = SoftwareProjectTask(
        tenant_id=tenant_id,
        project_id=proj.id,
        created_by=user_id,
        **payload.model_dump(),
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return {
        "id": str(task.id),
        "project_id": str(proj.id),
        "title": task.title,
        "status": task.status,
        "priority": task.priority,
        "estimated_hours": float(task.estimated_hours),
        "is_customer_visible": task.is_customer_visible,
        "external_system": task.external_system,
        "external_id": task.external_id,
        "external_url": task.external_url,
    }


@router.get(
    "/api/v1/software-projects/{project_id}/tasks",
    dependencies=[Depends(require_permission("software_project.view"))],
)
def list_project_tasks(
    project_id: UUID,
    status: str | None = Query(default=None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = _ids(current_user)
    proj = _get_project(db, tenant_id, project_id)
    q = db.query(SoftwareProjectTask).filter(
        SoftwareProjectTask.tenant_id == tenant_id, SoftwareProjectTask.project_id == proj.id
    )
    if status:
        q = q.filter(SoftwareProjectTask.status == status)
    rows = q.order_by(SoftwareProjectTask.created_at.asc()).offset(offset).limit(limit).all()

    # Actual hours are calculated from SoftwareTimeEntry in batches (avoiding N+1). An entry linked to a
    # project task counts there only; the activity link applies to the rest, so no entry is counted twice.
    direct_mins: dict[UUID, int] = {}
    if rows:
        for task_id, total_m in (
            db.query(SoftwareTimeEntry.project_task_id, func.coalesce(func.sum(SoftwareTimeEntry.duration_minutes), 0))
            .filter(SoftwareTimeEntry.tenant_id == tenant_id, SoftwareTimeEntry.project_task_id.in_([r.id for r in rows]))
            .group_by(SoftwareTimeEntry.project_task_id)
            .all()
        ):
            direct_mins[task_id] = int(total_m or 0)

    act_ids = [r.activity_id for r in rows if r.activity_id]
    mins_map: dict[UUID, int] = {}
    if act_ids:
        for act_id, total_m in (
            db.query(SoftwareTimeEntry.activity_id, func.coalesce(func.sum(SoftwareTimeEntry.duration_minutes), 0))
            .filter(
                SoftwareTimeEntry.tenant_id == tenant_id,
                SoftwareTimeEntry.activity_id.in_(act_ids),
                SoftwareTimeEntry.project_task_id.is_(None),
            )
            .group_by(SoftwareTimeEntry.activity_id)
            .all()
        ):
            mins_map[act_id] = int(total_m or 0)

    return [
        {
            "id": str(t.id),
            "title": t.title,
            "phase_id": str(t.phase_id) if t.phase_id else None,
            "sprint_id": str(t.sprint_id) if t.sprint_id else None,
            "parent_task_id": str(t.parent_task_id) if t.parent_task_id else None,
            "change_request_id": str(t.change_request_id) if t.change_request_id else None,
            "status": t.status,
            "priority": t.priority,
            "due_date": t.due_date,
            "estimated_hours": float(t.estimated_hours),
            "actual_hours": round((direct_mins.get(t.id, 0) + mins_map.get(t.activity_id, 0)) / 60.0, 2),
            "is_billable": t.is_billable,
            "is_customer_visible": t.is_customer_visible,
            "external_system": t.external_system,
            "external_id": t.external_id,
            "external_url": t.external_url,
        }
        for t in rows
    ]


@router.patch(
    "/api/v1/software-projects/{project_id}/tasks/{task_id}",
    dependencies=[Depends(require_permission("software_project.update"))],
)
def update_project_task(
    project_id: UUID,
    task_id: UUID,
    payload: ProjectTaskUpdate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    task = db.query(SoftwareProjectTask).filter(
        SoftwareProjectTask.id == task_id,
        SoftwareProjectTask.project_id == project_id,
        SoftwareProjectTask.tenant_id == tenant_id,
    ).first()
    if not task:
        raise HTTPException(status_code=404, detail="Project task not found.")

    if payload.status == "Completed":
        # Verify all finish-to-start dependencies are already Completed
        unmet = (
            db.query(SoftwareProjectTaskDependency)
            .join(SoftwareProjectTask, SoftwareProjectTask.id == SoftwareProjectTaskDependency.depends_on_task_id)
            .filter(
                SoftwareProjectTaskDependency.tenant_id == tenant_id,
                SoftwareProjectTaskDependency.task_id == task.id,
                SoftwareProjectTask.status != "Completed",
            )
            .count()
        )
        if unmet > 0:
            raise HTTPException(status_code=409, detail="Cannot complete task while prerequisite dependent tasks remain incomplete.")
        task.completed_at = utcnow()

    _validate_project_phase(db, tenant_id, project_id, payload.phase_id)
    _validate_project_sprint(db, tenant_id, project_id, payload.sprint_id)
    _validate_tenant_user(db, tenant_id, payload.assigned_user_id, 'Assigned user')
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(task, k, v)
    log_audit(db, tenant_id, user_id, "UPDATE", "software_project_tasks", task.id, f"Task '{task.title}' status={task.status}")
    db.commit()
    db.refresh(task)
    return {"id": str(task.id), "status": task.status, "completed_at": task.completed_at}


@router.post(
    "/api/v1/software-projects/{project_id}/tasks/{task_id}/dependencies",
    status_code=201,
    dependencies=[Depends(require_permission("software_project.update"))],
)
def add_task_dependency(
    project_id: UUID,
    task_id: UUID,
    payload: TaskDependencyCreate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = _ids(current_user)
    t1 = db.query(SoftwareProjectTask).filter(
        SoftwareProjectTask.id == task_id, SoftwareProjectTask.project_id == project_id, SoftwareProjectTask.tenant_id == tenant_id
    ).first()
    t2 = db.query(SoftwareProjectTask).filter(
        SoftwareProjectTask.id == payload.depends_on_task_id, SoftwareProjectTask.project_id == project_id, SoftwareProjectTask.tenant_id == tenant_id
    ).first()
    if not t1 or not t2:
        raise HTTPException(status_code=404, detail="Both tasks must belong to this project and tenant.")

    validate_no_dependency_cycle(db, tenant_id, t1.id, t2.id)
    dep = SoftwareProjectTaskDependency(
        tenant_id=tenant_id,
        task_id=t1.id,
        depends_on_task_id=t2.id,
        dependency_type=payload.dependency_type,
    )
    db.add(dep)
    db.commit()
    return {"id": str(dep.id), "task_id": str(t1.id), "depends_on_task_id": str(t2.id)}


@router.post(
    "/api/v1/software-projects/{project_id}/tasks/{task_id}/comments",
    status_code=201,
    dependencies=[Depends(require_permission("software_project.update"))],
)
def add_task_comment(
    project_id: UUID,
    task_id: UUID,
    payload: TaskCommentCreate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    task = db.query(SoftwareProjectTask).filter(
        SoftwareProjectTask.id == task_id, SoftwareProjectTask.project_id == project_id, SoftwareProjectTask.tenant_id == tenant_id
    ).first()
    if not task:
        raise HTTPException(status_code=404, detail="Project task not found.")
    c = SoftwareProjectTaskComment(
        tenant_id=tenant_id, task_id=task.id, author_user_id=user_id, body=payload.body, is_internal=payload.is_internal
    )
    db.add(c)
    db.commit()
    return {"id": str(c.id), "task_id": str(task.id), "is_internal": c.is_internal, "created_at": c.created_at}


@router.post(
    "/api/v1/software-projects/{project_id}/tasks/{task_id}/attachments",
    status_code=201,
    dependencies=[Depends(require_permission("software_project.update"))],
)
def add_task_attachment(
    project_id: UUID,
    task_id: UUID,
    payload: TaskAttachmentCreate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    task = db.query(SoftwareProjectTask).filter(
        SoftwareProjectTask.id == task_id, SoftwareProjectTask.project_id == project_id, SoftwareProjectTask.tenant_id == tenant_id
    ).first()
    if not task:
        raise HTTPException(status_code=404, detail="Project task not found.")
    att = SoftwareProjectTaskAttachment(
        tenant_id=tenant_id, task_id=task.id, uploaded_by=user_id, **payload.model_dump()
    )
    db.add(att)
    db.commit()
    return {"id": str(att.id), "file_name": att.file_name, "is_customer_visible": att.is_customer_visible}


@router.get(
    "/api/v1/software-projects/{project_id}/health",
    dependencies=[Depends(require_permission("software_project.view"))],
)
def get_project_health(
    project_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = _ids(current_user)
    proj = _get_project(db, tenant_id, project_id)
    return compute_project_progress_and_health(db, tenant_id, proj)


@router.put(
    "/api/v1/software-projects/{project_id}/handover",
    dependencies=[Depends(require_permission("software_project.update"))],
)
def upsert_project_handover(
    project_id: UUID,
    payload: ProjectHandoverUpsert,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    proj = _get_project(db, tenant_id, project_id)
    ho = db.query(SoftwareProjectHandover).filter(
        SoftwareProjectHandover.tenant_id == tenant_id, SoftwareProjectHandover.project_id == proj.id
    ).first()
    data = payload.model_dump(exclude={"submit_for_customer_acceptance"})
    if not ho:
        ho = SoftwareProjectHandover(tenant_id=tenant_id, project_id=proj.id, created_by=user_id, **data)
        db.add(ho)
        db.flush()
    else:
        for k, v in data.items():
            setattr(ho, k, v)
    if payload.submit_for_customer_acceptance and (ho.status or "Draft") == "Draft":
        ho.status = "Submitted"
        from app.services.software_notifications import notify_software_customer
        con_h = db.query(SoftwareContract).filter(SoftwareContract.id == proj.software_contract_id).first() if proj.software_contract_id else None
        if con_h:
            notify_software_customer(
                db, tenant_id=tenant_id, account_id=con_h.account_id, contact_id=con_h.contact_id,
                title=f"Project Handover Ready: {proj.name}",
                message=f"Final deliverables and handover package for '{proj.name}' are ready for your acceptance.",
                event_type="software_handover_ready", related_module="software_project_handovers", related_record_id=ho.id,
            )
    db.commit()
    db.refresh(ho)
    return {
        "id": str(ho.id),
        "project_id": str(proj.id),
        "status": ho.status,
        "credentials_handover_status": ho.credentials_handover_status,
        "warranty_start_date": ho.warranty_start_date,
        "warranty_end_date": ho.warranty_end_date,
    }


@router.post(
    "/api/v1/software-projects/{project_id}/handover/complete",
    dependencies=[Depends(require_permission("software_project.update"))],
)
def complete_project_handover(
    project_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    proj = _get_project(db, tenant_id, project_id)
    ho = db.query(SoftwareProjectHandover).filter(
        SoftwareProjectHandover.tenant_id == tenant_id, SoftwareProjectHandover.project_id == proj.id
    ).first()
    if not ho:
        raise HTTPException(status_code=404, detail="Handover record not found. Create it first.")
    if ho.status == "Completed":
        raise HTTPException(status_code=409, detail="Project handover is already completed.")

    from app.services.software_crm_service import validate_software_delivery_completion_readiness
    validate_software_delivery_completion_readiness(db, tenant_id, proj.id)

    ho.status = "Completed"
    ho.completed_by = user_id
    ho.completed_at = utcnow()
    proj.status = "Completed"
    proj.actual_end_date = date.today()

    warranty_id = None
    if ho.warranty_start_date and ho.warranty_end_date:
        contract = (
            db.query(SoftwareContract).filter(SoftwareContract.id == proj.software_contract_id).first()
            if proj.software_contract_id else None
        )
        w = SoftwareWarranty(
            tenant_id=tenant_id,
            project_id=proj.id,
            contract_id=proj.software_contract_id,
            account_id=contract.account_id if contract else None,
            contact_id=contract.contact_id if contract else None,
            start_date=ho.warranty_start_date,
            end_date=ho.warranty_end_date,
            covered_services=getattr(contract, "warranty_terms", None) or "Post-handover bug fixes and stability support",
            status="Active",
            created_by=user_id,
        )
        db.add(w)
        db.flush()
        warranty_id = str(w.id)

    log_audit(db, tenant_id, user_id, "COMPLETE_HANDOVER", "software_projects", proj.id, "Project handover completed and warranty activated")
    db.commit()
    return {"project_id": str(proj.id), "handover_status": ho.status, "warranty_id": warranty_id}


# =============================================================================
# PHASE 3 — CHANGE REQUEST MANAGEMENT
# =============================================================================


@router.post(
    "/api/v1/software-change-requests",
    status_code=201,
    dependencies=[Depends(require_permission("software_project.update"))],
)
def create_change_request(
    payload: ChangeRequestCreate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    proj = _get_project(db, tenant_id, payload.project_id)
    contract = (
        db.query(SoftwareContract).filter(SoftwareContract.id == proj.software_contract_id).first()
        if proj.software_contract_id else None
    )
    cr_num = f"CR-{date.today():%Y%m}-{uuid.uuid4().hex[:6].upper()}"
    cr = SoftwareChangeRequest(
        tenant_id=tenant_id,
        project_id=proj.id,
        contract_id=proj.software_contract_id,
        account_id=contract.account_id if contract else None,
        contact_id=contract.contact_id if contract else None,
        request_number=cr_num,
        title=payload.title,
        description=payload.description,
        reason=payload.reason,
        priority=payload.priority,
        attachments=payload.attachments,
        requested_by_user_id=user_id,
        status="Submitted",
    )
    db.add(cr)
    log_audit(db, tenant_id, user_id, "CREATE", "software_change_requests", cr.id, f"Created change request {cr_num}")
    db.commit()
    db.refresh(cr)
    return {"id": str(cr.id), "request_number": cr.request_number, "status": cr.status, "project_id": str(proj.id)}


@router.get(
    "/api/v1/software-change-requests",
    dependencies=[Depends(require_permission("software_project.view"))],
)
def list_change_requests(
    project_id: UUID | None = Query(default=None),
    status: str | None = Query(default=None),
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = _ids(current_user)
    q = db.query(SoftwareChangeRequest).filter(SoftwareChangeRequest.tenant_id == tenant_id)
    if project_id:
        q = q.filter(SoftwareChangeRequest.project_id == project_id)
    if status:
        q = q.filter(SoftwareChangeRequest.status == status)
    rows = q.order_by(SoftwareChangeRequest.created_at.desc()).all()
    return [
        {
            "id": str(r.id),
            "request_number": r.request_number,
            "project_id": str(r.project_id),
            "title": r.title,
            "priority": r.priority,
            "status": r.status,
            "additional_cost": float(r.additional_cost),
            "additional_estimated_hours": float(r.additional_estimated_hours),
            "timeline_impact_days": r.timeline_impact_days,
        }
        for r in rows
    ]


@router.post(
    "/api/v1/software-change-requests/{cr_id}/impact",
    dependencies=[Depends(require_permission("software_project.update"))],
)
def assess_change_request_impact(
    cr_id: UUID,
    payload: ChangeRequestImpactUpdate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    cr = db.query(SoftwareChangeRequest).filter(
        SoftwareChangeRequest.id == cr_id, SoftwareChangeRequest.tenant_id == tenant_id
    ).first()
    if not cr:
        raise HTTPException(status_code=404, detail="Change request not found.")
    if cr.status in ("Approved", "Rejected", "Completed", "Cancelled"):
        raise HTTPException(status_code=409, detail=f"Cannot modify impact for a change request in status '{cr.status}'.")

    cr.technical_impact = payload.technical_impact
    cr.additional_cost = payload.additional_cost
    cr.currency = payload.currency
    cr.additional_estimated_hours = payload.additional_estimated_hours
    cr.timeline_impact_days = payload.timeline_impact_days
    cr.new_target_end_date = payload.new_target_end_date
    cr.status = "Awaiting Customer Approval" if payload.send_for_customer_approval else "Impact Assessment"
    if cr.status == "Awaiting Customer Approval":
        from app.services.software_notifications import notify_software_customer
        notify_software_customer(
            db, tenant_id=tenant_id, account_id=cr.account_id, contact_id=cr.contact_id,
            title=f"Change Request {cr.request_number} Awaiting Approval",
            message=f"Change request '{cr.title}' has been assessed ({cr.currency} {cr.additional_cost}, +{cr.timeline_impact_days} days) and awaits your decision.",
            event_type="software_cr_approval", related_module="software_change_requests", related_record_id=cr.id,
        )
    log_audit(db, tenant_id, user_id, "IMPACT_ASSESSMENT", "software_change_requests", cr.id, f"Impact assessed for {cr.request_number}")
    db.commit()
    return {
        "id": str(cr.id),
        "request_number": cr.request_number,
        "status": cr.status,
        "additional_cost": float(cr.additional_cost),
        "timeline_impact_days": cr.timeline_impact_days,
    }


@router.post(
    "/api/v1/software-change-requests/{cr_id}/decision",
    dependencies=[Depends(require_permission("software_project.update"))],
)
def decide_change_request(
    cr_id: UUID,
    payload: ChangeRequestDecision,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    cr = db.query(SoftwareChangeRequest).filter(
        SoftwareChangeRequest.id == cr_id, SoftwareChangeRequest.tenant_id == tenant_id
    ).first()
    if not cr:
        raise HTTPException(status_code=404, detail="Change request not found.")
    if cr.status in ("Approved", "Rejected", "Completed", "Cancelled"):
        raise HTTPException(status_code=409, detail=f"Change request already finalized with status '{cr.status}'.")

    amendment_id = None
    created_task_id = None
    if payload.decision == "Rejected":
        cr.status = "Rejected"
        cr.rejection_reason = payload.rejection_reason
    else:
        cr.status = "Approved"
        cr.approved_by_user_id = user_id
        cr.approved_at = utcnow()
        # Create traceable contract amendment without mutating original signed contract snapshot
        if payload.create_contract_amendment and cr.contract_id:
            contract = _get_contract(db, tenant_id, cr.contract_id)
            next_v = (contract.current_version or 1) + 1
            snap = build_contract_snapshot(contract)
            snap["amendment_change_request"] = cr.request_number
            snap["amendment_additional_cost"] = str(cr.additional_cost)
            amend = SoftwareContractVersion(
                tenant_id=tenant_id,
                contract_id=contract.id,
                version_number=next_v,
                change_request_id=cr.id,
                is_amendment=True,
                amendment_reason=f"Approved Change Request {cr.request_number}: {cr.title}",
                additional_cost=cr.additional_cost,
                additional_days=cr.timeline_impact_days,
                contract_snapshot=snap,
                document_sha256=compute_snapshot_sha256(snap),
                status="Draft",
                created_by=user_id,
            )
            db.add(amend)
            db.flush()
            contract.current_version = next_v
            cr.contract_amendment_id = amend.id
            amendment_id = str(amend.id)

        if payload.create_project_task:
            t = SoftwareProjectTask(
                tenant_id=tenant_id,
                project_id=cr.project_id,
                change_request_id=cr.id,
                title=f"[{cr.request_number}] {cr.title}",
                description=cr.description,
                priority=cr.priority,
                estimated_hours=cr.additional_estimated_hours,
                is_billable=True,
                is_customer_visible=True,
                created_by=user_id,
            )
            db.add(t)
            db.flush()
            created_task_id = str(t.id)

    log_audit(db, tenant_id, user_id, "DECISION", "software_change_requests", cr.id, f"CR {cr.request_number} -> {cr.status}")
    db.commit()
    return {
        "id": str(cr.id),
        "request_number": cr.request_number,
        "status": cr.status,
        "contract_amendment_id": amendment_id,
        "created_task_id": created_task_id,
    }


# =============================================================================
# PHASE 5 — PROJECT EXPENSES & FINANCIAL DASHBOARD
# =============================================================================


@router.post(
    "/api/v1/software-projects/{project_id}/expenses",
    status_code=201,
    dependencies=[Depends(require_permission("software_project.update"))],
)
def create_project_expense(
    project_id: UUID,
    payload: ProjectExpenseCreate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    proj = _get_project(db, tenant_id, project_id)
    exp = SoftwareProjectExpense(
        tenant_id=tenant_id, project_id=proj.id, submitted_by=user_id, **payload.model_dump()
    )
    db.add(exp)
    log_audit(db, tenant_id, user_id, "CREATE", "software_project_expenses", exp.id, f"Submitted expense {exp.category} {exp.amount}")
    db.commit()
    db.refresh(exp)
    return {"id": str(exp.id), "category": exp.category, "amount": float(exp.amount), "approval_status": exp.approval_status}


@router.get(
    "/api/v1/software-projects/{project_id}/expenses",
    dependencies=[Depends(require_permission("software_project.view"))],
)
def list_project_expenses(
    project_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = _ids(current_user)
    proj = _get_project(db, tenant_id, project_id)
    rows = db.query(SoftwareProjectExpense).filter(
        SoftwareProjectExpense.tenant_id == tenant_id, SoftwareProjectExpense.project_id == proj.id
    ).order_by(SoftwareProjectExpense.expense_date.desc()).all()
    return [
        {
            "id": str(e.id),
            "category": e.category,
            "description": e.description,
            "amount": float(e.amount),
            "currency": e.currency,
            "expense_date": e.expense_date,
            "vendor_reference": e.vendor_reference,
            "receipt_url": e.receipt_url,
            "approval_status": e.approval_status,
        }
        for e in rows
    ]


@router.post(
    "/api/v1/software-projects/{project_id}/expenses/{expense_id}/decision",
    dependencies=[Depends(require_permission("software_invoice.create"))],
)
def decide_project_expense(
    project_id: UUID,
    expense_id: UUID,
    payload: ProjectExpenseDecision,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    exp = db.query(SoftwareProjectExpense).filter(
        SoftwareProjectExpense.id == expense_id,
        SoftwareProjectExpense.project_id == project_id,
        SoftwareProjectExpense.tenant_id == tenant_id,
    ).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Project expense not found.")
    if exp.approval_status != "Pending":
        raise HTTPException(status_code=409, detail=f"Expense is already '{exp.approval_status}'.")
    exp.approval_status = payload.decision
    exp.approved_by = user_id
    exp.approved_at = utcnow()
    exp.rejection_reason = payload.rejection_reason if payload.decision == "Rejected" else None
    log_audit(db, tenant_id, user_id, "DECISION", "software_project_expenses", exp.id, f"Expense {exp.id} -> {exp.approval_status}")
    db.commit()
    return {"id": str(exp.id), "approval_status": exp.approval_status}


@router.get(
    "/api/v1/software-projects/{project_id}/financial-dashboard",
    dependencies=[Depends(require_permission("software_invoice.view"))],
)
def get_project_financial_dashboard(
    project_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = _ids(current_user)
    proj = _get_project(db, tenant_id, project_id)
    return compute_project_financial_summary(db, tenant_id, proj)


# =============================================================================
# PHASE 7 — CONTRACT VERSIONING, AMENDMENTS, SIGN EVIDENCE, RENEWAL & TERMINATION
# =============================================================================


@router.get(
    "/api/v1/software-contracts/{contract_id}/versions",
    dependencies=[Depends(require_permission("software_contract.view"))],
)
def list_contract_versions(
    contract_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = _ids(current_user)
    contract = _get_contract(db, tenant_id, contract_id)
    rows = db.query(SoftwareContractVersion).filter(
        SoftwareContractVersion.tenant_id == tenant_id, SoftwareContractVersion.contract_id == contract.id
    ).order_by(SoftwareContractVersion.version_number.asc()).all()
    return [
        {
            "id": str(v.id),
            "version_number": v.version_number,
            "is_amendment": v.is_amendment,
            "amendment_reason": v.amendment_reason,
            "additional_cost": float(v.additional_cost),
            "additional_days": v.additional_days,
            "status": v.status,
            "document_url": v.document_url,
            "document_sha256": v.document_sha256,
            "signer_name": v.signer_name,
            "signed_at": v.signed_at,
            "created_at": v.created_at,
        }
        for v in rows
    ]


@router.post(
    "/api/v1/software-contracts/{contract_id}/amendments",
    status_code=201,
    dependencies=[Depends(require_permission("software_contract.update"))],
)
def create_contract_amendment(
    contract_id: UUID,
    payload: ContractAmendmentCreate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    contract = _get_contract(db, tenant_id, contract_id)

    # Preserve v1 baseline snapshot if not yet stored
    if not db.query(SoftwareContractVersion).filter(SoftwareContractVersion.contract_id == contract.id, SoftwareContractVersion.version_number == 1).first():
        base_snap = build_contract_snapshot(contract)
        db.add(SoftwareContractVersion(
            tenant_id=tenant_id, contract_id=contract.id, version_number=1, is_amendment=False,
            contract_snapshot=base_snap, document_sha256=compute_snapshot_sha256(base_snap),
            status="Signed" if contract.status == "Signed" else "Draft",
            signer_name=contract.signer_name, signed_at=contract.signed_at, created_by=contract.created_by,
        ))
        db.flush()

    if payload.change_request_id is not None:
        cr_ok = db.query(SoftwareChangeRequest.id).filter(
            SoftwareChangeRequest.id == payload.change_request_id,
            SoftwareChangeRequest.tenant_id == tenant_id,
            SoftwareChangeRequest.contract_id == contract.id,
        ).first()
        if not cr_ok:
            raise HTTPException(status_code=400, detail='Referenced change request does not belong to this contract and tenant.')
    next_v = (contract.current_version or 1) + 1
    snap = build_contract_snapshot(contract)
    snap["amendment_reason"] = payload.amendment_reason
    snap["additional_cost"] = str(payload.additional_cost)
    snap["additional_days"] = payload.additional_days

    ver = SoftwareContractVersion(
        tenant_id=tenant_id,
        contract_id=contract.id,
        version_number=next_v,
        change_request_id=payload.change_request_id,
        is_amendment=True,
        amendment_reason=payload.amendment_reason,
        additional_cost=payload.additional_cost,
        additional_days=payload.additional_days,
        document_url=payload.document_url,
        document_sha256=compute_snapshot_sha256(snap),
        contract_snapshot=snap,
        warranty_terms=payload.warranty_terms or contract.warranty_terms,
        ip_ownership_terms=payload.ip_ownership_terms or contract.ip_ownership_terms,
        confidentiality_terms=payload.confidentiality_terms or contract.confidentiality_terms,
        support_maintenance_terms=payload.support_maintenance_terms or contract.support_maintenance_terms,
        status="Draft",
        created_by=user_id,
    )
    db.add(ver)
    contract.current_version = next_v
    log_audit(db, tenant_id, user_id, "AMEND", "software_contracts", contract.id, f"Created contract amendment v{next_v}")
    db.commit()
    db.refresh(ver)
    return {
        "id": str(ver.id),
        "contract_id": str(contract.id),
        "version_number": ver.version_number,
        "document_sha256": ver.document_sha256,
        "status": ver.status,
    }


@router.post(
    "/api/v1/software-contracts/{contract_id}/sign-evidence",
    dependencies=[Depends(require_permission("software_contract.update"))],
)
def record_contract_sign_evidence(
    contract_id: UUID,
    payload: ContractSignEvidence,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    contract = _get_contract(db, tenant_id, contract_id)
    now = utcnow()
    snap = build_contract_snapshot(contract)
    sha = compute_snapshot_sha256(snap)

    contract.status = "Signed"
    contract.signed_date = date.today()
    contract.signed_at = now
    contract.signer_name = payload.signer_name
    contract.signer_reference = payload.signer_reference
    contract.signed_document_url = payload.document_url
    contract.signed_document_sha256 = sha
    contract.signed_consent_text = payload.consent_text

    # Record signed version snapshot
    existing = db.query(SoftwareContractVersion).filter(
        SoftwareContractVersion.contract_id == contract.id,
        SoftwareContractVersion.version_number == (contract.current_version or 1),
    ).first()
    if existing:
        existing.status = "Signed"
        existing.signer_name = payload.signer_name
        existing.signer_reference = payload.signer_reference
        existing.signed_at = now
        existing.consent_text = payload.consent_text
        existing.document_url = payload.document_url or existing.document_url
        existing.document_sha256 = sha
    else:
        db.add(SoftwareContractVersion(
            tenant_id=tenant_id, contract_id=contract.id, version_number=contract.current_version or 1,
            is_amendment=False, document_url=payload.document_url, document_sha256=sha,
            contract_snapshot=snap, status="Signed", signer_name=payload.signer_name,
            signer_reference=payload.signer_reference, signed_at=now, consent_text=payload.consent_text,
            created_by=user_id,
        ))

    from app.services.software_notifications import notify_software_customer, notify_software_staff
    from app.services.software_automation import on_software_contract_signed
    notify_software_staff(
        db, tenant_id=tenant_id, user_id=contract.assigned_to or contract.created_by,
        title=f"Contract {contract.contract_number} Signed",
        message=f"Signature evidence recorded for contract '{contract.title}' ({payload.signer_name}).",
        event_type="software_contract_signed", related_module="software_contracts", related_record_id=contract.id,
    )
    notify_software_customer(
        db, tenant_id=tenant_id, account_id=contract.account_id, contact_id=contract.contact_id,
        title=f"Contract {contract.contract_number} Signed",
        message=f"Software contract '{contract.title}' has been signed and recorded.",
        event_type="software_contract_signed", related_module="software_contracts", related_record_id=contract.id,
    )
    try:
        with db.begin_nested():
            on_software_contract_signed(db, tenant_id, contract, user_id)
    except Exception:
        import logging as _logging
        _logging.getLogger("scuilone.software_automation").exception(
            "on_software_contract_signed failed for contract %s", contract.id
        )
    log_audit(db, tenant_id, user_id, "SIGN", "software_contracts", contract.id, f"Recorded signature evidence for {contract.contract_number}")
    db.commit()
    return {
        "contract_id": str(contract.id),
        "status": contract.status,
        "signer_name": contract.signer_name,
        "signed_at": contract.signed_at,
        "signed_document_sha256": sha,
    }


@router.post(
    "/api/v1/software-contracts/{contract_id}/renew",
    status_code=201,
    dependencies=[Depends(require_permission("software_contract.create"))],
)
def renew_software_contract(
    contract_id: UUID,
    payload: ContractRenewalCreate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    orig = _get_contract(db, tenant_id, contract_id)
    orig_est = db.query(SoftwareEstimate).filter(
        SoftwareEstimate.id == orig.software_estimate_id,
        SoftwareEstimate.tenant_id == tenant_id,
    ).first()
    if not orig_est:
        raise HTTPException(status_code=404, detail="Original contract estimate not found.")
    ren_est_num = f"EST-REN-{date.today():%Y%m}-{uuid.uuid4().hex[:5].upper()}"
    ren_est = SoftwareEstimate(
        tenant_id=tenant_id,
        created_by=user_id,
        software_requirement_id=orig_est.software_requirement_id,
        revision_number=(orig_est.revision_number or 1) + 1,
        parent_estimate_id=orig_est.id,
        deal_id=orig.deal_id,
        lead_id=orig.lead_id,
        account_id=orig.account_id,
        contact_id=orig.contact_id,
        assigned_to=orig.assigned_to or user_id,
        estimate_number=ren_est_num,
        title=f"{orig.title} (Renewal Estimate)",
        description=orig.description,
        billing_type=orig.billing_type,
        hourly_rate=orig.hourly_rate,
        retainer_amount=orig.retainer_amount,
        included_hours=orig.included_hours,
        overage_hourly_rate=orig.overage_hourly_rate,
        billing_cycle=orig.billing_cycle,
        unused_hours_policy=orig.unused_hours_policy,
        currency=orig.currency,
        issue_date=date.today(),
        expiry_date=payload.new_end_date,
        subtotal=payload.new_contract_value,
        discount_amount=Decimal("0.00"),
        tax_amount=Decimal("0.00"),
        total_amount=payload.new_contract_value,
        status="Accepted",
    )
    db.add(ren_est)
    db.flush()

    new_num = f"CNT-REN-{date.today():%Y%m}-{uuid.uuid4().hex[:5].upper()}"
    renewed = SoftwareContract(
        tenant_id=tenant_id,
        created_by=user_id,
        software_estimate_id=ren_est.id,
        deal_id=orig.deal_id,
        lead_id=orig.lead_id,
        account_id=orig.account_id,
        contact_id=orig.contact_id,
        assigned_to=orig.assigned_to or user_id,
        contract_number=new_num,
        title=f"{orig.title} (Renewal)",
        description=orig.description,
        currency=orig.currency,
        billing_type=orig.billing_type,
        hourly_rate=orig.hourly_rate,
        retainer_amount=orig.retainer_amount,
        included_hours=orig.included_hours,
        overage_hourly_rate=orig.overage_hourly_rate,
        billing_cycle=orig.billing_cycle,
        unused_hours_policy=orig.unused_hours_policy,
        contract_value=payload.new_contract_value,
        issue_date=date.today(),
        start_date=payload.new_start_date,
        end_date=payload.new_end_date,
        status="Draft",
        scope_of_work=orig.scope_of_work,
        deliverables=orig.deliverables,
        payment_terms=orig.payment_terms,
        warranty_terms=payload.warranty_terms or orig.warranty_terms,
        ip_ownership_terms=orig.ip_ownership_terms,
        confidentiality_terms=orig.confidentiality_terms,
        support_maintenance_terms=payload.support_maintenance_terms or orig.support_maintenance_terms,
        renewal_of_contract_id=orig.id,
        notes=payload.notes,
    )
    db.add(renewed)
    log_audit(db, tenant_id, user_id, "RENEW", "software_contracts", orig.id, f"Created renewal contract {new_num}")
    db.commit()
    db.refresh(renewed)
    return {"original_contract_id": str(orig.id), "renewed_contract_id": str(renewed.id), "contract_number": renewed.contract_number}


@router.post(
    "/api/v1/software-contracts/{contract_id}/terminate",
    dependencies=[Depends(require_permission("software_contract.update"))],
)
def terminate_software_contract(
    contract_id: UUID,
    payload: ContractTerminationRequest,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _ids(current_user)
    contract = _get_contract(db, tenant_id, contract_id)
    if contract.status == "Cancelled":
        raise HTTPException(status_code=409, detail="Contract is already terminated/cancelled.")
    contract.status = "Cancelled"
    contract.termination_date = payload.termination_date
    contract.termination_reason = payload.termination_reason
    contract.terminated_by = user_id
    log_audit(db, tenant_id, user_id, "TERMINATE", "software_contracts", contract.id, f"Terminated contract {contract.contract_number}: {payload.termination_reason}")
    db.commit()
    return {"contract_id": str(contract.id), "status": contract.status, "termination_date": contract.termination_date}
