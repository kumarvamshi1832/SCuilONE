import {
  isOpenVisitStatus,
  isOwnListingMatch,
  mergeOwnSiteVisits,
  resolveCombinedVisitStatus,
  type TrackedAgencySiteVisit,
} from "./agencyCollaborationView";
import type { AgencyOwnSiteVisit } from "../types/agencyWorkflow";

function assertEqual<T>(actual: T, expected: T, msg: string): void {
  if (actual !== expected) {
    throw new Error(
      `Assertion failed: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}. ${msg}`
    );
  }
}

// Which matches are the agency's own listings
assertEqual(isOwnListingMatch({ connection_id: null, source_type: "own_agency" }), true, "own listing");
assertEqual(isOwnListingMatch({ connection_id: "c1", source_type: "connected_company" }), false, "partner listing");
assertEqual(isOwnListingMatch({ connection_id: null }), false, "missing partner metadata is not an own listing");

const own: AgencyOwnSiteVisit = {
  id: "v-own",
  property_id: "p-own",
  property_name: "Skyline",
  property_location: "Road 1, Hyderabad",
  company_name: "EquityEdge",
  agency_lead_id: "lead-1",
  lead_name: "Buyer",
  scheduled_start: "2026-12-10T04:30:00Z",
  scheduled_end: "2026-12-10T05:30:00Z",
  status: "Requested",
  company_approval_status: "Pending",
  assigned_to_name: "Owner",
  visit_instructions: null,
  cancellation_reason: null,
  agency_feedback: null,
  interest_level: null,
  updated_at: "2026-12-04T09:00:00Z",
};

const partner: TrackedAgencySiteVisit = {
  id: "v-partner",
  propertyId: "p-partner",
  connectionId: "c1",
  propertyName: "Partner Heights",
  scheduledStart: "2026-12-11T04:30:00Z",
  status: "Scheduled",
  companyApprovalStatus: "Pending",
  updatedAt: "2026-12-04T09:00:00Z",
};

const merged = mergeOwnSiteVisits([partner, { ...partner, id: "v-own", status: "Stale" }], [own]);
assertEqual(merged.length, 2, "one row per visit");
assertEqual(merged[0]?.status, "Requested", "the server record replaces a browser copy");
assertEqual(merged[0]?.ownListing, true, "marked as own listing");
assertEqual(merged[0]?.connectionId, "", "no partner connection");
assertEqual(merged[1], partner, "partner visits pass through unchanged");

assertEqual(isOpenVisitStatus("Requested"), true, "requested is open");
assertEqual(isOpenVisitStatus("Rescheduled"), true, "rescheduled is open");
assertEqual(isOpenVisitStatus("Cancelled"), false, "cancelled allows another request");
assertEqual(isOpenVisitStatus("Completed"), false, "completed allows another request");

// Status wording: own listings never mention a listing company
const waiting = resolveCombinedVisitStatus({ status: "Requested", approvalStatus: "Pending Approval", ownListing: true });
assertEqual(waiting.label, "Awaiting Team Confirmation", "own request");
assertEqual(/company/i.test(waiting.tooltip + waiting.helperText), false, "no company wording");
assertEqual(
  resolveCombinedVisitStatus({ status: "Scheduled", approvalStatus: "Approved", ownListing: true }).label,
  "Confirmed",
  "own confirmed"
);
assertEqual(
  resolveCombinedVisitStatus({ status: "Cancelled", approvalStatus: "Rejected", ownListing: true }).label,
  "Cancelled",
  "own cancelled"
);
assertEqual(
  resolveCombinedVisitStatus({ status: "Scheduled", approvalStatus: "Pending Approval" }).label,
  "Pending Company Approval",
  "partner wording unchanged"
);

console.log("agencyOwnListingJourney tests passed");
