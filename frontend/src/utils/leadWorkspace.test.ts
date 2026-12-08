import type { Activity } from "../types/activity";
import type { Lead } from "../types/lead";
import {
  appendNote,
  buildStages,
  buildTimeline,
  decodeDetails,
  encodeDetails,
  followUpBucket,
  meetingStatusLabel,
  parseNotes,
  toNaiveUtc,
} from "./leadWorkspace.ts";

function assertEqual<T>(actual: T, expected: T, msg?: string) {
  if (actual !== expected) {
    throw new Error(`Assertion failed: expected ${String(expected)}, got ${String(actual)}. ${msg || ""}`);
  }
}

const lead = (status: string, extra: Partial<Lead> & { first_contacted_at?: string } = {}): Lead => ({
  id: "L1",
  tenant_id: "t",
  full_name: "Test Lead",
  status,
  created_at: "2026-01-01T00:00:00",
  updated_at: "2026-01-01T00:00:00",
  ...extra,
});

const activity = (id: string, over: Partial<Activity>): Activity => ({
  id,
  tenant_id: "t",
  title: id,
  description: null,
  activity_type: "Task",
  status: "Pending",
  priority: "Medium",
  due_date: null,
  assigned_to: "u1",
  lead_id: "L1",
  contact_id: null,
  account_id: null,
  deal_id: null,
  related_records: [],
  created_at: "2026-01-02T00:00:00",
  updated_at: "2026-01-02T00:00:00",
  ...over,
});

console.log("=== Testing Lead workspace logic ===");

// Times go to the API as naive UTC (no Z, no offset).
assertEqual(toNaiveUtc(new Date(Date.UTC(2026, 0, 5, 9, 30))), "2026-01-05T09:30:00.000");

// Structured details round-trip, including multi-line text that contains colons.
const encoded = encodeDetails(
  [
    ["Direction", "Outgoing"],
    ["Call status", "Connected"],
    ["Outcome", "Interested"],
    ["Duration", ""],
  ],
  [
    ["Summary", "Asked about: parking\nWants a 3 BHK"],
    ["Notes", "Call after 6"],
  ]
);
const decoded = decodeDetails(encoded);
assertEqual(decoded.fields.Direction, "Outgoing");
assertEqual(decoded.fields["Call status"], "Connected");
assertEqual(decoded.fields.Duration, undefined, "empty fields are omitted");
assertEqual(decoded.sections.Summary, "Asked about: parking\nWants a 3 BHK");
assertEqual(decoded.sections.Notes, "Call after 6");

// A description typed on the Activities page is kept as it is.
assertEqual(decodeDetails("Spoke to the client.\nTime: evening").sections.Description, "Spoke to the client.\nTime: evening");
assertEqual(Object.keys(decodeDetails(null).sections).length, 0);

// Notes are appended without losing the text already on the lead.
const first = appendNote("Prefers east facing", { title: "Budget", body: "Up to 1.2 Cr", category: "Budget", author: "Priya" }, new Date(2026, 0, 3, 10, 5));
const both = appendNote(first, { title: "Visit", body: "Line 1\nLine 2", category: "General", author: "A|B]" }, new Date(2026, 0, 4, 11, 0));
const parsed = parseNotes(both);
assertEqual(parsed.original, "Prefers east facing");
assertEqual(parsed.notes.length, 2);
assertEqual(parsed.notes[0]!.title, "Visit", "newest first");
assertEqual(parsed.notes[0]!.body, "Line 1\nLine 2");
assertEqual(parsed.notes[0]!.author, "A B");
assertEqual(parsed.notes[1]!.createdAt, "2026-01-03 10:05");
assertEqual(parseNotes(null).notes.length, 0);

// Follow-ups and meetings.
const now = new Date("2026-02-01T00:00:00Z");
assertEqual(followUpBucket({ status: "Pending", due_date: "2026-01-31T00:00:00" }, now), "overdue");
assertEqual(followUpBucket({ status: "In Progress", due_date: "2026-02-02T00:00:00" }, now), "upcoming");
assertEqual(followUpBucket({ status: "Pending", due_date: null }, now), "upcoming");
assertEqual(followUpBucket({ status: "Completed", due_date: "2026-01-01T00:00:00" }, now), "completed");
assertEqual(meetingStatusLabel({ status: "Pending", due_date: "2026-03-01T00:00:00" }, now), "Scheduled");
assertEqual(meetingStatusLabel({ status: "Pending", due_date: "2026-01-01T00:00:00" }, now), "Not marked complete");

// Stages: a new lead has only the first stage; nothing later is assumed.
const fresh = buildStages(lead("New"), [], []);
assertEqual(fresh.map((s) => s.done).join(","), "true,false,false,false,false");
assertEqual(fresh[0]!.current, true);

// A converted lead with no buyer requirement still shows that stage as not done.
const converted = buildStages(lead("Converted", { first_contacted_at: "2026-01-02T00:00:00+00:00" }), [], [
  { id: "a2", action: "update", module: "leads", created_at: "2026-01-05T00:00:00", after_data: { status: "Converted" } },
]);
assertEqual(converted.map((s) => s.done).join(","), "true,true,true,false,true");
assertEqual(converted[4]!.current, true);
assertEqual(converted[2]!.completedAt, null, "no date is invented for an unrecorded stage");
assertEqual(converted[4]!.elapsedMs, 3 * 86400000);

// A requirement marks only its own stage.
const withRequirement = buildStages(lead("Contacted"), [{ created_at: "2026-01-04T00:00:00" }], []);
assertEqual(withRequirement.map((s) => s.done).join(","), "true,true,false,true,false");

// Timeline is newest first and lists completion separately from creation.
const timeline = buildTimeline({
  lead: lead("New", { notes: both }),
  activities: [
    activity("call", { activity_type: "Call", status: "Completed", due_date: "2026-01-06T00:00:00", description: encoded }),
    activity("task", { status: "Completed", updated_at: "2026-01-07T00:00:00" }),
  ],
  visits: [],
  requirements: [],
  audit: [],
});
assertEqual(timeline[0]!.id, "followup-done-task");
assertEqual(timeline[1]!.title, "Outgoing call");
assertEqual(timeline[timeline.length - 1]!.title, "Lead created");
assertEqual(timeline.filter((t) => t.kind === "note").length, 2);
assertEqual(timeline.every((t, i) => i === 0 || timeline[i - 1]!.at.getTime() >= t.at.getTime()), true);

console.log("All Lead workspace tests passed");
