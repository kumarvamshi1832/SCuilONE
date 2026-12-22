"""Motor / Vehicle Insurance Claims routes (Staff)."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.industry_modules import require_enabled_module
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.schemas.motor import (
    MotorClaimAdjudicateRequest,
    MotorClaimCreate,
    MotorClaimDocVerifyRequest,
    MotorClaimHistoryResponse,
    MotorClaimQueryRequest,
    MotorClaimResponse,
    MotorClaimSettleRequest,
    MotorPaginatedResponse,
)
from app.services import motor_claim_service as svc
from app.services.insurance_upload_service import upload_insurance_document

router = APIRouter(
    prefix="/api/v1/motor/claims",
    tags=["Motor Insurance Claims"],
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


@router.post("", response_model=MotorClaimResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("motor_claim.create"))])
@limiter.limit("30/minute")
def intimate_claim_walk_in(
    request: Request,
    response: Response,
    payload: MotorClaimCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.intimate_claim(db, tenant_id, user_id, payload, reported_via="walk_in")


@router.get("", response_model=MotorPaginatedResponse[MotorClaimResponse], dependencies=[Depends(require_permission("motor_claim.view"))])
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
    return svc.list_claims(db, tenant_id, status_filter=status_filter, claim_type=claim_type, policy_id=policy_id, page=page, page_size=page_size)


@router.get("/{claim_id}", response_model=MotorClaimResponse, dependencies=[Depends(require_permission("motor_claim.view"))])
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


@router.get("/{claim_id}/timeline", response_model=list[MotorClaimHistoryResponse], dependencies=[Depends(require_permission("motor_claim.view"))])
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


@router.post("/{claim_id}/documents/upload", response_model=MotorClaimResponse, dependencies=[Depends(require_permission("motor_claim.update"))])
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
    file_name, file_url = await upload_insurance_document(file, tenant_id=tenant_id, folder="motor_claims")
    return svc.add_claim_document(db, tenant_id, user_id, claim_id, doc_type=doc_type, file_name=file_name, url=file_url, notes=notes)


@router.post("/{claim_id}/documents/{doc_id}/verify", response_model=MotorClaimResponse, dependencies=[Depends(require_permission("motor_claim.adjudicate"))])
@limiter.limit("30/minute")
def verify_claim_document(
    request: Request,
    response: Response,
    claim_id: UUID,
    doc_id: str,
    payload: MotorClaimDocVerifyRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.verify_claim_document(
        db, tenant_id, user_id, claim_id, doc_id, decision=payload.status, rejection_reason=payload.rejection_reason, ocr_summary=payload.ocr_summary
    )


@router.post("/{claim_id}/query", response_model=MotorClaimResponse, dependencies=[Depends(require_permission("motor_claim.adjudicate"))])
@limiter.limit("30/minute")
def raise_claim_query(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: MotorClaimQueryRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.raise_claim_query(db, tenant_id, user_id, claim_id, payload)


@router.post("/{claim_id}/adjudicate", response_model=MotorClaimResponse, dependencies=[Depends(require_permission("motor_claim.adjudicate"))])
@limiter.limit("30/minute")
def adjudicate_claim(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: MotorClaimAdjudicateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.adjudicate_claim(db, tenant_id, user_id, claim_id, payload)


@router.post("/{claim_id}/settle", response_model=MotorClaimResponse, dependencies=[Depends(require_permission("motor_claim.settle"))])
@limiter.limit("30/minute")
def settle_claim(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: MotorClaimSettleRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.settle_claim(db, tenant_id, user_id, claim_id, payload)


@router.get("/{claim_id}/settlement-pdf", dependencies=[Depends(require_permission("motor_claim.view"))])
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
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fname}"'})
