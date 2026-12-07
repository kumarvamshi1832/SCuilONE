import type { Lead } from "../types/lead";
import { formatShare, summarizeLeads } from "./leadSummary.ts";
import { canonicalLeadStatus } from "./leadStatus.ts";

function assertEqual<T>(actual: T, expected: T, msg?: string) {
  if (actual !== expected) {
    throw new Error(`Assertion failed: expected ${String(expected)}, got ${String(actual)}. ${msg || ""}`);
  }
}

const lead = (id: string, status: string): Lead => ({
  id,
  tenant_id: "t",
  full_name: id,
  status,
  created_at: "2026-01-01T00:00:00",
  updated_at: "2026-01-01T00:00:00",
});

console.log("=== Testing Leads dashboard counts ===");

// Empty data: supported statuses are still listed, all at zero.
const empty = summarizeLeads([]);
assertEqual(empty.total, 0);
assertEqual(empty.statuses.map((s) => s.status).join(","), "New,Contacted,Qualified,Converted,Lost");
assertEqual(empty.statuses.every((s) => s.count === 0), true);
assertEqual(formatShare(0, 0), "—");

// More leads than one table page: counts cover all of them.
const many = Array.from({ length: 37 }, (_, i) => lead(`n${i}`, "New"));
assertEqual(summarizeLeads(many).total, 37);
assertEqual(summarizeLeads(many).qualification.pending.count, 37);

const mixed = [
  lead("a", "New"),
  lead("b", "Contacted"),
  lead("c", "Qualified"),
  lead("d", " qualified "),
  lead("e", "Converted"),
  lead("f", "Lost"),
  lead("g", "Unqualified"),
  lead("h", "On Hold"),
  lead("i", ""),
];
const summary = summarizeLeads(mixed);
const countOf = (status: string) => summary.statuses.find((s) => s.status === status)?.count;

assertEqual(summary.total, 9);
assertEqual(countOf("Qualified"), 2, "case and spacing variants count as the supported status");
assertEqual(countOf("Unqualified"), 1, "an unsupported status gets its own row");
assertEqual(countOf("On Hold"), 1);
assertEqual(summary.withoutStatus, 1);
assertEqual(canonicalLeadStatus(" qualified "), "Qualified");

const q = summary.qualification;
assertEqual(q.qualified.count, 2);
assertEqual(q.pending.count, 4, "New, Contacted, On Hold and the blank one");
assertEqual(q.unqualified.count, 2, "Lost and Unqualified, per the scoring rules");
assertEqual(q.converted.count, 1);
assertEqual(q.qualified.count + q.pending.count + q.unqualified.count + q.converted.count, summary.total);

assertEqual(formatShare(1, 3), "33%");
assertEqual(formatShare(1, 500), "<1%");

console.log("✓ Leads dashboard counts verified");
