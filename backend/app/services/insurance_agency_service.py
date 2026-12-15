"""Partner Agency Health Insurance service layer (Checkpoint 2C)."""
from __future__ import annotations

import math
from datetime import date
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.industry_modules import assert_tenant_modules_enabled
from app.core.timeutils import utcnow_naive
from app.models.agency import AgencyMember, CompanyAgencyConnection
from app.models.insurance import (
    InsAgencyPlanCommission,
    InsCustomer,
    InsLead,
    InsLeadActivity,
    InsLeadMember,
    InsMember,
    InsMemberCondition,
    InsPlan,
)
from app.models.lead import Lead
from app.models.tenant import Tenant
from app.services.subscription_service import enforce_plan_record_limit
from app.schemas.insurance_agency import (
    AgencyInsCustomerCreate,
    AgencyInsCustomerUpdate,
    AgencyInsLeadActivityCreate,
    AgencyInsLeadCreate,
    AgencyInsLeadStatusChange,
    AgencyInsLeadUpdate,
    AgencyInsMemberCreate,
    AgencyInsMemberUpdate,
)
from app.schemas.insurance_crm import (
    InsCustomerCreate,
    InsCustomerUpdate,
    InsLeadActivityCreate,
    InsLeadCreate,
    InsLeadStatusChange,
    InsMemberCreate,
    InsMemberUpdate,
)
from app.services import insurance_crm_service as crm_svc
from app.services.audit_service import log_audit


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


def _resolve_agency_user_id(db: Session, agency_ctx: dict) -> UUID | None:
    """Return a valid users.id for FK columns (source_user_id), or None for free_external members without a User row."""
    if agency_ctx.get("operating_mode") == "paid_tenant":
        return agency_ctx.get("actor_id")
    member_id = agency_ctx.get("agency_member_id")
    if member_id:
        member = db.query(AgencyMember).filter(AgencyMember.id == member_id).first()
        if member and member.user_id:
            return member.user_id
    return None


def _ensure_insurer_modules(db: Session, tenant_id: UUID) -> None:
    assert_tenant_modules_enabled(db, tenant_id, ("customers", "leads", "agency_channel"))


def _resolve_active_connection(
    db: Session, agency_id: UUID, connection_id: UUID | None = None
) -> CompanyAgencyConnection:
    if connection_id is not None:
        conn = (
            db.query(CompanyAgencyConnection)
            .filter(
                CompanyAgencyConnection.id == connection_id,
                CompanyAgencyConnection.agency_id == agency_id,
            )
            .first()
        )
        if not conn:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company agency connection not found.")
        if conn.status != "Active" or not conn.can_sale:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Agency connection is not active or sale permission is disabled.",
            )
        return conn

    conns = (
        db.query(CompanyAgencyConnection)
        .filter(CompanyAgencyConnection.agency_id == agency_id)
        .all()
    )
    active_conns = [c for c in conns if c.status == "Active" and c.can_sale]
    if not active_conns:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active agency connection with sale permission.",
        )
    if len(active_conns) > 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Multiple active insurer connections found; please specify connection_id.",
        )
    return active_conns[0]


def _ensure_active_commission_for_plan(
    db: Session,
    conn: CompanyAgencyConnection,
    plan_id: UUID,
) -> InsAgencyPlanCommission:
    today = date.today()
    plan = (
        db.query(InsPlan)
        .filter(
            InsPlan.id == plan_id,
            InsPlan.tenant_id == conn.company_tenant_id,
        )
        .first()
    )
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance plan not found.")
    if plan.status != "active" or not plan.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Plan is not active for sale.",
        )

    comm = (
        db.query(InsAgencyPlanCommission)
        .filter(
            InsAgencyPlanCommission.tenant_id == conn.company_tenant_id,
            InsAgencyPlanCommission.company_agency_connection_id == conn.id,
            InsAgencyPlanCommission.plan_id == plan_id,
            InsAgencyPlanCommission.is_active.is_(True),
            InsAgencyPlanCommission.effective_from <= today,
            or_(InsAgencyPlanCommission.effective_to.is_(None), InsAgencyPlanCommission.effective_to >= today),
        )
        .first()
    )
    if not comm:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agency does not have an active commission agreement for this plan.",
        )
    return comm


def _get_agency_customer_or_404(db: Session, agency_id: UUID, customer_id: UUID) -> InsCustomer:
    cust = (
        db.query(InsCustomer)
        .filter(
            InsCustomer.id == customer_id,
            InsCustomer.source_agency_id == agency_id,
        )
        .first()
    )
    if not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance customer not found.")
    return cust


def _get_agency_member_or_404(db: Session, agency_id: UUID, member_id: UUID) -> InsMember:
    member = (
        db.query(InsMember)
        .join(InsCustomer, InsMember.customer_id == InsCustomer.id)
        .filter(
            InsMember.id == member_id,
            InsCustomer.source_agency_id == agency_id,
        )
        .first()
    )
    if not member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insured member not found.")
    return member


def _get_agency_lead_or_404(db: Session, agency_id: UUID, lead_id: UUID) -> InsLead:
    lead = (
        db.query(InsLead)
        .filter(
            InsLead.id == lead_id,
            InsLead.agency_id == agency_id,
        )
        .first()
    )
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance lead not found.")
    return lead


def _serialize_agency_member(db: Session, member: InsMember) -> dict:
    cond_count = (
        db.query(func.count(InsMemberCondition.id))
        .filter(
            InsMemberCondition.tenant_id == member.tenant_id,
            InsMemberCondition.member_id == member.id,
        )
        .scalar()
        or 0
    )
    return {
        "id": member.id,
        "tenant_id": member.tenant_id,
        "customer_id": member.customer_id,
        "full_name": member.full_name,
        "relation": member.relation,
        "dob": member.dob,
        "gender": member.gender,
        "height_cm": member.height_cm,
        "weight_kg": member.weight_kg,
        "is_smoker": member.is_smoker,
        "has_declared_conditions": cond_count > 0,
        "conditions_count": int(cond_count),
        "created_at": member.created_at,
        "updated_at": member.updated_at,
    }


# ─── Plans Available To Me ──────────────────────────────────────────────────
def list_available_plans(
    db: Session,
    agency_ctx: dict,
    *,
    company_tenant_id: UUID | None = None,
    plan_type: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    agency_id: UUID = agency_ctx["agency_id"]
    today = date.today()

    conn_q = db.query(CompanyAgencyConnection).filter(
        CompanyAgencyConnection.agency_id == agency_id,
        CompanyAgencyConnection.status == "Active",
        CompanyAgencyConnection.can_sale.is_(True),
    )
    if company_tenant_id is not None:
        conn_q = conn_q.filter(CompanyAgencyConnection.company_tenant_id == company_tenant_id)
    conns = conn_q.all()
    if not conns:
        return {"items": [], "total": 0, "page": page, "page_size": page_size, "pages": 1}

    allowed_conn_ids: list[UUID] = []
    tenant_names: dict[UUID, str] = {}
    for c in conns:
        try:
            assert_tenant_modules_enabled(db, c.company_tenant_id, ("catalog", "agency_channel"))
        except HTTPException:
            continue
        allowed_conn_ids.append(c.id)
        t = db.query(Tenant).filter(Tenant.id == c.company_tenant_id).first()
        if t:
            tenant_names[c.company_tenant_id] = t.name

    if not allowed_conn_ids:
        return {"items": [], "total": 0, "page": page, "page_size": page_size, "pages": 1}

    q = (
        db.query(InsPlan, InsAgencyPlanCommission)
        .join(InsAgencyPlanCommission, InsAgencyPlanCommission.plan_id == InsPlan.id)
        .filter(
            InsAgencyPlanCommission.company_agency_connection_id.in_(allowed_conn_ids),
            InsAgencyPlanCommission.is_active.is_(True),
            InsAgencyPlanCommission.effective_from <= today,
            or_(
                InsAgencyPlanCommission.effective_to.is_(None),
                InsAgencyPlanCommission.effective_to >= today,
            ),
            InsPlan.status == "active",
            InsPlan.is_active.is_(True),
        )
    )
    if plan_type:
        q = q.filter(InsPlan.plan_type == plan_type)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(or_(InsPlan.name.ilike(term), InsPlan.plan_code.ilike(term)))

    total = q.count()
    rows = q.order_by(InsPlan.name.asc()).offset((page - 1) * page_size).limit(page_size).all()
    pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    items = [
        {
            "plan_id": plan.id,
            "company_tenant_id": plan.tenant_id,
            "company_name": tenant_names.get(plan.tenant_id, ""),
            "company_agency_connection_id": comm.company_agency_connection_id,
            "name": plan.name,
            "plan_code": plan.plan_code,
            "plan_type": plan.plan_type,
            "min_entry_age": plan.min_entry_age,
            "max_entry_age": plan.max_entry_age,
            "sum_insured_options": plan.sum_insured_options,
            "tenure_options": plan.tenure_options,
            "copay_percent": plan.copay_percent,
            "gst_percent": plan.gst_percent,
            "first_year_percent": comm.first_year_percent,
            "renewal_percent": comm.renewal_percent,
            "effective_from": comm.effective_from,
            "effective_to": comm.effective_to,
        }
        for plan, comm in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages}


# ─── Agency Customers ───────────────────────────────────────────────────────
def list_agency_customers(
    db: Session,
    agency_ctx: dict,
    *,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    agency_id: UUID = agency_ctx["agency_id"]
    q = db.query(InsCustomer).filter(InsCustomer.source_agency_id == agency_id)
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


def get_agency_customer(db: Session, agency_ctx: dict, customer_id: UUID) -> InsCustomer:
    cust = _get_agency_customer_or_404(db, agency_ctx["agency_id"], customer_id)
    _ensure_insurer_modules(db, cust.tenant_id)
    return cust


def create_agency_customer(
    db: Session, agency_ctx: dict, data: AgencyInsCustomerCreate
) -> InsCustomer:
    agency_id: UUID = agency_ctx["agency_id"]
    conn = _resolve_active_connection(db, agency_id, data.connection_id)
    _ensure_insurer_modules(db, conn.company_tenant_id)
    source_user_id = _resolve_agency_user_id(db, agency_ctx)

    payload = data.model_dump(exclude={"connection_id"})
    return crm_svc.create_customer(
        db,
        conn.company_tenant_id,
        source_user_id,
        InsCustomerCreate(**payload),
        forced_source_agency_id=agency_id,
        forced_source_user_id=source_user_id,
    )


def update_agency_customer(
    db: Session, agency_ctx: dict, customer_id: UUID, data: AgencyInsCustomerUpdate
) -> InsCustomer:
    agency_id: UUID = agency_ctx["agency_id"]
    cust = _get_agency_customer_or_404(db, agency_id, customer_id)
    _resolve_active_connection_for_tenant(db, agency_id, cust.tenant_id)
    _ensure_insurer_modules(db, cust.tenant_id)
    source_user_id = _resolve_agency_user_id(db, agency_ctx)
    return crm_svc.update_customer(
        db,
        cust.tenant_id,
        source_user_id,
        cust.id,
        InsCustomerUpdate(**data.model_dump(exclude_unset=True)),
    )


def _resolve_active_connection_for_tenant(
    db: Session, agency_id: UUID, company_tenant_id: UUID
) -> CompanyAgencyConnection:
    conn = (
        db.query(CompanyAgencyConnection)
        .filter(
            CompanyAgencyConnection.agency_id == agency_id,
            CompanyAgencyConnection.company_tenant_id == company_tenant_id,
        )
        .first()
    )
    if not conn or conn.status != "Active" or not conn.can_sale:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agency connection to this insurer is not active or sale permission is disabled.",
        )
    return conn


# ─── Agency Members (No medical details exposed) ────────────────────────────
def list_agency_members(
    db: Session,
    agency_ctx: dict,
    *,
    customer_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    agency_id: UUID = agency_ctx["agency_id"]
    q = (
        db.query(InsMember)
        .join(InsCustomer, InsMember.customer_id == InsCustomer.id)
        .filter(InsCustomer.source_agency_id == agency_id)
    )
    if customer_id is not None:
        _get_agency_customer_or_404(db, agency_id, customer_id)
        q = q.filter(InsMember.customer_id == customer_id)
    page_data = _paginate(q.order_by(InsMember.created_at.asc()), page, page_size)
    page_data["items"] = [_serialize_agency_member(db, m) for m in page_data["items"]]
    return page_data


def create_agency_member(db: Session, agency_ctx: dict, data: AgencyInsMemberCreate) -> dict:
    agency_id: UUID = agency_ctx["agency_id"]
    cust = _get_agency_customer_or_404(db, agency_id, data.customer_id)
    _resolve_active_connection_for_tenant(db, agency_id, cust.tenant_id)
    _ensure_insurer_modules(db, cust.tenant_id)
    source_user_id = _resolve_agency_user_id(db, agency_ctx)
    member = crm_svc.create_member(db, cust.tenant_id, source_user_id, InsMemberCreate(**data.model_dump()))
    return _serialize_agency_member(db, member)


def update_agency_member(
    db: Session, agency_ctx: dict, member_id: UUID, data: AgencyInsMemberUpdate
) -> dict:
    agency_id: UUID = agency_ctx["agency_id"]
    member = _get_agency_member_or_404(db, agency_id, member_id)
    _resolve_active_connection_for_tenant(db, agency_id, member.tenant_id)
    _ensure_insurer_modules(db, member.tenant_id)
    source_user_id = _resolve_agency_user_id(db, agency_ctx)
    updated = crm_svc.update_member(
        db, member.tenant_id, source_user_id, member.id, InsMemberUpdate(**data.model_dump(exclude_unset=True))
    )
    return _serialize_agency_member(db, updated)


# ─── Agency Leads ───────────────────────────────────────────────────────────
def list_agency_leads(
    db: Session,
    agency_ctx: dict,
    *,
    lead_status: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    agency_id: UUID = agency_ctx["agency_id"]
    q = db.query(InsLead).filter(InsLead.agency_id == agency_id)
    if lead_status:
        q = q.filter(InsLead.status == lead_status)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(InsLead.lead_number.ilike(term))
    return _paginate(q.order_by(InsLead.created_at.desc()), page, page_size)


def get_agency_lead(db: Session, agency_ctx: dict, lead_id: UUID) -> InsLead:
    lead = _get_agency_lead_or_404(db, agency_ctx["agency_id"], lead_id)
    _ensure_insurer_modules(db, lead.tenant_id)
    return lead


def create_agency_lead(db: Session, agency_ctx: dict, data: AgencyInsLeadCreate) -> InsLead:
    agency_id: UUID = agency_ctx["agency_id"]
    conn = _resolve_active_connection(db, agency_id, data.connection_id)
    _ensure_insurer_modules(db, conn.company_tenant_id)
    _ensure_active_commission_for_plan(db, conn, data.interested_plan_id)

    cust: InsCustomer | None = None
    if data.customer_id is not None:
        cust = _get_agency_customer_or_404(db, agency_id, data.customer_id)
        if cust.tenant_id != conn.company_tenant_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance customer not found.")

    # Dedupe existing core Lead on email or phone (same rule as convert_lead) before counting quota
    core_lead: Lead | None = None
    if cust and cust.email:
        core_lead = (
            db.query(Lead)
            .filter(
                Lead.tenant_id == conn.company_tenant_id,
                func.lower(Lead.email) == cust.email.strip().lower(),
            )
            .first()
        )
    if core_lead is None and cust and cust.phone:
        core_lead = (
            db.query(Lead)
            .filter(
                Lead.tenant_id == conn.company_tenant_id,
                Lead.phone == cust.phone.strip(),
            )
            .first()
        )

    if core_lead is None:
        enforce_plan_record_limit(db, conn.company_tenant_id, "leads")
        core_lead = Lead(
            tenant_id=conn.company_tenant_id,
            full_name=cust.full_name if cust else "Agency Insurance Enquiry",
            email=cust.email.strip() if cust and cust.email else None,
            phone=cust.phone.strip() if cust and cust.phone else None,
            source="agency",
            status="New",
            custom_fields={"agency_id": str(agency_id), "connection_id": str(conn.id)},
        )
        db.add(core_lead)
        db.flush()

    source_user_id = _resolve_agency_user_id(db, agency_ctx)
    payload = data.model_dump(exclude={"connection_id"})
    return crm_svc.create_lead(
        db,
        conn.company_tenant_id,
        source_user_id,
        InsLeadCreate(source="agency", **payload),
        forced_agency_id=agency_id,
        core_lead_id=core_lead.id,
    )


def update_agency_lead(
    db: Session, agency_ctx: dict, lead_id: UUID, data: AgencyInsLeadUpdate
) -> InsLead:
    agency_id: UUID = agency_ctx["agency_id"]
    lead = _get_agency_lead_or_404(db, agency_id, lead_id)
    _resolve_active_connection_for_tenant(db, agency_id, lead.tenant_id)
    _ensure_insurer_modules(db, lead.tenant_id)
    source_user_id = _resolve_agency_user_id(db, agency_ctx)
    return crm_svc.update_lead(
        db, lead.tenant_id, source_user_id, lead.id, InsLeadUpdate(**data.model_dump(exclude_unset=True))
    )


def change_agency_lead_status(
    db: Session, agency_ctx: dict, lead_id: UUID, data: AgencyInsLeadStatusChange
) -> InsLead:
    agency_id: UUID = agency_ctx["agency_id"]
    lead = _get_agency_lead_or_404(db, agency_id, lead_id)
    _resolve_active_connection_for_tenant(db, agency_id, lead.tenant_id)
    _ensure_insurer_modules(db, lead.tenant_id)
    source_user_id = _resolve_agency_user_id(db, agency_ctx)
    return crm_svc.change_lead_status(
        db, lead.tenant_id, source_user_id, lead.id, InsLeadStatusChange(**data.model_dump())
    )


def list_agency_lead_members(
    db: Session, agency_ctx: dict, lead_id: UUID, page: int = 1, page_size: int = 50
) -> dict:
    lead = _get_agency_lead_or_404(db, agency_ctx["agency_id"], lead_id)
    _ensure_insurer_modules(db, lead.tenant_id)
    return crm_svc.list_lead_members(db, lead.tenant_id, lead.id, page=page, page_size=page_size)


def add_agency_lead_member(
    db: Session, agency_ctx: dict, lead_id: UUID, member_id: UUID
) -> InsLeadMember:
    agency_id: UUID = agency_ctx["agency_id"]
    lead = _get_agency_lead_or_404(db, agency_id, lead_id)
    _resolve_active_connection_for_tenant(db, agency_id, lead.tenant_id)
    _ensure_insurer_modules(db, lead.tenant_id)
    _get_agency_member_or_404(db, agency_id, member_id)
    source_user_id = _resolve_agency_user_id(db, agency_ctx)
    return crm_svc.add_lead_member(db, lead.tenant_id, source_user_id, lead.id, member_id)


def remove_agency_lead_member(
    db: Session, agency_ctx: dict, lead_id: UUID, member_id: UUID
) -> None:
    agency_id: UUID = agency_ctx["agency_id"]
    lead = _get_agency_lead_or_404(db, agency_id, lead_id)
    _resolve_active_connection_for_tenant(db, agency_id, lead.tenant_id)
    _ensure_insurer_modules(db, lead.tenant_id)
    source_user_id = _resolve_agency_user_id(db, agency_ctx)
    crm_svc.remove_lead_member(db, lead.tenant_id, source_user_id, lead.id, member_id)


def list_agency_lead_activities(
    db: Session, agency_ctx: dict, lead_id: UUID, page: int = 1, page_size: int = 20
) -> dict:
    lead = _get_agency_lead_or_404(db, agency_ctx["agency_id"], lead_id)
    _ensure_insurer_modules(db, lead.tenant_id)
    return crm_svc.list_lead_activities(db, lead.tenant_id, lead.id, page=page, page_size=page_size)


def create_agency_lead_activity(
    db: Session, agency_ctx: dict, lead_id: UUID, data: AgencyInsLeadActivityCreate
) -> InsLeadActivity:
    agency_id: UUID = agency_ctx["agency_id"]
    lead = _get_agency_lead_or_404(db, agency_id, lead_id)
    _resolve_active_connection_for_tenant(db, agency_id, lead.tenant_id)
    _ensure_insurer_modules(db, lead.tenant_id)
    source_user_id = _resolve_agency_user_id(db, agency_ctx)
    return crm_svc.create_lead_activity(
        db, lead.tenant_id, source_user_id, lead.id, InsLeadActivityCreate(**data.model_dump())
    )
