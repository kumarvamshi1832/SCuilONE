/**
 * The backend stores naive UTC timestamps (datetime.utcnow) and serialises them without a
 * timezone suffix. Treat suffix-less values as UTC so they display in the viewer's local time.
 */
export function parseServerDate(value?: string | null): Date | null {
  if (!value) return null;
  const hasZone = /([zZ]|[+-]\d\d:?\d\d)$/.test(value);
  const d = new Date(hasZone ? value : `${value}Z`);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function formatServerDateTime(value?: string | null): string {
  const d = parseServerDate(value);
  return d ? d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "—";
}

export function formatServerDate(value?: string | null): string {
  const d = parseServerDate(value);
  return d ? d.toLocaleDateString(undefined, { dateStyle: "medium" }) : "—";
}

export function formatServerTime(value?: string | null): string {
  const d = parseServerDate(value);
  return d ? d.toLocaleTimeString(undefined, { timeStyle: "short" }) : "";
}

/** "5m ago", "2h ago", "3d ago" for recent timestamps, otherwise a date. */
export function formatRelativeServer(value?: string | null): string {
  const d = parseServerDate(value);
  if (!d) return "";
  const diff = Math.floor((Date.now() - d.getTime()) / 1000);
  if (diff < 60) return "Just now";
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  if (diff < 7 * 86400) return `${Math.floor(diff / 86400)}d ago`;
  return formatServerDate(value);
}

/** Formats a Decimal string. Without a currency code only the number is shown (never guess a symbol). */
export function formatMoney(value?: string | number | null, currency?: string | null): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(n)) return String(value);
  if (currency) {
    try {
      return new Intl.NumberFormat("en-IN", { style: "currency", currency, maximumFractionDigits: 2 }).format(n);
    } catch {
      /* unknown currency code: fall through to a plain number */
    }
  }
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(n);
}
