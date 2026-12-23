"""Cross-vertical Insurance Grievance & Customer Appeals routes (Staff + Portal)."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.industry_modules import assert_tenant_modules_enabled, require_enabled_module
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.routes.customer_portal import require_portal_user
from app.schemas.insurance_grievance import (
    InsGrievanceAssignRequest,
    InsGrievanceCreate,
    InsGrievancePaginatedResponse,
    InsGrievanceResolveRequest,
    InsGrievanceResponse,
    InsGrievanceTransitionRequest,
)
from app.services import insurance_grievance_service as svc
from app.services import insurance_portal_service as ins_portal_svc

router = APIRouter(
    prefix="/api/v1/insurance/grievances",
    tags=["Insurance Grievances & Appeals"],
    dependencies=[Depends(require_enabled_module("customers"))],
)

portal_router = APIRouter(
    prefix="/api/v1/customer-portal/insurance/grievances",
    tags=["Customer Portal — Insurance Grievances"],
)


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


def _portal_ctx(portal: dict) -> tuple[UUID, UUID, UUID]:
    try:
        return UUID(str(portal["tenant_id"])), UUID(str(portal["portal_user_id"])), UUID(str(portal["contact_id"]))
    except (KeyError, ValueError, TypeError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid portal session.")


# ─── Staff Endpoints ────────────────────────────────────────────────────────
@router.post(
    "",
    response_model=InsGrievanceResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_grievance.create"))],
)
@limiter.limit("30/minute")
def create_grievance(
    request: Request,
    response: Response,
    payload: InsGrievanceCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_grievance(db, tenant_id, user_id, payload)


@router.get(
    "",
    response_model=InsGrievancePaginatedResponse[InsGrievanceResponse],
    dependencies=[Depends(require_permission("ins_grievance.view"))],
)
@limiter.limit("60/minute")
def list_grievances(
    request: Request,
    response: Response,
    status_filter: str | None = Query(default=None, alias="status"),
    vertical: str | None = Query(default=None),
    category: str | None = Query(default=None),
    customer_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_grievances(
        db,
        tenant_id,
        status_filter=status_filter,
        vertical=vertical,
        category=category,
        customer_id=customer_id,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{grievance_id}",
    response_model=InsGrievanceResponse,
    dependencies=[Depends(require_permission("ins_grievance.view"))],
)
@limiter.limit("60/minute")
def get_grievance(
    request: Request,
    response: Response,
    grievance_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.get_grievance(db, tenant_id, grievance_id)


@router.post(
    "/{grievance_id}/assign",
    response_model=InsGrievanceResponse,
    dependencies=[Depends(require_permission("ins_grievance.update"))],
)
@limiter.limit("30/minute")
def assign_officer(
    request: Request,
    response: Response,
    grievance_id: UUID,
    payload: InsGrievanceAssignRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.assign_officer(db, tenant_id, user_id, grievance_id, payload.assigned_officer_id)


@router.post(
    "/{grievance_id}/transition",
    response_model=InsGrievanceResponse,
    dependencies=[Depends(require_permission("ins_grievance.update"))],
)
@limiter.limit("30/minute")
def transition_status(
    request: Request,
    response: Response,
    grievance_id: UUID,
    payload: InsGrievanceTransitionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.transition_status(db, tenant_id, user_id, grievance_id, payload)


@router.post(
    "/{grievance_id}/resolve",
    response_model=InsGrievanceResponse,
    dependencies=[Depends(require_permission("ins_grievance.resolve"))],
)
@limiter.limit("30/minute")
def resolve_grievance(
    request: Request,
    response: Response,
    grievance_id: UUID,
    payload: InsGrievanceResolveRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.resolve_grievance(db, tenant_id, user_id, grievance_id, payload)


@router.post(
    "/{grievance_id}/close",
    response_model=InsGrievanceResponse,
    dependencies=[Depends(require_permission("ins_grievance.resolve"))],
)
@limiter.limit("30/minute")
def close_grievance(
    request: Request,
    response: Response,
    grievance_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.close_grievance(db, tenant_id, user_id, grievance_id)


# ─── Customer Portal Endpoints ──────────────────────────────────────────────
@portal_router.post("", response_model=InsGrievanceResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
def portal_create_grievance(
    request: Request,
    response: Response,
    payload: InsGrievanceCreate,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return svc.create_grievance(
        db,
        tenant_id,
        None,
        payload,
        source_override="portal",
        customer_id_override=customer.id,
    )


@portal_router.get("", response_model=InsGrievancePaginatedResponse[InsGrievanceResponse])
@limiter.limit("60/minute")
def portal_list_grievances(
    request: Request,
    response: Response,
    status_filter: str | None = Query(default=None, alias="status"),
    vertical: str | None = Query(default=None),
    category: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return svc.list_grievances(
        db,
        tenant_id,
        status_filter=status_filter,
        vertical=vertical,
        category=category,
        customer_id=customer.id,
        page=page,
        page_size=page_size,
    )


@portal_router.get("/{grievance_id}", response_model=InsGrievanceResponse)
@limiter.limit("60/minute")
def portal_get_grievance(
    request: Request,
    response: Response,
    grievance_id: UUID,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return svc.get_grievance(db, tenant_id, grievance_id, customer_id=customer.id)
