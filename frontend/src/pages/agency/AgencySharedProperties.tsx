import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useOutletContext, useSearchParams } from "react-router-dom";
import PageHeader from "../../components/common/PageHeader";
import {
  agencyListSharedProperties,
  agencyListConnections,
} from "../../services/agencyCollaborationService";
import {
  listAgencyLeads,
  agencyRequestSiteVisit,
  agencySubmitOffer,
  agencySubmitSaleBookingRequest,
  agencySubmitRentalBookingRequest,
} from "../../services/agencyWorkflowService";
import {
  hasDedicatedAgencyToken,
  hasPaidAgencyCrmSession,
} from "../../services/agencyAuthService";
import { verifyExistingSession } from "../../services/authSession";
import { getEffectiveResources } from "../../services/subscriptionService";
import type {
  AgencyActorMeResponse,
  AgencySharedProperty,
  CompanyAgencyConnection,
} from "../../types/agency";
import type { AgencyLead } from "../../types/agencyWorkflow";
import {
  formatPropertyLocation,
  formatWorkflowApiError,
  readAgencyActivityStore,
  upsertTrackedBookingRequest,
  upsertTrackedOffer,
  upsertTrackedVisit,
} from "../../utils/agencyCollaborationView";
import { resolveModulePermissions } from "../../utils/modulePermissions";
import {
  evaluateOwnPropertiesAccess,
  type OwnPropertiesAccessResult,
} from "../../utils/agencyOwnPropertiesAccess";
import AgencyOwnPropertiesTab from "../../components/agency/AgencyOwnPropertiesTab";
import AgencyLiveIndicator from "../../components/agency/AgencyLiveIndicator";
import { AGENCY_ACTIVITY_EVENT, useLiveRefresh } from "../../hooks/useLiveRefresh";
import { isSharedPropertyAvailable } from "../../utils/agencyDashboardInsights";
import AgencyBuyerDetailsFields, {
  EMPTY_BUYER_DETAILS,
  buyerDetailsFromLead,
  buyerDetailsPayload,
  validateBuyerDetails,
  type BuyerDetails,
} from "../../components/agency/AgencyBuyerDetailsFields";
import {
  BuildingIcon,
  HomeIcon,
  SearchIcon,
  RefreshIcon,
  AlertCircleIcon,
  CheckCircleIcon,
  ClockIcon,
  ReceiptIcon,
  CreditCardIcon,
  XIcon,
} from "../../components/common/SupportPortalIcons";

function toLocalInputValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(
    date.getMinutes()
  )}`;
}

function defaultVisitDateRange(): { start: string; end: string } {
  const start = new Date(Date.now() + 24 * 60 * 60 * 1000);
  start.setHours(10, 0, 0, 0);
  const end = new Date(start.getTime() + 60 * 60 * 1000);
  return { start: toLocalInputValue(start), end: toLocalInputValue(end) };
}

const DENIED_OWN_ACCESS: OwnPropertiesAccessResult = {
  allowed: false,
  verifiedTenantId: null,
  permissions: { view: false, create: false, update: false, delete: false },
  reason: null,
};

export default function AgencySharedProperties() {
  const outletContext = useOutletContext<{ agencyMe?: AgencyActorMeResponse | null } | null>();
  const agencyMe = outletContext?.agencyMe;
  const [searchParams, setSearchParams] = useSearchParams();
  const [activeTab, setActiveTab] = useState<"shared" | "own">("shared");
  const [ownAccess, setOwnAccess] = useState<OwnPropertiesAccessResult>(DENIED_OWN_ACCESS);

  const [properties, setProperties] = useState<AgencySharedProperty[]>([]);
  const [connections, setConnections] = useState<CompanyAgencyConnection[]>([]);
  const [leads, setLeads] = useState<AgencyLead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Filters
  const [companyFilter, setCompanyFilter] = useState("");
  const [listingTypeFilter, setListingTypeFilter] = useState("");
  const [cityFilter, setCityFilter] = useState("");

  // Modals state
  const [visitModalProp, setVisitModalProp] = useState<AgencySharedProperty | null>(null);
  const [offerModalProp, setOfferModalProp] = useState<AgencySharedProperty | null>(null);
  const [bookingModalProp, setBookingModalProp] = useState<AgencySharedProperty | null>(null);

  // Modal forms
  const [selectedLeadId, setSelectedLeadId] = useState("");
  const [actionLoading, setActionLoading] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  // Site Visit Fields
  const [visitStart, setVisitStart] = useState("");
  const [visitEnd, setVisitEnd] = useState("");
  const [visitNotes, setVisitNotes] = useState("");

  // Offer Fields
  const [offeredPrice, setOfferedPrice] = useState("");
  const [offerTerms, setOfferTerms] = useState("");

  // Booking Fields
  const [proposedPrice, setProposedPrice] = useState("");
  const [bookingAmount, setBookingAmount] = useState("");
  const [proposedRent, setProposedRent] = useState("");
  const [proposedDeposit, setProposedDeposit] = useState("");
  const [durationMonths, setDurationMonths] = useState(11);
  const [consentConfirmed, setConsentConfirmed] = useState(true);
  const [saleBuyer, setSaleBuyer] = useState<BuyerDetails>(EMPTY_BUYER_DETAILS);
  const buyerFilledForLeadRef = useRef<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [propsRes, connsRes, leadsRes] = await Promise.all([
        agencyListSharedProperties({
          company_tenant_id: companyFilter || undefined,
          listing_type: listingTypeFilter || undefined,
          city: cityFilter || undefined,
        }),
        agencyListConnections().catch(() => ({ items: [] })),
        listAgencyLeads().catch(() => ({ items: [] })),
      ]);
      setProperties(propsRes.items || []);
      setConnections(connsRes.items || []);
      setLeads(leadsRes.items || []);
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to load shared inventory.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [companyFilter, listingTypeFilter, cityFilter]);

  // Keep availability current: a unit another agency or the company just booked must
  // drop out of this list without a manual reload. Only the property list is re-read
  // (one request), with the filters on screen, and never while a form is open.
  const liveFiltersRef = useRef({ companyFilter, listingTypeFilter, cityFilter });
  liveFiltersRef.current = { companyFilter, listingTypeFilter, cityFilter };
  const refreshSharedInventory = useCallback(async () => {
    const asked = liveFiltersRef.current;
    const res = await agencyListSharedProperties({
      company_tenant_id: asked.companyFilter || undefined,
      listing_type: asked.listingTypeFilter || undefined,
      city: asked.cityFilter || undefined,
    });
    const now = liveFiltersRef.current;
    if (
      now.companyFilter !== asked.companyFilter ||
      now.listingTypeFilter !== asked.listingTypeFilter ||
      now.cityFilter !== asked.cityFilter
    ) {
      return; // Filters changed meanwhile; the effect above loads the right list.
    }
    setProperties(res.items || []);
  }, []);
  const liveRefreshPaused = Boolean(visitModalProp || offerModalProp || bookingModalProp) || actionLoading;
  const live = useLiveRefresh(refreshSharedInventory, {
    intervalMs: 60000,
    events: [AGENCY_ACTIVITY_EVENT],
    enabled: activeTab === "shared" && !loading && !liveRefreshPaused,
  });
  const markInventorySynced = live.markSynced;
  useEffect(() => {
    if (!loading && !error) markInventorySynced();
  }, [loading, error, markInventorySynced]);

  useEffect(() => {
    let active = true;
    const isDedicatedToken = hasDedicatedAgencyToken();
    const isPaidCrm = hasPaidAgencyCrmSession();

    if (
      isDedicatedToken ||
      !isPaidCrm ||
      agencyMe?.operating_mode !== "paid_tenant" ||
      agencyMe?.role !== "agency_owner" ||
      !agencyMe?.tenant_id
    ) {
      setOwnAccess(DENIED_OWN_ACCESS);
      setActiveTab("shared");
      return;
    }

    const verifyAccess = async () => {
      try {
        const [sessionRes, resourcesRes] = await Promise.all([
          verifyExistingSession(),
          getEffectiveResources().catch(() => null),
        ]);
        if (!active) return;

        const verifiedSession =
          sessionRes.status === "authenticated" ? sessionRes.session : null;
        const propertyPermissions = resolveModulePermissions("property");
        const evaluated = evaluateOwnPropertiesAccess({
          agencyMe,
          hasDedicatedToken: hasDedicatedAgencyToken(),
          hasPaidCrmSession: hasPaidAgencyCrmSession(),
          verifiedSession,
          effectiveResources: resourcesRes,
          propertyPermissions,
        });

        setOwnAccess(evaluated);
        if (!evaluated.allowed) {
          setActiveTab("shared");
        } else if (searchParams.get("tab") === "own") {
          setActiveTab("own");
        }
      } catch {
        if (!active) return;
        setOwnAccess(DENIED_OWN_ACCESS);
        setActiveTab("shared");
      }
    };

    void verifyAccess();
    return () => {
      active = false;
    };
  }, [
    agencyMe?.agency_id,
    agencyMe?.operating_mode,
    agencyMe?.tenant_id,
    agencyMe?.role,
    agencyMe?.can_manage_independent_crm,
    searchParams,
  ]);

  const handleTabChange = (nextTab: "shared" | "own") => {
    if (nextTab === "own" && (!ownAccess.allowed || !ownAccess.verifiedTenantId)) {
      return;
    }
    setActiveTab(nextTab);
    const nextParams = new URLSearchParams(searchParams);
    if (nextTab === "own") {
      nextParams.set("tab", "own");
    } else {
      nextParams.delete("tab");
    }
    setSearchParams(nextParams, { replace: true });
  };

  const showToast = (msg: string) => {
    setNotice(msg);
    setTimeout(() => setNotice(null), 5000);
  };

  const resolveActiveConnectionId = (prop: AgencySharedProperty): string | null => {
    if (prop.connection_id) return prop.connection_id;
    const active = connections.find(
      (c) => c.company_tenant_id === (prop.company_tenant_id || prop.source_company_tenant_id) && c.status === "Active"
    );
    return active?.id || null;
  };

  const handleRequestSiteVisit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!visitModalProp || !selectedLeadId || !visitStart || !visitEnd) {
      setActionError("Please select a client lead and valid visit time interval.");
      return;
    }
    const connId = resolveActiveConnectionId(visitModalProp);
    if (!connId) {
      setActionError("Could not resolve an Active company connection for this property.");
      return;
    }
    setActionLoading(true);
    setActionError(null);
    try {
      const startIso = new Date(visitStart).toISOString();
      const endIso = new Date(visitEnd).toISOString();
      const res = await agencyRequestSiteVisit({
        connection_id: connId,
        property_id: visitModalProp.property_id || visitModalProp.id,
        agency_lead_id: selectedLeadId,
        scheduled_start: startIso,
        scheduled_end: endIso,
        notes: visitNotes || undefined,
      });
      const lead = leads.find((l) => l.id === selectedLeadId);
      upsertTrackedVisit(agencyMe?.agency_id, {
        id: res.id,
        propertyId: visitModalProp.property_id || visitModalProp.id,
        connectionId: connId,
        propertyName: visitModalProp.name,
        propertyLocation: formatPropertyLocation(visitModalProp),
        companyName: visitModalProp.company_name || visitModalProp.source_company_name || "Connected Company",
        leadId: selectedLeadId,
        leadName: lead?.full_name || "Client",
        leadPhone: lead?.phone,
        leadEmail: lead?.email,
        scheduledStart: startIso,
        scheduledEnd: endIso,
        status: res.status || "Scheduled",
        companyApprovalStatus: res.company_approval_status || "Pending",
        agencyFeedback: visitNotes || undefined,
        updatedAt: new Date().toISOString(),
      });
      setVisitModalProp(null);
      showToast(
        `Site visit #${res.id.slice(0, 8).toUpperCase()} requested for ${visitModalProp.name} (${res.company_approval_status}).`
      );
    } catch (err: any) {
      setActionError(formatWorkflowApiError(err, "Failed to request site visit."));
    } finally {
      setActionLoading(false);
    }
  };

  const handleSubmitOffer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!offerModalProp || !selectedLeadId || !offeredPrice) {
      setActionError("Please select a client lead and specify the offer amount.");
      return;
    }
    const connId = resolveActiveConnectionId(offerModalProp);
    if (!connId) {
      setActionError("Could not resolve an Active company connection for this property.");
      return;
    }
    setActionLoading(true);
    setActionError(null);
    try {
      const freq = offerModalProp.listing_type === "Sale" ? "One-Time" : "Monthly";
      const res = await agencySubmitOffer({
        connection_id: connId,
        property_id: offerModalProp.property_id || offerModalProp.id,
        agency_lead_id: selectedLeadId,
        offered_price: Number(offeredPrice),
        price_frequency: freq,
        terms: offerTerms || undefined,
      });
      const lead = leads.find((l) => l.id === selectedLeadId);
      const nowIso = new Date().toISOString();
      upsertTrackedOffer(agencyMe?.agency_id, {
        id: res.id,
        propertyId: offerModalProp.property_id || offerModalProp.id,
        connectionId: connId,
        propertyName: offerModalProp.name,
        propertyLocation: formatPropertyLocation(offerModalProp),
        companyName: offerModalProp.company_name || offerModalProp.source_company_name || "Connected Company",
        leadId: selectedLeadId,
        leadName: lead?.full_name || "Client",
        offeredPrice: String(res.offered_price),
        priceFrequency: freq,
        status: res.status || "Pending",
        terms: offerTerms || undefined,
        createdAt: nowIso,
        updatedAt: nowIso,
      });
      setOfferModalProp(null);
      showToast(`Offer #${res.id.slice(0, 8).toUpperCase()} submitted for ${offerModalProp.name} (${res.status}).`);
    } catch (err: any) {
      setActionError(formatWorkflowApiError(err, "Failed to submit offer."));
    } finally {
      setActionLoading(false);
    }
  };

  // Pre-fill the buyer's details once per chosen lead; the agent can correct them before sending.
  useEffect(() => {
    if (!bookingModalProp || !selectedLeadId) {
      buyerFilledForLeadRef.current = null;
      setSaleBuyer(EMPTY_BUYER_DETAILS);
      return;
    }
    if (buyerFilledForLeadRef.current === selectedLeadId) return;
    const lead = leads.find((l) => l.id === selectedLeadId);
    if (!lead) return;
    buyerFilledForLeadRef.current = selectedLeadId;
    setSaleBuyer(buyerDetailsFromLead(lead));
  }, [bookingModalProp, selectedLeadId, leads]);

  // Only properties whose live status is "Available" can be shared. Booked / Reserved / Sold /
  // Rented / Leased / Inactive rows are dropped from the fetched list before anything renders.
  const availableProperties = useMemo(
    () => properties.filter((p) => isSharedPropertyAvailable(p.status)),
    [properties]
  );
  const hiddenUnavailableCount = properties.length - availableProperties.length;

  const saleBuyerError = useMemo(
    () =>
      bookingModalProp?.listing_type === "Sale" && selectedLeadId
        ? validateBuyerDetails(saleBuyer, { emails: [agencyMe?.email] })
        : null,
    [bookingModalProp, selectedLeadId, saleBuyer, agencyMe?.email]
  );

  const handleSubmitBooking = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!bookingModalProp || !selectedLeadId) {
      setActionError("Please select a client lead.");
      return;
    }
    if (String(bookingModalProp.status || "").toLowerCase() !== "available") {
      setActionError(
        `This property is currently "${bookingModalProp.status}" and cannot accept new booking requests.`
      );
      return;
    }
    if (bookingModalProp.listing_type === "Sale") {
      const buyerError = validateBuyerDetails(saleBuyer, { emails: [agencyMe?.email] });
      if (buyerError) {
        setActionError(buyerError);
        return;
      }
    }
    if (!consentConfirmed) {
      setActionError("Please confirm client consent before submitting this booking request.");
      return;
    }
    const connId = resolveActiveConnectionId(bookingModalProp);
    if (!connId) {
      setActionError("Could not resolve an Active company connection for this property.");
      return;
    }
    const propId = bookingModalProp.property_id || bookingModalProp.id;
    const existingDup = readAgencyActivityStore(agencyMe?.agency_id).bookings.find(
      (b) =>
        b.propertyId === propId &&
        b.leadId === selectedLeadId &&
        !["rejected", "cancelled", "expired"].includes(String(b.status || "").toLowerCase())
    );
    if (existingDup) {
      setActionError(
        `An active ${existingDup.kind} booking request (#${existingDup.id.slice(0, 8).toUpperCase()}) already exists for this client and property (${existingDup.status}).`
      );
      return;
    }

    setActionLoading(true);
    setActionError(null);
    try {
      const lead = leads.find((l) => l.id === selectedLeadId);
      const nowIso = new Date().toISOString();
      const location = formatPropertyLocation(bookingModalProp);

      if (bookingModalProp.listing_type === "Sale") {
        const numericProposed = Number(proposedPrice);
        const numericProvisionalToken = Number(bookingAmount);
        if (!proposedPrice || !Number.isFinite(numericProposed) || numericProposed <= 0) {
          setActionError("Please enter a valid proposed total price greater than zero.");
          setActionLoading(false);
          return;
        }
        if (!bookingAmount || !Number.isFinite(numericProvisionalToken) || numericProvisionalToken <= 0) {
          setActionError("Please enter a provisional booking token greater than zero per existing backend submission rules.");
          setActionLoading(false);
          return;
        }
        if (numericProvisionalToken > numericProposed) {
          setActionError("Provisional booking token amount cannot exceed proposed total price.");
          setActionLoading(false);
          return;
        }
        const res = await agencySubmitSaleBookingRequest({
          connection_id: connId,
          property_id: propId,
          agency_lead_id: selectedLeadId,
          proposed_price: numericProposed,
          booking_amount: numericProvisionalToken,
          customer_consent_confirmed: consentConfirmed,
          ...buyerDetailsPayload(saleBuyer),
        });
        upsertTrackedBookingRequest(agencyMe?.agency_id, {
          id: res.id,
          kind: "Sale",
          propertyId: propId,
          propertyName: bookingModalProp.name,
          propertyLocation: location,
          connectionId: connId,
          leadId: selectedLeadId,
          leadName: res.customer_name || saleBuyer.name.trim() || lead?.full_name || "Client",
          amount: String(proposedPrice),
          provisionalBookingAmount: String(bookingAmount),
          bookingTokenAmount: undefined,
          isTokenCompanyConfirmed: false,
          status: res.status || "Requested",
          agreementStatus: "Pending Signature",
          paymentStatus: "Pending Company Approval",
          submittedAt: nowIso,
          updatedAt: nowIso,
        });
        showToast(
          `Sale booking request #${res.id.slice(0, 8).toUpperCase()} submitted for ${bookingModalProp.name} (${res.status}). Final booking token will be confirmed by the company during approval.`
        );
      } else {
        if (!proposedRent) {
          setActionError("Please specify monthly rent.");
          setActionLoading(false);
          return;
        }
        const bType = bookingModalProp.listing_type === "Lease" ? "Lease" : "Rent";
        const res = await agencySubmitRentalBookingRequest({
          connection_id: connId,
          property_id: propId,
          agency_lead_id: selectedLeadId,
          booking_type: bType,
          proposed_rent_amount: Number(proposedRent),
          proposed_deposit_amount: Number(proposedDeposit || 0),
          duration_months: durationMonths,
        });
        upsertTrackedBookingRequest(agencyMe?.agency_id, {
          id: res.id,
          kind: bType,
          propertyId: propId,
          propertyName: bookingModalProp.name,
          propertyLocation: location,
          connectionId: connId,
          leadId: selectedLeadId,
          leadName: lead?.full_name || "Client",
          amount: String(proposedRent),
          status: res.status || "Requested",
          submittedAt: nowIso,
          updatedAt: nowIso,
        });
        showToast(
          `${bType} booking request #${res.id.slice(0, 8).toUpperCase()} submitted for ${bookingModalProp.name} (${res.status}).`
        );
      }
      setBookingModalProp(null);
    } catch (err: any) {
      setActionError(formatWorkflowApiError(err, "Failed to submit booking request."));
    } finally {
      setActionLoading(false);
    }
  };

  return (
    <div className="ag-page">
      {/* Header */}
      <PageHeader
        title={activeTab === "own" && ownAccess.allowed ? "Own Agency Properties" : "Shared Property Inventory"}
        subtitle={
          activeTab === "own" && ownAccess.allowed
            ? "Manage direct listings and owner-mandated properties owned by your Paid Agency workspace."
            : "Direct access to authorized inventory shared by connected companies. Request visits, submit offers, or book units."
        }
        actions={
          activeTab === "shared" || !ownAccess.allowed ? (
            <button
              type="button"
              className="agency-btn-secondary"
              onClick={() => void loadData()}
            >
              <RefreshIcon size={14} />
              <span>Refresh</span>
            </button>
          ) : undefined
        }
      />

      {/* Tab Switcher (Own Properties visible strictly to verified Paid Agency Owners) */}
      {ownAccess.allowed && ownAccess.verifiedTenantId && (
        <div className="agency-tabs" role="tablist" aria-label="Property inventory">
          <button
            type="button"
            onClick={() => handleTabChange("shared")}
            role="tab"
            aria-selected={activeTab === "shared"}
            className={`agency-tab ${activeTab === "shared" ? "is-active" : ""}`}
          >
            <BuildingIcon size={15} />
            <span>Shared Properties ({availableProperties.length})</span>
          </button>
          <button
            type="button"
            onClick={() => handleTabChange("own")}
            role="tab"
            aria-selected={activeTab === "own"}
            className={`agency-tab ${activeTab === "own" ? "is-active" : ""}`}
          >
            <HomeIcon size={15} />
            <span>Own Properties</span>
          </button>
        </div>
      )}

      {notice && (
        <div className="agency-login-alert is-success" role="status">
          <CheckCircleIcon size={18} />
          <span>{notice}</span>
        </div>
      )}

      {activeTab === "own" && ownAccess.allowed && ownAccess.verifiedTenantId ? (
        <AgencyOwnPropertiesTab
          verifiedTenantId={ownAccess.verifiedTenantId}
          permissions={ownAccess.permissions}
          onNotice={showToast}
          onAccessDenied={() => {
            setOwnAccess(DENIED_OWN_ACCESS);
            handleTabChange("shared");
          }}
        />
      ) : (
        <>
          {error && (
            <div className="agency-login-alert">
              <AlertCircleIcon size={18} />
              <span>{error}</span>
            </div>
          )}

          {/* Filters Bar */}
      <div className="agency-card agency-card-compact">
        <div className="agency-filter-row">
          <div className="agency-input-wrap agency-filter-grow">
            <SearchIcon size={16} className="agency-input-icon" />
            <input
              type="text"
              placeholder="Filter by city..."
              value={cityFilter}
              onChange={(e) => setCityFilter(e.target.value)}
            />
          </div>

          <div className="agency-input-wrap agency-filter-item">
            <select
              value={listingTypeFilter}
              onChange={(e) => setListingTypeFilter(e.target.value)}
            >
              <option value="">All Transaction Types</option>
              <option value="Sale">For Sale</option>
              <option value="Rent">For Rent</option>
              <option value="Lease">For Lease</option>
            </select>
          </div>

          <div className="agency-input-wrap agency-filter-item is-wide">
            <select
              value={companyFilter}
              onChange={(e) => setCompanyFilter(e.target.value)}
            >
              <option value="">All Connected Companies</option>
              {connections.map((c) => (
                <option key={c.company_tenant_id} value={c.company_tenant_id}>
                  {c.company_name || `Company #${c.company_tenant_id.slice(0, 6)}`}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* Inventory Table / Grid */}
      <div className="agency-card">
        <div className="agency-card-head">
          <div>
            <h2 className="agency-card-title">Available Units ({availableProperties.length})</h2>
            <p className="agency-card-desc">Available properties authorized for your agency to market and close.</p>
          </div>
          <AgencyLiveIndicator
            live={live}
            paused={liveRefreshPaused}
            hint="Availability is re-checked with the company every minute while this tab is open."
          />
        </div>

        {loading ? (
          <p className="ag-empty-note">Loading shared properties...</p>
        ) : availableProperties.length === 0 ? (
          <div className="agency-empty-state">
            <div className="agency-empty-icon">
              <HomeIcon size={28} />
            </div>
            <h3>
              {hiddenUnavailableCount > 0 ? "No available properties right now" : "No authorized properties found"}
            </h3>
            <p>
              {hiddenUnavailableCount > 0
                ? `${hiddenUnavailableCount} shared ${
                    hiddenUnavailableCount === 1 ? "property is" : "properties are"
                  } currently booked, reserved, sold or inactive, so ${
                    hiddenUnavailableCount === 1 ? "it is" : "they are"
                  } hidden here. Properties return to this list as soon as they become available again.`
                : "Make sure you have an active company connection and that the company has granted property access."}
            </p>
            <Link to="/agency/connections" className="agency-btn-action">
              Manage Company Connections
            </Link>
          </div>
        ) : (
          <div className="agency-table-wrap">
            <table className="agency-table agency-prop-table">
              <thead>
                <tr>
                  <th>Property & Unit</th>
                  <th>Company</th>
                  <th>Listing Type</th>
                  <th>Price / Rent</th>
                  <th>City</th>
                  <th>Status</th>
                  <th className="agency-col-actions">Actions</th>
                </tr>
              </thead>
              <tbody>
                {availableProperties.map((p) => (
                  <tr key={p.id}>
                    <td>
                      <div className="agency-prop-name">
                        <strong>{p.name}</strong>
                        <span className="agency-prop-sub">
                          {p.unit_number ? `Unit ${p.unit_number} · ` : ""}{p.property_type}
                        </span>
                      </div>
                    </td>
                    <td>
                      <span className="agency-prop-company">{p.company_name || "Connected Company"}</span>
                    </td>
                    <td>
                      <span
                        className={`agency-badge agency-prop-type${p.listing_type === "Sale" ? " is-sale" : ""}`}
                      >
                        {p.listing_type}
                      </span>
                    </td>
                    <td>
                      <strong className="agency-prop-price">
                        {p.currency || "₹"} {Number(p.price).toLocaleString()}
                        {p.listing_type !== "Sale" && <span> /mo</span>}
                      </strong>
                    </td>
                    <td>{p.city}</td>
                    <td>
                      <span className={`agency-badge ${p.status.toLowerCase()}`}>
                        {p.status}
                      </span>
                    </td>
                    <td className="ag-text-right">
                      <div className="agency-prop-actions">
                        <button
                          type="button"
                          className="agency-btn-secondary"
                          onClick={() => {
                            const { start, end } = defaultVisitDateRange();
                            setActionError(null);
                            setSelectedLeadId(leads[0]?.id || "");
                            setVisitStart(start);
                            setVisitEnd(end);
                            setVisitNotes("");
                            setVisitModalProp(p);
                          }}
                          title="Request Site Visit"
                        >
                          <ClockIcon size={13} />
                          <span>Visit</span>
                        </button>
                        <button
                          type="button"
                          className="agency-btn-secondary"
                          onClick={() => {
                            setActionError(null);
                            setSelectedLeadId(leads[0]?.id || "");
                            setOfferedPrice(String(p.price));
                            setOfferModalProp(p);
                          }}
                          title="Submit Offer"
                        >
                          <ReceiptIcon size={13} />
                          <span>Offer</span>
                        </button>
                        <button
                          type="button"
                          className="agency-btn-action"
                          disabled={String(p.status || "").toLowerCase() !== "available"}
                          onClick={() => {
                            setActionError(null);
                            setConsentConfirmed(false);
                            setSelectedLeadId(leads[0]?.id || "");
                            setProposedPrice(String(p.price));
                            setProposedRent(String(p.price));
                            setBookingAmount("");
                            setBookingModalProp(p);
                          }}
                          title={
                            String(p.status || "").toLowerCase() !== "available"
                              ? `Property is currently ${p.status} and cannot be booked`
                              : "Submit Booking"
                          }
                        >
                          <CreditCardIcon size={13} />
                          <span>{String(p.status || "").toLowerCase() === "available" ? "Book" : p.status}</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Modal: Request Site Visit */}
      {visitModalProp && (
        <div className="agency-modal-backdrop" onClick={() => setVisitModalProp(null)}>
          <div className="agency-modal" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Request Site Visit: {visitModalProp.name}</h3>
              <button className="agency-toggle-btn" onClick={() => setVisitModalProp(null)} aria-label="Close">
                <XIcon size={18} />
              </button>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!selectedLeadId) {
                  setActionError("Please select a client lead before requesting a site visit.");
                  return;
                }
                const activeConn =
                  visitModalProp.connection_id ||
                  connections.find(
                    (c) => c.company_tenant_id === visitModalProp.company_tenant_id && c.status === "Active"
                  )?.id;
                if (!activeConn) {
                  setActionError(
                    "An Active partnership connection is required to request a site visit for this property."
                  );
                  return;
                }
                if (!visitStart || !visitEnd) {
                  setActionError("Please select both start and end date/time.");
                  return;
                }
                if (new Date(visitEnd) <= new Date(visitStart)) {
                  setActionError("Site visit end time must be after start time.");
                  return;
                }
                void handleRequestSiteVisit(e);
              }}
            >
              <div className="agency-modal-body">
                {actionError && <div className="agency-login-alert">{actionError}</div>}
                <div className="agency-form-group">
                  <label>Select Client Lead</label>
                  <div className="agency-input-wrap">
                    <select
                      value={selectedLeadId}
                      onChange={(e) => setSelectedLeadId(e.target.value)}
                      required
                    >
                      <option value="">-- Choose Client Lead --</option>
                      {leads.map((l) => (
                        <option key={l.id} value={l.id}>
                          {l.full_name} ({l.phone || l.email || "No contact"})
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="agency-form-grid-2">
                  <div className="agency-form-group">
                    <label>Start Date & Time</label>
                    <div className="agency-input-wrap">
                      <input
                        type="datetime-local"
                        value={visitStart}
                        onChange={(e) => setVisitStart(e.target.value)}
                        required
                      />
                    </div>
                  </div>
                  <div className="agency-form-group">
                    <label>End Date & Time</label>
                    <div className="agency-input-wrap">
                      <input
                        type="datetime-local"
                        value={visitEnd}
                        min={visitStart || undefined}
                        onChange={(e) => setVisitEnd(e.target.value)}
                        required
                      />
                    </div>
                  </div>
                </div>

                <div className="agency-form-group">
                  <label>Visit Notes / Requirements</label>
                  <div className="agency-input-wrap">
                    <textarea
                      placeholder="Special visitor requests or client preferences..."
                      value={visitNotes}
                      onChange={(e) => setVisitNotes(e.target.value)}
                    />
                  </div>
                </div>
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setVisitModalProp(null)}>
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={actionLoading}>
                  {actionLoading ? "Submitting..." : "Send Request"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Submit Offer */}
      {offerModalProp && (
        <div className="agency-modal-backdrop" onClick={() => setOfferModalProp(null)}>
          <div className="agency-modal" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Submit Client Offer: {offerModalProp.name}</h3>
              <button className="agency-toggle-btn" onClick={() => setOfferModalProp(null)} aria-label="Close">
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSubmitOffer}>
              <div className="agency-modal-body">
                {actionError && <div className="agency-login-alert">{actionError}</div>}
                <div className="agency-form-group">
                  <label>Select Client Lead</label>
                  <div className="agency-input-wrap">
                    <select
                      value={selectedLeadId}
                      onChange={(e) => setSelectedLeadId(e.target.value)}
                      required
                    >
                      <option value="">-- Choose Client Lead --</option>
                      {leads.map((l) => (
                        <option key={l.id} value={l.id}>
                          {l.full_name} ({l.phone || l.email || "No contact"})
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="agency-form-group">
                  <label>Proposed Offer Price ({offerModalProp.currency || "INR"})</label>
                  <div className="agency-input-wrap">
                    <input
                      type="number"
                      step="any"
                      placeholder="Enter amount..."
                      value={offeredPrice}
                      onChange={(e) => setOfferedPrice(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <div className="agency-form-group">
                  <label>Offer Terms / Conditions</label>
                  <div className="agency-input-wrap">
                    <textarea
                      placeholder="Payment schedule, expected closing date, contingencies..."
                      value={offerTerms}
                      onChange={(e) => setOfferTerms(e.target.value)}
                    />
                  </div>
                </div>
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setOfferModalProp(null)}>
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={actionLoading}>
                  {actionLoading ? "Submitting..." : "Submit Offer"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Submit Booking Request */}
      {bookingModalProp && (
        <div className="agency-modal-backdrop" onClick={() => setBookingModalProp(null)}>
          <div className="agency-modal" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>
                {bookingModalProp.listing_type === "Sale" ? "Sale Booking Request" : "Rental Booking Request"}: {bookingModalProp.name}
              </h3>
              <button className="agency-toggle-btn" onClick={() => setBookingModalProp(null)} aria-label="Close">
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSubmitBooking}>
              <div className="agency-modal-body">
                {actionError && <div className="agency-login-alert">{actionError}</div>}
                <div className="agency-form-group">
                  <label>Select Client Lead</label>
                  <div className="agency-input-wrap">
                    <select
                      value={selectedLeadId}
                      onChange={(e) => setSelectedLeadId(e.target.value)}
                      required
                    >
                      <option value="">-- Choose Client Lead --</option>
                      {leads.map((l) => (
                        <option key={l.id} value={l.id}>
                          {l.full_name} ({l.phone || l.email || "No contact"})
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {bookingModalProp.listing_type === "Sale" ? (
                  <>
                    {selectedLeadId && (
                      <div style={{ marginBottom: 12 }}>
                        <AgencyBuyerDetailsFields value={saleBuyer} onChange={setSaleBuyer} disabled={actionLoading} />
                        {saleBuyerError && (
                          <div className="agency-disabled-hint" style={{ marginTop: 6 }}>{saleBuyerError}</div>
                        )}
                      </div>
                    )}
                    <div className="agency-form-grid-2">
                      <div className="agency-form-group">
                        <label>Proposed Total Price *</label>
                        <div className="agency-input-wrap">
                          <input
                            type="number"
                            min="1"
                            step="any"
                            value={proposedPrice}
                            onChange={(e) => setProposedPrice(e.target.value)}
                            required
                          />
                        </div>
                      </div>
                      <div className="agency-form-group">
                        <label>Provisional Booking Token (₹) *</label>
                        <div className="agency-input-wrap">
                          <input
                            type="number"
                            min="1"
                            step="any"
                            value={bookingAmount}
                            onChange={(e) => setBookingAmount(e.target.value)}
                            placeholder="Provisional amount (> 0)"
                            required
                          />
                        </div>
                      </div>
                    </div>
                    <p style={{ margin: "4px 0 6px", fontSize: "0.75rem", color: "var(--ag-text-muted)", lineHeight: 1.4 }}>
                      The existing API requires a positive provisional <code>booking_amount</code> at submission. The final booking token amount is determined by the company during approval.
                    </p>
                    <label className="agency-check">
                      <input
                        type="checkbox"
                        checked={consentConfirmed}
                        onChange={(e) => setConsentConfirmed(e.target.checked)}
                      />
                      <span>Customer consent confirmed to share details with company</span>
                    </label>
                  </>
                ) : (
                  <>
                    <div className="agency-form-grid-2">
                      <div className="agency-form-group">
                        <label>Proposed Rent / Month</label>
                        <div className="agency-input-wrap">
                          <input
                            type="number"
                            value={proposedRent}
                            onChange={(e) => setProposedRent(e.target.value)}
                            required
                          />
                        </div>
                      </div>
                      <div className="agency-form-group">
                        <label>Security Deposit</label>
                        <div className="agency-input-wrap">
                          <input
                            type="number"
                            value={proposedDeposit}
                            onChange={(e) => setProposedDeposit(e.target.value)}
                          />
                        </div>
                      </div>
                    </div>
                    <div className="agency-form-group">
                      <label>Lease Duration (Months)</label>
                      <div className="agency-input-wrap">
                        <input
                          type="number"
                          value={durationMonths}
                          onChange={(e) => setDurationMonths(Number(e.target.value))}
                          min={1}
                          max={360}
                        />
                      </div>
                    </div>
                    <label className="agency-check">
                      <input
                        type="checkbox"
                        checked={consentConfirmed}
                        onChange={(e) => setConsentConfirmed(e.target.checked)}
                      />
                      <span>Customer consent confirmed to submit rental/lease booking request</span>
                    </label>
                  </>
                )}
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setBookingModalProp(null)}>
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={actionLoading || !consentConfirmed}>
                  {actionLoading ? "Submitting..." : "Confirm & Submit Booking"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
        </>
      )}
    </div>
  );
}
