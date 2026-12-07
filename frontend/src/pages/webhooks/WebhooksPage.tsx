import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Dialog, EmptyState, LoadingRows, useAction, useLoad } from "../../components/software-delivery/lifecycleShared";
import { Forbidden, LoadError, Toast, useToast } from "../../components/software-growth/growthShared";
import InboundWebhookPanel from "../../components/webhooks/InboundWebhookPanel";
import WebhookDeliveryHistory from "../../components/webhooks/WebhookDeliveryHistory";
import WebhookEndpointTable from "../../components/webhooks/WebhookEndpointTable";
import WebhookForm from "../../components/webhooks/WebhookForm";
import WebhookSecretDialog from "../../components/webhooks/WebhookSecretDialog";
import WebhookTestDialog from "../../components/webhooks/WebhookTestDialog";
import { disableWebhookEndpoint, listWebhookEndpoints, rotateWebhookSecret } from "../../services/webhookService";
import type { WebhookEndpoint, WebhookEndpointWithSecret } from "../../types/webhook";
import { hasFeaturePermission } from "../../utils/modulePermissions";

type Confirm = { kind: "rotate" | "disable"; endpoint: WebhookEndpoint };

/** Outgoing endpoints and inbound integrations. Backend: /api/v1/webhooks (`webhook.manage`). */
export default function WebhooksPage() {
  const canManage = hasFeaturePermission("webhook.manage");
  const [searchParams, setSearchParams] = useSearchParams();
  const tab = searchParams.get("tab") === "inbound" ? "inbound" : "outgoing";
  const endpoints = useLoad(listWebhookEndpoints, [], canManage);
  const [search, setSearch] = useState("");
  const [state, setState] = useState<"" | "active" | "disabled">("");
  const [creating, setCreating] = useState(false);
  const [testing, setTesting] = useState<WebhookEndpoint | null>(null);
  const [historyId, setHistoryId] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<Confirm | null>(null);
  const [issued, setIssued] = useState<{ title: string; endpoint: WebhookEndpointWithSecret } | null>(null);
  const [historyVersion, setHistoryVersion] = useState(0);
  const action = useAction();
  const { toast, show, dismiss } = useToast();

  if (!canManage) return <Forbidden>Webhooks and integrations are managed by a Tenant Owner or Tenant Admin.</Forbidden>;

  const all = endpoints.data ?? [];
  const query = search.trim().toLowerCase();
  const rows = all.filter(
    (e) =>
      (!query || e.name.toLowerCase().includes(query) || e.url.toLowerCase().includes(query)) &&
      (!state || (state === "active") === e.is_active)
  );
  const history = all.find((e) => e.id === historyId) ?? null;

  const openConfirm = (kind: Confirm["kind"], endpoint: WebhookEndpoint) => {
    action.setError(null);
    setConfirm({ kind, endpoint });
  };

  const runConfirmed = () => {
    if (!confirm) return;
    const { kind, endpoint } = confirm;
    if (kind === "rotate") {
      void action.run(
        () => rotateWebhookSecret(endpoint.id),
        (updated) => {
          setConfirm(null);
          setIssued({ title: `New secret for ${updated.name}`, endpoint: updated });
        }
      );
    } else {
      void action.run(
        () => disableWebhookEndpoint(endpoint.id),
        () => {
          setConfirm(null);
          show(`${endpoint.name} is disabled.`);
          endpoints.reload();
        }
      );
    }
  };

  return (
    <div className="sw-module-page">
      <div className="sw-module-header">
        <div className="sw-module-title-box">
          <h1>Webhooks &amp; Integrations</h1>
          <p>Send CRM events to other systems, and let GitHub or Jira update project tasks.</p>
        </div>
        {tab === "outgoing" && (
          <button type="button" className="sw-btn-primary" onClick={() => setCreating(true)}>+ New endpoint</button>
        )}
      </div>

      <div className="swl-tabs" role="tablist" aria-label="Webhook sections">
        {(["outgoing", "inbound"] as const).map((key) => (
          <button key={key} type="button" role="tab" aria-selected={tab === key} className={`swl-tab${tab === key ? " active" : ""}`} onClick={() => setSearchParams({ tab: key }, { replace: true })}>
            {key === "outgoing" ? "Outgoing endpoints" : "GitHub & Jira"}
          </button>
        ))}
      </div>

      {tab === "inbound" ? (
        <InboundWebhookPanel />
      ) : (
        <>
          <div className="swl-toolbar">
            <div className="swl-grow">
              <label htmlFor="wh-search">Search</label>
              <input id="wh-search" type="search" className="sw-search-input" style={{ width: "100%" }} value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Name or URL" />
            </div>
            <div>
              <label htmlFor="wh-state">State</label>
              <select id="wh-state" className="sw-filter-select" value={state} onChange={(e) => setState(e.target.value as typeof state)}>
                <option value="">All endpoints</option>
                <option value="active">Active</option>
                <option value="disabled">Disabled</option>
              </select>
            </div>
          </div>

          {endpoints.error ? (
            <LoadError message={endpoints.error} forbidden={endpoints.forbidden} onRetry={endpoints.reload} />
          ) : endpoints.loading && !endpoints.data ? (
            <LoadingRows />
          ) : (
            <section className="swl-panel" aria-label="Webhook endpoints">
              {rows.length === 0 ? (
                <EmptyState title={all.length === 0 ? "No webhook endpoints yet" : "No endpoint matches"}>
                  {all.length === 0 ? "Create an endpoint to start receiving CRM events." : "Change the search or state filter."}
                </EmptyState>
              ) : (
                <WebhookEndpointTable
                  endpoints={rows}
                  onHistory={(e) => setHistoryId(e.id)}
                  onTest={setTesting}
                  onRotate={(e) => openConfirm("rotate", e)}
                  onDisable={(e) => openConfirm("disable", e)}
                />
              )}
            </section>
          )}

          {history && <WebhookDeliveryHistory key={`${history.id}-${historyVersion}`} endpoint={history} onClose={() => setHistoryId(null)} />}
        </>
      )}

      {creating && (
        <WebhookForm
          onClose={() => setCreating(false)}
          onCreated={(endpoint) => {
            setCreating(false);
            setIssued({ title: `${endpoint.name} created`, endpoint });
            endpoints.reload();
          }}
        />
      )}

      {testing && (
        <WebhookTestDialog
          endpoint={testing}
          endpoints={all}
          onClose={() => setTesting(null)}
          onQueued={(result) => {
            show(
              result.queued > 0
                ? `Queued ${result.queued} ${result.event_name} test deliver${result.queued === 1 ? "y" : "ies"}.`
                : `Nothing was queued: no active endpoint is subscribed to ${result.event_name}.`,
              result.queued > 0 ? "success" : "error"
            );
            setHistoryId(testing.id);
            setHistoryVersion((v) => v + 1);
            setTesting(null);
          }}
        />
      )}

      {confirm && (
        <Dialog
          title={confirm.kind === "rotate" ? "Rotate signing secret" : "Disable endpoint"}
          submitLabel={confirm.kind === "rotate" ? "Rotate secret" : "Disable endpoint"}
          onClose={() => setConfirm(null)}
          onSubmit={runConfirmed}
          busy={action.busy}
          error={action.error}
        >
          <p>
            {confirm.kind === "rotate" ? (
              <>The current secret of <strong>{confirm.endpoint.name}</strong> stops being used immediately. Update the receiving system with the new one.</>
            ) : (
              <><strong>{confirm.endpoint.name}</strong> will stop receiving events. It cannot be enabled again; you would need to create a new endpoint.</>
            )}
          </p>
        </Dialog>
      )}

      {issued && (
        <WebhookSecretDialog
          title={issued.title}
          values={[{ label: "Signing secret", value: issued.endpoint.signing_secret }]}
          note={
            issued.endpoint.channel_type === "slack"
              ? "Slack incoming webhooks do not need this secret."
              : "Verify each request: X-SCuilONE-Signature is sha256= the HMAC-SHA256 of \"<X-SCuilONE-Timestamp>.<raw body>\" using this secret."
          }
          onClose={() => setIssued(null)}
        />
      )}

      <Toast toast={toast} onDismiss={dismiss} />
    </div>
  );
}
