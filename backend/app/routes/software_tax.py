
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.database.connection import SessionLocal
from app.models.software_tax_and_approvals import TenantTaxProfile
from app.services.audit_service import log_audit
from app.services.gst_service import (
    INDIA_GST_STATE_CODES,
    validate_gstin,
    validate_state_code,
)

router = APIRouter(prefix="/api/v1/software-tax", tags=["Software India GST"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class TenantTaxProfileUpsert(BaseModel):
    legal_name: str = Field(min_length=2, max_length=200)
    gstin: str = Field(min_length=15, max_length=15)
    state_code: str = Field(min_length=2, max_length=2)
    registered_address: str | None = Field(default=None, max_length=1000)
    default_sac_code: str | None = Field(default="998314", max_length=20)
    default_gst_rate: Decimal = Field(default=Decimal("18.00"), ge=0, le=100)

    @field_validator("gstin")
    @classmethod
    def check_gstin(cls, v: str) -> str:
        return validate_gstin(v)

    @field_validator("state_code")
    @classmethod
    def check_state_code(cls, v: str) -> str:
        return validate_state_code(v)


def _profile_payload(row: TenantTaxProfile) -> dict:
    return {
        "id": str(row.id),
        "tenant_id": str(row.tenant_id),
        "legal_name": row.legal_name,
        "gstin": row.gstin,
        "state_code": row.state_code,
        "state_name": INDIA_GST_STATE_CODES.get(row.state_code),
        "registered_address": row.registered_address,
        "default_sac_code": row.default_sac_code,
        "default_gst_rate": str(row.default_gst_rate),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "compliance_note": "Standard India GST rules applied; have a chartered accountant review before statutory filing.",
    }


@router.get("/state-codes")
def list_gst_state_codes():
    return {
        "items": [{"code": k, "name": v} for k, v in sorted(INDIA_GST_STATE_CODES.items())],
    }


@router.get("/profile", dependencies=[Depends(require_permission("software_invoice.view"))])
@limiter.limit("30/minute")
def get_tenant_tax_profile(
    request: Request,
    response: Response,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    row = db.query(TenantTaxProfile).filter(TenantTaxProfile.tenant_id == tenant_id).first()
    if not row:
        return {"configured": False, "profile": None}
    return {"configured": True, "profile": _profile_payload(row)}


@router.put("/profile", dependencies=[Depends(require_permission("industry_config.update"))])
@limiter.limit("15/minute")
def upsert_tenant_tax_profile(
    request: Request,
    response: Response,
    payload: TenantTaxProfileUpsert,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))

    if payload.gstin[:2] != payload.state_code:
        raise HTTPException(
            status_code=422,
            detail="GSTIN state prefix (first 2 digits) must match state_code.",
        )

    row = db.query(TenantTaxProfile).filter(TenantTaxProfile.tenant_id == tenant_id).first()
    if row is None:
        row = TenantTaxProfile(
            tenant_id=tenant_id,
            legal_name=payload.legal_name.strip(),
            gstin=payload.gstin,
            state_code=payload.state_code,
            registered_address=payload.registered_address,
            default_sac_code=payload.default_sac_code,
            default_gst_rate=payload.default_gst_rate,
        )
        db.add(row)
        action = "create"
    else:
        row.legal_name = payload.legal_name.strip()
        row.gstin = payload.gstin
        row.state_code = payload.state_code
        row.registered_address = payload.registered_address
        row.default_sac_code = payload.default_sac_code
        row.default_gst_rate = payload.default_gst_rate
        action = "update"

    db.flush()
    log_audit(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action=action,
        module="tenant_tax_profile",
        record_id=row.id,
        description=f"{action.title()}d tenant GST tax profile ({row.gstin})",
        after_data={"gstin": row.gstin, "state_code": row.state_code, "default_sac_code": row.default_sac_code},
    )
    db.commit()
    db.refresh(row)
    return {"configured": True, "profile": _profile_payload(row)}
