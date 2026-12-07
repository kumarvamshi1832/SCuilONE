import { useState } from "react";
import { Link } from "react-router-dom";
import {
  PORTAL_CR_PRIORITIES,
  acceptPortalHandover,
  approvePortalMilestone,
  createPortalChangeRequest,
  getPortalProjectOverview,
  submitPortalProjectFeedback,
  type PortalCrPriority,
} from "../../services/customerPortalSoftwareService";
import {
  PortalBadge,
  PortalDialog,
  PortalEmpty,
  PortalNotice,
  PortalProgress,
  PortalSkeleton,
  formatPortalDate,
  formatPortalDateTime,
  portalError,
  usePortalAction,
  usePortalLoad,
} from "./portalSoftwareShared";
import "./PortalSoftware.css";

interface Props {
  projectId: string;
}

type DialogState =
  | { kind: "handover" }
  | { kind: "feedback" }
  | { kind: "change" }
  | null;

/**
 * What the customer sees and can do for one project: progress, phases, milestones to approve, deliverables, handover
 * acceptance, feedback and change requests. Everything comes from /customer-portal/software/projects/{id}/overview
 * and the customer's own notifications; nothing is computed from placeholders.
 */
export default function PortalProjectProgress({ projectId }: Props) {
  const overview = usePortalLoad(() => getPortalProjectOverview(projectId), [projectId], "Unable to load the project progress.");
  const action = usePortalAction();
  const [dialog, setDialog] = useState<DialogState>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [rowBusy, setRowBusy] = useState<string | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);

  const [handoverNotes, setHandoverNotes] = useState("");
  const [feedback, setFeedback] = useState({ category: "General", rating: "", comments: "" });
  const [change, setChange] = useState<{ title: string; description: string; reason: string; priority: PortalCrPriority }>({
    title: "",
    description: "",
    reason: "",
    priority: "Medium",
  });

  const close = () => {
    if (action.busy) return;
    setDialog(null);
    action.setError(null);
  };

  const approveMilestone = async (milestoneId: string, name: string) => {
    setRowBusy(milestoneId);
    setRowError(null);
    try {
      await approvePortalMilestone(projectId, milestoneId);
      setNotice(`Milestone "${name}" approved.`);
      overview.reload();
    } catch (err) {
      setRowError(portalError(err, "The milestone could not be approved."));
    } finally {
      setRowBusy(null);
    }
  };

  const submitHandover = () =>
    action.run(
      () => acceptPortalHandover(projectId, handoverNotes),
      () => {
        setDialog(null);
        setHandoverNotes("");
        setNotice("Handover accepted. Thank you.");
        overview.reload();
      },
      "The handover could not be accepted."
    );

  const ratingNumber = feedback.rating === "" ? null : Number(feedback.rating);
  const feedbackInvalid = feedback.comments.trim() === "" || (ratingNumber !== null && (ratingNumber < 1 || ratingNumber > 5));
  const submitFeedback = () =>
    action.run(
      () =>
        submitPortalProjectFeedback(projectId, {
          category: feedback.category.trim() || "General",
          rating: ratingNumber,
          comments: feedback.comments.trim(),
        }),
      () => {
        setDialog(null);
        setFeedback({ category: "General", rating: "", comments: "" });
        setNotice("Thank you. Your feedback was sent to the project team.");
      },
      "Your feedback could not be sent."
    );

  const changeInvalid = change.title.trim().length < 3 || change.description.trim().length < 5;
  const submitChange = () =>
    action.run(
      () =>
        createPortalChangeRequest({
          project_id: projectId,
          title: change.title.trim(),
          description: change.description.trim(),
          reason: change.reason.trim() || null,
          priority: change.priority,
        }),
      (result) => {
        setDialog(null);
        setChange({ title: "", description: "", reason: "", priority: "Medium" });
        setNotice(`Change request ${result.request_number} submitted. The team will review it and send an impact assessment.`);
      },
      "The change request could not be submitted."
    );

  if (overview.loading) return <PortalSkeleton rows={4} />;
  if (overview.error) return <PortalNotice tone="warn">{overview.error}</PortalNotice>;
  const data = overview.data;
  if (!data) return null;

  const handover = data.handover;

  return (
    <section className="cps-panel" aria-label="Project progress and approvals">
      <div className="cps-head">
        <div>
          <h3>Progress &amp; approvals</h3>
          <p>Overall progress is calculated by the delivery team from completed tasks, milestones and phases.</p>
        </div>
        <div className="cps-toolbar">
          <button type="button" className="btn-secondary" onClick={() => { action.setError(null); setDialog({ kind: "change" }); }}>
            Request a change
          </button>
          <button type="button" className="btn-secondary" onClick={() => { action.setError(null); setDialog({ kind: "feedback" }); }}>
            Send feedback
          </button>
        </div>
      </div>

      {notice && <PortalNotice tone="good">{notice}</PortalNotice>}
      {rowError && <PortalNotice tone="warn">{rowError}</PortalNotice>}

      <div className="cps-metrics">
        <div className="cps-metric">
          <span>Overall progress</span>
          <strong>{Math.round(data.project.overall_progress_percent)}%</strong>
          <PortalProgress percent={data.project.overall_progress_percent} />
        </div>
        <div className="cps-metric">
          <span>Health</span>
          <strong>
            <PortalBadge status={data.project.health} />
          </strong>
        </div>
        <div className="cps-metric">
          <span>Status</span>
          <strong>
            <PortalBadge status={data.project.status} />
          </strong>
        </div>
        <div className="cps-metric">
          <span>Target delivery</span>
          <strong>{formatPortalDate(data.project.target_end_date)}</strong>
        </div>
      </div>

      <PortalNotice>
        Change requests the team has assessed and sent for your approval are reviewed on the{" "}
        <Link to="/portal/change-requests">Change Requests page</Link>.
      </PortalNotice>

      <h3>Phases</h3>
      {data.phases.length === 0 ? (
        <PortalEmpty title="No phases shared yet" />
      ) : (
        <ul className="cps-list" style={{ marginBottom: 16 }}>
          {data.phases.map((phase) => (
            <li key={phase.id}>
              <span className="cps-item-title">
                {phase.sequence}. {phase.name}
              </span>
              <span style={{ display: "flex", gap: 10, alignItems: "center", minWidth: 220 }}>
                <PortalBadge status={phase.status} />
                <span style={{ flex: 1 }}>
                  <PortalProgress percent={phase.progress_percent} />
                </span>
                <span className="cps-muted">{Math.round(phase.progress_percent)}%</span>
              </span>
            </li>
          ))}
        </ul>
      )}

      <h3>Milestones</h3>
      {data.milestones.length === 0 ? (
        <PortalEmpty title="No milestones shared yet" />
      ) : (
        <div className="cps-table-wrap" style={{ marginBottom: 16 }}>
          <table className="cps-table">
            <thead>
              <tr>
                <th>Milestone</th>
                <th>Status</th>
                <th>Due</th>
                <th>Completed</th>
                <th aria-label="Actions" />
              </tr>
            </thead>
            <tbody>
              {data.milestones.map((milestone) => {
                const needsApproval = milestone.requires_customer_approval && !milestone.customer_approved_at;
                return (
                  <tr key={milestone.id}>
                    <td>{milestone.name}</td>
                    <td>
                      <PortalBadge status={milestone.status} />
                    </td>
                    <td>{formatPortalDate(milestone.due_date)}</td>
                    <td>{formatPortalDate(milestone.completion_date)}</td>
                    <td>
                      {needsApproval ? (
                        <button type="button" className="btn-primary" disabled={rowBusy === milestone.id} onClick={() => void approveMilestone(milestone.id, milestone.name)}>
                          {rowBusy === milestone.id ? "Approving…" : "Approve"}
                        </button>
                      ) : milestone.customer_approved_at ? (
                        <span className="cps-muted">Approved {formatPortalDate(milestone.customer_approved_at)}</span>
                      ) : null}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <h3>Tasks shared with you</h3>
      {data.tasks.length === 0 ? (
        <PortalEmpty title="No tasks shared yet" />
      ) : (
        <div className="cps-table-wrap" style={{ marginBottom: 16 }}>
          <table className="cps-table">
            <thead>
              <tr>
                <th>Task</th>
                <th>Status</th>
                <th>Priority</th>
                <th>Due</th>
              </tr>
            </thead>
            <tbody>
              {data.tasks.map((task) => (
                <tr key={task.id}>
                  <td>{task.title}</td>
                  <td>
                    <PortalBadge status={task.status} />
                  </td>
                  <td>{task.priority}</td>
                  <td>{formatPortalDate(task.due_date)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data.deliverables.length > 0 && (
        <>
          <h3>Deliverables</h3>
          <ul className="cps-list" style={{ marginBottom: 16 }}>
            {data.deliverables.map((file) => (
              <li key={file.id}>
                <a href={file.file_url} target="_blank" rel="noopener noreferrer">
                  {file.file_name}
                </a>
              </li>
            ))}
          </ul>
        </>
      )}

      <h3>Handover</h3>
      {!handover ? (
        <PortalEmpty title="No handover has been prepared yet" />
      ) : (
        <div className="cps-panel" style={{ marginBottom: 0 }}>
          <div className="cps-head" style={{ marginBottom: 8 }}>
            <PortalBadge status={handover.status} />
            {handover.status === "Submitted" && (
              <button type="button" className="btn-primary" onClick={() => { action.setError(null); setDialog({ kind: "handover" }); }}>
                Accept handover
              </button>
            )}
          </div>
          {handover.final_deliverables_summary && <p style={{ whiteSpace: "pre-wrap" }}>{handover.final_deliverables_summary}</p>}
          <p className="cps-muted">
            {handover.deployment_url ? (
              <>
                Deployment:{" "}
                <a href={handover.deployment_url} target="_blank" rel="noopener noreferrer">
                  {handover.deployment_url}
                </a>
                {" · "}
              </>
            ) : null}
            Warranty {formatPortalDate(handover.warranty_start_date)} – {formatPortalDate(handover.warranty_end_date)}
            {handover.customer_accepted_at ? ` · Accepted ${formatPortalDateTime(handover.customer_accepted_at)}` : ""}
          </p>
        </div>
      )}

      {dialog?.kind === "handover" && (
        <PortalDialog title="Accept project handover" submitLabel="Accept handover" onClose={close} onSubmit={submitHandover} busy={action.busy} error={action.error}>
          <PortalNotice>By accepting, you confirm the delivered work has been handed over to you. The warranty period applies from the handover.</PortalNotice>
          <div className="cps-field">
            <label htmlFor="ho-notes">Notes (optional)</label>
            <textarea id="ho-notes" rows={3} value={handoverNotes} onChange={(e) => setHandoverNotes(e.target.value)} />
          </div>
        </PortalDialog>
      )}

      {dialog?.kind === "feedback" && (
        <PortalDialog title="Send project feedback" submitLabel="Send feedback" onClose={close} onSubmit={submitFeedback} busy={action.busy} error={action.error} submitDisabled={feedbackInvalid}>
          <div className="cps-row">
            <div className="cps-field">
              <label htmlFor="fb-cat">Category</label>
              <input id="fb-cat" maxLength={50} value={feedback.category} onChange={(e) => setFeedback({ ...feedback, category: e.target.value })} />
            </div>
            <div className="cps-field">
              <label htmlFor="fb-rating">Rating (1–5, optional)</label>
              <select id="fb-rating" value={feedback.rating} onChange={(e) => setFeedback({ ...feedback, rating: e.target.value })}>
                <option value="">No rating</option>
                {[1, 2, 3, 4, 5].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="cps-field">
            <label htmlFor="fb-comments">Comments *</label>
            <textarea id="fb-comments" rows={4} maxLength={5000} value={feedback.comments} onChange={(e) => setFeedback({ ...feedback, comments: e.target.value })} required />
          </div>
        </PortalDialog>
      )}

      {dialog?.kind === "change" && (
        <PortalDialog title="Request a change" submitLabel="Submit request" onClose={close} onSubmit={submitChange} busy={action.busy} error={action.error} submitDisabled={changeInvalid}>
          <PortalNotice>The project team will assess the cost and timeline impact and ask for your approval before any change is made.</PortalNotice>
          <div className="cps-field">
            <label htmlFor="cr-title">Title *</label>
            <input id="cr-title" minLength={3} maxLength={255} value={change.title} onChange={(e) => setChange({ ...change, title: e.target.value })} required />
          </div>
          <div className="cps-field">
            <label htmlFor="cr-desc">What should change? *</label>
            <textarea id="cr-desc" rows={4} value={change.description} onChange={(e) => setChange({ ...change, description: e.target.value })} required />
          </div>
          <div className="cps-field">
            <label htmlFor="cr-reason">Why is it needed?</label>
            <textarea id="cr-reason" rows={2} value={change.reason} onChange={(e) => setChange({ ...change, reason: e.target.value })} />
          </div>
          <div className="cps-field">
            <label htmlFor="cr-priority">Priority</label>
            <select id="cr-priority" value={change.priority} onChange={(e) => setChange({ ...change, priority: e.target.value as PortalCrPriority })}>
              {PORTAL_CR_PRIORITIES.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>
        </PortalDialog>
      )}

    </section>
  );
}
