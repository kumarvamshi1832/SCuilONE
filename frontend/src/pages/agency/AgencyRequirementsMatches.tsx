import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useOutletContext, useSearchParams } from "react-router-dom";
import type { AgencyActorMeResponse, AgencyNotificationItem } from "../../types/agency";
import { agencyListNotifications } from "../../services/agencyCollaborationService";
import {
  type AgencyBookingPrefillState,
  type TrackedAgencySiteVisit,
  formatApprovalStatusLabel,
  formatDedupedLocation,
  formatIstDateTime,
  isOpenVisitStatus,
  isOwnListingMatch,
  isVisitCompletedStatus,
  mergeOwnSiteVisits,
  parseAgencyUtcTimestamp,
  readAgencyActivityStore,
  upsertTrackedVisit,
} from "../../utils/agencyCollaborationView";
import {
  addAgencyShortlist,
  agencyRequestSiteVisit,
  createAgencyRequirement,
  deleteAgencyRequirement,
  getCrossCompanyMatches,
  listAgencyLeads,
  listAgencyOwnSiteVisits,
  listAgencyRequirements,
  listAgencyShortlists,
  updateAgencyRequirement,
} from "../../services/agencyWorkflowService";
import type {
  AgencyLead,
  AgencyRequirement,
  AgencyRequirementCreateRequest,
  AgencyRequirementUpdateRequest,
  AgencyShortlistRecord,
  CrossCompanyPropertyMatch,
} from "../../types/agencyWorkflow";
import AgencySavedShortlists from "../../components/agency/AgencySavedShortlists";
import { shortlistKey, shortlistedKeyMap } from "../../utils/agencyShortlists";
import {
  COMMON_AMENITIES,
  PROPERTY_TYPES,
  REQUIREMENT_STATUS_OPTIONS,
  extractApiError,
  formatBudgetRange,
  formatMoney,
  formatRequirementDate,
  getRequirementTypeLabel,
} from "../../utils/agencyWorkflowUtils";
import { ShortId } from "../../components/common/ShortId";
import PageHeader from "../../components/common/PageHeader";
import {
  AlertCircleIcon,
  BuildingIcon,
  CheckCircleIcon,
  CheckIcon,
  ClockIcon,
  EditIcon,
  EyeIcon,
  FileTextIcon,
  PlusIcon,
  RefreshIcon,
  SearchIcon,
  TrashIcon,
  XIcon,
} from "../../components/common/SupportPortalIcons";

type RequirementStatusValue = "Active" | "Fulfilled" | "Closed" | "Cancelled";

interface RequirementFormState {
  agency_lead_id: string;
  transaction_type: "Sale" | "Rent" | "Lease";
  property_type: string;
  preferred_locality: string;
  city: string;
  min_budget: string;
  max_budget: string;
  bedrooms: string;
  min_area: string;
  preferred_amenities: string[];
  notes: string;
  status: RequirementStatusValue;
}

const INITIAL_REQUIREMENT_FORM: RequirementFormState = {
  agency_lead_id: "",
  transaction_type: "Sale",
  property_type: "Apartment",
  preferred_locality: "",
  city: "",
  min_budget: "",
  max_budget: "",
  bedrooms: "",
  min_area: "",
  preferred_amenities: [],
  notes: "",
  status: "Active",
};

type MatchWithOptionalImage = CrossCompanyPropertyMatch & {
  image_url?: string | null;
  thumbnail_url?: string | null;
};

function formatLocalDateTimeInput(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(
    date.getMinutes()
  )}`;
}

function getDefaultVisitWindow(): { start: string; end: string } {
  const start = new Date(Date.now() + 24 * 60 * 60 * 1000);
  start.setHours(10, 0, 0, 0);
  const end = new Date(start.getTime() + 60 * 60 * 1000);
  return {
    start: formatLocalDateTimeInput(start),
    end: formatLocalDateTimeInput(end),
  };
}

function mapRequirementBadgeClass(status?: string | null): string {
  const s = (status || "").trim().toLowerCase();
  if (s === "active" || s === "fulfilled" || s === "strong_match" || s === "exact_match") return "active";
  if (s === "cancelled" || s === "closed" || s === "rejected") return "rejected";
  return "pending";
}

export default function AgencyRequirementsMatches() {
  const navigate = useNavigate();
  const outletContext = useOutletContext<{ agencyMe?: AgencyActorMeResponse | null } | null>();
  const agencyMe = outletContext?.agencyMe;
  const agencyId = agencyMe?.agency_id || null;
  // Only a paid agency has listings of its own; the wording follows.
  const hasOwnListings = agencyMe?.operating_mode === "paid_tenant";
  const [searchParams, setSearchParams] = useSearchParams();
  const leadIdParam = searchParams.get("leadId") || "";

  const [requirements, setRequirements] = useState<AgencyRequirement[]>([]);
  const [leads, setLeads] = useState<AgencyLead[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Search & filters & sorting
  const [searchTerm, setSearchTerm] = useState("");
  const [typeFilter, setTypeFilter] = useState<"all" | "Sale" | "Rent" | "Lease">("all");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [sortBy, setSortBy] = useState<"default" | "budget" | "created_at">("created_at");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [openMenuReqId, setOpenMenuReqId] = useState<string | null>(null);

  useEffect(() => {
    if (!openMenuReqId) return;
    const handleClose = () => setOpenMenuReqId(null);
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpenMenuReqId(null);
    };
    window.addEventListener("click", handleClose);
    window.addEventListener("keydown", handleEsc);
    return () => {
      window.removeEventListener("click", handleClose);
      window.removeEventListener("keydown", handleEsc);
    };
  }, [openMenuReqId]);

  // Add / Edit Property Requirement modal
  const [reqModalOpen, setReqModalOpen] = useState(false);
  const [editingRequirement, setEditingRequirement] = useState<AgencyRequirement | null>(null);
  const [reqForm, setReqForm] = useState<RequirementFormState>(INITIAL_REQUIREMENT_FORM);
  const [formError, setFormError] = useState<string | null>(null);
  const [submittingReq, setSubmittingReq] = useState(false);

  // Requirement details & delete modals
  const [viewingRequirement, setViewingRequirement] = useState<AgencyRequirement | null>(null);
  const [deletingRequirement, setDeletingRequirement] = useState<AgencyRequirement | null>(null);
  const [deletingSubmitting, setDeletingSubmitting] = useState(false);

  // Property matching state
  const [selectedMatchRequirement, setSelectedMatchRequirement] = useState<AgencyRequirement | null>(null);
  const [matches, setMatches] = useState<MatchWithOptionalImage[]>([]);
  const [matchesLoading, setMatchesLoading] = useState(false);
  const [matchesError, setMatchesError] = useState<string | null>(null);
  const [shortlistingId, setShortlistingId] = useState<string | null>(null);
  const [shortlistedIds, setShortlistedIds] = useState<Record<string, boolean>>({});
  const [shortlists, setShortlists] = useState<AgencyShortlistRecord[] | null>(null);
  const [shortlistsError, setShortlistsError] = useState<string | null>(null);
  const [loadWarnings, setLoadWarnings] = useState<string[]>([]);
  const savedSectionRef = useRef<HTMLDivElement | null>(null);
  const [matchViewFilter, setMatchViewFilter] = useState<"all" | "shortlisted">("all");
  const matchesSectionRef = useRef<HTMLDivElement | null>(null);
  // State updates land after the next render; these refs stop a second submit in the meantime.
  const shortlistInFlightRef = useRef(false);
  const visitInFlightRef = useRef(false);

  // Schedule Site Visit modal directly from a matched / shortlisted property
  const [visitModalMatch, setVisitModalMatch] = useState<MatchWithOptionalImage | null>(null);
  const [visitLeadId, setVisitLeadId] = useState("");
  const [visitStart, setVisitStart] = useState("");
  const [visitEnd, setVisitEnd] = useState("");
  const [visitNotes, setVisitNotes] = useState("");
  const [visitSubmitting, setVisitSubmitting] = useState(false);
  const [visitFormError, setVisitFormError] = useState<string | null>(null);
  const [scheduledVisitIds, setScheduledVisitIds] = useState<Record<string, string>>({});
  const [trackedVisits, setTrackedVisits] = useState<TrackedAgencySiteVisit[]>([]);
  const [notifications, setNotifications] = useState<AgencyNotificationItem[]>([]);

  const loadShortlists = useCallback(async () => {
    try {
      const res = await listAgencyShortlists();
      const items = res.items || [];
      setShortlists(items);
      setShortlistedIds(shortlistedKeyMap(items));
      setShortlistsError(null);
    } catch (err) {
      // Keep what is already on screen and say the list is out of date.
      setShortlistsError(extractApiError(err, "Saved shortlists could not be loaded."));
    }
  }, []);

  const loadData = useCallback(async (isRefresh = false) => {
    try {
      if (isRefresh) setRefreshing(true);
      else setLoading(true);
      setError(null);

      const warnings: string[] = [];
      const [reqRes, leadsRes, notifRes, , ownVisitRes] = await Promise.all([
        listAgencyRequirements(),
        listAgencyLeads(),
        agencyListNotifications(false).catch((err) => {
          warnings.push(extractApiError(err, "Visit notifications could not be loaded."));
          return { items: [] };
        }),
        loadShortlists(),
        listAgencyOwnSiteVisits().catch((err) => {
          warnings.push(extractApiError(err, "Site visits on your own listings could not be loaded."));
          return null;
        }),
      ]);
      setLoadWarnings(warnings);
      setTrackedVisits(mergeOwnSiteVisits(readAgencyActivityStore(agencyId).visits, ownVisitRes?.items || []));
      setRequirements(reqRes.items || []);
      setLeads(leadsRes.items || []);
      setNotifications(Array.isArray(notifRes?.items) ? notifRes.items : []);
    } catch (err) {
      setError(extractApiError(err, "Failed to load property requirements."));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [agencyId, loadShortlists]);

  useEffect(() => {
    void loadData(false);
  }, [loadData]);

  const leadsById = useMemo(() => {
    const map: Record<string, AgencyLead> = {};
    for (const lead of leads) {
      map[lead.id] = lead;
    }
    return map;
  }, [leads]);

  const summary = useMemo(() => {
    let active = 0;
    let buy = 0;
    let rentLease = 0;
    for (const req of requirements) {
      const status = (req.status || "Active").trim().toLowerCase();
      if (status === "active") active += 1;
      const tx = (req.transaction_type || "").trim().toLowerCase();
      if (tx === "sale" || tx === "buy") buy += 1;
      if (tx === "rent" || tx === "lease") rentLease += 1;
    }
    return {
      total: requirements.length,
      active,
      buy,
      rentLease,
    };
  }, [requirements]);

  const typeCounts = useMemo(() => {
    const counts = { Buy: 0, Rent: 0, Lease: 0 } as Record<"Buy" | "Rent" | "Lease", number>;
    for (const req of requirements) {
      const label = getRequirementTypeLabel(req.transaction_type);
      if (label === "Buy" || label === "Rent" || label === "Lease") counts[label] += 1;
    }
    return counts;
  }, [requirements]);

  const resolveClientName = useCallback(
    (req: AgencyRequirement) => req.lead_name || leadsById[req.agency_lead_id]?.full_name || "Assigned Client",
    [leadsById]
  );


  const filteredRequirements = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    const filtered = requirements.filter((req) => {
      if (leadIdParam && req.agency_lead_id !== leadIdParam) return false;
      if (
        typeFilter !== "all" &&
        getRequirementTypeLabel(req.transaction_type) !== (typeFilter === "Sale" ? "Buy" : typeFilter)
      ) {
        return false;
      }
      if (statusFilter !== "all" && (req.status || "Active").toLowerCase() !== statusFilter.toLowerCase()) {
        return false;
      }
      if (!q) return true;
      const clientName = resolveClientName(req);
      const haystack = [
        req.id,
        `#${req.id.slice(0, 8)}`,
        clientName,
        getRequirementTypeLabel(req.transaction_type),
        req.property_type,
        req.preferred_locality,
        req.city,
        req.status,
        req.notes,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });

    if (sortBy === "default") return filtered;
    const dir = sortDir === "asc" ? 1 : -1;
    return [...filtered].sort((a, b) => {
      if (sortBy === "budget") {
        const aVal = Number(a.max_budget ?? a.min_budget ?? 0) || 0;
        const bVal = Number(b.max_budget ?? b.min_budget ?? 0) || 0;
        return (aVal - bVal) * dir;
      }
      const aTime = parseAgencyUtcTimestamp(a.created_at)?.getTime() ?? 0;
      const bTime = parseAgencyUtcTimestamp(b.created_at)?.getTime() ?? 0;
      return (aTime - bTime) * dir;
    });
  }, [requirements, leadIdParam, typeFilter, statusFilter, searchTerm, resolveClientName, sortBy, sortDir]);

  const openAddModal = () => {
    setEditingRequirement(null);
    setReqForm({
      ...INITIAL_REQUIREMENT_FORM,
      agency_lead_id: leadIdParam && leadsById[leadIdParam] ? leadIdParam : leads[0]?.id || "",
    });
    setFormError(null);
    setReqModalOpen(true);
  };

  const openEditModal = (req: AgencyRequirement) => {
    const normalizedStatus = (
      REQUIREMENT_STATUS_OPTIONS.includes(req.status as RequirementStatusValue) ? req.status : "Active"
    ) as RequirementStatusValue;
    setEditingRequirement(req);
    setReqForm({
      agency_lead_id: req.agency_lead_id,
      transaction_type:
        req.transaction_type === "Rent" || req.transaction_type === "Lease" ? req.transaction_type : "Sale",
      property_type: req.property_type || "Apartment",
      preferred_locality: req.preferred_locality || "",
      city: req.city || "",
      min_budget: req.min_budget !== undefined && req.min_budget !== null ? String(req.min_budget) : "",
      max_budget: req.max_budget !== undefined && req.max_budget !== null ? String(req.max_budget) : "",
      bedrooms: req.bedrooms !== undefined && req.bedrooms !== null ? String(req.bedrooms) : "",
      min_area: req.min_area !== undefined && req.min_area !== null ? String(req.min_area) : "",
      preferred_amenities: Array.isArray(req.preferred_amenities) ? req.preferred_amenities : [],
      notes: req.notes || "",
      status: normalizedStatus,
    });
    setFormError(null);
    setReqModalOpen(true);
  };

  const toggleAmenity = (amenity: string) => {
    setReqForm((prev) => ({
      ...prev,
      preferred_amenities: prev.preferred_amenities.includes(amenity)
        ? prev.preferred_amenities.filter((item) => item !== amenity)
        : [...prev.preferred_amenities, amenity],
    }));
  };

  const handleSaveRequirement = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);

    if (!reqForm.agency_lead_id) {
      setFormError("Please select a client for this property requirement.");
      return;
    }

    const minBudget = reqForm.min_budget.trim() ? Number(reqForm.min_budget) : undefined;
    const maxBudget = reqForm.max_budget.trim() ? Number(reqForm.max_budget) : undefined;
    const bedrooms = reqForm.bedrooms.trim() ? Number(reqForm.bedrooms) : undefined;
    const minArea = reqForm.min_area.trim() ? Number(reqForm.min_area) : undefined;

    if (minBudget !== undefined && (Number.isNaN(minBudget) || minBudget < 0)) {
      setFormError("Minimum budget must be a valid non-negative number.");
      return;
    }
    if (maxBudget !== undefined && (Number.isNaN(maxBudget) || maxBudget < 0)) {
      setFormError("Maximum budget must be a valid non-negative number.");
      return;
    }
    if (minBudget !== undefined && maxBudget !== undefined && maxBudget < minBudget) {
      setFormError("Maximum budget must be greater than or equal to minimum budget.");
      return;
    }

    try {
      setSubmittingReq(true);

      if (editingRequirement) {
        const updatePayload: AgencyRequirementUpdateRequest = {
          transaction_type: reqForm.transaction_type,
          property_type: reqForm.property_type || undefined,
          preferred_locality: reqForm.preferred_locality.trim() || undefined,
          city: reqForm.city.trim() || undefined,
          min_budget: minBudget,
          max_budget: maxBudget,
          bedrooms,
          min_area: minArea,
          preferred_amenities: reqForm.preferred_amenities,
          notes: reqForm.notes.trim() || undefined,
          status: reqForm.status || "Active",
        };
        const updated = await updateAgencyRequirement(editingRequirement.id, updatePayload);
        setFeedback({ type: "success", text: "Property requirement updated." });
        if (selectedMatchRequirement?.id === updated.id) {
          setSelectedMatchRequirement(updated);
        }
      } else {
        const createPayload: AgencyRequirementCreateRequest = {
          agency_lead_id: reqForm.agency_lead_id,
          transaction_type: reqForm.transaction_type,
          property_type: reqForm.property_type || undefined,
          preferred_locality: reqForm.preferred_locality.trim() || undefined,
          city: reqForm.city.trim() || undefined,
          min_budget: minBudget,
          max_budget: maxBudget,
          bedrooms,
          min_area: minArea,
          preferred_amenities: reqForm.preferred_amenities,
          notes: reqForm.notes.trim() || undefined,
        };
        await createAgencyRequirement(createPayload);
        setFeedback({ type: "success", text: "Property requirement created." });
      }

      setReqModalOpen(false);
      await loadData(true);
    } catch (err) {
      setFormError(extractApiError(err, "Failed to save property requirement."));
    } finally {
      setSubmittingReq(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deletingRequirement) return;
    try {
      setDeletingSubmitting(true);
      await deleteAgencyRequirement(deletingRequirement.id);
      setFeedback({ type: "success", text: "Property requirement deleted." });
      if (viewingRequirement?.id === deletingRequirement.id) setViewingRequirement(null);
      if (selectedMatchRequirement?.id === deletingRequirement.id) {
        setSelectedMatchRequirement(null);
        setMatches([]);
      }
      setDeletingRequirement(null);
      await loadData(true);
    } catch (err) {
      setFeedback({ type: "error", text: extractApiError(err, "Failed to delete property requirement.") });
    } finally {
      setDeletingSubmitting(false);
    }
  };

  const handleFindMatches = async (req: AgencyRequirement) => {
    setSelectedMatchRequirement(req);
    setMatchViewFilter("all");
    setMatchesError(null);
    setMatchesLoading(true);
    setMatches([]);

    try {
      const res = await getCrossCompanyMatches(req.id);
      setMatches((res.items || []) as MatchWithOptionalImage[]);
    } catch (err) {
      setMatchesError(extractApiError(err, "Failed to load matching properties."));
    } finally {
      setMatchesLoading(false);
      setTimeout(() => {
        matchesSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 60);
    }
  };

  const handleShortlistProperty = async (match: MatchWithOptionalImage) => {
    if (!selectedMatchRequirement) return;
    if (!match.connection_id && !isOwnListingMatch(match)) {
      setFeedback({
        type: "error",
        text: "Cannot shortlist this property because partner connection metadata is unavailable.",
      });
      return;
    }
    if (shortlistInFlightRef.current) return;

    try {
      shortlistInFlightRef.current = true;
      setShortlistingId(match.property_id);
      await addAgencyShortlist({
        agency_requirement_id: selectedMatchRequirement.id,
        connection_id: match.connection_id || null,
        property_id: match.property_id,
      });
      setShortlistedIds((prev) => ({
        ...prev,
        [shortlistKey(selectedMatchRequirement.id, match.property_id)]: true,
      }));
      void loadShortlists();
      setFeedback({
        type: "success",
        text: `Shortlisted "${match.name || match.property_name || "Property"}" for ${resolveClientName(
          selectedMatchRequirement
        )}. You can now schedule a site visit.`,
      });
    } catch (err) {
      setFeedback({ type: "error", text: extractApiError(err, "Failed to shortlist matching property.") });
    } finally {
      shortlistInFlightRef.current = false;
      setShortlistingId(null);
    }
  };

  const openVisitModalForMatch = (match: MatchWithOptionalImage) => {
    if (!selectedMatchRequirement) return;
    if (!match.connection_id && !isOwnListingMatch(match)) {
      setFeedback({
        type: "error",
        text: "Cannot request a partner site visit because partner connection metadata is unavailable for this listing.",
      });
      return;
    }
    const { start, end } = getDefaultVisitWindow();
    setVisitModalMatch(match);
    setVisitLeadId(selectedMatchRequirement.agency_lead_id);
    setVisitStart(start);
    setVisitEnd(end);
    setVisitNotes("");
    setVisitFormError(null);
  };

  const handleScheduleSiteVisit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!visitModalMatch || !selectedMatchRequirement || visitInFlightRef.current) return;
    setVisitFormError(null);

    const ownListing = isOwnListingMatch(visitModalMatch);
    if (!visitModalMatch.connection_id && !ownListing) {
      setVisitFormError("Partner connection ID is missing for this property.");
      return;
    }
    if (!visitLeadId) {
      setVisitFormError("Please select the associated client lead.");
      return;
    }
    if (!visitStart || !visitEnd) {
      setVisitFormError("Please select both start and end date/time.");
      return;
    }
    const startDate = new Date(visitStart);
    const endDate = new Date(visitEnd);
    if (Number.isNaN(startDate.getTime()) || Number.isNaN(endDate.getTime())) {
      setVisitFormError("Invalid site visit date or time.");
      return;
    }
    if (endDate <= startDate) {
      setVisitFormError("Site visit end time must be after the start time.");
      return;
    }

    try {
      visitInFlightRef.current = true;
      setVisitSubmitting(true);
      const res = await agencyRequestSiteVisit({
        connection_id: visitModalMatch.connection_id || null,
        property_id: visitModalMatch.property_id,
        agency_lead_id: visitLeadId,
        scheduled_start: startDate.toISOString(),
        scheduled_end: endDate.toISOString(),
        notes: visitNotes.trim() || undefined,
      });

      if (!visitModalMatch.connection_id) {
        // Own listing: the server is the record, so read it back instead of tracking it in the browser.
        const own = await listAgencyOwnSiteVisits().catch(() => null);
        if (own) setTrackedVisits(mergeOwnSiteVisits(readAgencyActivityStore(agencyId).visits, own.items || []));
        setScheduledVisitIds((prev) => ({ ...prev, [`${visitLeadId}:${visitModalMatch.property_id}`]: res.id }));
        setVisitModalMatch(null);
        setFeedback({
          type: "success",
          text: `Site visit request #${res.id.slice(0, 8).toUpperCase()} sent to your team for "${
            visitModalMatch.name || visitModalMatch.property_name || "Property"
          }". It is confirmed once your team schedules it in Site Visits.`,
        });
        return;
      }

      const lead = leadsById[visitLeadId];
      const propName = visitModalMatch.name || visitModalMatch.property_name || "Connected Partner Property";
      const propLocation = [visitModalMatch.address, visitModalMatch.city, visitModalMatch.state]
        .filter(Boolean)
        .join(", ");
      const nextTracked = upsertTrackedVisit(agencyId, {
        id: res.id,
        requirementId: selectedMatchRequirement.id,
        propertyId: visitModalMatch.property_id,
        connectionId: visitModalMatch.connection_id,
        propertyName: propName,
        propertyLocation: propLocation,
        companyName:
          visitModalMatch.source_company_name ||
          visitModalMatch.company_name ||
          visitModalMatch.source_agency ||
          "Connected Partner",
        leadId: visitLeadId,
        leadName: lead?.full_name || "Client",
        leadPhone: lead?.phone,
        leadEmail: lead?.email,
        scheduledStart: startDate.toISOString(),
        scheduledEnd: endDate.toISOString(),
        status: res.status || "Scheduled",
        companyApprovalStatus: res.company_approval_status || "Pending",
        agencyFeedback: visitNotes.trim() || undefined,
        updatedAt: new Date().toISOString(),
      });
      setTrackedVisits((prev) => [...prev.filter((v) => v.ownListing), ...nextTracked]);

      const visitKey = `${visitLeadId}:${visitModalMatch.property_id}`;
      setScheduledVisitIds((prev) => ({ ...prev, [visitKey]: res.id }));
      setVisitModalMatch(null);
      setFeedback({
        type: "success",
        text: `Site visit request #${res.id.slice(0, 8).toUpperCase()} sent for "${
          visitModalMatch.name || visitModalMatch.property_name || "Property"
        }" (Company approval: ${res.company_approval_status}).`,
      });
    } catch (err) {
      setVisitFormError(extractApiError(err, "Failed to request site visit."));
    } finally {
      visitInFlightRef.current = false;
      setVisitSubmitting(false);
    }
  };

  const shortlistedMatchCount = useMemo(() => {
    if (!selectedMatchRequirement) return 0;
    return matches.filter((m) => shortlistedIds[`${selectedMatchRequirement.id}:${m.property_id}`]).length;
  }, [matches, selectedMatchRequirement, shortlistedIds]);

  const visibleMatches = useMemo(() => {
    if (!selectedMatchRequirement) return [];
    if (matchViewFilter === "shortlisted") {
      return matches.filter((m) => Boolean(shortlistedIds[`${selectedMatchRequirement.id}:${m.property_id}`]));
    }
    return matches;
  }, [matches, matchViewFilter, selectedMatchRequirement, shortlistedIds]);

  return (
    <div className="agency-workflow-page">
      <PageHeader
        title={<>Requirements &amp; Matches</>}
        subtitle={
          hasOwnListings
            ? "Manage property requirements and discover matching properties from your own listings and connected partners."
            : "Manage property requirements and discover matching properties from authorized connected partners."
        }
        actions={
          <>
            <button
              type="button"
              className="agency-btn-secondary"
              onClick={() => savedSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })}
            >
              <CheckIcon size={15} />
              <span>Saved shortlists{shortlists ? ` (${shortlists.length})` : ""}</span>
            </button>
            <button
              type="button"
              className="agency-btn-secondary"
              onClick={() => void loadData(true)}
              disabled={loading || refreshing}
            >
              <RefreshIcon size={15} />
              <span>{refreshing ? "Refreshing..." : "Refresh"}</span>
            </button>
            <button type="button" className="agency-btn-action" onClick={openAddModal}>
              <PlusIcon size={15} />
              <span>Add Property Requirement</span>
            </button>
          </>
        }
      />

      {/* Page-level alerts */}
      {(feedback || error || loadWarnings.length > 0) && (
        <div className="agency-req-alerts">
          {loadWarnings.map((warning) => (
            <div key={warning} className="agency-alert agency-alert-error" role="alert">
              <div className="agency-alert-content">
                <AlertCircleIcon size={17} />
                <span>{warning}</span>
              </div>
            </div>
          ))}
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
        </div>
      )}

      {/* Requirements */}
      <div className="agency-card">
        <div className="agency-card-head">
          <div>
            <h2 className="agency-card-title">
              Client requirements
              <span className="agency-req-count">
                {filteredRequirements.length === summary.total
                  ? summary.total
                  : `${filteredRequirements.length} of ${summary.total}`}
              </span>
            </h2>
            <p className="agency-card-desc">
              What each client is looking for. Find matches scans{" "}
              {hasOwnListings
                ? "your own listings and the properties your partner companies have shared with you."
                : "properties your partner companies have shared with you."}
            </p>
          </div>
        </div>

        <div className="agency-req-types" role="group" aria-label="Filter by what the client wants">
          {([
            ["all", "All", summary.total],
            ["Sale", "Buy", typeCounts.Buy],
            ["Rent", "Rent", typeCounts.Rent],
            ["Lease", "Lease", typeCounts.Lease],
          ] as const).map(([value, label, count]) => (
            <button
              key={value}
              type="button"
              className={`agency-req-type ${typeFilter === value ? "is-on" : ""}`}
              aria-pressed={typeFilter === value}
              onClick={() => setTypeFilter(value)}
            >
              <span>{label}</span>
              <span className="agency-req-type-n">{count}</span>
            </button>
          ))}
        </div>

        <div className="agency-req-toolbar">
          <div className="agency-req-search">
            <SearchIcon size={15} />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search by client, city, locality, property type or ID"
              aria-label="Search requirements"
            />
          </div>

          {leadIdParam && (
            <button
              type="button"
              className="agency-btn-secondary"
              onClick={() => {
                searchParams.delete("leadId");
                setSearchParams(searchParams);
              }}
            >
              <span>Client: {leadsById[leadIdParam]?.full_name || `#${leadIdParam.slice(0, 8)}`}</span>
              <XIcon size={14} />
            </button>
          )}

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="agency-req-select"
            aria-label="Filter by requirement status"
          >
            <option value="all">Any status</option>
            {REQUIREMENT_STATUS_OPTIONS.map((status) => (
              <option key={status} value={status}>
                {status}
              </option>
            ))}
          </select>

          <select
            value={`${sortBy}:${sortDir}`}
            onChange={(e) => {
              const [col, dir] = e.target.value.split(":") as ["budget" | "created_at", "asc" | "desc"];
              setSortBy(col);
              setSortDir(dir);
            }}
            className="agency-req-select"
            aria-label="Sort requirements"
          >
            <option value="created_at:desc">Newest first</option>
            <option value="created_at:asc">Oldest first</option>
            <option value="budget:desc">Highest budget</option>
            <option value="budget:asc">Lowest budget</option>
          </select>
        </div>

        {loading ? (
          <div className="agency-loading-box">Loading property requirements...</div>
        ) : requirements.length === 0 ? (
          /* F. Requirements Empty State */
          <div className="agency-empty-state">
            <div className="agency-empty-icon">
              <FileTextIcon size={28} />
            </div>
            <h3>No property requirements created yet.</h3>
            <p>
              Create a buyer or tenant requirement to discover matching properties from{" "}
              {hasOwnListings ? "your own listings and your connected partners." : "your connected partners."}
            </p>
            <button type="button" className="agency-btn-action" onClick={openAddModal}>
              <PlusIcon size={15} />
              <span>Add Property Requirement</span>
            </button>
          </div>
        ) : filteredRequirements.length === 0 ? (
          <div className="agency-empty-state">
            <div className="agency-empty-icon">
              <SearchIcon size={26} />
            </div>
            <h3>No requirements match your filters.</h3>
            <p>Adjust your search text or clear active type/status filters.</p>
            <button
              type="button"
              className="agency-btn-secondary"
              onClick={() => {
                setSearchTerm("");
                setTypeFilter("all");
                setStatusFilter("all");
                if (leadIdParam) {
                  searchParams.delete("leadId");
                  setSearchParams(searchParams);
                }
              }}
            >
              Clear Filters
            </button>
          </div>
        ) : (
          <ul className="agency-req-list">
            {filteredRequirements.map((req) => {
              const isMatchSelected = selectedMatchRequirement?.id === req.id;
              const typeLabel = getRequirementTypeLabel(req.transaction_type);
              const locationText = formatDedupedLocation(req.preferred_locality, req.city);
              const isMenuOpen = openMenuReqId === req.id;
              const rawCategory = String(req.property_type || "").trim();
              const category =
                rawCategory && !/^any/i.test(rawCategory) ? rawCategory.toLowerCase() : "property";
              const article = /^[aeiou]/i.test(category) ? "an" : "a";
              const status = req.status || "Active";
              const isActive = status.toLowerCase() === "active";

              return (
                <li
                  key={req.id}
                  className={`agency-req-row${isMatchSelected ? " is-selected" : ""}${isMenuOpen ? " is-menu-open" : ""}${
                    isActive ? "" : " is-inactive"
                  }`}
                >
                  <div className="agency-req-brief">
                    <p className="agency-req-sentence">
                      <button
                        type="button"
                        className="agency-req-client"
                        onClick={() => setViewingRequirement(req)}
                        title="View full requirement"
                      >
                        {resolveClientName(req)}
                      </button>{" "}
                      wants to <span className="agency-req-field">{typeLabel.toLowerCase()}</span>{" "}
                      {article} <span className="agency-req-field">{category}</span>
                      {locationText ? (
                        <>
                          {" "}in <span className="agency-req-field">{locationText}</span>
                        </>
                      ) : (
                        <>, anywhere</>
                      )}
                    </p>
                    <div className="agency-req-meta">
                      {!isActive && (
                        <span className={`agency-badge ${mapRequirementBadgeClass(status)}`}>{status}</span>
                      )}
                      <ShortId id={req.id} titlePrefix="Requirement UUID" />
                      <span className="agency-req-date">Added {formatRequirementDate(req.created_at)}</span>
                    </div>
                  </div>

                  <dl className="agency-req-specs">
                    <div className="agency-req-budget">
                      <dt>Budget</dt>
                      <dd title={formatBudgetRange(req.min_budget, req.max_budget)}>
                        {formatBudgetRange(req.min_budget, req.max_budget)}
                      </dd>
                    </div>
                    <div className="agency-req-size">
                      <dt>Size</dt>
                      <dd>
                        {req.bedrooms ? `${req.bedrooms} BHK` : "Any BHK"}
                        {req.min_area ? <span className="agency-req-spec-sub">{req.min_area}+ sq.ft.</span> : null}
                      </dd>
                    </div>
                  </dl>

                  <div className="agency-req-actions">
                    <button
                      type="button"
                      className={`${isMatchSelected ? "agency-btn-action" : "agency-btn-secondary"} agency-req-find`}
                      onClick={() => void handleFindMatches(req)}
                      aria-pressed={isMatchSelected}
                    >
                      <SearchIcon size={14} />
                      <span>{isMatchSelected ? "Showing matches" : "Find matches"}</span>
                    </button>
                    <div className="agency-overflow-wrap">
                      <button
                        type="button"
                        className="agency-mini-btn agency-req-more"
                        aria-label={`More actions for ${resolveClientName(req)}'s requirement`}
                        aria-expanded={isMenuOpen}
                        aria-haspopup="menu"
                        onClick={(e) => {
                          e.stopPropagation();
                          setOpenMenuReqId((prev) => (prev === req.id ? null : req.id));
                        }}
                      >
                        <span aria-hidden="true">⋯</span>
                      </button>
                      {isMenuOpen && (
                        <div className="agency-overflow-menu" role="menu" onClick={(e) => e.stopPropagation()}>
                          <button
                            type="button"
                            role="menuitem"
                            className="agency-overflow-item"
                            onClick={() => {
                              setOpenMenuReqId(null);
                              setViewingRequirement(req);
                            }}
                          >
                            <EyeIcon size={14} />
                            <span>View details</span>
                          </button>
                          <button
                            type="button"
                            role="menuitem"
                            className="agency-overflow-item"
                            onClick={() => {
                              setOpenMenuReqId(null);
                              openEditModal(req);
                            }}
                          >
                            <EditIcon size={14} />
                            <span>Edit requirement</span>
                          </button>
                          <button
                            type="button"
                            role="menuitem"
                            className="agency-overflow-item danger"
                            onClick={() => {
                              setOpenMenuReqId(null);
                              setDeletingRequirement(req);
                            }}
                          >
                            <TrashIcon size={14} />
                            <span>Delete</span>
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* E. Property Matching Section */}
      {selectedMatchRequirement && (() => {
        const req = selectedMatchRequirement;
        const clientName = resolveClientName(req);
        const reqCategory = String(req.property_type || "").trim();
        const reqLocation = formatDedupedLocation(req.preferred_locality, req.city);
        const budgetMin = Number(req.min_budget) || 0;
        const budgetMax = Number(req.max_budget) || 0;

        return (
        <div ref={matchesSectionRef} className="agency-card agency-matches-panel">
          <div className="agency-card-head agency-mx-head">
            <div>
              <h2 className="agency-card-title">Matches for {clientName}</h2>
              <p className="agency-card-desc">
                {reqCategory && !/^any/i.test(reqCategory) ? reqCategory : "Any property"} to{" "}
                {getRequirementTypeLabel(req.transaction_type).toLowerCase()}
                {reqLocation ? ` in ${reqLocation}` : ", any location"}, budget{" "}
                {formatBudgetRange(req.min_budget, req.max_budget)}
              </p>
            </div>
            <div className="agency-mx-controls">
              <div className="agency-req-types agency-mx-switch" role="group" aria-label="Which matches to show">
                <button
                  type="button"
                  className={`agency-req-type ${matchViewFilter === "all" ? "is-on" : ""}`}
                  aria-pressed={matchViewFilter === "all"}
                  onClick={() => setMatchViewFilter("all")}
                >
                  <span>All</span>
                  <span className="agency-req-type-n">{matches.length}</span>
                </button>
                <button
                  type="button"
                  className={`agency-req-type ${matchViewFilter === "shortlisted" ? "is-on" : ""}`}
                  aria-pressed={matchViewFilter === "shortlisted"}
                  onClick={() => setMatchViewFilter("shortlisted")}
                >
                  <span>Shortlisted</span>
                  <span className="agency-req-type-n">{shortlistedMatchCount}</span>
                </button>
              </div>
              <button
                type="button"
                className="agency-btn-secondary agency-mx-icon-btn"
                onClick={() => void handleFindMatches(req)}
                disabled={matchesLoading}
                aria-label="Search for matches again"
                title="Search for matches again"
              >
                <RefreshIcon size={15} />
              </button>
              <button
                type="button"
                className="agency-btn-secondary agency-mx-icon-btn"
                onClick={() => {
                  setSelectedMatchRequirement(null);
                  setMatches([]);
                }}
                aria-label="Close matches"
                title="Close matches"
              >
                <XIcon size={16} />
              </button>
            </div>
          </div>

          {matchesError && (
            <div className="agency-alert agency-alert-error">
              <div className="agency-alert-content">
                <AlertCircleIcon size={17} />
                <span>{matchesError}</span>
              </div>
            </div>
          )}

          {matchesLoading ? (
            <div className="agency-loading-box">
              {hasOwnListings ? "Searching your listings and your partners'..." : "Searching your partners' listings..."}
            </div>
          ) : matches.length === 0 ? (
            <div className="agency-empty-state">
              <div className="agency-empty-icon">
                <BuildingIcon size={28} />
              </div>
              <h3>Nothing matches {clientName}'s requirement yet</h3>
              <p>
                None of {hasOwnListings ? "your own or your partners'" : "your partners'"} listings fit the location,
                budget, property type or BHK. Widen the requirement, or check back when{" "}
                {hasOwnListings ? "new listings are added." : "partners share new listings."}
              </p>
              <button type="button" className="agency-btn-secondary" onClick={() => openEditModal(req)}>
                Edit requirement
              </button>
            </div>
          ) : matchViewFilter === "shortlisted" && shortlistedMatchCount === 0 ? (
            <div className="agency-empty-state">
              <div className="agency-empty-icon">
                <CheckIcon size={26} />
              </div>
              <h3>Nothing shortlisted yet</h3>
              <p>Shortlist a listing to keep it here for {clientName} and book a site visit.</p>
              <button type="button" className="agency-btn-secondary" onClick={() => setMatchViewFilter("all")}>
                Show all {matches.length} matches
              </button>
            </div>
          ) : (
            <ul className="agency-mx-list">
              {visibleMatches.map((match) => {
                const matchKey = `${req.id}:${match.property_id}`;
                const isShortlisted = Boolean(shortlistedIds[matchKey]);
                const visitKey = `${req.agency_lead_id}:${match.property_id}`;
                const trackedForMatch = trackedVisits.find(
                  (tv) =>
                    tv.propertyId === match.property_id &&
                    (!tv.leadId || tv.leadId === req.agency_lead_id)
                );
                const isOwn = isOwnListingMatch(match);
                const canAct = Boolean(match.connection_id) || isOwn;
                // Own listings take their status from the visit itself; partner notifications never apply to them.
                const latestVisitNotif = isOwn ? undefined : notifications.find(
                  (n) =>
                    n.property_id === match.property_id &&
                    String(n.event_type || "").toLowerCase().includes("visit")
                );
                const notifEvt = String(latestVisitNotif?.event_type || "").toLowerCase();
                const effectiveApproval = notifEvt === "site_visit_approve"
                  ? "Approved"
                  : notifEvt === "site_visit_reject"
                  ? "Rejected"
                  : notifEvt === "site_visit_reschedule"
                  ? "Rescheduled"
                  : formatApprovalStatusLabel(trackedForMatch?.companyApprovalStatus);
                const effectiveStatus =
                  effectiveApproval === "Rejected" && trackedForMatch?.status === "Scheduled"
                    ? "Cancelled"
                    : trackedForMatch?.status || null;
                const isVisitCompleted = isVisitCompletedStatus(effectiveStatus);
                const hasOpenOwnVisit = isOwn && isOpenVisitStatus(trackedForMatch?.status);
                const visitTone = !trackedForMatch
                  ? null
                  : isOwn
                  ? isVisitCompleted
                    ? "done"
                    : trackedForMatch.status === "Requested"
                    ? "waiting"
                    : isOpenVisitStatus(trackedForMatch.status)
                    ? "confirmed"
                    : "failed"
                  : isVisitCompleted
                  ? "done"
                  : effectiveStatus === "Cancelled" || effectiveApproval === "Rejected"
                  ? "failed"
                  : effectiveApproval === "Approved"
                  ? "confirmed"
                  : "waiting";
                const visitLine = !trackedForMatch
                  ? null
                  : visitTone === "done"
                  ? `Visited${trackedForMatch.completedAt ? ` on ${formatIstDateTime(trackedForMatch.completedAt)}` : ""}`
                  : visitTone === "failed"
                  ? !isOwn
                    ? "Site visit cancelled by the company"
                    : trackedForMatch.status === "No-show"
                    ? "Client did not attend the site visit"
                    : `Site visit cancelled${trackedForMatch.cancellationReason ? `: ${trackedForMatch.cancellationReason}` : ""}`
                  : visitTone === "confirmed"
                  ? `Site visit confirmed for ${formatIstDateTime(trackedForMatch.scheduledStart)}`
                  : `Site visit requested for ${formatIstDateTime(trackedForMatch.scheduledStart)}, waiting ${
                      isOwn ? "for your team to confirm" : "on the company"
                    }`;
                const requestedVisitId = scheduledVisitIds[visitKey] || trackedForMatch?.id;
                const imageSrc = match.image_url || match.thumbnail_url || null;
                const propertyName = match.name || match.property_name || "Partner property";
                const location = formatDedupedLocation(match.address, match.city, match.state);
                const partnerName =
                  match.source_company_name || match.company_name || match.source_agency || "a partner";
                const hasScore = typeof match.match_score === "number" && !Number.isNaN(match.match_score);
                const matchKind = match.match_status
                  ? match.match_status.replace(/_/g, " ").replace(/\bmatch\b/i, "").trim().toLowerCase()
                  : "";

                // Where the asking price sits against the client's budget
                const price = Number(match.price) || 0;
                const hasBudget = price > 0 && (budgetMin > 0 || budgetMax > 0);
                const lo = budgetMin > 0 ? budgetMin : 0;
                const hi = budgetMax > 0 ? budgetMax : Math.max(price, lo) * 1.2;
                const span = Math.max(hi, price) * 1.08 - Math.min(lo, price) * 0.92 || 1;
                const origin = Math.min(lo, price) * 0.92;
                const toPos = (v: number) => Math.max(0, Math.min(100, ((v - origin) / span) * 100));
                const fitText = !hasBudget
                  ? null
                  : budgetMax > 0 && price > budgetMax
                  ? `${formatMoney(price - budgetMax, match.currency || "INR")} over budget`
                  : budgetMin > 0 && price < budgetMin
                  ? `${formatMoney(budgetMin - price, match.currency || "INR")} under the minimum`
                  : budgetMax > 0
                  ? `Within budget, ${formatMoney(budgetMax - price, match.currency || "INR")} below the top`
                  : "Within budget";
                const fitTone =
                  budgetMax > 0 && price > budgetMax ? "over" : budgetMin > 0 && price < budgetMin ? "under" : "in";

                // "Transaction: Sale", "City: Hyderabad" → "sale, Hyderabad"
                const reasonWords: string[] = [];
                for (const r of match.match_reasons || []) {
                  const raw = String(r);
                  const value = /budget/i.test(raw) ? "budget" : (raw.includes(":") ? raw.split(":").slice(1).join(":") : raw).trim();
                  const word = /^(sale|rent|lease|apartment|villa|plot|house|office)/i.test(value) ? value.toLowerCase() : value;
                  if (word && !reasonWords.some((w) => w.toLowerCase() === word.toLowerCase())) reasonWords.push(word);
                }
                const reasonText =
                  reasonWords.length > 1
                    ? `${reasonWords.slice(0, -1).join(", ")} and ${reasonWords[reasonWords.length - 1]}`
                    : reasonWords[0] || "";

                const specs = [
                  match.bedrooms ? `${match.bedrooms} BHK` : null,
                  match.area_sqft || match.area ? `${match.area_sqft || match.area} ${match.area_unit || "sq.ft."}` : null,
                  match.status ? String(match.status) : null,
                ].filter(Boolean) as string[];

                return (
                  <li key={match.property_id} className={`agency-mx-card${isShortlisted ? " is-shortlisted" : ""}`}>
                    <div className={`agency-mx-thumb${imageSrc ? "" : " is-empty"}`}>
                      {imageSrc ? (
                        <img src={imageSrc} alt="" />
                      ) : (
                        <BuildingIcon size={22} />
                      )}
                    </div>

                    <div className="agency-mx-body">
                      <div className="agency-mx-top">
                        <div className="agency-mx-heading">
                          <h3 className="agency-mx-title">
                            {propertyName}
                            {match.unit_number ? `, unit ${match.unit_number}` : ""}
                          </h3>
                          <span className={`agency-badge agency-mx-source ${isOwn ? "badge-success" : "badge-info"}`}>
                            {isOwn ? "Your listing" : "Partner listing"}
                          </span>
                          <p className="agency-mx-sub">
                            {match.property_type} for {String(match.listing_type || "sale").toLowerCase()}
                            {location ? ` at ${location}` : ""}. Listed by <strong>{partnerName}</strong>.
                          </p>
                        </div>
                        {hasScore && (
                          <span
                            className="agency-mx-score"
                            title={matchKind ? `${matchKind} match` : undefined}
                            style={{ ["--score" as string]: `${Math.round(match.match_score!)}` }}
                          >
                            <strong>{Math.round(match.match_score!)}%</strong>
                            <span>{matchKind ? `${matchKind} match` : "match"}</span>
                          </span>
                        )}
                      </div>

                      <div className="agency-mx-price-row">
                        <div className="agency-mx-price">{formatMoney(match.price, match.currency || "INR")}</div>
                        {specs.length > 0 && <div className="agency-mx-specs">{specs.join(", ")}</div>}
                      </div>

                      {hasBudget && (
                        <div className={`agency-mx-fit fit-${fitTone}`}>
                          <div
                            className="agency-mx-fit-track"
                            role="img"
                            aria-label={`Asking ${formatMoney(match.price, match.currency || "INR")} against a budget of ${formatBudgetRange(req.min_budget, req.max_budget)}. ${fitText}.`}
                          >
                            <span
                              className="agency-mx-fit-band"
                              style={{ left: `${toPos(lo)}%`, width: `${Math.max(1, toPos(hi) - toPos(lo))}%` }}
                            />
                            <span className="agency-mx-fit-marker" style={{ left: `${toPos(price)}%` }} />
                          </div>
                          <div className="agency-mx-fit-meta">
                            <span>{fitText}</span>
                            <span>Budget {formatBudgetRange(req.min_budget, req.max_budget)}</span>
                          </div>
                        </div>
                      )}

                      {reasonText && (
                        <p className="agency-mx-reasons">
                          <CheckIcon size={13} />
                          <span>Matches on {reasonText}</span>
                        </p>
                      )}

                      {visitLine && (
                        <p className={`agency-mx-visit tone-${visitTone}`}>
                          <span className="agency-mx-visit-dot" aria-hidden="true" />
                          <span>{visitLine}</span>
                          {requestedVisitId && (
                            <Link to="/agency/site-visits" className="agency-inline-link">
                              Open in Site Visits
                            </Link>
                          )}
                        </p>
                      )}

                      <div className="agency-mx-foot">
                        <div className="agency-mx-actions">
                          {isShortlisted ? (
                            <span className="agency-mx-shortlisted">
                              <CheckIcon size={14} />
                              Shortlisted
                            </span>
                          ) : (
                            <button
                              type="button"
                              className="agency-btn-secondary"
                              disabled={!canAct || shortlistingId !== null}
                              onClick={() => void handleShortlistProperty(match)}
                              title={canAct ? undefined : "Partner connection details are missing for this listing."}
                            >
                              {shortlistingId === match.property_id ? "Shortlisting..." : "Shortlist"}
                            </button>
                          )}
                          {!(isVisitCompleted && match.connection_id && trackedForMatch) && (
                            <button
                              type="button"
                              className={isShortlisted && !requestedVisitId ? "agency-btn-action" : "agency-btn-secondary"}
                              disabled={!canAct || hasOpenOwnVisit}
                              onClick={() => openVisitModalForMatch(match)}
                              title={
                                !canAct
                                  ? "Partner connection details are missing for this listing."
                                  : hasOpenOwnVisit
                                  ? "A visit is already open for this client on this property."
                                  : undefined
                              }
                            >
                              <ClockIcon size={15} />
                              <span>
                                {hasOpenOwnVisit
                                  ? trackedForMatch?.status === "Requested"
                                    ? "Visit requested"
                                    : "Visit booked"
                                  : requestedVisitId
                                  ? "Book another visit"
                                  : "Book a site visit"}
                              </span>
                            </button>
                          )}
                          {isVisitCompleted && match.connection_id && trackedForMatch && (
                            <button
                              type="button"
                              className="agency-btn-action"
                              onClick={() => {
                                const lead = leadsById[req.agency_lead_id];
                                const prefill: AgencyBookingPrefillState = {
                                  siteVisitId: trackedForMatch.id,
                                  requirementId: req.id,
                                  propertyId: match.property_id,
                                  connectionId: match.connection_id!,
                                  propertyName,
                                  propertyLocation: location,
                                  companyName: partnerName,
                                  listingType: match.listing_type,
                                  suggestedPrice: match.price ?? undefined,
                                  leadId: req.agency_lead_id,
                                  leadName: lead?.full_name || clientName,
                                  leadPhone: lead?.phone,
                                  leadEmail: lead?.email,
                                  preferredBookingType:
                                    match.listing_type === "Lease"
                                      ? "Lease"
                                      : match.listing_type === "Rent"
                                      ? "Rent"
                                      : "Sale",
                                };
                                navigate("/agency/bookings", { state: { bookingPrefill: prefill } });
                              }}
                            >
                              Book this property
                            </button>
                          )}
                        </div>
                        <ShortId id={match.property_id} prefix="Property" titlePrefix="Property UUID" />
                      </div>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
        );
      })()}

      <div ref={savedSectionRef}>
        <AgencySavedShortlists
          records={shortlists}
          error={shortlistsError}
          loading={loading || refreshing}
          requirements={requirements}
          leadsById={leadsById}
          onOpenMatches={(requirement) => void handleFindMatches(requirement)}
          onRetry={() => void loadShortlists()}
        />
      </div>

      {/* C. Add / Edit Property Requirement Modal */}
      {reqModalOpen && (
        <div className="agency-modal-backdrop" onClick={() => !submittingReq && setReqModalOpen(false)}>
          <div className="agency-modal agency-modal-wide" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <div>
                <h3>{editingRequirement ? "Edit Property Requirement" : "Add Property Requirement"}</h3>
                <p className="agency-card-desc">
                  Specify property category, preferred location, budget range, and preferences for partner matching.
                </p>
              </div>
              <button
                type="button"
                className="agency-icon-close"
                onClick={() => setReqModalOpen(false)}
                disabled={submittingReq}
                aria-label="Close modal"
              >
                <XIcon size={18} />
              </button>
            </div>

            <form onSubmit={handleSaveRequirement}>
              <div className="agency-modal-body">
                {formError && (
                  <div className="agency-alert agency-alert-error">
                    <div className="agency-alert-content">
                      <AlertCircleIcon size={16} />
                      <span>{formError}</span>
                    </div>
                  </div>
                )}

                {leads.length === 0 && !editingRequirement && (
                  <div className="agency-alert agency-alert-error">
                    <div className="agency-alert-content">
                      <AlertCircleIcon size={16} />
                      <span>
                        No clients available yet.{" "}
                        <Link to="/agency/leads" className="agency-inline-link">
                          Create a client on Leads &amp; Clients
                        </Link>{" "}
                        before adding a property requirement.
                      </span>
                    </div>
                  </div>
                )}

                <div className="agency-form-grid-2">
                  <div className="agency-form-field">
                    <label htmlFor="req-client">Associated Client *</label>
                    <select
                      id="req-client"
                      className="agency-form-control"
                      value={reqForm.agency_lead_id}
                      onChange={(e) => setReqForm((p) => ({ ...p, agency_lead_id: e.target.value }))}
                      disabled={Boolean(editingRequirement) || leads.length === 0}
                      required
                    >
                      <option value="">Select client...</option>
                      {leads.map((lead) => (
                        <option key={lead.id} value={lead.id}>
                          {lead.full_name}
                          {lead.phone ? ` (${lead.phone})` : lead.email ? ` (${lead.email})` : ""}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="agency-form-field">
                    <label htmlFor="req-type">Requirement Type *</label>
                    <select
                      id="req-type"
                      className="agency-form-control"
                      value={reqForm.transaction_type}
                      onChange={(e) =>
                        setReqForm((p) => ({
                          ...p,
                          transaction_type: e.target.value as "Sale" | "Rent" | "Lease",
                        }))
                      }
                    >
                      <option value="Sale">Buy</option>
                      <option value="Rent">Rent</option>
                      <option value="Lease">Lease</option>
                    </select>
                  </div>

                  <div className="agency-form-field">
                    <label htmlFor="req-category">Property Category</label>
                    <select
                      id="req-category"
                      className="agency-form-control"
                      value={reqForm.property_type}
                      onChange={(e) => setReqForm((p) => ({ ...p, property_type: e.target.value }))}
                    >
                      {PROPERTY_TYPES.map((type) => (
                        <option key={type} value={type}>
                          {type}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="agency-form-field">
                    <label htmlFor="req-bhk">BHK Configuration</label>
                    <select
                      id="req-bhk"
                      className="agency-form-control"
                      value={reqForm.bedrooms}
                      onChange={(e) => setReqForm((p) => ({ ...p, bedrooms: e.target.value }))}
                    >
                      <option value="">Any BHK</option>
                      <option value="1">1 BHK</option>
                      <option value="2">2 BHK</option>
                      <option value="3">3 BHK</option>
                      <option value="4">4 BHK</option>
                      <option value="5">5+ BHK</option>
                    </select>
                  </div>

                  <div className="agency-form-field">
                    <label htmlFor="req-locality">Preferred Location</label>
                    <input
                      id="req-locality"
                      type="text"
                      className="agency-form-control"
                      value={reqForm.preferred_locality}
                      onChange={(e) => setReqForm((p) => ({ ...p, preferred_locality: e.target.value }))}
                      placeholder="e.g. Indiranagar, Whitefield"
                    />
                  </div>

                  <div className="agency-form-field">
                    <label htmlFor="req-city">City</label>
                    <input
                      id="req-city"
                      type="text"
                      className="agency-form-control"
                      value={reqForm.city}
                      onChange={(e) => setReqForm((p) => ({ ...p, city: e.target.value }))}
                      placeholder="e.g. Bengaluru"
                    />
                  </div>
                </div>

                <div className="agency-form-grid-3">
                  <div className="agency-form-field">
                    <label htmlFor="req-min-budget">Minimum Budget (₹)</label>
                    <input
                      id="req-min-budget"
                      type="number"
                      min="0"
                      className="agency-form-control"
                      value={reqForm.min_budget}
                      onChange={(e) => setReqForm((p) => ({ ...p, min_budget: e.target.value }))}
                      placeholder="e.g. 5000000"
                    />
                  </div>

                  <div className="agency-form-field">
                    <label htmlFor="req-max-budget">Maximum Budget (₹)</label>
                    <input
                      id="req-max-budget"
                      type="number"
                      min="0"
                      className="agency-form-control"
                      value={reqForm.max_budget}
                      onChange={(e) => setReqForm((p) => ({ ...p, max_budget: e.target.value }))}
                      placeholder="e.g. 9500000"
                    />
                  </div>

                  <div className="agency-form-field">
                    <label htmlFor="req-area">Property Area (sq.ft.)</label>
                    <input
                      id="req-area"
                      type="number"
                      min="0"
                      className="agency-form-control"
                      value={reqForm.min_area}
                      onChange={(e) => setReqForm((p) => ({ ...p, min_area: e.target.value }))}
                      placeholder="e.g. 1200"
                    />
                  </div>
                </div>

                {editingRequirement && (
                  <div className="agency-form-field">
                    <label htmlFor="req-status">Requirement Status</label>
                    <select
                      id="req-status"
                      className="agency-form-control"
                      value={reqForm.status}
                      onChange={(e) =>
                        setReqForm((p) => ({
                          ...p,
                          status: e.target.value as RequirementStatusValue,
                        }))
                      }
                    >
                      {REQUIREMENT_STATUS_OPTIONS.map((status) => (
                        <option key={status} value={status}>
                          {status}
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                <div className="agency-form-field">
                  <label>Additional Preferences</label>
                  <div className="agency-amenities-picker">
                    {COMMON_AMENITIES.map((amenity) => {
                      const active = reqForm.preferred_amenities.includes(amenity);
                      return (
                        <button
                          key={amenity}
                          type="button"
                          className={`agency-amenity-chip ${active ? "selected" : ""}`}
                          onClick={() => toggleAmenity(amenity)}
                        >
                          {amenity}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="agency-form-field">
                  <label htmlFor="req-notes">Requirement Description</label>
                  <textarea
                    id="req-notes"
                    rows={3}
                    className="agency-form-control agency-form-textarea"
                    value={reqForm.notes}
                    onChange={(e) => setReqForm((p) => ({ ...p, notes: e.target.value }))}
                    placeholder="Floor preference, facing, move-in timeline, furnishing expectations..."
                  />
                </div>
              </div>

              <div className="agency-modal-foot">
                <button
                  type="button"
                  className="agency-btn-secondary"
                  onClick={() => setReqModalOpen(false)}
                  disabled={submittingReq}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="agency-btn-action"
                  disabled={submittingReq || (!editingRequirement && leads.length === 0)}
                >
                  {submittingReq
                    ? "Saving..."
                    : editingRequirement
                    ? "Save Requirement"
                    : "Create Requirement"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Requirement Details Modal */}
      {viewingRequirement && (
        <div className="agency-modal-backdrop" onClick={() => setViewingRequirement(null)}>
          <div className="agency-modal agency-modal-wide" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <div>
                <h3>Requirement #{viewingRequirement.id.slice(0, 8).toUpperCase()}</h3>
                <p className="agency-card-desc">
                  Client: {resolveClientName(viewingRequirement)} · Revision{" "}
                  {viewingRequirement.revision_number || 1}
                </p>
              </div>
              <button
                type="button"
                className="agency-icon-close"
                onClick={() => setViewingRequirement(null)}
                aria-label="Close modal"
              >
                <XIcon size={18} />
              </button>
            </div>

            <div className="agency-modal-body">
              <div className="agency-detail-grid">
                <div className="agency-detail-item">
                  <span className="agency-detail-label">Requirement Type</span>
                  <strong>{getRequirementTypeLabel(viewingRequirement.transaction_type)}</strong>
                </div>
                <div className="agency-detail-item">
                  <span className="agency-detail-label">Property Category</span>
                  <strong>{viewingRequirement.property_type || "Any Category"}</strong>
                </div>
                <div className="agency-detail-item">
                  <span className="agency-detail-label">Preferred Location</span>
                  <strong>
                    {formatDedupedLocation(viewingRequirement.preferred_locality, viewingRequirement.city) ||
                      "Flexible Location"}
                  </strong>
                </div>
                <div className="agency-detail-item">
                  <span className="agency-detail-label">Budget Range</span>
                  <strong>{formatBudgetRange(viewingRequirement.min_budget, viewingRequirement.max_budget)}</strong>
                </div>
                <div className="agency-detail-item">
                  <span className="agency-detail-label">BHK Configuration</span>
                  <strong>{viewingRequirement.bedrooms ? `${viewingRequirement.bedrooms} BHK` : "Any"}</strong>
                </div>
                <div className="agency-detail-item">
                  <span className="agency-detail-label">Minimum Property Area</span>
                  <strong>
                    {viewingRequirement.min_area ? `${viewingRequirement.min_area} sq.ft.` : "Flexible"}
                  </strong>
                </div>
                <div className="agency-detail-item">
                  <span className="agency-detail-label">Requirement Status</span>
                  <strong>{viewingRequirement.status || "Active"}</strong>
                </div>
                <div className="agency-detail-item">
                  <span className="agency-detail-label">Created Date</span>
                  <strong>{formatRequirementDate(viewingRequirement.created_at)}</strong>
                </div>
              </div>

              {viewingRequirement.preferred_amenities && viewingRequirement.preferred_amenities.length > 0 && (
                <div className="agency-detail-section">
                  <span className="agency-detail-label">Additional Preferences</span>
                  <div className="agency-match-reasons">
                    {viewingRequirement.preferred_amenities.map((amenity) => (
                      <span key={amenity} className="agency-match-reason-tag">
                        {amenity}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              <div className="agency-detail-section">
                <span className="agency-detail-label">Requirement Description</span>
                <p className="agency-detail-notes">
                  {viewingRequirement.notes || "No additional requirement notes added."}
                </p>
              </div>
            </div>

            <div className="agency-modal-foot">
              <button
                type="button"
                className="agency-btn-secondary"
                onClick={() => {
                  const target = viewingRequirement;
                  setViewingRequirement(null);
                  openEditModal(target);
                }}
              >
                Edit Requirement
              </button>
              <button
                type="button"
                className="agency-btn-action"
                onClick={() => {
                  const target = viewingRequirement;
                  setViewingRequirement(null);
                  void handleFindMatches(target);
                }}
              >
                Find Matches
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Delete Requirement Modal */}
      {deletingRequirement && (
        <div className="agency-modal-backdrop" onClick={() => !deletingSubmitting && setDeletingRequirement(null)}>
          <div className="agency-modal agency-modal-sm" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Delete Property Requirement</h3>
              <button
                type="button"
                className="agency-icon-close"
                onClick={() => setDeletingRequirement(null)}
                disabled={deletingSubmitting}
                aria-label="Close modal"
              >
                <XIcon size={18} />
              </button>
            </div>
            <div className="agency-modal-body">
              <p className="agency-confirm-text">
                Are you sure you want to delete requirement{" "}
                <ShortId id={deletingRequirement.id} titlePrefix="Requirement UUID" /> for{" "}
                <strong>{resolveClientName(deletingRequirement)}</strong>? This action cannot be undone.
              </p>
            </div>
            <div className="agency-modal-foot">
              <button
                type="button"
                className="agency-btn-secondary"
                onClick={() => setDeletingRequirement(null)}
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
                {deletingSubmitting ? "Deleting..." : "Delete Requirement"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Schedule Site Visit Modal */}
      {visitModalMatch && selectedMatchRequirement && (
        <div className="agency-modal-backdrop" onClick={() => !visitSubmitting && setVisitModalMatch(null)}>
          <div className="agency-modal" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <div>
                <h3>Schedule Site Visit</h3>
                <p className="agency-card-desc">
                  {isOwnListingMatch(visitModalMatch)
                    ? "Send your team a site visit request for"
                    : "Request a site visit with partner confirmation for"}{" "}
                  <strong>{visitModalMatch.name || visitModalMatch.property_name || "Property"}</strong>.
                </p>
              </div>
              <button
                type="button"
                className="agency-icon-close"
                onClick={() => setVisitModalMatch(null)}
                disabled={visitSubmitting}
                aria-label="Close modal"
              >
                <XIcon size={18} />
              </button>
            </div>

            <form onSubmit={handleScheduleSiteVisit}>
              <div className="agency-modal-body">
                {visitFormError && (
                  <div className="agency-alert agency-alert-error">
                    <div className="agency-alert-content">
                      <AlertCircleIcon size={16} />
                      <span>{visitFormError}</span>
                    </div>
                  </div>
                )}

                <div className="agency-detail-grid" style={{ marginBottom: 14 }}>
                  <div className="agency-detail-item">
                    <span className="agency-detail-label">Property</span>
                    <strong>{visitModalMatch.name || visitModalMatch.property_name || "Partner Property"}</strong>
                  </div>
                  <div className="agency-detail-item">
                    <span className="agency-detail-label">
                      {isOwnListingMatch(visitModalMatch) ? "Your Listing" : "Partner Company"}
                    </span>
                    <strong>
                      {visitModalMatch.source_company_name || visitModalMatch.company_name || visitModalMatch.source_agency || "Connected Partner"}
                    </strong>
                  </div>
                </div>

                <div className="agency-form-field">
                  <label htmlFor="visit-client">Associated Client *</label>
                  <select
                    id="visit-client"
                    className="agency-form-control"
                    value={visitLeadId}
                    onChange={(e) => setVisitLeadId(e.target.value)}
                    disabled={visitSubmitting}
                    required
                  >
                    <option value="">Select client lead...</option>
                    {leads.map((lead) => (
                      <option key={lead.id} value={lead.id}>
                        {lead.full_name}
                        {lead.phone ? ` (${lead.phone})` : lead.email ? ` (${lead.email})` : ""}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="agency-form-grid-2">
                  <div className="agency-form-field">
                    <label htmlFor="visit-start">Visit Start Date &amp; Time *</label>
                    <input
                      id="visit-start"
                      type="datetime-local"
                      className="agency-form-control"
                      value={visitStart}
                      onChange={(e) => setVisitStart(e.target.value)}
                      disabled={visitSubmitting}
                      required
                    />
                  </div>
                  <div className="agency-form-field">
                    <label htmlFor="visit-end">Visit End Date &amp; Time *</label>
                    <input
                      id="visit-end"
                      type="datetime-local"
                      className="agency-form-control"
                      value={visitEnd}
                      onChange={(e) => setVisitEnd(e.target.value)}
                      disabled={visitSubmitting}
                      required
                    />
                  </div>
                </div>

                <div className="agency-form-field">
                  <label htmlFor="visit-notes">Visit Notes / Client Requests</label>
                  <textarea
                    id="visit-notes"
                    rows={3}
                    className="agency-form-textarea"
                    placeholder="Preferred instructions or client preferences for this site visit..."
                    value={visitNotes}
                    onChange={(e) => setVisitNotes(e.target.value)}
                    disabled={visitSubmitting}
                  />
                </div>
              </div>

              <div className="agency-modal-foot">
                <button
                  type="button"
                  className="agency-btn-secondary"
                  onClick={() => setVisitModalMatch(null)}
                  disabled={visitSubmitting}
                >
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={visitSubmitting}>
                  {visitSubmitting ? "Sending Request..." : "Request Site Visit"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
