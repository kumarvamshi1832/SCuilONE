"""Business rules & service layer for Health Insurance Customers, Members, Conditions, and Leads."""
from __future__ import annotations

import math
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.insurance import (
    InsCustomer,
    InsLead,
    InsLeadActivity,
    InsLeadMember,
    InsMember,
    InsMemberCondition,
    InsPlan,
)
from app.schemas.insurance_crm import (
    InsCustomerCreate,
    InsCustomerUpdate,
    InsLeadActivityCreate,
    InsLeadActivityUpdate,
    InsLeadCreate,
    InsLeadReopenRequest,
    InsLeadStatusChange,
    InsLeadUpdate,
    InsMemberConditionCreate,
    InsMemberConditionUpdate,
    InsMemberCreate,
    InsMemberUpdate,
    mask_pan,
)
from app.services.audit_service import log_audit
from app.services.document_numbers import next_document_number

LEAD_NEXT_STAGE: dict[str, str] = {
    "new": "contacted",
    "contacted": "needs_captured",
    "needs_captured": "quote_sent",
    "quote_sent": "proposal_started",
    "proposal_started": "won",
}
OPEN_LEAD_STATUSES = set(LEAD_NEXT_STAGE.keys())
FINAL_LEAD_STATUSES = {"won", "lost"}
UNIQUE_RELATION_PER_CUSTOMER = {"self", "spouse"}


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


def _flush_with_conflict_guard(db: Session, detail: str) -> None:
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _commit_with_conflict_guard(db: Session, detail: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _soft_delete(obj, user_id: UUID | None) -> None:
    obj.deleted_at = utcnow_naive()
    obj.deleted_by = user_id


def _extract_last4(id_number: str | None) -> str | None:
    if not id_number:
        return None
    clean = id_number.strip().replace(" ", "")
    if not clean:
        return None
    return clean[-4:]


def _get_customer_or_404(db: Session, tenant_id: UUID, customer_id: UUID) -> InsCustomer:
    cust = (
        db.query(InsCustomer)
        .filter(InsCustomer.id == customer_id, InsCustomer.tenant_id == tenant_id)
        .first()
    )
    if not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance customer not found.")
    return cust


def _get_member_or_404(db: Session, tenant_id: UUID, member_id: UUID) -> InsMember:
    member = (
        db.query(InsMember)
        .filter(InsMember.id == member_id, InsMember.tenant_id == tenant_id)
        .first()
    )
    if not member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insured member not found.")
    return member


def _get_lead_or_404(db: Session, tenant_id: UUID, lead_id: UUID) -> InsLead:
    lead = (
        db.query(InsLead)
        .filter(InsLead.id == lead_id, InsLead.tenant_id == tenant_id)
        .first()
    )
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance lead not found.")
    return lead


def _ensure_active_plan(db: Session, tenant_id: UUID, plan_id: UUID) -> InsPlan:
    plan = db.query(InsPlan).filter(InsPlan.id == plan_id, InsPlan.tenant_id == tenant_id).first()
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance plan not found.")
    if plan.status != "active" or not plan.is_active:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Lead can only reference an active insurance plan.",
        )
    return plan


# ─── Customers ──────────────────────────────────────────────────────────────
def list_customers(
    db: Session,
    tenant_id: UUID,
    *,
    search: str | None = None,
    kyc_status: str | None = None,
    city_tier: int | None = None,
    source_agency_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(InsCustomer).filter(InsCustomer.tenant_id == tenant_id)
    if kyc_status:
        q = q.filter(InsCustomer.kyc_status == kyc_status)
    if city_tier is not None:
        q = q.filter(InsCustomer.city_tier == city_tier)
    if source_agency_id is not None:
        q = q.filter(InsCustomer.source_agency_id == source_agency_id)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                InsCustomer.full_name.ilike(term),
                InsCustomer.phone.ilike(term),
                InsCustomer.email.ilike(term),
            )
        )
    return _paginate(q.order_by(InsCustomer.created_at.desc()), page, page_size)


def get_customer(db: Session, tenant_id: UUID, customer_id: UUID) -> InsCustomer:
    return _get_customer_or_404(db, tenant_id, customer_id)


def create_customer(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    data: InsCustomerCreate,
    *,
    forced_source_agency_id: UUID | None = None,
    forced_source_user_id: UUID | None = None,
) -> InsCustomer:
    payload = data.model_dump(exclude={"id_number"})
    payload["id_number_masked"] = _extract_last4(data.id_number)
    if payload.get("pan"):
        payload["pan"] = mask_pan(payload["pan"])
    if forced_source_agency_id is not None:
        payload["source_agency_id"] = forced_source_agency_id
    payload["source_user_id"] = forced_source_user_id if forced_source_user_id is not None else user_id

    cust = InsCustomer(tenant_id=tenant_id, **payload)
    db.add(cust)
    _flush_with_conflict_guard(db, "Customer with this phone number already exists.")
    log_audit(db, tenant_id, user_id, "CREATE", "ins_customers", cust.id, "Created insurance customer.")
    _commit_with_conflict_guard(db, "Customer with this phone number already exists.")
    db.refresh(cust)
    return cust


def update_customer(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    customer_id: UUID,
    data: InsCustomerUpdate,
) -> InsCustomer:
    cust = _get_customer_or_404(db, tenant_id, customer_id)
    changes = data.model_dump(exclude_unset=True, exclude={"id_number"})
    if "pan" in changes and changes["pan"] is not None:
        changes["pan"] = mask_pan(changes["pan"])
    if "id_number" in data.model_fields_set:
        changes["id_number_masked"] = _extract_last4(data.id_number)
    for field, val in changes.items():
        setattr(cust, field, val)
    cust.updated_at = utcnow_naive()
    _flush_with_conflict_guard(db, "Customer with this phone number already exists.")
    log_audit(db, tenant_id, user_id, "UPDATE", "ins_customers", cust.id, "Updated insurance customer.")
    _commit_with_conflict_guard(db, "Customer with this phone number already exists.")
    db.refresh(cust)
    return cust


def delete_customer(db: Session, tenant_id: UUID, user_id: UUID | None, customer_id: UUID) -> None:
    cust = _get_customer_or_404(db, tenant_id, customer_id)
    _soft_delete(cust, user_id)
    log_audit(db, tenant_id, user_id, "DELETE", "ins_customers", cust.id, "Deleted insurance customer.")
    db.commit()


# ─── Members ────────────────────────────────────────────────────────────────
def _ensure_relation_limit(
    db: Session, tenant_id: UUID, customer_id: UUID, relation: str, exclude_member_id: UUID | None = None
) -> None:
    if relation not in UNIQUE_RELATION_PER_CUSTOMER:
        return
    q = db.query(InsMember).filter(
        InsMember.tenant_id == tenant_id,
        InsMember.customer_id == customer_id,
        InsMember.relation == relation,
    )
    if exclude_member_id is not None:
        q = q.filter(InsMember.id != exclude_member_id)
    if q.first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Customer already has a '{relation}' member.",
        )


def list_members(
    db: Session,
    tenant_id: UUID,
    *,
    customer_id: UUID | None = None,
    relation: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(InsMember).filter(InsMember.tenant_id == tenant_id)
    if customer_id is not None:
        q = q.filter(InsMember.customer_id == customer_id)
    if relation:
        q = q.filter(InsMember.relation == relation)
    return _paginate(q.order_by(InsMember.created_at.asc()), page, page_size)


def create_member(db: Session, tenant_id: UUID, user_id: UUID | None, data: InsMemberCreate) -> InsMember:
    _get_customer_or_404(db, tenant_id, data.customer_id)
    _ensure_relation_limit(db, tenant_id, data.customer_id, data.relation)
    member = InsMember(tenant_id=tenant_id, **data.model_dump())
    db.add(member)
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "ins_members", member.id, f"Added {member.relation} member.")
    db.commit()
    db.refresh(member)
    return member


def update_member(
    db: Session, tenant_id: UUID, user_id: UUID | None, member_id: UUID, data: InsMemberUpdate
) -> InsMember:
    member = _get_member_or_404(db, tenant_id, member_id)
    changes = data.model_dump(exclude_unset=True)
    if "relation" in changes and changes["relation"] is not None:
        _ensure_relation_limit(db, tenant_id, member.customer_id, changes["relation"], exclude_member_id=member.id)
    for field, val in changes.items():
        setattr(member, field, val)
    member.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "ins_members", member.id, "Updated insured member.")
    db.commit()
    db.refresh(member)
    return member


def delete_member(db: Session, tenant_id: UUID, user_id: UUID | None, member_id: UUID) -> None:
    member = _get_member_or_404(db, tenant_id, member_id)
    _soft_delete(member, user_id)
    log_audit(db, tenant_id, user_id, "DELETE", "ins_members", member.id, "Deleted insured member.")
    db.commit()


# ─── Member Conditions (Underwriter / Admin Restricted) ─────────────────────
def list_conditions(
    db: Session,
    tenant_id: UUID,
    *,
    member_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(InsMemberCondition).filter(InsMemberCondition.tenant_id == tenant_id)
    if member_id is not None:
        q = q.filter(InsMemberCondition.member_id == member_id)
    return _paginate(q.order_by(InsMemberCondition.created_at.desc()), page, page_size)


def create_condition(
    db: Session, tenant_id: UUID, user_id: UUID | None, data: InsMemberConditionCreate
) -> InsMemberCondition:
    _get_member_or_404(db, tenant_id, data.member_id)
    cond = InsMemberCondition(tenant_id=tenant_id, **data.model_dump())
    db.add(cond)
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "ins_member_conditions", cond.id, "Recorded member condition.")
    db.commit()
    db.refresh(cond)
    return cond


def update_condition(
    db: Session, tenant_id: UUID, user_id: UUID | None, condition_id: UUID, data: InsMemberConditionUpdate
) -> InsMemberCondition:
    cond = (
        db.query(InsMemberCondition)
        .filter(InsMemberCondition.id == condition_id, InsMemberCondition.tenant_id == tenant_id)
        .first()
    )
    if not cond:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member condition not found.")
    for field, val in data.model_dump(exclude_unset=True).items():
        setattr(cond, field, val)
    cond.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "ins_member_conditions", cond.id, "Updated member condition.")
    db.commit()
    db.refresh(cond)
    return cond


def delete_condition(db: Session, tenant_id: UUID, user_id: UUID | None, condition_id: UUID) -> None:
    cond = (
        db.query(InsMemberCondition)
        .filter(InsMemberCondition.id == condition_id, InsMemberCondition.tenant_id == tenant_id)
        .first()
    )
    if not cond:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member condition not found.")
    _soft_delete(cond, user_id)
    log_audit(db, tenant_id, user_id, "DELETE", "ins_member_conditions", cond.id, "Deleted member condition.")
    db.commit()


# ─── Leads ──────────────────────────────────────────────────────────────────
def list_leads(
    db: Session,
    tenant_id: UUID,
    *,
    lead_status: str | None = None,
    source: str | None = None,
    agency_id: UUID | None = None,
    only_agency_leads: bool = False,
    assigned_to: UUID | None = None,
    priority: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(InsLead).filter(InsLead.tenant_id == tenant_id)
    if lead_status:
        q = q.filter(InsLead.status == lead_status)
    if source:
        q = q.filter(InsLead.source == source)
    if only_agency_leads:
        q = q.filter(InsLead.agency_id.is_not(None))
    if agency_id is not None:
        q = q.filter(InsLead.agency_id == agency_id)
    if assigned_to is not None:
        q = q.filter(InsLead.assigned_to == assigned_to)
    if priority:
        q = q.filter(InsLead.priority == priority)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(InsLead.lead_number.ilike(term))
    return _paginate(q.order_by(InsLead.created_at.desc()), page, page_size)


def get_lead(db: Session, tenant_id: UUID, lead_id: UUID) -> InsLead:
    return _get_lead_or_404(db, tenant_id, lead_id)


def create_lead(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    data: InsLeadCreate,
    *,
    forced_agency_id: UUID | None = None,
    core_lead_id: UUID | None = None,
) -> InsLead:
    if data.customer_id is not None:
        _get_customer_or_404(db, tenant_id, data.customer_id)
    if data.interested_plan_id is not None:
        _ensure_active_plan(db, tenant_id, data.interested_plan_id)

    payload = data.model_dump(exclude={"member_ids"})
    if forced_agency_id is not None:
        payload["agency_id"] = forced_agency_id
        payload["source"] = "agency"
    if core_lead_id is not None:
        payload["core_lead_id"] = core_lead_id

    lead_number = next_document_number(db, tenant_id, "INSL")
    lead = InsLead(tenant_id=tenant_id, lead_number=lead_number, status="new", **payload)
    db.add(lead)
    _flush_with_conflict_guard(db, "Lead number conflict.")

    for mid in dict.fromkeys(data.member_ids):
        member = _get_member_or_404(db, tenant_id, mid)
        if lead.customer_id is not None and member.customer_id != lead.customer_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Lead member must belong to the lead's customer.",
            )
        db.add(InsLeadMember(tenant_id=tenant_id, lead_id=lead.id, member_id=mid))

    log_audit(db, tenant_id, user_id, "CREATE", "ins_leads", lead.id, f"Created lead {lead.lead_number}.")
    _commit_with_conflict_guard(db, "Lead creation conflict.")
    db.refresh(lead)
    return lead


def update_lead(
    db: Session, tenant_id: UUID, user_id: UUID | None, lead_id: UUID, data: InsLeadUpdate
) -> InsLead:
    lead = _get_lead_or_404(db, tenant_id, lead_id)
    changes = data.model_dump(exclude_unset=True)
    if "customer_id" in changes and changes["customer_id"] is not None:
        _get_customer_or_404(db, tenant_id, changes["customer_id"])
    if "interested_plan_id" in changes and changes["interested_plan_id"] is not None:
        _ensure_active_plan(db, tenant_id, changes["interested_plan_id"])

    for field, val in changes.items():
        setattr(lead, field, val)
    lead.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "ins_leads", lead.id, f"Updated lead {lead.lead_number}.")
    db.commit()
    db.refresh(lead)
    return lead


def change_lead_status(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    lead_id: UUID,
    data: InsLeadStatusChange,
) -> InsLead:
    lead = _get_lead_or_404(db, tenant_id, lead_id)
    old_status = lead.status
    new_status = data.status

    if old_status in FINAL_LEAD_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Lead in final status '{old_status}' cannot transition; admin reopen required.",
        )
    if new_status == old_status:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Lead is already '{old_status}'.")

    if new_status == "lost":
        if not data.lost_reason or not data.lost_reason.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="lost_reason is required when marking a lead as lost.",
            )
        lead.lost_reason = data.lost_reason.strip()
    else:
        expected_next = LEAD_NEXT_STAGE.get(old_status)
        if new_status != expected_next:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status transition '{old_status}' -> '{new_status}'. Expected '{expected_next}' or 'lost'.",
            )

    lead.status = new_status
    lead.updated_at = utcnow_naive()
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_leads",
        lead.id,
        f"Lead {lead.lead_number} status changed: {old_status} -> {new_status}.",
    )
    db.commit()
    db.refresh(lead)
    return lead


def reopen_lead(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    is_admin: bool,
    lead_id: UUID,
    data: InsLeadReopenRequest,
) -> InsLead:
    if not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Tenant Owner or Tenant Admin can reopen a won/lost lead.",
        )
    lead = _get_lead_or_404(db, tenant_id, lead_id)
    if lead.status not in FINAL_LEAD_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only 'won' or 'lost' leads can be reopened.",
        )
    old_status = lead.status
    lead.status = data.target_status
    if old_status == "lost":
        lead.lost_reason = None
    lead.updated_at = utcnow_naive()
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_leads",
        lead.id,
        f"Admin reopened lead {lead.lead_number} from {old_status} to {data.target_status}: {data.reason.strip()}",
    )
    db.commit()
    db.refresh(lead)
    return lead


def delete_lead(db: Session, tenant_id: UUID, user_id: UUID | None, lead_id: UUID) -> None:
    lead = _get_lead_or_404(db, tenant_id, lead_id)
    _soft_delete(lead, user_id)
    log_audit(db, tenant_id, user_id, "DELETE", "ins_leads", lead.id, f"Deleted lead {lead.lead_number}.")
    db.commit()


# ─── Lead Members ───────────────────────────────────────────────────────────
def list_lead_members(db: Session, tenant_id: UUID, lead_id: UUID, page: int = 1, page_size: int = 50) -> dict:
    _get_lead_or_404(db, tenant_id, lead_id)
    q = db.query(InsLeadMember).filter(InsLeadMember.tenant_id == tenant_id, InsLeadMember.lead_id == lead_id)
    return _paginate(q.order_by(InsLeadMember.created_at.asc()), page, page_size)


def add_lead_member(
    db: Session, tenant_id: UUID, user_id: UUID | None, lead_id: UUID, member_id: UUID
) -> InsLeadMember:
    lead = _get_lead_or_404(db, tenant_id, lead_id)
    member = _get_member_or_404(db, tenant_id, member_id)
    if lead.customer_id is not None and member.customer_id != lead.customer_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Member must belong to the lead's customer.",
        )
    lm = InsLeadMember(tenant_id=tenant_id, lead_id=lead_id, member_id=member_id)
    db.add(lm)
    _flush_with_conflict_guard(db, "Member is already attached to this lead.")
    log_audit(db, tenant_id, user_id, "CREATE", "ins_lead_members", lm.id, f"Attached member to lead {lead.lead_number}.")
    _commit_with_conflict_guard(db, "Member is already attached to this lead.")
    db.refresh(lm)
    return lm


def remove_lead_member(
    db: Session, tenant_id: UUID, user_id: UUID | None, lead_id: UUID, member_id: UUID
) -> None:
    lm = (
        db.query(InsLeadMember)
        .filter(
            InsLeadMember.tenant_id == tenant_id,
            InsLeadMember.lead_id == lead_id,
            InsLeadMember.member_id == member_id,
        )
        .first()
    )
    if not lm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead member link not found.")
    _soft_delete(lm, user_id)
    log_audit(db, tenant_id, user_id, "DELETE", "ins_lead_members", lm.id, "Removed member from lead.")
    db.commit()


# ─── Lead Activities ────────────────────────────────────────────────────────
def list_lead_activities(
    db: Session, tenant_id: UUID, lead_id: UUID, page: int = 1, page_size: int = 20
) -> dict:
    _get_lead_or_404(db, tenant_id, lead_id)
    q = db.query(InsLeadActivity).filter(
        InsLeadActivity.tenant_id == tenant_id,
        InsLeadActivity.lead_id == lead_id,
    )
    return _paginate(q.order_by(InsLeadActivity.done_at.desc()), page, page_size)


def create_lead_activity(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    lead_id: UUID,
    data: InsLeadActivityCreate,
) -> InsLeadActivity:
    lead = _get_lead_or_404(db, tenant_id, lead_id)
    payload = data.model_dump()
    if payload["done_at"] is None:
        payload["done_at"] = utcnow_naive()
    act = InsLeadActivity(tenant_id=tenant_id, lead_id=lead_id, done_by=user_id, **payload)
    db.add(act)
    if data.next_followup_at is not None:
        lead.next_followup_at = data.next_followup_at
        lead.updated_at = utcnow_naive()
    db.flush()
    log_audit(
        db,
        tenant_id,
        user_id,
        "CREATE",
        "ins_lead_activities",
        act.id,
        f"Logged {act.type} activity on lead {lead.lead_number}.",
    )
    db.commit()
    db.refresh(act)
    return act


def update_lead_activity(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    lead_id: UUID,
    activity_id: UUID,
    data: InsLeadActivityUpdate,
) -> InsLeadActivity:
    _get_lead_or_404(db, tenant_id, lead_id)
    act = (
        db.query(InsLeadActivity)
        .filter(
            InsLeadActivity.id == activity_id,
            InsLeadActivity.lead_id == lead_id,
            InsLeadActivity.tenant_id == tenant_id,
        )
        .first()
    )
    if not act:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead activity not found.")
    for field, val in data.model_dump(exclude_unset=True).items():
        setattr(act, field, val)
    act.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "ins_lead_activities", act.id, "Updated lead activity.")
    db.commit()
    db.refresh(act)
    return act


def delete_lead_activity(
    db: Session, tenant_id: UUID, user_id: UUID | None, lead_id: UUID, activity_id: UUID
) -> None:
    _get_lead_or_404(db, tenant_id, lead_id)
    act = (
        db.query(InsLeadActivity)
        .filter(
            InsLeadActivity.id == activity_id,
            InsLeadActivity.lead_id == lead_id,
            InsLeadActivity.tenant_id == tenant_id,
        )
        .first()
    )
    if not act:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead activity not found.")
    _soft_delete(act, user_id)
    log_audit(db, tenant_id, user_id, "DELETE", "ins_lead_activities", act.id, "Deleted lead activity.")
    db.commit()
