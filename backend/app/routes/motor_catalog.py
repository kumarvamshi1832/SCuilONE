"""Motor Insurance Catalog, Rates, Add-ons, Plan Customers, Quote & Compare routes."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.industry_modules import require_enabled_module
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.schemas.motor import (
    MotorPaginatedResponse,
    MotorPlanAddonCreate,
    MotorPlanAddonResponse,
    MotorPlanAddonUpdate,
    MotorPlanCompareRequest,
    MotorPlanCompareResponse,
    MotorPlanCreate,
    MotorPlanCustomerItem,
    MotorPlanRateCreate,
    MotorPlanRateResponse,
    MotorPlanRateUpdate,
    MotorPlanResponse,
    MotorPlanUpdate,
    MotorQuoteRequest,
    MotorQuoteResponse,
)
from app.services import motor_catalog_service as svc
from app.services.motor_quote_service import price_motor_plan_from_db

router = APIRouter(
    prefix="/api/v1/motor",
    tags=["Motor Insurance Catalog"],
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
@router.get("/plans", response_model=MotorPaginatedResponse[MotorPlanResponse], dependencies=[Depends(require_permission("motor_plan.view"))])
@limiter.limit("60/minute")
def list_plans(
    request: Request,
    response: Response,
    status_filter: str | None = Query(default=None, alias="status"),
    vehicle_type: str | None = Query(default=None),
    cover_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_plans(db, tenant_id, status_filter=status_filter, vehicle_type=vehicle_type, cover_type=cover_type, page=page, page_size=page_size)


@router.get("/plans/{plan_id}", response_model=MotorPlanResponse, dependencies=[Depends(require_permission("motor_plan.view"))])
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


@router.post("/plans", response_model=MotorPlanResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("motor_plan.create"))])
@limiter.limit("30/minute")
def create_plan(
    request: Request,
    response: Response,
    payload: MotorPlanCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_plan(db, tenant_id, user_id, payload)


@router.patch("/plans/{plan_id}", response_model=MotorPlanResponse, dependencies=[Depends(require_permission("motor_plan.update"))])
@limiter.limit("30/minute")
def update_plan(
    request: Request,
    response: Response,
    plan_id: UUID,
    payload: MotorPlanUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_plan(db, tenant_id, user_id, plan_id, payload)


@router.post("/plans/{plan_id}/activate", response_model=MotorPlanResponse, dependencies=[Depends(require_permission("motor_plan.update"))])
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


@router.post("/plans/{plan_id}/retire", response_model=MotorPlanResponse, dependencies=[Depends(require_permission("motor_plan.update"))])
@limiter.limit("30/minute")
def retire_plan(
    request: Request,
    response: Response,
    plan_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.retire_plan(db, tenant_id, user_id, plan_id)


@router.get("/plans/{plan_id}/customers", response_model=MotorPaginatedResponse[MotorPlanCustomerItem], dependencies=[Depends(require_permission("motor_policy.view"))])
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


@router.post("/plans/compare", response_model=MotorPlanCompareResponse, dependencies=[Depends(require_permission("motor_plan.view"))])
@limiter.limit("60/minute")
def compare_plans(
    request: Request,
    response: Response,
    payload: MotorPlanCompareRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.compare_motor_plans(db, tenant_id, payload)


# ─── Rates ──────────────────────────────────────────────────────────────────
@router.get("/rates", response_model=MotorPaginatedResponse[MotorPlanRateResponse], dependencies=[Depends(require_permission("motor_plan.view"))])
@limiter.limit("60/minute")
def list_rates(
    request: Request,
    response: Response,
    plan_id: UUID | None = Query(default=None),
    fuel_type: str | None = Query(default=None),
    zone: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_rates(db, tenant_id, plan_id=plan_id, fuel_type=fuel_type, zone=zone, page=page, page_size=page_size)


@router.post("/rates", response_model=MotorPlanRateResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("motor_plan.create"))])
@limiter.limit("30/minute")
def create_rate(
    request: Request,
    response: Response,
    payload: MotorPlanRateCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_rate(db, tenant_id, user_id, payload)


@router.patch("/rates/{rate_id}", response_model=MotorPlanRateResponse, dependencies=[Depends(require_permission("motor_plan.update"))])
@limiter.limit("30/minute")
def update_rate(
    request: Request,
    response: Response,
    rate_id: UUID,
    payload: MotorPlanRateUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_rate(db, tenant_id, user_id, rate_id, payload)


@router.delete("/rates/{rate_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_permission("motor_plan.update"))])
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
@router.get("/addons", response_model=MotorPaginatedResponse[MotorPlanAddonResponse], dependencies=[Depends(require_permission("motor_plan.view"))])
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


@router.post("/addons", response_model=MotorPlanAddonResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("motor_plan.create"))])
@limiter.limit("30/minute")
def create_addon(
    request: Request,
    response: Response,
    payload: MotorPlanAddonCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_addon(db, tenant_id, user_id, payload)


@router.patch("/addons/{addon_id}", response_model=MotorPlanAddonResponse, dependencies=[Depends(require_permission("motor_plan.update"))])
@limiter.limit("30/minute")
def update_addon(
    request: Request,
    response: Response,
    addon_id: UUID,
    payload: MotorPlanAddonUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_addon(db, tenant_id, user_id, addon_id, payload)


@router.delete("/addons/{addon_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_permission("motor_plan.update"))])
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
@router.post("/quote", response_model=MotorQuoteResponse, dependencies=[Depends(require_permission("motor_plan.view"))])
@limiter.limit("60/minute")
def calculate_quote(
    request: Request,
    response: Response,
    payload: MotorQuoteRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return price_motor_plan_from_db(
        db,
        tenant_id=tenant_id,
        plan_id=payload.plan_id,
        vehicle_type=payload.vehicle_type,
        fuel_type=payload.fuel_type,
        engine_cc=payload.engine_cc,
        manufacturing_year=payload.manufacturing_year,
        zone=payload.zone,
        idv_amount=payload.idv_amount,
        ncb_percent=payload.ncb_percent,
        selected_addon_ids=payload.selected_addon_ids,
        as_of=payload.as_of,
    )
