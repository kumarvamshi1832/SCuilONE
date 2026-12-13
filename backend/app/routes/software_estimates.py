import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from app.core.rate_limiter import limiter
from app.services.software_pdf_service import generate_estimate_pdf
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.exc import IntegrityError
from app.core.industry_modules import require_enabled_module
from app.core.dependencies import require_active_user
from app.core.permissions import require_permission
from app.database.connection import SessionLocal
from app.models.software_estimate import SoftwareEstimate
from app.models.software_tax_and_approvals import SoftwareEstimateApproval
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.permission import Permission
from app.models.role_permission import RolePermission
from app.models.user_role import UserRole
from app.models.deal import Deal
from app.models.software_estimate_item import SoftwareEstimateItem
from app.models.software_contract import SoftwareContract
from app.models.software_requirement import SoftwareRequirement
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.software_estimate import (
    SoftwareEstimateCreate,
    SoftwareEstimateResponse,
    SoftwareEstimateUpdate,
)
from app.services.audit_service import log_audit
from app.services.lead_scoring import recalculate_lead_by_id
from app.core.timeutils import utcnow_naive


router = APIRouter(
    prefix="/api/v1/software-estimates",
    tags=["Software Estimates"],
    dependencies=[
        Depends(require_enabled_module("software_estimates")),
    ],
)

CENT = Decimal("0.01")
ZERO = Decimal("0.00")

SOFTWARE_INDUSTRIES = {
    "software",
    "software services",
    "software services / it consulting",
    "software_services",
    "it consulting",
        "it & software",
        "it and software",
        "software companies",
}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def get_tenant_and_user(current_user: dict):
    try:
        tenant_id = uuid.UUID(str(current_user["tenant_id"]))
        user_id = uuid.UUID(str(current_user["user_id"]))
    except (KeyError, ValueError, TypeError):
        raise HTTPException(
            status_code=401,
            detail="Invalid authenticated user context",
        )

    return tenant_id, user_id


def require_software_industry(db: Session, tenant_id: uuid.UUID):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()

    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    industry = (tenant.industry or "").strip().lower()

    if industry not in SOFTWARE_INDUSTRIES:
        raise HTTPException(
            status_code=403,
            detail="Software Estimates are available only to Software Services tenants",
        )


def get_requirement(
    db: Session,
    tenant_id: uuid.UUID,
    requirement_id: uuid.UUID,
):
    requirement = db.query(SoftwareRequirement).filter(
        SoftwareRequirement.id == requirement_id,
        SoftwareRequirement.tenant_id == tenant_id,
    ).first()

    if not requirement:
        raise HTTPException(
            status_code=404,
            detail="Software requirement not found",
        )

    return requirement


def get_estimate(
    db: Session,
    tenant_id: uuid.UUID,
    estimate_id: uuid.UUID,
):
    estimate = db.query(SoftwareEstimate).options(
        selectinload(SoftwareEstimate.items)
    ).filter(
        SoftwareEstimate.id == estimate_id,
        SoftwareEstimate.tenant_id == tenant_id,
    ).first()

    if not estimate:
        raise HTTPException(
            status_code=404,
            detail="Software estimate not found",
        )

    return estimate


def validate_assignee(
    db: Session,
    tenant_id: uuid.UUID,
    assigned_to: uuid.UUID | None,
):
    if assigned_to is None:
        return

    user = db.query(User).filter(
        User.id == assigned_to,
        User.tenant_id == tenant_id,
        User.status == "Active",
    ).first()

    if not user:
        raise HTTPException(
            status_code=400,
            detail="Assigned user must be an active user in this tenant",
        )


def get_item_value(item, field, default=0):
    if isinstance(item, dict):
        return item.get(field, default)
    return getattr(item, field, default)


def calculate_items(items):
    calculated = []
    subtotal = ZERO
    item_discount_total = ZERO
    tax_total = ZERO

    for item in items:
        quantity = Decimal(str(get_item_value(item, "quantity")))
        unit_price = Decimal(str(get_item_value(item, "unit_price")))
        discount_percent = Decimal(
            str(get_item_value(item, "discount_percent"))
        )
        tax_percent = Decimal(
            str(get_item_value(item, "tax_percent"))
        )

        item_name = get_item_value(item, "item_name", "")
        description = get_item_value(item, "description", "")
        sort_order = get_item_value(item, "sort_order", 0)

        line_subtotal = money(quantity * unit_price)
        line_discount = money(
            line_subtotal * discount_percent / Decimal("100")
        )

        taxable_amount = line_subtotal - line_discount
        line_tax = money(
            taxable_amount * tax_percent / Decimal("100")
        )
        line_total = taxable_amount + line_tax

        calculated.append({
            "item_name": item_name,
            "description": description,
            "quantity": quantity,
            "unit_price": unit_price,
            "discount_percent": discount_percent,
            "tax_percent": tax_percent,
            "line_subtotal": line_subtotal,
            "line_discount": line_discount,
            "line_tax": line_tax,
            "line_total": money(line_total),
            "sort_order": sort_order,
        })

        subtotal += line_subtotal
        item_discount_total += line_discount
        tax_total += line_tax

    return {
        "items": calculated,
        "subtotal": money(subtotal),
        "item_discount_total": money(item_discount_total),
        "tax_amount": money(tax_total),
    }


def calculate_totals(calculation, discount_amount: Decimal):
    discount_amount = money(Decimal(str(discount_amount)))

    available_before_tax = (
        calculation["subtotal"] - calculation["item_discount_total"]
    )

    if discount_amount > available_before_tax:
        raise HTTPException(
            status_code=422,
            detail="Estimate discount cannot exceed the amount after item discounts",
        )

    total = (
        calculation["subtotal"]
        - calculation["item_discount_total"]
        - discount_amount
        + calculation["tax_amount"]
    )

    return {
        "subtotal": calculation["subtotal"],
        "discount_amount": discount_amount,
        "tax_amount": calculation["tax_amount"],
        "total_amount": money(total),
    }


def add_items(
    db: Session,
    tenant_id: uuid.UUID,
    estimate_id: uuid.UUID,
    calculated_items: list[dict],
):
    for item_data in calculated_items:
        db.add(
            SoftwareEstimateItem(
                tenant_id=tenant_id,
                estimate_id=estimate_id,
                **item_data,
            )
        )


class DiscountApprovalActionIn(BaseModel):
    comment: str | None = Field(default=None, max_length=1000)


def _compute_effective_discount_percent(calculation: dict, discount_amount: Decimal) -> Decimal:
    pre_discount_subtotal = Decimal(str(calculation.get("subtotal") or 0))
    if pre_discount_subtotal <= ZERO:
        return ZERO
    total_discount = Decimal(str(calculation.get("item_discount_total") or 0)) + Decimal(str(discount_amount or 0))
    if total_discount <= ZERO:
        return ZERO
    return money((total_discount / pre_discount_subtotal) * Decimal("100"))


def _get_discount_approval_rules(db: Session, tenant_id: uuid.UUID) -> list[dict]:
    cfg = db.query(TenantIndustryConfig).filter(TenantIndustryConfig.tenant_id == tenant_id).first()
    if not cfg or not isinstance(cfg.overrides, dict):
        return []
    nested = cfg.overrides.get("settings")
    rules = nested.get("discount_approval_rules") if isinstance(nested, dict) else cfg.overrides.get("discount_approval_rules")
    if not isinstance(rules, list):
        return []
    return sorted(
        [r for r in rules if isinstance(r, dict) and "max_percent" in r],
        key=lambda r: Decimal(str(r["max_percent"])),
    )


def _required_discount_approver_permission(db: Session, tenant_id: uuid.UUID, effective_pct: Decimal) -> str | None:
    rules = _get_discount_approval_rules(db, tenant_id)
    if not rules or effective_pct <= ZERO:
        return None
    for rule in rules:
        if effective_pct <= Decimal(str(rule["max_percent"])):
            perm = rule.get("approver_permission")
            return str(perm).strip() if perm else None
    top_perm = rules[-1].get("approver_permission")
    return str(top_perm).strip() if top_perm else None


def _user_permission_names(db: Session, user_id: uuid.UUID) -> set[str]:
    rows = (
        db.query(Permission.name)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(UserRole, UserRole.role_id == RolePermission.role_id)
        .filter(UserRole.user_id == user_id)
        .all()
    )
    return {r[0] for r in rows}


def _users_with_permission(db: Session, tenant_id: uuid.UUID, permission_name: str) -> list[uuid.UUID]:
    rows = (
        db.query(User.id)
        .join(UserRole, UserRole.user_id == User.id)
        .join(RolePermission, RolePermission.role_id == UserRole.role_id)
        .join(Permission, Permission.id == RolePermission.permission_id)
        .filter(
            User.tenant_id == tenant_id,
            User.status == "Active",
            Permission.name == permission_name,
        )
        .distinct()
        .all()
    )
    return [r[0] for r in rows]


def _approval_payload(row: SoftwareEstimateApproval) -> dict:
    return {
        "id": str(row.id),
        "tenant_id": str(row.tenant_id),
        "estimate_id": str(row.estimate_id),
        "revision_number": row.revision_number,
        "requested_by": str(row.requested_by),
        "required_level": row.required_level,
        "effective_discount_percent": str(row.effective_discount_percent),
        "status": row.status,
        "decided_by": str(row.decided_by) if row.decided_by else None,
        "decided_at": row.decided_at.isoformat() if row.decided_at else None,
        "comment": row.comment,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


ESTIMATE_STATUS_TRANSITIONS = {
    "Draft": {"Sent", "Withdrawn"},
    "Sent": {"Accepted", "Rejected", "Expired", "Withdrawn"},
    "Accepted": set(),
    "Rejected": set(),
    "Expired": set(),
    "Withdrawn": set(),
}

# Once an estimate leaves Draft, its commercial content is locked.
FIELDS_EDITABLE_AFTER_DRAFT = {"status", "notes", "assigned_to"}


def ensure_estimate_update_allowed(
    estimate: SoftwareEstimate,
    changes: dict,
):
    requested_status = changes.get("status")

    if (
        requested_status is not None
        and requested_status != estimate.status
    ):
        allowed = ESTIMATE_STATUS_TRANSITIONS.get(estimate.status, set())

        if requested_status not in allowed:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Cannot change estimate status from "
                    f"'{estimate.status}' to '{requested_status}'"
                ),
            )

        
        if requested_status in {"Sent", "Accepted"}:
            effective_expiry = changes.get(
                "expiry_date",
                estimate.expiry_date,
            )

            if effective_expiry is None:
                raise HTTPException(
                    status_code=422,
                    detail="An expiry date is required before sending or accepting an estimate",
                )

            if effective_expiry < date.today():
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"The estimate expired on {effective_expiry}, "
                        f"so it cannot be marked {requested_status}"
                    ),
                )

    if estimate.status != "Draft":
        locked_fields = sorted(set(changes) - FIELDS_EDITABLE_AFTER_DRAFT)

        if locked_fields:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"A {estimate.status} estimate cannot be edited. "
                    f"Only status, notes and assignee can change "
                    f"(locked: {', '.join(locked_fields)})"
                ),
            )


def estimate_snapshot(estimate: SoftwareEstimate):
    return {
        "estimate_number": estimate.estimate_number,
        "revision_number": estimate.revision_number,
        "parent_estimate_id": (
            str(estimate.parent_estimate_id)
            if estimate.parent_estimate_id else None
        ),
        "title": estimate.title,
        "status": estimate.status,
        "currency": estimate.currency,
        "subtotal": str(estimate.subtotal),
        "discount_amount": str(estimate.discount_amount),
        "tax_amount": str(estimate.tax_amount),
        "total_amount": str(estimate.total_amount),
        "software_requirement_id": str(
            estimate.software_requirement_id
        ),
        "deal_id": str(estimate.deal_id) if estimate.deal_id else None,
    }


def generate_estimate_number():
    return (
        f"EST-{date.today():%Y%m%d}-"
        f"{uuid.uuid4().hex[:8].upper()}"
    )


@router.post(
    "/",
    response_model=SoftwareEstimateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_estimate(
    payload: SoftwareEstimateCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    _permission=Depends(require_permission("software_estimate.create")),
):
    tenant_id, user_id = get_tenant_and_user(current_user)

    require_software_industry(db, tenant_id)

    requirement = get_requirement(
        db,
        tenant_id,
        payload.software_requirement_id,
    )

    validate_assignee(db, tenant_id, payload.assigned_to)

    if payload.status != "Draft":
        raise HTTPException(
            status_code=422,
            detail="A new estimate must start as Draft",
        )

    calculation = calculate_items(payload.items)
    totals = calculate_totals(
        calculation,
        payload.discount_amount,
    )

    estimate_number = (
        payload.estimate_number or generate_estimate_number()
    ).strip()

    if db.query(SoftwareEstimate).filter(
        SoftwareEstimate.tenant_id == tenant_id,
        SoftwareEstimate.estimate_number == estimate_number,
    ).first():
        raise HTTPException(
            status_code=409,
            detail="Estimate number already exists in this tenant",
        )

    estimate = SoftwareEstimate(
        tenant_id=tenant_id,
        created_by=user_id,
        software_requirement_id=requirement.id,
        deal_id=requirement.deal_id,
        lead_id=requirement.lead_id,
        account_id=requirement.account_id,
        contact_id=requirement.contact_id,
        assigned_to=payload.assigned_to,
        estimate_number=estimate_number,
        title=payload.title,
        description=payload.description,
        currency=payload.currency,
        billing_type=payload.billing_type,
        hourly_rate=payload.hourly_rate,
        retainer_amount=payload.retainer_amount,
        included_hours=payload.included_hours,
        overage_hourly_rate=payload.overage_hourly_rate,
        billing_cycle=payload.billing_cycle,
        unused_hours_policy=payload.unused_hours_policy,
        issue_date=payload.issue_date,
        expiry_date=payload.expiry_date,
        status=payload.status,
        terms_and_conditions=payload.terms_and_conditions,
        notes=payload.notes,
        **totals,
    )

    try:
        db.add(estimate)
        db.flush()

        add_items(
            db,
            tenant_id,
            estimate.id,
            calculation["items"],
        )

        log_audit(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            action="create",
            module="software_estimate",
            record_id=estimate.id,
            description=f"Created estimate {estimate_number}",
            after_data={
                "estimate_number": estimate_number,
                "title": payload.title,
                "total_amount": str(totals["total_amount"]),
            },
        )

        recalculate_lead_by_id(db, tenant_id, estimate.lead_id or requirement.lead_id)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return get_estimate(db, tenant_id, estimate.id)


@router.get(
    "/",
    response_model=list[SoftwareEstimateResponse],
)
def list_estimates(
    estimate_status: str | None = Query(default=None, alias="status"),
    assigned_to: uuid.UUID | None = None,
    software_requirement_id: uuid.UUID | None = None,
    account_id: uuid.UUID | None = None,
    deal_id: uuid.UUID | None = None,
    search: str | None = Query(default=None, max_length=200),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    _permission=Depends(require_permission("software_estimate.view")),
):
    tenant_id, _ = get_tenant_and_user(current_user)
    require_software_industry(db, tenant_id)

    query = db.query(SoftwareEstimate).options(
        selectinload(SoftwareEstimate.items)
    ).filter(
        SoftwareEstimate.tenant_id == tenant_id
    )

    if estimate_status:
        query = query.filter(SoftwareEstimate.status == estimate_status)

    if assigned_to:
        query = query.filter(SoftwareEstimate.assigned_to == assigned_to)

    if software_requirement_id:
        query = query.filter(
            SoftwareEstimate.software_requirement_id
            == software_requirement_id
        )

    if account_id:
        query = query.filter(SoftwareEstimate.account_id == account_id)

    if deal_id:
        query = query.filter(SoftwareEstimate.deal_id == deal_id)

    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            SoftwareEstimate.title.ilike(term)
            | SoftwareEstimate.estimate_number.ilike(term)
            | SoftwareEstimate.description.ilike(term)
        )

    return query.order_by(
        SoftwareEstimate.created_at.desc()
    ).offset(offset).limit(limit).all()


@router.get("/discount-approvals/pending")
@limiter.limit("30/minute")
def list_pending_discount_approvals(
    request: Request,
    response: Response,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    """List pending estimate discount approvals matching the current user's permissions."""
    tenant_id, user_id = get_tenant_and_user(current_user)
    perms = _user_permission_names(db, user_id)
    if not perms:
        return {"items": []}
    rows = (
        db.query(SoftwareEstimateApproval)
        .filter(
            SoftwareEstimateApproval.tenant_id == tenant_id,
            SoftwareEstimateApproval.status == "Pending",
            SoftwareEstimateApproval.required_level.in_(list(perms)),
            SoftwareEstimateApproval.requested_by != user_id,
        )
        .order_by(SoftwareEstimateApproval.created_at.desc())
        .all()
    )
    return {"items": [_approval_payload(r) for r in rows]}


@router.get(
    "/{estimate_id}",
    response_model=SoftwareEstimateResponse,
)
def read_estimate(
    estimate_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    _permission=Depends(require_permission("software_estimate.view")),
):
    tenant_id, _ = get_tenant_and_user(current_user)
    require_software_industry(db, tenant_id)

    return get_estimate(db, tenant_id, estimate_id)


@router.put(
    "/{estimate_id}",
    response_model=SoftwareEstimateResponse,
)
def update_estimate(
    estimate_id: uuid.UUID,
    payload: SoftwareEstimateUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    _permission=Depends(require_permission("software_estimate.update")),
):
    tenant_id, user_id = get_tenant_and_user(current_user)
    require_software_industry(db, tenant_id)

    estimate = get_estimate(db, tenant_id, estimate_id)
    previous_lead_id = estimate.lead_id
    before_data = estimate_snapshot(estimate)

    changes = payload.model_dump(exclude_unset=True)

    if not changes:
        return estimate

    ensure_estimate_update_allowed(estimate, changes)

    if changes.get("status") == "Accepted":
        has_revision = db.query(SoftwareEstimate.id).filter(
            SoftwareEstimate.tenant_id == tenant_id,
            SoftwareEstimate.parent_estimate_id == estimate.id,
        ).first()
        if has_revision:
            raise HTTPException(
                status_code=409,
                detail="This estimate has been superseded by a newer revision and cannot be accepted.",
            )

    if "title" in changes and changes["title"] is None:
        raise HTTPException(status_code=422, detail="Title cannot be null")

    if "currency" in changes and changes["currency"] is None:
        raise HTTPException(status_code=422, detail="Currency cannot be null")

    if "status" in changes and changes["status"] is None:
        raise HTTPException(status_code=422, detail="Status cannot be null")

    if "billing_type" in changes and changes["billing_type"] is None:
        raise HTTPException(status_code=422, detail="billing_type cannot be null")
    effective_billing_type = changes.get("billing_type", estimate.billing_type)
    effective_hourly_rate = changes.get("hourly_rate", estimate.hourly_rate)
    effective_retainer_amount = changes.get("retainer_amount", estimate.retainer_amount)
    effective_included_hours = changes.get("included_hours", estimate.included_hours)
    effective_overage_rate = changes.get("overage_hourly_rate", estimate.overage_hourly_rate)
    effective_billing_cycle = changes.get("billing_cycle", estimate.billing_cycle)
    effective_unused_policy = changes.get("unused_hours_policy", estimate.unused_hours_policy)

    if effective_billing_type == "Time & Material":
        if effective_hourly_rate is None:
            raise HTTPException(status_code=422, detail="hourly_rate is required for Time & Material estimates")
        if any(v is not None for v in (effective_retainer_amount, effective_included_hours, effective_overage_rate, effective_billing_cycle, effective_unused_policy)):
            raise HTTPException(status_code=422, detail="Retainer fields are only applicable to Monthly Retainer estimates")
    elif effective_billing_type == "Fixed Price":
        if effective_hourly_rate is not None:
            raise HTTPException(status_code=422, detail="hourly_rate is only applicable to Time & Material estimates")
        if any(v is not None for v in (effective_retainer_amount, effective_included_hours, effective_overage_rate, effective_billing_cycle, effective_unused_policy)):
            raise HTTPException(status_code=422, detail="Retainer fields are only applicable to Monthly Retainer estimates")
    elif effective_billing_type == "Monthly Retainer":
        if effective_hourly_rate is not None:
            raise HTTPException(status_code=422, detail="hourly_rate is not used for Monthly Retainer estimates; use overage_hourly_rate instead")
        if effective_retainer_amount is None or effective_retainer_amount <= 0:
            raise HTTPException(status_code=422, detail="retainer_amount > 0 is required for Monthly Retainer estimates")
        if effective_billing_cycle is None:
            raise HTTPException(status_code=422, detail="billing_cycle is required for Monthly Retainer estimates")
        if effective_unused_policy is None:
            changes["unused_hours_policy"] = "Expire"

    if "issue_date" in changes and changes["issue_date"] is None:
        raise HTTPException(status_code=422, detail="Issue date cannot be null")

    effective_issue_date = changes.get("issue_date", estimate.issue_date)
    effective_expiry_date = changes.get("expiry_date", estimate.expiry_date)

    if (
        effective_expiry_date is not None
        and effective_expiry_date < effective_issue_date
    ):
        raise HTTPException(
            status_code=422,
            detail="Expiry date cannot be before issue date",
        )

    if "assigned_to" in changes:
        validate_assignee(db, tenant_id, changes["assigned_to"])

    effective_discount = changes.get(
        "discount_amount",
        estimate.discount_amount,
    )

    if effective_discount is None:
        raise HTTPException(
            status_code=422,
            detail="Discount amount cannot be null",
        )

    current_items = [
        {
            "item_name": item.item_name,
            "description": item.description,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
            "discount_percent": item.discount_percent,
            "tax_percent": item.tax_percent,
            "sort_order": item.sort_order,
        }
        for item in estimate.items
    ]

    if "items" in changes:
        item_source = changes["items"]
        if not item_source:
            raise HTTPException(
                status_code=422,
                detail="An estimate must contain at least one item",
            )
    else:
        item_source = current_items

    calculation = calculate_items(item_source)
    totals = calculate_totals(calculation, effective_discount)

    # Phase 4: Discount approval gate & invalidation on discount/items edit
    discount_or_items_changed = ("items" in changes) or (
        "discount_amount" in changes and Decimal(str(effective_discount)) != Decimal(str(estimate.discount_amount))
    )
    effective_disc_pct = _compute_effective_discount_percent(calculation, Decimal(str(effective_discount)))
    required_perm = _required_discount_approver_permission(db, tenant_id, effective_disc_pct)
    if changes.get("status") == "Sent" and estimate.status == "Draft" and required_perm:
        if discount_or_items_changed:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Discount ({effective_disc_pct}%) requires '{required_perm}' approval after editing discount/items.",
            )
        approved = (
            db.query(SoftwareEstimateApproval)
            .filter(
                SoftwareEstimateApproval.tenant_id == tenant_id,
                SoftwareEstimateApproval.estimate_id == estimate.id,
                SoftwareEstimateApproval.revision_number == estimate.revision_number,
                SoftwareEstimateApproval.required_level == required_perm,
                SoftwareEstimateApproval.status == "Approved",
            )
            .first()
        )
        if not approved:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Discount ({effective_disc_pct}%) requires '{required_perm}' approval before sending.",
            )

    try:
        for field in (
            "title",
            "description",
            "assigned_to",
            "currency",
            "billing_type",
            "hourly_rate",
            "retainer_amount",
            "included_hours",
            "overage_hourly_rate",
            "billing_cycle",
            "unused_hours_policy",
            "issue_date",
            "expiry_date",
            "status",
            "discount_amount",
            "terms_and_conditions",
            "notes",
        ):
            if field in changes:
                setattr(estimate, field, changes[field])

        for field, value in totals.items():
            setattr(estimate, field, value)

        if "items" in changes:
            estimate.items.clear()
            db.flush()
            add_items(
                db,
                tenant_id,
                estimate.id,
                calculation["items"],
            )
        if discount_or_items_changed:
            db.query(SoftwareEstimateApproval).filter(
                SoftwareEstimateApproval.tenant_id == tenant_id,
                SoftwareEstimateApproval.estimate_id == estimate.id,
                SoftwareEstimateApproval.revision_number == estimate.revision_number,
                SoftwareEstimateApproval.status.in_(("Pending", "Approved")),
            ).update({"status": "Invalidated", "updated_at": utcnow_naive()}, synchronize_session=False)

        # Once the estimate is accepted, synchronize its agreed value to the linked CRM deal.
        # Draft/Sent estimates intentionally do not change the deal amount.
        if changes.get("status") == "Accepted" and estimate.deal_id:
            deal = db.query(Deal).filter(
                Deal.id == estimate.deal_id, Deal.tenant_id == tenant_id
            ).with_for_update().first()
            if deal:
                deal.amount = estimate.total_amount
                deal.updated_at = utcnow_naive()

        estimate.updated_at = utcnow_naive()

        log_audit(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            action="update",
            module="software_estimate",
            record_id=estimate.id,
            description=f"Updated estimate {estimate.estimate_number}",
            before_data=before_data,
            after_data=estimate_snapshot(estimate),
        )

        new_status = changes.get("status")
        if new_status == "Sent" and before_data.get("status") != "Sent":
            from app.services.software_notifications import notify_software_customer
            notify_software_customer(
                db,
                tenant_id=tenant_id,
                account_id=estimate.account_id,
                contact_id=estimate.contact_id,
                title=f"Software Estimate {estimate.estimate_number} Sent",
                message=f"Estimate '{estimate.title}' ({estimate.currency} {estimate.total_amount}) has been sent for review. Valid until {estimate.expiry_date}.",
                event_type="software_estimate_sent",
                related_module="software_estimates",
                related_record_id=estimate.id,
            )
        elif new_status in ("Accepted", "Rejected") and before_data.get("status") != new_status:
            from app.services.software_notifications import notify_software_staff
            notify_software_staff(
                db,
                tenant_id=tenant_id,
                user_id=estimate.assigned_to or estimate.created_by,
                title=f"Estimate {estimate.estimate_number} {new_status}",
                message=f"Software estimate '{estimate.title}' was marked {new_status}.",
                event_type=f"software_estimate_{new_status.lower()}",
                related_module="software_estimates",
                related_record_id=estimate.id,
            )
            if new_status == "Accepted":
                from app.services.software_automation import on_software_estimate_accepted
                try:
                    with db.begin_nested():
                        on_software_estimate_accepted(db, tenant_id, estimate, user_id)
                except Exception:
                    import logging as _logging
                    _logging.getLogger("scuilone.software_automation").exception(
                        "on_software_estimate_accepted failed for estimate %s", estimate.id
                    )

        db.flush()
        target_lead_id = estimate.lead_id
        if not target_lead_id and estimate.software_requirement_id:
            req_row = db.query(SoftwareRequirement.lead_id).filter(
                SoftwareRequirement.id == estimate.software_requirement_id,
                SoftwareRequirement.tenant_id == tenant_id,
            ).first()
            if req_row:
                target_lead_id = req_row[0]
        recalculate_lead_by_id(db, tenant_id, target_lead_id)
        if previous_lead_id and previous_lead_id != target_lead_id:
            recalculate_lead_by_id(db, tenant_id, previous_lead_id)

        db.commit()
    except Exception:
        db.rollback()
        raise

    return get_estimate(db, tenant_id, estimate.id)


@router.post(
    "/{estimate_id}/revisions",
    response_model=SoftwareEstimateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_estimate_revision(
    estimate_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    _permission=Depends(require_permission("software_estimate.create")),
):
    """Create a new draft revision while preserving the source estimate."""
    tenant_id, user_id = get_tenant_and_user(current_user)
    require_software_industry(db, tenant_id)

    source = get_estimate(db, tenant_id, estimate_id)

    if source.status in {"Draft", "Accepted"}:
        raise HTTPException(
            status_code=409,
            detail=(
                "Only a sent, rejected, expired, or withdrawn estimate can be revised. "
                "Edit a Draft directly; an Accepted estimate is immutable."
            ),
        )

    existing_child = db.query(SoftwareEstimate.id).filter(
        SoftwareEstimate.tenant_id == tenant_id,
        SoftwareEstimate.parent_estimate_id == source.id,
    ).first()
    if existing_child:
        raise HTTPException(
            status_code=409,
            detail="A revision already exists for this estimate. Create the next revision from the latest revision instead.",
        )

    requirement = get_requirement(db, tenant_id, source.software_requirement_id)
    revision_number = source.revision_number + 1
    estimate_number = generate_estimate_number()
    source_before = estimate_snapshot(source)

    item_payloads = [
        {
            "item_name": item.item_name,
            "description": item.description,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
            "discount_percent": item.discount_percent,
            "tax_percent": item.tax_percent,
            "sort_order": item.sort_order,
        }
        for item in source.items
    ]
    calculation = calculate_items(item_payloads)
    totals = calculate_totals(calculation, Decimal(str(source.discount_amount)))

    revision = SoftwareEstimate(
        tenant_id=tenant_id,
        created_by=user_id,
        software_requirement_id=requirement.id,
        parent_estimate_id=source.id,
        revision_number=revision_number,
        deal_id=source.deal_id,
        lead_id=source.lead_id,
        account_id=source.account_id,
        contact_id=source.contact_id,
        assigned_to=source.assigned_to,
        estimate_number=estimate_number,
        title=source.title,
        description=source.description,
        currency=source.currency,
        billing_type=source.billing_type,
        hourly_rate=source.hourly_rate,
        retainer_amount=source.retainer_amount,
        included_hours=source.included_hours,
        overage_hourly_rate=source.overage_hourly_rate,
        billing_cycle=source.billing_cycle,
        unused_hours_policy=source.unused_hours_policy,
        issue_date=date.today(),
        expiry_date=None,
        status="Draft",
        terms_and_conditions=source.terms_and_conditions,
        notes=source.notes,
        **totals,
    )

    try:
        db.add(revision)
        db.flush()
        add_items(db, tenant_id, revision.id, calculation["items"])

        if source.status == "Sent":
            source.status = "Withdrawn"
            source.updated_at = utcnow_naive()

        log_audit(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            action="create_revision",
            module="software_estimate",
            record_id=revision.id,
            description=(
                f"Created estimate revision {revision_number} "
                f"from {source.estimate_number}"
            ),
            before_data=source_before,
            after_data={
                **estimate_snapshot(revision),
                "source_estimate_id": str(source.id),
            },
        )
        recalculate_lead_by_id(db, tenant_id, revision.lead_id or requirement.lead_id)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return get_estimate(db, tenant_id, revision.id)


@router.delete(
    "/{estimate_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_estimate(
    estimate_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    _permission=Depends(require_permission("software_estimate.delete")),
):
    tenant_id, user_id = get_tenant_and_user(current_user)
    require_software_industry(db, tenant_id)

    estimate = get_estimate(db, tenant_id, estimate_id)

    contract = db.query(SoftwareContract).filter(
        SoftwareContract.tenant_id == tenant_id,
        SoftwareContract.software_estimate_id == estimate.id,
    ).first()

    if contract:
        raise HTTPException(
            status_code=409,
            detail=(
                f"This estimate has contract {contract.contract_number} "
                "and cannot be deleted."
            ),
        )

    has_revision = db.query(SoftwareEstimate.id).filter(
        SoftwareEstimate.tenant_id == tenant_id,
        SoftwareEstimate.parent_estimate_id == estimate.id,
    ).first()
    if has_revision:
        raise HTTPException(
            status_code=409,
            detail="An estimate with revisions cannot be deleted because it is part of proposal history.",
        )

    if estimate.status != "Draft":
        raise HTTPException(
            status_code=409,
            detail=(
                "Only Draft estimates can be deleted. "
                "Set the status to Withdrawn instead."
            ),
        )

    before_data = estimate_snapshot(estimate)

    try:
        deleted_lead_id = estimate.lead_id
        if not deleted_lead_id and estimate.software_requirement_id:
            req_row = db.query(SoftwareRequirement.lead_id).filter(
                SoftwareRequirement.id == estimate.software_requirement_id,
                SoftwareRequirement.tenant_id == tenant_id,
            ).first()
            if req_row:
                deleted_lead_id = req_row[0]
        log_audit(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            action="delete",
            module="software_estimate",
            record_id=estimate.id,
            description=f"Deleted estimate {estimate.estimate_number}",
            before_data=before_data,
        )

        db.delete(estimate)
        db.flush()
        recalculate_lead_by_id(db, tenant_id, deleted_lead_id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This record is still referenced by other records "
                "and cannot be deleted."
            ),
        )
    except Exception:
        db.rollback()
        raise

    return None

@router.get("/{estimate_id}/pdf")
@limiter.limit("20/minute")
def download_software_estimate_pdf(
    request: Request,
    estimate_id: uuid.UUID,
    current_user: dict = Depends(require_active_user),
    _=Depends(require_permission("software_estimate.view")),
    db: Session = Depends(get_db),
):
    from app.models.account import Account
    from app.models.contact import Contact
    tenant_id = uuid.UUID(str(current_user["tenant_id"]))
    est = (
        db.query(SoftwareEstimate)
        .options(selectinload(SoftwareEstimate.items))
        .filter(SoftwareEstimate.id == estimate_id, SoftwareEstimate.tenant_id == tenant_id)
        .first()
    )
    if not est:
        raise HTTPException(status_code=404, detail="Software estimate not found")
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    acct = db.query(Account).filter(Account.id == est.account_id).first() if est.account_id else None
    cont = db.query(Contact).filter(Contact.id == est.contact_id).first() if est.contact_id else None
    pdf_bytes = generate_estimate_pdf(
        tenant_name=tenant.name if tenant else "SCuilONE",
        estimate=est,
        items=list(est.items or []),
        account_name=acct.name if acct else None,
        contact_name=cont.full_name if cont else None,
    )
    fname = (est.estimate_number or str(est.id)).replace(" ", "_")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}.pdf"'},
    )


@router.post(
    "/{estimate_id}/discount-approvals/request",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("software_estimate.update"))],
)
@limiter.limit("20/minute")
def request_estimate_discount_approval(
    request: Request,
    response: Response,
    estimate_id: uuid.UUID,
    payload: DiscountApprovalActionIn | None = None,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = get_tenant_and_user(current_user)
    estimate = get_estimate(db, tenant_id, estimate_id)
    if estimate.status != "Draft":
        raise HTTPException(status_code=400, detail="Discount approval can only be requested for Draft estimates.")

    item_source = [
        {
            "item_name": item.item_name,
            "description": item.description,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
            "discount_percent": item.discount_percent,
            "tax_percent": item.tax_percent,
            "sort_order": item.sort_order,
        }
        for item in estimate.items
    ]
    calc = calculate_items(item_source)
    eff_pct = _compute_effective_discount_percent(calc, Decimal(str(estimate.discount_amount or 0)))
    req_perm = _required_discount_approver_permission(db, tenant_id, eff_pct)
    if not req_perm:
        raise HTTPException(status_code=400, detail="Current discount does not require approval under tenant rules.")

    existing = (
        db.query(SoftwareEstimateApproval)
        .filter(
            SoftwareEstimateApproval.tenant_id == tenant_id,
            SoftwareEstimateApproval.estimate_id == estimate.id,
            SoftwareEstimateApproval.revision_number == estimate.revision_number,
            SoftwareEstimateApproval.required_level == req_perm,
            SoftwareEstimateApproval.status == "Pending",
        )
        .first()
    )
    if existing:
        return _approval_payload(existing)

    row = SoftwareEstimateApproval(
        tenant_id=tenant_id,
        estimate_id=estimate.id,
        revision_number=estimate.revision_number,
        requested_by=user_id,
        required_level=req_perm,
        effective_discount_percent=eff_pct,
        status="Pending",
        comment=payload.comment if payload else None,
    )
    db.add(row)
    db.flush()

    from app.services.software_notifications import notify_software_staff
    for approver_uid in _users_with_permission(db, tenant_id, req_perm):
        if approver_uid != user_id:
            notify_software_staff(
                db,
                tenant_id=tenant_id,
                user_id=approver_uid,
                title=f"Discount Approval Requested: {estimate.estimate_number}",
                message=f"Estimate '{estimate.title}' has a {eff_pct}% discount requiring '{req_perm}' approval.",
                event_type="software_estimate_discount_approval_requested",
                related_module="software_estimates",
                related_record_id=estimate.id,
            )

    log_audit(
        db, tenant_id=tenant_id, user_id=user_id, action="discount_approval_requested",
        module="software_estimate", record_id=estimate.id,
        description=f"Requested {req_perm} discount approval ({eff_pct}%) for {estimate.estimate_number}",
        after_data=_approval_payload(row),
    )
    db.commit()
    db.refresh(row)
    return _approval_payload(row)


def _decide_estimate_discount_approval(
    db: Session,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    estimate_id: uuid.UUID,
    approval_id: uuid.UUID,
    decision: str,
    comment: str | None,
) -> dict:
    row = (
        db.query(SoftwareEstimateApproval)
        .filter(
            SoftwareEstimateApproval.id == approval_id,
            SoftwareEstimateApproval.estimate_id == estimate_id,
            SoftwareEstimateApproval.tenant_id == tenant_id,
        )
        .with_for_update()
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Discount approval request not found.")
    if row.status != "Pending":
        raise HTTPException(status_code=409, detail=f"Approval request is already '{row.status}'.")
    if row.requested_by == user_id:
        raise HTTPException(status_code=403, detail="Requester cannot approve or reject their own discount approval request.")
    perms = _user_permission_names(db, user_id)
    if row.required_level not in perms:
        raise HTTPException(status_code=403, detail=f"Permission '{row.required_level}' is required to decide this discount approval.")

    row.status = decision
    row.decided_by = user_id
    row.decided_at = utcnow_naive()
    if comment is not None:
        row.comment = comment
    row.updated_at = utcnow_naive()

    from app.services.software_notifications import notify_software_staff
    notify_software_staff(
        db,
        tenant_id=tenant_id,
        user_id=row.requested_by,
        title=f"Discount Approval {decision}",
        message=f"Your {row.effective_discount_percent}% discount approval request was {decision.lower()}.",
        event_type=f"software_estimate_discount_approval_{decision.lower()}",
        related_module="software_estimates",
        related_record_id=estimate_id,
    )
    log_audit(
        db, tenant_id=tenant_id, user_id=user_id, action=f"discount_approval_{decision.lower()}",
        module="software_estimate", record_id=estimate_id,
        description=f"{decision} discount approval {row.id}",
        after_data=_approval_payload(row),
    )
    db.commit()
    db.refresh(row)
    return _approval_payload(row)


@router.post("/{estimate_id}/discount-approvals/{approval_id}/approve")
@limiter.limit("20/minute")
def approve_estimate_discount(
    request: Request,
    response: Response,
    estimate_id: uuid.UUID,
    approval_id: uuid.UUID,
    payload: DiscountApprovalActionIn | None = None,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = get_tenant_and_user(current_user)
    return _decide_estimate_discount_approval(
        db, tenant_id, user_id, estimate_id, approval_id, "Approved", payload.comment if payload else None
    )


@router.post("/{estimate_id}/discount-approvals/{approval_id}/reject")
@limiter.limit("20/minute")
def reject_estimate_discount(
    request: Request,
    response: Response,
    estimate_id: uuid.UUID,
    approval_id: uuid.UUID,
    payload: DiscountApprovalActionIn | None = None,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = get_tenant_and_user(current_user)
    return _decide_estimate_discount_approval(
        db, tenant_id, user_id, estimate_id, approval_id, "Rejected", payload.comment if payload else None
    )
