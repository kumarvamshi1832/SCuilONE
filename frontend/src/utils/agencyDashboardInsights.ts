/**
 * Pure helpers behind the agency dashboard overview.
 *
 * Every number shown on the dashboard is derived here from records the API
 * returned (their own `created_at`, `status`, amounts). Nothing is estimated:
 * when there is no history to compare against, the helpers say so instead of
 * producing a percentage.
 */

const IST_TIME_ZONE = "Asia/Kolkata";
const DAY_MS = 24 * 60 * 60 * 1000;

/** Backend timestamps are UTC; naive ISO strings (no zone) are treated as UTC. */
export function parseApiTimestamp(value?: string | null): Date | null {
  if (!value) return null;
  let cleaned = String(value).trim();
  if (!cleaned) return null;
  if (/^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}/.test(cleaned)) cleaned = cleaned.replace(/\s+/, "T");
  const hasZone = /([zZ]|[+-]\d{2}:?\d{2})$/.test(cleaned);
  const parsed = new Date(hasZone ? cleaned : `${cleaned}Z`);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

/** YYYY-MM-DD of the instant in IST (the portal's display time zone). */
export function istDateKey(date: Date): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: IST_TIME_ZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(date);
}

function shortDayLabel(date: Date): string {
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: IST_TIME_ZONE,
    day: "numeric",
    month: "short",
  }).format(date);
}

export interface DailyActivityPoint {
  /** YYYY-MM-DD (IST). */
  dateKey: string;
  /** "3 Dec". */
  label: string;
  /** One count per requested series, in the order given. */
  counts: number[];
}

/**
 * Counts records per IST calendar day for the last `days` days (oldest first).
 * `series` is a list of timestamp lists, one per chart series.
 */
export function buildDailyActivity(
  series: Array<Array<string | null | undefined>>,
  days: number,
  now: Date = new Date()
): DailyActivityPoint[] {
  const points: DailyActivityPoint[] = [];
  const indexByKey = new Map<string, number>();
  for (let offset = days - 1; offset >= 0; offset -= 1) {
    const day = new Date(now.getTime() - offset * DAY_MS);
    const dateKey = istDateKey(day);
    if (indexByKey.has(dateKey)) continue;
    indexByKey.set(dateKey, points.length);
    points.push({ dateKey, label: shortDayLabel(day), counts: series.map(() => 0) });
  }
  series.forEach((timestamps, seriesIndex) => {
    for (const raw of timestamps) {
      const parsed = parseApiTimestamp(raw);
      if (!parsed) continue;
      const idx = indexByKey.get(istDateKey(parsed));
      if (idx === undefined) continue;
      const point = points[idx];
      if (point) point.counts[seriesIndex] = (point.counts[seriesIndex] ?? 0) + 1;
    }
  });
  return points;
}

export interface PeriodTrend {
  /** Records created in the most recent window. */
  current: number;
  /** Records created in the window before that. */
  previous: number;
  direction: "up" | "down" | "flat";
  /** Whole-number % change, or null when there is no earlier window to compare with. */
  percent: number | null;
}

/**
 * Compares the last `windowDays` with the `windowDays` before them, using only
 * the records' own timestamps. `percent` is null when the earlier window is
 * empty: a percentage off a zero base would be invented, not measured.
 */
export function computePeriodTrend(
  timestamps: Array<string | null | undefined>,
  windowDays: number,
  now: Date = new Date()
): PeriodTrend {
  const end = now.getTime();
  const currentStart = end - windowDays * DAY_MS;
  const previousStart = end - 2 * windowDays * DAY_MS;
  let current = 0;
  let previous = 0;
  for (const raw of timestamps) {
    const parsed = parseApiTimestamp(raw);
    if (!parsed) continue;
    const t = parsed.getTime();
    if (t > end) continue;
    if (t >= currentStart) current += 1;
    else if (t >= previousStart) previous += 1;
  }
  const direction = current > previous ? "up" : current < previous ? "down" : "flat";
  const percent = previous > 0 ? Math.round(((current - previous) / previous) * 100) : null;
  return { current, previous, direction, percent };
}

/**
 * A shared property can be offered to clients only while the company's live
 * status is exactly "Available". Booked, Reserved, Sold, Rented, Inactive and
 * anything unknown are not shareable.
 */
export function isSharedPropertyAvailable(status?: string | null): boolean {
  return String(status || "").trim().toLowerCase() === "available";
}

export interface StatusCount {
  status: string;
  count: number;
}

/** Counts items per status (label kept as the API sent it), largest first. */
export function countByStatus(statuses: Array<string | null | undefined>): StatusCount[] {
  const labelByKey = new Map<string, string>();
  const countByKey = new Map<string, number>();
  for (const raw of statuses) {
    const label = String(raw || "").trim() || "Unknown";
    const key = label.toLowerCase();
    if (!labelByKey.has(key)) labelByKey.set(key, label);
    countByKey.set(key, (countByKey.get(key) || 0) + 1);
  }
  return Array.from(countByKey.entries())
    .map(([key, count]) => ({ status: labelByKey.get(key) || key, count }))
    .sort((a, b) => b.count - a.count || a.status.localeCompare(b.status));
}

/** Money fields arrive as strings; anything unparseable counts as 0. */
export function toAmount(value?: string | number | null): number {
  if (value === undefined || value === null || String(value).trim() === "") return 0;
  const n = Number(value);
  return Number.isFinite(n) ? n : 0;
}

/** ₹12.4 L / ₹1.2 Cr style figure for tight KPI tiles; exact value belongs in a tooltip. */
export function formatInrCompact(value?: string | number | null): string {
  const n = toAmount(value);
  const abs = Math.abs(n);
  const trim = (x: number) => x.toFixed(x >= 100 ? 0 : x >= 10 ? 1 : 2).replace(/\.0+$|(\.\d*[1-9])0+$/, "$1");
  if (abs >= 1e7) return `₹${trim(n / 1e7)} Cr`;
  if (abs >= 1e5) return `₹${trim(n / 1e5)} L`;
  if (abs >= 1e3) return `₹${trim(n / 1e3)} K`;
  return `₹${n.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
}

export interface UpcomingVisitInput {
  id: string;
  scheduledStart?: string | null;
  status?: string | null;
  companyApprovalStatus?: string | null;
}

/** Site visits that are still ahead of `now` and not cancelled / rejected / completed, soonest first. */
export function selectUpcomingVisits<T extends UpcomingVisitInput>(visits: T[], now: Date = new Date()): T[] {
  const closed = new Set(["completed", "cancelled", "canceled", "rejected", "no show", "no-show"]);
  const withTime: Array<{ visit: T; at: number }> = [];
  const seen = new Set<string>();
  for (const visit of visits) {
    if (!visit || seen.has(visit.id)) continue;
    const start = parseApiTimestamp(visit.scheduledStart);
    if (!start || start.getTime() < now.getTime()) continue;
    if (closed.has(String(visit.status || "").trim().toLowerCase())) continue;
    if (String(visit.companyApprovalStatus || "").trim().toLowerCase() === "rejected") continue;
    seen.add(visit.id);
    withTime.push({ visit, at: start.getTime() });
  }
  return withTime.sort((a, b) => a.at - b.at).map((entry) => entry.visit);
}

export interface AttentionTokenInput {
  isTokenSettled: boolean;
  paymentStatusLabel: string;
  pendingVerificationAmount: number;
  remainingBalance: number;
  rejectedCount: number;
  requestId?: string | null;
  bookingId?: string | null;
}

export interface AttentionItem {
  key: string;
  /** "action": the agency has the next step. "pending": waiting for a decision or verification. */
  group: "action" | "pending";
  count: number;
  label: string;
  to: string;
  /** Set when exactly one booking is behind the row, so the bookings page can open it. */
  state?: { focusRequestId?: string | null; focusBookingId?: string | null };
}

/**
 * Rows of the "Needs attention" panel, counted from records the dashboard has
 * already loaded. A row appears only when its count is above zero.
 */
export function buildAttentionItems(input: {
  tokens: AttentionTokenInput[];
  bookingStatuses: Array<string | null | undefined>;
  upcomingVisitApprovals: Array<string | null | undefined>;
  pendingConnections: number;
}): AttentionItem[] {
  const items: AttentionItem[] = [];
  const add = (item: AttentionItem) => {
    if (item.count > 0) items.push(item);
  };
  const bookingRow = (
    key: string,
    group: AttentionItem["group"],
    matches: AttentionTokenInput[],
    one: string,
    many: string
  ) => {
    const only = matches.length === 1 ? matches[0] : undefined;
    add({
      key,
      group,
      count: matches.length,
      label: matches.length === 1 ? one : many,
      to: "/agency/bookings",
      state: only ? { focusRequestId: only.requestId, focusBookingId: only.bookingId } : undefined,
    });
  };

  // "N/A" marks a booking that is closed, so nothing is due on it.
  const open = input.tokens.filter((t) => t.paymentStatusLabel !== "N/A");
  bookingRow(
    "token-due",
    "action",
    open.filter((t) => !t.isTokenSettled && t.pendingVerificationAmount <= 0),
    "booking is waiting for the token payment",
    "bookings are waiting for the token payment"
  );
  bookingRow(
    "payment-rejected",
    "action",
    open.filter((t) => t.rejectedCount > 0 && t.remainingBalance > 0),
    "booking has a rejected payment",
    "bookings have a rejected payment"
  );
  bookingRow(
    "balance-due",
    "action",
    open.filter((t) => t.isTokenSettled && t.remainingBalance > 0),
    "booking has a balance to pay",
    "bookings have a balance to pay"
  );
  bookingRow(
    "payment-verification",
    "pending",
    open.filter((t) => t.pendingVerificationAmount > 0),
    "booking has a payment under verification",
    "bookings have payments under verification"
  );

  const requested = input.bookingStatuses.filter(
    (status) => String(status || "Requested").trim().toLowerCase() === "requested"
  ).length;
  add({
    key: "booking-approval",
    group: "pending",
    count: requested,
    label: requested === 1 ? "booking request awaiting approval" : "booking requests awaiting approval",
    to: "/agency/bookings",
  });

  const visits = input.upcomingVisitApprovals.filter((approval) =>
    String(approval || "Pending").toLowerCase().includes("pending")
  ).length;
  add({
    key: "visit-approval",
    group: "pending",
    count: visits,
    label: visits === 1 ? "upcoming site visit awaiting approval" : "upcoming site visits awaiting approval",
    to: "/agency/site-visits",
  });

  add({
    key: "connections",
    group: "pending",
    count: input.pendingConnections,
    label: input.pendingConnections === 1 ? "company connection pending" : "company connections pending",
    to: "/agency/connections",
  });

  return items;
}
