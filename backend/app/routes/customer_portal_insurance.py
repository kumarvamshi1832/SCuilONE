from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.industry_modules import assert_tenant_modules_enabled
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.routes.customer_portal import require_portal_user
from app.schemas.insurance_catalog import PaginatedResponse
from app.schemas.insurance_day2 import (
    InsPlanRequirementResponse,
    PortalInsConditionCreate,
    PortalInsConditionResponse,
    PortalInsMemberCreate,
    PortalInsMemberResponse,
    PortalInsRequirementCreate,
    PortalInsSuggestionRespondRequest,
    PortalInsSuggestionResponse,
)
from app.services import insurance_portal_service as svc

router = APIRouter(
    prefix="/api/v1/customer-portal/insurance",
    tags=["Customer Portal Health Insurance"],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _portal_ctx(portal: dict) -> tuple[UUID, UUID, UUID | None]:
    try:
        tenant_id = UUID(str(portal["tenant_id"]))
        portal_user_id = UUID(str(portal["portal_user_id"]))
        raw_contact = portal.get("contact_id")
        contact_id = UUID(str(raw_contact)) if raw_contact else None
        return tenant_id, portal_user_id, contact_id
    except (KeyError, ValueError, TypeError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid customer portal context.")


@router.post(
    "/requirements",
    response_model=InsPlanRequirementResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("30/minute")
def create_portal_requirement(
    request: Request,
    response: Response,
    payload: PortalInsRequirementCreate,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, portal_user_id, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("leads",))
    return svc.create_portal_requirement(db, tenant_id, contact_id, portal_user_id, payload)


@router.get(
    "/requirements",
    response_model=PaginatedResponse[InsPlanRequirementResponse],
)
@limiter.limit("60/minute")
def list_portal_requirements(
    request: Request,
    response: Response,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("leads",))
    return svc.list_portal_requirements(db, tenant_id, contact_id, page=page, page_size=page_size)


@router.get(
    "/members",
    response_model=list[PortalInsMemberResponse],
)
@limiter.limit("60/minute")
def list_portal_members(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.list_portal_members(db, tenant_id, contact_id)


@router.post(
    "/members",
    response_model=PortalInsMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("30/minute")
def create_portal_member(
    request: Request,
    response: Response,
    payload: PortalInsMemberCreate,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.create_portal_member(db, tenant_id, contact_id, payload)


@router.post(
    "/members/{member_id}/conditions",
    response_model=PortalInsConditionResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("30/minute")
def create_portal_member_condition(
    request: Request,
    response: Response,
    member_id: UUID,
    payload: PortalInsConditionCreate,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, portal_user_id, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.create_portal_member_condition(db, tenant_id, contact_id, portal_user_id, member_id, payload)


@router.get(
    "/suggestions",
    response_model=list[PortalInsSuggestionResponse],
)
@limiter.limit("60/minute")
def list_portal_suggestions(
    request: Request,
    response: Response,
    requirement_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("leads",))
    return svc.list_portal_suggestions(db, tenant_id, contact_id, requirement_id=requirement_id)


@router.post(
    "/suggestions/{suggestion_id}/respond",
    response_model=PortalInsSuggestionResponse,
)
@limiter.limit("30/minute")
def respond_to_suggestion(
    request: Request,
    response: Response,
    suggestion_id: UUID,
    payload: PortalInsSuggestionRespondRequest,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, portal_user_id, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("leads",))
    return svc.respond_to_suggestion(
        db, tenant_id, contact_id, portal_user_id, suggestion_id, payload.decision
    )


# ─── Day 3 Phase 5: Customer Portal Proposals, Policies & Claims ────────────────
from app.schemas.insurance_day3 import (  # noqa: E402
    ClaimResubmitRequest,
    InsClaimResponse,
    InsClaimStatusHistoryResponse,
    InsPolicyCancelRequest,
    InsPolicyResponse,
    InsProposalResponse,
    ProposalTermsDecisionRequest,
    ReimbursementClaimCreate,
)


@router.get(
    "/proposals",
    response_model=PaginatedResponse[InsProposalResponse],
)
@limiter.limit("60/minute")
def list_portal_proposals(
    request: Request,
    response: Response,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.list_portal_proposals(db, tenant_id, contact_id, page=page, page_size=page_size)


@router.get(
    "/proposals/{proposal_id}",
    response_model=InsProposalResponse,
)
@limiter.limit("60/minute")
def get_portal_proposal(
    request: Request,
    response: Response,
    proposal_id: UUID,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.get_portal_proposal(db, tenant_id, contact_id, proposal_id)


@router.get(
    "/policies",
    response_model=PaginatedResponse[InsPolicyResponse],
)
@limiter.limit("60/minute")
def list_portal_policies(
    request: Request,
    response: Response,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.list_portal_policies(db, tenant_id, contact_id, page=page, page_size=page_size)


@router.get(
    "/policies/{policy_id}",
    response_model=InsPolicyResponse,
)
@limiter.limit("60/minute")
def get_portal_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.get_portal_policy(db, tenant_id, contact_id, policy_id)


@router.post(
    "/policies/{policy_id}/free-look-cancel",
    response_model=InsPolicyResponse,
)
@limiter.limit("30/minute")
def portal_free_look_cancel_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: InsPolicyCancelRequest,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.portal_free_look_cancel_policy(db, tenant_id, contact_id, policy_id, payload)


@router.get(
    "/claims",
    response_model=PaginatedResponse[InsClaimResponse],
)
@limiter.limit("60/minute")
def list_portal_claims(
    request: Request,
    response: Response,
    policy_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.list_portal_claims(db, tenant_id, contact_id, policy_id=policy_id, page=page, page_size=page_size)


@router.get(
    "/claims/{claim_id}",
    response_model=InsClaimResponse,
)
@limiter.limit("60/minute")
def get_portal_claim(
    request: Request,
    response: Response,
    claim_id: UUID,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.get_portal_claim(db, tenant_id, contact_id, claim_id)


@router.get(
    "/claims/{claim_id}/timeline",
    response_model=list[InsClaimStatusHistoryResponse],
)
@limiter.limit("60/minute")
def get_portal_claim_timeline(
    request: Request,
    response: Response,
    claim_id: UUID,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.get_portal_claim_timeline(db, tenant_id, contact_id, claim_id)


@router.post(
    "/claims/reimbursement",
    response_model=InsClaimResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("30/minute")
def submit_portal_reimbursement_claim(
    request: Request,
    response: Response,
    payload: ReimbursementClaimCreate,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.submit_portal_reimbursement_claim(db, tenant_id, contact_id, payload)


@router.post(
    "/claims/{claim_id}/resubmit",
    response_model=InsClaimResponse,
)
@limiter.limit("30/minute")
def resubmit_portal_claim(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: ClaimResubmitRequest,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.resubmit_portal_claim(db, tenant_id, contact_id, claim_id, payload)


@router.post(
    "/proposals/{proposal_id}/respond-terms",
    response_model=InsProposalResponse,
)
@limiter.limit("30/minute")
def respond_portal_proposal_terms(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: ProposalTermsDecisionRequest,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.respond_portal_proposal_terms(db, tenant_id, contact_id, proposal_id, payload)


# ─── Day 4 Phase 5: Customer Portal Renewals Due & Endorsements ──────────────
from datetime import date as _date  # noqa: E402
from app.schemas.insurance_day3 import InsRenewalDueItem  # noqa: E402
from app.schemas.insurance_day4 import (  # noqa: E402
    InsPolicyEndorsementCreate,
    InsPolicyEndorsementResponse,
)


@router.get(
    "/renewals-due",
    response_model=list[InsRenewalDueItem],
)
@limiter.limit("60/minute")
def list_portal_renewals_due(
    request: Request,
    response: Response,
    days: int = Query(default=30, ge=0, le=365),
    as_of: _date | None = Query(default=None),
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.list_portal_renewals_due(db, tenant_id, contact_id, days=days, as_of=as_of)


@router.get(
    "/endorsements",
    response_model=list[InsPolicyEndorsementResponse],
)
@limiter.limit("60/minute")
def list_portal_endorsements(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.list_portal_endorsements(db, tenant_id, contact_id)


@router.post(
    "/policies/{policy_id}/endorsements",
    response_model=InsPolicyEndorsementResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("30/minute")
def create_portal_endorsement(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: InsPolicyEndorsementCreate,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, portal_user_id, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    return svc.create_portal_endorsement(db, tenant_id, contact_id, portal_user_id, policy_id, payload)
