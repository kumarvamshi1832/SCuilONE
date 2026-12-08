import { DIRECT_TASK_TIME_NOTE } from "../../utils/softwareTimeTrackingUtils";
import { getProjectFinancialDashboard, getProjectHealth } from "../../services/softwareLifecycleService";
import {
  EmptyState,
  formatDate,
  formatMoney,
  LoadingRows,
  Metric,
  Notice,
  ProgressBar,
  StatusBadge,
  useLoad,
} from "./lifecycleShared";

interface Props {
  projectId: string;
  /** software_invoice.view - the financial dashboard is a separate backend permission. */
  canViewFinancials: boolean;
  refreshKey: number;
}

/** Human wording for the backend's machine status codes (never guessed: unknown codes are shown as-is). */
const FINANCIAL_STATUS_TEXT: Record<string, string> = {
  unavailable_no_cost_rate_configured: "Internal employee cost is unavailable: no cost rate is configured.",
  incomplete_missing_employee_cost_rates: "Profit cannot be calculated until employee cost rates exist.",
};

export default function OverviewTab({ projectId, canViewFinancials, refreshKey }: Props) {
  const health = useLoad(() => getProjectHealth(projectId), [projectId, refreshKey]);
  const finance = useLoad(() => getProjectFinancialDashboard(projectId), [projectId, refreshKey], canViewFinancials);

  const h = health.data;
  const f = finance.data;

  return (
    <>
      <section className="swl-panel" aria-labelledby="health-heading">
        <div className="swl-panel-head">
          <div>
            <h3 id="health-heading">Delivery Health</h3>
            <p>Calculated by the server from tasks, technical milestones and phases — never from payments.</p>
          </div>
          {h && <StatusBadge status={h.health} />}
        </div>

        {health.error && <Notice tone="warn">{health.error}</Notice>}
        {health.loading ? (
          <LoadingRows />
        ) : h ? (
          <>
            <div className="swl-metrics">
              <Metric label="Overall progress" value={`${h.overall_progress_percent.toFixed(0)}%`} sub={`Project status: ${h.project_status}`} />
              <Metric label="Tasks" value={`${h.tasks.completed} / ${h.tasks.total}`} sub={`${h.tasks.delayed_count} delayed`} />
              <Metric label="Technical milestones" value={`${h.milestones.completed} / ${h.milestones.total}`} sub={`${h.milestones.overdue_count} overdue · ${h.milestones.upcoming_14d_count} due in 14 days`} />
              <Metric label="Handover" value={h.handover_status ?? "Not started"} sub={`Target end: ${formatDate(h.dates.planned_end_date)}`} />
            </div>
            <ProgressBar percent={h.overall_progress_percent} />
            <p className="swl-muted" style={{ marginTop: 10 }}>{h.calculation_rule}</p>

            {h.phases.length > 0 && (
              <div className="swl-table-scroll" style={{ marginTop: 12 }}>
                <table className="sw-data-table">
                  <thead>
                    <tr><th>#</th><th>Phase</th><th>Status</th><th style={{ minWidth: 160 }}>Progress</th><th>Planned end</th></tr>
                  </thead>
                  <tbody>
                    {h.phases.map((phase) => (
                      <tr key={phase.phase_id}>
                        <td>{phase.sequence}</td>
                        <td>{phase.name}</td>
                        <td><StatusBadge status={phase.status} /></td>
                        <td><ProgressBar percent={phase.progress_percent} /></td>
                        <td>{formatDate(phase.planned_end_date)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        ) : !health.error ? (
          <EmptyState title="No health data available" />
        ) : null}
      </section>

      <section className="swl-panel" aria-labelledby="fin-heading">
        <div className="swl-panel-head">
          <div>
            <h3 id="fin-heading">Financial Summary</h3>
            <p>Computed only from invoices, approved time and approved expenses.</p>
          </div>
        </div>

        {!canViewFinancials ? (
          <Notice>The financial summary is available to roles with invoice view access.</Notice>
        ) : finance.forbidden ? (
          <Notice>You do not have permission to view this project’s financial summary.</Notice>
        ) : finance.error ? (
          <Notice tone="warn">{finance.error}</Notice>
        ) : finance.loading ? (
          <LoadingRows />
        ) : f ? (
          <>
            <div className="swl-metrics">
              <Metric label="Contract value" value={formatMoney(f.contract_value, f.currency)} sub={`+ ${formatMoney(f.approved_change_request_value, f.currency)} approved changes`} />
              <Metric label="Total contracted" value={formatMoney(f.total_contracted_value, f.currency)} />
              <Metric label="Net invoiced" value={formatMoney(f.net_invoiced_amount, f.currency)} sub={`${formatMoney(f.total_invoiced_amount, f.currency)} invoiced − ${formatMoney(f.total_credit_notes, f.currency)} credits`} />
              <Metric label="Received" value={formatMoney(f.amount_received, f.currency)} sub={`${formatMoney(f.outstanding_amount, f.currency)} outstanding`} />
              <Metric label="Approved expenses" value={formatMoney(f.approved_expenses, f.currency)} sub={`${formatMoney(f.pending_expenses, f.currency)} pending`} />
              <Metric label="Billable value (approved time)" value={f.customer_billable_value === null ? "—" : formatMoney(f.customer_billable_value, f.currency)} />
            </div>
            <p className="swl-muted" role="note">{DIRECT_TASK_TIME_NOTE}</p>
            <dl className="swl-kv">
              <div><dt>Logged hours</dt><dd>{f.time_tracking.total_logged_hours}</dd></div>
              <div><dt>Approved hours</dt><dd>{f.time_tracking.approved_hours} ({f.time_tracking.approved_billable_hours} billable)</dd></div>
              <div><dt>Awaiting approval</dt><dd>{f.time_tracking.pending_approval_hours} h</dd></div>
              <div><dt>Rejected hours</dt><dd>{f.time_tracking.rejected_hours}</dd></div>
              <div><dt>Employee cost</dt><dd>{FINANCIAL_STATUS_TEXT[f.employee_cost_status] ?? f.employee_cost_status}</dd></div>
              <div><dt>Profitability</dt><dd>{f.actual_profit === null ? FINANCIAL_STATUS_TEXT[f.profitability_status] ?? f.profitability_status : formatMoney(f.actual_profit, f.currency)}</dd></div>
            </dl>
          </>
        ) : (
          <EmptyState title="No financial data available" />
        )}
      </section>
    </>
  );
}
