import React, { useState, useEffect, useMemo, useCallback, useRef } from "react";
import {
  getTimeEntries,
  createManualTimeEntry,
  startTimer,
  stopTimer,
  approveTimeEntryBilling,
  rejectTimeEntryBilling,
} from "../../services/softwareTimeEntryService";
import { getActivities } from "../../services/activityService";
import { getSoftwareProjects } from "../../services/softwareProjectService";
import { getSoftwareSprints } from "../../services/softwareSprintService";
import { getLookupUsers as getUsers } from "../../services/softwareLookupCache";
import { extractBackendDetail } from "../../services/softwareRequestManager";
import { hasFeaturePermission } from "../../utils/modulePermissions";
import { hasExtraPermission } from "../../utils/extraModulePermissions";
import { useProjectTaskDirectory } from "../../hooks/useProjectTaskDirectory";
import {
  BILLING_STATUSES,
  billingBadgeClass,
  describeEntryTarget,
  encodeTimeTarget,
  isEntryBillable,
  normalizeBillingStatus,
  isEntryActiveTimer,
  isEntryCompleted,
  getTimeEntryActionEligibility,
  parseTimeTarget,
  selectOwnRunningTimer,
  summarizeTimeEntries,
  toLocalDateInput,
  validateManualDuration,
  type EntryTargetLookups,
} from "../../utils/softwareTimeTrackingUtils";

import type {
  SoftwareTimeEntry,
  ManualTimeEntryCreate,
  TimerStartRequest,
} from "../../types/softwareTimeEntry";
import type { DirectoryProjectTask } from "../../utils/softwareProjectTasks";
import type { Activity } from "../../types/activity";
import type { SoftwareProject } from "../../types/softwareProject";
import type { SoftwareSprint } from "../../types/softwareSprint";
import type { User } from "../../types/user";
import { TimeEntryDeleteDialog, TimeEntryEditDialog } from "../../components/software-delivery/TimeEntryManageDialogs";

import "./SoftwareModules.css";
import SoftwareViewToggle, { SoftwareViewMode } from "./SoftwareViewToggle";
import "./SoftwareTimeTracking.css";

/**
 * Safely parse a server datetime string (which may be a naive UTC string from Python datetime.utcnow())
 * ensuring it is evaluated strictly in UTC rather than the browser's local timezone.
 *
 * This eliminates the classic "+05:30" offset bug where a timer starting at 00:00:00 would display
 * "05:30:22" in India or other timezones.
 */
export function parseServerUtcTimestamp(timestampStr: string | null | undefined): number {
  if (!timestampStr) return Date.now();
  let str = String(timestampStr).trim();
  if (/^\d+$/.test(str)) {
    return parseInt(str, 10);
  }
  // Convert standard space-separated datetimes to ISO "T"
  if (str.includes(" ") && !str.includes("T")) {
    str = str.replace(" ", "T");
  }
  // If the ISO string lacks a timezone specifier ('Z', '+HH:MM', '-HH:MM'), append 'Z'
  const hasTimezone = /[zZ]$|[+-]\d{2}(?::?\d{2})?$/.test(str);
  if (!hasTimezone) {
    str = str + "Z";
  }
  const parsed = new Date(str).getTime();
  return isNaN(parsed) ? Date.now() : parsed;
}

/**
 * Format elapsed seconds into HH:MM:SS format
 * e.g. 0 -> 00:00:00, 75 -> 00:01:15, 3661 -> 01:01:01
 */
export function formatDurationSeconds(totalSeconds: number): string {
  const safeSec = Math.max(0, Math.floor(totalSeconds));
  const hrs = Math.floor(safeSec / 3600);
  const mins = Math.floor((safeSec % 3600) / 60);
  const secs = safeSec % 60;
  return `${String(hrs).padStart(2, "0")}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

/**
 * Format total minutes into human-readable representation
 * e.g. 90 -> "1h 30m", 45 -> "45m"
 */
function formatMinutes(minutes: number | null | undefined): string {
  if (!minutes || minutes < 0) return "0m";
  const hrs = Math.floor(minutes / 60);
  const mins = minutes % 60;
  if (hrs > 0 && mins > 0) return `${hrs}h ${mins}m`;
  if (hrs > 0) return `${hrs}h`;
  return `${mins}m`;
}

/**
 * Format an entry duration for the table display:
 * Shows exact seconds (e.g. 12m 35s) if start and stop timestamps are present,
 * or fall back to standard minutes format.
 */
export function formatEntryDuration(
  durationMinutes: number | null | undefined,
  startedAt?: string | null,
  stoppedAt?: string | null
): string {
  if (startedAt && stoppedAt) {
    const startMs = parseServerUtcTimestamp(startedAt);
    const stopMs = parseServerUtcTimestamp(stoppedAt);
    const totalSecs = Math.max(0, Math.floor((stopMs - startMs) / 1000));
    const hrs = Math.floor(totalSecs / 3600);
    const mins = Math.floor((totalSecs % 3600) / 60);
    const secs = totalSecs % 60;
    if (hrs > 0) return `${hrs}h ${mins}m ${secs}s`;
    if (mins > 0) return `${mins}m ${secs}s`;
    return `${secs}s`;
  }
  return formatMinutes(durationMinutes);
}

/**
 * Elapsed time of the running timer, derived from its start timestamp. Keeps its own
 * once-a-second state so the page around it does not re-render while a timer runs.
 */
function LiveTimerText({ startedAt }: { startedAt: string | null | undefined }) {
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    if (!startedAt) {
      setSeconds(0);
      return;
    }
    const startMs = parseServerUtcTimestamp(startedAt);
    const update = () => setSeconds(Math.max(0, Math.floor((Date.now() - startMs) / 1000)));
    update();
    // 500ms keeps second rollovers accurate without drift
    const intervalId = window.setInterval(update, 500);
    return () => window.clearInterval(intervalId);
  }, [startedAt]);

  return <>{formatDurationSeconds(seconds)}</>;
}

/** Task choices for the timer bar and the manual form: project tasks first, then Activity tasks. */
function TaskOptions({
  projectTasks,
  activityTasks,
  activityLabel,
}: {
  projectTasks: DirectoryProjectTask[];
  activityTasks: Activity[];
  activityLabel: (activity: Activity) => string;
}) {
  return (
    <>
      {projectTasks.length > 0 && (
        <optgroup label="Project tasks">
          {projectTasks.map((task) => (
            <option key={task.id} value={encodeTimeTarget("project_task", task.id)}>
              {task.title}
              {task.status === "Completed" || task.status === "Cancelled" ? ` (${task.status})` : ""}
            </option>
          ))}
        </optgroup>
      )}
      {activityTasks.length > 0 && (
        <optgroup label="Activity tasks">
          {activityTasks.map((activity) => (
            <option key={activity.id} value={encodeTimeTarget("activity", activity.id)}>
              {activityLabel(activity)}
            </option>
          ))}
        </optgroup>
      )}
    </>
  );
}

const emptyManualForm = (projectId = "", target = "") => ({
  project_id: projectId,
  target,
  hours: 1,
  minutes: 0,
  work_date: toLocalDateInput(),
  notes: "",
  is_billable: true,
});

export default function SoftwareTimeTracking() {
  // Display gating only; the server re-checks every request.
  const canLogTime = useMemo(() => hasExtraPermission("activity.update"), []);
  const canReviewBilling = useMemo(() => hasFeaturePermission("software_contract.update"), []);
  const canDeleteTime = useMemo(() => hasFeaturePermission("activity.delete"), []);

  // Retrieve current logged in user ID to accurately map team vs personal active timers
  const currentUserId = useMemo(() => {
    try {
      const userStr = sessionStorage.getItem("user") || localStorage.getItem("user");
      if (userStr) {
        const u = JSON.parse(userStr);
        return u.id || u.user_id || null;
      }
    } catch {}
    return null;
  }, []);

  const [entries, setEntries] = useState<SoftwareTimeEntry[]>([]);
  const [activities, setActivities] = useState<Activity[]>([]);
  const [projects, setProjects] = useState<SoftwareProject[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [sprints, setSprints] = useState<SoftwareSprint[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [searchTerm, setSearchTerm] = useState("");
  const [projectFilter, setProjectFilter] = useState("");
  const [viewMode, setViewMode] = useState<SoftwareViewMode>(
    () => (localStorage.getItem("software_time_tracking_view_mode") as SoftwareViewMode) || "grid"
  );

  const handleViewModeChange = (mode: SoftwareViewMode) => {
    setViewMode(mode);
    try {
      localStorage.setItem("software_time_tracking_view_mode", mode);
    } catch {
      // ignore
    }
  };
  const [billingStatusFilter, setBillingStatusFilter] = useState<string>("");
  const [billableFilter, setBillableFilter] = useState<string>("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");

  const [projectTaskFilter, setProjectTaskFilter] = useState("");
  const [userFilter, setUserFilter] = useState("");
  // Entry ids the server returns for the selected project / task.
  const [scope, setScope] = useState<{ key: string; ids: Set<string> } | null>(null);
  const [scopeError, setScopeError] = useState<string | null>(null);
  const [entriesVersion, setEntriesVersion] = useState(0);

  // Problems with supporting lists or a background refresh; the page stays usable.
  const [referenceErrors, setReferenceErrors] = useState<string[]>([]);
  const [refreshError, setRefreshError] = useState<string | null>(null);

  // Quick Live Timer Bar inputs
  const [timerSelectedProjectId, setTimerSelectedProjectId] = useState<string>("");
  const [timerTarget, setTimerTarget] = useState("");
  // Read by the loader, which must not preselect a task once a project has been chosen.
  const timerProjectChosen = useRef(false);
  const [timerNotes, setTimerNotes] = useState("");
  const [timerIsBillable, setTimerIsBillable] = useState(true);
  const [timerStarting, setTimerStarting] = useState(false);
  const [timerStopping, setTimerStopping] = useState(false);

  // Manual Time Log Modal
  const [isManualModalOpen, setIsManualModalOpen] = useState(false);
  const [manualSubmitting, setManualSubmitting] = useState(false);
  const [manualError, setManualError] = useState<string | null>(null);
  const [manualForm, setManualForm] = useState(() => emptyManualForm());

  // Action status banner
  const [actionMessage, setActionMessage] = useState<{ text: string; type: "success" | "error" | "info" } | null>(null);

  // Three-dot Action Menu Dropdown State
  const [openActionId, setOpenActionId] = useState<string | null>(null);
  const [activeActionEntry, setActiveActionEntry] = useState<SoftwareTimeEntry | null>(null);
  const [dropdownPos, setDropdownPos] = useState<{
    top?: number;
    bottom?: number;
    left: number;
    openUp: boolean;
  } | null>(null);
  const triggerRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const actionsRef = useRef<HTMLDivElement | null>(null);

  // Billing Approve / Reject Confirmation Modal State
  const [review, setReview] = useState<{ entry: SoftwareTimeEntry; action: "approve" | "reject" } | null>(null);
  const [isSubmittingReview, setIsSubmittingReview] = useState(false);
  const [reviewError, setReviewError] = useState<string | null>(null);

  // View Time Entry Modal State
  const [viewingEntry, setViewingEntry] = useState<SoftwareTimeEntry | null>(null);

  // Edit / delete a logged entry (PATCH / DELETE /software-time-entries/{id})
  const [editingEntry, setEditingEntry] = useState<SoftwareTimeEntry | null>(null);
  const [deletingEntry, setDeletingEntry] = useState<SoftwareTimeEntry | null>(null);

  // Time entries are re-read after every change; only the newest response is applied.
  const entriesRequest = useRef(0);
  const loadEntries = useCallback(async (isSilent = false) => {
    const request = ++entriesRequest.current;
    if (!isSilent) {
      setLoading(true);
      setError(null);
    }
    try {
      // A refresh after a change must not reuse a request that started before it.
      const data = await getTimeEntries(undefined, { forceRetry: isSilent });
      if (request !== entriesRequest.current) return;
      setEntries(Array.isArray(data) ? data : []);
      setEntriesVersion((version) => version + 1);
      setError(null);
      setRefreshError(null);
    } catch (err: any) {
      if (request !== entriesRequest.current) return;
      const detail = err?.message || "Failed to load time entries from server";
      if (isSilent) setRefreshError(`Time entries could not be refreshed: ${detail}`);
      else setError(detail);
    } finally {
      if (request === entriesRequest.current) setLoading(false);
    }
  }, []);

  // Supporting lists. A failure is reported, never passed off as an empty list.
  const loadReferences = useCallback(async () => {
    const failures: string[] = [];
    const read = async <T,>(label: string, request: () => Promise<T[]>, apply: (rows: T[]) => void) => {
      try {
        const rows = await request();
        apply(Array.isArray(rows) ? rows : []);
      } catch (err) {
        failures.push(`${label}: ${extractBackendDetail(err)}`);
      }
    };

    await Promise.all([
      read("Activity tasks", getActivities, (rows) => {
        setActivities(rows);
        // Pre-select the first task, keeping any choice the user has already made.
        const firstTask = rows.find((a) => (a.activity_type || "").toLowerCase() === "task");
        if (firstTask && !timerProjectChosen.current) {
          setTimerTarget((current) => current || encodeTimeTarget("activity", firstTask.id));
        }
      }),
      read("Projects", () => getSoftwareProjects(), setProjects),
      read("Team members", getUsers, setUsers),
      read("Sprints", () => getSoftwareSprints(), setSprints),
    ]);
    setReferenceErrors(failures);
  }, []);

  useEffect(() => {
    void loadEntries(false);
    void loadReferences();
  }, [loadEntries, loadReferences]);

  useEffect(() => {
    const handleSoftwareDataChanged = (e: any) => {
      const moduleKey = e?.detail?.moduleKey;
      if (!moduleKey || moduleKey === "software_time_entries") {
        void loadEntries(true);
      }
    };
    window.addEventListener("scuilone:software_data_changed", handleSoftwareDataChanged);
    return () => {
      window.removeEventListener("scuilone:software_data_changed", handleSoftwareDataChanged);
    };
  }, [loadEntries]);

  // Project and task filters are answered by the server, which knows both kinds of link.
  const scopeKey = projectFilter ? `${projectFilter}|${projectTaskFilter}` : "";
  useEffect(() => {
    if (!projectFilter) {
      setScope(null);
      setScopeError(null);
      return;
    }
    let cancelled = false;
    getTimeEntries(
      { project_id: projectFilter, project_task_id: projectTaskFilter || undefined },
      { forceRetry: true }
    )
      .then((rows) => {
        if (cancelled) return;
        setScope({ key: scopeKey, ids: new Set(rows.map((row) => row.id)) });
        setScopeError(null);
      })
      .catch((err: any) => {
        if (cancelled) return;
        setScope(null);
        setScopeError(err?.message || "Failed to filter time entries");
      });
    return () => {
      cancelled = true;
    };
  }, [projectFilter, projectTaskFilter, scopeKey, entriesVersion]);

  // Lookup maps
  const activityMap = useMemo(() => new Map(activities.map((a) => [a.id, a.title])), [activities]);
  const userMap = useMemo(() => new Map(users.map((u) => [u.id, u.full_name])), [users]);
  const projectMap = useMemo(() => new Map(projects.map((p) => [p.id, p.name])), [projects]);

  // Sprint to Software Project map
  const sprintProjectMap = useMemo(
    () => new Map(sprints.map((s) => [s.id, s.software_project_id])),
    [sprints]
  );

  // Activity to Software Project map (extracted from related_records, supporting both direct project links and sprint-associated tasks)
  const activityProjectMap = useMemo(() => {
    const map = new Map<string, string>();
    activities.forEach((act) => {
      if (act.related_records && Array.isArray(act.related_records)) {
        const directLink = act.related_records.find((r) => r.module === "software_project");
        if (directLink && directLink.record_id) {
          map.set(act.id, directLink.record_id);
          return;
        }
        const sprintLink = act.related_records.find((r) => r.module === "software_sprint");
        if (sprintLink && sprintLink.record_id && sprintProjectMap.has(sprintLink.record_id)) {
          map.set(act.id, sprintProjectMap.get(sprintLink.record_id)!);
        }
      }
    });
    return map;
  }, [activities, sprintProjectMap]);

  // Project tasks: for the pickers, and to name the entries logged against them.
  const projectIds = useMemo(() => projects.map((p) => p.id), [projects]);
  const entryTaskIds = useMemo(
    () => entries.flatMap((e) => (e.project_task_id ? [e.project_task_id] : [])),
    [entries]
  );
  const taskDirectory = useProjectTaskDirectory(
    projectIds,
    [timerSelectedProjectId, manualForm.project_id, projectFilter],
    entryTaskIds
  );

  const targetLookups = useMemo<EntryTargetLookups>(
    () => ({
      activityTitles: activityMap,
      activityProjects: activityProjectMap,
      projectTasks: taskDirectory.taskMap,
    }),
    [activityMap, activityProjectMap, taskDirectory.taskMap]
  );

  // The signed-in user's own running timer, from the server's records
  const runningEntry = useMemo(() => selectOwnRunningTimer(entries, currentUserId), [entries, currentUserId]);

  // The ticking clock lives in <LiveTimerText>, so each second redraws only that text and not
  // the whole page with all its rows.
  const runningStartedAt = runningEntry?.started_at ?? null;

  // Close actions dropdown on outside click, escape, scroll or resize
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (actionsRef.current && !actionsRef.current.contains(e.target as Node)) {
        setOpenActionId(null);
        setActiveActionEntry(null);
        setDropdownPos(null);
      }
    };
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpenActionId(null);
        setActiveActionEntry(null);
        setDropdownPos(null);
      }
    };
    const handleScrollOrResize = () => {
      setOpenActionId(null);
      setActiveActionEntry(null);
      setDropdownPos(null);
    };

    if (openActionId) {
      document.addEventListener("mousedown", handleClickOutside);
      document.addEventListener("keydown", handleEscape);
      window.addEventListener("scroll", handleScrollOrResize, true);
      window.addEventListener("resize", handleScrollOrResize);
    }
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleEscape);
      window.removeEventListener("scroll", handleScrollOrResize, true);
      window.removeEventListener("resize", handleScrollOrResize);
    };
  }, [openActionId]);

  // Toggle three-dot actions menu with boundary & clipping protection
  const toggleActions = (entry: SoftwareTimeEntry) => {
    if (openActionId === entry.id) {
      setOpenActionId(null);
      setActiveActionEntry(null);
      setDropdownPos(null);
      return;
    }
    const btn = triggerRefs.current[entry.id];
    if (btn) {
      const rect = btn.getBoundingClientRect();
      const menuWidth = 225;
      const menuHeight = 360;
      const spaceBelow = window.innerHeight - rect.bottom;
      const spaceAbove = rect.top;
      const openUp = spaceBelow < menuHeight + 12 && spaceAbove > menuHeight;

      let left = rect.right - menuWidth;
      if (left < 10) {
        left = Math.max(10, rect.left);
      }
      if (left + menuWidth > window.innerWidth - 10) {
        left = Math.max(10, window.innerWidth - menuWidth - 10);
      }

      setDropdownPos({
        // Keep the whole menu on screen even when it fits neither below nor above
        top: openUp ? undefined : Math.round(Math.max(8, Math.min(rect.bottom + 6, window.innerHeight - menuHeight - 8))),
        bottom: openUp ? Math.round(window.innerHeight - rect.top + 6) : undefined,
        left: Math.round(left),
        openUp,
      });
    }
    setOpenActionId(entry.id);
    setActiveActionEntry(entry);
  };

  // The server only accepts time on Activities of type "Task".
  const activityTasksFor = useCallback(
    (projectId: string) =>
      activities.filter(
        (a) =>
          (a.activity_type || "").toLowerCase() === "task" &&
          (!projectId || activityProjectMap.get(a.id) === projectId)
      ),
    [activities, activityProjectMap]
  );

  const activityOptionLabel = useCallback(
    (activity: Activity) => {
      const pId = activityProjectMap.get(activity.id);
      const pName = pId ? projectMap.get(pId) : null;
      return pName ? `[${pName}] ${activity.title}` : activity.title;
    },
    [activityProjectMap, projectMap]
  );

  // A project task carries its own billable default; the user can still change it.
  const billableDefaultFor = (value: string, current: boolean) => {
    const target = parseTimeTarget(value);
    const task = target?.project_task_id ? taskDirectory.taskMap.get(target.project_task_id) : undefined;
    return task ? task.is_billable : current;
  };

  // Filtered table entries
  const filteredEntries = useMemo(() => {
    // While the server is still answering a new project / task filter, show nothing rather than everything.
    if (projectFilter && scope?.key !== scopeKey) return [];
    return entries.filter((item) => {
      const status = normalizeBillingStatus(item.billing_status);
      const billable = isEntryBillable(item);

      if (billingStatusFilter && status !== billingStatusFilter) return false;
      if (billableFilter !== "") {
        const wantBillable = billableFilter === "true";
        if (billable !== wantBillable) return false;
      }
      if (fromDate && item.work_date < fromDate) return false;
      if (toDate && item.work_date > toDate) return false;
      if (userFilter && item.user_id !== userFilter) return false;
      if (projectFilter && !scope?.ids.has(item.id)) return false;

      if (searchTerm) {
        const q = searchTerm.toLowerCase();
        const target = describeEntryTarget(item, targetLookups);
        const taskTitle = target.title.toLowerCase();
        const userName = (userMap.get(item.user_id) || item.user_name || "").toLowerCase();
        const projName = target.projectId ? (projectMap.get(target.projectId) || "").toLowerCase() : "";
        const notes = (item.notes || "").toLowerCase();

        if (!taskTitle.includes(q) && !userName.includes(q) && !projName.includes(q) && !notes.includes(q)) {
          return false;
        }
      }
      return true;
    });
  }, [
    entries,
    billingStatusFilter,
    billableFilter,
    fromDate,
    toDate,
    userFilter,
    projectFilter,
    scope,
    scopeKey,
    searchTerm,
    targetLookups,
    userMap,
    projectMap,
  ]);

  const scopeLoading = Boolean(projectFilter) && scope?.key !== scopeKey && !scopeError;
  const projectSummary = useMemo(
    () => (projectFilter ? summarizeTimeEntries(filteredEntries) : null),
    [projectFilter, filteredEntries]
  );

  // People who actually have entries, for the user filter
  const entryUsers = useMemo(() => {
    const ids = Array.from(new Set(entries.map((e) => e.user_id)));
    return ids
      .map((id) => ({
        id,
        name: userMap.get(id) || (id === currentUserId ? "Me" : `User ${id.slice(0, 8)}`),
      }))
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [entries, userMap, currentUserId]);

  const filtersActive = Boolean(
    searchTerm || projectFilter || userFilter || billingStatusFilter || billableFilter || fromDate || toDate
  );

  // KPI Calculations derived from authoritative backend entries
  const stats = useMemo(() => {
    let totalMins = 0;
    let billableMins = 0;
    let nonBillableMins = 0;
    let unreviewedCount = 0;

    entries.forEach((e) => {
      // Completed duration in minutes
      const dur = e.duration_minutes || 0;
      totalMins += dur;

      const billable = isEntryBillable(e);
      const status = normalizeBillingStatus(e.billing_status);
      const isCompleted = isEntryCompleted(e);

      if (billable) {
        billableMins += dur;
        if (status === "Unreviewed" && isCompleted) {
          unreviewedCount++;
        }
      } else {
        nonBillableMins += dur;
      }
    });

    return {
      totalHours: (totalMins / 60).toFixed(1),
      billableHours: (billableMins / 60).toFixed(1),
      nonBillableHours: (nonBillableMins / 60).toFixed(1),
      unreviewedCount,
    };
  }, [entries]);

  // State updates land after the next render; this ref stops a second start in the meantime.
  const startInFlight = useRef(false);

  // Handle Start Live Timer
  const handleStartTimer = async () => {
    if (startInFlight.current || runningEntry || !canLogTime) return;

    const target = parseTimeTarget(timerTarget);
    if (!target) {
      setActionMessage({ text: "Please select a task to start the live timer.", type: "error" });
      return;
    }

    startInFlight.current = true;
    setTimerStarting(true);
    setActionMessage(null);

    try {
      const payload: TimerStartRequest = {
        ...target,
        notes: timerNotes.trim() || undefined,
        is_billable: timerIsBillable,
      };

      const newEntry = await startTimer(payload);

      // Confirm success: store new entry in state and start timer from 0 seconds
      setEntries((prev) => [newEntry, ...prev.filter((e) => e.id !== newEntry.id)]);
      setTimerNotes("");

      const taskName = describeEntryTarget(newEntry, targetLookups).title;
      setActionMessage({
        text: `Live timer started for "${taskName}". Counting in real time.`,
        type: "success",
      });
    } catch (err: any) {
      setActionMessage({
        text: err?.message || "Failed to start live timer",
        type: "error",
      });
      // A 409 means a timer is already running elsewhere: fetch it so it can be stopped.
      void loadEntries(true);
    } finally {
      startInFlight.current = false;
      setTimerStarting(false);
    }
  };

  // Handle Stop Live Timer
  const handleStopTimer = async (targetEntryId?: string | React.MouseEvent) => {
    const idToStop = (typeof targetEntryId === "string" ? targetEntryId : undefined) || runningEntry?.id;
    if (!idToStop || timerStopping || !canLogTime) return;

    setTimerStopping(true);
    setActionMessage(null);

    try {
      const stopped = await stopTimer(idToStop);

      // Update entries with backend calculated duration
      setEntries((prev) => prev.map((e) => (e.id === stopped.id ? stopped : e)));

      const loggedFormatted = formatEntryDuration(
        stopped.duration_minutes,
        stopped.started_at,
        stopped.stopped_at
      );

      setActionMessage({
        text: `Live timer stopped. Logged ${loggedFormatted} (${stopped.duration_minutes || 1} min recorded).`,
        type: "success",
      });
    } catch (err: any) {
      setActionMessage({
        text: err?.message || "Failed to stop live timer",
        type: "error",
      });
      void loadEntries(true);
    } finally {
      setTimerStopping(false);
    }
  };

  const closeActionMenu = () => {
    setOpenActionId(null);
    setActiveActionEntry(null);
    setDropdownPos(null);
  };

  // Open Approve / Reject Confirmation Dialog
  const openReview = (entry: SoftwareTimeEntry, action: "approve" | "reject") => {
    setReviewError(null);
    setReview({ entry, action });
    closeActionMenu();
  };

  const closeReview = () => {
    if (isSubmittingReview) return;
    setReview(null);
    setReviewError(null);
  };

  // Submit the confirmed billing decision
  const handleConfirmReview = async () => {
    if (!review || isSubmittingReview) return;

    setIsSubmittingReview(true);
    setReviewError(null);

    const approving = review.action === "approve";
    try {
      const request = approving ? approveTimeEntryBilling : rejectTimeEntryBilling;
      const updated = await request(review.entry.id);
      setEntries((prev) => prev.map((e) => (e.id === updated.id ? updated : e)));
      setActionMessage({
        text: approving
          ? "Time entry approved for client contract invoicing."
          : "Billing rejected. This time entry will not be invoiced.",
        type: "success",
      });
      setReview(null);
    } catch (err: any) {
      const errorDetail = err?.message || `Failed to ${review.action} billing`;
      setReviewError(errorDetail);
      setActionMessage({
        text: errorDetail,
        type: "error",
      });
      void loadEntries(true);
    } finally {
      setIsSubmittingReview(false);
    }
  };

  const openManualModal = () => {
    setManualError(null);
    // Start from what the timer bar has selected, without discarding a half-filled form.
    if (!manualForm.target) {
      setManualForm((prev) => ({
        ...prev,
        project_id: timerSelectedProjectId,
        target: timerTarget,
        is_billable: billableDefaultFor(timerTarget, prev.is_billable),
      }));
    }
    setIsManualModalOpen(true);
  };

  // Handle Manual Log Submission
  const handleManualSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setManualError(null);

    if (manualSubmitting || !canLogTime) return;

    const durationError = validateManualDuration(Number(manualForm.hours), Number(manualForm.minutes));
    if (durationError) {
      setManualError(durationError);
      return;
    }
    const target = parseTimeTarget(manualForm.target);
    if (!target) {
      setManualError("Please select a task.");
      return;
    }

    setManualSubmitting(true);
    try {
      const payload: ManualTimeEntryCreate = {
        ...target,
        duration_minutes: Number(manualForm.hours) * 60 + Number(manualForm.minutes),
        work_date: manualForm.work_date,
        notes: manualForm.notes.trim() || undefined,
        is_billable: manualForm.is_billable,
      };

      const created = await createManualTimeEntry(payload);
      setEntries((prev) => [created, ...prev]);
      setIsManualModalOpen(false);
      setActionMessage({
        text: `Manual time log of ${formatMinutes(created.duration_minutes || 0)} recorded successfully.`,
        type: "success",
      });

      // Keep the same project and task for the next log; clear the rest
      setManualForm(emptyManualForm(manualForm.project_id, manualForm.target));
    } catch (err: any) {
      setManualError(err?.message || "Failed to record manual time entry");
    } finally {
      setManualSubmitting(false);
    }
  };

  // Running entry details
  const runningTarget = runningEntry ? describeEntryTarget(runningEntry, targetLookups) : null;
  const runningProjectName = runningTarget?.projectId ? projectMap.get(runningTarget.projectId) : null;

  // Pickers: project tasks of the chosen project, plus the matching Activity tasks
  const timerProjectTasks = taskDirectory.tasksByProject[timerSelectedProjectId] ?? [];
  const timerTasksLoading =
    Boolean(timerSelectedProjectId) &&
    !taskDirectory.tasksByProject[timerSelectedProjectId] &&
    !taskDirectory.errorsByProject[timerSelectedProjectId];
  const manualProjectTasks = taskDirectory.tasksByProject[manualForm.project_id] ?? [];
  const manualTasksLoading =
    Boolean(manualForm.project_id) &&
    !taskDirectory.tasksByProject[manualForm.project_id] &&
    !taskDirectory.errorsByProject[manualForm.project_id];
  const filterProjectTasks = taskDirectory.tasksByProject[projectFilter] ?? [];
  const taskErrorProjects = Object.keys(taskDirectory.errorsByProject);

  const loadProblems = [
    ...referenceErrors,
    ...(refreshError ? [refreshError] : []),
    ...taskErrorProjects.map(
      (id) => `Tasks of ${projectMap.get(id) || "a project"}: ${taskDirectory.errorsByProject[id]}`
    ),
  ];

  const retryLoading = () => {
    void loadReferences();
    void loadEntries(true);
    taskErrorProjects.forEach(taskDirectory.reload);
  };

  return (
    <div className="sw-module-page">
      {/* Header */}
      <div className="sw-module-header">
        <div className="sw-module-title-box">
          <h1>
            Software Time Tracking
            <span className="sw-count-badge">{entries.length} Entries</span>
          </h1>
          <p>Real-time engineering timers, manual work logs, billable status, and client contract approvals.</p>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
          <SoftwareViewToggle viewMode={viewMode} onViewModeChange={handleViewModeChange} />
          {canLogTime && (
            <button className="sw-btn-primary" onClick={openManualModal}>
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.5">
                <line x1="12" y1="5" x2="12" y2="19" />
                <line x1="5" y1="12" x2="19" y2="12" />
              </svg>
              Log Manual Time
            </button>
          )}
        </div>
      </div>

      {/* Action Notification Banner */}
      {actionMessage && (
        <div
          style={{
            position: "sticky",
            top: "12px",
            zIndex: 1000,
            boxShadow: "0 4px 16px rgba(0, 0, 0, 0.2)",
            marginBottom: "18px",
            padding: "12px 18px",
            borderRadius: "8px",
            fontSize: "0.88rem",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            background:
              actionMessage.type === "success"
                ? "rgba(16, 185, 129, 0.15)"
                : actionMessage.type === "info"
                ? "rgba(14, 165, 233, 0.15)"
                : "rgba(239, 68, 68, 0.15)",
            border: `1px solid ${
              actionMessage.type === "success"
                ? "rgba(16, 185, 129, 0.3)"
                : actionMessage.type === "info"
                ? "rgba(14, 165, 233, 0.3)"
                : "rgba(239, 68, 68, 0.3)"
            }`,
            color:
              actionMessage.type === "success"
                ? "#10b981"
                : actionMessage.type === "info"
                ? "#0284c7"
                : "#ef4444",
          }}
        >
          <span>{actionMessage.text}</span>
          <button
            onClick={() => setActionMessage(null)}
            style={{ background: "none", border: "none", color: "inherit", cursor: "pointer", fontWeight: "bold" }}
          >
            ✕
          </button>
        </div>
      )}

      {loadProblems.length > 0 && (
        <div className="sw-tt-warning" role="alert">
          <div>
            <strong>Some data could not be loaded.</strong>
            <ul>
              {loadProblems.map((problem) => (
                <li key={problem}>{problem}</li>
              ))}
            </ul>
          </div>
          <button type="button" className="sw-btn-secondary" onClick={retryLoading}>
            Retry
          </button>
        </div>
      )}

      {/* KPI Stats Cards */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
          gap: "16px",
          marginBottom: "24px",
        }}
      >
        <div className="sw-table-card" style={{ padding: "18px 20px" }}>
          <div style={{ fontSize: "0.78rem", color: "#64748b", textTransform: "uppercase", fontWeight: 600 }}>
            Total Logged
          </div>
          <div style={{ fontSize: "1.8rem", fontWeight: 700, color: "#0ea5e9", marginTop: "4px" }}>
            {stats.totalHours} hrs
          </div>
          <div style={{ fontSize: "0.75rem", color: "#94a3b8", marginTop: "2px" }}>All logged work records</div>
        </div>

        <div className="sw-table-card" style={{ padding: "18px 20px" }}>
          <div style={{ fontSize: "0.78rem", color: "#64748b", textTransform: "uppercase", fontWeight: 600 }}>
            Billable Hours
          </div>
          <div style={{ fontSize: "1.8rem", fontWeight: 700, color: "#10b981", marginTop: "4px" }}>
            {stats.billableHours} hrs
          </div>
          <div style={{ fontSize: "0.75rem", color: "#94a3b8", marginTop: "2px" }}>Client billable work</div>
        </div>

        <div className="sw-table-card" style={{ padding: "18px 20px" }}>
          <div style={{ fontSize: "0.78rem", color: "#64748b", textTransform: "uppercase", fontWeight: 600 }}>
            Non-Billable Hours
          </div>
          <div style={{ fontSize: "1.8rem", fontWeight: 700, color: "#f59e0b", marginTop: "4px" }}>
            {stats.nonBillableHours} hrs
          </div>
          <div style={{ fontSize: "0.75rem", color: "#94a3b8", marginTop: "2px" }}>Internal / Non-contract work</div>
        </div>

        <div className="sw-table-card" style={{ padding: "18px 20px" }}>
          <div style={{ fontSize: "0.78rem", color: "#64748b", textTransform: "uppercase", fontWeight: 600 }}>
            Unreviewed Entries
          </div>
          <div style={{ fontSize: "1.8rem", fontWeight: 700, color: "#818cf8", marginTop: "4px" }}>
            {stats.unreviewedCount}
          </div>
          <div style={{ fontSize: "0.75rem", color: "#94a3b8", marginTop: "2px" }}>Awaiting billing review</div>
        </div>
      </div>

      {/* ─── REAL-TIME WORK TIMER CARD ─── */}
      <div className={`sw-timer-card ${runningEntry ? "is-active" : ""}`}>
        <div className="sw-timer-header">
          <div>
            <h3 className="sw-timer-status-title">
              <span className={`sw-timer-dot ${runningEntry ? "active" : ""}`} />
              {runningEntry ? "Live Timer Active" : canLogTime ? "Start Live Work Timer" : "Live Work Timer"}
            </h3>
            {runningEntry ? (
              <div className="sw-active-timer-details">
                <span style={{ fontWeight: 600, color: "inherit" }}>{runningTarget?.title}</span>
                <span className="sw-timer-badge project">{runningTarget?.kindLabel}</span>
                {runningProjectName && (
                  <span className="sw-timer-badge project">📁 {runningProjectName}</span>
                )}
                <span className={`sw-timer-badge ${runningEntry.is_billable ? "billable" : "non-billable"}`}>
                  {runningEntry.is_billable ? "✓ Billable" : "○ Non-Billable"}
                </span>
                {runningEntry.notes && (
                  <span style={{ color: "#94a3b8", fontStyle: "italic", fontSize: "0.82rem" }}>
                    "{runningEntry.notes}"
                  </span>
                )}
              </div>
            ) : (
              <p style={{ margin: "4px 0 0", fontSize: "0.85rem", color: "#64748b" }}>
                {canLogTime
                  ? "Select a project to see its tasks, or pick an Activity task, then start the timer."
                  : "You can view logged time. Starting timers needs activity update access."}
              </p>
            )}
          </div>

          {/* Clock & Action Area */}
          {runningEntry ? (
            <div style={{ display: "flex", alignItems: "center", gap: "16px", flexWrap: "wrap" }}>
              <div className="sw-digital-timer" title="Elapsed Time (HH:MM:SS)">
                <LiveTimerText startedAt={runningStartedAt} />
              </div>
              <button
                className="sw-timer-btn-stop"
                onClick={handleStopTimer}
                disabled={timerStopping || !canLogTime}
                title="Stop timer and record worked time"
              >
                {timerStopping ? (
                  <>
                    <span className="sw-spinner" /> Stopping...
                  </>
                ) : (
                  <>
                    <svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor">
                      <rect x="6" y="6" width="12" height="12" rx="2" />
                    </svg>
                    Stop Timer
                  </>
                )}
              </button>
            </div>
          ) : canLogTime ? (
            <div className="sw-timer-start-bar">
              {/* Project: loads that project's tasks */}
              {projects.length > 0 && (
                <select
                  className="sw-timer-select"
                  style={{ maxWidth: "180px" }}
                  value={timerSelectedProjectId}
                  onChange={(e) => {
                    setTimerSelectedProjectId(e.target.value);
                    timerProjectChosen.current = Boolean(e.target.value);
                    // The previous task may not belong to this project
                    setTimerTarget("");
                  }}
                  disabled={timerStarting}
                  aria-label="Software project"
                >
                  <option value="">All Projects</option>
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              )}

              {/* Task Selector */}
              <select
                className="sw-timer-select"
                value={timerTarget}
                onChange={(e) => {
                  setTimerTarget(e.target.value);
                  setTimerIsBillable((current) => billableDefaultFor(e.target.value, current));
                }}
                disabled={timerStarting}
                aria-label="Task to time"
              >
                <option value="">{timerTasksLoading ? "Loading project tasks..." : "Select Task..."}</option>
                <TaskOptions
                  projectTasks={timerProjectTasks}
                  activityTasks={activityTasksFor(timerSelectedProjectId)}
                  activityLabel={activityOptionLabel}
                />
              </select>

              {/* Notes input */}
              <input
                type="text"
                className="sw-timer-input"
                placeholder="What are you working on?"
                aria-label="Timer notes"
                maxLength={2000}
                value={timerNotes}
                onChange={(e) => setTimerNotes(e.target.value)}
                disabled={timerStarting}
              />

              {/* Billable toggle */}
              <label className="sw-timer-checkbox-label">
                <input
                  type="checkbox"
                  checked={timerIsBillable}
                  onChange={(e) => setTimerIsBillable(e.target.checked)}
                  disabled={timerStarting}
                />
                Billable
              </label>

              {/* Start Button */}
              <button
                className="sw-timer-btn-start"
                onClick={handleStartTimer}
                disabled={timerStarting || !timerTarget || loading}
                title="Start Live Work Timer"
              >
                {timerStarting ? (
                  <>
                    <span className="sw-spinner" /> Starting...
                  </>
                ) : (
                  <>
                    <svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor">
                      <polygon points="5 3 19 12 5 21 5 3" />
                    </svg>
                    Start Timer
                  </>
                )}
              </button>
            </div>
          ) : null}
        </div>
      </div>

      {/* Filter Bar */}
      <div className="sw-filter-bar">
        <div className="sw-search-box">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="11" cy="11" r="8" />
            <line x1="21" y1="21" x2="16.65" y2="16.65" />
          </svg>
          <input
            type="text"
            className="sw-search-input"
            placeholder="Search by task, user, project, notes..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </div>

        <select
          className="sw-filter-select"
          value={projectFilter}
          onChange={(e) => {
            setProjectFilter(e.target.value);
            setProjectTaskFilter("");
          }}
          aria-label="Filter by project"
        >
          <option value="">All Projects</option>
          {projects.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>

        <select
          className="sw-filter-select"
          value={projectTaskFilter}
          onChange={(e) => setProjectTaskFilter(e.target.value)}
          disabled={!projectFilter}
          aria-label="Filter by project task"
          title={projectFilter ? undefined : "Choose a project first"}
        >
          <option value="">All Project Tasks</option>
          {filterProjectTasks.map((task) => (
            <option key={task.id} value={task.id}>
              {task.title}
            </option>
          ))}
        </select>

        <select
          className="sw-filter-select"
          value={userFilter}
          onChange={(e) => setUserFilter(e.target.value)}
          aria-label="Filter by user"
        >
          <option value="">All Users</option>
          {entryUsers.map((u) => (
            <option key={u.id} value={u.id}>
              {u.name}
            </option>
          ))}
        </select>

        <select
          className="sw-filter-select"
          value={billingStatusFilter}
          onChange={(e) => setBillingStatusFilter(e.target.value)}
          aria-label="Filter by billing status"
        >
          <option value="">All Billing Statuses</option>
          {BILLING_STATUSES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>

        <select
          className="sw-filter-select"
          value={billableFilter}
          onChange={(e) => setBillableFilter(e.target.value)}
        >
          <option value="">All Billing Types</option>
          <option value="true">Billable Only</option>
          <option value="false">Non-Billable Only</option>
        </select>

        <input
          type="date"
          className="sw-filter-select"
          title="From Work Date"
          aria-label="From work date"
          value={fromDate}
          onChange={(e) => setFromDate(e.target.value)}
        />

        <input
          type="date"
          className="sw-filter-select"
          title="To Work Date"
          aria-label="To work date"
          value={toDate}
          onChange={(e) => setToDate(e.target.value)}
        />
      </div>

      {scopeError && (
        <div className="sw-tt-warning" role="alert">
          <span>The project filter could not be applied: {scopeError}</span>
        </div>
      )}

      {projectSummary && !scopeLoading && !scopeError && (
        <section className="sw-tt-summary" aria-label="Time for the entries shown">
          <h2>
            {projectMap.get(projectFilter) || "Selected project"}
            {projectTaskFilter && ` · ${taskDirectory.taskMap.get(projectTaskFilter)?.title || "Selected task"}`}
          </h2>
          <dl>
            <div>
              <dt>Logged</dt>
              <dd>{formatMinutes(projectSummary.totalMinutes)}</dd>
            </div>
            <div>
              <dt>Billable</dt>
              <dd>{formatMinutes(projectSummary.billableMinutes)}</dd>
            </div>
            <div>
              <dt>Non-billable</dt>
              <dd>{formatMinutes(projectSummary.nonBillableMinutes)}</dd>
            </div>
            <div>
              <dt>Invoiced</dt>
              <dd>{formatMinutes(projectSummary.invoicedMinutes)}</dd>
            </div>
            <div>
              <dt>Entries</dt>
              <dd>{projectSummary.entryCount}</dd>
            </div>
          </dl>
          <p>
            Totals of the entries listed below, including Activity and project-task time.
            {projectSummary.runningCount > 0 && " Running timers are not counted until they are stopped."}
          </p>
        </section>
      )}

      {/* Table Card */}
      <div className="sw-table-card">
        {loading || scopeLoading ? (
          <div className="sw-tt-skeleton" role="status" aria-label="Loading time tracking records">
            <span />
            <span />
            <span />
            <span />
          </div>
        ) : error ? (
          <div style={{ padding: "40px", textAlign: "center", color: "#ef4444" }}>
            <p>{error}</p>
            <button className="sw-btn-secondary" onClick={() => void loadEntries(false)}>
              Retry
            </button>
          </div>
        ) : filteredEntries.length === 0 ? (
          <div style={{ padding: "40px", textAlign: "center", color: "#94a3b8" }}>
            {filtersActive
              ? "No time entries match these filters."
              : canLogTime
              ? "No time has been logged yet. Start the live timer or log manual work time."
              : "No time has been logged yet."}
          </div>
        ) : viewMode === "table" ? (
          <table className="sw-data-table">
            <thead>
              <tr>
                <th>Work Date</th>
                <th>Task / Activity</th>
                <th>Logged By</th>
                <th>Source</th>
                <th>Duration</th>
                <th>Billable</th>
                <th>Billing Status</th>
                <th>Notes</th>
                <th style={{ textAlign: "right" }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredEntries.map((entry) => {
                const isActive = isEntryActiveTimer(entry);
                const target = describeEntryTarget(entry, targetLookups);
                const projName = target.projectId ? projectMap.get(target.projectId) : null;
                const billable = isEntryBillable(entry);
                const eligibility = getTimeEntryActionEligibility(entry, currentUserId, canReviewBilling, canLogTime);

                return (
                  <tr key={entry.id} className={isActive ? "sw-running-row" : ""}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{entry.work_date}</div>
                      <div style={{ fontSize: "0.72rem", color: "#64748b" }}>
                        {entry.started_at
                          ? new Date(parseServerUtcTimestamp(entry.started_at)).toLocaleTimeString([], {
                              hour: "2-digit",
                              minute: "2-digit",
                            })
                          : "—"}
                      </div>
                    </td>

                    <td>
                      <div style={{ fontWeight: 600, color: "#0ea5e9" }}>
                        {target.title}
                      </div>
                      <div style={{ fontSize: "0.72rem", color: "#64748b", marginTop: "3px" }}>
                        <span className="sw-tt-kind">{target.kindLabel}</span>
                        {projName && <span>📁 {projName}</span>}
                      </div>
                    </td>

                    <td>{userMap.get(entry.user_id) || entry.user_name || "Engineer"}</td>

                    <td>
                      <span className={`sw-badge ${entry.source === "timer" ? "proposal" : "discovery"}`}>
                        {entry.source === "timer" ? "Timer" : "Manual"}
                      </span>
                    </td>

                    <td style={{ fontWeight: 700 }}>
                      {isActive ? (
                        <span className="sw-running-duration">
                          <span className="dot" />
                          Running (<LiveTimerText startedAt={entry.started_at} />)
                        </span>
                      ) : (
                        <span>
                          {formatEntryDuration(entry.duration_minutes, entry.started_at, entry.stopped_at)}
                        </span>
                      )}
                    </td>

                    <td>
                      <span className={`sw-badge ${billable ? "active" : "on-hold"}`}>
                        {billable ? "Billable" : "Non-billable"}
                      </span>
                    </td>

                    <td>
                      <span className={`sw-badge ${billingBadgeClass(entry.billing_status)}`}>
                        {entry.billing_status}
                      </span>
                    </td>

                    <td style={{ maxWidth: "220px", fontSize: "0.8rem", color: "#94a3b8" }}>
                      {entry.notes || "—"}
                    </td>

                    <td style={{ textAlign: "right" }}>
                      <div className="sw-row-actions" style={{ justifyContent: "flex-end", alignItems: "center", gap: "8px" }}>
                        {isActive && eligibility.canStopTimer && (
                          <button
                            className="sw-btn-primary"
                            style={{ padding: "4px 10px", fontSize: "0.75rem", background: "#ef4444" }}
                            onClick={() => void handleStopTimer(entry.id)}
                            disabled={timerStopping}
                            title="Stop Active Timer"
                          >
                            {timerStopping ? "Stopping..." : "Stop"}
                          </button>
                        )}
                        <button
                          type="button"
                          className={`sw-action-menu-btn ${openActionId === entry.id ? "active" : ""}`}
                          ref={(el) => (triggerRefs.current[entry.id] = el)}
                          onClick={(e) => {
                            e.stopPropagation();
                            toggleActions(entry);
                          }}
                          aria-label={`Actions for entry ${entry.id.slice(0, 8)}`}
                          aria-haspopup="true"
                          aria-expanded={openActionId === entry.id}
                          title="Actions Menu"
                        >
                          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.5">
                            <circle cx="12" cy="12" r="1.5"></circle>
                            <circle cx="12" cy="5" r="1.5"></circle>
                            <circle cx="12" cy="19" r="1.5"></circle>
                          </svg>
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        ) : (
          <div className="sw-grid-cards" style={{ padding: "16px" }}>
            {filteredEntries.map((entry) => {
              const isActive = isEntryActiveTimer(entry);
              const target = describeEntryTarget(entry, targetLookups);
              const projName = target.projectId ? projectMap.get(target.projectId) : null;
              const billable = isEntryBillable(entry);
              const eligibility = getTimeEntryActionEligibility(entry, currentUserId, canReviewBilling, canLogTime);

              return (
                <div key={entry.id} className="sw-grid-card">
                  <div className="sw-grid-card-header">
                    <div className="sw-grid-card-title-group">
                      <h3 className="sw-grid-card-title" title={target.title}>
                        {target.title}
                      </h3>
                      <div className="sw-grid-card-subtitle">
                        <span className="sw-tt-kind">{target.kindLabel}</span>
                        {projName && <span>📁 {projName}</span>}
                      </div>
                    </div>
                    <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: "4px" }}>
                      <span className={`sw-badge ${billingBadgeClass(entry.billing_status)}`}>
                        {entry.billing_status}
                      </span>
                      <span className={`sw-badge ${entry.source === "timer" ? "proposal" : "discovery"}`} style={{ fontSize: "0.65rem", padding: "1px 5px" }}>
                        {entry.source === "timer" ? "Timer" : "Manual"}
                      </span>
                    </div>
                  </div>

                  <div className="sw-grid-card-body">
                    <div className="sw-grid-fields-grid">
                      <div className="sw-grid-field">
                        <span className="sw-grid-field-label">Logged By</span>
                        <span className="sw-grid-field-val">
                          {userMap.get(entry.user_id) || entry.user_name || "Engineer"}
                        </span>
                      </div>
                      <div className="sw-grid-field">
                        <span className="sw-grid-field-label">Work Date</span>
                        <span className="sw-grid-field-val">{entry.work_date}</span>
                      </div>
                      <div className="sw-grid-field">
                        <span className="sw-grid-field-label">Billing Type</span>
                        <span className="sw-grid-field-val">
                          <span className={`sw-badge ${billable ? "active" : "on-hold"}`}>
                            {billable ? "Billable" : "Non-billable"}
                          </span>
                        </span>
                      </div>
                      <div className="sw-grid-field">
                        <span className="sw-grid-field-label">Timer State</span>
                        <span className="sw-grid-field-val">
                          {isActive ? (
                            <span style={{ color: "#ef4444", fontWeight: 700 }}>● Active</span>
                          ) : (
                            <span style={{ color: "#10b981", fontWeight: 600 }}>Completed</span>
                          )}
                        </span>
                      </div>
                    </div>

                    <div className="sw-grid-progress-box" style={{ background: isActive ? "rgba(239, 68, 68, 0.05)" : undefined, borderColor: isActive ? "rgba(239, 68, 68, 0.2)" : undefined }}>
                      <div className="sw-grid-progress-header">
                        <span>Duration</span>
                        {isActive ? (
                          <span className="sw-running-duration">
                            <span className="dot" />
                            Running (<LiveTimerText startedAt={entry.started_at} />)
                          </span>
                        ) : (
                          <strong style={{ fontSize: "0.95rem", color: "#0ea5e9" }}>
                            {formatEntryDuration(entry.duration_minutes, entry.started_at, entry.stopped_at)}
                          </strong>
                        )}
                      </div>
                    </div>

                    {entry.notes && (
                      <div
                        style={{
                          fontSize: "0.76rem",
                          color: "#64748b",
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                          display: "-webkit-box",
                          WebkitLineClamp: 2,
                          WebkitBoxOrient: "vertical",
                        }}
                        title={entry.notes}
                      >
                        "{entry.notes}"
                      </div>
                    )}
                  </div>

                  <div className="sw-grid-card-footer">
                    <div>
                      {isActive && eligibility.canStopTimer && (
                        <button
                          className="sw-btn-primary"
                          style={{ padding: "4px 10px", fontSize: "0.75rem", background: "#ef4444" }}
                          onClick={() => void handleStopTimer(entry.id)}
                          disabled={timerStopping}
                          title="Stop Active Timer"
                        >
                          {timerStopping ? "Stopping..." : "Stop Timer"}
                        </button>
                      )}
                    </div>
                    <div className="sw-row-actions">
                      <button
                        type="button"
                        className={`sw-action-menu-btn ${openActionId === entry.id ? "active" : ""}`}
                        ref={(el) => (triggerRefs.current[entry.id] = el)}
                        onClick={(e) => {
                          e.stopPropagation();
                          toggleActions(entry);
                        }}
                        aria-label={`Actions for entry ${entry.id.slice(0, 8)}`}
                        aria-haspopup="true"
                        aria-expanded={openActionId === entry.id}
                        title="Actions Menu"
                      >
                        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.5">
                          <circle cx="12" cy="12" r="1.5"></circle>
                          <circle cx="12" cy="5" r="1.5"></circle>
                          <circle cx="12" cy="19" r="1.5"></circle>
                        </svg>
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Manual Time Entry Modal */}
      {isManualModalOpen && (
        <div className="sw-modal-overlay" onClick={() => setIsManualModalOpen(false)}>
          <div className="sw-modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="sw-modal-header">
              <h2>Log Manual Work Time</h2>
              <button className="sw-btn-icon" onClick={() => setIsManualModalOpen(false)}>
                ✕
              </button>
            </div>
            <form onSubmit={handleManualSubmit}>
              <div className="sw-modal-body">
                {manualError && <div className="sw-error-banner">{manualError}</div>}

                <div className="sw-form-group">
                  <label htmlFor="tt-manual-project">Software Project</label>
                  <select
                    id="tt-manual-project"
                    className="sw-form-select"
                    value={manualForm.project_id}
                    onChange={(e) => setManualForm({ ...manualForm, project_id: e.target.value, target: "" })}
                  >
                    <option value="">All Projects (Activity tasks only)</option>
                    {projects.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="sw-form-group">
                  <label htmlFor="tt-manual-task">Task *</label>
                  <select
                    id="tt-manual-task"
                    className="sw-form-select"
                    required
                    value={manualForm.target}
                    onChange={(e) =>
                      setManualForm({
                        ...manualForm,
                        target: e.target.value,
                        is_billable: billableDefaultFor(e.target.value, manualForm.is_billable),
                      })
                    }
                  >
                    <option value="">{manualTasksLoading ? "Loading project tasks..." : "Select Task..."}</option>
                    <TaskOptions
                      projectTasks={manualProjectTasks}
                      activityTasks={activityTasksFor(manualForm.project_id)}
                      activityLabel={activityOptionLabel}
                    />
                  </select>
                </div>

                <div className="sw-form-row">
                  <div className="sw-form-group">
                    <label>Duration (Hours)</label>
                    <input
                      type="number"
                      className="sw-form-input"
                      min="0"
                      max="24"
                      value={manualForm.hours}
                      onChange={(e) => setManualForm({ ...manualForm, hours: Math.max(0, parseInt(e.target.value) || 0) })}
                    />
                  </div>
                  <div className="sw-form-group">
                    <label>Duration (Minutes)</label>
                    <input
                      type="number"
                      className="sw-form-input"
                      min="0"
                      max="59"
                      value={manualForm.minutes}
                      onChange={(e) => setManualForm({ ...manualForm, minutes: Math.max(0, parseInt(e.target.value) || 0) })}
                    />
                  </div>
                </div>

                <div className="sw-form-row">
                  <div className="sw-form-group">
                    <label>Work Date *</label>
                    <input
                      type="date"
                      className="sw-form-input"
                      required
                      value={manualForm.work_date}
                      onChange={(e) => setManualForm({ ...manualForm, work_date: e.target.value })}
                    />
                  </div>

                  <div className="sw-form-group" style={{ justifyContent: "center" }}>
                    <label style={{ cursor: "pointer", display: "flex", alignItems: "center", gap: "8px", marginTop: "24px" }}>
                      <input
                        type="checkbox"
                        checked={manualForm.is_billable}
                        onChange={(e) => setManualForm({ ...manualForm, is_billable: e.target.checked })}
                      />
                      <span>Mark as Billable to Client</span>
                    </label>
                  </div>
                </div>

                <div className="sw-form-group">
                  <label>Notes / Work Summary</label>
                  <textarea
                    className="sw-form-textarea"
                    placeholder="Describe implementation details, commits, or bug fixes..."
                    maxLength={2000}
                    value={manualForm.notes}
                    onChange={(e) => setManualForm({ ...manualForm, notes: e.target.value })}
                  />
                </div>
              </div>

              <div className="sw-modal-footer">
                <button type="button" className="sw-btn-secondary" onClick={() => setIsManualModalOpen(false)}>
                  Cancel
                </button>
                <button type="submit" className="sw-btn-primary" disabled={manualSubmitting}>
                  {manualSubmitting ? "Saving..." : "Save Time Log"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Floating Three-Dot Actions Dropdown */}
      {openActionId && dropdownPos && (
        <div
          ref={actionsRef}
          className="sw-action-dropdown"
          style={{
            position: "fixed",
            top: dropdownPos.top !== undefined ? `${dropdownPos.top}px` : undefined,
            bottom: dropdownPos.bottom !== undefined ? `${dropdownPos.bottom}px` : undefined,
            left: `${dropdownPos.left}px`,
            zIndex: 9999,
          }}
        >
          {(() => {
            const activeEntry =
              (activeActionEntry && activeActionEntry.id === openActionId ? activeActionEntry : null) ||
              filteredEntries.find((e) => String(e.id) === String(openActionId)) ||
              entries.find((e) => String(e.id) === String(openActionId));
            if (!activeEntry) return null;

            const eligibility = getTimeEntryActionEligibility(activeEntry, currentUserId, canReviewBilling, canLogTime);
            const currentStatus = eligibility.billingStatus;

            return (
              <>
                {/* 1. View Time Entry */}
                {eligibility.canView && (
                  <button
                    type="button"
                    className="sw-action-dropdown-item"
                    onClick={() => {
                      setViewingEntry(activeEntry);
                      setOpenActionId(null);
                      setActiveActionEntry(null);
                      setDropdownPos(null);
                    }}
                  >
                    <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="2">
                      <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                      <circle cx="12" cy="12" r="3" />
                    </svg>
                    <span>View Time Entry</span>
                  </button>
                )}

                {/* Edit / delete a logged entry. Running timers must be stopped first; invoiced entries are locked. */}
                {canLogTime && currentStatus !== "Invoiced" && !isEntryActiveTimer(activeEntry) && (
                  <button
                    type="button"
                    className="sw-action-dropdown-item"
                    onClick={() => {
                      setEditingEntry(activeEntry);
                      closeActionMenu();
                    }}
                  >
                    <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="2">
                      <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" />
                      <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" />
                    </svg>
                    <span>Edit Time Entry</span>
                  </button>
                )}
                {canDeleteTime && currentStatus !== "Invoiced" && !isEntryActiveTimer(activeEntry) && (
                  <button
                    type="button"
                    className="sw-action-dropdown-item stop-item"
                    onClick={() => {
                      setDeletingEntry(activeEntry);
                      closeActionMenu();
                    }}
                  >
                    <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="2">
                      <polyline points="3 6 5 6 21 6" />
                      <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                    </svg>
                    <span>Delete Time Entry</span>
                  </button>
                )}

                {/* 2. Stop Live Timer (if active and owned by authenticated user) */}
                {eligibility.canStopTimer && (
                  <button
                    type="button"
                    className="sw-action-dropdown-item stop-item"
                    onClick={() => {
                      setOpenActionId(null);
                      setActiveActionEntry(null);
                      setDropdownPos(null);
                      void handleStopTimer(activeEntry.id);
                    }}
                    disabled={timerStopping}
                    title="Stop this live timer"
                  >
                    <svg viewBox="0 0 24 24" width="15" height="15" fill="currentColor">
                      <rect x="6" y="6" width="12" height="12" rx="2" />
                    </svg>
                    <span>{timerStopping ? "Stopping..." : "Stop Live Timer"}</span>
                  </button>
                )}

                <div className="sw-action-dropdown-divider" />

                {/* Billing Status Section */}
                <div className="sw-dropdown-section-header">
                  <span>Billing Status</span>
                </div>

                <div className="sw-dropdown-status-list">
                  {BILLING_STATUSES.map((s) => (
                    <div key={s} className={`sw-dropdown-status-row ${currentStatus === s ? "is-current" : "is-disabled"}`}>
                      <span className={`sw-status-pill ${s.toLowerCase()}`} style={{ opacity: currentStatus === s ? 1 : 0.5 }}>
                        {s}
                      </span>
                      {currentStatus === s && <span className="sw-status-indicator current-tag">✓ Current</span>}
                    </div>
                  ))}
                </div>

                {/* Status Guidance Card */}
                <div className="sw-dropdown-helper-note info">
                  <span>
                    {currentStatus === "Invoiced"
                      ? "Invoiced time is locked. Void the linked invoice to change it."
                      : currentStatus === "Rejected"
                      ? "Rejected time cannot be approved or invoiced."
                      : !eligibility.isBillable
                      ? "Non-billable time is not reviewed for invoicing."
                      : isEntryActiveTimer(activeEntry)
                      ? "Stop the timer before reviewing billing."
                      : !canReviewBilling
                      ? "Reviewing billing needs contract update access."
                      : currentStatus === "Approved"
                      ? "Approved and ready for invoicing."
                      : "Awaiting billing review."}
                  </span>
                </div>

                {(eligibility.canApproveBilling || eligibility.canRejectBilling) && (
                  <div className="sw-action-dropdown-divider" />
                )}
                {eligibility.canApproveBilling && (
                  <button
                    type="button"
                    className="sw-action-dropdown-item approve-item"
                    onClick={() => openReview(activeEntry, "approve")}
                  >
                    <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="2.5">
                      <polyline points="20 6 9 17 4 12" />
                    </svg>
                    <span>Approve Billing for Invoicing</span>
                  </button>
                )}
                {eligibility.canRejectBilling && (
                  <button
                    type="button"
                    className="sw-action-dropdown-item stop-item"
                    onClick={() => openReview(activeEntry, "reject")}
                  >
                    <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="2.5">
                      <line x1="6" y1="6" x2="18" y2="18" />
                      <line x1="18" y1="6" x2="6" y2="18" />
                    </svg>
                    <span>Reject Billing</span>
                  </button>
                )}
              </>
            );
          })()}
        </div>
      )}

      {/* Approve / Reject Billing Confirmation Dialog */}
      {review && (
        <div className="sw-modal-overlay" onClick={closeReview}>
          <div
            className="sw-modal-card"
            style={{ maxWidth: "520px" }}
            role="dialog"
            aria-modal="true"
            aria-labelledby="sw-review-title"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="sw-modal-header">
              <h2 id="sw-review-title">
                {review.action === "approve" ? "Confirm Billing Approval" : "Reject Billing"}
                <span style={{ fontSize: "0.8rem", fontWeight: 500, color: "#64748b", marginLeft: "10px" }}>
                  #{review.entry.id.slice(0, 8)}
                </span>
              </h2>
              <button
                type="button"
                className="sw-btn-icon"
                aria-label="Close dialog"
                disabled={isSubmittingReview}
                onClick={closeReview}
              >
                ✕
              </button>
            </div>

            <div className="sw-modal-body">
              {reviewError && <div className="sw-error-banner">{reviewError}</div>}

              <p style={{ margin: "0 0 16px", color: "inherit", fontSize: "0.92rem", lineHeight: 1.5 }}>
                {review.action === "approve"
                  ? "Are you sure you want to approve this billable time entry for client contract invoicing?"
                  : "Reject this time entry for billing? It will not be invoiced, and a rejected entry cannot be approved again."}
              </p>

              <div className="sw-detail-grid" style={{ marginBottom: "14px" }}>
                <div className="sw-detail-field">
                  <label>{describeEntryTarget(review.entry, targetLookups).kindLabel}</label>
                  <p style={{ fontWeight: 600, color: "#0ea5e9" }}>
                    {describeEntryTarget(review.entry, targetLookups).title}
                  </p>
                </div>

                <div className="sw-detail-field">
                  <label>Duration</label>
                  <p style={{ fontWeight: 700, color: "#10b981" }}>
                    {formatEntryDuration(
                      review.entry.duration_minutes,
                      review.entry.started_at,
                      review.entry.stopped_at
                    )}
                  </p>
                </div>

                <div className="sw-detail-field">
                  <label>Work Date</label>
                  <p>{review.entry.work_date}</p>
                </div>

                <div className="sw-detail-field">
                  <label>Logged By</label>
                  <p>{userMap.get(review.entry.user_id) || review.entry.user_name || "Engineer"}</p>
                </div>
              </div>

              {review.entry.notes && (
                <div style={{ marginTop: "10px" }}>
                  <label style={{ fontSize: "0.76rem", fontWeight: 600, color: "#64748b", textTransform: "uppercase" }}>
                    Notes
                  </label>
                  <div className="sw-notes-box" style={{ fontSize: "0.84rem", padding: "8px 12px" }}>
                    {review.entry.notes}
                  </div>
                </div>
              )}
            </div>

            <div className="sw-modal-footer">
              <button type="button" className="sw-btn-secondary" disabled={isSubmittingReview} onClick={closeReview}>
                Cancel
              </button>
              <button
                type="button"
                className="sw-btn-primary"
                style={
                  review.action === "approve"
                    ? { background: "#10b981", borderColor: "#10b981" }
                    : { background: "#ef4444", borderColor: "#ef4444" }
                }
                disabled={isSubmittingReview}
                onClick={handleConfirmReview}
              >
                {review.action === "approve"
                  ? isSubmittingReview ? "Approving..." : "Approve Billing"
                  : isSubmittingReview ? "Rejecting..." : "Reject Billing"}
              </button>
            </div>
          </div>
        </div>
      )}

      {editingEntry && (
        <TimeEntryEditDialog
          entry={editingEntry}
          targetLabel={describeEntryTarget(editingEntry, targetLookups).title}
          onClose={() => setEditingEntry(null)}
          onSaved={(updated) => {
            setEntries((prev) => prev.map((e) => (e.id === updated.id ? updated : e)));
            setEditingEntry(null);
            setActionMessage({ text: "Time entry updated.", type: "success" });
            void loadEntries(true);
          }}
        />
      )}

      {deletingEntry && (
        <TimeEntryDeleteDialog
          entry={deletingEntry}
          targetLabel={describeEntryTarget(deletingEntry, targetLookups).title}
          onClose={() => setDeletingEntry(null)}
          onDeleted={(removed) => {
            setEntries((prev) => prev.filter((e) => e.id !== removed.id));
            setDeletingEntry(null);
            setActionMessage({ text: "Time entry deleted.", type: "success" });
            void loadEntries(true);
          }}
        />
      )}

      {/* View Time Entry Details Modal */}
      {viewingEntry && (
        <div className="sw-modal-overlay" onClick={() => setViewingEntry(null)}>
          <div
            className="sw-modal-card"
            style={{ maxWidth: "640px" }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="sw-modal-header">
              <h2>
                Time Entry Details
                <span style={{ fontSize: "0.8rem", fontWeight: 500, color: "#64748b", marginLeft: "10px" }}>
                  #{viewingEntry.id.slice(0, 8)}
                </span>
              </h2>
              <button className="sw-btn-icon" onClick={() => setViewingEntry(null)}>
                ✕
              </button>
            </div>
            <div className="sw-modal-body">
              {/* Badges Bar */}
              <div style={{ display: "flex", gap: "8px", marginBottom: "18px", flexWrap: "wrap", alignItems: "center" }}>
                <span className={`sw-badge ${viewingEntry.source === "timer" ? "proposal" : "discovery"}`}>
                  Source: {viewingEntry.source === "timer" ? "Live Timer" : "Manual Log"}
                </span>
                <span className={`sw-badge ${isEntryBillable(viewingEntry) ? "active" : "on-hold"}`}>
                  {isEntryBillable(viewingEntry) ? "✓ Billable" : "○ Non-Billable"}
                </span>
                <span className={`sw-badge ${billingBadgeClass(viewingEntry.billing_status)}`}>
                  Billing: {viewingEntry.billing_status}
                </span>
              </div>

              {/* Detail Grid */}
              <div className="sw-detail-grid">
                <div className="sw-detail-field">
                  <label>Work Date</label>
                  <p>{viewingEntry.work_date}</p>
                </div>

                <div className="sw-detail-field">
                  <label>Duration</label>
                  <p style={{ fontWeight: 700, color: "#0ea5e9" }}>
                    {isEntryActiveTimer(viewingEntry) ? (
                      <span className="sw-running-duration">
                        <span className="dot" />
                        Running (<LiveTimerText startedAt={viewingEntry.started_at} />)
                      </span>
                    ) : (
                      formatEntryDuration(
                        viewingEntry.duration_minutes,
                        viewingEntry.started_at,
                        viewingEntry.stopped_at
                      )
                    )}
                  </p>
                </div>

                <div className="sw-detail-field">
                  <label>{describeEntryTarget(viewingEntry, targetLookups).kindLabel}</label>
                  <p style={{ color: "#0ea5e9", fontWeight: 600 }}>
                    {describeEntryTarget(viewingEntry, targetLookups).title}
                  </p>
                </div>

                <div className="sw-detail-field">
                  <label>Software Project</label>
                  <p>{projectMap.get(describeEntryTarget(viewingEntry, targetLookups).projectId ?? "") || "—"}</p>
                </div>

                <div className="sw-detail-field">
                  <label>Logged By</label>
                  <p>{userMap.get(viewingEntry.user_id) || viewingEntry.user_name || "Engineer"}</p>
                </div>

                <div className="sw-detail-field">
                  <label>Recorded Time</label>
                  <p>{viewingEntry.duration_minutes ? `${viewingEntry.duration_minutes} min` : "In progress"}</p>
                </div>

                {viewingEntry.started_at && (
                  <div className="sw-detail-field">
                    <label>Started At</label>
                    <p>
                      {new Date(parseServerUtcTimestamp(viewingEntry.started_at)).toLocaleString([], {
                        year: "numeric",
                        month: "short",
                        day: "numeric",
                        hour: "2-digit",
                        minute: "2-digit",
                        second: "2-digit",
                      })}
                    </p>
                  </div>
                )}

                {viewingEntry.stopped_at && (
                  <div className="sw-detail-field">
                    <label>Stopped At</label>
                    <p>
                      {new Date(parseServerUtcTimestamp(viewingEntry.stopped_at)).toLocaleString([], {
                        year: "numeric",
                        month: "short",
                        day: "numeric",
                        hour: "2-digit",
                        minute: "2-digit",
                        second: "2-digit",
                      })}
                    </p>
                  </div>
                )}

                <div className="sw-detail-field">
                  <label>Record Created</label>
                  <p>
                    {new Date(parseServerUtcTimestamp(viewingEntry.created_at)).toLocaleString([], {
                      year: "numeric",
                      month: "short",
                      day: "numeric",
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </p>
                </div>
              </div>

              {/* Notes */}
              <div>
                <label style={{ fontSize: "0.76rem", fontWeight: 600, color: "#64748b", textTransform: "uppercase", letterSpacing: "0.04em" }}>
                  Work Notes & Details
                </label>
                <div className="sw-notes-box">
                  {viewingEntry.notes || "No notes provided for this time log."}
                </div>
              </div>
            </div>

            <div className="sw-modal-footer">
              <button
                type="button"
                className="sw-btn-secondary"
                onClick={() => setViewingEntry(null)}
              >
                Close
              </button>
              {(() => {
                // Read the latest copy of the entry, so a change made elsewhere is respected
                const current = entries.find((e) => e.id === viewingEntry.id) ?? viewingEntry;
                const eligibility = getTimeEntryActionEligibility(current, currentUserId, canReviewBilling, canLogTime);
                return (
                  <>
                    {eligibility.canStopTimer && (
                      <button
                        type="button"
                        className="sw-btn-primary"
                        style={{ background: "#ef4444", borderColor: "#ef4444" }}
                        onClick={async () => {
                          setViewingEntry(null);
                          await handleStopTimer(current.id);
                        }}
                        disabled={timerStopping}
                      >
                        {timerStopping ? "Stopping..." : "Stop Live Timer"}
                      </button>
                    )}
                    {eligibility.canRejectBilling && (
                      <button
                        type="button"
                        className="sw-btn-secondary"
                        onClick={() => {
                          setViewingEntry(null);
                          openReview(current, "reject");
                        }}
                      >
                        Reject Billing
                      </button>
                    )}
                    {eligibility.canApproveBilling && (
                      <button
                        type="button"
                        className="sw-btn-primary"
                        style={{ background: "#10b981", borderColor: "#10b981" }}
                        onClick={() => {
                          setViewingEntry(null);
                          openReview(current, "approve");
                        }}
                      >
                        ✓ Approve for Invoicing
                      </button>
                    )}
                  </>
                );
              })()}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
