import { useEffect, useMemo, useRef, useState, type Dispatch, type ReactNode, type SetStateAction } from "react";
import { Link } from "react-router-dom";
import {
  getCrmReportsSummary,
  listCrmSiteVisitsForDashboard,
  listMyCrmActivities,
  listOwnPropertyInventory,
  SITE_VISIT_PAGE_SIZE,
} from "../../services/paidAgencyDashboardService";
import type {
  CrmActivity,
  CrmReportsSummary,
  CrmSiteVisitList,
  CrmSourceState,
  OwnPropertyInventory,
} from "../../types/paidAgencyDashboard";
import {
  formatInrCurrency,
  formatNotificationCompactTimeIst,
  formatSiteVisitTimeWindow,
  getBadgeToneClass,
} from "../../utils/agencyCollaborationView";
import { formatInrCompact, parseApiTimestamp } from "../../utils/agencyDashboardInsights";
import {
  groupPipelineStages,
  mergeRefreshedSource,
  percentOf,
  selectOpenTasks,
  selectUpcomingCrmVisits,
  selectVisitFollowUps,
  sourceStateFromError,
  summarizeOwnProperties,
} from "../../utils/paidAgencyDashboard";
import { formatBookingDate } from "../../utils/bookingJourney";
import {
  AlertCircleIcon,
  CheckCircleIcon,
  ChevronRightIcon,
  ClockIcon,
  CoinsIcon,
  FolderKanbanIcon,
  HomeIcon,
  UsersIcon,
} from "../common/SupportPortalIcons";
import "./PaidAgencyDashboard.css";

interface PaidAgencyCrmOverviewProps {
  /** Changes when the section should reload: manual refresh, or the periodic background reload. */
  reloadSignal: number;
  /** The own-properties tab opens for agency owners only; others are sent to the shared tab. */
  showOwnPropertiesLink: boolean;
}

const LOADING = { status: "loading" } as const;
/** Rows shown in each list before the "showing N of M" note. */
const LIST_LIMIT = 5;

function shortId(id: string): string {
  return id.slice(0, 8).toUpperCase();
}

function dateChip(value: string | null): { month: string; day: string } {
  const parsed = parseApiTimestamp(value);
  if (!parsed) return { month: "TBD", day: "–" };
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata",
    day: "numeric",
    month: "short",
  }).formatToParts(parsed);
  return {
    month: parts.find((p) => p.type === "month")?.value || "",
    day: parts.find((p) => p.type === "day")?.value || "",
  };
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

/** Renders the loading, permission-denied and error states of one data source. */
function SourceBody<T>({
  state,
  subject,
  skeletonRows,
  children,
}: {
  state: CrmSourceState<T>;
  subject: string;
  skeletonRows?: number;
  children: (data: T) => ReactNode;
}) {
  if (state.status === "loading") return <Skeleton rows={skeletonRows} />;
  if (state.status === "denied") {
    return (
      <div className="pad-state" role="status">
        <strong>No access to {subject}</strong>
        <span>{state.message}</span>
      </div>
    );
  }
  if (state.status === "error") {
    return (
      <div className="pad-state is-error" role="alert">
        <strong>Could not load {subject}</strong>
        <span>{state.message}</span>
      </div>
    );
  }
  return <>{children(state.data)}</>;
}

interface CrmKpiProps<T> {
  label: string;
  icon: ReactNode;
  state: CrmSourceState<T>;
  value: (data: T) => ReactNode;
  valueTitle?: (data: T) => string;
  foot: (data: T) => ReactNode;
  alert?: (data: T) => boolean;
}

/** A figure tile. Not a link: the CRM module pages are not part of the agency workspace. */
function CrmKpi<T>({ label, icon, state, value, valueTitle, foot, alert }: CrmKpiProps<T>) {
  return (
    <div className="agd-kpi">
      <div className="agd-kpi-top">
        <span className="agd-kpi-label">{label}</span>
        <span className="agd-kpi-icon" aria-hidden="true">
          {icon}
        </span>
      </div>
      {state.status === "loading" ? (
        <>
          <span className="ag-skeleton" style={{ width: "46%", height: 30 }} aria-hidden="true" />
          <span className="ag-skeleton" style={{ width: "72%", height: 14 }} aria-hidden="true" />
        </>
      ) : state.status === "ready" ? (
        <>
          <span
            className={`agd-kpi-value pad-kpi-value ${alert?.(state.data) ? "is-alert" : ""}`}
            title={valueTitle?.(state.data)}
          >
            {value(state.data)}
          </span>
          <span className="agd-kpi-foot">{foot(state.data)}</span>
        </>
      ) : (
        <>
          <span className="agd-kpi-value pad-kpi-value" aria-hidden="true">
            —
          </span>
          <span className="agd-kpi-foot pad-kpi-unavailable">
            {state.status === "denied" ? "No access" : "Could not load"}
          </span>
        </>
      )}
    </div>
  );
}

/**
 * Paid workspace only. Figures from the agency tenant's own CRM records (CRM leads,
 * deals, tasks, own properties and own site visits). These are different records from
 * the partner-collaboration pipeline shown above and are never added to it.
 */
export default function PaidAgencyCrmOverview({ reloadSignal, showOwnPropertiesLink }: PaidAgencyCrmOverviewProps) {
  const [reports, setReports] = useState<CrmSourceState<CrmReportsSummary>>(LOADING);
  const [inventory, setInventory] = useState<CrmSourceState<OwnPropertyInventory>>(LOADING);
  const [siteVisits, setSiteVisits] = useState<CrmSourceState<CrmSiteVisitList>>(LOADING);
  const [activities, setActivities] = useState<CrmSourceState<CrmActivity[]>>(LOADING);

  const mountedRef = useRef(true);
  /** Sources with a request still out; a reload never starts a second one for the same source. */
  const inFlightRef = useRef(new Set<string>());

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    function load<T>(
      key: string,
      request: () => Promise<T>,
      apply: Dispatch<SetStateAction<CrmSourceState<T>>>,
      fallbackMessage: string
    ): void {
      if (inFlightRef.current.has(key)) return;
      inFlightRef.current.add(key);
      const settle = (next: CrmSourceState<T>) => {
        inFlightRef.current.delete(key);
        if (mountedRef.current) apply((previous) => mergeRefreshedSource(previous, next));
      };
      request().then(
        (data) => settle({ status: "ready", data }),
        (reason: unknown) => settle(sourceStateFromError<T>(reason, fallbackMessage))
      );
    }

    // Each source fails on its own: one refused or failed call never blanks the others.
    load("reports", getCrmReportsSummary, setReports, "The CRM summary is temporarily unavailable.");
    load("inventory", listOwnPropertyInventory, setInventory, "Own properties are temporarily unavailable.");
    load("visits", () => listCrmSiteVisitsForDashboard(), setSiteVisits, "Own CRM site visits are temporarily unavailable.");
    load("tasks", listMyCrmActivities, setActivities, "Your tasks are temporarily unavailable.");
  }, [reloadSignal]);

  const staleSources = [
    { name: "CRM summary", state: reports },
    { name: "own properties", state: inventory },
    { name: "site visits", state: siteVisits },
    { name: "tasks", state: activities },
  ]
    .filter(({ state }) => state.status === "ready" && state.stale)
    .map(({ name }) => name);

  const pipelineGroups = useMemo(
    () => (reports.status === "ready" ? groupPipelineStages(reports.data.pipeline || []) : []),
    [reports]
  );
  const propertySummary = useMemo(
    () => (inventory.status === "ready" ? summarizeOwnProperties(inventory.data.rows) : null),
    [inventory]
  );
  const openTasks = useMemo(
    () => (activities.status === "ready" ? selectOpenTasks(activities.data) : []),
    [activities]
  );
  const upcomingVisits = useMemo(
    () => (siteVisits.status === "ready" ? selectUpcomingCrmVisits(siteVisits.data.visits) : []),
    [siteVisits]
  );
  const visitFollowUps = useMemo(
    () => (siteVisits.status === "ready" ? selectVisitFollowUps(siteVisits.data.visits) : []),
    [siteVisits]
  );

  return (
    <section className="pad-section" aria-labelledby="pad-crm-title">
      <div className="pad-section-head">
        <div>
          <h2 id="pad-crm-title" className="pad-section-title">
            Own CRM overview
          </h2>
          <p className="pad-section-desc">
            Records held in your agency&rsquo;s own CRM workspace: CRM leads, deals, tasks, your own properties
            and your own site visits. These are separate from the partner-collaboration figures above and are
            not added to them. Reloads every 5 minutes while this tab is open, and when you press Refresh.
          </p>
        </div>
        <span className="pad-scope-tag">Own workspace data</span>
      </div>

      {staleSources.length > 0 && (
        <div className="pad-inline-alert" role="status">
          <AlertCircleIcon size={16} />
          <span>
            Could not refresh {staleSources.join(", ")}. Showing the figures from the last successful load.
          </span>
        </div>
      )}

      <div className="pad-kpis" aria-label="Own CRM key figures">
        <CrmKpi
          label="CRM leads"
          icon={<UsersIcon size={16} />}
          state={reports}
          value={(data) => data.leads.total_leads}
          foot={(data) => (
            <span>
              {data.leads.qualified_leads} qualified
              {data.leads.total_leads > 0 ? ` · ${data.leads.conversion_rate}% of leads` : ""}
            </span>
          )}
        />
        <CrmKpi
          label="Open deals"
          icon={<FolderKanbanIcon size={16} />}
          state={reports}
          value={(data) => data.sales.open_deals}
          foot={(data) => <span>of {data.sales.total_deals} deals in total</span>}
        />
        <CrmKpi
          label="Won deals"
          icon={<CheckCircleIcon size={16} />}
          state={reports}
          value={(data) => data.sales.won_deals}
          foot={(data) => <span>{data.sales.lost_deals} lost</span>}
        />
        <CrmKpi
          label="Won deal value"
          icon={<CoinsIcon size={16} />}
          state={reports}
          value={(data) => formatInrCompact(data.sales.won_revenue)}
          valueTitle={(data) => formatInrCurrency(data.sales.won_revenue)}
          foot={() => <span>Sum of amounts on won deals</span>}
        />
        <CrmKpi
          label="Pending tasks"
          icon={<ClockIcon size={16} />}
          state={reports}
          value={(data) => data.tasks.pending_tasks}
          alert={(data) => data.tasks.overdue_tasks > 0}
          foot={(data) => (
            <span className={data.tasks.overdue_tasks > 0 ? "pad-overdue" : undefined}>
              {data.tasks.overdue_tasks} overdue · whole workspace
            </span>
          )}
        />
        <CrmKpi
          label="Own properties"
          icon={<HomeIcon size={16} />}
          state={inventory}
          value={(data) => `${data.rows.length}${data.truncated ? "+" : ""}`}
          foot={(data) => {
            const summary = summarizeOwnProperties(data.rows);
            return (
              <span>
                {summary.available}
                {data.truncated ? "+" : ""} available
              </span>
            );
          }}
        />
      </div>

      <div className="pad-grid-2">
        <section className="agency-card agd-panel" aria-labelledby="pad-deal-stage-title">
          <div className="agency-card-head">
            <div>
              <h3 id="pad-deal-stage-title" className="agency-card-title">
                Deals by stage
              </h3>
              <p className="agency-card-desc">Number of CRM deals at each pipeline stage.</p>
            </div>
          </div>
          <div className="agd-panel-body">
            <SourceBody state={reports} subject="CRM deals" skeletonRows={6}>
              {(data) =>
                data.sales.total_deals === 0 || pipelineGroups.length === 0 ? (
                  <div className="agd-empty">
                    <strong>No CRM deals yet</strong>
                    <span>Deals created in your CRM appear here by pipeline and stage.</span>
                  </div>
                ) : (
                  <div className="pad-stack">
                    {pipelineGroups.map((group) => (
                      <div key={group.pipelineName}>
                        <p className="pad-subhead">
                          {group.pipelineName} · {group.total} {group.total === 1 ? "deal" : "deals"}
                        </p>
                        <ul className="agd-funnel pad-funnel" aria-label={`${group.pipelineName} deals by stage`}>
                          {group.stages.map((stage) => (
                            <li
                              key={stage.stageName}
                              className="agd-funnel-row"
                              title={`${stage.stageName}: ${stage.count}`}
                            >
                              <span className="agd-funnel-label">{stage.stageName}</span>
                              <span className="agd-funnel-track" aria-hidden="true">
                                <span
                                  className="agd-funnel-fill"
                                  style={{ width: `${percentOf(stage.count, group.total) ?? 0}%` }}
                                />
                              </span>
                              <span className="agd-funnel-value">{stage.count}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    ))}
                  </div>
                )
              }
            </SourceBody>
          </div>
        </section>

        <section className="agency-card agd-panel" aria-labelledby="pad-own-inventory-title">
          <div className="agency-card-head">
            <div>
              <h3 id="pad-own-inventory-title" className="agency-card-title">
                Own inventory
              </h3>
              <p className="agency-card-desc">Properties listed by your agency, by status.</p>
            </div>
            {showOwnPropertiesLink && inventory.status === "ready" && (
              <Link to="/agency/properties?tab=own" className="agd-panel-link">
                Own properties <ChevronRightIcon size={14} />
              </Link>
            )}
          </div>
          <div className="agd-panel-body">
            <SourceBody state={inventory} subject="own properties" skeletonRows={6}>
              {(data) =>
                !propertySummary || propertySummary.total === 0 ? (
                  <div className="agd-empty">
                    <strong>No own properties yet</strong>
                    <span>Properties your agency lists itself appear here by status.</span>
                  </div>
                ) : (
                  <div className="pad-stack">
                    <ul className="agd-funnel pad-funnel" aria-label="Own properties by status">
                      {propertySummary.byStatus.map((row) => (
                        <li key={row.label} className="agd-funnel-row" title={`${row.label}: ${row.count}`}>
                          <span className="agd-funnel-label">{row.label}</span>
                          <span className="agd-funnel-track" aria-hidden="true">
                            <span
                              className={`agd-funnel-fill ${row.label === "Available" ? "is-available" : "is-muted"}`}
                              style={{ width: `${percentOf(row.count, propertySummary.total) ?? 0}%` }}
                            />
                          </span>
                          <span className="agd-funnel-value">{row.count}</span>
                        </li>
                      ))}
                    </ul>
                    <div>
                      <p className="pad-subhead">By listing type</p>
                      <dl className="pad-facts">
                        {propertySummary.byListingType.map((row) => (
                          <div key={row.label} className="pad-fact">
                            <dt>{row.label}</dt>
                            <dd>{row.count}</dd>
                          </div>
                        ))}
                      </dl>
                    </div>
                    {data.truncated && (
                      <p className="pad-note">
                        Counts cover the first {data.rows.length} properties; any beyond that are not included.
                      </p>
                    )}
                  </div>
                )
              }
            </SourceBody>
          </div>
        </section>
      </div>

      <div className="pad-grid-3">
        <section className="agency-card agd-panel" aria-labelledby="pad-tasks-title">
          <div className="agency-card-head">
            <div>
              <h3 id="pad-tasks-title" className="agency-card-title">
                My open tasks
              </h3>
              <p className="agency-card-desc">CRM tasks assigned to you, soonest due first.</p>
            </div>
          </div>
          <div className="agd-panel-body">
            <SourceBody state={activities} subject="your tasks">
              {() =>
                openTasks.length === 0 ? (
                  <div className="agd-empty">
                    <strong>No open tasks</strong>
                    <span>Tasks assigned to you in the CRM appear here until completed.</span>
                  </div>
                ) : (
                  <>
                    <ul className="agd-list">
                      {openTasks.slice(0, LIST_LIMIT).map((task) => (
                        <li key={task.id} className="agd-list-item">
                          <div className="agd-list-main">
                            <p className="agd-list-title">{task.title}</p>
                            <p className={`agd-list-desc ${task.overdue ? "pad-overdue" : ""}`}>
                              {task.dueDate
                                ? `${task.overdue ? "Overdue · due" : "Due"} ${formatNotificationCompactTimeIst(task.dueDate)}`
                                : "No due date"}
                              {` · ${task.priority} priority`}
                            </p>
                          </div>
                          <div className="agd-list-meta">
                            <span className={`agency-badge ${getBadgeToneClass(task.status)}`}>{task.status}</span>
                          </div>
                        </li>
                      ))}
                    </ul>
                    {openTasks.length > LIST_LIMIT && (
                      <p className="pad-note">
                        Showing {LIST_LIMIT} of {openTasks.length} open tasks.
                      </p>
                    )}
                  </>
                )
              }
            </SourceBody>
          </div>
        </section>

        <section className="agency-card agd-panel" aria-labelledby="pad-crm-visits-title">
          <div className="agency-card-head">
            <div>
              <h3 id="pad-crm-visits-title" className="agency-card-title">
                Own CRM site visits
              </h3>
              <p className="agency-card-desc">Upcoming visits recorded in your own CRM.</p>
            </div>
          </div>
          <div className="agd-panel-body">
            <SourceBody state={siteVisits} subject="own CRM site visits">
              {(data) =>
                upcomingVisits.length === 0 ? (
                  <div className="agd-empty">
                    <strong>
                      {data.upcomingTruncated
                        ? `No open visits among the next ${SITE_VISIT_PAGE_SIZE} checked`
                        : "No upcoming own-CRM visits"}
                    </strong>
                    <span>Visits requested from partner companies are listed under Upcoming appointments.</span>
                  </div>
                ) : (
                  <>
                    <ul className="agd-list">
                      {upcomingVisits.slice(0, LIST_LIMIT).map((visit) => {
                        const chip = dateChip(visit.scheduled_start);
                        const window = formatSiteVisitTimeWindow(visit.scheduled_start, visit.scheduled_end);
                        return (
                          <li key={visit.id} className="agd-list-item">
                            <span className="agd-date-chip" aria-hidden="true">
                              <span>{chip.month}</span>
                              <strong>{chip.day}</strong>
                            </span>
                            <div className="agd-list-main">
                              <p className="agd-list-title">Visit #{shortId(visit.id)}</p>
                              <p className="agd-list-desc">{window.timeRangeLabel || window.label}</p>
                            </div>
                            <div className="agd-list-meta">
                              <span className={`agency-badge ${getBadgeToneClass(visit.status)}`}>
                                {visit.status}
                              </span>
                            </div>
                          </li>
                        );
                      })}
                    </ul>
                    {(upcomingVisits.length > LIST_LIMIT || data.upcomingTruncated) && (
                      <p className="pad-note">
                        Showing {Math.min(LIST_LIMIT, upcomingVisits.length)} of {upcomingVisits.length}
                        {data.upcomingTruncated ? "+" : ""} upcoming visits.
                      </p>
                    )}
                  </>
                )
              }
            </SourceBody>
          </div>
        </section>

        <section className="agency-card agd-panel" aria-labelledby="pad-followups-title">
          <div className="agency-card-head">
            <div>
              <h3 id="pad-followups-title" className="agency-card-title">
                Visit follow-ups
              </h3>
              <p className="agency-card-desc">
                Own-CRM visits flagged for follow-up, earliest first. Completion is not recorded.
              </p>
            </div>
          </div>
          <div className="agd-panel-body">
            <SourceBody state={siteVisits} subject="visit follow-ups">
              {(data) =>
                visitFollowUps.length === 0 ? (
                  <div className="agd-empty">
                    <strong>{data.recentTruncated ? "No follow-ups in the visits checked" : "No follow-ups flagged"}</strong>
                    <span>
                      {data.recentTruncated
                        ? `Only upcoming visits and the ${SITE_VISIT_PAGE_SIZE} most recently created ones are checked.`
                        : "Visits marked as needing a follow-up appear here."}
                    </span>
                  </div>
                ) : (
                  <>
                    <ul className="agd-list">
                      {visitFollowUps.slice(0, LIST_LIMIT).map(({ visit, overdue }) => (
                        <li key={visit.id} className="agd-list-item">
                          <div className="agd-list-main">
                            <p className="agd-list-title">Visit #{shortId(visit.id)}</p>
                            <p className={`agd-list-desc ${overdue ? "pad-overdue" : ""}`}>
                              {visit.follow_up_date
                                ? `${overdue ? "Overdue · follow up by" : "Follow up by"} ${formatBookingDate(visit.follow_up_date)}`
                                : "Follow-up needed · no date set"}
                            </p>
                          </div>
                          <div className="agd-list-meta">
                            {visit.outcome ? (
                              <span className={`agency-badge ${getBadgeToneClass(visit.outcome)}`}>
                                {visit.outcome}
                              </span>
                            ) : (
                              <span>{visit.status}</span>
                            )}
                          </div>
                        </li>
                      ))}
                    </ul>
                    {(visitFollowUps.length > LIST_LIMIT || data.recentTruncated) && (
                      <p className="pad-note">
                        Showing {Math.min(LIST_LIMIT, visitFollowUps.length)} of {visitFollowUps.length}
                        {data.recentTruncated
                          ? `+ follow-ups. Only upcoming visits and the ${SITE_VISIT_PAGE_SIZE} most recently created ones are checked.`
                          : " follow-ups."}
                      </p>
                    )}
                  </>
                )
              }
            </SourceBody>
          </div>
        </section>
      </div>

      <p className="pad-note" style={{ marginTop: 0 }}>
        Own-CRM site visits are returned without a property or client name, so they are identified by visit
        number. Deal stages are listed in the order the CRM reports them.
      </p>
    </section>
  );
}
