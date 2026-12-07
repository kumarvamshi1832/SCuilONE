import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { getSoftwareProjects } from "../../services/softwareProjectService";
import { getLookupUsers as getUsers } from "../../services/softwareLookupCache";
import { hasFeaturePermission } from "../../utils/modulePermissions";
import type { User } from "../../types/user";
import type { SoftwareProject } from "../../types/softwareProject";
import ChangeRequestsTab from "../../components/software-delivery/ChangeRequestsTab";
import ExpensesTab from "../../components/software-delivery/ExpensesTab";
import HandoverTab from "../../components/software-delivery/HandoverTab";
import OverviewTab from "../../components/software-delivery/OverviewTab";
import PhasesTab from "../../components/software-delivery/PhasesTab";
import TasksTab from "../../components/software-delivery/TasksTab";
import MilestonesTab from "../../components/software-delivery/MilestonesTab";
import { EmptyState, LoadingRows, Notice, StatusBadge, useLoad } from "../../components/software-delivery/lifecycleShared";
import "./SoftwareModules.css";
import "./SoftwareLifecycle.css";

const TABS = [
  { key: "overview", label: "Overview" },
  { key: "phases", label: "Phases" },
  { key: "milestones", label: "Milestones" },
  { key: "tasks", label: "Tasks" },
  { key: "changes", label: "Change Requests" },
  { key: "expenses", label: "Expenses" },
  { key: "handover", label: "Handover" },
] as const;

type TabKey = (typeof TABS)[number]["key"];
const isTabKey = (value: string | null): value is TabKey => TABS.some((tab) => tab.key === value);

/**
 * Software project delivery workspace: health, phases, tasks, change requests, expenses and handover.
 *
 * Backend: /api/v1/software-projects/{id}/..., /api/v1/software-change-requests (see softwareLifecycleService).
 * Actions are shown according to the backend permissions (display gating only - every request is re-checked):
 *   software_project.view   read everything here            software_project.update  create / change records
 *   software_invoice.view   financial summary               software_invoice.create  approve or reject expenses
 */
export default function SoftwareProjectDelivery() {
  const [searchParams, setSearchParams] = useSearchParams();
  const projectParam = searchParams.get("project") ?? "";
  const tabParam = searchParams.get("tab");
  const activeTab: TabKey = isTabKey(tabParam) ? tabParam : "overview";

  const canView = hasFeaturePermission("software_project.view");
  const canEdit = hasFeaturePermission("software_project.update");
  const canViewFinancials = hasFeaturePermission("software_invoice.view");
  const canDecideExpenses = hasFeaturePermission("software_invoice.create");

  // The backend caps a page at 100 projects, so page through until a short page is returned (bounded for safety).
  const projects = useLoad(async () => {
    const all: SoftwareProject[] = [];
    for (let offset = 0; offset < 1000; offset += 100) {
      const page = await getSoftwareProjects({ limit: 100, offset });
      all.push(...page);
      if (page.length < 100) break;
    }
    return all;
  }, []);
  const [users, setUsers] = useState<User[]>([]);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    // Needed only to name assignees; staff without user.view simply get unnamed pickers.
    getUsers()
      .then((rows) => {
        if (!cancelled) setUsers(rows.filter((u) => u.status === "Active"));
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  const projectList = projects.data ?? [];
  const project = useMemo(() => projectList.find((p) => p.id === projectParam) ?? null, [projectList, projectParam]);

  const update = useCallback(
    (next: { project?: string; tab?: TabKey }) => {
      const params = new URLSearchParams(searchParams);
      if (next.project !== undefined) {
        if (next.project) params.set("project", next.project);
        else params.delete("project");
      }
      if (next.tab) params.set("tab", next.tab);
      setSearchParams(params, { replace: true });
    },
    [searchParams, setSearchParams]
  );

  const bump = useCallback(() => setRefreshKey((value) => value + 1), []);

  if (!canView) {
    return (
      <div className="sw-module-page">
        <div className="sw-forbidden-card" role="alert">
          <h3>Access restricted</h3>
          <p>Your role does not include access to software project delivery.</p>
        </div>
      </div>
    );
  }

  const currency = project?.currency || "INR";

  return (
    <div className="sw-module-page">
      <div className="sw-module-header">
        <div className="sw-module-title-box">
          <h1>Project Delivery</h1>
          <p>Track phases, tasks, change requests, expenses and handover for a software project.</p>
        </div>
      </div>

      <div className="swl-toolbar">
        <div className="swl-grow">
          <label htmlFor="delivery-project">Project</label>
          <select
            id="delivery-project"
            className="sw-filter-select"
            style={{ width: "100%" }}
            value={project ? project.id : ""}
            onChange={(e) => update({ project: e.target.value, tab: activeTab })}
            disabled={projects.loading}
          >
            <option value="">{projects.loading ? "Loading projects…" : "Select a project"}</option>
            {projectList.map((p) => (
              <option key={p.id} value={p.id}>
                {p.project_number} — {p.name}
              </option>
            ))}
          </select>
        </div>
        {project && (
          <div>
            <label>Status</label>
            <StatusBadge status={project.status} />
          </div>
        )}
      </div>

      {projects.error && <Notice tone="warn">{projects.error}</Notice>}
      {projects.loading && <LoadingRows />}

      {!projects.loading && !project && !projects.error && (
        <div className="swl-panel">
          <EmptyState title={projectList.length ? "Select a project to begin" : "No software projects yet"}>
            {projectList.length
              ? "Choose a project above to see its delivery health, phases, tasks and more."
              : "Create a project from the Projects page first."}
          </EmptyState>
        </div>
      )}

      {project && (
        <>
          <div className="swl-tabs" role="tablist" aria-label="Project delivery sections">
            {TABS.map((tab) => (
              <button
                key={tab.key}
                type="button"
                role="tab"
                id={`delivery-tab-${tab.key}`}
                aria-selected={activeTab === tab.key}
                aria-controls={`delivery-panel-${tab.key}`}
                className={`swl-tab${activeTab === tab.key ? " active" : ""}`}
                onClick={() => update({ tab: tab.key })}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div role="tabpanel" id={`delivery-panel-${activeTab}`} aria-labelledby={`delivery-tab-${activeTab}`}>
            {activeTab === "overview" && (
              <OverviewTab projectId={project.id} canViewFinancials={canViewFinancials} refreshKey={refreshKey} />
            )}
            {activeTab === "phases" && <PhasesTab projectId={project.id} canEdit={canEdit} users={users} onChanged={bump} />}
            {activeTab === "milestones" && <MilestonesTab projectId={project.id} canEdit={canEdit} users={users} onChanged={bump} />}
            {activeTab === "tasks" && <TasksTab projectId={project.id} canEdit={canEdit} users={users} onChanged={bump} />}
            {activeTab === "changes" && (
              <ChangeRequestsTab projectId={project.id} currency={currency} canEdit={canEdit} onChanged={bump} />
            )}
            {activeTab === "expenses" && (
              <ExpensesTab
                projectId={project.id}
                currency={currency}
                canSubmit={canEdit}
                canDecide={canDecideExpenses}
                onChanged={bump}
              />
            )}
            {activeTab === "handover" && <HandoverTab projectId={project.id} canEdit={canEdit} onChanged={bump} />}
          </div>
        </>
      )}
    </div>
  );
}
