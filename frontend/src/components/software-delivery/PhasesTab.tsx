import { useState } from "react";
import {
  createProjectPhase,
  listProjectPhases,
  updateProjectPhase,
} from "../../services/softwareLifecycleService";
import {
  PROJECT_PHASE_STATUSES,
  type ProjectPhase,
  type ProjectPhaseStatus,
} from "../../types/softwareLifecycle";
import type { User } from "../../types/user";
import {
  Dialog,
  EmptyState,
  formatDate,
  LoadingRows,
  Notice,
  ProgressBar,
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

interface PhaseForm {
  sequence: string;
  name: string;
  description: string;
  plannedStart: string;
  plannedEnd: string;
  assignedUserId: string;
  customerVisible: boolean;
}

interface EditForm {
  status: ProjectPhaseStatus;
  progress: string;
  actualStart: string;
  actualCompletion: string;
  notes: string;
}

const emptyForm = (nextSequence: number): PhaseForm => ({
  sequence: String(nextSequence),
  name: "",
  description: "",
  plannedStart: "",
  plannedEnd: "",
  assignedUserId: "",
  customerVisible: true,
});

export default function PhasesTab({ projectId, canEdit, users, onChanged }: Props) {
  const phases = useLoad(() => listProjectPhases(projectId), [projectId]);
  const [creating, setCreating] = useState<PhaseForm | null>(null);
  const [editing, setEditing] = useState<{ phase: ProjectPhase; form: EditForm } | null>(null);
  const action = useAction();

  const rows = phases.data ?? [];
  const userName = (id: string | null) => users.find((u) => u.id === id)?.full_name ?? (id ? "Unknown user" : "—");

  const closeDialogs = () => {
    setCreating(null);
    setEditing(null);
    action.setError(null);
  };

  const submitCreate = () => {
    if (!creating) return;
    const sequence = Number(creating.sequence);
    if (!Number.isInteger(sequence) || sequence < 1) {
      action.setError("Sequence must be a whole number of 1 or more.");
      return;
    }
    if (creating.plannedStart && creating.plannedEnd && creating.plannedEnd < creating.plannedStart) {
      action.setError("Planned end date cannot be before the planned start date.");
      return;
    }
    void action.run(
      () =>
        createProjectPhase(projectId, {
          sequence,
          name: creating.name.trim(),
          description: blankToNull(creating.description),
          planned_start_date: blankToNull(creating.plannedStart),
          planned_end_date: blankToNull(creating.plannedEnd),
          assigned_user_id: blankToNull(creating.assignedUserId),
          is_customer_visible: creating.customerVisible,
        }),
      () => {
        closeDialogs();
        phases.reload();
        onChanged();
      }
    );
  };

  const submitEdit = () => {
    if (!editing) return;
    const progress = Number(editing.form.progress);
    if (!Number.isFinite(progress) || progress < 0 || progress > 100) {
      action.setError("Progress must be between 0 and 100.");
      return;
    }
    void action.run(
      () =>
        updateProjectPhase(projectId, editing.phase.id, {
          status: editing.form.status,
          progress_percent: progress,
          actual_start_date: blankToNull(editing.form.actualStart),
          actual_completion_date: blankToNull(editing.form.actualCompletion),
          completion_notes: blankToNull(editing.form.notes),
        }),
      () => {
        closeDialogs();
        phases.reload();
        onChanged();
      }
    );
  };

  const openEdit = (phase: ProjectPhase) => {
    action.setError(null);
    setEditing({
      phase,
      form: {
        status: (PROJECT_PHASE_STATUSES as readonly string[]).includes(phase.status)
          ? (phase.status as ProjectPhaseStatus)
          : "Not Started",
        progress: String(phase.progress_percent ?? 0),
        actualStart: phase.actual_start_date ?? "",
        actualCompletion: phase.actual_completion_date ?? "",
        notes: phase.completion_notes ?? "",
      },
    });
  };

  return (
    <section className="swl-panel" aria-labelledby="phases-heading">
      <div className="swl-panel-head">
        <div>
          <h3 id="phases-heading">Delivery Phases</h3>
          <p>Ordered stages of the project. Marking a phase Completed sets progress to 100%.</p>
        </div>
        {canEdit && (
          <button
            type="button"
            className="sw-btn-primary"
            onClick={() => {
              action.setError(null);
              setCreating(emptyForm(rows.reduce((max, p) => Math.max(max, p.sequence), 0) + 1));
            }}
          >
            + Add Phase
          </button>
        )}
      </div>

      {!canEdit && <Notice>You can view phases, but only roles with project update access can change them.</Notice>}
      {phases.error && <Notice tone="warn">{phases.error}</Notice>}

      {phases.loading ? (
        <LoadingRows />
      ) : rows.length === 0 && !phases.error ? (
        <EmptyState title="No phases defined yet">Break the project into phases to track delivery progress.</EmptyState>
      ) : (
        <div className="swl-table-scroll">
          <table className="sw-data-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Phase</th>
                <th>Status</th>
                <th style={{ minWidth: 170 }}>Progress</th>
                <th>Planned</th>
                <th>Owner</th>
                {canEdit && <th aria-label="Actions" />}
              </tr>
            </thead>
            <tbody>
              {rows.map((phase) => (
                <tr key={phase.id}>
                  <td>{phase.sequence}</td>
                  <td>
                    <strong>{phase.name}</strong>
                    {phase.description ? <div className="swl-muted">{phase.description}</div> : null}
                    {!phase.is_customer_visible ? <div className="swl-muted">Internal only</div> : null}
                  </td>
                  <td><StatusBadge status={phase.status} /></td>
                  <td><ProgressBar percent={phase.progress_percent} /></td>
                  <td>{formatDate(phase.planned_start_date)} → {formatDate(phase.planned_end_date)}</td>
                  <td>{userName(phase.assigned_user_id)}</td>
                  {canEdit && (
                    <td>
                      <div className="swl-actions-cell">
                        <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => openEdit(phase)}>
                          Update
                        </button>
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {creating && (
        <Dialog title="Add Phase" submitLabel="Create Phase" onClose={closeDialogs} onSubmit={submitCreate} busy={action.busy} error={action.error} submitDisabled={creating.name.trim().length < 2}>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="ph-seq">Sequence *</label>
              <input id="ph-seq" className="sw-form-input" type="number" min={1} value={creating.sequence} onChange={(e) => setCreating({ ...creating, sequence: e.target.value })} required />
            </div>
            <div className="sw-form-group">
              <label htmlFor="ph-name">Name *</label>
              <input id="ph-name" className="sw-form-input" value={creating.name} maxLength={180} onChange={(e) => setCreating({ ...creating, name: e.target.value })} required />
            </div>
          </div>
          <div className="sw-form-group">
            <label htmlFor="ph-desc">Description</label>
            <textarea id="ph-desc" className="sw-form-textarea" value={creating.description} onChange={(e) => setCreating({ ...creating, description: e.target.value })} />
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="ph-start">Planned start</label>
              <input id="ph-start" className="sw-form-input" type="date" value={creating.plannedStart} onChange={(e) => setCreating({ ...creating, plannedStart: e.target.value })} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="ph-end">Planned end</label>
              <input id="ph-end" className="sw-form-input" type="date" value={creating.plannedEnd} min={creating.plannedStart || undefined} onChange={(e) => setCreating({ ...creating, plannedEnd: e.target.value })} />
            </div>
          </div>
          <div className="sw-form-group">
            <label htmlFor="ph-owner">Owner</label>
            <select id="ph-owner" className="sw-form-select" value={creating.assignedUserId} onChange={(e) => setCreating({ ...creating, assignedUserId: e.target.value })}>
              <option value="">Unassigned</option>
              {users.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
            </select>
          </div>
          <label className="swl-checkbox">
            <input type="checkbox" checked={creating.customerVisible} onChange={(e) => setCreating({ ...creating, customerVisible: e.target.checked })} />
            Visible to the customer in the portal
          </label>
        </Dialog>
      )}

      {editing && (
        <Dialog title={`Update phase: ${editing.phase.name}`} submitLabel="Save Changes" onClose={closeDialogs} onSubmit={submitEdit} busy={action.busy} error={action.error}>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="pe-status">Status</label>
              <select id="pe-status" className="sw-form-select" value={editing.form.status} onChange={(e) => setEditing({ ...editing, form: { ...editing.form, status: e.target.value as ProjectPhaseStatus } })}>
                {PROJECT_PHASE_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
            <div className="sw-form-group">
              <label htmlFor="pe-progress">Progress (%)</label>
              <input id="pe-progress" className="sw-form-input" type="number" min={0} max={100} step="1" value={editing.form.progress} onChange={(e) => setEditing({ ...editing, form: { ...editing.form, progress: e.target.value } })} />
            </div>
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="pe-astart">Actual start</label>
              <input id="pe-astart" className="sw-form-input" type="date" value={editing.form.actualStart} onChange={(e) => setEditing({ ...editing, form: { ...editing.form, actualStart: e.target.value } })} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="pe-aend">Actual completion</label>
              <input id="pe-aend" className="sw-form-input" type="date" value={editing.form.actualCompletion} onChange={(e) => setEditing({ ...editing, form: { ...editing.form, actualCompletion: e.target.value } })} />
            </div>
          </div>
          <div className="sw-form-group">
            <label htmlFor="pe-notes">Completion notes</label>
            <textarea id="pe-notes" className="sw-form-textarea" value={editing.form.notes} onChange={(e) => setEditing({ ...editing, form: { ...editing.form, notes: e.target.value } })} />
          </div>
        </Dialog>
      )}
    </section>
  );
}
