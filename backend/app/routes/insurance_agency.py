"""Partner Agency Health Insurance routes (Checkpoint 2C)."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.agency_auth import require_agency_actor
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.schemas.insurance_agency import (
    AgencyInsCustomerCreate,
    AgencyInsCustomerResponse,
    AgencyInsCustomerUpdate,
    AgencyInsLeadActivityCreate,
    AgencyInsLeadCreate,
    AgencyInsLeadStatusChange,
    AgencyInsLeadUpdate,
    AgencyInsMemberCreate,
    AgencyInsMemberResponse,
    AgencyInsMemberUpdate,
    AgencyInsPlanResponse,
)
from app.schemas.insurance_catalog import PaginatedResponse
from app.schemas.insurance_crm import (
    InsLeadActivityResponse,
    InsLeadMemberCreate,
    InsLeadMemberResponse,
    InsLeadResponse,
)
from app.services import insurance_agency_service as svc

router = APIRouter(
    prefix="/api/v1/agency/insurance",
    tags=["Partner Agency Health Insurance"],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ─── Plans Available To Me ──────────────────────────────────────────────────
@router.get("/plans", response_model=PaginatedResponse[AgencyInsPlanResponse])
@limiter.limit("60/minute")
def list_available_plans(
    request: Request,
    response: Response,
    company_tenant_id: UUID | None = Query(default=None),
    plan_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.list_available_plans(
        db,
        agency_ctx,
        company_tenant_id=company_tenant_id,
        plan_type=plan_type,
        search=search,
        page=page,
        page_size=page_size,
    )


# ─── Agency Customers ───────────────────────────────────────────────────────
@router.get("/customers", response_model=PaginatedResponse[AgencyInsCustomerResponse])
@limiter.limit("60/minute")
def list_agency_customers(
    request: Request,
    response: Response,
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.list_agency_customers(db, agency_ctx, search=search, page=page, page_size=page_size)


@router.get("/customers/{customer_id}", response_model=AgencyInsCustomerResponse)
@limiter.limit("60/minute")
def get_agency_customer(
    request: Request,
    response: Response,
    customer_id: UUID,
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.get_agency_customer(db, agency_ctx, customer_id)


@router.post("/customers", response_model=AgencyInsCustomerResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
def create_agency_customer(
    request: Request,
    response: Response,
    payload: AgencyInsCustomerCreate,
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.create_agency_customer(db, agency_ctx, payload)


@router.patch("/customers/{customer_id}", response_model=AgencyInsCustomerResponse)
@limiter.limit("30/minute")
def update_agency_customer(
    request: Request,
    response: Response,
    customer_id: UUID,
    payload: AgencyInsCustomerUpdate,
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.update_agency_customer(db, agency_ctx, customer_id, payload)


# ─── Agency Members (Condition counts/flags only) ───────────────────────────
@router.get("/members", response_model=PaginatedResponse[AgencyInsMemberResponse])
@limiter.limit("60/minute")
def list_agency_members(
    request: Request,
    response: Response,
    customer_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.list_agency_members(db, agency_ctx, customer_id=customer_id, page=page, page_size=page_size)


@router.post("/members", response_model=AgencyInsMemberResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
def create_agency_member(
    request: Request,
    response: Response,
    payload: AgencyInsMemberCreate,
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.create_agency_member(db, agency_ctx, payload)


@router.patch("/members/{member_id}", response_model=AgencyInsMemberResponse)
@limiter.limit("30/minute")
def update_agency_member(
    request: Request,
    response: Response,
    member_id: UUID,
    payload: AgencyInsMemberUpdate,
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.update_agency_member(db, agency_ctx, member_id, payload)


# ─── Agency Leads ───────────────────────────────────────────────────────────
@router.get("/leads", response_model=PaginatedResponse[InsLeadResponse])
@limiter.limit("60/minute")
def list_agency_leads(
    request: Request,
    response: Response,
    lead_status: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.list_agency_leads(db, agency_ctx, lead_status=lead_status, search=search, page=page, page_size=page_size)


@router.get("/leads/{lead_id}", response_model=InsLeadResponse)
@limiter.limit("60/minute")
def get_agency_lead(
    request: Request,
    response: Response,
    lead_id: UUID,
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.get_agency_lead(db, agency_ctx, lead_id)


@router.post("/leads", response_model=InsLeadResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
def create_agency_lead(
    request: Request,
    response: Response,
    payload: AgencyInsLeadCreate,
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.create_agency_lead(db, agency_ctx, payload)


@router.patch("/leads/{lead_id}", response_model=InsLeadResponse)
@limiter.limit("30/minute")
def update_agency_lead(
    request: Request,
    response: Response,
    lead_id: UUID,
    payload: AgencyInsLeadUpdate,
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.update_agency_lead(db, agency_ctx, lead_id, payload)


@router.post("/leads/{lead_id}/status", response_model=InsLeadResponse)
@limiter.limit("30/minute")
def change_agency_lead_status(
    request: Request,
    response: Response,
    lead_id: UUID,
    payload: AgencyInsLeadStatusChange,
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.change_agency_lead_status(db, agency_ctx, lead_id, payload)


@router.get("/leads/{lead_id}/members", response_model=PaginatedResponse[InsLeadMemberResponse])
@limiter.limit("60/minute")
def list_agency_lead_members(
    request: Request,
    response: Response,
    lead_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.list_agency_lead_members(db, agency_ctx, lead_id, page=page, page_size=page_size)


@router.post("/leads/{lead_id}/members", response_model=InsLeadMemberResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
def add_agency_lead_member(
    request: Request,
    response: Response,
    lead_id: UUID,
    payload: InsLeadMemberCreate,
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.add_agency_lead_member(db, agency_ctx, lead_id, payload.member_id)


@router.delete("/leads/{lead_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("30/minute")
def remove_agency_lead_member(
    request: Request,
    response: Response,
    lead_id: UUID,
    member_id: UUID,
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    svc.remove_agency_lead_member(db, agency_ctx, lead_id, member_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/leads/{lead_id}/activities", response_model=PaginatedResponse[InsLeadActivityResponse])
@limiter.limit("60/minute")
def list_agency_lead_activities(
    request: Request,
    response: Response,
    lead_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.list_agency_lead_activities(db, agency_ctx, lead_id, page=page, page_size=page_size)


@router.post("/leads/{lead_id}/activities", response_model=InsLeadActivityResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
def create_agency_lead_activity(
    request: Request,
    response: Response,
    lead_id: UUID,
    payload: AgencyInsLeadActivityCreate,
    db: Session = Depends(get_db),
    agency_ctx: dict = Depends(require_agency_actor),
):
    return svc.create_agency_lead_activity(db, agency_ctx, lead_id, payload)
