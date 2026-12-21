"""Tenant-side Health Insurance catalog routes (Checkpoint 2A)."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.industry_modules import require_enabled_module
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.schemas.insurance_catalog import (
    InsCommissionCreate,
    InsCommissionResponse,
    InsCommissionUpdate,
    InsHospitalCreate,
    InsHospitalResponse,
    InsHospitalUpdate,
    InsPlanCreate,
    InsPlanResponse,
    InsPlanRiderCreate,
    InsPlanRiderResponse,
    InsPlanRiderUpdate,
    InsPlanUpdate,
    InsPremiumRateCreate,
    InsPremiumRateResponse,
    InsPremiumRateUpdate,
    InsurerProfileResponse,
    InsurerProfileUpsert,
    PaginatedResponse,
    PlanCompareRequest,
    PlanCompareResponse,
    PlanCustomerItem,
)
from app.services import insurance_catalog_service as svc

router = APIRouter(
    prefix="/api/v1/insurance",
    tags=["Health Insurance Catalog"],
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


# ─── Insurer Profile ────────────────────────────────────────────────────────
@router.get(
    "/profile",
    response_model=InsurerProfileResponse,
    dependencies=[Depends(require_permission("ins_profile.view"))],
)
@limiter.limit("60/minute")
def get_insurer_profile(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.get_insurer_profile(db, tenant_id)


@router.put(
    "/profile",
    response_model=InsurerProfileResponse,
    dependencies=[Depends(require_permission("ins_profile.manage"))],
)
@limiter.limit("30/minute")
def upsert_insurer_profile(
    request: Request,
    response: Response,
    payload: InsurerProfileUpsert,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.upsert_insurer_profile(db, tenant_id, user_id, payload)


# ─── Plans ──────────────────────────────────────────────────────────────────
@router.get(
    "/plans",
    response_model=PaginatedResponse[InsPlanResponse],
    dependencies=[Depends(require_permission("ins_plan.view"))],
)
@limiter.limit("60/minute")
def list_plans(
    request: Request,
    response: Response,
    search: str | None = Query(default=None),
    plan_type: str | None = Query(default=None),
    plan_status: str | None = Query(default=None, alias="status"),
    is_active: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_plans(
        db,
        tenant_id,
        search=search,
        plan_type=plan_type,
        plan_status=plan_status,
        is_active=is_active,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/plans/{plan_id}",
    response_model=InsPlanResponse,
    dependencies=[Depends(require_permission("ins_plan.view"))],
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
    response_model=InsPlanResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_plan.create"))],
)
@limiter.limit("30/minute")
def create_plan(
    request: Request,
    response: Response,
    payload: InsPlanCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_plan(db, tenant_id, user_id, payload)


@router.patch(
    "/plans/{plan_id}",
    response_model=InsPlanResponse,
    dependencies=[Depends(require_permission("ins_plan.update"))],
)
@limiter.limit("30/minute")
def update_plan(
    request: Request,
    response: Response,
    plan_id: UUID,
    payload: InsPlanUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_plan(db, tenant_id, user_id, plan_id, payload)


@router.post(
    "/plans/{plan_id}/activate",
    response_model=InsPlanResponse,
    dependencies=[Depends(require_permission("ins_plan.update"))],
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
    response_model=InsPlanResponse,
    dependencies=[Depends(require_permission("ins_plan.update"))],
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


@router.delete(
    "/plans/{plan_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("ins_plan.delete"))],
)
@limiter.limit("30/minute")
def delete_plan(
    request: Request,
    response: Response,
    plan_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    svc.delete_plan(db, tenant_id, user_id, plan_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─── Riders ─────────────────────────────────────────────────────────────────
@router.get(
    "/riders",
    response_model=PaginatedResponse[InsPlanRiderResponse],
    dependencies=[Depends(require_permission("ins_rider.view"))],
)
@limiter.limit("60/minute")
def list_riders(
    request: Request,
    response: Response,
    plan_id: UUID | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_riders(
        db,
        tenant_id,
        plan_id=plan_id,
        is_active=is_active,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/riders",
    response_model=InsPlanRiderResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_rider.create"))],
)
@limiter.limit("30/minute")
def create_rider(
    request: Request,
    response: Response,
    payload: InsPlanRiderCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_rider(db, tenant_id, user_id, payload)


@router.patch(
    "/riders/{rider_id}",
    response_model=InsPlanRiderResponse,
    dependencies=[Depends(require_permission("ins_rider.update"))],
)
@limiter.limit("30/minute")
def update_rider(
    request: Request,
    response: Response,
    rider_id: UUID,
    payload: InsPlanRiderUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_rider(db, tenant_id, user_id, rider_id, payload)


@router.delete(
    "/riders/{rider_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("ins_rider.delete"))],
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


# ─── Premium Rates ──────────────────────────────────────────────────────────
@router.get(
    "/rates",
    response_model=PaginatedResponse[InsPremiumRateResponse],
    dependencies=[Depends(require_permission("ins_rate.view"))],
)
@limiter.limit("60/minute")
def list_rates(
    request: Request,
    response: Response,
    plan_id: UUID | None = Query(default=None),
    city_tier: int | None = Query(default=None, ge=1, le=3),
    is_active: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_rates(
        db,
        tenant_id,
        plan_id=plan_id,
        city_tier=city_tier,
        is_active=is_active,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/rates",
    response_model=InsPremiumRateResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_rate.create"))],
)
@limiter.limit("30/minute")
def create_rate(
    request: Request,
    response: Response,
    payload: InsPremiumRateCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_rate(db, tenant_id, user_id, payload)


@router.patch(
    "/rates/{rate_id}",
    response_model=InsPremiumRateResponse,
    dependencies=[Depends(require_permission("ins_rate.update"))],
)
@limiter.limit("30/minute")
def update_rate(
    request: Request,
    response: Response,
    rate_id: UUID,
    payload: InsPremiumRateUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_rate(db, tenant_id, user_id, rate_id, payload)


@router.delete(
    "/rates/{rate_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("ins_rate.delete"))],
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


# ─── Hospital Network ───────────────────────────────────────────────────────
@router.get(
    "/hospitals",
    response_model=PaginatedResponse[InsHospitalResponse],
    dependencies=[Depends(require_permission("ins_hospital.view"))],
)
@limiter.limit("60/minute")
def list_hospitals(
    request: Request,
    response: Response,
    city: str | None = Query(default=None),
    state: str | None = Query(default=None),
    is_cashless: bool | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_hospitals(
        db,
        tenant_id,
        city=city,
        state=state,
        is_cashless=is_cashless,
        is_active=is_active,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/hospitals",
    response_model=InsHospitalResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_hospital.create"))],
)
@limiter.limit("30/minute")
def create_hospital(
    request: Request,
    response: Response,
    payload: InsHospitalCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_hospital(db, tenant_id, user_id, payload)


@router.patch(
    "/hospitals/{hospital_id}",
    response_model=InsHospitalResponse,
    dependencies=[Depends(require_permission("ins_hospital.update"))],
)
@limiter.limit("30/minute")
def update_hospital(
    request: Request,
    response: Response,
    hospital_id: UUID,
    payload: InsHospitalUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_hospital(db, tenant_id, user_id, hospital_id, payload)


@router.delete(
    "/hospitals/{hospital_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("ins_hospital.delete"))],
)
@limiter.limit("30/minute")
def delete_hospital(
    request: Request,
    response: Response,
    hospital_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    svc.delete_hospital(db, tenant_id, user_id, hospital_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─── Agency Plan Commissions ────────────────────────────────────────────────
@router.get(
    "/commissions",
    response_model=PaginatedResponse[InsCommissionResponse],
    dependencies=[Depends(require_permission("ins_commission.view"))],
)
@limiter.limit("60/minute")
def list_commissions(
    request: Request,
    response: Response,
    company_agency_connection_id: UUID | None = Query(default=None),
    plan_id: UUID | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_commissions(
        db,
        tenant_id,
        company_agency_connection_id=company_agency_connection_id,
        plan_id=plan_id,
        is_active=is_active,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/commissions",
    response_model=InsCommissionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_commission.create"))],
)
@limiter.limit("30/minute")
def create_commission(
    request: Request,
    response: Response,
    payload: InsCommissionCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_commission(db, tenant_id, user_id, payload)


@router.patch(
    "/commissions/{commission_id}",
    response_model=InsCommissionResponse,
    dependencies=[Depends(require_permission("ins_commission.update"))],
)
@limiter.limit("30/minute")
def update_commission(
    request: Request,
    response: Response,
    commission_id: UUID,
    payload: InsCommissionUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_commission(db, tenant_id, user_id, commission_id, payload)


@router.delete(
    "/commissions/{commission_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("ins_commission.delete"))],
)
@limiter.limit("30/minute")
def delete_commission(
    request: Request,
    response: Response,
    commission_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    svc.delete_commission(db, tenant_id, user_id, commission_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/plans/compare",
    response_model=PlanCompareResponse,
    dependencies=[Depends(require_permission("ins_plan.view"))],
)
@limiter.limit("60/minute")
def compare_plans_route(
    request: Request,
    response: Response,
    payload: PlanCompareRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.compare_plans(db, tenant_id, payload)


@router.get(
    "/plans/{plan_id}/customers",
    response_model=PaginatedResponse[PlanCustomerItem],
    dependencies=[Depends(require_permission("ins_policy.view"))],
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
