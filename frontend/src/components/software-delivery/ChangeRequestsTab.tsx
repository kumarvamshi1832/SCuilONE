import { useState } from "react";
import {
  assessChangeRequestImpact,
  createChangeRequest,
  decideChangeRequest,
  listChangeRequests,
} from "../../services/softwareLifecycleService";
import {
  CHANGE_REQUEST_FINAL_STATUSES,
  LIFECYCLE_PRIORITIES,
  type ChangeRequestSummary,
  type LifecyclePriority,
} from "../../types/softwareLifecycle";
import {
  Dialog,
  EmptyState,
  formatMoney,
  LoadingRows,
  Notice,
  StatusBadge,
  blankToNull,
  useAction,
  useLoad,
} from "./lifecycleShared";

interface Props {
  projectId: string;
  currency: string;
  canEdit: boolean;
  onChanged: () => void;
}

interface CreateForm {
  title: string;
  description: string;
  reason: string;
  priority: LifecyclePriority;
}

interface ImpactForm {
  technicalImpact: string;
  additionalCost: string;
  hours: string;
  days: string;
  newEndDate: string;
  sendForApproval: boolean;
}

interface DecisionForm {
  decision: "Approved" | "Rejected";
  reason: string;
  createAmendment: boolean;
  createTask: boolean;
}

const isFinal = (status: string) => (CHANGE_REQUEST_FINAL_STATUSES as readonly string[]).includes(status);

export default function ChangeRequestsTab({ projectId, currency, canEdit, onChanged }: Props) {
  const requests = useLoad(() => listChangeRequests({ project_id: projectId }), [projectId]);
  const [creating, setCreating] = useState<CreateForm | null>(null);
  const [assessing, setAssessing] = useState<{ cr: ChangeRequestSummary; form: ImpactForm } | null>(null);
  const [deciding, setDeciding] = useState<{ cr: ChangeRequestSummary; form: DecisionForm } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const action = useAction();

  const rows = requests.data ?? [];

  const closeDialogs = () => {
    setCreating(null);
    setAssessing(null);
    setDeciding(null);
    action.setError(null);
  };

  const done = (message: string) => {
    closeDialogs();
    setNotice(message);
    requests.reload();
    onChanged();
  };

  const submitCreate = () => {
    if (!creating) return;
    void action.run(
      () =>
        createChangeRequest({
          project_id: projectId,
          title: creating.title.trim(),
          description: creating.description.trim(),
          reason: blankToNull(creating.reason),
          priority: creating.priority,
        }),
      (result) => done(`Change request ${result.request_number} submitted.`)
    );
  };

  const submitAssess = () => {
    if (!assessing) return;
    const { form } = assessing;
    const cost = Number(form.additionalCost);
    const hours = Number(form.hours);
    const days = Number(form.days);
    if (![cost, hours].every((n) => Number.isFinite(n) && n >= 0) || !Number.isInteger(days) || days < 0) {
      action.setError("Cost and hours must be zero or more, and the timeline impact must be a whole number of days.");
      return;
    }
    void action.run(
      () =>
        assessChangeRequestImpact(assessing.cr.id, {
          technical_impact: form.technicalImpact.trim(),
          additional_cost: cost,
          currency,
          additional_estimated_hours: hours,
          timeline_impact_days: days,
          new_target_end_date: blankToNull(form.newEndDate),
          send_for_customer_approval: form.sendForApproval,
        }),
      (result) =>
        done(
          result.status === "Awaiting Customer Approval"
            ? `Impact saved. ${result.request_number} was sent to the customer for approval.`
            : `Impact saved for ${result.request_number}.`
        )
    );
  };

  const submitDecision = () => {
    if (!deciding) return;
    const { form } = deciding;
    if (form.decision === "Rejected" && !form.reason.trim()) {
      action.setError("A rejection reason is required.");
      return;
    }
    void action.run(
      () =>
        decideChangeRequest(deciding.cr.id, {
          decision: form.decision,
          rejection_reason: form.decision === "Rejected" ? form.reason.trim() : null,
          create_contract_amendment: form.decision === "Approved" && form.createAmendment,
          create_project_task: form.decision === "Approved" && form.createTask,
        }),
      (result) => {
        const extras = [
          result.contract_amendment_id ? "a draft contract amendment" : null,
          result.created_task_id ? "a project task" : null,
        ].filter(Boolean);
        done(
          result.status === "Approved"
            ? `${result.request_number} approved${extras.length ? ` and ${extras.join(" and ")} created` : ""}.`
            : `${result.request_number} rejected.`
        );
      }
    );
  };

  return (
    <section className="swl-panel" aria-labelledby="cr-heading">
      <div className="swl-panel-head">
        <div>
          <h3 id="cr-heading">Change Requests</h3>
          <p>Scope changes: submitted → impact assessed → approved or rejected.</p>
        </div>
        {canEdit && (
          <button type="button" className="sw-btn-primary" onClick={() => { action.setError(null); setCreating({ title: "", description: "", reason: "", priority: "Medium" }); }}>
            + New Change Request
          </button>
        )}
      </div>

      {!canEdit && <Notice>You can view change requests, but only roles with project update access can change them.</Notice>}
      {notice && <Notice>{notice}</Notice>}
      {requests.error && <Notice tone="warn">{requests.error}</Notice>}

      {requests.loading ? (
        <LoadingRows />
      ) : rows.length === 0 && !requests.error ? (
        <EmptyState title="No change requests for this project" />
      ) : (
        <div className="swl-table-scroll">
          <table className="sw-data-table">
            <thead>
              <tr>
                <th>Request</th>
                <th>Priority</th>
                <th>Status</th>
                <th>Additional cost</th>
                <th>Extra hours</th>
                <th>Timeline</th>
                {canEdit && <th aria-label="Actions" />}
              </tr>
            </thead>
            <tbody>
              {rows.map((cr) => (
                <tr key={cr.id}>
                  <td>
                    <strong>{cr.title}</strong>
                    <div className="swl-muted">{cr.request_number}</div>
                  </td>
                  <td>{cr.priority}</td>
                  <td><StatusBadge status={cr.status} /></td>
                  <td>{formatMoney(cr.additional_cost, currency)}</td>
                  <td>{cr.additional_estimated_hours}</td>
                  <td>{cr.timeline_impact_days ? `+${cr.timeline_impact_days} days` : "—"}</td>
                  {canEdit && (
                    <td>
                      <div className="swl-actions-cell">
                        {!isFinal(cr.status) && (
                          <>
                            <button
                              type="button"
                              className="sw-btn-secondary swl-btn-small"
                              onClick={() => {
                                action.setError(null);
                                setAssessing({
                                  cr,
                                  form: { technicalImpact: "", additionalCost: String(cr.additional_cost || 0), hours: String(cr.additional_estimated_hours || 0), days: String(cr.timeline_impact_days || 0), newEndDate: "", sendForApproval: true },
                                });
                              }}
                            >
                              Assess impact
                            </button>
                            <button
                              type="button"
                              className="sw-btn-primary swl-btn-small"
                              onClick={() => {
                                action.setError(null);
                                setDeciding({ cr, form: { decision: "Approved", reason: "", createAmendment: true, createTask: true } });
                              }}
                            >
                              Decide
                            </button>
                          </>
                        )}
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
        <Dialog title="New Change Request" submitLabel="Submit Request" onClose={closeDialogs} onSubmit={submitCreate} busy={action.busy} error={action.error} submitDisabled={creating.title.trim().length < 3 || creating.description.trim().length < 5}>
          <div className="sw-form-group">
            <label htmlFor="cr-title">Title *</label>
            <input id="cr-title" className="sw-form-input" maxLength={255} value={creating.title} onChange={(e) => setCreating({ ...creating, title: e.target.value })} required />
          </div>
          <div className="sw-form-group">
            <label htmlFor="cr-desc">Description *</label>
            <textarea id="cr-desc" className="sw-form-textarea" value={creating.description} onChange={(e) => setCreating({ ...creating, description: e.target.value })} required />
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="cr-reason">Reason</label>
              <input id="cr-reason" className="sw-form-input" value={creating.reason} onChange={(e) => setCreating({ ...creating, reason: e.target.value })} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="cr-priority">Priority</label>
              <select id="cr-priority" className="sw-form-select" value={creating.priority} onChange={(e) => setCreating({ ...creating, priority: e.target.value as LifecyclePriority })}>
                {LIFECYCLE_PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
              </select>
            </div>
          </div>
        </Dialog>
      )}

      {assessing && (
        <Dialog title={`Assess impact: ${assessing.cr.request_number}`} submitLabel="Save Impact" onClose={closeDialogs} onSubmit={submitAssess} busy={action.busy} error={action.error} submitDisabled={assessing.form.technicalImpact.trim().length < 3} wide>
          <div className="sw-form-group">
            <label htmlFor="im-tech">Technical impact *</label>
            <textarea id="im-tech" className="sw-form-textarea" value={assessing.form.technicalImpact} onChange={(e) => setAssessing({ ...assessing, form: { ...assessing.form, technicalImpact: e.target.value } })} required />
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="im-cost">Additional cost ({currency})</label>
              <input id="im-cost" className="sw-form-input" type="number" min={0} step="0.01" value={assessing.form.additionalCost} onChange={(e) => setAssessing({ ...assessing, form: { ...assessing.form, additionalCost: e.target.value } })} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="im-hours">Additional estimated hours</label>
              <input id="im-hours" className="sw-form-input" type="number" min={0} step="0.25" value={assessing.form.hours} onChange={(e) => setAssessing({ ...assessing, form: { ...assessing.form, hours: e.target.value } })} />
            </div>
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="im-days">Timeline impact (days)</label>
              <input id="im-days" className="sw-form-input" type="number" min={0} step="1" value={assessing.form.days} onChange={(e) => setAssessing({ ...assessing, form: { ...assessing.form, days: e.target.value } })} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="im-end">New target end date</label>
              <input id="im-end" className="sw-form-input" type="date" value={assessing.form.newEndDate} onChange={(e) => setAssessing({ ...assessing, form: { ...assessing.form, newEndDate: e.target.value } })} />
            </div>
          </div>
          <label className="swl-checkbox">
            <input type="checkbox" checked={assessing.form.sendForApproval} onChange={(e) => setAssessing({ ...assessing, form: { ...assessing.form, sendForApproval: e.target.checked } })} />
            Send to the customer for approval (notifies the customer contact)
          </label>
        </Dialog>
      )}

      {deciding && (
        <Dialog title={`Decide: ${deciding.cr.request_number}`} submitLabel={deciding.form.decision === "Approved" ? "Approve" : "Reject"} onClose={closeDialogs} onSubmit={submitDecision} busy={action.busy} error={action.error}>
          <div className="sw-form-group">
            <label htmlFor="dc-decision">Decision</label>
            <select id="dc-decision" className="sw-form-select" value={deciding.form.decision} onChange={(e) => setDeciding({ ...deciding, form: { ...deciding.form, decision: e.target.value as "Approved" | "Rejected" } })}>
              <option value="Approved">Approve</option>
              <option value="Rejected">Reject</option>
            </select>
          </div>
          {deciding.form.decision === "Approved" ? (
            <>
              <label className="swl-checkbox"><input type="checkbox" checked={deciding.form.createAmendment} onChange={(e) => setDeciding({ ...deciding, form: { ...deciding.form, createAmendment: e.target.checked } })} /> Create a draft contract amendment (the signed contract is not modified)</label>
              <label className="swl-checkbox"><input type="checkbox" checked={deciding.form.createTask} onChange={(e) => setDeciding({ ...deciding, form: { ...deciding.form, createTask: e.target.checked } })} /> Create a project task for the approved work</label>
            </>
          ) : (
            <div className="sw-form-group">
              <label htmlFor="dc-reason">Rejection reason *</label>
              <textarea id="dc-reason" className="sw-form-textarea" value={deciding.form.reason} onChange={(e) => setDeciding({ ...deciding, form: { ...deciding.form, reason: e.target.value } })} required />
            </div>
          )}
        </Dialog>
      )}
    </section>
  );
}
