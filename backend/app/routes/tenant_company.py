"""Company Details for the signed-in user's own tenant.

The tenant is always taken from the access token, never from the request. Reading is open to any active tenant
user; changing it is limited to the Tenant Owner and Tenant Admin, checked here against the current database role
(not the role claim in the token).
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, require_active_user
from app.models.tenant import Tenant

router = APIRouter(prefix="/api/v1/tenant", tags=["Tenant Company"])

COMPANY_EDIT_ROLES = ("Tenant Owner", "Tenant Admin")


def _clean(value: str | None) -> str | None:
    cleaned = (value or "").strip()
    return cleaned or None


class CompanyUpdateIn(BaseModel):
    name: str
    city: str | None = None
    state: str | None = None
    country: str | None = None
    address: str | None = None

    @field_validator("name")
    @classmethod
    def _name_required(cls, value: str) -> str:
        cleaned = (value or "").strip()
        if len(cleaned) < 2:
            raise ValueError("Company name is required (at least 2 characters).")
        if len(cleaned) > 150:
            raise ValueError("Company name must be 150 characters or fewer.")
        return cleaned

    @field_validator("city", "state", "country")
    @classmethod
    def _short_text(cls, value: str | None) -> str | None:
        cleaned = _clean(value)
        if cleaned and len(cleaned) > 100:
            raise ValueError("Must be 100 characters or fewer.")
        return cleaned

    @field_validator("address")
    @classmethod
    def _address(cls, value: str | None) -> str | None:
        cleaned = _clean(value)
        if cleaned and len(cleaned) > 500:
            raise ValueError("Company address must be 500 characters or fewer.")
        return cleaned


def _serialize(tenant: Tenant) -> dict:
    return {
        "id": str(tenant.id),
        "name": tenant.name,
        "industry": tenant.industry,
        "city": tenant.city,
        "state": tenant.state,
        "country": tenant.country,
        "address": tenant.address,
    }


def _can_edit_company(current_user: dict) -> bool:
    names = {current_user.get("role"), *(current_user.get("roles") or [])}
    return any(name in COMPANY_EDIT_ROLES for name in names)


def _own_tenant(db: Session, current_user: dict) -> Tenant:
    tenant = db.query(Tenant).filter(Tenant.id == UUID(str(current_user["tenant_id"]))).first()
    if tenant is None:
        raise HTTPException(status_code=404, detail="Company not found.")
    return tenant


@router.get("/company")
def get_company(current_user: dict = Depends(require_active_user), db: Session = Depends(get_db)):
    return _serialize(_own_tenant(db, current_user))


@router.put("/company")
def update_company(
    payload: CompanyUpdateIn,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    if not _can_edit_company(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the Tenant Owner or a Tenant Admin can edit company details.",
        )

    tenant = _own_tenant(db, current_user)

    duplicate = (
        db.query(Tenant.id)
        .filter(func.lower(Tenant.name) == payload.name.lower(), Tenant.id != tenant.id)
        .first()
    )
    if duplicate:
        raise HTTPException(status_code=409, detail="A company with this name already exists.")

    tenant.name = payload.name
    tenant.city = payload.city
    tenant.state = payload.state
    tenant.country = payload.country
    tenant.address = payload.address
    db.commit()
    db.refresh(tenant)
    return _serialize(tenant)
