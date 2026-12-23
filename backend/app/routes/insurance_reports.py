"""Read-only Cross-Vertical Insurance Reports & CSV Export routes."""
from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.industry_modules import require_enabled_module
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.services import insurance_reports_service as svc

router = APIRouter(
    prefix="/api/v1/insurance/reports",
    tags=["Insurance Reports & Export"],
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
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid tenant context.")


@router.get("/summary", dependencies=[Depends(require_permission("ins_policy.view"))])
@limiter.limit("60/minute")
def get_reports_summary(
    request: Request,
    response: Response,
    vertical: str | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id = _tenant_id(current_user)
    return svc.get_insurance_reports_summary(db, tenant_id, vertical=vertical, date_from=date_from, date_to=date_to)


@router.get("/policies/export", dependencies=[Depends(require_permission("ins_policy.view"))])
@limiter.limit("20/minute")
def export_policies_csv(
    request: Request,
    response: Response,
    vertical: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id = _tenant_id(current_user)
    csv_data = svc.export_policies_csv(
        db,
        tenant_id,
        vertical=vertical,
        status_filter=status_filter,
        date_from=date_from,
        date_to=date_to,
    )
    fname = f"insurance_policies_{vertical or 'all'}.csv"
    return Response(
        content=csv_data.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
