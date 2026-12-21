"""Tenant-side Health Insurance Policies, Payments & Free-Look Cancel routes (Day 3 Phase 3)."""
from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, status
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
    InsPolicyRenewRequest,
    InsPolicyResponse,
    InsRenewalDueItem,
)
from app.services import insurance_policy_service as svc
from app.services.insurance_upload_service import upload_insurance_document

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
    "/renewals-due",
    response_model=PaginatedResponse[InsRenewalDueItem],
    dependencies=[Depends(require_permission("ins_policy.view"))],
)
@limiter.limit("60/minute")
def list_renewals_due(
    request: Request,
    response: Response,
    days: int = Query(default=30, ge=0, le=365),
    as_of: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_renewals_due(db, tenant_id, days=days, as_of=as_of, page=page, page_size=page_size)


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


@router.post(
    "/{policy_id}/documents/upload",
    response_model=InsPolicyResponse,
    dependencies=[Depends(require_permission("ins_policy.update"))],
)
@limiter.limit("30/minute")
async def upload_policy_document(
    request: Request,
    response: Response,
    policy_id: UUID,
    file: UploadFile = File(...),
    doc_type: str = Form(..., min_length=2, max_length=60),
    notes: str | None = Form(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    svc.get_policy(db, tenant_id, policy_id)
    file_name, file_url = await upload_insurance_document(file, tenant_id=tenant_id, folder="policies")
    return svc.add_policy_document(
        db,
        tenant_id,
        user_id,
        policy_id,
        InsPolicyDocumentAdd(doc_type=doc_type, file_name=file_name, url=file_url, notes=notes),
    )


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


@router.post(
    "/{policy_id}/renew",
    response_model=InsPolicyResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_policy.create"))],
)
@limiter.limit("30/minute")
def renew_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: InsPolicyRenewRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.renew_policy(db, tenant_id, user_id, policy_id, payload)


@router.get(
    "/{policy_id}/schedule-pdf",
    dependencies=[Depends(require_permission("ins_policy.view"))],
)
@limiter.limit("20/minute")
def download_policy_schedule_pdf(
    request: Request,
    response: Response,
    policy_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    pdf_bytes, fname = svc.get_policy_pdf_bytes(db, tenant_id, policy_id, kind="schedule")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get(
    "/{policy_id}/ecard-pdf",
    dependencies=[Depends(require_permission("ins_policy.view"))],
)
@limiter.limit("20/minute")
def download_policy_ecard_pdf(
    request: Request,
    response: Response,
    policy_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    pdf_bytes, fname = svc.get_policy_pdf_bytes(db, tenant_id, policy_id, kind="ecard")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get(
    "/{policy_id}/tax-certificate-pdf",
    dependencies=[Depends(require_permission("ins_policy.view"))],
)
@limiter.limit("20/minute")
def download_policy_tax_certificate_pdf(
    request: Request,
    response: Response,
    policy_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    pdf_bytes, fname = svc.get_policy_tax_certificate_pdf_bytes(db, tenant_id, policy_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
