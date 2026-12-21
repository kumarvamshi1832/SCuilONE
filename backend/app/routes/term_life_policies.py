"""Term Life Proposals, Underwriting, Policy Issuance, Payment Verification & Schedule PDF."""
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
    TlAnalyticsSummaryResponse,
    TlPaginatedResponse,
    TlPolicyIssueRequest,
    TlPolicyResponse,
    TlPolicyVerifyPaymentRequest,
    TlProposalCreate,
    TlProposalCustomerDecisionRequest,
    TlProposalResponse,
    TlProposalUnderwritingDecisionRequest,
    TlProposalUpdate,
)
from app.services import term_life_policy_service as svc

router = APIRouter(
    prefix="/api/v1/term-life",
    tags=["Term Life Proposals & Policies"],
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


# ─── Proposals & Underwriting ───────────────────────────────────────────────
@router.get(
    "/proposals",
    response_model=TlPaginatedResponse[TlProposalResponse],
    dependencies=[Depends(require_permission("tl_proposal.view"))],
)
@limiter.limit("60/minute")
def list_proposals(
    request: Request,
    response: Response,
    underwriting_status: str | None = Query(default=None),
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
    response_model=TlProposalResponse,
    dependencies=[Depends(require_permission("tl_proposal.view"))],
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
    response_model=TlProposalResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("tl_proposal.create"))],
)
@limiter.limit("30/minute")
def create_proposal(
    request: Request,
    response: Response,
    payload: TlProposalCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_proposal(db, tenant_id, user_id, payload)


@router.patch(
    "/proposals/{proposal_id}",
    response_model=TlProposalResponse,
    dependencies=[Depends(require_permission("tl_proposal.update"))],
)
@limiter.limit("30/minute")
def update_proposal(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: TlProposalUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_proposal(db, tenant_id, user_id, proposal_id, payload)


@router.post(
    "/proposals/{proposal_id}/submit",
    response_model=TlProposalResponse,
    dependencies=[Depends(require_permission("tl_proposal.update"))],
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


@router.post(
    "/proposals/{proposal_id}/underwriting-decision",
    response_model=TlProposalResponse,
    dependencies=[Depends(require_permission("tl_underwriting.decide"))],
)
@limiter.limit("30/minute")
def decide_underwriting(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: TlProposalUnderwritingDecisionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.decide_underwriting(db, tenant_id, user_id, proposal_id, payload)


@router.post(
    "/proposals/{proposal_id}/customer-decision",
    response_model=TlProposalResponse,
    dependencies=[Depends(require_permission("tl_proposal.update"))],
)
@limiter.limit("30/minute")
def respond_proposal_terms(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: TlProposalCustomerDecisionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.respond_proposal_terms(db, tenant_id, user_id, proposal_id, payload.decision)


# ─── Policies ───────────────────────────────────────────────────────────────
@router.get(
    "/policies",
    response_model=TlPaginatedResponse[TlPolicyResponse],
    dependencies=[Depends(require_permission("tl_policy.view"))],
)
@limiter.limit("60/minute")
def list_policies(
    request: Request,
    response: Response,
    status_filter: str | None = Query(default=None, alias="status"),
    customer_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_policies(
        db, tenant_id, status_filter=status_filter, customer_id=customer_id, page=page, page_size=page_size
    )


@router.get(
    "/policies/{policy_id}",
    response_model=TlPolicyResponse,
    dependencies=[Depends(require_permission("tl_policy.view"))],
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
    "/policies/issue",
    response_model=TlPolicyResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("tl_policy.create"))],
)
@limiter.limit("30/minute")
def issue_policy(
    request: Request,
    response: Response,
    payload: TlPolicyIssueRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.issue_policy(db, tenant_id, user_id, payload)


@router.post(
    "/policies/{policy_id}/verify-payment",
    response_model=TlPolicyResponse,
    dependencies=[Depends(require_permission("tl_policy.verify_payment"))],
)
@limiter.limit("30/minute")
def verify_policy_payment(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: TlPolicyVerifyPaymentRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.verify_policy_payment(db, tenant_id, user_id, policy_id, payload)


@router.get(
    "/policies/{policy_id}/schedule-pdf",
    dependencies=[Depends(require_permission("tl_policy.view"))],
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
    pdf_bytes, fname = svc.get_policy_schedule_pdf_bytes(db, tenant_id, policy_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get(
    "/analytics/summary",
    response_model=TlAnalyticsSummaryResponse,
    dependencies=[Depends(require_permission("tl_policy.view"))],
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
