"""Personal Accident (PA) Proposals, Underwriting, Policies, Payment Verification & Schedule PDF."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.industry_modules import require_enabled_module
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.schemas.personal_accident import (
    PaAnalyticsSummaryResponse,
    PaPaginatedResponse,
    PaPolicyIssueRequest,
    PaPolicyPaymentCreate,
    PaPolicyPaymentResponse,
    PaPolicyPaymentVerifyRequest,
    PaPolicyResponse,
    PaPolicyVerifyPaymentRequest,
    PaProposalCreate,
    PaProposalCustomerDecisionRequest,
    PaProposalResponse,
    PaProposalUnderwritingDecisionRequest,
    PaProposalUpdate,
    PaRequirementCreate,
    PaRequirementResponse,
)
from app.services import pa_policy_service as svc

router = APIRouter(
    prefix="/api/v1/personal-accident",
    tags=["Personal Accident Proposals & Policies"],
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


@router.get("/proposals", response_model=PaPaginatedResponse[PaProposalResponse], dependencies=[Depends(require_permission("pa_proposal.view"))])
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
    return svc.list_proposals(db, tenant_id, underwriting_status=underwriting_status, customer_id=customer_id, page=page, page_size=page_size)


@router.get("/proposals/{proposal_id}", response_model=PaProposalResponse, dependencies=[Depends(require_permission("pa_proposal.view"))])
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


@router.post("/proposals", response_model=PaProposalResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("pa_proposal.create"))])
@limiter.limit("30/minute")
def create_proposal(
    request: Request,
    response: Response,
    payload: PaProposalCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_proposal(db, tenant_id, user_id, payload)


@router.patch("/proposals/{proposal_id}", response_model=PaProposalResponse, dependencies=[Depends(require_permission("pa_proposal.update"))])
@limiter.limit("30/minute")
def update_proposal(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: PaProposalUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_proposal(db, tenant_id, user_id, proposal_id, payload)


@router.post("/proposals/{proposal_id}/submit", response_model=PaProposalResponse, dependencies=[Depends(require_permission("pa_proposal.update"))])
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


@router.post("/proposals/{proposal_id}/underwriting-decision", response_model=PaProposalResponse, dependencies=[Depends(require_permission("pa_proposal.update"))])
@limiter.limit("30/minute")
def decide_underwriting(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: PaProposalUnderwritingDecisionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.decide_underwriting(db, tenant_id, user_id, proposal_id, payload)


@router.post("/proposals/{proposal_id}/customer-decision", response_model=PaProposalResponse, dependencies=[Depends(require_permission("pa_proposal.update"))])
@limiter.limit("30/minute")
def respond_proposal_terms(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: PaProposalCustomerDecisionRequest,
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


@router.get("/policies", response_model=PaPaginatedResponse[PaPolicyResponse], dependencies=[Depends(require_permission("pa_policy.view"))])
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
    return svc.list_policies(db, tenant_id, status_filter=status_filter, customer_id=customer_id, page=page, page_size=page_size)


@router.get(
    "/policies/renewals-due",
    response_model=list[PaPolicyResponse],
    dependencies=[Depends(require_permission("pa_policy.view"))],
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


@router.get("/policies/{policy_id}", response_model=PaPolicyResponse, dependencies=[Depends(require_permission("pa_policy.view"))])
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


@router.post("/policies/issue", response_model=PaPolicyResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("pa_policy.create"))])
@limiter.limit("30/minute")
def issue_policy(
    request: Request,
    response: Response,
    payload: PaPolicyIssueRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.issue_policy(db, tenant_id, user_id, payload)


@router.post("/policies/{policy_id}/verify-payment", response_model=PaPolicyResponse, dependencies=[Depends(require_permission("pa_policy.verify_payment"))])
@limiter.limit("30/minute")
def verify_policy_payment(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: PaPolicyVerifyPaymentRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.verify_policy_payment(db, tenant_id, user_id, policy_id, payload)


@router.get("/policies/{policy_id}/schedule-pdf", dependencies=[Depends(require_permission("pa_policy.view"))])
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
    response_model=PaAnalyticsSummaryResponse,
    dependencies=[Depends(require_permission("pa_policy.view"))],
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
    response_model=PaPolicyPaymentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("pa_policy.update"))],
)
@limiter.limit("30/minute")
def record_policy_payment(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: PaPolicyPaymentCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.record_policy_payment(db, tenant_id, user_id, policy_id, payload)


@router.get(
    "/policies/{policy_id}/payments",
    response_model=list[PaPolicyPaymentResponse],
    dependencies=[Depends(require_permission("pa_policy.view"))],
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
    response_model=PaPolicyPaymentResponse,
    dependencies=[Depends(require_permission("pa_policy.verify_payment"))],
)
@limiter.limit("30/minute")
def verify_payment_entry(
    request: Request,
    response: Response,
    payment_id: UUID,
    payload: PaPolicyPaymentVerifyRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.verify_payment_entry(db, tenant_id, user_id, payment_id, payload)


# ─── Walk-in Requirements (Parity Upgrade) ──────────────────────────────────
@router.post(
    "/requirements",
    response_model=PaRequirementResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("pa_proposal.create"))],
)
@limiter.limit("30/minute")
def create_requirement(
    request: Request,
    response: Response,
    payload: PaRequirementCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_requirement(db, tenant_id, user_id, payload, source="walk_in")


@router.get(
    "/requirements",
    response_model=PaPaginatedResponse[PaRequirementResponse],
    dependencies=[Depends(require_permission("pa_proposal.view"))],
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


from app.schemas.personal_accident import (  # noqa: E402
    PaMatchCandidateItem,
    PaPlanSuggestionDecisionRequest,
    PaPlanSuggestionResponse,
    PaPlanSuggestRequest,
)


@router.post(
    "/requirements/{requirement_id}/match-preview",
    response_model=list[PaMatchCandidateItem],
    dependencies=[Depends(require_permission("pa_proposal.view"))],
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
    response_model=PaPlanSuggestionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("pa_proposal.create"))],
)
@limiter.limit("30/minute")
def suggest_plan_for_requirement(
    request: Request,
    response: Response,
    requirement_id: UUID,
    payload: PaPlanSuggestRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.suggest_plan_for_requirement(
        db, tenant_id, user_id, requirement_id, payload.plan_id, valid_days=payload.valid_days
    )


@router.get(
    "/requirements/{requirement_id}/suggestions",
    response_model=list[PaPlanSuggestionResponse],
    dependencies=[Depends(require_permission("pa_proposal.view"))],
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
    response_model=PaPlanSuggestionResponse,
    dependencies=[Depends(require_permission("pa_proposal.update"))],
)
@limiter.limit("30/minute")
def decide_suggestion_staff(
    request: Request,
    response: Response,
    suggestion_id: UUID,
    payload: PaPlanSuggestionDecisionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.decide_suggestion(
        db, tenant_id, user_id, suggestion_id, payload.decision, decline_reason=payload.decline_reason
    )


# ─── Full Parity Staff Routes: Free-Look, Renew, Endorsements & Commissions ───
from app.schemas.personal_accident import (  # noqa: E402
    PaCommissionLedgerResponse,
    PaCommissionPayoutRequest,
    PaEndorsementCreate,
    PaEndorsementDecideRequest,
    PaEndorsementResponse,
    PaFreeLookCancelRequest,
    PaPolicyRenewRequest,
)


@router.post(
    "/policies/{policy_id}/free-look-cancel",
    response_model=PaPolicyResponse,
    dependencies=[Depends(require_permission("pa_policy.update"))],
)
@limiter.limit("20/minute")
def free_look_cancel_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: PaFreeLookCancelRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.free_look_cancel_policy(
        db, tenant_id, user_id, policy_id, payload.reason, cancel_date=payload.cancel_date
    )


@router.post(
    "/policies/{policy_id}/renew",
    response_model=PaPolicyResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("pa_policy.create"))],
)
@limiter.limit("20/minute")
def renew_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: PaPolicyRenewRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.renew_policy(db, tenant_id, user_id, policy_id, renewal_date=payload.renewal_date)


@router.post(
    "/policies/{policy_id}/endorsements",
    response_model=PaEndorsementResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("pa_policy.update"))],
)
@limiter.limit("30/minute")
def create_endorsement(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: PaEndorsementCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_endorsement(
        db, tenant_id, user_id, policy_id, payload.endorsement_type, payload.payload, source="staff"
    )


@router.get(
    "/endorsements",
    response_model=list[PaEndorsementResponse],
    dependencies=[Depends(require_permission("pa_policy.view"))],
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
    response_model=PaEndorsementResponse,
    dependencies=[Depends(require_permission("pa_policy.update"))],
)
@limiter.limit("30/minute")
def decide_endorsement(
    request: Request,
    response: Response,
    endorsement_id: UUID,
    payload: PaEndorsementDecideRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.decide_endorsement(
        db, tenant_id, user_id, endorsement_id, payload.decision, rejection_reason=payload.rejection_reason
    )


@router.get(
    "/commissions/ledger",
    response_model=list[PaCommissionLedgerResponse],
    dependencies=[Depends(require_permission("pa_policy.view"))],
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
    response_model=PaCommissionLedgerResponse,
    dependencies=[Depends(require_permission("pa_policy.verify_payment"))],
)
@limiter.limit("30/minute")
def payout_commission_ledger(
    request: Request,
    response: Response,
    ledger_id: UUID,
    payload: PaCommissionPayoutRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.payout_commission_ledger(db, tenant_id, user_id, ledger_id, payload.payout_reference)
