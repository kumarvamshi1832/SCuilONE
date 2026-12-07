import { useMemo, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import {
  getFinanceDashboard,
  getManagementDashboard,
  getProjectManagerDashboard,
  getSalesDashboard,
  getSupportDashboard,
} from "../../services/softwareDashboardService";
import { getStaffAiDiagnostics, type AiDiagnostics } from "../../services/customerPortalAiService";
import { hasFeaturePermission } from "../../utils/modulePermissions";
import { toSafeManagementDashboard } from "../../utils/dashboardSecurity";
import { EmptyState, LoadingRows, Metric, Notice, useAction, useLoad } from "../../components/software-delivery/lifecycleShared";
import "./SoftwareModules.css";
import "./SoftwareLifecycle.css";

type DashboardKey = "management" | "sales" | "project-manager" | "finance" | "support";

interface DashboardDef {
  key: DashboardKey;
  label: string;
  description: string;
  /** Backend permission the endpoint itself requires. */
  permission: string;
}

const DASHBOARDS: DashboardDef[] = [
  { key: "management", label: "Management", description: "Pipeline, delivery and service health across the company.", permission: "software_project.view" },
  { key: "sales", label: "Sales", description: "Requirements, estimates, contracts and pipeline value.", permission: "software_estimate.view" },
  { key: "project-manager", label: "Project Manager", description: "Phases, tasks, milestones and change requests.", permission: "software_project.view" },
  { key: "finance", label: "Finance", description: "Invoices, receipts, credit notes and approved expenses.", permission: "software_invoice.view" },
  { key: "support", label: "Support", description: "Open tickets, SLA risk, warranty and AMC cases.", permission: "support_ticket.view" },
];

const AMOUNT = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
const amount = (value: number | null | undefined): string => (value === null || value === undefined ? "—" : AMOUNT.format(value));

function Distribution({ title, data, emptyText }: { title: string; data: Record<string, number> | undefined; emptyText: string }) {
  const rows = useMemo(
    () =>
      Object.entries(data ?? {})
        .map(([name, value]) => ({ name: name || "Unspecified", value }))
        .sort((a, b) => b.value - a.value),
    [data]
  );
  return (
    <section className="swl-panel" aria-label={title}>
      <div className="swl-panel-head">
        <h3>{title}</h3>
      </div>
      {rows.length === 0 ? (
        <EmptyState title={emptyText} />
      ) : (
        <>
          <div className="swl-chart-box" role="img" aria-label={`${title}: ${rows.map((r) => `${r.name} ${r.value}`).join(", ")}`}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={rows} margin={{ top: 4, right: 8, left: -12, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.35)" vertical={false} />
                <XAxis dataKey="name" tick={{ fontSize: 12 }} interval={0} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="value" fill="#0284c7" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="swl-table-scroll">
            <table className="sw-data-table">
              <thead>
                <tr>
                  <th>Status</th>
                  <th style={{ textAlign: "right" }}>Count</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.name}>
                    <td>{row.name}</td>
                    <td style={{ textAlign: "right" }}>{row.value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

function Metrics({ children }: { children: ReactNode }) {
  return <div className="swl-metrics">{children}</div>;
}

function Panel({ state, children }: { state: { loading: boolean; error: string | null; forbidden: boolean }; children: ReactNode }) {
  if (state.loading) return <LoadingRows rows={3} />;
  if (state.forbidden) return <Notice tone="warn">Your role does not have access to this dashboard.</Notice>;
  if (state.error) return <Notice tone="warn">{state.error}</Notice>;
  return <>{children}</>;
}

function ManagementView({ canSeeFinance }: { canSeeFinance: boolean }) {
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const invalidRange = from !== "" && to !== "" && from > to;
  // The endpoint returns revenue and expense totals to anyone with project access. The raw response is reduced to an
  // allow-listed view model right here, so restricted users never hold the financial figures in component state.
  const state = useLoad(
    async () =>
      toSafeManagementDashboard(
        await getManagementDashboard(canSeeFinance ? { date_from: from || undefined, date_to: to || undefined } : {}),
        canSeeFinance
      ),
    [from, to, canSeeFinance],
    !invalidRange
  );
  const d = state.data;
  return (
    <>
      {canSeeFinance && (
        <div className="swl-toolbar" style={{ marginBottom: 14 }}>
          <div>
            <label htmlFor="md-from">Invoiced from</label>
            <input id="md-from" className="sw-form-input" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
          </div>
          <div>
            <label htmlFor="md-to">Invoiced to</label>
            <input id="md-to" className="sw-form-input" type="date" min={from || undefined} value={to} onChange={(e) => setTo(e.target.value)} />
          </div>
          <span className="swl-muted">The date range only limits “Total invoiced”.</span>
        </div>
      )}
      {invalidRange && <Notice tone="warn">The start date must not be after the end date.</Notice>}
      <Panel state={state}>
        {d && (
          <>
            <Metrics>
              <Metric label="Software leads" value={d.total_software_leads} />
              <Metric label="Opportunities" value={d.qualified_opportunities} />
              <Metric label="Estimates sent" value={d.estimates_sent} sub={`${d.estimates_accepted} accepted`} />
              <Metric label="Contracts signed" value={d.contracts_signed} />
            </Metrics>
            <Metrics>
              <Metric label="Active projects" value={d.active_projects} />
              <Metric label="Completed projects" value={d.completed_projects} />
              <Metric label="Delayed projects" value={d.delayed_projects} sub="Past target end date" />
              <Metric label="AMC renewals due (30 days)" value={d.amc_renewals_due_30d} />
              <Metric label="SLA breaches" value={d.support_sla_breaches} />
            </Metrics>
            {canSeeFinance ? (
              <Metrics>
                <Metric label="Total invoiced" value={amount(d.total_invoiced)} />
                <Metric label="Revenue received" value={amount(d.revenue_received)} />
                <Metric label="Outstanding" value={amount(d.outstanding_payments)} />
                <Metric label="Approved project expenses" value={amount(d.approved_project_expenses)} />
                <Metric label="Net margin" value={amount(d.net_margin_excl_unconfigured_labor)} sub="Excludes labour cost that is not configured" />
              </Metrics>
            ) : (
              <Notice>Revenue and expense figures are shown only to roles with invoice access and are not kept in this view.</Notice>
            )}
          </>
        )}
      </Panel>
    </>
  );
}

function SalesView() {
  const state = useLoad(getSalesDashboard, []);
  const d = state.data;
  return (
    <Panel state={state}>
      {d && (
        <>
          <Metrics>
            <Metric label="Leads" value={d.total_leads} />
            <Metric label="Opportunities" value={d.total_opportunities} />
            <Metric label="Contracts signed" value={d.contracts_signed} />
            <Metric label="Open pipeline value" value={amount(d.sales_pipeline_value)} sub="All stages except Closed Lost" />
          </Metrics>
          <div className="swl-grid-2">
            <Distribution title="Requirements by approval status" data={d.requirements_by_status} emptyText="No requirements yet" />
            <Distribution title="Estimates by status" data={d.estimates_by_status} emptyText="No estimates yet" />
          </div>
          <section className="swl-panel" aria-label="Lost opportunities">
            <div className="swl-panel-head">
              <h3>Lost opportunities by reason</h3>
            </div>
            {d.lost_opportunities_by_reason.length === 0 ? (
              <EmptyState title="No lost opportunities" />
            ) : (
              <div className="swl-table-scroll">
                <table className="sw-data-table">
                  <thead>
                    <tr>
                      <th>Reason</th>
                      <th style={{ textAlign: "right" }}>Opportunities</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.lost_opportunities_by_reason.map((row) => (
                      <tr key={row.reason}>
                        <td>{row.reason}</td>
                        <td style={{ textAlign: "right" }}>{row.count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </Panel>
  );
}

function ProjectManagerView() {
  const state = useLoad(getProjectManagerDashboard, []);
  const d = state.data;
  return (
    <Panel state={state}>
      {d && (
        <>
          <Metrics>
            <Metric label="Active projects" value={d.active_projects} />
            <Metric label="Pending tasks" value={d.pending_tasks} />
            <Metric label="Delayed tasks" value={d.delayed_tasks} sub="Past due date and not finished" />
            <Metric label="Milestones due (14 days)" value={d.upcoming_milestones_14d} />
            <Metric label="Waiting for customer approval" value={d.pending_customer_approvals} sub="Change requests and milestones" />
          </Metrics>
          <div className="swl-grid-2">
            <Distribution title="Phases by status" data={d.phases_by_status} emptyText="No phases yet" />
            <Distribution title="Change requests by status" data={d.change_requests_by_status} emptyText="No change requests yet" />
          </div>
        </>
      )}
    </Panel>
  );
}

function FinanceView() {
  const state = useLoad(getFinanceDashboard, []);
  const d = state.data;
  return (
    <Panel state={state}>
      {d && (
        <>
          <Metrics>
            <Metric label="Total invoiced" value={amount(d.total_invoiced)} />
            <Metric label="Received" value={amount(d.total_received)} />
            <Metric label="Credit notes" value={amount(d.total_credit_notes)} />
            <Metric label="Outstanding balance" value={amount(d.outstanding_balance)} sub="Invoiced − credit notes − received" />
            <Metric label="Overdue invoices" value={d.overdue_invoices} />
            <Metric label="Approved expenses" value={amount(d.approved_expenses)} />
          </Metrics>
          <Distribution title="Invoices by status" data={d.invoices_by_status} emptyText="No invoices yet" />
        </>
      )}
    </Panel>
  );
}

function SupportView() {
  const state = useLoad(getSupportDashboard, []);
  const d = state.data;
  return (
    <Panel state={state}>
      {d && (
        <Metrics>
          <Metric label="Open tickets" value={d.open_tickets} />
          <Metric label="High priority" value={d.high_priority_tickets} sub="Open High or Urgent" />
          <Metric label="SLA due within 4 hours" value={d.sla_approaching_4h} />
          <Metric label="SLA breaches" value={d.sla_breaches} />
          <Metric label="Warranty cases" value={d.warranty_cases} />
          <Metric label="AMC cases" value={d.amc_cases} />
        </Metrics>
      )}
    </Panel>
  );
}

/** Administrator-only readiness check for the customer AI assistant. Runs only when asked; needs the audit.view permission. */
function AiDiagnosticsCard() {
  const action = useAction();
  const [result, setResult] = useState<AiDiagnostics | null>(null);
  return (
    <section className="swl-panel" aria-label="AI assistant diagnostics">
      <div className="swl-panel-head">
        <div>
          <h3>Customer AI assistant</h3>
          <p>Checks whether the local AI model that powers the customer requirement assistant is reachable.</p>
        </div>
        <button type="button" className="sw-btn-secondary" disabled={action.busy} onClick={() => void action.run(getStaffAiDiagnostics, setResult)}>
          {action.busy ? "Checking…" : "Run check"}
        </button>
      </div>
      {action.error && <Notice tone="warn">{action.error}</Notice>}
      {result && (
        <div className="swl-metrics">
          <Metric label="Service" value={result.available ? "Reachable" : "Offline"} sub={result.ollama_version ? `Version ${result.ollama_version}` : undefined} />
          <Metric label="Model" value={result.configured_model} sub={result.model_present ? "Installed" : "Not installed"} />
          <Metric label="Latency" value={result.latency_ms != null ? `${Math.round(result.latency_ms)} ms` : "—"} />
          {result.error ? <Metric label="Last error" value={result.error} /> : null}
        </div>
      )}
    </section>
  );
}

export default function SoftwareDashboards() {
  const [params, setParams] = useSearchParams();
  const available = DASHBOARDS.filter((dashboard) => hasFeaturePermission(dashboard.permission));
  const requested = params.get("view");
  const active = available.find((d) => d.key === requested) ?? available[0];
  const canSeeFinance = hasFeaturePermission("software_invoice.view");

  return (
    <div className="sw-module-page">
      <div className="sw-module-header">
        <div className="sw-module-title-box">
          <h1>Software Dashboards</h1>
          <p>Live figures from your CRM data, limited to what your role is allowed to see.</p>
        </div>
      </div>

      {!active ? (
        <div className="swl-panel">
          <EmptyState title="No dashboards available for your role">Ask a Tenant Owner or Admin to grant you project, estimate, invoice or support ticket access.</EmptyState>
        </div>
      ) : (
        <>
          <div className="swl-tabs" role="tablist" aria-label="Software dashboards">
            {available.map((dashboard) => (
              <button
                key={dashboard.key}
                type="button"
                role="tab"
                id={`sd-tab-${dashboard.key}`}
                aria-selected={active.key === dashboard.key}
                aria-controls={`sd-panel-${dashboard.key}`}
                className={`swl-tab${active.key === dashboard.key ? " active" : ""}`}
                onClick={() => setParams({ view: dashboard.key }, { replace: true })}
              >
                {dashboard.label}
              </button>
            ))}
          </div>
          <p className="swl-muted" style={{ marginTop: -8 }}>
            {active.description} Amounts are summed as stored, without currency conversion.
          </p>
          <div role="tabpanel" id={`sd-panel-${active.key}`} aria-labelledby={`sd-tab-${active.key}`}>
            {active.key === "management" && <ManagementView canSeeFinance={canSeeFinance} />}
            {active.key === "sales" && <SalesView />}
            {active.key === "project-manager" && <ProjectManagerView />}
            {active.key === "finance" && <FinanceView />}
            {active.key === "support" && <SupportView />}
          </div>
        </>
      )}
      {hasFeaturePermission("audit.view") && <AiDiagnosticsCard />}
    </div>
  );
}
