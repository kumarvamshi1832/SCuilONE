import { Link } from "react-router-dom";
import type {
  AgencyDashboardSummary,
  AgencyLead,
  AgencySaleBookingRequestRecord,
} from "../../types/agencyWorkflow";
import {
  countByLabel,
  countWithStatus,
  DASHBOARD_SOURCE_NAMES,
  gapLabel,
  missingDataKind,
  type DashboardSourceKey,
  type SourceFailures,
  type SourceGap,
} from "../../utils/paidAgencyDashboard";
import { AlertCircleIcon, ChevronRightIcon } from "../common/SupportPortalIcons";
import "./PaidAgencyDashboard.css";

interface PaidCollaborationInsightsProps {
  loading: boolean;
  summary: AgencyDashboardSummary | null;
  leads: AgencyLead[];
  bookingRequests: AgencySaleBookingRequestRecord[];
  /** Collaboration data sources whose last request failed. */
  failures: SourceFailures;
}

/** Shown in place of a figure or list that could not be loaded, so it never reads as zero. */
export function PaidDataUnavailable({ kind, subject }: { kind: SourceGap; subject: string }) {
  return (
    <div className={`pad-state ${kind === "error" ? "is-error" : ""}`} role="status">
      <strong>
        {kind === "denied" ? `No access to ${subject}` : `Could not load ${subject}`}
      </strong>
      <span>
        {kind === "denied" ? "Your role does not have access to this data." : "Use Refresh to try again."}
      </span>
    </div>
  );
}

function Skeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }} aria-hidden="true">
      {Array.from({ length: rows }).map((_, i) => (
        <span key={i} className="ag-skeleton" style={{ width: `${92 - i * 9}%`, height: 16 }} />
      ))}
    </div>
  );
}

function StatusBars({ rows, total, label }: { rows: Array<{ label: string; count: number }>; total: number; label: string }) {
  return (
    <ul className="agd-funnel pad-funnel" aria-label={label}>
      {rows.map((row) => (
        <li key={row.label} className="agd-funnel-row" title={`${row.label}: ${row.count}`}>
          <span className="agd-funnel-label">{row.label}</span>
          <span className="agd-funnel-track" aria-hidden="true">
            <span className="agd-funnel-fill" style={{ width: `${total > 0 ? (row.count / total) * 100 : 0}%` }} />
          </span>
          <span className="agd-funnel-value">{row.count}</span>
        </li>
      ))}
    </ul>
  );
}

/**
 * Paid workspace only. Breakdowns of partner-collaboration data that the dashboard
 * already loads: client leads by status, booking requests by status, and the full
 * connection and team counts from the agency summary. Every figure is an API value
 * or a count of API rows; nothing here reads browser storage.
 */
export default function PaidCollaborationInsights({
  loading,
  summary,
  leads,
  bookingRequests,
  failures,
}: PaidCollaborationInsightsProps) {
  const leadsGap = missingDataKind(failures, "leads");
  const bookingsGap = missingDataKind(failures, "bookings");
  const failedNames = (Object.keys(failures) as DashboardSourceKey[]).map(
    (key) => `${DASHBOARD_SOURCE_NAMES[key]} (${gapLabel(failures[key]?.kind ?? "error").toLowerCase()})`
  );

  const leadStatuses = countByLabel(leads.map((lead) => lead.status));
  const qualifiedLeads = countWithStatus(
    leads.map((lead) => lead.status),
    "Qualified"
  );
  const bookingStatuses = countByLabel(bookingRequests.map((request) => request.status));
  const connections = summary?.connections;

  return (
    <>
      {failedNames.length > 0 && (
        <div className="pad-inline-alert" role="status">
          <AlertCircleIcon size={16} />
          <span>
            Some data was not refreshed: {failedNames.join(", ")}. Affected figures are marked unavailable or
            still show the last successful load.
          </span>
        </div>
      )}

      <div className="pad-grid-3">
        <section className="agency-card agd-panel" aria-labelledby="pad-lead-status-title">
          <div className="agency-card-head">
            <div>
              <h2 id="pad-lead-status-title" className="agency-card-title">
                Client leads by status
              </h2>
              <p className="agency-card-desc">
                {loading || leadsGap
                  ? "Leads captured for partner collaboration."
                  : `${qualifiedLeads} qualified of ${leads.length} client ${leads.length === 1 ? "lead" : "leads"}.`}
              </p>
            </div>
            <Link to="/agency/leads" className="agd-panel-link">
              Leads <ChevronRightIcon size={14} />
            </Link>
          </div>
          <div className="agd-panel-body">
            {loading ? (
              <Skeleton />
            ) : leadsGap ? (
              <PaidDataUnavailable kind={leadsGap} subject="client leads" />
            ) : leads.length === 0 ? (
              <div className="agd-empty">
                <strong>No client leads yet</strong>
                <span>Leads you add appear here grouped by status.</span>
              </div>
            ) : (
              <StatusBars rows={leadStatuses} total={leads.length} label="Client leads by status" />
            )}
          </div>
        </section>

        <section className="agency-card agd-panel" aria-labelledby="pad-booking-status-title">
          <div className="agency-card-head">
            <div>
              <h2 id="pad-booking-status-title" className="agency-card-title">
                Booking requests by status
              </h2>
              <p className="agency-card-desc">Sale booking requests sent to partner companies.</p>
            </div>
            <Link to="/agency/bookings" className="agd-panel-link">
              Bookings <ChevronRightIcon size={14} />
            </Link>
          </div>
          <div className="agd-panel-body">
            {loading ? (
              <Skeleton />
            ) : bookingsGap ? (
              <PaidDataUnavailable kind={bookingsGap} subject="booking requests" />
            ) : bookingRequests.length === 0 ? (
              <div className="agd-empty">
                <strong>No booking requests yet</strong>
                <span>Requests appear here grouped by the company&rsquo;s decision.</span>
              </div>
            ) : (
              <>
                <StatusBars
                  rows={bookingStatuses}
                  total={bookingRequests.length}
                  label="Sale booking requests by status"
                />
                {summary && (
                  <p className="pad-note">
                    The &ldquo;Bookings&rdquo; figure counts {summary.pipeline.confirmed_or_pending_bookings} booking
                    record(s) of every status, so it is not a confirmed-only count.
                  </p>
                )}
              </>
            )}
          </div>
        </section>

        <section className="agency-card agd-panel" aria-labelledby="pad-connections-title">
          <div className="agency-card-head">
            <div>
              <h2 id="pad-connections-title" className="agency-card-title">
                Connections and team
              </h2>
              <p className="agency-card-desc">Company partnerships by status and active agency members.</p>
            </div>
            <Link to="/agency/connections" className="agd-panel-link">
              Connections <ChevronRightIcon size={14} />
            </Link>
          </div>
          <div className="agd-panel-body">
            {loading ? (
              <Skeleton rows={5} />
            ) : !summary || !connections ? (
              <PaidDataUnavailable kind={failures.summary?.kind ?? "error"} subject="connection counts" />
            ) : (
              <dl className="pad-facts">
                <div className="pad-fact">
                  <dt>Active connections</dt>
                  <dd>{connections.active}</dd>
                </div>
                <div className="pad-fact">
                  <dt>Pending</dt>
                  <dd className={connections.pending > 0 ? undefined : "is-muted"}>{connections.pending}</dd>
                </div>
                <div className="pad-fact">
                  <dt>Suspended</dt>
                  <dd className={connections.suspended > 0 ? undefined : "is-muted"}>{connections.suspended}</dd>
                </div>
                <div className="pad-fact">
                  <dt>Terminated</dt>
                  <dd className={connections.terminated > 0 ? undefined : "is-muted"}>{connections.terminated}</dd>
                </div>
                <div className="pad-fact">
                  <dt>All connections</dt>
                  <dd>{connections.total}</dd>
                </div>
                <div className="pad-fact">
                  <dt>Active team members</dt>
                  <dd>{summary.team_members_active}</dd>
                </div>
              </dl>
            )}
          </div>
        </section>
      </div>
    </>
  );
}
