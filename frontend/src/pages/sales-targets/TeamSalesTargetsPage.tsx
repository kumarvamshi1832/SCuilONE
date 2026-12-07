import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import SalesTargetForm, { type SalesTargetFormMode } from "../../components/sales-targets/SalesTargetForm";
import { formatTargetValue } from "../../components/sales-targets/SalesTargetProgress";
import SalesTargetTable from "../../components/sales-targets/SalesTargetTable";
import { EmptyState, LoadingRows, Metric, Notice, useLoad } from "../../components/software-delivery/lifecycleShared";
import { Forbidden, LoadError, Toast, useToast } from "../../components/software-growth/growthShared";
import { getTeamSalesTargets } from "../../services/salesTargetService";
import { getUsers } from "../../services/userService";
import { SALES_TARGET_METRICS, SALES_TARGET_METRIC_LABELS, type SalesTargetMetric } from "../../types/salesTarget";
import { hasFeaturePermission } from "../../utils/modulePermissions";
import { SalesTargetTabs } from "./SalesTargetsPage";

/**
 * Team targets and forecast. Backend: GET /api/v1/sales-targets/team-dashboard, POST / and POST /bulk,
 * all guarded by `sales_target.manage` (the server re-checks every request).
 */
export default function TeamSalesTargetsPage() {
  const canManage = hasFeaturePermission("sales_target.manage");
  const [metric, setMetric] = useState<SalesTargetMetric>("closed_won_value");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [search, setSearch] = useState("");
  const [searchParams, setSearchParams] = useSearchParams();
  // "?new=1" is how the "New target" action on My targets opens the create form here.
  const [form, setForm] = useState<SalesTargetFormMode | null>(() => (searchParams.get("new") === "1" ? { kind: "create" } : null));
  const { toast, show, dismiss } = useToast();

  const dashboard = useLoad(
    () => getTeamSalesTargets({ metric, period_start: from || undefined, period_end: to || undefined }),
    [metric, from, to],
    canManage
  );
  const users = useLoad(async () => (await getUsers()).filter((u) => u.status === "Active"), [], canManage);

  useEffect(() => {
    if (!searchParams.has("new")) return;
    const next = new URLSearchParams(searchParams);
    next.delete("new");
    setSearchParams(next, { replace: true });
  }, [searchParams, setSearchParams]);

  if (!canManage) {
    return <Forbidden>Managing team sales targets needs the sales target permission.</Forbidden>;
  }

  const data = dashboard.data;
  const query = search.trim().toLowerCase();
  const rows = (data?.items ?? []).filter((row) => !query || row.user_name.toLowerCase().includes(query));
  const totals = data?.totals ?? null;
  const total = (value: number) => formatTargetValue(value, metric, totals?.currency ?? "INR");
  const userList = users.data ?? [];

  return (
    <div className="sw-module-page">
      <div className="sw-module-header">
        <div className="sw-module-title-box">
          <h1>Team Sales Targets</h1>
          <p>Targets, achievement and weighted pipeline for your team.</p>
        </div>
        <div className="swg-header-actions">
          <button type="button" className="sw-btn-secondary" onClick={() => setForm({ kind: "bulk" })} disabled={userList.length === 0}>
            Set in bulk
          </button>
          <button type="button" className="sw-btn-primary" onClick={() => setForm({ kind: "create" })} disabled={userList.length === 0}>
            + New target
          </button>
        </div>
      </div>

      <SalesTargetTabs />

      {users.error && <Notice tone="warn">Team members could not be loaded, so targets cannot be created. {users.error}</Notice>}

      <div className="swl-toolbar">
        <div>
          <label htmlFor="tt-metric">Metric</label>
          <select id="tt-metric" className="sw-filter-select" value={metric} onChange={(e) => setMetric(e.target.value as SalesTargetMetric)}>
            {SALES_TARGET_METRICS.map((m) => (
              <option key={m} value={m}>{SALES_TARGET_METRIC_LABELS[m]}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="tt-from">Periods starting from</label>
          <input id="tt-from" type="date" className="sw-filter-select" value={from} onChange={(e) => setFrom(e.target.value)} />
        </div>
        <div>
          <label htmlFor="tt-to">Periods ending by</label>
          <input id="tt-to" type="date" className="sw-filter-select" value={to} onChange={(e) => setTo(e.target.value)} />
        </div>
        <div className="swl-grow">
          <label htmlFor="tt-search">Search member</label>
          <input id="tt-search" type="search" className="sw-search-input" style={{ width: "100%" }} value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Name" />
        </div>
      </div>

      {dashboard.error ? (
        <LoadError message={dashboard.error} forbidden={dashboard.forbidden} onRetry={dashboard.reload} />
      ) : dashboard.loading ? (
        <LoadingRows />
      ) : (
        <>
          {data?.mixed_currency_warning && <Notice tone="warn">{data.mixed_currency_warning}</Notice>}
          {totals && (
            <div className="swl-metrics">
              <Metric label="Team target" value={total(totals.target)} sub={query ? "All members, ignoring search" : undefined} />
              <Metric label="Achieved" value={total(totals.achieved)} sub={totals.target > 0 ? `${((totals.achieved / totals.target) * 100).toFixed(1)}% of target` : undefined} />
              {metric === "closed_won_value" && <Metric label="Open pipeline" value={total(totals.open_pipeline)} />}
              {metric === "closed_won_value" && <Metric label="Weighted pipeline" value={total(totals.weighted_pipeline)} sub="Stage-probability forecast" />}
            </div>
          )}
          <section className="swl-panel" aria-labelledby="tt-list">
            <div className="swl-panel-head">
              <h3 id="tt-list">Targets</h3>
            </div>
            {rows.length === 0 ? (
              <EmptyState title="No targets found">{query ? "No member matches the search." : "Create a target for this metric to start tracking."}</EmptyState>
            ) : (
              <SalesTargetTable rows={rows} showUser onEdit={(row) => setForm({ kind: "edit", row })} />
            )}
          </section>
        </>
      )}

      {form && (
        <SalesTargetForm
          mode={form}
          users={userList}
          defaultMetric={metric}
          onClose={() => setForm(null)}
          onSaved={(message, saved) => {
            setForm(null);
            show(message);
            // The dashboard shows one metric at a time: switch to the saved one and drop filters that would hide it.
            setMetric(saved.metric);
            if (from && saved.periodStart < from) setFrom("");
            if (to && saved.periodEnd > to) setTo("");
            if (query && !saved.userNames.some((name) => name.toLowerCase().includes(query))) setSearch("");
            dashboard.reload();
          }}
        />
      )}
      <Toast toast={toast} onDismiss={dismiss} />
    </div>
  );
}
