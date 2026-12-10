import { useState, type ReactNode } from "react";
import {
  getSoftwareContractValueReport,
  getSoftwareEstimatesConversionReport,
  getSoftwareFinanceDashboard,
  getSoftwareInvoiceAgeingReport,
  getSoftwareManagementDashboard,
  getSoftwarePipelineReport,
  getSoftwareProjectManagerDashboard,
  getSoftwareProjectProfitabilityReport,
  getSoftwareSalesDashboard,
  getSoftwareSupportDashboard,
} from "../../services/softwareDeliveryReportService";
import type { SoftwareInvoiceAgeingBucket } from "../../types/softwareDeliveryReport";
import { hasFeaturePermission } from "../../utils/modulePermissions";
import { EmptyState, LoadingRows, Metric, Notice, StatusBadge, formatDate, useLoad, type LoadState } from "./lifecycleShared";
import "../../pages/software/SoftwareLifecycle.css";

type ReportKey =
  | "pipeline"
  | "conversion"
  | "contracts"
  | "profitability"
  | "ageing"
  | "dash-management"
  | "dash-sales"
  | "dash-pm"
  | "dash-finance"
  | "dash-support";

const REPORTS: { key: ReportKey; label: string; permission: string; blurb: string }[] = [
  { key: "pipeline", label: "Pipeline", permission: "software_estimate.view", blurb: "Requirements, estimates and contracts by status." },
  { key: "conversion", label: "Estimate conversion", permission: "software_estimate.view", blurb: "How many decided estimates were accepted." },
  { key: "contracts", label: "Contract value", permission: "software_contract.view", blurb: "Value of signed contracts by billing type." },
  { key: "profitability", label: "Project profitability", permission: "software_project.view", blurb: "Budget against billed amount and logged hours." },
  { key: "ageing", label: "Invoice ageing", permission: "software_invoice.view", blurb: "Outstanding invoice balances by how late they are." },
  { key: "dash-management", label: "Management summary", permission: "software_project.view", blurb: "Company-wide funnel, delivery and money totals." },
  { key: "dash-sales", label: "Sales summary", permission: "software_estimate.view", blurb: "Leads, opportunities, requirements, estimates and lost deals." },
  { key: "dash-pm", label: "Project manager summary", permission: "software_project.view", blurb: "Phases, tasks, milestones and change requests." },
  { key: "dash-finance", label: "Finance summary", permission: "software_invoice.view", blurb: "Invoices, receipts, credit notes and expenses." },
  { key: "dash-support", label: "Support summary", permission: "support_ticket.view", blurb: "Open tickets and SLA position." },
];

const AGEING_LABELS: Record<SoftwareInvoiceAgeingBucket, string> = {
  current: "Current (not yet due)",
  "1_30_days": "1 to 30 days overdue",
  "31_60_days": "31 to 60 days overdue",
  "61_90_days": "61 to 90 days overdue",
  over_90_days: "Over 90 days overdue",
};
const AGEING_ORDER: SoftwareInvoiceAgeingBucket[] = ["current", "1_30_days", "31_60_days", "61_90_days", "over_90_days"];

/** Amounts exactly as the report returns them. The reports carry no currency, so none is shown. */
const num = (value: number | null | undefined): string =>
  value === null || value === undefined || Number.isNaN(Number(value))
    ? "—"
    : Number(value).toLocaleString("en-IN", { maximumFractionDigits: 2 });

/** Loading, access-denied, error and empty handling shared by the five report views. */
function ReportFrame<T>({
  state,
  isEmpty,
  emptyTitle,
  emptyText,
  children,
}: {
  state: LoadState<T>;
  isEmpty: (data: T) => boolean;
  emptyTitle: string;
  emptyText: string;
  children: (data: T) => ReactNode;
}) {
  if (state.loading && !state.data) return <LoadingRows rows={4} />;
  if (state.error) {
    return (
      <Notice tone="warn">
        {state.forbidden ? "You do not have access to this report. " : ""}
        {state.error}{" "}
        <button type="button" className="sw-btn-secondary swl-btn-small" onClick={state.reload}>
          Retry
        </button>
      </Notice>
    );
  }
  if (!state.data || isEmpty(state.data)) return <EmptyState title={emptyTitle}>{emptyText}</EmptyState>;
  return <>{children(state.data)}</>;
}

function Pipeline({ enabled }: { enabled: boolean }) {
  const state = useLoad(() => getSoftwarePipelineReport(), [], enabled);
  return (
    <ReportFrame
      state={state}
      isEmpty={(d) => d.requirements.length === 0 && d.estimates.length === 0 && d.contracts.length === 0}
      emptyTitle="No pipeline data yet"
      emptyText="Create requirements, estimates or contracts to see them here."
    >
      {(data) => (
        <div className="swl-grid-2">
          <div>
            <h4>Requirements</h4>
            <table className="sw-data-table">
              <thead>
                <tr>
                  <th>Status</th>
                  <th style={{ textAlign: "right" }}>Count</th>
                </tr>
              </thead>
              <tbody>
                {data.requirements.map((row) => (
                  <tr key={row.status}>
                    <td>
                      <StatusBadge status={row.status} />
                    </td>
                    <td style={{ textAlign: "right" }}>{row.count}</td>
                  </tr>
                ))}
                {data.requirements.length === 0 && (
                  <tr>
                    <td colSpan={2} className="swl-muted">
                      None
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <div>
            <h4>Estimates</h4>
            <table className="sw-data-table">
              <thead>
                <tr>
                  <th>Status</th>
                  <th style={{ textAlign: "right" }}>Count</th>
                  <th style={{ textAlign: "right" }}>Total amount</th>
                </tr>
              </thead>
              <tbody>
                {data.estimates.map((row) => (
                  <tr key={row.status}>
                    <td>
                      <StatusBadge status={row.status} />
                    </td>
                    <td style={{ textAlign: "right" }}>{row.count}</td>
                    <td style={{ textAlign: "right" }}>{num(row.total_amount)}</td>
                  </tr>
                ))}
                {data.estimates.length === 0 && (
                  <tr>
                    <td colSpan={3} className="swl-muted">
                      None
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <div>
            <h4>Contracts</h4>
            <table className="sw-data-table">
              <thead>
                <tr>
                  <th>Status</th>
                  <th style={{ textAlign: "right" }}>Count</th>
                  <th style={{ textAlign: "right" }}>Contract value</th>
                </tr>
              </thead>
              <tbody>
                {data.contracts.map((row) => (
                  <tr key={row.status}>
                    <td>
                      <StatusBadge status={row.status} />
                    </td>
                    <td style={{ textAlign: "right" }}>{row.count}</td>
                    <td style={{ textAlign: "right" }}>{num(row.contract_value)}</td>
                  </tr>
                ))}
                {data.contracts.length === 0 && (
                  <tr>
                    <td colSpan={3} className="swl-muted">
                      None
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </ReportFrame>
  );
}

function Conversion({ enabled }: { enabled: boolean }) {
  const state = useLoad(() => getSoftwareEstimatesConversionReport(), [], enabled);
  return (
    <ReportFrame state={state} isEmpty={(d) => d.total_estimates === 0} emptyTitle="No estimates yet" emptyText="Conversion appears once estimates exist.">
      {(data) => (
        <>
          <div className="swl-metrics">
            <Metric label="Total estimates" value={data.total_estimates} />
            <Metric label="Sent" value={data.sent} sub="Waiting for a customer decision" />
            <Metric label="Accepted" value={data.accepted} sub={`Value ${num(data.accepted_value)}`} />
            <Metric label="Rejected" value={data.rejected} />
            <Metric label="Expired" value={data.expired} />
            <Metric label="Conversion rate" value={`${num(data.conversion_rate_pct)}%`} sub="Accepted out of accepted, rejected and expired" />
          </div>
        </>
      )}
    </ReportFrame>
  );
}

function ContractValue({ enabled }: { enabled: boolean }) {
  const state = useLoad(() => getSoftwareContractValueReport(), [], enabled);
  return (
    <ReportFrame state={state} isEmpty={(d) => d.total_contracts === 0} emptyTitle="No contracts yet" emptyText="Contract value appears once contracts exist.">
      {(data) => {
        const rows = Object.entries(data.by_billing_type);
        return (
          <>
            <div className="swl-metrics">
              <Metric label="Contracts" value={data.total_contracts} />
              <Metric label="Signed, active or completed" value={data.signed_contracts} />
              <Metric label="Total signed value" value={num(data.total_signed_value)} />
            </div>
            <h4>Signed value by billing type</h4>
            {rows.length === 0 ? (
              <p className="swl-muted">No signed contracts yet.</p>
            ) : (
              <table className="sw-data-table">
                <thead>
                  <tr>
                    <th>Billing type</th>
                    <th style={{ textAlign: "right" }}>Signed value</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map(([billingType, value]) => (
                    <tr key={billingType}>
                      <td>{billingType}</td>
                      <td style={{ textAlign: "right" }}>{num(value)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </>
        );
      }}
    </ReportFrame>
  );
}

function Profitability({ enabled }: { enabled: boolean }) {
  const state = useLoad(() => getSoftwareProjectProfitabilityReport(), [], enabled);
  return (
    <ReportFrame state={state} isEmpty={(d) => d.projects.length === 0} emptyTitle="No projects yet" emptyText="Profitability appears once projects exist.">
      {(data) => (
        <>
          <div className="swl-metrics">
            <Metric label="Projects" value={data.projects.length} />
          </div>
          <div className="swl-table-scroll">
            <table className="sw-data-table">
              <thead>
                <tr>
                  <th>Project</th>
                  <th>Status</th>
                  <th style={{ textAlign: "right" }}>Budget</th>
                  <th style={{ textAlign: "right" }}>Billed</th>
                  <th style={{ textAlign: "right" }}>Logged hours</th>
                  <th style={{ textAlign: "right" }}>Billed minus budget</th>
                </tr>
              </thead>
              <tbody>
                {data.projects.map((project) => (
                  <tr key={project.project_id}>
                    <td>
                      <strong>{project.name}</strong>
                      {project.project_number ? <div className="swl-muted">{project.project_number}</div> : null}
                    </td>
                    <td>
                      <StatusBadge status={project.status} />
                    </td>
                    <td style={{ textAlign: "right" }}>{num(project.budget)}</td>
                    <td style={{ textAlign: "right" }}>{num(project.billed_amount)}</td>
                    <td style={{ textAlign: "right" }}>{num(project.logged_hours)}</td>
                    <td style={{ textAlign: "right", fontWeight: 700, color: project.budget_variance > 0 ? "#d97706" : undefined }}>
                      {num(project.budget_variance)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="swl-muted">Billed excludes void invoices. Logged hours include all time entries on the project.</p>
        </>
      )}
    </ReportFrame>
  );
}

function Ageing({ enabled }: { enabled: boolean }) {
  const state = useLoad(() => getSoftwareInvoiceAgeingReport(), [], enabled);
  return (
    <ReportFrame
      state={state}
      isEmpty={(d) => AGEING_ORDER.every((bucket) => !d.buckets?.[bucket])}
      emptyTitle="No outstanding invoices"
      emptyText="Sent and partially paid invoices with a balance appear here."
    >
      {(data) => {
        const largest = Math.max(...AGEING_ORDER.map((bucket) => data.buckets[bucket] ?? 0), 0);
        return (
          <>
            <p className="swl-muted">As of {formatDate(data.as_of)}. Outstanding balance after payments and credit notes.</p>
            <div className="swl-metrics">
              {AGEING_ORDER.map((bucket) => (
                <Metric key={bucket} label={AGEING_LABELS[bucket]} value={num(data.buckets[bucket])} />
              ))}
            </div>
            <div aria-hidden="true">
              {AGEING_ORDER.map((bucket) => (
                <div key={bucket} className="swl-progress-row" style={{ marginBottom: 6 }}>
                  <small style={{ minWidth: 170, textAlign: "left" }}>{AGEING_LABELS[bucket]}</small>
                  <div className="swl-progress">
                    <span style={{ width: `${largest > 0 ? ((data.buckets[bucket] ?? 0) / largest) * 100 : 0}%` }} />
                  </div>
                </div>
              ))}
            </div>
          </>
        );
      }}
    </ReportFrame>
  );
}

type DashValue = number | Record<string, number> | { reason: string; count: number }[];

/** "total_invoiced" becomes "Total invoiced". Only the label is reworded; values are shown as the server sent them. */
const humanize = (key: string): string => {
  const text = key.replace(/_/g, " ").trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
};

/** Renders a role dashboard payload: single numbers as tiles, status maps and the lost-reason list as small tables. */
function DashboardView({ data }: { data: Record<string, DashValue> }) {
  const entries = Object.entries(data);
  const tiles = entries.filter((entry): entry is [string, number] => typeof entry[1] === "number");
  const maps = entries.filter((entry): entry is [string, Record<string, number>] => typeof entry[1] === "object" && !Array.isArray(entry[1]));
  const lists = entries.filter((entry): entry is [string, { reason: string; count: number }[]] => Array.isArray(entry[1]));
  return (
    <>
      <div className="swl-metrics">
        {tiles.map(([key, value]) => (
          <Metric key={key} label={humanize(key)} value={num(value)} />
        ))}
      </div>
      <div className="swl-grid-2">
        {maps.map(([key, value]) => {
          const rows = Object.entries(value);
          return (
            <div key={key}>
              <h4>{humanize(key)}</h4>
              {rows.length === 0 ? (
                <p className="swl-muted">None</p>
              ) : (
                <table className="sw-data-table">
                  <thead>
                    <tr>
                      <th>Status</th>
                      <th style={{ textAlign: "right" }}>Count</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map(([status, count]) => (
                      <tr key={status}>
                        <td>
                          <StatusBadge status={status} />
                        </td>
                        <td style={{ textAlign: "right" }}>{count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          );
        })}
        {lists.map(([key, rows]) => (
          <div key={key}>
            <h4>{humanize(key)}</h4>
            {rows.length === 0 ? (
              <p className="swl-muted">None</p>
            ) : (
              <table className="sw-data-table">
                <thead>
                  <tr>
                    <th>Reason</th>
                    <th style={{ textAlign: "right" }}>Count</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.reason}>
                      <td>{row.reason}</td>
                      <td style={{ textAlign: "right" }}>{row.count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        ))}
      </div>
    </>
  );
}

function Dashboard<T extends Record<string, DashValue>>({
  enabled,
  load,
  deps = [],
  children,
}: {
  enabled: boolean;
  load: () => Promise<T>;
  deps?: unknown[];
  children?: ReactNode;
}) {
  const state = useLoad(load, deps, enabled);
  return (
    <>
      {children}
      <ReportFrame state={state} isEmpty={(d) => Object.keys(d).length === 0} emptyTitle="No data" emptyText="The server returned nothing for this summary.">
        {(data) => <DashboardView data={data} />}
      </ReportFrame>
    </>
  );
}

function ManagementDashboard({ enabled }: { enabled: boolean }) {
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const invalid = Boolean(from && to && to < from);
  return (
    <Dashboard
      enabled={enabled && !invalid}
      load={() => getSoftwareManagementDashboard({ date_from: from, date_to: to })}
      deps={[from, to]}
    >
      <div className="swl-toolbar">
        <div>
          <label htmlFor="md-from">Invoices issued from</label>
          <input id="md-from" type="date" className="sw-form-input" value={from} max={to || undefined} onChange={(e) => setFrom(e.target.value)} />
        </div>
        <div>
          <label htmlFor="md-to">to</label>
          <input id="md-to" type="date" className="sw-form-input" value={to} min={from || undefined} onChange={(e) => setTo(e.target.value)} />
        </div>
        <span className="swl-muted">The date range only affects &quot;Total invoiced&quot;; the other figures are all-time.</span>
      </div>
      {invalid && <Notice tone="warn">The end date is before the start date.</Notice>}
    </Dashboard>
  );
}

/**
 * The five tenant-wide reports under /api/v1/reports/software and the five role summaries under
 * /api/v1/software-dashboards. Only the management summary takes a filter. Each is only requested when the user holds the
 * permission the backend checks for it; otherwise the tab explains what is missing.
 */
export default function SoftwareBusinessReports() {
  const [active, setActive] = useState<ReportKey>("pipeline");
  const [reloadKey, setReloadKey] = useState(0);
  const current = REPORTS.find((report) => report.key === active) ?? REPORTS[0]!;
  const allowed = hasFeaturePermission(current.permission);

  return (
    <section className="swl-panel" aria-label="Software business reports">
      <div className="swl-panel-head">
        <div>
          <h3>{current.label}</h3>
          <p>{current.blurb} Covers the whole company.</p>
        </div>
        <button type="button" className="sw-btn-secondary" onClick={() => setReloadKey((key) => key + 1)}>
          Refresh
        </button>
      </div>

      <div className="swl-tabs" role="tablist" aria-label="Report">
        {REPORTS.map((report) => (
          <button
            key={report.key}
            type="button"
            role="tab"
            aria-selected={active === report.key}
            className={`swl-tab${active === report.key ? " active" : ""}`}
            onClick={() => setActive(report.key)}
          >
            {report.label}
          </button>
        ))}
      </div>

      {!allowed ? (
        <Notice tone="warn">Your role cannot open this report. It needs the {current.permission} permission.</Notice>
      ) : (
        // The key remounts the view so Refresh and tab changes both reload from the server.
        <div key={`${active}-${reloadKey}`}>
          {active === "pipeline" && <Pipeline enabled />}
          {active === "conversion" && <Conversion enabled />}
          {active === "contracts" && <ContractValue enabled />}
          {active === "profitability" && <Profitability enabled />}
          {active === "ageing" && <Ageing enabled />}
          {active === "dash-management" && <ManagementDashboard enabled />}
          {active === "dash-sales" && <Dashboard enabled load={() => getSoftwareSalesDashboard()} />}
          {active === "dash-pm" && <Dashboard enabled load={() => getSoftwareProjectManagerDashboard()} />}
          {active === "dash-finance" && <Dashboard enabled load={() => getSoftwareFinanceDashboard()} />}
          {active === "dash-support" && <Dashboard enabled load={() => getSoftwareSupportDashboard()} />}
        </div>
      )}
    </section>
  );
}
