import math
from datetime import date, datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.industry_modules import require_enabled_module
from app.core.permissions import require_permission
from app.database.connection import SessionLocal
from app.models.activity import Activity
from app.models.activity_link import ActivityLink
from app.models.software_sprint import SoftwareSprint
from app.models.software_crm_lifecycle import SoftwareProjectTask
from app.models.software_time_entry import SoftwareTimeEntry
from app.schemas.software_time_entry import (
    ManualTimeEntryCreate,
    SoftwareTimeEntryResponse,
    SoftwareTimeEntryUpdate,
    TimerStartRequest,
)
from app.services.audit_service import log_audit
from app.core.timeutils import utcnow_naive


router = APIRouter(
    prefix="/api/v1/software-time-entries",
    tags=["Software Time Tracking"],
    dependencies=[Depends(require_enabled_module("software_time_entries"))],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_activity_or_404(db: Session, tenant_id: UUID, activity_id: UUID) -> Activity:
    activity = db.query(Activity).filter(
        Activity.id == activity_id,
        Activity.tenant_id == tenant_id,
        Activity.activity_type == "Task",
    ).first()
    if not activity:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found for this tenant",
        )
    return activity


def get_time_entry_or_404(
    db: Session, tenant_id: UUID, entry_id: UUID
) -> SoftwareTimeEntry:
    entry = db.query(SoftwareTimeEntry).filter(
        SoftwareTimeEntry.id == entry_id,
        SoftwareTimeEntry.tenant_id == tenant_id,
    ).first()
    if not entry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Time entry not found",
        )
    return entry


def get_project_task_or_404(
    db: Session, tenant_id: UUID, project_task_id: UUID
) -> SoftwareProjectTask:
    task = db.query(SoftwareProjectTask).filter(
        SoftwareProjectTask.id == project_task_id,
        SoftwareProjectTask.tenant_id == tenant_id,
    ).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Software project task not found",
        )
    return task


def _sync_project_task_actual_hours(
    db: Session, tenant_id: UUID, project_task_id: UUID | None
) -> None:
    if not project_task_id:
        return
    task = db.query(SoftwareProjectTask).filter(
        SoftwareProjectTask.id == project_task_id,
        SoftwareProjectTask.tenant_id == tenant_id,
    ).first()
    if not task:
        return
    total_mins = (
        db.query(func.coalesce(func.sum(SoftwareTimeEntry.duration_minutes), 0))
        .filter(
            SoftwareTimeEntry.tenant_id == tenant_id,
            SoftwareTimeEntry.project_task_id == project_task_id,
            SoftwareTimeEntry.duration_minutes.is_not(None),
        )
        .scalar()
        or 0
    )
    task.actual_hours = (Decimal(str(total_mins)) / Decimal("60")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


@router.post(
    "/manual",
    response_model=SoftwareTimeEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_manual_time_entry(
    data: ManualTimeEntryCreate,
    current_user: dict = Depends(require_active_user),
    _=Depends(require_permission("activity.update")),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    if data.activity_id is not None:
        get_activity_or_404(db, tenant_id, data.activity_id)
    if data.project_task_id is not None:
        get_project_task_or_404(db, tenant_id, data.project_task_id)

    entry = SoftwareTimeEntry(
        tenant_id=tenant_id,
        activity_id=data.activity_id,
        project_task_id=data.project_task_id,
        user_id=user_id,
        duration_minutes=data.duration_minutes,
        work_date=data.work_date or date.today(),
        notes=data.notes,
        is_billable=data.is_billable,
        source="manual",
    )
    db.add(entry)
    try:
        db.flush()
        _sync_project_task_actual_hours(db, tenant_id, entry.project_task_id)
        db.commit()
        db.refresh(entry)
    except Exception:
        db.rollback()
        raise
    return entry


@router.post(
    "/timer/start",
    response_model=SoftwareTimeEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_timer(
    data: TimerStartRequest,
    current_user: dict = Depends(require_active_user),
    _=Depends(require_permission("activity.update")),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    if data.activity_id is not None:
        get_activity_or_404(db, tenant_id, data.activity_id)
    if data.project_task_id is not None:
        get_project_task_or_404(db, tenant_id, data.project_task_id)

    active_timer = db.query(SoftwareTimeEntry).filter(
        SoftwareTimeEntry.tenant_id == tenant_id,
        SoftwareTimeEntry.user_id == user_id,
        SoftwareTimeEntry.source == "timer",
        SoftwareTimeEntry.stopped_at.is_(None),
    ).first()
    if active_timer:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have an active timer. Stop it before starting another.",
        )

    now = utcnow_naive()
    entry = SoftwareTimeEntry(
        tenant_id=tenant_id,
        activity_id=data.activity_id,
        project_task_id=data.project_task_id,
        user_id=user_id,
        duration_minutes=None,
        work_date=now.date(),
        notes=data.notes,
        is_billable=data.is_billable,
        source="timer",
        started_at=now,
    )
    db.add(entry)
    try:
        db.commit()
        db.refresh(entry)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active timer already exists for your account.",
        )
    except Exception:
        db.rollback()
        raise
    return entry


@router.post(
    "/{entry_id}/timer/stop",
    response_model=SoftwareTimeEntryResponse,
)
def stop_timer(
    entry_id: UUID,
    current_user: dict = Depends(require_active_user),
    _=Depends(require_permission("activity.update")),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    entry = get_time_entry_or_404(db, tenant_id, entry_id)

    if entry.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only stop your own timer",
        )
    if entry.source != "timer" or entry.started_at is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This entry is not a timer",
        )
    if entry.stopped_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This timer has already been stopped",
        )

    stopped_at = utcnow_naive()
    elapsed_seconds = max(0, (stopped_at - entry.started_at).total_seconds())
    entry.stopped_at = stopped_at
    entry.duration_minutes = max(1, math.ceil(elapsed_seconds / 60))
    try:
        db.flush()
        _sync_project_task_actual_hours(db, tenant_id, entry.project_task_id)
        db.commit()
        db.refresh(entry)
    except Exception:
        db.rollback()
        raise
    return entry


@router.post(
    "/{entry_id}/approve-billing",
    response_model=SoftwareTimeEntryResponse,
)
def approve_time_entry_for_billing(
    entry_id: UUID,
    current_user: dict = Depends(require_active_user),
    _=Depends(require_permission("software_contract.update")),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    entry = get_time_entry_or_404(db, tenant_id, entry_id)
    if not entry.is_billable:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only billable time entries can be approved for invoicing",
        )
    if entry.duration_minutes is None or (entry.source == "timer" and entry.stopped_at is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Time entry must be completed before billing approval",
        )
    if entry.billing_status == "Invoiced":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Invoiced time entries cannot be modified or re-approved; void the linked invoice first",
        )
    if entry.billing_status == "Rejected":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Rejected time entries cannot be approved without a review workflow",
        )
    old_billing_status = entry.billing_status
    entry.billing_status = "Approved"
    log_audit(
        db, tenant_id, user_id, "billing_approved", "software_time_entry", entry.id,
        "Approved billable time entry for invoicing",
        before_data={"billing_status": old_billing_status},
        after_data={"billing_status": "Approved", "duration_minutes": entry.duration_minutes,
                    "is_billable": entry.is_billable},
    )
    try:
        db.commit()
        db.refresh(entry)
    except Exception:
        db.rollback()
        raise
    return entry


@router.get("/", response_model=list[SoftwareTimeEntryResponse])
def list_time_entries(
    activity_id: UUID | None = None,
    project_task_id: UUID | None = None,
    project_id: UUID | None = None,
    sprint_id: UUID | None = None,
    user_id: UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    current_user: dict = Depends(require_active_user),
    _=Depends(require_permission("activity.view")),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    query = db.query(SoftwareTimeEntry).filter(
        SoftwareTimeEntry.tenant_id == tenant_id
    )

    if activity_id is not None:
        query = query.filter(SoftwareTimeEntry.activity_id == activity_id)
    if project_task_id is not None:
        query = query.filter(SoftwareTimeEntry.project_task_id == project_task_id)
    if user_id is not None:
        query = query.filter(SoftwareTimeEntry.user_id == user_id)
    if from_date is not None:
        query = query.filter(SoftwareTimeEntry.work_date >= from_date)
    if to_date is not None:
        query = query.filter(SoftwareTimeEntry.work_date <= to_date)
    if from_date and to_date and from_date > to_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="from_date must be on or before to_date",
        )

    if project_id is not None or sprint_id is not None:
        task_query = db.query(Activity.id).filter(
            Activity.tenant_id == tenant_id,
            Activity.activity_type == "Task",
        )
        if sprint_id is not None:
            task_query = task_query.join(
                ActivityLink,
                (ActivityLink.activity_id == Activity.id)
                & (ActivityLink.tenant_id == tenant_id),
            ).filter(
                ActivityLink.module == "software_sprint",
                ActivityLink.record_id == sprint_id,
            )
        if project_id is not None:
            sprint_ids = (
                db.query(SoftwareSprint.id)
                .filter(
                    SoftwareSprint.tenant_id == tenant_id,
                    SoftwareSprint.software_project_id == project_id,
                )
                .subquery()
            )
            task_query = task_query.join(
                ActivityLink,
                (ActivityLink.activity_id == Activity.id)
                & (ActivityLink.tenant_id == tenant_id),
            ).filter(
                or_(
                    and_(
                        ActivityLink.module == "software_project",
                        ActivityLink.record_id == project_id,
                    ),
                    and_(
                        ActivityLink.module == "software_sprint",
                        ActivityLink.record_id.in_(db.query(sprint_ids.c.id)),
                    ),
                )
            )
        pt_q = db.query(SoftwareProjectTask.id).filter(
            SoftwareProjectTask.tenant_id == tenant_id
        )
        if project_id is not None:
            pt_q = pt_q.filter(SoftwareProjectTask.project_id == project_id)
        if sprint_id is not None:
            pt_q = pt_q.filter(SoftwareProjectTask.sprint_id == sprint_id)
        query = query.filter(
            or_(
                SoftwareTimeEntry.activity_id.in_(task_query.distinct().subquery()),
                SoftwareTimeEntry.project_task_id.in_(pt_q.distinct().subquery()),
            )
        )

    return query.order_by(SoftwareTimeEntry.work_date.desc(), SoftwareTimeEntry.created_at.desc()).all()


@router.post(
    "/{entry_id}/reject-billing",
    response_model=SoftwareTimeEntryResponse,
)
def reject_time_entry_for_billing(
    entry_id: UUID,
    current_user: dict = Depends(require_active_user),
    _=Depends(require_permission("software_contract.update")),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    entry = get_time_entry_or_404(db, tenant_id, entry_id)
    if entry.billing_status == "Invoiced":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Invoiced time entries cannot be rejected; void the linked invoice first",
        )
    old_status = entry.billing_status
    entry.billing_status = "Rejected"
    log_audit(
        db, tenant_id, user_id, "billing_rejected", "software_time_entry", entry.id,
        "Rejected billable time entry",
        before_data={"billing_status": old_status},
        after_data={"billing_status": "Rejected"},
    )
    try:
        db.commit()
        db.refresh(entry)
    except Exception:
        db.rollback()
        raise
    return entry


@router.patch(
    "/{entry_id}",
    response_model=SoftwareTimeEntryResponse,
)
def update_time_entry(
    entry_id: UUID,
    payload: SoftwareTimeEntryUpdate,
    current_user: dict = Depends(require_active_user),
    _=Depends(require_permission("activity.update")),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    entry = get_time_entry_or_404(db, tenant_id, entry_id)
    if entry.billing_status == "Invoiced":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Invoiced time entries cannot be edited; void the linked invoice first",
        )
    changes = payload.model_dump(exclude_unset=True)
    for field in ("duration_minutes", "work_date", "notes", "is_billable"):
        if field in changes and changes[field] is not None:
            setattr(entry, field, changes[field])
    log_audit(
        db, tenant_id, user_id, "update", "software_time_entry", entry.id,
        "Updated software time entry",
        after_data=changes,
    )
    try:
        db.flush()
        _sync_project_task_actual_hours(db, tenant_id, entry.project_task_id)
        db.commit()
        db.refresh(entry)
    except Exception:
        db.rollback()
        raise
    return entry


@router.delete(
    "/{entry_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_time_entry(
    entry_id: UUID,
    current_user: dict = Depends(require_active_user),
    _=Depends(require_permission("activity.delete")),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    entry = get_time_entry_or_404(db, tenant_id, entry_id)
    if entry.billing_status == "Invoiced":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Invoiced time entries cannot be deleted; void the linked invoice first",
        )
    linked_pt_id = entry.project_task_id
    db.delete(entry)
    log_audit(
        db, tenant_id, user_id, "delete", "software_time_entry", entry_id,
        "Deleted software time entry",
    )
    try:
        db.flush()
        _sync_project_task_actual_hours(db, tenant_id, linked_pt_id)
        db.commit()
    except Exception:
        db.rollback()
        raise
