import { rateLimitMessage } from "./rateLimit";

export const PROPERTY_TYPES = [
  "Apartment",
  "Villa",
  "Independent House",
  "Plot / Land",
  "Commercial Office",
  "Retail Shop",
  "Warehouse",
  "Penthouse",
  "Studio",
] as const;

export const COMMON_AMENITIES = [
  "Parking",
  "Lift",
  "24x7 Security",
  "Power Backup",
  "Gym",
  "Swimming Pool",
  "Clubhouse",
  "Park / Garden",
  "Vastu Compliant",
  "Gated Community",
] as const;

export const LEAD_STATUS_OPTIONS = [
  "New",
  "Contacted",
  "Qualified",
  "Site Visit Scheduled",
  "Negotiation",
  "Converted",
  "Closed",
] as const;

export const REQUIREMENT_STATUS_OPTIONS = [
  "Active",
  "Fulfilled",
  "Closed",
  "Cancelled",
] as const;

export function extractApiError(err: unknown, fallback = "Something went wrong"): string {
  if (!err || typeof err !== "object") return fallback;
  const rateLimited = rateLimitMessage(err);
  if (rateLimited) return rateLimited;
  const anyErr = err as {
    response?: { data?: { detail?: unknown; message?: string } };
    message?: string;
  };
  const detail = anyErr.response?.data?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string; loc?: unknown[] };
    if (first?.msg) return first.msg;
  }
  if (typeof anyErr.response?.data?.message === "string" && anyErr.response.data.message.trim()) {
    return anyErr.response.data.message;
  }
  if (typeof anyErr.message === "string" && anyErr.message.trim()) return anyErr.message;
  return fallback;
}

export function formatMoney(value?: number | string | null, currency = "INR"): string {
  if (value === null || value === undefined || value === "" || Number.isNaN(Number(value))) {
    return "—";
  }
  const num = Number(value);
  const symbol = currency === "USD" ? "$" : currency === "EUR" ? "€" : "₹";

  if (currency === "INR") {
    if (num >= 10000000) {
      return `${symbol}${(num / 10000000).toFixed(2).replace(/\.00$/, "")} Cr`;
    }
    if (num >= 100000) {
      return `${symbol}${(num / 100000).toFixed(2).replace(/\.00$/, "")} L`;
    }
  }

  try {
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: currency || "INR",
      maximumFractionDigits: 0,
    }).format(num);
  } catch {
    return `${symbol}${num.toLocaleString("en-IN")}`;
  }
}

export function formatBudgetRange(
  min?: number | string | null,
  max?: number | string | null,
  currency = "INR"
): string {
  const hasMin = min !== null && min !== undefined && min !== "" && !Number.isNaN(Number(min));
  const hasMax = max !== null && max !== undefined && max !== "" && !Number.isNaN(Number(max));
  if (!hasMin && !hasMax) return "Flexible Budget";
  if (hasMin && hasMax) return `${formatMoney(min, currency)} – ${formatMoney(max, currency)}`;
  if (hasMin) return `From ${formatMoney(min, currency)}`;
  return `Up to ${formatMoney(max, currency)}`;
}

export function formatRequirementDate(dateStr?: string | null): string {
  if (!dateStr) return "—";
  const parsed = new Date(dateStr);
  if (Number.isNaN(parsed.getTime())) return "—";
  return parsed.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export function getRequirementTypeLabel(transactionType?: string | null): string {
  const normalized = (transactionType || "").trim().toLowerCase();
  if (normalized === "sale" || normalized === "buy") return "Buy";
  if (normalized === "rent") return "Rent";
  if (normalized === "lease") return "Lease";
  return transactionType || "Buy";
}

export function deriveClientRoleLabel(lead: {
  source?: string | null;
  notes?: string | null;
  requirements?: Array<{ transaction_type?: string | null }> | null;
}): "Buyer" | "Tenant" | "Buyer / Tenant" {
  const reqs = lead.requirements || [];
  let hasBuy = false;
  let hasRentLease = false;

  for (const r of reqs) {
    const tx = (r.transaction_type || "").toLowerCase();
    if (tx === "sale" || tx === "buy") hasBuy = true;
    if (tx === "rent" || tx === "lease") hasRentLease = true;
  }

  if (hasBuy && hasRentLease) return "Buyer / Tenant";
  if (hasBuy) return "Buyer";
  if (hasRentLease) return "Tenant";

  const combinedText = `${lead.source || ""} ${lead.notes || ""}`.toLowerCase();
  const mentionsBuy = /\bbuyer\b|\bbuy\b|\bsale\b|\bpurchase\b/.test(combinedText);
  const mentionsTenant = /\btenant\b|\brent\b|\blease\b/.test(combinedText);

  if (mentionsBuy && mentionsTenant) return "Buyer / Tenant";
  if (mentionsTenant) return "Tenant";
  return "Buyer";
}

export function getStatusToneClass(status?: string | null): string {
  const s = (status || "").trim().toLowerCase();
  if (
    s === "active" ||
    s === "qualified" ||
    s === "converted" ||
    s === "fulfilled" ||
    s === "shortlisted" ||
    s === "strong_match" ||
    s === "exact_match"
  ) {
    return "success";
  }
  if (s === "new" || s === "contacted" || s === "good_match" || s === "partial_match") {
    return "info";
  }
  if (s === "site visit scheduled" || s === "negotiation" || s === "pending") {
    return "warning";
  }
  if (s === "cancelled" || s === "closed" || s === "rejected" || s === "closed lost") {
    return "muted";
  }
  return "neutral";
}
