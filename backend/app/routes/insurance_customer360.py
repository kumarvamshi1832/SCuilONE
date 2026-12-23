"""Read-only Cross-Vertical Customer 360° Insurance Dashboard route."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.industry_modules import require_enabled_module
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.services import insurance_customer360_service as svc

router = APIRouter(
    prefix="/api/v1/insurance",
    tags=["Insurance Customer 360°"],
    dependencies=[Depends(require_enabled_module("customers"))],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _tenant_id(current_user: dict) -> UUID:
    try:
        return UUID(str(current_user["tenant_id"]))
    except (KeyError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid tenant context.",
        )


@router.get(
    "/customers/{customer_id}/360",
    dependencies=[Depends(require_permission("ins_customer.view"))],
)
@limiter.limit("60/minute")
def get_customer_360_dashboard(
    request: Request,
    response: Response,
    customer_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id = _tenant_id(current_user)
    return svc.get_customer_360(db, tenant_id, customer_id)
