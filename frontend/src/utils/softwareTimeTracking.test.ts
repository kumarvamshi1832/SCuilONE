import {
  billingBadgeClass,
  describeEntryTarget,
  encodeTimeTarget,
  getTimeEntryActionEligibility,
  normalizeBillingStatus,
  parseTimeTarget,
  selectOwnRunningTimer,
  summarizeTimeEntries,
  toLocalDateInput,
  validateManualDuration,
  type EntryTargetLookups,
} from "./softwareTimeTrackingUtils";
import { loadProjectTaskPages, PROJECT_TASK_PAGE_SIZE } from "./softwareProjectTasks";
import type { SoftwareTimeEntry } from "../types/softwareTimeEntry";
import type { ProjectTask } from "../types/softwareLifecycle";

function assertEqual<T>(actual: T, expected: T, msg: string): void {
  if (JSON.stringify(actual) !== JSON.stringify(expected)) {
    throw new Error(
      `Assertion failed: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}. ${msg}`
    );
  }
}

const base: SoftwareTimeEntry = {
  id: "e1",
  tenant_id: "t",
  activity_id: "a1",
  project_task_id: null,
  user_id: "me",
  duration_minutes: 60,
  work_date: "2026-12-07",
  notes: null,
  is_billable: true,
  billing_status: "Unreviewed",
  invoice_id: null,
  source: "manual",
  started_at: null,
  stopped_at: null,
  created_at: "2026-12-07T04:00:00",
  updated_at: "2026-12-07T04:00:00",
};
const running: SoftwareTimeEntry = {
  ...base,
  id: "run",
  duration_minutes: null,
  source: "timer",
  started_at: "2026-12-07T04:00:00",
};

// Invoiced is its own status, not "Unreviewed"
assertEqual(normalizeBillingStatus("Invoiced"), "Invoiced", "invoiced kept");
assertEqual(billingBadgeClass("Invoiced"), "invoiced", "invoiced badge");
const invoiced = getTimeEntryActionEligibility({ ...base, billing_status: "Invoiced" }, "me", true);
assertEqual(invoiced.eligibleActions, ["view"], "invoiced time is locked");

// Approve and reject follow the server's rules and the user's permission
assertEqual(
  getTimeEntryActionEligibility(base, "me", true).eligibleActions,
  ["view", "approve_billing", "reject_billing"],
  "unreviewed billable"
);
assertEqual(
  getTimeEntryActionEligibility({ ...base, billing_status: "Approved" }, "me", true).eligibleActions,
  ["view", "reject_billing"],
  "approved can still be rejected"
);
assertEqual(
  getTimeEntryActionEligibility({ ...base, billing_status: "Rejected" }, "me", true).eligibleActions,
  ["view"],
  "rejected is final"
);
assertEqual(getTimeEntryActionEligibility(base, "me", false).eligibleActions, ["view"], "no contract access");
assertEqual(
  getTimeEntryActionEligibility({ ...base, is_billable: false }, "me", true).eligibleActions,
  ["view"],
  "non-billable is not reviewed"
);

// Timers belong to their owner
const teammate = { ...running, id: "other", user_id: "someone-else" };
assertEqual(selectOwnRunningTimer([teammate], "me"), null, "a teammate's timer is not mine");
assertEqual(selectOwnRunningTimer([teammate, running], "ME")?.id, "run", "own timer, any case");
assertEqual(selectOwnRunningTimer([running], null), null, "unknown user owns nothing");
assertEqual(getTimeEntryActionEligibility(running, "me", true).canStopTimer, true, "stop own");
assertEqual(getTimeEntryActionEligibility(teammate, "me", true).canStopTimer, false, "not a teammate's");
assertEqual(getTimeEntryActionEligibility(running, "me", true, false).canStopTimer, false, "no activity access");

// One target per request
assertEqual(parseTimeTarget(encodeTimeTarget("project_task", "p1")), { project_task_id: "p1" }, "project task");
assertEqual(parseTimeTarget(encodeTimeTarget("activity", "a1")), { activity_id: "a1" }, "activity");
assertEqual(parseTimeTarget(""), null, "nothing chosen");

// Naming what an entry is linked to
const lookups: EntryTargetLookups = {
  activityTitles: new Map([["a1", "Fix login"]]),
  activityProjects: new Map([["a1", "proj-a"]]),
  projectTasks: new Map([["p1", { title: "Build API", project_id: "proj-b" }]]),
};
assertEqual(
  describeEntryTarget(base, lookups),
  { kind: "activity", kindLabel: "Activity", title: "Fix login", projectId: "proj-a" },
  "activity entry"
);
assertEqual(
  describeEntryTarget({ ...base, activity_id: null, project_task_id: "p1" }, lookups),
  { kind: "project_task", kindLabel: "Project task", title: "Build API", projectId: "proj-b" },
  "project task entry"
);
assertEqual(
  describeEntryTarget({ ...base, activity_id: null, project_task_id: "gone" }, lookups).title,
  "Project task (name unavailable)",
  "never invents a task name"
);

// Totals use recorded minutes only
assertEqual(
  summarizeTimeEntries([
    base,
    { ...base, id: "e2", is_billable: false, duration_minutes: 30 },
    { ...base, id: "e3", billing_status: "Invoiced", duration_minutes: 15 },
    running,
  ]),
  {
    totalMinutes: 105,
    billableMinutes: 75,
    nonBillableMinutes: 30,
    invoicedMinutes: 15,
    entryCount: 3,
    runningCount: 1,
  },
  "summary"
);

assertEqual(validateManualDuration(0, 0) !== null, true, "zero rejected");
assertEqual(validateManualDuration(24, 0), null, "24 hours allowed");
assertEqual(validateManualDuration(24, 1) !== null, true, "over 24 hours rejected");
assertEqual(toLocalDateInput(new Date(2026, 11, 7, 0, 30)), "2026-12-07", "local calendar date");

// Task lists are followed past the first page
const task = (id: string) => ({ id, title: id }) as ProjectTask;
const offsets: number[] = [];
void loadProjectTaskPages("proj", async (_projectId, { offset }) => {
  offsets.push(offset);
  return offset === 0
    ? Array.from({ length: PROJECT_TASK_PAGE_SIZE }, (_, i) => task(`t${i}`))
    : [task("last")];
}).then((tasks) => {
  assertEqual(offsets, [0, PROJECT_TASK_PAGE_SIZE], "second page requested");
  assertEqual(tasks.length, PROJECT_TASK_PAGE_SIZE + 1, "all tasks kept");
  assertEqual(tasks[tasks.length - 1]?.project_id, "proj", "project stamped on each task");
  console.log("softwareTimeTracking tests passed");
});
