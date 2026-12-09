from uuid import UUID

from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, require_active_user
from app.core.permissions import require_permission
from app.models.lead import Lead
from app.models.deal import Deal
from app.models.activity import Activity
from app.models.pipeline import Pipeline, PipelineStage
from app.core.timeutils import utcnow_naive

router = APIRouter(
    prefix="/api/v1/reports",
    tags=["Reports"],
)

WON_STAGES = {"won", "closed won", "closed_won", "closed-won"}
LOST_STAGES = {"lost", "closed lost", "closed_lost", "closed-lost"}
COMPLETED_STATUSES = {"completed", "complete", "done"}
INACTIVE_TASK_STATUSES = COMPLETED_STATUSES | {"cancelled", "canceled"}


def apply_date_filter(query, model, start_date, end_date):
    if start_date:
        query = query.filter(
            model.created_at >= datetime.combine(start_date, time.min)
        )
    if end_date:
        query = query.filter(
            model.created_at < datetime.combine(
                end_date + timedelta(days=1), time.min
            )
        )
    return query


@router.get("/summary")
def get_reports_summary(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=400,
            detail="start_date must be before or equal to end_date",
        )

    tenant_id = UUID(str(current_user["tenant_id"]))
    now = utcnow_naive()

    leads = apply_date_filter(
        db.query(Lead).filter(Lead.tenant_id == tenant_id),
        Lead,
        start_date,
        end_date,
    )

    
    deals = apply_date_filter(
        db.query(Deal)
        .outerjoin(
            Pipeline,
            (Pipeline.id == Deal.pipeline_id)
            & (Pipeline.tenant_id == tenant_id),
        )
        .outerjoin(
            PipelineStage,
            (PipelineStage.id == Deal.pipeline_stage_id)
            & (PipelineStage.pipeline_id == Pipeline.id),
        )
        .filter(Deal.tenant_id == tenant_id),
        Deal,
        start_date,
        end_date,
    )

    tasks = apply_date_filter(
        db.query(Activity).filter(
            Activity.tenant_id == tenant_id,
            func.lower(Activity.activity_type) == "task",
        ),
        Activity,
        start_date,
        end_date,
    )

    normalized_stage = func.lower(func.trim(Deal.stage))

    won_condition = or_(
        normalized_stage.in_(WON_STAGES),
        (Pipeline.id.isnot(None) & PipelineStage.is_closed_won.is_(True)),
    )

    lost_condition = or_(
        normalized_stage.in_(LOST_STAGES),
        (Pipeline.id.isnot(None) & PipelineStage.is_closed_lost.is_(True)),
    )

    total_leads = leads.count()
    qualified_leads = leads.filter(
        func.lower(func.trim(Lead.status)) == "qualified"
    ).count()

    total_deals = deals.count()
    won_deals = deals.filter(won_condition).count()
    lost_deals = deals.filter(lost_condition).count()
    open_deals = deals.filter(
        ~won_condition,
        ~lost_condition,
    ).count()

    won_revenue = (
        deals.filter(won_condition)
        .with_entities(func.coalesce(func.sum(Deal.amount), 0))
        .scalar()
    )

    lead_status_rows = (
        leads.with_entities(Lead.status, func.count(Lead.id))
        .group_by(Lead.status)
        .all()
    )

    stage_label = func.coalesce(
        func.nullif(
            func.trim(
                func.coalesce(
                    PipelineStage.name,
                    "",
                )
            ),
            "",
        ),
        Deal.stage,
    )

    pipeline_label = func.coalesce(
        Pipeline.name,
        "Unassigned pipeline",
    )

    pipeline_rows = (
        deals.with_entities(
            pipeline_label.label("pipeline_name"),
            stage_label.label("stage_name"),
            func.count(Deal.id).label("count"),
        )
        .group_by(pipeline_label, stage_label)
        .order_by(pipeline_label, stage_label)
        .all()
    )

    task_total = tasks.count()

    completed_tasks = tasks.filter(
        func.lower(func.trim(Activity.status)).in_(COMPLETED_STATUSES)
    ).count()

    pending_tasks = tasks.filter(
        ~func.lower(func.trim(Activity.status)).in_(INACTIVE_TASK_STATUSES)
    ).count()

    overdue_tasks = tasks.filter(
        Activity.due_date.isnot(None),
        Activity.due_date < now,
        ~func.lower(func.trim(Activity.status)).in_(INACTIVE_TASK_STATUSES),
    ).count()

    task_status_rows = (
        tasks.with_entities(Activity.status, func.count(Activity.id))
        .group_by(Activity.status)
        .all()
    )

    return {
        "filters": {
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
        },
        "sales": {
            "total_deals": total_deals,
            "won_deals": won_deals,
            "lost_deals": lost_deals,
            "open_deals": open_deals,
            "won_revenue": float(won_revenue or 0),
        },
        "leads": {
            "total_leads": total_leads,
            "qualified_leads": qualified_leads,
            "conversion_rate": round(
                qualified_leads / total_leads * 100, 2
            ) if total_leads else 0,
            "status_breakdown": [
                {"status": status or "Unspecified", "count": count}
                for status, count in lead_status_rows
            ],
        },
        "pipeline": [
            {
                "pipeline_name": pipeline_name,
                "stage_name": stage_name or "Unspecified",
                "count": count,
            }
            for pipeline_name, stage_name, count in pipeline_rows
        ],
        "tasks": {
            "total_tasks": task_total,
            "pending_tasks": pending_tasks,
            "completed_tasks": completed_tasks,
            "overdue_tasks": overdue_tasks,
            "status_breakdown": [
                {"status": status or "Unspecified", "count": count}
                for status, count in task_status_rows
            ],
        },
    }


@router.get("/software/pipeline", dependencies=[Depends(require_permission("software_estimate.view"))])
def get_software_pipeline_report(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    from uuid import UUID
    from app.core.industry_modules import classify_industry
    from app.models.tenant import Tenant
    from app.models.software_requirement import SoftwareRequirement
    from app.models.software_estimate import SoftwareEstimate
    from app.models.software_contract import SoftwareContract

    tenant_id = UUID(str(current_user["tenant_id"]))
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if tenant and "software" not in classify_industry(tenant.industry or ""):
        raise HTTPException(status_code=403, detail="Software reports are only available for Software Services tenants")

    req_rows = db.query(SoftwareRequirement.status, func.count(SoftwareRequirement.id)).filter(SoftwareRequirement.tenant_id == tenant_id).group_by(SoftwareRequirement.status).all()
    est_rows = db.query(SoftwareEstimate.status, func.count(SoftwareEstimate.id), func.coalesce(func.sum(SoftwareEstimate.total_amount), 0)).filter(SoftwareEstimate.tenant_id == tenant_id).group_by(SoftwareEstimate.status).all()
    con_rows = db.query(SoftwareContract.status, func.count(SoftwareContract.id), func.coalesce(func.sum(SoftwareContract.contract_value), 0)).filter(SoftwareContract.tenant_id == tenant_id).group_by(SoftwareContract.status).all()
    return {
        "requirements": [{"status": s, "count": c} for s, c in req_rows],
        "estimates": [{"status": s, "count": c, "total_amount": float(v or 0)} for s, c, v in est_rows],
        "contracts": [{"status": s, "count": c, "contract_value": float(v or 0)} for s, c, v in con_rows],
    }


@router.get("/software/estimates-conversion", dependencies=[Depends(require_permission("software_estimate.view"))])
def get_software_estimates_conversion_report(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    from uuid import UUID
    from app.models.software_estimate import SoftwareEstimate

    tenant_id = UUID(str(current_user["tenant_id"]))
    rows = db.query(SoftwareEstimate).filter(SoftwareEstimate.tenant_id == tenant_id).all()
    total = len(rows)
    accepted = [r for r in rows if r.status == "Accepted"]
    rejected = [r for r in rows if r.status == "Rejected"]
    expired = [r for r in rows if r.status == "Expired"]
    sent = [r for r in rows if r.status == "Sent"]
    decided = len(accepted) + len(rejected) + len(expired)
    return {
        "total_estimates": total,
        "sent": len(sent),
        "accepted": len(accepted),
        "rejected": len(rejected),
        "expired": len(expired),
        "conversion_rate_pct": round((len(accepted) / decided * 100), 2) if decided else 0.0,
        "accepted_value": float(sum((r.total_amount or 0) for r in accepted)),
    }


@router.get("/software/contract-value", dependencies=[Depends(require_permission("software_contract.view"))])
def get_software_contract_value_report(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    from uuid import UUID
    from app.models.software_contract import SoftwareContract

    tenant_id = UUID(str(current_user["tenant_id"]))
    rows = db.query(SoftwareContract).filter(SoftwareContract.tenant_id == tenant_id).all()
    signed = [r for r in rows if r.status in ("Signed", "Active", "Completed")]
    by_billing = {}
    for r in signed:
        bt = r.billing_type or "Unspecified"
        by_billing[bt] = by_billing.get(bt, 0.0) + float(r.contract_value or 0)
    return {
        "total_contracts": len(rows),
        "signed_contracts": len(signed),
        "total_signed_value": float(sum((r.contract_value or 0) for r in signed)),
        "by_billing_type": by_billing,
    }


@router.get("/software/project-profitability", dependencies=[Depends(require_permission("software_project.view"))])
def get_software_project_profitability_report(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    from uuid import UUID
    from app.models.software_project import SoftwareProject
    from app.models.software_invoice import SoftwareInvoice
    from app.models.software_time_entry import SoftwareTimeEntry

    tenant_id = UUID(str(current_user["tenant_id"]))
    projects = db.query(SoftwareProject).filter(SoftwareProject.tenant_id == tenant_id).all()
    items = []
    for p in projects:
        billed = db.query(func.coalesce(func.sum(SoftwareInvoice.total_amount), 0)).filter(
            SoftwareInvoice.tenant_id == tenant_id,
            SoftwareInvoice.project_id == p.id,
            SoftwareInvoice.status != "Void",
        ).scalar() or 0
        hours = db.query(func.coalesce(func.sum(SoftwareTimeEntry.hours), 0)).filter(
            SoftwareTimeEntry.tenant_id == tenant_id,
            SoftwareTimeEntry.project_id == p.id,
        ).scalar() or 0
        budget = float(p.budget or 0)
        billed_f = float(billed)
        items.append({
            "project_id": str(p.id),
            "project_number": p.project_number,
            "name": p.name,
            "status": p.status,
            "budget": budget,
            "billed_amount": billed_f,
            "logged_hours": float(hours),
            "budget_variance": round(billed_f - budget, 2),
        })
    return {"projects": items}


@router.get("/software/invoice-ageing", dependencies=[Depends(require_permission("software_invoice.view"))])
def get_software_invoice_ageing_report(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    from uuid import UUID
    from datetime import timezone
    from app.models.software_invoice import SoftwareInvoice, SoftwareInvoicePayment, SoftwareCreditNote

    tenant_id = UUID(str(current_user["tenant_id"]))
    today = datetime.now(timezone.utc).date()
    invoices = db.query(SoftwareInvoice).filter(
        SoftwareInvoice.tenant_id == tenant_id,
        SoftwareInvoice.status.in_(["Sent", "Partially Paid", "Overdue"]),
    ).all()
    buckets = {"current": 0.0, "1_30_days": 0.0, "31_60_days": 0.0, "61_90_days": 0.0, "over_90_days": 0.0}
    for inv in invoices:
        paid = sum((float(p.amount or 0) for p in (inv.payments or []) if p.status == "Received"))
        credited = sum((float(c.amount or 0) for c in (inv.credit_notes or [])))
        bal = max(0.0, float(inv.total_amount or 0) - paid - credited)
        if bal <= 0:
            continue
        days = (today - inv.due_date).days if inv.due_date else 0
        if days <= 0:
            buckets["current"] += bal
        elif days <= 30:
            buckets["1_30_days"] += bal
        elif days <= 60:
            buckets["31_60_days"] += bal
        elif days <= 90:
            buckets["61_90_days"] += bal
        else:
            buckets["over_90_days"] += bal
    return {"as_of": today.isoformat(), "buckets": {k: round(v, 2) for k, v in buckets.items()}}
