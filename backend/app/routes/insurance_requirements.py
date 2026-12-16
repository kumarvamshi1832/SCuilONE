from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.industry_modules import require_enabled_module
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.schemas.insurance_catalog import PaginatedResponse
from app.schemas.insurance_day2 import (
    InsPlanMatchPreviewItem,
    InsPlanMatchPreviewRequest,
    InsPlanRequirementCreate,
    InsPlanRequirementResponse,
    InsPlanRequirementUpdate,
    InsPlanSuggestionResponse,
    InsPlanSuggestRequest,
)
from app.services import insurance_requirement_service as svc

router = APIRouter(
    prefix="/api/v1/insurance/requirements",
    tags=["Health Insurance Requirements"],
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


@router.get(
    "",
    response_model=PaginatedResponse[InsPlanRequirementResponse],
    dependencies=[Depends(require_permission("ins_requirement.view"))],
)
@limiter.limit("60/minute")
def list_requirements(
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
    return svc.list_requirements(
        db,
        tenant_id,
        status_filter=status_filter,
        customer_id=customer_id,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{requirement_id}",
    response_model=InsPlanRequirementResponse,
    dependencies=[Depends(require_permission("ins_requirement.view"))],
)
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


@router.post(
    "",
    response_model=InsPlanRequirementResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_requirement.create"))],
)
@limiter.limit("30/minute")
def create_requirement(
    request: Request,
    response: Response,
    payload: InsPlanRequirementCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.create_requirement(db, tenant_id, user_id, payload)


@router.patch(
    "/{requirement_id}",
    response_model=InsPlanRequirementResponse,
    dependencies=[Depends(require_permission("ins_requirement.update"))],
)
@limiter.limit("30/minute")
def update_requirement(
    request: Request,
    response: Response,
    requirement_id: UUID,
    payload: InsPlanRequirementUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.update_requirement(db, tenant_id, user_id, requirement_id, payload)


@router.post(
    "/{requirement_id}/match-preview",
    response_model=list[InsPlanMatchPreviewItem],
    dependencies=[Depends(require_permission("ins_requirement.view"))],
)
@limiter.limit("30/minute")
def match_preview(
    request: Request,
    response: Response,
    requirement_id: UUID,
    payload: InsPlanMatchPreviewRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.match_preview(
        db,
        tenant_id,
        requirement_id,
        rider_ids=payload.rider_ids if payload else None,
    )


@router.post(
    "/{requirement_id}/suggest",
    response_model=InsPlanSuggestionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("ins_suggestion.create"))],
)
@limiter.limit("30/minute")
def suggest_plan(
    request: Request,
    response: Response,
    requirement_id: UUID,
    payload: InsPlanSuggestRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.suggest_plan(db, tenant_id, user_id, requirement_id, payload)


@router.post(
    "/{requirement_id}/close",
    response_model=InsPlanRequirementResponse,
    dependencies=[Depends(require_permission("ins_requirement.update"))],
)
@limiter.limit("30/minute")
def close_requirement(
    request: Request,
    response: Response,
    requirement_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.close_requirement(db, tenant_id, user_id, requirement_id)


@router.get(
    "/{requirement_id}/suggestions",
    response_model=list[InsPlanSuggestionResponse],
    dependencies=[Depends(require_permission("ins_suggestion.view"))],
)
@limiter.limit("60/minute")
def list_suggestions(
    request: Request,
    response: Response,
    requirement_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = _tenant_user(current_user)
    return svc.list_suggestions(db, tenant_id, requirement_id)


from app.schemas.insurance_day2 import PortalInsSuggestionRespondRequest  # noqa: E402


@router.post(
    "/suggestions/{suggestion_id}/decision",
    response_model=InsPlanSuggestionResponse,
    dependencies=[Depends(require_permission("ins_suggestion.update"))],
)
@limiter.limit("30/minute")
def record_suggestion_decision(
    request: Request,
    response: Response,
    suggestion_id: UUID,
    payload: PortalInsSuggestionRespondRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = _tenant_user(current_user)
    return svc.record_suggestion_decision(db, tenant_id, user_id, suggestion_id, payload.decision)
