"""Motor Insurance Proposals, Underwriting, Policies, Payments, Commissions, Endorsements & Schedule PDF routes."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.industry_modules import require_enabled_module
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.schemas.motor import (
    MotorCommissionLedgerResponse,
    MotorCommissionPayoutRequest,
    MotorEndorsementCreate,
    MotorEndorsementDecideRequest,
    MotorEndorsementResponse,
    MotorFreeLookCancelRequest,
    MotorPaginatedResponse,
    MotorPolicyIssueRequest,
    MotorPolicyPaymentCreate,
    MotorPolicyPaymentResponse,
    MotorPolicyPaymentVerifyRequest,
    MotorPolicyRenewRequest,
    MotorPolicyResponse,
    MotorPolicyVerifyPaymentRequest,
    MotorProposalCreate,
    MotorProposalCustomerDecisionRequest,
    MotorProposalResponse,
    MotorProposalUnderwritingDecisionRequest,
    MotorProposalUpdate,
)
from app.services import motor_policy_service as svc

router = APIRouter(
    prefix="/api/v1/motor",
    tags=["Motor Insurance Proposals & Policies"],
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


# ─── Proposals ──────────────────────────────────────────────────────────────
@router.get("/proposals", response_model=MotorPaginatedResponse[MotorProposalResponse], dependencies=[Depends(require_permission("motor_proposal.view"))])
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


@router.get("/proposals/{proposal_id}", response_model=MotorProposalResponse, dependencies=[Depends(require_permission("motor_proposal.view"))])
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


@router.post("/proposals", response_model=MotorProposalResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("motor_proposal.create"))])
@limiter.limit("30/minute")
def create_proposal(
    request: Request,
    response: Response,
    payload: MotorProposalCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_proposal(db, tenant_id, user_id, payload)


@router.patch("/proposals/{proposal_id}", response_model=MotorProposalResponse, dependencies=[Depends(require_permission("motor_proposal.update"))])
@limiter.limit("30/minute")
def update_proposal(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: MotorProposalUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_proposal(db, tenant_id, user_id, proposal_id, payload)


@router.post("/proposals/{proposal_id}/submit", response_model=MotorProposalResponse, dependencies=[Depends(require_permission("motor_proposal.update"))])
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


@router.post("/proposals/{proposal_id}/underwriting-decision", response_model=MotorProposalResponse, dependencies=[Depends(require_permission("motor_proposal.update"))])
@limiter.limit("30/minute")
def decide_underwriting(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: MotorProposalUnderwritingDecisionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.decide_underwriting(db, tenant_id, user_id, proposal_id, payload)


@router.post("/proposals/{proposal_id}/customer-decision", response_model=MotorProposalResponse, dependencies=[Depends(require_permission("motor_proposal.update"))])
@limiter.limit("30/minute")
def respond_proposal_terms(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: MotorProposalCustomerDecisionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.respond_proposal_terms(db, tenant_id, user_id, proposal_id, payload.decision, decline_reason=payload.decline_reason)


# ─── Policies (renewals-due BEFORE /{policy_id}) ────────────────────────────
@router.get("/policies/renewals-due", response_model=list[MotorPolicyResponse], dependencies=[Depends(require_permission("motor_policy.view"))])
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


@router.get("/policies", response_model=MotorPaginatedResponse[MotorPolicyResponse], dependencies=[Depends(require_permission("motor_policy.view"))])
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


@router.get("/policies/{policy_id}", response_model=MotorPolicyResponse, dependencies=[Depends(require_permission("motor_policy.view"))])
@limiter.limit("60/minute")
def get_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.get_policy(db, tenant_id, policy_id)


@router.post("/policies/issue", response_model=MotorPolicyResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("motor_policy.create"))])
@limiter.limit("30/minute")
def issue_policy(
    request: Request,
    response: Response,
    payload: MotorPolicyIssueRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.issue_policy(db, tenant_id, user_id, payload)


@router.post("/policies/{policy_id}/free-look-cancel", response_model=MotorPolicyResponse, dependencies=[Depends(require_permission("motor_policy.update"))])
@limiter.limit("20/minute")
def free_look_cancel_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: MotorFreeLookCancelRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.free_look_cancel_policy(db, tenant_id, user_id, policy_id, payload.reason, cancel_date=payload.cancel_date)


@router.post("/policies/{policy_id}/renew", response_model=MotorPolicyResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("motor_policy.create"))])
@limiter.limit("20/minute")
def renew_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: MotorPolicyRenewRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.renew_policy(db, tenant_id, user_id, policy_id, renewal_date=payload.renewal_date, idv_amount=payload.idv_amount)


@router.get("/policies/{policy_id}/schedule-pdf", dependencies=[Depends(require_permission("motor_policy.view"))])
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
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


# ─── Payments & Commissions ─────────────────────────────────────────────────
@router.post("/policies/{policy_id}/verify-payment", response_model=MotorPolicyResponse, dependencies=[Depends(require_permission("motor_policy.verify_payment"))])
@limiter.limit("30/minute")
def verify_policy_payment(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: MotorPolicyVerifyPaymentRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.verify_policy_payment(db, tenant_id, user_id, policy_id, payload)


@router.post("/policies/{policy_id}/payments", response_model=MotorPolicyPaymentResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("motor_policy.update"))])
@limiter.limit("30/minute")
def record_policy_payment(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: MotorPolicyPaymentCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.record_policy_payment(db, tenant_id, user_id, policy_id, payload)


@router.get("/policies/{policy_id}/payments", response_model=list[MotorPolicyPaymentResponse], dependencies=[Depends(require_permission("motor_policy.view"))])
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


@router.post("/payments/{payment_id}/verify", response_model=MotorPolicyPaymentResponse, dependencies=[Depends(require_permission("motor_policy.verify_payment"))])
@limiter.limit("30/minute")
def verify_payment_entry(
    request: Request,
    response: Response,
    payment_id: UUID,
    payload: MotorPolicyPaymentVerifyRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.verify_payment_entry(db, tenant_id, user_id, payment_id, payload)


@router.get("/commissions/ledger", response_model=list[MotorCommissionLedgerResponse], dependencies=[Depends(require_permission("motor_policy.view"))])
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


@router.post("/commissions/ledger/{ledger_id}/payout", response_model=MotorCommissionLedgerResponse, dependencies=[Depends(require_permission("motor_policy.verify_payment"))])
@limiter.limit("30/minute")
def payout_commission_ledger(
    request: Request,
    response: Response,
    ledger_id: UUID,
    payload: MotorCommissionPayoutRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.payout_commission_ledger(db, tenant_id, user_id, ledger_id, payload.payout_reference)


# ─── Endorsements ───────────────────────────────────────────────────────────
@router.post("/policies/{policy_id}/endorsements", response_model=MotorEndorsementResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("motor_policy.update"))])
@limiter.limit("30/minute")
def create_endorsement(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: MotorEndorsementCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_endorsement(db, tenant_id, user_id, policy_id, payload.endorsement_type, payload.payload, source="staff")


@router.get("/endorsements", response_model=list[MotorEndorsementResponse], dependencies=[Depends(require_permission("motor_policy.view"))])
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


@router.post("/endorsements/{endorsement_id}/decide", response_model=MotorEndorsementResponse, dependencies=[Depends(require_permission("motor_policy.update"))])
@limiter.limit("30/minute")
def decide_endorsement(
    request: Request,
    response: Response,
    endorsement_id: UUID,
    payload: MotorEndorsementDecideRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.decide_endorsement(db, tenant_id, user_id, endorsement_id, payload.decision, rejection_reason=payload.rejection_reason)


from app.schemas.motor import MotorAnalyticsSummaryResponse  # noqa: E402
from app.services import motor_claim_service as _motor_claim_svc  # noqa: E402


@router.get("/analytics/summary", response_model=MotorAnalyticsSummaryResponse, dependencies=[Depends(require_permission("motor_policy.view"))])
@limiter.limit("60/minute")
def get_analytics_summary(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return _motor_claim_svc.get_analytics_summary(db, tenant_id)
