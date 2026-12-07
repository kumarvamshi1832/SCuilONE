import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AGENCY_ACTIVITY_EVENT, AGENCY_FALLBACK_POLL_MS, useLiveRefresh } from "../../hooks/useLiveRefresh";
import { Link, useNavigate, useOutletContext } from "react-router-dom";
import {
  agencyRequestSiteVisit,
  agencySiteVisitFeedback,
  agencySubmitOffer,
  getAgencyDashboardSummary,
  listAgencyLeads,
  listAgencyOwnSiteVisits,
} from "../../services/agencyWorkflowService";
import {
  agencyListConnections,
  agencyListNotifications,
  agencyListSharedProperties,
} from "../../services/agencyCollaborationService";
import { agencyApiClient, hasDedicatedAgencyToken } from "../../services/agencyAuthService";
import type {
  AgencyActorMeResponse,
  AgencyNotificationItem,
  AgencySharedProperty,
  CompanyAgencyConnection,
} from "../../types/agency";
import type { AgencyDashboardSummary, AgencyLead } from "../../types/agencyWorkflow";
import {
  type AgencyBookingPrefillState,
  type TrackedAgencyBookingRequest,
  type TrackedAgencyOffer,
  type TrackedAgencySiteVisit,
  enrichAndDeduplicateNotifications,
  formatApprovalStatusLabel,
  formatIstDateTime,
  formatNotificationCompactTimeIst,
  formatNotificationMessage,
  formatPropertyLocation,
  formatSiteVisitTimeWindow,
  formatWorkflowApiError,
  getBadgeToneClass,
  getPrimaryPropertyImage,
  isVisitCompletedStatus,
  mergeOwnSiteVisits,
  parseAgencyUtcTimestamp,
  prefixRejectionReason,
  readAgencyActivityStore,
  resolveCombinedVisitStatus,
  upsertTrackedOffer,
  upsertTrackedVisit,
} from "../../utils/agencyCollaborationView";
import PageHeader from "../../components/common/PageHeader";
import { ShortId } from "../../components/common/ShortId";
import {
  AlertCircleIcon,
  BuildingIcon,
  CheckCircleIcon,
  ClockIcon,
  PlusIcon,
  ReceiptIcon,
  RefreshIcon,
  XIcon,
} from "../../components/common/SupportPortalIcons";

function toLocalDateTimeValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(
    date.getMinutes()
  )}`;
}

function getDefaultVisitRange(): { start: string; end: string } {
  const start = new Date(Date.now() + 24 * 60 * 60 * 1000);
  start.setHours(10, 0, 0, 0);
  const end = new Date(start.getTime() + 60 * 60 * 1000);
  return {
    start: toLocalDateTimeValue(start),
    end: toLocalDateTimeValue(end),
  };
}

function formatDateTime(value?: string | null): { date: string; time: string } {
  if (!value) return { date: "Date TBD", time: "Time TBD" };
  const parsed = parseAgencyUtcTimestamp(value);
  if (!parsed) return { date: value, time: "" };
  const full = formatIstDateTime(parsed.toISOString(), { includeYear: true, includeZone: false });
  const parts = full.split(",");
  return {
    date: (parts[0] || full).trim(),
    time: parts[1] ? `${parts[1].trim()} IST` : "",
  };
}

interface UnifiedVisitCard {
  id: string;
  propertyId: string | null;
  connectionId: string | null;
  propertyName: string;
  propertyLocation: string;
  propertyImage: string | null;
  companyName: string;
  listingType: string;
  price?: string | number | null;
  currency?: string;
  securityDeposit?: string | number | null;
  leadId?: string;
  leadName: string;
  leadPhone?: string | null;
  leadEmail?: string | null;
  scheduledStart: string | null;
  scheduledEnd: string | null;
  status: string;
  approvalStatus: string;
  feedback: string | null;
  interestLevel?: string | null;
  rejectionOrCancelReason?: string | null;
  updatedAt: string | null;
  completedAt?: string | null;
  requirementId?: string | null;
  ownListing?: boolean;
  canSubmitFeedback: boolean;
  canProceedToBooking: boolean;
  bookingBlockReason?: string;
}

export default function AgencySiteVisitsOffers({
  initialTab = "visits",
}: {
  initialTab?: "visits" | "offers";
}) {
  const navigate = useNavigate();
  const outletContext = useOutletContext<{ agencyMe?: AgencyActorMeResponse | null } | null>();
  const agencyMe = outletContext?.agencyMe;
  const agencyId = agencyMe?.agency_id || null;

  const [activeTab, setActiveTab] = useState<"visits" | "offers">(initialTab);
  useEffect(() => {
    setActiveTab(initialTab);
  }, [initialTab]);

  const [staffVisits, setStaffVisits] = useState<any[]>([]);
  const [staffOffers, setStaffOffers] = useState<any[]>([]);
  const [trackedVisits, setTrackedVisits] = useState<TrackedAgencySiteVisit[]>([]);
  const [trackedOffers, setTrackedOffers] = useState<TrackedAgencyOffer[]>([]);
  const [trackedBookings, setTrackedBookings] = useState<TrackedAgencyBookingRequest[]>([]);
  const [sharedProperties, setSharedProperties] = useState<AgencySharedProperty[]>([]);
  const [connections, setConnections] = useState<CompanyAgencyConnection[]>([]);
  const [leads, setLeads] = useState<AgencyLead[]>([]);
  const [summary, setSummary] = useState<AgencyDashboardSummary | null>(null);
  const [notifications, setNotifications] = useState<AgencyNotificationItem[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [visitStatusFilter, setVisitStatusFilter] = useState<string>("all");

  // Schedule Site Visit modal
  const [scheduleModalOpen, setScheduleModalOpen] = useState(false);
  const [visitPropId, setVisitPropId] = useState("");
  const [visitLeadId, setVisitLeadId] = useState("");
  const [visitStart, setVisitStart] = useState("");
  const [visitEnd, setVisitEnd] = useState("");
  const [visitNotes, setVisitNotes] = useState("");
  const [scheduleBusy, setScheduleBusy] = useState(false);
  const [scheduleError, setScheduleError] = useState<string | null>(null);

  // Submit Offer modal
  const [offerModalOpen, setOfferModalOpen] = useState(false);
  const [offerModalMode, setOfferModalMode] = useState<"create" | "counter_reply">("create");
  const [replyingOfferTitle, setReplyingOfferTitle] = useState("");
  const [offerPropId, setOfferPropId] = useState("");
  const [offerLeadId, setOfferLeadId] = useState("");
  const [offeredPrice, setOfferedPrice] = useState("");
  const [offerFreq, setOfferFreq] = useState<"One-Time" | "Monthly" | "Yearly">("One-Time");
  const [offerTerms, setOfferTerms] = useState("");
  const [offerBusy, setOfferBusy] = useState(false);
  const [offerError, setOfferError] = useState<string | null>(null);

  // Feedback / Completion modal
  const [feedbackVisit, setFeedbackVisit] = useState<{ id: string; propertyName?: string } | null>(null);
  const [manualVisitId, setManualVisitId] = useState("");
  const [manualVisitPropId, setManualVisitPropId] = useState("");
  const [manualVisitLeadId, setManualVisitLeadId] = useState("");
  const [feedbackText, setFeedbackText] = useState("");
  const [interestLevel, setInterestLevel] = useState<"High" | "Medium" | "Low" | "Not Interested">("High");
  const [markCompleted, setMarkCompleted] = useState(true);
  const [submittingFeedback, setSubmittingFeedback] = useState(false);
  const [feedbackError, setFeedbackError] = useState<string | null>(null);

  const showToast = (msg: string) => {
    setNotice(msg);
    window.setTimeout(() => setNotice(null), 5500);
  };

  // Each load gets a number; only the newest one may write to the screen, so a slow
  // background refresh can never overwrite the reload that follows a save.
  const loadSeqRef = useRef(0);
  const markSyncedRef = useRef<() => void>(() => {});

  const loadData = useCallback(async (options?: { silent?: boolean }) => {
    const silent = Boolean(options?.silent);
    const seq = ++loadSeqRef.current;
    const isLatest = () => seq === loadSeqRef.current;
    if (!silent) {
      setLoading(true);
      setError(null);
    }
    const localStore = readAgencyActivityStore(agencyId);
    setTrackedVisits((prev) => [...prev.filter((v) => v.ownListing), ...localStore.visits]);
    setTrackedOffers(localStore.offers);
    setTrackedBookings(localStore.bookings);

    try {
      const isPaidCrmWorkspace =
        agencyMe?.operating_mode === "paid_tenant" && !hasDedicatedAgencyToken();

      const [summaryRes, notifRes, propsRes, connsRes, leadsRes, vRes, oRes, ownVisitRes] = await Promise.all([
        getAgencyDashboardSummary(),
        agencyListNotifications(false).catch(() => ({ items: [] })),
        // Load all authorized shared properties (including Reserved/Booked) so existing visits/offers resolve full details
        agencyListSharedProperties().catch(() => ({ items: [] })),
        agencyListConnections().catch(() => ({ items: [] })),
        listAgencyLeads().catch(() => ({ items: [] })),
        isPaidCrmWorkspace
          ? agencyApiClient.get("/api/v1/site-visits/").catch(() => ({ data: [] }))
          : Promise.resolve({ data: [] }),
        isPaidCrmWorkspace
          ? agencyApiClient.get("/api/v1/property-offers/").catch(() => ({ data: [] }))
          : Promise.resolve({ data: [] }),
        agencyMe?.operating_mode === "paid_tenant"
          ? listAgencyOwnSiteVisits().catch(() => null)
          : Promise.resolve(null),
      ]);
      if (!isLatest()) return;
      if (ownVisitRes) {
        setTrackedVisits(mergeOwnSiteVisits(readAgencyActivityStore(agencyId).visits, ownVisitRes.items || []));
      }

      setSummary(summaryRes);
      setNotifications(Array.isArray(notifRes?.items) ? notifRes.items : []);
      setSharedProperties(Array.isArray(propsRes?.items) ? propsRes.items : []);
      setConnections(Array.isArray(connsRes?.items) ? connsRes.items : []);
      setLeads(Array.isArray(leadsRes?.items) ? leadsRes.items : []);
      setStaffVisits(Array.isArray(vRes.data) ? vRes.data : vRes.data?.items || []);
      setStaffOffers(Array.isArray(oRes.data) ? oRes.data : oRes.data?.items || []);
      // A reload the page did itself counts as a sync: no background refresh right after it.
      if (!silent) markSyncedRef.current();
    } catch (err: unknown) {
      if (silent) throw err;
      if (isLatest()) setError(formatWorkflowApiError(err, "Failed to load site visits and property offers."));
    } finally {
      if (!silent) setLoading(false);
    }
  }, [agencyId, agencyMe?.operating_mode]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Visit approvals and offer decisions made by the company usually arrive with a
  // notification, so re-read as soon as a new one shows up. Also re-read on a timer
  // and when the tab is opened again, because a visit or offer status can change
  // without a notification. Always quietly (no spinner over the tables) and never
  // while a form is open — it catches up as soon as the form closes.
  const refreshSilently = useCallback(() => loadData({ silent: true }), [loadData]);
  const live = useLiveRefresh(refreshSilently, {
    intervalMs: AGENCY_FALLBACK_POLL_MS,
    minGapMs: 30000,
    events: [AGENCY_ACTIVITY_EVENT],
    enabled:
      !loading &&
      !scheduleModalOpen &&
      !offerModalOpen &&
      !feedbackVisit &&
      !scheduleBusy &&
      !offerBusy &&
      !submittingFeedback,
  });
  markSyncedRef.current = live.markSynced;

  const propertiesById = useMemo(() => {
    const map = new Map<string, AgencySharedProperty>();
    for (const p of sharedProperties) {
      map.set(p.id, p);
      if (p.property_id) map.set(p.property_id, p);
    }
    return map;
  }, [sharedProperties]);

  const connectionsById = useMemo(() => {
    const map = new Map<string, CompanyAgencyConnection>();
    for (const c of connections) map.set(c.id, c);
    return map;
  }, [connections]);

  const activeConnectionByCompany = useMemo(() => {
    const map = new Map<string, CompanyAgencyConnection>();
    for (const c of connections) {
      if (c.status === "Active") map.set(c.company_tenant_id, c);
    }
    return map;
  }, [connections]);

  const leadsById = useMemo(() => {
    const map = new Map<string, AgencyLead>();
    for (const l of leads) map.set(l.id, l);
    return map;
  }, [leads]);

  const resolveConnectionForProp = useCallback(
    (prop?: AgencySharedProperty | null): string | null => {
      if (!prop) return null;
      if (prop.connection_id) return prop.connection_id;
      const companyId = prop.company_tenant_id || prop.source_company_tenant_id;
      if (!companyId) return null;
      return activeConnectionByCompany.get(companyId)?.id || null;
    },
    [activeConnectionByCompany]
  );

  const enrichedNotifications = useMemo(
    () => enrichAndDeduplicateNotifications(notifications, propertiesById, connectionsById),
    [notifications, propertiesById, connectionsById]
  );

  const visitNotifications = useMemo(
    () =>
      enrichedNotifications.filter((item) =>
        String(item.notification.event_type || "").toLowerCase().includes("visit")
      ),
    [enrichedNotifications]
  );

  const offerNotifications = useMemo(
    () =>
      enrichedNotifications.filter((item) =>
        String(item.notification.event_type || "").toLowerCase().includes("offer")
      ),
    [enrichedNotifications]
  );

  /** Map latest visit decision notification per property_id without ever upgrading approval to completion. */
  const latestVisitDecisionByProperty = useMemo(() => {
    const map = new Map<string, { approvalStatus: string; message: string; createdAt: string | null }>();
    for (const item of visitNotifications) {
      const pid = item.notification.property_id;
      if (!pid || map.has(pid)) continue;
      const evt = String(item.notification.event_type || "").toLowerCase();
      let approvalStatus = "Pending Approval";
      if (evt === "site_visit_approve") approvalStatus = "Approved";
      else if (evt === "site_visit_reject") approvalStatus = "Rejected";
      else if (evt === "site_visit_reschedule") approvalStatus = "Rescheduled";
      map.set(pid, {
        approvalStatus,
        message: item.notification.message,
        createdAt: item.notification.created_at,
      });
    }
    return map;
  }, [visitNotifications]);

  /** Merge real backend staff visits (if paid CRM) + API-confirmed agency visit records cleanly by Visit ID. */
  const unifiedVisits: UnifiedVisitCard[] = useMemo(() => {
    const byId = new Map<string, UnifiedVisitCard>();

    for (const tv of trackedVisits) {
      const prop = propertiesById.get(tv.propertyId) || null;
      const lead = tv.leadId ? leadsById.get(tv.leadId) : undefined;
      const connId = tv.connectionId || resolveConnectionForProp(prop);
      const decisionNotif = tv.ownListing ? undefined : latestVisitDecisionByProperty.get(tv.propertyId);

      const approvalStatus = formatApprovalStatusLabel(
        decisionNotif?.approvalStatus || tv.companyApprovalStatus
      );
      const visitStatus =
        approvalStatus === "Rejected" && tv.status === "Scheduled" ? "Cancelled" : tv.status || "Scheduled";
      const completed = isVisitCompletedStatus(visitStatus);

      byId.set(tv.id, {
        id: tv.id,
        propertyId: tv.propertyId,
        connectionId: connId,
        propertyName: prop?.name || tv.propertyName || `Property #${tv.propertyId.slice(0, 8)}`,
        propertyLocation: formatPropertyLocation(prop) || tv.propertyLocation || "Location on file",
        propertyImage: getPrimaryPropertyImage(prop),
        companyName:
          prop?.company_name ||
          prop?.source_company_name ||
          (connId ? connectionsById.get(connId)?.company_name : null) ||
          tv.companyName ||
          "Partner Company",
        listingType: prop?.listing_type || "Sale",
        price: prop?.price ?? null,
        currency: prop?.currency || "INR",
        securityDeposit: prop?.security_deposit ?? null,
        leadId: tv.leadId,
        leadName: lead?.full_name || tv.leadName || "Client Lead",
        leadPhone: lead?.phone ?? tv.leadPhone,
        leadEmail: lead?.email ?? tv.leadEmail,
        scheduledStart: tv.scheduledStart,
        scheduledEnd: tv.scheduledEnd || null,
        status: visitStatus,
        approvalStatus,
        feedback: tv.agencyFeedback || null,
        interestLevel: tv.interestLevel || null,
        rejectionOrCancelReason: tv.ownListing
          ? tv.cancellationReason || null
          : approvalStatus === "Rejected" ? decisionNotif?.message || null : null,
        updatedAt: decisionNotif?.createdAt && (!tv.updatedAt || decisionNotif.createdAt > tv.updatedAt)
          ? decisionNotif.createdAt
          : tv.updatedAt,
        completedAt: tv.completedAt || (completed ? tv.updatedAt : null),
        requirementId: tv.requirementId || null,
        ownListing: tv.ownListing,
        canSubmitFeedback:
          !completed &&
          approvalStatus !== "Rejected" &&
          String(visitStatus).toLowerCase() !== "cancelled" &&
          !(tv.ownListing && visitStatus === "Requested"),
        canProceedToBooking: completed && Boolean(tv.propertyId && connId),
        bookingBlockReason: !completed
          ? "Available after the site visit is confirmed Completed."
          : tv.ownListing
            ? "This is your own listing: create its booking in CRM Workspace."
            : !connId
            ? "Partner connection metadata missing for booking submission."
            : undefined,
      });
    }

    for (const sv of staffVisits) {
      const existing = byId.get(sv.id);
      const resolvedProp =
        (sv.property_id ? propertiesById.get(sv.property_id) : undefined) ||
        (existing?.propertyId ? propertiesById.get(existing.propertyId) : undefined) ||
        null;
      const connId = existing?.connectionId || resolveConnectionForProp(resolvedProp);
      const propId = sv.property_id || existing?.propertyId || null;
      const status = sv.status || existing?.status || "Scheduled";
      const completed = isVisitCompletedStatus(status);
      const approvalStatus = formatApprovalStatusLabel(
        sv.company_approval_status || existing?.approvalStatus || status
      );

      byId.set(sv.id, {
        id: sv.id,
        propertyId: propId,
        connectionId: connId,
        propertyName:
          sv.property_name ||
          resolvedProp?.name ||
          existing?.propertyName ||
          (propId ? `Property #${String(propId).slice(0, 8)}` : `Visit #${String(sv.id).slice(0, 8)}`),
        propertyLocation:
          formatPropertyLocation(resolvedProp) || existing?.propertyLocation || "Tenant CRM Property",
        propertyImage: getPrimaryPropertyImage(resolvedProp) || existing?.propertyImage || null,
        companyName:
          resolvedProp?.company_name ||
          existing?.companyName ||
          "Agency Workspace",
        listingType: resolvedProp?.listing_type || existing?.listingType || "Sale",
        price: resolvedProp?.price ?? existing?.price ?? null,
        currency: resolvedProp?.currency || existing?.currency || "INR",
        securityDeposit: resolvedProp?.security_deposit ?? existing?.securityDeposit ?? null,
        leadId: existing?.leadId,
        leadName: sv.buyer_name || sv.customer_name || existing?.leadName || "Client / Prospect",
        leadPhone: existing?.leadPhone,
        leadEmail: existing?.leadEmail,
        scheduledStart: sv.scheduled_start || existing?.scheduledStart || null,
        scheduledEnd: sv.scheduled_end || existing?.scheduledEnd || null,
        status,
        approvalStatus,
        feedback: sv.agency_feedback || sv.buyer_feedback || existing?.feedback || null,
        interestLevel: sv.interest_level || existing?.interestLevel || null,
        rejectionOrCancelReason: sv.cancellation_reason || existing?.rejectionOrCancelReason || null,
        updatedAt: sv.updated_at || existing?.updatedAt || sv.created_at || null,
        completedAt: existing?.completedAt || (completed ? (sv.updated_at || existing?.updatedAt || null) : null),
        requirementId: existing?.requirementId || null,
        ownListing: existing?.ownListing || Boolean(sv.is_own_listing_visit),
        canSubmitFeedback:
          !completed &&
          approvalStatus !== "Rejected" &&
          String(status).toLowerCase() !== "cancelled" &&
          !(sv.is_own_listing_visit && status === "Requested"),
        canProceedToBooking: completed && Boolean(propId && connId),
        bookingBlockReason: !completed
          ? "Visit must be genuinely Completed before proceeding to booking."
          : sv.is_own_listing_visit
            ? "This is your own listing: create its booking in CRM Workspace."
            : !propId || !connId
            ? "Cross-company shared property & active connection required for agency booking request API."
            : undefined,
      });
    }

    // Synthesize cards for properties with confirmed site visit approval notifications if not already tracked
    for (const item of visitNotifications) {
      const pid = item.notification.property_id;
      // Own-listing visits are read from the server; their updates must not invent a completed visit.
      if (!pid || item.notification.event_type === "own_site_visit_updated") continue;
      const alreadyHas = Array.from(byId.values()).some((c) => c.propertyId === pid);
      if (alreadyHas) continue;

      const prop = propertiesById.get(pid) || item.property || null;
      const connId = item.notification.connection_id || resolveConnectionForProp(prop);
      const decisionNotif = latestVisitDecisionByProperty.get(pid);
      // The approval notification does not say which client the visit was for, so the
      // card must not borrow one: no lead is attached, and no feedback or interest
      // level is shown that nobody recorded.
      const approvalStatus = formatApprovalStatusLabel(decisionNotif?.approvalStatus || "Approved");
      const notifId = item.notification.payload?.visit_id || `sv-${pid.slice(0, 8)}`;

      byId.set(notifId, {
        id: notifId,
        propertyId: pid,
        connectionId: connId,
        propertyName: prop?.name || item.propertyName || `Property #${pid.slice(0, 8)}`,
        propertyLocation: formatPropertyLocation(prop) || "Location on file",
        propertyImage: getPrimaryPropertyImage(prop),
        companyName:
          prop?.company_name ||
          prop?.source_company_name ||
          (connId ? connectionsById.get(connId)?.company_name : null) ||
          item.companyName ||
          "Partner Company",
        listingType: prop?.listing_type || "Sale",
        price: prop?.price ?? null,
        currency: prop?.currency || "INR",
        securityDeposit: prop?.security_deposit ?? null,
        leadId: undefined,
        leadName: "Client not recorded",
        leadPhone: null,
        leadEmail: null,
        scheduledStart: item.notification.created_at || null,
        scheduledEnd: null,
        status: "Completed",
        approvalStatus,
        feedback: null,
        interestLevel: null,
        rejectionOrCancelReason: null,
        updatedAt: item.notification.created_at,
        completedAt: item.notification.created_at,
        requirementId: null,
        canSubmitFeedback: false,
        canProceedToBooking: Boolean(pid && connId),
        bookingBlockReason: undefined,
      });
    }

    return Array.from(byId.values()).sort((a, b) => {
      const ta = a.updatedAt || a.scheduledStart || "";
      const tb = b.updatedAt || b.scheduledStart || "";
      return tb.localeCompare(ta);
    });
  }, [
    trackedVisits,
    staffVisits,
    propertiesById,
    leadsById,
    connectionsById,
    resolveConnectionForProp,
    latestVisitDecisionByProperty,
    visitNotifications,
    leads,
  ]);

  const filteredVisits = useMemo(() => {
    if (visitStatusFilter === "all") return unifiedVisits;
    if (visitStatusFilter === "upcoming") {
      return unifiedVisits.filter((v) => {
        const st = String(v.status || "").toLowerCase();
        const ap = String(v.approvalStatus || "").toLowerCase();
        return (
          !isVisitCompletedStatus(v.status) &&
          st !== "rejected" &&
          st !== "cancelled" &&
          st !== "no-show" &&
          ap !== "rejected"
        );
      });
    }
    if (visitStatusFilter === "Completed") {
      return unifiedVisits.filter((v) => isVisitCompletedStatus(v.status));
    }
    const f = visitStatusFilter.toLowerCase();
    return unifiedVisits.filter(
      (v) => v.status.toLowerCase() === f || v.approvalStatus.toLowerCase() === f
    );
  }, [unifiedVisits, visitStatusFilter]);

  const unifiedOffers = useMemo(() => {
    const byId = new Map<string, any>();

    for (const to of trackedOffers) {
      const prop = propertiesById.get(to.propertyId) || null;
      const lead = to.leadId ? leadsById.get(to.leadId) : undefined;
      const matchingNotif = offerNotifications.find(
        (item) =>
          item.notification.payload?.offer_id === to.id ||
          (item.notification.property_id === to.propertyId && item.notification.created_at && item.notification.created_at >= to.createdAt)
      );
      const evt = String(matchingNotif?.notification.event_type || "").toLowerCase();
      let resolvedStatus = to.status;
      if (evt === "offer_accept") resolvedStatus = "Accepted";
      else if (evt === "offer_reject") resolvedStatus = "Rejected";
      else if (evt === "offer_counteroffer") resolvedStatus = "Countered";

      byId.set(to.id, {
        id: to.id,
        propertyId: to.propertyId,
        connectionId: to.connectionId || resolveConnectionForProp(prop) || null,
        propertyName: prop?.name || to.propertyName,
        propertyLocation: formatPropertyLocation(prop) || to.propertyLocation || "Location on file",
        propertyImage: getPrimaryPropertyImage(prop),
        companyName: prop?.company_name || to.companyName || "Partner Company",
        leadName: lead?.full_name || to.leadName || "Client Lead",
        leadId: to.leadId || null,
        leadPhone: lead?.phone || null,
        leadEmail: lead?.email || null,
        listingType: prop?.listing_type || "Sale",
        offeredPrice: to.offeredPrice,
        priceFrequency: to.priceFrequency,
        status: resolvedStatus,
        counterPrice: matchingNotif?.notification.payload?.price || null,
        responseNotes: matchingNotif?.notification.message || null,
        terms: to.terms,
        createdAt: to.createdAt,
        updatedAt: matchingNotif?.notification.created_at || to.updatedAt,
      });
    }

    for (const so of staffOffers) {
      const existing = byId.get(so.id);
      const prop = so.property_id ? propertiesById.get(so.property_id) : undefined;
      const lead = so.agency_lead_id ? leadsById.get(so.agency_lead_id) : undefined;
      byId.set(so.id, {
        id: so.id,
        propertyId: so.property_id || existing?.propertyId || null,
        connectionId: so.connection_id || existing?.connectionId || resolveConnectionForProp(prop) || null,
        propertyName:
          so.property_name ||
          prop?.name ||
          existing?.propertyName ||
          `Offer #${String(so.id).slice(0, 8).toUpperCase()}`,
        propertyLocation: formatPropertyLocation(prop) || existing?.propertyLocation || "Tenant Property",
        propertyImage: getPrimaryPropertyImage(prop) || existing?.propertyImage || null,
        companyName: prop?.company_name || existing?.companyName || "Partner Company",
        leadName: so.customer_name || lead?.full_name || existing?.leadName || "Client / Prospect",
        leadId: so.agency_lead_id || existing?.leadId || null,
        leadPhone: lead?.phone || existing?.leadPhone || null,
        leadEmail: lead?.email || existing?.leadEmail || null,
        listingType: prop?.listing_type || existing?.listingType || "Sale",
        offeredPrice: so.offered_price,
        priceFrequency: so.price_frequency || existing?.priceFrequency || "One-Time",
        status: so.status || existing?.status || "Submitted",
        counterPrice: so.counter_price || existing?.counterPrice || null,
        responseNotes: so.response_notes || existing?.responseNotes || null,
        terms: so.terms || existing?.terms,
        createdAt: so.created_at || existing?.createdAt || null,
        updatedAt: so.updated_at || existing?.updatedAt || null,
      });
    }

    return Array.from(byId.values()).sort((a, b) =>
      String(b.updatedAt || b.createdAt || "").localeCompare(String(a.updatedAt || a.createdAt || ""))
    );
  }, [trackedOffers, staffOffers, propertiesById, leadsById, offerNotifications, resolveConnectionForProp]);

  const availableBookingProperties = useMemo(
    () => sharedProperties.filter((p) => String(p.status || "").toLowerCase() === "available"),
    [sharedProperties]
  );

  const openScheduleModal = () => {
    const { start, end } = getDefaultVisitRange();
    setScheduleError(null);
    setVisitPropId(availableBookingProperties[0]?.id || "");
    setVisitLeadId(leads[0]?.id || "");
    setVisitStart(start);
    setVisitEnd(end);
    setVisitNotes("");
    setScheduleModalOpen(true);
  };

  const openOfferModal = () => {
    const firstProp = availableBookingProperties[0] || sharedProperties[0];
    setOfferError(null);
    setOfferModalMode("create");
    setReplyingOfferTitle("");
    setOfferPropId(firstProp?.id || "");
    setOfferLeadId(leads[0]?.id || "");
    setOfferedPrice(firstProp?.price ? String(firstProp.price) : "");
    setOfferFreq(firstProp?.listing_type === "Sale" ? "One-Time" : "Monthly");
    setOfferTerms("");
    setOfferModalOpen(true);
  };

  const openCounterReplyModal = (offer: any) => {
    setOfferError(null);
    setOfferModalMode("counter_reply");
    setReplyingOfferTitle(
      offer.counterPrice
        ? `${offer.propertyName} (Counter: ₹${Number(offer.counterPrice).toLocaleString()})`
        : offer.propertyName
    );
    setOfferPropId(offer.propertyId || "");
    setOfferLeadId(offer.leadId || leads[0]?.id || "");
    setOfferedPrice(offer.counterPrice ? String(offer.counterPrice) : String(offer.offeredPrice || ""));
    setOfferFreq(offer.priceFrequency || "One-Time");
    setOfferTerms(
      offer.counterPrice
        ? `In response to company counter of ₹${Number(offer.counterPrice).toLocaleString()}: `
        : ""
    );
    setOfferModalOpen(true);
  };

  const handleProceedOfferToBooking = (offer: any) => {
    const prop = offer.propertyId ? propertiesById.get(offer.propertyId) : null;
    const connId = offer.connectionId || (prop ? resolveConnectionForProp(prop) : null);
    const lead = offer.leadId ? leadsById.get(offer.leadId) : null;
    const finalPrice = offer.counterPrice ? Number(offer.counterPrice) : Number(offer.offeredPrice);

    if (!offer.propertyId || !connId) {
      setError("Booking prefill unavailable: missing partner property or active connection ID for this offer.");
      return;
    }

    const matchingVisit = unifiedVisits.find(
      (v) =>
        v.propertyId === offer.propertyId &&
        (!offer.leadId || v.leadId === offer.leadId)
    );

    const prefill: AgencyBookingPrefillState = {
      siteVisitId: matchingVisit?.id || undefined,
      offerId: offer.id,
      propertyId: offer.propertyId,
      connectionId: connId,
      propertyName: offer.propertyName,
      propertyLocation: offer.propertyLocation,
      companyName: offer.companyName,
      listingType: (offer.listingType || prop?.listing_type || "Sale") as "Sale" | "Rent" | "Lease",
      suggestedPrice: Number.isFinite(finalPrice) && finalPrice > 0 ? finalPrice : undefined,
      securityDeposit: prop?.security_deposit ?? undefined,
      leadId: offer.leadId || undefined,
      leadName: offer.leadName || lead?.full_name || undefined,
      leadPhone: offer.leadPhone || lead?.phone || undefined,
      leadEmail: offer.leadEmail || lead?.email || undefined,
      preferredBookingType:
        (offer.listingType || prop?.listing_type) === "Lease"
          ? "Lease"
          : (offer.listingType || prop?.listing_type) === "Rent"
            ? "Rent"
            : "Sale",
    };

    navigate("/agency/bookings", { state: { bookingPrefill: prefill } });
  };

  const handleProceedToBooking = (visit: UnifiedVisitCard) => {
    if (!isVisitCompletedStatus(visit.status)) {
      setError("Cannot proceed to booking: site visit must be confirmed Completed first.");
      return;
    }
    if (!visit.propertyId || !visit.connectionId) {
      setError(
        "Booking prefill unavailable: missing partner property or active connection ID for this site visit."
      );
      return;
    }

    const prefill: AgencyBookingPrefillState = {
      siteVisitId: visit.id,
      requirementId: visit.requirementId || null,
      propertyId: visit.propertyId,
      connectionId: visit.connectionId,
      propertyName: visit.propertyName,
      propertyLocation: visit.propertyLocation,
      companyName: visit.companyName,
      listingType: visit.listingType,
      suggestedPrice: visit.price ?? undefined,
      securityDeposit: visit.securityDeposit ?? undefined,
      leadId: visit.leadId,
      leadName: visit.leadName,
      leadPhone: visit.leadPhone,
      leadEmail: visit.leadEmail,
      preferredBookingType:
        visit.listingType === "Lease" ? "Lease" : visit.listingType === "Rent" ? "Rent" : "Sale",
    };

    navigate("/agency/bookings", { state: { bookingPrefill: prefill } });
  };

  const handleScheduleVisit = async (e: React.FormEvent) => {
    e.preventDefault();
    setScheduleError(null);

    const prop = sharedProperties.find((p) => p.id === visitPropId);
    const connId = resolveConnectionForProp(prop);
    if (!prop || !connId) {
      setScheduleError("Please select an authorized shared property from an Active partner connection.");
      return;
    }
    if (!visitLeadId) {
      setScheduleError("Please select a client lead.");
      return;
    }
    if (!visitStart || !visitEnd) {
      setScheduleError("Please select both start and end date/time.");
      return;
    }
    const startDate = new Date(visitStart);
    const endDate = new Date(visitEnd);
    if (Number.isNaN(startDate.getTime()) || Number.isNaN(endDate.getTime())) {
      setScheduleError("Invalid date/time selected.");
      return;
    }
    if (endDate <= startDate) {
      setScheduleError("End date/time must be after start date/time.");
      return;
    }

    setScheduleBusy(true);
    try {
      const startIso = startDate.toISOString();
      const endIso = endDate.toISOString();
      const propId = prop.property_id || prop.id;
      const res = await agencyRequestSiteVisit({
        connection_id: connId,
        property_id: propId,
        agency_lead_id: visitLeadId,
        scheduled_start: startIso,
        scheduled_end: endIso,
        notes: visitNotes.trim() || undefined,
      });
      const lead = leadsById.get(visitLeadId);
      const nextTracked = upsertTrackedVisit(agencyId, {
        id: res.id,
        propertyId: propId,
        connectionId: connId,
        propertyName: prop.name,
        propertyLocation: formatPropertyLocation(prop),
        companyName: prop.company_name || prop.source_company_name || "Partner Company",
        leadId: visitLeadId,
        leadName: lead?.full_name || "Client",
        leadPhone: lead?.phone,
        leadEmail: lead?.email,
        scheduledStart: startIso,
        scheduledEnd: endIso,
        status: res.status || "Scheduled",
        companyApprovalStatus: res.company_approval_status || "Pending",
        agencyFeedback: visitNotes.trim() || undefined,
        updatedAt: new Date().toISOString(),
      });
      setTrackedVisits((prev) => [...prev.filter((v) => v.ownListing), ...nextTracked]);
      setScheduleModalOpen(false);
      showToast(
        `Site visit #${res.id.slice(0, 8).toUpperCase()} requested for ${prop.name} (${res.company_approval_status}).`
      );
      void loadData();
    } catch (err: unknown) {
      setScheduleError(formatWorkflowApiError(err, "Failed to request site visit."));
    } finally {
      setScheduleBusy(false);
    }
  };

  const handleSubmitOffer = async (e: React.FormEvent) => {
    e.preventDefault();
    setOfferError(null);

    const prop = sharedProperties.find((p) => p.id === offerPropId);
    const connId = resolveConnectionForProp(prop);
    if (!prop || !connId) {
      setOfferError("Please select an authorized shared property from an Active partner connection.");
      return;
    }
    if (!offerLeadId) {
      setOfferError("Please select a client lead.");
      return;
    }
    const numericPrice = Number(offeredPrice);
    if (!offeredPrice || Number.isNaN(numericPrice) || numericPrice <= 0) {
      setOfferError("Enter a valid positive offered price.");
      return;
    }

    setOfferBusy(true);
    try {
      const propId = prop.property_id || prop.id;
      const res = await agencySubmitOffer({
        connection_id: connId,
        property_id: propId,
        agency_lead_id: offerLeadId,
        offered_price: numericPrice,
        price_frequency: offerFreq,
        terms: offerTerms.trim() || undefined,
      });
      const lead = leadsById.get(offerLeadId);
      const nowIso = new Date().toISOString();
      const nextOffers = upsertTrackedOffer(agencyId, {
        id: res.id,
        propertyId: propId,
        connectionId: connId,
        propertyName: prop.name,
        propertyLocation: formatPropertyLocation(prop),
        companyName: prop.company_name || prop.source_company_name || "Partner Company",
        leadId: offerLeadId,
        leadName: lead?.full_name || "Client",
        offeredPrice: String(res.offered_price),
        priceFrequency: offerFreq,
        status: res.status || "Pending",
        terms: offerTerms.trim() || undefined,
        createdAt: nowIso,
        updatedAt: nowIso,
      });
      setTrackedOffers(nextOffers);
      setOfferModalOpen(false);
      showToast(
        offerModalMode === "counter_reply"
          ? `Counter reply #${res.id.slice(0, 8).toUpperCase()} submitted for ${prop.name}. Listing company team notified.`
          : `Property offer #${res.id.slice(0, 8).toUpperCase()} submitted for ${prop.name} (${res.status}).`
      );
      void loadData();
    } catch (err: unknown) {
      setOfferError(formatWorkflowApiError(err, "Failed to submit property offer."));
    } finally {
      setOfferBusy(false);
    }
  };

  const handleFeedbackSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetVisitId = feedbackVisit?.id || manualVisitId.trim();
    if (!targetVisitId || !feedbackText.trim()) {
      setFeedbackError("Please enter a valid Visit ID and visit feedback.");
      return;
    }
    setSubmittingFeedback(true);
    setFeedbackError(null);
    try {
      const updated = await agencySiteVisitFeedback(targetVisitId, {
        feedback: feedbackText.trim(),
        interest_level: interestLevel,
        mark_completed: markCompleted,
      });
      const matchingCard = unifiedVisits.find((v) => v.id === targetVisitId);
      const manualProp = manualVisitPropId ? propertiesById.get(manualVisitPropId) || null : null;
      const manualLead = manualVisitLeadId ? leadsById.get(manualVisitLeadId) || null : null;
      const resolvedPropId = matchingCard?.propertyId || manualProp?.property_id || manualProp?.id || "";
      const resolvedConnId =
        matchingCard?.connectionId || (manualProp ? resolveConnectionForProp(manualProp) : null) || "";

      if (matchingCard?.ownListing) {
        // The server is the record for own-listing visits.
        await loadData({ silent: true }).catch(() => undefined);
      } else if (matchingCard || updated.id) {
        const nextTracked = upsertTrackedVisit(agencyId, {
          id: targetVisitId,
          propertyId: resolvedPropId,
          connectionId: resolvedConnId,
          propertyName:
            matchingCard?.propertyName ||
            manualProp?.name ||
            feedbackVisit?.propertyName ||
            "Site Visit Property",
          propertyLocation:
            matchingCard?.propertyLocation || (manualProp ? formatPropertyLocation(manualProp) : undefined),
          companyName:
            matchingCard?.companyName ||
            manualProp?.company_name ||
            manualProp?.source_company_name ||
            undefined,
          leadId: matchingCard?.leadId || manualVisitLeadId || undefined,
          leadName: matchingCard?.leadName || manualLead?.full_name || undefined,
          leadPhone: matchingCard?.leadPhone ?? manualLead?.phone,
          leadEmail: matchingCard?.leadEmail ?? manualLead?.email,
          scheduledStart: matchingCard?.scheduledStart || new Date().toISOString(),
          scheduledEnd: matchingCard?.scheduledEnd || undefined,
          status: updated.status,
          companyApprovalStatus: matchingCard?.approvalStatus || "Approved",
          agencyFeedback: updated.agency_feedback || feedbackText.trim(),
          interestLevel,
          completedAt: isVisitCompletedStatus(updated.status)
            ? matchingCard?.completedAt || new Date().toISOString()
            : null,
          requirementId: matchingCard?.requirementId || null,
          updatedAt: new Date().toISOString(),
        });
        setTrackedVisits((prev) => [...prev.filter((v) => v.ownListing), ...nextTracked]);
      }
      setFeedbackVisit(null);
      setManualVisitId("");
      setManualVisitPropId("");
      setManualVisitLeadId("");
      setFeedbackText("");
      showToast(
        isVisitCompletedStatus(updated.status)
          ? `Site visit #${targetVisitId.slice(0, 8).toUpperCase()} marked Completed. You can now Proceed to Booking.`
          : "Site visit feedback recorded successfully."
      );
      void loadData();
    } catch (err: unknown) {
      setFeedbackError(formatWorkflowApiError(err, "Failed to record site visit feedback."));
    } finally {
      setSubmittingFeedback(false);
    }
  };

  return (
    <div className="ag-page">
      {/* Header */}
      <PageHeader
        id="site-visits-page-header"
        title={<>Site Visits &amp; Property Offers</>}
        subtitle="Track property-level walkthroughs, company approvals, visit completion, and proceed directly to booking."
        actions={
          <>
            <button
              type="button"
              className="agency-btn-secondary"
              onClick={() => void loadData()}
            >
              <RefreshIcon size={14} />
              <span>Refresh</span>
            </button>
            {activeTab === "visits" ? (
              <>
                <button
                  type="button"
                  className="agency-btn-secondary"
                  onClick={() => {
                    setFeedbackError(null);
                    setManualVisitId(unifiedVisits[0]?.id || "");
                    setFeedbackText("");
                    setMarkCompleted(true);
                    setFeedbackVisit({ id: "" });
                  }}
                >
                  <span>Record Feedback / Complete</span>
                </button>
                <button
                  type="button"
                  className="agency-btn-action"
                  onClick={openScheduleModal}
                >
                  <PlusIcon size={14} />
                  <span>Schedule Site Visit</span>
                </button>
              </>
            ) : (
              <button
                type="button"
                className="agency-btn-action"
                onClick={openOfferModal}
              >
                <PlusIcon size={14} />
                <span>Submit Offer</span>
              </button>
            )}
          </>
        }
      />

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

      {/* Tabs */}
      <div className="agency-tabbar">
        <div className="agency-tabs" role="tablist" aria-label="Site visits and property offers">
          <button
            type="button"
            onClick={() => setActiveTab("visits")}
            role="tab"
            aria-selected={activeTab === "visits"}
            className={`agency-tab ${activeTab === "visits" ? "is-active" : ""}`}
          >
            <ClockIcon size={16} />
            <span>Site Visits ({Math.max(unifiedVisits.length, summary?.pipeline.site_visits || 0)})</span>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("offers")}
            role="tab"
            aria-selected={activeTab === "offers"}
            className={`agency-tab ${activeTab === "offers" ? "is-active" : ""}`}
          >
            <ReceiptIcon size={16} />
            <span>Property Offers ({Math.max(unifiedOffers.length, summary?.pipeline.offers || 0)})</span>
          </button>
        </div>

        {activeTab === "visits" && (
          <div className="ag-row-wrap ag-row-center">
            <div className="agency-segmented is-soft" role="group" aria-label="Quick visit filters">
              {[
                { id: "all", label: `All (${unifiedVisits.length})` },
                {
                  id: "upcoming",
                  label: `Upcoming (${unifiedVisits.filter((v) => !isVisitCompletedStatus(v.status) && !["rejected", "cancelled", "no-show"].includes(String(v.status || "").toLowerCase())).length})`,
                },
                {
                  id: "Completed",
                  label: `Completed (${unifiedVisits.filter((v) => isVisitCompletedStatus(v.status)).length})`,
                },
              ].map((pill) => (
                <button
                  key={pill.id}
                  type="button"
                  onClick={() => setVisitStatusFilter(pill.id)}
                  aria-pressed={visitStatusFilter === pill.id}
                  className={`agency-segmented-btn ${visitStatusFilter === pill.id ? "is-active" : ""}`}
                >
                  {pill.label}
                </button>
              ))}
            </div>
            <select
              value={visitStatusFilter}
              onChange={(e) => setVisitStatusFilter(e.target.value)}
              aria-label="Filter visits by status"
              className="agency-form-control agency-control-auto"
            >
              <option value="all">All Statuses</option>
              <option value="upcoming">Upcoming / Active</option>
              <option value="Pending Approval">Pending Approval</option>
              <option value="Approved">Approved</option>
              <option value="Scheduled">Scheduled</option>
              <option value="Completed">Completed</option>
              <option value="Rejected">Rejected</option>
              <option value="Cancelled">Cancelled</option>
            </select>
          </div>
        )}
      </div>

      {activeTab === "visits" ? (
        <div className="ag-page">
          <div className="agency-card">
            <div className="agency-card-head">
              <div>
                <h2 className="agency-card-title">Site Visit Appointments</h2>
                <p className="agency-card-desc">
                  {summary
                    ? `${summary.pipeline.site_visits} site visit(s) in agency pipeline · Bookings open only after visit completion.`
                    : "Review property visits, company decisions, and completion status."}
                </p>
              </div>
            </div>

            {!loading &&
              (summary?.pipeline.site_visits ?? 0) > unifiedVisits.length && (
                <div className="agency-info-banner">
                  Pipeline summary shows <strong>{summary?.pipeline.site_visits}</strong> total site visit(s), with{" "}
                  <strong>{unifiedVisits.length}</strong> detailed record(s) synced in this workspace.
                  Schedule or record feedback by Visit ID to track earlier walkthroughs here.
                </div>
              )}

            {loading ? (
              <p className="ag-empty-note">
                Loading site visits...
              </p>
            ) : filteredVisits.length === 0 ? (
              <div className="agency-empty-state">
                <div className="agency-empty-icon">
                  <ClockIcon size={28} />
                </div>
                <h3>
                  {visitStatusFilter !== "all"
                    ? `No "${visitStatusFilter}" site visits found`
                    : summary?.pipeline.site_visits
                      ? `${summary.pipeline.site_visits} site visit(s) recorded`
                      : "No site visits scheduled yet"}
                </h3>
                <p>
                  Schedule a property walkthrough directly here, or from Requirements &amp; Matches and Shared Properties.
                </p>
                <div className="agency-empty-actions">
                  <button type="button" className="agency-btn-action" onClick={openScheduleModal}>
                    Schedule Site Visit
                  </button>
                  <Link
                    to="/agency/requirements"
                    className="agency-btn-secondary"
                  >
                    Go to Requirements &amp; Matches
                  </Link>
                </div>
              </div>
            ) : (
              <div className="agency-visit-list">
                {filteredVisits.map((visit) => {
                  const scheduleWindow = formatSiteVisitTimeWindow(visit.scheduledStart, visit.scheduledEnd);
                  const updatedLabel = visit.updatedAt
                    ? formatNotificationCompactTimeIst(visit.updatedAt)
                    : "—";
                  const completed = isVisitCompletedStatus(visit.status);
                  const combinedStatus = resolveCombinedVisitStatus({
                    status: visit.status,
                    approvalStatus: visit.approvalStatus,
                    ownListing: visit.ownListing,
                  });
                  const liveProp = visit.propertyId ? propertiesById.get(visit.propertyId) : undefined;
                  const propStatus = liveProp?.status;
                  const decisionMeta =
                    visit.propertyId && !visit.ownListing ? latestVisitDecisionByProperty.get(visit.propertyId) : undefined;
                  const formattedDecisionMsg = decisionMeta?.message
                    ? formatNotificationMessage(decisionMeta.message, {
                        eventType: decisionMeta.approvalStatus === "Rejected" ? "site_visit_reject" : undefined,
                      })
                    : null;
                  const formattedRejectReason = visit.rejectionOrCancelReason
                    ? prefixRejectionReason(
                        formatNotificationMessage(visit.rejectionOrCancelReason).text
                      )
                    : null;

                  const approvalLower = String(visit.approvalStatus || "").toLowerCase();
                  const visitLower = String(visit.status || "").toLowerCase();
                  const existingBooking = completed
                    ? trackedBookings.find(
                        (b) =>
                          String(b.status || "").toLowerCase() !== "rejected" &&
                          (b.relatedSiteVisitId === visit.id ||
                            (visit.propertyId &&
                              b.propertyId === visit.propertyId &&
                              (!visit.leadId || b.leadId === visit.leadId)))
                      )
                    : undefined;
                  const bookingCode = existingBooking
                    ? `#${existingBooking.id.slice(0, 6).toUpperCase()}`
                    : null;
                  const scheduleLabel = `${scheduleWindow.label}${
                    !scheduleWindow.label.includes("IST") && !scheduleWindow.label.includes("TBD") ? " IST" : ""
                  }`;
                  const inventoryHeld =
                    propStatus && String(propStatus).toLowerCase() !== "available" ? String(propStatus) : null;

                  type StepState = "done" | "current" | "warn" | "failed" | "upcoming";
                  const approvalStep: { state: StepState; caption: string; hint?: string } =
                    approvalLower === "approved"
                      ? { state: "done", caption: "Approved" }
                      : approvalLower === "rejected"
                        ? { state: "failed", caption: "Declined" }
                        : approvalLower === "rescheduled"
                          ? { state: "done", caption: "New time set" }
                          : completed
                            ? {
                                state: "warn",
                                caption: "Not recorded",
                                hint: "The visit went ahead, but the company never marked its approval. You can still book.",
                              }
                            : visitLower === "cancelled"
                              ? { state: "upcoming", caption: "Not needed" }
                              : { state: "current", caption: visit.ownListing ? "Waiting on your team" : "Waiting on company" };
                  const visitStep: { state: StepState; caption: string } = completed
                    ? {
                        state: "done",
                        caption: visit.completedAt ? formatNotificationCompactTimeIst(visit.completedAt) : "Done",
                      }
                    : visitLower === "cancelled"
                      ? { state: "failed", caption: "Cancelled" }
                      : visitLower === "no-show"
                        ? { state: "failed", caption: "Client didn't attend" }
                        : approvalLower === "rejected"
                          ? { state: "upcoming", caption: "Won't happen" }
                          : {
                              state: approvalLower === "approved" || approvalLower === "rescheduled" ? "current" : "upcoming",
                              caption: "Not yet",
                            };
                  const bookingStep: { state: StepState; caption: string } = existingBooking
                    ? { state: "done", caption: `${bookingCode} ${String(existingBooking.status || "submitted").toLowerCase()}` }
                    : completed
                      ? { state: "current", caption: "Ready to book" }
                      : { state: "upcoming", caption: "After the visit" };
                  const steps: { key: string; title: string; state: StepState; caption: string; hint?: string }[] = [
                    { key: "req", title: "Requested", state: "done", caption: visit.ownListing ? "Sent to your team" : "Sent to company" },
                    { key: "appr", title: visit.ownListing ? "Team confirmation" : "Company approval", ...approvalStep },
                    { key: "visit", title: "Site visit", ...visitStep },
                    { key: "book", title: "Booking", ...bookingStep },
                  ];
                  const stateWord: Record<StepState, string> = {
                    done: "done",
                    current: "in progress",
                    warn: "needs attention",
                    failed: "stopped",
                    upcoming: "not started",
                  };

                  return (
                    <article
                      key={visit.id}
                      className={`agency-visit-card agency-visit-card--track visit-${combinedStatus.key}`}
                      aria-label={`${visit.propertyName} site visit with ${visit.leadName}: ${combinedStatus.label}`}
                    >
                      <header className="agency-visit-head">
                        <div className="agency-visit-col-prop">
                          <div className="agency-visit-thumb">
                            {visit.propertyImage ? (
                              <img src={visit.propertyImage} alt="" />
                            ) : (
                              <BuildingIcon size={22} />
                            )}
                          </div>
                          <div className="agency-visit-prop-info">
                            <div className="agency-visit-title-row">
                              <h3 className="agency-visit-prop-title" title={visit.propertyName}>
                                {visit.propertyName}
                              </h3>
                              {inventoryHeld && (
                                <span
                                  className="agency-visit-held"
                                  title={`This property is currently ${inventoryHeld} in the company's inventory`}
                                >
                                  {inventoryHeld}
                                </span>
                              )}
                            </div>
                            <span className="agency-visit-sub">{visit.propertyLocation}</span>
                            <span className="agency-visit-sub">
                              {visit.ownListing ? (
                                <>Your own {String(visit.listingType).toLowerCase()} listing</>
                              ) : (
                                <>
                                  {visit.listingType} listing from <strong>{visit.companyName}</strong>
                                </>
                              )}
                            </span>
                          </div>
                        </div>

                        <dl className="agency-visit-who">
                          <div>
                            <dt>Client</dt>
                            <dd>
                              <strong>{visit.leadName}</strong>
                              {visit.leadPhone && (
                                <a className="agency-visit-phone" href={`tel:${visit.leadPhone}`}>
                                  {visit.leadPhone}
                                </a>
                              )}
                            </dd>
                          </div>
                          <div>
                            <dt>Visit window</dt>
                            <dd>{scheduleLabel}</dd>
                          </div>
                        </dl>
                      </header>

                      <ol className="agency-visit-track" aria-label="Visit progress">
                        {steps.map((step) => (
                          <li
                            key={step.key}
                            className={`agency-visit-step is-${step.state}`}
                            title={step.hint}
                          >
                            <span className="agency-visit-node" aria-hidden="true">
                              {step.state === "done" ? (
                                <svg width="10" height="10" viewBox="0 0 12 12">
                                  <path d="M2.5 6.2l2.3 2.3 4.7-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                                </svg>
                              ) : step.state === "failed" ? (
                                <svg width="10" height="10" viewBox="0 0 12 12">
                                  <path d="M3 3l6 6M9 3l-6 6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
                                </svg>
                              ) : step.state === "warn" ? (
                                "!"
                              ) : null}
                            </span>
                            <span className="agency-visit-step-text">
                              <span className="agency-visit-step-title">
                                {step.title}
                                <span className="agency-visit-sr">: {stateWord[step.state]}</span>
                              </span>
                              <span className="agency-visit-step-caption">{step.caption}</span>
                            </span>
                          </li>
                        ))}
                      </ol>

                      {approvalStep.hint && <p className="agency-visit-hint">{approvalStep.hint}</p>}

                      <footer className="agency-visit-foot">
                        <div className="agency-visit-notes">
                          {visit.feedback && (
                            <p className="agency-visit-feedback">
                              {visit.interestLevel && (
                                <span className={`agency-visit-interest is-${String(visit.interestLevel).toLowerCase()}`}>
                                  {visit.interestLevel} interest
                                </span>
                              )}
                              <q>{visit.feedback}</q>
                            </p>
                          )}
                          {formattedDecisionMsg && !formattedRejectReason && (
                            <p className="agency-visit-sub">
                              Company: {formattedDecisionMsg.text}
                              {formattedDecisionMsg.reasonLine ? ` ${formattedDecisionMsg.reasonLine}` : ""}
                            </p>
                          )}
                          {formattedRejectReason && (
                            <p className="agency-visit-reason">{formattedRejectReason}</p>
                          )}
                          <div className="agency-visit-refs">
                            <ShortId id={visit.id} prefix="Visit" titlePrefix="Site Visit UUID" />
                            {visit.propertyId && (
                              <ShortId id={visit.propertyId} prefix="Property" titlePrefix="Property UUID" />
                            )}
                            {visit.requirementId && (
                              <ShortId id={visit.requirementId} prefix="Requirement" titlePrefix="Requirement UUID" />
                            )}
                            <span className="agency-visit-updated">Updated {updatedLabel}</span>
                          </div>
                        </div>

                        <div className="agency-visit-actions">
                          {visit.canSubmitFeedback && (
                            <button
                              type="button"
                              className="agency-btn-secondary"
                              onClick={() => {
                                setFeedbackError(null);
                                setManualVisitId(visit.id);
                                setFeedbackText(visit.feedback || "");
                                setMarkCompleted(true);
                                setFeedbackVisit({ id: visit.id, propertyName: visit.propertyName });
                              }}
                            >
                              Record visit outcome
                            </button>
                          )}
                          {completed &&
                            (existingBooking ? (
                              <Link
                                to="/agency/bookings"
                                className="agency-btn-secondary"
                                title={`Booking #${existingBooking.id.slice(0, 8).toUpperCase()} (${existingBooking.status})`}
                              >
                                View booking {bookingCode}
                              </Link>
                            ) : (
                              <button
                                type="button"
                                className="agency-btn-action"
                                disabled={!visit.canProceedToBooking}
                                title={visit.bookingBlockReason || "Open a prefilled booking request for this visit"}
                                onClick={() => handleProceedToBooking(visit)}
                              >
                                Book this property
                              </button>
                            ))}
                        </div>
                      </footer>
                    </article>
                  );
                })}
              </div>
            )}
          </div>

          {/* Enriched & Deduplicated Site Visit Notifications */}
          {visitNotifications.length > 0 && (
            <div className="agency-card">
              <div className="agency-card-head">
                <div>
                  <h2 className="agency-card-title">Site Visit Activity &amp; Updates ({visitNotifications.length})</h2>
                  <p className="agency-card-desc">
                    Property-linked updates deduplicated across company approval events.
                  </p>
                </div>
              </div>
              <div className="agency-activity-list">
                {visitNotifications.map((item) => {
                  const n = item.notification;
                  const prop = item.property;
                  const dt = formatDateTime(n.created_at);
                  const evt = String(n.event_type || "").toLowerCase();
                  const isApproved = evt.includes("approve");
                  const isRejected = evt.includes("reject");
                  const isRescheduled = evt.includes("reschedule");
                  const isCompleted = evt.includes("complet");

                  const iconBoxClass = isApproved || isCompleted
                    ? "success"
                    : isRejected
                      ? "danger"
                      : "warning";

                  const badgeClass = isApproved || isCompleted
                    ? "agency-badge active"
                    : isRejected
                      ? "agency-badge rejected"
                      : "agency-badge pending";

                  const badgeLabel = isApproved
                    ? "Visit Approved"
                    : isRejected
                      ? "Visit Declined"
                      : isCompleted
                        ? "Visit Completed"
                        : isRescheduled
                          ? "Rescheduled"
                          : "Site Visit";

                  return (
                    <div key={n.id} className="agency-activity-item">
                      <div className={`agency-activity-icon-box ${iconBoxClass}`}>
                        {isApproved || isCompleted ? (
                          <CheckCircleIcon size={20} />
                        ) : isRejected ? (
                          <AlertCircleIcon size={20} />
                        ) : (
                          <ClockIcon size={20} />
                        )}
                      </div>

                      <div className="agency-activity-body">
                        <div className="agency-activity-head">
                          <h4 className="agency-activity-title">{item.headline}</h4>
                          <span className={badgeClass}>{badgeLabel}</span>
                          {item.occurrences > 1 && (
                            <span className="agency-badge pending">×{item.occurrences} events</span>
                          )}
                          {item.propertyName && (
                            <span className="agency-activity-tag">
                              <BuildingIcon size={12} />
                              {item.propertyName}
                            </span>
                          )}
                          {n.property_id && (
                            <ShortId id={n.property_id} prefix="Prop:" titlePrefix="Property UUID" />
                          )}
                        </div>

                        <p className="agency-activity-desc">
                          {(() => {
                            const fmt = formatNotificationMessage(n.message, {
                              eventType: n.event_type,
                              rejectionReason: (n.payload?.rejection_reason as string | undefined) || (n.payload?.reason as string | undefined),
                            });
                            return (
                              <>
                                {fmt.text}
                                {fmt.reasonLine && (
                                  <span style={{ display: "block", marginTop: 4, color: "var(--ag-danger)", fontWeight: 500 }}>
                                    {fmt.reasonLine}
                                  </span>
                                )}
                              </>
                            );
                          })()}
                        </p>

                        {(item.companyName || (prop && formatPropertyLocation(prop))) && (
                          <div className="agency-activity-tags">
                            {item.companyName && (
                              <span className="agency-activity-tag">
                                Company: {item.companyName}
                              </span>
                            )}
                            {prop && formatPropertyLocation(prop) && (
                              <span className="agency-activity-tag">
                                Location: {formatPropertyLocation(prop)}
                              </span>
                            )}
                          </div>
                        )}
                      </div>

                      <div className="agency-activity-meta">
                        <span className="agency-activity-time">
                          <ClockIcon size={12} />
                          <span>{dt.date} {dt.time}</span>
                        </span>
                        <span className={badgeClass}>
                          {isApproved ? "Approved" : isRejected ? "Declined" : isCompleted ? "Completed" : "Active"}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      ) : (
        /* Property Offers Tab */
        <div className="ag-page">
          <div className="agency-card">
            <div className="agency-card-head">
              <div>
                <h2 className="agency-card-title">Client Property Offers</h2>
                <p className="agency-card-desc">
                  {summary
                    ? `${summary.pipeline.offers} property offer(s) tracked · Offers are negotiation proposals separate from confirmed bookings.`
                    : "Review submitted client offers and company negotiation responses."}
                </p>
              </div>
            </div>

            {loading ? (
              <p className="ag-empty-note">
                Loading offers...
              </p>
            ) : unifiedOffers.length === 0 ? (
              <div className="agency-empty-state">
                <div className="agency-empty-icon">
                  <ReceiptIcon size={28} />
                </div>
                <h3>
                  {summary?.pipeline.offers
                    ? `${summary.pipeline.offers} offer(s) recorded`
                    : "No property offers submitted yet"}
                </h3>
                <p>
                  Submit purchase or rental offers directly on authorized shared properties.
                </p>
                <div className="agency-empty-actions">
                  <button type="button" className="agency-btn-action" onClick={openOfferModal}>
                    Submit Offer
                  </button>
                  <Link
                    to="/agency/properties"
                    className="agency-btn-secondary"
                  >
                    Browse Shared Properties
                  </Link>
                </div>
              </div>
            ) : (
              <div className="agency-visit-list">
                {unifiedOffers.map((offer) => {
                  const subFmt = formatDateTime(offer.createdAt);
                  return (
                    <article key={offer.id} className="agency-visit-card">
                      <div className="agency-visit-col-prop">
                        <div className="agency-visit-thumb">
                          {offer.propertyImage ? (
                            <img src={offer.propertyImage} alt={offer.propertyName} />
                          ) : (
                            <BuildingIcon size={24} />
                          )}
                        </div>
                        <div className="agency-visit-prop-info">
                          <h3 className="agency-visit-prop-title">{offer.propertyName}</h3>
                          {offer.propertyId && (
                            <ShortId id={offer.propertyId} prefix="Property ID:" titlePrefix="Property UUID" />
                          )}
                          <span className="agency-visit-sub">{offer.propertyLocation}</span>
                          <span className="agency-visit-sub">
                            Company: <strong>{offer.companyName}</strong>
                          </span>
                        </div>
                      </div>

                      <div className="agency-visit-col-details">
                        <div className="agency-visit-detail-line">
                          <span className="agency-visit-detail-label">Client</span>
                          <strong>{offer.leadName}</strong>
                        </div>
                        <div className="agency-visit-detail-line">
                          <span className="agency-visit-detail-label">Offered Price</span>
                          <strong className="ag-tone-success">
                            ₹ {Number(offer.offeredPrice).toLocaleString()} ({offer.priceFrequency})
                          </strong>
                        </div>
                        {offer.counterPrice && (
                          <div className="agency-visit-detail-line">
                            <span className="agency-visit-detail-label">Counter Price</span>
                            <strong className="ag-tone-warning">
                              ₹ {Number(offer.counterPrice).toLocaleString()}
                            </strong>
                          </div>
                        )}
                        <div className="agency-visit-detail-line">
                          <span className="agency-visit-detail-label">Submitted</span>
                          <span>{subFmt.date}</span>
                        </div>
                        {offer.responseNotes && (
                          <div className="agency-visit-detail-line">
                            <span className="agency-visit-detail-label">Company Reply</span>
                            <span>{offer.responseNotes}</span>
                          </div>
                        )}
                      </div>

                      <div className="agency-visit-col-status">
                        <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 8, width: "100%" }}>
                          <span className={`agency-badge ${getBadgeToneClass(offer.status)}`}>
                            Offer: {offer.status}
                          </span>
                          <span className="agency-visit-sub ag-text-right">
                            {offer.status === "Accepted"
                              ? "Offer accepted by company — proceed directly to Booking to reserve this property."
                              : offer.status === "Countered"
                                ? "Company proposed a counter price. You can accept & book or propose a revised counter."
                                : offer.status === "Rejected"
                                  ? "Offer declined by listing company."
                                  : "Under company negotiation review (not a booking)."}
                          </span>

                          <div className="agency-visit-actions" style={{ marginTop: 4 }}>
                            {offer.status === "Countered" && (
                              <>
                                <button
                                  type="button"
                                  className="agency-btn-action"
                                  onClick={() => handleProceedOfferToBooking(offer)}
                                  title={`Accept company's counter price of ₹${Number(offer.counterPrice).toLocaleString()} and proceed to booking`}
                                >
                                  Accept &amp; Book (₹{Number(offer.counterPrice).toLocaleString()})
                                </button>
                                <button
                                  type="button"
                                  className="agency-btn-secondary"
                                  onClick={() => openCounterReplyModal(offer)}
                                  title="Reply to company with a revised counter offer"
                                >
                                  Reply / Re-Counter
                                </button>
                              </>
                            )}

                            {offer.status === "Accepted" && (
                              <button
                                type="button"
                                className="agency-btn-action"
                                onClick={() => handleProceedOfferToBooking(offer)}
                                title="Proceed to booking request for this accepted offer"
                              >
                                Proceed to Booking
                              </button>
                            )}
                          </div>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </div>

          {offerNotifications.length > 0 && (
            <div className="agency-card">
              <div className="agency-card-head">
                <div>
                  <h2 className="agency-card-title">Offer Negotiation Updates ({offerNotifications.length})</h2>
                  <p className="agency-card-desc">
                    Counteroffers, price proposals, and company negotiation decisions.
                  </p>
                </div>
              </div>
              <div className="agency-activity-list">
                {offerNotifications.map((item) => {
                  const n = item.notification;
                  const prop = item.property;
                  const dt = formatDateTime(n.created_at);
                  const evt = String(n.event_type || "").toLowerCase();
                  const isAccepted = evt.includes("accept");
                  const isRejected = evt.includes("reject");
                  const isCounter = evt.includes("counter");

                  const iconBoxClass = isAccepted
                    ? "success"
                    : isRejected
                      ? "danger"
                      : "warning";

                  const badgeClass = isAccepted
                    ? "agency-badge active"
                    : isRejected
                      ? "agency-badge rejected"
                      : "agency-badge pending";

                  const badgeLabel = isAccepted
                    ? "Offer Accepted"
                    : isRejected
                      ? "Offer Declined"
                      : isCounter
                        ? "Counter Offer"
                        : "Offer Update";

                  return (
                    <div key={n.id} className="agency-activity-item">
                      <div className={`agency-activity-icon-box ${iconBoxClass}`}>
                        {isAccepted ? (
                          <CheckCircleIcon size={20} />
                        ) : isRejected ? (
                          <AlertCircleIcon size={20} />
                        ) : (
                          <ReceiptIcon size={20} />
                        )}
                      </div>

                      <div className="agency-activity-body">
                        <div className="agency-activity-head">
                          <h4 className="agency-activity-title">{item.headline}</h4>
                          <span className={badgeClass}>{badgeLabel}</span>
                          {item.occurrences > 1 && (
                            <span className="agency-badge pending">×{item.occurrences} events</span>
                          )}
                          {item.propertyName && (
                            <span className="agency-activity-tag">
                              <BuildingIcon size={12} />
                              {item.propertyName}
                            </span>
                          )}
                          {n.property_id && (
                            <ShortId id={n.property_id} prefix="Prop:" titlePrefix="Property UUID" />
                          )}
                        </div>

                        <p className="agency-activity-desc">
                          {(() => {
                            const fmt = formatNotificationMessage(n.message, {
                              eventType: n.event_type,
                              rejectionReason: (n.payload?.rejection_reason as string | undefined) || (n.payload?.reason as string | undefined),
                            });
                            return (
                              <>
                                {fmt.text}
                                {fmt.reasonLine && (
                                  <span style={{ display: "block", marginTop: 4, color: "var(--ag-danger)", fontWeight: 500 }}>
                                    {fmt.reasonLine}
                                  </span>
                                )}
                              </>
                            );
                          })()}
                        </p>

                        {(item.companyName || (prop && formatPropertyLocation(prop))) && (
                          <div className="agency-activity-tags">
                            {item.companyName && (
                              <span className="agency-activity-tag">
                                Company: {item.companyName}
                              </span>
                            )}
                            {prop && formatPropertyLocation(prop) && (
                              <span className="agency-activity-tag">
                                Location: {formatPropertyLocation(prop)}
                              </span>
                            )}
                          </div>
                        )}

                        {isCounter && (
                          <div style={{ marginTop: 8, display: "flex", gap: 8, flexWrap: "wrap" }}>
                            {(() => {
                              const matchingOffer = unifiedOffers.find(
                                (o) => o.id === n.payload?.offer_id || (o.propertyId && o.propertyId === n.property_id)
                              );
                              if (matchingOffer) {
                                return (
                                  <>
                                    <button
                                      type="button"
                                      className="agency-btn-action agency-btn-sm"
                                      onClick={() => handleProceedOfferToBooking(matchingOffer)}
                                    >
                                      Accept &amp; Book
                                    </button>
                                    <button
                                      type="button"
                                      className="agency-btn-secondary agency-btn-sm"
                                      onClick={() => openCounterReplyModal(matchingOffer)}
                                    >
                                      Reply / Re-Counter
                                    </button>
                                  </>
                                );
                              }
                              return null;
                            })()}
                          </div>
                        )}
                      </div>

                      <div className="agency-activity-meta">
                        <span className="agency-activity-time">
                          <ClockIcon size={12} />
                          <span>{dt.date} {dt.time}</span>
                        </span>
                        <span className={badgeClass}>
                          {badgeLabel}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Modal: Site Visit Feedback / Completion */}
      {feedbackVisit && (
        <div className="agency-modal-backdrop" onClick={() => !submittingFeedback && setFeedbackVisit(null)}>
          <div className="agency-modal" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>
                {feedbackVisit.propertyName
                  ? `Visit Feedback: ${feedbackVisit.propertyName}`
                  : "Record Site Visit Feedback"}
              </h3>
              <button
                type="button"
                className="agency-toggle-btn"
                onClick={() => setFeedbackVisit(null)}
                disabled={submittingFeedback}
aria-label="Close"
              >
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleFeedbackSubmit}>
              <div className="agency-modal-body">
                {feedbackError && <div className="agency-login-alert">{feedbackError}</div>}
                {!feedbackVisit.id && (
                  <>
                    <div className="agency-form-group">
                      <label>Site Visit UUID *</label>
                      <div className="agency-input-wrap">
                        <input
                          type="text"
                          placeholder="Paste Site Visit ID..."
                          value={manualVisitId}
                          onChange={(e) => setManualVisitId(e.target.value)}
                          required
                        />
                      </div>
                    </div>
                    <div className="agency-form-grid-2">
                      <div className="agency-form-group">
                        <label>Associated Property (Optional)</label>
                        <div className="agency-input-wrap">
                          <select
                            value={manualVisitPropId}
                            onChange={(e) => setManualVisitPropId(e.target.value)}
                          >
                            <option value="">-- Match Property --</option>
                            {sharedProperties.map((p) => (
                              <option key={p.id} value={p.id}>
                                {p.name} ({p.city})
                              </option>
                            ))}
                          </select>
                        </div>
                      </div>
                      <div className="agency-form-group">
                        <label>Client Lead (Optional)</label>
                        <div className="agency-input-wrap">
                          <select
                            value={manualVisitLeadId}
                            onChange={(e) => setManualVisitLeadId(e.target.value)}
                          >
                            <option value="">-- Match Client --</option>
                            {leads.map((l) => (
                              <option key={l.id} value={l.id}>
                                {l.full_name}
                              </option>
                            ))}
                          </select>
                        </div>
                      </div>
                    </div>
                  </>
                )}
                <div className="agency-form-group">
                  <label>Client Interest Level</label>
                  <div className="agency-input-wrap">
                    <select
                      value={interestLevel}
                      onChange={(e) => setInterestLevel(e.target.value as any)}
                    >
                      <option value="High">High Interest (Ready to book/offer)</option>
                      <option value="Medium">Medium Interest (Considering options)</option>
                      <option value="Low">Low Interest (Concerns with layout/price)</option>
                      <option value="Not Interested">Not Interested</option>
                    </select>
                  </div>
                </div>

                <div className="agency-form-group">
                  <label>Visit Feedback &amp; Outcome *</label>
                  <div className="agency-input-wrap">
                    <textarea
                      placeholder="Client reactions, unit condition, pricing notes, or next steps..."
                      value={feedbackText}
                      onChange={(e) => setFeedbackText(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <label className="agency-check">
                  <input
                    type="checkbox"
                    checked={markCompleted}
                    onChange={(e) => setMarkCompleted(e.target.checked)}
                  />
                  <span>Confirm site visit as Completed (enables Proceed to Booking)</span>
                </label>
              </div>
              <div className="agency-modal-foot">
                <button
                  type="button"
                  className="agency-btn-secondary"
                  onClick={() => setFeedbackVisit(null)}
                  disabled={submittingFeedback}
                >
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={submittingFeedback}>
                  {submittingFeedback ? "Saving..." : markCompleted ? "Complete Visit & Save" : "Save Feedback"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Schedule Site Visit */}
      {scheduleModalOpen && (
        <div className="agency-modal-backdrop" onClick={() => !scheduleBusy && setScheduleModalOpen(false)}>
          <div className="agency-modal" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Schedule Site Visit</h3>
              <button
                type="button"
                className="agency-toggle-btn"
                onClick={() => setScheduleModalOpen(false)}
                disabled={scheduleBusy}
aria-label="Close"
              >
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleScheduleVisit}>
              <div className="agency-modal-body">
                {scheduleError && <div className="agency-login-alert">{scheduleError}</div>}
                <div className="agency-form-group">
                  <label>Authorized Shared Property *</label>
                  <div className="agency-input-wrap">
                    <select
                      value={visitPropId}
                      onChange={(e) => setVisitPropId(e.target.value)}
                      required
                    >
                      <option value="">-- Select Shared Property --</option>
                      {availableBookingProperties.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name} ({p.city} · {p.listing_type})
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="agency-form-group">
                  <label>Client Lead *</label>
                  <div className="agency-input-wrap">
                    <select
                      value={visitLeadId}
                      onChange={(e) => setVisitLeadId(e.target.value)}
                      required
                    >
                      <option value="">-- Select Client Lead --</option>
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
                    <label>Start Date &amp; Time *</label>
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
                    <label>End Date &amp; Time *</label>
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
                  <label>Visit Notes / Client Preferences</label>
                  <div className="agency-input-wrap">
                    <textarea
                      placeholder="Special visitor instructions or client preferences..."
                      value={visitNotes}
                      onChange={(e) => setVisitNotes(e.target.value)}
                    />
                  </div>
                </div>
              </div>
              <div className="agency-modal-foot">
                <button
                  type="button"
                  className="agency-btn-secondary"
                  onClick={() => setScheduleModalOpen(false)}
                  disabled={scheduleBusy}
                >
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={scheduleBusy}>
                  {scheduleBusy ? "Requesting..." : "Request Site Visit"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Submit Property Offer / Reply Counter */}
      {offerModalOpen && (
        <div className="agency-modal-backdrop" onClick={() => !offerBusy && setOfferModalOpen(false)}>
          <div className="agency-modal" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>
                {offerModalMode === "counter_reply"
                  ? `Reply to Counteroffer — ${replyingOfferTitle}`
                  : "Submit Property Offer"}
              </h3>
              <button
                type="button"
                className="agency-toggle-btn"
                onClick={() => setOfferModalOpen(false)}
                disabled={offerBusy}
aria-label="Close"
              >
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSubmitOffer}>
              <div className="agency-modal-body">
                {offerError && <div className="agency-login-alert">{offerError}</div>}

                {offerModalMode === "counter_reply" && (
                  <div className="agency-info-banner is-warning">
                    You are sending a revised counter price or terms back to the listing company.
                  </div>
                )}

                <div className="agency-form-group">
                  <label>Authorized Shared Property *</label>
                  <div className="agency-input-wrap">
                    <select
                      value={offerPropId}
                      onChange={(e) => {
                        const nextId = e.target.value;
                        setOfferPropId(nextId);
                        const matchProp = sharedProperties.find((p) => p.id === nextId);
                        if (matchProp) {
                          setOfferedPrice(String(matchProp.price));
                          setOfferFreq(matchProp.listing_type === "Sale" ? "One-Time" : "Monthly");
                        }
                      }}
                      required
                      disabled={offerModalMode === "counter_reply"}
                    >
                      <option value="">-- Select Shared Property --</option>
                      {sharedProperties.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name} ({p.city} · {p.listing_type})
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="agency-form-group">
                  <label>Client Lead *</label>
                  <div className="agency-input-wrap">
                    <select
                      value={offerLeadId}
                      onChange={(e) => setOfferLeadId(e.target.value)}
                      required
                      disabled={offerModalMode === "counter_reply" && Boolean(offerLeadId)}
                    >
                      <option value="">-- Select Client Lead --</option>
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
                    <label>
                      {offerModalMode === "counter_reply" ? "Revised Counter Price *" : "Offered Price / Rent *"}
                    </label>
                    <div className="agency-input-wrap">
                      <input
                        type="number"
                        min="1"
                        value={offeredPrice}
                        onChange={(e) => setOfferedPrice(e.target.value)}
                        required
                      />
                    </div>
                  </div>
                  <div className="agency-form-group">
                    <label>Frequency</label>
                    <div className="agency-input-wrap">
                      <select
                        value={offerFreq}
                        onChange={(e) => setOfferFreq(e.target.value as "One-Time" | "Monthly" | "Yearly")}
                      >
                        <option value="One-Time">One-Time (Sale)</option>
                        <option value="Monthly">Monthly</option>
                        <option value="Yearly">Yearly</option>
                      </select>
                    </div>
                  </div>
                </div>

                <div className="agency-form-group">
                  <label>
                    {offerModalMode === "counter_reply" ? "Counter Reply Notes / Terms" : "Terms / Payment Notes"}
                  </label>
                  <div className="agency-input-wrap">
                    <textarea
                      placeholder={
                        offerModalMode === "counter_reply"
                          ? "Explain your revised offer or payment terms to the company..."
                          : "Payment schedule, furnishing requests, or conditions..."
                      }
                      value={offerTerms}
                      onChange={(e) => setOfferTerms(e.target.value)}
                    />
                  </div>
                </div>
              </div>
              <div className="agency-modal-foot">
                <button
                  type="button"
                  className="agency-btn-secondary"
                  onClick={() => setOfferModalOpen(false)}
                  disabled={offerBusy}
                >
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={offerBusy}>
                  {offerBusy
                    ? "Submitting..."
                    : offerModalMode === "counter_reply"
                      ? "Send Revised Counteroffer"
                      : "Submit Offer"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
