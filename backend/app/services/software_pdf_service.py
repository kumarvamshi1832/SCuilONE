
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
        ("Valid Until", str(getattr(estimate, "expiry_date", None) or "-")),
        ("Subtotal", _fmt_money(getattr(estimate, "subtotal", 0), currency)),
        ("Tax", _fmt_money(getattr(estimate, "tax_amount", 0), currency)),
        ("Total Amount", _fmt_money(getattr(estimate, "total_amount", 0), currency)),
    ]
    rows = []
    for item in items:
        rows.append([
            getattr(item, "item_name", None) or getattr(item, "title", None) or getattr(item, "description", "-"),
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
        ("Contract Value", _fmt_money(getattr(contract, "contract_value", 0), currency)),
        ("Start / End Date", f"{getattr(contract, 'start_date', '-') or '-'} to {getattr(contract, 'end_date', '-') or '-'}"),
        ("Signed By", getattr(contract, "signed_by_name", None) or "Pending Signature"),
        ("Signed At", str(getattr(contract, "signed_at", None) or getattr(contract, "signed_date", None) or "-")),
    ]
    rows = []
    for ms in milestones:
        rows.append([
            getattr(ms, "name", None) or getattr(ms, "title", "-"),
            f"{getattr(ms, 'percentage', 0) or 0}%",
            _fmt_money(getattr(ms, "amount", 0), currency),
            str(getattr(ms, "due_date", None) or getattr(ms, "trigger_description", None) or "-"),
            getattr(ms, "status", "-"),
        ])
    if not rows:
        rows = [["Contract Total", "100%", _fmt_money(getattr(contract, "contract_value", 0), currency), "-", getattr(contract, "status", "-")]]

    notes = []
    scope_text = getattr(contract, "scope_of_work", None) or getattr(contract, "scope_summary", None)
    if scope_text:
        notes.append(f"Scope of Work: {scope_text}")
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
        ("Subtotal", _fmt_money(getattr(invoice, "subtotal", 0), currency)),
        ("Tax", _fmt_money(getattr(invoice, "tax_amount", None) or getattr(invoice, "tax_total", 0), currency)),
        ("Total Amount", _fmt_money(total_amount, currency)),
        ("Paid / Credited", f"{_fmt_money(total_paid, currency)} / {_fmt_money(total_credited, currency)}"),
        ("Balance Due", _fmt_money(balance_due, currency)),
    ]
    rows = []
    for item in items:
        rows.append([
            getattr(item, "description", None) or getattr(item, "title", "-"),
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
