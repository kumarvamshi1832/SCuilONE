import type { ReactNode } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { DashboardSummary } from "../../types/dashboard";
import { normalizeIndustry } from "../../utils/industryUtils";

interface RealEstateSummaryProps {
  summary: DashboardSummary | null;
}

const UNAVAILABLE = "—";

const formatCount = (value: number | null | undefined) =>
  value == null ? UNAVAILABLE : value.toLocaleString("en-IN");

const formatMoney = (value: number | null | undefined) =>
  value == null
    ? UNAVAILABLE
    : value.toLocaleString("en-IN", {
        style: "currency",
        currency: "INR",
        maximumFractionDigits: 0,
      });

/** Share of a part in its whole, or null when either side is unknown or the whole is empty. */
const shareOf = (part: number | null | undefined, whole: number | null | undefined) =>
  part == null || whole == null || whole <= 0 ? null : Math.min(100, Math.round((part / whole) * 100));

const useBasePath = () => {
  const { industry } = useParams();
  if (industry) return `/${normalizeIndustry(industry)}`;
  const tenantStr = sessionStorage.getItem("tenant");
  if (tenantStr) {
    try {
      const t = JSON.parse(tenantStr);
      if (t?.industry) return `/${normalizeIndustry(t.industry)}`;
    } catch (e) {}
  }
  return "/real-estate";
};

const Icon = ({ children }: { children: ReactNode }) => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.75"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    {children}
  </svg>
);

const ICONS = {
  properties: (
    <Icon>
      <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
      <polyline points="9 22 9 12 15 12 15 22" />
    </Icon>
  ),
  contacts: (
    <Icon>
      <path d="M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
      <circle cx="10" cy="7" r="4" />
    </Icon>
  ),
  accounts: (
    <Icon>
      <path d="M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18Z" />
      <path d="M6 12H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h2" />
      <path d="M18 9h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-2" />
      <path d="M10 6h4" />
      <path d="M10 10h4" />
      <path d="M10 14h4" />
    </Icon>
  ),
};

const Chevron = ({ className }: { className?: string }) => (
  <svg
    className={className}
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <path d="m9 18 6-6-6-6" />
  </svg>
);

/** A ratio of a real part to its real whole (qualified of all leads, listed of all properties). */
function Meter({ share, label }: { share: number | null; label: string }) {
  if (share == null) return null;
  return (
    <span className="reh-meter" role="img" aria-label={`${label}: ${share} percent`}>
      <span className="reh-meter-fill" style={{ width: `${Math.max(share, share > 0 ? 3 : 0)}%` }} />
    </span>
  );
}

/** The unit grid draws one square per property up to this many; above it the meter is used. */
const UNIT_GRID_MAX = 120;
const showsUnitGrid = (total: number | null | undefined) =>
  total != null && total > 0 && total <= UNIT_GRID_MAX;

/** One square per property; the first `active` squares mark active listings. Display only. */
function UnitGrid({ total, active }: { total: number | null | undefined; active: number | null | undefined }) {
  if (!showsUnitGrid(total)) return null;
  const count = total as number;
  const filled = Math.min(active || 0, count);
  return (
    <span
      className="reh-units"
      role="img"
      aria-label={`${filled} of ${count} properties are active listings`}
    >
      {Array.from({ length: count }, (_, i) => (
        <span key={i} className={i < filled ? "is-active" : undefined} />
      ))}
    </span>
  );
}

function PanelSkeleton({ className, rows = 3 }: { className: string; rows?: number }) {
  return (
    <div className={`ui-card ${className} reh-panel-skeleton`} aria-hidden="true">
      <span className="reh-skel reh-skel--label" />
      <span className="reh-skel-row">
        {Array.from({ length: rows }, (_, i) => (
          <span key={i} className="reh-skel-cell">
            <span className="reh-skel reh-skel--label" />
            <span className="reh-skel reh-skel--value" />
            <span className="reh-skel reh-skel--note" />
          </span>
        ))}
      </span>
    </div>
  );
}

/** Won deals, counted from the stage breakdown the summary already carries ("Won" or "Closed won",
 *  the same stages the summary uses for won revenue). Display only. */
const wonDealCount = (summary: DashboardSummary) =>
  (summary.dealStageBreakdown || [])
    .filter((item) => ["won", "closed won"].includes((item.stage || "").trim().toLowerCase()))
    .reduce((sum, item) => sum + (item.count || 0), 0);

/**
 * The body of the overview band: won revenue as the page's lead figure, then the sales pipeline
 * in workflow order (lead, site visit, booking, open deal).
 *
 * Same numbers, sub-figures and destinations as before. Nothing is computed beyond formatting,
 * the qualified share and the won-deal count read from the existing stage breakdown. The summary
 * carries no history, so nothing here shows a trend. A figure that could not load shows "—".
 */
export default function RealEstateSummary({ summary }: RealEstateSummaryProps) {
  const navigate = useNavigate();
  const basePath = useBasePath();

  if (!summary) {
    return (
      <div className="reh-band-body reh-band-body--loading" aria-busy="true" aria-label="Loading dashboard figures">
        <div className="reh-revenue">
          <span className="reh-skel reh-skel--label" />
          <span className="reh-skel reh-skel--hero" />
          <span className="reh-skel reh-skel--note" />
        </div>
        <div className="reh-stages">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="reh-stage">
              <span className="reh-skel reh-skel--label" />
              <span className="reh-skel reh-skel--value" />
              <span className="reh-skel reh-skel--note" />
            </div>
          ))}
        </div>
      </div>
    );
  }

  const qualifiedShare = shareOf(summary.qualifiedLeads, summary.totalLeads);
  const won = wonDealCount(summary);

  const stages = [
    { key: "leads", step: "01", label: "Leads", value: summary.totalLeads, to: `${basePath}/leads`, note: "All leads in your pipeline" },
    { key: "visits", step: "02", label: "Site visits", value: summary.siteVisits, to: `${basePath}/site-visits`, note: "All recorded site visits" },
    { key: "bookings", step: "03", label: "Bookings", value: summary.bookings, to: `${basePath}/bookings`, note: "All property bookings" },
    { key: "deals", step: "04", label: "Open deals", value: summary.openDeals, to: `${basePath}/deals`, note: "Deals not yet won or lost" },
  ];

  const revenueText = formatMoney(summary.wonRevenue);

  return (
    <div className="reh-band-body">
      <div className="reh-revenue">
        <button
          type="button"
          className="reh-revenue-main"
          onClick={() => navigate(`${basePath}/deals`)}
          aria-label={
            summary.wonRevenue == null
              ? "Won revenue: service unavailable. Open deals"
              : `Won revenue: ${revenueText}. Open deals`
          }
        >
          <span className="reh-revenue-label">Won revenue</span>
          <span key={revenueText} className="reh-revenue-value ui-num" title={revenueText}>
            {revenueText}
          </span>
        </button>
        <p className="reh-revenue-note">
          {summary.totalDeals == null ? (
            <span className="reh-revenue-count">Total value of won deals</span>
          ) : (
            <span className="reh-revenue-count">
              <span className="ui-num">{won.toLocaleString("en-IN")}</span> won of{" "}
              <span className="ui-num">{formatCount(summary.totalDeals)}</span>{" "}
              {summary.totalDeals === 1 ? "deal" : "deals"}
            </span>
          )}
          <span className="reh-revenue-cta" aria-hidden="true">
            View deals
            <Chevron />
          </span>
        </p>
      </div>

      <ol className="reh-stages" aria-label="Sales pipeline">
        {stages.map((stage) => {
          const text = formatCount(stage.value);
          return (
            <li key={stage.key} className={`reh-stage reh-stage--${stage.key}`}>
              <button
                type="button"
                className="reh-stage-main"
                onClick={() => navigate(stage.to)}
                aria-label={
                  stage.value == null
                    ? `${stage.label}: service unavailable. Open ${stage.label}`
                    : `${stage.label}: ${text}. Open ${stage.label}`
                }
              >
                <span className="reh-stage-top">
                  <span className="reh-stage-step ui-num" aria-hidden="true">{stage.step}</span>
                  <span className="reh-stage-label">{stage.label}</span>
                </span>
                <span key={text} className="reh-stage-value ui-num" title={text}>
                  {text}
                </span>
              </button>

              {stage.key === "leads" ? (
                <div className="reh-stage-foot">
                  <button
                    type="button"
                    className="reh-sublink"
                    onClick={() => navigate(`${basePath}/leads?status=Qualified`)}
                    title="View qualified leads"
                  >
                    <span className="ui-num">{formatCount(summary.qualifiedLeads)}</span> qualified
                    {qualifiedShare != null && (
                      <span className="reh-sublink-share ui-num">{qualifiedShare}%</span>
                    )}
                    <Chevron />
                  </button>
                  <Meter share={qualifiedShare} label="Qualified share of all leads" />
                </div>
              ) : (
                <p className="reh-stage-foot reh-stage-note">
                  {stage.value == null ? "Not available right now" : stage.note}
                </p>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}

/**
 * Inventory and directory counts: properties (with the active-listing share), contacts and
 * accounts. Same numbers and destinations as before, at a lower weight than the pipeline.
 */
export function RealEstatePortfolio({ summary }: RealEstateSummaryProps) {
  const navigate = useNavigate();
  const basePath = useBasePath();

  if (!summary) return <PanelSkeleton className="reh-portfolio" rows={3} />;

  const listedShare = shareOf(summary.activeListings, summary.totalProperties);

  const items = [
    {
      key: "properties",
      label: "Properties",
      value: summary.totalProperties,
      to: `${basePath}/properties`,
      icon: ICONS.properties,
      note: "All properties in inventory",
    },
    {
      key: "contacts",
      label: "Contacts",
      value: summary.totalContacts,
      to: `${basePath}/contacts`,
      icon: ICONS.contacts,
      note: "People in your directory",
    },
    {
      key: "accounts",
      label: "Accounts",
      value: summary.totalAccounts,
      to: `${basePath}/accounts`,
      icon: ICONS.accounts,
      note: "Companies in your directory",
    },
  ];

  return (
    <section className="ui-card reh-portfolio" aria-labelledby="reh-portfolio-title">
      <div className="reh-panel-head">
        <h2 id="reh-portfolio-title" className="reh-panel-title">Inventory and directory</h2>
      </div>

      <ul className="reh-figures">
        {items.map((item) => {
          const text = formatCount(item.value);
          return (
            <li key={item.key} className={`reh-figure reh-figure--${item.key}`}>
              <button
                type="button"
                className="reh-figure-main"
                onClick={() => navigate(item.to)}
                aria-label={
                  item.value == null
                    ? `${item.label}: service unavailable. Open ${item.label}`
                    : `${item.label}: ${text}. Open ${item.label}`
                }
              >
                <span className="reh-figure-icon" aria-hidden="true">{item.icon}</span>
                <span className="reh-figure-label">{item.label}</span>
                <span key={text} className="reh-figure-value ui-num" title={text}>
                  {text}
                </span>
              </button>

              {item.key === "properties" ? (
                <div className="reh-figure-foot">
                  <UnitGrid total={summary.totalProperties} active={summary.activeListings} />
                  <button
                    type="button"
                    className="reh-sublink"
                    onClick={() => navigate(`${basePath}/properties?status=Available`)}
                    title="View active listings"
                  >
                    <span className="ui-num">{formatCount(summary.activeListings)}</span> active listings
                    {listedShare != null && (
                      <span className="reh-sublink-share ui-num">{listedShare}%</span>
                    )}
                    <Chevron />
                  </button>
                  {!showsUnitGrid(summary.totalProperties) && (
                    <Meter share={listedShare} label="Active listings share of all properties" />
                  )}
                </div>
              ) : (
                <p className="reh-figure-foot reh-figure-note">
                  {item.value == null ? "Not available right now" : item.note}
                </p>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/**
 * Task counts (overdue, pending, completed). Same three numbers and destinations as before;
 * overdue leads because it is the one that needs action, and the bar shows the split.
 */
export function RealEstateTasksCard({ summary }: RealEstateSummaryProps) {
  const navigate = useNavigate();
  const basePath = useBasePath();

  if (!summary) return <PanelSkeleton className="reh-tasks" rows={1} />;

  const overdue = summary.overdueTasks;
  const pending = summary.pendingTasks;
  const completed = summary.completedTasks;
  const taskTotal = (overdue || 0) + (pending || 0) + (completed || 0);
  const anyKnown = overdue != null || pending != null || completed != null;

  const tasks = [
    { key: "overdue", label: "Overdue", value: overdue, to: `${basePath}/tasks?status=overdue` },
    { key: "pending", label: "Pending", value: pending, to: `${basePath}/tasks?status=pending` },
    { key: "completed", label: "Completed", value: completed, to: `${basePath}/tasks?status=completed` },
  ];

  return (
    <section className="ui-card reh-tasks" aria-labelledby="reh-tasks-title">
      <div className="reh-panel-head">
        <h2 id="reh-tasks-title" className="reh-panel-title">Tasks</h2>
        {anyKnown && (
          <span className="reh-panel-meta ui-num">
            {taskTotal.toLocaleString("en-IN")} {taskTotal === 1 ? "task" : "tasks"}
          </span>
        )}
      </div>

      <div className="reh-tasks-body">
        <button
          type="button"
          className={`reh-attention${overdue ? " has-items" : ""}`}
          onClick={() => navigate(`${basePath}/tasks?status=overdue`)}
          title="View overdue tasks"
        >
          <span className="reh-attention-value ui-num">{formatCount(overdue)}</span>
          <span className="reh-attention-text">
            {overdue == null
              ? "Overdue tasks not available right now"
              : overdue === 0
                ? "No overdue tasks"
                : `overdue ${overdue === 1 ? "task needs" : "tasks need"} attention`}
          </span>
          <Chevron />
        </button>

        <div
          className="reh-tasks-bar"
          role="img"
          aria-label={tasks.map((t) => `${t.label} ${formatCount(t.value)}`).join(", ")}
        >
          {taskTotal === 0 ? (
            <span className="reh-tasks-seg reh-tasks-seg--empty" style={{ flexGrow: 1 }} />
          ) : (
            tasks
              .filter((task) => (task.value || 0) > 0)
              .map((task) => (
                <span
                  key={task.key}
                  className={`reh-tasks-seg reh-tasks-seg--${task.key}`}
                  style={{ flexGrow: task.value || 0 }}
                />
              ))
          )}
        </div>

        <ul className="reh-tasks-list">
          {tasks.filter((task) => task.key !== "overdue").map((task) => (
            <li key={task.key}>
              <button
                type="button"
                className={`reh-task reh-task--${task.key}${task.value ? " has-items" : ""}`}
                onClick={() => navigate(task.to)}
                title={`View ${task.label.toLowerCase()} tasks`}
              >
                <span className="reh-task-dot" aria-hidden="true" />
                <span className="reh-task-label">{task.label}</span>
                <span className="reh-task-value ui-num">{formatCount(task.value)}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
