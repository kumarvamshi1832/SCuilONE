import { useState } from "react";
import { configureInboundWebhook, inboundWebhookAddress, listInboundWebhooks } from "../../services/webhookService";
import { getSoftwareProjects } from "../../services/softwareProjectService";
import {
  INBOUND_TARGET_STATUSES,
  type InboundProvider,
  type InboundTargetStatus,
  type InboundWebhookResult,
} from "../../types/webhook";
import type { SoftwareProject } from "../../types/softwareProject";
import { formatServerDateTime } from "../../utils/serverDate";
import { Dialog, EmptyState, LoadingRows, Notice, StatusBadge, useAction, useLoad } from "../software-delivery/lifecycleShared";
import { LoadError } from "../software-growth/growthShared";
import WebhookSecretDialog from "./WebhookSecretDialog";

const PROVIDER_HELP: Record<InboundProvider, string> = {
  github:
    "In the repository settings add a webhook with content type application/json and this secret. Merged pull requests and pushes that mention a task key (for example ABC-123) update the matching task.",
  jira:
    "Configure Jira to send issue updates to this address with the secret in the X-SCuilONE-Jira-Secret header. The issue key is matched to a task and its Jira status is mapped to the task status.",
};

/** GitHub / Jira integration for a software project. Backend: POST /api/v1/webhooks/projects/{id}/inbound. */
export default function InboundWebhookPanel() {
  const projects = useLoad(async () => {
    const all: SoftwareProject[] = [];
    for (let offset = 0; offset < 1000; offset += 100) {
      const page = await getSoftwareProjects({ limit: 100, offset });
      all.push(...page);
      if (page.length < 100) break;
    }
    return all;
  }, []);
  const saved = useLoad(listInboundWebhooks, []);
  const [projectId, setProjectId] = useState("");
  const [provider, setProvider] = useState<InboundProvider>("github");
  const [targetStatus, setTargetStatus] = useState<InboundTargetStatus>("Completed");
  const [secret, setSecret] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [result, setResult] = useState<InboundWebhookResult | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const action = useAction();
  const list = projects.data ?? [];
  const project = list.find((p) => p.id === projectId);
  const existing = (saved.data ?? []).find((c) => c.project_id === projectId && c.provider === provider);

  const review = () => {
    if (secret.trim() && secret.trim().length < 12) {
      setFormError("A custom secret needs at least 12 characters.");
      return;
    }
    setFormError(null);
    action.setError(null);
    setConfirming(true);
  };

  const save = () =>
    void action.run(
      () => configureInboundWebhook(projectId, { provider, target_status: targetStatus, secret: secret.trim() || undefined }),
      (created) => {
        setConfirming(false);
        setSecret("");
        setResult(created);
        saved.reload();
      }
    );

  if (projects.error) return <LoadError message={projects.error} forbidden={projects.forbidden} onRetry={projects.reload} />;
  if (projects.loading) return <LoadingRows />;

  return (
    <>
    <section className="swl-panel" aria-labelledby="wh-saved">
      <div className="swl-panel-head">
        <div>
          <h3 id="wh-saved">Saved integrations</h3>
          <p>Projects set up to receive GitHub or Jira updates. Secrets are shown only when saved.</p>
        </div>
      </div>

      {saved.error ? (
        <LoadError message={saved.error} forbidden={saved.forbidden} onRetry={saved.reload} />
      ) : !saved.data ? (
        <LoadingRows />
      ) : saved.data.length === 0 ? (
        <EmptyState title="No saved integrations">Save one below to connect a project.</EmptyState>
      ) : (
        <div className="swl-table-scroll">
          <table className="sw-data-table">
            <thead>
              <tr><th>Project</th><th>Provider</th><th>Task status</th><th>State</th><th>Last saved</th></tr>
            </thead>
            <tbody>
              {saved.data.map((c) => (
                <tr key={c.id}>
                  <td>
                    <strong>{c.project_name}</strong>
                    <span className="swg-cell-sub">{c.project_number}</span>
                    <span className="swg-cell-sub swg-url">{inboundWebhookAddress(c.webhook_url)}</span>
                  </td>
                  <td>{c.provider === "github" ? "GitHub" : "Jira"}</td>
                  <td>{c.target_status}</td>
                  <td><StatusBadge status={c.is_active ? "Active" : "Disabled"} /></td>
                  <td className="swg-nowrap">{formatServerDateTime(c.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>

    <section className="swl-panel" aria-labelledby="wh-inbound">
      <div className="swl-panel-head">
        <div>
          <h3 id="wh-inbound">GitHub and Jira (inbound)</h3>
          <p>Let a repository or Jira project update task statuses in a software project.</p>
        </div>
      </div>

      <Notice>Saving a project and provider that is already listed above replaces its previous secret.</Notice>

      {list.length === 0 ? (
        <Notice tone="warn">Create a software project first.</Notice>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            review();
          }}
        >
          <div className="swl-form-grid">
            <div className="sw-form-group">
              <label htmlFor="in-project">Project *</label>
              <select id="in-project" className="sw-form-select" value={projectId} onChange={(e) => setProjectId(e.target.value)} required>
                <option value="">Select a project</option>
                {list.map((p) => <option key={p.id} value={p.id}>{p.project_number} — {p.name}</option>)}
              </select>
            </div>
            <div className="sw-form-group">
              <label htmlFor="in-provider">Provider *</label>
              <select id="in-provider" className="sw-form-select" value={provider} onChange={(e) => setProvider(e.target.value as InboundProvider)}>
                <option value="github">GitHub</option>
                <option value="jira">Jira</option>
              </select>
            </div>
            <div className="sw-form-group">
              <label htmlFor="in-status">{provider === "github" ? "Set matched tasks to" : "Fallback task status"}</label>
              <select id="in-status" className="sw-form-select" value={targetStatus} onChange={(e) => setTargetStatus(e.target.value as InboundTargetStatus)}>
                {INBOUND_TARGET_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
            <div className="sw-form-group">
              <label htmlFor="in-secret">Secret (optional)</label>
              <input id="in-secret" className="sw-form-input" type="password" autoComplete="new-password" maxLength={200} value={secret} onChange={(e) => setSecret(e.target.value)} placeholder="Leave blank to generate one" />
            </div>
          </div>
          <p className="swl-muted">{PROVIDER_HELP[provider]}</p>
          {formError && <p className="swl-field-error" role="alert">{formError}</p>}
          <button type="submit" className="sw-btn-primary" disabled={!projectId}>Save integration</button>
        </form>
      )}

      {confirming && project && (
        <Dialog title="Save integration" submitLabel="Save and show secret" onClose={() => setConfirming(false)} onSubmit={save} busy={action.busy} error={action.error}>
          <p>
            Save the {provider === "github" ? "GitHub" : "Jira"} integration for <strong>{project.name}</strong>?{" "}
            {existing
              ? "One is already saved: its current secret stops working immediately."
              : "If one already exists, its current secret stops working immediately."}
          </p>
        </Dialog>
      )}

      {result && (
        <WebhookSecretDialog
          title={`${result.provider === "github" ? "GitHub" : "Jira"} integration saved`}
          values={[
            { label: "Webhook address", value: inboundWebhookAddress(result.webhook_url) },
            { label: "Secret", value: result.secret },
          ]}
          note={`${PROVIDER_HELP[result.provider]} Check that the address host is your public API address.`}
          onClose={() => setResult(null)}
        />
      )}
    </section>
    </>
  );
}
