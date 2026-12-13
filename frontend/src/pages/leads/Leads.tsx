import { useState, useEffect, useCallback, useMemo } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import type { Lead, LeadConvertResponse } from "../../types/lead";
import { User } from "../../types/user";
import { getLeads, updateLead } from "../../services/leadService";
import { buildPublicLeadCaptureUrl } from "../../services/publicLeadCaptureService";
import { KanbanBoard, ViewModeToggle, type KanbanColumnConfig, type KanbanCardItem } from "../../components/common/KanbanBoard";
import { getUsers } from "../../services/userService";
import { getLeadLeaderboard } from "../../services/leadScoringService";
import { getIndustryConfig, normalizeIndustrySlug } from "../../config/industryConfig";
import { hasFeaturePermission } from "../../utils/modulePermissions";
import type { LeadScoreRow } from "../../types/leadScoring";
import { getLeadPermissions } from "../../utils/leadPermissions";
import LeadFormModal from "../../components/leads/LeadFormModal";
import LeadViewModal from "../../components/leads/LeadViewModal";
import LeadDeleteConfirm from "../../components/leads/LeadDeleteConfirm";
import LeadConvertModal from "../../components/leads/LeadConvertModal";
import LeadsDashboard from "../../components/leads/LeadsDashboard";
import { ImportExportActions } from "../../components/common/import-export/ImportExportActions";
import { Pagination } from "../../components/common/Pagination";
import { formatDateTime } from "../../utils/dateFormatter";
import { LEAD_STATUSES, canonicalLeadStatus, getLeadStatusLabel } from "../../utils/leadStatus";
import "../users/Users.css";
import "./Leads.css";
import "../insights/CrmInsights.css";
import "../../components/common/CrmActionButtons.css";

function getStatusClass(status: string): string {
  switch (status) {
    case "New": return "status-new";
    case "Contacted": return "status-contacted";
    case "Qualified": return "status-qualified";
    case "Converted": return "status-converted";
    case "Lost": return "status-lost";
    default: return "";
  }
}

function isValidReadableText(text?: string | null): boolean {
  if (!text || typeof text !== "string") return false;
  const trimmed = text.trim();
  if (!trimmed) return false;

  // Reject obvious placeholder/null/error tokens
  if (["null", "undefined", "--", "---", "none", "unknown", "—"].includes(trimmed.toLowerCase())) {
    return false;
  }

  // Reject corrupted text, mojibake, or unicode replacement characters
  if (/[\ufffd\u0000-\u0008\u000B\u000C\u000E-\u001F]/.test(trimmed)) {
    return false;
  }
  if (/[├óΓé¼ΓÇ¥â€™Â]/.test(trimmed)) {
    return false;
  }

  // Must contain at least one valid word/alphanumeric letter or digit
  if (!/[\p{L}\p{N}]/u.test(trimmed)) {
    return false;
  }

  return true;
}

export default function Leads() {
  /* ─── Permissions ─── */
  const permissions = useMemo(() => getLeadPermissions(), []);

  const { industry } = useParams();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const tenantStr = sessionStorage.getItem("tenant");
  let tenantIndustry = "real-estate";
  if (tenantStr) {
    try {
      const t = JSON.parse(tenantStr);
      if (t?.industry) tenantIndustry = t.industry.toLowerCase().replace(/\s+/g, '-');
    } catch (e) { }
  }
  const currentIndustry = industry || tenantIndustry;
  const isEdu = currentIndustry === "education-consulting";
  const industrySlug = normalizeIndustrySlug(currentIndustry);
  const isSoftware = industrySlug === "software-company";
  const showDashboard = isSoftware || industrySlug === "real-estate";
  // All industries open the full lead workspace (calls, meetings, notes, timeline).
  const hasWorkspace = true;

  /* ─── Lead scoring (read-only integration; the Leads API itself returns no score) ─── */
  const scoringEnabled =
    getIndustryConfig(currentIndustry).modules.includes("lead-scoring") &&
    hasFeaturePermission("lead.view");
  const [scores, setScores] = useState<Record<string, LeadScoreRow> | null>(null);

  /* ─── State ─── */
  const [leads, setLeads] = useState<Lead[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [search, setSearch] = useState(() => searchParams.get("search") || "");
  const [statusFilter, setStatusFilter] = useState(
    () => searchParams.get("status") || ""
  );

  useEffect(() => {
    const s = searchParams.get("search");
    if (s) setSearch(s);
  }, [searchParams]);

  const [sourceFilter, setSourceFilter] = useState("");
  const [assignedFilter, setAssignedFilter] = useState("");

  // Pagination
  const ITEMS_PER_PAGE = 10;
  const [currentPage, setCurrentPage] = useState(1);
  const [displayMode, setDisplayMode] = useState<"table" | "board">(() => {
    try {
      return localStorage.getItem("scuilone_view_leads") === "board" ? "board" : "table";
    } catch {
      return "table";
    }
  });
  const handleDisplayModeChange = (next: "table" | "board") => {
    setDisplayMode(next);
    try { localStorage.setItem("scuilone_view_leads", next); } catch {}
  };

  useEffect(() => {
    setCurrentPage(1);
  }, [search, statusFilter, sourceFilter, assignedFilter]);

  // Modals
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editLead, setEditLead] = useState<Lead | null>(null);
  const [viewLead, setViewLead] = useState<Lead | null>(null);
  const [deleteLead, setDeleteLead] = useState<Lead | null>(null);
  const [convertLeadTarget, setConvertLeadTarget] = useState<Lead | null>(null);
  // Toast
  const [notification, setNotification] = useState<{ message: string; type: "success" | "error" } | null>(null);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [leadsData, usersData] = await Promise.all([
        getLeads(),
        getUsers(),

      ]);

      console.log("All leads from API:", leadsData);
      setLeads(leadsData);
      setUsers(usersData);
    } catch (err: any) {
      console.error("Fetch leads error:", err);
      if (err?.response?.status === 401 || err?.status === 401) {
        setError("Your session has expired. Please log in again.");
      } else if (err?.response?.status >= 500 || err?.status >= 500) {
        setError("Something went wrong. Please try again.");
      } else {
        setError(
          err?.response?.data?.detail ||
          err?.response?.data?.message ||
          err?.message ||
          "Unable to load leads."
        );
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  // Scores come from the lead-scoring leaderboard (Hot/Warm/Cold leads, best first). Failures are
  // silent: the Score column simply stays hidden if the leaderboard is unavailable.
  useEffect(() => {
    if (!scoringEnabled) return;
    let active = true;
    (async () => {
      try {
        const map: Record<string, LeadScoreRow> = {};
        for (let skip = 0; skip < 500; skip += 100) {
          const chunk = await getLeadLeaderboard({ skip, limit: 100 });
          chunk.forEach((row) => {
            map[row.id] = row;
          });
          if (chunk.length < 100) break;
        }
        if (active) setScores(map);
      } catch {
        if (active) setScores(null);
      }
    })();
    return () => {
      active = false;
    };
  }, [scoringEnabled, leads.length]);


  const showToast = (message: string, type: "success" | "error" = "success") => {
    setNotification({ message, type });
    setTimeout(() => setNotification(null), 3500);
  };

  // The public enquiry form lives at /public/leads/<tenant>. The backend accepts the tenant UUID there,
  // and the signed-in session already holds it, so no tenant lookup is needed.
  const sessionTenantId =
    sessionStorage.getItem("tenant_id") || localStorage.getItem("tenant_id") || "";

  const handleCopyPublicLink = async () => {
    const url = buildPublicLeadCaptureUrl(sessionTenantId);
    try {
      await navigator.clipboard.writeText(url);
      showToast("Public lead form link copied");
    } catch {
      // Clipboard access can be denied (insecure context, permissions); show the link instead.
      window.prompt("Copy this public lead form link:", url);
    }
  };

  const getUserDisplay = (userId?: string | null): { name: string; role: string } => {
    if (!userId || typeof userId !== "string" || !userId.trim()) {
      return { name: "—", role: "" };
    }

    const cleanId = userId.trim().toLowerCase();
    const user = users.find((u) => u.id && u.id.trim().toLowerCase() === cleanId);

    if (!user || !isValidReadableText(user.full_name)) {
      return { name: "—", role: "" };
    }

    const cleanRole = isValidReadableText(user.role) ? (user.role ?? "").trim() : "";
    return { name: user.full_name.trim(), role: cleanRole };
  };

  const clearFilters = () => {
    setSearch("");
    setStatusFilter("");
    setSourceFilter("");
    setAssignedFilter("");
    setCurrentPage(1);
  };

  const hasActiveFilters = search || statusFilter || sourceFilter || assignedFilter;

  /* ─── Filtering (client-side) ─── */

  const filteredLeads = leads.filter((lead) => {
    // Text search
    if (search) {
      const q = search.toLowerCase();
      const matchesSearch =
        (lead.full_name || "").toLowerCase().includes(q) ||
        (lead.email || "").toLowerCase().includes(q) ||
        (lead.phone || "").toLowerCase().includes(q) ||
        (lead.source || "").toLowerCase().includes(q);
      if (!matchesSearch) return false;
    }
    // Status filter
    if (statusFilter && canonicalLeadStatus(lead.status) !== statusFilter) return false;
    // Source filter
    if (sourceFilter && lead.source !== sourceFilter) return false;
    // Assigned filter
    if (assignedFilter && lead.assigned_to !== assignedFilter) return false;

    return true;
  });

  const totalPages = Math.max(1, Math.ceil(filteredLeads.length / ITEMS_PER_PAGE));
  const safePage = Math.min(currentPage, totalPages);
  const paginatedLeads = useMemo(() => {
    const start = (safePage - 1) * ITEMS_PER_PAGE;
    return filteredLeads.slice(start, start + ITEMS_PER_PAGE);
  }, [filteredLeads, safePage]);

  // If the current page becomes invalid after filtering/deleting records, automatically move to the last valid page
  useEffect(() => {
    if (currentPage > totalPages) {
      setCurrentPage(totalPages);
    } else if (currentPage < 1) {
      setCurrentPage(1);
    }
  }, [currentPage, totalPages]);

  // Collect unique sources from data
  const uniqueSources = Array.from(new Set(leads.map((l) => l.source).filter(Boolean))) as string[];

  /* ─── Action Handlers ─── */

  const handleCreate = () => {
    setEditLead(null);
    setIsFormOpen(true);
  };

  const handleView = (lead: Lead) => {
    const leadId = String(lead.id || (lead as any).lead_id || (lead as any)._id || (lead as any).uuid || "");
    if (hasWorkspace && leadId) {
      navigate(`/${currentIndustry}/leads/${leadId}`);
    } else {
      setViewLead(lead);
    }
  };

  const handleEdit = (lead: Lead) => {
    setViewLead(null);
    setEditLead(lead);
    setIsFormOpen(true);
  };

  const handleDeleteClick = (lead: Lead) => {
    setDeleteLead(lead);
  };

  const handleConvertClick = (lead: Lead) => {
    setViewLead(null);
    setConvertLeadTarget(lead);
  };

  const handleConvertedSuccess = (result: LeadConvertResponse) => {
    setLeads((prev) =>
      prev.map((l) =>
        l.id === result.lead_id
          ? {
              ...l,
              status: result.lead_status || "Converted",
              account_id: result.account_id ?? l.account_id,
            }
          : l
      )
    );
    fetchData();
    showToast("Lead converted successfully");
  };

  const handleFormSuccess = (savedLead: Lead) => {
    setLeads((prev) => {
      const isExisting = prev.some((l) => l.id === savedLead.id);
      if (isExisting) {
        return prev.map((l) => (l.id === savedLead.id ? savedLead : l));
      } else {
        return [savedLead, ...prev];
      }
    });
    fetchData();
    showToast(editLead ? "Lead updated successfully" : "Lead created successfully");
  };

  const handleDeleteSuccess = () => {
    fetchData();
    showToast("Lead deleted successfully");
  };

  const handleMoveLeadStatus = async (leadId: string, newStatus: string) => {
    const targetLead = leads.find(
      (l) => String(l.id || (l as any).lead_id || (l as any)._id || (l as any).uuid || "") === leadId
    );
    if (newStatus === "Converted" && targetLead && canonicalLeadStatus(targetLead.status) !== "Converted") {
      setConvertLeadTarget(targetLead);
      return;
    }
    const prevLeads = leads;
    setLeads((cur) => cur.map((l) => (l.id === leadId ? { ...l, status: newStatus } : l)));
    try {
      await updateLead(leadId, { status: newStatus });
      showToast(`Lead moved to ${getLeadStatusLabel(newStatus)}`);
    } catch (err: any) {
      setLeads(prevLeads);
      showToast(err?.response?.data?.detail || "Failed to update lead status", "error");
    }
  };

  const leadKanbanColumns: KanbanColumnConfig[] = useMemo(() => {
    const colors: Record<string, string> = {
      New: "#3b82f6",
      Contacted: "#f59e0b",
      Qualified: "#10b981",
      Converted: "#16a34a",
      Lost: "#ef4444",
    };
    return LEAD_STATUSES.map((st) => ({
      key: st,
      label: getLeadStatusLabel(st),
      color: colors[st] || "#64748b",
    }));
  }, []);

  const leadKanbanItems: KanbanCardItem[] = useMemo(() => {
    return filteredLeads.map((lead) => {
      const leadId = String(lead.id || (lead as any).lead_id || (lead as any)._id || (lead as any).uuid || "");
      const scored = scores?.[leadId];
      const tone = (scored?.score_label || "").toLowerCase();
      const owner = getUserDisplay(lead.assigned_to);
      const canonStatus = canonicalLeadStatus(lead.status);
      return {
        id: leadId,
        columnKey: LEAD_STATUSES.includes(canonStatus) ? canonStatus : "New",
        title: lead.full_name,
        subtitle: [lead.source, lead.phone || lead.email].filter(Boolean).join(" · "),
        badgeText: scored ? `${scored.score_label} · ${scored.score}` : undefined,
        badgeTone: tone === "hot" ? "hot" : tone === "warm" ? "warm" : tone === "cold" ? "cold" : "default",
        dateText: formatDateTime(lead.created_at),
        ownerName: owner.name !== "—" ? owner.name : undefined,
      };
    });
  }, [filteredLeads, scores, users]);

  /* ─── Render ─── */

  return (
    <div className="leads-page">
      {/* Toast Notification */}
      {notification && (
        <div className={`notification-toast ${notification.type}`}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            {notification.type === "success" ? (
              <>
                <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path>
                <polyline points="22 4 12 14.01 9 11.01"></polyline>
              </>
            ) : (
              <>
                <circle cx="12" cy="12" r="10"></circle>
                <line x1="12" y1="8" x2="12" y2="12"></line>
                <line x1="12" y1="16" x2="12.01" y2="16"></line>
              </>
            )}
          </svg>
          {notification.message}
        </div>
      )}

      {/* Page Header */}
      <div className="page-header">
        <div>
          <h1>Leads</h1>
          <p className="text-muted">
            {isEdu
              ? "Manage and track your education consulting leads."
              : isSoftware
                ? "Manage and track your software sales leads."
                : "Manage and track your property leads."}
          </p>
        </div>
        <div className="header-actions">
          <ViewModeToggle mode={displayMode} onChange={handleDisplayModeChange} />
          {scoringEnabled && (
            <Link
              to={`/${currentIndustry}/lead-scoring`}
              className="btn-secondary"
              style={{ textDecoration: "none", display: "inline-flex", alignItems: "center" }}
            >
              Lead Scoring
            </Link>
          )}
          {permissions.canCreate && sessionTenantId && (
            <button
              type="button"
              className="btn-secondary"
              onClick={handleCopyPublicLink}
              title="Copy the link to your public enquiry form. Anyone with the link can submit a lead."
              id="copy-public-lead-link-btn"
            >
              Copy public form link
            </button>
          )}
          <ImportExportActions
            moduleId="leads"
            records={filteredLeads}
            fetchAllRecords={getLeads}
            onImportSuccess={fetchData}
            canImport={permissions.canCreate}
            canExport={permissions.canView}
          />
          {permissions.canCreate && (
            <button className="btn-primary" onClick={handleCreate} id="create-lead-btn">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <line x1="12" y1="5" x2="12" y2="19"></line>
                <line x1="5" y1="12" x2="19" y2="12"></line>
              </svg>
              Create Lead
            </button>
          )}
        </div>
      </div>

      {/* Summary cards: counted from every lead, not the filtered page.
          Hidden on a load error (the list below shows it with Retry). */}
      {showDashboard && !error && (
        <LeadsDashboard
          leads={leads}
          loading={loading && leads.length === 0}
          leadNoun={isSoftware ? "sales" : "property"}
        />
      )}

      {/* Filter Bar */}
      <div className="leads-filter-bar">
        <div className="leads-search-box">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="11" cy="11" r="8"></circle>
            <line x1="21" y1="21" x2="16.65" y2="16.65"></line>
          </svg>
          <input
            type="text"
            placeholder="Search leads by name, email, phone, source…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            id="leads-search-input"
          />
        </div>

        <select
          className="filter-select"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          id="leads-status-filter"
        >
          <option value="">All Statuses</option>
          {LEAD_STATUSES.map((s) => (
            <option key={s} value={s}>{getLeadStatusLabel(s)}</option>
          ))}
        </select>

        <select
          className="filter-select"
          value={sourceFilter}
          onChange={(e) => setSourceFilter(e.target.value)}
          id="leads-source-filter"
        >
          <option value="">All Sources</option>
          {uniqueSources.map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>


        <select
          className="filter-select"
          value={assignedFilter}
          onChange={(e) => setAssignedFilter(e.target.value)}
          id="leads-assigned-filter"
        >
          <option value="">All Users</option>
          {users.map((u) => (
            <option key={u.id} value={u.id}>{u.full_name}</option>
          ))}
        </select>

        {hasActiveFilters && (
          <button className="btn-clear-filters" onClick={clearFilters}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="14" height="14" style={{ marginRight: 4, verticalAlign: "middle" }}>
              <line x1="18" y1="6" x2="6" y2="18"></line>
              <line x1="6" y1="6" x2="18" y2="18"></line>
            </svg>
            Clear Filters
          </button>
        )}
      </div>

      {/* Results Count */}
      {!loading && !error && (
        <div className="leads-results-bar">
          <span className="leads-results-count">
            {filteredLeads.length} {filteredLeads.length === 1 ? "lead" : "leads"}
            {hasActiveFilters ? " found" : " total"}
          </span>
        </div>
      )}

      {/* Table */}
      <div className="leads-table-container">
        {loading ? (
          <div className="leads-loading">
            <div className="leads-loading-spinner" />
            Loading leads…
          </div>
        ) : error ? (
          <div className="error-state" style={{ padding: "60px 20px", textAlign: "center" }}>
            <div style={{
              width: 48, height: 48, borderRadius: "50%", background: "rgba(231,76,60,0.1)",
              display: "flex", alignItems: "center", justifyContent: "center", margin: "0 auto 16px"
            }}>
              <svg viewBox="0 0 24 24" fill="none" stroke="#e74c3c" strokeWidth="2" width="24" height="24">
                <circle cx="12" cy="12" r="10"></circle>
                <line x1="12" y1="8" x2="12" y2="12"></line>
                <line x1="12" y1="16" x2="12.01" y2="16"></line>
              </svg>
            </div>
            <p style={{ color: "#e74c3c", fontWeight: 500, marginBottom: 8 }}>{error}</p>
            <button className="btn-secondary" onClick={fetchData} style={{ marginTop: 8 }}>
              Retry
            </button>
          </div>
        ) : filteredLeads.length === 0 ? (
          <div className="leads-empty-state">
            <div className="leads-empty-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path>
                <circle cx="9" cy="7" r="4"></circle>
                <line x1="23" y1="11" x2="17" y2="11"></line>
              </svg>
            </div>
            <h3>{hasActiveFilters ? "No leads match your filters." : "No leads found"}</h3>
            <p>
              {hasActiveFilters
                ? "Try adjusting your search or filters."
                : isEdu
                  ? "Get started by creating your first student lead."
                  : "Get started by creating your first lead."}
            </p>
            {hasActiveFilters && (
              <button className="btn-clear-filters" onClick={clearFilters} style={{ marginTop: 8 }}>
                Clear Filters
              </button>
            )}
          </div>
        ) : displayMode === "board" ? (
          <KanbanBoard
            columns={leadKanbanColumns}
            items={leadKanbanItems}
            canMove={permissions.canEdit}
            onMoveCard={handleMoveLeadStatus}
            onCardClick={(leadId) => {
              const found = leads.find(
                (l) => String(l.id || (l as any).lead_id || (l as any)._id || (l as any).uuid || "") === leadId
              );
              if (found) handleView(found);
              else if (hasWorkspace) navigate(`/${currentIndustry}/leads/${leadId}`);
            }}
            emptyColumnText="Drop lead here"
          />
        ) : (
          <>
            <div className="leads-table-wrapper">
              <table className="leads-table">
                <thead>
                  <tr>
                    <th>Lead Name</th>
                    <th>Email</th>
                    <th>Phone</th>
                    <th>Source</th>
                    <th>Status</th>
                    <th>Assigned To</th>
                    {scores && <th>Score</th>}
                    <th>Created</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {paginatedLeads.map((lead) => {
                    const leadId = String(lead.id || (lead as any).lead_id || (lead as any)._id || (lead as any).uuid || "");
                    return (
                      <tr
                        key={leadId || lead.full_name}
                        className={hasWorkspace ? "lead-row-clickable" : undefined}
                        onClick={
                          hasWorkspace
                            ? () => {
                                // Dragging to copy an email or phone number must not navigate away.
                                if (!window.getSelection()?.toString()) handleView(lead);
                              }
                            : undefined
                        }
                      >
                        <td>
                          <div className="lead-name-cell">
                            <div className="lead-avatar">
                              {(lead.full_name || "?").charAt(0).toUpperCase()}
                            </div>
                            {hasWorkspace ? (
                              <Link
                                to={`/${currentIndustry}/leads/${lead.id}`}
                                className="lead-name-text lead-name-link"
                                onClick={(e) => e.stopPropagation()}
                              >
                                {lead.full_name}
                              </Link>
                            ) : (
                              <span className="lead-name-text">{lead.full_name}</span>
                            )}
                          </div>
                        </td>
                        <td className="text-dim">{lead.email || "---"}</td>
                        <td className="text-dim">{lead.phone || "---"}</td>
                        <td>
                          {lead.source ? (
                            <span className="lead-source-badge">{lead.source}</span>
                          ) : (
                            <span className="text-dim">---</span>
                          )}
                        </td>
                        <td>
                          <span className={`lead-status-badge ${getStatusClass(lead.status)}`}>
                            {getLeadStatusLabel(lead.status)}
                          </span>
                        </td>
                        <td>
                          {(() => {
                            const display = getUserDisplay(lead.assigned_to);
                            if (display.name === "—") {
                              return <span className="text-dim">—</span>;
                            }
                            return (
                              <div style={{ lineHeight: 1.3 }}>
                                <span style={{ fontWeight: 500 }}>{display.name}</span>
                                {display.role && (
                                  <>
                                    <br />
                                    <span className="text-dim" style={{ fontSize: "0.78rem" }}>
                                      {display.role}
                                    </span>
                                  </>
                                )}
                              </div>
                            );
                          })()}
                        </td>
                        {scores && (
                          <td>
                            {(() => {
                              const scored = scores[leadId];
                              if (!scored) {
                                return (
                                  <span
                                    className="text-dim"
                                    title="Not on the scoring leaderboard (dead or converted lead, or outside the top 500)"
                                  >
                                    —
                                  </span>
                                );
                              }
                              const tone = (scored.score_label || "").toLowerCase();
                              return (
                                <span className={`ins-badge ${tone}`} title={`Score ${scored.score}/100`}>
                                  {scored.score_label || "Scored"} · {scored.score}
                                </span>
                              );
                            })()}
                          </td>
                        )}
                        <td className="text-dim">{formatDateTime(lead.created_at)}</td>
                        <td className="actions-cell">
                          <div className="crm-inline-actions">
                            <button
                              type="button"
                              className="crm-action-btn view-btn"
                              title="View Lead"
                              aria-label="View Lead"
                              onClick={(e) => {
                                e.stopPropagation();
                                handleView(lead);
                              }}
                            >
                              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="16" height="16">
                                <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
                                <circle cx="12" cy="12" r="3"></circle>
                              </svg>
                            </button>
                            {permissions.canEdit && lead.status !== "Converted" && (
                              <button
                                type="button"
                                className="crm-action-btn convert-btn"
                                title="Convert Lead"
                                aria-label="Convert Lead"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  handleConvertClick(lead);
                                }}
                              >
                                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="16" height="16">
                                  <polyline points="17 1 21 5 17 9"></polyline>
                                  <path d="M3 11V9a4 4 0 0 1 4-4h14"></path>
                                  <polyline points="7 23 3 19 7 15"></polyline>
                                  <path d="M21 13v2a4 4 0 0 1-4 4H3"></path>
                                </svg>
                              </button>
                            )}
                            {permissions.canEdit && (
                              <button
                                type="button"
                                className="crm-action-btn edit-btn"
                                title="Edit Lead"
                                aria-label="Edit Lead"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  handleEdit(lead);
                                }}
                              >
                                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="16" height="16">
                                  <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path>
                                  <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"></path>
                                </svg>
                              </button>
                            )}
                            {permissions.canDelete && (
                              <button
                                type="button"
                                className="crm-action-btn delete-btn"
                                title="Delete Lead"
                                aria-label="Delete Lead"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  handleDeleteClick(lead);
                                }}
                              >
                                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="16" height="16">
                                  <polyline points="3 6 5 6 21 6"></polyline>
                                  <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
                                  <line x1="10" y1="11" x2="10" y2="17"></line>
                                  <line x1="14" y1="11" x2="14" y2="17"></line>
                                </svg>
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <Pagination
              currentPage={safePage}
              totalItems={filteredLeads.length}
              pageSize={ITEMS_PER_PAGE}
              onPageChange={setCurrentPage}
              entityName="leads"
            />
          </>
        )}
      </div>


      {/* Create / Edit Modal */}
      {isFormOpen && (
        <LeadFormModal
          lead={editLead}
          onClose={() => {
            setIsFormOpen(false);
            setEditLead(null);
          }}
          onSuccess={handleFormSuccess}
        />
      )}

      {/* View Modal */}
      {viewLead && (
        <LeadViewModal
          lead={viewLead}
          users={users}
          industrySlug={currentIndustry}
          onClose={() => setViewLead(null)}
          onEdit={() => handleEdit(viewLead)}
          onConvert={() => handleConvertClick(viewLead)}
        />
      )}

      {/* Convert Modal */}
      {convertLeadTarget && (
        <LeadConvertModal
          lead={convertLeadTarget}
          industrySlug={currentIndustry}
          onClose={() => setConvertLeadTarget(null)}
          onConverted={handleConvertedSuccess}
        />
      )}

      {/* Delete Confirmation */}
      {deleteLead && (
        <LeadDeleteConfirm
          leadId={deleteLead.id}
          leadName={deleteLead.full_name}
          onClose={() => setDeleteLead(null)}
          onSuccess={handleDeleteSuccess}
        />
      )}
    </div>
  );
}

