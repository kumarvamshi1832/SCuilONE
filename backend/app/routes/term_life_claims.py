"""Term Life Death Claims routes (Staff + Customer Portal)."""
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
from datetime import date
from decimal import Decimal
from app.schemas.term_life import (
    TlDeathClaimAdjudicateRequest,
    TlDeathClaimCreate,
    TlDeathClaimHistoryResponse,
    TlDeathClaimQueryRequest,
    TlDeathClaimResponse,
    TlDeathClaimSettleRequest,
    TlPaginatedResponse,
    TlPolicyPaymentCreate,
    TlPolicyPaymentResponse,
    TlPolicyResponse,
    TlProposalCustomerDecisionRequest,
    TlProposalResponse,
    TlRequirementCreate,
    TlRequirementResponse,
)
from app.services import insurance_portal_service as ins_portal_svc
from app.services import term_life_claim_service as svc
from app.services import term_life_policy_service as pol_svc
from app.services.insurance_upload_service import upload_insurance_document

router = APIRouter(
    prefix="/api/v1/term-life/claims",
    tags=["Term Life Claims"],
    dependencies=[Depends(require_enabled_module("customers"))],
)

portal_router = APIRouter(
    prefix="/api/v1/customer-portal/term-life",
    tags=["Customer Portal Term Life Claims"],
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
@router.post(
    "",
    response_model=TlDeathClaimResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("tl_claim.create"))],
)
@limiter.limit("30/minute")
def intimate_claim_walk_in(
    request: Request,
    response: Response,
    payload: TlDeathClaimCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.intimate_death_claim(db, tenant_id, user_id, payload, reported_via="walk_in")


@router.get(
    "",
    response_model=TlPaginatedResponse[TlDeathClaimResponse],
    dependencies=[Depends(require_permission("tl_claim.view"))],
)
@limiter.limit("60/minute")
def list_claims(
    request: Request,
    response: Response,
    status_filter: str | None = Query(default=None, alias="status"),
    policy_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_claims(db, tenant_id, status_filter=status_filter, policy_id=policy_id, page=page, page_size=page_size)


@router.get(
    "/{claim_id}",
    response_model=TlDeathClaimResponse,
    dependencies=[Depends(require_permission("tl_claim.view"))],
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


@router.get(
    "/{claim_id}/timeline",
    response_model=list[TlDeathClaimHistoryResponse],
    dependencies=[Depends(require_permission("tl_claim.view"))],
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
    "/{claim_id}/documents/upload",
    response_model=TlDeathClaimResponse,
    dependencies=[Depends(require_permission("tl_claim.update"))],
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
    file_name, file_url = await upload_insurance_document(file, tenant_id=tenant_id, folder="tl_claims")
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


from typing import Literal as _Literal  # noqa: E402
from pydantic import BaseModel as _BaseModel  # noqa: E402


class _TlClaimDocVerifyRequest(_BaseModel):
    status: _Literal["verified", "rejected"]
    rejection_reason: str | None = None
    ocr_summary: dict | None = None


@router.post(
    "/{claim_id}/documents/{doc_id}/verify",
    response_model=TlDeathClaimResponse,
    dependencies=[Depends(require_permission("tl_claim.adjudicate"))],
)
@limiter.limit("30/minute")
def verify_claim_document_route(
    request: Request,
    response: Response,
    claim_id: UUID,
    doc_id: str,
    payload: _TlClaimDocVerifyRequest,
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
    "/{claim_id}/query",
    response_model=TlDeathClaimResponse,
    dependencies=[Depends(require_permission("tl_claim.adjudicate"))],
)
@limiter.limit("30/minute")
def raise_claim_query(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: TlDeathClaimQueryRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.raise_claim_query(db, tenant_id, user_id, claim_id, payload)


@router.post(
    "/{claim_id}/adjudicate",
    response_model=TlDeathClaimResponse,
    dependencies=[Depends(require_permission("tl_claim.adjudicate"))],
)
@limiter.limit("30/minute")
def adjudicate_claim(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: TlDeathClaimAdjudicateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.adjudicate_claim(db, tenant_id, user_id, claim_id, payload)


@router.post(
    "/{claim_id}/settle",
    response_model=TlDeathClaimResponse,
    dependencies=[Depends(require_permission("tl_claim.settle"))],
)
@limiter.limit("30/minute")
def settle_claim(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: TlDeathClaimSettleRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.settle_claim(db, tenant_id, user_id, claim_id, payload)


@router.get(
    "/{claim_id}/settlement-pdf",
    dependencies=[Depends(require_permission("tl_claim.view"))],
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


# ─── Portal / Nominee Endpoints ─────────────────────────────────────────────
@portal_router.post(
    "/claims",
    response_model=TlDeathClaimResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("20/minute")
def portal_intimate_claim(
    request: Request,
    response: Response,
    payload: TlDeathClaimCreate,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return svc.intimate_death_claim(
        db,
        tenant_id,
        None,
        payload,
        reported_via="portal",
        customer_id=customer.id,
    )


@portal_router.get(
    "/policies",
    response_model=TlPaginatedResponse[TlPolicyResponse],
)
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
    return pol_svc.list_policies(
        db,
        tenant_id,
        status_filter=status_filter,
        customer_id=customer.id,
        page=page,
        page_size=page_size,
    )


@portal_router.get(
    "/policies/{policy_id}",
    response_model=TlPolicyResponse,
)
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
    return pol_svc.get_policy_detail(db, tenant_id, policy_id, customer_id=customer.id)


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
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@portal_router.get(
    "/claims",
    response_model=TlPaginatedResponse[TlDeathClaimResponse],
)
@limiter.limit("60/minute")
def portal_list_claims(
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
    return svc.list_claims(
        db,
        tenant_id,
        status_filter=status_filter,
        customer_id=customer.id,
        page=page,
        page_size=page_size,
    )


@portal_router.get(
    "/claims/{claim_id}",
    response_model=TlDeathClaimResponse,
)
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


@portal_router.get(
    "/claims/{claim_id}/timeline",
    response_model=list[TlDeathClaimHistoryResponse],
)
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
    return svc.get_claim_timeline(db, tenant_id, claim_id, customer_id=customer.id)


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
    pdf_bytes, fname = svc.get_settlement_pdf_bytes(db, tenant_id, claim_id, customer_id=customer.id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ─── Portal Payment Receipt Upload, Requirements & Proposal Decision ────────
@portal_router.post(
    "/policies/{policy_id}/payments/upload",
    response_model=TlPolicyPaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("20/minute")
async def portal_upload_policy_payment(
    request: Request,
    response: Response,
    policy_id: UUID,
    file: UploadFile = File(...),
    amount: Decimal = Form(..., gt=Decimal("0")),
    payment_mode: str = Form(...),
    transaction_reference: str = Form(..., min_length=2, max_length=120),
    payment_date: date | None = Form(default=None),
    notes: str | None = Form(default=None),
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    # Verify ownership before uploading file
    pol_svc.get_policy(db, tenant_id, policy_id, customer_id=customer.id)
    _, receipt_url = await upload_insurance_document(file, tenant_id=tenant_id, folder="tl_payments")
    payload = TlPolicyPaymentCreate(
        amount=amount,
        payment_mode=payment_mode,  # type: ignore[arg-type]
        transaction_reference=transaction_reference,
        payment_date=payment_date,
        receipt_url=receipt_url,
        notes=notes,
    )
    return pol_svc.record_policy_payment(db, tenant_id, None, policy_id, payload, customer_id=customer.id)


@portal_router.post(
    "/requirements",
    response_model=TlRequirementResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("20/minute")
def portal_create_requirement(
    request: Request,
    response: Response,
    payload: TlRequirementCreate,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return pol_svc.create_requirement(
        db, tenant_id, None, payload, source="portal", customer_id_override=customer.id
    )


@portal_router.get(
    "/requirements",
    response_model=TlPaginatedResponse[TlRequirementResponse],
)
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
    return pol_svc.list_requirements(
        db, tenant_id, customer_id=customer.id, status_filter=status_filter, page=page, page_size=page_size
    )


@portal_router.post(
    "/proposals/{proposal_id}/decision",
    response_model=TlProposalResponse,
)
@limiter.limit("20/minute")
def portal_decide_proposal(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: TlProposalCustomerDecisionRequest,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return pol_svc.respond_proposal_terms(
        db,
        tenant_id,
        None,
        proposal_id,
        payload.decision,
        decline_reason=payload.decline_reason,
        customer_id=customer.id,
    )


from app.schemas.term_life import (  # noqa: E402
    TlPlanSuggestionDecisionRequest,
    TlPlanSuggestionResponse,
)


@portal_router.get(
    "/requirements/{requirement_id}/suggestions",
    response_model=list[TlPlanSuggestionResponse],
)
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
    return pol_svc.list_suggestions_for_requirement(db, tenant_id, requirement_id, customer_id=customer.id)


@portal_router.post(
    "/requirements/suggestions/{suggestion_id}/respond",
    response_model=TlPlanSuggestionResponse,
)
@limiter.limit("20/minute")
def portal_respond_suggestion(
    request: Request,
    response: Response,
    suggestion_id: UUID,
    payload: TlPlanSuggestionDecisionRequest,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return pol_svc.decide_suggestion(
        db,
        tenant_id,
        None,
        suggestion_id,
        payload.decision,
        decline_reason=payload.decline_reason,
        customer_id=customer.id,
    )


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
    return pol_svc.compare_requirement_suggestions(db, tenant_id, requirement_id, customer_id=customer.id)


# ─── Full Parity Portal Routes: Free-Look, Claim Upload, 80C PDF & Endorsements ───
from app.schemas.term_life import (  # noqa: E402
    TlEndorsementCreate,
    TlEndorsementResponse,
    TlFreeLookCancelRequest,
)


@portal_router.post(
    "/policies/{policy_id}/free-look-cancel",
    response_model=TlPolicyResponse,
)
@limiter.limit("10/minute")
def portal_free_look_cancel_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: TlFreeLookCancelRequest,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return pol_svc.free_look_cancel_policy(
        db, tenant_id, None, policy_id, payload.reason, cancel_date=payload.cancel_date, customer_id=customer.id
    )


@portal_router.post(
    "/claims/{claim_id}/documents/upload",
    response_model=TlDeathClaimResponse,
)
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
    file_name, file_url = await upload_insurance_document(file, tenant_id=tenant_id, folder="tl_claims")
    return svc.add_claim_document(
        db, tenant_id, None, claim_id, doc_type=doc_type, file_name=file_name, url=file_url, notes=notes, customer_id=customer.id
    )


@portal_router.get("/policies/{policy_id}/tax-certificate-pdf")
@limiter.limit("20/minute")
def portal_download_tax_certificate_pdf(
    request: Request,
    response: Response,
    policy_id: UUID,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    pdf_bytes, fname = pol_svc.get_tax_certificate_pdf_bytes(db, tenant_id, policy_id, customer_id=customer.id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@portal_router.post(
    "/policies/{policy_id}/endorsements",
    response_model=TlEndorsementResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("20/minute")
def portal_create_endorsement(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: TlEndorsementCreate,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return pol_svc.create_endorsement(
        db, tenant_id, None, policy_id, payload.endorsement_type, payload.payload, source="portal", customer_id=customer.id
    )


@portal_router.get(
    "/endorsements",
    response_model=list[TlEndorsementResponse],
)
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
