import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  createAgencyLead,
  deleteAgencyLead,
  listAgencyLeads,
  updateAgencyLead,
} from "../../services/agencyWorkflowService";
import type {
  AgencyLead,
  AgencyLeadCreateRequest,
  AgencyLeadUpdateRequest,
} from "../../types/agencyWorkflow";
import {
  LEAD_STATUS_OPTIONS,
  deriveClientRoleLabel,
  extractApiError,
  formatRequirementDate,
  getRequirementTypeLabel,
} from "../../utils/agencyWorkflowUtils";
import {
  AlertCircleIcon,
  CheckCircleIcon,
  EditIcon,
  EyeIcon,
  FileTextIcon,
  PlusIcon,
  RefreshIcon,
  SearchIcon,
  TrashIcon,
  UserIcon,
  XIcon,
} from "../../components/common/SupportPortalIcons";
import PageHeader from "../../components/common/PageHeader";

interface LeadFormState {
  full_name: string;
  email: string;
  phone: string;
  client_type: "Buyer" | "Tenant";
  status: string;
  source: string;
  notes: string;
  customer_consent_given: boolean;
}

const INITIAL_LEAD_FORM: LeadFormState = {
  full_name: "",
  email: "",
  phone: "",
  client_type: "Buyer",
  status: "New",
  source: "Direct",
  notes: "",
  customer_consent_given: true,
};

const SOURCE_OPTIONS = [
  "Direct",
  "Referral",
  "Property Portal",
  "Walk-in",
  "Social Media",
  "Partner Network",
];

function mapLeadBadgeClass(status?: string | null): string {
  const s = (status || "").trim().toLowerCase();
  if (s === "qualified" || s === "converted" || s === "active") return "active";
  if (s === "closed" || s === "closed lost" || s === "rejected") return "rejected";
  return "pending";
}

/** Display-only: initials for the client avatar, taken from the lead's real name. */
function clientInitials(name?: string | null): string {
  const parts = (name || "").trim().split(/\s+/).filter(Boolean);
  const first = parts[0] ?? "";
  const last = parts[parts.length - 1] ?? "";
  if (!first) return "?";
  if (parts.length === 1) return first.slice(0, 2).toUpperCase();
  return (first.charAt(0) + last.charAt(0)).toUpperCase();
}

export default function AgencyLeads() {
  const navigate = useNavigate();

  const [leads, setLeads] = useState<AgencyLead[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const [searchTerm, setSearchTerm] = useState("");
  const [typeFilter, setTypeFilter] = useState<"all" | "Buyer" | "Tenant">("all");
  const [statusFilter, setStatusFilter] = useState<string>("all");

  // Add / Edit modal
  const [leadModalOpen, setLeadModalOpen] = useState(false);
  const [editingLead, setEditingLead] = useState<AgencyLead | null>(null);
  const [leadForm, setLeadForm] = useState<LeadFormState>(INITIAL_LEAD_FORM);
  const [formError, setFormError] = useState<string | null>(null);
  const [submittingLead, setSubmittingLead] = useState(false);

  // Details & Delete modals
  const [viewingLead, setViewingLead] = useState<AgencyLead | null>(null);
  const [deletingLead, setDeletingLead] = useState<AgencyLead | null>(null);
  const [deletingSubmitting, setDeletingSubmitting] = useState(false);

  const loadLeads = useCallback(async (isRefresh = false) => {
    try {
      if (isRefresh) setRefreshing(true);
      else setLoading(true);
      setError(null);
      const res = await listAgencyLeads();
      setLeads(res.items || []);
    } catch (err) {
      setError(extractApiError(err, "Failed to load client leads."));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void loadLeads(false);
  }, [loadLeads]);

  const metrics = useMemo(() => {
    let buyerCount = 0;
    let tenantCount = 0;
    let consentCount = 0;
    for (const lead of leads) {
      const role = deriveClientRoleLabel(lead);
      if (role.includes("Buyer")) buyerCount += 1;
      if (role.includes("Tenant")) tenantCount += 1;
      if (lead.customer_consent_given) consentCount += 1;
    }
    return {
      total: leads.length,
      buyers: buyerCount,
      tenants: tenantCount,
      consented: consentCount,
    };
  }, [leads]);

  const filteredLeads = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    return leads.filter((lead) => {
      const role = deriveClientRoleLabel(lead);
      if (typeFilter !== "all" && !role.includes(typeFilter)) return false;
      if (statusFilter !== "all" && (lead.status || "New").toLowerCase() !== statusFilter.toLowerCase()) {
        return false;
      }
      if (!q) return true;
      const haystack = [
        lead.full_name,
        lead.email,
        lead.phone,
        lead.source,
        lead.status,
        lead.notes,
        role,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [leads, searchTerm, typeFilter, statusFilter]);

  const openAddModal = () => {
    setEditingLead(null);
    setLeadForm(INITIAL_LEAD_FORM);
    setFormError(null);
    setLeadModalOpen(true);
  };

  const openEditModal = (lead: AgencyLead) => {
    const role = deriveClientRoleLabel(lead);
    const cleanedSource =
      (lead.source || "Direct").replace(/\s*\((Buyer|Tenant)\)\s*$/i, "").trim() || "Direct";
    setEditingLead(lead);
    setLeadForm({
      full_name: lead.full_name || "",
      email: lead.email || "",
      phone: lead.phone || "",
      client_type: role === "Tenant" ? "Tenant" : "Buyer",
      status: lead.status || "New",
      source: cleanedSource,
      notes: lead.notes || "",
      customer_consent_given: Boolean(lead.customer_consent_given),
    });
    setFormError(null);
    setLeadModalOpen(true);
  };

  const handleSaveLead = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);

    const fullName = leadForm.full_name.trim();
    const email = leadForm.email.trim();
    const phone = leadForm.phone.trim();

    if (!fullName) {
      setFormError("Client full name is required.");
      return;
    }
    if (!email && !phone) {
      setFormError("Provide at least an email address or phone number.");
      return;
    }
    if (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      setFormError("Please enter a valid email address.");
      return;
    }

    const baseSource = leadForm.source.trim() || "Direct";
    const taggedSource = `${baseSource} (${leadForm.client_type})`;

    try {
      setSubmittingLead(true);
      if (editingLead) {
        const payload: AgencyLeadUpdateRequest = {
          full_name: fullName,
          email: email || undefined,
          phone: phone || undefined,
          status: leadForm.status,
          source: taggedSource,
          notes: leadForm.notes.trim() || undefined,
          customer_consent_given: leadForm.customer_consent_given,
        };
        await updateAgencyLead(editingLead.id, payload);
        setFeedback({ type: "success", text: `Updated client lead "${fullName}".` });
      } else {
        const payload: AgencyLeadCreateRequest = {
          full_name: fullName,
          email: email || undefined,
          phone: phone || undefined,
          source: taggedSource,
          notes: leadForm.notes.trim() || undefined,
          customer_consent_given: leadForm.customer_consent_given,
        };
        const created = await createAgencyLead(payload);
        if (leadForm.status && leadForm.status !== "New") {
          await updateAgencyLead(created.id, { status: leadForm.status });
        }
        setFeedback({ type: "success", text: `Added client lead "${fullName}".` });
      }

      setLeadModalOpen(false);
      await loadLeads(true);
    } catch (err) {
      setFormError(extractApiError(err, "Failed to save client lead."));
    } finally {
      setSubmittingLead(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deletingLead) return;
    try {
      setDeletingSubmitting(true);
      await deleteAgencyLead(deletingLead.id);
      setFeedback({ type: "success", text: `Deleted client lead "${deletingLead.full_name}".` });
      if (viewingLead?.id === deletingLead.id) setViewingLead(null);
      setDeletingLead(null);
      await loadLeads(true);
    } catch (err) {
      setFeedback({ type: "error", text: extractApiError(err, "Failed to delete client lead.") });
    } finally {
      setDeletingSubmitting(false);
    }
  };

  return (
    <div className="agency-workflow-page">
      <PageHeader
        title={<>Leads &amp; Clients</>}
        subtitle="Manage buyer and tenant client leads, contact records, customer consent, and lead status progression."
        actions={
          <>
            <button
              type="button"
              className="agency-btn-secondary"
              onClick={() => void loadLeads(true)}
              disabled={loading || refreshing}
            >
              <RefreshIcon size={15} />
              <span>{refreshing ? "Refreshing..." : "Refresh"}</span>
            </button>
            <button type="button" className="agency-btn-action" onClick={openAddModal}>
              <PlusIcon size={15} />
              <span>Add Client Lead</span>
            </button>
          </>
        }
      />

      <div className="agency-card">

        {feedback && (
          <div className={`agency-alert ${feedback.type === "success" ? "agency-alert-success" : "agency-alert-error"}`}>
            <div className="agency-alert-content">
              {feedback.type === "success" ? <CheckCircleIcon size={17} /> : <AlertCircleIcon size={17} />}
              <span>{feedback.text}</span>
            </div>
            <button
              type="button"
              className="agency-icon-close"
              onClick={() => setFeedback(null)}
              aria-label="Dismiss notification"
            >
              <XIcon size={16} />
            </button>
          </div>
        )}

        {error && (
          <div className="agency-alert agency-alert-error">
            <div className="agency-alert-content">
              <AlertCircleIcon size={17} />
              <span>{error}</span>
            </div>
          </div>
        )}

        {/* Client Leads Summary Cards */}
        <div className="agency-stat-grid">
          <div className="agency-stat-card">
            <div className="agency-stat-label">Total Client Leads</div>
            <div className="agency-stat-value">{metrics.total}</div>
            <div className="agency-stat-sub">Registered buyer &amp; tenant contacts</div>
          </div>
          <div className="agency-stat-card">
            <div className="agency-stat-label">Buyer Leads</div>
            <div className="agency-stat-value">{metrics.buyers}</div>
            <div className="agency-stat-sub">Clients looking to purchase</div>
          </div>
          <div className="agency-stat-card">
            <div className="agency-stat-label">Tenant Leads</div>
            <div className="agency-stat-value">{metrics.tenants}</div>
            <div className="agency-stat-sub">Clients looking to rent or lease</div>
          </div>
          <div className="agency-stat-card">
            <div className="agency-stat-label">Consent Confirmed</div>
            <div className="agency-stat-value">{metrics.consented}</div>
            <div className="agency-stat-sub">Authorized for partner sharing</div>
          </div>
        </div>
      </div>

      {/* Leads Directory */}
      <div className="agency-card">
        <div className="agency-card-head">
          <div>
            <h2 className="agency-card-title">Client Directory ({filteredLeads.length})</h2>
            <p className="agency-card-desc">
              View client details or jump directly to Requirements &amp; Matches for any lead.
            </p>
          </div>
        </div>

        <div className="agency-req-toolbar">
          <div className="agency-req-search">
            <SearchIcon size={15} />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search client name, email, phone, source, or notes..."
            />
          </div>

          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value as "all" | "Buyer" | "Tenant")}
            className="agency-req-select"
            aria-label="Filter by client type"
          >
            <option value="all">All Client Types</option>
            <option value="Buyer">Buyer Leads</option>
            <option value="Tenant">Tenant Leads</option>
          </select>

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="agency-req-select"
            aria-label="Filter by lead status"
          >
            <option value="all">All Statuses</option>
            {LEAD_STATUS_OPTIONS.map((status) => (
              <option key={status} value={status}>
                {status}
              </option>
            ))}
          </select>
        </div>

        {loading ? (
          <div className="agency-loading-box">Loading client leads...</div>
        ) : leads.length === 0 ? (
          <div className="agency-empty-state">
            <div className="agency-empty-icon">
              <UserIcon size={28} />
            </div>
            <h3>No client leads added yet.</h3>
            <p>Add your buyer or tenant clients to organize contact details, consent, and requirements.</p>
            <button type="button" className="agency-btn-action" onClick={openAddModal}>
              <PlusIcon size={15} />
              <span>Add Client Lead</span>
            </button>
          </div>
        ) : filteredLeads.length === 0 ? (
          <div className="agency-empty-state">
            <div className="agency-empty-icon">
              <SearchIcon size={26} />
            </div>
            <h3>No client leads match your filters.</h3>
            <p>Try clearing your search input or changing client type / status filters.</p>
            <button
              type="button"
              className="agency-btn-secondary"
              onClick={() => {
                setSearchTerm("");
                setTypeFilter("all");
                setStatusFilter("all");
              }}
            >
              Clear Filters
            </button>
          </div>
        ) : (
          <div className="agency-table-wrap">
            <table className="agency-table">
              <thead>
                <tr>
                  <th>Client</th>
                  <th>Client Type</th>
                  <th>Contact Info</th>
                  <th>Requirements</th>
                  <th>Status &amp; Source</th>
                  <th>Added Date</th>
                  <th className="agency-col-actions">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredLeads.map((lead) => {
                  const roleLabel = deriveClientRoleLabel(lead);
                  const reqCount = lead.requirements_count ?? lead.requirements?.length ?? 0;

                  return (
                    <tr key={lead.id}>
                      <td>
                        <div className="agency-client-cell">
                          <span
                            className={`agency-avatar ${roleLabel === "Tenant" ? "is-teal" : ""}`}
                            aria-hidden="true"
                          >
                            {clientInitials(lead.full_name)}
                          </span>
                          <div className="agency-cell-primary">
                            <strong>{lead.full_name}</strong>
                            <span className="agency-cell-meta">
                              #{lead.id.slice(0, 8).toUpperCase()}
                              {lead.customer_consent_given ? " · Consent Verified" : " · Consent Pending"}
                            </span>
                          </div>
                        </div>
                      </td>
                      <td>
                        <span className={`agency-badge ${roleLabel === "Tenant" ? "pending" : "active"}`}>
                          {roleLabel}
                        </span>
                      </td>
                      <td>
                        <div className="agency-cell-primary">
                          <span>{lead.email || "No email"}</span>
                          <span className="agency-cell-meta">{lead.phone || "No phone"}</span>
                        </div>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="agency-link-btn"
                          onClick={() => navigate(`/agency/requirements?leadId=${encodeURIComponent(lead.id)}`)}
                          title="Open Requirements & Matches for this client"
                        >
                          <FileTextIcon size={14} />
                          <span>
                            {reqCount} {reqCount === 1 ? "Requirement" : "Requirements"}
                          </span>
                        </button>
                      </td>
                      <td>
                        <div className="agency-cell-primary">
                          <span className={`agency-badge ${mapLeadBadgeClass(lead.status)}`}>
                            {lead.status || "New"}
                          </span>
                          <span className="agency-cell-meta">
                            {(lead.source || "Direct").replace(/\s*\((Buyer|Tenant)\)\s*$/i, "")}
                          </span>
                        </div>
                      </td>
                      <td className="agency-cell-nowrap">{formatRequirementDate(lead.created_at)}</td>
                      <td>
                        <div className="agency-inline-actions">
                          <button
                            type="button"
                            className="agency-mini-btn"
                            onClick={() => setViewingLead(lead)}
                            title="View Client Details"
                          >
                            <EyeIcon size={13} />
                            <span>View</span>
                          </button>
                          <button
                            type="button"
                            className="agency-mini-btn"
                            onClick={() => openEditModal(lead)}
                            title="Edit Client Lead"
                          >
                            <EditIcon size={13} />
                            <span>Edit</span>
                          </button>
                          <button
                            type="button"
                            className="agency-mini-btn danger"
                            onClick={() => setDeletingLead(lead)}
                            title="Delete Client Lead"
                          >
                            <TrashIcon size={13} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add / Edit Client Lead Modal */}
      {leadModalOpen && (
        <div className="agency-modal-backdrop" onClick={() => !submittingLead && setLeadModalOpen(false)}>
          <div className="agency-modal agency-modal-wide" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <div>
                <h3>{editingLead ? "Edit Client Lead" : "Add Client Lead"}</h3>
                <p className="agency-card-desc">
                  {editingLead
                    ? "Update client contact details, consent status, and lead progression."
                    : "Capture buyer or tenant lead information in your client directory."}
                </p>
              </div>
              <button
                type="button"
                className="agency-icon-close"
                onClick={() => setLeadModalOpen(false)}
                disabled={submittingLead}
                aria-label="Close modal"
              >
                <XIcon size={18} />
              </button>
            </div>

            <form onSubmit={handleSaveLead}>
              <div className="agency-modal-body">
                {formError && (
                  <div className="agency-alert agency-alert-error">
                    <div className="agency-alert-content">
                      <AlertCircleIcon size={16} />
                      <span>{formError}</span>
                    </div>
                  </div>
                )}

                <div className="agency-form-grid-2">
                  <div className="agency-form-field">
                    <label htmlFor="lead-full-name">Client Full Name *</label>
                    <input
                      id="lead-full-name"
                      type="text"
                      className="agency-form-control"
                      value={leadForm.full_name}
                      onChange={(e) => setLeadForm((p) => ({ ...p, full_name: e.target.value }))}
                      placeholder="e.g. Aarav Sharma"
                      required
                    />
                  </div>

                  <div className="agency-form-field">
                    <label htmlFor="lead-client-type">Client Type *</label>
                    <select
                      id="lead-client-type"
                      className="agency-form-control"
                      value={leadForm.client_type}
                      onChange={(e) =>
                        setLeadForm((p) => ({ ...p, client_type: e.target.value as "Buyer" | "Tenant" }))
                      }
                    >
                      <option value="Buyer">Buyer</option>
                      <option value="Tenant">Tenant</option>
                    </select>
                  </div>

                  <div className="agency-form-field">
                    <label htmlFor="lead-email">Email Address</label>
                    <input
                      id="lead-email"
                      type="email"
                      className="agency-form-control"
                      value={leadForm.email}
                      onChange={(e) => setLeadForm((p) => ({ ...p, email: e.target.value }))}
                      placeholder="client@example.com"
                    />
                  </div>

                  <div className="agency-form-field">
                    <label htmlFor="lead-phone">Phone Number</label>
                    <input
                      id="lead-phone"
                      type="tel"
                      className="agency-form-control"
                      value={leadForm.phone}
                      onChange={(e) => setLeadForm((p) => ({ ...p, phone: e.target.value }))}
                      placeholder="+91 98765 43210"
                    />
                  </div>

                  <div className="agency-form-field">
                    <label htmlFor="lead-status">Lead Status</label>
                    <select
                      id="lead-status"
                      className="agency-form-control"
                      value={leadForm.status}
                      onChange={(e) => setLeadForm((p) => ({ ...p, status: e.target.value }))}
                    >
                      {LEAD_STATUS_OPTIONS.map((status) => (
                        <option key={status} value={status}>
                          {status}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="agency-form-field">
                    <label htmlFor="lead-source">Lead Source</label>
                    <select
                      id="lead-source"
                      className="agency-form-control"
                      value={SOURCE_OPTIONS.includes(leadForm.source) ? leadForm.source : "Direct"}
                      onChange={(e) => setLeadForm((p) => ({ ...p, source: e.target.value }))}
                    >
                      {SOURCE_OPTIONS.map((src) => (
                        <option key={src} value={src}>
                          {src}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="agency-form-field">
                  <label htmlFor="lead-notes">Lead Notes</label>
                  <textarea
                    id="lead-notes"
                    rows={3}
                    className="agency-form-control agency-form-textarea"
                    value={leadForm.notes}
                    onChange={(e) => setLeadForm((p) => ({ ...p, notes: e.target.value }))}
                    placeholder="Client timeline, financing readiness, callback preferences, or background notes..."
                  />
                </div>

                <label className="agency-checkbox-row">
                  <input
                    type="checkbox"
                    checked={leadForm.customer_consent_given}
                    onChange={(e) => setLeadForm((p) => ({ ...p, customer_consent_given: e.target.checked }))}
                  />
                  <span>Client has provided consent to share requirements with authorized partner companies</span>
                </label>
              </div>

              <div className="agency-modal-foot">
                <button
                  type="button"
                  className="agency-btn-secondary"
                  onClick={() => setLeadModalOpen(false)}
                  disabled={submittingLead}
                >
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={submittingLead}>
                  {submittingLead ? "Saving..." : editingLead ? "Save Changes" : "Save Client Lead"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Client Lead Details Modal */}
      {viewingLead && (
        <div className="agency-modal-backdrop" onClick={() => setViewingLead(null)}>
          <div className="agency-modal agency-modal-wide" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <div>
                <h3>{viewingLead.full_name}</h3>
                <p className="agency-card-desc">
                  Client ID #{viewingLead.id.slice(0, 8).toUpperCase()} · {deriveClientRoleLabel(viewingLead)}
                </p>
              </div>
              <button
                type="button"
                className="agency-icon-close"
                onClick={() => setViewingLead(null)}
                aria-label="Close modal"
              >
                <XIcon size={18} />
              </button>
            </div>

            <div className="agency-modal-body">
              <div className="agency-detail-grid">
                <div className="agency-detail-item">
                  <span className="agency-detail-label">Email Address</span>
                  <strong>{viewingLead.email || "Not provided"}</strong>
                </div>
                <div className="agency-detail-item">
                  <span className="agency-detail-label">Phone Number</span>
                  <strong>{viewingLead.phone || "Not provided"}</strong>
                </div>
                <div className="agency-detail-item">
                  <span className="agency-detail-label">Lead Status</span>
                  <strong>{viewingLead.status || "New"}</strong>
                </div>
                <div className="agency-detail-item">
                  <span className="agency-detail-label">Lead Source</span>
                  <strong>{(viewingLead.source || "Direct").replace(/\s*\((Buyer|Tenant)\)\s*$/i, "")}</strong>
                </div>
                <div className="agency-detail-item">
                  <span className="agency-detail-label">Partner Sharing Consent</span>
                  <strong>{viewingLead.customer_consent_given ? "Confirmed" : "Not Confirmed"}</strong>
                </div>
                <div className="agency-detail-item">
                  <span className="agency-detail-label">Created Date</span>
                  <strong>{formatRequirementDate(viewingLead.created_at)}</strong>
                </div>
              </div>

              <div className="agency-detail-section">
                <span className="agency-detail-label">Lead Notes</span>
                <p className="agency-detail-notes">{viewingLead.notes || "No notes recorded for this client."}</p>
              </div>

              <div className="agency-detail-section">
                <div className="agency-detail-section-header">
                  <span className="agency-detail-label">
                    Linked Property Requirements (
                    {viewingLead.requirements_count ?? viewingLead.requirements?.length ?? 0})
                  </span>
                  <button
                    type="button"
                    className="agency-mini-btn primary"
                    onClick={() => {
                      const targetId = viewingLead.id;
                      setViewingLead(null);
                      navigate(`/agency/requirements?leadId=${encodeURIComponent(targetId)}`);
                    }}
                  >
                    <FileTextIcon size={13} />
                    <span>Open Requirements &amp; Matches</span>
                  </button>
                </div>

                {viewingLead.requirements && viewingLead.requirements.length > 0 ? (
                  <div className="agency-linked-req-list">
                    {viewingLead.requirements.map((req) => (
                      <div key={req.id} className="agency-linked-req-chip">
                        <strong>
                          {getRequirementTypeLabel(req.transaction_type)} · {req.property_type || "Any"}
                        </strong>
                        <span className="agency-cell-meta">
                          {[req.preferred_locality, req.city].filter(Boolean).join(", ") || "Flexible"}
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="agency-detail-notes">
                    No requirements created for this client yet. Use &ldquo;Open Requirements &amp; Matches&rdquo; to
                    create one.
                  </p>
                )}
              </div>
            </div>

            <div className="agency-modal-foot">
              <button
                type="button"
                className="agency-btn-secondary"
                onClick={() => {
                  const target = viewingLead;
                  setViewingLead(null);
                  openEditModal(target);
                }}
              >
                Edit Lead
              </button>
              <button
                type="button"
                className="agency-btn-action"
                onClick={() => {
                  const targetId = viewingLead.id;
                  setViewingLead(null);
                  navigate(`/agency/requirements?leadId=${encodeURIComponent(targetId)}`);
                }}
              >
                View Requirements &amp; Matches
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {deletingLead && (
        <div className="agency-modal-backdrop" onClick={() => !deletingSubmitting && setDeletingLead(null)}>
          <div className="agency-modal agency-modal-sm" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Delete Client Lead</h3>
              <button
                type="button"
                className="agency-icon-close"
                onClick={() => setDeletingLead(null)}
                disabled={deletingSubmitting}
                aria-label="Close modal"
              >
                <XIcon size={18} />
              </button>
            </div>
            <div className="agency-modal-body">
              <p className="agency-confirm-text">
                Are you sure you want to delete client lead <strong>{deletingLead.full_name}</strong>? Any associated
                requirements tied to this lead will also be affected.
              </p>
            </div>
            <div className="agency-modal-foot">
              <button
                type="button"
                className="agency-btn-secondary"
                onClick={() => setDeletingLead(null)}
                disabled={deletingSubmitting}
              >
                Cancel
              </button>
              <button
                type="button"
                className="agency-btn-danger"
                onClick={handleConfirmDelete}
                disabled={deletingSubmitting}
              >
                {deletingSubmitting ? "Deleting..." : "Delete Lead"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
