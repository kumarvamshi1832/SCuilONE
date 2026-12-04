
from __future__ import annotations

import calendar
import logging
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.account import Account
from app.models.software_contract import SoftwareContract
from app.models.software_crm_lifecycle import SoftwareAMC
from app.models.software_invoice import SoftwareInvoice, SoftwareInvoiceItem
from app.models.software_project import SoftwareProject
from app.models.software_tax_and_approvals import TenantTaxProfile
from app.models.tenant_industry_config import TenantIndustryConfig
from app.services.gst_service import compute_gst_split
from app.services.document_numbers import next_unused_number
logger = logging.getLogger("scuilone.recurring_billing")
TWO_PLACES = Decimal("0.01")

CYCLE_MONTHS: dict[str, int] = {
    "Monthly": 1,
    "Quarterly": 3,
    "Half-Yearly": 6,
    "Annual": 12,
    "Yearly": 12,
}


def _money(val: Decimal | str | float | int) -> Decimal:
    return Decimal(str(val or 0)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def advance_billing_date(current: date, cycle: str) -> date:
    """Advance a date by one billing cycle with accurate month-end clamping (Jan 31 -> Feb 28/29)."""
    months = CYCLE_MONTHS.get(cycle, 1)
    total_months = (current.month - 1) + months
    year = current.year + (total_months // 12)
    month = (total_months % 12) + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(current.day, last_day))


def _tenant_auto_send_recurring(db: Session, tenant_id: UUID) -> bool:
    try:
        cfg = db.query(TenantIndustryConfig).filter(TenantIndustryConfig.tenant_id == tenant_id).first()
        if not cfg or not isinstance(cfg.overrides, dict):
            return False
        nested = cfg.overrides.get("settings")
        if isinstance(nested, dict) and "auto_send_recurring_invoices" in nested:
            return bool(nested["auto_send_recurring_invoices"])
        return bool(cfg.overrides.get("auto_send_recurring_invoices", False))
    except Exception:
        return False


def _allocate_invoice_number(db: Session, tenant_id: UUID, year: int) -> str:
    return next_unused_number(
        db,
        tenant_id,
        "INV",
        lambda candidate: db.query(SoftwareInvoice.id)
        .filter(SoftwareInvoice.tenant_id == tenant_id, SoftwareInvoice.invoice_number == candidate)
        .first()
        is not None,
        year=year,
    )


def _apply_gst_for_recurring(
    db: Session,
    tenant_id: UUID,
    account_id: UUID | None,
    subtotal: Decimal,
) -> dict:
    tax_profile = db.query(TenantTaxProfile).filter(TenantTaxProfile.tenant_id == tenant_id).first()
    account = (
        db.query(Account).filter(Account.id == account_id, Account.tenant_id == tenant_id).first()
        if account_id
        else None
    )
    if not tax_profile:
        return {
            "supplier_gstin": None,
            "customer_gstin": getattr(account, "gstin", None) if account else None,
            "place_of_supply": getattr(account, "billing_state_code", None) if account else None,
            "tax_regime": "NONE",
            "tax_percent": Decimal("0.00"),
            "cgst_amount": Decimal("0.00"),
            "sgst_amount": Decimal("0.00"),
            "igst_amount": Decimal("0.00"),
            "tax_total": Decimal("0.00"),
            "line_total": _money(subtotal),
            "sac_code": None,
        }

    is_zero = bool(getattr(account, "is_export_sez_zero_rated", False)) if account else False
    place_of_supply = (getattr(account, "billing_state_code", None) if account else None) or tax_profile.state_code
    rate = Decimal("0.00") if is_zero else Decimal(str(tax_profile.default_gst_rate or 0))
    split = compute_gst_split(
        subtotal,
        rate,
        supplier_state_code=tax_profile.state_code,
        place_of_supply=place_of_supply,
        is_zero_rated=is_zero,
    )
    return {
        "supplier_gstin": tax_profile.gstin,
        "customer_gstin": getattr(account, "gstin", None) if account else None,
        "place_of_supply": place_of_supply,
        "tax_regime": split["tax_regime"],
        "tax_percent": rate,
        "cgst_amount": split["cgst_amount"],
        "sgst_amount": split["sgst_amount"],
        "igst_amount": split["igst_amount"],
        "tax_total": split["tax_total"],
        "line_total": split["line_total"],
        "sac_code": tax_profile.default_sac_code,
    }


def software_recurring_billing_job(db: Session, today: date | None = None, dry_run: bool = False) -> dict:
    """Create recurring invoices for due Monthly Retainer contracts and Active AMCs."""
    from app.services.software_notifications import notify_software_customer, notify_software_staff

    today = today or date.today()
    summary = {
        "date": today.isoformat(),
        "dry_run": dry_run,
        "retainer_invoices_created": 0,
        "amc_invoices_created": 0,
        "sent_count": 0,
        "draft_count": 0,
        "skipped_existing": 0,
        "skipped_ended_or_inactive": 0,
    }

    # 1. Monthly Retainer Contracts
    retainer_contracts = (
        db.query(SoftwareContract)
        .filter(
            SoftwareContract.billing_type == "Monthly Retainer",
            SoftwareContract.next_invoice_date.is_not(None),
            SoftwareContract.next_invoice_date <= today,
        )
        .all()
    )
    for contract in retainer_contracts:
        if contract.status not in ("Signed", "Active"):
            summary["skipped_ended_or_inactive"] += 1
            continue
        period_start = contract.next_invoice_date
        if contract.end_date is not None and period_start > contract.end_date:
            summary["skipped_ended_or_inactive"] += 1
            continue
        if contract.retainer_amount is None or Decimal(str(contract.retainer_amount)) <= 0:
            summary["skipped_ended_or_inactive"] += 1
            continue

        cycle = contract.billing_cycle or "Monthly"
        next_date = advance_billing_date(period_start, cycle)
        period_end = next_date - timedelta(days=1)
        if contract.end_date is not None and period_end > contract.end_date:
            period_end = contract.end_date

        existing = (
            db.query(SoftwareInvoice.id)
            .filter(
                SoftwareInvoice.tenant_id == contract.tenant_id,
                SoftwareInvoice.software_contract_id == contract.id,
                SoftwareInvoice.amc_id.is_(None),
                SoftwareInvoice.billing_period_start == period_start,
                SoftwareInvoice.billing_period_end == period_end,
                SoftwareInvoice.status != "Void",
            )
            .first()
        )
        if existing:
            summary["skipped_existing"] += 1
            continue

        project = (
            db.query(SoftwareProject)
            .filter(
                SoftwareProject.tenant_id == contract.tenant_id,
                SoftwareProject.software_contract_id == contract.id,
            )
            .order_by(SoftwareProject.created_at.asc())
            .first()
        )
        if not project:
            summary["skipped_ended_or_inactive"] += 1
            continue

        auto_send = bool(contract.auto_send_recurring) or _tenant_auto_send_recurring(db, contract.tenant_id)
        if dry_run:
            summary["retainer_invoices_created"] += 1
            if auto_send:
                summary["sent_count"] += 1
            else:
                summary["draft_count"] += 1
            continue

        sub = _money(contract.retainer_amount)
        gst = _apply_gst_for_recurring(db, contract.tenant_id, contract.account_id, sub)
        inv_num = _allocate_invoice_number(db, contract.tenant_id, today.year)
        inv = SoftwareInvoice(
            tenant_id=contract.tenant_id,
            project_id=project.id,
            software_contract_id=contract.id,
            created_by=contract.assigned_to or contract.created_by,
            invoice_number=inv_num,
            currency=contract.currency or "INR",
            issue_date=today,
            due_date=today + timedelta(days=15),
            billing_period_start=period_start,
            billing_period_end=period_end,
            status="Sent" if auto_send else "Draft",
            sent_at=utcnow_naive() if auto_send else None,
            subtotal=sub,
            tax_total=gst["tax_total"],
            total_amount=gst["line_total"],
            supplier_gstin=gst["supplier_gstin"],
            customer_gstin=gst["customer_gstin"],
            place_of_supply=gst["place_of_supply"],
            tax_regime=gst["tax_regime"],
            cgst_amount=gst["cgst_amount"],
            sgst_amount=gst["sgst_amount"],
            igst_amount=gst["igst_amount"],
            notes=f"Recurring {cycle} Retainer ({period_start.isoformat()} to {period_end.isoformat()})",
        )
        inv.items.append(
            SoftwareInvoiceItem(
                tenant_id=contract.tenant_id,
                description=f"{cycle} Retainer ({period_start.isoformat()} to {period_end.isoformat()})",
                quantity=Decimal("1.0000"),
                unit_price=sub,
                tax_percent=gst["tax_percent"],
                sac_code=gst["sac_code"],
                cgst_amount=gst["cgst_amount"],
                sgst_amount=gst["sgst_amount"],
                igst_amount=gst["igst_amount"],
                line_subtotal=sub,
                line_tax=gst["tax_total"],
                line_total=gst["line_total"],
            )
        )
        db.add(inv)
        contract.next_invoice_date = None if (contract.end_date is not None and next_date > contract.end_date) else next_date
        db.flush()

        if auto_send:
            notify_software_customer(
                db,
                tenant_id=contract.tenant_id,
                account_id=contract.account_id,
                contact_id=contract.contact_id,
                title=f"Invoice {inv.invoice_number} Sent",
                message=f"Recurring invoice {inv.invoice_number} for {inv.currency} {inv.total_amount} is due on {inv.due_date}.",
                event_type="software_invoice_sent",
                related_module="software_invoices",
                related_record_id=inv.id,
            )
            summary["sent_count"] += 1
        else:
            notify_software_staff(
                db,
                tenant_id=contract.tenant_id,
                user_id=contract.assigned_to or contract.created_by,
                title=f"Draft Recurring Invoice {inv.invoice_number} Ready",
                message=f"Draft recurring retainer invoice {inv.invoice_number} ({inv.currency} {inv.total_amount}) was created for finance review.",
                event_type="software_recurring_invoice_draft",
                related_module="software_invoices",
                related_record_id=inv.id,
            )
            summary["draft_count"] += 1
        summary["retainer_invoices_created"] += 1

    # 2. Active AMC Schedules
    amcs = (
        db.query(SoftwareAMC)
        .filter(
            SoftwareAMC.next_invoice_date.is_not(None),
            SoftwareAMC.next_invoice_date <= today,
        )
        .all()
    )
    for amc in amcs:
        if amc.status != "Active":
            summary["skipped_ended_or_inactive"] += 1
            continue
        period_start = amc.next_invoice_date
        if period_start > amc.end_date:
            summary["skipped_ended_or_inactive"] += 1
            continue
        amt = amc.recurring_amount if amc.recurring_amount is not None else amc.contract_amount
        if amt is None or Decimal(str(amt)) <= 0:
            summary["skipped_ended_or_inactive"] += 1
            continue

        cycle = amc.billing_cycle or amc.maintenance_frequency or "Quarterly"
        next_date = advance_billing_date(period_start, cycle)
        period_end = min(next_date - timedelta(days=1), amc.end_date)

        existing = (
            db.query(SoftwareInvoice.id)
            .filter(
                SoftwareInvoice.tenant_id == amc.tenant_id,
                SoftwareInvoice.amc_id == amc.id,
                SoftwareInvoice.billing_period_start == period_start,
                SoftwareInvoice.billing_period_end == period_end,
                SoftwareInvoice.status != "Void",
            )
            .first()
        )
        if existing:
            summary["skipped_existing"] += 1
            continue

        contract_id = amc.contract_id
        if not contract_id:
            proj = db.query(SoftwareProject).filter(SoftwareProject.id == amc.project_id).first()
            contract_id = proj.software_contract_id if proj else None
        if not contract_id:
            summary["skipped_ended_or_inactive"] += 1
            continue

        auto_send = bool(amc.auto_send_recurring) or _tenant_auto_send_recurring(db, amc.tenant_id)
        if dry_run:
            summary["amc_invoices_created"] += 1
            if auto_send:
                summary["sent_count"] += 1
            else:
                summary["draft_count"] += 1
            continue

        sub = _money(amt)
        gst = _apply_gst_for_recurring(db, amc.tenant_id, amc.account_id, sub)
        inv_num = _allocate_invoice_number(db, amc.tenant_id, today.year)
        inv = SoftwareInvoice(
            tenant_id=amc.tenant_id,
            project_id=amc.project_id,
            software_contract_id=contract_id,
            amc_id=amc.id,
            created_by=amc.created_by,
            invoice_number=inv_num,
            currency=amc.currency or "INR",
            issue_date=today,
            due_date=today + timedelta(days=15),
            billing_period_start=period_start,
            billing_period_end=period_end,
            status="Sent" if auto_send else "Draft",
            sent_at=utcnow_naive() if auto_send else None,
            subtotal=sub,
            tax_total=gst["tax_total"],
            total_amount=gst["line_total"],
            supplier_gstin=gst["supplier_gstin"],
            customer_gstin=gst["customer_gstin"],
            place_of_supply=gst["place_of_supply"],
            tax_regime=gst["tax_regime"],
            cgst_amount=gst["cgst_amount"],
            sgst_amount=gst["sgst_amount"],
            igst_amount=gst["igst_amount"],
            notes=f"Recurring AMC {amc.amc_number} ({period_start.isoformat()} to {period_end.isoformat()})",
        )
        inv.items.append(
            SoftwareInvoiceItem(
                tenant_id=amc.tenant_id,
                description=f"AMC {amc.amc_number} ({cycle}: {period_start.isoformat()} to {period_end.isoformat()})",
                quantity=Decimal("1.0000"),
                unit_price=sub,
                tax_percent=gst["tax_percent"],
                sac_code=gst["sac_code"],
                cgst_amount=gst["cgst_amount"],
                sgst_amount=gst["sgst_amount"],
                igst_amount=gst["igst_amount"],
                line_subtotal=sub,
                line_tax=gst["tax_total"],
                line_total=gst["line_total"],
            )
        )
        db.add(inv)
        amc.next_invoice_date = None if next_date > amc.end_date else next_date
        db.flush()

        if auto_send:
            notify_software_customer(
                db,
                tenant_id=amc.tenant_id,
                account_id=amc.account_id,
                contact_id=amc.contact_id,
                title=f"Invoice {inv.invoice_number} Sent",
                message=f"Recurring AMC invoice {inv.invoice_number} for {inv.currency} {inv.total_amount} is due on {inv.due_date}.",
                event_type="software_invoice_sent",
                related_module="software_invoices",
                related_record_id=inv.id,
            )
            summary["sent_count"] += 1
        else:
            notify_software_staff(
                db,
                tenant_id=amc.tenant_id,
                user_id=amc.created_by,
                title=f"Draft AMC Invoice {inv.invoice_number} Ready",
                message=f"Draft recurring AMC invoice {inv.invoice_number} ({inv.currency} {inv.total_amount}) was created for finance review.",
                event_type="software_recurring_invoice_draft",
                related_module="software_invoices",
                related_record_id=inv.id,
            )
            summary["draft_count"] += 1
        summary["amc_invoices_created"] += 1

    if not dry_run:
        db.commit()
    return summary
