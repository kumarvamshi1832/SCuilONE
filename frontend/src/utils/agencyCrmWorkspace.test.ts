import {
  AGENCY_CRM_WORKSPACE_PATH,
  isCompanyOnlyCrmPath,
  isVerifiedPaidAgencyActor,
  resolveAgencyCrmHome,
} from "./agencyCrmWorkspace";

function assertEqual<T>(actual: T, expected: T, msg: string): void {
  if (actual !== expected) {
    throw new Error(
      `Assertion failed: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}. ${msg}`
    );
  }
}

const agencyOwner = {
  kind: "crm",
  destination: "/agency/dashboard",
  role: "Tenant Owner",
  industryRaw: "Real Estate",
  industrySlug: "real-estate",
};

// CRM home of an Agency Portal session
assertEqual(resolveAgencyCrmHome(agencyOwner), AGENCY_CRM_WORKSPACE_PATH, "owner opens the real estate CRM");
assertEqual(
  resolveAgencyCrmHome({ ...agencyOwner, role: "Sales User" }),
  "/sales/dashboard",
  "agency admin with a sales CRM role gets that role's dashboard"
);
assertEqual(
  resolveAgencyCrmHome({ ...agencyOwner, destination: "/real-estate/dashboard" }),
  null,
  "a company session is not an agency session"
);
assertEqual(resolveAgencyCrmHome({ ...agencyOwner, kind: "platform" }), null, "platform session");
assertEqual(resolveAgencyCrmHome({ ...agencyOwner, role: "" }), null, "missing role stays closed");
assertEqual(
  resolveAgencyCrmHome({ ...agencyOwner, industryRaw: "Software Company", industrySlug: "software-company" }),
  null,
  "only real estate"
);

// Server-confirmed paid status
const paid = { operating_mode: "paid_tenant", tenant_id: "t-1" };
assertEqual(isVerifiedPaidAgencyActor(paid, "t-1", false), true, "paid agency, same tenant");
assertEqual(isVerifiedPaidAgencyActor(paid, "t-2", false), false, "answer for another tenant");
assertEqual(isVerifiedPaidAgencyActor(paid, "t-1", true), false, "dedicated agency token present");
assertEqual(isVerifiedPaidAgencyActor(paid, null, false), false, "no session tenant");
assertEqual(
  isVerifiedPaidAgencyActor({ operating_mode: "free_external", tenant_id: null }, "t-1", false),
  false,
  "free agency"
);
assertEqual(isVerifiedPaidAgencyActor({ tenant_id: "t-1" }, "t-1", false), false, "unknown mode");
assertEqual(isVerifiedPaidAgencyActor(null, "t-1", false), false, "no answer");

// Company-only screens
assertEqual(isCompanyOnlyCrmPath("/real-estate/agencies"), true, "industry route");
assertEqual(isCompanyOnlyCrmPath("/agencies"), true, "short route");
assertEqual(isCompanyOnlyCrmPath("/real-estate/agencies/123"), true, "nested route");
assertEqual(isCompanyOnlyCrmPath("/real-estate/leads"), false, "CRM module");
assertEqual(isCompanyOnlyCrmPath("/real-estate/dashboard"), false, "CRM dashboard");

console.log("All agencyCrmWorkspace unit tests passed.");
