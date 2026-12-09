import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from app.core.rate_limiter import limiter
from app.services.software_pdf_service import generate_invoice_pdf
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.dependencies import require_active_user
from app.core.industry_modules import require_enabled_module
from app.core.permissions import require_permission
from app.database.connection import SessionLocal
from app.models.software_contract import SoftwareContract
from app.models.deal import Deal
from app.models.software_contract_milestone import SoftwareContractMilestone
from app.models.software_invoice import (
    SoftwareCreditNote, SoftwareInvoice, SoftwareInvoiceItem, SoftwareInvoicePayment, SoftwareRetainerPeriodLedger,
)
from app.models.software_project import SoftwareProject
from app.models.software_crm_lifecycle import SoftwareProjectTask
from app.models.software_time_entry import SoftwareTimeEntry
from app.models.activity import Activity
from app.services.audit_service import log_audit
from app.schemas.software_invoice import (
    GenerateInvoiceFromTimeRequest,
    SoftwareCreditNoteCreate, SoftwareInvoiceCreate, SoftwareInvoicePaymentCreate,
    SoftwareInvoicePaymentReverse, SoftwareInvoicePaymentVerify, SoftwareInvoiceResponse, SoftwareInvoiceStatusUpdate,
)
from app.services.document_numbers import next_unused_number
from app.services.hourly_deal_completion import maybe_mark_hourly_deal_won
from app.services.project_work import project_activity_ids
from app.services.gst_service import compute_gst_split, split_credit_note_tax
from app.models.software_tax_and_approvals import TenantTaxProfile
from app.models.account import Account
from app.core.timeutils import utcnow_naive

router = APIRouter(
    prefix="/api/v1/software-invoices",
    tags=["Software Invoices and Billing"],
    dependencies=[Depends(require_enabled_module("software_invoices"))],
)
CENT = Decimal("0.01")
FOUR_PLACES = Decimal("0.0001")
TWO_PLACES = Decimal("0.01")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def get_context(current_user: dict):
    try:
        return uuid.UUID(str(current_user["tenant_id"])), uuid.UUID(str(current_user["user_id"]))
    except (KeyError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid authenticated user context")


def _resolve_invoice_party_ids(db: Session, tenant_id: uuid.UUID, invoice: SoftwareInvoice) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    contract = (
        db.query(SoftwareContract)
        .filter(
            SoftwareContract.id == invoice.software_contract_id,
            SoftwareContract.tenant_id == tenant_id,
        )
        .first()
        if invoice.software_contract_id
        else None
    )
    account_id = getattr(invoice, "account_id", None) or (contract.account_id if contract else None)
    contact_id = getattr(invoice, "contact_id", None) or (contract.contact_id if contract else None)
    return account_id, contact_id


def _resolve_gst_context(db: Session, tenant_id: uuid.UUID, contract: SoftwareContract | None) -> dict:
    profile = db.query(TenantTaxProfile).filter(TenantTaxProfile.tenant_id == tenant_id).first()
    acct = (
        db.query(Account).filter(Account.id == contract.account_id, Account.tenant_id == tenant_id).first()
        if (contract and contract.account_id)
        else None
    )
    if not profile:
        return {
            "configured": False,
            "supplier_gstin": getattr(contract, "supplier_gstin", None) if contract else None,
            "customer_gstin": (getattr(acct, "gstin", None) if acct else None) or (getattr(contract, "customer_gstin", None) if contract else None),
            "supplier_state_code": None,
            "place_of_supply": (getattr(acct, "billing_state_code", None) if acct else None) or (getattr(contract, "place_of_supply", None) if contract else None),
            "is_zero_rated": bool(getattr(acct, "is_export_sez_zero_rated", False)) if acct else False,
            "default_sac_code": None,
        }
    return {
        "configured": True,
        "supplier_gstin": profile.gstin,
        "customer_gstin": getattr(acct, "gstin", None) if acct else None,
        "supplier_state_code": profile.state_code,
        "place_of_supply": (getattr(acct, "billing_state_code", None) if acct else None) or profile.state_code,
        "is_zero_rated": bool(getattr(acct, "is_export_sez_zero_rated", False)) if acct else False,
        "default_sac_code": profile.default_sac_code,
    }


def invoice_query(db: Session, tenant_id: uuid.UUID):
    return db.query(SoftwareInvoice).options(
        selectinload(SoftwareInvoice.items), selectinload(SoftwareInvoice.payments),
        selectinload(SoftwareInvoice.credit_notes),
    ).filter(SoftwareInvoice.tenant_id == tenant_id)


def get_invoice(db: Session, tenant_id: uuid.UUID, invoice_id: uuid.UUID, lock: bool = False):
    query = db.query(SoftwareInvoice).options(
        selectinload(SoftwareInvoice.items), selectinload(SoftwareInvoice.payments),
        selectinload(SoftwareInvoice.credit_notes),
    ).filter(SoftwareInvoice.id == invoice_id, SoftwareInvoice.tenant_id == tenant_id)
    if lock:
        query = query.with_for_update()
    invoice = query.first()
    if not invoice:
        raise HTTPException(status_code=404, detail="Software invoice not found")
    return invoice


def received_total(invoice: SoftwareInvoice) -> Decimal:
    """Money actually held: reversed payments no longer count."""
    return money(sum(
        (Decimal(str(p.amount)) for p in invoice.payments if p.status == "Received"),
        Decimal("0.00"),
    ))


def credited_total(invoice: SoftwareInvoice) -> Decimal:
    return money(sum(
        (Decimal(str(n.amount)) for n in invoice.credit_notes), Decimal("0.00")
    ))


def outstanding_amount(invoice: SoftwareInvoice) -> Decimal:
    if invoice.status == "Void":
        return Decimal("0.00")
    return max(
        money(Decimal(str(invoice.total_amount)) - received_total(invoice) - credited_total(invoice)),
        Decimal("0.00"),
    )


def apply_settlement(db: Session, tenant_id: uuid.UUID, invoice: SoftwareInvoice,
                     received: Decimal, credited: Decimal) -> None:
    """Set the invoice status from its money and keep the milestone in step."""
    outstanding = money(Decimal(str(invoice.total_amount)) - received - credited)
    if outstanding <= 0:
        invoice.status = "Paid" if received > 0 else "Credited"
    elif received > 0:
        invoice.status = "Partially Paid"
    else:
        invoice.status = "Sent"

    milestone = db.query(SoftwareContractMilestone).filter(
        SoftwareContractMilestone.tenant_id == tenant_id,
        SoftwareContractMilestone.invoice_id == invoice.id,
    ).with_for_update().first()
    if milestone:
        if invoice.status in {"Paid", "Credited"}:
            milestone.status = "Paid"
        elif milestone.status == "Paid":
            milestone.status = "Invoiced"


def allocate_invoice_number(db: Session, tenant_id: uuid.UUID, year: int) -> str:
    return next_unused_number(
        db, tenant_id, "INV",
        lambda number: db.query(SoftwareInvoice.id).filter(
            SoftwareInvoice.tenant_id == tenant_id, SoftwareInvoice.invoice_number == number
        ).first() is not None,
        year,
    )


def invoice_payload(invoice: SoftwareInvoice) -> dict:
    paid = received_total(invoice)
    credited = credited_total(invoice)
    balance = outstanding_amount(invoice)
    today = date.today()
    is_overdue = (
        invoice.status in {"Sent", "Partially Paid"}
        and invoice.due_date is not None and invoice.due_date < today and balance > 0
    )
    return {
        "id": invoice.id, "tenant_id": invoice.tenant_id, "project_id": invoice.project_id,
        "software_contract_id": invoice.software_contract_id, "created_by": invoice.created_by,
        "invoice_number": invoice.invoice_number, "currency": invoice.currency,
        "issue_date": invoice.issue_date, "due_date": invoice.due_date,
        "billing_period_start": invoice.billing_period_start, "billing_period_end": invoice.billing_period_end,
        "amc_id": invoice.amc_id, "status": invoice.status,
        "supplier_gstin": invoice.supplier_gstin, "customer_gstin": invoice.customer_gstin,
        "place_of_supply": invoice.place_of_supply, "tax_regime": invoice.tax_regime,
        "cgst_amount": invoice.cgst_amount, "sgst_amount": invoice.sgst_amount, "igst_amount": invoice.igst_amount,
        "irn": invoice.irn, "ack_number": invoice.ack_number,
        "subtotal": invoice.subtotal, "tax_total": invoice.tax_total, "total_amount": invoice.total_amount,
        "amount_paid": paid, "credited_amount": credited, "balance_due": balance,
        "is_overdue": is_overdue, "days_overdue": (today - invoice.due_date).days if is_overdue else 0,
        "notes": invoice.notes, "sent_at": invoice.sent_at, "created_at": invoice.created_at,
        "updated_at": invoice.updated_at, "items": invoice.items, "payments": invoice.payments,
        "credit_notes": invoice.credit_notes,
    }


@router.post("/", response_model=SoftwareInvoiceResponse, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_permission("software_invoice.create"))])
def create_invoice(data: SoftwareInvoiceCreate, current_user: dict = Depends(require_active_user), db: Session = Depends(get_db)):
    tenant_id, user_id = get_context(current_user)
    project = db.query(SoftwareProject).filter(
        SoftwareProject.id == data.project_id, SoftwareProject.tenant_id == tenant_id
    ).first()
    contract = db.query(SoftwareContract).filter(
        SoftwareContract.id == data.software_contract_id, SoftwareContract.tenant_id == tenant_id
    ).first()
    if not project or not contract:
        raise HTTPException(status_code=404, detail="Project or contract not found for this tenant")
    if project.software_contract_id != contract.id:
        raise HTTPException(status_code=400, detail="The selected project is not linked to this contract")
    if contract.billing_type == "Monthly Retainer":
        raise HTTPException(
            status_code=400,
            detail="Monthly Retainer contracts must be invoiced via POST /api/v1/software-invoices/generate-from-time",
        )
    if contract.billing_type not in {"Fixed Price", "Time & Material"}:
        raise HTTPException(status_code=400, detail="Contract has an unsupported billing type")
    if contract.billing_type == "Fixed Price" and any(item.time_entry_id for item in data.items):
        raise HTTPException(status_code=400, detail="Fixed Price contracts must be invoiced through payment milestones")
    if contract.billing_type == "Time & Material" and any(not item.time_entry_id for item in data.items):
        raise HTTPException(status_code=400, detail="Time & Material invoices must contain approved time entries only")
    if contract.billing_type == "Time & Material" and contract.hourly_rate is None:
        raise HTTPException(status_code=400, detail="Time & Material contract is missing its hourly rate")
    effective_issue_date = data.issue_date or date.today()
    if data.due_date and data.due_date < effective_issue_date:
        raise HTTPException(status_code=400, detail="due_date cannot be before issue_date")
    if data.invoice_number and data.invoice_number.strip():
        invoice_number = data.invoice_number.strip()
        if db.query(SoftwareInvoice.id).filter(
            SoftwareInvoice.tenant_id == tenant_id, SoftwareInvoice.invoice_number == invoice_number
        ).first():
            raise HTTPException(status_code=409, detail="Invoice number already exists for this tenant")
    else:
        invoice_number = allocate_invoice_number(db, tenant_id, effective_issue_date.year)

    invoice = SoftwareInvoice(
        tenant_id=tenant_id, project_id=project.id, software_contract_id=contract.id,
        created_by=user_id, invoice_number=invoice_number, currency=contract.currency,
        issue_date=effective_issue_date, due_date=data.due_date, status="Draft", notes=data.notes,
        subtotal=Decimal("0.00"), tax_total=Decimal("0.00"), total_amount=Decimal("0.00"),
    )
    # Lock any referenced time entries in deterministic id order to prevent deadlocks.
    requested_te_ids = sorted({item.time_entry_id for item in data.items if item.time_entry_id is not None})
    locked_entries: dict[uuid.UUID, SoftwareTimeEntry] = {}
    if requested_te_ids:
        rows = (
            db.query(SoftwareTimeEntry)
            .filter(
                SoftwareTimeEntry.tenant_id == tenant_id,
                SoftwareTimeEntry.id.in_(requested_te_ids),
            )
            .order_by(SoftwareTimeEntry.id.asc())
            .with_for_update()
            .all()
        )
        locked_entries = {e.id: e for e in rows}

    seen_te_ids: set[uuid.UUID] = set()
    entries_to_mark_invoiced: list[SoftwareTimeEntry] = []
    subtotal_total = Decimal("0.00")
    tax_total = Decimal("0.00")
    for item_data in data.items:
        description = item_data.description.strip()
        quantity = Decimal(item_data.quantity).quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)
        unit_price = money(Decimal(item_data.unit_price))
        tax_percent = Decimal(item_data.tax_percent)
        time_entry_id = item_data.time_entry_id
        if time_entry_id:
            if time_entry_id in seen_te_ids:
                raise HTTPException(status_code=409, detail="Duplicate time entry in invoice items")
            seen_te_ids.add(time_entry_id)
            entry = locked_entries.get(time_entry_id)
            if not entry:
                raise HTTPException(status_code=404, detail="Time entry not found for this tenant")
            if not entry.is_billable:
                raise HTTPException(status_code=400, detail="Only billable time entries can be invoiced")
            if getattr(entry, "billing_status", "Unreviewed") == "Invoiced" or entry.invoice_id is not None:
                raise HTTPException(status_code=409, detail="This time entry has already been invoiced")
            if getattr(entry, "billing_status", "Unreviewed") != "Approved":
                raise HTTPException(status_code=400, detail="Time entry must be approved for billing first")
            if entry.duration_minutes is None or (entry.source == "timer" and entry.stopped_at is None):
                raise HTTPException(status_code=400, detail="Running or uncalculated time entries cannot be invoiced")
            if db.query(SoftwareInvoiceItem.id).filter(
                SoftwareInvoiceItem.time_entry_id == time_entry_id,
                SoftwareInvoiceItem.is_voided.is_(False),
            ).first():
                raise HTTPException(status_code=409, detail="This time entry has already been invoiced")
            activity = db.query(Activity).filter(
                Activity.id == entry.activity_id, Activity.tenant_id == tenant_id
            ).first()
            if not activity:
                raise HTTPException(status_code=404, detail="Task linked to time entry was not found")
            description = description or activity.title
            quantity = (Decimal(entry.duration_minutes) / Decimal(60)).quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)
            # Contract rate is authoritative for Time & Material billing.
            unit_price = money(Decimal(str(contract.hourly_rate)))
            entries_to_mark_invoiced.append(entry)
        gst_ctx = _resolve_gst_context(db, tenant_id, contract)
        line_subtotal = money(quantity * unit_price)
        eff_tax_pct = Decimal("0.00") if gst_ctx["is_zero_rated"] else tax_percent
        split = compute_gst_split(
            line_subtotal,
            eff_tax_pct,
            supplier_state_code=gst_ctx["supplier_state_code"],
            place_of_supply=gst_ctx["place_of_supply"],
            is_zero_rated=gst_ctx["is_zero_rated"],
        )
        line_tax = split["tax_total"]
        line_total = split["line_total"]
        invoice.items.append(SoftwareInvoiceItem(
            tenant_id=tenant_id, time_entry_id=time_entry_id, description=description,
            quantity=quantity, unit_price=unit_price, tax_percent=eff_tax_pct,
            sac_code=getattr(item_data, "sac_code", None) or gst_ctx["default_sac_code"],
            cgst_amount=split["cgst_amount"], sgst_amount=split["sgst_amount"], igst_amount=split["igst_amount"],
            line_subtotal=line_subtotal, line_tax=line_tax, line_total=line_total,
        ))
        subtotal_total += line_subtotal
        tax_total += line_tax

    gst_ctx_hdr = _resolve_gst_context(db, tenant_id, contract)
    invoice.subtotal = money(subtotal_total)
    invoice.tax_total = money(tax_total)
    invoice.total_amount = money(subtotal_total + tax_total)
    if gst_ctx_hdr["configured"] or gst_ctx_hdr["is_zero_rated"]:
        invoice.supplier_gstin = gst_ctx_hdr["supplier_gstin"]
        invoice.customer_gstin = gst_ctx_hdr["customer_gstin"]
        invoice.place_of_supply = gst_ctx_hdr["place_of_supply"]
        invoice.cgst_amount = money(sum((Decimal(str(it.cgst_amount or 0)) for it in invoice.items), Decimal("0.00")))
        invoice.sgst_amount = money(sum((Decimal(str(it.sgst_amount or 0)) for it in invoice.items), Decimal("0.00")))
        invoice.igst_amount = money(sum((Decimal(str(it.igst_amount or 0)) for it in invoice.items), Decimal("0.00")))
        if gst_ctx_hdr["is_zero_rated"]:
            invoice.tax_regime = "ZERO_RATED"
        elif gst_ctx_hdr["supplier_state_code"] and gst_ctx_hdr["place_of_supply"]:
            invoice.tax_regime = "CGST_SGST" if gst_ctx_hdr["supplier_state_code"] == gst_ctx_hdr["place_of_supply"] else "IGST"
        else:
            invoice.tax_regime = "NONE"
    if invoice.total_amount <= 0:
        raise HTTPException(status_code=400, detail="Invoice total must be greater than zero")
    db.add(invoice)
    try:
        db.flush()
        for entry in entries_to_mark_invoiced:
            entry.billing_status = "Invoiced"
            entry.invoice_id = invoice.id
        log_audit(db, tenant_id, user_id, "create", "software_invoice", invoice.id,
                  "Created draft software invoice", after_data={
                      "invoice_number": invoice.invoice_number, "project_id": project.id,
                      "software_contract_id": contract.id, "total_amount": invoice.total_amount,
                      "status": invoice.status,
                  })
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Invoice number or time entry has already been used") from exc
    except Exception:
        db.rollback()
        raise
    return invoice_payload(get_invoice(db, tenant_id, invoice.id))


@router.post(
    "/generate-from-time",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("software_invoice.create"))],
)
@limiter.limit("20/minute")
def generate_invoice_from_time(
    request: Request,
    response: Response,
    data: GenerateInvoiceFromTimeRequest,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    """Generate (or preview via dry_run=true) a T&M or Monthly Retainer invoice from approved billable time in a period."""
    tenant_id, user_id = get_context(current_user)

    project: SoftwareProject | None = None
    contract: SoftwareContract | None = None

    if data.project_id is not None:
        project = db.query(SoftwareProject).filter(
            SoftwareProject.id == data.project_id,
            SoftwareProject.tenant_id == tenant_id,
        ).first()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found for this tenant")
        contract_id = data.contract_id or project.software_contract_id
        if data.contract_id is not None and project.software_contract_id != data.contract_id:
            raise HTTPException(status_code=400, detail="The selected project is not linked to this contract")
        c_query = db.query(SoftwareContract).filter(
            SoftwareContract.id == contract_id,
            SoftwareContract.tenant_id == tenant_id,
        )
        if not data.dry_run:
            c_query = c_query.with_for_update()
        contract = c_query.first()
    else:
        c_query = db.query(SoftwareContract).filter(
            SoftwareContract.id == data.contract_id,
            SoftwareContract.tenant_id == tenant_id,
        )
        if not data.dry_run:
            c_query = c_query.with_for_update()
        contract = c_query.first()
        if contract:
            project = db.query(SoftwareProject).filter(
                SoftwareProject.software_contract_id == contract.id,
                SoftwareProject.tenant_id == tenant_id,
            ).order_by(SoftwareProject.created_at.asc()).first()

    if not contract or not project:
        raise HTTPException(status_code=404, detail="Linked project and contract not found for this tenant")

    if contract.billing_type == "Fixed Price":
        raise HTTPException(
            status_code=400,
            detail="Fixed Price contracts cannot be invoiced from time entries; invoice through payment milestones",
        )
    if contract.billing_type not in {"Time & Material", "Monthly Retainer"}:
        raise HTTPException(status_code=400, detail="Contract has an unsupported billing type")

    effective_issue_date = data.issue_date or date.today()
    if data.due_date and data.due_date < effective_issue_date:
        raise HTTPException(status_code=400, detail="due_date cannot be before issue_date")

    # Gather all Approved, billable, uninvoiced time entries for this project within [period_start, period_end]
    # Ordered by SoftwareTimeEntry.id ASC and locked with FOR UPDATE when committing to avoid deadlocks.
    task_ids = project_activity_ids(db, tenant_id, project.id)
    active_item_te_ids = db.query(SoftwareInvoiceItem.time_entry_id).filter(
        SoftwareInvoiceItem.tenant_id == tenant_id,
        SoftwareInvoiceItem.time_entry_id.is_not(None),
        SoftwareInvoiceItem.is_voided.is_(False),
    )
    project_task_ids = (
        db.query(SoftwareProjectTask.id)
        .filter(
            SoftwareProjectTask.tenant_id == tenant_id,
            SoftwareProjectTask.project_id == project.id,
        )
        .subquery()
    )
    te_query = (
        db.query(SoftwareTimeEntry)
        .filter(
            SoftwareTimeEntry.tenant_id == tenant_id,
            or_(
                SoftwareTimeEntry.activity_id.in_(db.query(task_ids.c.activity_id)),
                SoftwareTimeEntry.project_task_id.in_(db.query(project_task_ids.c.id)),
            ),
            SoftwareTimeEntry.is_billable.is_(True),
            SoftwareTimeEntry.billing_status == "Approved",
            SoftwareTimeEntry.invoice_id.is_(None),
            SoftwareTimeEntry.duration_minutes.is_not(None),
            SoftwareTimeEntry.duration_minutes > 0,
            SoftwareTimeEntry.work_date >= data.period_start,
            SoftwareTimeEntry.work_date <= data.period_end,
            ~((SoftwareTimeEntry.source == "timer") & (SoftwareTimeEntry.stopped_at.is_(None))),
            ~SoftwareTimeEntry.id.in_(active_item_te_ids),
        )
        .order_by(SoftwareTimeEntry.id.asc())
    )
    if not data.dry_run:
        te_query = te_query.with_for_update()
    entries = te_query.all()

    tax_percent = Decimal(str(data.tax_percent))
    planned_lines: list[dict] = []
    ledger_summary: dict | None = None

    if contract.billing_type == "Time & Material":
        if contract.hourly_rate is None:
            raise HTTPException(status_code=400, detail="Time & Material contract is missing its hourly rate")
        if not entries:
            raise HTTPException(status_code=400, detail="No approved, uninvoiced billable time entries found in this period")
        act_ids = list({e.activity_id for e in entries if e.activity_id is not None})
        act_titles = (
            {
                a.id: a.title
                for a in db.query(Activity).filter(Activity.tenant_id == tenant_id, Activity.id.in_(act_ids)).all()
            }
            if act_ids
            else {}
        )
        pt_ids = list({e.project_task_id for e in entries if e.project_task_id is not None})
        pt_titles = (
            {
                pt.id: pt.title
                for pt in db.query(SoftwareProjectTask)
                .filter(SoftwareProjectTask.tenant_id == tenant_id, SoftwareProjectTask.id.in_(pt_ids))
                .all()
            }
            if pt_ids
            else {}
        )
        unit_price = money(Decimal(str(contract.hourly_rate)))
        for entry in entries:
            qty = (Decimal(entry.duration_minutes) / Decimal(60)).quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)
            line_sub = money(qty * unit_price)
            line_tax = money(line_sub * tax_percent / Decimal(100))
            line_tot = money(line_sub + line_tax)
            planned_lines.append({
                "time_entry_id": entry.id,
                "description": f"{pt_titles.get(entry.project_task_id) or act_titles.get(entry.activity_id, 'Task')} ({entry.work_date.isoformat()})",
                "quantity": qty,
                "unit_price": unit_price,
                "tax_percent": tax_percent,
                "line_subtotal": line_sub,
                "line_tax": line_tax,
                "line_total": line_tot,
            })
    else:
        # Monthly Retainer
        if contract.retainer_amount is None or Decimal(str(contract.retainer_amount)) <= 0:
            raise HTTPException(status_code=400, detail="Monthly Retainer contract is missing a positive retainer_amount")
        if not contract.billing_cycle:
            raise HTTPException(status_code=400, detail="Monthly Retainer contract is missing billing_cycle")

        overlapping = (
            db.query(SoftwareRetainerPeriodLedger)
            .filter(
                SoftwareRetainerPeriodLedger.tenant_id == tenant_id,
                SoftwareRetainerPeriodLedger.contract_id == contract.id,
                SoftwareRetainerPeriodLedger.period_start <= data.period_end,
                SoftwareRetainerPeriodLedger.period_end >= data.period_start,
            )
            .first()
        )
        if overlapping:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"A retainer invoice already exists for an overlapping period "
                    f"({overlapping.period_start.isoformat()} to {overlapping.period_end.isoformat()})"
                ),
            )

        total_minutes = sum(int(e.duration_minutes or 0) for e in entries)
        used_hours = (Decimal(total_minutes) / Decimal(60)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        included_hours = Decimal(str(contract.included_hours or 0)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        policy = contract.unused_hours_policy or "Expire"

        carried_in_hours = Decimal("0.00")
        if policy == "Carry Forward":
            prev_ledger = (
                db.query(SoftwareRetainerPeriodLedger)
                .filter(
                    SoftwareRetainerPeriodLedger.tenant_id == tenant_id,
                    SoftwareRetainerPeriodLedger.contract_id == contract.id,
                    SoftwareRetainerPeriodLedger.period_end < data.period_start,
                )
                .order_by(SoftwareRetainerPeriodLedger.period_end.desc())
                .first()
            )
            if prev_ledger:
                carried_in_hours = Decimal(str(prev_ledger.carried_out_hours or 0)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

        available_hours = (included_hours + carried_in_hours).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        overage_hours = max(Decimal("0.00"), (used_hours - available_hours).quantize(TWO_PLACES, rounding=ROUND_HALF_UP))
        carried_out_hours = (
            max(Decimal("0.00"), (available_hours - used_hours).quantize(TWO_PLACES, rounding=ROUND_HALF_UP))
            if policy == "Carry Forward"
            else Decimal("0.00")
        )

        # Line 1: fixed-fee retainer
        ret_price = money(Decimal(str(contract.retainer_amount)))
        ret_tax = money(ret_price * tax_percent / Decimal(100))
        planned_lines.append({
            "time_entry_id": None,
            "description": f"{contract.billing_cycle} Retainer ({data.period_start.isoformat()} to {data.period_end.isoformat()})",
            "quantity": Decimal("1.0000"),
            "unit_price": ret_price,
            "tax_percent": tax_percent,
            "line_subtotal": ret_price,
            "line_tax": ret_tax,
            "line_total": money(ret_price + ret_tax),
        })

        # Line 2: optional overage line
        if overage_hours > Decimal("0.00") and contract.overage_hourly_rate is not None:
            over_rate = money(Decimal(str(contract.overage_hourly_rate)))
            over_qty = overage_hours.quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)
            over_sub = money(over_qty * over_rate)
            over_tax = money(over_sub * tax_percent / Decimal(100))
            planned_lines.append({
                "time_entry_id": None,
                "description": (
                    f"Retainer Overage ({overage_hours} hrs beyond {available_hours} available hrs, "
                    f"{data.period_start.isoformat()} to {data.period_end.isoformat()})"
                ),
                "quantity": over_qty,
                "unit_price": over_rate,
                "tax_percent": tax_percent,
                "line_subtotal": over_sub,
                "line_tax": over_tax,
                "line_total": money(over_sub + over_tax),
            })

        ledger_summary = {
            "period_start": data.period_start.isoformat(),
            "period_end": data.period_end.isoformat(),
            "unused_hours_policy": policy,
            "included_hours": str(included_hours),
            "carried_in_hours": str(carried_in_hours),
            "available_hours": str(available_hours),
            "used_hours": str(used_hours),
            "overage_hours": str(overage_hours),
            "carried_out_hours": str(carried_out_hours),
        }

    subtotal_total = money(sum((ln["line_subtotal"] for ln in planned_lines), Decimal("0.00")))
    tax_total = money(sum((ln["line_tax"] for ln in planned_lines), Decimal("0.00")))
    grand_total = money(subtotal_total + tax_total)

    if data.dry_run:
        response.status_code = status.HTTP_200_OK
        return {
            "dry_run": True,
            "project_id": str(project.id),
            "software_contract_id": str(contract.id),
            "billing_type": contract.billing_type,
            "currency": contract.currency,
            "period_start": data.period_start.isoformat(),
            "period_end": data.period_end.isoformat(),
            "subtotal": str(subtotal_total),
            "tax_total": str(tax_total),
            "total_amount": str(grand_total),
            "time_entry_count": len(entries),
            "time_entry_ids": [str(e.id) for e in entries],
            "items": [
                {
                    "time_entry_id": str(ln["time_entry_id"]) if ln["time_entry_id"] else None,
                    "description": ln["description"],
                    "quantity": str(ln["quantity"]),
                    "unit_price": str(ln["unit_price"]),
                    "tax_percent": str(ln["tax_percent"]),
                    "line_subtotal": str(ln["line_subtotal"]),
                    "line_tax": str(ln["line_tax"]),
                    "line_total": str(ln["line_total"]),
                }
                for ln in planned_lines
            ],
            "retainer_ledger": ledger_summary,
        }

    invoice_number = allocate_invoice_number(db, tenant_id, effective_issue_date.year)
    gst_ctx = _resolve_gst_context(db, tenant_id, contract)
    gen_items = []
    gen_sub = Decimal("0.00")
    gen_tax = Decimal("0.00")
    gen_cgst = Decimal("0.00")
    gen_sgst = Decimal("0.00")
    gen_igst = Decimal("0.00")
    gen_regime = None
    for ln in planned_lines:
        eff_pct = Decimal("0.00") if gst_ctx["is_zero_rated"] else ln["tax_percent"]
        sp = compute_gst_split(
            ln["line_subtotal"],
            eff_pct,
            supplier_state_code=gst_ctx["supplier_state_code"],
            place_of_supply=gst_ctx["place_of_supply"],
            is_zero_rated=gst_ctx["is_zero_rated"],
        )
        gen_regime = sp["tax_regime"]
        gen_sub += ln["line_subtotal"]
        gen_tax += sp["tax_total"]
        gen_cgst += sp["cgst_amount"]
        gen_sgst += sp["sgst_amount"]
        gen_igst += sp["igst_amount"]
        gen_items.append(
            SoftwareInvoiceItem(
                tenant_id=tenant_id,
                time_entry_id=ln["time_entry_id"],
                description=ln["description"],
                quantity=ln["quantity"],
                unit_price=ln["unit_price"],
                tax_percent=eff_pct,
                sac_code=gst_ctx["default_sac_code"],
                cgst_amount=sp["cgst_amount"],
                sgst_amount=sp["sgst_amount"],
                igst_amount=sp["igst_amount"],
                line_subtotal=ln["line_subtotal"],
                line_tax=sp["tax_total"],
                line_total=sp["line_total"],
            )
        )
    subtotal_total = money(gen_sub)
    tax_total = money(gen_tax)
    grand_total = money(subtotal_total + tax_total)

    invoice = SoftwareInvoice(
        tenant_id=tenant_id,
        project_id=project.id,
        software_contract_id=contract.id,
        created_by=user_id,
        invoice_number=invoice_number,
        currency=contract.currency,
        issue_date=effective_issue_date,
        due_date=data.due_date,
        billing_period_start=data.period_start,
        billing_period_end=data.period_end,
        status="Draft",
        notes=data.notes or f"Generated from time ({data.period_start.isoformat()} to {data.period_end.isoformat()})",
        subtotal=subtotal_total,
        tax_total=tax_total,
        total_amount=grand_total,
        supplier_gstin=gst_ctx["supplier_gstin"] if (gst_ctx["configured"] or gst_ctx["is_zero_rated"]) else None,
        customer_gstin=gst_ctx["customer_gstin"] if (gst_ctx["configured"] or gst_ctx["is_zero_rated"]) else None,
        place_of_supply=gst_ctx["place_of_supply"] if (gst_ctx["configured"] or gst_ctx["is_zero_rated"]) else None,
        tax_regime=gen_regime if (gst_ctx["configured"] or gst_ctx["is_zero_rated"]) else None,
        cgst_amount=money(gen_cgst) if (gst_ctx["configured"] or gst_ctx["is_zero_rated"]) else None,
        sgst_amount=money(gen_sgst) if (gst_ctx["configured"] or gst_ctx["is_zero_rated"]) else None,
        igst_amount=money(gen_igst) if (gst_ctx["configured"] or gst_ctx["is_zero_rated"]) else None,
    )
    for it in gen_items:
        invoice.items.append(it)
    db.add(invoice)
    try:
        db.flush()
        for entry in entries:
            entry.billing_status = "Invoiced"
            entry.invoice_id = invoice.id
        if ledger_summary is not None:
            db.add(
                SoftwareRetainerPeriodLedger(
                    tenant_id=tenant_id,
                    contract_id=contract.id,
                    invoice_id=invoice.id,
                    period_start=data.period_start,
                    period_end=data.period_end,
                    included_hours=Decimal(ledger_summary["included_hours"]),
                    carried_in_hours=Decimal(ledger_summary["carried_in_hours"]),
                    used_hours=Decimal(ledger_summary["used_hours"]),
                    overage_hours=Decimal(ledger_summary["overage_hours"]),
                    carried_out_hours=Decimal(ledger_summary["carried_out_hours"]),
                )
            )
            db.flush()
        log_audit(
            db, tenant_id, user_id, "generate_from_time", "software_invoice", invoice.id,
            f"Generated {contract.billing_type} invoice {invoice.invoice_number} for {data.period_start} to {data.period_end}",
            after_data={
                "invoice_number": invoice.invoice_number,
                "billing_type": contract.billing_type,
                "time_entry_count": len(entries),
                "total_amount": str(grand_total),
                "retainer_ledger": ledger_summary,
            },
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="One or more time entries or this retainer period have already been invoiced",
        ) from exc
    except Exception:
        db.rollback()
        raise

    result = invoice_payload(get_invoice(db, tenant_id, invoice.id))
    result["retainer_ledger"] = ledger_summary
    result["time_entry_ids"] = [str(e.id) for e in entries]
    return result


@router.get("/", response_model=list[SoftwareInvoiceResponse], dependencies=[Depends(require_permission("software_invoice.view"))])
def list_invoices(status_filter: str | None = Query(default=None, alias="status"), project_id: uuid.UUID | None = None,
                  overdue: bool | None = None,
                  current_user: dict = Depends(require_active_user), db: Session = Depends(get_db)):
    tenant_id, _ = get_context(current_user)
    query = invoice_query(db, tenant_id)
    if status_filter:
        query = query.filter(SoftwareInvoice.status == status_filter)
    if project_id:
        query = query.filter(SoftwareInvoice.project_id == project_id)
    if overdue:
        query = query.filter(
            SoftwareInvoice.status.in_(("Sent", "Partially Paid")),
            SoftwareInvoice.due_date.is_not(None), SoftwareInvoice.due_date < date.today(),
        )
        invoices = query.order_by(SoftwareInvoice.due_date.asc()).all()
    else:
        invoices = query.order_by(SoftwareInvoice.created_at.desc()).all()
    return [invoice_payload(invoice) for invoice in invoices]


@router.get("/summary", dependencies=[Depends(require_permission("software_invoice.view"))])
def billing_summary(project_id: uuid.UUID | None = None,
                    current_user: dict = Depends(require_active_user), db: Session = Depends(get_db)):
    """Billing totals per currency (optionally for one project)."""
    tenant_id, _ = get_context(current_user)
    query = invoice_query(db, tenant_id).filter(
        SoftwareInvoice.status.in_(("Sent", "Partially Paid", "Paid", "Credited"))
    )
    if project_id:
        query = query.filter(SoftwareInvoice.project_id == project_id)
    totals: dict[str, dict] = {}
    for invoice in query.all():
        row = totals.setdefault(invoice.currency, {
            "currency": invoice.currency, "invoiced": Decimal("0.00"), "received": Decimal("0.00"),
            "credited": Decimal("0.00"), "outstanding": Decimal("0.00"),
            "overdue_amount": Decimal("0.00"), "overdue_invoice_count": 0,
        })
        payload = invoice_payload(invoice)
        row["invoiced"] += Decimal(str(invoice.total_amount))
        row["received"] += payload["amount_paid"]
        row["credited"] += payload["credited_amount"]
        row["outstanding"] += payload["balance_due"]
        if payload["is_overdue"]:
            row["overdue_amount"] += payload["balance_due"]
            row["overdue_invoice_count"] += 1
    return {"items": [{k: (str(v) if isinstance(v, Decimal) else v) for k, v in row.items()} for row in totals.values()]}


@router.get("/payments/pending-verification", dependencies=[Depends(require_permission("software_invoice.view"))])
def list_pending_payment_verifications(
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, _ = get_context(current_user)
    rows = (
        db.query(SoftwareInvoicePayment, SoftwareInvoice)
        .join(SoftwareInvoice, SoftwareInvoice.id == SoftwareInvoicePayment.invoice_id)
        .filter(
            SoftwareInvoicePayment.tenant_id == tenant_id,
            SoftwareInvoice.tenant_id == tenant_id,
            SoftwareInvoicePayment.status == "Under Verification",
        )
        .order_by(SoftwareInvoicePayment.created_at.asc())
        .all()
    )
    return [
        {
            "payment_id": str(p.id),
            "invoice_id": str(inv.id),
            "invoice_number": inv.invoice_number,
            "project_id": str(inv.project_id),
            "currency": inv.currency,
            "invoice_total": float(inv.total_amount),
            "amount": float(p.amount),
            "payment_method": p.payment_method,
            "transaction_reference": p.transaction_reference,
            "payment_date": p.payment_date,
            "proof_document_url": p.proof_document_url,
            "notes": p.notes,
            "submitted_by_portal_user_id": str(p.submitted_by_portal_user_id) if p.submitted_by_portal_user_id else None,
            "status": p.status,
            "created_at": p.created_at,
        }
        for p, inv in rows
    ]


@router.get("/{invoice_id}", response_model=SoftwareInvoiceResponse, dependencies=[Depends(require_permission("software_invoice.view"))])
def read_invoice(invoice_id: uuid.UUID, current_user: dict = Depends(require_active_user), db: Session = Depends(get_db)):
    tenant_id, _ = get_context(current_user)
    return invoice_payload(get_invoice(db, tenant_id, invoice_id))


@router.patch("/{invoice_id}/status", response_model=SoftwareInvoiceResponse)
def update_invoice_status(request: Request, invoice_id: uuid.UUID, data: SoftwareInvoiceStatusUpdate,
                          current_user: dict = Depends(require_active_user), db: Session = Depends(get_db)):
    # Sending and voiding are separate permissions, so check the one that applies.
    require_permission(
        "software_invoice.cancel" if data.status == "Void" else "software_invoice.send"
    )(request=request, current_user=current_user, db=db)
    tenant_id, user_id = get_context(current_user)
    invoice = get_invoice(db, tenant_id, invoice_id, lock=True)
    old_status = invoice.status
    if old_status == data.status:
        return invoice_payload(invoice)
    if old_status == "Draft" and data.status in {"Sent", "Void"}:
        pass
    elif old_status == "Sent" and data.status == "Void" and received_total(invoice) <= 0 and not invoice.credit_notes:
        pass
    else:
        raise HTTPException(status_code=400, detail=f"Cannot change invoice status from '{old_status}' to '{data.status}'")
    invoice.status = data.status
    if data.status == "Sent":
        invoice.sent_at = utcnow_naive()
    if data.status == "Void":
        linked_milestone = db.query(SoftwareContractMilestone).filter(
            SoftwareContractMilestone.tenant_id == tenant_id,
            SoftwareContractMilestone.invoice_id == invoice.id,
        ).with_for_update().first()
        if linked_milestone:
            linked_milestone.invoice_id = None
            linked_milestone.status = "Ready"
        # Release active invoice items, linked time entries, and any retainer period ledger row
        item_te_ids = set()
        for item in invoice.items:
            item.is_voided = True
            if item.time_entry_id is not None:
                item_te_ids.add(item.time_entry_id)
        te_filter = (
            (SoftwareTimeEntry.invoice_id == invoice.id)
            | (SoftwareTimeEntry.id.in_(list(item_te_ids)))
            if item_te_ids
            else (SoftwareTimeEntry.invoice_id == invoice.id)
        )
        linked_entries = (
            db.query(SoftwareTimeEntry)
            .filter(SoftwareTimeEntry.tenant_id == tenant_id, te_filter)
            .order_by(SoftwareTimeEntry.id.asc())
            .with_for_update()
            .all()
        )
        for entry in linked_entries:
            entry.billing_status = "Approved"
            entry.invoice_id = None
        db.query(SoftwareRetainerPeriodLedger).filter(
            SoftwareRetainerPeriodLedger.tenant_id == tenant_id,
            SoftwareRetainerPeriodLedger.invoice_id == invoice.id,
        ).delete(synchronize_session=False)
    if data.status == "Sent" and old_status != "Sent":
        from app.services.software_notifications import notify_software_customer
        acct_id, cont_id = _resolve_invoice_party_ids(db, tenant_id, invoice)
        notify_software_customer(
            db, tenant_id=tenant_id, account_id=acct_id, contact_id=cont_id,
            title=f"Invoice {invoice.invoice_number} Sent",
            message=f"Invoice {invoice.invoice_number} for {invoice.currency} {invoice.total_amount} is due on {invoice.due_date}.",
            event_type="software_invoice_sent", related_module="software_invoices", related_record_id=invoice.id,
        )
        from app.services.webhook_service import enqueue_webhook_event
        enqueue_webhook_event(db, tenant_id, "invoice.sent", {"invoice_id": str(invoice.id), "invoice_number": invoice.invoice_number, "total_amount": str(invoice.total_amount), "currency": invoice.currency})
    log_audit(db, tenant_id, user_id, "status_change", "software_invoice", invoice.id,
              f"Invoice status changed from {old_status} to {data.status}",
              before_data={"status": old_status}, after_data={"status": data.status})
    db.commit()
    return invoice_payload(get_invoice(db, tenant_id, invoice.id))


@router.post("/{invoice_id}/payments", response_model=SoftwareInvoiceResponse, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_permission("software_invoice.payment.create"))])
def record_invoice_payment(invoice_id: uuid.UUID, data: SoftwareInvoicePaymentCreate,
                           current_user: dict = Depends(require_active_user), db: Session = Depends(get_db)):
    tenant_id, user_id = get_context(current_user)
    invoice = get_invoice(db, tenant_id, invoice_id, lock=True)
    if invoice.status not in {"Sent", "Partially Paid"}:
        raise HTTPException(status_code=400, detail="Payments can only be recorded for Sent or Partially Paid invoices")

    payment_method = data.payment_method.strip()
    if not payment_method:
        raise HTTPException(status_code=422, detail="payment_method cannot be blank")
    transaction_reference = (data.transaction_reference or "").strip() or None

    payment_date = data.payment_date or date.today()
    if payment_date > date.today():
        raise HTTPException(status_code=400, detail="Payment date cannot be in the future")
    if payment_date < invoice.issue_date:
        raise HTTPException(status_code=400, detail="Payment date cannot be before the invoice issue date")

    paid_before = received_total(invoice)
    credited = credited_total(invoice)
    balance = money(Decimal(str(invoice.total_amount)) - paid_before - credited)
    amount = money(Decimal(data.amount))
    if amount > balance:
        raise HTTPException(status_code=400, detail=f"Payment exceeds outstanding balance of {balance}")

    if transaction_reference:
        duplicate_reference = db.query(SoftwareInvoicePayment.id).filter(
            SoftwareInvoicePayment.tenant_id == tenant_id,
            SoftwareInvoicePayment.status.in_(("Under Verification", "Received")),
            func.lower(func.btrim(SoftwareInvoicePayment.payment_method)) == payment_method.lower(),
            func.lower(func.btrim(SoftwareInvoicePayment.transaction_reference)) == transaction_reference.lower(),
        ).first()
        if duplicate_reference:
            raise HTTPException(
                status_code=409,
                detail="This payment method and transaction reference has already been recorded",
            )

    payment = SoftwareInvoicePayment(
        tenant_id=tenant_id, invoice_id=invoice.id, created_by=user_id, amount=amount,
        payment_method=payment_method, transaction_reference=transaction_reference,
        payment_date=payment_date, notes=data.notes, status="Received",
    )
    db.add(payment)
    old_status = invoice.status
    apply_settlement(db, tenant_id, invoice, paid_before + amount, credited)
    log_audit(db, tenant_id, user_id, "payment_recorded", "software_invoice", invoice.id,
              "Recorded invoice payment", before_data={"amount_paid": paid_before, "status": old_status},
              after_data={"payment_amount": amount, "amount_paid": paid_before + amount, "status": invoice.status,
                          "payment_method": payment_method, "transaction_reference": transaction_reference})
    # Fixed Price retains the agreed-deal-amount payment rule. Hourly (T&M)
    # Deals use project completion + all billable time invoiced + invoices settled.
    contract = db.query(SoftwareContract).filter(
        SoftwareContract.id == invoice.software_contract_id,
        SoftwareContract.tenant_id == tenant_id,
    ).first()
    if contract and contract.billing_type == "Time & Material":
        maybe_mark_hourly_deal_won(db, tenant_id, invoice.project_id)
    elif contract and contract.billing_type == "Fixed Price" and invoice.status == "Paid" and contract.deal_id:
        deal = db.query(Deal).filter(
            Deal.id == contract.deal_id, Deal.tenant_id == tenant_id
        ).with_for_update().first()
        if deal and deal.amount is not None:
            deal_invoice_ids = db.query(SoftwareInvoice.id).join(
                SoftwareContract, SoftwareContract.id == SoftwareInvoice.software_contract_id
            ).filter(
                SoftwareInvoice.tenant_id == tenant_id,
                SoftwareContract.tenant_id == tenant_id,
                SoftwareContract.deal_id == deal.id,
            ).subquery()
            deal_paid = db.query(func.coalesce(func.sum(SoftwareInvoicePayment.amount), 0)).filter(
                SoftwareInvoicePayment.tenant_id == tenant_id,
                SoftwareInvoicePayment.invoice_id.in_(db.query(deal_invoice_ids.c.id)),
                SoftwareInvoicePayment.status == "Received",
            ).scalar() or Decimal("0.00")
            if money(Decimal(str(deal_paid))) >= money(Decimal(str(deal.amount))):
                deal.stage = "Won"
                deal.updated_at = utcnow_naive()

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # The unique database index is the final guard against concurrent
        # requests that both pass the application-level duplicate check.
        constraint_name = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint_name == "uq_software_invoice_payments_tenant_method_reference":
            raise HTTPException(
                status_code=409,
                detail="This payment method and transaction reference has already been recorded",
            ) from exc
        raise
    except Exception:
        db.rollback()
        raise
    from app.services.software_notifications import notify_software_customer
    acct_id, cont_id = _resolve_invoice_party_ids(db, tenant_id, invoice)
    notify_software_customer(
        db, tenant_id=tenant_id, account_id=acct_id, contact_id=cont_id,
        title=f"Payment Received for {invoice.invoice_number}",
        message=f"We recorded a payment of {invoice.currency} {data.amount} for invoice {invoice.invoice_number}.",
        event_type="software_payment_received", related_module="software_invoices", related_record_id=invoice.id,
    )
    if invoice.status == "Paid":
        from app.services.webhook_service import enqueue_webhook_event
        enqueue_webhook_event(db, tenant_id, "invoice.paid", {"invoice_id": str(invoice.id), "invoice_number": invoice.invoice_number, "total_amount": str(invoice.total_amount), "currency": invoice.currency})
    db.commit()
    return invoice_payload(get_invoice(db, tenant_id, invoice.id))


@router.post("/{invoice_id}/payments/{payment_id}/verify", response_model=SoftwareInvoiceResponse,
             dependencies=[Depends(require_permission("software_invoice.payment.create"))])
def verify_portal_invoice_payment(
    invoice_id: uuid.UUID,
    payment_id: uuid.UUID,
    data: SoftwareInvoicePaymentVerify,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = get_context(current_user)
    invoice = get_invoice(db, tenant_id, invoice_id, lock=True)
    payment = (
        db.query(SoftwareInvoicePayment)
        .filter(
            SoftwareInvoicePayment.id == payment_id,
            SoftwareInvoicePayment.invoice_id == invoice.id,
            SoftwareInvoicePayment.tenant_id == tenant_id,
        )
        .with_for_update()
        .first()
    )
    if not payment:
        raise HTTPException(status_code=404, detail="Invoice payment not found")
    if payment.status != "Under Verification":
        raise HTTPException(status_code=409, detail=f"Payment is already '{payment.status}' and cannot be verified again.")

    if data.decision == "Reject":
        reason = (data.rejection_reason or "").strip()
        if len(reason) < 3:
            raise HTTPException(status_code=422, detail="rejection_reason (min 3 chars) is required when rejecting a payment.")
        payment.status = "Rejected"
        payment.verified_by = user_id
        payment.verified_at = utcnow_naive()
        payment.rejection_reason = reason
        if data.notes:
            payment.notes = f"{payment.notes}\n[Staff Rejection]: {data.notes}" if payment.notes else data.notes
        log_audit(
            db, tenant_id, user_id, "payment_rejected", "software_invoice", invoice.id,
            f"Rejected customer payment {payment.id}",
            after_data={"payment_id": str(payment.id), "amount": payment.amount, "reason": reason},
        )
        from app.services.software_notifications import notify_software_customer
        acct_id, cont_id = _resolve_invoice_party_ids(db, tenant_id, invoice)
        notify_software_customer(
            db, tenant_id=tenant_id, account_id=acct_id, contact_id=cont_id,
            title=f"Payment Rejected for {invoice.invoice_number}",
            message=f"Your submitted payment of {invoice.currency} {payment.amount} for {invoice.invoice_number} was rejected: {reason}",
            event_type="software_payment_rejected", related_module="software_invoices", related_record_id=invoice.id,
        )
        db.commit()
        return invoice_payload(get_invoice(db, tenant_id, invoice.id))

    # Approve path
    if invoice.status not in {"Sent", "Partially Paid"}:
        raise HTTPException(status_code=400, detail="Payments can only be approved for Sent or Partially Paid invoices")
    paid_before = received_total(invoice)
    credited = credited_total(invoice)
    balance = money(Decimal(str(invoice.total_amount)) - paid_before - credited)
    amount = money(Decimal(str(payment.amount)))
    if amount > balance:
        raise HTTPException(status_code=400, detail=f"Payment exceeds outstanding balance of {balance}")

    payment.status = "Received"
    payment.verified_by = user_id
    payment.verified_at = utcnow_naive()
    if data.notes:
        payment.notes = f"{payment.notes}\n[Staff Verified]: {data.notes}" if payment.notes else data.notes

    old_status = invoice.status
    apply_settlement(db, tenant_id, invoice, paid_before + amount, credited)
    log_audit(
        db, tenant_id, user_id, "payment_verified", "software_invoice", invoice.id,
        f"Verified customer payment {payment.id}",
        before_data={"amount_paid": paid_before, "status": old_status},
        after_data={"payment_id": str(payment.id), "payment_amount": amount, "amount_paid": paid_before + amount, "status": invoice.status},
    )

    contract = db.query(SoftwareContract).filter(
        SoftwareContract.id == invoice.software_contract_id,
        SoftwareContract.tenant_id == tenant_id,
    ).first()
    if contract and contract.billing_type == "Time & Material":
        maybe_mark_hourly_deal_won(db, tenant_id, invoice.project_id)
    elif contract and contract.billing_type == "Fixed Price" and invoice.status == "Paid" and contract.deal_id:
        deal = db.query(Deal).filter(
            Deal.id == contract.deal_id, Deal.tenant_id == tenant_id
        ).with_for_update().first()
        if deal and deal.amount is not None:
            deal_invoice_ids = db.query(SoftwareInvoice.id).join(
                SoftwareContract, SoftwareContract.id == SoftwareInvoice.software_contract_id
            ).filter(
                SoftwareInvoice.tenant_id == tenant_id,
                SoftwareContract.tenant_id == tenant_id,
                SoftwareContract.deal_id == deal.id,
            ).subquery()
            deal_paid = db.query(func.coalesce(func.sum(SoftwareInvoicePayment.amount), 0)).filter(
                SoftwareInvoicePayment.tenant_id == tenant_id,
                SoftwareInvoicePayment.invoice_id.in_(db.query(deal_invoice_ids.c.id)),
                SoftwareInvoicePayment.status == "Received",
            ).scalar() or Decimal("0.00")
            if money(Decimal(str(deal_paid))) >= money(Decimal(str(deal.amount))):
                deal.stage = "Won"
                deal.updated_at = utcnow_naive()

    from app.services.software_notifications import notify_software_customer
    acct_id, cont_id = _resolve_invoice_party_ids(db, tenant_id, invoice)
    notify_software_customer(
        db, tenant_id=tenant_id, account_id=acct_id, contact_id=cont_id,
        title=f"Payment Verified for {invoice.invoice_number}",
        message=f"Your payment of {invoice.currency} {amount} for invoice {invoice.invoice_number} has been verified.",
        event_type="software_payment_received", related_module="software_invoices", related_record_id=invoice.id,
    )
    if invoice.status == "Paid":
        from app.services.webhook_service import enqueue_webhook_event
        enqueue_webhook_event(db, tenant_id, "invoice.paid", {"invoice_id": str(invoice.id), "invoice_number": invoice.invoice_number, "total_amount": str(invoice.total_amount), "currency": invoice.currency})
    db.commit()
    return invoice_payload(get_invoice(db, tenant_id, invoice.id))


@router.post("/{invoice_id}/payments/{payment_id}/reverse", response_model=SoftwareInvoiceResponse,
             dependencies=[Depends(require_permission("software_invoice.payment.reverse"))])
def reverse_invoice_payment(invoice_id: uuid.UUID, payment_id: uuid.UUID, data: SoftwareInvoicePaymentReverse,
                            current_user: dict = Depends(require_active_user), db: Session = Depends(get_db)):
    """Reverse a payment (bounced cheque, wrong entry). The record is kept for audit."""
    tenant_id, user_id = get_context(current_user)
    invoice = get_invoice(db, tenant_id, invoice_id, lock=True)
    if invoice.status in {"Draft", "Void"}:
        raise HTTPException(status_code=400, detail=f"Payments cannot be reversed on a {invoice.status} invoice")
    payment = next((p for p in invoice.payments if p.id == payment_id), None)
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found for this invoice")
    if payment.status != "Received":
        raise HTTPException(status_code=409, detail="This payment has already been reversed")

    received_before = received_total(invoice)
    credited = credited_total(invoice)
    old_status = invoice.status
    payment.status = "Reversed"
    payment.reversed_at = utcnow_naive()
    payment.reversed_by = user_id
    payment.reversal_reason = data.reason.strip()
    apply_settlement(db, tenant_id, invoice, received_before - money(Decimal(str(payment.amount))), credited)
    log_audit(db, tenant_id, user_id, "payment_reversed", "software_invoice", invoice.id,
              f"Reversed payment: {data.reason.strip()}",
              before_data={"amount_paid": received_before, "status": old_status},
              after_data={"payment_id": str(payment.id), "reversed_amount": payment.amount,
                          "amount_paid": received_before - money(Decimal(str(payment.amount))),
                          "status": invoice.status})
    from app.services.software_notifications import notify_software_customer
    acct_id, cont_id = _resolve_invoice_party_ids(db, tenant_id, invoice)
    notify_software_customer(
        db, tenant_id=tenant_id, account_id=acct_id, contact_id=cont_id,
        title=f"Payment Reversed on {invoice.invoice_number}",
        message=f"A payment of {invoice.currency} {payment.amount} on invoice {invoice.invoice_number} was reversed ({data.reason.strip()}).",
        event_type="software_payment_reversed", related_module="software_invoices", related_record_id=invoice.id,
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return invoice_payload(get_invoice(db, tenant_id, invoice.id))


@router.post("/{invoice_id}/credit-notes", response_model=SoftwareInvoiceResponse, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_permission("software_invoice.credit_note.create"))])
def create_invoice_credit_note(invoice_id: uuid.UUID, data: SoftwareCreditNoteCreate,
                               current_user: dict = Depends(require_active_user), db: Session = Depends(get_db)):
    tenant_id, user_id = get_context(current_user)
    invoice = get_invoice(db, tenant_id, invoice_id, lock=True)
    if invoice.status not in {"Sent", "Partially Paid"}:
        raise HTTPException(status_code=400, detail="Credit notes can only be issued for Sent or Partially Paid invoices")
    received = received_total(invoice)
    credited_before = credited_total(invoice)
    balance = money(Decimal(str(invoice.total_amount)) - received - credited_before)
    amount = money(Decimal(data.amount))
    if amount > balance:
        raise HTTPException(status_code=400, detail=f"Credit exceeds outstanding balance of {balance}")

    number = next_unused_number(
        db, tenant_id, "CN",
        lambda candidate: db.query(SoftwareCreditNote.id).filter(
            SoftwareCreditNote.tenant_id == tenant_id, SoftwareCreditNote.credit_note_number == candidate
        ).first() is not None,
    )
    cn_split = split_credit_note_tax(
        amount,
        invoice.tax_regime,
        Decimal(str(invoice.subtotal or 0)),
        Decimal(str(invoice.tax_total or 0)),
    )
    note = SoftwareCreditNote(
        tenant_id=tenant_id, invoice_id=invoice.id, created_by=user_id, credit_note_number=number,
        issue_date=date.today(), amount=amount, reason=data.reason.strip(),
        tax_regime=cn_split["tax_regime"],
        cgst_amount=cn_split["cgst_amount"],
        sgst_amount=cn_split["sgst_amount"],
        igst_amount=cn_split["igst_amount"],
    )
    db.add(note)
    old_status = invoice.status
    apply_settlement(db, tenant_id, invoice, received, credited_before + amount)
    log_audit(db, tenant_id, user_id, "credit_note_issued", "software_invoice", invoice.id,
              f"Issued credit note {number}: {data.reason.strip()}",
              before_data={"credited_amount": credited_before, "status": old_status},
              after_data={"credit_note_number": number, "amount": amount,
                          "credited_amount": credited_before + amount, "status": invoice.status})
    from app.services.software_notifications import notify_software_customer
    acct_id, cont_id = _resolve_invoice_party_ids(db, tenant_id, invoice)
    notify_software_customer(
        db, tenant_id=tenant_id, account_id=acct_id, contact_id=cont_id,
        title=f"Credit Note {number} Issued",
        message=f"Credit note {number} for {invoice.currency} {amount} has been issued against invoice {invoice.invoice_number}.",
        event_type="software_credit_note_issued", related_module="software_invoices", related_record_id=invoice.id,
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return invoice_payload(get_invoice(db, tenant_id, invoice.id))


@router.get("/{invoice_id}/pdf")
@limiter.limit("20/minute")
def download_software_invoice_pdf(
    request: Request,
    invoice_id: uuid.UUID,
    current_user: dict = Depends(require_active_user),
    _=Depends(require_permission("software_invoice.view")),
    db: Session = Depends(get_db),
):
    from app.models.account import Account
    from app.models.contact import Contact
    from app.models.tenant import Tenant
    tenant_id = uuid.UUID(str(current_user["tenant_id"]))
    inv = (
        db.query(SoftwareInvoice)
        .options(
            selectinload(SoftwareInvoice.items),
            selectinload(SoftwareInvoice.payments),
            selectinload(SoftwareInvoice.credit_notes),
        )
        .filter(SoftwareInvoice.id == invoice_id, SoftwareInvoice.tenant_id == tenant_id)
        .first()
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Software invoice not found")
    from app.models.software_contract import SoftwareContract
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    contract = db.query(SoftwareContract).filter(SoftwareContract.id == inv.software_contract_id).first() if inv.software_contract_id else None
    acct_id = getattr(inv, "account_id", None) or (contract.account_id if contract else None)
    cont_id = getattr(inv, "contact_id", None) or (contract.contact_id if contract else None)
    acct = db.query(Account).filter(Account.id == acct_id).first() if acct_id else None
    cont = db.query(Contact).filter(Contact.id == cont_id).first() if cont_id else None
    pdf_bytes = generate_invoice_pdf(
        tenant_name=tenant.name if tenant else "SCuilONE",
        invoice=inv,
        items=list(inv.items or []),
        payments=list(inv.payments or []),
        credit_notes=list(inv.credit_notes or []),
        account_name=acct.name if acct else None,
        contact_name=cont.full_name if cont else None,
    )
    fname = (inv.invoice_number or str(inv.id)).replace(" ", "_")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}.pdf"'},
    )
