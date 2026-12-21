"""Term Life catalog routes (Plans, Rates, Riders, Quote)."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.industry_modules import require_enabled_module
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.schemas.term_life import (
    TlPaginatedResponse,
    TlPlanCreate,
    TlPlanCustomerItem,
    TlPlanRateCreate,
    TlPlanRateResponse,
    TlPlanRateUpdate,
    TlPlanResponse,
    TlPlanRiderCreate,
    TlPlanRiderResponse,
    TlPlanRiderUpdate,
    TlPlanUpdate,
    TlQuoteRequest,
    TlQuoteResponse,
)
from app.services import term_life_catalog_service as svc
from app.services.term_life_quote_service import compute_age, price_term_life_plan_from_db

router = APIRouter(
    prefix="/api/v1/term-life",
    tags=["Term Life Catalog"],
    dependencies=[Depends(require_enabled_module("catalog"))],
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
@router.get(
    "/plans",
    response_model=TlPaginatedResponse[TlPlanResponse],
    dependencies=[Depends(require_permission("tl_plan.view"))],
)
@limiter.limit("60/minute")
def list_plans(
    request: Request,
    response: Response,
    status_filter: str | None = Query(default=None, alias="status"),
    is_active: bool | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_plans(
        db,
        tenant_id,
        status_filter=status_filter,
        is_active=is_active,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/plans/{plan_id}",
    response_model=TlPlanResponse,
    dependencies=[Depends(require_permission("tl_plan.view"))],
)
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


@router.post(
    "/plans",
    response_model=TlPlanResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("tl_plan.create"))],
)
@limiter.limit("30/minute")
def create_plan(
    request: Request,
    response: Response,
    payload: TlPlanCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_plan(db, tenant_id, user_id, payload)


@router.patch(
    "/plans/{plan_id}",
    response_model=TlPlanResponse,
    dependencies=[Depends(require_permission("tl_plan.update"))],
)
@limiter.limit("30/minute")
def update_plan(
    request: Request,
    response: Response,
    plan_id: UUID,
    payload: TlPlanUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_plan(db, tenant_id, user_id, plan_id, payload)


@router.post(
    "/plans/{plan_id}/activate",
    response_model=TlPlanResponse,
    dependencies=[Depends(require_permission("tl_plan.update"))],
)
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


@router.post(
    "/plans/{plan_id}/retire",
    response_model=TlPlanResponse,
    dependencies=[Depends(require_permission("tl_plan.update"))],
)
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


# ─── Plan Rates ─────────────────────────────────────────────────────────────
@router.get(
    "/rates",
    response_model=TlPaginatedResponse[TlPlanRateResponse],
    dependencies=[Depends(require_permission("tl_plan.view"))],
)
@limiter.limit("60/minute")
def list_rates(
    request: Request,
    response: Response,
    plan_id: UUID | None = Query(default=None),
    gender: str | None = Query(default=None),
    is_smoker: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_rates(
        db, tenant_id, plan_id=plan_id, gender=gender, is_smoker=is_smoker, page=page, page_size=page_size
    )


@router.post(
    "/rates",
    response_model=TlPlanRateResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("tl_plan.create"))],
)
@limiter.limit("30/minute")
def create_rate(
    request: Request,
    response: Response,
    payload: TlPlanRateCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_rate(db, tenant_id, user_id, payload)


@router.patch(
    "/rates/{rate_id}",
    response_model=TlPlanRateResponse,
    dependencies=[Depends(require_permission("tl_plan.update"))],
)
@limiter.limit("30/minute")
def update_rate(
    request: Request,
    response: Response,
    rate_id: UUID,
    payload: TlPlanRateUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_rate(db, tenant_id, user_id, rate_id, payload)


@router.delete(
    "/rates/{rate_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("tl_plan.update"))],
)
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


# ─── Plan Riders ────────────────────────────────────────────────────────────
@router.get(
    "/riders",
    response_model=TlPaginatedResponse[TlPlanRiderResponse],
    dependencies=[Depends(require_permission("tl_plan.view"))],
)
@limiter.limit("60/minute")
def list_riders(
    request: Request,
    response: Response,
    plan_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_riders(db, tenant_id, plan_id=plan_id, page=page, page_size=page_size)


@router.post(
    "/riders",
    response_model=TlPlanRiderResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("tl_plan.create"))],
)
@limiter.limit("30/minute")
def create_rider(
    request: Request,
    response: Response,
    payload: TlPlanRiderCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_rider(db, tenant_id, user_id, payload)


@router.patch(
    "/riders/{rider_id}",
    response_model=TlPlanRiderResponse,
    dependencies=[Depends(require_permission("tl_plan.update"))],
)
@limiter.limit("30/minute")
def update_rider(
    request: Request,
    response: Response,
    rider_id: UUID,
    payload: TlPlanRiderUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_rider(db, tenant_id, user_id, rider_id, payload)


@router.delete(
    "/riders/{rider_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("tl_plan.update"))],
)
@limiter.limit("30/minute")
def delete_rider(
    request: Request,
    response: Response,
    rider_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    svc.delete_rider(db, tenant_id, user_id, rider_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


from app.schemas.term_life import TlPlanCompareRequest, TlPlanCompareResponse  # noqa: E402
from app.services import term_life_policy_service as _tl_pol_svc  # noqa: E402


@router.post(
    "/plans/compare",
    response_model=TlPlanCompareResponse,
    dependencies=[Depends(require_permission("tl_plan.view"))],
)
@limiter.limit("60/minute")
def compare_plans(
    request: Request,
    response: Response,
    payload: TlPlanCompareRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return _tl_pol_svc.compare_tl_plans(db, tenant_id, payload)


# ─── Quote ──────────────────────────────────────────────────────────────────
@router.post(
    "/quote",
    response_model=TlQuoteResponse,
    dependencies=[Depends(require_permission("tl_plan.view"))],
)
@limiter.limit("60/minute")
def calculate_quote(
    request: Request,
    response: Response,
    payload: TlQuoteRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    age = payload.age if payload.age is not None else compute_age(payload.dob, as_of=payload.as_of)
    return price_term_life_plan_from_db(
        db,
        tenant_id=tenant_id,
        plan_id=payload.plan_id,
        age=age,
        gender=payload.gender,
        is_smoker=payload.is_smoker,
        term_years=payload.term_years,
        sum_assured=payload.sum_assured,
        selected_rider_ids=payload.selected_rider_ids,
    )


@router.get(
    "/plans/{plan_id}/customers",
    response_model=TlPaginatedResponse[TlPlanCustomerItem],
    dependencies=[Depends(require_permission("tl_policy.view"))],
)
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
    return svc.list_plan_customers(
        db,
        tenant_id,
        plan_id,
        status_filter=status_filter,
        agency_id=agency_id,
        search=search,
        page=page,
        page_size=page_size,
    )
