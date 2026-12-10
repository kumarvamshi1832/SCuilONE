import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  createAmc,
  createSlaPolicy,
  createSoftwareSupportTicket,
  createWarranty,
  escalateTicket,
  listAmcs,
  listSlaPolicies,
  listWarranties,
  pauseTicketSla,
  recordTicketFirstResponse,
  reopenTicket,
  renewAmc,
  resumeTicketSla,
} from "../../services/softwareLifecycleService";
import { getSoftwareProjects } from "../../services/softwareProjectService";
import { getSupportTickets } from "../../services/supportTicketService";
import { getLookupUsers as getUsers } from "../../services/softwareLookupCache";
import { extractBackendDetail } from "../../services/softwareRequestManager";
import { hasFeaturePermission } from "../../utils/modulePermissions";
import {
  AMC_FREQUENCIES,
  LIFECYCLE_PRIORITIES,
  SLA_SEVERITIES,
  SOFTWARE_TICKET_TYPES,
  type AmcFrequency,
  type LifecyclePriority,
  type SlaSeverity,
  type SoftwareAmc,
  type SoftwareTicketType,
} from "../../types/softwareLifecycle";
import type { SoftwareProject } from "../../types/softwareProject";
import type { SupportTicket } from "../../types/supportTicket";
import type { User } from "../../types/user";
import {
  Dialog,
  EmptyState,
  formatDate,
  formatDateTime,
  formatMinutes,
  formatMoney,
  LoadingRows,
  Notice,
  StatusBadge,
  blankToNull,
  useAction,
  useLoad,
} from "../../components/software-delivery/lifecycleShared";
import "./SoftwareModules.css";
import "./SoftwareLifecycle.css";

const TABS = [
  { key: "warranties", label: "Warranties" },
  { key: "amcs", label: "AMCs (Annual Maintenance Contracts)" },
  { key: "sla", label: "SLA Policies (Service Level Agreement)" },
  { key: "tickets", label: "Ticket SLA (Service Level Agreement)" },
] as const;
type TabKey = (typeof TABS)[number]["key"];
const isTabKey = (value: string | null): value is TabKey => TABS.some((tab) => tab.key === value);

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const today = () => new Date().toISOString().slice(0, 10);

/**
 * Software support: warranties, annual maintenance contracts (AMC), SLA policies and ticket SLA actions.
 *
 * Backend: /api/v1/software-support/*. Permissions (display gating only - every request is re-checked):
 *   warranties  software_project.view | software_project.update
 *   AMCs        software_contract.view | software_contract.create (create and renew)
 *   SLA         support_ticket.view | support_ticket.update (policies and ticket actions); creating an SLA ticket
 *               needs support_ticket.create
 */
export default function SoftwareSupportSla() {
  const [searchParams, setSearchParams] = useSearchParams();
  const tabParam = searchParams.get("tab");
  const activeTab: TabKey = isTabKey(tabParam) ? tabParam : "warranties";

  const can = {
    viewWarranties: hasFeaturePermission("software_project.view"),
    editWarranties: hasFeaturePermission("software_project.update"),
    viewAmcs: hasFeaturePermission("software_contract.view"),
    editAmcs: hasFeaturePermission("software_contract.create"),
    viewSla: hasFeaturePermission("support_ticket.view"),
    editSla: hasFeaturePermission("support_ticket.update"),
    createTickets: hasFeaturePermission("support_ticket.create"),
  };

  const projects = useLoad(async () => {
    const all: SoftwareProject[] = [];
    for (let offset = 0; offset < 1000; offset += 100) {
      const page = await getSoftwareProjects({ limit: 100, offset });
      all.push(...page);
      if (page.length < 100) break;
    }
    return all;
  }, [], can.viewWarranties || can.viewAmcs || can.createTickets);

  const [users, setUsers] = useState<User[]>([]);
  useEffect(() => {
    let cancelled = false;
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
  const projectName = useCallback(
    (id: string) => {
      const found = projectList.find((p) => p.id === id);
      return found ? `${found.project_number} — ${found.name}` : "Unknown project";
    },
    [projectList]
  );

  const visibleTabs = TABS.filter((tab) =>
    tab.key === "warranties" ? can.viewWarranties : tab.key === "amcs" ? can.viewAmcs : can.viewSla || can.createTickets
  );
  const current: TabKey = visibleTabs.some((t) => t.key === activeTab) ? activeTab : visibleTabs[0]?.key ?? "warranties";

  if (visibleTabs.length === 0) {
    return (
      <div className="sw-module-page">
        <div className="sw-forbidden-card" role="alert">
          <h3>Access restricted</h3>
          <p>Your role does not include access to software support.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="sw-module-page">
      <div className="sw-module-header">
        <div className="sw-module-title-box">
          <h1>Support &amp; SLA (Service Level Agreement)</h1>
          <p>Warranties, maintenance contracts, response/resolution targets and ticket SLA actions.</p>
        </div>
      </div>

      {projects.error && <Notice tone="warn">{projects.error}</Notice>}

      <div className="swl-tabs" role="tablist" aria-label="Support sections">
        {visibleTabs.map((tab) => (
          <button
            key={tab.key}
            type="button"
            role="tab"
            id={`support-tab-${tab.key}`}
            aria-selected={current === tab.key}
            aria-controls={`support-panel-${tab.key}`}
            className={`swl-tab${current === tab.key ? " active" : ""}`}
            onClick={() => setSearchParams({ tab: tab.key }, { replace: true })}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <div role="tabpanel" id={`support-panel-${current}`} aria-labelledby={`support-tab-${current}`}>
        {current === "warranties" && (
          <WarrantiesSection canEdit={can.editWarranties} projects={projectList} projectName={projectName} />
        )}
        {current === "amcs" && <AmcsSection canEdit={can.editAmcs} projects={projectList} projectName={projectName} />}
        {current === "sla" && <SlaPoliciesSection canEdit={can.editSla} canView={can.viewSla} />}
        {current === "tickets" && (
          <TicketSlaSection
            canCreate={can.createTickets}
            canAct={can.editSla}
            canViewPolicies={can.viewSla}
            projects={projectList}
            users={users}
          />
        )}
      </div>
    </div>
  );
}

/* ══════════════════════════════════════════════════════════════════ Warranties */

interface SectionProps {
  canEdit: boolean;
  projects: SoftwareProject[];
  projectName: (id: string) => string;
}

function WarrantiesSection({ canEdit, projects, projectName }: SectionProps) {
  const [projectFilter, setProjectFilter] = useState("");
  const warranties = useLoad(() => listWarranties({ project_id: projectFilter || undefined }), [projectFilter]);
  const [creating, setCreating] = useState<{ projectId: string; start: string; end: string; covered: string; excluded: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const action = useAction();
  const rows = warranties.data ?? [];

  const submit = () => {
    if (!creating) return;
    if (creating.end < creating.start) {
      action.setError("The warranty end date cannot be before the start date.");
      return;
    }
    void action.run(
      () =>
        createWarranty({
          project_id: creating.projectId,
          start_date: creating.start,
          end_date: creating.end,
          covered_services: blankToNull(creating.covered),
          excluded_services: blankToNull(creating.excluded),
        }),
      () => {
        setCreating(null);
        setNotice("Warranty created.");
        warranties.reload();
      }
    );
  };

  return (
    <section className="swl-panel" aria-labelledby="war-heading">
      <div className="swl-panel-head">
        <div>
          <h3 id="war-heading">Warranties</h3>
          <p>Post-delivery bug-fix coverage. Completing a project handover with warranty dates also creates one.</p>
        </div>
        {canEdit && (
          <button type="button" className="sw-btn-primary" onClick={() => { action.setError(null); setCreating({ projectId: "", start: today(), end: "", covered: "", excluded: "" }); }}>
            + Add Warranty
          </button>
        )}
      </div>

      <div className="swl-toolbar">
        <div>
          <label htmlFor="war-project">Project</label>
          <select id="war-project" className="sw-filter-select" value={projectFilter} onChange={(e) => setProjectFilter(e.target.value)}>
            <option value="">All projects</option>
            {projects.map((p) => <option key={p.id} value={p.id}>{p.project_number} — {p.name}</option>)}
          </select>
        </div>
      </div>

      {notice && <Notice>{notice}</Notice>}
      {warranties.error && <Notice tone="warn">{warranties.error}</Notice>}
      {warranties.loading ? (
        <LoadingRows />
      ) : rows.length === 0 && !warranties.error ? (
        <EmptyState title="No warranties found" />
      ) : (
        <div className="swl-table-scroll">
          <table className="sw-data-table">
            <thead><tr><th>Project</th><th>Period</th><th>Covered</th><th>Excluded</th><th>Status</th></tr></thead>
            <tbody>
              {rows.map((w) => (
                <tr key={w.id}>
                  <td>{projectName(w.project_id)}</td>
                  <td>{formatDate(w.start_date)} → {formatDate(w.end_date)}</td>
                  <td>{w.covered_services ?? "—"}</td>
                  <td>{w.excluded_services ?? "—"}</td>
                  <td><StatusBadge status={w.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {creating && (
        <Dialog title="Add Warranty" submitLabel="Create Warranty" onClose={() => setCreating(null)} onSubmit={submit} busy={action.busy} error={action.error} submitDisabled={!creating.projectId || !creating.start || !creating.end}>
          <div className="sw-form-group">
            <label htmlFor="wc-project">Project *</label>
            <select id="wc-project" className="sw-form-select" value={creating.projectId} onChange={(e) => setCreating({ ...creating, projectId: e.target.value })} required>
              <option value="">Select a project</option>
              {projects.map((p) => <option key={p.id} value={p.id}>{p.project_number} — {p.name}</option>)}
            </select>
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="wc-start">Start date *</label>
              <input id="wc-start" className="sw-form-input" type="date" value={creating.start} onChange={(e) => setCreating({ ...creating, start: e.target.value })} required />
            </div>
            <div className="sw-form-group">
              <label htmlFor="wc-end">End date *</label>
              <input id="wc-end" className="sw-form-input" type="date" min={creating.start || undefined} value={creating.end} onChange={(e) => setCreating({ ...creating, end: e.target.value })} required />
            </div>
          </div>
          <div className="sw-form-group">
            <label htmlFor="wc-cov">Covered services</label>
            <textarea id="wc-cov" className="sw-form-textarea" value={creating.covered} onChange={(e) => setCreating({ ...creating, covered: e.target.value })} />
          </div>
          <div className="sw-form-group">
            <label htmlFor="wc-exc">Excluded services</label>
            <textarea id="wc-exc" className="sw-form-textarea" value={creating.excluded} onChange={(e) => setCreating({ ...creating, excluded: e.target.value })} />
          </div>
        </Dialog>
      )}
    </section>
  );
}

/* ══════════════════════════════════════════════════════════════════ AMCs */

function AmcsSection({ canEdit, projects, projectName }: SectionProps) {
  const [projectFilter, setProjectFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const amcs = useLoad(() => listAmcs({ project_id: projectFilter || undefined, status: statusFilter || undefined }), [projectFilter, statusFilter]);
  const [creating, setCreating] = useState<{
    projectId: string; start: string; end: string; frequency: AmcFrequency; amount: string; covered: string; sendToCustomer: boolean;
  } | null>(null);
  const [renewing, setRenewing] = useState<{ amc: SoftwareAmc; start: string; end: string; amount: string; covered: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const action = useAction();
  const rows = amcs.data ?? [];

  const submitCreate = () => {
    if (!creating) return;
    const amount = Number(creating.amount);
    if (!Number.isFinite(amount) || amount < 0) {
      action.setError("The contract amount must be zero or more.");
      return;
    }
    if (creating.end < creating.start) {
      action.setError("The AMC end date cannot be before the start date.");
      return;
    }
    const currency = projects.find((p) => p.id === creating.projectId)?.currency || "INR";
    void action.run(
      () =>
        createAmc({
          project_id: creating.projectId,
          start_date: creating.start,
          end_date: creating.end,
          maintenance_frequency: creating.frequency,
          contract_amount: amount,
          currency,
          covered_services: blankToNull(creating.covered),
          send_to_customer: creating.sendToCustomer,
        }),
      () => {
        setCreating(null);
        setNotice(creating.sendToCustomer ? "AMC created and sent to the customer for acceptance." : "AMC created.");
        amcs.reload();
      }
    );
  };

  const submitRenew = () => {
    if (!renewing) return;
    const amount = Number(renewing.amount);
    if (!Number.isFinite(amount) || amount < 0) {
      action.setError("The contract amount must be zero or more.");
      return;
    }
    if (renewing.end < renewing.start) {
      action.setError("The new end date cannot be before the new start date.");
      return;
    }
    void action.run(
      () =>
        renewAmc(renewing.amc.id, {
          new_start_date: renewing.start,
          new_end_date: renewing.end,
          contract_amount: amount,
          covered_services: blankToNull(renewing.covered),
        }),
      (result) => {
        setRenewing(null);
        setNotice(`Renewal ${result.amc_number} created.`);
        amcs.reload();
      }
    );
  };

  return (
    <section className="swl-panel" aria-labelledby="amc-heading">
      <div className="swl-panel-head">
        <div>
          <h3 id="amc-heading">Annual Maintenance Contracts</h3>
          <p>Paid maintenance after the warranty. Renewing creates a new linked AMC.</p>
        </div>
        {canEdit && (
          <button type="button" className="sw-btn-primary" onClick={() => { action.setError(null); setCreating({ projectId: "", start: today(), end: "", frequency: "Quarterly", amount: "", covered: "", sendToCustomer: true }); }}>
            + Add AMC
          </button>
        )}
      </div>

      <div className="swl-toolbar">
        <div>
          <label htmlFor="amc-project">Project</label>
          <select id="amc-project" className="sw-filter-select" value={projectFilter} onChange={(e) => setProjectFilter(e.target.value)}>
            <option value="">All projects</option>
            {projects.map((p) => <option key={p.id} value={p.id}>{p.project_number} — {p.name}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="amc-status">Status</label>
          <input id="amc-status" className="sw-form-input" style={{ width: 180 }} placeholder="e.g. Active" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} />
        </div>
      </div>

      {notice && <Notice>{notice}</Notice>}
      {amcs.error && <Notice tone="warn">{amcs.error}</Notice>}
      {amcs.loading ? (
        <LoadingRows />
      ) : rows.length === 0 && !amcs.error ? (
        <EmptyState title="No AMCs found" />
      ) : (
        <div className="swl-table-scroll">
          <table className="sw-data-table">
            <thead><tr><th>AMC</th><th>Project</th><th>Period</th><th>Frequency</th><th style={{ textAlign: "right" }}>Amount</th><th>Status</th>{canEdit && <th aria-label="Actions" />}</tr></thead>
            <tbody>
              {rows.map((amc) => (
                <tr key={amc.id}>
                  <td><strong>{amc.amc_number}</strong>{amc.parent_amc_id ? <div className="swl-muted">Renewal</div> : null}</td>
                  <td>{projectName(amc.project_id)}</td>
                  <td>{formatDate(amc.start_date)} → {formatDate(amc.end_date)}</td>
                  <td>{amc.maintenance_frequency}</td>
                  <td style={{ textAlign: "right" }}>{formatMoney(amc.contract_amount, amc.currency)}</td>
                  <td><StatusBadge status={amc.status} /></td>
                  {canEdit && (
                    <td>
                      <div className="swl-actions-cell">
                        <button
                          type="button"
                          className="sw-btn-secondary swl-btn-small"
                          onClick={() => {
                            action.setError(null);
                            setRenewing({ amc, start: amc.end_date, end: "", amount: String(amc.contract_amount), covered: "" });
                          }}
                        >
                          Renew
                        </button>
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {creating && (
        <Dialog title="Add AMC" submitLabel="Create AMC" wide onClose={() => setCreating(null)} onSubmit={submitCreate} busy={action.busy} error={action.error} submitDisabled={!creating.projectId || !creating.start || !creating.end || creating.amount === ""}>
          <div className="sw-form-group">
            <label htmlFor="ac-project">Project *</label>
            <select id="ac-project" className="sw-form-select" value={creating.projectId} onChange={(e) => setCreating({ ...creating, projectId: e.target.value })} required>
              <option value="">Select a project</option>
              {projects.map((p) => <option key={p.id} value={p.id}>{p.project_number} — {p.name}</option>)}
            </select>
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="ac-start">Start date *</label>
              <input id="ac-start" className="sw-form-input" type="date" value={creating.start} onChange={(e) => setCreating({ ...creating, start: e.target.value })} required />
            </div>
            <div className="sw-form-group">
              <label htmlFor="ac-end">End date *</label>
              <input id="ac-end" className="sw-form-input" type="date" min={creating.start || undefined} value={creating.end} onChange={(e) => setCreating({ ...creating, end: e.target.value })} required />
            </div>
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="ac-freq">Maintenance frequency</label>
              <select id="ac-freq" className="sw-form-select" value={creating.frequency} onChange={(e) => setCreating({ ...creating, frequency: e.target.value as AmcFrequency })}>
                {AMC_FREQUENCIES.map((f) => <option key={f} value={f}>{f}</option>)}
              </select>
            </div>
            <div className="sw-form-group">
              <label htmlFor="ac-amount">Contract amount *</label>
              <input id="ac-amount" className="sw-form-input" type="number" min={0} step="0.01" value={creating.amount} onChange={(e) => setCreating({ ...creating, amount: e.target.value })} required />
            </div>
          </div>
          <div className="sw-form-group">
            <label htmlFor="ac-cov">Covered services</label>
            <textarea id="ac-cov" className="sw-form-textarea" value={creating.covered} onChange={(e) => setCreating({ ...creating, covered: e.target.value })} />
          </div>
          <label className="swl-checkbox"><input type="checkbox" checked={creating.sendToCustomer} onChange={(e) => setCreating({ ...creating, sendToCustomer: e.target.checked })} /> Send to the customer for acceptance</label>
        </Dialog>
      )}

      {renewing && (
        <Dialog title={`Renew ${renewing.amc.amc_number}`} submitLabel="Create Renewal" onClose={() => setRenewing(null)} onSubmit={submitRenew} busy={action.busy} error={action.error} submitDisabled={!renewing.start || !renewing.end || renewing.amount === ""}>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="rn-start">New start date *</label>
              <input id="rn-start" className="sw-form-input" type="date" value={renewing.start} onChange={(e) => setRenewing({ ...renewing, start: e.target.value })} required />
            </div>
            <div className="sw-form-group">
              <label htmlFor="rn-end">New end date *</label>
              <input id="rn-end" className="sw-form-input" type="date" min={renewing.start || undefined} value={renewing.end} onChange={(e) => setRenewing({ ...renewing, end: e.target.value })} required />
            </div>
          </div>
          <div className="sw-form-group">
            <label htmlFor="rn-amount">Contract amount ({renewing.amc.currency}) *</label>
            <input id="rn-amount" className="sw-form-input" type="number" min={0} step="0.01" value={renewing.amount} onChange={(e) => setRenewing({ ...renewing, amount: e.target.value })} required />
          </div>
          <div className="sw-form-group">
            <label htmlFor="rn-cov">Covered services</label>
            <textarea id="rn-cov" className="sw-form-textarea" value={renewing.covered} onChange={(e) => setRenewing({ ...renewing, covered: e.target.value })} />
          </div>
        </Dialog>
      )}
    </section>
  );
}

/* ══════════════════════════════════════════════════════════════════ SLA policies */

function SlaPoliciesSection({ canEdit, canView }: { canEdit: boolean; canView: boolean }) {
  const policies = useLoad(() => listSlaPolicies(), [], canView);
  const [creating, setCreating] = useState<{
    name: string; priority: LifecyclePriority; severity: SlaSeverity; firstResponse: string; resolution: string;
    hoursStart: string; hoursEnd: string; days: number[];
  } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const action = useAction();
  const rows = policies.data ?? [];

  const submit = () => {
    if (!creating) return;
    const first = Number(creating.firstResponse);
    const resolution = Number(creating.resolution);
    const start = Number(creating.hoursStart);
    const end = Number(creating.hoursEnd);
    if (![first, resolution].every((n) => Number.isInteger(n) && n > 0)) {
      action.setError("First-response and resolution targets must be whole minutes greater than zero.");
      return;
    }
    if (resolution < first) {
      action.setError("The resolution target should not be shorter than the first-response target.");
      return;
    }
    if (!Number.isInteger(start) || !Number.isInteger(end) || start < 0 || start > 23 || end < 1 || end > 24 || end <= start) {
      action.setError("Business hours must be whole hours: start 0–23, end 1–24, and the end after the start.");
      return;
    }
    if (creating.days.length === 0) {
      action.setError("Select at least one business day.");
      return;
    }
    void action.run(
      () =>
        createSlaPolicy({
          name: creating.name.trim(),
          priority: creating.priority,
          severity: creating.severity,
          first_response_minutes: first,
          resolution_minutes: resolution,
          business_hours_start: start,
          business_hours_end: end,
          business_days: [...creating.days].sort((a, b) => a - b),
        }),
      () => {
        setCreating(null);
        setNotice("SLA policy created.");
        policies.reload();
      }
    );
  };

  return (
    <section className="swl-panel" aria-labelledby="sla-heading">
      <div className="swl-panel-head">
        <div>
          <h3 id="sla-heading">SLA Policies</h3>
          <p>Response and resolution targets applied to new software tickets by priority and severity.</p>
        </div>
        {canEdit && (
          <button type="button" className="sw-btn-primary" onClick={() => { action.setError(null); setCreating({ name: "", priority: "High", severity: "S2", firstResponse: "60", resolution: "480", hoursStart: "9", hoursEnd: "18", days: [0, 1, 2, 3, 4] }); }}>
            + Add Policy
          </button>
        )}
      </div>

      {!canView && <Notice>Your role cannot view SLA policies.</Notice>}
      {notice && <Notice>{notice}</Notice>}
      {policies.error && <Notice tone="warn">{policies.error}</Notice>}
      {canView && (policies.loading ? (
        <LoadingRows />
      ) : rows.length === 0 && !policies.error ? (
        <EmptyState title="No SLA policies defined">Tickets created without a matching policy get no SLA deadlines.</EmptyState>
      ) : (
        <div className="swl-table-scroll">
          <table className="sw-data-table">
            <thead><tr><th>Policy</th><th>Priority</th><th>Severity</th><th>First response</th><th>Resolution</th><th>Business hours</th><th>Status</th></tr></thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.id}>
                  <td><strong>{p.name}</strong></td>
                  <td>{p.priority}</td>
                  <td>{p.severity}</td>
                  <td>{formatMinutes(p.first_response_minutes)}</td>
                  <td>{formatMinutes(p.resolution_minutes)}</td>
                  <td>{p.business_hours_start}:00–{p.business_hours_end}:00 · {p.business_days.map((d) => WEEKDAYS[d] ?? d).join(", ")}</td>
                  <td><StatusBadge status={p.is_active ? "Active" : "Expired"} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}

      {creating && (
        <Dialog title="Add SLA Policy" submitLabel="Create Policy" wide onClose={() => setCreating(null)} onSubmit={submit} busy={action.busy} error={action.error} submitDisabled={creating.name.trim().length < 2}>
          <div className="sw-form-group">
            <label htmlFor="sp-name">Name *</label>
            <input id="sp-name" className="sw-form-input" maxLength={120} value={creating.name} onChange={(e) => setCreating({ ...creating, name: e.target.value })} required />
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="sp-priority">Priority</label>
              <select id="sp-priority" className="sw-form-select" value={creating.priority} onChange={(e) => setCreating({ ...creating, priority: e.target.value as LifecyclePriority })}>
                {LIFECYCLE_PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
              </select>
            </div>
            <div className="sw-form-group">
              <label htmlFor="sp-severity">Severity</label>
              <select id="sp-severity" className="sw-form-select" value={creating.severity} onChange={(e) => setCreating({ ...creating, severity: e.target.value as SlaSeverity })}>
                {SLA_SEVERITIES.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="sp-first">First response (minutes) *</label>
              <input id="sp-first" className="sw-form-input" type="number" min={1} step={1} value={creating.firstResponse} onChange={(e) => setCreating({ ...creating, firstResponse: e.target.value })} required />
            </div>
            <div className="sw-form-group">
              <label htmlFor="sp-res">Resolution (minutes) *</label>
              <input id="sp-res" className="sw-form-input" type="number" min={1} step={1} value={creating.resolution} onChange={(e) => setCreating({ ...creating, resolution: e.target.value })} required />
            </div>
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="sp-hs">Business hours start (0–23)</label>
              <input id="sp-hs" className="sw-form-input" type="number" min={0} max={23} value={creating.hoursStart} onChange={(e) => setCreating({ ...creating, hoursStart: e.target.value })} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="sp-he">Business hours end (1–24)</label>
              <input id="sp-he" className="sw-form-input" type="number" min={1} max={24} value={creating.hoursEnd} onChange={(e) => setCreating({ ...creating, hoursEnd: e.target.value })} />
            </div>
          </div>
          <fieldset style={{ border: 0, padding: 0, margin: 0 }}>
            <legend className="swl-muted" style={{ marginBottom: 6 }}>Business days</legend>
            <div style={{ display: "flex", gap: 14, flexWrap: "wrap" }}>
              {WEEKDAYS.map((label, index) => (
                <label key={label} className="swl-checkbox">
                  <input
                    type="checkbox"
                    checked={creating.days.includes(index)}
                    onChange={(e) =>
                      setCreating({ ...creating, days: e.target.checked ? [...creating.days, index] : creating.days.filter((d) => d !== index) })
                    }
                  />
                  {label}
                </label>
              ))}
            </div>
          </fieldset>
        </Dialog>
      )}
    </section>
  );
}

/* ══════════════════════════════════════════════════════════════════ Ticket SLA */

interface TicketSectionProps {
  canCreate: boolean;
  canAct: boolean;
  canViewPolicies: boolean;
  projects: SoftwareProject[];
  users: User[];
}

type TicketAction = "first-response" | "pause" | "resume" | "escalate" | "reopen";

function TicketSlaSection({ canCreate, canAct, projects, users }: TicketSectionProps) {
  const [search, setSearch] = useState("");
  const tickets = useLoad(
    async () => (await getSupportTickets({ limit: 100, search: search.trim() || undefined })).items,
    [search],
    canAct
  );
  const [selectedId, setSelectedId] = useState("");
  const [escalateTo, setEscalateTo] = useState("");
  const [confirm, setConfirm] = useState<TicketAction | null>(null);
  const [result, setResult] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [creating, setCreating] = useState<{
    subject: string; description: string; type: SoftwareTicketType; priority: LifecyclePriority; severity: SlaSeverity; projectId: string;
  } | null>(null);
  const createAction = useAction();

  const rows: SupportTicket[] = tickets.data ?? [];
  const selected = useMemo(() => rows.find((t) => t.id === selectedId) ?? null, [rows, selectedId]);

  const runTicketAction = async (kind: TicketAction) => {
    if (!selected || busy) return;
    setBusy(true);
    setActionError(null);
    setResult(null);
    try {
      if (kind === "first-response") {
        const r = await recordTicketFirstResponse(selected.id);
        setResult(
          r.already_recorded
            ? "A first response was already recorded for this ticket."
            : r.first_response_breached
            ? "First response recorded — the response target had already been breached."
            : "First response recorded within the SLA."
        );
      } else if (kind === "pause") {
        await pauseTicketSla(selected.id);
        setResult("SLA clock paused (for example while waiting on the customer).");
      } else if (kind === "resume") {
        await resumeTicketSla(selected.id);
        setResult("SLA clock resumed; deadlines were extended by the paused time.");
      } else if (kind === "escalate") {
        const r = await escalateTicket(selected.id, escalateTo || undefined);
        setResult(
          r.escalated_to_user_id
            ? `Ticket escalated to ${users.find((u) => u.id === r.escalated_to_user_id)?.full_name ?? "the selected user"} and marked SLA-breached.`
            : "Ticket escalated (no escalation owner is configured) and marked SLA-breached."
        );
      } else {
        const r = await reopenTicket(selected.id);
        setResult(`Ticket reopened (reopened ${r.reopen_count} time${r.reopen_count === 1 ? "" : "s"}).`);
        tickets.reload();
      }
      setConfirm(null);
    } catch (err) {
      setActionError(extractBackendDetail(err));
    } finally {
      setBusy(false);
    }
  };

  const submitCreate = () => {
    if (!creating) return;
    void createAction.run(
      () =>
        createSoftwareSupportTicket({
          subject: creating.subject.trim(),
          description: creating.description.trim(),
          ticket_type: creating.type,
          priority: creating.priority,
          severity: creating.severity,
          software_project_id: blankToNull(creating.projectId),
        }),
      (created) => {
        setCreating(null);
        setResult(
          created.sla_policy_id
            ? `Ticket ${created.ticket_number} created. First response due ${formatDateTime(created.first_response_due_at)}; resolution due ${formatDateTime(created.resolution_due_at)}.`
            : `Ticket ${created.ticket_number} created. No SLA policy matched its priority and severity, so it has no SLA deadlines.`
        );
        tickets.reload();
      }
    );
  };

  return (
    <section className="swl-panel" aria-labelledby="tsla-heading">
      <div className="swl-panel-head">
        <div>
          <h3 id="tsla-heading">Ticket SLA Actions</h3>
          <p>Create a software support ticket with SLA deadlines, or act on the SLA of an existing ticket.</p>
        </div>
        {canCreate && (
          <button type="button" className="sw-btn-primary" onClick={() => { createAction.setError(null); setCreating({ subject: "", description: "", type: "Technical Issue", priority: "Medium", severity: "S3", projectId: "" }); }}>
            + New SLA Ticket
          </button>
        )}
      </div>

      <Notice>
        The server does not return SLA deadlines or breach flags when listing tickets, so they cannot be shown here.
        Deadlines are shown once, when a ticket is created below.
      </Notice>
      {result && <Notice>{result}</Notice>}

      {!canAct ? (
        <Notice>Acting on ticket SLAs is limited to roles that can update support tickets.</Notice>
      ) : (
        <>
          <div className="swl-toolbar">
            <div className="swl-grow">
              <label htmlFor="ts-search">Find a ticket</label>
              <input id="ts-search" className="sw-form-input" placeholder="Search by subject or number" value={search} onChange={(e) => { setSearch(e.target.value); setSelectedId(""); }} />
            </div>
            <div className="swl-grow">
              <label htmlFor="ts-ticket">Ticket</label>
              <select id="ts-ticket" className="sw-filter-select" style={{ width: "100%" }} value={selectedId} onChange={(e) => { setSelectedId(e.target.value); setConfirm(null); setResult(null); setActionError(null); }}>
                <option value="">{tickets.loading ? "Loading tickets…" : "Select a ticket"}</option>
                {rows.map((t) => <option key={t.id} value={t.id}>{t.ticket_number} — {t.subject} ({t.status})</option>)}
              </select>
            </div>
          </div>
          {tickets.error && <Notice tone="warn">{tickets.error}</Notice>}
          {actionError && <Notice tone="warn">{actionError}</Notice>}

          {selected ? (
            <div className="swl-panel" style={{ marginBottom: 0 }}>
              <div className="swl-panel-head">
                <div>
                  <h3>{selected.ticket_number}</h3>
                  <p>{selected.subject}</p>
                </div>
                <StatusBadge status={selected.status} />
              </div>
              <div className="swl-toolbar" style={{ marginBottom: 0 }}>
                <button type="button" className="sw-btn-secondary" disabled={busy} onClick={() => void runTicketAction("first-response")}>Record first response</button>
                <button type="button" className="sw-btn-secondary" disabled={busy} onClick={() => void runTicketAction("pause")}>Pause SLA</button>
                <button type="button" className="sw-btn-secondary" disabled={busy} onClick={() => void runTicketAction("resume")}>Resume SLA</button>
                <button type="button" className="sw-btn-secondary" disabled={busy} onClick={() => setConfirm("escalate")}>Escalate…</button>
                <button type="button" className="sw-btn-secondary" disabled={busy} onClick={() => setConfirm("reopen")}>Reopen…</button>
              </div>

              {confirm === "escalate" && (
                <div style={{ marginTop: 14 }}>
                  <Notice tone="warn">Escalating marks this ticket’s SLA as breached.</Notice>
                  <div className="swl-toolbar" style={{ marginBottom: 0 }}>
                    <div className="swl-grow">
                      <label htmlFor="ts-esc">Escalate to</label>
                      <select id="ts-esc" className="sw-filter-select" style={{ width: "100%" }} value={escalateTo} onChange={(e) => setEscalateTo(e.target.value)}>
                        <option value="">Policy escalation owner (if configured)</option>
                        {users.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
                      </select>
                    </div>
                    <button type="button" className="sw-btn-primary" disabled={busy} onClick={() => void runTicketAction("escalate")}>Confirm escalation</button>
                    <button type="button" className="sw-btn-secondary" disabled={busy} onClick={() => setConfirm(null)}>Cancel</button>
                  </div>
                </div>
              )}
              {confirm === "reopen" && (
                <div className="swl-toolbar" style={{ marginTop: 14, marginBottom: 0 }}>
                  <span className="swl-muted">Reopening sets the ticket back to Open and clears its resolved/closed dates.</span>
                  <button type="button" className="sw-btn-primary" disabled={busy} onClick={() => void runTicketAction("reopen")}>Confirm reopen</button>
                  <button type="button" className="sw-btn-secondary" disabled={busy} onClick={() => setConfirm(null)}>Cancel</button>
                </div>
              )}
            </div>
          ) : (
            !tickets.loading && <EmptyState title={rows.length ? "Select a ticket to act on its SLA" : "No tickets found"} />
          )}
        </>
      )}

      {creating && (
        <Dialog title="New SLA Support Ticket" submitLabel="Create Ticket" wide onClose={() => setCreating(null)} onSubmit={submitCreate} busy={createAction.busy} error={createAction.error} submitDisabled={creating.subject.trim().length < 3 || creating.description.trim().length < 5}>
          <div className="sw-form-group">
            <label htmlFor="nt-subject">Subject *</label>
            <input id="nt-subject" className="sw-form-input" maxLength={255} value={creating.subject} onChange={(e) => setCreating({ ...creating, subject: e.target.value })} required />
          </div>
          <div className="sw-form-group">
            <label htmlFor="nt-desc">Description *</label>
            <textarea id="nt-desc" className="sw-form-textarea" value={creating.description} onChange={(e) => setCreating({ ...creating, description: e.target.value })} required />
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="nt-type">Type</label>
              <select id="nt-type" className="sw-form-select" value={creating.type} onChange={(e) => setCreating({ ...creating, type: e.target.value as SoftwareTicketType })}>
                {SOFTWARE_TICKET_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </div>
            <div className="sw-form-group">
              <label htmlFor="nt-project">Project</label>
              <select id="nt-project" className="sw-form-select" value={creating.projectId} onChange={(e) => setCreating({ ...creating, projectId: e.target.value })}>
                <option value="">No project</option>
                {projects.map((p) => <option key={p.id} value={p.id}>{p.project_number} — {p.name}</option>)}
              </select>
            </div>
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="nt-priority">Priority</label>
              <select id="nt-priority" className="sw-form-select" value={creating.priority} onChange={(e) => setCreating({ ...creating, priority: e.target.value as LifecyclePriority })}>
                {LIFECYCLE_PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
              </select>
            </div>
            <div className="sw-form-group">
              <label htmlFor="nt-severity">Severity</label>
              <select id="nt-severity" className="sw-form-select" value={creating.severity} onChange={(e) => setCreating({ ...creating, severity: e.target.value as SlaSeverity })}>
                {SLA_SEVERITIES.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
          </div>
        </Dialog>
      )}
    </section>
  );
}
