"""Motor Insurance Requirements, Match Preview & Suggestions routes (Staff + Customer Portal)."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.industry_modules import assert_tenant_modules_enabled, require_enabled_module
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.routes.customer_portal import require_portal_user
from app.schemas.motor import (
    MotorMatchCandidateItem,
    MotorPaginatedResponse,
    MotorRequirementCreate,
    MotorRequirementResponse,
    MotorSuggestionCreateRequest,
    MotorSuggestionDecisionRequest,
    MotorSuggestionResponse,
)
from app.services import insurance_portal_service as ins_portal_svc
from app.services import motor_requirement_service as svc

router = APIRouter(
    prefix="/api/v1/motor/requirements",
    tags=["Motor Insurance Requirements"],
    dependencies=[Depends(require_enabled_module("customers"))],
)

portal_router = APIRouter(
    prefix="/api/v1/customer-portal/motor",
    tags=["Customer Portal Motor Insurance"],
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


def _portal_ctx(portal: dict) -> tuple[UUID, UUID, UUID | None]:
    try:
        tenant_id = UUID(str(portal["tenant_id"]))
        portal_user_id = UUID(str(portal["portal_user_id"]))
        raw_contact = portal.get("contact_id")
        contact_id = UUID(str(raw_contact)) if raw_contact else None
        return tenant_id, portal_user_id, contact_id
    except (KeyError, ValueError, TypeError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid portal session.")


# ─── Staff Endpoints ────────────────────────────────────────────────────────
@router.post("", response_model=MotorRequirementResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("motor_proposal.create"))])
@limiter.limit("30/minute")
def create_requirement(
    request: Request,
    response: Response,
    payload: MotorRequirementCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_requirement(db, tenant_id, user_id, payload, source="walk_in")


@router.get("", response_model=MotorPaginatedResponse[MotorRequirementResponse], dependencies=[Depends(require_permission("motor_proposal.view"))])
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
    return svc.list_requirements(db, tenant_id, customer_id=customer_id, status_filter=status_filter, source_filter=source_filter, page=page, page_size=page_size)


@router.get("/{requirement_id}", response_model=MotorRequirementResponse, dependencies=[Depends(require_permission("motor_proposal.view"))])
@limiter.limit("60/minute")
def get_requirement(
    request: Request,
    response: Response,
    requirement_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.get_requirement(db, tenant_id, requirement_id)


@router.post("/{requirement_id}/match-preview", response_model=list[MotorMatchCandidateItem], dependencies=[Depends(require_permission("motor_proposal.view"))])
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


@router.post("/{requirement_id}/suggest", response_model=MotorSuggestionResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("motor_proposal.create"))])
@limiter.limit("30/minute")
def suggest_plan(
    request: Request,
    response: Response,
    requirement_id: UUID,
    payload: MotorSuggestionCreateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.suggest_plan_for_requirement(
        db, tenant_id, user_id, requirement_id, payload.plan_id, valid_days=payload.valid_days, selected_addon_ids=payload.selected_addon_ids
    )


@router.get("/{requirement_id}/suggestions", response_model=list[MotorSuggestionResponse], dependencies=[Depends(require_permission("motor_proposal.view"))])
@limiter.limit("60/minute")
def list_suggestions(
    request: Request,
    response: Response,
    requirement_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_suggestions_for_requirement(db, tenant_id, requirement_id)


@router.post("/suggestions/{suggestion_id}/decision", response_model=MotorSuggestionResponse, dependencies=[Depends(require_permission("motor_proposal.update"))])
@limiter.limit("30/minute")
def decide_suggestion_staff(
    request: Request,
    response: Response,
    suggestion_id: UUID,
    payload: MotorSuggestionDecisionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.decide_suggestion(db, tenant_id, user_id, suggestion_id, payload.decision, decline_reason=payload.decline_reason)


# ─── Customer Portal Endpoints ──────────────────────────────────────────────
@portal_router.post("/requirements", response_model=MotorRequirementResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
def portal_create_requirement(
    request: Request,
    response: Response,
    payload: MotorRequirementCreate,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return svc.create_requirement(db, tenant_id, None, payload, source="portal", customer_id_override=customer.id)


@portal_router.get("/requirements", response_model=MotorPaginatedResponse[MotorRequirementResponse])
@limiter.limit("60/minute")
def portal_list_requirements(
    request: Request,
    response: Response,
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return svc.list_requirements(db, tenant_id, customer_id=customer.id, status_filter=status_filter, page=page, page_size=page_size)


@portal_router.get("/requirements/{requirement_id}/suggestions", response_model=list[MotorSuggestionResponse])
@limiter.limit("60/minute")
def portal_list_suggestions(
    request: Request,
    response: Response,
    requirement_id: UUID,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return svc.list_suggestions_for_requirement(db, tenant_id, requirement_id, customer_id=customer.id)


@portal_router.get("/requirements/{requirement_id}/compare")
@limiter.limit("30/minute")
def portal_compare_requirement_suggestions(
    request: Request,
    response: Response,
    requirement_id: UUID,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return svc.compare_requirement_suggestions(db, tenant_id, requirement_id, customer_id=customer.id)


@portal_router.post("/requirements/suggestions/{suggestion_id}/respond", response_model=MotorSuggestionResponse)
@limiter.limit("20/minute")
def portal_respond_suggestion(
    request: Request,
    response: Response,
    suggestion_id: UUID,
    payload: MotorSuggestionDecisionRequest,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return svc.decide_suggestion(db, tenant_id, None, suggestion_id, payload.decision, decline_reason=payload.decline_reason, customer_id=customer.id)


# ─── Phase 3 Portal Routes: Proposals, Policies, Receipt Upload, Endorsements & PDF ───
from datetime import date as _date  # noqa: E402
from decimal import Decimal as _Decimal  # noqa: E402
from fastapi import File, Form, UploadFile  # noqa: E402
from app.schemas.motor import (  # noqa: E402
    MotorEndorsementCreate,
    MotorEndorsementResponse,
    MotorFreeLookCancelRequest,
    MotorPolicyPaymentCreate,
    MotorPolicyPaymentResponse,
    MotorPolicyRenewRequest,
    MotorPolicyResponse,
    MotorProposalCustomerDecisionRequest,
    MotorProposalResponse,
)
from app.services import motor_policy_service as pol_svc  # noqa: E402
from app.services.insurance_upload_service import upload_insurance_document  # noqa: E402


@portal_router.post("/proposals/{proposal_id}/decision", response_model=MotorProposalResponse)
@limiter.limit("20/minute")
def portal_decide_proposal(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: MotorProposalCustomerDecisionRequest,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return pol_svc.respond_proposal_terms(db, tenant_id, None, proposal_id, payload.decision, decline_reason=payload.decline_reason, customer_id=customer.id)


@portal_router.get("/policies", response_model=MotorPaginatedResponse[MotorPolicyResponse])
@limiter.limit("60/minute")
def portal_list_policies(
    request: Request,
    response: Response,
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return pol_svc.list_policies(db, tenant_id, status_filter=status_filter, customer_id=customer.id, page=page, page_size=page_size)


@portal_router.get("/policies/{policy_id}", response_model=MotorPolicyResponse)
@limiter.limit("60/minute")
def portal_get_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return pol_svc.get_policy(db, tenant_id, policy_id, customer_id=customer.id)


@portal_router.post("/policies/{policy_id}/free-look-cancel", response_model=MotorPolicyResponse)
@limiter.limit("10/minute")
def portal_free_look_cancel_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: MotorFreeLookCancelRequest,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return pol_svc.free_look_cancel_policy(db, tenant_id, None, policy_id, payload.reason, cancel_date=payload.cancel_date, customer_id=customer.id)


@portal_router.post("/policies/{policy_id}/renew", response_model=MotorPolicyResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
def portal_renew_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: MotorPolicyRenewRequest,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return pol_svc.renew_policy(db, tenant_id, None, policy_id, renewal_date=payload.renewal_date, idv_amount=payload.idv_amount, customer_id=customer.id)


@portal_router.get("/policies/{policy_id}/schedule-pdf")
@limiter.limit("20/minute")
def portal_download_policy_schedule_pdf(
    request: Request,
    response: Response,
    policy_id: UUID,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    pdf_bytes, fname = pol_svc.get_policy_schedule_pdf_bytes(db, tenant_id, policy_id, customer_id=customer.id)
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@portal_router.post("/policies/{policy_id}/payments/upload", response_model=MotorPolicyPaymentResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
async def portal_upload_policy_payment(
    request: Request,
    response: Response,
    policy_id: UUID,
    file: UploadFile = File(...),
    amount: _Decimal = Form(..., gt=_Decimal("0")),
    payment_mode: str = Form(...),
    transaction_reference: str = Form(..., min_length=2, max_length=120),
    payment_date: _date | None = Form(default=None),
    notes: str | None = Form(default=None),
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    pol_svc.get_policy(db, tenant_id, policy_id, customer_id=customer.id)
    _, receipt_url = await upload_insurance_document(file, tenant_id=tenant_id, folder="motor_payments")
    payload = MotorPolicyPaymentCreate(
        amount=amount,
        payment_mode=payment_mode,  # type: ignore[arg-type]
        transaction_reference=transaction_reference,
        payment_date=payment_date,
        receipt_url=receipt_url,
        notes=notes,
    )
    return pol_svc.record_policy_payment(db, tenant_id, None, policy_id, payload, customer_id=customer.id)


@portal_router.post("/policies/{policy_id}/endorsements", response_model=MotorEndorsementResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
def portal_create_endorsement(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: MotorEndorsementCreate,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return pol_svc.create_endorsement(db, tenant_id, None, policy_id, payload.endorsement_type, payload.payload, source="portal", customer_id=customer.id)


@portal_router.get("/endorsements", response_model=list[MotorEndorsementResponse])
@limiter.limit("60/minute")
def portal_list_endorsements(
    request: Request,
    response: Response,
    policy_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return pol_svc.list_endorsements(db, tenant_id, policy_id=policy_id, customer_id=customer.id)


# ─── Phase 4 & 5 Portal Claims Routes ───────────────────────────────────────
from app.schemas.motor import (  # noqa: E402
    MotorClaimCreate,
    MotorClaimHistoryResponse,
    MotorClaimResponse,
)
from app.services import motor_claim_service as claim_svc  # noqa: E402


@portal_router.post("/claims", response_model=MotorClaimResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
def portal_intimate_claim(
    request: Request,
    response: Response,
    payload: MotorClaimCreate,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return claim_svc.intimate_claim(db, tenant_id, None, payload, reported_via="portal", customer_id=customer.id)


@portal_router.get("/claims", response_model=MotorPaginatedResponse[MotorClaimResponse])
@limiter.limit("60/minute")
def portal_list_claims(
    request: Request,
    response: Response,
    status_filter: str | None = Query(default=None, alias="status"),
    claim_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return claim_svc.list_claims(db, tenant_id, status_filter=status_filter, claim_type=claim_type, customer_id=customer.id, page=page, page_size=page_size)


@portal_router.get("/claims/{claim_id}", response_model=MotorClaimResponse)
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
    return claim_svc.get_claim(db, tenant_id, claim_id, customer_id=customer.id)


@portal_router.get("/claims/{claim_id}/timeline", response_model=list[MotorClaimHistoryResponse])
@limiter.limit("60/minute")
def portal_get_claim_timeline(
    request: Request,
    response: Response,
    claim_id: UUID,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return claim_svc.get_claim_timeline(db, tenant_id, claim_id, customer_id=customer.id)


@portal_router.post("/claims/{claim_id}/documents/upload", response_model=MotorClaimResponse)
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
    claim_svc.get_claim_for_upload(db, tenant_id, claim_id, customer_id=customer.id)
    file_name, file_url = await upload_insurance_document(file, tenant_id=tenant_id, folder="motor_claims")
    return claim_svc.add_claim_document(db, tenant_id, None, claim_id, doc_type=doc_type, file_name=file_name, url=file_url, notes=notes, customer_id=customer.id)


@portal_router.get("/claims/{claim_id}/settlement-pdf")
@limiter.limit("20/minute")
def portal_download_settlement_pdf(
    request: Request,
    response: Response,
    claim_id: UUID,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    pdf_bytes, fname = claim_svc.get_settlement_pdf_bytes(db, tenant_id, claim_id, customer_id=customer.id)
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fname}"'})
