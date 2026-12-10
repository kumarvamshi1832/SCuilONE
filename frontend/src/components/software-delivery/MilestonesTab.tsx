import { useState } from "react";
import { getProjectHealth, listProjectPhases } from "../../services/softwareLifecycleService";
import {
  MILESTONE_STATUSES,
  createTechnicalMilestone,
  listTechnicalMilestones,
  updateTechnicalMilestone,
  type MilestoneStatus,
  type TechnicalMilestone,
  type TechnicalMilestoneUpdate,
} from "../../services/softwareMilestoneService";
import type { User } from "../../types/user";
import {
  Dialog,
  EmptyState,
  Metric,
  Notice,
  StatusBadge,
  blankToNull,
  formatDate,
  useAction,
  useLoad,
} from "./lifecycleShared";

interface Props {
  projectId: string;
  canEdit: boolean;
  users: User[];
  onChanged: () => void;
}

/** One saved milestone, as the table and the edit form use it. */
interface MilestoneRow {
  id: string;
  name: string;
  sequence: number;
  phaseId: string | null;
  status: string;
  dueDate: string | null;
  completionDate: string | null;
  completionCondition: string | null;
  deliverables: string | null;
  responsibleUserId: string | null;
  requiresApproval: boolean;
  customerVisible: boolean;
  delayReason?: string | null;
  approvedAt?: string | null;
}

const toRow = (m: TechnicalMilestone): MilestoneRow => ({
  id: m.id,
  name: m.name,
  sequence: m.sequence,
  phaseId: m.phase_id,
  status: m.status,
  dueDate: m.due_date,
  completionDate: m.completion_date,
  completionCondition: m.completion_condition,
  deliverables: m.deliverables,
  responsibleUserId: m.responsible_user_id,
  requiresApproval: m.requires_customer_approval,
  customerVisible: m.is_customer_visible,
  delayReason: m.delay_reason,
  approvedAt: m.customer_approved_at,
});

interface CreateForm {
  name: string;
  sequence: string;
  phaseId: string;
  dueDate: string;
  responsibleId: string;
  completionCondition: string;
  deliverables: string;
  requiresApproval: boolean;
  customerVisible: boolean;
}

interface EditForm {
  name: string;
  status: MilestoneStatus;
  dueDate: string;
  completionDate: string;
  delayReason: string;
  completionCondition: string;
  deliverables: string;
  responsibleId: string;
  requiresApproval: boolean;
  customerVisible: boolean;
}

const emptyForm: CreateForm = {
  name: "",
  sequence: "1",
  phaseId: "",
  dueDate: "",
  responsibleId: "",
  completionCondition: "",
  deliverables: "",
  requiresApproval: false,
  customerVisible: true,
};

const toEditForm = (item: MilestoneRow): EditForm => ({
  name: item.name,
  status: (MILESTONE_STATUSES as readonly string[]).includes(item.status) ? (item.status as MilestoneStatus) : "Pending",
  dueDate: item.dueDate ?? "",
  completionDate: item.completionDate ?? "",
  delayReason: item.delayReason ?? "",
  completionCondition: item.completionCondition ?? "",
  deliverables: item.deliverables ?? "",
  responsibleId: item.responsibleUserId ?? "",
  requiresApproval: item.requiresApproval,
  customerVisible: item.customerVisible,
});

/** Only the fields the user actually changed are sent, so an edit never re-triggers side effects of untouched fields. */
export function buildMilestoneChanges(item: MilestoneRow, form: EditForm): TechnicalMilestoneUpdate {
  const changes: TechnicalMilestoneUpdate = {};
  if (form.name.trim() !== item.name) changes.name = form.name.trim();
  if (form.status !== item.status) changes.status = form.status;
  if (blankToNull(form.dueDate) !== item.dueDate) changes.due_date = blankToNull(form.dueDate);
  if (form.status === "Completed" && blankToNull(form.completionDate) !== item.completionDate) changes.completion_date = blankToNull(form.completionDate);
  if (form.status === "Delayed" && form.delayReason.trim() !== (item.delayReason ?? "")) changes.delay_reason = blankToNull(form.delayReason.trim());
  if (blankToNull(form.completionCondition) !== item.completionCondition) changes.completion_condition = blankToNull(form.completionCondition);
  if (blankToNull(form.deliverables) !== item.deliverables) changes.deliverables = blankToNull(form.deliverables);
  if (blankToNull(form.responsibleId) !== item.responsibleUserId) changes.responsible_user_id = blankToNull(form.responsibleId);
  if (form.requiresApproval !== item.requiresApproval) changes.requires_customer_approval = form.requiresApproval;
  if (form.customerVisible !== item.customerVisible) changes.is_customer_visible = form.customerVisible;
  return changes;
}

export default function MilestonesTab({ projectId, canEdit, users, onChanged }: Props) {
  const health = useLoad(() => getProjectHealth(projectId), [projectId]);
  const phases = useLoad(() => listProjectPhases(projectId), [projectId]);
  const action = useAction();

  // The result carries its project id, so a slow answer is never shown under another project.
  const list = useLoad(async () => ({ projectId, items: await listTechnicalMilestones(projectId) }), [projectId]);
  const loaded = list.data?.projectId === projectId ? list.data.items : undefined;
  const listUnavailable = loaded === null;
  const milestones = loaded ? loaded.map(toRow) : null;

  const [creating, setCreating] = useState<CreateForm | null>(null);
  const [editing, setEditing] = useState<{ item: MilestoneRow; form: EditForm } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const userName = (id: string | null) => (id ? users.find((u) => u.id === id)?.full_name ?? "Unknown user" : "Unassigned");
  const phaseLabel = (id: string | null) => {
    if (!id) return "No phase";
    const phase = phases.data?.find((p) => p.id === id);
    return phase ? `${phase.sequence}. ${phase.name}` : "Phase";
  };

  const close = () => {
    if (action.busy) return;
    setCreating(null);
    setEditing(null);
    action.setError(null);
  };

  const submitCreate = () => {
    if (!creating) return;
    const form = creating;
    const sequence = Math.max(1, Math.trunc(Number(form.sequence) || 1));
    void action.run(
      () =>
        createTechnicalMilestone(projectId, {
          name: form.name.trim(),
          sequence,
          phase_id: blankToNull(form.phaseId),
          due_date: blankToNull(form.dueDate),
          responsible_user_id: blankToNull(form.responsibleId),
          completion_condition: blankToNull(form.completionCondition),
          deliverables: blankToNull(form.deliverables),
          requires_customer_approval: form.requiresApproval,
          is_customer_visible: form.customerVisible,
        }),
      (created) => {
        setCreating(null);
        setNotice(`Milestone "${created.name}" was saved.`);
        list.reload();
        health.reload();
        onChanged();
      }
    );
  };

  const changes = editing ? buildMilestoneChanges(editing.item, editing.form) : {};
  const hasChanges = Object.keys(changes).length > 0;

  const submitEdit = () => {
    if (!editing || !hasChanges) return;
    const { item } = editing;
    void action.run(
      () => updateTechnicalMilestone(projectId, item.id, changes),
      (updated) => {
        setEditing(null);
        setNotice(
          updated.status === "Awaiting Approval"
            ? `"${item.name}" is awaiting customer approval. The customer has been notified.`
            : `"${item.name}" was updated. Status: ${updated.status}.`
        );
        list.reload();
        health.reload();
        onChanged();
      }
    );
  };

  const h = health.data;
  const createInvalid = !creating || creating.name.trim().length < 2 || !(Number(creating.sequence) >= 1);
  const editInvalid = !editing || editing.form.name.trim().length < 2;

  return (
    <section aria-label="Technical milestones">
      <div className="swl-panel-head">
        <div>
          <h3>Technical milestones</h3>
          <p>Delivery checkpoints with an optional customer approval step. Payment milestones live on the contract.</p>
        </div>
        {canEdit && (
          <button
            type="button"
            className="sw-btn-primary"
            onClick={() => {
              action.setError(null);
              setCreating({ ...emptyForm, sequence: String(Math.max(0, ...(milestones ?? []).map((m) => m.sequence)) + 1) });
            }}
          >
            + New Milestone
          </button>
        )}
      </div>

      <h4 className="swl-subhead">Project milestone statistics (from the server)</h4>
      {health.loading ? (
        <div className="swl-metrics" aria-busy="true">
          <Metric label="Milestones" value="…" />
        </div>
      ) : h ? (
        <div className="swl-metrics" style={{ marginBottom: 14 }}>
          <Metric label="Milestones completed" value={`${h.milestones.completed} / ${h.milestones.total}`} sub={`${Math.round(h.milestones.completion_percent)}% of this project's milestones`} />
          <Metric label="Overdue" value={h.milestones.overdue_count} sub="Not finished and past their due date" />
          <Metric label="Due in 14 days" value={h.milestones.upcoming_14d_count} />
          <Metric label="Project health" value={h.health} sub={`Overall progress ${Math.round(h.overall_progress_percent)}%`} />
        </div>
      ) : null}
      {health.error && <Notice tone="warn">{health.error}</Notice>}
      {notice && <Notice>{notice}</Notice>}

      {list.error && (
        <Notice tone="warn">
          Milestones could not be loaded. {list.error}{" "}
          <button type="button" className="sw-btn-secondary swl-btn-small" onClick={list.reload}>
            Try again
          </button>
        </Notice>
      )}

      {listUnavailable && (
        <Notice tone="warn">
          This server does not provide a milestone list yet, so milestones cannot be listed or edited here. New
          milestones are still saved and counted in the statistics above.
        </Notice>
      )}

      {!milestones ? (
        list.error || listUnavailable ? null : <p className="swl-muted" aria-busy="true">Loading milestones…</p>
      ) : milestones.length === 0 ? (
        <EmptyState title="No milestones yet">Milestones added to this project are listed here.</EmptyState>
      ) : (
        <>
          <div className="swl-table-scroll">
            <table className="sw-data-table">
              <thead>
                <tr>
                  <th>Milestone</th>
                  <th>Status</th>
                  <th>Due</th>
                  <th>Responsible</th>
                  <th>Approval</th>
                  <th>Customer</th>
                  {canEdit && <th aria-label="Actions" />}
                </tr>
              </thead>
              <tbody>
                {milestones.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <strong>
                        {item.sequence}. {item.name}
                      </strong>
                      <div className="swl-muted">{phaseLabel(item.phaseId)}</div>
                      {item.completionCondition ? <div className="swl-muted">Done when: {item.completionCondition}</div> : null}
                      {item.deliverables ? <div className="swl-muted">Deliverables: {item.deliverables}</div> : null}
                    </td>
                    <td>
                      <StatusBadge status={item.status} />
                      {item.completionDate ? <div className="swl-muted">Completed {formatDate(item.completionDate)}</div> : null}
                      {item.status === "Delayed" && item.delayReason ? <div className="swl-muted">Reason: {item.delayReason}</div> : null}
                    </td>
                    <td>{formatDate(item.dueDate)}</td>
                    <td>{userName(item.responsibleUserId)}</td>
                    <td>
                      {item.requiresApproval ? "Customer approval required" : "Not required"}
                      {item.approvedAt ? <div className="swl-muted">Approved {formatDate(item.approvedAt)}</div> : null}
                    </td>
                    <td>{item.customerVisible ? "Visible" : "Hidden"}</td>
                    {canEdit && (
                      <td>
                        <button
                          type="button"
                          className="sw-btn-secondary swl-btn-small"
                          onClick={() => {
                            action.setError(null);
                            setEditing({ item, form: toEditForm(item) });
                          }}
                        >
                          Edit
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {creating && (
        <Dialog title="New technical milestone" submitLabel="Create Milestone" onClose={close} onSubmit={submitCreate} busy={action.busy} error={action.error} submitDisabled={createInvalid} wide>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="ms-name">Name *</label>
              <input id="ms-name" className="sw-form-input" minLength={2} maxLength={200} value={creating.name} onChange={(e) => setCreating({ ...creating, name: e.target.value })} required />
            </div>
            <div className="sw-form-group">
              <label htmlFor="ms-seq">Sequence *</label>
              <input id="ms-seq" className="sw-form-input" type="number" min="1" step="1" value={creating.sequence} onChange={(e) => setCreating({ ...creating, sequence: e.target.value })} />
            </div>
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="ms-phase">Phase</label>
              <select id="ms-phase" className="sw-form-select" value={creating.phaseId} onChange={(e) => setCreating({ ...creating, phaseId: e.target.value })}>
                <option value="">No phase</option>
                {(phases.data ?? []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.sequence}. {p.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="sw-form-group">
              <label htmlFor="ms-due">Due date</label>
              <input id="ms-due" className="sw-form-input" type="date" value={creating.dueDate} onChange={(e) => setCreating({ ...creating, dueDate: e.target.value })} />
            </div>
          </div>
          <div className="sw-form-group">
            <label htmlFor="ms-resp">Responsible person</label>
            <select id="ms-resp" className="sw-form-select" value={creating.responsibleId} onChange={(e) => setCreating({ ...creating, responsibleId: e.target.value })}>
              <option value="">Unassigned</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.full_name}
                </option>
              ))}
            </select>
          </div>
          <div className="sw-form-group">
            <label htmlFor="ms-cond">Completion condition</label>
            <textarea id="ms-cond" className="sw-form-textarea" value={creating.completionCondition} onChange={(e) => setCreating({ ...creating, completionCondition: e.target.value })} />
          </div>
          <div className="sw-form-group">
            <label htmlFor="ms-deliv">Deliverables</label>
            <textarea id="ms-deliv" className="sw-form-textarea" value={creating.deliverables} onChange={(e) => setCreating({ ...creating, deliverables: e.target.value })} />
          </div>
          <label className="swl-checkbox">
            <input type="checkbox" checked={creating.requiresApproval} onChange={(e) => setCreating({ ...creating, requiresApproval: e.target.checked })} />
            <span>Requires customer approval before it can be completed</span>
          </label>
          <label className="swl-checkbox">
            <input type="checkbox" checked={creating.customerVisible} onChange={(e) => setCreating({ ...creating, customerVisible: e.target.checked })} />
            <span>Visible to the customer in their portal</span>
          </label>
        </Dialog>
      )}

      {editing && (
        <Dialog title={`Edit milestone: ${editing.item.name}`} submitLabel="Save Changes" onClose={close} onSubmit={submitEdit} busy={action.busy} error={action.error} submitDisabled={!hasChanges || editInvalid} wide>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="mse-name">Name *</label>
              <input id="mse-name" className="sw-form-input" minLength={2} maxLength={200} value={editing.form.name} onChange={(e) => setEditing({ ...editing, form: { ...editing.form, name: e.target.value } })} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="mse-status">Status</label>
              <select id="mse-status" className="sw-form-select" value={editing.form.status} onChange={(e) => setEditing({ ...editing, form: { ...editing.form, status: e.target.value as MilestoneStatus } })}>
                {MILESTONE_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>
          </div>
          {editing.form.status === "Awaiting Approval" && <p className="swl-muted">The customer is notified to accept this milestone in the portal.</p>}
          {editing.form.status === "Completed" && editing.form.requiresApproval && (
            <p className="swl-muted">The server refuses completion until the customer has approved this milestone.</p>
          )}
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="mse-due">Due date</label>
              <input id="mse-due" className="sw-form-input" type="date" value={editing.form.dueDate} onChange={(e) => setEditing({ ...editing, form: { ...editing.form, dueDate: e.target.value } })} />
            </div>
            {editing.form.status === "Completed" && (
              <div className="sw-form-group">
                <label htmlFor="mse-done">Completion date</label>
                <input id="mse-done" className="sw-form-input" type="date" value={editing.form.completionDate} onChange={(e) => setEditing({ ...editing, form: { ...editing.form, completionDate: e.target.value } })} />
              </div>
            )}
          </div>
          {editing.form.status === "Delayed" && (
            <div className="sw-form-group">
              <label htmlFor="mse-delay">Delay reason</label>
              <textarea id="mse-delay" className="sw-form-textarea" value={editing.form.delayReason} onChange={(e) => setEditing({ ...editing, form: { ...editing.form, delayReason: e.target.value } })} />
            </div>
          )}
          <div className="sw-form-group">
            <label htmlFor="mse-resp">Responsible person</label>
            <select id="mse-resp" className="sw-form-select" value={editing.form.responsibleId} onChange={(e) => setEditing({ ...editing, form: { ...editing.form, responsibleId: e.target.value } })}>
              <option value="">Unassigned</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.full_name}
                </option>
              ))}
            </select>
          </div>
          <div className="sw-form-group">
            <label htmlFor="mse-cond">Completion condition</label>
            <textarea id="mse-cond" className="sw-form-textarea" value={editing.form.completionCondition} onChange={(e) => setEditing({ ...editing, form: { ...editing.form, completionCondition: e.target.value } })} />
          </div>
          <div className="sw-form-group">
            <label htmlFor="mse-deliv">Deliverables</label>
            <textarea id="mse-deliv" className="sw-form-textarea" value={editing.form.deliverables} onChange={(e) => setEditing({ ...editing, form: { ...editing.form, deliverables: e.target.value } })} />
          </div>
          <label className="swl-checkbox">
            <input type="checkbox" checked={editing.form.requiresApproval} onChange={(e) => setEditing({ ...editing, form: { ...editing.form, requiresApproval: e.target.checked } })} />
            <span>Requires customer approval before it can be completed</span>
          </label>
          <label className="swl-checkbox">
            <input type="checkbox" checked={editing.form.customerVisible} onChange={(e) => setEditing({ ...editing, form: { ...editing.form, customerVisible: e.target.checked } })} />
            <span>Visible to the customer in their portal</span>
          </label>
          {!hasChanges && <p className="swl-muted">Change at least one field to save.</p>}
        </Dialog>
      )}
    </section>
  );
}
