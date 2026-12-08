/**
 * Read-only calls to the tenant-CRM endpoints used by the Paid Agency dashboard.
 *
 * Every endpoint here is scoped by the backend to the signed-in user's tenant and
 * guarded by the backend's own permission and module checks; a refusal arrives as
 * HTTP 403 and is shown as "no access", never hidden. Requests go through
 * `agencyApiClient`, which in a paid workspace carries the CRM access token.
 */
import { agencyApiClient } from "./agencyAuthService";
import type {
  CrmActivity,
  CrmOwnPropertyRow,
  CrmReportsSummary,
  CrmSiteVisit,
  CrmSiteVisitList,
  OwnPropertyInventory,
} from "../types/paidAgencyDashboard";

/** GET /api/v1/reports/summary — any active tenant user; counts are filtered by tenant_id. */
export async function getCrmReportsSummary(): Promise<CrmReportsSummary> {
  const response = await agencyApiClient.get<CrmReportsSummary>("/api/v1/reports/summary");
  return response.data;
}

/** The backend allows up to 500 rows per call. */
export const SITE_VISIT_PAGE_SIZE = 500;

/** Backend timestamps are naive UTC, so the filter value is sent without a zone marker. */
function toNaiveUtc(date: Date): string {
  return date.toISOString().slice(0, 19);
}

/**
 * GET /api/v1/site-visits/ — module `site_visits`, permission `site_visit.view`; own-tenant rows only.
 * Two reads, merged by id: visits scheduled from now on (soonest first) for the upcoming list,
 * and the most recently created visits for follow-ups. Reading them separately keeps upcoming
 * visits from being cut off behind older ones when the agency has more than one page.
 */
export async function listCrmSiteVisitsForDashboard(now: Date = new Date()): Promise<CrmSiteVisitList> {
  const [upcoming, recent] = await Promise.all([
    agencyApiClient.get<CrmSiteVisit[]>("/api/v1/site-visits/", {
      params: { scheduled_from: toNaiveUtc(now), sort: "scheduled", limit: SITE_VISIT_PAGE_SIZE },
    }),
    agencyApiClient.get<CrmSiteVisit[]>("/api/v1/site-visits/", {
      params: { sort: "newest", limit: SITE_VISIT_PAGE_SIZE },
    }),
  ]);
  const byId = new Map<string, CrmSiteVisit>();
  for (const batch of [upcoming.data, recent.data]) {
    if (!Array.isArray(batch)) continue;
    for (const visit of batch) {
      if (visit && typeof visit.id === "string") byId.set(visit.id, visit);
    }
  }
  const filled = (batch: unknown) => Array.isArray(batch) && batch.length >= SITE_VISIT_PAGE_SIZE;
  return {
    visits: Array.from(byId.values()),
    upcomingTruncated: filled(upcoming.data),
    recentTruncated: filled(recent.data),
  };
}

/** GET /api/v1/activities/my-tasks — module `activities`, permission `activity.view`; assigned to the caller. */
export async function listMyCrmActivities(): Promise<CrmActivity[]> {
  const response = await agencyApiClient.get<CrmActivity[]>("/api/v1/activities/my-tasks");
  return Array.isArray(response.data) ? response.data : [];
}

/** The backend caps `limit` at 100 for the property list. */
const PROPERTY_PAGE_SIZE = 100;
const PROPERTY_MAX_PAGES = 20;

/**
 * GET /api/v1/properties/ — module `properties`, permission `property.view`; own-tenant rows only.
 * The list has no total, so pages are read until a short page arrives. If the page cap is
 * reached the result is marked truncated and the counts are shown as a lower bound.
 */
export async function listOwnPropertyInventory(): Promise<OwnPropertyInventory> {
  const rows: CrmOwnPropertyRow[] = [];
  for (let page = 0; page < PROPERTY_MAX_PAGES; page += 1) {
    const response = await agencyApiClient.get<CrmOwnPropertyRow[]>("/api/v1/properties/", {
      params: { skip: page * PROPERTY_PAGE_SIZE, limit: PROPERTY_PAGE_SIZE },
    });
    const batch = Array.isArray(response.data) ? response.data : [];
    for (const row of batch) {
      rows.push({
        id: row.id,
        status: row.status,
        listing_type: row.listing_type,
        name: row.name,
        city: row.city,
        unit_number: row.unit_number,
      });
    }
    if (batch.length < PROPERTY_PAGE_SIZE) return { rows, truncated: false };
  }
  return { rows, truncated: true };
}
