"""Pure-Python ReportLab PDF generators for Health Insurance Policy Schedules & Health E-Cards."""
from __future__ import annotations

import io
from decimal import Decimal, ROUND_HALF_UP
from html import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _fmt_money(amount, currency: str = "INR") -> str:
    try:
        val = Decimal(str(amount or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except Exception:
        val = Decimal("0.00")
    return f"{currency} {val:,.2f}"


def _mask_last4(value: str | None) -> str:
    if not value:
        return "-"
    clean = str(value).strip()
    if len(clean) <= 4:
        return clean
    return ("*" * (len(clean) - 4)) + clean[-4:]


def _fmt_date(d) -> str:
    if d is None:
        return "-"
    return d.isoformat() if hasattr(d, "isoformat") else str(d)


def _build_pdf(
    *,
    title: str,
    subtitle: str,
    sections: list[tuple[str, list[tuple[str, str]]]],
    tables: list[tuple[str, list[str], list[list[str]]]],
    footer_notes: list[str],
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph(f"<b>{escape(title)}</b>", styles["Title"]))
    story.append(Paragraph(escape(subtitle), styles["Normal"]))
    story.append(Spacer(1, 10))

    for sec_title, rows in sections:
        if not rows:
            continue
        story.append(Paragraph(f"<b>{escape(sec_title)}</b>", styles["Heading3"]))
        story.append(Spacer(1, 4))
        data = [
            [Paragraph(f"<b>{escape(k)}</b>", styles["Normal"]), Paragraph(escape(str(v or "-")), styles["Normal"])]
            for k, v in rows
        ]
        tbl = Table(data, colWidths=[54 * mm, 124 * mm])
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(tbl)
        story.append(Spacer(1, 10))

    for tbl_title, headers, rows in tables:
        if not headers:
            continue
        story.append(Paragraph(f"<b>{escape(tbl_title)}</b>", styles["Heading3"]))
        story.append(Spacer(1, 4))
        data = [[Paragraph(f"<b>{escape(h)}</b>", styles["Normal"]) for h in headers]]
        for r in rows:
            data.append([Paragraph(escape(str(cell or "-")), styles["Normal"]) for cell in r])
        col_count = len(headers)
        col_width = (178 * mm) / max(col_count, 1)
        tbl = Table(data, colWidths=[col_width] * col_count)
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(tbl)
        story.append(Spacer(1, 10))

    for note in footer_notes:
        if note:
            story.append(Paragraph(escape(note), styles["Normal"]))
            story.append(Spacer(1, 4))

    doc.build(story)
    return buf.getvalue()


def generate_policy_schedule_pdf(
    policy,
    plan,
    customer,
    members: list,
    insurer_profile=None,
) -> bytes:
    """Generate an immutable Policy Schedule PDF for staff & customer portal downloads."""
    insurer_name = getattr(insurer_profile, "company_name", None) or "SCuilONE Health Insurance"
    irdai = getattr(insurer_profile, "irdai_registration_no", None) or "-"
    support_phone = getattr(insurer_profile, "claims_phone", None) or "-"
    support_email = getattr(insurer_profile, "claims_email", None) or "-"

    rider_names = [
        f"{r.get('name', 'Rider')} ({_fmt_money(r.get('amount', 0))})"
        for r in (getattr(policy, "selected_riders", None) or [])
        if isinstance(r, dict)
    ]
    exclusions = [str(e) for e in (getattr(policy, "exclusions", None) or [])]
    sub_limits = getattr(policy, "sub_limits", None) or {}
    sub_limit_str = ", ".join(f"{k}: {v}" for k, v in sub_limits.items()) if isinstance(sub_limits, dict) and sub_limits else "None"

    sections = [
        (
            "Insurer & Policy Details",
            [
                ("Insurer", f"{insurer_name} (IRDAI: {irdai})"),
                ("Policy Number", policy.policy_number),
                ("Plan", f"{plan.name} ({plan.plan_code} / {plan.plan_type})"),
                ("Policy Status", f"{policy.status} (Payment: {policy.payment_status})"),
                ("Policy Period", f"{_fmt_date(policy.start_date)} to {_fmt_date(policy.end_date)}"),
                ("Grace Period End", _fmt_date(getattr(policy, "grace_period_end_date", None))),
                ("Free-Look End Date", _fmt_date(policy.free_look_end_date)),
            ],
        ),
        (
            "Policyholder & Nominee",
            [
                ("Policyholder Name", customer.full_name),
                ("Masked Phone", _mask_last4(customer.phone)),
                ("Masked PAN", _mask_last4(customer.pan)),
                ("Masked ID", f"{customer.id_type or 'ID'}: {_mask_last4(customer.id_number_masked)}"),
                (
                    "Nominee",
                    f"{policy.nominee_name or '-'} ({policy.nominee_relation or '-'}) | Phone: {_mask_last4(policy.nominee_phone)}",
                ),
            ],
        ),
        (
            "Coverage, Financials & Terms",
            [
                ("Sum Insured", _fmt_money(policy.sum_insured)),
                ("Remaining Sum Insured", _fmt_money(policy.remaining_sum_insured)),
                ("Cumulative Bonus %", f"{Decimal(str(getattr(policy, 'cumulative_bonus_percent', 0) or 0)):.2f}%"),
                ("Underwriting Loading %", f"{Decimal(str(policy.loading_percent or 0)):.2f}%"),
                ("Top-Up Deductible", _fmt_money(getattr(policy, "deductible_amount", 0))),
                ("Total Premium Payable", _fmt_money(policy.total_premium)),
                ("Co-pay", f"{Decimal(str(policy.copay_percent or 0)):.2f}% (from age {policy.copay_from_age or 'N/A'})"),
                ("Room Rent Cap / ICU Cap", f"{policy.room_rent_cap_percent or 'No cap'}% / {policy.icu_cap_percent or 'No cap'}%"),
                ("Proportionate Deduction", "Yes" if policy.proportionate_deduction else "No"),
                (
                    "Waiting Periods",
                    f"Initial: {policy.initial_waiting_days}d | PED: {policy.ped_waiting_months}m | Specific: {policy.specific_disease_waiting_months}m",
                ),
                ("Sub-Limits", sub_limit_str),
                ("Selected Riders", ", ".join(rider_names) if rider_names else "None"),
                ("Exclusions", "; ".join(exclusions) if exclusions else "Standard policy exclusions apply"),
            ],
        ),
    ]

    member_rows = [
        [
            m.full_name,
            m.relation,
            _fmt_date(m.dob),
            m.gender or "-",
            "Yes" if m.is_smoker else "No",
        ]
        for m in (members or [])
    ]
    tables = [("Covered Insured Members", ["Member Name", "Relation", "DOB", "Gender", "Smoker"], member_rows)]
    footer = [
        f"Claims Support: {support_phone} | Email: {support_email}",
        "This is a system-generated policy schedule.",
    ]
    return _build_pdf(
        title=f"{insurer_name} — Policy Schedule",
        subtitle=f"Policy No: {policy.policy_number}",
        sections=sections,
        tables=tables,
        footer_notes=footer,
    )


def generate_health_ecard_pdf(
    policy,
    customer,
    members: list,
    insurer_profile=None,
) -> bytes:
    """Generate a compact Cashless Hospital Desk Health E-Card PDF."""
    insurer_name = getattr(insurer_profile, "company_name", None) or "SCuilONE Health Insurance"
    irdai = getattr(insurer_profile, "irdai_registration_no", None) or "-"
    support_phone = getattr(insurer_profile, "claims_phone", None) or "-"
    support_email = getattr(insurer_profile, "claims_email", None) or "-"

    sections = [
        (
            "Cashless Health E-Card",
            [
                ("Insurer", f"{insurer_name} (IRDAI: {irdai})"),
                ("Policy Number", policy.policy_number),
                ("Policyholder", customer.full_name),
                ("Card Status", policy.status),
                ("Validity Period", f"{_fmt_date(policy.start_date)} to {_fmt_date(policy.end_date)}"),
                ("Sum Insured / Remaining", f"{_fmt_money(policy.sum_insured)} / {_fmt_money(policy.remaining_sum_insured)}"),
                ("24x7 Cashless Desk", f"Phone: {support_phone} | Email: {support_email}"),
            ],
        )
    ]

    member_rows = [
        [m.full_name, m.relation, _fmt_date(m.dob)]
        for m in (members or [])
    ]
    tables = [("Covered Beneficiaries", ["Member Name", "Relation", "Date of Birth"], member_rows)]
    footer = ["Present this Health E-Card with a valid government photo ID at network hospitals for cashless admission."]

    return _build_pdf(
        title=f"{insurer_name} — Health E-Card",
        subtitle=f"Cashless Hospital Card | Policy {policy.policy_number}",
        sections=sections,
        tables=tables,
        footer_notes=footer,
    )


def _financial_year_label(dt) -> str:
    d = dt.date() if hasattr(dt, "date") else dt
    if d is None:
        return "-"
    start_year = d.year if d.month >= 4 else d.year - 1
    return f"FY {start_year}-{str(start_year + 1)[-2:]}"


def generate_80d_tax_certificate_pdf(
    policy,
    plan,
    customer,
    members: list,
    verified_payment,
    insurer_profile=None,
) -> bytes:
    """Generate a Section 80D Health Insurance Tax Certificate PDF for a verified payment."""
    insurer_name = getattr(insurer_profile, "company_name", None) or "SCuilONE Health Insurance"
    irdai = getattr(insurer_profile, "irdai_registration_no", None) or "-"
    gst_no = getattr(insurer_profile, "gst_number", None) or "-"

    total_paid = Decimal(str(verified_payment.amount or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    gst_pct = Decimal(str(getattr(plan, "gst_percent", 0) or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    divisor = Decimal("1.00") + (gst_pct / Decimal("100"))
    ex_gst = (total_paid / divisor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if divisor > 0 else total_paid
    gst_amt = (total_paid - ex_gst).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    paid_dt = getattr(verified_payment, "paid_at", None) or getattr(verified_payment, "verified_at", None)
    fy_label = _financial_year_label(paid_dt)

    sections = [
        (
            "Insurer & Certificate Details",
            [
                ("Insurer", f"{insurer_name} (IRDAI: {irdai})"),
                ("GSTIN", gst_no),
                ("Financial Year", fy_label),
                ("Policy Number", policy.policy_number),
                ("Plan", f"{plan.name} ({plan.plan_code})"),
            ],
        ),
        (
            "Policyholder & Tax Breakup",
            [
                ("Policyholder Name", customer.full_name),
                ("Masked PAN", _mask_last4(customer.pan)),
                ("Payment Mode / Ref", f"{verified_payment.payment_mode} | {verified_payment.reference_number}"),
                ("Payment Date", _fmt_date(paid_dt)),
                ("Premium (Ex-GST)", _fmt_money(ex_gst)),
                (f"GST ({gst_pct}%)", _fmt_money(gst_amt)),
                ("Total Verified Paid (80D Eligible)", _fmt_money(total_paid)),
            ],
        ),
    ]
    member_rows = [[m.full_name, m.relation, _fmt_date(m.dob)] for m in (members or [])]
    tables = [("Covered Insured Members", ["Member Name", "Relation", "Date of Birth"], member_rows)]
    footer = [
        "Issued for Income Tax Act Section 80D deduction purposes.",
        "This is a system-generated tax certificate.",
    ]
    return _build_pdf(
        title=f"{insurer_name} — Section 80D Tax Certificate",
        subtitle=f"{fy_label} | Policy {policy.policy_number}",
        sections=sections,
        tables=tables,
        footer_notes=footer,
    )


def generate_claim_letter_pdf(
    claim,
    policy,
    member,
    hospital=None,
    insurer_profile=None,
) -> bytes:
    """Generate a Cashless Pre-Authorization or Claim Settlement/Adjudication Letter PDF."""
    insurer_name = getattr(insurer_profile, "company_name", None) or "SCuilONE Health Insurance"
    irdai = getattr(insurer_profile, "irdai_registration_no", None) or "-"
    is_preauth = claim.status == "preauth_approved"
    doc_title = "Cashless Pre-Authorization Letter" if is_preauth else "Claim Settlement & Adjudication Letter"

    bd = claim.breakdown_json if isinstance(claim.breakdown_json, dict) else {}
    hospital_label = f"{hospital.name} ({hospital.city}, {hospital.state})" if hospital else "Non-Network / Reimbursement"

    sections = [
        (
            "Claim & Policy Summary",
            [
                ("Insurer", f"{insurer_name} (IRDAI: {irdai})"),
                ("Claim Number", claim.claim_number),
                ("Claim Type / Status", f"{claim.claim_type} | {claim.status}"),
                ("Policy Number", policy.policy_number),
                ("Patient / Member", f"{member.full_name} ({member.relation})" if member else "-"),
                ("Hospital", hospital_label),
                ("Admission / Discharge", f"{_fmt_date(claim.admission_date)} to {_fmt_date(claim.discharge_date)}"),
            ],
        ),
        (
            "Financial Assessment",
            [
                ("Claimed Amount", _fmt_money(claim.claimed_amount)),
                ("Pre-Auth Amount", _fmt_money(claim.preauth_amount) if claim.preauth_amount is not None else "-"),
                ("Deductible Applied", _fmt_money(bd.get("deductible_applied", 0))),
                ("Proportionate / Room Deduction", _fmt_money(bd.get("room_rent_deduction", 0))),
                ("Co-Pay Deduction", _fmt_money(bd.get("copay_amount", 0))),
                ("Approved Amount", _fmt_money(claim.approved_amount) if claim.approved_amount is not None else "-"),
                ("Settled Amount", _fmt_money(claim.settled_amount) if claim.settled_amount is not None else "-"),
                ("Settlement Reference", claim.settlement_reference or "-"),
            ],
        ),
    ]
    tables = []
    footer = ["This letter is system-generated based on policy terms and claim adjudication records."]
    return _build_pdf(
        title=f"{insurer_name} — {doc_title}",
        subtitle=f"Claim {claim.claim_number} | Policy {policy.policy_number}",
        sections=sections,
        tables=tables,
        footer_notes=footer,
    )
