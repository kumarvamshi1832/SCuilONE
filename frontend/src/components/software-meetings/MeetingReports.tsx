import { useState } from "react";
import { getInactiveLeadReport, getMeetingOutcomeReport, getWeeklyMeetingReport } from "../../services/softwareMeetingService";
import type { InactiveLead } from "../../types/softwareMeeting";
import { Pagination } from "../common/Pagination";
import { EmptyState, LoadingRows, Metric, ProgressBar, StatusBadge, useLoad } from "../software-delivery/lifecycleShared";
import { LoadError } from "../software-growth/growthShared";

interface Props {
  version: number;
  /** The inactive-lead report needs `lead.view`. */
  canViewLeads: boolean;
  onLogCall?: (lead: InactiveLead) => void;
}

const PAGE_SIZE = 10;
const WEEK_OPTIONS = [1, 4, 8, 12, 26, 52];
const DAY_OPTIONS = [7, 14, 30, 60, 90, 180, 365];

function WeeklyActivity({ version }: { version: number }) {
  const [weeks, setWeeks] = useState(4);
  const [page, setPage] = useState(1);
  const report = useLoad(() => getWeeklyMeetingReport(weeks), [weeks, version]);
  const rows = [...(report.data?.items ?? [])].sort((a, b) => b.week.localeCompare(a.week) || b.total - a.total);
  const current = Math.min(page, Math.max(1, Math.ceil(rows.length / PAGE_SIZE)));

  return (
    <section className="swl-panel" aria-labelledby="rp-weekly">
      <div className="swl-panel-head">
        <div>
          <h3 id="rp-weekly">Weekly activity by user</h3>
          <p>Every meeting and call starting in the period, including upcoming and cancelled ones.</p>
        </div>
        <select className="sw-filter-select" aria-label="Report period" value={weeks} onChange={(e) => { setWeeks(Number(e.target.value)); setPage(1); }}>
          {WEEK_OPTIONS.map((w) => <option key={w} value={w}>Last {w} week{w === 1 ? "" : "s"}</option>)}
        </select>
      </div>
      {report.error ? (
        <LoadError message={report.error} forbidden={report.forbidden} onRetry={report.reload} />
      ) : report.loading ? (
        <LoadingRows />
      ) : rows.length === 0 ? (
        <EmptyState title="No meetings in this period" />
      ) : (
        <>
          <div className="swl-table-scroll">
            <table className="sw-data-table">
              <thead><tr><th>Week</th><th>User</th><th>Calls</th><th>Meetings</th><th>Total</th></tr></thead>
              <tbody>
                {rows.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE).map((row) => (
                  <tr key={`${row.week}-${row.user_id}`}>
                    <td className="swg-nowrap">{row.week}</td>
                    <td>{row.user_name}</td>
                    <td>{row.calls}</td>
                    <td>{row.meetings}</td>
                    <td><strong>{row.total}</strong></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {rows.length > PAGE_SIZE && <Pagination currentPage={current} totalItems={rows.length} pageSize={PAGE_SIZE} onPageChange={setPage} entityName="rows" />}
        </>
      )}
    </section>
  );
}

function Outcomes({ version }: { version: number }) {
  const report = useLoad(getMeetingOutcomeReport, [version]);
  const statuses = Object.entries(report.data?.by_status ?? {});
  const outcomes = Object.entries(report.data?.by_outcome ?? {}).sort((a, b) => b[1] - a[1]);
  const total = outcomes.reduce((sum, [, count]) => sum + count, 0);

  return (
    <section className="swl-panel" aria-labelledby="rp-outcomes">
      <div className="swl-panel-head">
        <div>
          <h3 id="rp-outcomes">Outcomes</h3>
          <p>All meetings and calls to date.</p>
        </div>
      </div>
      {report.error ? (
        <LoadError message={report.error} forbidden={report.forbidden} onRetry={report.reload} />
      ) : report.loading ? (
        <LoadingRows />
      ) : statuses.length === 0 ? (
        <EmptyState title="No meetings yet" />
      ) : (
        <>
          <div className="swl-metrics">
            {statuses.map(([status, count]) => <Metric key={status} label={status} value={count} />)}
          </div>
          {outcomes.length === 0 ? (
            <p className="swl-muted">No outcomes have been recorded.</p>
          ) : (
            <div className="swl-table-scroll">
              <table className="sw-data-table">
                <thead><tr><th>Outcome</th><th>Count</th><th>Share</th></tr></thead>
                <tbody>
                  {outcomes.map(([outcome, count]) => (
                    <tr key={outcome}>
                      <td>{outcome}</td>
                      <td>{count}</td>
                      <td className="swg-progress-cell"><ProgressBar percent={total ? (count / total) * 100 : 0} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}

function InactiveLeads({ version, onLogCall }: Pick<Props, "version" | "onLogCall">) {
  const [days, setDays] = useState(14);
  const [page, setPage] = useState(1);
  const report = useLoad(() => getInactiveLeadReport(days), [days, version]);
  const rows = report.data?.items ?? [];
  const current = Math.min(page, Math.max(1, Math.ceil(rows.length / PAGE_SIZE)));

  return (
    <section className="swl-panel" aria-labelledby="rp-inactive">
      <div className="swl-panel-head">
        <div>
          <h3 id="rp-inactive">Inactive leads{report.data ? ` (${report.data.count})` : ""}</h3>
          <p>Open leads older than the period with no meeting or call in it.</p>
        </div>
        <select className="sw-filter-select" aria-label="Inactivity period" value={days} onChange={(e) => { setDays(Number(e.target.value)); setPage(1); }}>
          {DAY_OPTIONS.map((d) => <option key={d} value={d}>{d} days</option>)}
        </select>
      </div>
      {report.error ? (
        <LoadError message={report.error} forbidden={report.forbidden} onRetry={report.reload} />
      ) : report.loading ? (
        <LoadingRows />
      ) : rows.length === 0 ? (
        <EmptyState title="No inactive leads">Every open lead older than {days} days has had contact.</EmptyState>
      ) : (
        <>
          <div className="swl-table-scroll">
            <table className="sw-data-table">
              <thead><tr><th>Lead</th><th>Email</th><th>Status</th>{onLogCall && <th aria-label="Actions" />}</tr></thead>
              <tbody>
                {rows.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE).map((lead) => (
                  <tr key={lead.id}>
                    <td>{lead.full_name}</td>
                    <td>{lead.email || "—"}</td>
                    <td><StatusBadge status={lead.status} /></td>
                    {onLogCall && (
                      <td><button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => onLogCall(lead)}>Log call</button></td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {rows.length > PAGE_SIZE && <Pagination currentPage={current} totalItems={rows.length} pageSize={PAGE_SIZE} onPageChange={setPage} entityName="leads" />}
        </>
      )}
    </section>
  );
}

export default function MeetingReports({ version, canViewLeads, onLogCall }: Props) {
  return (
    <>
      <WeeklyActivity version={version} />
      <Outcomes version={version} />
      {canViewLeads && <InactiveLeads version={version} onLogCall={onLogCall} />}
    </>
  );
}
