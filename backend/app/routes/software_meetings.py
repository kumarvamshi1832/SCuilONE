
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, selectinload

from app.core.dependencies import require_active_user
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.core.timeutils import utcnow_naive
from app.database.connection import SessionLocal
from app.models.account import Account
from app.models.activity import Activity
from app.models.activity_link import ActivityLink
from app.models.contact import Contact
from app.models.deal import Deal
from app.models.lead import Lead
from app.models.software_contract import SoftwareContract
from app.models.software_growth_and_integrations import SoftwareMeeting, SoftwareMeetingAttendee
from app.models.software_project import SoftwareProject
from app.models.software_requirement import SoftwareRequirement
from app.models.user import User
from app.services.audit_service import log_audit

router = APIRouter(prefix="/api/v1/software-meetings", tags=["Software Meetings & Calls"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class MeetingAttendeeIn(BaseModel):
    attendee_type: Literal["internal_user", "external_contact"]
    user_id: UUID | None = None
    contact_id: UUID | None = None


class MeetingCreateIn(BaseModel):
    meeting_type: Literal["Call", "Meeting", "Demo", "Workshop"] = "Meeting"
    subject: str = Field(min_length=2, max_length=255)
    scheduled_start: datetime
    scheduled_end: datetime | None = None
    location_or_link: str | None = Field(default=None, max_length=500)
    notes: str | None = None
    next_step: str | None = Field(default=None, max_length=500)
    visible_to_customer: bool = False
    owner_id: UUID | None = None
    lead_id: UUID | None = None
    contact_id: UUID | None = None
    account_id: UUID | None = None
    deal_id: UUID | None = None
    software_requirement_id: UUID | None = None
    project_id: UUID | None = None
    contract_id: UUID | None = None
    attendees: list[MeetingAttendeeIn] = Field(default_factory=list)


class MeetingUpdateIn(BaseModel):
    meeting_type: Literal["Call", "Meeting", "Demo", "Workshop"] | None = None
    subject: str | None = Field(default=None, min_length=2, max_length=255)
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    location_or_link: str | None = Field(default=None, max_length=500)
    notes: str | None = None
    next_step: str | None = Field(default=None, max_length=500)
    visible_to_customer: bool | None = None
    owner_id: UUID | None = None


class MeetingCompleteIn(BaseModel):
    outcome: str = Field(min_length=1, max_length=120)
    actual_duration_minutes: int | None = Field(default=None, gt=0, le=1440)
    notes: str | None = None
    next_step: str | None = Field(default=None, max_length=500)
    create_follow_up_task: bool = False
    follow_up_due_date: datetime | None = None


class QuickCallLogIn(BaseModel):
    subject: str = Field(min_length=2, max_length=255)
    outcome: str = Field(min_length=1, max_length=120)
    actual_duration_minutes: int = Field(default=1, gt=0, le=480)
    notes: str | None = None
    next_step: str | None = Field(default=None, max_length=500)
    create_follow_up_task: bool = False
    lead_id: UUID | None = None
    contact_id: UUID | None = None
    account_id: UUID | None = None
    deal_id: UUID | None = None
    project_id: UUID | None = None


def _naive(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=None) if dt.tzinfo else dt


# Ids a client may put on a meeting. Each must belong to the caller's tenant.
_LINKED_RECORDS = (
    ("owner_id", User, "Assigned user"),
    ("lead_id", Lead, "Lead"),
    ("contact_id", Contact, "Contact"),
    ("account_id", Account, "Account"),
    ("deal_id", Deal, "Deal"),
    ("software_requirement_id", SoftwareRequirement, "Software requirement"),
    ("project_id", SoftwareProject, "Project"),
    ("contract_id", SoftwareContract, "Contract"),
)


def _require_in_tenant(db: Session, tenant_id: UUID, model, record_id: UUID | None, label: str) -> None:
    if record_id is None:
        return
    if not db.query(model.id).filter(model.id == record_id, model.tenant_id == tenant_id).first():
        raise HTTPException(status_code=404, detail=f"{label} not found in this tenant.")


def _require_links_in_tenant(db: Session, tenant_id: UUID, values: dict) -> None:
    for field, model, label in _LINKED_RECORDS:
        _require_in_tenant(db, tenant_id, model, values.get(field), label)


def _meeting_payload(m: SoftwareMeeting, follow_up_task_id: UUID | None = None) -> dict:
    data = {
        "id": str(m.id),
        "tenant_id": str(m.tenant_id),
        "meeting_type": m.meeting_type,
        "subject": m.subject,
        "scheduled_start": m.scheduled_start.isoformat() if m.scheduled_start else None,
        "scheduled_end": m.scheduled_end.isoformat() if m.scheduled_end else None,
        "actual_duration_minutes": m.actual_duration_minutes,
        "location_or_link": m.location_or_link,
        "status": m.status,
        "outcome": m.outcome,
        "notes": m.notes,
        "next_step": m.next_step,
        "visible_to_customer": m.visible_to_customer,
        "owner_id": str(m.owner_id) if m.owner_id else None,
        "created_by": str(m.created_by) if m.created_by else None,
        "lead_id": str(m.lead_id) if m.lead_id else None,
        "contact_id": str(m.contact_id) if m.contact_id else None,
        "account_id": str(m.account_id) if m.account_id else None,
        "deal_id": str(m.deal_id) if m.deal_id else None,
        "software_requirement_id": str(m.software_requirement_id) if m.software_requirement_id else None,
        "project_id": str(m.project_id) if m.project_id else None,
        "contract_id": str(m.contract_id) if m.contract_id else None,
        "attendees": [
            {
                "id": str(a.id),
                "attendee_type": a.attendee_type,
                "user_id": str(a.user_id) if a.user_id else None,
                "contact_id": str(a.contact_id) if a.contact_id else None,
            }
            for a in (m.attendees or [])
        ],
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }
    if follow_up_task_id is not None:
        data["follow_up_task_id"] = str(follow_up_task_id)
    return data


def _mark_lead_first_contacted(db: Session, tenant_id: UUID, lead_id: UUID | None) -> None:
    if not lead_id:
        return
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.tenant_id == tenant_id).first()
    if lead and getattr(lead, "first_contacted_at", None) is None:
        lead.first_contacted_at = utcnow_naive()


def _create_follow_up_task(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    meeting: SoftwareMeeting,
    due_date: datetime | None = None,
) -> Activity | None:
    if not meeting.next_step or not meeting.next_step.strip():
        return None
    task = Activity(
        tenant_id=tenant_id,
        created_by=user_id,
        assigned_to=meeting.owner_id or user_id,
        title=meeting.next_step.strip()[:255],
        description=f"Follow-up from {meeting.meeting_type}: {meeting.subject}",
        activity_type="Task",
        status="Pending",
        priority="Medium",
        due_date=_naive(due_date) or (utcnow_naive() + timedelta(days=2)),
        lead_id=meeting.lead_id,
        contact_id=meeting.contact_id,
        account_id=meeting.account_id,
        deal_id=meeting.deal_id,
    )
    db.add(task)
    db.flush()
    if meeting.project_id:
        db.add(ActivityLink(tenant_id=tenant_id, activity_id=task.id, module="software_project", record_id=meeting.project_id))
    return task


@router.post("/", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("activity.create"))])
@limiter.limit("30/minute")
def create_meeting(
    request: Request,
    response: Response,
    payload: MeetingCreateIn,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    _require_links_in_tenant(db, tenant_id, payload.model_dump())
    for att in payload.attendees:
        _require_in_tenant(db, tenant_id, User, att.user_id, "Attendee user")
        _require_in_tenant(db, tenant_id, Contact, att.contact_id, "Attendee contact")
    m = SoftwareMeeting(
        tenant_id=tenant_id,
        meeting_type=payload.meeting_type,
        subject=payload.subject.strip(),
        scheduled_start=_naive(payload.scheduled_start),
        scheduled_end=_naive(payload.scheduled_end),
        location_or_link=payload.location_or_link,
        status="Scheduled",
        notes=payload.notes,
        next_step=payload.next_step,
        visible_to_customer=payload.visible_to_customer,
        created_by=user_id,
        owner_id=payload.owner_id or user_id,
        lead_id=payload.lead_id,
        contact_id=payload.contact_id,
        account_id=payload.account_id,
        deal_id=payload.deal_id,
        software_requirement_id=payload.software_requirement_id,
        project_id=payload.project_id,
        contract_id=payload.contract_id,
    )
    for att in payload.attendees:
        m.attendees.append(
            SoftwareMeetingAttendee(
                tenant_id=tenant_id,
                attendee_type=att.attendee_type,
                user_id=att.user_id,
                contact_id=att.contact_id,
            )
        )
    db.add(m)
    db.flush()
    log_audit(db, tenant_id, user_id, "create", "software_meeting", m.id, f"Scheduled {m.meeting_type}: {m.subject}")
    db.commit()
    db.refresh(m)
    return _meeting_payload(m)


@router.get("/", dependencies=[Depends(require_permission("activity.view"))])
@limiter.limit("60/minute")
def list_meetings(
    request: Request,
    response: Response,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    meeting_type: str | None = Query(default=None),
    owner_id: UUID | None = Query(default=None),
    project_id: UUID | None = Query(default=None),
    lead_id: UUID | None = Query(default=None),
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    q = (
        db.query(SoftwareMeeting)
        .options(selectinload(SoftwareMeeting.attendees))
        .filter(SoftwareMeeting.tenant_id == tenant_id)
    )
    if from_date:
        q = q.filter(SoftwareMeeting.scheduled_start >= datetime.combine(from_date, datetime.min.time()))
    if to_date:
        q = q.filter(SoftwareMeeting.scheduled_start <= datetime.combine(to_date, datetime.max.time()))
    if status_filter:
        q = q.filter(SoftwareMeeting.status == status_filter)
    if meeting_type:
        q = q.filter(SoftwareMeeting.meeting_type == meeting_type)
    if owner_id:
        q = q.filter(SoftwareMeeting.owner_id == owner_id)
    if project_id:
        q = q.filter(SoftwareMeeting.project_id == project_id)
    if lead_id:
        q = q.filter(SoftwareMeeting.lead_id == lead_id)
    rows = q.order_by(SoftwareMeeting.scheduled_start.asc()).all()
    return {"items": [_meeting_payload(r) for r in rows]}


@router.post("/quick-call", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("activity.create"))])
@limiter.limit("30/minute")
def quick_log_call(
    request: Request,
    response: Response,
    payload: QuickCallLogIn,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    _require_links_in_tenant(db, tenant_id, payload.model_dump())
    now = utcnow_naive()
    m = SoftwareMeeting(
        tenant_id=tenant_id,
        meeting_type="Call",
        subject=payload.subject.strip(),
        scheduled_start=now,
        scheduled_end=now + timedelta(minutes=payload.actual_duration_minutes),
        actual_duration_minutes=payload.actual_duration_minutes,
        status="Completed",
        outcome=payload.outcome.strip(),
        notes=payload.notes,
        next_step=payload.next_step,
        created_by=user_id,
        owner_id=user_id,
        lead_id=payload.lead_id,
        contact_id=payload.contact_id,
        account_id=payload.account_id,
        deal_id=payload.deal_id,
        project_id=payload.project_id,
    )
    db.add(m)
    db.flush()
    _mark_lead_first_contacted(db, tenant_id, m.lead_id)
    task = _create_follow_up_task(db, tenant_id, user_id, m) if payload.create_follow_up_task else None
    log_audit(db, tenant_id, user_id, "quick_call", "software_meeting", m.id, f"Logged call: {m.subject}")
    db.commit()
    db.refresh(m)
    return _meeting_payload(m, follow_up_task_id=task.id if task else None)


@router.get("/reports/weekly-by-user", dependencies=[Depends(require_permission("activity.view"))])
@limiter.limit("30/minute")
def report_meetings_weekly_by_user(
    request: Request,
    response: Response,
    weeks: int = Query(default=4, ge=1, le=52),
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    cutoff = utcnow_naive() - timedelta(weeks=weeks)
    rows = (
        db.query(SoftwareMeeting)
        .filter(SoftwareMeeting.tenant_id == tenant_id, SoftwareMeeting.scheduled_start >= cutoff)
        .all()
    )
    counts: dict[tuple[str, str], dict] = {}
    owner_ids = {r.owner_id for r in rows if r.owner_id}
    names = {u.id: u.full_name for u in db.query(User.id, User.full_name).filter(User.id.in_(list(owner_ids))).all()} if owner_ids else {}
    for r in rows:
        iso_year, iso_week, _ = r.scheduled_start.isocalendar()
        wk = f"{iso_year}-W{iso_week:02d}"
        uid = str(r.owner_id) if r.owner_id else "unassigned"
        bucket = counts.setdefault((uid, wk), {
            "user_id": uid,
            "user_name": names.get(r.owner_id, "Unassigned") if r.owner_id else "Unassigned",
            "week": wk,
            "calls": 0,
            "meetings": 0,
            "total": 0,
        })
        if r.meeting_type == "Call":
            bucket["calls"] += 1
        else:
            bucket["meetings"] += 1
        bucket["total"] += 1
    return {"weeks": weeks, "items": list(counts.values())}


@router.get("/reports/outcomes", dependencies=[Depends(require_permission("activity.view"))])
@limiter.limit("30/minute")
def report_meeting_outcomes(
    request: Request,
    response: Response,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    rows = db.query(SoftwareMeeting).filter(SoftwareMeeting.tenant_id == tenant_id).all()
    by_outcome: dict[str, int] = defaultdict(int)
    by_status: dict[str, int] = defaultdict(int)
    for r in rows:
        by_status[r.status] += 1
        if r.outcome:
            by_outcome[r.outcome] += 1
    return {"by_status": dict(by_status), "by_outcome": dict(by_outcome)}


@router.get("/reports/inactive-leads", dependencies=[Depends(require_permission("lead.view"))])
@limiter.limit("30/minute")
def report_inactive_leads(
    request: Request,
    response: Response,
    days: int = Query(default=14, ge=1, le=365),
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    cutoff = utcnow_naive() - timedelta(days=days)
    recent_meeting_leads = {
        r[0]
        for r in db.query(SoftwareMeeting.lead_id)
        .filter(
            SoftwareMeeting.tenant_id == tenant_id,
            SoftwareMeeting.lead_id.is_not(None),
            SoftwareMeeting.scheduled_start >= cutoff,
        )
        .all()
    }
    leads = (
        db.query(Lead)
        .filter(Lead.tenant_id == tenant_id, Lead.status.notin_(("Converted", "Lost")))
        .all()
    )
    inactive = [
        {"id": str(l.id), "full_name": l.full_name, "email": l.email, "status": l.status}
        for l in leads
        if l.id not in recent_meeting_leads and (l.created_at is None or l.created_at <= cutoff)
    ]
    return {"days": days, "count": len(inactive), "items": inactive}


@router.patch("/{meeting_id}", dependencies=[Depends(require_permission("activity.update"))])
@limiter.limit("30/minute")
def update_meeting(
    request: Request,
    response: Response,
    meeting_id: UUID,
    payload: MeetingUpdateIn,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    m = (
        db.query(SoftwareMeeting)
        .options(selectinload(SoftwareMeeting.attendees))
        .filter(SoftwareMeeting.id == meeting_id, SoftwareMeeting.tenant_id == tenant_id)
        .first()
    )
    if not m:
        raise HTTPException(status_code=404, detail="Meeting not found.")
    changes = payload.model_dump(exclude_unset=True)
    _require_links_in_tenant(db, tenant_id, changes)
    for k, v in changes.items():
        if k in ("scheduled_start", "scheduled_end") and v is not None:
            v = _naive(v)
        setattr(m, k, v)
    m.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "update", "software_meeting", m.id, f"Updated meeting: {m.subject}")
    db.commit()
    db.refresh(m)
    return _meeting_payload(m)


@router.post("/{meeting_id}/complete", dependencies=[Depends(require_permission("activity.update"))])
@limiter.limit("30/minute")
def complete_meeting(
    request: Request,
    response: Response,
    meeting_id: UUID,
    payload: MeetingCompleteIn,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    m = (
        db.query(SoftwareMeeting)
        .options(selectinload(SoftwareMeeting.attendees))
        .filter(SoftwareMeeting.id == meeting_id, SoftwareMeeting.tenant_id == tenant_id)
        .first()
    )
    if not m:
        raise HTTPException(status_code=404, detail="Meeting not found.")
    if m.status == "Cancelled":
        raise HTTPException(status_code=409, detail="Cannot complete a cancelled meeting.")
    m.status = "Completed"
    m.outcome = payload.outcome.strip()
    if payload.actual_duration_minutes is not None:
        m.actual_duration_minutes = payload.actual_duration_minutes
    if payload.notes is not None:
        m.notes = payload.notes
    if payload.next_step is not None:
        m.next_step = payload.next_step
    m.updated_at = utcnow_naive()

    _mark_lead_first_contacted(db, tenant_id, m.lead_id)
    task = (
        _create_follow_up_task(db, tenant_id, user_id, m, due_date=payload.follow_up_due_date)
        if payload.create_follow_up_task
        else None
    )
    log_audit(db, tenant_id, user_id, "complete", "software_meeting", m.id, f"Completed meeting: {m.subject}")
    db.commit()
    db.refresh(m)
    return _meeting_payload(m, follow_up_task_id=task.id if task else None)


@router.post("/{meeting_id}/cancel", dependencies=[Depends(require_permission("activity.update"))])
@limiter.limit("30/minute")
def cancel_meeting(
    request: Request,
    response: Response,
    meeting_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    m = (
        db.query(SoftwareMeeting)
        .options(selectinload(SoftwareMeeting.attendees))
        .filter(SoftwareMeeting.id == meeting_id, SoftwareMeeting.tenant_id == tenant_id)
        .first()
    )
    if not m:
        raise HTTPException(status_code=404, detail="Meeting not found.")
    if m.status == "Completed":
        raise HTTPException(status_code=409, detail="Cannot cancel a completed meeting.")
    m.status = "Cancelled"
    m.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "cancel", "software_meeting", m.id, f"Cancelled meeting: {m.subject}")
    db.commit()
    db.refresh(m)
    return _meeting_payload(m)
