import { useMemo, useState } from "react";
import { apiClient } from "../../services/authService";
import TaskDetailDialog from "./TaskDetailDialog";
import type { SubmittedAttachment } from "./AttachmentForm";
import { KanbanBoard, ViewModeToggle, type KanbanCardItem, type KanbanColumnConfig } from "../common/KanbanBoard";
import {
  createProjectTask,
  listProjectPhases,
  listProjectTasks,
  updateProjectTask,
} from "../../services/softwareLifecycleService";
import { extractBackendDetail } from "../../services/softwareRequestManager";
import {
  LIFECYCLE_PRIORITIES,
  PROJECT_TASK_STATUSES,
  type LifecyclePriority,
  type ProjectTask,
  type ProjectTaskStatus,
} from "../../types/softwareLifecycle";
import type { User } from "../../types/user";
import {
  Dialog,
  EmptyState,
  formatDate,
  LoadingRows,
  Notice,
  StatusBadge,
  blankToNull,
  useAction,
  useLoad,
} from "./lifecycleShared";

interface Props {
  projectId: string;
  canEdit: boolean;
  users: User[];
  onChanged: () => void;
}

const PAGE_SIZE = 50;

function isSafeHttpUrl(url?: string | null): url is string {
  if (!url) return false;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

function externalLabel(system?: string | null): string {
  if (!system) return "Link";
  const lower = system.toLowerCase();
  if (lower === "github") return "GitHub";
  if (lower === "jira") return "Jira";
  return system;
}

interface TaskForm {
  title: string;
  description: string;
  phaseId: string;
  priority: LifecyclePriority;
  assignedUserId: string;
  dueDate: string;
  estimatedHours: string;
  billable: boolean;
  customerVisible: boolean;
}

const emptyForm: TaskForm = {
  title: "",
  description: "",
  phaseId: "",
  priority: "Medium",
  assignedUserId: "",
  dueDate: "",
  estimatedHours: "0",
  billable: true,
  customerVisible: false,
};

export default function TasksTab({ projectId, canEdit, users, onChanged }: Props) {
  const [displayMode, setDisplayMode] = useState<"table" | "board">(() => {
    try {
      return localStorage.getItem("scuilone_view_software_delivery_tasks") === "board" ? "board" : "table";
    } catch {
      return "table";
    }
  });
  const handleDisplayModeChange = (next: "table" | "board") => {
    setDisplayMode(next);
    try {
      localStorage.setItem("scuilone_view_software_delivery_tasks", next);
    } catch {
      // ignore storage errors
    }
  };
  const [statusFilter, setStatusFilter] = useState("");
  const [offset, setOffset] = useState(0);
  const tasks = useLoad(
    () =>
      listProjectTasks(projectId, {
        status: statusFilter || undefined,
        limit: displayMode === "board" ? 200 : PAGE_SIZE,
        offset: displayMode === "board" ? 0 : offset,
      }),
    [projectId, statusFilter, offset, displayMode]
  );
  const phases = useLoad(() => listProjectPhases(projectId), [projectId]);

  const [creating, setCreating] = useState<TaskForm | null>(null);
  const [dependencyFor, setDependencyFor] = useState<ProjectTask | null>(null);
  const [dependsOnId, setDependsOnId] = useState("");
  const [commentFor, setCommentFor] = useState<ProjectTask | null>(null);
  const [detailFor, setDetailFor] = useState<ProjectTask | null>(null);
  // Attachments the server confirmed during this visit, by task (the API cannot list earlier ones).
  const [submittedByTask, setSubmittedByTask] = useState<Record<string, SubmittedAttachment[]>>({});
  const [commentBody, setCommentBody] = useState("");
  const [commentInternal, setCommentInternal] = useState(true);
  const [rowError, setRowError] = useState<string | null>(null);
  const [rowBusy, setRowBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const action = useAction();

  const rows = tasks.data ?? [];
  const phaseName = (id: string | null) => phases.data?.find((p) => p.id === id)?.name ?? (id ? "Unknown phase" : "—");

  const kanbanColumns: KanbanColumnConfig[] = useMemo(() => {
    const colors: Record<ProjectTaskStatus, string> = {
      Todo: "#64748b",
      "In Progress": "#3b82f6",
      Blocked: "#ef4444",
      "In Review": "#8b5cf6",
      Completed: "#16a34a",
      Cancelled: "#94a3b8",
    };
    return PROJECT_TASK_STATUSES.map((st) => ({
      key: st,
      label: st,
      color: colors[st],
    }));
  }, []);

  const kanbanItems: KanbanCardItem[] = useMemo(() => {
    return rows.map((task) => {
      const pr = (task.priority || "Medium").toLowerCase();
      return {
        id: task.id,
        columnKey: (PROJECT_TASK_STATUSES as readonly string[]).includes(task.status) ? task.status : "Todo",
        title: task.title,
        subtitle: [
          task.phase_id ? phaseName(task.phase_id) : "",
          task.is_billable ? "Billable" : "Non-billable",
          task.external_id ? `${externalLabel(task.external_system)} ${task.external_id}` : task.external_url ? externalLabel(task.external_system) : "",
        ]
          .filter(Boolean)
          .join(" · "),
        badgeText: task.priority,
        badgeTone: pr === "urgent" || pr === "high" ? "high" : pr === "low" ? "low" : "medium",
        valueText: `${task.actual_hours.toFixed(1)}h / ${task.estimated_hours.toFixed(1)}h`,
        dateText: task.due_date ? `Due ${formatDate(task.due_date)}` : undefined,
      };
    });
  }, [rows, phases.data]);

  const closeDialogs = () => {
    setCreating(null);
    setDependencyFor(null);
    setCommentFor(null);
    setDetailFor(null);
    action.setError(null);
  };

  const submitCreate = () => {
    if (!creating) return;
    const hours = Number(creating.estimatedHours || "0");
    if (!Number.isFinite(hours) || hours < 0) {
      action.setError("Estimated hours must be zero or more.");
      return;
    }
    void action.run(
      () =>
        createProjectTask(projectId, {
          title: creating.title.trim(),
          description: blankToNull(creating.description),
          phase_id: blankToNull(creating.phaseId),
          priority: creating.priority,
          assigned_user_id: blankToNull(creating.assignedUserId),
          due_date: blankToNull(creating.dueDate),
          estimated_hours: hours,
          is_billable: creating.billable,
          is_customer_visible: creating.customerVisible,
        }),
      () => {
        closeDialogs();
        setNotice("Task created.");
        tasks.reload();
        onChanged();
      }
    );
  };

  const changeStatus = async (task: ProjectTask, status: ProjectTaskStatus) => {
    if (rowBusy) return;
    setRowBusy(task.id);
    setRowError(null);
    setNotice(null);
    try {
      await updateProjectTask(projectId, task.id, { status });
      tasks.reload();
      onChanged();
    } catch (err) {
      // e.g. HTTP 409 when prerequisite tasks are not Completed yet - show the server's explanation verbatim.
      setRowError(extractBackendDetail(err));
    } finally {
      setRowBusy(null);
    }
  };

  const submitDependency = () => {
    if (!dependencyFor || !dependsOnId) return;
    void action.run(
      () =>
        apiClient.post(`/api/v1/software-projects/${projectId}/tasks/${dependencyFor.id}/dependencies`, {
          depends_on_task_id: dependsOnId,
          dependency_type: "finish_to_start",
        }),
      () => {
        closeDialogs();
        setNotice("Dependency added: the task cannot be completed until its prerequisite is Completed.");
      }
    );
  };

  const submitComment = () => {
    if (!commentFor || !commentBody.trim()) return;
    void action.run(
      () =>
        apiClient.post(`/api/v1/software-projects/${projectId}/tasks/${commentFor.id}/comments`, {
          body: commentBody.trim(),
          is_internal: commentInternal,
        }),
      () => {
        closeDialogs();
        setCommentBody("");
        setNotice("Comment added.");
      }
    );
  };

  return (
    <section className="swl-panel" aria-labelledby="tasks-heading">
      <div className="swl-panel-head">
        <div>
          <h3 id="tasks-heading">Tasks</h3>
          <p>Work items tracked against this project. Actual hours include all recorded time, whatever its billing status.</p>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <ViewModeToggle mode={displayMode} onChange={handleDisplayModeChange} />
          {canEdit && (
            <button type="button" className="sw-btn-primary" onClick={() => { action.setError(null); setCreating(emptyForm); }}>
              + Add Task
            </button>
          )}
        </div>
      </div>

      <div className="swl-toolbar">
        <div>
          <label htmlFor="task-status-filter">Status</label>
          <select id="task-status-filter" className="sw-filter-select" value={statusFilter} onChange={(e) => { setOffset(0); setStatusFilter(e.target.value); }}>
            <option value="">All statuses</option>
            {PROJECT_TASK_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
      </div>

      {notice && <Notice>{notice}</Notice>}
      {rowError && <Notice tone="warn">{rowError}</Notice>}
      {tasks.error && <Notice tone="warn">{tasks.error}</Notice>}

      {tasks.loading ? (
        <LoadingRows />
      ) : rows.length === 0 && !tasks.error ? (
        <EmptyState title={statusFilter ? `No ${statusFilter} tasks` : "No tasks yet"}>
          {canEdit ? "Add the first task to start tracking delivery work." : "Tasks will appear here once the team adds them."}
        </EmptyState>
      ) : displayMode === "board" ? (
        <KanbanBoard
          columns={kanbanColumns}
          items={kanbanItems}
          canMove={canEdit && rowBusy === null}
          onMoveCard={async (taskId, nextStatus) => {
            const found = rows.find((t) => t.id === taskId);
            if (found) await changeStatus(found, nextStatus as ProjectTaskStatus);
          }}
          onCardClick={(taskId) => {
            const found = rows.find((t) => t.id === taskId);
            if (found) setDetailFor(found);
          }}
          emptyColumnText="Drop task here"
        />
      ) : (
        <>
          <div className="swl-table-scroll">
            <table className="sw-data-table">
              <thead>
                <tr>
                  <th>Task</th>
                  <th>Phase</th>
                  <th>Priority</th>
                  <th style={{ minWidth: 150 }}>Status</th>
                  <th>Due</th>
                  <th>Hours (actual / est.)</th>
                  {canEdit && <th aria-label="Actions" />}
                </tr>
              </thead>
              <tbody>
                {rows.map((task) => (
                  <tr key={task.id}>
                    <td>
                      <strong>{task.title}</strong>
                      <div className="swl-muted">
                        {task.is_billable ? "Billable" : "Non-billable"}
                        {task.is_customer_visible ? " · Customer visible" : ""}
                        {task.change_request_id ? " · From change request" : ""}
                        {isSafeHttpUrl(task.external_url) && (
                          <>
                            {" · "}
                            <a
                              href={task.external_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="ui-link"
                              onClick={(e) => e.stopPropagation()}
                            >
                              {externalLabel(task.external_system)}
                              {task.external_id ? ` (${task.external_id})` : ""} ↗
                            </a>
                          </>
                        )}
                      </div>
                    </td>
                    <td>{phaseName(task.phase_id)}</td>
                    <td><StatusBadge status={task.priority === "Urgent" ? "Rejected" : task.priority === "High" ? "Pending" : "Draft"} />{" "}<span className="swl-muted">{task.priority}</span></td>
                    <td>
                      {canEdit ? (
                        <select
                          className="sw-filter-select"
                          aria-label={`Status of ${task.title}`}
                          value={task.status}
                          disabled={rowBusy === task.id}
                          onChange={(e) => void changeStatus(task, e.target.value as ProjectTaskStatus)}
                        >
                          {PROJECT_TASK_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
                        </select>
                      ) : (
                        <StatusBadge status={task.status} />
                      )}
                    </td>
                    <td>{formatDate(task.due_date)}</td>
                    <td>{task.actual_hours.toFixed(1)} / {task.estimated_hours.toFixed(1)}</td>
                    {canEdit && (
                      <td>
                        <div className="swl-actions-cell">
                          <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => { action.setError(null); setDependsOnId(""); setDependencyFor(task); }}>
                            Dependency
                          </button>
                          <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => { action.setError(null); setCommentBody(""); setCommentInternal(true); setCommentFor(task); }}>
                            Comment
                          </button>
                          <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => setDetailFor(task)}>
                            Details &amp; files
                          </button>
                        </div>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="swl-toolbar" style={{ justifyContent: "flex-end", marginTop: 12, marginBottom: 0 }}>
            <button type="button" className="sw-btn-secondary swl-btn-small" disabled={offset === 0 || tasks.loading} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>
              Previous
            </button>
            <span className="swl-muted">Showing {offset + 1}–{offset + rows.length}</span>
            <button type="button" className="sw-btn-secondary swl-btn-small" disabled={rows.length < PAGE_SIZE || tasks.loading} onClick={() => setOffset(offset + PAGE_SIZE)}>
              Next
            </button>
          </div>
        </>
      )}

      {creating && (
        <Dialog title="Add Task" submitLabel="Create Task" onClose={closeDialogs} onSubmit={submitCreate} busy={action.busy} error={action.error} submitDisabled={creating.title.trim().length < 2} wide>
          <div className="sw-form-group">
            <label htmlFor="tk-title">Title *</label>
            <input id="tk-title" className="sw-form-input" value={creating.title} maxLength={255} onChange={(e) => setCreating({ ...creating, title: e.target.value })} required />
          </div>
          <div className="sw-form-group">
            <label htmlFor="tk-desc">Description</label>
            <textarea id="tk-desc" className="sw-form-textarea" value={creating.description} onChange={(e) => setCreating({ ...creating, description: e.target.value })} />
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="tk-phase">Phase</label>
              <select id="tk-phase" className="sw-form-select" value={creating.phaseId} onChange={(e) => setCreating({ ...creating, phaseId: e.target.value })}>
                <option value="">No phase</option>
                {(phases.data ?? []).map((p) => <option key={p.id} value={p.id}>{p.sequence}. {p.name}</option>)}
              </select>
            </div>
            <div className="sw-form-group">
              <label htmlFor="tk-priority">Priority</label>
              <select id="tk-priority" className="sw-form-select" value={creating.priority} onChange={(e) => setCreating({ ...creating, priority: e.target.value as LifecyclePriority })}>
                {LIFECYCLE_PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
              </select>
            </div>
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="tk-assignee">Assignee</label>
              <select id="tk-assignee" className="sw-form-select" value={creating.assignedUserId} onChange={(e) => setCreating({ ...creating, assignedUserId: e.target.value })}>
                <option value="">Unassigned</option>
                {users.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
              </select>
            </div>
            <div className="sw-form-group">
              <label htmlFor="tk-due">Due date</label>
              <input id="tk-due" className="sw-form-input" type="date" value={creating.dueDate} onChange={(e) => setCreating({ ...creating, dueDate: e.target.value })} />
            </div>
          </div>
          <div className="sw-form-group">
            <label htmlFor="tk-hours">Estimated hours</label>
            <input id="tk-hours" className="sw-form-input" type="number" min={0} step="0.25" value={creating.estimatedHours} onChange={(e) => setCreating({ ...creating, estimatedHours: e.target.value })} />
          </div>
          <label className="swl-checkbox"><input type="checkbox" checked={creating.billable} onChange={(e) => setCreating({ ...creating, billable: e.target.checked })} /> Billable to the customer</label>
          <label className="swl-checkbox"><input type="checkbox" checked={creating.customerVisible} onChange={(e) => setCreating({ ...creating, customerVisible: e.target.checked })} /> Visible to the customer in the portal</label>
        </Dialog>
      )}

      {dependencyFor && (
        <Dialog title={`Add dependency: ${dependencyFor.title}`} submitLabel="Add Dependency" onClose={closeDialogs} onSubmit={submitDependency} busy={action.busy} error={action.error} submitDisabled={!dependsOnId}>
          <div className="sw-form-group">
            <label htmlFor="dep-task">This task can only finish after…</label>
            <select id="dep-task" className="sw-form-select" value={dependsOnId} onChange={(e) => setDependsOnId(e.target.value)} required>
              <option value="">Select a prerequisite task</option>
              {rows.filter((t) => t.id !== dependencyFor.id).map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
            </select>
            <span className="swl-muted">Finish-to-start. The server rejects circular dependencies.</span>
          </div>
        </Dialog>
      )}

      {detailFor && (
        <TaskDetailDialog
          projectId={projectId}
          task={detailFor}
          phaseName={phaseName(detailFor.phase_id)}
          canEdit={canEdit}
          submitted={submittedByTask[detailFor.id] ?? []}
          onSubmitted={(attachment) => {
            setSubmittedByTask((current) => ({ ...current, [detailFor.id]: [attachment, ...(current[detailFor.id] ?? [])] }));
            setNotice(`Attachment "${attachment.fileName}" saved to the task.`);
          }}
          onAddDependency={() => {
            const task = detailFor;
            setDetailFor(null);
            action.setError(null);
            setDependsOnId("");
            setDependencyFor(task);
          }}
          onAddComment={() => {
            const task = detailFor;
            setDetailFor(null);
            action.setError(null);
            setCommentBody("");
            setCommentInternal(true);
            setCommentFor(task);
          }}
          onClose={() => setDetailFor(null)}
        />
      )}

      {commentFor && (
        <Dialog title={`Comment on: ${commentFor.title}`} submitLabel="Add Comment" onClose={closeDialogs} onSubmit={submitComment} busy={action.busy} error={action.error} submitDisabled={!commentBody.trim()}>
          <div className="sw-form-group">
            <label htmlFor="cm-body">Comment *</label>
            <textarea id="cm-body" className="sw-form-textarea" value={commentBody} maxLength={5000} onChange={(e) => setCommentBody(e.target.value)} required />
          </div>
          <label className="swl-checkbox"><input type="checkbox" checked={commentInternal} onChange={(e) => setCommentInternal(e.target.checked)} /> Internal note (hidden from the customer)</label>
        </Dialog>
      )}
    </section>
  );
}
