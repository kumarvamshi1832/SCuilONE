import io
from uuid import UUID

import app.core.cloudinary_config  # noqa: F401
import cloudinary.uploader
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, require_active_user
from app.core.platform_rbac import require_platform_permission
from app.models.tenant import Tenant
from app.schemas.tenant import (
    TenantCompanyResponse,
    TenantCompanyUpdate,
    TenantCreate,
    TenantResponse,
)
from app.services.audit_service import log_audit


router = APIRouter(
    prefix="/api/v1/tenants",
    tags=["Tenants"],
)

company_router = APIRouter(
    prefix="/api/v1/tenant",
    tags=["Tenant Company"],
)

_LOGO_ALLOWED_TYPES = {
    "image/jpeg": "JPEG",
    "image/png": "PNG",
    "image/webp": "WEBP",
}
_LOGO_MAX_SIZE = 5 * 1024 * 1024


def _serialize_company(tenant: Tenant) -> dict:
    return {
        "id": str(tenant.id),
        "name": tenant.name,
        "industry": tenant.industry,
        "business_type": tenant.business_type,
        "city": tenant.city,
        "state": tenant.state,
        "country": tenant.country,
        "address": tenant.address,
        "logo_url": tenant.logo_url,
    }


def _normalize_role_key(value: object) -> str:
    return str(value or "").strip().upper().replace("-", "_").replace(" ", "_")


def _require_company_editor(current_user: dict) -> tuple[UUID, UUID]:
    try:
        tenant_id = UUID(str(current_user["tenant_id"]))
        user_id = UUID(str(current_user["user_id"]))
    except (KeyError, ValueError, TypeError):
        raise HTTPException(status_code=401, detail="Invalid authenticated user context.")

    role_keys: set[str] = set()
    if current_user.get("role"):
        role_keys.add(_normalize_role_key(current_user.get("role")))
    if isinstance(current_user.get("roles"), (list, tuple, set)):
        for r in current_user["roles"]:
            role_keys.add(_normalize_role_key(r))

    if not (role_keys & {"TENANT_OWNER", "TENANT_ADMIN"}):
        raise HTTPException(
            status_code=403,
            detail="Only Tenant Owner or Tenant Admin can update company profile or logo.",
        )
    return tenant_id, user_id


@router.post(
    "/",
    response_model=TenantResponse,
    dependencies=[Depends(require_platform_permission("platform.tenants.manage"))],
)
def create_tenant(
    tenant: TenantCreate,
    db: Session = Depends(get_db),
):
    cleaned_name = (tenant.name or "").strip()
    if len(cleaned_name) < 2:
        raise HTTPException(status_code=422, detail="Tenant name must be at least 2 characters.")
    if db.query(Tenant).filter(func.lower(Tenant.name) == cleaned_name.lower()).first():
        raise HTTPException(status_code=409, detail="A tenant with this name already exists.")

    from app.services.subscription_service import provision_tenant_global_free_trial

    new_tenant = Tenant(
        name=cleaned_name,
        industry=getattr(tenant, "industry", None) or "Software Services",
        status="Trial",
        is_platform=False,
    )

    db.add(new_tenant)
    db.flush()
    provision_tenant_global_free_trial(db, new_tenant)
    db.commit()
    db.refresh(new_tenant)

    return new_tenant


@company_router.get("/company", response_model=TenantCompanyResponse)
def get_my_company(
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    try:
        tenant_id = UUID(str(current_user["tenant_id"]))
    except (KeyError, ValueError, TypeError):
        raise HTTPException(status_code=401, detail="Invalid authenticated user context.")

    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Company organization not found.")
    return _serialize_company(tenant)


@company_router.put("/company", response_model=TenantCompanyResponse)
def update_my_company(
    payload: TenantCompanyUpdate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _require_company_editor(current_user)
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Company organization not found.")

    cleaned_name = payload.name.strip()
    if len(cleaned_name) < 2:
        raise HTTPException(status_code=422, detail="Company name must be at least 2 characters.")

    dup = (
        db.query(Tenant)
        .filter(func.lower(Tenant.name) == cleaned_name.lower(), Tenant.id != tenant.id)
        .first()
    )
    if dup:
        raise HTTPException(status_code=409, detail="A company with this name already exists.")

    tenant.name = cleaned_name
    tenant.city = payload.city.strip() if isinstance(payload.city, str) and payload.city.strip() else None
    tenant.state = payload.state.strip() if isinstance(payload.state, str) and payload.state.strip() else None
    tenant.country = payload.country.strip() if isinstance(payload.country, str) and payload.country.strip() else None
    tenant.address = payload.address.strip() if isinstance(payload.address, str) and payload.address.strip() else None

    log_audit(
        db=db,
        tenant_id=tenant.id,
        user_id=user_id,
        action="update",
        module="company",
        record_id=tenant.id,
        description=f"Updated company details for '{tenant.name}'",
    )
    db.commit()
    db.refresh(tenant)
    return _serialize_company(tenant)


@company_router.post("/company/logo", response_model=TenantCompanyResponse)
async def upload_my_company_logo(
    file: UploadFile = File(...),
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _require_company_editor(current_user)
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Company organization not found.")

    if file.content_type not in _LOGO_ALLOWED_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Only JPEG, PNG, and WebP logo images are allowed.",
        )

    contents = await file.read(_LOGO_MAX_SIZE + 1)
    if not contents:
        raise HTTPException(status_code=400, detail="Please select a logo image.")
    if len(contents) > _LOGO_MAX_SIZE:
        raise HTTPException(status_code=413, detail="Logo image must be 5 MB or smaller.")

    try:
        image = Image.open(io.BytesIO(contents))
        image.verify()
        image = Image.open(io.BytesIO(contents))
        if image.format not in {"JPEG", "PNG", "WEBP"}:
            raise HTTPException(status_code=400, detail="Unsupported logo image format.")
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError):
        raise HTTPException(status_code=400, detail="The uploaded file is not a valid image.")

    before_data = {"has_logo": bool(tenant.logo_url)}
    try:
        result = cloudinary.uploader.upload(
            io.BytesIO(contents),
            resource_type="image",
            folder="scuilone/company_logos",
            public_id=f"tenant_{tenant.id}",
            overwrite=True,
            invalidate=True,
            allowed_formats=["jpg", "jpeg", "png", "webp"],
        )
        logo_url = result.get("secure_url")
        if not logo_url:
            raise RuntimeError("Cloudinary did not return a secure URL")

        tenant.logo_url = logo_url
        log_audit(
            db=db,
            tenant_id=tenant.id,
            user_id=user_id,
            action="update",
            module="company",
            record_id=tenant.id,
            description=f"Updated company logo for '{tenant.name}'",
            before_data=before_data,
            after_data={"has_logo": True},
        )
        db.commit()
        db.refresh(tenant)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=502, detail="Company logo upload failed. Please try again.")
    finally:
        await file.close()

    return _serialize_company(tenant)


@company_router.delete("/company/logo", response_model=TenantCompanyResponse)
def remove_my_company_logo(
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = _require_company_editor(current_user)
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Company organization not found.")

    try:
        cloudinary.uploader.destroy(
            f"scuilone/company_logos/tenant_{tenant.id}",
            resource_type="image",
            invalidate=True,
        )
    except Exception:
        pass

    tenant.logo_url = None
    log_audit(
        db=db,
        tenant_id=tenant.id,
        user_id=user_id,
        action="delete",
        module="company",
        record_id=tenant.id,
        description=f"Removed company logo for '{tenant.name}'",
    )
    db.commit()
    db.refresh(tenant)
    return _serialize_company(tenant)
