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
    InsProposalCreate,
    InsProposalDocumentAdd,
    InsProposalResponse,
    InsProposalUpdate,
    ProposalTermsDecisionRequest,
    UnderwritingDecisionRequest,
)
from app.services import insurance_proposal_service as svc
from app.services.insurance_upload_service import upload_insurance_document

router = APIRouter(
    prefix="/api/v1/insurance",
    tags=["Health Insurance Proposals & Underwriting"],
    dependencies=[Depends(require_enabled_module("leads"))],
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


# ─── Proposals ──────────────────────────────────────────────────────────────
@router.get(
    "/proposals",
    response_model=PaginatedResponse[InsProposalResponse],
    dependencies=[Depends(require_permission("ins_proposal.view"))],
)
@limiter.limit("60/minute")
def list_proposals(
    request: Request,
    response: Response,
    underwriting_status: str | None = Query(default=None, alias="status"),
    customer_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_proposals(
        db,
        tenant_id,
        underwriting_status=underwriting_status,
        customer_id=customer_id,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/proposals/{proposal_id}",
    response_model=InsProposalResponse,
    dependencies=[Depends(require_permission("ins_proposal.view"))],
)
@limiter.limit("60/minute")
def get_proposal(
    request: Request,
    response: Response,
    proposal_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.get_proposal(db, tenant_id, proposal_id)


@router.post(
    "/proposals",
    response_model=InsProposalResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_proposal.create"))],
)
@limiter.limit("30/minute")
def create_proposal(
    request: Request,
    response: Response,
    payload: InsProposalCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_proposal(db, tenant_id, user_id, payload)


@router.patch(
    "/proposals/{proposal_id}",
    response_model=InsProposalResponse,
    dependencies=[Depends(require_permission("ins_proposal.update"))],
)
@limiter.limit("30/minute")
def update_proposal(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: InsProposalUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_proposal(db, tenant_id, user_id, proposal_id, payload)


@router.post(
    "/proposals/{proposal_id}/documents",
    response_model=InsProposalResponse,
    dependencies=[Depends(require_permission("ins_proposal.update"))],
)
@limiter.limit("30/minute")
def add_proposal_document(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: InsProposalDocumentAdd,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.add_proposal_document(db, tenant_id, user_id, proposal_id, payload)


@router.post(
    "/proposals/{proposal_id}/documents/upload",
    response_model=InsProposalResponse,
    dependencies=[Depends(require_permission("ins_proposal.update"))],
)
@limiter.limit("30/minute")
async def upload_proposal_document(
    request: Request,
    response: Response,
    proposal_id: UUID,
    file: UploadFile = File(...),
    doc_type: str = Form(..., min_length=2, max_length=60),
    notes: str | None = Form(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    prop = svc.get_proposal(db, tenant_id, proposal_id)
    if prop.underwriting_status in ("approved", "rejected"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot attach documents to a '{prop.underwriting_status}' proposal.",
        )
    file_name, file_url = await upload_insurance_document(file, tenant_id=tenant_id, folder="proposals")
    return svc.add_proposal_document(
        db,
        tenant_id,
        user_id,
        proposal_id,
        InsProposalDocumentAdd(doc_type=doc_type, file_name=file_name, url=file_url, notes=notes),
    )


@router.post(
    "/proposals/{proposal_id}/submit",
    response_model=InsProposalResponse,
    dependencies=[Depends(require_permission("ins_proposal.update"))],
)
@limiter.limit("30/minute")
def submit_proposal(
    request: Request,
    response: Response,
    proposal_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.submit_proposal(db, tenant_id, user_id, proposal_id)


# ─── Underwriting Queue ─────────────────────────────────────────────────────
@router.get(
    "/underwriting/queue",
    response_model=PaginatedResponse[InsProposalResponse],
    dependencies=[Depends(require_permission("ins_underwriting.view"))],
)
@limiter.limit("60/minute")
def list_underwriting_queue(
    request: Request,
    response: Response,
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_underwriting_queue(db, tenant_id, status_filter=status_filter, page=page, page_size=page_size)


@router.post(
    "/underwriting/{proposal_id}/decide",
    response_model=InsProposalResponse,
    dependencies=[Depends(require_permission("ins_underwriting.decide"))],
)
@limiter.limit("30/minute")
def decide_underwriting(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: UnderwritingDecisionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.decide_underwriting(db, tenant_id, user_id, proposal_id, payload)


@router.post(
    "/proposals/{proposal_id}/customer-terms",
    response_model=InsProposalResponse,
    dependencies=[Depends(require_permission("ins_proposal.update"))],
)
@limiter.limit("30/minute")
def record_proposal_customer_terms(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: ProposalTermsDecisionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.respond_proposal_terms(
        db,
        tenant_id,
        user_id,
        proposal_id,
        payload.decision,
        payload.note,
        decline_reason=payload.decline_reason,
    )
