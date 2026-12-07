import { isAgencyPortalSession, resolveCrmDashboardDestination } from "./authRouting";

/**
 * Rules for the CRM Workspace of a Paid Real Estate Agency.
 *
 * The workspace is the existing tenant CRM, opened with the agency's own CRM
 * session. These rules only decide whether the frontend routes an agency session
 * into it; every CRM request is still authorized by the backend.
 */

/** Sidebar destination. Non-admin staff are moved on to their own role dashboard by the route guard. */
export const AGENCY_CRM_WORKSPACE_PATH = "/real-estate/dashboard";

/** Where an agency account is sent when it opens a company-only agency collaboration screen. */
export const AGENCY_COMPANY_LINKS_PATH = "/agency/connections";

/**
 * CRM home page of an Agency Portal session (an agency owner or admin, whose
 * landing page is /agency/dashboard). Null for any other session, or when the
 * role and industry do not resolve to a real estate CRM page.
 */
export function resolveAgencyCrmHome(session: {
  kind: string;
  destination: string;
  role: string;
  industryRaw?: string | null;
  industrySlug?: string | null;
}): string | null {
  if (!isAgencyPortalSession(session)) return null;
  const result = resolveCrmDashboardDestination(
    session.role,
    session.industryRaw || session.industrySlug
  );
  if (!result.ok || result.industrySlug !== "real-estate") return null;
  return result.destination;
}

/**
 * True only when the server's agency record says this signed-in tenant is a paid
 * agency workspace. A dedicated (free external) agency token in the same tab
 * means the answer may describe another account, so it is never accepted.
 */
export function isVerifiedPaidAgencyActor(
  actor: { operating_mode?: string | null; tenant_id?: string | null } | null | undefined,
  sessionTenantId: string | null | undefined,
  hasDedicatedToken: boolean
): boolean {
  if (hasDedicatedToken || !actor || !sessionTenantId) return false;
  return actor.operating_mode === "paid_tenant" && actor.tenant_id === sessionTenantId;
}

/** The company side of agency collaboration. The backend refuses agency tenants on its endpoints. */
export function isCompanyOnlyCrmPath(pathname: string): boolean {
  const segments = pathname.split("/").filter(Boolean);
  return segments[0] === "agencies" || segments[1] === "agencies";
}
