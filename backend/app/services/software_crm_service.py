
from collections import deque
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.software_contract import SoftwareContract
from app.models.software_crm_lifecycle import (
    SoftwareChangeRequest,
    SoftwareContractVersion,
    SoftwareProjectExpense,
    SoftwareProjectHandover,
    SoftwareProjectPhase,
    SoftwareProjectTask,
    SoftwareProjectTaskDependency,
    SoftwareRequirementRevision,
    SoftwareSLAPolicy,
    SoftwareTechnicalMilestone,
)
from app.models.software_invoice import (
    SoftwareCreditNote,
    SoftwareInvoice,
    SoftwareInvoicePayment,
)
from app.models.software_project import SoftwareProject
from app.models.software_requirement import SoftwareRequirement
from app.models.software_time_entry import SoftwareTimeEntry
from app.models.support_ticket import SupportTicket

ZERO = Decimal("0.00")


def _money(val: Decimal | int | float | None) -> Decimal:
    if val is None:
        return ZERO
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# =============================================================================
# PHASE 1 — REQUIREMENT SNAPSHOTS & REVISION DIFFS
# =============================================================================

TRACKED_REQUIREMENT_FIELDS = (
    "title",
    "description",
    "software_type",
    "platforms",
    "integrations",
    "min_budget",
    "max_budget",
    "currency",
    "target_date",
    "priority",
    "status",
    "approval_status",
    "assigned_to",
    "customer_visible_notes",
)


def _serialize_val(val):
    if val is None:
        return None
    if isinstance(val, (UUID, Decimal, date, datetime)):
        return str(val)
    return val


def build_requirement_snapshot(req: SoftwareRequirement) -> dict:
    return {field: _serialize_val(getattr(req, field, None)) for field in TRACKED_REQUIREMENT_FIELDS}


def compute_revision_diff(old_snapshot: dict, new_snapshot: dict) -> dict:
    diff: dict[str, dict] = {}
    all_keys = sorted(set(old_snapshot.keys()) | set(new_snapshot.keys()))
    for k in all_keys:
        if old_snapshot.get(k) != new_snapshot.get(k):
            diff[k] = {"old": old_snapshot.get(k), "new": new_snapshot.get(k)}
    return diff


def record_requirement_revision(
    db: Session,
    req: SoftwareRequirement,
    actor_user_id: UUID | None,
    previous_snapshot: dict | None = None,
    change_summary: str | None = None,
) -> SoftwareRequirementRevision:
    new_snap = build_requirement_snapshot(req)
    diff = compute_revision_diff(previous_snapshot, new_snap) if previous_snapshot is not None else None
    rev = SoftwareRequirementRevision(
        tenant_id=req.tenant_id,
        requirement_id=req.id,
        revision_number=req.current_revision,
        snapshot=new_snap,
        changes_diff=diff,
        change_summary=change_summary,
        internal_notes=req.internal_notes,
        customer_visible_notes=req.customer_visible_notes,
        status_at_revision=req.approval_status or req.status or "Draft",
        created_by=actor_user_id,
    )
    db.add(rev)
    db.flush()
    return rev


# =============================================================================
# PHASE 2 — TASK DEPENDENCY CYCLE CHECK & PROJECT PROGRESS/HEALTH
# =============================================================================


def validate_no_dependency_cycle(
    db: Session,
    tenant_id: UUID,
    task_id: UUID,
    depends_on_task_id: UUID,
) -> None:
    """Reject self-dependency or transitive cycles (A -> B -> ... -> A) with HTTP 400."""
    if task_id == depends_on_task_id:
        raise HTTPException(status_code=400, detail="A task cannot depend on itself.")

    # Walk upstream from depends_on_task_id; if we reach task_id, adding this edge creates a cycle.
    visited: set[UUID] = set()
    queue: deque[UUID] = deque([depends_on_task_id])
    while queue:
        cur = queue.popleft()
        if cur == task_id:
            raise HTTPException(status_code=400, detail="Circular task dependency detected.")
        if cur in visited:
            continue
        visited.add(cur)
        parents = (
            db.query(SoftwareProjectTaskDependency.depends_on_task_id)
            .filter(
                SoftwareProjectTaskDependency.tenant_id == tenant_id,
                SoftwareProjectTaskDependency.task_id == cur,
            )
            .all()
        )
        for (parent_id,) in parents:
            if parent_id not in visited:
                queue.append(parent_id)


def compute_project_progress_and_health(
    db: Session,
    tenant_id: UUID,
    project: SoftwareProject,
    today: date | None = None,
) -> dict:
    """Deterministic delivery progress & health calculation (independent of payment status)."""
    today = today or date.today()

    phases = (
        db.query(SoftwareProjectPhase)
        .filter(SoftwareProjectPhase.tenant_id == tenant_id, SoftwareProjectPhase.project_id == project.id)
        .order_by(SoftwareProjectPhase.sequence.asc())
        .all()
    )
    milestones = (
        db.query(SoftwareTechnicalMilestone)
        .filter(SoftwareTechnicalMilestone.tenant_id == tenant_id, SoftwareTechnicalMilestone.project_id == project.id)
        .order_by(SoftwareTechnicalMilestone.sequence.asc())
        .all()
    )
    tasks = (
        db.query(SoftwareProjectTask)
        .filter(
            SoftwareProjectTask.tenant_id == tenant_id,
            SoftwareProjectTask.project_id == project.id,
            SoftwareProjectTask.status != "Cancelled",
        )
        .all()
    )
    handover = (
        db.query(SoftwareProjectHandover)
        .filter(SoftwareProjectHandover.tenant_id == tenant_id, SoftwareProjectHandover.project_id == project.id)
        .first()
    )

    total_tasks = len(tasks)
    completed_tasks = sum(1 for t in tasks if t.status == "Completed")
    delayed_tasks = [t for t in tasks if t.status != "Completed" and t.due_date and t.due_date < today]
    task_pct = (completed_tasks / total_tasks * 100.0) if total_tasks > 0 else None

    total_milestones = len(milestones)
    completed_milestones = sum(1 for m in milestones if m.status in ("Completed", "Approved"))
    overdue_milestones = [
        m for m in milestones if m.status not in ("Completed", "Approved") and m.due_date and m.due_date < today
    ]
    upcoming_milestones = [
        m for m in milestones if m.status not in ("Completed", "Approved") and m.due_date and today <= m.due_date <= today + timedelta(days=14)
    ]
    milestone_pct = (completed_milestones / total_milestones * 100.0) if total_milestones > 0 else None

    # Phase progress: derive from phase tasks if present, else stored progress_percent
    phase_summaries = []
    phase_pcts = []
    for ph in phases:
        ph_tasks = [t for t in tasks if t.phase_id == ph.id]
        if ph_tasks:
            ph_done = sum(1 for t in ph_tasks if t.status == "Completed")
            eff_pct = round(ph_done / len(ph_tasks) * 100.0, 2)
        else:
            eff_pct = 100.0 if ph.status == "Completed" else float(ph.progress_percent or 0)
        phase_pcts.append(eff_pct)
        phase_summaries.append({
            "phase_id": str(ph.id),
            "sequence": ph.sequence,
            "name": ph.name,
            "status": ph.status,
            "progress_percent": eff_pct,
            "planned_start_date": ph.planned_start_date.isoformat() if ph.planned_start_date else None,
            "planned_end_date": ph.planned_end_date.isoformat() if ph.planned_end_date else None,
            "actual_start_date": ph.actual_start_date.isoformat() if ph.actual_start_date else None,
            "actual_completion_date": ph.actual_completion_date.isoformat() if ph.actual_completion_date else None,
        })
    phase_avg_pct = (sum(phase_pcts) / len(phase_pcts)) if phase_pcts else None

    # Weighted composite (50% tasks, 30% technical milestones, 20% phases), re-normalized over available components
    weighted_parts = []
    if task_pct is not None:
        weighted_parts.append((0.50, task_pct))
    if milestone_pct is not None:
        weighted_parts.append((0.30, milestone_pct))
    if phase_avg_pct is not None:
        weighted_parts.append((0.20, phase_avg_pct))

    if weighted_parts:
        w_sum = sum(w for w, _ in weighted_parts)
        overall_progress = round(sum(w * v for w, v in weighted_parts) / w_sum, 2)
    else:
        overall_progress = 100.0 if project.status == "Completed" else 0.0

    # Health determination (strictly delivery-based, never payment-based)
    if project.status == "Completed" or (handover and handover.status == "Completed"):
        health = "Completed"
    elif (
        (project.target_end_date and project.target_end_date < today)
        or len(overdue_milestones) > 0
        or len(delayed_tasks) >= 2
    ):
        health = "Delayed"
    elif len(delayed_tasks) == 1 or any(ph.status in ("Delayed", "On Hold") for ph in phases):
        health = "At Risk"
    else:
        health = "On Track"

    return {
        "project_id": str(project.id),
        "project_status": project.status,
        "overall_progress_percent": overall_progress,
        "health": health,
        "calculation_rule": "Weighted delivery composite: 50% non-cancelled tasks + 30% technical milestones + 20% phases (re-normalized over populated components; independent of payment milestones).",
        "tasks": {
            "total": total_tasks,
            "completed": completed_tasks,
            "delayed_count": len(delayed_tasks),
            "completion_percent": round(task_pct, 2) if task_pct is not None else 0.0,
        },
        "milestones": {
            "total": total_milestones,
            "completed": completed_milestones,
            "overdue_count": len(overdue_milestones),
            "upcoming_14d_count": len(upcoming_milestones),
            "completion_percent": round(milestone_pct, 2) if milestone_pct is not None else 0.0,
        },
        "phases": phase_summaries,
        "dates": {
            "planned_start_date": project.start_date.isoformat() if project.start_date else None,
            "planned_end_date": project.target_end_date.isoformat() if project.target_end_date else None,
            "actual_end_date": project.actual_end_date.isoformat() if project.actual_end_date else None,
        },
        "handover_status": handover.status if handover else None,
    }


# =============================================================================
# PHASE 5 — PROJECT FINANCIALS & PROFITABILITY
# =============================================================================


def compute_project_financial_summary(
    db: Session,
    tenant_id: UUID,
    project: SoftwareProject,
) -> dict:
    """Compute tenant- and project-scoped financial metrics strictly from approved records.

    - Never accepts arbitrary client-supplied cost rates.
    - Separates approved billable, approved non-billable, pending (Unreviewed), and rejected hours.
    - Separates customer-billable revenue from internal project cost.
    - Marks internal employee cost and actual profit as unavailable when no reliable cost rate exists.
    """
    from app.services.project_work import project_activity_ids

    contract = (
        db.query(SoftwareContract)
        .filter(SoftwareContract.id == project.software_contract_id, SoftwareContract.tenant_id == tenant_id)
        .first()
        if project.software_contract_id
        else None
    )
    base_contract_value = _money(contract.contract_value if contract else project.budget)

    approved_cr_value = _money(
        db.query(func.coalesce(func.sum(SoftwareChangeRequest.additional_cost), 0))
        .filter(
            SoftwareChangeRequest.tenant_id == tenant_id,
            SoftwareChangeRequest.project_id == project.id,
            SoftwareChangeRequest.status.in_(["Approved", "In Progress", "Completed"]),
        )
        .scalar()
    )

    total_invoiced = _money(
        db.query(func.coalesce(func.sum(SoftwareInvoice.total_amount), 0))
        .filter(
            SoftwareInvoice.tenant_id == tenant_id,
            SoftwareInvoice.project_id == project.id,
            ~SoftwareInvoice.status.in_(["Cancelled", "Void"]),
        )
        .scalar()
    )

    total_credit_notes = _money(
        db.query(func.coalesce(func.sum(SoftwareCreditNote.amount), 0))
        .join(SoftwareInvoice, SoftwareInvoice.id == SoftwareCreditNote.invoice_id)
        .filter(
            SoftwareCreditNote.tenant_id == tenant_id,
            SoftwareInvoice.tenant_id == tenant_id,
            SoftwareInvoice.project_id == project.id,
            ~SoftwareInvoice.status.in_(["Cancelled", "Void"]),
        )
        .scalar()
    )

    amount_received = _money(
        db.query(func.coalesce(func.sum(SoftwareInvoicePayment.amount), 0))
        .join(SoftwareInvoice, SoftwareInvoice.id == SoftwareInvoicePayment.invoice_id)
        .filter(
            SoftwareInvoicePayment.tenant_id == tenant_id,
            SoftwareInvoice.tenant_id == tenant_id,
            SoftwareInvoice.project_id == project.id,
            SoftwareInvoicePayment.status != "Reversed",
        )
        .scalar()
    )

    net_invoiced = max(ZERO, _money(total_invoiced - total_credit_notes))
    outstanding_amount = max(ZERO, _money(net_invoiced - amount_received))

    approved_expenses = _money(
        db.query(func.coalesce(func.sum(SoftwareProjectExpense.amount), 0))
        .filter(
            SoftwareProjectExpense.tenant_id == tenant_id,
            SoftwareProjectExpense.project_id == project.id,
            SoftwareProjectExpense.approval_status == "Approved",
        )
        .scalar()
    )
    pending_expenses = _money(
        db.query(func.coalesce(func.sum(SoftwareProjectExpense.amount), 0))
        .filter(
            SoftwareProjectExpense.tenant_id == tenant_id,
            SoftwareProjectExpense.project_id == project.id,
            SoftwareProjectExpense.approval_status == "Pending",
        )
        .scalar()
    )

    # Collect all valid project activity IDs from both ActivityLink (project + sprints) and SoftwareProjectTask
    linked_subq = project_activity_ids(db, tenant_id, project.id)
    linked_ids = {row[0] for row in db.query(linked_subq.c.activity_id).all() if row[0] is not None}
    task_act_ids = {
        row[0]
        for row in db.query(SoftwareProjectTask.activity_id)
        .filter(
            SoftwareProjectTask.tenant_id == tenant_id,
            SoftwareProjectTask.project_id == project.id,
            SoftwareProjectTask.activity_id.isnot(None),
        )
        .all()
    }
    all_activity_ids = list(linked_ids | task_act_ids)

    total_mins = 0
    approved_billable_mins = 0
    approved_non_billable_mins = 0
    pending_mins = 0
    rejected_mins = 0

    if all_activity_ids:
        rows = (
            db.query(
                SoftwareTimeEntry.billing_status,
                SoftwareTimeEntry.is_billable,
                func.coalesce(func.sum(SoftwareTimeEntry.duration_minutes), 0),
            )
            .filter(
                SoftwareTimeEntry.tenant_id == tenant_id,
                SoftwareTimeEntry.activity_id.in_(all_activity_ids),
                SoftwareTimeEntry.duration_minutes.isnot(None),
            )
            .group_by(SoftwareTimeEntry.billing_status, SoftwareTimeEntry.is_billable)
            .all()
        )
        for b_status, is_bill, mins in rows:
            m = int(mins or 0)
            total_mins += m
            if b_status in ("Approved", "Billed", "Invoiced"):
                if is_bill:
                    approved_billable_mins += m
                else:
                    approved_non_billable_mins += m
            elif b_status == "Rejected":
                rejected_mins += m
            else:
                # Default SoftwareTimeEntry.billing_status == "Unreviewed" (pending approval)
                pending_mins += m

    def _hrs(m: int) -> Decimal:
        return _money(Decimal(m) / Decimal("60"))

    total_logged_hours = _hrs(total_mins)
    approved_billable_hours = _hrs(approved_billable_mins)
    approved_non_billable_hours = _hrs(approved_non_billable_mins)
    approved_total_hours = _hrs(approved_billable_mins + approved_non_billable_mins)
    pending_approval_hours = _hrs(pending_mins)
    rejected_hours = _hrs(rejected_mins)

    # Customer-billable value (revenue) only when contract has an authoritative hourly_rate
    customer_billable_value = None
    if contract and contract.billing_type in ("Time & Material", "Hourly") and contract.hourly_rate is not None:
        customer_billable_value = _money(approved_billable_hours * _money(contract.hourly_rate))
    elif contract and contract.billing_type == "Monthly Retainer" and getattr(contract, "retainer_amount", None) is not None:
        base_ret = _money(contract.retainer_amount)
        inc_hrs = _money(contract.included_hours) if getattr(contract, "included_hours", None) is not None else Decimal("0.00")
        over_hrs = max(Decimal("0.00"), approved_billable_hours - inc_hrs)
        over_val = (
            _money(over_hrs * _money(contract.overage_hourly_rate))
            if over_hrs > 0 and getattr(contract, "overage_hourly_rate", None) is not None
            else Decimal("0.00")
        )
        customer_billable_value = _money(base_ret + over_val)

    total_revenue_scope = _money(base_contract_value + approved_cr_value)

    # Phase 4 (Employee Costing) is excluded: never invent employee cost rates or use client-supplied rates.
    return {
        "project_id": str(project.id),
        "currency": project.currency or (contract.currency if contract else "INR"),
        "contract_value": float(base_contract_value),
        "approved_change_request_value": float(approved_cr_value),
        "total_contracted_value": float(total_revenue_scope),
        "total_invoiced_amount": float(total_invoiced),
        "total_credit_notes": float(total_credit_notes),
        "net_invoiced_amount": float(net_invoiced),
        "amount_received": float(amount_received),
        "outstanding_amount": float(outstanding_amount),
        "time_tracking": {
            "total_logged_hours": float(total_logged_hours),
            "approved_hours": float(approved_total_hours),
            "approved_billable_hours": float(approved_billable_hours),
            "approved_non_billable_hours": float(approved_non_billable_hours),
            "pending_approval_hours": float(pending_approval_hours),
            "rejected_hours": float(rejected_hours),
        },
        "customer_billable_value": float(customer_billable_value) if customer_billable_value is not None else None,
        "approved_expenses": float(approved_expenses),
        "pending_expenses": float(pending_expenses),
        "estimated_project_cost": None,
        "actual_approved_non_labor_cost": float(approved_expenses),
        "employee_cost_status": "unavailable_no_cost_rate_configured",
        "internal_employee_cost": None,
        "profitability_status": "incomplete_missing_employee_cost_rates",
        "actual_profit": None,
    }


# =============================================================================
# PHASE 7 — CONTRACT SNAPSHOT & HASHING
# =============================================================================


def build_contract_snapshot(contract: SoftwareContract) -> dict:
    return {
        "contract_number": contract.contract_number,
        "title": contract.title,
        "currency": contract.currency,
        "billing_type": contract.billing_type,
        "hourly_rate": str(contract.hourly_rate) if contract.hourly_rate is not None else None,
        "retainer_amount": str(contract.retainer_amount) if getattr(contract, "retainer_amount", None) is not None else None,
        "included_hours": str(contract.included_hours) if getattr(contract, "included_hours", None) is not None else None,
        "overage_hourly_rate": str(contract.overage_hourly_rate) if getattr(contract, "overage_hourly_rate", None) is not None else None,
        "billing_cycle": getattr(contract, "billing_cycle", None),
        "unused_hours_policy": getattr(contract, "unused_hours_policy", None),
        "contract_value": str(contract.contract_value),
        "start_date": str(contract.start_date) if contract.start_date else None,
        "end_date": str(contract.end_date) if contract.end_date else None,
        "scope_of_work": contract.scope_of_work,
        "deliverables": contract.deliverables,
        "payment_terms": contract.payment_terms,
        "warranty_terms": getattr(contract, "warranty_terms", None),
        "ip_ownership_terms": getattr(contract, "ip_ownership_terms", None),
        "confidentiality_terms": getattr(contract, "confidentiality_terms", None),
        "support_maintenance_terms": getattr(contract, "support_maintenance_terms", None),
    }


def compute_snapshot_sha256(snapshot: dict) -> str:
    canonical = json.dumps(snapshot, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


# =============================================================================
# PHASE 8 — BUSINESS-HOURS SLA DEADLINE CALCULATOR
# =============================================================================


def add_business_minutes(
    start_dt: datetime,
    minutes_to_add: int,
    business_hours_start: int = 9,
    business_hours_end: int = 18,
    business_days: list[int] | None = None,
) -> datetime:
    """Add SLA minutes respecting business hours and business days (0=Mon..6=Sun)."""
    if start_dt.tzinfo is None:
        start_dt = start_dt.replace(tzinfo=timezone.utc)
    if minutes_to_add <= 0:
        return start_dt
    allowed_days = set(business_days if business_days is not None else [0, 1, 2, 3, 4])
    if not allowed_days or business_hours_end <= business_hours_start:
        return start_dt + timedelta(minutes=minutes_to_add)

    cur = start_dt
    remaining = minutes_to_add

    # Guard against infinite loops (max 365 days walk)
    for _ in range(365 * 2):
        if cur.weekday() not in allowed_days:
            cur = (cur + timedelta(days=1)).replace(hour=business_hours_start, minute=0, second=0, microsecond=0)
            continue
        day_start = cur.replace(hour=business_hours_start, minute=0, second=0, microsecond=0)
        if business_hours_end >= 24:
            day_end = (cur + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        else:
            day_end = cur.replace(hour=business_hours_end, minute=0, second=0, microsecond=0)
        if cur < day_start:
            cur = day_start
        if cur >= day_end:
            cur = (cur + timedelta(days=1)).replace(hour=business_hours_start, minute=0, second=0, microsecond=0)
            continue
        avail_mins = int((day_end - cur).total_seconds() // 60)
        if remaining <= avail_mins:
            return cur + timedelta(minutes=remaining)
        remaining -= avail_mins
        cur = (cur + timedelta(days=1)).replace(hour=business_hours_start, minute=0, second=0, microsecond=0)

    return start_dt + timedelta(minutes=minutes_to_add)


def apply_sla_policy_to_ticket(
    db: Session,
    ticket: SupportTicket,
    policy: SoftwareSLAPolicy | None = None,
    now: datetime | None = None,
) -> SupportTicket:
    now = now or utcnow()
    if policy is None:
        policy = (
            db.query(SoftwareSLAPolicy)
            .filter(
                SoftwareSLAPolicy.tenant_id == ticket.tenant_id,
                SoftwareSLAPolicy.priority == ticket.priority,
                SoftwareSLAPolicy.severity == ticket.severity,
                SoftwareSLAPolicy.is_active.is_(True),
            )
            .first()
        )
    if policy is None:
        return ticket
    ticket.sla_policy_id = policy.id
    ticket.first_response_due_at = add_business_minutes(
        now,
        policy.first_response_minutes,
        policy.business_hours_start,
        policy.business_hours_end,
        policy.business_days,
    )
    ticket.resolution_due_at = add_business_minutes(
        now,
        policy.resolution_minutes,
        policy.business_hours_start,
        policy.business_hours_end,
        policy.business_days,
    )
    return ticket


def validate_software_delivery_completion_readiness(
    db: Session,
    tenant_id: UUID,
    project_id: UUID,
) -> None:
    """Block project/handover completion (HTTP 409) if any phase, technical milestone, or non-cancelled task is open."""
    open_phases = (
        db.query(SoftwareProjectPhase.id)
        .filter(
            SoftwareProjectPhase.tenant_id == tenant_id,
            SoftwareProjectPhase.project_id == project_id,
            SoftwareProjectPhase.status != "Completed",
        )
        .count()
    )
    if open_phases > 0:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot complete project while {open_phases} phase(s) are not Completed.",
        )

    open_milestones = (
        db.query(SoftwareTechnicalMilestone.id)
        .filter(
            SoftwareTechnicalMilestone.tenant_id == tenant_id,
            SoftwareTechnicalMilestone.project_id == project_id,
            SoftwareTechnicalMilestone.status.notin_(["Completed", "Approved"]),
        )
        .count()
    )
    if open_milestones > 0:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot complete project while {open_milestones} technical milestone(s) are not Completed or Approved.",
        )

    open_tasks = (
        db.query(SoftwareProjectTask.id)
        .filter(
            SoftwareProjectTask.tenant_id == tenant_id,
            SoftwareProjectTask.project_id == project_id,
            SoftwareProjectTask.status.notin_(["Completed", "Cancelled"]),
        )
        .count()
    )
    if open_tasks > 0:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot complete project while {open_tasks} project task(s) remain open. Complete or cancel them first.",
        )


def validate_software_handover_payment_readiness(
    db: Session,
    tenant_id: UUID,
    proj: SoftwareProject,
) -> None:
    """Block handover completion (HTTP 409) until all contract/invoice payments are settled."""
    if not proj.software_contract_id:
        return
    contract = (
        db.query(SoftwareContract)
        .filter(
            SoftwareContract.id == proj.software_contract_id,
            SoftwareContract.tenant_id == tenant_id,
        )
        .first()
    )
    if not contract:
        return

    from app.models.software_invoice import SoftwareCreditNote, SoftwareInvoice, SoftwareInvoicePayment
    from app.models.software_time_entry import SoftwareTimeEntry
    from app.services.project_work import project_activity_ids

    invoices = (
        db.query(SoftwareInvoice)
        .filter(
            SoftwareInvoice.tenant_id == tenant_id,
            SoftwareInvoice.software_contract_id == contract.id,
            SoftwareInvoice.status.notin_(["Void", "Cancelled"]),
        )
        .all()
    )
    inv_ids = [inv.id for inv in invoices]
    paid_map: dict[UUID, Decimal] = {}
    credit_map: dict[UUID, Decimal] = {}
    if inv_ids:
        for inv_id, amt in (
            db.query(SoftwareInvoicePayment.invoice_id, func.coalesce(func.sum(SoftwareInvoicePayment.amount), 0))
            .filter(
                SoftwareInvoicePayment.tenant_id == tenant_id,
                SoftwareInvoicePayment.invoice_id.in_(inv_ids),
                SoftwareInvoicePayment.status == "Received",
            )
            .group_by(SoftwareInvoicePayment.invoice_id)
            .all()
        ):
            paid_map[inv_id] = Decimal(str(amt or 0))
        for inv_id, amt in (
            db.query(SoftwareCreditNote.invoice_id, func.coalesce(func.sum(SoftwareCreditNote.amount), 0))
            .filter(
                SoftwareCreditNote.tenant_id == tenant_id,
                SoftwareCreditNote.invoice_id.in_(inv_ids),
            )
            .group_by(SoftwareCreditNote.invoice_id)
            .all()
        ):
            credit_map[inv_id] = Decimal(str(amt or 0))

    unpaid_invoices: list[str] = []
    total_unpaid_invoiced = Decimal("0.00")
    total_settled = Decimal("0.00")
    for inv in invoices:
        settled = paid_map.get(inv.id, Decimal("0.00")) + credit_map.get(inv.id, Decimal("0.00"))
        total_settled += settled
        bal = max(Decimal(str(inv.total_amount)) - settled, Decimal("0.00")).quantize(Decimal("0.01"))
        if bal > Decimal("0.00"):
            unpaid_invoices.append(inv.invoice_number)
            total_unpaid_invoiced += bal

    currency = contract.currency or "INR"
    if contract.billing_type == "Fixed Price":
        approved_cr_value = (
            db.query(func.coalesce(func.sum(SoftwareChangeRequest.additional_cost), 0))
            .filter(
                SoftwareChangeRequest.tenant_id == tenant_id,
                SoftwareChangeRequest.project_id == proj.id,
                SoftwareChangeRequest.status.in_(["Approved", "Completed"]),
            )
            .scalar()
            or Decimal("0.00")
        )
        total_contracted = (Decimal(str(contract.contract_value or 0)) + Decimal(str(approved_cr_value))).quantize(Decimal("0.01"))
        remaining_balance = max(total_contracted - total_settled, Decimal("0.00")).quantize(Decimal("0.01"))
        if remaining_balance > Decimal("0.00") or unpaid_invoices:
            display_bal = max(remaining_balance, total_unpaid_invoiced)
            raise HTTPException(
                status_code=409,
                detail={
                    "message": f"All Fixed Price payments must be completed before handover. Remaining balance: {currency} {display_bal:,.2f}. Please make payment first.",
                    "code": "PAYMENT_REQUIRED",
                    "action": "MAKE_PAYMENT",
                    "billing_type": "Fixed Price",
                    "remaining_balance": float(display_bal),
                    "currency": currency,
                    "unpaid_invoices": unpaid_invoices,
                },
            )
    elif contract.billing_type in ("Time & Material", "Monthly Retainer"):
        if total_unpaid_invoiced > Decimal("0.00"):
            raise HTTPException(
                status_code=409,
                detail={
                    "message": f"All {contract.billing_type} invoices must be paid before handover ({', '.join(unpaid_invoices)}; remaining {currency} {total_unpaid_invoiced:,.2f}). Please make payment first.",
                    "code": "PAYMENT_REQUIRED",
                    "action": "MAKE_PAYMENT",
                    "billing_type": contract.billing_type,
                    "remaining_balance": float(total_unpaid_invoiced),
                    "currency": currency,
                    "unpaid_invoices": unpaid_invoices,
                },
            )
        task_ids = [
            tid
            for (tid,) in db.query(SoftwareProjectTask.id)
            .filter(SoftwareProjectTask.tenant_id == tenant_id, SoftwareProjectTask.project_id == proj.id)
            .all()
        ]
        act_ids = project_activity_ids(db, tenant_id, proj.id)
        if task_ids or act_ids:
            from sqlalchemy import or_
            filters = [
                SoftwareTimeEntry.tenant_id == tenant_id,
                SoftwareTimeEntry.is_billable.is_(True),
                SoftwareTimeEntry.billing_status == "Approved",
            ]
            link_conds = []
            if task_ids:
                link_conds.append(SoftwareTimeEntry.project_task_id.in_(task_ids))
            if act_ids:
                link_conds.append(SoftwareTimeEntry.activity_id.in_(act_ids))
            unbilled_count = db.query(SoftwareTimeEntry.id).filter(*filters, or_(*link_conds)).count()
            if unbilled_count > 0:
                raise HTTPException(
                    status_code=409,
                    detail={
                        "message": f"{unbilled_count} approved billable time entry/entries have not been invoiced and paid yet. Please invoice and settle payment before handover.",
                        "code": "UNBILLED_TIME_REQUIRED",
                        "action": "MAKE_PAYMENT",
                        "billing_type": contract.billing_type,
                        "unbilled_approved_entries": unbilled_count,
                    },
                )
