import { useEffect, useState } from "react";
import { addTaskAttachment } from "../../services/softwareMilestoneService";
import type { ProjectTask } from "../../types/softwareLifecycle";
import AttachmentForm, { SubmittedAttachmentList, type AttachmentPayload, type SubmittedAttachment } from "./AttachmentForm";
import { StatusBadge, formatDate } from "./lifecycleShared";

interface TaskDetailDialogProps {
  projectId: string;
  task: ProjectTask;
  phaseName: string;
  canEdit: boolean;
  /** Attachments the server confirmed for this task during this visit (kept by the parent while the screen is open). */
  submitted: SubmittedAttachment[];
  onSubmitted: (attachment: SubmittedAttachment) => void;
  onAddDependency: () => void;
  onAddComment: () => void;
  onClose: () => void;
}

type DetailTab = "details" | "files";

function isSafeHttpUrl(url?: string | null): url is string {
  if (!url) return false;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

function formatExternalSystem(system?: string | null): string {
  if (!system) return "External";
  const lower = system.toLowerCase();
  if (lower === "github") return "GitHub";
  if (lower === "jira") return "Jira";
  return system;
}

/**
 * Task detail view: what the task list returns about the task, plus the attachment action. The attachment action exists on
 * the API as a link-based record (POST .../tasks/{id}/attachments); there is no endpoint to list earlier attachments.
 */
export default function TaskDetailDialog({
  projectId,
  task,
  phaseName,
  canEdit,
  submitted,
  onSubmitted,
  onAddDependency,
  onAddComment,
  onClose,
}: TaskDetailDialogProps) {
  const [tab, setTab] = useState<DetailTab>("details");

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const send = async (payload: AttachmentPayload): Promise<void> => {
    const result = await addTaskAttachment(projectId, task.id, payload);
    onSubmitted({
      id: result.id,
      fileName: result.file_name,
      // The create response does not echo the link, so the submitted (validated) value is shown.
      fileUrl: payload.file_url,
      customerVisible: result.is_customer_visible,
      context: `Task: ${task.title}`,
      mimeType: payload.mime_type,
      fileSize: payload.file_size,
      // The create response carries no timestamp or revision for task attachments, so the device time is used and labelled as such.
      submittedAt: new Date().toISOString(),
      submittedAtSource: "device",
    });
  };

  return (
    <div className="sw-modal-overlay" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <div className="sw-modal-card" style={{ maxWidth: 680 }} role="dialog" aria-modal="true" aria-label={`Task ${task.title}`}>
        <div className="sw-modal-header">
          <h2>{task.title}</h2>
          <button type="button" className="sw-btn-icon" aria-label="Close dialog" onClick={onClose}>
            ✕
          </button>
        </div>
        <div className="sw-modal-body">
          <div className="swl-tabs" role="tablist" aria-label="Task sections">
            {(
              [
                ["details", "Details"],
                ["files", "Attachments"],
              ] as const
            ).map(([key, label]) => (
              <button key={key} type="button" role="tab" aria-selected={tab === key} className={`swl-tab${tab === key ? " active" : ""}`} onClick={() => setTab(key)}>
                {label}
              </button>
            ))}
          </div>

          {tab === "details" && (
            <div role="tabpanel">
              <dl className="swl-kv">
                <div>
                  <dt>Status</dt>
                  <dd>
                    <StatusBadge status={task.status} />
                  </dd>
                </div>
                <div>
                  <dt>Priority</dt>
                  <dd>{task.priority}</dd>
                </div>
                <div>
                  <dt>Phase</dt>
                  <dd>{phaseName}</dd>
                </div>
                <div>
                  <dt>Due date</dt>
                  <dd>{formatDate(task.due_date)}</dd>
                </div>
                <div>
                  <dt>Hours (actual / estimated)</dt>
                  <dd>
                    {task.actual_hours.toFixed(1)} / {task.estimated_hours.toFixed(1)}
                  </dd>
                </div>
                <div>
                  <dt>Billing</dt>
                  <dd>{task.is_billable ? "Billable" : "Non-billable"}</dd>
                </div>
                <div>
                  <dt>Customer portal</dt>
                  <dd>{task.is_customer_visible ? "Visible to the customer" : "Internal only"}</dd>
                </div>
                <div>
                  <dt>Origin</dt>
                  <dd>{task.change_request_id ? "Created from a change request" : "Created by the project team"}</dd>
                </div>
                {(task.external_system || task.external_id || task.external_url) && (
                  <div>
                    <dt>{formatExternalSystem(task.external_system)} Link</dt>
                    <dd>
                      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
                        {task.external_id && <span>{task.external_id}</span>}
                        {isSafeHttpUrl(task.external_url) ? (
                          <a
                            href={task.external_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="ui-link"
                            style={{ wordBreak: "break-all" }}
                          >
                            {task.external_url} ↗
                          </a>
                        ) : (
                          task.external_url && <span>{task.external_url}</span>
                        )}
                      </div>
                    </dd>
                  </div>
                )}
              </dl>
              {canEdit && (
                <div className="swl-toolbar" style={{ marginTop: 14 }}>
                  <button type="button" className="sw-btn-secondary" onClick={onAddDependency}>
                    Add dependency
                  </button>
                  <button type="button" className="sw-btn-secondary" onClick={onAddComment}>
                    Add comment
                  </button>
                  <button type="button" className="sw-btn-secondary" onClick={() => setTab("files")}>
                    Attach a file
                  </button>
                </div>
              )}
            </div>
          )}

          {tab === "files" && (
            <div role="tabpanel">
              {canEdit ? (
                <AttachmentForm idPrefix={`task-att-${task.id}`} defaultCustomerVisible={false} onSubmit={send} />
              ) : (
                <p className="swl-muted">You need project update access to add attachments.</p>
              )}
              <SubmittedAttachmentList items={submitted} />
            </div>
          )}
        </div>
        <div className="sw-modal-footer">
          <button type="button" className="sw-btn-secondary" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
