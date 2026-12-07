import {
  SIDEBAR_SOURCES,
  getAgencyNavBadge,
  isAgencyDataChange,
  readSidebarCounts,
} from "./agencySidebarCounts";

function assertEqual(actual: unknown, expected: unknown, msg: string): void {
  if (JSON.stringify(actual) !== JSON.stringify(expected)) {
    throw new Error(`${msg}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
  }
}

const statuses = (...values: string[]) => ({ items: values.map((status) => ({ status })) });

// Summary: aggregate counts, with active (not total) connections.
assertEqual(
  readSidebarCounts(SIDEBAR_SOURCES.summary, undefined, {
    pipeline: { leads: 4, active_requirements: 2, site_visits: 9 },
    connections: { total: 5, active: 3 },
    team_members_active: 1,
  }),
  { leads: 4, requirements: 2, connections: 3, team: 1 },
  "summary counts"
);

// Bookings: only requests that are still open.
const bookings = statuses("Requested", "Approved", "Confirmed", "Rejected", "Expired", "Cancelled");
assertEqual(readSidebarCounts(SIDEBAR_SOURCES.bookings, undefined, bookings), { bookings: 2 }, "open bookings");
assertEqual(readSidebarCounts(SIDEBAR_SOURCES.bookings, { status: "Requested" }, bookings), null, "filtered bookings");

// Commissions: not yet paid out.
assertEqual(
  readSidebarCounts(
    SIDEBAR_SOURCES.commissions,
    undefined,
    statuses("Pending", "Eligible", "Approved", "Paid", "Reversed", "Adjusted")
  ),
  { commissions: 3 },
  "unpaid commissions"
);

// Shared properties: available units; a narrower filter is ignored.
const properties = statuses("Available", "Booked", "available");
assertEqual(readSidebarCounts(SIDEBAR_SOURCES.properties, undefined, properties), { sharedProperties: 2 }, "available");
assertEqual(
  readSidebarCounts(SIDEBAR_SOURCES.properties, { status: "Available", city: undefined }, properties),
  { sharedProperties: 2 },
  "available filter"
);
assertEqual(readSidebarCounts(SIDEBAR_SOURCES.properties, { city: "Pune" }, properties), null, "city filter");

// Malformed or unrelated responses never produce a number.
assertEqual(readSidebarCounts(SIDEBAR_SOURCES.bookings, undefined, {}), null, "no items");
assertEqual(readSidebarCounts("/api/v1/agency/leads", undefined, { items: [] }), null, "other url");

// Badges: hidden while unknown and at zero, capped at 99+.
assertEqual(getAgencyNavBadge("/agency/leads", {}), null, "not loaded");
assertEqual(getAgencyNavBadge("/agency/leads", { leads: 0 }), null, "zero");
assertEqual(getAgencyNavBadge("/agency/site-visits", { leads: 5 }), null, "no badge for visits");
assertEqual(getAgencyNavBadge("/agency/leads", { leads: 99 })?.label, "99", "99");
assertEqual(getAgencyNavBadge("/agency/leads", { leads: 100 })?.label, "99+", "99+");
assertEqual(getAgencyNavBadge("/agency/bookings", { bookings: 1 })?.description, "1 open sale booking", "singular");
assertEqual(getAgencyNavBadge("/agency/bookings", { bookings: 1 })?.tone, "pending", "tone");

// Saves refresh the counts; reads and notification actions do not.
assertEqual(isAgencyDataChange("post", "/api/v1/agency/leads"), true, "create");
assertEqual(isAgencyDataChange("delete", "/api/v1/agency/requirements/1"), true, "delete");
assertEqual(isAgencyDataChange("get", "/api/v1/agency/leads"), false, "read");
assertEqual(isAgencyDataChange("post", "/api/v1/agency/notifications/read-all"), false, "notification read");

console.log("agencySidebarCounts tests passed");
