"""Tenant-side Health Insurance Customers, Members, Conditions, and Leads routes (Checkpoint 2B)."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.industry_modules import require_enabled_module
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.schemas.insurance_catalog import PaginatedResponse
from app.schemas.insurance_crm import (
    InsCustomerCreate,
    InsCustomerResponse,
    InsCustomerUpdate,
    InsLeadActivityCreate,
    InsLeadActivityResponse,
    InsLeadActivityUpdate,
    InsLeadCreate,
    InsLeadMemberCreate,
    InsLeadMemberResponse,
    InsLeadReopenRequest,
    InsLeadResponse,
    InsLeadStatusChange,
    InsLeadUpdate,
    InsMemberConditionCreate,
    InsMemberConditionResponse,
    InsMemberConditionUpdate,
    InsMemberCreate,
    InsMemberResponse,
    InsMemberUpdate,
)
from app.services import insurance_crm_service as svc

router = APIRouter(prefix="/api/v1/insurance", tags=["Health Insurance CRM"])
customers_router = APIRouter(dependencies=[Depends(require_enabled_module("customers"))])
leads_router = APIRouter(dependencies=[Depends(require_enabled_module("leads"))])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _tenant_user(current_user: dict) -> tuple[UUID, UUID]:
    try:
        return UUID(str(current_user["tenant_id"])), UUID(str(current_user["user_id"]))
    except (KeyError, ValueError, TypeError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user or tenant context.")


# ─── Customers ──────────────────────────────────────────────────────────────
@customers_router.get(
    "/customers",
    response_model=PaginatedResponse[InsCustomerResponse],
    dependencies=[Depends(require_permission("ins_customer.view"))],
)
@limiter.limit("60/minute")
def list_customers(
    request: Request,
    response: Response,
    search: str | None = Query(default=None),
    kyc_status: str | None = Query(default=None),
    city_tier: int | None = Query(default=None, ge=1, le=3),
    source_agency_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_customers(
        db,
        tenant_id,
        search=search,
        kyc_status=kyc_status,
        city_tier=city_tier,
        source_agency_id=source_agency_id,
        page=page,
        page_size=page_size,
    )


@customers_router.get(
    "/customers/{customer_id}",
    response_model=InsCustomerResponse,
    dependencies=[Depends(require_permission("ins_customer.view"))],
)
@limiter.limit("60/minute")
def get_customer(
    request: Request,
    response: Response,
    customer_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.get_customer(db, tenant_id, customer_id)


@customers_router.post(
    "/customers",
    response_model=InsCustomerResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_customer.create"))],
)
@limiter.limit("30/minute")
def create_customer(
    request: Request,
    response: Response,
    payload: InsCustomerCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_customer(db, tenant_id, user_id, payload)


@customers_router.patch(
    "/customers/{customer_id}",
    response_model=InsCustomerResponse,
    dependencies=[Depends(require_permission("ins_customer.update"))],
)
@limiter.limit("30/minute")
def update_customer(
    request: Request,
    response: Response,
    customer_id: UUID,
    payload: InsCustomerUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_customer(db, tenant_id, user_id, customer_id, payload)


@customers_router.delete(
    "/customers/{customer_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("ins_customer.delete"))],
)
@limiter.limit("30/minute")
def delete_customer(
    request: Request,
    response: Response,
    customer_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    svc.delete_customer(db, tenant_id, user_id, customer_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─── Members ────────────────────────────────────────────────────────────────
@customers_router.get(
    "/members",
    response_model=PaginatedResponse[InsMemberResponse],
    dependencies=[Depends(require_permission("ins_member.view"))],
)
@limiter.limit("60/minute")
def list_members(
    request: Request,
    response: Response,
    customer_id: UUID | None = Query(default=None),
    relation: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_members(
        db,
        tenant_id,
        customer_id=customer_id,
        relation=relation,
        page=page,
        page_size=page_size,
    )


@customers_router.post(
    "/members",
    response_model=InsMemberResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_member.create"))],
)
@limiter.limit("30/minute")
def create_member(
    request: Request,
    response: Response,
    payload: InsMemberCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_member(db, tenant_id, user_id, payload)


@customers_router.patch(
    "/members/{member_id}",
    response_model=InsMemberResponse,
    dependencies=[Depends(require_permission("ins_member.update"))],
)
@limiter.limit("30/minute")
def update_member(
    request: Request,
    response: Response,
    member_id: UUID,
    payload: InsMemberUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_member(db, tenant_id, user_id, member_id, payload)


@customers_router.delete(
    "/members/{member_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("ins_member.delete"))],
)
@limiter.limit("30/minute")
def delete_member(
    request: Request,
    response: Response,
    member_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    svc.delete_member(db, tenant_id, user_id, member_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─── Member Conditions (Admin & Underwriter Only) ───────────────────────────
@customers_router.get(
    "/conditions",
    response_model=PaginatedResponse[InsMemberConditionResponse],
    dependencies=[Depends(require_permission("ins_condition.view"))],
)
@limiter.limit("60/minute")
def list_conditions(
    request: Request,
    response: Response,
    member_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_conditions(db, tenant_id, member_id=member_id, page=page, page_size=page_size)


@customers_router.post(
    "/conditions",
    response_model=InsMemberConditionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_condition.create"))],
)
@limiter.limit("30/minute")
def create_condition(
    request: Request,
    response: Response,
    payload: InsMemberConditionCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_condition(db, tenant_id, user_id, payload)


@customers_router.patch(
    "/conditions/{condition_id}",
    response_model=InsMemberConditionResponse,
    dependencies=[Depends(require_permission("ins_condition.update"))],
)
@limiter.limit("30/minute")
def update_condition(
    request: Request,
    response: Response,
    condition_id: UUID,
    payload: InsMemberConditionUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_condition(db, tenant_id, user_id, condition_id, payload)


@customers_router.delete(
    "/conditions/{condition_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("ins_condition.delete"))],
)
@limiter.limit("30/minute")
def delete_condition(
    request: Request,
    response: Response,
    condition_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    svc.delete_condition(db, tenant_id, user_id, condition_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─── Leads ──────────────────────────────────────────────────────────────────
@leads_router.get(
    "/leads",
    response_model=PaginatedResponse[InsLeadResponse],
    dependencies=[Depends(require_permission("ins_lead.view"))],
)
@limiter.limit("60/minute")
def list_leads(
    request: Request,
    response: Response,
    lead_status: str | None = Query(default=None, alias="status"),
    source: str | None = Query(default=None),
    agency_id: UUID | None = Query(default=None),
    assigned_to: UUID | None = Query(default=None),
    priority: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_leads(
        db,
        tenant_id,
        lead_status=lead_status,
        source=source,
        agency_id=agency_id,
        assigned_to=assigned_to,
        priority=priority,
        search=search,
        page=page,
        page_size=page_size,
    )


@leads_router.get(
    "/leads/by-agency",
    response_model=PaginatedResponse[InsLeadResponse],
    dependencies=[Depends(require_permission("ins_lead.view"))],
)
@limiter.limit("60/minute")
def list_agency_leads(
    request: Request,
    response: Response,
    agency_id: UUID | None = Query(default=None),
    lead_status: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_leads(
        db,
        tenant_id,
        lead_status=lead_status,
        agency_id=agency_id,
        only_agency_leads=True,
        page=page,
        page_size=page_size,
    )


@leads_router.get(
    "/leads/{lead_id}",
    response_model=InsLeadResponse,
    dependencies=[Depends(require_permission("ins_lead.view"))],
)
@limiter.limit("60/minute")
def get_lead(
    request: Request,
    response: Response,
    lead_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.get_lead(db, tenant_id, lead_id)


@leads_router.post(
    "/leads",
    response_model=InsLeadResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_lead.create"))],
)
@limiter.limit("30/minute")
def create_lead(
    request: Request,
    response: Response,
    payload: InsLeadCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_lead(db, tenant_id, user_id, payload)


@leads_router.patch(
    "/leads/{lead_id}",
    response_model=InsLeadResponse,
    dependencies=[Depends(require_permission("ins_lead.update"))],
)
@limiter.limit("30/minute")
def update_lead(
    request: Request,
    response: Response,
    lead_id: UUID,
    payload: InsLeadUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_lead(db, tenant_id, user_id, lead_id, payload)


@leads_router.post(
    "/leads/{lead_id}/status",
    response_model=InsLeadResponse,
    dependencies=[Depends(require_permission("ins_lead.update"))],
)
@limiter.limit("30/minute")
def change_lead_status(
    request: Request,
    response: Response,
    lead_id: UUID,
    payload: InsLeadStatusChange,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.change_lead_status(db, tenant_id, user_id, lead_id, payload)


@leads_router.post(
    "/leads/{lead_id}/reopen",
    response_model=InsLeadResponse,
    dependencies=[Depends(require_permission("ins_lead.update"))],
)
@limiter.limit("30/minute")
def reopen_lead(
    request: Request,
    response: Response,
    lead_id: UUID,
    payload: InsLeadReopenRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    is_admin = str(current_user.get("role") or "") in {"Tenant Owner", "Tenant Admin"}
    return svc.reopen_lead(db, tenant_id, user_id, is_admin, lead_id, payload)


@leads_router.delete(
    "/leads/{lead_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("ins_lead.delete"))],
)
@limiter.limit("30/minute")
def delete_lead(
    request: Request,
    response: Response,
    lead_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    svc.delete_lead(db, tenant_id, user_id, lead_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─── Lead Members ───────────────────────────────────────────────────────────
@leads_router.get(
    "/leads/{lead_id}/members",
    response_model=PaginatedResponse[InsLeadMemberResponse],
    dependencies=[Depends(require_permission("ins_lead.view"))],
)
@limiter.limit("60/minute")
def list_lead_members(
    request: Request,
    response: Response,
    lead_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_lead_members(db, tenant_id, lead_id, page=page, page_size=page_size)


@leads_router.post(
    "/leads/{lead_id}/members",
    response_model=InsLeadMemberResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_lead.update"))],
)
@limiter.limit("30/minute")
def add_lead_member(
    request: Request,
    response: Response,
    lead_id: UUID,
    payload: InsLeadMemberCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.add_lead_member(db, tenant_id, user_id, lead_id, payload.member_id)


@leads_router.delete(
    "/leads/{lead_id}/members/{member_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("ins_lead.update"))],
)
@limiter.limit("30/minute")
def remove_lead_member(
    request: Request,
    response: Response,
    lead_id: UUID,
    member_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    svc.remove_lead_member(db, tenant_id, user_id, lead_id, member_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─── Lead Activities (Timeline) ─────────────────────────────────────────────
@leads_router.get(
    "/leads/{lead_id}/activities",
    response_model=PaginatedResponse[InsLeadActivityResponse],
    dependencies=[Depends(require_permission("ins_lead.view"))],
)
@limiter.limit("60/minute")
def list_lead_activities(
    request: Request,
    response: Response,
    lead_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_lead_activities(db, tenant_id, lead_id, page=page, page_size=page_size)


@leads_router.post(
    "/leads/{lead_id}/activities",
    response_model=InsLeadActivityResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_lead.update"))],
)
@limiter.limit("30/minute")
def create_lead_activity(
    request: Request,
    response: Response,
    lead_id: UUID,
    payload: InsLeadActivityCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_lead_activity(db, tenant_id, user_id, lead_id, payload)


@leads_router.patch(
    "/leads/{lead_id}/activities/{activity_id}",
    response_model=InsLeadActivityResponse,
    dependencies=[Depends(require_permission("ins_lead.update"))],
)
@limiter.limit("30/minute")
def update_lead_activity(
    request: Request,
    response: Response,
    lead_id: UUID,
    activity_id: UUID,
    payload: InsLeadActivityUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_lead_activity(db, tenant_id, user_id, lead_id, activity_id, payload)


@leads_router.delete(
    "/leads/{lead_id}/activities/{activity_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("ins_lead.update"))],
)
@limiter.limit("30/minute")
def delete_lead_activity(
    request: Request,
    response: Response,
    lead_id: UUID,
    activity_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    svc.delete_lead_activity(db, tenant_id, user_id, lead_id, activity_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


from app.schemas.term_life import PortalUserStatusResponse, PortalUserStatusUpdate  # noqa: E402


@customers_router.post(
    "/portal-users/{portal_user_id}/status",
    response_model=PortalUserStatusResponse,
    dependencies=[Depends(require_permission("portal_user.manage_status"))],
)
@limiter.limit("30/minute")
def update_portal_user_status(
    request: Request,
    response: Response,
    portal_user_id: UUID,
    payload: PortalUserStatusUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    from app.models.customer_portal import CustomerPortalSession, CustomerPortalUser
    from app.services.audit_service import log_audit

    tenant_id, user_id = _tenant_user(current_user)
    portal_user = (
        db.query(CustomerPortalUser)
        .filter(
            CustomerPortalUser.id == portal_user_id,
            CustomerPortalUser.tenant_id == tenant_id,
        )
        .first()
    )
    if not portal_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer portal user not found.")

    prev_status = portal_user.status
    portal_user.status = "Active" if payload.is_active else "Inactive"
    if not payload.is_active:
        (
            db.query(CustomerPortalSession)
            .filter(
                CustomerPortalSession.portal_user_id == portal_user.id,
                CustomerPortalSession.tenant_id == tenant_id,
                CustomerPortalSession.revoked.is_(False),
            )
            .update({"revoked": True}, synchronize_session=False)
        )
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "customer_portal_users",
        portal_user.id,
        f"Changed portal user status {prev_status} -> {portal_user.status} (reason={payload.reason.strip()}).",
    )
    db.commit()
    db.refresh(portal_user)
    return PortalUserStatusResponse(
        id=portal_user.id,
        tenant_id=portal_user.tenant_id,
        status=portal_user.status,
        is_active=(portal_user.status == "Active"),
        reason=payload.reason.strip(),
    )


router.include_router(customers_router)
router.include_router(leads_router)
