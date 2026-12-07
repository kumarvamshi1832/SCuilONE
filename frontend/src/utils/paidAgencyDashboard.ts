/**
 * Pure helpers for the Paid Agency dashboard. Nothing here reads storage or the network,
 * and nothing here is used when the workspace is Free External Collaboration.
 */
import type {
  CrmActivity,
  CrmOwnPropertyRow,
  CrmPipelineStageCount,
  CrmSiteVisit,
  CrmSourceState,
} from "../types/paidAgencyDashboard";
import { parseApiTimestamp } from "./agencyDashboardInsights";
import { followUpState } from "./siteVisitHelpers";

/**
 * The verified paid boundary: a paid agency tenant signed in through the CRM login,
 * not a dedicated (Free External) agency token.
 */
export function isPaidAgencyWorkspaceMode(
  operatingMode: string | null | undefined,
  hasDedicatedToken: boolean
): boolean {
  return operatingMode === "paid_tenant" && !hasDedicatedToken;
}

export interface LabelCount {
  label: string;
  count: number;
}

/** Counts rows per label, most frequent first; blank labels are grouped as "Unspecified". */
export function countByLabel(values: Array<string | null | undefined>): LabelCount[] {
  const counts = new Map<string, number>();
  for (const value of values) {
    const label = String(value ?? "").trim() || "Unspecified";
    counts.set(label, (counts.get(label) || 0) + 1);
  }
  return Array.from(counts.entries())
    .map(([label, count]) => ({ label, count }))
    .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label));
}

export function countWithStatus(values: Array<string | null | undefined>, status: string): number {
  const wanted = status.trim().toLowerCase();
  return values.filter((value) => String(value ?? "").trim().toLowerCase() === wanted).length;
}

export interface PipelineGroup {
  pipelineName: string;
  total: number;
  stages: Array<{ stageName: string; count: number }>;
}

/** Groups the reports "pipeline" rows by pipeline, keeping the order the API returned. */
export function groupPipelineStages(rows: CrmPipelineStageCount[]): PipelineGroup[] {
  const groups: PipelineGroup[] = [];
  const byName = new Map<string, PipelineGroup>();
  for (const row of rows) {
    const pipelineName = String(row.pipeline_name ?? "").trim() || "Unassigned pipeline";
    const count = Number.isFinite(row.count) ? Number(row.count) : 0;
    let group = byName.get(pipelineName);
    if (!group) {
      group = { pipelineName, total: 0, stages: [] };
      byName.set(pipelineName, group);
      groups.push(group);
    }
    group.total += count;
    group.stages.push({ stageName: String(row.stage_name ?? "").trim() || "Unspecified", count });
  }
  return groups;
}

export interface OwnPropertySummary {
  total: number;
  available: number;
  byStatus: LabelCount[];
  byListingType: LabelCount[];
}

export function summarizeOwnProperties(rows: CrmOwnPropertyRow[]): OwnPropertySummary {
  return {
    total: rows.length,
    available: countWithStatus(
      rows.map((row) => row.status),
      "Available"
    ),
    byStatus: countByLabel(rows.map((row) => row.status)),
    byListingType: countByLabel(rows.map((row) => row.listing_type)),
  };
}

const CLOSED_TASK_STATUSES = new Set(["completed", "cancelled", "canceled", "complete", "done"]);

export interface OpenTask {
  id: string;
  title: string;
  status: string;
  priority: string;
  dueDate: string | null;
  overdue: boolean;
}

/**
 * Open tasks from the "my tasks" list: type Task, not completed or cancelled.
 * Overdue first, then by due date; tasks without a due date come last.
 */
export function selectOpenTasks(activities: CrmActivity[], now: Date = new Date()): OpenTask[] {
  const nowMs = now.getTime();
  return activities
    .filter(
      (activity) =>
        String(activity.activity_type || "").toLowerCase() === "task" &&
        !CLOSED_TASK_STATUSES.has(String(activity.status || "").trim().toLowerCase())
    )
    .map((activity) => {
      const dueMs = parseApiTimestamp(activity.due_date)?.getTime() ?? null;
      return {
        task: {
          id: activity.id,
          title: activity.title,
          status: activity.status,
          priority: activity.priority,
          dueDate: activity.due_date,
          overdue: dueMs !== null && dueMs < nowMs,
        },
        dueMs,
      };
    })
    .sort((a, b) => {
      if (a.dueMs === null && b.dueMs === null) return a.task.title.localeCompare(b.task.title);
      if (a.dueMs === null) return 1;
      if (b.dueMs === null) return -1;
      return a.dueMs - b.dueMs;
    })
    .map((entry) => entry.task);
}

const UPCOMING_VISIT_STATUSES = new Set(["requested", "scheduled", "rescheduled"]);

/** Own-CRM visits still ahead (requested, scheduled or rescheduled), soonest first. */
export function selectUpcomingCrmVisits(visits: CrmSiteVisit[], now: Date = new Date()): CrmSiteVisit[] {
  const nowMs = now.getTime();
  return visits
    .filter((visit) => {
      if (!UPCOMING_VISIT_STATUSES.has(String(visit.status || "").trim().toLowerCase())) return false;
      const startMs = parseApiTimestamp(visit.scheduled_start)?.getTime();
      return typeof startMs === "number" && startMs >= nowMs;
    })
    .sort(
      (a, b) =>
        (parseApiTimestamp(a.scheduled_start)?.getTime() || 0) -
        (parseApiTimestamp(b.scheduled_start)?.getTime() || 0)
    );
}

export interface CrmVisitFollowUp {
  visit: CrmSiteVisit;
  overdue: boolean;
}

/**
 * Visits flagged for follow-up: dated ones first (earliest first), then those without a date.
 * "Overdue" follows the CRM's own rule (`followUpState`): the follow-up day is before today.
 * The backend does not record whether a follow-up was completed.
 */
export function selectVisitFollowUps(visits: CrmSiteVisit[], now: Date = new Date()): CrmVisitFollowUp[] {
  return visits
    .filter((visit) => visit.follow_up_required)
    .map((visit) => ({
      entry: { visit, overdue: followUpState(visit, now) === "overdue" },
      dueMs: parseApiTimestamp(visit.follow_up_date)?.getTime() ?? Number.POSITIVE_INFINITY,
    }))
    .sort((a, b) => (a.dueMs === b.dueMs ? 0 : a.dueMs - b.dueMs))
    .map((item) => item.entry);
}

/** Turns a failed request into a "denied" (HTTP 403) or "error" source state. */
export function sourceStateFromError<T>(reason: unknown, fallback: string): CrmSourceState<T> {
  const response = (reason as { response?: { status?: number; data?: { detail?: unknown } } })?.response;
  const detail = typeof response?.data?.detail === "string" && response.data.detail ? response.data.detail : null;
  if (response?.status === 403) {
    return { status: "denied", message: detail || "Your role does not have access to this data." };
  }
  return { status: "error", message: detail || fallback };
}

/** Whole-number percentage of `part` in `total`; null when there is nothing to divide by. */
export function percentOf(part: number, total: number): number | null {
  if (!Number.isFinite(part) || !Number.isFinite(total) || total <= 0) return null;
  return Math.round((part / total) * 100);
}

/**
 * Applies a reload result. A server or network error keeps the data already shown and marks
 * it stale; a refusal (403) replaces it, so figures the user may no longer see are removed.
 */
export function mergeRefreshedSource<T>(previous: CrmSourceState<T>, next: CrmSourceState<T>): CrmSourceState<T> {
  if (next.status === "error" && previous.status === "ready") return { ...previous, stale: true };
  return next;
}

/* ---- Collaboration data sources loaded by the dashboard ---- */

export type DashboardSourceKey =
  | "summary"
  | "activity"
  | "properties"
  | "commissions"
  | "leads"
  | "requirements"
  | "bookings";

export const DASHBOARD_SOURCE_NAMES: Record<DashboardSourceKey, string> = {
  summary: "agency summary",
  activity: "recent activity",
  properties: "shared properties",
  commissions: "commissions",
  leads: "client leads",
  requirements: "requirements",
  bookings: "booking requests",
};

export type SourceGap = "denied" | "error";

export interface SourceFailure {
  kind: SourceGap;
  /** True when an earlier load succeeded, so older figures are still on screen. */
  hasEarlierData: boolean;
}

export type SourceFailures = Partial<Record<DashboardSourceKey, SourceFailure>>;

/** Records which requests failed in this load. Successful ones are remembered in `loadedBefore`. */
export function readSourceFailures(
  results: Partial<Record<DashboardSourceKey, PromiseSettledResult<unknown>>>,
  loadedBefore: Set<DashboardSourceKey>
): SourceFailures {
  const failures: SourceFailures = {};
  for (const key of Object.keys(results) as DashboardSourceKey[]) {
    const result = results[key];
    if (!result) continue;
    if (result.status === "fulfilled") {
      loadedBefore.add(key);
      continue;
    }
    const denied = sourceStateFromError(result.reason, "").status === "denied";
    failures[key] = { kind: denied ? "denied" : "error", hasEarlierData: loadedBefore.has(key) };
  }
  return failures;
}

/**
 * Set when one of the sources failed and has never loaded, meaning there is nothing to show
 * for it. An empty list must not be presented as "none" in that case.
 */
export function missingDataKind(failures: SourceFailures, ...keys: DashboardSourceKey[]): SourceGap | null {
  const missing = keys
    .map((key) => failures[key])
    .filter((failure): failure is SourceFailure => Boolean(failure) && !failure?.hasEarlierData);
  if (missing.length === 0) return null;
  return missing.some((failure) => failure.kind === "denied") ? "denied" : "error";
}

export function gapLabel(kind: SourceGap): string {
  return kind === "denied" ? "No access" : "Could not load";
}
