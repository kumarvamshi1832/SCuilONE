

from __future__ import annotations

import re
from decimal import Decimal, ROUND_HALF_UP

TWO_PLACES = Decimal("0.01")

INDIA_GST_STATE_CODES: dict[str, str] = {
    "01": "Jammu & Kashmir",
    "02": "Himachal Pradesh",
    "03": "Punjab",
    "04": "Chandigarh",
    "05": "Uttarakhand",
    "06": "Haryana",
    "07": "Delhi",
    "08": "Rajasthan",
    "09": "Uttar Pradesh",
    "10": "Bihar",
    "11": "Sikkim",
    "12": "Arunachal Pradesh",
    "13": "Nagaland",
    "14": "Manipur",
    "15": "Mizoram",
    "16": "Tripura",
    "17": "Meghalaya",
    "18": "Assam",
    "19": "West Bengal",
    "20": "Jharkhand",
    "21": "Odisha",
    "22": "Chhattisgarh",
    "23": "Madhya Pradesh",
    "24": "Gujarat",
    "26": "Dadra & Nagar Haveli and Daman & Diu",
    "27": "Maharashtra",
    "28": "Andhra Pradesh (Old)",
    "29": "Karnataka",
    "30": "Goa",
    "31": "Lakshadweep",
    "32": "Kerala",
    "33": "Tamil Nadu",
    "34": "Puducherry",
    "35": "Andaman & Nicobar Islands",
    "36": "Telangana",
    "37": "Andhra Pradesh",
    "38": "Ladakh",
    "97": "Other Territory",
}

_GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_GSTIN_CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _money(val: Decimal | str | float | int) -> Decimal:
    return Decimal(str(val or 0)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def compute_gstin_checksum(first_14: str) -> str:
    """Compute the standard Indian GSTIN mod-36 check character for the first 14 characters."""
    if len(first_14) != 14:
        raise ValueError("GSTIN prefix must be exactly 14 characters")
    total = 0
    for idx, ch in enumerate(first_14):
        code_point = _GSTIN_CHARSET.index(ch)
        factor = 1 if idx % 2 == 0 else 2
        product = code_point * factor
        quotient, remainder = divmod(product, 36)
        total += quotient + remainder
    check_code_point = (36 - (total % 36)) % 36
    return _GSTIN_CHARSET[check_code_point]


def validate_state_code(state_code: str) -> str:
    cleaned = (state_code or "").strip()
    if cleaned not in INDIA_GST_STATE_CODES:
        raise ValueError(f"Invalid Indian GST state code '{state_code}'.")
    return cleaned


def validate_gstin(gstin: str) -> str:
    cleaned = (gstin or "").strip().upper()
    if len(cleaned) != 15:
        raise ValueError("GSTIN must be exactly 15 characters.")
    if not _GSTIN_RE.match(cleaned):
        raise ValueError("GSTIN format is invalid (expected 2-digit state + 10-char PAN + entity + Z + checksum).")
    if cleaned[:2] not in INDIA_GST_STATE_CODES:
        raise ValueError(f"GSTIN state code '{cleaned[:2]}' is not a valid Indian GST state code.")
    expected_check = compute_gstin_checksum(cleaned[:14])
    if cleaned[14] != expected_check:
        raise ValueError("GSTIN checksum character is invalid.")
    return cleaned


def compute_gst_split(
    subtotal: Decimal,
    tax_percent: Decimal,
    *,
    supplier_state_code: str | None,
    place_of_supply: str | None,
    is_zero_rated: bool = False,
) -> dict[str, Decimal | str]:
    """Compute GST regime and exact CGST/SGST/IGST amounts so totals always reconcile cleanly.

    Guarantees:
      - tax_total == cgst_amount + sgst_amount + igst_amount
      - line_total == subtotal + tax_total
    """
    sub = _money(subtotal)
    rate = Decimal(str(tax_percent or 0))

    if is_zero_rated:
        return {
            "tax_regime": "ZERO_RATED",
            "cgst_amount": Decimal("0.00"),
            "sgst_amount": Decimal("0.00"),
            "igst_amount": Decimal("0.00"),
            "tax_total": Decimal("0.00"),
            "line_total": sub,
        }

    if not supplier_state_code or not place_of_supply:
        tax_tot = _money(sub * rate / Decimal("100"))
        return {
            "tax_regime": "NONE",
            "cgst_amount": Decimal("0.00"),
            "sgst_amount": Decimal("0.00"),
            "igst_amount": Decimal("0.00"),
            "tax_total": tax_tot,
            "line_total": _money(sub + tax_tot),
        }

    tax_tot = _money(sub * rate / Decimal("100"))
    if supplier_state_code.strip() == place_of_supply.strip():
        cgst = _money(tax_tot / Decimal("2"))
        sgst = _money(tax_tot - cgst)
        return {
            "tax_regime": "CGST_SGST",
            "cgst_amount": cgst,
            "sgst_amount": sgst,
            "igst_amount": Decimal("0.00"),
            "tax_total": _money(cgst + sgst),
            "line_total": _money(sub + cgst + sgst),
        }

    return {
        "tax_regime": "IGST",
        "cgst_amount": Decimal("0.00"),
        "sgst_amount": Decimal("0.00"),
        "igst_amount": tax_tot,
        "tax_total": tax_tot,
        "line_total": _money(sub + tax_tot),
    }


def split_credit_note_tax(amount: Decimal, tax_regime: str | None, invoice_subtotal: Decimal, invoice_tax_total: Decimal) -> dict[str, Decimal | str | None]:
    """Compute proportional CGST/SGST/IGST split on a credit note matching its parent invoice's tax regime."""
    amt = _money(amount)
    if not tax_regime or tax_regime in ("NONE", "ZERO_RATED"):
        return {
            "tax_regime": tax_regime,
            "cgst_amount": Decimal("0.00"),
            "sgst_amount": Decimal("0.00"),
            "igst_amount": Decimal("0.00"),
        }
    inv_total = _money(invoice_subtotal) + _money(invoice_tax_total)
    if inv_total <= Decimal("0.00") or _money(invoice_tax_total) <= Decimal("0.00"):
        return {
            "tax_regime": tax_regime,
            "cgst_amount": Decimal("0.00"),
            "sgst_amount": Decimal("0.00"),
            "igst_amount": Decimal("0.00"),
        }
    tax_portion = _money(amt * _money(invoice_tax_total) / inv_total)
    if tax_regime == "CGST_SGST":
        cgst = _money(tax_portion / Decimal("2"))
        sgst = _money(tax_portion - cgst)
        return {
            "tax_regime": "CGST_SGST",
            "cgst_amount": cgst,
            "sgst_amount": sgst,
            "igst_amount": Decimal("0.00"),
        }
    return {
        "tax_regime": "IGST",
        "cgst_amount": Decimal("0.00"),
        "sgst_amount": Decimal("0.00"),
        "igst_amount": tax_portion,
    }
