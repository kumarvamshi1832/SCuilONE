import { buildSavedShortlistRows, shortlistedKeyMap } from "./agencyShortlists";
import type { AgencyShortlistRecord } from "../types/agencyWorkflow";

function assertEqual<T>(actual: T, expected: T, msg: string): void {
  if (actual !== expected) {
    throw new Error(
      `Assertion failed: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}. ${msg}`
    );
  }
}

const record = (over: Partial<AgencyShortlistRecord>): AgencyShortlistRecord => ({
  id: "s",
  agency_requirement_id: "req",
  agency_lead_id: "lead",
  property_id: "p",
  connection_id: null,
  source_type: "own_agency",
  status: "Shortlisted",
  created_at: "2026-12-07T04:00:00",
  ...over,
});

const records = [
  record({ id: "own", property_id: "p-own" }),
  record({ id: "partner", property_id: "p-partner", connection_id: "c1", source_type: "connected_company" }),
  record({ id: "gone", property_id: "p-gone", connection_id: "c1", source_type: "connected_company" }),
];

const rows = buildSavedShortlistRows(
  records,
  [{ id: "p-own", name: "Skyline", unit_number: "4B", city: "Hyderabad" }],
  [{ id: "p-partner", name: "Partner Heights", company_name: "EquityEdge" }]
);

assertEqual(rows.length, 3, "every saved record is listed, named or not");
assertEqual(rows[0]?.sourceLabel, "Your listing", "own source");
assertEqual(rows[0]?.propertyName, "Skyline, unit 4B", "own name");
assertEqual(rows[0]?.companyName, null, "own listings name no partner");
assertEqual(rows[1]?.sourceLabel, "Partner listing", "partner source");
assertEqual(rows[1]?.companyName, "EquityEdge", "partner company");
assertEqual(rows[2]?.propertyName, null, "a property that is no longer visible is not given a made-up name");

const keys = shortlistedKeyMap(records);
assertEqual(keys["req:p-own"], true, "duplicate guard key");
assertEqual(keys["other:p-own"], undefined, "another requirement can still shortlist it");

console.log("agencyShortlists tests passed");
