"""Travel Insurance Catalog, Rates, Add-ons, Compare, Plan Customers & Quote routes."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.industry_modules import require_enabled_module
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.schemas.travel import (
    TrvPaginatedResponse,
    TrvPlanAddonCreate,
    TrvPlanAddonResponse,
    TrvPlanAddonUpdate,
    TrvPlanCompareRequest,
    TrvPlanCompareResponse,
    TrvPlanCreate,
    TrvPlanCustomerItem,
    TrvPlanRateCreate,
    TrvPlanRateResponse,
    TrvPlanRateUpdate,
    TrvPlanResponse,
    TrvPlanUpdate,
    TrvQuoteRequest,
    TrvQuoteResponse,
)
from app.services import travel_catalog_service as svc
from app.services.travel_quote_service import price_travel_plan_from_db

router = APIRouter(
    prefix="/api/v1/travel",
    tags=["Travel Insurance Catalog"],
    dependencies=[Depends(require_enabled_module("customers"))],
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


# ─── Plans ──────────────────────────────────────────────────────────────────
@router.get("/plans", response_model=TrvPaginatedResponse[TrvPlanResponse], dependencies=[Depends(require_permission("travel_plan.view"))])
@limiter.limit("60/minute")
def list_plans(
    request: Request,
    response: Response,
    status_filter: str | None = Query(default=None, alias="status"),
    region: str | None = Query(default=None),
    trip_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_plans(db, tenant_id, status_filter=status_filter, region=region, trip_type=trip_type, page=page, page_size=page_size)


@router.get("/plans/{plan_id}", response_model=TrvPlanResponse, dependencies=[Depends(require_permission("travel_plan.view"))])
@limiter.limit("60/minute")
def get_plan(
    request: Request,
    response: Response,
    plan_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.get_plan(db, tenant_id, plan_id)


@router.post("/plans", response_model=TrvPlanResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("travel_plan.create"))])
@limiter.limit("30/minute")
def create_plan(
    request: Request,
    response: Response,
    payload: TrvPlanCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_plan(db, tenant_id, user_id, payload)


@router.patch("/plans/{plan_id}", response_model=TrvPlanResponse, dependencies=[Depends(require_permission("travel_plan.update"))])
@limiter.limit("30/minute")
def update_plan(
    request: Request,
    response: Response,
    plan_id: UUID,
    payload: TrvPlanUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_plan(db, tenant_id, user_id, plan_id, payload)


@router.post("/plans/{plan_id}/activate", response_model=TrvPlanResponse, dependencies=[Depends(require_permission("travel_plan.update"))])
@limiter.limit("30/minute")
def activate_plan(
    request: Request,
    response: Response,
    plan_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.activate_plan(db, tenant_id, user_id, plan_id)


@router.post("/plans/{plan_id}/archive", response_model=TrvPlanResponse, dependencies=[Depends(require_permission("travel_plan.update"))])
@limiter.limit("30/minute")
def archive_plan(
    request: Request,
    response: Response,
    plan_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.archive_plan(db, tenant_id, user_id, plan_id)


@router.get("/plans/{plan_id}/customers", response_model=TrvPaginatedResponse[TrvPlanCustomerItem], dependencies=[Depends(require_permission("travel_policy.view"))])
@limiter.limit("60/minute")
def list_plan_customers(
    request: Request,
    response: Response,
    plan_id: UUID,
    status_filter: str | None = Query(default=None, alias="status"),
    agency_id: UUID | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_plan_customers(db, tenant_id, plan_id, status_filter=status_filter, agency_id=agency_id, search=search, page=page, page_size=page_size)


@router.post("/plans/compare", response_model=TrvPlanCompareResponse, dependencies=[Depends(require_permission("travel_plan.view"))])
@limiter.limit("60/minute")
def compare_plans(
    request: Request,
    response: Response,
    payload: TrvPlanCompareRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.compare_travel_plans(db, tenant_id, payload)


# ─── Rates ──────────────────────────────────────────────────────────────────
@router.get("/rates", response_model=TrvPaginatedResponse[TrvPlanRateResponse], dependencies=[Depends(require_permission("travel_plan.view"))])
@limiter.limit("60/minute")
def list_rates(
    request: Request,
    response: Response,
    plan_id: UUID | None = Query(default=None),
    region: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_rates(db, tenant_id, plan_id=plan_id, region=region, page=page, page_size=page_size)


@router.post("/rates", response_model=TrvPlanRateResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("travel_plan.create"))])
@limiter.limit("30/minute")
def create_rate(
    request: Request,
    response: Response,
    payload: TrvPlanRateCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_rate(db, tenant_id, user_id, payload)


@router.patch("/rates/{rate_id}", response_model=TrvPlanRateResponse, dependencies=[Depends(require_permission("travel_plan.update"))])
@limiter.limit("30/minute")
def update_rate(
    request: Request,
    response: Response,
    rate_id: UUID,
    payload: TrvPlanRateUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_rate(db, tenant_id, user_id, rate_id, payload)


@router.delete("/rates/{rate_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_permission("travel_plan.update"))])
@limiter.limit("30/minute")
def delete_rate(
    request: Request,
    response: Response,
    rate_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    svc.delete_rate(db, tenant_id, user_id, rate_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─── Add-ons ────────────────────────────────────────────────────────────────
@router.get("/addons", response_model=TrvPaginatedResponse[TrvPlanAddonResponse], dependencies=[Depends(require_permission("travel_plan.view"))])
@limiter.limit("60/minute")
def list_addons(
    request: Request,
    response: Response,
    plan_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_addons(db, tenant_id, plan_id=plan_id, page=page, page_size=page_size)


@router.post("/addons", response_model=TrvPlanAddonResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("travel_plan.create"))])
@limiter.limit("30/minute")
def create_addon(
    request: Request,
    response: Response,
    payload: TrvPlanAddonCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_addon(db, tenant_id, user_id, payload)


@router.patch("/addons/{addon_id}", response_model=TrvPlanAddonResponse, dependencies=[Depends(require_permission("travel_plan.update"))])
@limiter.limit("30/minute")
def update_addon(
    request: Request,
    response: Response,
    addon_id: UUID,
    payload: TrvPlanAddonUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_addon(db, tenant_id, user_id, addon_id, payload)


@router.delete("/addons/{addon_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_permission("travel_plan.update"))])
@limiter.limit("30/minute")
def delete_addon(
    request: Request,
    response: Response,
    addon_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    svc.delete_addon(db, tenant_id, user_id, addon_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─── Quote ──────────────────────────────────────────────────────────────────
@router.post("/quote", response_model=TrvQuoteResponse, dependencies=[Depends(require_permission("travel_plan.view"))])
@limiter.limit("60/minute")
def calculate_quote(
    request: Request,
    response: Response,
    payload: TrvQuoteRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return price_travel_plan_from_db(
        db,
        tenant_id=tenant_id,
        plan_id=payload.plan_id,
        trip_type=payload.trip_type,
        region=payload.region,
        trip_start_date=payload.trip_start_date,
        trip_end_date=payload.trip_end_date,
        traveler_ages=payload.traveler_ages,
        selected_addon_ids=payload.selected_addon_ids,
        as_of=payload.as_of,
    )
