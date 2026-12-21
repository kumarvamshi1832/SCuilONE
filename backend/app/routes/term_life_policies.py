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
    TlPolicyPaymentCreate,
    TlPolicyPaymentResponse,
    TlPolicyPaymentVerifyRequest,
    TlPolicyResponse,
    TlPolicyVerifyPaymentRequest,
    TlProposalCreate,
    TlProposalCustomerDecisionRequest,
    TlProposalResponse,
    TlProposalUnderwritingDecisionRequest,
    TlProposalUpdate,
    TlRequirementCreate,
    TlRequirementResponse,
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
    return svc.respond_proposal_terms(
        db,
        tenant_id,
        user_id,
        proposal_id,
        payload.decision,
        decline_reason=payload.decline_reason,
    )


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
    "/policies/renewals-due",
    response_model=list[TlPolicyResponse],
    dependencies=[Depends(require_permission("tl_policy.view"))],
)
@limiter.limit("60/minute")
def list_renewals_due(
    request: Request,
    response: Response,
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_renewals_due(db, tenant_id, days=days)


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


# ─── Policy Payments Ledger (Parity Upgrade) ────────────────────────────────
@router.post(
    "/policies/{policy_id}/payments",
    response_model=TlPolicyPaymentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("tl_policy.update"))],
)
@limiter.limit("30/minute")
def record_policy_payment(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: TlPolicyPaymentCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.record_policy_payment(db, tenant_id, user_id, policy_id, payload)


@router.get(
    "/policies/{policy_id}/payments",
    response_model=list[TlPolicyPaymentResponse],
    dependencies=[Depends(require_permission("tl_policy.view"))],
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
    "/payments/{payment_id}/verify",
    response_model=TlPolicyPaymentResponse,
    dependencies=[Depends(require_permission("tl_policy.verify_payment"))],
)
@limiter.limit("30/minute")
def verify_payment_entry(
    request: Request,
    response: Response,
    payment_id: UUID,
    payload: TlPolicyPaymentVerifyRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.verify_payment_entry(db, tenant_id, user_id, payment_id, payload)


# ─── Walk-in Requirements (Parity Upgrade) ──────────────────────────────────
@router.post(
    "/requirements",
    response_model=TlRequirementResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("tl_proposal.create"))],
)
@limiter.limit("30/minute")
def create_requirement(
    request: Request,
    response: Response,
    payload: TlRequirementCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_requirement(db, tenant_id, user_id, payload, source="walk_in")


@router.get(
    "/requirements",
    response_model=TlPaginatedResponse[TlRequirementResponse],
    dependencies=[Depends(require_permission("tl_proposal.view"))],
)
@limiter.limit("60/minute")
def list_requirements(
    request: Request,
    response: Response,
    customer_id: UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    source_filter: str | None = Query(default=None, alias="source"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_requirements(
        db,
        tenant_id,
        customer_id=customer_id,
        status_filter=status_filter,
        source_filter=source_filter,
        page=page,
        page_size=page_size,
    )


from app.schemas.term_life import (  # noqa: E402
    TlMatchCandidateItem,
    TlPlanSuggestionDecisionRequest,
    TlPlanSuggestionResponse,
    TlPlanSuggestRequest,
)


@router.post(
    "/requirements/{requirement_id}/match-preview",
    response_model=list[TlMatchCandidateItem],
    dependencies=[Depends(require_permission("tl_proposal.view"))],
)
@limiter.limit("60/minute")
def match_preview_requirement(
    request: Request,
    response: Response,
    requirement_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.match_plans_for_requirement(db, tenant_id, requirement_id)


@router.post(
    "/requirements/{requirement_id}/suggest",
    response_model=TlPlanSuggestionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("tl_proposal.create"))],
)
@limiter.limit("30/minute")
def suggest_plan_for_requirement(
    request: Request,
    response: Response,
    requirement_id: UUID,
    payload: TlPlanSuggestRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.suggest_plan_for_requirement(
        db,
        tenant_id,
        user_id,
        requirement_id,
        payload.plan_id,
        valid_days=payload.valid_days,
        selected_rider_ids=payload.selected_rider_ids,
    )


@router.get(
    "/requirements/{requirement_id}/suggestions",
    response_model=list[TlPlanSuggestionResponse],
    dependencies=[Depends(require_permission("tl_proposal.view"))],
)
@limiter.limit("60/minute")
def list_suggestions_for_requirement(
    request: Request,
    response: Response,
    requirement_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_suggestions_for_requirement(db, tenant_id, requirement_id)


@router.post(
    "/requirements/suggestions/{suggestion_id}/decision",
    response_model=TlPlanSuggestionResponse,
    dependencies=[Depends(require_permission("tl_proposal.update"))],
)
@limiter.limit("30/minute")
def decide_suggestion_staff(
    request: Request,
    response: Response,
    suggestion_id: UUID,
    payload: TlPlanSuggestionDecisionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.decide_suggestion(
        db, tenant_id, user_id, suggestion_id, payload.decision, decline_reason=payload.decline_reason
    )


# ─── Full Parity Staff Routes: Free-Look, Revival, 80C PDF, Endorsements & Commissions ───
from app.schemas.term_life import (  # noqa: E402
    TlCommissionLedgerResponse,
    TlCommissionPayoutRequest,
    TlEndorsementCreate,
    TlEndorsementDecideRequest,
    TlEndorsementResponse,
    TlFreeLookCancelRequest,
    TlPolicyReviveRequest,
)


@router.post(
    "/policies/{policy_id}/free-look-cancel",
    response_model=TlPolicyResponse,
    dependencies=[Depends(require_permission("tl_policy.update"))],
)
@limiter.limit("20/minute")
def free_look_cancel_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: TlFreeLookCancelRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.free_look_cancel_policy(
        db, tenant_id, user_id, policy_id, payload.reason, cancel_date=payload.cancel_date
    )


@router.post(
    "/policies/{policy_id}/revive",
    response_model=TlPolicyResponse,
    dependencies=[Depends(require_permission("tl_policy.update"))],
)
@limiter.limit("20/minute")
def revive_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: TlPolicyReviveRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.revive_policy(db, tenant_id, user_id, policy_id, payload.revival_date)


@router.get(
    "/policies/{policy_id}/tax-certificate-pdf",
    dependencies=[Depends(require_permission("tl_policy.view"))],
)
@limiter.limit("20/minute")
def download_tax_certificate_pdf(
    request: Request,
    response: Response,
    policy_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    pdf_bytes, fname = svc.get_tax_certificate_pdf_bytes(db, tenant_id, policy_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.post(
    "/policies/{policy_id}/endorsements",
    response_model=TlEndorsementResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("tl_policy.update"))],
)
@limiter.limit("30/minute")
def create_endorsement(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: TlEndorsementCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_endorsement(
        db, tenant_id, user_id, policy_id, payload.endorsement_type, payload.payload, source="staff"
    )


@router.get(
    "/endorsements",
    response_model=list[TlEndorsementResponse],
    dependencies=[Depends(require_permission("tl_policy.view"))],
)
@limiter.limit("60/minute")
def list_endorsements(
    request: Request,
    response: Response,
    policy_id: UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_endorsements(db, tenant_id, policy_id=policy_id, status_filter=status_filter)


@router.post(
    "/endorsements/{endorsement_id}/decide",
    response_model=TlEndorsementResponse,
    dependencies=[Depends(require_permission("tl_policy.update"))],
)
@limiter.limit("30/minute")
def decide_endorsement(
    request: Request,
    response: Response,
    endorsement_id: UUID,
    payload: TlEndorsementDecideRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.decide_endorsement(
        db, tenant_id, user_id, endorsement_id, payload.decision, rejection_reason=payload.rejection_reason
    )


@router.get(
    "/commissions/ledger",
    response_model=list[TlCommissionLedgerResponse],
    dependencies=[Depends(require_permission("tl_policy.view"))],
)
@limiter.limit("60/minute")
def list_commission_ledger(
    request: Request,
    response: Response,
    policy_id: UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_commission_ledger(db, tenant_id, policy_id=policy_id, status_filter=status_filter)


@router.post(
    "/commissions/ledger/{ledger_id}/payout",
    response_model=TlCommissionLedgerResponse,
    dependencies=[Depends(require_permission("tl_policy.verify_payment"))],
)
@limiter.limit("30/minute")
def payout_commission_ledger(
    request: Request,
    response: Response,
    ledger_id: UUID,
    payload: TlCommissionPayoutRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.payout_commission_ledger(db, tenant_id, user_id, ledger_id, payload.payout_reference)
