import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useOutletContext } from "react-router-dom";
import { getCachedAgencyActorMe } from "../../services/agencyAuthService";
import {
  agencyListSharedProperties,
  agencyListConnections,
  agencyListNotifications,
} from "../../services/agencyCollaborationService";
import {
  listAgencyLeads,
  agencyListSaleBookingRequests,
  agencySubmitSaleBookingRequest,
  agencySubmitRentalBookingRequest,
  agencySignSaleAgreement,
  agencySubmitPaymentEvidence,
  getAgencyBookingPaymentSummary,
  previewLeaseEscalation,
} from "../../services/agencyWorkflowService";
import type {
  AgencyActorMeResponse,
  AgencyNotificationItem,
  AgencySharedProperty,
  CompanyAgencyConnection,
} from "../../types/agency";
import type {
  AgencyLead,
  AgencyBookingPaymentSummary,
  LeaseEscalationPreviewResponse,
} from "../../types/agencyWorkflow";
import {
  type AgencyBookingPrefillState,
  type AgencyInstallmentScheduleRow,
  type TrackedAgencyBookingRequest,
  type TrackedAgencySiteVisit,
  downloadAgreementTextDocument,
  enrichAndDeduplicateNotifications,
  extractApprovedTokenNotifications,
  formatApprovedTokenNotificationMessage,
  formatInrCurrency,
  formatIstDateTime,
  formatNotificationMessage,
  formatPropertyLocation,
  formatWorkflowApiError,
  getBadgeToneClass,
  isVisitCompletedStatus,
  mapTransactionStatusDisplayLabel,
  readAgencyActivityStore,
  readAllCompanyBookingDecisions,
  reconcileTrackedBookingsWithBackend,
  resolveAgencyBookingDisplayStatus,
  resolveSaleAgreementDisplayStatus,
  resolveSalePaymentProgressSummary,
  resolveSaleTokenDisplayState,
  upsertTrackedBookingRequest,
  validateSelectedInstallmentPayment,
  validateTokenPaymentSubmission,
  writeAgencyActivityStore,
} from "../../utils/agencyCollaborationView";
import { extractPropertyImageUrls, resolveImageUrl } from "../../utils/imageUrl";
import { mergeServerSaleBookingRequests } from "../../utils/agencyBookingSync";
import { AGENCY_ACTIVITY_EVENT, AGENCY_FALLBACK_POLL_MS, useLiveRefresh } from "../../hooks/useLiveRefresh";
import AgencyInstallmentScheduleSection from "../../components/agency/AgencyInstallmentScheduleSection";
import AgencyBuyerDetailsFields, {
  EMPTY_BUYER_DETAILS,
  buyerDetailsFromLead,
  buyerDetailsPayload,
  validateBuyerDetails,
  type BuyerDetails,
} from "../../components/agency/AgencyBuyerDetailsFields";
import { ShortId } from "../../components/common/ShortId";
import PageHeader from "../../components/common/PageHeader";
import {
  CreditCardIcon,
  CalculatorIcon,
  FileSignatureIcon,
  FileTextIcon,
  UploadIcon,
  RefreshIcon,
  AlertCircleIcon,
  CheckCircleIcon,
  XIcon,
} from "../../components/common/SupportPortalIcons";
import { Pagination } from "../../components/common/Pagination";

/** Booking status updates shown per page. */
const STATUS_UPDATES_PAGE_SIZE = 5;

type BookingUpdateCategory = "all" | "held" | "booked" | "payment" | "rejected" | "other";

const BOOKING_UPDATE_FILTERS: { value: BookingUpdateCategory; label: string }[] = [
  { value: "all", label: "All updates" },
  { value: "held", label: "Reserved (Hold)" },
  { value: "booked", label: "Booked" },
  { value: "payment", label: "Payment updates" },
  { value: "rejected", label: "Request rejected" },
  { value: "other", label: "Other booking updates" },
];

/** Groups a booking-related notification event type into a filter category. */
function bookingUpdateCategory(eventType?: string | null): Exclude<BookingUpdateCategory, "all"> {
  const evt = String(eventType || "").toLowerCase();
  if (evt === "property_held") return "held";
  if (evt === "property_booked") return "booked";
  if (evt.startsWith("payment_")) return "payment";
  if (evt === "booking_request_rejected") return "rejected";
  return "other";
}

function mapSupportedBookingStatusLabel(status?: string | null, paymentStatus?: string | null): string {
  return resolveAgencyBookingDisplayStatus(status, paymentStatus);
}

export default function AgencyBookings() {
  const location = useLocation();
  const outletContext = useOutletContext<{ agencyMe?: AgencyActorMeResponse | null } | null>();
  const agencyMe = outletContext?.agencyMe;
  const agencyId = agencyMe?.agency_id || getCachedAgencyActorMe()?.agency_id || null;

  const locationState = location.state as {
    bookingPrefill?: AgencyBookingPrefillState;
    focusRequestId?: string | null;
    focusBookingId?: string | null;
  } | null;
  const incomingPrefill = locationState?.bookingPrefill;

  const [prefillBanner, setPrefillBanner] = useState<AgencyBookingPrefillState | null>(
    incomingPrefill || null
  );
  const [prefillApplied, setPrefillApplied] = useState(false);
  const [focusApplied, setFocusApplied] = useState(false);

  const [properties, setProperties] = useState<AgencySharedProperty[]>([]);
  const [connections, setConnections] = useState<CompanyAgencyConnection[]>([]);
  const [leads, setLeads] = useState<AgencyLead[]>([]);
  const [notifications, setNotifications] = useState<AgencyNotificationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [recentRequests, setRecentRequests] = useState<TrackedAgencyBookingRequest[]>([]);
  const [completedVisits, setCompletedVisits] = useState<TrackedAgencySiteVisit[]>([]);
  const [showCompletedVisitsPanel, setShowCompletedVisitsPanel] = useState(false);

  // Sale Booking form modal
  const [showSaleModal, setShowSaleModal] = useState(false);
  const [salePropId, setSalePropId] = useState("");
  const [saleLeadId, setSaleLeadId] = useState("");
  const [salePrice, setSalePrice] = useState("");
  const [bookingAmount, setBookingAmount] = useState("");
  const [paymentPref, setPaymentPref] = useState<"Full Payment" | "Installments">("Installments");
  const [saleNotes, setSaleNotes] = useState("");
  const [saleSiteVisitId, setSaleSiteVisitId] = useState<string | null>(null);
  const [saleRequirementId, setSaleRequirementId] = useState<string | null>(null);
  const [saleConsentConfirmed, setSaleConsentConfirmed] = useState(true);
  // The buyer's own details (required by the backend); pre-filled from the chosen lead, editable.
  const [saleBuyer, setSaleBuyer] = useState<BuyerDetails>(EMPTY_BUYER_DETAILS);
  const buyerFilledForLeadRef = useRef<string | null>(null);
  const saleErrorRef = useRef<HTMLDivElement | null>(null);

  // Rental/Lease Booking form modal
  const [showRentalModal, setShowRentalModal] = useState(false);
  const [rentalPropId, setRentalPropId] = useState("");
  const [rentalLeadId, setRentalLeadId] = useState("");
  const [rentalType, setRentalType] = useState<"Rent" | "Lease">("Rent");
  const [rentAmount, setRentAmount] = useState("");
  const [depositAmount, setDepositAmount] = useState("");
  const [durationMonths, setDurationMonths] = useState("11");
  const [escalationPct, setEscalationPct] = useState("5");
  const [rentalNotes, setRentalNotes] = useState("");
  const [rentalSiteVisitId, setRentalSiteVisitId] = useState<string | null>(null);
  const [rentalRequirementId, setRentalRequirementId] = useState<string | null>(null);
  const [rentalDesiredDate, setRentalDesiredDate] = useState("");
  const [escalationPreview, setEscalationPreview] = useState<LeaseEscalationPreviewResponse | null>(null);

  // Agreement Sign / Payment Evidence / Payment Summary lookup
  const [activeRequestId, setActiveRequestId] = useState("");
  const [customerSignedName, setCustomerSignedName] = useState("");
  const [signConfirmed, setSignConfirmed] = useState(false);
  const [payAmount, setPayAmount] = useState("");
  const [payMethod, setPayMethod] = useState("Bank Transfer");
  const [payRef, setPayRef] = useState("");
  const [payInstallmentId, setPayInstallmentId] = useState("");
  const [payNotes, setPayNotes] = useState("");
  const [selectedInstallment, setSelectedInstallment] = useState<AgencyInstallmentScheduleRow | null>(null);
  const [paymentConfirmed, setPaymentConfirmed] = useState(false);
  const [rentalConsentConfirmed, setRentalConsentConfirmed] = useState(false);
  const [bookingLookupId, setBookingLookupId] = useState("");
  const [paymentSummary, setPaymentSummary] = useState<AgencyBookingPaymentSummary | null>(null);
  const [paymentSummariesByBookingId, setPaymentSummariesByBookingId] = useState<Record<string, AgencyBookingPaymentSummary>>({});
  const [summaryLoadingIds, setSummaryLoadingIds] = useState<Record<string, boolean>>({});
  const [summaryErrorIds, setSummaryErrorIds] = useState<Record<string, string>>({});
  const [detailReqId, setDetailReqId] = useState<string | null>(null);
  const [activeActionDrawer, setActiveActionDrawer] = useState<{
    type: "sign" | "payment";
    reqId: string;
  } | null>(null);
  const [ledgerSearchQuery, setLedgerSearchQuery] = useState("");
  const [ledgerMenuOpen, setLedgerMenuOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);
  const [successToast, setSuccessToast] = useState<{ id: number; message: string } | null>(null);
  const successToastTimerRef = useRef<number | null>(null);
  const paymentSubmitLockRef = useRef(false);
  // Each load gets a number; only the newest one may write to the screen, so a slow
  // background refresh can never overwrite the reload that follows a save.
  const loadSeqRef = useRef(0);
  const loadInFlightRef = useRef<Promise<void> | null>(null);
  const markSyncedRef = useRef<() => void>(() => {});

  useEffect(() => {
    return () => {
      if (successToastTimerRef.current !== null) {
        window.clearTimeout(successToastTimerRef.current);
      }
    };
  }, []);

  /**
   * `background`: no full-page spinner. `quiet` (the automatic refresh): additionally
   * leaves the error banner alone and throws on failure, so a failed background
   * refresh never replaces what is on screen.
   */
  const runLoad = useCallback(async (options?: { background?: boolean; quiet?: boolean }) => {
    const isQuiet = Boolean(options?.quiet);
    const isBackground = isQuiet || Boolean(options?.background);
    const seq = ++loadSeqRef.current;
    const isLatest = () => seq === loadSeqRef.current;
    if (!isBackground) {
      setLoading(true);
    }
    if (!isQuiet) setError(null);
    let activity = readAgencyActivityStore(agencyId);
    setRecentRequests(activity.bookings);
    setCompletedVisits(activity.visits.filter((v) => isVisitCompletedStatus(v.status)));

    try {
      const [propsRes, connsRes, leadsRes, notifRes, serverSaleRequests] = await Promise.all([
        agencyListSharedProperties(),
        agencyListConnections().catch(() => ({ items: [] })),
        listAgencyLeads().catch(() => ({ items: [] })),
        agencyListNotifications(false).catch(() => ({ items: [] })),
        agencyListSaleBookingRequests().catch(() => null),
      ]);
      if (!isLatest()) return;
      const notifItems = Array.isArray(notifRes?.items) ? notifRes.items : [];

      // Bring in Sale booking requests the server has but this browser never tracked
      // (another device, cleared storage), so they stay visible and actionable here.
      if (serverSaleRequests) {
        const latest = readAgencyActivityStore(agencyId);
        const merged = mergeServerSaleBookingRequests(latest.bookings, serverSaleRequests);
        if (merged.changed) {
          activity = { ...latest, bookings: merged.bookings };
          if (agencyId) writeAgencyActivityStore(agencyId, activity);
          setRecentRequests(merged.bookings);
        } else {
          activity = latest;
        }
      }
      setProperties(propsRes.items || []);
      setConnections(connsRes.items || []);
      setLeads(leadsRes.items || []);
      setNotifications(notifItems);

      // Collect candidate company Booking IDs referenced by tracked requests,
      // property_held / property_booked notifications, or local company decisions.
      const candidateBookingIds = new Set<string>();
      for (const req of activity.bookings) {
        if (req.confirmedBookingId) {
          candidateBookingIds.add(req.confirmedBookingId);
        }
      }
      const allCompanyDecisions = readAllCompanyBookingDecisions();
      for (const req of activity.bookings) {
        const d = allCompanyDecisions[req.id];
        if (d?.bookingId) {
          candidateBookingIds.add(d.bookingId);
        }
      }
      for (const notif of notifItems) {
        const evt = String(notif.event_type || "").toLowerCase();
        const rawBookingId = notif.payload?.booking_id;
        if (
          (evt === "property_held" || evt === "property_booked" || evt.includes("booking")) &&
          typeof rawBookingId === "string" &&
          rawBookingId
        ) {
          candidateBookingIds.add(rawBookingId);
        }
      }

      const summaryMap = new Map<string, AgencyBookingPaymentSummary>();
      const summaryRecord: Record<string, AgencyBookingPaymentSummary> = {};
      if (candidateBookingIds.size > 0) {
        const summaryPairs = await Promise.all(
          Array.from(candidateBookingIds).map(async (id) => {
            const summary = await getAgencyBookingPaymentSummary(id).catch(() => null);
            return [id, summary] as const;
          })
        );
        for (const [id, summary] of summaryPairs) {
          if (summary) {
            summaryMap.set(id, summary);
            summaryRecord[id] = summary;
          }
        }
      }
      if (!isLatest()) return;
      setPaymentSummariesByBookingId(summaryRecord);

      // Re-read current activity right before merging in case user submitted while loading
      const latestActivity = readAgencyActivityStore(agencyId);
      const reconciled = reconcileTrackedBookingsWithBackend(
        latestActivity.bookings,
        notifItems,
        summaryMap
      );
      if (reconciled.changed && agencyId) {
        writeAgencyActivityStore(agencyId, {
          ...latestActivity,
          bookings: reconciled.bookings,
        });
      }
      setRecentRequests(reconciled.bookings);
      if (isQuiet) setError(null);
      // A reload the page did itself counts as a sync: no background refresh right after it.
      else markSyncedRef.current();
    } catch (err: unknown) {
      if (isQuiet) throw err;
      if (isLatest()) setError(formatWorkflowApiError(err, "Failed to load booking workspace."));
    } finally {
      if (!isBackground) {
        setLoading(false);
      }
    }
  }, [agencyId]);

  /** Reload asked for by the page itself (first load, after a save, Retry). Always a new request. */
  const loadData = useCallback(
    (options?: { background?: boolean }): Promise<void> => {
      const run = runLoad(options).finally(() => {
        if (loadInFlightRef.current === run) loadInFlightRef.current = null;
      });
      loadInFlightRef.current = run;
      return run;
    },
    [runLoad]
  );

  /** Automatic refresh: joins a load already in flight instead of starting a second one. */
  const refreshQuietly = useCallback((): Promise<void> => {
    if (loadInFlightRef.current) return loadInFlightRef.current;
    const run = runLoad({ quiet: true }).finally(() => {
      if (loadInFlightRef.current === run) loadInFlightRef.current = null;
    });
    loadInFlightRef.current = run;
    return run;
  }, [runLoad]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Company decisions (approval, token confirmation, payment verification) usually
  // arrive with a notification, so reload as soon as the layout's notification poll
  // sees a new one. Also reload on a timer and when the tab is opened again, because
  // a booking or payment status can change without a notification. One shared path:
  // never two reloads at once, and none while a booking, signing or payment form is
  // open or being submitted — it catches up as soon as the form closes.
  const liveRefreshPaused =
    busy || showSaleModal || showRentalModal || Boolean(activeActionDrawer);
  const live = useLiveRefresh(refreshQuietly, {
    intervalMs: AGENCY_FALLBACK_POLL_MS,
    minGapMs: 5000,
    events: [AGENCY_ACTIVITY_EVENT],
    enabled: !loading && !liveRefreshPaused,
  });
  markSyncedRef.current = live.markSynced;
  const requestLiveRefresh = live.requestRefresh;

  // Another tab of this browser recorded a booking or a company decision.
  useEffect(() => {
    const handleStorageChange = (e: StorageEvent) => {
      if (
        !e.key ||
        e.key.includes("booking_decisions") ||
        e.key.includes("activity")
      ) {
        requestLiveRefresh();
      }
    };
    window.addEventListener("storage", handleStorageChange);
    return () => window.removeEventListener("storage", handleStorageChange);
  }, [requestLiveRefresh]);

  const fetchBookingSummaryById = useCallback(
    async (bookingId: string) => {
      setSummaryLoadingIds((prev) => ({ ...prev, [bookingId]: true }));
      setSummaryErrorIds((prev) => {
        if (!prev[bookingId]) return prev;
        const next = { ...prev };
        delete next[bookingId];
        return next;
      });
      try {
        const summary = await getAgencyBookingPaymentSummary(bookingId);
        const newMap = new Map<string, AgencyBookingPaymentSummary>([[bookingId, summary]]);
        setPaymentSummariesByBookingId((prev) => ({ ...prev, [bookingId]: summary }));
        const latestActivity = readAgencyActivityStore(agencyId);
        const reconciled = reconcileTrackedBookingsWithBackend(
          latestActivity.bookings,
          notifications,
          newMap
        );
        if (reconciled.changed && agencyId) {
          writeAgencyActivityStore(agencyId, {
            ...latestActivity,
            bookings: reconciled.bookings,
          });
          setRecentRequests(reconciled.bookings);
        }
      } catch (err: unknown) {
        setSummaryErrorIds((prev) => ({
          ...prev,
          [bookingId]: formatWorkflowApiError(err, "Unable to load live payment summary."),
        }));
      } finally {
        setSummaryLoadingIds((prev) => {
          const next = { ...prev };
          delete next[bookingId];
          return next;
        });
      }
    },
    [agencyId, notifications]
  );

  // Retrieve live company-confirmed token & remaining balance via payment-summary API on selection/detail inspect.
  useEffect(() => {
    const selectedIds = new Set<string>();
    const activeReq = recentRequests.find((r) => r.id === activeRequestId.trim());
    const detailReq = detailReqId ? recentRequests.find((r) => r.id === detailReqId) : undefined;
    if (activeReq?.confirmedBookingId) selectedIds.add(activeReq.confirmedBookingId);
    if (detailReq?.confirmedBookingId) selectedIds.add(detailReq.confirmedBookingId);

    const missingBookingIds = Array.from(selectedIds).filter(
      (id) => !paymentSummariesByBookingId[id] && !summaryLoadingIds[id] && !summaryErrorIds[id]
    );
    if (missingBookingIds.length === 0) return;

    for (const id of missingBookingIds) {
      void fetchBookingSummaryById(id);
    }
  }, [
    activeRequestId,
    detailReqId,
    fetchBookingSummaryById,
    paymentSummariesByBookingId,
    recentRequests,
    summaryErrorIds,
    summaryLoadingIds,
  ]);

  const propertiesById = useMemo(() => {
    const map = new Map<string, AgencySharedProperty>();
    for (const p of properties) {
      map.set(p.id, p);
      if (p.property_id) map.set(p.property_id, p);
    }
    return map;
  }, [properties]);

  const connectionsById = useMemo(() => {
    const map = new Map<string, CompanyAgencyConnection>();
    for (const c of connections) map.set(c.id, c);
    return map;
  }, [connections]);

  const bookingNotifications = useMemo(() => {
    const enriched = enrichAndDeduplicateNotifications(notifications, propertiesById, connectionsById);
    return enriched.filter((item) => {
      const evt = String(item.notification.event_type || "").toLowerCase();
      return (
        evt.includes("booking") ||
        evt === "property_held" ||
        evt === "property_booked" ||
        evt === "payment_verified" ||
        evt === "payment_rejected"
      );
    });
  }, [notifications, propertiesById, connectionsById]);

  const [statusUpdateFilter, setStatusUpdateFilter] = useState<BookingUpdateCategory>("all");
  const [statusUpdatePage, setStatusUpdatePage] = useState(1);

  const statusUpdateCounts = useMemo(() => {
    const counts: Record<BookingUpdateCategory, number> = {
      all: bookingNotifications.length,
      held: 0,
      booked: 0,
      payment: 0,
      rejected: 0,
      other: 0,
    };
    for (const item of bookingNotifications) {
      counts[bookingUpdateCategory(item.notification.event_type)] += 1;
    }
    return counts;
  }, [bookingNotifications]);

  const filteredBookingNotifications = useMemo(
    () =>
      statusUpdateFilter === "all"
        ? bookingNotifications
        : bookingNotifications.filter(
            (item) => bookingUpdateCategory(item.notification.event_type) === statusUpdateFilter
          ),
    [bookingNotifications, statusUpdateFilter]
  );

  const pagedBookingNotifications = useMemo(
    () =>
      filteredBookingNotifications.slice(
        (statusUpdatePage - 1) * STATUS_UPDATES_PAGE_SIZE,
        statusUpdatePage * STATUS_UPDATES_PAGE_SIZE
      ),
    [filteredBookingNotifications, statusUpdatePage]
  );

  const approvedTokenNotifications = useMemo(
    () =>
      extractApprovedTokenNotifications({
        requests: recentRequests,
        notifications,
        summariesByBookingId: paymentSummariesByBookingId,
        propertiesById,
      }),
    [recentRequests, notifications, paymentSummariesByBookingId, propertiesById]
  );

  const openPrefilledModal = useCallback(
    (prefill: AgencyBookingPrefillState, targetKind: "Sale" | "Rent" | "Lease") => {
      setModalError(null);
      setError(null);
      const matchedProp = properties.find(
        (p) => p.id === prefill.propertyId || p.property_id === prefill.propertyId
      );
      const propOptionId = matchedProp?.id || prefill.propertyId;
      const visitNote = prefill.siteVisitId
        ? `Related Completed Site Visit: #${prefill.siteVisitId.slice(0, 8).toUpperCase()}`
        : prefill.offerId
          ? `Agreed Offer Price Negotiation (#${prefill.offerId.slice(0, 8).toUpperCase()})`
          : "Negotiated Offer Price Agreement";

      if (targetKind === "Sale") {
        const basePrice = prefill.suggestedPrice ? String(prefill.suggestedPrice) : "";
        setSalePropId(propOptionId);
        setSaleLeadId(prefill.leadId || "");
        setSalePrice(basePrice);
        setBookingAmount("");
        setSaleNotes(visitNote);
        setSaleSiteVisitId(prefill.siteVisitId || null);
        setSaleRequirementId(prefill.requirementId || null);
        setShowRentalModal(false);
        setShowSaleModal(true);
      } else {
        setRentalType(targetKind);
        setRentalPropId(propOptionId);
        setRentalLeadId(prefill.leadId || "");
        setRentAmount(prefill.suggestedPrice ? String(prefill.suggestedPrice) : "");
        setDepositAmount(
          prefill.securityDeposit
            ? String(prefill.securityDeposit)
            : prefill.suggestedPrice
              ? String(Number(prefill.suggestedPrice) * 2)
              : ""
        );
        setRentalNotes(visitNote);
        setRentalSiteVisitId(prefill.siteVisitId || null);
        setRentalRequirementId(prefill.requirementId || null);
        setShowSaleModal(false);
        setShowRentalModal(true);
      }
    },
    [properties]
  );

  // Automatically prefill & open the booking flow when arriving from a Completed site visit
  useEffect(() => {
    if (!loading && incomingPrefill && !prefillApplied) {
      setPrefillBanner(incomingPrefill);
      const targetKind =
        incomingPrefill.preferredBookingType ||
        (incomingPrefill.listingType === "Lease"
          ? "Lease"
          : incomingPrefill.listingType === "Rent"
            ? "Rent"
            : "Sale");
      openPrefilledModal(incomingPrefill, targetKind);
      setPrefillApplied(true);
    }
  }, [loading, incomingPrefill, prefillApplied, openPrefilledModal]);

  // Handle navigation focus from Agency Dashboard token notification cards
  useEffect(() => {
    const focusReqId = locationState?.focusRequestId;
    const focusBookId = locationState?.focusBookingId;
    if (loading || focusApplied || (!focusReqId && !focusBookId)) return;

    const matchedReq = recentRequests.find(
      (r) =>
        (focusReqId && r.id === focusReqId) ||
        (focusBookId && r.confirmedBookingId === focusBookId)
    );
    if (matchedReq) {
      setActiveRequestId(matchedReq.id);
      if (matchedReq.confirmedBookingId) {
        setBookingLookupId(matchedReq.confirmedBookingId);
      }
      const matchedSummary = matchedReq.confirmedBookingId
        ? paymentSummariesByBookingId[matchedReq.confirmedBookingId]
        : undefined;
      const tokenState = resolveSaleTokenDisplayState(matchedReq, matchedSummary);
      const progress = resolveSalePaymentProgressSummary(matchedReq, matchedSummary);
      const isTokenSettled =
        progress.tokenStatusLabel === "Token Paid" ||
        progress.overallPaymentStatusLabel === "Fully Paid";
      if (!isTokenSettled && tokenState.isConfirmed && tokenState.confirmedAmount) {
        setPayAmount(tokenState.confirmedAmount);
      } else {
        setPayAmount("");
      }
      window.setTimeout(() => {
        document.getElementById("agency-upload-payment-card")?.scrollIntoView({ behavior: "smooth" });
      }, 150);
    } else if (focusBookId) {
      setBookingLookupId(focusBookId);
      void fetchBookingSummaryById(focusBookId);
    }
    setFocusApplied(true);
  }, [
    loading,
    focusApplied,
    locationState?.focusRequestId,
    locationState?.focusBookingId,
    recentRequests,
    paymentSummariesByBookingId,
    fetchBookingSummaryById,
  ]);

  const showToast = (msg: string) => {
    setNotice(msg);
    window.setTimeout(() => setNotice(null), 5500);
  };

  const showTokenSuccessToast = (msg: string) => {
    if (successToastTimerRef.current !== null) {
      window.clearTimeout(successToastTimerRef.current);
    }
    const toastId = Date.now();
    setSuccessToast({ id: toastId, message: msg });
    successToastTimerRef.current = window.setTimeout(() => {
      setSuccessToast((current) => (current?.id === toastId ? null : current));
      successToastTimerRef.current = null;
    }, 3000);
  };

  const resolveConnId = (propId: string): string | null => {
    const prop = propertiesById.get(propId);
    if (prop?.connection_id) return prop.connection_id;
    if (prop) {
      const conn = connections.find(
        (c) =>
          c.company_tenant_id === (prop.company_tenant_id || prop.source_company_tenant_id) &&
          c.status === "Active"
      );
      if (conn?.id) return conn.id;
    }
    if (prefillBanner && (prefillBanner.propertyId === propId || propertiesById.get(propId)?.property_id === prefillBanner.propertyId)) {
      return prefillBanner.connectionId || null;
    }
    return null;
  };

  // Pre-fill the buyer's details once per chosen lead; the agent can correct them before sending.
  useEffect(() => {
    if (!showSaleModal || !saleLeadId) {
      buyerFilledForLeadRef.current = null;
      setSaleBuyer(EMPTY_BUYER_DETAILS);
      return;
    }
    if (buyerFilledForLeadRef.current === saleLeadId) return;
    const lead = leads.find((l) => l.id === saleLeadId);
    if (!lead) return;
    buyerFilledForLeadRef.current = saleLeadId;
    setSaleBuyer(buyerDetailsFromLead(lead));
  }, [showSaleModal, saleLeadId, leads]);

  const saleBuyerError = useMemo(
    () => (saleLeadId ? validateBuyerDetails(saleBuyer, { emails: [agencyMe?.email] }) : null),
    [saleLeadId, saleBuyer, agencyMe?.email]
  );

  // The form body scrolls but Submit is pinned below it: bring a new error into view so a
  // rejected submit is never silent.
  useEffect(() => {
    if (modalError && saleErrorRef.current) {
      saleErrorRef.current.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  }, [modalError]);

  const findExistingBookingForTransaction = useCallback(
    (propertyId: string, leadId?: string | null, siteVisitId?: string | null) =>
      recentRequests.find(
        (r) =>
          String(r.status || "").toLowerCase() !== "rejected" &&
          ((siteVisitId && r.relatedSiteVisitId === siteVisitId) ||
            (r.propertyId === propertyId && (!leadId || r.leadId === leadId)))
      ) || null,
    [recentRequests]
  );

  const handleCreateSaleBooking = async (e: FormEvent) => {
    e.preventDefault();
    setModalError(null);
    const prop = propertiesById.get(salePropId);
    const resolvedPropId = prop?.property_id || prop?.id || salePropId;
    const connId = resolveConnId(salePropId);

    if (!connId || !resolvedPropId || !saleLeadId || !salePrice || !bookingAmount) {
      setModalError(
        "Select an authorized shared property, client lead, proposed price, and provisional booking token amount."
      );
      return;
    }
    const numericProposedPrice = Number(salePrice);
    const numericProvisionalToken = Number(bookingAmount);
    if (!Number.isFinite(numericProposedPrice) || numericProposedPrice <= 0) {
      setModalError("Proposed price must be greater than zero.");
      return;
    }
    if (!Number.isFinite(numericProvisionalToken) || numericProvisionalToken <= 0) {
      setModalError("Provisional booking token amount must be greater than zero per existing backend submission rules.");
      return;
    }
    if (numericProvisionalToken > numericProposedPrice) {
      setModalError("Provisional booking token amount cannot exceed the proposed price.");
      return;
    }
    const existingDup = findExistingBookingForTransaction(resolvedPropId, saleLeadId, saleSiteVisitId);
    if (existingDup) {
      setModalError(
        `A ${existingDup.kind} booking request (#${existingDup.id.slice(0, 8).toUpperCase()}) already exists for this client and property (Status: ${mapSupportedBookingStatusLabel(existingDup.status)}).`
      );
      return;
    }
    const buyerError = validateBuyerDetails(saleBuyer, { emails: [agencyMe?.email] });
    if (buyerError) {
      setModalError(buyerError);
      return;
    }
    if (!saleConsentConfirmed) {
      setModalError("Confirm customer consent before sharing details for booking.");
      return;
    }

    setBusy(true);
    setError(null);
    try {
      const res = await agencySubmitSaleBookingRequest({
        connection_id: connId,
        property_id: resolvedPropId,
        agency_lead_id: saleLeadId,
        agency_requirement_id: saleRequirementId || undefined,
        proposed_price: Number(salePrice),
        booking_amount: Number(bookingAmount),
        payment_preference: paymentPref,
        customer_consent_confirmed: saleConsentConfirmed,
        agency_notes: saleNotes.trim() || undefined,
        ...buyerDetailsPayload(saleBuyer),
      });
      const lead = leads.find((l) => l.id === saleLeadId);
      const propName = prop?.name || prefillBanner?.propertyName || "Sale Property";
      const propLocation = formatPropertyLocation(prop) || prefillBanner?.propertyLocation || "";
      const nowIso = new Date().toISOString();

      const updated = upsertTrackedBookingRequest(agencyId, {
        id: res.id,
        kind: "Sale",
        propertyId: res.property_id || resolvedPropId,
        propertyName: propName,
        propertyLocation: propLocation,
        connectionId: connId,
        leadId: saleLeadId,
        leadName: res.customer_name || saleBuyer.name.trim() || lead?.full_name || prefillBanner?.leadName || "Client",
        requirementId: saleRequirementId,
        relatedSiteVisitId: saleSiteVisitId,
        amount: String(salePrice),
        provisionalBookingAmount: String(bookingAmount),
        bookingTokenAmount: undefined,
        isTokenCompanyConfirmed: false,
        paymentPreference: paymentPref,
        status: res.status || "Requested",
        agreementStatus: "Pending Signature",
        paymentStatus: "Pending Company Approval",
        submittedAt: nowIso,
        updatedAt: nowIso,
      });
      setRecentRequests(updated);
      setActiveRequestId(res.id);
      setShowSaleModal(false);
      showToast(
        `Sale booking request #${res.id.slice(0, 8).toUpperCase()} submitted for ${propName} (${res.status}). Final booking token amount will be confirmed by the company during approval.`
      );
      void loadData();
    } catch (err: unknown) {
      setModalError(formatWorkflowApiError(err, "Failed to submit sale booking request."));
    } finally {
      setBusy(false);
    }
  };

  const handlePreviewEscalation = async () => {
    if (!rentAmount || !durationMonths) return;
    try {
      const res = await previewLeaseEscalation({
        base_rent: Number(rentAmount),
        duration_months: Number(durationMonths),
        escalation_frequency_months: 12,
        escalation_percent: Number(escalationPct || 0),
      });
      setEscalationPreview(res);
    } catch (err: unknown) {
      setModalError(formatWorkflowApiError(err, "Could not preview lease escalation."));
    }
  };

  const handleCreateRentalBooking = async (e: FormEvent) => {
    e.preventDefault();
    setModalError(null);
    const prop = propertiesById.get(rentalPropId);
    const resolvedPropId = prop?.property_id || prop?.id || rentalPropId;
    const connId = resolveConnId(rentalPropId);

    if (!connId || !resolvedPropId || !rentalLeadId || !rentAmount || !depositAmount) {
      setModalError("Select an authorized rental property, client lead, monthly rent, and deposit.");
      return;
    }
    if (!rentalConsentConfirmed) {
      setModalError("Please confirm submitting this rental/lease booking request.");
      return;
    }
    const existingDup = findExistingBookingForTransaction(resolvedPropId, rentalLeadId, rentalSiteVisitId);
    if (existingDup) {
      setModalError(
        `A ${existingDup.kind} booking request (#${existingDup.id.slice(0, 8).toUpperCase()}) already exists for this client and property (Status: ${mapSupportedBookingStatusLabel(existingDup.status)}).`
      );
      return;
    }

    setBusy(true);
    setError(null);
    try {
      const res = await agencySubmitRentalBookingRequest({
        connection_id: connId,
        property_id: resolvedPropId,
        agency_lead_id: rentalLeadId,
        booking_type: rentalType,
        proposed_rent_amount: Number(rentAmount),
        proposed_deposit_amount: Number(depositAmount),
        duration_months: Number(durationMonths) || 11,
        escalation_frequency_months: rentalType === "Lease" ? 12 : undefined,
        escalation_percent: rentalType === "Lease" ? Number(escalationPct || 0) : undefined,
        desired_start_date: rentalDesiredDate || undefined,
        notes: rentalNotes.trim() || undefined,
      });
      const lead = leads.find((l) => l.id === rentalLeadId);
      const propName = prop?.name || prefillBanner?.propertyName || "Rental Property";
      const propLocation = formatPropertyLocation(prop) || prefillBanner?.propertyLocation || "";
      const nowIso = new Date().toISOString();

      const updated = upsertTrackedBookingRequest(agencyId, {
        id: res.id,
        kind: rentalType,
        propertyId: resolvedPropId,
        propertyName: propName,
        propertyLocation: propLocation,
        connectionId: connId,
        leadId: rentalLeadId,
        leadName: lead?.full_name || prefillBanner?.leadName || "Client",
        requirementId: rentalRequirementId,
        relatedSiteVisitId: rentalSiteVisitId,
        amount: String(rentAmount),
        bookingTokenAmount: String(depositAmount),
        status: res.status || "Requested",
        holdExpiresAt: res.hold_expires_at || undefined,
        agreementStatus: "Agreement Pending",
        paymentStatus: "Pending Approval",
        submittedAt: nowIso,
        updatedAt: nowIso,
      });
      setRecentRequests(updated);
      setShowRentalModal(false);
      setRentalConsentConfirmed(false);
      showToast(
        `${rentalType} booking request #${res.id.slice(0, 8).toUpperCase()} submitted for ${propName} (${res.status}).`
      );
      void loadData();
    } catch (err: unknown) {
      setModalError(formatWorkflowApiError(err, "Failed to submit rental/lease booking request."));
    } finally {
      setBusy(false);
    }
  };

  const handleSignSaleAgreement = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeRequestId.trim() || !customerSignedName.trim()) {
      setError("Enter both the Sale Booking Request ID and customer legal signatory name.");
      return;
    }
    if (!signConfirmed) {
      setError("Please confirm you reviewed the agreement terms and obtained buyer authorization before signing.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const reqId = activeRequestId.trim();
      const res = await agencySignSaleAgreement(reqId, customerSignedName.trim());
      const existing = recentRequests.find((r) => r.id === reqId);
      const signedAtNow = new Date().toISOString();
      if (existing) {
        const next = upsertTrackedBookingRequest(agencyId, {
          ...existing,
          agreementStatus: res.agreement_status || "Signed",
          customerSignedName: res.customer_signed_name || customerSignedName.trim(),
          customerSignedAt: signedAtNow,
          paymentStatus:
            existing.paymentStatus === "Pending Agreement"
              ? "Token Payment Pending"
              : existing.paymentStatus,
          updatedAt: signedAtNow,
        });
        setRecentRequests(next);
      }
      showToast(`Sale agreement signed (${res.agreement_status}). Proceed to upload token payment evidence.`);
      setCustomerSignedName("");
      setSignConfirmed(false);
      setActiveActionDrawer(null);
      void loadData({ background: true });
    } catch (err: unknown) {
      const rawDetail = (err as any)?.response?.data?.detail;
      if (typeof rawDetail === "string" && /agreement must be prepared/i.test(rawDetail)) {
        setModalError(
          "Agreement must be prepared by the listing company before signing. Please request company staff to approve the booking with agreement terms."
        );
      } else {
        setModalError(formatWorkflowApiError(err, "Failed to sign sale agreement."));
      }
    } finally {
      setBusy(false);
    }
  };

  const openSignDrawer = (req: TrackedAgencyBookingRequest) => {
    setError(null);
    setModalError(null);
    setActiveRequestId(req.id);
    setCustomerSignedName(req.customerSignedName || req.leadName || "");
    setSignConfirmed(false);
    if (req.confirmedBookingId) setBookingLookupId(req.confirmedBookingId);
    setDetailReqId(null);
    setActiveActionDrawer({ type: "sign", reqId: req.id });
  };

  const openPaymentDrawer = (
    req: TrackedAgencyBookingRequest,
    options?: { amountOverride?: string; installmentRow?: AgencyInstallmentScheduleRow | null }
  ) => {
    setError(null);
    setModalError(null);
    handleChangeActiveRequestId(req.id);
    if (req.confirmedBookingId) setBookingLookupId(req.confirmedBookingId);
    const summary = req.confirmedBookingId ? paymentSummariesByBookingId[req.confirmedBookingId] : undefined;
    const tokenState = resolveSaleTokenDisplayState(req, summary);
    const progress = resolveSalePaymentProgressSummary(req, summary);
    const isTokenSettled = Boolean(
      tokenState.isConfirmed && tokenState.confirmedAmount && progress.totalPaid >= Number(tokenState.confirmedAmount)
    );
    if (options?.installmentRow) {
      setSelectedInstallment(options.installmentRow);
      setPayInstallmentId(options.installmentRow.id);
      setPayAmount(String(options.installmentRow.payableAmount));
    } else {
      setSelectedInstallment(null);
      setPayInstallmentId("");
      setPayAmount(
        options?.amountOverride !== undefined
          ? options.amountOverride
          : isTokenSettled
            ? ""
            : tokenState.confirmedAmount || ""
      );
    }
    setPayRef("");
    setPayNotes("");
    setPaymentConfirmed(false);
    setDetailReqId(null);
    setActiveActionDrawer({ type: "payment", reqId: req.id });
  };

  const handleClearSelectedInstallment = () => {
    setSelectedInstallment(null);
    setPayInstallmentId("");
    setPayAmount("");
    setPayNotes("");
  };

  const handleSelectInstallmentForPayment = (
    row: AgencyInstallmentScheduleRow,
    targetReqId?: string,
    targetBookingId?: string | null
  ) => {
    setError(null);
    if (!row.isSelectable) {
      setError(
        row.status === "Paid"
          ? `${row.label} is already fully paid and cannot be paid again.`
          : row.status === "Cancelled"
            ? `${row.label} is cancelled.`
            : `${row.label} already has submitted payment evidence awaiting verification.`
      );
      return;
    }
    if (targetReqId) {
      setActiveRequestId(targetReqId);
    }
    if (targetBookingId) {
      setBookingLookupId(targetBookingId);
    }
    setSelectedInstallment(row);
    setPayInstallmentId(row.id);
    setPayAmount(String(row.payableAmount));
    setPayRef("");
    setPaymentConfirmed(false);
    setModalError(null);
    setDetailReqId(null);
    const drawerReqId = targetReqId || activeRequestId.trim();
    if (drawerReqId) {
      setActiveActionDrawer({ type: "payment", reqId: drawerReqId });
    }
  };

  const handleChangeActiveRequestId = (nextReqId: string) => {
    if (nextReqId.trim() !== activeRequestId.trim() && selectedInstallment) {
      setSelectedInstallment(null);
      setPayInstallmentId("");
      setPayAmount("");
      setPayNotes("");
    }
    setActiveRequestId(nextReqId);
  };

  const handleUploadPaymentEvidence = async (e: FormEvent) => {
    e.preventDefault();
    if (paymentSubmitLockRef.current) return;
    const reqId = activeRequestId.trim();
    if (!reqId) {
      setError("Select or enter a Sale Booking Request ID first.");
      return;
    }
    const existing = recentRequests.find((r) => r.id === reqId);
    const activeSummary = existing?.confirmedBookingId
      ? paymentSummariesByBookingId[existing.confirmedBookingId]
      : undefined;
    const validation = validateTokenPaymentSubmission({
      request: existing,
      amount: payAmount,
      reference: payRef,
      existingTransactions: activeSummary?.payments,
    });
    if (!validation.ok) {
      setError(validation.error);
      return;
    }
    if (selectedInstallment) {
      const instCheck = validateSelectedInstallmentPayment({
        selectedInstallment,
        amount: validation.numericAmount,
        installmentId: payInstallmentId,
      });
      if (!instCheck.ok) {
        setError(instCheck.error);
        return;
      }
    }
    const trimmedInstallmentId = payInstallmentId.trim();
    if (
      trimmedInstallmentId &&
      !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(trimmedInstallmentId)
    ) {
      setError("Optional Installment ID must be a valid UUID, or leave blank for a general remaining-balance payment.");
      return;
    }
    if (existing?.kind === "Sale") {
      const currentProgress = resolveSalePaymentProgressSummary(existing, activeSummary);
      if (currentProgress.hasAuthoritativeSummary) {
        if (currentProgress.remainingBalance <= 0) {
          setError("This booking already has ₹0 remaining balance.");
          return;
        }
        if (validation.numericAmount > currentProgress.remainingBalance) {
          setError(
            `Payment amount (${formatInrCurrency(validation.numericAmount)}) cannot exceed the remaining property balance (${formatInrCurrency(currentProgress.remainingBalance)}).`
          );
          return;
        }
      }
    }
    if (!paymentConfirmed) {
      setError("Please confirm the payment transfer amount and UTR/reference before submitting payment proof.");
      return;
    }
    paymentSubmitLockRef.current = true;
    setBusy(true);
    setError(null);
    setModalError(null);
    try {
      const res = await agencySubmitPaymentEvidence(reqId, {
        amount: validation.numericAmount,
        payment_method: payMethod,
        transaction_reference: validation.trimmedReference,
        installment_id: trimmedInstallmentId || undefined,
        notes: payNotes.trim() || undefined,
      });
      if (existing) {
        const currentVerified = Number(
          activeSummary?.net_verified_paid ?? existing.netVerifiedPaid ?? 0
        );
        const currentPending = Number(
          activeSummary?.under_verification_amount ?? existing.underVerificationAmount ?? 0
        );
        const next = upsertTrackedBookingRequest(agencyId, {
          ...existing,
          underVerificationAmount: String(currentPending + validation.numericAmount),
          paymentStatus:
            currentVerified > 0
              ? existing.paymentStatus
              : res.status || "Under Verification",
          updatedAt: new Date().toISOString(),
        });
        setRecentRequests(next);
      }
      if (res) {
        showTokenSuccessToast("Token amount paid successfully!");
      }
      setPayAmount("");
      setPayRef("");
      setPayInstallmentId("");
      setPayNotes("");
      setSelectedInstallment(null);
      setPaymentConfirmed(false);
      if (existing?.confirmedBookingId) {
        const updatedSummary = await getAgencyBookingPaymentSummary(existing.confirmedBookingId).catch(() => null);
        if (updatedSummary) {
          setPaymentSummariesByBookingId((prev) => ({
            ...prev,
            [existing.confirmedBookingId!]: updatedSummary,
          }));
          if (paymentSummary?.booking_id === existing.confirmedBookingId) {
            setPaymentSummary(updatedSummary);
          }
        }
        void fetchBookingSummaryById(existing.confirmedBookingId);
      }
      void loadData({ background: true });
    } catch (err: unknown) {
      const msg = formatWorkflowApiError(err, "Failed to submit payment evidence.");
      setModalError(msg);
      setError(msg);
    } finally {
      paymentSubmitLockRef.current = false;
      setBusy(false);
    }
  };

  const runLedgerLookupById = async (rawTargetId: string) => {
    const cleanId = rawTargetId.trim();
    if (!cleanId) return;
    setBookingLookupId(cleanId);
    setBusy(true);
    setError(null);
    try {
      const data = await getAgencyBookingPaymentSummary(cleanId);
      setPaymentSummary(data);
      setPaymentSummariesByBookingId((prev) => ({
        ...prev,
        [data.booking_id]: data,
      }));
      const matched = recentRequests.find(
        (r) => r.id === data.booking_id || r.confirmedBookingId === data.booking_id
      );
      if (matched) {
        const isFullPaid = Number(data.outstanding_balance) <= 0 && Number(data.net_verified_paid) > 0;
        const bStatus = String(data.booking_status || "").trim().toLowerCase();
        const next = upsertTrackedBookingRequest(agencyId, {
          ...matched,
          confirmedBookingId: data.booking_id,
          agreedPrice: data.agreed_price,
          provisionalBookingAmount:
            matched.provisionalBookingAmount ||
            (!matched.isTokenCompanyConfirmed ? matched.bookingTokenAmount : undefined),
          bookingTokenAmount: data.booking_amount,
          netVerifiedPaid: data.net_verified_paid,
          underVerificationAmount: data.under_verification_amount,
          outstandingBalance: data.outstanding_balance,
          isTokenCompanyConfirmed: true,
          transactions: data.payments,
          status: isFullPaid || bStatus === "completed" ? "Completed" : data.booking_status || matched.status,
          paymentStatus:
            isFullPaid
              ? "Fully Paid"
              : Number(data.net_verified_paid) > Number(data.booking_amount) && Number(data.booking_amount) > 0
                ? "Partial Payment"
                : Number(data.net_verified_paid) >= Number(data.booking_amount) && Number(data.net_verified_paid) > 0
                  ? "Token Paid"
                  : Number(data.under_verification_amount) > 0
                    ? "Under Verification"
                    : matched.paymentStatus,
          updatedAt: new Date().toISOString(),
        });
        setRecentRequests(next);
      }
    } catch (err: unknown) {
      setPaymentSummary(null);
      setError(formatWorkflowApiError(err, "Booking payment summary not found."));
    } finally {
      setBusy(false);
    }
  };

  const handleLookupBookingPayments = async (e: FormEvent) => {
    e.preventDefault();
    const targetId = bookingLookupId.trim() || ledgerSearchQuery.trim();
    if (!targetId) return;
    await runLedgerLookupById(targetId);
  };

  const existingDuplicateBooking = useMemo(() => {
    if (!prefillBanner) return null;
    return recentRequests.find(
      (r) =>
        r.propertyId === prefillBanner.propertyId &&
        (!prefillBanner.leadId || r.leadId === prefillBanner.leadId) &&
        String(r.status).toLowerCase() !== "rejected"
    );
  }, [prefillBanner, recentRequests]);

  return (
    <div className="ag-page agb-page">
      {successToast && (
        <div
          key={successToast.id}
          className="agency-toast-top-right"
          role="status"
          aria-live="polite"
        >
          <CheckCircleIcon size={18} className="agency-toast-icon" />
          <span>{successToast.message}</span>
        </div>
      )}
      <PageHeader
        title={<>Bookings, Agreements &amp; Payments</>}
        subtitle="Convert completed site visits into Sale or Rent/Lease booking requests, sign agreements, and upload payment proof."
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
            <button
              type="button"
              className="agency-btn-secondary"
              onClick={() => setShowCompletedVisitsPanel((prev) => !prev)}
            >
              {showCompletedVisitsPanel
                ? "Hide Completed Site Visits"
                : `View Completed Site Visits (${completedVisits.length})`}
            </button>
            <button
              type="button"
              className="agency-btn-action"
              onClick={() => {
                setModalError(null);
                setSaleSiteVisitId(null);
                setSaleRequirementId(null);
                setBookingAmount("");
                setShowSaleModal(true);
              }}
            >
              + New Sale Booking Request
            </button>
            <button
              type="button"
              className="agency-btn-secondary"
              onClick={() => {
                setModalError(null);
                setRentalSiteVisitId(null);
                setRentalRequirementId(null);
                setShowRentalModal(true);
              }}
            >
              + New Rent / Lease Request
            </button>
          </>
        }
      />

      {/* Completed Site Visit Context Banner */}
      {prefillBanner && (
        <div className="agency-booking-prefill-banner">
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <div className="ag-row-wrap ag-row-center">
              {prefillBanner.siteVisitId ? (
                <span className="agency-badge active">
                  Completed Site Visit #{prefillBanner.siteVisitId.slice(0, 8).toUpperCase()}
                </span>
              ) : prefillBanner.offerId ? (
                <span className="agency-badge active">
                  Negotiated Offer #{prefillBanner.offerId.slice(0, 8).toUpperCase()}
                </span>
              ) : (
                <span className="agency-badge active">Agreed Negotiation Price</span>
              )}
              <strong style={{ color: "var(--ag-text)", fontSize: "0.95rem" }}>
                {prefillBanner.propertyName}
              </strong>
            </div>
            <div style={{ fontSize: "0.8125rem", color: "var(--ag-text-soft)", display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
              <ShortId id={prefillBanner.propertyId} prefix="Property:" titlePrefix="Property UUID" />
              {prefillBanner.companyName && <span>· Company: {prefillBanner.companyName}</span>}
              {prefillBanner.propertyLocation && <span>· {prefillBanner.propertyLocation}</span>}
              {prefillBanner.leadName && <span>· Client: {prefillBanner.leadName}</span>}
              {prefillBanner.leadPhone && <span>({prefillBanner.leadPhone})</span>}
              {prefillBanner.leadEmail && <span>· {prefillBanner.leadEmail}</span>}
            </div>
            {existingDuplicateBooking && (
              <div style={{ fontSize: "0.8rem", color: "var(--ag-warning)" }}>
                Note: A {existingDuplicateBooking.kind} booking request (#{existingDuplicateBooking.id.slice(0, 8).toUpperCase()}) already exists for this client and property ({existingDuplicateBooking.status}).
              </div>
            )}
          </div>
          <div className="ag-row-wrap">
            <button
              type="button"
              className="agency-btn-action"
              onClick={() => openPrefilledModal(prefillBanner, "Sale")}
            >
              Sale Booking Request
            </button>
            <button
              type="button"
              className="agency-btn-secondary"
              onClick={() =>
                openPrefilledModal(
                  prefillBanner,
                  prefillBanner.listingType === "Lease" ? "Lease" : "Rent"
                )
              }
            >
              Rent / Lease Booking Request
            </button>
            <button
              type="button"
              className="agency-btn-secondary"
              onClick={() => setPrefillBanner(null)}
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {notice && (
        <div
          className="agency-login-alert"
          style={{
            background: "color-mix(in srgb, var(--ag-success-solid) 15%, transparent)",
            borderColor: "color-mix(in srgb, var(--ag-success-solid) 40%, transparent)",
            color: "var(--ag-success)",
          }}
        >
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

      {loading ? (
        <div className="agency-card">
          <p className="ag-tone-muted">Loading booking workspace...</p>
        </div>
      ) : (
        <>
          {approvedTokenNotifications.some((n) => Boolean(n.bannerMessage)) && (
            <div className="agency-card" style={{ borderColor: "color-mix(in srgb, var(--ag-accent) 35%, transparent)" }}>
              <div className="agency-card-head" style={{ marginBottom: 10 }}>
                <div>
                  <h2 className="agency-card-title ag-tone-accent">
                    <CheckCircleIcon size={18} /> Company-Assigned Booking Token Notifications
                  </h2>
                  <p className="agency-card-desc">
                    Approved Sale bookings with confirmed token amounts assigned by the company.
                  </p>
                </div>
              </div>
              <div className="ag-stack">
                {approvedTokenNotifications
                  .filter((n) => Boolean(n.bannerMessage))
                  .map((item) => {
                    const matchedReq = item.requestId
                      ? recentRequests.find((r) => r.id === item.requestId)
                      : undefined;
                    const needsSignatureFirst = Boolean(
                      matchedReq && matchedReq.status === "Approved" && matchedReq.agreementStatus !== "Signed"
                    );
                    return (
                      <div
                        key={item.key}
                        style={{
                          padding: "12px 14px",
                          borderRadius: 8,
                          background: "color-mix(in srgb, var(--ag-accent) 9%, transparent)",
                          border: "1px solid color-mix(in srgb, var(--ag-accent) 28%, transparent)",
                          display: "flex",
                          flexDirection: "column",
                          gap: 8,
                        }}
                      >
                        <div style={{ fontSize: "0.86rem", fontWeight: 600, color: "var(--ag-text)" }}>
                          {item.bannerMessage}
                        </div>
                        <div style={{ display: "flex", gap: 14, flexWrap: "wrap", fontSize: "0.78rem", color: "var(--ag-text-soft)", alignItems: "center" }}>
                          <span className="ag-inline">
                            <strong>{item.requestId ? "Request:" : "Booking:"}</strong>
                            <ShortId
                              id={item.requestId || item.bookingId}
                              titlePrefix={item.requestId ? "Booking Request UUID" : "Booking UUID"}
                            />
                          </span>
                          <span><strong>Property:</strong> {item.propertyName}</span>
                          {item.confirmedPrice !== null && (
                            <span><strong>Confirmed Price:</strong> {formatInrCurrency(item.confirmedPrice)}</span>
                          )}
                          <span>
                            <strong>Assigned Token:</strong>{" "}
                            <strong className="ag-tone-accent">{formatInrCurrency(item.confirmedTokenAmount)}</strong>
                          </span>
                          <span><strong>Status:</strong> {item.approvalStatusLabel} · {item.paymentStatusLabel}</span>
                        </div>
                        {item.paymentInstructions && (
                          <div style={{ fontSize: "0.76rem", color: "var(--ag-text-soft)" }}>
                            <strong>Payment Instructions:</strong> {item.paymentInstructions}
                          </div>
                        )}
                        <div className="ag-row-wrap">
                          {item.requestId && (
                            <button
                              type="button"
                              className="agency-btn-action"
                              style={{ padding: "5px 12px", fontSize: "0.76rem" }}
                              onClick={() => {
                                if (matchedReq) {
                                  if (needsSignatureFirst) {
                                    openSignDrawer(matchedReq);
                                  } else {
                                    openPaymentDrawer(matchedReq, {
                                      amountOverride: item.confirmedTokenAmount || undefined,
                                    });
                                  }
                                } else {
                                  handleChangeActiveRequestId(item.requestId!);
                                  if (item.bookingId) setBookingLookupId(item.bookingId);
                                  setActiveActionDrawer({
                                    type: needsSignatureFirst ? "sign" : "payment",
                                    reqId: item.requestId!,
                                  });
                                }
                              }}
                            >
                              {needsSignatureFirst ? "Step 1: Sign Agreement" : "Proceed to Token Payment"}
                            </button>
                          )}
                          {item.requestId && (
                            <button
                              type="button"
                              className="agency-btn-secondary"
                              style={{ padding: "5px 10px", fontSize: "0.76rem" }}
                              onClick={() => setDetailReqId(item.requestId!)}
                            >
                              View Booking Details
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
              </div>
            </div>
          )}

          {/* Tracked Booking Requests Table */}
          <div className="agency-card agb-section">
            <div className="agency-card-head agb-section-head">
              <div>
                <h2 className="agency-card-title agb-section-title">
                  Booking Requests
                  <span className="agb-count" aria-label={`${recentRequests.length} booking requests`}>
                    {recentRequests.length}
                  </span>
                </h2>
                <p className="agency-card-desc">
                  Sale, Rent and Lease requests with their property, customer, site visit, agreement and payment status.
                </p>
              </div>
              <div className="agb-section-actions">
                <button
                  type="button"
                  className="agency-btn-secondary agency-btn-sm"
                  onClick={() => setShowCompletedVisitsPanel((prev) => !prev)}
                  aria-expanded={showCompletedVisitsPanel}
                >
                  {showCompletedVisitsPanel
                    ? "Hide Completed Site Visits"
                    : `View Completed Site Visits (${completedVisits.length})`}
                </button>
                <Link to="/agency/site-visits" className="agency-btn-secondary agency-btn-sm">
                  All Site Visits
                </Link>
              </div>
            </div>

            {showCompletedVisitsPanel && (
              <div
                style={{
                  marginBottom: 18,
                  padding: 16,
                  borderRadius: 10,
                  background: "var(--ag-surface-2)",
                  border: "1px solid color-mix(in srgb, var(--ag-accent) 30%, transparent)",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12, gap: 10, flexWrap: "wrap" }}>
                  <div>
                    <strong style={{ color: "var(--ag-text)", fontSize: "0.95rem" }}>
                      Eligible Completed Site Visits ({completedVisits.length})
                    </strong>
                    <div className="ag-meta">
                      Convert a completed property walkthrough into a connected Sale or Rent/Lease booking request.
                    </div>
                  </div>
                </div>

                {completedVisits.length === 0 ? (
                  <p style={{ margin: 0, fontSize: "0.84rem", color: "var(--ag-text-muted)" }}>
                    No completed site visits found yet. Complete a scheduled walkthrough on the{" "}
                    <Link to="/agency/site-visits" className="agency-inline-link">
                      Site Visits
                    </Link>{" "}
                    page first.
                  </p>
                ) : (
                  <div className="agency-table-wrap">
                    <table className="agency-table">
                      <thead>
                        <tr>
                          <th>Site Visit</th>
                          <th>Property</th>
                          <th>Client / Tenant</th>
                          <th>Completion Date</th>
                          <th>Eligibility</th>
                          <th className="agency-col-actions">Action</th>
                        </tr>
                      </thead>
                      <tbody>
                        {completedVisits.map((cv) => {
                          const prop = propertiesById.get(cv.propertyId);
                          const existingDup = findExistingBookingForTransaction(cv.propertyId, cv.leadId, cv.id);
                          const connId = cv.connectionId || prop?.connection_id || "";
                          const canBook = Boolean(!existingDup && cv.propertyId && connId);
                          return (
                            <tr key={cv.id}>
                              <td>
                                <ShortId id={cv.id} titlePrefix="Site Visit UUID" />
                                {cv.requirementId && (
                                  <div style={{ marginTop: 4 }}>
                                    <ShortId id={cv.requirementId} prefix="Req:" titlePrefix="Requirement UUID" />
                                  </div>
                                )}
                              </td>
                              <td>
                                <strong>{prop?.name || cv.propertyName}</strong>
                                <div style={{ marginTop: 4 }}>
                                  <ShortId id={cv.propertyId} prefix="Prop:" titlePrefix="Property UUID" />
                                </div>
                              </td>
                              <td>
                                <strong>{cv.leadName || "Client Lead"}</strong>
                                {cv.leadId && (
                                  <div style={{ marginTop: 4 }}>
                                    <ShortId id={cv.leadId} prefix="Client:" titlePrefix="Lead UUID" />
                                  </div>
                                )}
                              </td>
                              <td>
                                {cv.completedAt
                                  ? new Date(cv.completedAt).toLocaleDateString()
                                  : new Date(cv.updatedAt).toLocaleDateString()}
                              </td>
                              <td>
                                {existingDup ? (
                                  <span className={`agency-badge ${getBadgeToneClass(existingDup.status)}`}>
                                    Booked (#{existingDup.id.slice(0, 6).toUpperCase()} · {existingDup.status})
                                  </span>
                                ) : canBook ? (
                                  <span className="agency-badge active">Eligible to Book</span>
                                ) : (
                                  <span className="agency-badge rejected">Connection Missing</span>
                                )}
                              </td>
                              <td className="ag-text-right">
                                <div style={{ display: "inline-flex", flexDirection: "column", alignItems: "flex-end", gap: 4 }}>
                                  <button
                                    type="button"
                                    className="agency-btn-action"
                                    style={{ padding: "5px 12px", fontSize: "0.78rem" }}
                                    disabled={!canBook}
                                    onClick={() => {
                                      const prefill: AgencyBookingPrefillState = {
                                        siteVisitId: cv.id,
                                        requirementId: cv.requirementId || null,
                                        propertyId: cv.propertyId,
                                        connectionId: connId,
                                        propertyName: prop?.name || cv.propertyName,
                                        propertyLocation: formatPropertyLocation(prop) || cv.propertyLocation,
                                        companyName: prop?.company_name || cv.companyName,
                                        listingType: prop?.listing_type || "Sale",
                                        suggestedPrice: prop?.price,
                                        securityDeposit: prop?.security_deposit,
                                        leadId: cv.leadId,
                                        leadName: cv.leadName,
                                        leadPhone: cv.leadPhone,
                                        leadEmail: cv.leadEmail,
                                        preferredBookingType:
                                          prop?.listing_type === "Lease"
                                            ? "Lease"
                                            : prop?.listing_type === "Rent"
                                              ? "Rent"
                                              : "Sale",
                                      };
                                      setPrefillBanner(prefill);
                                      openPrefilledModal(prefill, prefill.preferredBookingType || "Sale");
                                    }}
                                  >
                                    {existingDup ? "Already Submitted" : "Book Property"}
                                  </button>
                                  {!canBook && (
                                    <span className="agency-disabled-hint">
                                      {existingDup
                                        ? "A booking request is already active for this visit."
                                        : "Active company connection required to book."}
                                    </span>
                                  )}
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
            )}

            {recentRequests.length === 0 ? (
              <div className="agency-empty-state">
                <div className="agency-empty-icon">
                  <FileTextIcon size={28} />
                </div>
                <h3>No booking requests recorded yet</h3>
                <p>
                  Complete a site visit and submit a Sale or Rent/Lease booking request from an authorized shared property.
                </p>
                <div style={{ display: "inline-flex", gap: 10, flexWrap: "wrap", justifyContent: "center" }}>
                  <button
                    type="button"
                    className="agency-btn-action"
                    onClick={() => {
                      setModalError(null);
                      setSaleSiteVisitId(null);
                      setSaleRequirementId(null);
                      setBookingAmount("");
                      setShowSaleModal(true);
                    }}
                  >
                    + New Sale Booking Request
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
              <ul className="agb-list" aria-label="Booking requests">
                {recentRequests.map((r) => {
                  const rowSummary = r.confirmedBookingId
                    ? paymentSummariesByBookingId[r.confirmedBookingId]
                    : undefined;
                  const tokenState = resolveSaleTokenDisplayState(r, rowSummary);
                  const isSale = r.kind === "Sale";
                  const progress = isSale
                    ? resolveSalePaymentProgressSummary(r, rowSummary)
                    : null;
                  const isTerminal = ["rejected", "cancelled", "expired"].includes(
                    String(r.status || "").toLowerCase()
                  );
                  const displayedPaymentBadge = isSale && progress
                    ? progress.overallPaymentStatusLabel
                    : r.paymentStatus === "Verified Paid"
                      ? "Fully Paid"
                      : r.paymentStatus || "Token Payment Pending";

                  const sharedProp = propertiesById.get(r.propertyId);
                  const primaryImage =
                    sharedProp?.images?.find((img) => img.is_primary)?.image_url ||
                    extractPropertyImageUrls(sharedProp?.images)[0] ||
                    null;
                  const thumbSrc = primaryImage ? resolveImageUrl(primaryImage) : null;

                  const installmentCount =
                    rowSummary?.total_installments ??
                    rowSummary?.payment_plan?.total_installments ??
                    (rowSummary?.installments?.length || rowSummary?.payment_plan?.installments?.length || null);
                  const installmentFrequency =
                    rowSummary?.installment_frequency || rowSummary?.payment_plan?.installment_frequency || null;

                  const isFullyPaid =
                    r.status === "Completed" || r.paymentStatus === "Fully Paid" || r.paymentStatus === "Verified Paid";
                  const canSign = isSale && r.status === "Approved" && r.agreementStatus !== "Signed";
                  const canPay =
                    isSale &&
                    (r.status === "Approved" || r.status === "Confirmed") &&
                    r.agreementStatus === "Signed" &&
                    (!progress || progress.remainingBalance > 0) &&
                    r.paymentStatus !== "Verified Paid" &&
                    r.paymentStatus !== "Fully Paid";
                  const isTokenSettled = Boolean(
                    progress &&
                      progress.isTokenConfirmed &&
                      progress.confirmedToken !== null &&
                      progress.totalPaid >= progress.confirmedToken
                  );

                  return (
                    <li key={r.id} className={`agb-card${isTerminal ? " is-terminal" : ""}`}>
                      {/* A. Booking identity */}
                      <div className="agb-card-head">
                        <div className="agb-ident">
                          <span className={`agb-kind agb-kind-${r.kind.toLowerCase()}`}>{r.kind}</span>
                          <span className="agb-ident-item">
                            <span className="agb-ident-label">Request</span>
                            <ShortId id={r.id} titlePrefix="Booking Request UUID" />
                          </span>
                          {r.confirmedBookingId && (
                            <span className="agb-ident-item">
                              <span className="agb-ident-label">Booking</span>
                              <ShortId id={r.confirmedBookingId} titlePrefix="Confirmed Booking UUID" />
                            </span>
                          )}
                          <span className="agb-ident-item">
                            <span className="agb-ident-label">Site visit</span>
                            {r.relatedSiteVisitId ? (
                              <ShortId id={r.relatedSiteVisitId} titlePrefix="Site Visit UUID" />
                            ) : (
                              <span className="agb-ident-value">Direct request</span>
                            )}
                          </span>
                        </div>
                        <span className="agb-ident-date">
                          Submitted {formatIstDateTime(r.submittedAt, { includeYear: true })}
                        </span>
                      </div>

                      <div className="agb-card-body">
                        {/* B. Property and customer */}
                        <section className="agb-sec agb-sec-property" aria-label="Property and customer">
                          <div className="agb-thumb" aria-hidden={thumbSrc ? undefined : true}>
                            {thumbSrc ? (
                              <img src={thumbSrc} alt={r.propertyName} loading="lazy" />
                            ) : (
                              <span>{(r.propertyName || "P").trim().charAt(0).toUpperCase()}</span>
                            )}
                          </div>
                          <div className="agb-prop-text">
                            <h3 className="agb-prop-name">{r.propertyName}</h3>
                            {r.propertyLocation && <p className="agb-prop-loc">{r.propertyLocation}</p>}
                            <ShortId id={r.propertyId} prefix="Prop:" titlePrefix="Property UUID" />
                            <p className="agb-customer">
                              <span className="agb-label">Customer</span>
                              <span className="agb-customer-name">{r.leadName || "Client Lead"}</span>
                            </p>
                          </div>
                        </section>

                        {/* C. Payment overview */}
                        <section className="agb-sec agb-sec-payment" aria-label="Payment overview">
                          {isSale && progress ? (
                            <>
                              <div className="agb-pay-top">
                                <div className="agb-figure">
                                  <span className="agb-label">Property price</span>
                                  <strong className="agb-figure-lg">{formatInrCurrency(progress.propertyPrice)}</strong>
                                </div>
                                <div className="agb-figure agb-figure-right">
                                  <span className="agb-label">Remaining</span>
                                  <strong
                                    className={`agb-figure-lg ${
                                      isTerminal
                                        ? ""
                                        : progress.remainingBalance <= 0 && progress.totalPaid > 0
                                          ? "is-success"
                                          : "is-warning"
                                    }`}
                                  >
                                    {isTerminal ? "—" : formatInrCurrency(progress.remainingBalance)}
                                  </strong>
                                </div>
                              </div>
                              <dl className="agb-pay-facts">
                                <div>
                                  <dt>Token</dt>
                                  <dd
                                    className={
                                      progress.isTokenConfirmed && progress.confirmedToken !== null
                                        ? ""
                                        : !isTerminal
                                          ? "is-warning"
                                          : ""
                                    }
                                  >
                                    {progress.isTokenConfirmed && progress.confirmedToken !== null
                                      ? formatInrCurrency(progress.confirmedToken)
                                      : !isTerminal
                                        ? "Pending"
                                        : "—"}
                                  </dd>
                                </div>
                                <div>
                                  <dt>Total paid</dt>
                                  <dd className="is-success">{formatInrCurrency(progress.totalPaid)}</dd>
                                </div>
                                {r.paymentPreference && (
                                  <div>
                                    <dt>Plan</dt>
                                    <dd>
                                      {r.paymentPreference}
                                      {r.paymentPreference === "Installments" && installmentCount
                                        ? ` · ${installmentCount}${installmentFrequency ? ` ${installmentFrequency}` : ""}`
                                        : ""}
                                    </dd>
                                  </div>
                                )}
                              </dl>
                              {!isTerminal && (
                                <div className="agb-progress" aria-label={`Payment progress ${progress.progressPercent}%`}>
                                  <div className="agb-progress-track">
                                    <div
                                      className="agb-progress-fill"
                                      style={{ width: `${Math.min(100, Math.max(0, progress.progressPercent))}%` }}
                                    />
                                  </div>
                                  <div className="agb-progress-meta">
                                    <span>{progress.progressPercent}% paid</span>
                                    {progress.additionalPaid > 0 && (
                                      <span>+{formatInrCurrency(progress.additionalPaid)} addl.</span>
                                    )}
                                  </div>
                                </div>
                              )}
                              {!isTerminal && progress.underVerificationAmount > 0 && (
                                <p className="agb-pay-note">
                                  Pending verification: {formatInrCurrency(progress.underVerificationAmount)} (not credited)
                                </p>
                              )}
                            </>
                          ) : (
                            <div className="agb-pay-top">
                              <div className="agb-figure">
                                <span className="agb-label">Monthly rent</span>
                                <strong className="agb-figure-lg">{formatInrCurrency(r.amount)}</strong>
                              </div>
                              <div className="agb-figure agb-figure-right">
                                <span className="agb-label">Deposit</span>
                                <strong className="agb-figure-lg">
                                  {r.bookingTokenAmount && Number(r.bookingTokenAmount) > 0
                                    ? formatInrCurrency(r.bookingTokenAmount)
                                    : "—"}
                                </strong>
                              </div>
                            </div>
                          )}
                        </section>

                        {/* D. Booking status */}
                        <section className="agb-sec agb-sec-status" aria-label="Booking status">
                          <dl className="agb-status-list">
                            <div className="agb-status-row">
                              <dt>Booking</dt>
                              <dd>
                                <span className={`agency-badge ${getBadgeToneClass(
                                  r.status === "Confirmed" && (displayedPaymentBadge === "Fully Paid" || r.paymentStatus === "Verified Paid")
                                    ? "Completed"
                                    : r.status
                                )}`}>
                                  {mapSupportedBookingStatusLabel(r.status, displayedPaymentBadge)}
                                </span>
                              </dd>
                            </div>
                            <div className="agb-status-row">
                              <dt>Agreement</dt>
                              <dd>
                                <span className={`agency-badge ${getBadgeToneClass(r.agreementStatus === "Signed" ? "Signed" : r.agreementStatus)}`}>
                                  {r.agreementStatus === "Signed" ? "Signed" : resolveSaleAgreementDisplayStatus(r.agreementStatus)}
                                </span>
                                {r.agreementStatus === "Signed" && (r.customerSignedName || r.customerSignedAt) && (
                                  <span className="agb-status-meta">
                                    {[
                                      r.customerSignedName,
                                      r.customerSignedAt
                                        ? formatIstDateTime(r.customerSignedAt, { includeYear: false })
                                        : null,
                                    ]
                                      .filter(Boolean)
                                      .join(" · ")}
                                  </span>
                                )}
                              </dd>
                            </div>
                            <div className="agb-status-row">
                              <dt>Payment</dt>
                              <dd>
                                <span className={`agency-badge ${getBadgeToneClass(displayedPaymentBadge)}`}>
                                  {displayedPaymentBadge}
                                </span>
                              </dd>
                            </div>
                          </dl>
                        </section>

                        {/* E. Actions */}
                        <section className="agb-sec agb-sec-actions" aria-label="Actions">
                          {isFullyPaid && (
                            <span className="agb-complete">
                              <CheckCircleIcon size={14} />
                              Sale complete · Paid in full
                            </span>
                          )}
                          {canSign && (
                            <button
                              type="button"
                              className="agency-btn-action agency-btn-sm"
                              onClick={() => openSignDrawer(r)}
                            >
                              Sign Agreement
                            </button>
                          )}
                          {canPay && (
                            <button
                              type="button"
                              className="agency-btn-action agency-btn-sm"
                              onClick={() =>
                                openPaymentDrawer(r, {
                                  amountOverride: isTokenSettled ? "" : tokenState.confirmedAmount || "",
                                })
                              }
                            >
                              {isTokenSettled ? "Pay Remaining / Installment" : "Upload Payment Evidence"}
                            </button>
                          )}
                          <button
                            type="button"
                            className="agency-btn-secondary agency-btn-sm"
                            onClick={() => setDetailReqId(r.id)}
                          >
                            View Details
                          </button>
                        </section>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          {bookingNotifications.length > 0 && (
            <div className="agency-card">
              <div className="agency-card-head">
                <h2 className="agency-card-title">Booking Status Updates ({bookingNotifications.length})</h2>
                <div style={{ minWidth: 220, maxWidth: "100%" }}>
                  <select
                    aria-label="Filter booking status updates"
                    className="agency-booking-control"
                    value={statusUpdateFilter}
                    onChange={(e) => {
                      setStatusUpdateFilter(e.target.value as BookingUpdateCategory);
                      setStatusUpdatePage(1);
                    }}
                  >
                    {BOOKING_UPDATE_FILTERS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label} ({statusUpdateCounts[opt.value]})
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              {filteredBookingNotifications.length === 0 && (
                <p style={{ margin: 0, fontSize: "0.875rem", color: "var(--ag-text-soft)" }}>
                  No updates of this type yet.
                </p>
              )}
              <div className="ag-stack">
                {pagedBookingNotifications.map((item) => {
                  const fmt = formatNotificationMessage(item.notification.message, {
                    eventType: item.notification.event_type,
                    rejectionReason:
                      (item.notification.payload?.rejection_reason as string | undefined) ||
                      (item.notification.payload?.reason as string | undefined),
                  });
                  return (
                    <div
                      key={item.notification.id}
                      style={{
                        padding: "12px 16px",
                        borderRadius: 10,
                        background: "var(--ag-surface-2)",
                        border: "1px solid var(--ag-border-subtle)",
                      }}
                    >
                      <strong style={{ color: "var(--ag-text)", fontSize: "0.9rem" }}>{item.headline}</strong>
                      <p style={{ margin: "4px 0 0", fontSize: "0.8125rem", color: "var(--ag-text-soft)" }}>
                        {fmt.text}
                      </p>
                      {fmt.reasonLine && (
                        <p style={{ margin: "4px 0 0", fontSize: "0.8125rem", color: "var(--ag-danger)", fontWeight: 500 }}>
                          {fmt.reasonLine}
                        </p>
                      )}
                    </div>
                  );
                })}
              </div>
              <Pagination
                currentPage={statusUpdatePage}
                totalItems={filteredBookingNotifications.length}
                pageSize={STATUS_UPDATES_PAGE_SIZE}
                onPageChange={setStatusUpdatePage}
                entityName="updates"
                className="agency-pagination-bar"
                showPageIndicator
              />
            </div>
          )}

          {/* Searchable Booking Payment Ledger Lookup (replaces raw UUID input) */}
          <div className="agency-card">
            <div className={`agency-ledger-head ${paymentSummary ? "has-summary" : ""}`}>
              <div>
                <h2 className="agency-card-title agency-booking-title">
                  <CreditCardIcon size={18} className="ag-tone-warning" /> Booking Payment Ledger Lookup
                </h2>
                <p className="agency-card-desc">Search your bookings by property, buyer name, or short ID to inspect verified vs pending payments.</p>
              </div>
              <form onSubmit={handleLookupBookingPayments} className="agency-ledger-form">
                <div className="agency-combobox-wrap">
                  <input
                    type="text"
                    className="agency-ledger-input"
                    style={{ width: "100%" }}
                    placeholder="Search agency bookings or paste ID..."
                    aria-label="Search agency bookings"
                    aria-expanded={ledgerMenuOpen}
                    value={ledgerSearchQuery}
                    onFocus={() => setLedgerMenuOpen(true)}
                    onBlur={() => {
                      window.setTimeout(() => setLedgerMenuOpen(false), 160);
                    }}
                    onChange={(e) => {
                      const val = e.target.value;
                      setLedgerSearchQuery(val);
                      setLedgerMenuOpen(true);
                      if (/^[0-9a-f-]{32,36}$/i.test(val.trim())) {
                        setBookingLookupId(val.trim());
                      }
                    }}
                  />
                  {ledgerMenuOpen && (() => {
                    const q = ledgerSearchQuery.trim().toLowerCase();
                    const searchableBookings = recentRequests.filter((b) => {
                      if (!q) return true;
                      return (
                        b.propertyName.toLowerCase().includes(q) ||
                        (b.leadName || "").toLowerCase().includes(q) ||
                        b.id.toLowerCase().includes(q) ||
                        (b.confirmedBookingId || "").toLowerCase().includes(q) ||
                        (b.status || "").toLowerCase().includes(q)
                      );
                    });
                    if (searchableBookings.length === 0) return null;
                    return (
                      <div className="agency-combobox-menu" role="listbox">
                        {searchableBookings.slice(0, 8).map((b) => {
                          const targetId = b.confirmedBookingId || b.id;
                          return (
                            <button
                              key={b.id}
                              type="button"
                              role="option"
                              aria-selected={bookingLookupId === targetId}
                              className={`agency-combobox-option ${bookingLookupId === targetId ? "active" : ""}`}
                              onMouseDown={(e) => {
                                e.preventDefault();
                                setLedgerSearchQuery(
                                  `${b.propertyName} · ${b.leadName || "Client"} (#${targetId.slice(0, 8).toUpperCase()})`
                                );
                                setLedgerMenuOpen(false);
                                handleChangeActiveRequestId(b.id);
                                void runLedgerLookupById(targetId);
                              }}
                            >
                              <strong style={{ fontSize: "0.82rem", color: "var(--ag-text)" }}>
                                {b.propertyName} · #{targetId.slice(0, 8).toUpperCase()}
                              </strong>
                              <span className="ag-meta">
                                {b.leadName || "Client"} · {b.kind} · {formatInrCurrency(b.agreedPrice || b.amount)} ({b.status})
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    );
                  })()}
                </div>
                <div style={{ display: "inline-flex", flexDirection: "column", alignItems: "flex-end", gap: 4 }}>
                  <button
                    type="submit"
                    className="agency-btn-secondary agency-ledger-btn"
                    disabled={busy || (!bookingLookupId.trim() && !ledgerSearchQuery.trim())}
                  >
                    {busy ? "Checking..." : "Check Summary"}
                  </button>
                  {!bookingLookupId.trim() && !ledgerSearchQuery.trim() && (
                    <span className="agency-disabled-hint">Select a booking from the list to view its ledger.</span>
                  )}
                </div>
              </form>
            </div>

            {paymentSummary && (
              <div className="ag-stack">
                {Number(paymentSummary.outstanding_balance) <= 0 && Number(paymentSummary.net_verified_paid) > 0 && (
                  <div
                    style={{
                      padding: "10px 14px",
                      borderRadius: 8,
                      background: "color-mix(in srgb, var(--ag-success-solid) 12%, transparent)",
                      border: "1px solid color-mix(in srgb, var(--ag-success-solid) 30%, transparent)",
                      color: "var(--ag-success)",
                      fontSize: "0.82rem",
                      fontWeight: 600,
                      display: "flex",
                      alignItems: "center",
                      gap: 8,
                    }}
                  >
                    <CheckCircleIcon />
                    <span>✓ Property Sale Complete · 100% Paid in Full (₹0 Outstanding Balance). Central inventory marked as Sold.</span>
                  </div>
                )}
                {(() => {
                  const matchedTrackedReq = recentRequests.find(
                    (r) => r.confirmedBookingId === paymentSummary.booking_id
                  );
                  return (
                    <AgencyInstallmentScheduleSection
                      title={`Booking #${paymentSummary.booking_id.slice(0, 8).toUpperCase()} (${paymentSummary.booking_status})`}
                      request={matchedTrackedReq || null}
                      paymentSummary={paymentSummary}
                      bookingId={paymentSummary.booking_id}
                      selectedInstallmentId={selectedInstallment?.id || null}
                      onSelectInstallment={
                        matchedTrackedReq
                          ? (row) =>
                            handleSelectInstallmentForPayment(
                              row,
                              matchedTrackedReq.id,
                              paymentSummary.booking_id
                            )
                          : undefined
                      }
                      onSyncSummary={() => void fetchBookingSummaryById(paymentSummary.booking_id)}
                    />
                  );
                })()}

                {Array.isArray(paymentSummary.payments) && paymentSummary.payments.length > 0 && (
                  <div className="agency-table-wrap">
                    <table className="agency-table">
                      <thead>
                        <tr>
                          <th>Transaction Ref / UTR</th>
                          <th>Method</th>
                          <th>Amount</th>
                          <th>Status</th>
                          <th>Verification Details</th>
                        </tr>
                      </thead>
                      <tbody>
                        {paymentSummary.payments.map((tx) => (
                          <tr key={tx.id}>
                            <td><code>{tx.transaction_reference || tx.id.slice(0, 8).toUpperCase()}</code></td>
                            <td>{tx.payment_method}</td>
                            <td><strong>{formatInrCurrency(tx.amount)}</strong></td>
                            <td>
                              <span className={`agency-badge ${getBadgeToneClass(mapTransactionStatusDisplayLabel(tx.status))}`}>
                                {mapTransactionStatusDisplayLabel(tx.status)}
                              </span>
                            </td>
                            <td className="ag-meta">
                              {tx.verified_at ? `Verified: ${new Date(tx.verified_at).toLocaleString()}` : "Awaiting finance verification"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>
        </>
      )}

      {/* Sale Booking Modal */}
      {showSaleModal && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => !busy && setShowSaleModal(false)}>
          <div className="agency-modal" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <div>
                <h3>Submit Sale Booking Request</h3>
                {saleSiteVisitId && (
                  <p className="agency-card-desc">
                    Site Visit: #{saleSiteVisitId.slice(0, 8).toUpperCase()} · Property ID: {salePropId.slice(0, 8)}…
                    {saleLeadId ? ` · Client ID: ${saleLeadId.slice(0, 8)}…` : ""}
                    {saleRequirementId ? ` · Req: #${saleRequirementId.slice(0, 8).toUpperCase()}` : ""}
                  </p>
                )}
              </div>
              <button type="button" className="agency-toggle-btn" onClick={() => setShowSaleModal(false)} aria-label="Close">
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleCreateSaleBooking}>
              <div className="agency-modal-body">
                {modalError && (
                  <div className="agency-login-alert" role="alert" ref={saleErrorRef}>
                    {modalError}
                  </div>
                )}
                {saleSiteVisitId && prefillBanner && (
                  <div
                    style={{
                      padding: "10px 12px",
                      borderRadius: 8,
                      background: "var(--ag-surface-2)",
                      border: "1px solid var(--ag-border-subtle)",
                      fontSize: "0.78rem",
                      color: "var(--ag-text-soft)",
                      display: "flex",
                      flexDirection: "column",
                      gap: 3,
                    }}
                  >
                    <div>
                      <strong>Site Visit:</strong> <code>{saleSiteVisitId}</code>
                    </div>
                    <div>
                      <strong>Property:</strong> {prefillBanner.propertyName} (<code>{prefillBanner.propertyId}</code>)
                    </div>
                    {(prefillBanner.companyName || prefillBanner.propertyLocation) && (
                      <div>
                        <strong>Company &amp; Location:</strong>{" "}
                        {[prefillBanner.companyName, prefillBanner.propertyLocation].filter(Boolean).join(" · ")}
                      </div>
                    )}
                    <div>
                      <strong>Client:</strong> {prefillBanner.leadName || "Client Lead"}
                      {prefillBanner.leadEmail ? ` · ${prefillBanner.leadEmail}` : ""}
                      {prefillBanner.leadPhone ? ` · ${prefillBanner.leadPhone}` : ""}
                    </div>
                  </div>
                )}
                {prefillBanner && (
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 8 }}>
                    <span className="ag-meta">Need Rent / Lease instead?</span>
                    <button
                      type="button"
                      className="agency-btn-secondary agency-btn-sm"
                      onClick={() => openPrefilledModal(prefillBanner, "Rent")}
                    >
                      Switch to Rent / Lease Request
                    </button>
                  </div>
                )}
                <div className="agency-form-group">
                  <label>Shared Property * {saleSiteVisitId ? "(Locked to Completed Site Visit)" : ""}</label>
                  <select
                    value={salePropId}
                    onChange={(e) => setSalePropId(e.target.value)}
                    disabled={Boolean(saleSiteVisitId)}
                    required
                    className="agency-form-control"
                  >
                    <option value="">Select available shared property...</option>
                    {properties
                      .filter(
                        (p) =>
                          (p.listing_type === "Sale" && p.status === "Available") ||
                          (saleSiteVisitId && p.id === salePropId)
                      )
                      .map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name} — ₹{Number(p.price || 0).toLocaleString("en-IN")} ({p.city} · {p.status})
                        </option>
                      ))}
                  </select>
                </div>
                <div className="agency-form-group">
                  <label>Client Lead * {saleSiteVisitId && saleLeadId ? "(Locked to Visit Client)" : ""}</label>
                  <select
                    value={saleLeadId}
                    onChange={(e) => setSaleLeadId(e.target.value)}
                    disabled={Boolean(saleSiteVisitId && saleLeadId)}
                    required
                    className="agency-form-control"
                  >
                    <option value="">Select lead...</option>
                    {leads.map((l) => (
                      <option key={l.id} value={l.id}>{l.full_name}</option>
                    ))}
                  </select>
                </div>
                {saleLeadId && (
                  <div>
                    <AgencyBuyerDetailsFields value={saleBuyer} onChange={setSaleBuyer} disabled={busy} />
                    {saleBuyerError && (
                      <div className="agency-disabled-hint" style={{ marginTop: 6 }}>{saleBuyerError}</div>
                    )}
                  </div>
                )}
                <div className="agency-form-grid-2">
                  <div className="agency-form-group">
                    <label>Proposed Price (₹) *</label>
                    <input
                      type="number"
                      min="1"
                      step="any"
                      value={salePrice}
                      onChange={(e) => setSalePrice(e.target.value)}
                      required
                      className="agency-form-control"
                    />
                  </div>
                  <div className="agency-form-group">
                    <label>Provisional Booking Token (₹) *</label>
                    <input
                      type="number"
                      min="1"
                      step="any"
                      value={bookingAmount}
                      onChange={(e) => setBookingAmount(e.target.value)}
                      placeholder="Provisional amount (> 0)"
                      required
                      className="agency-form-control"
                    />
                  </div>
                </div>
                <div
                  style={{
                    padding: "8px 10px",
                    borderRadius: 8,
                    background: "color-mix(in srgb, var(--ag-accent) 8%, transparent)",
                    border: "1px solid color-mix(in srgb, var(--ag-accent) 25%, transparent)",
                    fontSize: "0.76rem",
                    color: "var(--ag-text-soft)",
                    lineHeight: 1.45,
                  }}
                >
                  <strong>Company-Determined Final Token:</strong> Enter a positive provisional booking token to submit your request. The final booking token amount and payment instructions will be confirmed by the company during approval.
                </div>
                <div className="agency-form-group">
                  <label>Payment Preference</label>
                  <select
                    value={paymentPref}
                    onChange={(e) => setPaymentPref(e.target.value as "Full Payment" | "Installments")}
                    className="agency-form-control"
                  >
                    <option value="Installments">Installments</option>
                    <option value="Full Payment">Full Payment</option>
                  </select>
                </div>
                <div className="agency-form-group">
                  <label>Booking Notes / Site Visit Reference</label>
                  <textarea
                    rows={2}
                    value={saleNotes}
                    onChange={(e) => setSaleNotes(e.target.value)}
                    placeholder="Additional terms or site visit reference..."
                    className="agency-form-textarea"
                  />
                </div>
                <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.8rem", color: "var(--ag-text-soft)", cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={saleConsentConfirmed}
                    onChange={(e) => setSaleConsentConfirmed(e.target.checked)}
                  />
                  <span>Customer consent confirmed to submit booking details</span>
                </label>
              </div>
              <div className="agency-modal-foot" style={{ justifyContent: "space-between", flexWrap: "wrap" }}>
                {(!salePropId || !saleLeadId || !(Number(salePrice) > 0) || !(Number(bookingAmount) > 0) || Boolean(saleBuyerError) || !saleConsentConfirmed) ? (
                  <span className="agency-disabled-hint">
                    {!salePropId
                      ? "Select a shared property to continue."
                      : !saleLeadId
                        ? "Select a client lead to continue."
                        : saleBuyerError
                          ? saleBuyerError
                          : !(Number(salePrice) > 0) || !(Number(bookingAmount) > 0)
                            ? "Enter positive price and provisional token amounts."
                            : "Tick customer consent above to submit."}
                  </span>
                ) : (
                  <span />
                )}
                <div style={{ display: "flex", gap: 10 }}>
                  <button type="button" className="agency-btn-secondary" onClick={() => setShowSaleModal(false)}>Cancel</button>
                  <button
                    type="submit"
                    className="agency-btn-action"
                    disabled={
                      busy ||
                      !salePropId ||
                      !saleLeadId ||
                      !(Number(salePrice) > 0) ||
                      !(Number(bookingAmount) > 0) ||
                      Boolean(saleBuyerError) ||
                      !saleConsentConfirmed
                    }
                  >
                    {busy ? "Submitting..." : "Submit Sale Booking"}
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Rental / Lease Booking Modal */}
      {showRentalModal && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => !busy && setShowRentalModal(false)}>
          <div className="agency-modal" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <div>
                <h3>Submit Rent / Lease Booking Request</h3>
                {rentalSiteVisitId && (
                  <p className="agency-card-desc">
                    Site Visit: #{rentalSiteVisitId.slice(0, 8).toUpperCase()} · Property ID: {rentalPropId.slice(0, 8)}…
                    {rentalLeadId ? ` · Client ID: ${rentalLeadId.slice(0, 8)}…` : ""}
                    {rentalRequirementId ? ` · Req: #${rentalRequirementId.slice(0, 8).toUpperCase()}` : ""}
                  </p>
                )}
              </div>
              <button type="button" className="agency-toggle-btn" onClick={() => setShowRentalModal(false)} aria-label="Close">
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleCreateRentalBooking}>
              <div className="agency-modal-body">
                {modalError && <div className="agency-login-alert">{modalError}</div>}
                {rentalSiteVisitId && prefillBanner && (
                  <div
                    style={{
                      padding: "10px 12px",
                      borderRadius: 8,
                      background: "var(--ag-surface-2)",
                      border: "1px solid var(--ag-border-subtle)",
                      fontSize: "0.78rem",
                      color: "var(--ag-text-soft)",
                      display: "flex",
                      flexDirection: "column",
                      gap: 3,
                    }}
                  >
                    <div>
                      <strong>Site Visit:</strong> <code>{rentalSiteVisitId}</code>
                    </div>
                    <div>
                      <strong>Property:</strong> {prefillBanner.propertyName} (<code>{prefillBanner.propertyId}</code>)
                    </div>
                    {(prefillBanner.companyName || prefillBanner.propertyLocation) && (
                      <div>
                        <strong>Company &amp; Location:</strong>{" "}
                        {[prefillBanner.companyName, prefillBanner.propertyLocation].filter(Boolean).join(" · ")}
                      </div>
                    )}
                    <div>
                      <strong>Client:</strong> {prefillBanner.leadName || "Client Lead"}
                      {prefillBanner.leadEmail ? ` · ${prefillBanner.leadEmail}` : ""}
                      {prefillBanner.leadPhone ? ` · ${prefillBanner.leadPhone}` : ""}
                    </div>
                  </div>
                )}
                {prefillBanner && (
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 8 }}>
                    <span className="ag-meta">Need Sale booking instead?</span>
                    <button
                      type="button"
                      className="agency-btn-secondary agency-btn-sm"
                      onClick={() => openPrefilledModal(prefillBanner, "Sale")}
                    >
                      Switch to Sale Booking
                    </button>
                  </div>
                )}
                <div className="agency-form-group">
                  <label>Transaction Type</label>
                  <select
                    value={rentalType}
                    onChange={(e) => setRentalType(e.target.value as "Rent" | "Lease")}
                    className="agency-form-control"
                  >
                    <option value="Rent">Rent</option>
                    <option value="Lease">Lease</option>
                  </select>
                </div>
                <div className="agency-form-group">
                  <label>Shared Rental Property * {rentalSiteVisitId ? "(Locked to Completed Site Visit)" : ""}</label>
                  <select
                    value={rentalPropId}
                    onChange={(e) => setRentalPropId(e.target.value)}
                    disabled={Boolean(rentalSiteVisitId)}
                    required
                    className="agency-form-control"
                  >
                    <option value="">Select available rental property...</option>
                    {properties
                      .filter(
                        (p) =>
                          ((p.listing_type === "Rent" || p.listing_type === "Lease") && p.status === "Available") ||
                          (rentalSiteVisitId && p.id === rentalPropId)
                      )
                      .map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name} ({p.listing_type} · {p.status}) — ₹{Number(p.price || 0).toLocaleString("en-IN")}
                        </option>
                      ))}
                  </select>
                </div>
                <div className="agency-form-group">
                  <label>Client Lead * {rentalSiteVisitId && rentalLeadId ? "(Locked to Visit Client)" : ""}</label>
                  <select
                    value={rentalLeadId}
                    onChange={(e) => setRentalLeadId(e.target.value)}
                    disabled={Boolean(rentalSiteVisitId && rentalLeadId)}
                    required
                    className="agency-form-control"
                  >
                    <option value="">Select lead...</option>
                    {leads.map((l) => (
                      <option key={l.id} value={l.id}>{l.full_name}</option>
                    ))}
                  </select>
                </div>
                <div className="agency-form-grid-2">
                  <div className="agency-form-group">
                    <label>Monthly Rent (₹) *</label>
                    <input
                      type="number"
                      value={rentAmount}
                      onChange={(e) => setRentAmount(e.target.value)}
                      required
                      className="agency-form-control"
                    />
                  </div>
                  <div className="agency-form-group">
                    <label>Security Deposit (₹) *</label>
                    <input
                      type="number"
                      value={depositAmount}
                      onChange={(e) => setDepositAmount(e.target.value)}
                      required
                      className="agency-form-control"
                    />
                  </div>
                </div>
                <div className="agency-form-grid-2">
                  <div className="agency-form-group">
                    <label>Duration (months)</label>
                    <input
                      type="number"
                      value={durationMonths}
                      onChange={(e) => setDurationMonths(e.target.value)}
                      className="agency-form-control"
                    />
                  </div>
                  <div className="agency-form-group">
                    <label>Annual Escalation (%)</label>
                    <input
                      type="number"
                      step="0.5"
                      value={escalationPct}
                      onChange={(e) => setEscalationPct(e.target.value)}
                      className="agency-form-control"
                    />
                  </div>
                </div>
                <div className="agency-form-group">
                  <label>Expected Move-In / Booking Date (Optional)</label>
                  <input
                    type="date"
                    value={rentalDesiredDate}
                    onChange={(e) => setRentalDesiredDate(e.target.value)}
                    className="agency-form-control"
                  />
                </div>
                <div className="agency-form-group">
                  <label>Booking Notes / Site Visit Reference</label>
                  <textarea
                    rows={2}
                    value={rentalNotes}
                    onChange={(e) => setRentalNotes(e.target.value)}
                    placeholder="Additional move-in notes or site visit reference..."
                    className="agency-form-textarea"
                  />
                </div>
                {rentalType === "Lease" && (
                  <button
                    type="button"
                    className="agency-btn-secondary"
                    onClick={() => void handlePreviewEscalation()}
                    style={{ display: "inline-flex", alignItems: "center", gap: 6, alignSelf: "flex-start" }}
                  >
                    <CalculatorIcon size={14} /> Preview Lease Escalation Schedule
                  </button>
                )}
                {escalationPreview && (
                  <div style={{ fontSize: "0.75rem", background: "var(--ag-surface-2)", padding: 10, borderRadius: 8 }}>
                    {escalationPreview.schedule.map((s) => (
                      <div key={s.year}>Year {s.year} (M{s.month_start}–M{s.month_end}): ₹{s.monthly_rent}/mo</div>
                    ))}
                  </div>
                )}
                <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.8rem", color: "var(--ag-text-soft)", cursor: "pointer", marginTop: 4 }}>
                  <input
                    type="checkbox"
                    checked={rentalConsentConfirmed}
                    onChange={(e) => setRentalConsentConfirmed(e.target.checked)}
                  />
                  <span>I confirm client consent to submit this {rentalType.toLowerCase()} booking request</span>
                </label>
              </div>
              <div className="agency-modal-foot" style={{ justifyContent: "space-between", flexWrap: "wrap" }}>
                {(!rentalPropId || !rentalLeadId || !(Number(rentAmount) > 0) || !rentalConsentConfirmed) ? (
                  <span className="agency-disabled-hint">
                    {!rentalPropId || !rentalLeadId
                      ? "Select property and client lead to continue."
                      : !(Number(rentAmount) > 0)
                        ? "Enter a positive monthly rent amount."
                        : "Tick customer consent above to submit."}
                  </span>
                ) : (
                  <span />
                )}
                <div style={{ display: "flex", gap: 10 }}>
                  <button type="button" className="agency-btn-secondary" onClick={() => setShowRentalModal(false)}>Cancel</button>
                  <button
                    type="submit"
                    className="agency-btn-action"
                    disabled={
                      busy ||
                      !rentalPropId ||
                      !rentalLeadId ||
                      !(Number(rentAmount) > 0) ||
                      !rentalConsentConfirmed
                    }
                  >
                    {busy ? "Submitting..." : `Submit ${rentalType} Request`}
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Booking, Token Payment & Sale Agreement Details */}
      {detailReqId && (() => {
        const req = recentRequests.find((r) => r.id === detailReqId);
        if (!req) return null;
        const prop = propertiesById.get(req.propertyId);
        const conn = connections.find((c) => c.id === req.connectionId);
        const summary = req.confirmedBookingId
          ? paymentSummariesByBookingId[req.confirmedBookingId]
          : undefined;
        const tokenState = resolveSaleTokenDisplayState(req, summary);
        const isSale = req.kind === "Sale";
        const progress = isSale ? resolveSalePaymentProgressSummary(req, summary) : null;
        const summaryLoading = Boolean(req.confirmedBookingId && summaryLoadingIds[req.confirmedBookingId]);
        const summaryError = req.confirmedBookingId ? summaryErrorIds[req.confirmedBookingId] : undefined;
        const transactions = summary?.payments || req.transactions || [];
        const agreementLabel = resolveSaleAgreementDisplayStatus(req.agreementStatus);
        const bookingLabel = mapSupportedBookingStatusLabel(
          req.status,
          progress ? progress.overallPaymentStatusLabel : req.paymentStatus
        );
        const agreementDocText = req.agreementText || "";

        return (
          <div className="agency-modal-backdrop" role="presentation" onClick={() => setDetailReqId(null)}>
            <div className="agency-modal" role="dialog" aria-modal="true" style={{ maxWidth: 740 }} onClick={(e) => e.stopPropagation()}>
              <div className="agency-modal-head">
                <div>
                  <h3>Booking &amp; Agreement Details (#{req.id.slice(0, 8).toUpperCase()})</h3>
                  <p className="agency-card-desc">
                    {req.propertyName} ({req.kind})
                    {req.confirmedBookingId ? ` · Booking #${req.confirmedBookingId.slice(0, 8).toUpperCase()}` : ""}
                  </p>
                </div>
                <button type="button" className="agency-toggle-btn" onClick={() => setDetailReqId(null)} aria-label="Close">
                  <XIcon size={18} />
                </button>
              </div>
              <div className="agency-modal-body">
                <div style={{ padding: 12, borderRadius: 8, background: "var(--ag-surface-2)", border: "1px solid var(--ag-border-subtle)", fontSize: "0.84rem" }}>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    <div><strong>Property:</strong> {req.propertyName} {prop ? `(${prop.status})` : ""}</div>
                    <div><strong>Company:</strong> {conn?.company_name || prop?.company_name || "Listing Company"}</div>
                    <div><strong>Client Lead:</strong> {req.leadName || "Buyer"}</div>
                    <div><strong>Booking Status:</strong> {bookingLabel}</div>
                    <div>
                      <strong>{isSale ? "Confirmed Property Price:" : "Rent / Month:"}</strong>{" "}
                      {formatInrCurrency(isSale && progress ? progress.propertyPrice : req.amount)}
                    </div>
                    <div>
                      <strong>{isSale ? "Confirmed Booking Token:" : "Security Deposit:"}</strong>{" "}
                      {tokenState.isConfirmed && tokenState.confirmedAmount ? (
                        <strong className="ag-tone-accent">
                          {formatInrCurrency(tokenState.confirmedAmount)}
                        </strong>
                      ) : (
                        <span className="ag-tone-warning">{tokenState.label}</span>
                      )}
                    </div>
                    {isSale && tokenState.provisionalAmount && (
                      <div>
                        <strong>Provisional Request Token:</strong>{" "}
                        {formatInrCurrency(tokenState.provisionalAmount)}
                      </div>
                    )}
                    {isSale && (
                      <div>
                        <strong>Payment Preference:</strong>{" "}
                        {summary?.payment_preference || req.paymentPreference || "Pending company confirmation"}
                      </div>
                    )}
                    <div><strong>Agreement Status:</strong> {agreementLabel}</div>
                    <div><strong>Signed By:</strong> {req.customerSignedName || (req.agreementStatus === "Signed" ? "Recorded" : "Pending Signature")}</div>
                  </div>
                  {req.customerSignedAt && (
                    <div style={{ marginTop: 6, fontSize: "0.78rem", color: "var(--ag-text-muted)" }}>
                      Signed On: {new Date(req.customerSignedAt).toLocaleString()}
                    </div>
                  )}
                  {req.holdExpiresAt && (
                    <div style={{ marginTop: 4, fontSize: "0.78rem", color: "var(--ag-text-muted)" }}>
                      Hold Expires: {new Date(req.holdExpiresAt).toLocaleString()}
                    </div>
                  )}
                </div>

                {isSale && progress && (
                  <AgencyInstallmentScheduleSection
                    title="Payment Details & Installment Schedule"
                    request={req}
                    paymentSummary={summary}
                    bookingId={req.confirmedBookingId}
                    summaryLoading={summaryLoading}
                    summaryError={summaryError}
                    selectedInstallmentId={selectedInstallment?.id || null}
                    onSelectInstallment={(row) =>
                      handleSelectInstallmentForPayment(row, req.id, req.confirmedBookingId)
                    }
                    onSyncSummary={
                      req.confirmedBookingId
                        ? () => void fetchBookingSummaryById(req.confirmedBookingId!)
                        : undefined
                    }
                  />
                )}

                {req.paymentInstructions && (
                  <div style={{ padding: 10, borderRadius: 8, background: "color-mix(in srgb, var(--ag-accent) 8%, transparent)", border: "1px solid color-mix(in srgb, var(--ag-accent) 25%, transparent)", fontSize: "0.82rem" }}>
                    <strong>Company Token Payment Instructions:</strong>
                    <div style={{ marginTop: 4, color: "var(--ag-text-soft)" }}>{req.paymentInstructions}</div>
                  </div>
                )}

                {req.rejectionReason && (
                  <div style={{ padding: 10, borderRadius: 8, background: "color-mix(in srgb, var(--ag-danger-solid) 10%, transparent)", border: "1px solid color-mix(in srgb, var(--ag-danger-solid) 30%, transparent)", fontSize: "0.82rem", color: "var(--ag-danger)" }}>
                    <strong>Rejection Reason:</strong> {req.rejectionReason}
                  </div>
                )}

                <div>
                  <strong style={{ fontSize: "0.86rem" }}>Payment Transaction Details &amp; History ({transactions.length})</strong>
                  {transactions.length === 0 ? (
                    <p style={{ margin: "4px 0 0 0", fontSize: "0.8rem", color: "var(--ag-text-muted)" }}>
                      No payment transactions recorded on this booking yet.
                    </p>
                  ) : (
                    <div className="agency-table-wrap" style={{ marginTop: 6 }}>
                      <table className="agency-table">
                        <thead>
                          <tr>
                            <th>Reference / UTR</th>
                            <th>Method</th>
                            <th>Amount</th>
                            <th>Status</th>
                            <th>Verification</th>
                          </tr>
                        </thead>
                        <tbody>
                          {transactions.map((tx) => {
                            const txDisplayStatus = mapTransactionStatusDisplayLabel(tx.status);
                            return (
                              <tr key={tx.id}>
                                <td>
                                  <code>{tx.transaction_reference || tx.id.slice(0, 8).toUpperCase()}</code>
                                  {tx.installment_id && (
                                    <div style={{ marginTop: 4 }}>
                                      <ShortId id={tx.installment_id} prefix="Inst:" titlePrefix="Installment UUID" />
                                    </div>
                                  )}
                                </td>
                                <td>{tx.payment_method}</td>
                                <td><strong>{formatInrCurrency(tx.amount)}</strong></td>
                                <td>
                                  <span className={`agency-badge ${getBadgeToneClass(txDisplayStatus)}`}>
                                    {txDisplayStatus}
                                  </span>
                                </td>
                                <td className="ag-meta">
                                  {tx.verified_at ? new Date(tx.verified_at).toLocaleString() : "Awaiting finance verification"}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>

                <div>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                    <strong style={{ fontSize: "0.86rem" }}>Sale Agreement Document</strong>
                    {agreementDocText && (
                      <button
                        type="button"
                        className="agency-btn-secondary agency-btn-sm"
                        onClick={() =>
                          downloadAgreementTextDocument(
                            `sale-agreement-${req.id.slice(0, 8)}.txt`,
                            agreementDocText
                          )
                        }
                      >
                        Download Agreement
                      </button>
                    )}
                  </div>
                  {agreementDocText ? (
                    <pre
                      style={{
                        margin: "6px 0 0 0",
                        padding: 10,
                        borderRadius: 8,
                        background: "var(--ag-surface-2)",
                        border: "1px solid var(--ag-border-subtle)",
                        color: "var(--ag-text-body)",
                        fontSize: "0.78rem",
                        whiteSpace: "pre-wrap",
                        maxHeight: 160,
                        overflowY: "auto",
                      }}
                    >
                      {agreementDocText}
                    </pre>
                  ) : (
                    <p style={{ margin: "4px 0 0 0", fontSize: "0.8rem", color: "var(--ag-text-muted)" }}>
                      Agreement document will appear here once prepared and shared by the company.
                    </p>
                  )}
                </div>
              </div>
              <div className="agency-modal-foot">
                {req.agreementStatus === "Signed" && (
                  <div className="agency-signed-pill" style={{ marginRight: "auto" }}>
                    <CheckCircleIcon size={15} style={{ flexShrink: 0, marginTop: 1 }} />
                    <span>
                      Signed{req.customerSignedName ? ` by ${req.customerSignedName}` : ""}
                      {req.customerSignedAt ? ` on ${formatIstDateTime(req.customerSignedAt)}` : ""}
                    </span>
                  </div>
                )}
                {isSale && req.status === "Approved" && req.agreementStatus !== "Signed" && (
                  <button
                    type="button"
                    className="agency-btn-action"
                    onClick={() => openSignDrawer(req)}
                  >
                    Sign Agreement
                  </button>
                )}
                {isSale &&
                  (req.status === "Approved" || req.status === "Confirmed") &&
                  req.agreementStatus === "Signed" &&
                  (!progress || progress.remainingBalance > 0) &&
                  req.paymentStatus !== "Verified Paid" &&
                  req.paymentStatus !== "Fully Paid" && (() => {
                    const isTokenSettled =
                      Boolean(
                        progress &&
                        progress.isTokenConfirmed &&
                        progress.confirmedToken !== null &&
                        progress.totalPaid >= progress.confirmedToken
                      );
                    return (
                      <button
                        type="button"
                        className="agency-btn-action"
                        onClick={() =>
                          openPaymentDrawer(req, {
                            amountOverride: isTokenSettled ? "" : tokenState.confirmedAmount || "",
                          })
                        }
                      >
                        {isTokenSettled ? "Pay Remaining / Installment" : "Upload Payment Evidence"}
                      </button>
                    );
                  })()}
                <button type="button" className="agency-btn-secondary" onClick={() => setDetailReqId(null)}>
                  Close
                </button>
              </div>
            </div>
          </div>
        );
      })()}

      {/* STEP 3: Centered dialog for Agreement Signing & Payment Evidence (No Manual UUID Typing) */}
      {activeActionDrawer && (() => {
        const req = recentRequests.find((r) => r.id === activeActionDrawer.reqId);
        if (!req) return null;
        const activeSummary = req.confirmedBookingId
          ? paymentSummariesByBookingId[req.confirmedBookingId]
          : undefined;
        const tokenState = resolveSaleTokenDisplayState(req, activeSummary);
        const progress = resolveSalePaymentProgressSummary(req, activeSummary);
        const isSigned = req.agreementStatus === "Signed";
        const isPrepared = req.agreementStatus === "Prepared" || isSigned || Boolean(req.agreementText);

        // Live inline validation for Payment Evidence drawer
        const payValidation = validateTokenPaymentSubmission({
          request: req,
          amount: payAmount,
          reference: payRef,
          existingTransactions: activeSummary?.payments,
        });
        const instValidation = selectedInstallment
          ? validateSelectedInstallmentPayment({
            selectedInstallment,
            amount: Number(payAmount),
            installmentId: payInstallmentId,
          })
          : { ok: true as const };

        const payAmountError =
          !payAmount.trim()
            ? null
            : !Number.isFinite(Number(payAmount)) || Number(payAmount) <= 0
              ? "Amount must be a positive number."
              : progress.hasAuthoritativeSummary && Number(payAmount) > progress.remainingBalance
                ? `Amount cannot exceed remaining balance (${formatInrCurrency(progress.remainingBalance)}).`
                : !instValidation.ok
                  ? instValidation.error
                  : null;
        const payUtrError = payRef.trim() ? null : "Transaction reference / UTR is required.";
        const canSubmitPayment =
          !busy &&
          Boolean(payAmount.trim()) &&
          payValidation.ok &&
          instValidation.ok &&
          !payAmountError &&
          paymentConfirmed;

        const signReason = busy
          ? "Recording signature..."
          : !isPrepared
            ? "Waiting for the listing company to prepare agreement terms."
            : !customerSignedName.trim()
              ? "Enter customer legal full name to continue."
              : !signConfirmed
                ? "Tick the confirmation checkbox to continue."
                : null;

        const payReason = busy
          ? "Submitting payment proof..."
          : !payAmount.trim() || payAmountError
            ? payAmountError || "Enter a positive payment amount to continue."
            : !payRef.trim()
              ? "Enter Transaction Reference / UTR to continue."
              : !payValidation.ok
                ? payValidation.error
                : !paymentConfirmed
                  ? "Tick the confirmation checkbox to continue."
                  : null;

        return (
          <div
            className="agency-drawer-backdrop"
            role="presentation"
            onClick={() => !busy && setActiveActionDrawer(null)}
          >
            <div
              className="agency-drawer"
              role="dialog"
              aria-modal="true"
              aria-label={
                activeActionDrawer.type === "sign"
                  ? "Sign Sale Booking Agreement"
                  : "Upload Payment Evidence"
              }
              onClick={(e) => e.stopPropagation()}
            >
              <div className="agency-modal-head">
                <div className="ag-dialog-title">
                  <span
                    className={`ag-dialog-icon ${activeActionDrawer.type === "sign" ? "" : "is-success"}`}
                    aria-hidden="true"
                  >
                    {activeActionDrawer.type === "sign" ? (
                      <FileSignatureIcon size={18} />
                    ) : (
                      <UploadIcon size={18} />
                    )}
                  </span>
                  <div style={{ minWidth: 0 }}>
                    <h3>
                      {activeActionDrawer.type === "sign"
                        ? "Sign Sale Booking Agreement"
                        : "Upload Payment Evidence"}
                    </h3>
                    <p className="agency-card-desc">
                      {req.propertyName} · Client: {req.leadName || "Buyer"}
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  className="agency-toggle-btn"
                  aria-label="Close dialog"
                  onClick={() => !busy && setActiveActionDrawer(null)}
                >
                  <XIcon size={18} />
                </button>
              </div>

              {activeActionDrawer.type === "sign" ? (
                <form onSubmit={handleSignSaleAgreement}>
                  <div className="agency-modal-body">
                    {modalError && (
                      <div className="agency-login-alert" role="alert">
                        <AlertCircleIcon size={16} />
                        <span>{modalError}</span>
                      </div>
                    )}

                    <div className="agency-drawer-summary-banner">
                      <div className="ag-dialog-summary-top">
                        <ShortId id={req.id} prefix="Request:" titlePrefix="Sale Booking Request UUID" />
                        <span className={`agency-badge ${getBadgeToneClass(req.agreementStatus)}`}>
                          {resolveSaleAgreementDisplayStatus(req.agreementStatus)}
                        </span>
                      </div>
                      <dl className="ag-dialog-facts">
                        <div>
                          <dt>Property</dt>
                          <dd>{req.propertyName}</dd>
                        </div>
                        <div>
                          <dt>Buyer</dt>
                          <dd>{req.leadName || "Buyer"}</dd>
                        </div>
                        <div>
                          <dt>Property price</dt>
                          <dd>{formatInrCurrency(progress.propertyPrice)}</dd>
                        </div>
                        <div>
                          <dt>Confirmed token</dt>
                          <dd>
                            {tokenState.isConfirmed && tokenState.confirmedAmount
                              ? formatInrCurrency(tokenState.confirmedAmount)
                              : "Pending approval"}
                          </dd>
                        </div>
                      </dl>
                      {req.agreementText && (
                        <div className="ag-dialog-doc-actions">
                          <button
                            type="button"
                            className="agency-mini-btn"
                            onClick={() => {
                              setActiveActionDrawer(null);
                              setDetailReqId(req.id);
                            }}
                          >
                            <FileTextIcon size={13} />
                            Read agreement terms
                          </button>
                          <button
                            type="button"
                            className="agency-mini-btn"
                            onClick={() =>
                              downloadAgreementTextDocument(
                                `sale-agreement-${req.id.slice(0, 8)}.txt`,
                                req.agreementText || ""
                              )
                            }
                          >
                            Download copy
                          </button>
                        </div>
                      )}
                    </div>

                    {isSigned ? (
                      <div className="agency-signed-pill" style={{ padding: "12px 14px", fontSize: "0.84rem" }}>
                        <CheckCircleIcon size={18} style={{ flexShrink: 0, marginTop: 2 }} />
                        <div>
                          <div style={{ fontWeight: 700 }}>Sale Agreement Signed</div>
                          <div>
                            Signed by <strong>{req.customerSignedName || "Buyer"}</strong>
                            {req.customerSignedAt ? ` on ${formatIstDateTime(req.customerSignedAt)}` : ""}.
                          </div>
                          <div style={{ marginTop: 4, fontSize: "0.76rem", opacity: 0.9 }}>
                            You can now proceed to upload token or installment payment evidence.
                          </div>
                        </div>
                      </div>
                    ) : (
                      <>
                        {!isPrepared && (
                          <div className="ag-note is-warning" role="status">
                            <AlertCircleIcon size={16} />
                            <span>Agreement terms are awaiting preparation by company staff before buyer signing.</span>
                          </div>
                        )}
                        {isPrepared && !req.agreementText && (
                          <div className="ag-note" role="status">
                            <AlertCircleIcon size={16} />
                            <span>
                              The agreement text is not available in this portal. Ask the company for a copy so the
                              buyer can review the terms before signing.
                            </span>
                          </div>
                        )}
                        <div className="agency-form-group">
                          <label htmlFor="agency-sign-customer-name">Customer legal full name *</label>
                          <input
                            id="agency-sign-customer-name"
                            type="text"
                            className="agency-booking-control"
                            placeholder="Enter buyer's full legal name"
                            value={customerSignedName}
                            onChange={(e) => setCustomerSignedName(e.target.value)}
                            autoComplete="off"
                            required
                          />
                          <span className="agency-disabled-hint">
                            Type the name exactly as it should appear on the signed agreement.
                          </span>
                        </div>
                        <label className="ag-confirm">
                          <input
                            type="checkbox"
                            checked={signConfirmed}
                            onChange={(e) => setSignConfirmed(e.target.checked)}
                          />
                          <span>I confirm the buyer reviewed the terms and authorized submitting this legal signature.</span>
                        </label>
                      </>
                    )}
                  </div>

                  <div className="agency-modal-foot ag-dialog-foot">
                    <span className="agency-disabled-hint ag-dialog-foot-hint" role="status">
                      {!isSigned && signReason ? signReason : ""}
                    </span>
                    <div className="ag-dialog-foot-actions">
                      <button
                        type="button"
                        className="agency-btn-secondary"
                        disabled={busy}
                        onClick={() => setActiveActionDrawer(null)}
                      >
                        {isSigned ? "Close" : "Cancel"}
                      </button>
                      {!isSigned && (
                        <button
                          type="submit"
                          className="agency-btn-action"
                          disabled={busy || !isPrepared || !customerSignedName.trim() || !signConfirmed}
                        >
                          {busy ? "Recording signature…" : "Confirm & sign agreement"}
                        </button>
                      )}
                    </div>
                  </div>
                </form>
              ) : (
                <form onSubmit={handleUploadPaymentEvidence}>
                  <div className="agency-modal-body">
                    {modalError && (
                      <div className="agency-login-alert" role="alert">
                        <AlertCircleIcon size={16} />
                        <span>{modalError}</span>
                      </div>
                    )}

                    <div className="agency-drawer-summary-banner">
                      {tokenState.isConfirmed &&
                        tokenState.confirmedAmount &&
                        progress.tokenStatusLabel !== "Token Paid" &&
                        progress.overallPaymentStatusLabel !== "Fully Paid" && (
                          <div style={{ padding: "6px 8px", borderRadius: 6, background: "color-mix(in srgb, var(--ag-accent) 10%, transparent)", border: "1px solid color-mix(in srgb, var(--ag-accent) 25%, transparent)", color: "var(--ag-text)", fontSize: "0.78rem", fontWeight: 500 }}>
                            {formatApprovedTokenNotificationMessage(tokenState.confirmedAmount)}
                          </div>
                        )}
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                        <ShortId id={req.id} prefix="Request:" titlePrefix="Sale Booking Request UUID" />
                        {req.confirmedBookingId && (
                          <ShortId id={req.confirmedBookingId} prefix="Booking:" titlePrefix="Confirmed Booking UUID" />
                        )}
                      </div>
                      <div className="agency-payment-mini-grid">
                        <div className="agency-payment-mini-cell">
                          <span className="agency-payment-mini-label">Property Price</span>
                          <span className="agency-payment-mini-val">{formatInrCurrency(progress.propertyPrice)}</span>
                        </div>
                        <div className="agency-payment-mini-cell">
                          <span className="agency-payment-mini-label">Token</span>
                          <span className="agency-payment-mini-val ag-tone-accent">
                            {tokenState.isConfirmed && tokenState.confirmedAmount
                              ? formatInrCurrency(tokenState.confirmedAmount)
                              : tokenState.label}
                          </span>
                        </div>
                        <div className="agency-payment-mini-cell">
                          <span className="agency-payment-mini-label">Total Paid</span>
                          <span className="agency-payment-mini-val ag-tone-success">
                            {formatInrCurrency(progress.totalPaid)}
                          </span>
                        </div>
                        <div className="agency-payment-mini-cell">
                          <span className="agency-payment-mini-label">Remaining Balance</span>
                          <span className="agency-payment-mini-val ag-tone-warning">
                            {formatInrCurrency(progress.remainingBalance)}
                          </span>
                        </div>
                      </div>
                      {req.paymentInstructions && (
                        <div style={{ fontSize: "0.76rem", color: "var(--ag-text-soft)" }}>
                          <strong>Payment Instructions:</strong> {req.paymentInstructions}
                        </div>
                      )}
                    </div>

                    {selectedInstallment && (
                      <div className="agency-installment-lock-banner">
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                          <strong>Paying {selectedInstallment.label}</strong>
                          <button
                            type="button"
                            className="agency-btn-secondary"
                            style={{ padding: "3px 9px", fontSize: "0.73rem", minHeight: 26 }}
                            onClick={handleClearSelectedInstallment}
                          >
                            Clear Lock
                          </button>
                        </div>
                        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", fontSize: "0.74rem", color: "var(--ag-text-soft)" }}>
                          <span><strong>Month:</strong> {selectedInstallment.month}</span>
                          <span><strong>Due:</strong> {selectedInstallment.dueDateFormatted}</span>
                          <ShortId id={selectedInstallment.id} prefix="Inst:" titlePrefix="Installment UUID" />
                        </div>
                      </div>
                    )}

                    <div className="agency-form-group">
                      <label>Amount (₹) *</label>
                      <input
                        type="number"
                        min="1"
                        step="any"
                        className="agency-booking-control"
                        placeholder="e.g. 100000"
                        value={payAmount}
                        onChange={(e) => {
                          if (!selectedInstallment) setPayAmount(e.target.value);
                        }}
                        readOnly={Boolean(selectedInstallment)}
                        required
                      />
                      {payAmountError && <span className="agency-field-error">{payAmountError}</span>}
                    </div>

                    <div className="agency-form-group">
                      <label>Payment Method *</label>
                      <select
                        className="agency-booking-control"
                        value={payMethod}
                        onChange={(e) => setPayMethod(e.target.value)}
                      >
                        <option value="Bank Transfer">Bank Transfer</option>
                        <option value="UPI">UPI</option>
                        <option value="Cheque">Cheque</option>
                        <option value="RTGS/NEFT">RTGS/NEFT</option>
                      </select>
                    </div>

                    <div className="agency-form-group">
                      <label>Transaction Reference / UTR *</label>
                      <input
                        type="text"
                        className="agency-booking-control"
                        placeholder="e.g. UTR-HDFC202612018891"
                        value={payRef}
                        onChange={(e) => setPayRef(e.target.value)}
                        required
                      />
                      {(payUtrError || (!payValidation.ok && payValidation.error.toLowerCase().includes("reference"))) && (
                        <span className="agency-field-error">
                          {payUtrError || (!payValidation.ok ? payValidation.error : "")}
                        </span>
                      )}
                    </div>

                    <div className="agency-form-group">
                      <label>Payment Note (Optional)</label>
                      <input
                        type="text"
                        className="agency-booking-control"
                        placeholder="e.g. Token advance or Installment 1"
                        value={payNotes}
                        onChange={(e) => setPayNotes(e.target.value)}
                      />
                    </div>

                    {!selectedInstallment && (
                      <details className="ag-meta">
                        <summary style={{ cursor: "pointer" }}>Advanced: Optional Installment ID</summary>
                        <div style={{ marginTop: 8 }}>
                          <input
                            type="text"
                            className="agency-booking-control"
                            placeholder="Optional Installment ID (if shared by company)"
                            value={payInstallmentId}
                            onChange={(e) => setPayInstallmentId(e.target.value)}
                          />
                        </div>
                      </details>
                    )}

                    <label className="ag-confirm">
                      <input
                        type="checkbox"
                        checked={paymentConfirmed}
                        onChange={(e) => setPaymentConfirmed(e.target.checked)}
                      />
                      <span>I confirm this payment transfer was completed and the UTR/reference above is accurate.</span>
                    </label>
                  </div>

                  <div className="agency-modal-foot ag-dialog-foot">
                    <span className="agency-disabled-hint ag-dialog-foot-hint" role="status">
                      {payReason || ""}
                    </span>
                    <div className="ag-dialog-foot-actions">
                      <button
                        type="button"
                        className="agency-btn-secondary"
                        disabled={busy}
                        onClick={() => setActiveActionDrawer(null)}
                      >
                        Cancel
                      </button>
                      <button
                        type="submit"
                        className="agency-btn-action"
                        disabled={!canSubmitPayment}
                      >
                        {busy ? "Submitting Proof..." : "Submit Payment Evidence"}
                      </button>
                    </div>
                  </div>
                </form>
              )}
            </div>
          </div>
        );
      })()}
    </div>
  );
}
