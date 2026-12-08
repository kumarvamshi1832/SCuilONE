import type { SoftwareTimeEntry, BillingStatus, TimeEntryTarget } from "../types/softwareTimeEntry";

export type SoftwareTimeAction = "view" | "approve_billing" | "reject_billing" | "stop_timer";

export const BILLING_STATUSES: readonly BillingStatus[] = ["Unreviewed", "Approved", "Rejected", "Invoiced"];

/** The API accepts 1 to 1440 minutes for a manual entry. */
export const MAX_MANUAL_MINUTES = 1440;

export interface TimeEntryActionEligibility {
  canView: boolean;
  canApproveBilling: boolean;
  canRejectBilling: boolean;
  canStopTimer: boolean;
  isBillable: boolean;
  billingStatus: BillingStatus;
  eligibleActions: SoftwareTimeAction[];
}

export function isEntryBillable(entry: SoftwareTimeEntry | any): boolean {
  if (!entry) return false;
  const val = entry.is_billable !== undefined ? entry.is_billable : entry.billable;
  if (typeof val === "boolean") return val;
  if (typeof val === "string") {
    const s = val.trim().toLowerCase();
    return s === "true" || s === "1" || s === "yes";
  }
  if (typeof val === "number") return val === 1;
  return Boolean(val);
}

export function normalizeBillingStatus(status: any): BillingStatus {
  const s = String(status || "").trim().toLowerCase();
  if (s === "approved") return "Approved";
  if (s === "rejected") return "Rejected";
  if (s === "invoiced") return "Invoiced";
  return "Unreviewed";
}

/** CSS modifier of `.sw-badge` for a billing status. */
export function billingBadgeClass(status: any): string {
  switch (normalizeBillingStatus(status)) {
    case "Approved":
      return "accepted";
    case "Rejected":
      return "rejected";
    case "Invoiced":
      return "invoiced";
    default:
      return "under-review";
  }
}

export function isEntryActiveTimer(entry: SoftwareTimeEntry | any): boolean {
  if (!entry) return false;
  const src = String(entry.source || "").trim().toLowerCase();
  return src === "timer" && Boolean(entry.started_at) && !entry.stopped_at;
}


export function isEntryCompleted(entry: SoftwareTimeEntry | any): boolean {
  if (!entry) return false;
  return !isEntryActiveTimer(entry);
}

function sameUser(a: unknown, b: unknown): boolean {
  return Boolean(a && b) && String(a).trim().toLowerCase() === String(b).trim().toLowerCase();
}

/** The signed-in user's own running timer. Teammates' timers never count. */
export function selectOwnRunningTimer(
  entries: SoftwareTimeEntry[],
  currentUserId: string | null | undefined
): SoftwareTimeEntry | null {
  return entries.find((e) => isEntryActiveTimer(e) && sameUser(e.user_id, currentUserId)) ?? null;
}

export function getTimeEntryActionEligibility(
  entry: SoftwareTimeEntry | null | undefined,
  currentUserId?: string | null,
  canUpdateContracts: boolean = true,
  canLogTime: boolean = true
): TimeEntryActionEligibility {
  if (!entry) {
    return {
      canView: false,
      canApproveBilling: false,
      canRejectBilling: false,
      canStopTimer: false,
      isBillable: false,
      billingStatus: "Unreviewed",
      eligibleActions: [],
    };
  }

  const isBillable = isEntryBillable(entry);
  const status = normalizeBillingStatus(entry.billing_status);
  const activeTimer = isEntryActiveTimer(entry);

  const canStopTimer = activeTimer && canLogTime && sameUser(entry.user_id, currentUserId);
  const reviewable = !activeTimer && isBillable && canUpdateContracts;
  const canApproveBilling = reviewable && status === "Unreviewed";
  // Invoiced entries are locked, and a rejected entry is already where Reject would put it.
  const canRejectBilling = reviewable && (status === "Unreviewed" || status === "Approved");

  const eligibleActions: SoftwareTimeAction[] = ["view"];
  if (canStopTimer) eligibleActions.push("stop_timer");
  if (canApproveBilling) eligibleActions.push("approve_billing");
  if (canRejectBilling) eligibleActions.push("reject_billing");

  return {
    canView: true,
    canApproveBilling,
    canRejectBilling,
    canStopTimer,
    isBillable,
    billingStatus: status,
    eligibleActions,
  };
}

/* ------------------------------------------------------------------ what an entry is logged against */

export type TimeTargetKind = "activity" | "project_task";

/** Value of the task `<select>`: both kinds share one list, so the kind travels with the id. */
export function encodeTimeTarget(kind: TimeTargetKind, id: string): string {
  return `${kind}:${id}`;
}

export function parseTimeTarget(value: string): TimeEntryTarget | null {
  const [kind, id] = value.split(":");
  if (!id) return null;
  if (kind === "activity") return { activity_id: id };
  if (kind === "project_task") return { project_task_id: id };
  return null;
}

export interface EntryTargetLookups {
  activityTitles: Map<string, string>;
  activityProjects: Map<string, string>;
  projectTasks: Map<string, { title: string; project_id: string }>;
}

export interface EntryTargetDescription {
  kind: TimeTargetKind;
  kindLabel: "Activity" | "Project task";
  title: string;
  projectId: string | null;
}

/** An entry with both links is shown as project-task work, which is where the server counts it. */
export function describeEntryTarget(
  entry: SoftwareTimeEntry,
  lookups: EntryTargetLookups
): EntryTargetDescription {
  const activityTitle = entry.activity_id ? lookups.activityTitles.get(entry.activity_id) : undefined;
  const activityProject = entry.activity_id ? lookups.activityProjects.get(entry.activity_id) : undefined;

  if (entry.project_task_id) {
    const task = lookups.projectTasks.get(entry.project_task_id);
    return {
      kind: "project_task",
      kindLabel: "Project task",
      title: task?.title ?? activityTitle ?? "Project task (name unavailable)",
      projectId: task?.project_id ?? activityProject ?? null,
    };
  }

  return {
    kind: "activity",
    kindLabel: "Activity",
    title: activityTitle ?? entry.activity_title ?? "Activity (name unavailable)",
    projectId: activityProject ?? null,
  };
}

/* ------------------------------------------------------------------ totals */

export interface TimeSummary {
  totalMinutes: number;
  billableMinutes: number;
  nonBillableMinutes: number;
  invoicedMinutes: number;
  entryCount: number;
  runningCount: number;
}

/** Recorded minutes only: a running timer has no duration until the server stops it. */
export function summarizeTimeEntries(entries: SoftwareTimeEntry[]): TimeSummary {
  const summary: TimeSummary = {
    totalMinutes: 0,
    billableMinutes: 0,
    nonBillableMinutes: 0,
    invoicedMinutes: 0,
    entryCount: 0,
    runningCount: 0,
  };
  entries.forEach((entry) => {
    if (isEntryActiveTimer(entry)) {
      summary.runningCount += 1;
      return;
    }
    const minutes = entry.duration_minutes || 0;
    summary.entryCount += 1;
    summary.totalMinutes += minutes;
    if (isEntryBillable(entry)) summary.billableMinutes += minutes;
    else summary.nonBillableMinutes += minutes;
    if (normalizeBillingStatus(entry.billing_status) === "Invoiced") summary.invoicedMinutes += minutes;
  });
  return summary;
}

/* ------------------------------------------------------------------ manual entry */

export function validateManualDuration(hours: number, minutes: number): string | null {
  const total = hours * 60 + minutes;
  if (!Number.isInteger(total) || total <= 0) return "Total duration must be greater than 0 minutes.";
  if (total > MAX_MANUAL_MINUTES) return "A single entry cannot be longer than 24 hours.";
  return null;
}

/** Today in the user's own timezone (`toISOString()` would give yesterday early in the morning in India). */
export function toLocalDateInput(date: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** Shown beside server totals that only count Activity-linked time (a current API limitation). */
export const DIRECT_TASK_TIME_NOTE =
  "These totals do not include time logged directly on project tasks. For the full figure, filter Time Tracking by this project.";
