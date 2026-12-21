"""Personal Accident (PA) Claims routes (Staff + Customer Portal)."""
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
from app.schemas.personal_accident import (
    PaClaimAdjudicateRequest,
    PaClaimCreate,
    PaClaimDocVerifyRequest,
    PaClaimHistoryResponse,
    PaClaimQueryRequest,
    PaClaimResponse,
    PaClaimSettleRequest,
    PaPaginatedResponse,
    PaPolicyPaymentCreate,
    PaPolicyPaymentResponse,
    PaPolicyResponse,
    PaProposalCustomerDecisionRequest,
    PaProposalResponse,
    PaRequirementCreate,
    PaRequirementResponse,
)
from app.services import insurance_portal_service as ins_portal_svc
from app.services import pa_claim_service as svc
from app.services import pa_policy_service as pol_svc
from app.services.insurance_upload_service import upload_insurance_document

router = APIRouter(
    prefix="/api/v1/personal-accident/claims",
    tags=["Personal Accident Claims"],
    dependencies=[Depends(require_enabled_module("customers"))],
)

portal_router = APIRouter(
    prefix="/api/v1/customer-portal/personal-accident",
    tags=["Customer Portal Personal Accident"],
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


@router.post("", response_model=PaClaimResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("pa_claim.create"))])
@limiter.limit("30/minute")
def intimate_claim_walk_in(
    request: Request,
    response: Response,
    payload: PaClaimCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.intimate_claim(db, tenant_id, user_id, payload, reported_via="walk_in")


@router.get("", response_model=PaPaginatedResponse[PaClaimResponse], dependencies=[Depends(require_permission("pa_claim.view"))])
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


@router.get("/{claim_id}", response_model=PaClaimResponse, dependencies=[Depends(require_permission("pa_claim.view"))])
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


@router.get("/{claim_id}/timeline", response_model=list[PaClaimHistoryResponse], dependencies=[Depends(require_permission("pa_claim.view"))])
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


@router.post("/{claim_id}/documents/upload", response_model=PaClaimResponse, dependencies=[Depends(require_permission("pa_claim.update"))])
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
    file_name, file_url = await upload_insurance_document(file, tenant_id=tenant_id, folder="pa_claims")
    return svc.add_claim_document(db, tenant_id, user_id, claim_id, doc_type=doc_type, file_name=file_name, url=file_url, notes=notes)


@router.post("/{claim_id}/documents/{doc_id}/verify", response_model=PaClaimResponse, dependencies=[Depends(require_permission("pa_claim.adjudicate"))])
@limiter.limit("30/minute")
def verify_claim_document(
    request: Request,
    response: Response,
    claim_id: UUID,
    doc_id: str,
    payload: PaClaimDocVerifyRequest,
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


@router.post("/{claim_id}/query", response_model=PaClaimResponse, dependencies=[Depends(require_permission("pa_claim.adjudicate"))])
@limiter.limit("30/minute")
def raise_claim_query(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: PaClaimQueryRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.raise_claim_query(db, tenant_id, user_id, claim_id, payload)


@router.post("/{claim_id}/adjudicate", response_model=PaClaimResponse, dependencies=[Depends(require_permission("pa_claim.adjudicate"))])
@limiter.limit("30/minute")
def adjudicate_claim(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: PaClaimAdjudicateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.adjudicate_claim(db, tenant_id, user_id, claim_id, payload)


@router.post("/{claim_id}/settle", response_model=PaClaimResponse, dependencies=[Depends(require_permission("pa_claim.settle"))])
@limiter.limit("30/minute")
def settle_claim(
    request: Request,
    response: Response,
    claim_id: UUID,
    payload: PaClaimSettleRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.settle_claim(db, tenant_id, user_id, claim_id, payload)


@router.get("/{claim_id}/settlement-pdf", dependencies=[Depends(require_permission("pa_claim.view"))])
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


@portal_router.post("/claims", response_model=PaClaimResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
def portal_intimate_claim(
    request: Request,
    response: Response,
    payload: PaClaimCreate,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return svc.intimate_claim(db, tenant_id, None, payload, reported_via="portal", customer_id=customer.id)


@portal_router.get("/policies", response_model=PaPaginatedResponse[PaPolicyResponse])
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


@portal_router.get("/policies/{policy_id}", response_model=PaPolicyResponse)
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


@portal_router.get("/claims", response_model=PaPaginatedResponse[PaClaimResponse])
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
    return svc.list_claims(db, tenant_id, status_filter=status_filter, claim_type=claim_type, customer_id=customer.id, page=page, page_size=page_size)


@portal_router.get("/claims/{claim_id}", response_model=PaClaimResponse)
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


@portal_router.get("/claims/{claim_id}/timeline", response_model=list[PaClaimHistoryResponse])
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
    response_model=PaPolicyPaymentResponse,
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
    pol_svc.get_policy(db, tenant_id, policy_id, customer_id=customer.id)
    _, receipt_url = await upload_insurance_document(file, tenant_id=tenant_id, folder="pa_payments")
    payload = PaPolicyPaymentCreate(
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
    response_model=PaRequirementResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("20/minute")
def portal_create_requirement(
    request: Request,
    response: Response,
    payload: PaRequirementCreate,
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
    response_model=PaPaginatedResponse[PaRequirementResponse],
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
    response_model=PaProposalResponse,
)
@limiter.limit("20/minute")
def portal_decide_proposal(
    request: Request,
    response: Response,
    proposal_id: UUID,
    payload: PaProposalCustomerDecisionRequest,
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


from app.schemas.personal_accident import (  # noqa: E402
    PaPlanSuggestionDecisionRequest,
    PaPlanSuggestionResponse,
)


@portal_router.get(
    "/requirements/{requirement_id}/suggestions",
    response_model=list[PaPlanSuggestionResponse],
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
    response_model=PaPlanSuggestionResponse,
)
@limiter.limit("20/minute")
def portal_respond_suggestion(
    request: Request,
    response: Response,
    suggestion_id: UUID,
    payload: PaPlanSuggestionDecisionRequest,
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


# ─── Full Parity Portal Routes: Free-Look, Claim Upload, Renew & Endorsements ───
from app.schemas.personal_accident import (  # noqa: E402
    PaEndorsementCreate,
    PaEndorsementResponse,
    PaFreeLookCancelRequest,
    PaPolicyRenewRequest,
)


@portal_router.post(
    "/policies/{policy_id}/free-look-cancel",
    response_model=PaPolicyResponse,
)
@limiter.limit("10/minute")
def portal_free_look_cancel_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: PaFreeLookCancelRequest,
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
    "/policies/{policy_id}/renew",
    response_model=PaPolicyResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("10/minute")
def portal_renew_policy(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: PaPolicyRenewRequest,
    db: Session = Depends(get_db),
    portal: dict = Depends(require_portal_user),
):
    tenant_id, _, contact_id = _portal_ctx(portal)
    assert_tenant_modules_enabled(db, tenant_id, ("customers",))
    customer = ins_portal_svc.get_portal_ins_customer(db, tenant_id, contact_id)
    return pol_svc.renew_policy(
        db, tenant_id, None, policy_id, renewal_date=payload.renewal_date, customer_id=customer.id
    )


@portal_router.post(
    "/claims/{claim_id}/documents/upload",
    response_model=PaClaimResponse,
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
    file_name, file_url = await upload_insurance_document(file, tenant_id=tenant_id, folder="pa_claims")
    return svc.add_claim_document(
        db, tenant_id, None, claim_id, doc_type=doc_type, file_name=file_name, url=file_url, notes=notes, customer_id=customer.id
    )


@portal_router.post(
    "/policies/{policy_id}/endorsements",
    response_model=PaEndorsementResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("20/minute")
def portal_create_endorsement(
    request: Request,
    response: Response,
    policy_id: UUID,
    payload: PaEndorsementCreate,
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
    response_model=list[PaEndorsementResponse],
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
