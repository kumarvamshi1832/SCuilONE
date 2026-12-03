"""Pure-Python ReportLab PDF generator for Software Estimates, Contracts, and Invoices."""

import io
from decimal import Decimal
from html import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _fmt_money(amount, currency: str = "INR") -> str:
    try:
        val = Decimal(str(amount or 0))
    except Exception:
        val = Decimal("0")
    return f"{currency} {val:,.2f}"


def _build_pdf(title: str, subtitle: str, meta_rows: list[tuple[str, str]], table_headers: list[str], table_rows: list[list[str]], footer_notes: list[str]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph(f"<b>{escape(title)}</b>", styles["Title"]))
    story.append(Paragraph(escape(subtitle), styles["Normal"]))
    story.append(Spacer(1, 10))

    if meta_rows:
        meta_data = [[Paragraph(f"<b>{escape(k)}</b>", styles["Normal"]), Paragraph(escape(str(v or "-")), styles["Normal"])] for k, v in meta_rows]
        meta_table = Table(meta_data, colWidths=[48 * mm, 122 * mm])
        meta_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(meta_table)
        story.append(Spacer(1, 14))

    if table_headers and table_rows:
        data = [[Paragraph(f"<b>{escape(h)}</b>", styles["Normal"]) for h in table_headers]]
        for row in table_rows:
            data.append([Paragraph(escape(str(cell or "")), styles["Normal"]) for cell in row])
        col_count = len(table_headers)
        col_width = (170 * mm) / max(col_count, 1)
        tbl = Table(data, colWidths=[col_width] * col_count)
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(tbl)
        story.append(Spacer(1, 14))

    for note in footer_notes:
        if note:
            story.append(Paragraph(escape(note), styles["Normal"]))
            story.append(Spacer(1, 6))

    doc.build(story)
    return buf.getvalue()


def generate_estimate_pdf(
    tenant_name: str,
    estimate,
    items: list,
    account_name: str | None = None,
    contact_name: str | None = None,
) -> bytes:
    currency = getattr(estimate, "currency", "INR") or "INR"
    meta = [
        ("Prepared By", tenant_name),
        ("Estimate Number", getattr(estimate, "estimate_number", "-")),
        ("Title", getattr(estimate, "title", "-")),
        ("Status", getattr(estimate, "status", "-")),
        ("Client", account_name or contact_name or "-"),
        ("Billing Type", getattr(estimate, "billing_type", "-")),
        *(
            [
                ("Retainer Amount", _fmt_money(getattr(estimate, "retainer_amount", 0), currency)),
                ("Billing Cycle", getattr(estimate, "billing_cycle", None) or "-"),
                ("Included Hours", str(getattr(estimate, "included_hours", None) if getattr(estimate, "included_hours", None) is not None else "-")),
                ("Overage Hourly Rate", _fmt_money(getattr(estimate, "overage_hourly_rate", 0), currency) if getattr(estimate, "overage_hourly_rate", None) is not None else "-"),
                ("Unused Hours Policy", getattr(estimate, "unused_hours_policy", None) or "Expire"),
            ]
            if getattr(estimate, "billing_type", None) == "Monthly Retainer"
            else []
        ),
        ("Valid Until", str(getattr(estimate, "expiry_date", None) or "-")),
        ("Subtotal", _fmt_money(getattr(estimate, "subtotal", 0), currency)),
        ("Tax", _fmt_money(getattr(estimate, "tax_amount", 0), currency)),
        ("Total Amount", _fmt_money(getattr(estimate, "total_amount", 0), currency)),
    ]
    rows = []
    for item in items:
        rows.append([
            getattr(item, "title", None) or getattr(item, "description", "-"),
            str(getattr(item, "quantity", 1)),
            _fmt_money(getattr(item, "unit_price", 0), currency),
            _fmt_money(getattr(item, "line_total", 0), currency),
        ])
    if not rows:
        rows = [["Summary Estimate", "1", _fmt_money(getattr(estimate, "total_amount", 0), currency), _fmt_money(getattr(estimate, "total_amount", 0), currency)]]

    notes = []
    if getattr(estimate, "notes", None):
        notes.append(f"Notes: {estimate.notes}")
    if getattr(estimate, "terms_and_conditions", None):
        notes.append(f"Terms: {estimate.terms_and_conditions}")

    return _build_pdf(
        title=f"Software Estimate - {getattr(estimate, 'estimate_number', '')}",
        subtitle=f"{tenant_name} | {getattr(estimate, 'title', '')}",
        meta_rows=meta,
        table_headers=["Item", "Qty", "Unit Price", "Line Total"],
        table_rows=rows,
        footer_notes=notes,
    )


def generate_contract_pdf(
    tenant_name: str,
    contract,
    milestones: list,
    account_name: str | None = None,
    contact_name: str | None = None,
) -> bytes:
    currency = getattr(contract, "currency", "INR") or "INR"
    meta = [
        ("Provider", tenant_name),
        ("Contract Number", getattr(contract, "contract_number", "-")),
        ("Title", getattr(contract, "title", "-")),
        ("Status", getattr(contract, "status", "-")),
        ("Client", account_name or contact_name or "-"),
        ("Billing Type", getattr(contract, "billing_type", "-")),
        *(
            [
                ("Retainer Amount", _fmt_money(getattr(contract, "retainer_amount", 0), currency)),
                ("Billing Cycle", getattr(contract, "billing_cycle", None) or "-"),
                ("Included Hours", str(getattr(contract, "included_hours", None) if getattr(contract, "included_hours", None) is not None else "-")),
                ("Overage Hourly Rate", _fmt_money(getattr(contract, "overage_hourly_rate", 0), currency) if getattr(contract, "overage_hourly_rate", None) is not None else "-"),
                ("Unused Hours Policy", getattr(contract, "unused_hours_policy", None) or "Expire"),
            ]
            if getattr(contract, "billing_type", None) == "Monthly Retainer"
            else []
        ),
        ("Contract Value", _fmt_money(getattr(contract, "contract_value", 0), currency)),
        ("Start / End Date", f"{getattr(contract, 'start_date', '-') or '-'} to {getattr(contract, 'end_date', '-') or '-'}"),
        ("Signed By", getattr(contract, "signed_by_name", None) or "Pending Signature"),
        ("Signed At", str(getattr(contract, "signed_at", None) or "-")),
    ]
    rows = []
    for ms in milestones:
        rows.append([
            getattr(ms, "title", "-"),
            f"{getattr(ms, 'percentage', 0) or 0}%",
            _fmt_money(getattr(ms, "amount", 0), currency),
            str(getattr(ms, "due_date", None) or "-"),
            getattr(ms, "status", "-"),
        ])
    if not rows:
        rows = [["Contract Total", "100%", _fmt_money(getattr(contract, "contract_value", 0), currency), "-", getattr(contract, "status", "-")]]

    notes = []
    if getattr(contract, "scope_summary", None):
        notes.append(f"Scope Summary: {contract.scope_summary}")
    if getattr(contract, "terms_and_conditions", None):
        notes.append(f"Terms & Conditions: {contract.terms_and_conditions}")
    if getattr(contract, "signed_document_url", None):
        notes.append(f"Signed Document Reference: {contract.signed_document_url}")

    return _build_pdf(
        title=f"Software Contract - {getattr(contract, 'contract_number', '')}",
        subtitle=f"{tenant_name} | {getattr(contract, 'title', '')}",
        meta_rows=meta,
        table_headers=["Milestone", "Share", "Amount", "Due Date", "Status"],
        table_rows=rows,
        footer_notes=notes,
    )


def generate_invoice_pdf(
    tenant_name: str,
    invoice,
    items: list,
    payments: list | None = None,
    credit_notes: list | None = None,
    account_name: str | None = None,
    contact_name: str | None = None,
) -> bytes:
    currency = getattr(invoice, "currency", "INR") or "INR"
    total_paid = sum((Decimal(str(getattr(p, "amount", 0) or 0)) for p in (payments or []) if getattr(p, "status", "") == "Received"), Decimal("0"))
    total_credited = sum((Decimal(str(getattr(c, "amount", 0) or 0)) for c in (credit_notes or [])), Decimal("0"))
    total_amount = Decimal(str(getattr(invoice, "total_amount", 0) or 0))
    balance_due = max(Decimal("0"), total_amount - total_paid - total_credited)

    meta = [
        ("Billed By", tenant_name),
        ("Invoice Number", getattr(invoice, "invoice_number", "-")),
        ("Status", getattr(invoice, "status", "-")),
        ("Client", account_name or contact_name or "-"),
        ("Issue Date", str(getattr(invoice, "issue_date", None) or "-")),
        ("Due Date", str(getattr(invoice, "due_date", None) or "-")),
        *(
            [("Supplier GSTIN", getattr(invoice, "supplier_gstin", None))]
            if getattr(invoice, "supplier_gstin", None)
            else []
        ),
        *(
            [("Customer GSTIN", getattr(invoice, "customer_gstin", None))]
            if getattr(invoice, "customer_gstin", None)
            else []
        ),
        *(
            [("Place of Supply (State Code)", getattr(invoice, "place_of_supply", None))]
            if getattr(invoice, "place_of_supply", None)
            else []
        ),
        *(
            [("Tax Regime", getattr(invoice, "tax_regime", None))]
            if getattr(invoice, "tax_regime", None)
            else []
        ),
        ("Subtotal", _fmt_money(getattr(invoice, "subtotal", 0), currency)),
        *(
            [
                ("CGST", _fmt_money(getattr(invoice, "cgst_amount", 0), currency)),
                ("SGST", _fmt_money(getattr(invoice, "sgst_amount", 0), currency)),
            ]
            if getattr(invoice, "tax_regime", None) == "CGST_SGST"
            else (
                [("IGST", _fmt_money(getattr(invoice, "igst_amount", 0), currency))]
                if getattr(invoice, "tax_regime", None) == "IGST"
                else []
            )
        ),
        ("Tax", _fmt_money(getattr(invoice, "tax_total", getattr(invoice, "tax_amount", 0)), currency)),
        ("Total Amount", _fmt_money(total_amount, currency)),
        *(
            [("IRN / Ack No.", f"{getattr(invoice, 'irn', '-') or '-'} / {getattr(invoice, 'ack_number', '-') or '-'}")]
            if getattr(invoice, "irn", None) or getattr(invoice, "ack_number", None)
            else []
        ),
        ("Paid / Credited", f"{_fmt_money(total_paid, currency)} / {_fmt_money(total_credited, currency)}"),
        ("Balance Due", _fmt_money(balance_due, currency)),
    ]
    rows = []
    for item in items:
        desc = getattr(item, "description", None) or getattr(item, "title", "-")
        sac = getattr(item, "sac_code", None)
        if sac:
            desc = f"{desc} [SAC: {sac}]"
        rows.append([
            desc,
            str(getattr(item, "quantity", 1)),
            _fmt_money(getattr(item, "unit_price", 0), currency),
            _fmt_money(getattr(item, "line_total", 0), currency),
        ])
    if not rows:
        rows = [["Invoice Total", "1", _fmt_money(total_amount, currency), _fmt_money(total_amount, currency)]]

    notes = []
    if getattr(invoice, "notes", None):
        notes.append(f"Notes: {invoice.notes}")

    return _build_pdf(
        title=f"Tax Invoice - {getattr(invoice, 'invoice_number', '')}",
        subtitle=f"{tenant_name} | Manual Finance Record",
        meta_rows=meta,
        table_headers=["Description", "Qty", "Unit Price", "Line Total"],
        table_rows=rows,
        footer_notes=notes,
    )
