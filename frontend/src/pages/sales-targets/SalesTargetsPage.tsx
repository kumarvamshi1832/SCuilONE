import { useState } from "react";
import { Link, NavLink, useParams } from "react-router-dom";
import SalesTargetProgress from "../../components/sales-targets/SalesTargetProgress";
import SalesTargetTable from "../../components/sales-targets/SalesTargetTable";
import { EmptyState, LoadingRows, useLoad } from "../../components/software-delivery/lifecycleShared";
import { LoadError, localDateKey } from "../../components/software-growth/growthShared";
import { getMySalesTargets } from "../../services/salesTargetService";
import { SALES_TARGET_METRICS, SALES_TARGET_METRIC_LABELS, type SalesTargetMetric } from "../../types/salesTarget";
import { hasFeaturePermission } from "../../utils/modulePermissions";

/** "My targets" / "Team" switch shared by the two sales target screens. */
export function SalesTargetTabs() {
  const { industry } = useParams();
  if (!hasFeaturePermission("sales_target.manage")) return null;
  const base = `/${industry}/sales-targets`;
  return (
    <nav className="swl-tabs" aria-label="Sales target views">
      <NavLink to={base} end className={({ isActive }) => `swl-tab${isActive ? " active" : ""}`}>My targets</NavLink>
      <NavLink to={`${base}/team`} className={({ isActive }) => `swl-tab${isActive ? " active" : ""}`}>Team dashboard</NavLink>
    </nav>
  );
}

/** The signed-in user's own targets with live achievement. Backend: GET /api/v1/sales-targets/my. */
export default function SalesTargetsPage() {
  const { industry } = useParams();
  const canManage = hasFeaturePermission("sales_target.manage");
  const [metric, setMetric] = useState<SalesTargetMetric | "">("");
  const targets = useLoad(() => getMySalesTargets(metric || undefined), [metric]);
  const rows = targets.data ?? [];
  const today = localDateKey();
  const current = rows.filter((row) => row.period_start <= today && today <= row.period_end);

  return (
    <div className="sw-module-page">
      <div className="sw-module-header">
        <div className="sw-module-title-box">
          <h1>Sales Targets</h1>
          <p>Your targets, what you have achieved so far and what the open pipeline could add.</p>
        </div>
        {canManage && (
          <div className="swg-header-actions">
            <Link className="sw-btn-primary" to={`/${industry}/sales-targets/team?new=1`}>+ New target</Link>
          </div>
        )}
      </div>

      <SalesTargetTabs />

      <div className="swl-toolbar">
        <div>
          <label htmlFor="mt-metric">Metric</label>
          <select id="mt-metric" className="sw-filter-select" value={metric} onChange={(e) => setMetric(e.target.value as SalesTargetMetric | "")}>
            <option value="">All metrics</option>
            {SALES_TARGET_METRICS.map((m) => (
              <option key={m} value={m}>{SALES_TARGET_METRIC_LABELS[m]}</option>
            ))}
          </select>
        </div>
      </div>

      {targets.error ? (
        <LoadError message={targets.error} forbidden={targets.forbidden} onRetry={targets.reload} />
      ) : targets.loading ? (
        <LoadingRows />
      ) : rows.length === 0 ? (
        <div className="swl-panel">
          <EmptyState title="No sales targets yet">
            {metric
              ? "You have no targets for this metric."
              : canManage
                ? "None are assigned to you. Use New target to set one; targets for your team are on the Team dashboard."
                : "Targets appear here once a manager sets them for you."}
          </EmptyState>
        </div>
      ) : (
        <>
          {current.length > 0 && (
            <section aria-label="Current targets" className="swg-target-cards">
              {current.map((row) => <SalesTargetProgress key={row.id} row={row} />)}
            </section>
          )}
          <section className="swl-panel" aria-labelledby="mt-all">
            <div className="swl-panel-head">
              <div>
                <h3 id="mt-all">All my targets</h3>
                {current.length === 0 && <p>No target covers today.</p>}
              </div>
            </div>
            <SalesTargetTable rows={rows} />
          </section>
        </>
      )}
    </div>
  );
}
