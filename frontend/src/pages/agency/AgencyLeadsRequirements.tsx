import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  listAgencyLeads,
  createAgencyLead,
  updateAgencyLead,
  deleteAgencyLead,
  createAgencyRequirement,
  updateAgencyRequirement,
  deleteAgencyRequirement,
  getCrossCompanyMatches,
  addAgencyShortlist,
} from "../../services/agencyWorkflowService";
import type {
  AgencyLead,
  AgencyLeadStatus,
  AgencyRequirement,
  CrossCompanyPropertyMatch,
} from "../../types/agencyWorkflow";
import {
  UserIcon,
  PlusIcon,
  RefreshIcon,
  AlertCircleIcon,
  CheckCircleIcon,
  XIcon,
  CheckIcon,
} from "../../components/common/SupportPortalIcons";

const PROPERTY_TYPES = [
  "Apartment",
  "Villa",
  "Independent House",
  "Penthouse",
  "Commercial Office",
  "Retail Space",
  "Plot",
  "Warehouse",
];

const LEAD_STATUSES: AgencyLeadStatus[] = [
  "New",
  "Qualified",
  "Shortlisting",
  "Visiting",
  "Negotiating",
  "Booked",
  "Closed",
  "Lost",
];

const COMMON_AMENITIES = [
  "Parking",
  "Lift",
  "Gym",
  "24x7 Security",
  "Power Backup",
  "Clubhouse",
  "Balcony",
  "Swimming Pool",
];

function extractApiError(err: unknown, fallback: string): string {
  const anyErr = err as { response?: { data?: { detail?: unknown; message?: string } }; message?: string };
  const detail = anyErr?.response?.data?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string };
    if (first?.msg) return first.msg;
  }
  if (typeof anyErr?.response?.data?.message === "string") {
    return anyErr.response.data.message;
  }
  if (typeof anyErr?.message === "string" && anyErr.message.trim()) {
    return anyErr.message;
  }
  return fallback;
}

function formatMoney(val: string | number | null | undefined, currency = "INR"): string {
  if (val === null || val === undefined || val === "") return "—";
  const num = Number(val);
  if (!Number.isFinite(num)) return String(val);
  return `${currency} ${num.toLocaleString()}`;
}

function formatBudgetRange(minVal?: string | number | null, maxVal?: string | number | null): string {
  const hasMin = minVal !== null && minVal !== undefined && minVal !== "";
  const hasMax = maxVal !== null && maxVal !== undefined && maxVal !== "";
  if (hasMin && hasMax) {
    return `₹${Number(minVal).toLocaleString()} – ₹${Number(maxVal).toLocaleString()}`;
  }
  if (hasMin) return `From ₹${Number(minVal).toLocaleString()}`;
  if (hasMax) return `Up to ₹${Number(maxVal).toLocaleString()}`;
  return "Flexible";
}

function deriveClientRoleLabel(lead: AgencyLead): "Buyer" | "Tenant" | "Buyer / Tenant" {
  const reqs = lead.requirements || [];
  if (reqs.some((r) => r.transaction_type === "Sale")) {
    if (reqs.some((r) => r.transaction_type === "Rent" || r.transaction_type === "Lease")) {
      return "Buyer / Tenant";
    }
    return "Buyer";
  }
  if (reqs.some((r) => r.transaction_type === "Rent" || r.transaction_type === "Lease")) {
    return "Tenant";
  }
  if ((lead.source || "").toLowerCase() === "tenant") return "Tenant";
  return "Buyer";
}

export default function AgencyLeadsRequirements() {
  const [leads, setLeads] = useState<AgencyLead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Filters
  const [searchQuery, setSearchQuery] = useState("");
  const [clientTypeFilter, setClientTypeFilter] = useState<"ALL" | "Buyer" | "Tenant">("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");

  // Lead Create / Edit Modal
  const [isLeadModalOpen, setIsLeadModalOpen] = useState(false);
  const [editingLead, setEditingLead] = useState<AgencyLead | null>(null);
  const [leadName, setLeadName] = useState("");
  const [leadEmail, setLeadEmail] = useState("");
  const [leadPhone, setLeadPhone] = useState("");
  const [clientType, setClientType] = useState<"Buyer" | "Tenant">("Buyer");
  const [leadPrefLocation, setLeadPrefLocation] = useState("");
  const [leadMinBudget, setLeadMinBudget] = useState("");
  const [leadMaxBudget, setLeadMaxBudget] = useState("");
  const [leadPropType, setLeadPropType] = useState("Apartment");
  const [leadBedrooms, setLeadBedrooms] = useState("2");
  const [leadAdditionalReq, setLeadAdditionalReq] = useState("");
  const [leadNotes, setLeadNotes] = useState("");
  const [leadStatus, setLeadStatus] = useState<AgencyLeadStatus>("New");
  const [consentGiven, setConsentGiven] = useState(true);

  // Lead Detail Modal
  const [detailLeadId, setDetailLeadId] = useState<string | null>(null);

  // Requirement Create / Edit Modal
  const [isReqModalOpen, setIsReqModalOpen] = useState(false);
  const [selectedLeadForReq, setSelectedLeadForReq] = useState<AgencyLead | null>(null);
  const [editingReq, setEditingReq] = useState<AgencyRequirement | null>(null);
  const [txType, setTxType] = useState<"Sale" | "Rent" | "Lease">("Sale");
  const [propertyType, setPropertyType] = useState("Apartment");
  const [city, setCity] = useState("");
  const [locality, setLocality] = useState("");
  const [bedrooms, setBedrooms] = useState<string>("2");
  const [minBudget, setMinBudget] = useState("");
  const [maxBudget, setMaxBudget] = useState("");
  const [minArea, setMinArea] = useState("");
  const [selectedAmenities, setSelectedAmenities] = useState<string[]>([]);
  const [reqStatus, setReqStatus] = useState<"Active" | "Fulfilled" | "Closed" | "Cancelled">("Active");
  const [reqNotes, setReqNotes] = useState("");

  // Delete confirmation
  const [confirmDeleteLead, setConfirmDeleteLead] = useState<AgencyLead | null>(null);

  // Matches section
  const [matchingReq, setMatchingReq] = useState<AgencyRequirement | null>(null);
  const [matchingLeadName, setMatchingLeadName] = useState<string>("");
  const [matches, setMatches] = useState<CrossCompanyPropertyMatch[]>([]);
  const [loadingMatches, setLoadingMatches] = useState(false);
  const [shortlistedIds, setShortlistedIds] = useState<Set<string>>(new Set());

  const [formLoading, setFormLoading] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const showToast = (msg: string) => {
    setNotice(msg);
    setTimeout(() => setNotice(null), 5000);
  };

  const loadLeads = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listAgencyLeads();
      setLeads(data.items || []);
    } catch (err) {
      setError(extractApiError(err, "Failed to load agency leads."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadLeads();
  }, [loadLeads]);

  const detailLead = useMemo(
    () => (detailLeadId ? leads.find((l) => l.id === detailLeadId) || null : null),
    [leads, detailLeadId]
  );

  const totalRequirementsCount = useMemo(
    () => leads.reduce((sum, l) => sum + (l.requirements?.length || 0), 0),
    [leads]
  );

  const buyerCount = useMemo(
    () => leads.filter((l) => deriveClientRoleLabel(l).includes("Buyer")).length,
    [leads]
  );

  const tenantCount = useMemo(
    () => leads.filter((l) => deriveClientRoleLabel(l).includes("Tenant")).length,
    [leads]
  );

  const filteredLeads = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return leads.filter((lead) => {
      const roleLabel = deriveClientRoleLabel(lead);
      if (clientTypeFilter !== "ALL" && !roleLabel.includes(clientTypeFilter)) {
        return false;
      }
      if (statusFilter !== "ALL" && lead.status !== statusFilter) {
        return false;
      }
      if (!q) return true;
      const reqMatch = (lead.requirements || []).some(
        (r) =>
          (r.city || "").toLowerCase().includes(q) ||
          (r.preferred_locality || "").toLowerCase().includes(q) ||
          (r.property_type || "").toLowerCase().includes(q)
      );
      return (
        lead.full_name.toLowerCase().includes(q) ||
        (lead.email || "").toLowerCase().includes(q) ||
        (lead.phone || "").toLowerCase().includes(q) ||
        reqMatch
      );
    });
  }, [leads, searchQuery, clientTypeFilter, statusFilter]);

  const openCreateLeadModal = () => {
    setEditingLead(null);
    setLeadName("");
    setLeadEmail("");
    setLeadPhone("");
    setClientType("Buyer");
    setLeadPrefLocation("");
    setLeadMinBudget("");
    setLeadMaxBudget("");
    setLeadPropType("Apartment");
    setLeadBedrooms("2");
    setLeadAdditionalReq("");
    setLeadNotes("");
    setLeadStatus("New");
    setConsentGiven(true);
    setFormError(null);
    setIsLeadModalOpen(true);
  };

  const openEditLeadModal = (lead: AgencyLead) => {
    setEditingLead(lead);
    setLeadName(lead.full_name || "");
    setLeadEmail(lead.email || "");
    setLeadPhone(lead.phone || "");
    setClientType(deriveClientRoleLabel(lead) === "Tenant" ? "Tenant" : "Buyer");
    setLeadNotes(lead.notes || "");
    setLeadStatus((lead.status as AgencyLeadStatus) || "New");
    setConsentGiven(Boolean(lead.customer_consent_given ?? true));
    setFormError(null);
    setIsLeadModalOpen(true);
  };

  const openRequirementModal = (lead: AgencyLead, existingReq?: AgencyRequirement) => {
    setSelectedLeadForReq(lead);
    setFormError(null);
    if (existingReq) {
      setEditingReq(existingReq);
      setTxType(existingReq.transaction_type || "Sale");
      setPropertyType(existingReq.property_type || "Apartment");
      setCity(existingReq.city || "");
      setLocality(existingReq.preferred_locality || "");
      setBedrooms(
        existingReq.bedrooms !== null && existingReq.bedrooms !== undefined
          ? String(existingReq.bedrooms)
          : ""
      );
      setMinBudget(
        existingReq.min_budget !== null && existingReq.min_budget !== undefined
          ? String(existingReq.min_budget)
          : ""
      );
      setMaxBudget(
        existingReq.max_budget !== null && existingReq.max_budget !== undefined
          ? String(existingReq.max_budget)
          : ""
      );
      setMinArea(
        existingReq.min_area !== null && existingReq.min_area !== undefined
          ? String(existingReq.min_area)
          : ""
      );
      setSelectedAmenities(existingReq.preferred_amenities || []);
      setReqStatus(
        (existingReq.status as "Active" | "Fulfilled" | "Closed" | "Cancelled") || "Active"
      );
      setReqNotes(existingReq.notes || "");
    } else {
      setEditingReq(null);
      const role = deriveClientRoleLabel(lead);
      setTxType(role === "Tenant" ? "Rent" : "Sale");
      setPropertyType("Apartment");
      setCity("");
      setLocality("");
      setBedrooms("2");
      setMinBudget("");
      setMaxBudget("");
      setMinArea("");
      setSelectedAmenities([]);
      setReqStatus("Active");
      setReqNotes("");
    }
    setIsReqModalOpen(true);
  };

  const handleFindMatches = async (req: AgencyRequirement, ownerName?: string) => {
    setMatchingReq(req);
    setMatchingLeadName(ownerName || req.lead_name || "");
    setLoadingMatches(true);
    setError(null);
    try {
      const res = await getCrossCompanyMatches(req.id);
      setMatches(res.items || []);
    } catch (err) {
      setError(extractApiError(err, "Failed to fetch matching properties."));
      setMatches([]);
    } finally {
      setLoadingMatches(false);
    }
  };

  const handleSaveLead = async (e: FormEvent) => {
    e.preventDefault();
    const trimmedName = leadName.trim();
    if (trimmedName.length < 2) {
      setFormError("Client full name must be at least 2 characters.");
      return;
    }
    const cleanEmail = leadEmail.trim();
    if (cleanEmail && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail)) {
      setFormError("Please enter a valid email address.");
      return;
    }
    if (
      !editingLead &&
      leadMinBudget.trim() !== "" &&
      leadMaxBudget.trim() !== "" &&
      Number(leadMinBudget) > Number(leadMaxBudget)
    ) {
      setFormError("Minimum budget cannot exceed maximum budget.");
      return;
    }

    setFormLoading(true);
    setFormError(null);

    try {
      if (editingLead) {
        await updateAgencyLead(editingLead.id, {
          full_name: trimmedName,
          email: cleanEmail || null,
          phone: leadPhone.trim() || null,
          notes: leadNotes.trim() || null,
          status: leadStatus,
          customer_consent_given: consentGiven,
        });
        setIsLeadModalOpen(false);
        showToast(`Client lead "${trimmedName}" updated.`);
      } else {
        const created = await createAgencyLead({
          full_name: trimmedName,
          email: cleanEmail || null,
          phone: leadPhone.trim() || null,
          source: clientType,
          notes: leadNotes.trim() || null,
          customer_consent_given: consentGiven,
        });

        // Persist the initial requirement directly against existing /api/v1/agency/requirements
        const locationParts = leadPrefLocation
          .split(",")
          .map((p) => p.trim())
          .filter(Boolean);
        const parsedCity =
          locationParts.length > 1
            ? locationParts[locationParts.length - 1]
            : locationParts[0] || undefined;
        const parsedLocality =
          locationParts.length > 1
            ? locationParts.slice(0, -1).join(", ")
            : locationParts[0] || undefined;

        const createdReq = await createAgencyRequirement({
          agency_lead_id: created.id,
          transaction_type: clientType === "Tenant" ? "Rent" : "Sale",
          property_type: leadPropType || undefined,
          city: parsedCity,
          preferred_locality: parsedLocality,
          bedrooms: leadBedrooms !== "" ? Number(leadBedrooms) : undefined,
          min_budget: leadMinBudget !== "" ? Number(leadMinBudget) : undefined,
          max_budget: leadMaxBudget !== "" ? Number(leadMaxBudget) : undefined,
          notes: leadAdditionalReq.trim() || undefined,
        });

        setIsLeadModalOpen(false);
        showToast(`${clientType} lead "${trimmedName}" and initial requirement saved.`);
        void handleFindMatches(createdReq, trimmedName);
      }

      await loadLeads();
    } catch (err) {
      setFormError(extractApiError(err, "Failed to save client lead."));
    } finally {
      setFormLoading(false);
    }
  };

  const handleSaveRequirement = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedLeadForReq) return;
    if (
      minBudget.trim() !== "" &&
      maxBudget.trim() !== "" &&
      Number(minBudget) > Number(maxBudget)
    ) {
      setFormError("Minimum budget cannot exceed maximum budget.");
      return;
    }
    if (minArea.trim() !== "" && Number(minArea) < 0) {
      setFormError("Minimum property area must be non-negative.");
      return;
    }

    setFormLoading(true);
    setFormError(null);
    try {
      let savedReq: AgencyRequirement;
      if (editingReq) {
        savedReq = await updateAgencyRequirement(editingReq.id, {
          transaction_type: txType,
          property_type: propertyType || null,
          city: city.trim() || null,
          preferred_locality: locality.trim() || null,
          bedrooms: bedrooms !== "" ? Number(bedrooms) : null,
          min_budget: minBudget !== "" ? Number(minBudget) : null,
          max_budget: maxBudget !== "" ? Number(maxBudget) : null,
          min_area: minArea !== "" ? Number(minArea) : null,
          preferred_amenities: selectedAmenities,
          status: reqStatus,
          notes: reqNotes.trim() || null,
        });
        showToast("Requirement updated! Refreshing property matches...");
      } else {
        savedReq = await createAgencyRequirement({
          agency_lead_id: selectedLeadForReq.id,
          transaction_type: txType,
          property_type: propertyType || undefined,
          city: city.trim() || undefined,
          preferred_locality: locality.trim() || undefined,
          bedrooms: bedrooms !== "" ? Number(bedrooms) : undefined,
          min_budget: minBudget !== "" ? Number(minBudget) : undefined,
          max_budget: maxBudget !== "" ? Number(maxBudget) : undefined,
          min_area: minArea !== "" ? Number(minArea) : undefined,
          preferred_amenities: selectedAmenities.length > 0 ? selectedAmenities : undefined,
          notes: reqNotes.trim() || undefined,
        });
        showToast("Requirement saved! Finding matching properties...");
      }

      setIsReqModalOpen(false);
      await loadLeads();
      await handleFindMatches(savedReq, selectedLeadForReq.full_name);
    } catch (err) {
      setFormError(extractApiError(err, "Failed to save requirement."));
    } finally {
      setFormLoading(false);
    }
  };

  const handleDeleteLeadConfirmed = async () => {
    if (!confirmDeleteLead) return;
    setFormLoading(true);
    try {
      await deleteAgencyLead(confirmDeleteLead.id);
      if (detailLeadId === confirmDeleteLead.id) setDetailLeadId(null);
      if (matchingReq && matchingReq.agency_lead_id === confirmDeleteLead.id) {
        setMatchingReq(null);
        setMatches([]);
      }
      setConfirmDeleteLead(null);
      showToast("Client lead removed.");
      await loadLeads();
    } catch (err) {
      setError(extractApiError(err, "Failed to delete lead."));
    } finally {
      setFormLoading(false);
    }
  };

  const handleDeleteRequirement = async (req: AgencyRequirement) => {
    try {
      await deleteAgencyRequirement(req.id);
      if (matchingReq?.id === req.id) {
        setMatchingReq(null);
        setMatches([]);
      }
      showToast("Requirement deleted.");
      await loadLeads();
    } catch (err) {
      setError(extractApiError(err, "Failed to delete requirement."));
    }
  };

  const handleAddShortlist = async (match: CrossCompanyPropertyMatch) => {
    if (!matchingReq || !match.connection_id) return;
    try {
      await addAgencyShortlist({
        agency_requirement_id: matchingReq.id,
        connection_id: match.connection_id,
        property_id: match.property_id,
      });
      setShortlistedIds((prev) => new Set([...prev, match.property_id]));
      showToast(`Property "${match.property_name || match.name}" added to shortlist!`);
    } catch (err) {
      setError(extractApiError(err, "Failed to add to shortlist."));
    }
  };

  const toggleAmenity = (amenity: string) => {
    setSelectedAmenities((prev) =>
      prev.includes(amenity) ? prev.filter((a) => a !== amenity) : [...prev, amenity]
    );
  };

  return (
    <div className="ag-page">
      {/* Header */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "16px" }}>
        <div>
          <h1 style={{ margin: 0, fontSize: "1.625rem", fontWeight: 700, color: "var(--ag-text)", letterSpacing: "-0.02em" }}>
            Requirements &amp; Matches
          </h1>
          <p style={{ margin: "4px 0 0 0", fontSize: "0.875rem", color: "var(--ag-text-muted)" }}>
            Manage client leads, capture buying/renting requirements, and match authorized partner properties.
          </p>
        </div>
        <div style={{ display: "flex", gap: "10px", alignItems: "center" }}>
          <button
            type="button"
            className="agency-btn-secondary"
            onClick={() => void loadLeads()}
            title="Refresh leads and requirements"
          >
            <RefreshIcon size={14} />
            <span>Refresh</span>
          </button>
          <button
            type="button"
            className="agency-btn-action"
            onClick={openCreateLeadModal}
          >
            <PlusIcon size={16} />
            <span>Add Client Lead</span>
          </button>
        </div>
      </div>

      {notice && (
        <div className="agency-login-alert is-success" role="status">
          <CheckCircleIcon size={18} />
          <span>{notice}</span>
        </div>
      )}

      {error && (
        <div className="agency-login-alert" role="alert">
          <AlertCircleIcon size={18} />
          <span>{error}</span>
        </div>
      )}

      {/* KPI Cards */}
      <div className="agency-stat-grid" style={{ marginBottom: 0 }}>
        <div className="agency-stat-card">
          <span className="agency-stat-label">Client Leads</span>
          <span className="agency-stat-value">{leads.length}</span>
          <span className="agency-stat-sub">Private to your agency workspace</span>
        </div>
        <div className="agency-stat-card">
          <span className="agency-stat-label">Active Requirements</span>
          <span className="agency-stat-value ag-tone-accent">{totalRequirementsCount}</span>
          <span className="agency-stat-sub">Saved buyer &amp; tenant criteria</span>
        </div>
        <div className="agency-stat-card">
          <span className="agency-stat-label">Buyer Leads</span>
          <span className="agency-stat-value ag-tone-success">{buyerCount}</span>
          <span className="agency-stat-sub">Sale purchase inquiries</span>
        </div>
        <div className="agency-stat-card">
          <span className="agency-stat-label">Tenant Leads</span>
          <span className="agency-stat-value ag-tone-warning">{tenantCount}</span>
          <span className="agency-stat-sub">Rent &amp; lease inquiries</span>
        </div>
      </div>

      {/* Leads Table */}
      <div className="agency-card">
        <div className="agency-card-head">
          <div>
            <h2 className="agency-card-title">Client Leads ({leads.length})</h2>
            <p className="agency-card-desc">Active buyers and tenants represented by your agency.</p>
          </div>
        </div>

        {leads.length > 0 && (
          <div className="agency-req-toolbar">
            <input
              type="search"
              className="agency-req-search"
              placeholder="Search client name, email, phone, location, property type..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
            <select
              className="agency-req-select"
              value={clientTypeFilter}
              onChange={(e) => setClientTypeFilter(e.target.value as "ALL" | "Buyer" | "Tenant")}
              aria-label="Filter by client type"
            >
              <option value="ALL">All Client Types</option>
              <option value="Buyer">Buyer (Sale)</option>
              <option value="Tenant">Tenant (Rent / Lease)</option>
            </select>
            <select
              className="agency-req-select"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              aria-label="Filter by status"
            >
              <option value="ALL">All Statuses</option>
              {LEAD_STATUSES.map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>
          </div>
        )}

        {loading ? (
          <p className="ag-empty-note">Loading client leads...</p>
        ) : leads.length === 0 ? (
          <div style={{ textAlign: "center", padding: "48px 16px", color: "var(--ag-text-muted)" }}>
            <UserIcon size={40} className="ag-tone-muted" style={{ marginBottom: 12 }} />
            <h3 style={{ margin: "0 0 6px 0", color: "var(--ag-text-body)" }}>No client leads added yet</h3>
            <p style={{ margin: "0 0 16px 0", fontSize: "0.875rem" }}>
              Add a Buyer or Tenant lead to capture requirements and match properties from connected partners.
            </p>
            <button type="button" className="agency-btn-action" onClick={openCreateLeadModal}>
              + Add Client Lead
            </button>
          </div>
        ) : filteredLeads.length === 0 ? (
          <p className="ag-empty-note">
            No client leads match the current search or filters.
          </p>
        ) : (
          <div className="agency-table-wrap">
            <table className="agency-table">
              <thead>
                <tr>
                  <th>Client Name</th>
                  <th>Type</th>
                  <th>Contact</th>
                  <th>Primary Criteria</th>
                  <th>Status</th>
                  <th className="agency-col-actions">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredLeads.map((lead) => {
                  const primaryReq = (lead.requirements || [])[0];
                  const roleLabel = deriveClientRoleLabel(lead);
                  return (
                    <tr key={lead.id}>
                      <td>
                        <strong style={{ color: "var(--ag-text-body)" }}>{lead.full_name}</strong>
                        <div className="ag-meta">
                          {(lead.requirements || []).length} requirement{(lead.requirements || []).length === 1 ? "" : "s"}
                        </div>
                      </td>
                      <td>
                        <span className={`agency-badge ${roleLabel === "Tenant" ? "pending" : "active"}`}>
                          {roleLabel}
                        </span>
                      </td>
                      <td>
                        <div>{lead.email || "—"}</div>
                        <div className="ag-meta">{lead.phone || "—"}</div>
                      </td>
                      <td>
                        {primaryReq ? (
                          <div>
                            <div style={{ fontWeight: 600 }}>
                              {primaryReq.transaction_type} · {primaryReq.property_type || "Any"}
                              {primaryReq.bedrooms !== null && primaryReq.bedrooms !== undefined
                                ? ` · ${primaryReq.bedrooms} BHK`
                                : ""}
                            </div>
                            <div className="ag-meta">
                              {[primaryReq.preferred_locality, primaryReq.city].filter(Boolean).join(", ") || "Any Location"}
                              {" · "}
                              {formatBudgetRange(primaryReq.min_budget, primaryReq.max_budget)}
                            </div>
                          </div>
                        ) : (
                          <span style={{ color: "var(--ag-text-muted)", fontSize: "0.8125rem" }}>No requirements yet</span>
                        )}
                      </td>
                      <td>
                        <span className="agency-badge active">{lead.status}</span>
                      </td>
                      <td className="ag-text-right">
                        <div className="agency-inline-actions">
                          {primaryReq && (
                            <button
                              type="button"
                              className="agency-mini-btn primary"
                              onClick={() => void handleFindMatches(primaryReq, lead.full_name)}
                            >
                              Find Matches
                            </button>
                          )}
                          <button
                            type="button"
                            className="agency-mini-btn"
                            onClick={() => setDetailLeadId(lead.id)}
                          >
                            View
                          </button>
                          <button
                            type="button"
                            className="agency-mini-btn"
                            onClick={() => openEditLeadModal(lead)}
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            className="agency-mini-btn"
                            onClick={() => openRequirementModal(lead)}
                          >
                            + Req
                          </button>
                          <button
                            type="button"
                            className="agency-mini-btn danger"
                            onClick={() => setConfirmDeleteLead(lead)}
                          >
                            Delete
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

      {/* Matching Results Section */}
      {matchingReq && (
        <div className="agency-card">
          <div className="agency-card-head">
            <div>
              <h2 className="agency-card-title">
                Matching Properties{matchingLeadName ? ` for ${matchingLeadName}` : ""}
              </h2>
              <p className="agency-card-desc">
                Criteria: {matchingReq.transaction_type} · {matchingReq.property_type || "Any Type"}
                {matchingReq.bedrooms !== null && matchingReq.bedrooms !== undefined ? ` · ${matchingReq.bedrooms} BHK` : ""}
                {matchingReq.city ? ` · ${matchingReq.city}` : ""}
                {matchingReq.preferred_locality ? ` (${matchingReq.preferred_locality})` : ""}
                {" · "}
                {formatBudgetRange(matchingReq.min_budget, matchingReq.max_budget)}
              </p>
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <button
                type="button"
                className="agency-btn-secondary"
                onClick={() => void handleFindMatches(matchingReq, matchingLeadName)}
              >
                Re-scan Inventory
              </button>
              <button
                type="button"
                className="agency-btn-secondary"
                onClick={() => setMatchingReq(null)}
              >
                Close Matches
              </button>
            </div>
          </div>

          {loadingMatches ? (
            <p style={{ color: "var(--ag-text-muted)", textAlign: "center", padding: "24px 0" }}>
              Matching against connected companies and authorized inventory...
            </p>
          ) : matches.length === 0 ? (
            <div style={{ textAlign: "center", padding: "32px 16px", color: "var(--ag-text-muted)" }}>
              <h3 style={{ margin: "0 0 6px 0", color: "var(--ag-text-body)" }}>No matching properties found</h3>
              <p style={{ margin: 0, fontSize: "0.875rem" }}>
                No available properties in your connected inventory match this location, budget, type, and BHK criteria right now.
              </p>
            </div>
          ) : (
            <div className="agency-table-wrap">
              <table className="agency-table">
                <thead>
                  <tr>
                    <th>Property Name</th>
                    <th>Source Agency / Company</th>
                    <th>Type</th>
                    <th>Price</th>
                    <th>Location</th>
                    <th>Match</th>
                    <th className="agency-col-actions">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {matches.map((m) => {
                    const propName = m.property_name || m.name || "Untitled Property";
                    const sourceName = m.source_agency || m.company_name || m.source_company_name || "Connected Partner";
                    const currency = m.currency || "INR";
                    const isShortlisted = shortlistedIds.has(m.property_id);
                    return (
                      <tr key={`${m.connection_id || "own"}-${m.property_id}`}>
                        <td>
                          <strong>{propName}</strong>
                          {m.unit_number && (
                            <span style={{ color: "var(--ag-text-muted)", fontSize: "0.75rem" }}> · Unit {m.unit_number}</span>
                          )}
                          {(m.bedrooms !== null && m.bedrooms !== undefined) || m.area ? (
                            <div className="ag-meta">
                              {m.bedrooms !== null && m.bedrooms !== undefined ? `${m.bedrooms} BHK` : ""}
                              {m.area ? ` · ${m.area} ${m.area_unit || "sqft"}` : ""}
                            </div>
                          ) : null}
                        </td>
                        <td>
                          <span style={{ color: "var(--ag-accent-text)", fontWeight: 600 }}>{sourceName}</span>
                          {m.source_type === "own_agency" && (
                            <div className="ag-meta">Own Agency Listing</div>
                          )}
                        </td>
                        <td>
                          <div>{m.property_type}</div>
                          <div className="ag-meta">{m.listing_type}</div>
                        </td>
                        <td>
                          <strong>{formatMoney(m.price, currency)}</strong>
                        </td>
                        <td>
                          <div>{m.city}{m.state ? `, ${m.state}` : ""}</div>
                          {m.address && (
                            <div className="ag-meta">{m.address}</div>
                          )}
                        </td>
                        <td>
                          <span className="agency-badge active">
                            {m.match_score ? `${m.match_score}%` : ""}{m.match_status ? ` · ${m.match_status}` : "Match"}
                          </span>
                          {m.match_reasons && m.match_reasons.length > 0 && (
                            <div className="agency-match-reasons">
                              {m.match_reasons.slice(0, 3).map((reason) => (
                                <span key={reason} className="agency-match-reason-tag">
                                  {reason}
                                </span>
                              ))}
                            </div>
                          )}
                        </td>
                        <td className="ag-text-right">
                          {m.connection_id ? (
                            <button
                              type="button"
                              className="agency-btn-action"
                              style={{ padding: "5px 12px", fontSize: "0.75rem", display: "inline-flex", alignItems: "center", gap: 4 }}
                              disabled={isShortlisted}
                              onClick={() => void handleAddShortlist(m)}
                            >
                              <CheckIcon size={13} />
                              <span>{isShortlisted ? "Shortlisted" : "Shortlist"}</span>
                            </button>
                          ) : (
                            <span className="agency-badge pending">Own Inventory</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Modal: Lead Details & Associated Requirements */}
      {detailLead && (
        <div className="agency-modal-backdrop" onClick={() => setDetailLeadId(null)}>
          <div className="agency-modal agency-modal-wide" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <div>
                <h3>{detailLead.full_name}</h3>
                <div style={{ fontSize: "0.8rem", color: "var(--ag-text-muted)", marginTop: 2 }}>
                  {deriveClientRoleLabel(detailLead)} · Status: {detailLead.status}
                </div>
              </div>
              <button type="button" className="agency-toggle-btn" onClick={() => setDetailLeadId(null)} aria-label="Close">
                <XIcon size={18} />
              </button>
            </div>
            <div className="agency-modal-body">
              <div className="agency-profile-detail-grid">
                <div className="agency-profile-detail-item">
                  <span>Email Address</span>
                  <strong>{detailLead.email || "—"}</strong>
                </div>
                <div className="agency-profile-detail-item">
                  <span>Phone Number</span>
                  <strong>{detailLead.phone || "—"}</strong>
                </div>
                <div className="agency-profile-detail-item">
                  <span>Client Type / Source</span>
                  <strong>{detailLead.source || deriveClientRoleLabel(detailLead)}</strong>
                </div>
                <div className="agency-profile-detail-item">
                  <span>Matchmaking Consent</span>
                  <strong>{detailLead.customer_consent_given ? "Confirmed" : "Not Recorded"}</strong>
                </div>
              </div>

              {detailLead.notes && (
                <div className="agency-profile-detail-item">
                  <span>Lead Notes</span>
                  <strong>{detailLead.notes}</strong>
                </div>
              )}

              <div className="agency-card-head" style={{ marginBottom: 4, marginTop: 6 }}>
                <div>
                  <h4 style={{ margin: 0, fontSize: "0.95rem" }}>
                    Property Requirements ({(detailLead.requirements || []).length})
                  </h4>
                </div>
                <button
                  type="button"
                  className="agency-mini-btn primary"
                  onClick={() => openRequirementModal(detailLead)}
                >
                  + Add Requirement
                </button>
              </div>

              {(detailLead.requirements || []).length === 0 ? (
                <p style={{ color: "var(--ag-text-muted)", fontSize: "0.85rem", margin: 0 }}>
                  No requirements added for this client yet.
                </p>
              ) : (
                <div className="agency-req-list">
                  {(detailLead.requirements || []).map((req) => (
                    <div key={req.id} className="agency-req-item-card">
                      <div className="agency-req-item-top">
                        <div>
                          <strong>
                            {req.transaction_type} · {req.property_type || "Any Property"}
                            {req.bedrooms !== null && req.bedrooms !== undefined ? ` · ${req.bedrooms} BHK` : ""}
                          </strong>
                          <div style={{ fontSize: "0.78rem", color: "var(--ag-text-muted)", marginTop: 2 }}>
                            {[req.preferred_locality, req.city].filter(Boolean).join(", ") || "Any Location"}
                            {" · "}
                            {formatBudgetRange(req.min_budget, req.max_budget)}
                            {req.min_area ? ` · Min ${req.min_area} sqft` : ""}
                          </div>
                        </div>
                        <span className="agency-badge active">{req.status || "Active"}</span>
                      </div>

                      {req.preferred_amenities && req.preferred_amenities.length > 0 && (
                        <div className="agency-match-reasons">
                          {req.preferred_amenities.map((a) => (
                            <span key={a} className="agency-match-reason-tag">
                              {a}
                            </span>
                          ))}
                        </div>
                      )}

                      {req.notes && (
                        <div style={{ fontSize: "0.8rem", color: "var(--ag-text-soft)" }}>{req.notes}</div>
                      )}

                      <div className="agency-inline-actions" style={{ justifyContent: "flex-start", marginTop: 4 }}>
                        <button
                          type="button"
                          className="agency-mini-btn primary"
                          onClick={() => {
                            setDetailLeadId(null);
                            void handleFindMatches(req, detailLead.full_name);
                          }}
                        >
                          Find Matching Properties
                        </button>
                        <button
                          type="button"
                          className="agency-mini-btn"
                          onClick={() => openRequirementModal(detailLead, req)}
                        >
                          Edit Requirement
                        </button>
                        <button
                          type="button"
                          className="agency-mini-btn danger"
                          onClick={() => void handleDeleteRequirement(req)}
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div className="agency-modal-foot">
              <button type="button" className="agency-btn-secondary" onClick={() => openEditLeadModal(detailLead)}>
                Edit Lead
              </button>
              <button type="button" className="agency-btn-action" onClick={() => setDetailLeadId(null)}>
                Done
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal: Add / Edit Client Lead */}
      {isLeadModalOpen && (
        <div className="agency-modal-backdrop" onClick={() => setIsLeadModalOpen(false)}>
          <div className="agency-modal agency-modal-wide" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>{editingLead ? `Edit Lead — ${editingLead.full_name}` : "Add New Client Lead"}</h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setIsLeadModalOpen(false)} aria-label="Close">
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSaveLead}>
              <div className="agency-modal-body">
                {formError && <div className="agency-login-alert">{formError}</div>}

                <div className="agency-form-grid-2">
                  <div className="agency-form-field">
                    <label htmlFor="ag-lead-name">Client Full Name *</label>
                    <input
                      id="ag-lead-name"
                      type="text"
                      className="agency-form-control"
                      placeholder="e.g. Rahul Sharma"
                      value={leadName}
                      onChange={(e) => setLeadName(e.target.value)}
                      required
                    />
                  </div>

                  {!editingLead ? (
                    <div className="agency-form-field">
                      <label htmlFor="ag-lead-client-type">Client Type *</label>
                      <select
                        id="ag-lead-client-type"
                        className="agency-form-control"
                        value={clientType}
                        onChange={(e) => setClientType(e.target.value as "Buyer" | "Tenant")}
                      >
                        <option value="Buyer">Buyer (Purchase)</option>
                        <option value="Tenant">Tenant (Rent / Lease)</option>
                      </select>
                    </div>
                  ) : (
                    <div className="agency-form-field">
                      <label htmlFor="ag-lead-status">Lead Status</label>
                      <select
                        id="ag-lead-status"
                        className="agency-form-control"
                        value={leadStatus}
                        onChange={(e) => setLeadStatus(e.target.value as AgencyLeadStatus)}
                      >
                        {LEAD_STATUSES.map((st) => (
                          <option key={st} value={st}>
                            {st}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}
                </div>

                <div className="agency-form-grid-2">
                  <div className="agency-form-field">
                    <label htmlFor="ag-lead-email">Email Address</label>
                    <input
                      id="ag-lead-email"
                      type="email"
                      className="agency-form-control"
                      placeholder="client@example.com"
                      value={leadEmail}
                      onChange={(e) => setLeadEmail(e.target.value)}
                    />
                  </div>
                  <div className="agency-form-field">
                    <label htmlFor="ag-lead-phone">Phone Number</label>
                    <input
                      id="ag-lead-phone"
                      type="tel"
                      className="agency-form-control"
                      placeholder="+91 98765 43210"
                      value={leadPhone}
                      onChange={(e) => setLeadPhone(e.target.value)}
                    />
                  </div>
                </div>

                {!editingLead && (
                  <>
                    <div className="agency-form-grid-3">
                      <div className="agency-form-field">
                        <label htmlFor="ag-lead-loc">Preferred Location</label>
                        <input
                          id="ag-lead-loc"
                          type="text"
                          className="agency-form-control"
                          placeholder="Locality, City (e.g. Bandra West, Mumbai)"
                          value={leadPrefLocation}
                          onChange={(e) => setLeadPrefLocation(e.target.value)}
                        />
                      </div>
                      <div className="agency-form-field">
                        <label htmlFor="ag-lead-prop-type">Property Type</label>
                        <select
                          id="ag-lead-prop-type"
                          className="agency-form-control"
                          value={leadPropType}
                          onChange={(e) => setLeadPropType(e.target.value)}
                        >
                          {PROPERTY_TYPES.map((pt) => (
                            <option key={pt} value={pt}>
                              {pt}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div className="agency-form-field">
                        <label htmlFor="ag-lead-bhk">BHK Configuration</label>
                        <input
                          id="ag-lead-bhk"
                          type="number"
                          className="agency-form-control"
                          min={0}
                          max={20}
                          value={leadBedrooms}
                          onChange={(e) => setLeadBedrooms(e.target.value)}
                        />
                      </div>
                    </div>

                    <div className="agency-form-grid-2">
                      <div className="agency-form-field">
                        <label htmlFor="ag-lead-min-budget">Min Budget (₹)</label>
                        <input
                          id="ag-lead-min-budget"
                          type="number"
                          className="agency-form-control"
                          min={0}
                          placeholder="Min budget"
                          value={leadMinBudget}
                          onChange={(e) => setLeadMinBudget(e.target.value)}
                        />
                      </div>
                      <div className="agency-form-field">
                        <label htmlFor="ag-lead-max-budget">Max Budget (₹)</label>
                        <input
                          id="ag-lead-max-budget"
                          type="number"
                          className="agency-form-control"
                          min={0}
                          placeholder="Max budget"
                          value={leadMaxBudget}
                          onChange={(e) => setLeadMaxBudget(e.target.value)}
                        />
                      </div>
                    </div>

                    <div className="agency-form-field">
                      <label htmlFor="ag-lead-extra-req">Additional Requirements</label>
                      <input
                        id="ag-lead-extra-req"
                        type="text"
                        className="agency-form-control"
                        placeholder="Facing, floor preference, parking, ready-to-move..."
                        value={leadAdditionalReq}
                        onChange={(e) => setLeadAdditionalReq(e.target.value)}
                      />
                    </div>
                  </>
                )}

                <div className="agency-form-field">
                  <label htmlFor="ag-lead-notes">Lead Notes</label>
                  <textarea
                    id="ag-lead-notes"
                    className="agency-form-textarea"
                    placeholder="Client background, call notes, financing readiness..."
                    value={leadNotes}
                    onChange={(e) => setLeadNotes(e.target.value)}
                  />
                </div>

                <label className="agency-check">
                  <input
                    type="checkbox"
                    checked={consentGiven}
                    onChange={(e) => setConsentGiven(e.target.checked)}
                  />
                  <span>Client consent confirmed for property matchmaking</span>
                </label>
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setIsLeadModalOpen(false)}>
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={formLoading}>
                  {formLoading ? "Saving..." : editingLead ? "Update Client Lead" : "Save Client Lead"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Add / Edit Requirement */}
      {isReqModalOpen && selectedLeadForReq && (
        <div className="agency-modal-backdrop" onClick={() => setIsReqModalOpen(false)}>
          <div className="agency-modal agency-modal-wide" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>
                {editingReq
                  ? `Edit Requirement — ${selectedLeadForReq.full_name}`
                  : `Add Requirement — ${selectedLeadForReq.full_name}`}
              </h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setIsReqModalOpen(false)} aria-label="Close">
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSaveRequirement}>
              <div className="agency-modal-body">
                {formError && <div className="agency-login-alert">{formError}</div>}

                <div className="agency-form-grid-3">
                  <div className="agency-form-field">
                    <label htmlFor="ag-req-tx">Buy or Rent/Lease</label>
                    <select
                      id="ag-req-tx"
                      className="agency-form-control"
                      value={txType}
                      onChange={(e) => setTxType(e.target.value as "Sale" | "Rent" | "Lease")}
                    >
                      <option value="Sale">Buy (Sale)</option>
                      <option value="Rent">Rent</option>
                      <option value="Lease">Lease</option>
                    </select>
                  </div>
                  <div className="agency-form-field">
                    <label htmlFor="ag-req-prop-type">Property Category</label>
                    <select
                      id="ag-req-prop-type"
                      className="agency-form-control"
                      value={propertyType}
                      onChange={(e) => setPropertyType(e.target.value)}
                    >
                      <option value="">Any Property Type</option>
                      {PROPERTY_TYPES.map((pt) => (
                        <option key={pt} value={pt}>
                          {pt}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="agency-form-field">
                    <label htmlFor="ag-req-bhk">BHK Configuration</label>
                    <input
                      id="ag-req-bhk"
                      type="number"
                      className="agency-form-control"
                      min={0}
                      max={20}
                      placeholder="Any"
                      value={bedrooms}
                      onChange={(e) => setBedrooms(e.target.value)}
                    />
                  </div>
                </div>

                <div className="agency-form-grid-2">
                  <div className="agency-form-field">
                    <label htmlFor="ag-req-city">Preferred City</label>
                    <input
                      id="ag-req-city"
                      type="text"
                      className="agency-form-control"
                      placeholder="e.g. Mumbai"
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                    />
                  </div>
                  <div className="agency-form-field">
                    <label htmlFor="ag-req-locality">Preferred Locality / Area</label>
                    <input
                      id="ag-req-locality"
                      type="text"
                      className="agency-form-control"
                      placeholder="e.g. Bandra West"
                      value={locality}
                      onChange={(e) => setLocality(e.target.value)}
                    />
                  </div>
                </div>

                <div className="agency-form-grid-3">
                  <div className="agency-form-field">
                    <label htmlFor="ag-req-min-budget">Min Budget (₹)</label>
                    <input
                      id="ag-req-min-budget"
                      type="number"
                      className="agency-form-control"
                      min={0}
                      value={minBudget}
                      onChange={(e) => setMinBudget(e.target.value)}
                      placeholder="Min ₹"
                    />
                  </div>
                  <div className="agency-form-field">
                    <label htmlFor="ag-req-max-budget">Max Budget (₹)</label>
                    <input
                      id="ag-req-max-budget"
                      type="number"
                      className="agency-form-control"
                      min={0}
                      value={maxBudget}
                      onChange={(e) => setMaxBudget(e.target.value)}
                      placeholder="Max ₹"
                    />
                  </div>
                  <div className="agency-form-field">
                    <label htmlFor="ag-req-min-area">Min Area (sq ft)</label>
                    <input
                      id="ag-req-min-area"
                      type="number"
                      className="agency-form-control"
                      min={0}
                      value={minArea}
                      onChange={(e) => setMinArea(e.target.value)}
                      placeholder="e.g. 1200"
                    />
                  </div>
                </div>

                {editingReq && (
                  <div className="agency-form-field">
                    <label htmlFor="ag-req-status">Requirement Status</label>
                    <select
                      id="ag-req-status"
                      className="agency-form-control"
                      value={reqStatus}
                      onChange={(e) =>
                        setReqStatus(e.target.value as "Active" | "Fulfilled" | "Closed" | "Cancelled")
                      }
                    >
                      <option value="Active">Active</option>
                      <option value="Fulfilled">Fulfilled</option>
                      <option value="Closed">Closed</option>
                      <option value="Cancelled">Cancelled</option>
                    </select>
                  </div>
                )}

                <div className="agency-form-field">
                  <label>Preferred Amenities</label>
                  <div className="agency-amenities-grid">
                    {COMMON_AMENITIES.map((amenity) => {
                      const active = selectedAmenities.includes(amenity);
                      return (
                        <button
                          key={amenity}
                          type="button"
                          className={`agency-amenity-chip ${active ? "selected" : ""}`}
                          onClick={() => toggleAmenity(amenity)}
                        >
                          {active ? "✓ " : "+ "}
                          {amenity}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="agency-form-field">
                  <label htmlFor="ag-req-notes">Additional Preferences</label>
                  <textarea
                    id="ag-req-notes"
                    className="agency-form-textarea"
                    value={reqNotes}
                    onChange={(e) => setReqNotes(e.target.value)}
                    placeholder="Floor preference, furnishing, possession timeline..."
                  />
                </div>
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setIsReqModalOpen(false)}>
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={formLoading}>
                  {formLoading ? "Matching..." : editingReq ? "Update & Find Matches" : "Save & Find Matches"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Confirm Delete Client Lead */}
      {confirmDeleteLead && (
        <div className="agency-modal-backdrop" onClick={() => setConfirmDeleteLead(null)}>
          <div className="agency-modal" onClick={(e) => e.stopPropagation()} style={{ maxWidth: 440 }}>
            <div className="agency-modal-head">
              <h3>Delete Client Lead</h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setConfirmDeleteLead(null)} aria-label="Close">
                <XIcon size={18} />
              </button>
            </div>
            <div className="agency-modal-body">
              <p style={{ margin: 0, fontSize: "0.9rem", color: "var(--ag-text-soft)" }}>
                Are you sure you want to delete <strong>{confirmDeleteLead.full_name}</strong> and its associated requirements?
              </p>
            </div>
            <div className="agency-modal-foot">
              <button type="button" className="agency-btn-secondary" onClick={() => setConfirmDeleteLead(null)}>
                Cancel
              </button>
              <button
                type="button"
                className="agency-btn-action"
                style={{ background: "var(--ag-danger-solid)" }}
                disabled={formLoading}
                onClick={() => void handleDeleteLeadConfirmed()}
              >
                {formLoading ? "Deleting..." : "Delete Lead"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
