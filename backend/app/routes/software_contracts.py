import uuid
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from app.core.rate_limiter import limiter
from app.services.software_pdf_service import generate_contract_pdf
from sqlalchemy.exc import IntegrityError
from app.models.software_project import SoftwareProject
from sqlalchemy.orm import Session, selectinload
from app.core.industry_modules import require_enabled_module
from app.core.dependencies import require_active_user
from app.core.permissions import require_permission
from app.models.software_contract import SoftwareContract
from app.models.software_contract_milestone import SoftwareContractMilestone
from app.models.software_invoice import SoftwareInvoice, SoftwareInvoiceItem
from app.services.document_numbers import next_unused_number
from app.models.software_estimate import SoftwareEstimate
from app.models.software_estimate_item import SoftwareEstimateItem
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.software_contract import (
    SoftwareContractCreate,
    SoftwareContractResponse,
    SoftwareContractUpdate,
    SoftwareContractMilestoneReadyRequest,
    SoftwareContractMilestoneInvoiceRequest,
    SoftwareContractMilestoneResponse,
)
from app.services.audit_service import log_audit


router = APIRouter(
    prefix="/api/v1/software-contracts",
    tags=["Software Contracts"],
    dependencies=[
        Depends(require_enabled_module("software_contracts")),
    ],
)

CONTRACT_STATUS_TRANSITIONS = {
    "Draft": {"Sent", "Terminated"},
    "Sent": {"Under Review", "Signed", "Draft", "Terminated"},
    "Under Review": {"Signed", "Draft", "Terminated"},
    "Signed": {"Active", "Terminated"},
    "Active": {"Completed", "Terminated", "Expired"},
    "Completed": set(),
    "Terminated": set(),
    "Expired": set(),
}


def get_db():
    from app.database.connection import SessionLocal

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_tenant_and_user(current_user: dict):
    try:
        tenant_id = uuid.UUID(str(current_user["tenant_id"]))
        user_id = uuid.UUID(str(current_user["user_id"]))
    except (KeyError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user or tenant information",
        )

    return tenant_id, user_id


def require_software_industry(db: Session, tenant_id: uuid.UUID):
    tenant = (
        db.query(Tenant)
        .filter(Tenant.id == tenant_id)
        .first()
    )

    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    industry = (getattr(tenant, "industry", None) or "").strip().lower()

    allowed_industries = {
        "software",
        "software services",
        "software services / it consulting",
        "software_services",
        "it consulting",
        "it & software",
        "it and software",
        "software companies",
    }

    if industry not in allowed_industries:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Software Contracts are available only to software tenants",
        )


def validate_assignee(
    db: Session,
    tenant_id: uuid.UUID,
    assigned_to: uuid.UUID | None,
):
    if assigned_to is None:
        return

    user = (
        db.query(User)
        .filter(
            User.id == assigned_to,
            User.tenant_id == tenant_id,
            User.status == "Active",
        )
        .first()
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assigned user must be active and belong to this tenant",
        )


def contract_snapshot(contract: SoftwareContract):
    return {
        "id": str(contract.id),
        "contract_number": contract.contract_number,
        "software_estimate_id": str(contract.software_estimate_id),
        "deal_id": str(contract.deal_id) if contract.deal_id else None,
        "title": contract.title,
        "contract_value": str(contract.contract_value),
        "currency": contract.currency,
        "milestone_billing_mode": contract.milestone_billing_mode,
        "status": contract.status,
        "start_date": (
            contract.start_date.isoformat()
            if contract.start_date
            else None
        ),
        "end_date": (
            contract.end_date.isoformat()
            if contract.end_date
            else None
        ),
    }


def generate_contract_number():
    return f"CON-{date.today():%Y%m%d}-{uuid.uuid4().hex[:8].upper()}"


def build_estimate_snapshot(estimate: SoftwareEstimate):
    return {
        "estimate_id": str(estimate.id),
        "estimate_number": estimate.estimate_number,
        "title": estimate.title,
        "description": estimate.description,
        "currency": estimate.currency,
        "billing_type": estimate.billing_type,
        "hourly_rate": str(estimate.hourly_rate) if estimate.hourly_rate is not None else None,
        "retainer_amount": str(estimate.retainer_amount) if estimate.retainer_amount is not None else None,
        "included_hours": str(estimate.included_hours) if estimate.included_hours is not None else None,
        "overage_hourly_rate": str(estimate.overage_hourly_rate) if estimate.overage_hourly_rate is not None else None,
        "billing_cycle": estimate.billing_cycle,
        "unused_hours_policy": estimate.unused_hours_policy,
        "issue_date": (
            estimate.issue_date.isoformat()
            if estimate.issue_date
            else None
        ),
        "subtotal": str(estimate.subtotal),
        "discount_amount": str(estimate.discount_amount),
        "tax_amount": str(estimate.tax_amount),
        "total_amount": str(estimate.total_amount),
        "terms_and_conditions": estimate.terms_and_conditions,
        "items": [
            {
                "item_name": item.item_name,
                "description": item.description,
                "quantity": str(item.quantity),
                "unit_price": str(item.unit_price),
                "discount_percent": str(item.discount_percent),
                "tax_percent": str(item.tax_percent),
                "line_subtotal": str(item.line_subtotal),
                "line_discount": str(item.line_discount),
                "line_tax": str(item.line_tax),
                "line_total": str(item.line_total),
                "sort_order": item.sort_order,
            }
            for item in estimate.items
        ],
    }


def get_contract_or_404(
    db: Session,
    tenant_id: uuid.UUID,
    contract_id: uuid.UUID,
):
    contract = (
        db.query(SoftwareContract)
        .filter(
            SoftwareContract.id == contract_id,
            SoftwareContract.tenant_id == tenant_id,
        )
        .first()
    )

    if not contract:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Software contract not found",
        )

    return contract


@router.post(
    "",
    response_model=SoftwareContractResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("software_contract.create"))],
)
def create_software_contract(
    payload: SoftwareContractCreate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = get_tenant_and_user(current_user)
    require_software_industry(db, tenant_id)

    estimate = (
        db.query(SoftwareEstimate)
        .options(selectinload(SoftwareEstimate.items))
        .filter(
            SoftwareEstimate.id == payload.software_estimate_id,
            SoftwareEstimate.tenant_id == tenant_id,
        )
        .with_for_update()
        .first()
    )

    if not estimate:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Software estimate not found",
        )

    if estimate.status != "Accepted":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A contract can only be created from an Accepted estimate",
        )

    existing_contract = (
        db.query(SoftwareContract)
        .filter(
            SoftwareContract.tenant_id == tenant_id,
            SoftwareContract.software_estimate_id == estimate.id,
        )
        .first()
    )

    if existing_contract:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A contract already exists for this estimate",
        )

    if estimate.billing_type == "Fixed Price" and not payload.payment_milestones:
        raise HTTPException(status_code=422, detail="Fixed Price contracts require a payment milestone plan")
    if estimate.billing_type in {"Time & Material", "Monthly Retainer"} and payload.payment_milestones:
        raise HTTPException(status_code=422, detail=f"{estimate.billing_type} contracts cannot have payment milestones")
    if estimate.billing_type == "Time & Material" and estimate.hourly_rate is None:
        raise HTTPException(status_code=422, detail="Time & Material estimates require an hourly rate")
    if estimate.billing_type == "Monthly Retainer" and (estimate.retainer_amount is None or estimate.billing_cycle is None):
        raise HTTPException(status_code=422, detail="Monthly Retainer estimates require retainer_amount and billing_cycle")

    validate_assignee(db, tenant_id, payload.assigned_to)

    contract = SoftwareContract(
        tenant_id=tenant_id,
        created_by=user_id,
        software_estimate_id=estimate.id,
        deal_id=estimate.deal_id,
        lead_id=estimate.lead_id,
        account_id=estimate.account_id,
        contact_id=estimate.contact_id,
        assigned_to=payload.assigned_to or estimate.assigned_to,
        contract_number=(
            payload.contract_number or generate_contract_number()
        ),
        title=payload.title or estimate.title,
        description=(
            payload.description
            if payload.description is not None
            else estimate.description
        ),
        currency=estimate.currency,
        billing_type=estimate.billing_type,
        hourly_rate=estimate.hourly_rate,
        retainer_amount=estimate.retainer_amount,
        included_hours=estimate.included_hours,
        overage_hourly_rate=estimate.overage_hourly_rate,
        billing_cycle=estimate.billing_cycle,
        unused_hours_policy=estimate.unused_hours_policy,
        contract_value=Decimal(str(estimate.total_amount)),
        issue_date=payload.issue_date or date.today(),
        start_date=payload.start_date,
        end_date=payload.end_date,
        status="Draft",
        scope_of_work=payload.scope_of_work,
        deliverables=payload.deliverables,
        exclusions=payload.exclusions,
        assumptions=payload.assumptions,
        acceptance_criteria=payload.acceptance_criteria,
        payment_terms=payload.payment_terms,
        milestone_billing_mode=payload.milestone_billing_mode,
        terms_and_conditions=(
            payload.terms_and_conditions
            if payload.terms_and_conditions is not None
            else estimate.terms_and_conditions
        ),
        estimate_snapshot=build_estimate_snapshot(estimate),
        notes=payload.notes,
    )

    validate_assignee(db, tenant_id, contract.assigned_to)

    try:
        db.add(contract)
        db.flush()

        # Convert percentages into fixed contract amounts. The final milestone
        # absorbs any rounding cent so all milestone amounts equal the contract.
        running_amount = Decimal("0.00")
        milestone_inputs = payload.payment_milestones
        for index, item in enumerate(milestone_inputs, start=1):
            if index == len(milestone_inputs):
                milestone_amount = Decimal(str(contract.contract_value)) - running_amount
            else:
                milestone_amount = (
                    Decimal(str(contract.contract_value)) * item.percentage / Decimal("100")
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                running_amount += milestone_amount
            if milestone_amount <= 0:
                raise HTTPException(status_code=422, detail="Each payment milestone must have a positive calculated amount")
            contract.payment_milestones.append(SoftwareContractMilestone(
                tenant_id=tenant_id, sequence=index, name=item.name.strip(),
                percentage=item.percentage, amount=milestone_amount,
                trigger_description=item.trigger_description, status="Pending",
            ))

        db.flush()

        log_audit(
            db=db,
            tenant_id=tenant_id,
            user_id=user_id,
            action="CREATE",
            module="software_contracts",
            record_id=contract.id,
            description="Created software contract from accepted estimate",
            after_data=contract_snapshot(contract),
        )

        db.commit()
        db.refresh(contract)
        return contract

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "The contract number already exists or a contract "
                "has already been created for this estimate"
            ),
        )
    except Exception:
        db.rollback()
        raise


@router.get(
    "",
    response_model=list[SoftwareContractResponse],
    dependencies=[Depends(require_permission("software_contract.view"))],
)
def list_software_contracts(
    contract_status: str | None = Query(default=None, alias="status"),
    assigned_to: uuid.UUID | None = None,
    account_id: uuid.UUID | None = None,
    software_estimate_id: uuid.UUID | None = None,
    estimate_id: uuid.UUID | None = None,
    deal_id: uuid.UUID | None = None,
    search: str | None = Query(default=None, max_length=200),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = get_tenant_and_user(current_user)
    require_software_industry(db, tenant_id)

    query = db.query(SoftwareContract).filter(
        SoftwareContract.tenant_id == tenant_id
    )

    if contract_status:
        query = query.filter(SoftwareContract.status == contract_status)

    if assigned_to:
        query = query.filter(SoftwareContract.assigned_to == assigned_to)

    if account_id:
        query = query.filter(SoftwareContract.account_id == account_id)

    effective_estimate_id = software_estimate_id or estimate_id
    if effective_estimate_id:
        query = query.filter(
            SoftwareContract.software_estimate_id == effective_estimate_id
        )

    if deal_id:
        query = query.filter(SoftwareContract.deal_id == deal_id)

    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            SoftwareContract.title.ilike(term)
            | SoftwareContract.contract_number.ilike(term)
            | SoftwareContract.description.ilike(term)
        )

    return (
        query.order_by(SoftwareContract.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.get(
    "/{contract_id}",
    response_model=SoftwareContractResponse,
    dependencies=[Depends(require_permission("software_contract.view"))],
)
def get_software_contract(
    contract_id: uuid.UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = get_tenant_and_user(current_user)
    require_software_industry(db, tenant_id)

    return get_contract_or_404(db, tenant_id, contract_id)


@router.patch(
    "/{contract_id}",
    response_model=SoftwareContractResponse,
    dependencies=[Depends(require_permission("software_contract.update"))],
)
def update_software_contract(
    contract_id: uuid.UUID,
    payload: SoftwareContractUpdate,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = get_tenant_and_user(current_user)
    require_software_industry(db, tenant_id)

    contract = get_contract_or_404(db, tenant_id, contract_id)

    before_data = contract_snapshot(contract)
    changes = payload.model_dump(exclude_unset=True)

    # Validate assignee
    if "assigned_to" in changes:
        validate_assignee(db, tenant_id, changes["assigned_to"])

    # Validate start and end dates
    start_date = changes.get("start_date", contract.start_date)
    end_date = changes.get("end_date", contract.end_date)

    if (
        start_date is not None
        and end_date is not None
        and end_date < start_date
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="End date cannot be before start date",
        )

    # Validate contract status transitions
    allowed_statuses = set(CONTRACT_STATUS_TRANSITIONS.keys())
    requested_status = changes.get("status")

    if requested_status is not None:
        if requested_status not in allowed_statuses:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid contract status",
            )

        if requested_status != contract.status:
            allowed_next_statuses = CONTRACT_STATUS_TRANSITIONS.get(
                contract.status, set()
            )

            if requested_status not in allowed_next_statuses:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Cannot change contract status from "
                        f"'{contract.status}' to '{requested_status}'"
                    ),
                )

    # Automatically set signed_date when a contract is signed
    if (
        changes.get("status") == "Signed"
        and contract.signed_date is None
        and "signed_date" not in changes
    ):
        changes["signed_date"] = date.today()

    # Apply updates
    for field, value in changes.items():
        setattr(contract, field, value)

    if changes.get("status") in {"Signed", "Active"} and contract.payment_milestones:
        first_milestone = min(contract.payment_milestones, key=lambda item: item.sequence)
        if first_milestone.status == "Pending":
            first_milestone.status = "Ready"

    if requested_status == "Sent" and before_data.get("status") != "Sent":
        from app.services.software_notifications import notify_software_customer
        notify_software_customer(
            db,
            tenant_id=tenant_id,
            account_id=contract.account_id,
            contact_id=contract.contact_id,
            title=f"Contract {contract.contract_number} Ready for Review & Signature",
            message=f"Software contract '{contract.title}' ({contract.currency} {contract.contract_value}) has been sent for your review and signature.",
            event_type="software_contract_sent",
            related_module="software_contracts",
            related_record_id=contract.id,
        )
    elif requested_status == "Signed" and before_data.get("status") != "Signed":
        from app.services.software_notifications import notify_software_customer, notify_software_staff
        from app.services.software_automation import on_software_contract_signed
        notify_software_staff(
            db,
            tenant_id=tenant_id,
            user_id=contract.assigned_to or contract.created_by,
            title=f"Contract {contract.contract_number} Signed",
            message=f"Contract '{contract.title}' is now Signed.",
            event_type="software_contract_signed",
            related_module="software_contracts",
            related_record_id=contract.id,
        )
        notify_software_customer(
            db,
            tenant_id=tenant_id,
            account_id=contract.account_id,
            contact_id=contract.contact_id,
            title=f"Contract {contract.contract_number} Signed",
            message=f"Thank you — software contract '{contract.title}' has been marked Signed.",
            event_type="software_contract_signed",
            related_module="software_contracts",
            related_record_id=contract.id,
        )
        try:
            with db.begin_nested():
                on_software_contract_signed(db, tenant_id, contract, user_id)
        except Exception:
            import logging as _logging
            _logging.getLogger("scuilone.software_automation").exception(
                "on_software_contract_signed failed for contract %s", contract.id
            )

    try:
        db.flush()

        log_audit(
            db=db,
            tenant_id=tenant_id,
            user_id=user_id,
            action="UPDATE",
            module="software_contracts",
            record_id=contract.id,
            description="Updated software contract",
            before_data=before_data,
            after_data=contract_snapshot(contract),
        )

        db.commit()
        db.refresh(contract)

        return contract

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The contract number already exists",
        )

    except Exception:
        db.rollback()
        raise

@router.post(
    "/{contract_id}/milestones/{milestone_id}/ready",
    response_model=SoftwareContractMilestoneResponse,
    dependencies=[Depends(require_permission("software_contract.update"))],
)
def mark_contract_milestone_ready(
    contract_id: uuid.UUID, milestone_id: uuid.UUID,
    payload: SoftwareContractMilestoneReadyRequest,
    current_user: dict = Depends(require_active_user), db: Session = Depends(get_db),
):
    tenant_id, user_id = get_tenant_and_user(current_user)
    require_software_industry(db, tenant_id)
    contract = get_contract_or_404(db, tenant_id, contract_id)
    milestone = db.query(SoftwareContractMilestone).filter(
        SoftwareContractMilestone.id == milestone_id,
        SoftwareContractMilestone.contract_id == contract.id,
        SoftwareContractMilestone.tenant_id == tenant_id,
    ).with_for_update().first()
    if not milestone:
        raise HTTPException(status_code=404, detail="Contract payment milestone not found")
    if contract.status not in {"Signed", "Active"}:
        raise HTTPException(status_code=409, detail="A contract must be Signed or Active before billing milestones can be activated")
    if milestone.status != "Pending":
        raise HTTPException(status_code=409, detail=f"Only Pending milestones can be activated; current status is '{milestone.status}'")
    previous = None
    if contract.milestone_billing_mode == "Sequential":
        previous = db.query(SoftwareContractMilestone).filter(
            SoftwareContractMilestone.tenant_id == tenant_id,
            SoftwareContractMilestone.contract_id == contract.id,
            SoftwareContractMilestone.sequence < milestone.sequence,
        ).order_by(SoftwareContractMilestone.sequence.desc()).first()
    if previous and previous.status != "Paid":
        raise HTTPException(status_code=409, detail=f"Previous milestone '{previous.name}' must be fully paid before this milestone can be activated")
    milestone.status = "Ready"
    log_audit(db, tenant_id, user_id, "milestone_ready", "software_contracts", milestone.id,
              f"Payment milestone '{milestone.name}' marked Ready",
              after_data={"status": milestone.status, "percentage": str(milestone.percentage), "amount": str(milestone.amount), "notes": payload.notes})
    db.commit()
    db.refresh(milestone)
    return milestone


def contract_tax_ratio(contract: SoftwareContract) -> Decimal:
    """Share of a gross (tax-inclusive) amount that is tax, from the signed estimate."""
    snapshot = contract.estimate_snapshot or {}
    try:
        total = Decimal(str(snapshot.get("total_amount")))
        tax = Decimal(str(snapshot.get("tax_amount")))
    except Exception:
        return Decimal("0")
    if total <= 0 or tax <= 0 or tax >= total:
        return Decimal("0")
    return tax / total


@router.post(
    "/{contract_id}/milestones/{milestone_id}/invoice",
    response_model=SoftwareContractMilestoneResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("software_invoice.create"))],
)
def create_invoice_for_contract_milestone(
    contract_id: uuid.UUID, milestone_id: uuid.UUID,
    payload: SoftwareContractMilestoneInvoiceRequest,
    current_user: dict = Depends(require_active_user), db: Session = Depends(get_db),
):
    tenant_id, user_id = get_tenant_and_user(current_user)
    require_software_industry(db, tenant_id)
    contract = get_contract_or_404(db, tenant_id, contract_id)
    milestone = db.query(SoftwareContractMilestone).filter(
        SoftwareContractMilestone.id == milestone_id,
        SoftwareContractMilestone.contract_id == contract.id,
        SoftwareContractMilestone.tenant_id == tenant_id,
    ).with_for_update().first()
    if not milestone:
        raise HTTPException(status_code=404, detail="Contract payment milestone not found")
    if milestone.status != "Ready" or milestone.invoice_id is not None:
        raise HTTPException(status_code=409, detail="Only a Ready milestone without an existing invoice can be invoiced")
    project = db.query(SoftwareProject).filter(
        SoftwareProject.tenant_id == tenant_id,
        SoftwareProject.software_contract_id == contract.id,
    ).first()
    if not project:
        raise HTTPException(status_code=409, detail="Create the software project linked to this contract before generating milestone invoices")
    issue_date = date.today()
    if payload.due_date and payload.due_date < issue_date:
        raise HTTPException(status_code=422, detail="due_date cannot be before the invoice issue date")
    # Generate automatically when invoice_number is omitted or blank.
    # Nonblank custom numbers remain supported and are checked for duplicates.
    if payload.invoice_number and payload.invoice_number.strip():
        invoice_number = payload.invoice_number.strip()
        if db.query(SoftwareInvoice.id).filter(
            SoftwareInvoice.tenant_id == tenant_id,
            SoftwareInvoice.invoice_number == invoice_number,
        ).first():
            raise HTTPException(status_code=409, detail="Invoice number already exists for this tenant")
    else:
        invoice_number = next_unused_number(
            db, tenant_id, "INV",
            lambda number: db.query(SoftwareInvoice.id).filter(
                SoftwareInvoice.tenant_id == tenant_id, SoftwareInvoice.invoice_number == number
            ).first() is not None,
            issue_date.year,
        )
    # Milestone amounts are the tax-inclusive contract value; split out the tax
    # using the rate from the signed estimate so the invoice shows GST correctly.
    gross = Decimal(str(milestone.amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    tax_amount = (gross * contract_tax_ratio(contract)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    net_amount = gross - tax_amount
    tax_percent = (
        (tax_amount / net_amount * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if net_amount > 0 else Decimal("0.00")
    )
    from app.models.account import Account
    from app.models.software_tax_and_approvals import TenantTaxProfile
    from app.services.gst_service import compute_gst_split

    tax_profile = db.query(TenantTaxProfile).filter(TenantTaxProfile.tenant_id == tenant_id).first()
    acct = (
        db.query(Account).filter(Account.id == contract.account_id, Account.tenant_id == tenant_id).first()
        if contract.account_id
        else None
    )
    is_zero_rated = bool(getattr(acct, "is_export_sez_zero_rated", False)) if acct else False
    supplier_state = tax_profile.state_code if tax_profile else None
    place_of_supply = (getattr(acct, "billing_state_code", None) if acct else None) or supplier_state
    sac_code = tax_profile.default_sac_code if tax_profile else None

    cgst_amt = Decimal("0.00")
    sgst_amt = Decimal("0.00")
    igst_amt = Decimal("0.00")
    tax_regime = "NONE"

    if tax_profile or is_zero_rated:
        if is_zero_rated:
            tax_regime = "ZERO_RATED"
            tax_amount = Decimal("0.00")
            tax_percent = Decimal("0.00")
            net_amount = gross
        elif tax_amount > Decimal("0.00") and supplier_state and place_of_supply:
            if supplier_state == place_of_supply:
                tax_regime = "CGST_SGST"
                half = (tax_amount / Decimal("2")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                cgst_amt = half
                sgst_amt = (tax_amount - half).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            else:
                tax_regime = "IGST"
                igst_amt = tax_amount
        elif supplier_state and place_of_supply:
            split = compute_gst_split(
                net_amount,
                tax_percent,
                supplier_state_code=supplier_state,
                place_of_supply=place_of_supply,
                is_zero_rated=False,
            )
            tax_regime = split["tax_regime"]
            cgst_amt = split["cgst_amount"]
            sgst_amt = split["sgst_amount"]
            igst_amt = split["igst_amount"]

    invoice = SoftwareInvoice(
        tenant_id=tenant_id, project_id=project.id, software_contract_id=contract.id,
        created_by=user_id, invoice_number=invoice_number, currency=contract.currency,
        issue_date=issue_date, due_date=payload.due_date, status="Draft",
        subtotal=net_amount, tax_total=tax_amount, total_amount=gross,
        supplier_gstin=tax_profile.gstin if tax_profile else None,
        customer_gstin=getattr(acct, "gstin", None) if acct else None,
        place_of_supply=place_of_supply,
        tax_regime=tax_regime,
        cgst_amount=cgst_amt,
        sgst_amount=sgst_amt,
        igst_amount=igst_amt,
        notes=payload.notes or f"Payment milestone: {milestone.name} ({milestone.percentage}%)",
    )
    invoice.items.append(SoftwareInvoiceItem(
        tenant_id=tenant_id, description=f"{milestone.name} - {milestone.percentage}% milestone",
        quantity=Decimal("1.0000"), unit_price=net_amount, tax_percent=tax_percent,
        sac_code=sac_code, cgst_amount=cgst_amt, sgst_amount=sgst_amt, igst_amount=igst_amt,
        line_subtotal=net_amount, line_tax=tax_amount, line_total=gross,
    ))
    milestone.status = "Invoiced"
    try:
        db.add(invoice)
        db.flush()
        milestone.invoice_id = invoice.id
        log_audit(db, tenant_id, user_id, "milestone_invoice_created", "software_contracts", milestone.id,
                  f"Created invoice {invoice.invoice_number} for milestone '{milestone.name}'",
                  after_data={"invoice_id": str(invoice.id), "invoice_number": invoice.invoice_number, "amount": str(milestone.amount)})
        db.commit()
        db.refresh(milestone)
        return milestone
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Invoice number already exists or this milestone has already been invoiced") from exc
    except Exception:
        db.rollback()
        raise


@router.delete(
    "/{contract_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("software_contract.delete"))],
)
def delete_software_contract(
    contract_id: uuid.UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = get_tenant_and_user(current_user)
    require_software_industry(db, tenant_id)

    contract = get_contract_or_404(db, tenant_id, contract_id)
    before_data = contract_snapshot(contract)

    project = (
        db.query(SoftwareProject)
        .filter(
            SoftwareProject.tenant_id == tenant_id,
            SoftwareProject.software_contract_id == contract.id,
        )
        .first()
    )

    if project:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"This contract has project {project.project_number} "
                "and cannot be deleted. Delete the project first, or set "
                "the contract status to Terminated instead."
            ),
        )

    try:
        log_audit(
            db=db,
            tenant_id=tenant_id,
            user_id=user_id,
            action="DELETE",
            module="software_contracts",
            record_id=contract.id,
            description="Deleted software contract",
            before_data=before_data,
        )

        db.delete(contract)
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

@router.get("/{contract_id}/pdf")
@limiter.limit("20/minute")
def download_software_contract_pdf(
    request: Request,
    contract_id: uuid.UUID,
    current_user: dict = Depends(require_active_user),
    _=Depends(require_permission("software_contract.view")),
    db: Session = Depends(get_db),
):
    from app.models.account import Account
    from app.models.contact import Contact
    tenant_id = uuid.UUID(str(current_user["tenant_id"]))
    contract = (
        db.query(SoftwareContract)
        .options(selectinload(SoftwareContract.payment_milestones))
        .filter(SoftwareContract.id == contract_id, SoftwareContract.tenant_id == tenant_id)
        .first()
    )
    if not contract:
        raise HTTPException(status_code=404, detail="Software contract not found")
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    acct = db.query(Account).filter(Account.id == contract.account_id).first() if contract.account_id else None
    cont = db.query(Contact).filter(Contact.id == contract.contact_id).first() if contract.contact_id else None
    pdf_bytes = generate_contract_pdf(
        tenant_name=tenant.name if tenant else "SCuilONE",
        contract=contract,
        milestones=list(contract.payment_milestones or []),
        account_name=acct.name if acct else None,
        contact_name=cont.full_name if cont else None,
    )
    fname = (contract.contract_number or str(contract.id)).replace(" ", "_")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}.pdf"'},
    )
