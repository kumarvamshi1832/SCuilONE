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
from app.schemas.insurance_day3 import (
    InsPolicyCancelRequest,
    InsPolicyDocumentAdd,
    InsPolicyIssueRequest,
    InsPolicyPaymentCreate,
    InsPolicyPaymentResponse,
    InsPolicyPaymentVerifyRequest,
    InsPolicyRefundRequest,
    InsPolicyResponse,
)
from app.services import insurance_policy_service as svc

router = APIRouter(
    prefix="/api/v1/insurance/policies",
    tags=["Health Insurance Policies"],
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


@router.get(
    "",
    response_model=PaginatedResponse[InsPolicyResponse],
    dependencies=[Depends(require_permission("ins_policy.view"))],
)
@limiter.limit("60/minute")
def list_policies(
    request: Request,
    response: Response,
    status_filter: str | None = Query(default=None, alias="status"),
    payment_status: str | None = Query(default=None),
    customer_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_policies(
        db,
        tenant_id,
        status_filter=status_filter,
        payment_status=payment_status,
        customer_id=customer_id,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{policy_id}",
    response_model=InsPolicyResponse,
    dependencies=[Depends(require_permission("ins_policy.view"))],
)
@limiter.limit("60/minute")
def get_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.get_policy_detail(db, tenant_id, policy_id)


@router.post(
    "/issue",
    response_model=InsPolicyResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_policy.create"))],
)
@limiter.limit("30/minute")
def issue_policy(
    request: Request,
    response: Response,
    payload: InsPolicyIssueRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.issue_policy_from_proposal(db, tenant_id, user_id, payload)


@router.post(
    "/{policy_id}/documents",
    response_model=InsPolicyResponse,
    dependencies=[Depends(require_permission("ins_policy.update"))],
)
@limiter.limit("30/minute")
def add_policy_document(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: InsPolicyDocumentAdd,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.add_policy_document(db, tenant_id, user_id, policy_id, payload)


@router.get(
    "/{policy_id}/payments",
    response_model=list[InsPolicyPaymentResponse],
    dependencies=[Depends(require_permission("ins_policy.view"))],
)
@limiter.limit("60/minute")
def list_policy_payments(
    request: Request,
    response: Response,
    policy_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_policy_payments(db, tenant_id, policy_id)


@router.post(
    "/{policy_id}/payments",
    response_model=InsPolicyPaymentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_policy.update"))],
)
@limiter.limit("30/minute")
def record_policy_payment(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: InsPolicyPaymentCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.record_policy_payment(db, tenant_id, user_id, policy_id, payload)


@router.post(
    "/{policy_id}/payments/{payment_id}/verify",
    response_model=InsPolicyPaymentResponse,
    dependencies=[Depends(require_permission("ins_policy.verify_payment"))],
)
@limiter.limit("30/minute")
def verify_policy_payment(
    request: Request,
    response: Response,
    policy_id: UUID,
    payment_id: UUID,
    payload: InsPolicyPaymentVerifyRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.verify_policy_payment(db, tenant_id, user_id, policy_id, payment_id, payload)


@router.post(
    "/{policy_id}/free-look-cancel",
    response_model=InsPolicyResponse,
    dependencies=[Depends(require_permission("ins_policy.update"))],
)
@limiter.limit("30/minute")
def free_look_cancel(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: InsPolicyCancelRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.cancel_policy_free_look(db, tenant_id, user_id, policy_id, payload)


@router.post(
    "/{policy_id}/refund",
    response_model=InsPolicyResponse,
    dependencies=[Depends(require_permission("ins_policy.verify_payment"))],
)
@limiter.limit("30/minute")
def record_policy_refund(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: InsPolicyRefundRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.record_policy_refund(db, tenant_id, user_id, policy_id, payload)
