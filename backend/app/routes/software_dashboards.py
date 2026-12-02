

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.permissions import require_permission
from app.database.connection import SessionLocal
from app.models.deal import Deal
from app.models.lead import Lead
from app.models.software_contract import SoftwareContract
from app.models.software_crm_lifecycle import (
    SoftwareAMC,
    SoftwareChangeRequest,
    SoftwareProjectExpense,
    SoftwareProjectPhase,
    SoftwareProjectTask,
    SoftwareTechnicalMilestone,
)
from app.models.software_estimate import SoftwareEstimate
from app.models.software_invoice import (
    SoftwareCreditNote,
    SoftwareInvoice,
    SoftwareInvoicePayment,
)
from app.models.software_project import SoftwareProject
from app.models.software_requirement import SoftwareRequirement
from app.models.support_ticket import SupportTicket

router = APIRouter(prefix="/api/v1/software-dashboards", tags=["Software CRM Dashboards"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _tenant_id(current_user: dict) -> UUID:
    return UUID(str(current_user["tenant_id"]))


def _f(val) -> float:
    return float(Decimal(str(val or 0)))


@router.get("/management", dependencies=[Depends(require_permission("software_project.view"))])
def management_dashboard(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tid = _tenant_id(current_user)
    today = date.today()

    leads_total = db.query(func.count(Lead.id)).filter(Lead.tenant_id == tid).scalar() or 0
    qualified_opps = db.query(func.count(Deal.id)).filter(Deal.tenant_id == tid).scalar() or 0
    estimates_sent = db.query(func.count(SoftwareEstimate.id)).filter(
        SoftwareEstimate.tenant_id == tid, SoftwareEstimate.status.in_(["Sent", "Accepted", "Rejected"])
    ).scalar() or 0
    estimates_accepted = db.query(func.count(SoftwareEstimate.id)).filter(
        SoftwareEstimate.tenant_id == tid, SoftwareEstimate.status == "Accepted"
    ).scalar() or 0
    contracts_signed = db.query(func.count(SoftwareContract.id)).filter(
        SoftwareContract.tenant_id == tid, SoftwareContract.status == "Signed"
    ).scalar() or 0
    active_projects = db.query(func.count(SoftwareProject.id)).filter(
        SoftwareProject.tenant_id == tid, SoftwareProject.status.in_(["Planning", "In Progress", "Active"])
    ).scalar() or 0
    completed_projects = db.query(func.count(SoftwareProject.id)).filter(
        SoftwareProject.tenant_id == tid, SoftwareProject.status == "Completed"
    ).scalar() or 0
    delayed_projects = db.query(func.count(SoftwareProject.id)).filter(
        SoftwareProject.tenant_id == tid,
        SoftwareProject.status != "Completed",
        SoftwareProject.target_end_date < today,
    ).scalar() or 0

    inv_q = db.query(func.coalesce(func.sum(SoftwareInvoice.total_amount), 0)).filter(
        SoftwareInvoice.tenant_id == tid, SoftwareInvoice.status != "Cancelled"
    )
    if date_from:
        inv_q = inv_q.filter(SoftwareInvoice.issue_date >= date_from)
    if date_to:
        inv_q = inv_q.filter(SoftwareInvoice.issue_date <= date_to)
    total_invoiced = _f(inv_q.scalar())

    revenue_received = _f(
        db.query(func.coalesce(func.sum(SoftwareInvoicePayment.amount), 0))
        .filter(SoftwareInvoicePayment.tenant_id == tid, SoftwareInvoicePayment.status != "Reversed")
        .scalar()
    )
    approved_expenses = _f(
        db.query(func.coalesce(func.sum(SoftwareProjectExpense.amount), 0))
        .filter(SoftwareProjectExpense.tenant_id == tid, SoftwareProjectExpense.approval_status == "Approved")
        .scalar()
    )
    amc_renewals_due = db.query(func.count(SoftwareAMC.id)).filter(
        SoftwareAMC.tenant_id == tid,
        SoftwareAMC.status.in_(["Active", "Renewal Due"]),
        SoftwareAMC.end_date <= today + timedelta(days=30),
    ).scalar() or 0
    sla_breaches = db.query(func.count(SupportTicket.id)).filter(
        SupportTicket.tenant_id == tid, SupportTicket.sla_breached.is_(True)
    ).scalar() or 0

    return {
        "total_software_leads": leads_total,
        "qualified_opportunities": qualified_opps,
        "estimates_sent": estimates_sent,
        "estimates_accepted": estimates_accepted,
        "contracts_signed": contracts_signed,
        "active_projects": active_projects,
        "completed_projects": completed_projects,
        "delayed_projects": delayed_projects,
        "total_invoiced": total_invoiced,
        "revenue_received": revenue_received,
        "outstanding_payments": max(0.0, round(total_invoiced - revenue_received, 2)),
        "approved_project_expenses": approved_expenses,
        "net_margin_excl_unconfigured_labor": round(revenue_received - approved_expenses, 2),
        "amc_renewals_due_30d": amc_renewals_due,
        "support_sla_breaches": sla_breaches,
    }


@router.get("/sales", dependencies=[Depends(require_permission("software_estimate.view"))])
def sales_dashboard(
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tid = _tenant_id(current_user)
    req_by_status = dict(
        db.query(SoftwareRequirement.approval_status, func.count(SoftwareRequirement.id))
        .filter(SoftwareRequirement.tenant_id == tid)
        .group_by(SoftwareRequirement.approval_status)
        .all()
    )
    est_by_status = dict(
        db.query(SoftwareEstimate.status, func.count(SoftwareEstimate.id))
        .filter(SoftwareEstimate.tenant_id == tid)
        .group_by(SoftwareEstimate.status)
        .all()
    )
    contracts_signed = db.query(func.count(SoftwareContract.id)).filter(
        SoftwareContract.tenant_id == tid, SoftwareContract.status == "Signed"
    ).scalar() or 0
    pipeline_value = _f(
        db.query(func.coalesce(func.sum(Deal.amount), 0))
        .filter(Deal.tenant_id == tid, Deal.stage != "Closed Lost")
        .scalar()
    )
    lost_reasons = [
        {"reason": r or "Unspecified", "count": c}
        for r, c in db.query(Deal.lost_reason, func.count(Deal.id))
        .filter(Deal.tenant_id == tid, Deal.stage == "Closed Lost")
        .group_by(Deal.lost_reason)
        .all()
    ]
    return {
        "total_leads": db.query(func.count(Lead.id)).filter(Lead.tenant_id == tid).scalar() or 0,
        "total_opportunities": db.query(func.count(Deal.id)).filter(Deal.tenant_id == tid).scalar() or 0,
        "requirements_by_status": req_by_status,
        "estimates_by_status": est_by_status,
        "contracts_signed": contracts_signed,
        "sales_pipeline_value": pipeline_value,
        "lost_opportunities_by_reason": lost_reasons,
    }


@router.get("/project-manager", dependencies=[Depends(require_permission("software_project.view"))])
def project_manager_dashboard(
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tid = _tenant_id(current_user)
    today = date.today()
    return {
        "active_projects": db.query(func.count(SoftwareProject.id)).filter(
            SoftwareProject.tenant_id == tid, SoftwareProject.status != "Completed"
        ).scalar() or 0,
        "phases_by_status": dict(
            db.query(SoftwareProjectPhase.status, func.count(SoftwareProjectPhase.id))
            .filter(SoftwareProjectPhase.tenant_id == tid)
            .group_by(SoftwareProjectPhase.status)
            .all()
        ),
        "pending_tasks": db.query(func.count(SoftwareProjectTask.id)).filter(
            SoftwareProjectTask.tenant_id == tid, SoftwareProjectTask.status.in_(["Todo", "In Progress", "Blocked", "In Review"])
        ).scalar() or 0,
        "delayed_tasks": db.query(func.count(SoftwareProjectTask.id)).filter(
            SoftwareProjectTask.tenant_id == tid,
            SoftwareProjectTask.status.notin_(["Completed", "Cancelled"]),
            SoftwareProjectTask.due_date < today,
        ).scalar() or 0,
        "upcoming_milestones_14d": db.query(func.count(SoftwareTechnicalMilestone.id)).filter(
            SoftwareTechnicalMilestone.tenant_id == tid,
            SoftwareTechnicalMilestone.status.notin_(["Completed", "Approved"]),
            SoftwareTechnicalMilestone.due_date >= today,
            SoftwareTechnicalMilestone.due_date <= today + timedelta(days=14),
        ).scalar() or 0,
        "change_requests_by_status": dict(
            db.query(SoftwareChangeRequest.status, func.count(SoftwareChangeRequest.id))
            .filter(SoftwareChangeRequest.tenant_id == tid)
            .group_by(SoftwareChangeRequest.status)
            .all()
        ),
        "pending_customer_approvals": (
            (db.query(func.count(SoftwareChangeRequest.id)).filter(
                SoftwareChangeRequest.tenant_id == tid, SoftwareChangeRequest.status == "Awaiting Customer Approval"
            ).scalar() or 0)
            + (db.query(func.count(SoftwareTechnicalMilestone.id)).filter(
                SoftwareTechnicalMilestone.tenant_id == tid, SoftwareTechnicalMilestone.status == "Awaiting Approval"
            ).scalar() or 0)
        ),
    }


@router.get("/finance", dependencies=[Depends(require_permission("software_invoice.view"))])
def finance_dashboard(
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tid = _tenant_id(current_user)
    today = date.today()
    inv_by_status = dict(
        db.query(SoftwareInvoice.status, func.count(SoftwareInvoice.id))
        .filter(SoftwareInvoice.tenant_id == tid)
        .group_by(SoftwareInvoice.status)
        .all()
    )
    overdue_invoices = db.query(func.count(SoftwareInvoice.id)).filter(
        SoftwareInvoice.tenant_id == tid,
        SoftwareInvoice.status.notin_(["Paid", "Cancelled"]),
        SoftwareInvoice.due_date < today,
    ).scalar() or 0
    total_invoiced = _f(
        db.query(func.coalesce(func.sum(SoftwareInvoice.total_amount), 0))
        .filter(SoftwareInvoice.tenant_id == tid, SoftwareInvoice.status != "Cancelled")
        .scalar()
    )
    total_received = _f(
        db.query(func.coalesce(func.sum(SoftwareInvoicePayment.amount), 0))
        .filter(SoftwareInvoicePayment.tenant_id == tid, SoftwareInvoicePayment.status != "Reversed")
        .scalar()
    )
    total_credit_notes = _f(
        db.query(func.coalesce(func.sum(SoftwareCreditNote.amount), 0))
        .filter(SoftwareCreditNote.tenant_id == tid)
        .scalar()
    )
    total_expenses = _f(
        db.query(func.coalesce(func.sum(SoftwareProjectExpense.amount), 0))
        .filter(SoftwareProjectExpense.tenant_id == tid, SoftwareProjectExpense.approval_status == "Approved")
        .scalar()
    )
    return {
        "invoices_by_status": inv_by_status,
        "overdue_invoices": overdue_invoices,
        "total_invoiced": total_invoiced,
        "total_received": total_received,
        "total_credit_notes": total_credit_notes,
        "outstanding_balance": max(0.0, round(total_invoiced - total_credit_notes - total_received, 2)),
        "approved_expenses": total_expenses,
    }


@router.get("/support", dependencies=[Depends(require_permission("support_ticket.view"))])
def support_dashboard(
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tid = _tenant_id(current_user)
    now = datetime.now(timezone.utc)
    open_statuses = ["Open", "In Progress", "Pending"]
    return {
        "open_tickets": db.query(func.count(SupportTicket.id)).filter(
            SupportTicket.tenant_id == tid, SupportTicket.status.in_(open_statuses)
        ).scalar() or 0,
        "high_priority_tickets": db.query(func.count(SupportTicket.id)).filter(
            SupportTicket.tenant_id == tid,
            SupportTicket.status.in_(open_statuses),
            SupportTicket.priority.in_(["High", "Urgent"]),
        ).scalar() or 0,
        "sla_approaching_4h": db.query(func.count(SupportTicket.id)).filter(
            SupportTicket.tenant_id == tid,
            SupportTicket.status.in_(open_statuses),
            SupportTicket.sla_breached.is_(False),
            SupportTicket.resolution_due_at.isnot(None),
            SupportTicket.resolution_due_at <= now + timedelta(hours=4),
        ).scalar() or 0,
        "sla_breaches": db.query(func.count(SupportTicket.id)).filter(
            SupportTicket.tenant_id == tid, SupportTicket.sla_breached.is_(True)
        ).scalar() or 0,
        "warranty_cases": db.query(func.count(SupportTicket.id)).filter(
            SupportTicket.tenant_id == tid, SupportTicket.warranty_id.isnot(None)
        ).scalar() or 0,
        "amc_cases": db.query(func.count(SupportTicket.id)).filter(
            SupportTicket.tenant_id == tid, SupportTicket.amc_id.isnot(None)
        ).scalar() or 0,
    }
