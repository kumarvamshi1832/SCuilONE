import {
  countByLabel,
  countWithStatus,
  gapLabel,
  groupPipelineStages,
  isPaidAgencyWorkspaceMode,
  mergeRefreshedSource,
  missingDataKind,
  percentOf,
  readSourceFailures,
  selectOpenTasks,
  selectUpcomingCrmVisits,
  selectVisitFollowUps,
  sourceStateFromError,
  summarizeOwnProperties,
  type DashboardSourceKey,
} from "./paidAgencyDashboard";
import type { CrmActivity, CrmSiteVisit } from "../types/paidAgencyDashboard";

function assertEqual<T>(actual: T, expected: T, msg?: string): void {
  if (actual !== expected) {
    throw new Error(
      `Assertion failed: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}. ${msg || ""}`
    );
  }
}

function visit(overrides: Partial<CrmSiteVisit>): CrmSiteVisit {
  return {
    id: "v",
    tenant_id: "t",
    property_match_id: null,
    assigned_to: null,
    created_by: null,
    scheduled_start: "2026-12-10T10:00:00",
    scheduled_end: "2026-12-10T11:00:00",
    status: "Scheduled",
    outcome: null,
    buyer_feedback: null,
    interest_level: null,
    follow_up_required: false,
    follow_up_date: null,
    cancellation_reason: null,
    created_at: "2026-12-01T00:00:00",
    updated_at: "2026-12-01T00:00:00",
    ...overrides,
  };
}

function activity(overrides: Partial<CrmActivity>): CrmActivity {
  return {
    id: "a",
    tenant_id: "t",
    title: "Task",
    description: null,
    activity_type: "Task",
    status: "Pending",
    priority: "Medium",
    due_date: null,
    assigned_to: "u",
    created_at: "2026-12-01T00:00:00",
    updated_at: "2026-12-01T00:00:00",
    ...overrides,
  };
}

function runTests(): void {
  const now = new Date("2026-12-04T12:00:00Z");

  // --- Paid boundary: paid tenant AND no dedicated (Free External) agency token ---
  assertEqual(isPaidAgencyWorkspaceMode("paid_tenant", false), true, "paid CRM session");
  assertEqual(isPaidAgencyWorkspaceMode("paid_tenant", true), false, "dedicated token is never paid");
  assertEqual(isPaidAgencyWorkspaceMode("free_external", false), false, "free mode");
  assertEqual(isPaidAgencyWorkspaceMode("free_external", true), false, "free mode with token");
  assertEqual(isPaidAgencyWorkspaceMode(undefined, false), false, "unknown mode");
  assertEqual(isPaidAgencyWorkspaceMode(null, false), false, "null mode");

  // --- countByLabel / countWithStatus ---
  const labels = countByLabel(["New", "Qualified", "New", "", null, undefined, " Qualified "]);
  assertEqual(labels.map((l) => `${l.label}:${l.count}`).join(","), "Unspecified:3,New:2,Qualified:2");
  assertEqual(countByLabel([]).length, 0, "empty input");
  assertEqual(countWithStatus(["Qualified", "qualified ", "New", null], "Qualified"), 2, "case and space insensitive");
  assertEqual(countWithStatus([], "Qualified"), 0);

  // --- groupPipelineStages: API order kept, totals per pipeline ---
  const groups = groupPipelineStages([
    { pipeline_name: "Sales", stage_name: "Negotiation", count: 2 },
    { pipeline_name: "Sales", stage_name: "Won", count: 3 },
    { pipeline_name: "Unassigned pipeline", stage_name: "", count: 1 },
  ]);
  assertEqual(groups.length, 2);
  assertEqual(groups[0]?.pipelineName, "Sales");
  assertEqual(groups[0]?.total, 5);
  assertEqual(groups[0]?.stages.map((s) => s.stageName).join(","), "Negotiation,Won");
  assertEqual(groups[1]?.stages[0]?.stageName, "Unspecified", "blank stage is labelled, not dropped");
  assertEqual(groupPipelineStages([]).length, 0);

  // --- summarizeOwnProperties ---
  const props = summarizeOwnProperties([
    { id: "1", status: "Available", listing_type: "Sale" },
    { id: "2", status: "Available", listing_type: "Rent" },
    { id: "3", status: "Sold", listing_type: "Sale" },
    { id: "4", status: "Inactive", listing_type: "Sale" },
  ]);
  assertEqual(props.total, 4);
  assertEqual(props.available, 2);
  assertEqual(props.byStatus[0]?.label, "Available");
  assertEqual(props.byListingType.find((r) => r.label === "Sale")?.count, 3);
  assertEqual(summarizeOwnProperties([]).total, 0);

  // --- selectOpenTasks: tasks only, open only, overdue first, undated last ---
  const tasks = selectOpenTasks(
    [
      activity({ id: "later", title: "Later", due_date: "2026-12-09T09:00:00" }),
      activity({ id: "overdue", title: "Overdue", due_date: "2026-12-01T09:00:00" }),
      activity({ id: "undated", title: "Undated" }),
      activity({ id: "done", status: "Completed", due_date: "2026-12-01T09:00:00" }),
      activity({ id: "cancelled", status: "Cancelled" }),
      activity({ id: "call", activity_type: "Call", due_date: "2026-12-02T09:00:00" }),
      activity({ id: "progress", title: "In progress", status: "In Progress", due_date: "2026-12-05T09:00:00" }),
    ],
    now
  );
  assertEqual(tasks.map((t) => t.id).join(","), "overdue,progress,later,undated");
  assertEqual(tasks[0]?.overdue, true);
  assertEqual(tasks[1]?.overdue, false);
  assertEqual(tasks[3]?.overdue, false, "no due date is never overdue");

  // --- selectUpcomingCrmVisits: future, still-open statuses, soonest first ---
  const upcoming = selectUpcomingCrmVisits(
    [
      visit({ id: "late", scheduled_start: "2026-12-12T10:00:00" }),
      visit({ id: "soon", scheduled_start: "2026-12-05T10:00:00", status: "Requested" }),
      visit({ id: "past", scheduled_start: "2026-12-01T10:00:00" }),
      visit({ id: "cancelled", scheduled_start: "2026-12-06T10:00:00", status: "Cancelled" }),
      visit({ id: "completed", scheduled_start: "2026-12-06T10:00:00", status: "Completed" }),
      visit({ id: "moved", scheduled_start: "2026-12-07T10:00:00", status: "Rescheduled" }),
    ],
    now
  );
  assertEqual(upcoming.map((v) => v.id).join(","), "soon,moved,late");

  // --- selectVisitFollowUps: flagged only; overdue once the follow-up day has passed; undated last ---
  // `now` is 12:00 UTC on 4 Dec. A follow-up earlier the same day is still pending, as in the CRM.
  const followUps = selectVisitFollowUps(
    [
      visit({ id: "undated", follow_up_required: true, follow_up_date: null }),
      visit({ id: "future", follow_up_required: true, follow_up_date: "2026-12-08T10:00:00" }),
      visit({ id: "today", follow_up_required: true, follow_up_date: "2026-12-04T08:00:00" }),
      visit({ id: "missed", follow_up_required: true, follow_up_date: "2026-12-02T10:00:00" }),
      visit({ id: "unflagged", follow_up_required: false, follow_up_date: "2026-12-03T10:00:00" }),
    ],
    now
  );
  assertEqual(followUps.map((f) => f.visit.id).join(","), "missed,today,future,undated");
  assertEqual(followUps.map((f) => f.overdue).join(","), "true,false,false,false");

  // --- mergeRefreshedSource: errors keep earlier data as stale; refusals remove it ---
  const ready = { status: "ready", data: 7 } as const;
  const kept = mergeRefreshedSource<number>(ready, { status: "error", message: "Boom" });
  assertEqual(kept.status === "ready" ? `${kept.data}:${kept.stale}` : kept.status, "7:true");
  assertEqual(mergeRefreshedSource<number>(ready, { status: "denied", message: "no" }).status, "denied");
  assertEqual(mergeRefreshedSource<number>({ status: "loading" }, { status: "error", message: "x" }).status, "error");
  const recovered = mergeRefreshedSource<number>(kept, { status: "ready", data: 8 });
  assertEqual(recovered.status === "ready" ? `${recovered.data}:${recovered.stale}` : recovered.status, "8:undefined");

  // --- readSourceFailures / missingDataKind: a source that never loaded is a gap, not a zero ---
  const loaded = new Set<DashboardSourceKey>();
  const ok = { status: "fulfilled", value: [] } as const;
  const refused = { status: "rejected", reason: { response: { status: 403 } } } as const;
  const broken = { status: "rejected", reason: { response: { status: 500 } } } as const;
  const first = readSourceFailures({ leads: ok, bookings: broken, commissions: refused }, loaded);
  assertEqual(first.leads, undefined);
  assertEqual(missingDataKind(first, "leads"), null, "a successful empty result is a real zero");
  assertEqual(missingDataKind(first, "bookings"), "error");
  assertEqual(missingDataKind(first, "commissions"), "denied");
  assertEqual(missingDataKind(first, "leads", "bookings", "commissions"), "denied");
  const second = readSourceFailures({ leads: broken, bookings: ok, commissions: refused }, loaded);
  assertEqual(second.leads?.hasEarlierData, true);
  assertEqual(missingDataKind(second, "leads"), null, "earlier data stays on screen");
  assertEqual(missingDataKind(second, "bookings"), null);
  assertEqual(gapLabel("denied"), "No access");
  assertEqual(gapLabel("error"), "Could not load");

  // --- sourceStateFromError: 403 is "denied", anything else is "error" ---
  const denied = sourceStateFromError<number>(
    { response: { status: 403, data: { detail: "Permission denied: activity.view" } } },
    "fallback"
  );
  assertEqual(denied.status, "denied");
  assertEqual(denied.status === "denied" ? denied.message : "", "Permission denied: activity.view");
  const deniedNoDetail = sourceStateFromError<number>({ response: { status: 403 } }, "fallback");
  assertEqual(deniedNoDetail.status, "denied");
  const serverError = sourceStateFromError<number>({ response: { status: 500, data: { detail: "Boom" } } }, "fallback");
  assertEqual(serverError.status, "error");
  assertEqual(serverError.status === "error" ? serverError.message : "", "Boom");
  const network = sourceStateFromError<number>(new Error("Network Error"), "fallback");
  assertEqual(network.status, "error");
  assertEqual(network.status === "error" ? network.message : "", "fallback");

  // --- percentOf ---
  assertEqual(percentOf(1, 4), 25);
  assertEqual(percentOf(0, 4), 0);
  assertEqual(percentOf(3, 0), null, "no division by zero");

  console.log("All paidAgencyDashboard unit tests passed.");
}

runTests();
