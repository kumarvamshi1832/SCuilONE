from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.industry_modules import require_enabled_module
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.schemas.insurance_catalog import PaginatedResponse
from app.schemas.insurance_day4 import (
    InsAnalyticsSummaryResponse,
    InsCommissionLedgerResponse,
    InsCommissionPayoutRequest,
    InsPolicyEndorsementCreate,
    InsPolicyEndorsementDecideRequest,
    InsPolicyEndorsementResponse,
)
from app.services import insurance_day4_service as svc

router = APIRouter(
    prefix="/api/v1/insurance",
    tags=["Health Insurance Day 4"],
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


# ─── Commission Ledger ────────────────────────────────────────────────────────
@router.get(
    "/commissions/ledger",
    response_model=PaginatedResponse[InsCommissionLedgerResponse],
    dependencies=[Depends(require_permission("ins_commission.view"))],
)
@limiter.limit("60/minute")
def list_commission_ledger(
    request: Request,
    response: Response,
    agency_id: UUID | None = Query(default=None),
    policy_id: UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_commission_ledger(
        db,
        tenant_id,
        agency_id=agency_id,
        policy_id=policy_id,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/commissions/ledger/{ledger_id}/payout",
    response_model=InsCommissionLedgerResponse,
    dependencies=[Depends(require_permission("ins_commission.payout"))],
)
@limiter.limit("30/minute")
def decide_commission_payout(
    request: Request,
    response: Response,
    ledger_id: UUID,
    payload: InsCommissionPayoutRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.decide_commission_payout(db, tenant_id, user_id, ledger_id, payload)


# ─── Policy Endorsements ──────────────────────────────────────────────────────
@router.get(
    "/endorsements",
    response_model=PaginatedResponse[InsPolicyEndorsementResponse],
    dependencies=[Depends(require_permission("ins_endorsement.view"))],
)
@limiter.limit("60/minute")
def list_endorsements(
    request: Request,
    response: Response,
    policy_id: UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_endorsements(
        db,
        tenant_id,
        policy_id=policy_id,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/policies/{policy_id}/endorsements",
    response_model=InsPolicyEndorsementResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_endorsement.create"))],
)
@limiter.limit("30/minute")
def create_endorsement(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: InsPolicyEndorsementCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_endorsement(db, tenant_id, user_id, policy_id, payload)


@router.post(
    "/endorsements/{endorsement_id}/decide",
    response_model=InsPolicyEndorsementResponse,
    dependencies=[Depends(require_permission("ins_endorsement.decide"))],
)
@limiter.limit("30/minute")
def decide_endorsement(
    request: Request,
    response: Response,
    endorsement_id: UUID,
    payload: InsPolicyEndorsementDecideRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.decide_endorsement(db, tenant_id, user_id, endorsement_id, payload)


# ─── KPI Analytics Summary ────────────────────────────────────────────────────
@router.get(
    "/analytics/summary",
    response_model=InsAnalyticsSummaryResponse,
    dependencies=[Depends(require_permission("ins_analytics.view"))],
)
@limiter.limit("60/minute")
def get_analytics_summary(
    request: Request,
    response: Response,
    as_of: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.get_insurance_analytics_summary(db, tenant_id, as_of=as_of)
