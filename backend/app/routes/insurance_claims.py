from __future__ import annotations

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
    CashlessFinalBillRequest,
    CashlessPreauthCreate,
    ClaimAdjudicateRequest,
    ClaimQueryRequest,
    ClaimResubmitRequest,
    ClaimRulePreviewRequest,
    ClaimRulePreviewResponse,
    ClaimSettleRequest,
    InsClaimResponse,
    InsClaimStatusHistoryResponse,
    PreauthDecisionRequest,
    ReimbursementClaimCreate,
)
from app.services import insurance_claim_service as svc
from app.services.insurance_upload_service import upload_insurance_document

router = APIRouter(
    prefix="/api/v1/insurance/claims",
    tags=["Health Insurance Claims"],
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
    response_model=PaginatedResponse[InsClaimResponse],
    dependencies=[Depends(require_permission("ins_claim.view"))],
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


@router.post(
    "/rule-preview",
    response_model=ClaimRulePreviewResponse,
    dependencies=[Depends(require_permission("ins_claim.view"))],
)
@limiter.limit("60/minute")
def preview_claim_rules(
    request: Request,
    response: Response,
    payload: ClaimRulePreviewRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.preview_claim_rules(db, tenant_id, payload)


@router.get(
    "/{claim_id}",
    response_model=InsClaimResponse,
    dependencies=[Depends(require_permission("ins_claim.view"))],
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
    return svc.get_claim_detail(db, tenant_id, claim_id)


@router.get(
    "/{claim_id}/timeline",
    response_model=list[InsClaimStatusHistoryResponse],
    dependencies=[Depends(require_permission("ins_claim.view"))],
)
@limiter.limit("60/minute")
def get_claim_timeline(
    request: Request,
    response: Response,
    claim_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.get_claim_timeline(db, tenant_id, claim_id)


@router.post(
    "/cashless/preauth",
    response_model=InsClaimResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_claim.create"))],
)
@limiter.limit("30/minute")
def submit_cashless_preauth(
    request: Request,
    response: Response,
    payload: CashlessPreauthCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.submit_cashless_preauth(db, tenant_id, user_id, payload)


@router.post(
    "/{claim_id}/preauth-decision",
    response_model=InsClaimResponse,
    dependencies=[Depends(require_permission("ins_claim.adjudicate"))],
)
@limiter.limit("30/minute")
def decide_cashless_preauth(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: PreauthDecisionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.decide_cashless_preauth(db, tenant_id, user_id, claim_id, payload)


@router.post(
    "/{claim_id}/final-bill",
    response_model=InsClaimResponse,
    dependencies=[Depends(require_permission("ins_claim.update"))],
)
@limiter.limit("30/minute")
def submit_cashless_final_bill(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: CashlessFinalBillRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.submit_cashless_final_bill(db, tenant_id, user_id, claim_id, payload)


@router.post(
    "/reimbursement",
    response_model=InsClaimResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_claim.create"))],
)
@limiter.limit("30/minute")
def submit_reimbursement_claim(
    request: Request,
    response: Response,
    payload: ReimbursementClaimCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.submit_reimbursement_claim(db, tenant_id, user_id, payload)


@router.post(
    "/{claim_id}/query",
    response_model=InsClaimResponse,
    dependencies=[Depends(require_permission("ins_claim.adjudicate"))],
)
@limiter.limit("30/minute")
def raise_claim_query(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: ClaimQueryRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.raise_claim_query(db, tenant_id, user_id, claim_id, payload)


@router.post(
    "/{claim_id}/resubmit",
    response_model=InsClaimResponse,
    dependencies=[Depends(require_permission("ins_claim.update"))],
)
@limiter.limit("30/minute")
def resubmit_claim(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: ClaimResubmitRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.resubmit_queried_claim(db, tenant_id, user_id, claim_id, payload)


@router.post(
    "/{claim_id}/adjudicate",
    response_model=InsClaimResponse,
    dependencies=[Depends(require_permission("ins_claim.adjudicate"))],
)
@limiter.limit("30/minute")
def adjudicate_claim(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: ClaimAdjudicateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.adjudicate_claim(db, tenant_id, user_id, claim_id, payload)


@router.post(
    "/{claim_id}/settle",
    response_model=InsClaimResponse,
    dependencies=[Depends(require_permission("ins_claim.adjudicate"))],
)
@limiter.limit("30/minute")
def settle_claim(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: ClaimSettleRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.settle_claim(db, tenant_id, user_id, claim_id, payload)


@router.post(
    "/{claim_id}/documents/upload",
    response_model=InsClaimResponse,
    dependencies=[Depends(require_permission("ins_claim.update"))],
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
    file_name, file_url = await upload_insurance_document(file, tenant_id=tenant_id, folder="claims")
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


@router.get(
    "/{claim_id}/letter-pdf",
    dependencies=[Depends(require_permission("ins_claim.view"))],
)
@limiter.limit("20/minute")
def download_claim_letter_pdf(
    request: Request,
    response: Response,
    claim_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    pdf_bytes, fname = svc.get_claim_letter_pdf_bytes(db, tenant_id, claim_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


from typing import Literal as _Literal  # noqa: E402
from pydantic import BaseModel as _BaseModel  # noqa: E402


class _ClaimDocVerifyRequest(_BaseModel):
    status: _Literal["verified", "rejected"]
    rejection_reason: str | None = None
    ocr_summary: dict | None = None


@router.post(
    "/{claim_id}/documents/{doc_id}/verify",
    response_model=InsClaimResponse,
    dependencies=[Depends(require_permission("ins_claim.adjudicate"))],
)
@limiter.limit("30/minute")
def verify_claim_document_route(
    request: Request,
    response: Response,
    claim_id: UUID,
    doc_id: str,
    payload: _ClaimDocVerifyRequest,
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


# ─── Cashless Pre-Auth Enhancements ─────────────────────────────────────────
from datetime import datetime as _dt  # noqa: E402
from decimal import Decimal as _Decimal  # noqa: E402
from typing import Literal as _Literal  # noqa: E402
from pydantic import BaseModel as _BaseModel, ConfigDict as _ConfigDict, Field as _Field  # noqa: E402


class _PreauthEnhancementCreate(_BaseModel):
    additional_requested_amount: _Decimal = _Field(..., gt=_Decimal("0"))
    medical_justification: str = _Field(..., min_length=1, max_length=4000)


class _PreauthEnhancementDecision(_BaseModel):
    decision: _Literal["approved", "partially_approved", "rejected"]
    approved_additional_amount: _Decimal | None = _Field(default=None, ge=_Decimal("0"))
    decision_reason: str | None = None


class _PreauthEnhancementResponse(_BaseModel):
    model_config = _ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    claim_id: UUID
    previous_approved_amount: _Decimal
    additional_requested_amount: _Decimal
    medical_justification: str
    status: str
    approved_additional_amount: _Decimal | None
    decision_reason: str | None
    decided_by_user_id: UUID | None
    decided_at: _dt | None
    created_at: _dt
    updated_at: _dt


@router.post(
    "/{claim_id}/enhancements",
    response_model=_PreauthEnhancementResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_claim.create"))],
)
@limiter.limit("30/minute")
def submit_preauth_enhancement_route(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: _PreauthEnhancementCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.submit_preauth_enhancement(
        db,
        tenant_id,
        user_id,
        claim_id,
        additional_requested_amount=payload.additional_requested_amount,
        medical_justification=payload.medical_justification,
    )


@router.get(
    "/{claim_id}/enhancements",
    response_model=list[_PreauthEnhancementResponse],
    dependencies=[Depends(require_permission("ins_claim.view"))],
)
@limiter.limit("60/minute")
def list_preauth_enhancements_route(
    request: Request,
    response: Response,
    claim_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_preauth_enhancements(db, tenant_id, claim_id)


@router.post(
    "/{claim_id}/enhancements/{enhancement_id}/decision",
    response_model=_PreauthEnhancementResponse,
    dependencies=[Depends(require_permission("ins_claim.adjudicate"))],
)
@limiter.limit("30/minute")
def decide_preauth_enhancement_route(
    request: Request,
    response: Response,
    claim_id: UUID,
    enhancement_id: UUID,
    payload: _PreauthEnhancementDecision,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.decide_preauth_enhancement(
        db,
        tenant_id,
        user_id,
        claim_id,
        enhancement_id,
        decision=payload.decision,
        approved_additional_amount=payload.approved_additional_amount,
        decision_reason=payload.decision_reason,
    )
