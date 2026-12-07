import { useState } from "react";
import { completeProjectHandover, upsertProjectHandover } from "../../services/softwareLifecycleService";
import {
  CREDENTIALS_HANDOVER_STATUSES,
  type CredentialsHandoverStatus,
  type ProjectHandoverResult,
} from "../../types/softwareLifecycle";
import { Notice, StatusBadge, blankToNull, formatDate, useAction } from "./lifecycleShared";

interface Props {
  projectId: string;
  canEdit: boolean;
  onChanged: () => void;
}

interface HandoverForm {
  summary: string;
  deliverableUrls: string;
  deploymentUrl: string;
  environment: string;
  deploymentNotes: string;
  repoRef: string;
  docRef: string;
  credentials: CredentialsHandoverStatus;
  warrantyStart: string;
  warrantyEnd: string;
  submitForAcceptance: boolean;
}

const emptyForm: HandoverForm = {
  summary: "",
  deliverableUrls: "",
  deploymentUrl: "",
  environment: "",
  deploymentNotes: "",
  repoRef: "",
  docRef: "",
  credentials: "Not Started",
  warrantyStart: "",
  warrantyEnd: "",
  submitForAcceptance: false,
};

export default function HandoverTab({ projectId, canEdit, onChanged }: Props) {
  const [form, setForm] = useState<HandoverForm>(emptyForm);
  const [saved, setSaved] = useState<ProjectHandoverResult | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [confirmComplete, setConfirmComplete] = useState(false);
  const save = useAction();
  const complete = useAction();

  const set = <K extends keyof HandoverForm>(key: K, value: HandoverForm[K]) => setForm((current) => ({ ...current, [key]: value }));

  const submitSave = () => {
    if (form.warrantyStart && form.warrantyEnd && form.warrantyEnd < form.warrantyStart) {
      save.setError("Warranty end date cannot be before the start date.");
      return;
    }
    const urls = form.deliverableUrls
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);
    setMessage(null);
    void save.run(
      () =>
        upsertProjectHandover(projectId, {
          final_deliverables_summary: blankToNull(form.summary),
          deliverable_urls: urls.length ? urls : null,
          deployment_url: blankToNull(form.deploymentUrl),
          deployment_environment: blankToNull(form.environment),
          deployment_notes: blankToNull(form.deploymentNotes),
          source_code_repo_ref: blankToNull(form.repoRef),
          documentation_ref: blankToNull(form.docRef),
          credentials_handover_status: form.credentials,
          warranty_start_date: blankToNull(form.warrantyStart),
          warranty_end_date: blankToNull(form.warrantyEnd),
          submit_for_customer_acceptance: form.submitForAcceptance,
        }),
      (result) => {
        setSaved(result);
        setMessage(
          result.status === "Submitted"
            ? "Handover saved and submitted. The customer contact has been notified to review and accept it."
            : "Handover details saved."
        );
        onChanged();
      }
    );
  };

  const submitComplete = () => {
    setMessage(null);
    void complete.run(
      () => completeProjectHandover(projectId),
      (result) => {
        setConfirmComplete(false);
        setSaved((current) => (current ? { ...current, status: result.handover_status } : current));
        setMessage(
          result.warranty_id
            ? "Handover completed, the project is marked Completed and a warranty was activated."
            : "Handover completed and the project is marked Completed."
        );
        onChanged();
      }
    );
  };

  return (
    <section className="swl-panel" aria-labelledby="ho-heading">
      <div className="swl-panel-head">
        <div>
          <h3 id="ho-heading">Project Handover</h3>
          <p>Final deliverables, deployment details and warranty window. Draft → Submitted → Completed.</p>
        </div>
        {saved && <StatusBadge status={saved.status} />}
      </div>

      <Notice>
        The server has no read endpoint for handover details, so this form always starts blank. Saving
        <strong> replaces</strong> the stored handover with exactly what is entered here — re-enter every field when editing.
        Credentials are never stored: only their hand-over status is recorded.
      </Notice>
      {!canEdit && <Notice tone="warn">Only roles with project update access can save or complete a handover.</Notice>}
      {message && <Notice>{message}</Notice>}
      {saved && (
        <p className="swl-muted">
          Credentials: <strong>{saved.credentials_handover_status}</strong> · Warranty {formatDate(saved.warranty_start_date)} →{" "}
          {formatDate(saved.warranty_end_date)}
        </p>
      )}

      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (canEdit && !save.busy) submitSave();
        }}
      >
        <fieldset disabled={!canEdit || save.busy} style={{ border: 0, padding: 0, margin: 0 }}>
          <div className="swl-form-grid">
            <div className="sw-form-group span-all">
              <label htmlFor="ho-summary">Final deliverables summary</label>
              <textarea id="ho-summary" className="sw-form-textarea" value={form.summary} onChange={(e) => set("summary", e.target.value)} />
            </div>
            <div className="sw-form-group span-all">
              <label htmlFor="ho-urls">Deliverable links (one per line)</label>
              <textarea id="ho-urls" className="sw-form-textarea" value={form.deliverableUrls} onChange={(e) => set("deliverableUrls", e.target.value)} placeholder="https://…" />
            </div>
            <div className="sw-form-group">
              <label htmlFor="ho-deploy">Deployment URL</label>
              <input id="ho-deploy" className="sw-form-input" type="url" maxLength={500} value={form.deploymentUrl} onChange={(e) => set("deploymentUrl", e.target.value)} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="ho-env">Environment</label>
              <input id="ho-env" className="sw-form-input" maxLength={100} value={form.environment} onChange={(e) => set("environment", e.target.value)} placeholder="Production" />
            </div>
            <div className="sw-form-group">
              <label htmlFor="ho-repo">Source repository reference</label>
              <input id="ho-repo" className="sw-form-input" maxLength={500} value={form.repoRef} onChange={(e) => set("repoRef", e.target.value)} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="ho-docs">Documentation reference</label>
              <input id="ho-docs" className="sw-form-input" maxLength={500} value={form.docRef} onChange={(e) => set("docRef", e.target.value)} />
            </div>
            <div className="sw-form-group span-all">
              <label htmlFor="ho-notes">Deployment notes</label>
              <textarea id="ho-notes" className="sw-form-textarea" value={form.deploymentNotes} onChange={(e) => set("deploymentNotes", e.target.value)} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="ho-cred">Credentials hand-over status</label>
              <select id="ho-cred" className="sw-form-select" value={form.credentials} onChange={(e) => set("credentials", e.target.value as CredentialsHandoverStatus)}>
                {CREDENTIALS_HANDOVER_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
            <div className="sw-form-group">
              <label htmlFor="ho-wstart">Warranty start</label>
              <input id="ho-wstart" className="sw-form-input" type="date" value={form.warrantyStart} onChange={(e) => set("warrantyStart", e.target.value)} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="ho-wend">Warranty end</label>
              <input id="ho-wend" className="sw-form-input" type="date" min={form.warrantyStart || undefined} value={form.warrantyEnd} onChange={(e) => set("warrantyEnd", e.target.value)} />
            </div>
          </div>
          <label className="swl-checkbox" style={{ marginTop: 14 }}>
            <input type="checkbox" checked={form.submitForAcceptance} onChange={(e) => set("submitForAcceptance", e.target.checked)} />
            Submit for customer acceptance (notifies the customer contact; only applies to a Draft handover)
          </label>
        </fieldset>

        {save.error && <div className="sw-error-banner" role="alert" style={{ marginTop: 12 }}>{save.error}</div>}

        {canEdit && (
          <div className="swl-toolbar" style={{ marginTop: 16, marginBottom: 0, justifyContent: "space-between" }}>
            <button type="submit" className="sw-btn-primary" disabled={save.busy}>
              {save.busy ? "Saving…" : "Save Handover"}
            </button>
            {!confirmComplete ? (
              <button type="button" className="sw-btn-secondary" onClick={() => { complete.setError(null); setConfirmComplete(true); }}>
                Complete Handover…
              </button>
            ) : (
              <span className="swl-toolbar" style={{ margin: 0 }}>
                <span className="swl-muted">Marks the project Completed{form.warrantyStart && form.warrantyEnd ? " and activates the warranty" : ""}. Cannot be undone.</span>
                <button type="button" className="sw-btn-primary" disabled={complete.busy} onClick={submitComplete}>
                  {complete.busy ? "Completing…" : "Confirm completion"}
                </button>
                <button type="button" className="sw-btn-secondary" disabled={complete.busy} onClick={() => setConfirmComplete(false)}>
                  Cancel
                </button>
              </span>
            )}
          </div>
        )}
        {complete.error && <div className="sw-error-banner" role="alert" style={{ marginTop: 12 }}>{complete.error}</div>}
      </form>
    </section>
  );
}
