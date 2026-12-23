"""Travel Insurance Claims & Analytics routes (Staff + Customer Portal)."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.industry_modules import assert_tenant_modules_enabled, require_enabled_module
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.routes.customer_portal import require_portal_user
from app.schemas.travel import (
    TrvAnalyticsSummaryResponse,
    TrvClaimAdjudicateRequest,
    TrvClaimCreate,
    TrvClaimDocVerifyRequest,
    TrvClaimResponse,
    TrvClaimSettleRequest,
    TrvPaginatedResponse,
)
from app.services import insurance_portal_service as ins_portal_svc
from app.services import travel_claim_service as svc
from app.services.insurance_upload_service import upload_insurance_document

router = APIRouter(
    prefix="/api/v1/travel",
    tags=["Travel Insurance Claims & Analytics"],
    dependencies=[Depends(require_enabled_module("customers"))],
)

portal_router = APIRouter(
    prefix="/api/v1/customer-portal/travel/claims",
    tags=["Customer Portal — Travel Insurance Claims"],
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


# ─── Staff Claims ───────────────────────────────────────────────────────────
@router.post(
    "/claims",
    response_model=TrvClaimResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("travel_claim.create"))],
)
@limiter.limit("30/minute")
def intimate_claim_walk_in(
    request: Request,
    response: Response,
    payload: TrvClaimCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.intimate_claim(db, tenant_id, user_id, payload, reported_via="walk_in")


@router.get(
    "/claims",
    response_model=TrvPaginatedResponse[TrvClaimResponse],
    dependencies=[Depends(require_permission("travel_claim.view"))],
)
@limiter.limit("60/minute")
def list_claims(
    request: Request,
    response: Response,
    status_filter: str | None = Query(default=None, alias="status"),
    claim_type: str | None = Query(default=None),
    policy_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_claims(
        db,
        tenant_id,
        status_filter=status_filter,
        claim_type=claim_type,
        policy_id=policy_id,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/claims/{claim_id}",
    response_model=TrvClaimResponse,
    dependencies=[Depends(require_permission("travel_claim.view"))],
)
@limiter.limit("60/minute")
def get_claim(
    request: Request,
    response: Response,
    claim_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.get_claim(db, tenant_id, claim_id)


@router.post(
    "/claims/{claim_id}/documents/upload",
    response_model=TrvClaimResponse,
    dependencies=[Depends(require_permission("travel_claim.update"))],
)
@limiter.limit("30/minute")
async def upload_claim_document(
    request: Request,
    response: Response,
    claim_id: UUID,
    file: UploadFile = File(...),
    doc_type: str = Form(..., min_length=2, max_length=60),
    notes: str | None = Form(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    svc.get_claim_for_upload(db, tenant_id, claim_id)
    file_name, file_url = await upload_insurance_document(file, tenant_id=tenant_id, folder="travel_claims")
    return svc.add_claim_document(
        db,
        tenant_id,
        user_id,
        claim_id,
        doc_type=doc_type,
        file_name=file_name,
        url=file_url,
        notes=notes,
    )


@router.post(
    "/claims/{claim_id}/documents/{doc_id}/verify",
    response_model=TrvClaimResponse,
    dependencies=[Depends(require_permission("travel_claim.adjudicate"))],
)
@limiter.limit("30/minute")
def verify_claim_document(
    request: Request,
    response: Response,
    claim_id: UUID,
    doc_id: str,
    payload: TrvClaimDocVerifyRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.verify_claim_document(
        db,
        tenant_id,
        user_id,
        claim_id,
        doc_id,
        decision=payload.status,
        rejection_reason=payload.rejection_reason,
        ocr_summary=payload.ocr_summary,
    )


@router.post(
    "/claims/{claim_id}/adjudicate",
    response_model=TrvClaimResponse,
    dependencies=[Depends(require_permission("travel_claim.adjudicate"))],
)
@limiter.limit("30/minute")
def adjudicate_claim(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: TrvClaimAdjudicateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.adjudicate_claim(db, tenant_id, user_id, claim_id, payload)


@router.post(
    "/claims/{claim_id}/settle",
    response_model=TrvClaimResponse,
    dependencies=[Depends(require_permission("travel_claim.settle"))],
)
@limiter.limit("30/minute")
def settle_claim(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: TrvClaimSettleRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.settle_claim(db, tenant_id, user_id, claim_id, payload)


@router.get(
    "/claims/{claim_id}/settlement-pdf",
    dependencies=[Depends(require_permission("travel_claim.view"))],
)
@limiter.limit("20/minute")
def download_settlement_pdf(
    request: Request,
    response: Response,
    claim_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    pdf_bytes, fname = svc.get_settlement_pdf_bytes(db, tenant_id, claim_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ─── Staff Analytics ────────────────────────────────────────────────────────
@router.get(
    "/analytics/summary",
    response_model=TrvAnalyticsSummaryResponse,
    dependencies=[Depends(require_permission("travel_policy.view"))],
)
@limiter.limit("60/minute")
def get_analytics_summary(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.get_analytics_summary(db, tenant_id)


# ─── Customer Portal Claims ─────────────────────────────────────────────────
@portal_router.post("", response_model=TrvClaimResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
def portal_intimate_claim(
    request: Request,
    response: Response,
    payload: TrvClaimCreate,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return svc.intimate_claim(db, tenant_id, None, payload, reported_via="portal", customer_id=customer.id)


@portal_router.get("", response_model=TrvPaginatedResponse[TrvClaimResponse])
@limiter.limit("60/minute")
def portal_list_claims(
    request: Request,
    response: Response,
    status_filter: str | None = Query(default=None, alias="status"),
    claim_type: str | None = Query(default=None),
    policy_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return svc.list_claims(
        db,
        tenant_id,
        status_filter=status_filter,
        claim_type=claim_type,
        policy_id=policy_id,
        customer_id=customer.id,
        page=page,
        page_size=page_size,
    )


@portal_router.get("/{claim_id}", response_model=TrvClaimResponse)
@limiter.limit("60/minute")
def portal_get_claim(
    request: Request,
    response: Response,
    claim_id: UUID,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return svc.get_claim(db, tenant_id, claim_id, customer_id=customer.id)


@portal_router.post("/{claim_id}/documents/upload", response_model=TrvClaimResponse)
@limiter.limit("20/minute")
async def portal_upload_claim_document(
    request: Request,
    response: Response,
    claim_id: UUID,
    file: UploadFile = File(...),
    doc_type: str = Form(..., min_length=2, max_length=60),
    notes: str | None = Form(default=None),
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    svc.get_claim_for_upload(db, tenant_id, claim_id, customer_id=customer.id)
    file_name, file_url = await upload_insurance_document(file, tenant_id=tenant_id, folder="travel_claims")
    return svc.add_claim_document(
        db,
        tenant_id,
        None,
        claim_id,
        doc_type=doc_type,
        file_name=file_name,
        url=file_url,
        notes=notes,
        customer_id=customer.id,
    )
