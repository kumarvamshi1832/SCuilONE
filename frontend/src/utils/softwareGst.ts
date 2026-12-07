/**
 * GST helpers for the screens. No tax is calculated here: rates, splits and amounts
 * all come from the server (backend/app/services/gst_service.py).
 */
import { normalizeIndustrySlug } from "../config/industryConfig";
import type { GstState } from "../types/softwareTax";

/** Shape check only; the server also verifies the GSTIN's check character. */
const GSTIN_FORMAT = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;

export interface AccountGstFields {
  gstin: string;
  billing_state_code: string;
  is_export_sez_zero_rated: boolean;
}

interface SavedAccountGst {
  gstin?: string | null;
  billing_state_code?: string | null;
  is_export_sez_zero_rated?: boolean;
}

/** GST is only used by Software Company billing. */
export function isSoftwareWorkspace(routeIndustry?: string): boolean {
  let industry = routeIndustry || "";
  if (!industry) {
    try {
      industry = JSON.parse(sessionStorage.getItem("tenant") || "{}")?.industry || "";
    } catch {
      return false;
    }
  }
  return normalizeIndustrySlug(industry.toLowerCase().replace(/\s+/g, "-")) === "software-company";
}

export function readAccountGst(account?: SavedAccountGst | null): AccountGstFields {
  return {
    gstin: account?.gstin || "",
    billing_state_code: account?.billing_state_code || "",
    is_export_sez_zero_rated: Boolean(account?.is_export_sez_zero_rated),
  };
}

export function getGstinError(gstin: string): string | null {
  if (!gstin || GSTIN_FORMAT.test(gstin)) return null;
  return "Enter a 15-character GSTIN: state code, PAN, entity number, Z and check character.";
}

/**
 * Only the GST fields that differ from the saved account, so an edit never clears
 * values the user did not touch. An emptied box is sent as null.
 */
export function getAccountGstChanges(
  fields: AccountGstFields,
  account?: SavedAccountGst | null
): SavedAccountGst {
  const saved = readAccountGst(account);
  const changes: SavedAccountGst = {};
  if (fields.gstin !== saved.gstin) changes.gstin = fields.gstin || null;
  if (fields.billing_state_code !== saved.billing_state_code) {
    changes.billing_state_code = fields.billing_state_code || null;
  }
  if (fields.is_export_sez_zero_rated !== saved.is_export_sez_zero_rated) {
    changes.is_export_sez_zero_rated = fields.is_export_sez_zero_rated;
  }
  return changes;
}

/** "36 — Telangana", or just the code when the state list is not available. */
export function gstStateLabel(code: string | null | undefined, states: GstState[]): string {
  if (!code) return "—";
  const name = states.find((state) => state.code === code)?.name;
  return name ? `${code} — ${name}` : code;
}

export interface EstimateGst {
  /** Tax % for the lines of a new estimate; null leaves them as they are. */
  rate: number | null;
  message: string | null;
}

/**
 * What an estimate form should show for the chosen customer. The rate is the one saved in
 * GST settings, and the CGST/SGST or IGST wording follows the server's invoice rule.
 */
export function getEstimateGst({
  profile,
  account,
  states,
}: {
  /** null: not saved yet. undefined: not known. */
  profile?: { state_code: string; default_gst_rate: string } | null;
  account?: SavedAccountGst | null;
  states: GstState[];
}): EstimateGst {
  if (account?.is_export_sez_zero_rated) {
    return { rate: 0, message: "Export / SEZ customer: no GST (zero-rated)." };
  }
  if (profile === undefined) return { rate: null, message: null };
  if (profile === null) {
    return {
      rate: null,
      message:
        "GST is not set up yet, so tax is not added automatically. Fill in the GST & Tax page, or type the Tax % yourself.",
    };
  }

  const rate = Number(profile.default_gst_rate);
  const saved = `GST rate in your settings: ${rate}%.`;
  if (!account) return { rate, message: saved };

  const yours = gstStateLabel(profile.state_code, states);
  if (!account.billing_state_code) {
    return {
      rate,
      message: `${saved} This customer has no state code, so they are treated as your state (${yours}): CGST + SGST. Add their state in Accounts if it is different.`,
    };
  }
  const theirs = gstStateLabel(account.billing_state_code, states);
  return {
    rate,
    message:
      account.billing_state_code === profile.state_code
        ? `${saved} The customer is in your state (${theirs}): CGST + SGST.`
        : `${saved} The customer state ${theirs} differs from yours (${yours}): IGST.`,
  };
}

interface InvoiceGstSource {
  tax_regime?: string | null;
  cgst_amount?: number | string | null;
  sgst_amount?: number | string | null;
  igst_amount?: number | string | null;
}

export interface GstBreakdown {
  label: string;
  rows: { label: string; amount: number }[];
}

/** The split the server stored on the invoice or credit note; null when it stored none. */
export function getGstBreakdown(source: InvoiceGstSource): GstBreakdown | null {
  const amount = (value: number | string | null | undefined) => Number(value || 0);
  switch (source.tax_regime) {
    case "CGST_SGST":
      return {
        label: "Same state (CGST + SGST)",
        rows: [
          { label: "CGST", amount: amount(source.cgst_amount) },
          { label: "SGST", amount: amount(source.sgst_amount) },
        ],
      };
    case "IGST":
      return { label: "Other state (IGST)", rows: [{ label: "IGST", amount: amount(source.igst_amount) }] };
    case "ZERO_RATED":
      return { label: "Zero-rated (export / SEZ)", rows: [] };
    case "NONE":
      return { label: "No CGST / SGST / IGST split", rows: [] };
    default:
      return null;
  }
}
