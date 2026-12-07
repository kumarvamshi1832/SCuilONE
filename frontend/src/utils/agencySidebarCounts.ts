/**
 * What the agency sidebar count badges mean, and how they are read from API
 * responses. A count stays undefined until the server has answered for it, so
 * the sidebar never shows a guessed or placeholder number.
 *
 * Site Visits and Property Offers have no badge: the agency API only returns
 * all-time totals for them, not how many are upcoming or awaiting a decision.
 */

export const SIDEBAR_SOURCES = {
  summary: "/api/v1/agency-dashboard/summary",
  properties: "/api/v1/agency/shared-properties",
  bookings: "/api/v1/agency/sale-booking-requests",
  commissions: "/api/v1/agency/commissions/summary",
} as const;

export type SidebarSource = keyof typeof SIDEBAR_SOURCES;

export interface AgencySidebarCounts {
  sharedProperties?: number;
  leads?: number;
  requirements?: number;
  bookings?: number;
  connections?: number;
  commissions?: number;
  team?: number;
}

/** The counts each source supplies, so they can be dropped if access is refused. */
export const SIDEBAR_SOURCE_KEYS: Record<SidebarSource, Array<keyof AgencySidebarCounts>> = {
  summary: ["leads", "requirements", "connections", "team"],
  properties: ["sharedProperties"],
  bookings: ["bookings"],
  commissions: ["commissions"],
};

const OPEN_BOOKING_STATUSES = new Set(["requested", "approved"]);
const UNPAID_COMMISSION_STATUSES = new Set(["pending", "eligible", "approved"]);

const lower = (value: unknown) => String(value ?? "").trim().toLowerCase();

const asCount = (value: unknown): number | undefined =>
  typeof value === "number" && Number.isInteger(value) && value >= 0 ? value : undefined;

function countByStatus(items: unknown, statuses: Set<string>): number | undefined {
  if (!Array.isArray(items)) return undefined;
  return items.filter((item) => statuses.has(lower((item as { status?: unknown })?.status))).length;
}

/**
 * Counts carried by a successful GET, whether the sidebar or a page asked for
 * it. Returns null for other URLs and for filtered lists, which would
 * under-count.
 */
export function readSidebarCounts(
  url: string,
  params: Record<string, unknown> | undefined,
  data: any
): AgencySidebarCounts | null {
  const filters = Object.entries(params || {}).filter(([, v]) => v !== undefined && v !== null && v !== "");

  if (url === SIDEBAR_SOURCES.properties) {
    // The Shared Properties screen lists available units only.
    if (filters.some(([key, value]) => key !== "status" || lower(value) !== "available")) return null;
    const available = countByStatus(data?.items, new Set(["available"]));
    return available === undefined ? null : { sharedProperties: available };
  }

  if (filters.length > 0) return null;

  if (url === SIDEBAR_SOURCES.summary) {
    return {
      leads: asCount(data?.pipeline?.leads),
      requirements: asCount(data?.pipeline?.active_requirements),
      connections: asCount(data?.connections?.active),
      team: asCount(data?.team_members_active),
    };
  }
  if (url === SIDEBAR_SOURCES.bookings) {
    const open = countByStatus(data?.items, OPEN_BOOKING_STATUSES);
    return open === undefined ? null : { bookings: open };
  }
  if (url === SIDEBAR_SOURCES.commissions) {
    const unpaid = countByStatus(data?.items, UNPAID_COMMISSION_STATUSES);
    return unpaid === undefined ? null : { commissions: unpaid };
  }
  return null;
}

/** True when a successful request may have changed one of the sidebar counts. */
export function isAgencyDataChange(method: string | undefined, url: string): boolean {
  if (!["post", "put", "patch", "delete"].includes(lower(method))) return false;
  // Notification reads have their own event and badge.
  return url.startsWith("/api/v1/agency/") && !url.startsWith("/api/v1/agency/notifications");
}

export interface AgencyNavBadge {
  count: number;
  label: string;
  /** "pending": still open and worth acting on. "neutral": how many records there are. */
  tone: "neutral" | "pending";
  description: string;
}

const NAV_BADGES: Record<
  string,
  { key: keyof AgencySidebarCounts; tone: AgencyNavBadge["tone"]; one: string; many: string }
> = {
  "/agency/properties": {
    key: "sharedProperties",
    tone: "neutral",
    one: "available shared property",
    many: "available shared properties",
  },
  "/agency/leads": { key: "leads", tone: "neutral", one: "lead", many: "leads" },
  "/agency/requirements": {
    key: "requirements",
    tone: "neutral",
    one: "active requirement",
    many: "active requirements",
  },
  "/agency/bookings": {
    key: "bookings",
    tone: "pending",
    one: "open sale booking",
    many: "open sale bookings",
  },
  "/agency/connections": {
    key: "connections",
    tone: "neutral",
    one: "active connection",
    many: "active connections",
  },
  "/agency/commissions": {
    key: "commissions",
    tone: "pending",
    one: "unpaid commission",
    many: "unpaid commissions",
  },
  "/agency/team": { key: "team", tone: "neutral", one: "active team member", many: "active team members" },
};

/** The badge for a sidebar link, or null when it has none, is zero or is not loaded. */
export function getAgencyNavBadge(path: string, counts: AgencySidebarCounts): AgencyNavBadge | null {
  const badge = NAV_BADGES[path];
  const count = badge ? counts[badge.key] : undefined;
  if (!badge || !count) return null;
  return {
    count,
    label: count > 99 ? "99+" : String(count),
    tone: badge.tone,
    description: `${count} ${count === 1 ? badge.one : badge.many}`,
  };
}
