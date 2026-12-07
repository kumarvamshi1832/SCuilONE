import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { NEW_NOTIFICATIONS_EVENT, compareNewestFirst } from "../../utils/requestOrdering";
import { formatBookingDateTime } from "../../utils/bookingJourney";
import NewRequestTag from "../../components/common/NewRequestTag";
import {
  companyInviteAgency,
  companyListAgencyInvitations,
  companyListConnections,
  companyListAgreementVersions,
  companyCounterproposeAgreement,
  companySignAgreement,
  companyActivateConnection,
  companySuspendConnection,
  companyResumeConnection,
  companyTerminateConnection,
  companyRejectConnection,
  companyUpdatePropertyAccess,
  lookupExistingAgency,
  getRealEstateBusinessProfile,
  updateRealEstateBusinessProfile,
} from "../../services/agencyCollaborationService";
import {
  companyCommissionAction,
  companyConfirmSaleBooking,
  companyCreateCommission,
  companyListAgencyBookingRequests,
  companyListCommissionAuditEntries,
  companyOfferDecision,
  companySaleBookingDecision,
  companyVerifyPayment,
  getCompanyDashboardSummary,
  companyGetCommissionsSummary,
} from "../../services/agencyWorkflowService";
import { apiClient } from "../../services/authService";
import { hasFeaturePermission } from "../../utils/modulePermissions";
import { getBookings } from "../../services/bookingService";
import type { AgencySaleBookingRequestRecord } from "../../types/agencyWorkflow";
import {
  getNotifications,
  markNotificationAsRead,
  type NotificationItem,
} from "../../services/notificationService";
import { getPayments } from "../../services/paymentService";
import {
  createPaymentPlan,
  getCollectionSummary,
  getPaymentPlan,
} from "../../services/paymentPlanService";
import { getProperties } from "../../services/propertyService";
import {
  createAgreementFromRentalBookingRequest,
  decideRentalBookingRequest,
  listRentalAgreements,
  listRentalBookingRequests,
} from "../../services/rentalService";
import {
  calculateAgencyCommissionPreview,
  canCompanyTransitionCommission,
  checkDuplicateCommissionForBooking,
  downloadAgreementTextDocument,
  extractConflictCommissionStatus,
  formatCommissionPaymentMethodLabel,
  formatCommissionRuleSummary,
  formatInrCurrency,
  formatWorkflowApiError,
  getBadgeToneClass,
  getCommissionBadgeToneClass,
  getLocalIsoDate,
  isMarkPaidRequiresApprovalError,
  mapCommissionStatusLabel,
  mapTransactionStatusDisplayLabel,
  matchesCommissionStatusFilter,
  parseCommissionAuditLogEntry,
  parseCommissionPaymentNotes,
  parseCompanyBookingNotificationAmounts,
  readCompanyCommissionCache,
  resolveAgencyBookingDisplayStatus,
  resolveAgreementCommissionRule,
  resolveCommissionApprovalAndPaymentStates,
  resolveConnectionAgreementDisplayStatus,
  resolveSaleAgreementDisplayStatus,
  roundMoney2,
  sortTrackedCommissionsNewestFirst,
  summarizeInstallmentPlanMetrics,
  upsertTrackedCompanyCommission,
  reconcileTrackedCommissionsWithServer,
  validateCommissionPaymentSubmission,
  writeCompanyCommissionCache,
  type CommissionPaymentMethod,
  type CommissionRuleLike,
  type SharedCompanyBookingDecision,
  type TrackedCompanyCommissionEntry,
} from "../../utils/agencyCollaborationView";
import type { Property } from "../../types/property";
import type { Booking } from "../../types/booking";
import type { Payment } from "../../types/payment";
import type {
  CollectionSummary,
  InstallmentCreate,
  PaymentPlan,
} from "../../types/paymentPlan";
import type { RentalAgreement } from "../../types/rental";
import type { RentalBookingRequest } from "../../types/rentalBookingRequest";
import type {
  AgencyInvitationItem,
  CompanyAgencyConnection,
  AgencyAgreementVersion,
  RealEstateBusinessProfileResponse,
} from "../../types/agency";
import type {
  CompanyDashboardSummary,
  CompanyCommissionsSummaryResponse,
} from "../../types/agencyWorkflow";
import {
  BuildingIcon,
  PlusIcon,
  RefreshIcon,
  AlertCircleIcon,
  CheckCircleIcon,
  FileSignatureIcon,
  XIcon,
  ChevronRightIcon,
} from "../../components/common/SupportPortalIcons";
import "../../components/agency/AgencyLayout.css";
import "./CompanyAgencyCollaboration.css";

const EMPTY_SUMMARY: CompanyDashboardSummary = {
  company_tenant_id: "",
  inventory: {
    total: 0,
    available: 0,
    reserved: 0,
    booked: 0,
    sold: 0,
    booked_or_sold: 0,
    rented_or_leased: 0,
  },
  agencies: {
    active: 0,
    pending: 0,
    suspended: 0,
    terminated: 0,
  },
  bookings: {
    total: 0,
    direct: 0,
    agency_sourced: 0,
  },
  operations_queue: {
    pending_site_visit_approvals: 0,
    pending_offers: 0,
    pending_agency_booking_requests: 0,
    pending_payment_verifications: 0,
    open_company_support_requests: 0,
  },
};

function normalizeSummary(raw: unknown): CompanyDashboardSummary {
  const obj = (raw && typeof raw === "object" ? raw : {}) as Record<string, any>;
  return {
    company_tenant_id: String(obj.company_tenant_id || ""),
    inventory: {
      total: Number(obj.inventory?.total ?? 0),
      available: Number(obj.inventory?.available ?? 0),
      reserved: Number(obj.inventory?.reserved ?? 0),
      booked: Number(obj.inventory?.booked ?? 0),
      sold: Number(obj.inventory?.sold ?? 0),
      booked_or_sold: Number(obj.inventory?.booked_or_sold ?? 0),
      rented_or_leased: Number(obj.inventory?.rented_or_leased ?? 0),
    },
    agencies: {
      active: Number(obj.agencies?.active ?? 0),
      pending: Number(obj.agencies?.pending ?? 0),
      suspended: Number(obj.agencies?.suspended ?? 0),
      terminated: Number(obj.agencies?.terminated ?? 0),
    },
    bookings: {
      total: Number(obj.bookings?.total ?? 0),
      direct: Number(obj.bookings?.direct ?? 0),
      agency_sourced: Number(obj.bookings?.agency_sourced ?? 0),
    },
    operations_queue: {
      pending_site_visit_approvals: Number(obj.operations_queue?.pending_site_visit_approvals ?? 0),
      pending_offers: Number(obj.operations_queue?.pending_offers ?? 0),
      pending_agency_booking_requests: Number(obj.operations_queue?.pending_agency_booking_requests ?? 0),
      pending_payment_verifications: Number(obj.operations_queue?.pending_payment_verifications ?? 0),
      open_company_support_requests: Number(obj.operations_queue?.open_company_support_requests ?? 0),
    },
  };
}

/** Counts shown on the cards, in Indian digit grouping (1,23,456). */
const formatCount = (n: number | null | undefined): string => Number(n ?? 0).toLocaleString("en-IN");

/** Amount still to be paid out to agencies: the API's payable_total, else eligible + approved. */
function commissionPayable(c: CompanyCommissionsSummaryResponse | null): number {
  if (!c) return 0;
  if (c.payable_total !== undefined && c.payable_total !== null) return Number(c.payable_total) || 0;
  return (Number(c.eligible_total) || 0) + (Number(c.approved_total) || 0);
}

/** A fingerprint of every figure on the overview cards. */
function metricSignature(
  summary: CompanyDashboardSummary | null,
  commissions: CompanyCommissionsSummaryResponse | null
): string | null {
  if (!summary && !commissions) return null;
  return JSON.stringify([
    summary && [summary.agencies, summary.inventory, summary.operations_queue],
    commissions && [
      commissions.total_entries,
      commissions.eligible_total,
      commissions.approved_total,
      commissions.paid_total,
      commissions.eligible_count ?? 0,
      commissions.approved_count ?? 0,
      commissions.paid_count ?? 0,
      commissions.customer_side_entries ?? 0,
    ],
  ]);
}

type BookingDecisionRecord = SharedCompanyBookingDecision;

function getStoredCompanyTenantId(): string {
  const direct =
    sessionStorage.getItem("tenant_id") || localStorage.getItem("tenant_id");
  if (direct) return direct;
  try {
    const tenantRaw =
      sessionStorage.getItem("tenant") || localStorage.getItem("tenant");
    if (tenantRaw) {
      const parsed = JSON.parse(tenantRaw);
      if (parsed?.id) return String(parsed.id);
    }
    const userRaw =
      sessionStorage.getItem("user") || localStorage.getItem("user");
    if (userRaw) {
      const parsed = JSON.parse(userRaw);
      if (parsed?.tenant_id) return String(parsed.tenant_id);
    }
  } catch {
    // Ignore malformed storage entries
  }
  return "";
}

function getBookingDecisionCacheKey(tenantId: string): string {
  return `scuilone_company_booking_decisions_${tenantId}`;
}

function getOfferDecisionCacheKey(tenantId: string): string {
  return `scuilone_company_offer_decisions_${tenantId}`;
}

function readOfferDecisionCache(tenantId: string): Record<string, string> {
  if (!tenantId) return {};
  try {
    const raw = localStorage.getItem(getOfferDecisionCacheKey(tenantId));
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

function writeOfferDecisionCache(
  tenantId: string,
  records: Record<string, string>
): void {
  if (!tenantId) return;
  try {
    localStorage.setItem(getOfferDecisionCacheKey(tenantId), JSON.stringify(records));
  } catch {
    // Ignore storage quota errors cleanly
  }
}

function extractConflictOfferStatus(err: unknown): string | null {
  const detail = (err as any)?.response?.data?.detail;
  if (typeof detail !== "string") return null;
  const decidedMatch = detail.match(/cannot be decided from status\s+'([^']+)'/i);
  if (decidedMatch?.[1]) return decidedMatch[1];
  if (/already\s+countered/i.test(detail) || /status\s+'countered'/i.test(detail)) return "Countered";
  if (/already\s+accepted/i.test(detail) || /status\s+'accepted'/i.test(detail)) return "Accepted";
  if (/already\s+rejected/i.test(detail) || /status\s+'rejected'/i.test(detail)) return "Rejected";
  return null;
}

function readBookingDecisionCache(
  tenantId: string
): Record<string, BookingDecisionRecord> {
  if (!tenantId) return {};
  try {
    const raw = localStorage.getItem(getBookingDecisionCacheKey(tenantId));
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

function writeBookingDecisionCache(
  tenantId: string,
  records: Record<string, BookingDecisionRecord>
): void {
  if (!tenantId) return;
  try {
    localStorage.setItem(
      getBookingDecisionCacheKey(tenantId),
      JSON.stringify(records)
    );
  } catch {
    // Ignore storage quota errors cleanly
  }
}

function extractConflictBookingStatus(err: unknown): string | null {
  const detail = (err as any)?.response?.data?.detail;
  if (typeof detail !== "string") return null;
  const decidedMatch = detail.match(/cannot be decided from status\s+'([^']+)'/i);
  if (decidedMatch?.[1]) return decidedMatch[1];
  if (/already\s+confirmed/i.test(detail)) return "Confirmed";
  return null;
}

function normalizeBookingStatusLabel(status?: string | null): string {
  const raw = String(status || "").trim();
  if (!raw) return "Requested";
  const lower = raw.toLowerCase();
  if (lower === "requested") return "Requested";
  if (lower === "approved") return "Approved";
  if (lower === "rejected") return "Rejected";
  if (lower === "confirmed" || lower === "completed") return "Confirmed";
  return raw;
}

function getBookingBadgeClass(status: string): string {
  const lower = status.toLowerCase();
  if (lower === "approved" || lower === "confirmed") return "active";
  if (lower === "rejected" || lower === "cancelled") return "rejected";
  return "pending";
}

function reconcileBookingDecisionsWithLiveBookings(
  records: Record<string, BookingDecisionRecord>,
  bookings: Booking[]
): Record<string, BookingDecisionRecord> {
  if (!bookings.length) return records;
  const bookingsById = new Map(bookings.map((b) => [b.id, b]));
  const next: Record<string, BookingDecisionRecord> = { ...records };
  for (const [reqId, entry] of Object.entries(records)) {
    if (!entry?.bookingId) continue;
    const live = bookingsById.get(entry.bookingId);
    if (!live) continue;
    const liveStatus = String(live.status || "");
    const baseEnriched: BookingDecisionRecord = {
      ...entry,
      agreedPrice: entry.agreedPrice || (live.agreed_price !== undefined ? String(live.agreed_price) : undefined),
      bookingAmount: entry.bookingAmount || (live.booking_amount !== undefined ? String(live.booking_amount) : undefined),
      holdExpiresAt: entry.holdExpiresAt || live.hold_expires_at || undefined,
    };
    if (liveStatus === "Confirmed" || liveStatus === "Completed") {
      next[reqId] = { ...baseEnriched, status: "Confirmed" };
    } else if (liveStatus === "Cancelled" || liveStatus === "Expired") {
      next[reqId] = { ...baseEnriched, status: "Rejected" };
    } else if (liveStatus === "Pending" && normalizeBookingStatusLabel(entry.status) !== "Confirmed") {
      next[reqId] = { ...baseEnriched, status: "Approved" };
    } else {
      next[reqId] = baseEnriched;
    }
  }
  return next;
}

type CompanyCollabTab =
  | "overview"
  | "connections"
  | "offers"
  | "booking-requests"
  | "commissions"
  | "invitations"
  | "profile";

const VALID_COMPANY_TABS: CompanyCollabTab[] = [
  "overview",
  "connections",
  "offers",
  "booking-requests",
  "commissions",
  "invitations",
  "profile",
];

export default function CompanyAgencyCollaboration() {
  /**
   * Company-side actions are individually permissioned by the backend (display gating only here; the API
   * re-checks every request and answers 403 otherwise):
   *  - agency_connection.manage  invitations, agreements, activate/suspend/resume/terminate/reject, property access
   *  - agency_commission.manage  create / approve / pay / reverse commission entries
   *  - business_profile.update   edit the Real Estate business profile
   *  - buyer_requirement.update  accept / reject / counter agency offers
   *  - booking.update            approve / reject / confirm agency sale bookings
   *  - booking.payment.verify    verify or reject booking payment proof
   */
  const computePerms = () => ({
    manageConnections: hasFeaturePermission("agency_connection.manage"),
    manageCommissions: hasFeaturePermission("agency_commission.manage"),
    updateProfile: hasFeaturePermission("business_profile.update"),
    decideOffers: hasFeaturePermission("buyer_requirement.update"),
    updateBookings: hasFeaturePermission("booking.update"),
    verifyPayments: hasFeaturePermission("booking.payment.verify"),
    viewAudit: hasFeaturePermission("audit.view"),
  });
  const [perms, setPerms] = useState(computePerms);
  useEffect(() => {
    const syncPerms = () => setPerms(computePerms());
    window.addEventListener("agency:auth-changed", syncPerms);
    window.addEventListener("storage", syncPerms);
    return () => {
      window.removeEventListener("agency:auth-changed", syncPerms);
      window.removeEventListener("storage", syncPerms);
    };
  }, []);
  const [searchParams, setSearchParams] = useSearchParams();
  const tabParam = searchParams.get("tab") as CompanyCollabTab | null;
  const recordIdParam = searchParams.get("recordId") || "";

  const [activeTab, setActiveTab] = useState<CompanyCollabTab>(() =>
    tabParam && VALID_COMPANY_TABS.includes(tabParam) ? tabParam : "overview"
  );

  useEffect(() => {
    if (tabParam && VALID_COMPANY_TABS.includes(tabParam)) {
      setActiveTab(tabParam);
    }
  }, [tabParam]);

  const [summary, setSummary] = useState<CompanyDashboardSummary>(EMPTY_SUMMARY);
  const [commissions, setCommissions] = useState<CompanyCommissionsSummaryResponse | null>(null);
  const [connections, setConnections] = useState<CompanyAgencyConnection[]>([]);
  const [invitations, setInvitations] = useState<AgencyInvitationItem[]>([]);
  const [businessProfile, setBusinessProfile] = useState<RealEstateBusinessProfileResponse | null>(null);
  const [tenantNotifications, setTenantNotifications] = useState<NotificationItem[]>([]);
  /** Agency booking requests from the server (null until loaded, or if the list could not be loaded). */
  const [serverBookingRequests, setServerBookingRequests] = useState<AgencySaleBookingRequestRecord[] | null>(null);
  const [tenantOffers, setTenantOffers] = useState<any[]>([]);
  const [tenantProperties, setTenantProperties] = useState<Property[]>([]);
  const [tenantBookings, setTenantBookings] = useState<Booking[]>([]);
  const [paymentProofsByBookingId, setPaymentProofsByBookingId] = useState<Record<string, Payment[]>>({});
  const [paymentPlansByBookingId, setPaymentPlansByBookingId] = useState<Record<string, PaymentPlan | null>>({});
  const [collectionsByBookingId, setCollectionsByBookingId] = useState<Record<string, CollectionSummary | null>>({});
  const [tenantRentalRequests, setTenantRentalRequests] = useState<RentalBookingRequest[]>([]);
  const [tenantRentalAgreements, setTenantRentalAgreements] = useState<RentalAgreement[]>([]);

  // Inline Create Installment Schedule form inside Booking Review Modal
  const [showCreatePlanForm, setShowCreatePlanForm] = useState(false);
  const [planDraftRows, setPlanDraftRows] = useState<
    Array<{ name: string; amount: string; due_date: string; notes: string }>
  >([]);
  const [planDraftNotes, setPlanDraftNotes] = useState("");
  const [planError, setPlanError] = useState<string | null>(null);
  const [savingPlan, setSavingPlan] = useState(false);
  const [loadingPlanBookingId, setLoadingPlanBookingId] = useState<string | null>(null);

  // Offer / Booking Request Decision state
  const [offerActionId, setOfferActionId] = useState<string | null>(null);
  const [offerDecisionType, setOfferDecisionType] = useState<"Accept" | "Reject" | "Counteroffer">("Accept");
  const [offerCounterPrice, setOfferCounterPrice] = useState("");
  const [offerNotes, setOfferNotes] = useState("");
  const [decidedOfferStatuses, setDecidedOfferStatuses] = useState<Record<string, string>>(() =>
    readOfferDecisionCache(getStoredCompanyTenantId())
  );

  const [bookingActionId, setBookingActionId] = useState<string | null>(null);
  const [bookingDecisionType, setBookingDecisionType] = useState<"Approve" | "Reject">("Approve");
  const [bookingAgreedPrice, setBookingAgreedPrice] = useState("");
  const [bookingTokenAmount, setBookingTokenAmount] = useState("");
  const [bookingHoldHours, setBookingHoldHours] = useState("48");
  const [bookingInstructions, setBookingInstructions] = useState("");
  const [bookingAgreementText, setBookingAgreementText] = useState("");
  const [bookingCompanyNotes, setBookingCompanyNotes] = useState("");
  const [bookingRejectReason, setBookingRejectReason] = useState("");
  const [bookingDecisionConfirmed, setBookingDecisionConfirmed] = useState(false);
  const [reviewBookingReqId, setReviewBookingReqId] = useState<string | null>(null);
  const [decidedBookingStatuses, setDecidedBookingStatuses] = useState<
    Record<string, BookingDecisionRecord>
  >(() => readBookingDecisionCache(getStoredCompanyTenantId()));
  const [verifyPaymentId, setVerifyPaymentId] = useState("");
  const [verifyPaymentNotes, setVerifyPaymentNotes] = useState("");
  const [confirmBookingRequestId, setConfirmBookingRequestId] = useState("");

  // Explicit Confirmation Modals & Modal Error
  const [modalError, setModalError] = useState<string | null>(null);
  const [connActionModal, setConnActionModal] = useState<{
    connId: string;
    connName: string;
    action: "activate" | "suspend" | "resume" | "terminate" | "reject";
  } | null>(null);
  const [connActionReason, setConnActionReason] = useState("");
  const [companySignConfirmed, setCompanySignConfirmed] = useState(false);
  const [paymentConfirmModal, setPaymentConfirmModal] = useState<{
    paymentId: string;
    decision: "Verify" | "Reject";
    bookingId?: string;
    amount?: string | number;
    method?: string;
    reference?: string | null;
  } | null>(null);
  const [paymentConfirmNotes, setPaymentConfirmNotes] = useState("");
  const [confirmBookingTarget, setConfirmBookingTarget] = useState<{
    reqId: string;
    bookingId?: string | null;
    propertyLabel: string;
    buyerLabel: string;
    agreedPrice?: string;
    bookingAmount?: string;
    verifiedPaid: number;
    agreementStatusLabel: string;
  } | null>(null);
  const [rentalDecisionTarget, setRentalDecisionTarget] = useState<{
    req: RentalBookingRequest;
    decision: "Approve" | "Reject";
  } | null>(null);
  const [rentalDecisionReason, setRentalDecisionReason] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  // False until the summary endpoint has answered, so cards show "—" instead of misleading zeros.
  const [summaryReady, setSummaryReady] = useState(false);
  const [offersLoadFailed, setOffersLoadFailed] = useState(false);
  const loadInFlightRef = useRef(false);
  const commActionLockRef = useRef(false);
  // Fingerprint of the card figures at the last read; a change means the lists are out of date.
  const metricSignatureRef = useRef<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  /** Surface a clear message when an action is attempted without the backend permission that guards it. */
  const denyAction = (what: string) => {
    const message = `You do not have permission to ${what}.`;
    setError(message);
    setModalError(message);
  };
  const [createdOnboardUrl, setCreatedOnboardUrl] = useState<string | null>(null);

  // Invite modal
  const [showInviteModal, setShowInviteModal] = useState(false);
  const [agencyName, setAgencyName] = useState("");
  const [contactName, setContactName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [canSale, setCanSale] = useState(true);
  const [canRent, setCanRent] = useState(true);
  const [canLease, setCanLease] = useState(false);
  const [sharingScope, setSharingScope] = useState<"all_eligible" | "selected_properties">("all_eligible");
  const [saleStructure, setSaleStructure] = useState<"percentage" | "fixed">("percentage");
  const [salePct, setSalePct] = useState("");
  const [rentStructure, setRentStructure] = useState<"one_month_rent" | "percentage" | "fixed">("one_month_rent");
  const [rentRuleValue, setRentRuleValue] = useState("1");
  const [leaseStructure, setLeaseStructure] = useState<"percentage" | "fixed" | "one_month_rent">("percentage");
  const [leaseRuleValue, setLeaseRuleValue] = useState("");
  const [inviteCalcBasis, setInviteCalcBasis] = useState("agreed_transaction_value");
  const [inviteTriggerEvent, setInviteTriggerEvent] = useState("booking_confirmed");
  const [inviteEligibility, setInviteEligibility] = useState("Verified booking and signed agreement");
  const [inviteDueDays, setInviteDueDays] = useState("15");
  const [inviteTaxTerms, setInviteTaxTerms] = useState("");
  const [lookupResult, setLookupResult] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Agreement modal
  const [selectedConn, setSelectedConn] = useState<CompanyAgencyConnection | null>(null);
  const [versions, setVersions] = useState<AgencyAgreementVersion[]>([]);
  const [loadingVersions, setLoadingVersions] = useState(false);
  const [signatureName, setSignatureName] = useState("");
  const [counterMode, setCounterMode] = useState(false);
  const [counterSummary, setCounterSummary] = useState("");
  const [counterSaleStructure, setCounterSaleStructure] = useState<"percentage" | "fixed">("percentage");
  const [counterSalePct, setCounterSalePct] = useState("");
  const [counterRentStructure, setCounterRentStructure] = useState<"one_month_rent" | "percentage" | "fixed">("one_month_rent");
  const [counterRentVal, setCounterRentVal] = useState("");
  const [counterLeaseStructure, setCounterLeaseStructure] = useState<"percentage" | "fixed" | "one_month_rent">("percentage");
  const [counterLeaseVal, setCounterLeaseVal] = useState("");
  const [counterCalcBasis, setCounterCalcBasis] = useState("agreed_transaction_value");
  const [counterEligibility, setCounterEligibility] = useState("Verified booking and signed agreement");
  const [counterTriggerEvent, setCounterTriggerEvent] = useState("booking_confirmed");
  const [counterDueDays, setCounterDueDays] = useState("15");
  const [counterTaxTerms, setCounterTaxTerms] = useState("");

  // Company Agency Commission Management state (separate ledger from booking token/installments)
  const [trackedCommissions, setTrackedCommissions] = useState<TrackedCompanyCommissionEntry[]>(() =>
    readCompanyCommissionCache(getStoredCompanyTenantId())
  );
  const [commissionVersionsByConnId, setCommissionVersionsByConnId] = useState<
    Record<string, AgencyAgreementVersion[]>
  >({});
  const [loadingCommVersions, setLoadingCommVersions] = useState(false);
  const [commConnId, setCommConnId] = useState("");
  const [commTxType, setCommTxType] = useState<"Sale" | "Rent" | "Lease">("Sale");
  const [commBookingId, setCommBookingId] = useState("");
  const [commRentalId, setCommRentalId] = useState("");
  const [commTxValue, setCommTxValue] = useState("");
  const [commMonthlyRent, setCommMonthlyRent] = useState("");
  const [commTaxDeduction, setCommTaxDeduction] = useState("0");
  const [commOtherDeductions, setCommOtherDeductions] = useState("0");
  const [commCalcNotes, setCommCalcNotes] = useState("");
  const [commStatusFilter, setCommStatusFilter] = useState<
    "all" | "Eligible" | "Approved" | "Paid" | "Reversed" | "Unsynced"
  >("all");
  const [commAgencyFilter, setCommAgencyFilter] = useState("all");
  const [commApproveTarget, setCommApproveTarget] = useState<TrackedCompanyCommissionEntry | null>(null);
  const [commApproveNotes, setCommApproveNotes] = useState("");
  const [commPayTarget, setCommPayTarget] = useState<TrackedCompanyCommissionEntry | null>(null);
  const [commPayAmount, setCommPayAmount] = useState("");
  const [commPayMethod, setCommPayMethod] = useState<CommissionPaymentMethod>("bank_transfer");
  const [commPayDate, setCommPayDate] = useState(() => getLocalIsoDate());
  const [commPayReference, setCommPayReference] = useState("");
  const [commPayNotes, setCommPayNotes] = useState("");
  const [commPayConfirmed, setCommPayConfirmed] = useState(false);
  const [commReverseTarget, setCommReverseTarget] = useState<TrackedCompanyCommissionEntry | null>(null);
  const [commReverseNotes, setCommReverseNotes] = useState("");

  // Business Profile form
  const [reraNo, setReraNo] = useState("");
  const [city, setCity] = useState("");
  const [stateVal, setStateVal] = useState("");

  /**
   * Loads everything on this page. `silent` is for background refreshes: no full-page loading
   * state, no error banner, and a request that fails keeps the data already on screen.
   */
  const loadAll = async (opts?: { silent?: boolean }) => {
    const silent = Boolean(opts?.silent);
    if (silent && loadInFlightRef.current) return; // a manual Refresh always runs
    loadInFlightRef.current = true;
    if (!silent) {
      setLoading(true);
      setError(null);
    }
    try {
      const [bpRes, sumRes, connsRes, invsRes, commRes, auditRes, notifRes, propsRes, offersRes, bookingsRes, rentalReqsRes, rentalAgsRes, saleReqsRes] = await Promise.allSettled([
        getRealEstateBusinessProfile(),
        getCompanyDashboardSummary(),
        companyListConnections(),
        companyListAgencyInvitations(),
        companyGetCommissionsSummary(),
        hasFeaturePermission("audit.view")
          ? companyListCommissionAuditEntries(100)
          : Promise.resolve([]),
        getNotifications(100, 0),
        getProperties({ limit: 100 }),
        apiClient.get("/api/v1/property-offers/"),
        getBookings({ limit: 100 }),
        listRentalBookingRequests().catch(() => [] as RentalBookingRequest[]),
        listRentalAgreements().catch(() => [] as RentalAgreement[]),
        companyListAgencyBookingRequests(),
      ]);

      const errors: string[] = [];
      let resolvedCompanyTenantId = getStoredCompanyTenantId();
      let loadedSummary: CompanyDashboardSummary | null = null;

      if (bpRes.status === "fulfilled" && bpRes.value) {
        setBusinessProfile(bpRes.value);
        if (bpRes.value.tenant_id) {
          resolvedCompanyTenantId = bpRes.value.tenant_id;
        }
        if (bpRes.value.profile) {
          setReraNo(bpRes.value.profile.rera_registration_number || "");
          setCity(bpRes.value.profile.city || "");
          setStateVal(bpRes.value.profile.state || "");
        }
      } else if (bpRes.status === "rejected") {
        setBusinessProfile(null);
      }

      if (sumRes.status === "fulfilled" && sumRes.value) {
        const normalized = normalizeSummary(sumRes.value);
        setSummary(normalized);
        setSummaryReady(true);
        loadedSummary = normalized;
        if (normalized.company_tenant_id) {
          resolvedCompanyTenantId = normalized.company_tenant_id;
        }
      } else if (!silent) {
        // Zeros would read as real figures, so the cards show "—" until the numbers load.
        setSummary(EMPTY_SUMMARY);
        setSummaryReady(false);
        const detail = sumRes.status === "rejected" ? (sumRes.reason as any)?.response?.data?.detail : null;
        errors.push(
          typeof detail === "string" && detail
            ? detail
            : "Agency dashboard figures could not be loaded. Use Refresh to try again."
        );
      }

      const liveBookings =
        bookingsRes.status === "fulfilled" && Array.isArray(bookingsRes.value)
          ? bookingsRes.value
          : [];
      setTenantBookings(liveBookings);

      const cachedDecisions = readBookingDecisionCache(resolvedCompanyTenantId);
      const mergedDecisions: Record<string, BookingDecisionRecord> = { ...cachedDecisions, ...decidedBookingStatuses };
      // The server's booking requests are the source of truth for status, booking link and terms;
      // the local cache only fills what the server does not return (e.g. agreement text).
      const serverRequests =
        saleReqsRes.status === "fulfilled" && Array.isArray(saleReqsRes.value) ? saleReqsRes.value : null;
      setServerBookingRequests(serverRequests);
      for (const row of serverRequests || []) {
        const prev = mergedDecisions[row.id];
        mergedDecisions[row.id] = {
          ...(prev || {}),
          status: row.status,
          bookingId: row.booking_id ?? prev?.bookingId ?? null,
          agreedPrice: row.agreed_price ?? prev?.agreedPrice ?? null,
          bookingAmount: row.confirmed_booking_amount ?? prev?.bookingAmount ?? null,
          holdExpiresAt: row.hold_expires_at ?? prev?.holdExpiresAt ?? null,
          paymentInstructions: row.payment_instructions ?? prev?.paymentInstructions ?? null,
          agreementStatus: row.agreement_status || prev?.agreementStatus || null,
          rejectionReason: row.rejection_reason ?? prev?.rejectionReason ?? null,
        };
      }
      const reconciledDecisions = reconcileBookingDecisionsWithLiveBookings(mergedDecisions, liveBookings);
      setDecidedBookingStatuses(reconciledDecisions);
      if (resolvedCompanyTenantId) {
        writeBookingDecisionCache(resolvedCompanyTenantId, reconciledDecisions);
      }
      try {
        const rawShared = localStorage.getItem("scuilone_shared_booking_decisions");
        const shared = rawShared ? JSON.parse(rawShared) : {};
        localStorage.setItem(
          "scuilone_shared_booking_decisions",
          JSON.stringify({ ...shared, ...reconciledDecisions })
        );
      } catch {
        // Ignore
      }

      const trackedBookingIds = new Set(
        Object.values(reconciledDecisions)
          .map((d) => d?.bookingId)
          .filter(Boolean) as string[]
      );
      const candidateBookings = liveBookings
        .filter(
          (b) =>
            trackedBookingIds.has(b.id) ||
            b.status === "Pending" ||
            b.status === "Confirmed" ||
            b.status === "Completed"
        )
        .slice(0, 25);
      if (candidateBookings.length > 0) {
        const proofEntries = await Promise.all(
          candidateBookings.map(async (b) => {
            const shouldLoadCollection =
              trackedBookingIds.has(b.id) || b.payment_preference === "Installments";
            const [list, collectionSummary, plan] = await Promise.all([
              getPayments(b.id, undefined, 0, 50).catch(() => [] as Payment[]),
              shouldLoadCollection
                ? getCollectionSummary(b.id).catch(() => null)
                : Promise.resolve(null),
              b.payment_preference === "Installments"
                ? getPaymentPlan(b.id).catch(() => null)
                : Promise.resolve(null),
            ]);
            return [b.id, list, collectionSummary, plan] as const;
          })
        );
        const nextProofs: Record<string, Payment[]> = {};
        const nextCollections: Record<string, CollectionSummary | null> = {};
        const nextPlans: Record<string, PaymentPlan | null> = {};
        for (const [bId, list, coll, plan] of proofEntries) {
          nextProofs[bId] = list;
          if (coll) nextCollections[bId] = coll;
          if (plan !== undefined) nextPlans[bId] = plan;
        }
        setPaymentProofsByBookingId(nextProofs);
        setCollectionsByBookingId(nextCollections);
        setPaymentPlansByBookingId(nextPlans);
      } else {
        setPaymentProofsByBookingId({});
        setCollectionsByBookingId({});
        setPaymentPlansByBookingId({});
      }

      if (rentalReqsRes.status === "fulfilled" && Array.isArray(rentalReqsRes.value)) {
        setTenantRentalRequests(rentalReqsRes.value);
      } else if (!silent) {
        setTenantRentalRequests([]);
      }

      if (rentalAgsRes.status === "fulfilled" && Array.isArray(rentalAgsRes.value)) {
        setTenantRentalAgreements(rentalAgsRes.value);
      } else if (!silent) {
        setTenantRentalAgreements([]);
      }

      const loadedConnections =
        connsRes.status === "fulfilled" && Array.isArray(connsRes.value?.items)
          ? connsRes.value.items
          : [];
      if (connsRes.status === "fulfilled" && Array.isArray(connsRes.value?.items)) {
        setConnections(loadedConnections);
      } else if (!silent) {
        setConnections([]);
      }

      if (invsRes.status === "fulfilled" && Array.isArray(invsRes.value?.items)) {
        setInvitations(invsRes.value.items);
      } else if (!silent) {
        setInvitations([]);
      }

      const recoveredAuditLogs =
        auditRes.status === "fulfilled" && Array.isArray(auditRes.value)
          ? auditRes.value
          : [];
      const agencyConnsLookup = new Map<string, CompanyAgencyConnection[]>();
      for (const c of loadedConnections) {
        if (!c.agency_id) continue;
        const list = agencyConnsLookup.get(c.agency_id) || [];
        list.push(c);
        agencyConnsLookup.set(c.agency_id, list);
      }

      if ((commRes.status === "fulfilled" && commRes.value) || recoveredAuditLogs.length > 0) {
        if (commRes.status === "fulfilled" && commRes.value) {
          setCommissions(commRes.value);
        }
        if (
          resolvedCompanyTenantId ||
          (commRes.status === "fulfilled" && Array.isArray(commRes.value?.items)) ||
          recoveredAuditLogs.length > 0
        ) {
          // Only this workspace's own cache: the unscoped "default" bucket may hold another
          // company's entries on a shared browser, so it is never merged into a tenant's ledger.
          const cachedCommissions = readCompanyCommissionCache(resolvedCompanyTenantId);
          const serverItems =
            commRes.status === "fulfilled" && Array.isArray(commRes.value?.items)
              ? commRes.value.items
              : null;
          setTrackedCommissions((prev) => {
            let merged: TrackedCompanyCommissionEntry[] = [];
            for (const entry of cachedCommissions) {
              merged = upsertTrackedCompanyCommission(merged, entry);
            }
            for (const entry of prev) {
              merged = upsertTrackedCompanyCommission(merged, entry);
            }
            if (serverItems) {
              // The server listed every entry: it is the ledger, with live statuses.
              const reconciled = reconcileTrackedCommissionsWithServer(merged, serverItems).map((entry) => {
                if (entry.agency_name || !entry.agency_id) return entry;
                const conns = agencyConnsLookup.get(entry.agency_id) || [];
                const conn =
                  (entry.connection_id ? conns.find((c) => c.id === entry.connection_id) : undefined) ||
                  conns.find((c) => c.status === "Active") ||
                  conns[0];
                return conn ? { ...entry, agency_name: conn.agency_name || conn.agency_code || null } : entry;
              });
              if (resolvedCompanyTenantId) {
                writeCompanyCommissionCache(resolvedCompanyTenantId, reconciled);
              }
              return reconciled;
            }
            for (const auditLog of recoveredAuditLogs) {
              const parsedAudit = parseCommissionAuditLogEntry(auditLog);
              if (!parsedAudit) continue;
              const matchedConns = parsedAudit.agency_id
                ? agencyConnsLookup.get(parsedAudit.agency_id) || []
                : [];
              const preferredConn =
                matchedConns.find((c) => c.status === "Active") || matchedConns[0] || null;
              merged = upsertTrackedCompanyCommission(merged, {
                ...parsedAudit,
                agency_name: preferredConn?.agency_name || preferredConn?.agency_code || null,
                connection_id: matchedConns.length === 1 ? matchedConns[0]?.id || null : preferredConn?.id || null,
              });
            }
            const sorted = sortTrackedCommissionsNewestFirst(merged);
            if (resolvedCompanyTenantId) {
              writeCompanyCommissionCache(resolvedCompanyTenantId, sorted);
            }
            return sorted;
          });
        }
      } else if (!silent) {
        setCommissions((prev) => prev);
      }
      metricSignatureRef.current = metricSignature(
        loadedSummary,
        commRes.status === "fulfilled" ? commRes.value : null
      );

      if (notifRes.status === "fulfilled" && Array.isArray(notifRes.value?.items)) {
        setTenantNotifications(notifRes.value.items);
      } else if (!silent) {
        setTenantNotifications([]);
      }

      if (propsRes.status === "fulfilled" && Array.isArray(propsRes.value)) {
        setTenantProperties(propsRes.value);
      } else if (!silent) {
        setTenantProperties([]);
      }

      if (offersRes.status === "fulfilled") {
        const rawOffers = offersRes.value?.data;
        setTenantOffers(Array.isArray(rawOffers) ? rawOffers : rawOffers?.items || []);
        setOffersLoadFailed(false);
      } else if (!silent) {
        setTenantOffers([]);
        setOffersLoadFailed(true);
      }

      if (resolvedCompanyTenantId) {
        const cachedOfferDecisions = readOfferDecisionCache(resolvedCompanyTenantId);
        setDecidedOfferStatuses((prev) => ({
          ...cachedOfferDecisions,
          ...prev,
        }));
      }

      if (errors.length > 0) {
        setError(errors[0] || "Some agency metrics could not be loaded.");
      }
    } catch (err: any) {
      if (!silent) setError(err?.response?.data?.detail || "Failed to load agency collaboration workspace.");
    } finally {
      loadInFlightRef.current = false;
      if (!silent) setLoading(false);
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  // Keeping the page current without a manual refresh:
  //  - the dashboard's notification poll (every 30s) fires an event when a new notification
  //    arrives (an agency sent an offer, a booking request, a payment proof...): reload quietly;
  //  - some changes create no notification (a property gets booked, a commission is paid), so the
  //    card figures are also re-read every 30s while the tab is visible, and the lists reload
  //    when any figure has changed.
  const loadAllRef = useRef(loadAll);
  loadAllRef.current = loadAll;
  useEffect(() => {
    const onNewNotifications = () => void loadAllRef.current({ silent: true });
    window.addEventListener(NEW_NOTIFICATIONS_EVENT, onNewNotifications);

    const pollMetrics = async () => {
      if (document.visibilityState !== "visible" || loadInFlightRef.current) return;
      const [sumRes, commRes] = await Promise.allSettled([getCompanyDashboardSummary(), companyGetCommissionsSummary()]);
      const nextSummary = sumRes.status === "fulfilled" && sumRes.value ? normalizeSummary(sumRes.value) : null;
      const nextCommissions = commRes.status === "fulfilled" && commRes.value ? commRes.value : null;
      if (nextSummary) {
        setSummary(nextSummary);
        setSummaryReady(true);
      }
      if (nextCommissions) setCommissions(nextCommissions);
      if (!nextSummary && !nextCommissions) return; // keep what is on screen
      const signature = metricSignature(nextSummary, nextCommissions);
      const previous = metricSignatureRef.current;
      metricSignatureRef.current = signature;
      if (previous !== null && previous !== signature) void loadAllRef.current({ silent: true });
    };
    const intervalId = window.setInterval(() => void pollMetrics(), 30000);
    const onVisible = () => void pollMetrics();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.removeEventListener(NEW_NOTIFICATIONS_EVENT, onNewNotifications);
      window.clearInterval(intervalId);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, []);

  useEffect(() => {
    if (activeTab !== "commissions" || connections.length === 0) return;
    const missing = connections.filter((c) => !commissionVersionsByConnId[c.id]);
    if (missing.length === 0) return;
    let cancelled = false;
    setLoadingCommVersions(true);
    Promise.all(
      missing.map(async (c) => {
        try {
          const res = await companyListAgreementVersions(c.id);
          return [c.id, Array.isArray(res?.items) ? res.items : []] as const;
        } catch {
          return [c.id, [] as AgencyAgreementVersion[]] as const;
        }
      })
    )
      .then((entries) => {
        if (cancelled) return;
        setCommissionVersionsByConnId((prev) => {
          const next = { ...prev };
          for (const [id, list] of entries) {
            next[id] = list;
          }
          return next;
        });
      })
      .finally(() => {
        if (!cancelled) setLoadingCommVersions(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeTab, connections, commissionVersionsByConnId]);

  const showToast = (msg: string) => {
    setNotice(msg);
    setTimeout(() => setNotice(null), 6000);
  };

  const refreshBookingInstallmentDetails = async (booking: Booking) => {
    setLoadingPlanBookingId(booking.id);
    try {
      const [paymentsList, collectionSummary, plan] = await Promise.all([
        getPayments(booking.id, undefined, 0, 50).catch(() => null),
        getCollectionSummary(booking.id).catch(() => null),
        booking.payment_preference === "Installments"
          ? getPaymentPlan(booking.id).catch(() => null)
          : Promise.resolve(null),
      ]);
      if (paymentsList) {
        setPaymentProofsByBookingId((prev) => ({ ...prev, [booking.id]: paymentsList }));
      }
      if (collectionSummary) {
        setCollectionsByBookingId((prev) => ({ ...prev, [booking.id]: collectionSummary }));
      }
      setPaymentPlansByBookingId((prev) => ({ ...prev, [booking.id]: plan }));
    } finally {
      setLoadingPlanBookingId((prev) => (prev === booking.id ? null : prev));
    }
  };

  const openCreateInstallmentPlanForm = (remainingBalance: number) => {
    const defaultDate = new Date();
    defaultDate.setDate(defaultDate.getDate() + 30);
    const isoDate = defaultDate.toISOString().slice(0, 10);
    setPlanDraftRows([
      {
        name: "Installment 1",
        amount: remainingBalance > 0 ? String(remainingBalance) : "",
        due_date: isoDate,
        notes: "",
      },
    ]);
    setPlanDraftNotes("");
    setPlanError(null);
    setShowCreatePlanForm(true);
  };

  const handleCreateInstallmentPlanSubmit = async (
    e: FormEvent,
    booking: Booking,
    expectedRemainingBalance: number
  ) => {
    e.preventDefault();
    setPlanError(null);
    if (planDraftRows.length === 0) {
      setPlanError("Add at least one installment milestone.");
      return;
    }
    const parsedInstallments: InstallmentCreate[] = [];
    let totalScheduled = 0;
    for (let i = 0; i < planDraftRows.length; i += 1) {
      const row = planDraftRows[i];
      if (!row) continue;
      const name = row.name.trim();
      const amountNum = Number(row.amount);
      if (!name) {
        setPlanError(`Installment #${i + 1} requires a milestone name.`);
        return;
      }
      if (!Number.isFinite(amountNum) || amountNum <= 0) {
        setPlanError(`Installment "${name}" requires a valid positive amount.`);
        return;
      }
      if (!/^\d{4}-\d{2}-\d{2}$/.test(row.due_date.trim())) {
        setPlanError(`Installment "${name}" requires a valid due date (YYYY-MM-DD).`);
        return;
      }
      totalScheduled += amountNum;
      parsedInstallments.push({
        sequence: i + 1,
        name,
        amount: amountNum,
        due_date: row.due_date.trim(),
        notes: row.notes.trim() || undefined,
      });
    }

    if (Math.abs(totalScheduled - expectedRemainingBalance) > 0.01) {
      setPlanError(
        `Scheduled installment total (${formatInrCurrency(totalScheduled)}) must equal remaining property balance (${formatInrCurrency(expectedRemainingBalance)}).`
      );
      return;
    }

    setSavingPlan(true);
    try {
      const created = await createPaymentPlan(booking.id, {
        installments: parsedInstallments,
        notes: planDraftNotes.trim() || undefined,
      });
      setPaymentPlansByBookingId((prev) => ({ ...prev, [booking.id]: created }));
      setShowCreatePlanForm(false);
      setPlanError(null);
      showToast(`Installment schedule created (${created.installments.length} milestone(s)).`);
      await refreshBookingInstallmentDetails(booking);
      void loadAll();
    } catch (err: unknown) {
      setPlanError(formatWorkflowApiError(err, "Failed to create installment payment plan."));
    } finally {
      setSavingPlan(false);
    }
  };

  const handleLookup = async () => {
    if (!email.trim()) return;
    try {
      const res = await lookupExistingAgency(email.trim(), phone.trim() || undefined);
      setLookupResult(
        res?.found
          ? `Existing Agency found: ${res.agency?.display_name || "Agency"} (#${res.agency?.agency_code || "N/A"})`
          : "New agency — will generate invitation onboarding link."
      );
    } catch (err: any) {
      setLookupResult(err?.response?.data?.detail || "Lookup completed.");
    }
  };

  const handleSendInvite = async (e: FormEvent) => {
    e.preventDefault();
    if (!perms.manageConnections) return denyAction("invite agencies");
    if (!canSale && !canRent && !canLease) {
      setModalError("Select at least one transaction permission (Sale, Rent, or Lease).");
      return;
    }
    if (canSale && (!salePct.trim() || Number(salePct) <= 0)) {
      setModalError("Enter a valid Sale commission rate or fixed amount.");
      return;
    }
    if (canRent && rentStructure !== "one_month_rent" && (!rentRuleValue.trim() || Number(rentRuleValue) <= 0)) {
      setModalError("Enter a valid Rent commission rate or fixed amount.");
      return;
    }
    if (canLease && leaseStructure !== "one_month_rent" && (!leaseRuleValue.trim() || Number(leaseRuleValue) <= 0)) {
      setModalError("Enter a valid Lease commission rate or fixed amount.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setModalError(null);
    try {
      const dueDaysNum = Math.max(1, Number(inviteDueDays || 15) || 15);
      const baseConditions = inviteEligibility.trim() || "Verified booking/agreement confirmation";
      const calcBasis = inviteCalcBasis.trim() || "agreed_transaction_value";
      const trigEvent = inviteTriggerEvent.trim() || "booking_confirmed";
      const taxTerms = inviteTaxTerms.trim() || null;

      const res = await companyInviteAgency({
        agency_name: agencyName.trim(),
        contact_name: contactName.trim(),
        email: email.trim().toLowerCase(),
        phone: phone.trim(),
        can_sale: canSale,
        can_rent: canRent,
        can_lease: canLease,
        sharing_scope: sharingScope,
        commission_terms: {
          sale: canSale
            ? {
              structure: saleStructure,
              value: Number(salePct),
              payer: "company",
              calculation_basis: calcBasis,
              eligibility_conditions: baseConditions,
              trigger_event: trigEvent,
              payment_due_days: dueDaysNum,
              tax_and_deduction_terms: taxTerms,
              cancellation_refund_treatment: "Reversible if cancelled before confirmation",
            }
            : null,
          rent: canRent
            ? {
              structure: rentStructure,
              value: Number(rentRuleValue || 1),
              payer: "company",
              calculation_basis: rentStructure === "one_month_rent" ? "monthly_rent" : calcBasis,
              eligibility_conditions: baseConditions,
              trigger_event: "rental_agreement_signed",
              payment_due_days: dueDaysNum,
              tax_and_deduction_terms: taxTerms,
              cancellation_refund_treatment: "Pro-rata or reversible before move-in",
            }
            : null,
          lease: canLease
            ? {
              structure: leaseStructure,
              value: leaseStructure === "one_month_rent" ? Number(leaseRuleValue || 1) : Number(leaseRuleValue),
              payer: "company",
              calculation_basis: calcBasis,
              eligibility_conditions: baseConditions,
              trigger_event: "lease_agreement_signed",
              payment_due_days: dueDaysNum,
              tax_and_deduction_terms: taxTerms,
              cancellation_refund_treatment: "Pro-rata or reversible before handover",
            }
            : null,
        },
      });
      setShowInviteModal(false);
      setAgencyName("");
      setContactName("");
      setEmail("");
      setPhone("");
      setSalePct("");
      setLeaseRuleValue("");
      setLookupResult(null);
      if (res?.invitation_token) {
        const url = `${window.location.origin}/agency/onboard?token=${encodeURIComponent(res.invitation_token)}`;
        setCreatedOnboardUrl(url);
      }
      showToast(res?.message || "Agency invitation sent!");
      void loadAll();
    } catch (err: any) {
      setModalError(err?.response?.data?.detail || "Failed to send agency invitation.");
    } finally {
      setSubmitting(false);
    }
  };

  const openConnModal = async (conn: CompanyAgencyConnection) => {
    setSelectedConn(conn);
    setCounterMode(false);
    setCompanySignConfirmed(false);
    setModalError(null);
    setLoadingVersions(true);
    try {
      const res = await companyListAgreementVersions(conn.id);
      const list = Array.isArray(res?.items) ? res.items : [];
      setVersions(list);
      setCommissionVersionsByConnId((prev) => ({ ...prev, [conn.id]: list }));
      const latest =
        (conn.active_agreement_version_id
          ? list.find((v) => v.id === conn.active_agreement_version_id)
          : undefined) ||
        list[list.length - 1] ||
        list[0];
      if (latest?.commission_terms) {
        const sRule = latest.commission_terms.sale;
        const rRule = latest.commission_terms.rent;
        const lRule = latest.commission_terms.lease;
        if (sRule) {
          setCounterSaleStructure(sRule.structure === "fixed" ? "fixed" : "percentage");
          setCounterSalePct(sRule.value !== undefined && sRule.value !== null ? String(sRule.value) : "");
          setCounterCalcBasis(sRule.calculation_basis || "agreed_transaction_value");
          setCounterEligibility(sRule.eligibility_conditions || "Verified booking and signed agreement");
          setCounterTriggerEvent(sRule.trigger_event || "booking_confirmed");
          setCounterDueDays(String(sRule.payment_due_days || 15));
          setCounterTaxTerms(sRule.tax_and_deduction_terms || "");
        } else {
          setCounterSalePct("");
        }
        if (rRule) {
          setCounterRentStructure(
            rRule.structure === "fixed" || rRule.structure === "percentage" ? rRule.structure : "one_month_rent"
          );
          setCounterRentVal(rRule.value !== undefined && rRule.value !== null ? String(rRule.value) : "1");
        } else {
          setCounterRentVal("1");
        }
        if (lRule) {
          setCounterLeaseStructure(
            lRule.structure === "fixed" || lRule.structure === "one_month_rent" ? lRule.structure : "percentage"
          );
          setCounterLeaseVal(lRule.value !== undefined && lRule.value !== null ? String(lRule.value) : "");
        } else {
          setCounterLeaseVal("");
        }
      }
    } catch {
      setVersions([]);
    } finally {
      setLoadingVersions(false);
    }
  };

  const handleCompanySign = async (e: FormEvent) => {
    e.preventDefault();
    if (!perms.manageConnections) return denyAction("sign agency agreements");
    if (!selectedConn || !signatureName.trim()) {
      setModalError("Enter authorized company signatory name.");
      return;
    }
    if (!companySignConfirmed) {
      setModalError("Please confirm you have reviewed the partnership agreement terms before signing.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setModalError(null);
    try {
      await companySignAgreement(selectedConn.id, signatureName.trim());
      setSignatureName("");
      setCompanySignConfirmed(false);
      showToast("Company signature recorded!");
      await openConnModal(selectedConn);
      void loadAll();
    } catch (err: any) {
      setModalError(err?.response?.data?.detail || "Failed to sign agreement.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleCounterpropose = async (e: FormEvent) => {
    e.preventDefault();
    if (!perms.manageConnections) return denyAction("counterpropose agency agreements");
    if (!selectedConn || counterSummary.trim().length < 5) {
      setModalError("Change summary must be at least 5 characters.");
      return;
    }
    const allowSale = Boolean(selectedConn.permissions?.sale);
    const allowRent = Boolean(selectedConn.permissions?.rent);
    const allowLease = Boolean(selectedConn.permissions?.lease);
    if (allowSale && (!counterSalePct.trim() || Number(counterSalePct) <= 0)) {
      setModalError("Enter a valid Sale commission rate or fixed amount for this counterproposal.");
      return;
    }
    if (allowRent && counterRentStructure !== "one_month_rent" && (!counterRentVal.trim() || Number(counterRentVal) <= 0)) {
      setModalError("Enter a valid Rent commission rate or fixed amount.");
      return;
    }
    if (allowLease && counterLeaseStructure !== "one_month_rent" && (!counterLeaseVal.trim() || Number(counterLeaseVal) <= 0)) {
      setModalError("Enter a valid Lease commission rate or fixed amount.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setModalError(null);
    try {
      const dueDaysNum = Math.max(1, Number(counterDueDays || 15) || 15);
      const calcBasis = counterCalcBasis.trim() || "agreed_transaction_value";
      const eligCond = counterEligibility.trim() || "Verified booking/agreement confirmation";
      const trigEvent = counterTriggerEvent.trim() || "booking_confirmed";
      const taxTerms = counterTaxTerms.trim() || null;

      await companyCounterproposeAgreement(selectedConn.id, {
        can_sale: allowSale,
        can_rent: allowRent,
        can_lease: allowLease,
        sharing_scope: selectedConn.sharing_scope === "selected_properties" ? "selected_properties" : "all_eligible",
        commission_terms: {
          sale: allowSale
            ? {
              structure: counterSaleStructure,
              value: Number(counterSalePct),
              payer: "company",
              calculation_basis: calcBasis,
              eligibility_conditions: eligCond,
              trigger_event: trigEvent,
              payment_due_days: dueDaysNum,
              tax_and_deduction_terms: taxTerms,
              cancellation_refund_treatment: "Reversible if cancelled before confirmation",
            }
            : null,
          rent: allowRent
            ? {
              structure: counterRentStructure,
              value: Number(counterRentVal || 1),
              payer: "company",
              calculation_basis: counterRentStructure === "one_month_rent" ? "monthly_rent" : calcBasis,
              eligibility_conditions: eligCond,
              trigger_event: "rental_agreement_signed",
              payment_due_days: dueDaysNum,
              tax_and_deduction_terms: taxTerms,
              cancellation_refund_treatment: "Pro-rata or reversible before move-in",
            }
            : null,
          lease: allowLease
            ? {
              structure: counterLeaseStructure,
              value: counterLeaseStructure === "one_month_rent" ? Number(counterLeaseVal || 1) : Number(counterLeaseVal),
              payer: "company",
              calculation_basis: calcBasis,
              eligibility_conditions: eligCond,
              trigger_event: "lease_agreement_signed",
              payment_due_days: dueDaysNum,
              tax_and_deduction_terms: taxTerms,
              cancellation_refund_treatment: "Pro-rata or reversible before handover",
            }
            : null,
        },
        responsibilities: {},
        termination_notice_days: selectedConn.termination_notice_days || 30,
        change_summary: counterSummary.trim(),
      });
      setCounterMode(false);
      setCounterSummary("");
      showToast("Counterproposal sent to agency.");
      await openConnModal(selectedConn);
      void loadAll();
    } catch (err: any) {
      setModalError(err?.response?.data?.detail || "Failed to submit counterproposal.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleConnAction = async (
    connId: string,
    action: "activate" | "suspend" | "resume" | "terminate" | "reject" | "scope_all" | "scope_selected"
  ) => {
    setError(null);
    setModalError(null);
    if (!perms.manageConnections) return denyAction("manage agency connections");
    if (action === "scope_all" || action === "scope_selected") {
      try {
        await companyUpdatePropertyAccess(connId, {
          sharing_scope: action === "scope_all" ? "all_eligible" : "selected_properties",
        });
        showToast("Connection sharing scope updated.");
        void loadAll();
      } catch (err: any) {
        setError(err?.response?.data?.detail || "Action failed.");
      }
      return;
    }
    const targetConn = connections.find((c) => c.id === connId);
    setConnActionReason("");
    setConnActionModal({
      connId,
      connName: targetConn?.agency_name || targetConn?.agency_code || "Partner Agency",
      action,
    });
  };

  const handleSubmitConnActionModal = async (e: FormEvent) => {
    e.preventDefault();
    if (!connActionModal) return;
    if (!perms.manageConnections) return denyAction("manage agency connections");
    const { connId, action } = connActionModal;
    if (action !== "activate" && connActionReason.trim().length < 5) {
      setModalError("Please provide a reason (minimum 5 characters).");
      return;
    }
    setSubmitting(true);
    setModalError(null);
    setError(null);
    try {
      if (action === "activate") {
        await companyActivateConnection(connId);
      } else if (action === "suspend") {
        await companySuspendConnection(connId, connActionReason.trim());
      } else if (action === "resume") {
        await companyResumeConnection(connId, connActionReason.trim());
      } else if (action === "terminate") {
        await companyTerminateConnection(connId, connActionReason.trim(), "preserve_active_transactions");
      } else if (action === "reject") {
        await companyRejectConnection(connId, connActionReason.trim());
      }
      setConnActionModal(null);
      setConnActionReason("");
      showToast("Connection updated.");
      void loadAll();
    } catch (err: any) {
      setModalError(err?.response?.data?.detail || "Action failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleSaveProfile = async (e: FormEvent) => {
    e.preventDefault();
    if (!perms.updateProfile) return denyAction("update the business profile");
    setSubmitting(true);
    setError(null);
    try {
      await updateRealEstateBusinessProfile({
        rera_registration_number: reraNo.trim() || undefined,
        city: city.trim() || undefined,
        state: stateVal.trim() || undefined,
      });
      showToast("Real Estate business profile updated.");
      void loadAll();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Failed to update business profile.");
    } finally {
      setSubmitting(false);
    }
  };

  const pendingOpsCount =
    summary.operations_queue.pending_site_visit_approvals +
    summary.operations_queue.pending_offers +
    summary.operations_queue.pending_agency_booking_requests +
    summary.operations_queue.pending_payment_verifications;

  const offerNotifications = useMemo(
    () =>
      tenantNotifications
        .filter((n) => String(n.related_module || "").toLowerCase().includes("property_offer"))
        .sort(compareNewestFirst),
    [tenantNotifications]
  );

  /**
   * Offers partner agencies have sent this company, newest first, from the offer records
   * themselves. The company's own counteroffers are part of the same negotiation but wait on the
   * agency, so they are not listed as incoming.
   */
  const agencyOfferRows = useMemo(
    () =>
      tenantOffers
        .filter((o) => o && o.source_agency_id && (o.submitted_by_side || "agency") === "agency")
        .sort(compareNewestFirst),
    [tenantOffers]
  );

  /** Offers that still have an unread notification. */
  const unreadOfferIds = useMemo(
    () =>
      new Set(
        offerNotifications.filter((n) => !n.is_read && n.related_record_id).map((n) => n.related_record_id as string)
      ),
    [offerNotifications]
  );

  /** Real notifications about agency booking requests (used to mark them read). */
  const rawBookingRequestNotifications = useMemo(
    () =>
      tenantNotifications
        .filter((n) => String(n.related_module || "").toLowerCase().includes("agency_sale_booking"))
        .sort(compareNewestFirst),
    [tenantNotifications]
  );

  const serverBookingRequestsById = useMemo(
    () => new Map((serverBookingRequests || []).map((r) => [r.id, r])),
    [serverBookingRequests]
  );

  /**
   * One row per agency booking request. Built from the server list when it loaded (every request,
   * with buyer details); otherwise from notifications as before.
   */
  const bookingRequestNotifications = useMemo<NotificationItem[]>(() => {
    if (serverBookingRequests === null) return rawBookingRequestNotifications;
    return serverBookingRequests.map((r) => ({
      id: `agency-booking-request-${r.id}`,
      tenant_id: "",
      recipient_user_id: "",
      workflow_id: null,
      title: `Agency booking request for ${r.property.name || "property"}`,
      message: `Agency submitted a Sale booking request for ${r.buyer.name} (Price: ${r.proposed_price}, Token: ${r.booking_amount}).`,
      notification_type: "agency_sale_booking_request",
      related_module: "agency_sale_booking_requests",
      related_record_id: r.id,
      is_read: true,
      // No timestamp means "unknown", which sorts last rather than pretending to be brand new.
      created_at: r.created_at || "",
    })).sort(
      // Newest request first; the request id breaks ties so the order is stable.
      (a, b) =>
        compareNewestFirst(
          { id: a.related_record_id || a.id, created_at: a.created_at },
          { id: b.related_record_id || b.id, created_at: b.created_at }
        )
    );
  }, [serverBookingRequests, rawBookingRequestNotifications]);

  const handleSelectTab = (nextTab: CompanyCollabTab) => {
    setActiveTab(nextTab);
    const nextParams = new URLSearchParams(searchParams);
    nextParams.set("tab", nextTab);
    setSearchParams(nextParams, { replace: true });
  };

  const handleSubmitOfferDecision = async (e: FormEvent) => {
    e.preventDefault();
    if (!offerActionId) return;
    if (!perms.decideOffers) return denyAction("respond to agency offers");
    if (offerDecisionType === "Counteroffer" && (!offerCounterPrice || Number(offerCounterPrice) <= 0)) {
      setError("Enter a valid positive counteroffer price.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const res = await companyOfferDecision(offerActionId, {
        decision: offerDecisionType,
        counter_price: offerDecisionType === "Counteroffer" ? Number(offerCounterPrice) : undefined,
        response_notes: offerNotes.trim() || undefined,
      });
      // For a counteroffer the response describes the new counter (Pending), but the offer that
      // was decided is now Countered.
      const decidedStatus = offerDecisionType === "Counteroffer" ? "Countered" : res.status;
      const resolvedCompanyTenantId = summary.company_tenant_id || getStoredCompanyTenantId();
      setDecidedOfferStatuses((prev) => {
        const next = {
          ...prev,
          [offerActionId]: decidedStatus,
        };
        if (resolvedCompanyTenantId) {
          writeOfferDecisionCache(resolvedCompanyTenantId, next);
        }
        return next;
      });
      const relatedNotif = offerNotifications.find((n) => n.related_record_id === offerActionId && !n.is_read);
      if (relatedNotif) {
        void markNotificationAsRead(relatedNotif.id).catch(() => undefined);
      }
      setOfferActionId(null);
      setOfferCounterPrice("");
      setOfferNotes("");
      showToast(`Offer decision recorded (${decidedStatus}). Partner agency has been notified.`);
      void loadAll();
    } catch (err: unknown) {
      const conflictStatus = extractConflictOfferStatus(err);
      if (conflictStatus && offerActionId) {
        const resolvedCompanyTenantId = summary.company_tenant_id || getStoredCompanyTenantId();
        setDecidedOfferStatuses((prev) => {
          const next = { ...prev, [offerActionId]: conflictStatus };
          if (resolvedCompanyTenantId) {
            writeOfferDecisionCache(resolvedCompanyTenantId, next);
          }
          return next;
        });
        setOfferActionId(null);
        setOfferCounterPrice("");
        setOfferNotes("");
        setError(`This offer is already in status '${conflictStatus}'. Awaiting response from the partner agency.`);
        void loadAll();
      } else {
        setError(formatWorkflowApiError(err, "Failed to submit offer decision."));
      }
    } finally {
      setSubmitting(false);
    }
  };

  const bookingsById = useMemo(
    () => new Map(tenantBookings.map((b) => [b.id, b])),
    [tenantBookings]
  );

  const propertiesById = useMemo(
    () => new Map(tenantProperties.map((p) => [p.id, p])),
    [tenantProperties]
  );

  const reqIdByBookingId = useMemo(() => {
    const map = new Map<string, string>();
    for (const [reqId, rec] of Object.entries(decidedBookingStatuses)) {
      if (rec?.bookingId) map.set(rec.bookingId, reqId);
    }
    return map;
  }, [decidedBookingStatuses]);

  const discoveredPendingPayments = useMemo(() => {
    const rows: Array<{ payment: Payment; booking?: Booking; reqId?: string }> = [];
    for (const [bId, list] of Object.entries(paymentProofsByBookingId)) {
      const booking = bookingsById.get(bId);
      const reqId = reqIdByBookingId.get(bId);
      for (const p of list) {
        const st = String(p.status || "").toLowerCase();
        if (st === "pending" || st === "under verification") {
          rows.push({ payment: p, booking, reqId });
        }
      }
    }
    return rows;
  }, [paymentProofsByBookingId, bookingsById, reqIdByBookingId]);

  const resolveBookingRequestStatus = (reqId: string): string =>
    normalizeBookingStatusLabel(decidedBookingStatuses[reqId]?.status || "Requested");

  const persistBookingDecisionRecord = (
    reqId: string,
    record: BookingDecisionRecord
  ) => {
    const prevRec: BookingDecisionRecord | undefined = decidedBookingStatuses[reqId];
    const normalizedRecord: BookingDecisionRecord = {
      ...(prevRec || {}),
      ...record,
      status: normalizeBookingStatusLabel(record.status),
      bookingId: record.bookingId ?? prevRec?.bookingId,
    };
    const tenantId =
      summary.company_tenant_id ||
      businessProfile?.tenant_id ||
      getStoredCompanyTenantId();
    setDecidedBookingStatuses((prev) => {
      const next = {
        ...prev,
        [reqId]: normalizedRecord,
      };
      if (tenantId) {
        writeBookingDecisionCache(tenantId, next);
      }
      try {
        const rawShared = localStorage.getItem("scuilone_shared_booking_decisions");
        const shared = rawShared ? JSON.parse(rawShared) : {};
        localStorage.setItem(
          "scuilone_shared_booking_decisions",
          JSON.stringify({ ...shared, [reqId]: normalizedRecord })
        );
        window.dispatchEvent(new Event("storage"));
      } catch {
        // Ignore quota
      }
      return next;
    });
  };

  const STANDARD_SALE_AGREEMENT_TEMPLATE =
    "STANDARD PROPERTY SALE & BOOKING AGREEMENT\n\n1. PARTIES: Entered into between Developer/Company and the Buyer represented by the authorized Partner Agency.\n2. ALLOTMENT: The designated unit is placed on central inventory hold pending receipt of the token advance amount.\n3. CONSIDERATION: The agreed sale consideration and token deposit terms apply as approved.\n4. EXECUTION: Upon token receipt and verification, the final sale deed and booking confirmation shall be executed.";

  const openBookingDecisionModal = (
    reqId: string,
    initialDecision: "Approve" | "Reject"
  ) => {
    const currentStatus = resolveBookingRequestStatus(reqId);
    if (currentStatus !== "Requested") {
      setError(
        `Booking request #${reqId.slice(0, 8).toUpperCase()} is already ${currentStatus} and cannot be decided again.`
      );
      return;
    }
    setBookingActionId(reqId);
    setBookingDecisionType(initialDecision);
    setBookingAgreedPrice("");
    setBookingTokenAmount("");
    setBookingHoldHours("48");
    setBookingInstructions("Please remit the token advance to the company escrow account within the hold window.");
    setBookingAgreementText(STANDARD_SALE_AGREEMENT_TEMPLATE);
    setBookingCompanyNotes("");
    setBookingRejectReason("");
    setBookingDecisionConfirmed(false);
    setModalError(null);
    setError(null);
  };

  const handleSubmitBookingDecision = async (e: FormEvent) => {
    e.preventDefault();
    if (!bookingActionId) return;
    if (!perms.updateBookings) return denyAction("approve or reject agency booking requests");
    const currentStatus = resolveBookingRequestStatus(bookingActionId);
    if (currentStatus !== "Requested") {
      setBookingActionId(null);
      setError(
        `Booking request #${bookingActionId.slice(0, 8).toUpperCase()} is already ${currentStatus} and cannot be decided again.`
      );
      return;
    }
    if (!bookingDecisionConfirmed) {
      setModalError("Please check the confirmation box before submitting this decision.");
      return;
    }
    if (bookingDecisionType === "Approve") {
      const agreedTrim = bookingAgreedPrice.trim();
      const tokenTrim = bookingTokenAmount.trim();
      if (agreedTrim && (!Number.isFinite(Number(agreedTrim)) || Number(agreedTrim) <= 0)) {
        setModalError("Confirmed property price must be a positive number.");
        return;
      }
      if (tokenTrim && (!Number.isFinite(Number(tokenTrim)) || Number(tokenTrim) <= 0)) {
        setModalError("Company-assigned booking token amount must be a positive number.");
        return;
      }
      if (tokenTrim) {
        const reqNotif = bookingRequestNotifications.find(
          (n) => n.related_record_id === bookingActionId
        );
        const parsed = parseCompanyBookingNotificationAmounts(reqNotif?.message);
        const effectivePrice = agreedTrim
          ? Number(agreedTrim)
          : parsed.proposedPrice
            ? Number(parsed.proposedPrice)
            : 0;
        if (effectivePrice > 0 && Number(tokenTrim) > effectivePrice) {
          setModalError(
            `Company-assigned booking token (${formatInrCurrency(tokenTrim)}) cannot exceed the property price (${formatInrCurrency(effectivePrice)}).`
          );
          return;
        }
      }
    }
    if (bookingDecisionType === "Reject" && !bookingRejectReason.trim()) {
      setModalError("Provide a rejection reason when declining an agency booking request.");
      return;
    }
    setSubmitting(true);
    setModalError(null);
    setError(null);
    try {
      const instructionsPayload =
        bookingDecisionType === "Approve"
          ? bookingInstructions.trim() || "Please remit token advance within hold window."
          : undefined;
      const agreementPayload =
        bookingDecisionType === "Approve"
          ? bookingAgreementText.trim() || STANDARD_SALE_AGREEMENT_TEMPLATE
          : undefined;
      const companyNotesPayload =
        bookingDecisionType === "Approve" && bookingCompanyNotes.trim()
          ? bookingCompanyNotes.trim()
          : undefined;

      const res = await companySaleBookingDecision(bookingActionId, {
        decision: bookingDecisionType,
        agreed_price: bookingDecisionType === "Approve" && bookingAgreedPrice.trim() ? Number(bookingAgreedPrice) : undefined,
        booking_amount: bookingDecisionType === "Approve" && bookingTokenAmount.trim() ? Number(bookingTokenAmount) : undefined,
        hold_hours: bookingDecisionType === "Approve" ? Number(bookingHoldHours) || 48 : undefined,
        payment_instructions: instructionsPayload,
        agreement_text: agreementPayload,
        company_notes: companyNotesPayload,
        rejection_reason: bookingDecisionType === "Reject" ? bookingRejectReason.trim() : undefined,
      });
      persistBookingDecisionRecord(bookingActionId, {
        status: res.status,
        bookingId: res.booking_id,
        agreedPrice: bookingDecisionType === "Approve" && bookingAgreedPrice.trim() ? bookingAgreedPrice.trim() : undefined,
        bookingAmount: bookingDecisionType === "Approve" && bookingTokenAmount.trim() ? bookingTokenAmount.trim() : undefined,
        holdExpiresAt: res.hold_expires_at || undefined,
        paymentInstructions: instructionsPayload,
        agreementText: agreementPayload,
        agreementStatus: res.agreement_status || (bookingDecisionType === "Approve" ? "Pending Signature" : undefined),
        rejectionReason: bookingDecisionType === "Reject" ? bookingRejectReason.trim() : null,
      });
      const relatedNotif = rawBookingRequestNotifications.find(
        (n) => n.related_record_id === bookingActionId && !n.is_read
      );
      if (relatedNotif) {
        void markNotificationAsRead(relatedNotif.id).catch(() => undefined);
      }
      setBookingActionId(null);
      setBookingAgreedPrice("");
      setBookingTokenAmount("");
      setBookingInstructions("");
      setBookingAgreementText("");
      setBookingCompanyNotes("");
      setBookingRejectReason("");
      setBookingDecisionConfirmed(false);
      showToast(
        res.booking_id
          ? `Sale booking request ${res.status} (Booking ID: #${res.booking_id.slice(0, 8).toUpperCase()}).`
          : `Sale booking request marked ${res.status}.`
      );
      void loadAll();
    } catch (err: unknown) {
      const conflictStatus = extractConflictBookingStatus(err);
      if (conflictStatus) {
        persistBookingDecisionRecord(bookingActionId, { status: conflictStatus });
        setBookingActionId(null);
        setBookingAgreedPrice("");
        setBookingTokenAmount("");
        setBookingInstructions("");
        setBookingAgreementText("");
        setBookingRejectReason("");
        setBookingDecisionConfirmed(false);
        setError(
          `Booking request #${bookingActionId.slice(0, 8).toUpperCase()} is already ${normalizeBookingStatusLabel(conflictStatus)} on the server. Actions have been updated.`
        );
        void loadAll();
      } else {
        setModalError(formatWorkflowApiError(err, "Failed to decide agency booking request."));
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleVerifyPayment = (decision: "Verify" | "Reject") => {
    if (!perms.verifyPayments) return denyAction("verify booking payments");
    const rawTarget = verifyPaymentId.trim();
    if (!rawTarget) {
      setError("Enter a Payment ID or select a submitted proof below to verify or reject.");
      return;
    }
    const matchedBooking = Object.values(decidedBookingStatuses).find(
      (rec) => rec.bookingId?.toLowerCase() === rawTarget.toLowerCase()
    );
    if (matchedBooking) {
      setError(
        `#${rawTarget.slice(0, 8).toUpperCase()} is a Booking ID, not a Payment UUID. Select the payment proof row or paste its Payment ID.`
      );
      return;
    }
    setModalError(null);
    setPaymentConfirmNotes(verifyPaymentNotes.trim());
    setPaymentConfirmModal({
      paymentId: rawTarget,
      decision,
    });
  };

  const handleSubmitPaymentConfirm = async (e: FormEvent) => {
    e.preventDefault();
    if (!paymentConfirmModal) return;
    if (!perms.verifyPayments) return denyAction("verify booking payments");
    setSubmitting(true);
    setModalError(null);
    setError(null);
    try {
      const res = await companyVerifyPayment(
        paymentConfirmModal.paymentId,
        paymentConfirmModal.decision,
        paymentConfirmNotes.trim() || undefined
      );
      showToast(`Payment #${res.payment_id.slice(0, 8).toUpperCase()} marked ${res.status}.`);
      setPaymentConfirmModal(null);
      setPaymentConfirmNotes("");
      setVerifyPaymentId("");
      setVerifyPaymentNotes("");
      void loadAll();
    } catch (err: unknown) {
      setModalError(formatWorkflowApiError(err, "Failed to verify payment."));
    } finally {
      setSubmitting(false);
    }
  };

  const handleConfirmBooking = (explicitReqId?: string) => {
    if (!perms.updateBookings) return denyAction("confirm agency bookings");
    const targetId = (explicitReqId ?? confirmBookingRequestId).trim();
    if (!targetId) {
      setError("Enter or select an approved Sale Booking Request ID to confirm.");
      return;
    }

    const matchedByBookingId = Object.entries(decidedBookingStatuses).find(
      ([_, rec]) => rec.bookingId?.toLowerCase() === targetId.toLowerCase()
    );
    const resolvedReqId = matchedByBookingId ? matchedByBookingId[0] : targetId;
    const existingRecord = decidedBookingStatuses[resolvedReqId];

    if (existingRecord) {
      const existingStatus = normalizeBookingStatusLabel(existingRecord.status);
      if (existingStatus === "Confirmed") {
        setError(
          `Booking #${(existingRecord.bookingId || resolvedReqId).slice(0, 8).toUpperCase()} is already Confirmed! Final sale booking is complete.`
        );
        return;
      }
      if (existingStatus === "Rejected") {
        setError("Rejected booking requests cannot be confirmed.");
        return;
      }
      if (existingStatus === "Requested") {
        setError("Approve this booking request first before confirming the final sale booking.");
        return;
      }
    }

    const liveBooking = existingRecord?.bookingId ? bookingsById.get(existingRecord.bookingId) : undefined;
    const prop = liveBooking?.property_id ? propertiesById.get(liveBooking.property_id) : undefined;
    const proofs = liveBooking ? paymentProofsByBookingId[liveBooking.id] || [] : [];
    const verifiedPaid = proofs
      .filter((p) => String(p.status || "").toLowerCase() === "verified")
      .reduce((sum, p) => sum + Number(p.amount || 0), 0);

    setModalError(null);
    setConfirmBookingTarget({
      reqId: resolvedReqId,
      bookingId: existingRecord?.bookingId,
      propertyLabel: prop ? `${prop.name} (${prop.city})` : liveBooking?.property_name || "Shared Property",
      buyerLabel: liveBooking?.buyer_name || "Partner Agency Buyer",
      agreedPrice:
        existingRecord?.agreedPrice ||
        (liveBooking?.agreed_price !== undefined ? String(liveBooking.agreed_price) : undefined),
      bookingAmount:
        existingRecord?.bookingAmount ||
        (liveBooking?.booking_amount !== undefined ? String(liveBooking.booking_amount) : undefined),
      verifiedPaid,
      agreementStatusLabel: resolveSaleAgreementDisplayStatus(existingRecord?.agreementStatus),
    });
  };

  const handleSubmitFinalConfirmBooking = async (e: FormEvent) => {
    e.preventDefault();
    if (!confirmBookingTarget) return;
    if (!perms.updateBookings) return denyAction("confirm agency bookings");
    const { reqId } = confirmBookingTarget;
    setSubmitting(true);
    setModalError(null);
    setError(null);
    try {
      const res = await companyConfirmSaleBooking(reqId);
      persistBookingDecisionRecord(reqId, {
        status: res.status,
        bookingId: res.booking_id,
      });
      setConfirmBookingTarget(null);
      showToast(`Booking #${res.booking_id.slice(0, 8).toUpperCase()} Confirmed!`);
      setConfirmBookingRequestId("");
      void loadAll();
    } catch (err: unknown) {
      const conflictStatus = extractConflictBookingStatus(err);
      if (conflictStatus) {
        persistBookingDecisionRecord(reqId, { status: conflictStatus });
        void loadAll();
      }
      const rawDetail = (err as any)?.response?.data?.detail;
      if (typeof rawDetail === "string" && /agreement must be signed/i.test(rawDetail)) {
        setModalError(
          "Booking agreement must be signed before final confirmation. The buyer/partner agency must sign the agreement in the Agency Bookings portal first."
        );
      } else {
        setModalError(formatWorkflowApiError(err, "Failed to confirm sale booking."));
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmitRentalRequestDecision = async (e: FormEvent) => {
    e.preventDefault();
    if (!rentalDecisionTarget) return;
    if (rentalDecisionTarget.decision === "Reject" && !rentalDecisionReason.trim()) {
      setModalError("Please provide a rejection reason.");
      return;
    }
    setSubmitting(true);
    setModalError(null);
    try {
      await decideRentalBookingRequest(rentalDecisionTarget.req.id, {
        decision: rentalDecisionTarget.decision,
        approved_rent_amount:
          rentalDecisionTarget.decision === "Approve"
            ? Number(rentalDecisionTarget.req.proposed_rent_amount)
            : undefined,
        approved_deposit_amount:
          rentalDecisionTarget.decision === "Approve"
            ? Number(rentalDecisionTarget.req.proposed_deposit_amount || 0)
            : undefined,
        rejection_reason:
          rentalDecisionTarget.decision === "Reject" ? rentalDecisionReason.trim() : undefined,
      });
      showToast(`Rental booking request ${rentalDecisionTarget.decision.toLowerCase()}d.`);
      setRentalDecisionTarget(null);
      setRentalDecisionReason("");
      void loadAll();
    } catch (err: any) {
      setModalError(formatWorkflowApiError(err, "Failed to update rental booking request."));
    } finally {
      setSubmitting(false);
    }
  };

  const handleCreateRentalAgreementFromReq = async (reqId: string) => {
    setSubmitting(true);
    setError(null);
    try {
      const agreement = await createAgreementFromRentalBookingRequest(reqId);
      showToast(`Rental agreement #${agreement.id.slice(0, 8).toUpperCase()} created.`);
      void loadAll();
    } catch (err: any) {
      setError(formatWorkflowApiError(err, "Failed to create rental agreement."));
    } finally {
      setSubmitting(false);
    }
  };

  /* --------------------------------------------------------------------------
     Agency Commission Calculation, Approval & Payout Workflow Handlers
     -------------------------------------------------------------------------- */

  const connectionsById = useMemo(
    () => new Map(connections.map((c) => [c.id, c])),
    [connections]
  );

  const connectionsByAgencyId = useMemo(() => {
    const map = new Map<string, CompanyAgencyConnection>();
    for (const c of connections) {
      if (c.agency_id && (!map.has(c.agency_id) || c.status === "Active")) {
        map.set(c.agency_id, c);
      }
    }
    return map;
  }, [connections]);

  const bookingReqMetaByBookingId = useMemo(() => {
    const map = new Map<
      string,
      {
        agencyId: string;
        agencyName: string | null;
        bookingReference: string;
        requestReference: string;
        propertyName: string | null;
        buyerName: string;
      }
    >();
    for (const req of serverBookingRequests || []) {
      if (!req.booking_id) continue;
      map.set(req.booking_id, {
        agencyId: req.agency.id,
        agencyName: req.agency.name,
        bookingReference: req.booking_reference || `#${req.booking_id.slice(0, 8).toUpperCase()}`,
        requestReference: req.request_reference,
        propertyName: req.property.name,
        buyerName: req.buyer.name,
      });
    }
    return map;
  }, [serverBookingRequests]);

  const resolveCommissionBookingReference = (entry: {
    booking_id?: string | null;
    booking_reference?: string | null;
    rental_agreement_id?: string | null;
    source?: string | null;
  }): string => {
    if (entry.booking_reference && entry.booking_reference.trim()) {
      return entry.booking_reference.trim();
    }
    if (entry.booking_id) {
      const meta = bookingReqMetaByBookingId.get(entry.booking_id);
      if (meta?.bookingReference) return meta.bookingReference;
      return `#${entry.booking_id.slice(0, 8).toUpperCase()}`;
    }
    if (entry.rental_agreement_id) {
      return `Rental #${entry.rental_agreement_id.slice(0, 8).toUpperCase()}`;
    }
    if (entry.source === "audit_recovery" || entry.source === "manual_lookup") {
      return "Linked on server (Audit / UUID Lookup)";
    }
    return "Manual Calculation (No Booking Linked)";
  };

  const selectedCommConn = commConnId ? connectionsById.get(commConnId) : undefined;
  const selectedCommVersions = commConnId ? commissionVersionsByConnId[commConnId] || [] : [];
  const resolvedCommRuleBundle = useMemo(
    () =>
      resolveAgreementCommissionRule(
        selectedCommVersions,
        selectedCommConn?.active_agreement_version_id,
        commTxType
      ),
    [selectedCommVersions, selectedCommConn, commTxType]
  );

  const activeAgreementRule: CommissionRuleLike | null = resolvedCommRuleBundle.rule;

  const selectedBookingAgencyMeta = commBookingId
    ? bookingReqMetaByBookingId.get(commBookingId)
    : undefined;
  const bookingAgencyMismatch = Boolean(
    commBookingId &&
    selectedCommConn &&
    selectedBookingAgencyMeta?.agencyId &&
    selectedBookingAgencyMeta.agencyId !== selectedCommConn.agency_id
  );

  const commissionCalculationPreview = useMemo(
    () =>
      calculateAgencyCommissionPreview({
        transactionValue: commTxValue,
        rule: activeAgreementRule,
        taxDeduction: commTaxDeduction,
        otherDeductions: commOtherDeductions,
        monthlyRent:
          activeAgreementRule?.structure === "one_month_rent"
            ? commTxValue || commMonthlyRent
            : commMonthlyRent,
      }),
    [commTxValue, activeAgreementRule, commTaxDeduction, commOtherDeductions, commMonthlyRent]
  );

  const duplicateCommissionForSelectedBooking = useMemo(
    () => checkDuplicateCommissionForBooking(trackedCommissions, commBookingId, commRentalId),
    [trackedCommissions, commBookingId, commRentalId]
  );

  const confirmedSaleBookingsForCommission = useMemo(() => {
    const byId = new Map<
      string,
      {
        id: string;
        property_id?: string | null;
        property_name?: string | null;
        buyer_name: string;
        agreed_price: string | number;
      }
    >();
    for (const b of tenantBookings) {
      const st = String(b.status || "").toLowerCase();
      if (st === "confirmed" || st === "completed") {
        byId.set(b.id, {
          id: b.id,
          property_id: b.property_id,
          property_name: b.property_name,
          buyer_name: b.buyer_name,
          agreed_price: b.agreed_price,
        });
      }
    }
    for (const req of serverBookingRequests || []) {
      if (!req.booking_id || byId.has(req.booking_id)) continue;
      const st = String(req.booking_status || req.status || "").toLowerCase();
      if (st === "confirmed" || st === "completed") {
        byId.set(req.booking_id, {
          id: req.booking_id,
          property_id: req.property.id,
          property_name: req.property.name,
          buyer_name: req.buyer.name,
          agreed_price: req.agreed_price || req.proposed_price || 0,
        });
      }
    }
    const confirmed = Array.from(byId.values());
    if (!selectedCommConn) return confirmed;
    return [...confirmed].sort((a, b) => {
      const metaA = bookingReqMetaByBookingId.get(a.id);
      const metaB = bookingReqMetaByBookingId.get(b.id);
      const matchA = metaA?.agencyId === selectedCommConn.agency_id ? 1 : 0;
      const matchB = metaB?.agencyId === selectedCommConn.agency_id ? 1 : 0;
      return matchB - matchA;
    });
  }, [tenantBookings, serverBookingRequests, selectedCommConn, bookingReqMetaByBookingId]);

  const eligibleRentalAgreementsForCommission = useMemo(() => {
    const targetType = commTxType === "Lease" ? "lease" : "rent";
    const byAgreementId = new Map<
      string,
      {
        agreementId: string;
        type: "Rent" | "Lease";
        status: string;
        propertyId: string;
        propertyName: string | null;
        customerName: string;
        rentAmount: string | number;
      }
    >();

    for (const ag of tenantRentalAgreements) {
      const stLower = String(ag.status || "").toLowerCase();
      if (stLower === "cancelled" || stLower === "rejected" || stLower === "terminated") {
        continue;
      }
      const agTypeLower = String(ag.agreement_type || "").toLowerCase();
      if (commTxType !== "Sale" && agTypeLower !== targetType) continue;
      const prop = ag.property_id ? propertiesById.get(ag.property_id) : undefined;
      byAgreementId.set(ag.id, {
        agreementId: ag.id,
        type: agTypeLower === "lease" ? "Lease" : "Rent",
        status: String(ag.status || "Draft"),
        propertyId: ag.property_id,
        propertyName: prop?.name || null,
        customerName: ag.customer_name,
        rentAmount: ag.rent_amount,
      });
    }

    for (const r of tenantRentalRequests) {
      const st = String(r.status || "").toLowerCase();
      if (
        !r.rental_agreement_id ||
        byAgreementId.has(r.rental_agreement_id) ||
        st === "cancelled" ||
        st === "rejected" ||
        st === "expired" ||
        st === "requested"
      ) {
        continue;
      }
      const reqTypeLower = String(r.booking_type || "").toLowerCase();
      if (commTxType !== "Sale" && reqTypeLower !== targetType) continue;
      const prop = r.property_id ? propertiesById.get(r.property_id) : undefined;
      byAgreementId.set(r.rental_agreement_id, {
        agreementId: r.rental_agreement_id,
        type: reqTypeLower === "lease" ? "Lease" : "Rent",
        status: String(r.status || "Agreement Created"),
        propertyId: r.property_id,
        propertyName: prop?.name || null,
        customerName: r.customer_name,
        rentAmount: r.approved_rent_amount ?? r.proposed_rent_amount ?? 0,
      });
    }

    return Array.from(byAgreementId.values()).sort((a, b) => {
      const rank = (s: string) => {
        const l = s.toLowerCase();
        if (l === "active" || l === "activated" || l === "completed") return 3;
        if (l === "pending signature" || l === "agreement created" || l === "approved") return 2;
        return 1;
      };
      return rank(b.status) - rank(a.status);
    });
  }, [tenantRentalAgreements, tenantRentalRequests, commTxType, propertiesById]);

  const rentalAgreementById = useMemo(
    () => new Map(tenantRentalAgreements.map((a) => [a.id, a])),
    [tenantRentalAgreements]
  );

  const reqByRentalAgreementId = useMemo(() => {
    const map = new Map<string, RentalBookingRequest>();
    for (const r of tenantRentalRequests) {
      if (r.rental_agreement_id) map.set(r.rental_agreement_id, r);
    }
    return map;
  }, [tenantRentalRequests]);

  const persistTrackedCommission = (entry: TrackedCompanyCommissionEntry) => {
    const resolvedTenantId =
      summary.company_tenant_id ||
      businessProfile?.tenant_id ||
      getStoredCompanyTenantId();
    setTrackedCommissions((prev) => {
      const next = sortTrackedCommissionsNewestFirst(
        upsertTrackedCompanyCommission(prev, entry)
      );
      if (resolvedTenantId) {
        writeCompanyCommissionCache(resolvedTenantId, next);
      }
      return next;
    });
  };

  /** Re-syncs the ledger rows with the server's entry list, when the server sends one. */
  const syncTrackedCommissionsFromServer = (nextComm: CompanyCommissionsSummaryResponse | null) => {
    if (!nextComm || !Array.isArray(nextComm.items)) return;
    const items = nextComm.items;
    const resolvedTenantId =
      summary.company_tenant_id || businessProfile?.tenant_id || getStoredCompanyTenantId();
    setTrackedCommissions((prev) => {
      const next = reconcileTrackedCommissionsWithServer(prev, items);
      if (resolvedTenantId) writeCompanyCommissionCache(resolvedTenantId, next);
      return next;
    });
  };

  const refreshCommissionsSummaryOnly = async (): Promise<CompanyCommissionsSummaryResponse | null> => {
    try {
      const nextComm = await companyGetCommissionsSummary();
      setCommissions(nextComm);
      syncTrackedCommissionsFromServer(nextComm);
      metricSignatureRef.current = metricSignature(
        summaryReady ? summary : null,
        nextComm
      );
      return nextComm;
    } catch {
      return null;
    }
  };

  const openCommissionCalculatorFromBooking = (params: {
    connectionId?: string;
    agencyId?: string;
    bookingId?: string;
    bookingReference?: string;
    propertyId?: string;
    propertyTitle?: string;
    buyerName?: string;
    agreedPrice?: string | number;
    txType?: "Sale" | "Rent" | "Lease";
    rentalId?: string;
    monthlyRent?: string | number;
  }) => {
    setError(null);
    setCommTxType(params.txType || "Sale");
    setCommBookingId(params.bookingId || "");
    setCommRentalId(params.rentalId || "");
    if (params.agreedPrice !== undefined && params.agreedPrice !== null && String(params.agreedPrice).trim() !== "") {
      setCommTxValue(String(params.agreedPrice));
    }
    if (params.monthlyRent !== undefined && params.monthlyRent !== null) {
      setCommMonthlyRent(String(params.monthlyRent));
    }
    const metaConn =
      (params.connectionId ? connectionsById.get(params.connectionId) : undefined) ||
      (params.agencyId ? connectionsByAgencyId.get(params.agencyId) : undefined) ||
      (params.bookingId && bookingReqMetaByBookingId.get(params.bookingId)?.agencyId
        ? connectionsByAgencyId.get(bookingReqMetaByBookingId.get(params.bookingId)!.agencyId)
        : undefined);
    if (metaConn) {
      setCommConnId(metaConn.id);
    } else if (!commConnId) {
      const firstActive =
        connections.find((c) => c.status === "Active") || connections[0];
      if (firstActive) setCommConnId(firstActive.id);
    }
    handleSelectTab("commissions");
  };

  const handleSelectCommissionBooking = (bookingId: string) => {
    setCommBookingId(bookingId);
    setCommRentalId("");
    const booking = bookingsById.get(bookingId);
    const meta = bookingReqMetaByBookingId.get(bookingId);
    const reqFallback = (serverBookingRequests || []).find((r) => r.booking_id === bookingId);
    if (booking || meta || reqFallback) {
      setCommTxType("Sale");
      const priceVal =
        booking?.agreed_price ?? reqFallback?.agreed_price ?? reqFallback?.proposed_price ?? null;
      if (priceVal !== undefined && priceVal !== null && String(priceVal).trim() !== "") {
        setCommTxValue(String(priceVal));
      }
      if (meta?.agencyId && !commConnId) {
        const matchedConn = connectionsByAgencyId.get(meta.agencyId);
        if (matchedConn) setCommConnId(matchedConn.id);
      }
    }
  };

  const handleSelectCommissionRental = (rentalAgreementId: string) => {
    setCommRentalId(rentalAgreementId);
    setCommBookingId("");
    const ag = rentalAgreementById.get(rentalAgreementId);
    const req = reqByRentalAgreementId.get(rentalAgreementId);
    if (ag || req) {
      const typeStr = String(ag?.agreement_type || req?.booking_type || "").toLowerCase();
      setCommTxType(typeStr === "lease" ? "Lease" : "Rent");
      const rentVal = Number(
        ag?.rent_amount ?? req?.approved_rent_amount ?? req?.proposed_rent_amount ?? 0
      );
      if (rentVal > 0) {
        setCommMonthlyRent(String(rentVal));
        setCommTxValue(String(rentVal));
      }
    }
  };

  const handleCreateCommissionEntry = async (e: FormEvent) => {
    e.preventDefault();
    if (commActionLockRef.current) return;
    setError(null);
    if (!perms.manageCommissions) return denyAction("create commission entries");
    if (!commConnId) {
      setError("Select an agency connection first.");
      return;
    }
    if (selectedCommConn && selectedCommConn.status !== "Active") {
      setError(`Connection status is '${selectedCommConn.status}'. Only Active agency partnerships can calculate commissions.`);
      return;
    }
    if (!resolvedCommRuleBundle.isAccepted) {
      setError("This connection does not have an accepted mutually signed agreement version yet. Sign and activate the connection before calculating commissions.");
      return;
    }
    if (bookingAgencyMismatch && selectedBookingAgencyMeta) {
      setError(
        `Selected booking belongs to '${selectedBookingAgencyMeta.agencyName || "another agency"}', not '${selectedCommConn?.agency_name || "the selected agency"}'.`
      );
      return;
    }
    if (duplicateCommissionForSelectedBooking) {
      setError(
        `Commission #${duplicateCommissionForSelectedBooking.id.slice(0, 8).toUpperCase()} (${mapCommissionStatusLabel(duplicateCommissionForSelectedBooking.status)}) already exists for this booking.`
      );
      return;
    }
    if (!commissionCalculationPreview.isValid) {
      setError(commissionCalculationPreview.validationError || "Enter valid commission calculation inputs.");
      return;
    }

    commActionLockRef.current = true;
    setSubmitting(true);
    try {
      const selectedBooking = commBookingId ? bookingsById.get(commBookingId) : undefined;
      const bookingMeta = commBookingId ? bookingReqMetaByBookingId.get(commBookingId) : undefined;
      const selectedAgreement = commRentalId ? rentalAgreementById.get(commRentalId) : undefined;
      const selectedRental = commRentalId ? reqByRentalAgreementId.get(commRentalId) : undefined;
      const relatedProperty = selectedBooking?.property_id
        ? propertiesById.get(selectedBooking.property_id)
        : selectedAgreement?.property_id
          ? propertiesById.get(selectedAgreement.property_id)
          : selectedRental?.property_id
            ? propertiesById.get(selectedRental.property_id)
            : undefined;

      const roundedTxValue = roundMoney2(Number(commTxValue));
      const roundedTax = roundMoney2(Number(commTaxDeduction || 0) || 0);
      const roundedOther = roundMoney2(Number(commOtherDeductions || 0) || 0);

      const res = await companyCreateCommission({
        connection_id: commConnId,
        transaction_type: commTxType,
        transaction_value: roundedTxValue,
        booking_id: commBookingId.trim() || null,
        rental_agreement_id: commRentalId.trim() || null,
        tax_deduction: roundedTax,
        other_deductions: roundedOther,
        notes: commCalcNotes.trim() || null,
      });

      persistTrackedCommission({
        id: res.id,
        connection_id: commConnId,
        agency_id: selectedCommConn?.agency_id ?? null,
        agency_name: selectedCommConn?.agency_name || selectedCommConn?.agency_code || "Agency Partner",
        booking_id: commBookingId.trim() || null,
        booking_reference:
          bookingMeta?.bookingReference ||
          (commBookingId.trim() ? `#${commBookingId.trim().slice(0, 8).toUpperCase()}` : null),
        rental_agreement_id: commRentalId.trim() || null,
        property_id:
          relatedProperty?.id ||
          selectedBooking?.property_id ||
          selectedAgreement?.property_id ||
          selectedRental?.property_id ||
          null,
        property_title:
          relatedProperty?.name || bookingMeta?.propertyName || selectedBooking?.property_name || null,
        client_name:
          bookingMeta?.buyerName ||
          selectedBooking?.buyer_name ||
          selectedAgreement?.customer_name ||
          selectedRental?.customer_name ||
          null,
        payer: activeAgreementRule?.payer || "company",
        transaction_type: commTxType,
        structure: activeAgreementRule?.structure || commissionCalculationPreview.structure,
        rate_or_value:
          activeAgreementRule?.structure === "one_month_rent"
            ? 1
            : activeAgreementRule?.value ?? commissionCalculationPreview.rateOrFixedValue,
        transaction_value: roundedTxValue,
        gross_commission: String(res.gross_commission),
        tax_deduction: roundedTax,
        other_deductions: roundedOther,
        net_payable: String(res.net_payable),
        status: res.status || "Eligible",
        payment_due_days: activeAgreementRule?.payment_due_days ?? 15,
        notes: commCalcNotes.trim() || null,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        source: "workspace_created",
      });

      await refreshCommissionsSummaryOnly();
      setCommBookingId("");
      setCommRentalId("");
      setCommTxValue("");
      setCommMonthlyRent("");
      setCommTaxDeduction("0");
      setCommOtherDeductions("0");
      setCommCalcNotes("");
      showToast(
        `Commission #${res.id.slice(0, 8).toUpperCase()} calculated (${formatInrCurrency(res.net_payable)} · ${mapCommissionStatusLabel(res.status)}). Agency notified.`
      );
      void loadAll({ silent: true });
    } catch (err: any) {
      setError(formatWorkflowApiError(err, "Failed to calculate commission entry."));
    } finally {
      commActionLockRef.current = false;
      setSubmitting(false);
    }
  };

  const handleSubmitCommissionApprove = async (e: FormEvent) => {
    e.preventDefault();
    if (commActionLockRef.current) return;
    if (!commApproveTarget) return;
    if (!perms.manageCommissions) return denyAction("approve commissions");
    if (!canCompanyTransitionCommission(commApproveTarget.status, "Approve")) {
      setModalError(
        `Cannot approve commission from status '${mapCommissionStatusLabel(commApproveTarget.status)}'.`
      );
      return;
    }

    commActionLockRef.current = true;
    setSubmitting(true);
    setModalError(null);
    setError(null);
    try {
      const res = await companyCommissionAction(commApproveTarget.id, {
        action: "Approve",
        notes: commApproveNotes.trim() || null,
      });
      if (!res || String(res.status || "").trim().toLowerCase() !== "approved") {
        setModalError(
          `Unexpected response status '${res?.status || "unknown"}' returned by approval API.`
        );
        return;
      }
      persistTrackedCommission({
        ...commApproveTarget,
        status: res.status,
        approved_at: new Date().toISOString(),
        notes: commApproveNotes.trim() || commApproveTarget.notes || null,
        updated_at: new Date().toISOString(),
      });
      await refreshCommissionsSummaryOnly();
      setCommApproveTarget(null);
      setCommApproveNotes("");
      showToast(
        `Commission #${res.id.slice(0, 8).toUpperCase()} moved to ${mapCommissionStatusLabel(res.status)}. Agency notified.`
      );
      void loadAll({ silent: true });
    } catch (err: any) {
      const conflictStatus = extractConflictCommissionStatus(err);
      if (conflictStatus) {
        persistTrackedCommission({
          ...commApproveTarget,
          status: conflictStatus,
          updated_at: new Date().toISOString(),
        });
        await refreshCommissionsSummaryOnly();
      }
      setModalError(formatWorkflowApiError(err, "Failed to approve commission entry."));
    } finally {
      commActionLockRef.current = false;
      setSubmitting(false);
    }
  };

  const handleSubmitCommissionPay = async (e: FormEvent) => {
    e.preventDefault();
    if (commActionLockRef.current) return;
    if (!commPayTarget) return;
    if (!perms.manageCommissions) return denyAction("record commission payments");

    const validation = validateCommissionPaymentSubmission({
      entryStatus: commPayTarget.status,
      approvedAmount: commPayTarget.net_payable,
      amountBeingPaid: commPayAmount,
      payoutReference: commPayReference,
      paymentDate: commPayDate,
      paymentMethod: commPayMethod,
      notes: commPayNotes,
      confirmed: commPayConfirmed,
      isManualLookup: commPayTarget.source === "manual_lookup" && Number(commPayTarget.net_payable || 0) <= 0,
      todayIso: getLocalIsoDate(),
    });
    if (!validation.ok) {
      setModalError(validation.error);
      return;
    }

    commActionLockRef.current = true;
    setSubmitting(true);
    setModalError(null);
    setError(null);
    try {
      const res = await companyCommissionAction(commPayTarget.id, {
        action: "MarkPaid",
        payout_reference: validation.trimmedReference,
        notes: validation.formattedNotes,
      });
      if (!res || String(res.status || "").trim().toLowerCase() !== "paid") {
        setModalError(
          `Unexpected response status '${res?.status || "unknown"}' returned by payment API.`
        );
        return;
      }
      persistTrackedCommission({
        ...commPayTarget,
        net_payable:
          Number(commPayTarget.net_payable || 0) > 0
            ? commPayTarget.net_payable
            : String(validation.parsedAmount),
        status: res.status,
        payout_reference: res.payout_reference || validation.trimmedReference,
        payment_method: formatCommissionPaymentMethodLabel(commPayMethod),
        payment_date: commPayDate.trim(),
        paid_at: new Date().toISOString(),
        notes: validation.formattedNotes,
        updated_at: new Date().toISOString(),
      });
      await refreshCommissionsSummaryOnly();
      const recordedAmtLabel = formatInrCurrency(
        Number(commPayTarget.net_payable || 0) > 0
          ? commPayTarget.net_payable
          : validation.parsedAmount
      );
      setCommPayTarget(null);
      setCommPayAmount("");
      setCommPayReference("");
      setCommPayNotes("");
      setCommPayConfirmed(false);
      showToast(
        `Commission payout recorded (${recordedAmtLabel} · UTR: ${res.payout_reference || validation.trimmedReference}). Status updated to Paid.`
      );
      void loadAll({ silent: true });
    } catch (err: any) {
      const conflictStatus = extractConflictCommissionStatus(err);
      if (conflictStatus) {
        persistTrackedCommission({
          ...commPayTarget,
          status: conflictStatus,
          updated_at: new Date().toISOString(),
        });
      }
      await refreshCommissionsSummaryOnly();
      if (isMarkPaidRequiresApprovalError(err)) {
        setModalError(
          "Server rejected payout: this commission is not currently in 'Approved' status (it may still be 'Eligible', already 'Paid', or 'Reversed'). Click Approve or Reject / Reverse on the entry to sync its live server status."
        );
      } else {
        setModalError(formatWorkflowApiError(err, "Failed to record commission payout."));
      }
    } finally {
      commActionLockRef.current = false;
      setSubmitting(false);
    }
  };

  const handleSubmitCommissionReverse = async (e: FormEvent) => {
    e.preventDefault();
    if (commActionLockRef.current) return;
    if (!commReverseTarget) return;
    if (!perms.manageCommissions) return denyAction("reverse commissions");
    if (!canCompanyTransitionCommission(commReverseTarget.status, "Reverse")) {
      setModalError(
        `Cannot reverse commission from status '${mapCommissionStatusLabel(commReverseTarget.status)}'.`
      );
      return;
    }
    if (!commReverseNotes.trim()) {
      setModalError("Provide a rejection or reversal reason.");
      return;
    }

    commActionLockRef.current = true;
    setSubmitting(true);
    setModalError(null);
    setError(null);
    try {
      const res = await companyCommissionAction(commReverseTarget.id, {
        action: "Reverse",
        notes: commReverseNotes.trim(),
      });
      persistTrackedCommission({
        ...commReverseTarget,
        status: res.status || "Reversed",
        notes: commReverseNotes.trim(),
        updated_at: new Date().toISOString(),
      });
      await refreshCommissionsSummaryOnly();
      setCommReverseTarget(null);
      setCommReverseNotes("");
      showToast(`Commission #${res.id.slice(0, 8).toUpperCase()} rejected / reversed. Agency notified.`);
      void loadAll({ silent: true });
    } catch (err: any) {
      const conflictStatus = extractConflictCommissionStatus(err);
      if (conflictStatus) {
        persistTrackedCommission({
          ...commReverseTarget,
          status: conflictStatus,
          updated_at: new Date().toISOString(),
        });
      }
      await refreshCommissionsSummaryOnly();
      setModalError(formatWorkflowApiError(err, "Failed to reject / reverse commission entry."));
    } finally {
      commActionLockRef.current = false;
      setSubmitting(false);
    }
  };

  const filteredTrackedCommissions = useMemo(() => {
    const selectedFilterAgencyId =
      commAgencyFilter !== "all" ? connectionsById.get(commAgencyFilter)?.agency_id : undefined;
    return sortTrackedCommissionsNewestFirst(
      trackedCommissions.filter((item) => {
        if (!matchesCommissionStatusFilter(item.status, commStatusFilter)) {
          return false;
        }
        if (commAgencyFilter !== "all") {
          const matchesConn = item.connection_id === commAgencyFilter;
          const matchesAgencyDirect = item.agency_id === commAgencyFilter;
          const matchesFilterConnAgency = Boolean(
            selectedFilterAgencyId && item.agency_id === selectedFilterAgencyId
          );
          if (!matchesConn && !matchesAgencyDirect && !matchesFilterConnAgency) {
            return false;
          }
        }
        return true;
      })
    );
  }, [trackedCommissions, commStatusFilter, commAgencyFilter, connectionsById]);

  /** Entries the server counts (company-paid only) that the ledger below cannot show. */
  const commissionLedgerGap = useMemo(() => {
    if (!commissions || Array.isArray(commissions.items)) return 0;
    const listed = trackedCommissions.filter(
      (e) => String(e.payer || "company").trim().toLowerCase() !== "customer"
    ).length;
    return Math.max(0, (Number(commissions.total_entries) || 0) - listed);
  }, [commissions, trackedCommissions]);

  return (
    <div className="company-agency-page">
      <header className="company-agency-header">
        <div className="caa-heading">
          <h1>Real Estate Agency Collaboration</h1>
          <p className="company-agency-subtitle">
            Invite broker agencies, manage shared property permissions, sign agreements, and track commissions.
          </p>
          <nav className="caa-quicklinks" aria-label="Related workspaces">
            <Link to="/real-estate/site-visits" className="caa-quicklink">
              <span>Site Visits Queue</span>
              <ChevronRightIcon size={13} />
            </Link>
            <Link to="/real-estate/owner-dashboard" className="caa-quicklink">
              <span>Property Owners</span>
              <ChevronRightIcon size={13} />
            </Link>
            <Link to="/agency/login" className="caa-quicklink">
              <span>Open Agency Portal</span>
              <ChevronRightIcon size={13} />
            </Link>
          </nav>
        </div>
        <div className="caa-header-actions">
          <button
            type="button"
            className="caa-btn caa-btn-secondary"
            onClick={() => void loadAll()}
          >
            <RefreshIcon size={15} />
            <span>Refresh</span>
          </button>
          {perms.manageConnections && (
            <button
              type="button"
              className="caa-btn caa-btn-primary"
              onClick={() => setShowInviteModal(true)}
            >
              <PlusIcon size={15} />
              <span>Invite Agency</span>
            </button>
          )}
        </div>
      </header>

      {notice && (
        <div className="caa-alert caa-alert-success" role="status">
          <CheckCircleIcon size={18} />
          <span>{notice}</span>
        </div>
      )}

      {createdOnboardUrl && (
        <div className="caa-alert caa-alert-info">
          <div>
            <strong>Agency Onboarding Link Ready:</strong>
            <p className="caa-alert-link">
              <a href={createdOnboardUrl} target="_blank" rel="noreferrer">
                {createdOnboardUrl}
              </a>
            </p>
          </div>
        </div>
      )}

      {error && (
        <div className="caa-alert caa-alert-danger" role="alert">
          <AlertCircleIcon size={18} />
          <span>{error}</span>
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="company-agency-tabs" role="tablist">
        {(
          [
            { id: "overview", label: "Overview" },
            { id: "connections", label: "Connected Agencies", count: connections.length },
            { id: "offers", label: "Property Offers", count: agencyOfferRows.length },
            {
              id: "booking-requests",
              label: "Booking Requests",
              count: Math.max(
                bookingRequestNotifications.length,
                summary.operations_queue.pending_agency_booking_requests
              ),
            },
            {
              id: "commissions",
              label: "Commissions",
              count: commissions?.total_entries ?? trackedCommissions.length,
            },
            { id: "invitations", label: "Invitations", count: invitations.length },
            { id: "profile", label: "Real Estate Profile" },
          ] as { id: string; label: string; count?: number }[]
        ).map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.id}
            onClick={() => handleSelectTab(tab.id as CompanyCollabTab)}
            className={`company-agency-tab ${activeTab === tab.id ? "active" : ""}`}
          >
            <span>{tab.label}</span>
            {tab.count !== undefined && (
              <span className="caa-tab-count">{formatCount(tab.count)}</span>
            )}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="company-agency-card" role="status" aria-busy="true">
          <p className="company-agency-subtitle">Loading collaboration metrics...</p>
        </div>
      ) : activeTab === "overview" ? (
        <div className="caa-kpi-grid">
          {/* Active agencies */}
          <section className="caa-kpi" aria-label="Active agencies">
            <span className="caa-kpi-label">Active Agencies</span>
            <span className="caa-kpi-value">
              {summaryReady ? formatCount(summary.agencies.active) : "—"}
            </span>
            {summaryReady ? (
              <dl className="caa-kpi-rows">
                <div className="caa-kpi-row">
                  <dt>Pending</dt>
                  <dd>{formatCount(summary.agencies.pending)}</dd>
                </div>
                <div className="caa-kpi-row">
                  <dt>Suspended</dt>
                  <dd>{formatCount(summary.agencies.suspended)}</dd>
                </div>
              </dl>
            ) : (
              <span className="caa-kpi-caption">Unavailable. Use Refresh.</span>
            )}
          </section>

          {/* Available inventory */}
          <section className="caa-kpi" aria-label="Available inventory">
            <span className="caa-kpi-label">Available Inventory</span>
            <span className="caa-kpi-value">
              {summaryReady ? formatCount(summary.inventory.available) : "—"}
              {summaryReady && (
                <span className="caa-kpi-value-of">
                  of {formatCount(summary.inventory.total)} properties
                </span>
              )}
            </span>
            {summaryReady ? (
              <>
                {summary.inventory.total > 0 && (
                  <div className="caa-stack" aria-hidden="true">
                    {(
                      [
                        ["available", summary.inventory.available],
                        ["reserved", summary.inventory.reserved],
                        ["booked", summary.inventory.booked],
                        ["sold", summary.inventory.sold],
                      ] as [string, number][]
                    ).map(([key, value]) =>
                      value > 0 ? (
                        <span
                          key={key}
                          className={`caa-stack-seg caa-seg-${key}`}
                          style={{ width: `${(value / summary.inventory.total) * 100}%` }}
                        />
                      ) : null
                    )}
                  </div>
                )}
                <dl className="caa-kpi-rows">
                  <div className="caa-kpi-row">
                    <dt><i className="caa-dot caa-seg-available" />Available</dt>
                    <dd>{formatCount(summary.inventory.available)}</dd>
                  </div>
                  <div className="caa-kpi-row">
                    <dt><i className="caa-dot caa-seg-reserved" />Reserved</dt>
                    <dd>{formatCount(summary.inventory.reserved)}</dd>
                  </div>
                  <div className="caa-kpi-row">
                    <dt><i className="caa-dot caa-seg-booked" />Booked</dt>
                    <dd>{formatCount(summary.inventory.booked)}</dd>
                  </div>
                  <div className="caa-kpi-row">
                    <dt><i className="caa-dot caa-seg-sold" />Sold</dt>
                    <dd>{formatCount(summary.inventory.sold)}</dd>
                  </div>
                </dl>
              </>
            ) : (
              <span className="caa-kpi-caption">Unavailable. Use Refresh.</span>
            )}
          </section>

          {/* Pending agency approvals */}
          <section className="caa-kpi" aria-label="Pending agency approvals">
            <span className="caa-kpi-label">Pending Agency Approvals</span>
            <span className={`caa-kpi-value ${summaryReady && pendingOpsCount > 0 ? "is-attention" : ""}`}>
              {summaryReady ? formatCount(pendingOpsCount) : "—"}
            </span>
            {summaryReady ? (
              <div className="caa-kpi-rows caa-kpi-actions">
                <Link to="/real-estate/site-visits" className="caa-kpi-row caa-kpi-row-action">
                  <span>Site visits</span>
                  <span className="caa-kpi-row-end">
                    <b className={summary.operations_queue.pending_site_visit_approvals > 0 ? "is-due" : ""}>
                      {formatCount(summary.operations_queue.pending_site_visit_approvals)}
                    </b>
                    <ChevronRightIcon size={13} />
                  </span>
                </Link>
                <button
                  type="button"
                  className="caa-kpi-row caa-kpi-row-action"
                  onClick={() => handleSelectTab("offers")}
                >
                  <span>Property offers</span>
                  <span className="caa-kpi-row-end">
                    <b className={summary.operations_queue.pending_offers > 0 ? "is-due" : ""}>
                      {formatCount(summary.operations_queue.pending_offers)}
                    </b>
                    <ChevronRightIcon size={13} />
                  </span>
                </button>
                <button
                  type="button"
                  className="caa-kpi-row caa-kpi-row-action"
                  onClick={() => handleSelectTab("booking-requests")}
                >
                  <span>Booking requests</span>
                  <span className="caa-kpi-row-end">
                    <b className={summary.operations_queue.pending_agency_booking_requests > 0 ? "is-due" : ""}>
                      {formatCount(summary.operations_queue.pending_agency_booking_requests)}
                    </b>
                    <ChevronRightIcon size={13} />
                  </span>
                </button>
                <div className="caa-kpi-row">
                  <span>Payments</span>
                  <span className="caa-kpi-row-end">
                    <b className={summary.operations_queue.pending_payment_verifications > 0 ? "is-due" : ""}>
                      {formatCount(summary.operations_queue.pending_payment_verifications)}
                    </b>
                    <span className="caa-chevron-spacer" />
                  </span>
                </div>
              </div>
            ) : (
              <span className="caa-kpi-caption">Unavailable. Use Refresh.</span>
            )}
            <div className="caa-kpi-foot">
              <Link to="/real-estate/owner-dashboard" className="caa-kpi-link">
                Owners &amp; Mandates →
              </Link>
            </div>
          </section>

          {/* Commissions payable */}
          <section className="caa-kpi" aria-label="Commissions payable">
            <span className="caa-kpi-label">Commissions Payable</span>
            <span className="caa-kpi-value">
              {commissions ? formatInrCurrency(commissionPayable(commissions)) : "—"}
            </span>
            {commissions ? (
              <>
                <span className="caa-kpi-caption">
                  Outstanding · {formatCount(commissions.total_entries)}{" "}
                  {commissions.total_entries === 1 ? "entry" : "entries"}
                </span>
                <dl className="caa-kpi-rows">
                  <div className="caa-kpi-row">
                    <dt>Eligible</dt>
                    <dd>{formatInrCurrency(commissions.eligible_total)}</dd>
                  </div>
                  <div className="caa-kpi-row">
                    <dt>Approved</dt>
                    <dd>{formatInrCurrency(commissions.approved_total)}</dd>
                  </div>
                  <div className="caa-kpi-row">
                    <dt>Paid</dt>
                    <dd>{formatInrCurrency(commissions.paid_total)}</dd>
                  </div>
                </dl>
              </>
            ) : (
              <span className="caa-kpi-caption">Unavailable. Use Refresh.</span>
            )}
            <div className="caa-kpi-foot">
              <button
                type="button"
                className="caa-kpi-link"
                onClick={() => handleSelectTab("commissions")}
              >
                Manage Agency Commissions →
              </button>
            </div>
          </section>
        </div>
      ) : activeTab === "connections" ? (
        <div className="company-agency-card">
          {connections.length === 0 ? (
            <div style={{ textAlign: "center", padding: 32 }}>
              <BuildingIcon size={36} color="#64748b" style={{ marginBottom: 10 }} />
              <p className="company-agency-subtitle" style={{ margin: 0 }}>
                No agency connections yet. Click "Invite Agency" to partner with a broker.
              </p>
            </div>
          ) : (
            <div className="company-agency-table-wrap">
              <table className="company-agency-table">
                <thead>
                  <tr>
                    <th>Agency</th>
                    <th>Mode</th>
                    <th>Permissions</th>
                    <th>Sharing Scope</th>
                    <th>Status</th>
                    <th style={{ textAlign: "right" }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {connections.map((c) => {
                    const statusClass = (c.status || "pending").toLowerCase().replace(/\s+/g, "-");
                    return (
                      <tr key={c.id}>
                        <td>
                          <strong>{c.agency_name || c.agency_code || "Agency"}</strong>
                          <div className="company-agency-subtitle" style={{ fontSize: "0.75rem" }}>
                            #{c.agency_code || "—"}
                          </div>
                        </td>
                        <td>{c.agency_operating_mode || "free_external"}</td>
                        <td>
                          <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                            {c.permissions?.sale && <span className="agency-badge active">Sale</span>}
                            {c.permissions?.rent && <span className="agency-badge active">Rent</span>}
                            {c.permissions?.lease && <span className="agency-badge active">Lease</span>}
                          </div>
                        </td>
                        <td>
                          <select
                            aria-label="Sharing scope"
                            disabled={!perms.manageConnections}
                            title={perms.manageConnections ? undefined : "Requires permission to manage agency connections"}
                            value={c.sharing_scope === "all_eligible" ? "all_eligible" : "selected_properties"}
                            onChange={(e) =>
                              void handleConnAction(
                                c.id,
                                e.target.value === "all_eligible" ? "scope_all" : "scope_selected"
                              )
                            }
                            className="company-agency-input"
                            style={{ width: "auto", padding: "4px 8px", fontSize: "0.75rem" }}
                          >
                            <option value="all_eligible">All Eligible</option>
                            <option value="selected_properties">Selected Properties</option>
                          </select>
                        </td>
                        <td>
                          <span className={`agency-badge ${statusClass}`}>{c.status}</span>
                        </td>
                        <td style={{ textAlign: "right" }}>
                          <div style={{ display: "inline-flex", gap: 6, flexWrap: "wrap", justifyContent: "flex-end" }}>
                            <button
                              type="button"
                              className="company-agency-btn-secondary"
                              onClick={() => void openConnModal(c)}
                              style={{ padding: "4px 10px", fontSize: "0.75rem", display: "inline-flex", alignItems: "center", gap: 4 }}
                            >
                              <FileSignatureIcon size={12} /> Agreement
                            </button>
                            {perms.manageConnections && c.status === "Agreement Pending" && (
                              <button
                                type="button"
                                className="agency-btn-action"
                                onClick={() => void handleConnAction(c.id, "activate")}
                                style={{ padding: "4px 10px", fontSize: "0.75rem" }}
                              >
                                Activate
                              </button>
                            )}
                            {perms.manageConnections && c.status === "Active" && (
                              <button
                                type="button"
                                className="company-agency-btn-secondary"
                                onClick={() => void handleConnAction(c.id, "suspend")}
                                style={{ padding: "4px 10px", fontSize: "0.75rem" }}
                              >
                                Suspend
                              </button>
                            )}
                            {perms.manageConnections && c.status === "Suspended" && (
                              <button
                                type="button"
                                className="agency-btn-action"
                                onClick={() => void handleConnAction(c.id, "resume")}
                                style={{ padding: "4px 10px", fontSize: "0.75rem" }}
                              >
                                Resume
                              </button>
                            )}
                            {/* Backend POST .../terminate is available from Active or Suspended; the reason is mandatory. */}
                            {perms.manageConnections && (c.status === "Active" || c.status === "Suspended") && (
                              <button
                                type="button"
                                className="company-agency-btn-secondary"
                                onClick={() => void handleConnAction(c.id, "terminate")}
                                style={{ padding: "4px 10px", fontSize: "0.75rem", color: "#ef4444" }}
                              >
                                Terminate
                              </button>
                            )}
                            {perms.manageConnections && (c.status === "Pending" || c.status === "Counterproposed" || c.status === "Sent") && (
                              <button
                                type="button"
                                className="company-agency-btn-secondary"
                                onClick={() => void handleConnAction(c.id, "reject")}
                                style={{ padding: "4px 10px", fontSize: "0.75rem", color: "#ef4444" }}
                              >
                                Reject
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
          )}
        </div>
      ) : activeTab === "offers" ? (
        <div className="company-agency-card">
          <div className="agency-card-head">
            <div>
              <h2 className="agency-card-title" style={{ color: "inherit" }}>
                Agency Property Offers &amp; Negotiations ({summary.operations_queue.pending_offers} Pending)
              </h2>
              <p className="company-agency-subtitle">
                Review incoming client offers submitted by partner agencies and issue Accept, Counteroffer, or Reject decisions.
              </p>
            </div>
          </div>

          {agencyOfferRows.length === 0 ? (
            <div style={{ textAlign: "center", padding: 32 }}>
              <p className="company-agency-subtitle" style={{ margin: 0 }}>
                {offersLoadFailed
                  ? "Property offers could not be loaded. Use Refresh to try again."
                  : "No agency property offers received yet."}
              </p>
            </div>
          ) : (
            <div className="company-agency-table-wrap">
              <table className="company-agency-table">
                <thead>
                  <tr>
                    <th>Offer ID</th>
                    <th>Property / Details</th>
                    <th>Submitted</th>
                    <th>Status</th>
                    <th style={{ textAlign: "right" }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {agencyOfferRows.map((offer) => {
                    const offerId = String(offer.id);
                    const isHighlighted = Boolean(recordIdParam && offerId === recordIdParam);
                    const decided = decidedOfferStatuses[offerId];
                    // The server's status wins. A decision just made shows at once, before the
                    // reload finishes; a stale "Pending" saved by an older version is ignored.
                    const resolvedStatus =
                      offer.status === "Pending" && decided && decided !== "Pending" ? decided : String(offer.status);
                    const offerProperty = offer.property_id ? propertiesById.get(offer.property_id) : undefined;
                    const isExpired =
                      resolvedStatus === "Pending" && offer.expires_at && new Date(offer.expires_at).getTime() < Date.now();
                    return (
                      <tr
                        key={offerId}
                        style={isHighlighted ? { background: "rgba(59, 130, 246, 0.14)" } : undefined}
                      >
                        <td>
                          <code>#{offerId.slice(0, 8).toUpperCase()}</code>
                          {unreadOfferIds.has(offerId) && (
                            <div style={{ fontSize: "0.7rem", color: "#60a5fa", fontWeight: 600 }}>Unread</div>
                          )}
                          <NewRequestTag createdAt={offer.created_at} show={resolvedStatus === "Pending"} />
                        </td>
                        <td>
                          <strong>{`Offer on ${offerProperty?.name || "property"}`}</strong>
                          <div className="company-agency-subtitle" style={{ fontSize: "0.8rem" }}>
                            {offer.customer_name ? `${offer.customer_name} · ` : ""}
                            {formatInrCurrency(offer.offered_price)}
                            {offer.terms ? ` · ${offer.terms}` : ""}
                          </div>
                        </td>
                        <td>{offer.created_at ? new Date(offer.created_at).toLocaleString() : "—"}</td>
                        <td>
                          <span className={`agency-badge ${resolvedStatus.toLowerCase()}`}>{resolvedStatus}</span>
                          {isExpired && (
                            <div style={{ fontSize: "0.7rem", color: "#fbbf24", fontWeight: 600 }}>Past its expiry</div>
                          )}
                        </td>
                        <td style={{ textAlign: "right" }}>
                          {resolvedStatus === "Pending" && perms.decideOffers ? (
                            <button
                              type="button"
                              className="agency-btn-action"
                              style={{ padding: "5px 12px", fontSize: "0.75rem" }}
                              onClick={() => {
                                setOfferActionId(offerId);
                                setOfferDecisionType("Accept");
                                setOfferCounterPrice("");
                                setOfferNotes("");
                                setError(null);
                              }}
                            >
                              Respond to Offer
                            </button>
                          ) : resolvedStatus === "Countered" ? (
                            <span style={{ fontSize: "0.78rem", color: "#fbbf24", fontWeight: 600 }}>
                              Countered · Awaiting Agency Reply
                            </span>
                          ) : resolvedStatus === "Accepted" ? (
                            <span style={{ fontSize: "0.78rem", color: "#34d399", fontWeight: 600 }}>
                              Offer Accepted
                            </span>
                          ) : resolvedStatus === "Rejected" ? (
                            <span style={{ fontSize: "0.78rem", color: "#f87171", fontWeight: 600 }}>
                              Offer Declined
                            </span>
                          ) : (
                            <span style={{ fontSize: "0.78rem", color: "var(--ag-text-muted, #94a3b8)" }}>
                              {resolvedStatus}
                            </span>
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
      ) : activeTab === "booking-requests" ? (
        <div className="caa-stack-col">
          {/* Partner Site Visit FCFS Queue Shortcut */}
          <div className="caa-strip">
            <div className="caa-strip-text">
              <strong>
                Partner Site Visit Approvals
                <span className="caa-count-chip is-warning">
                  {summary.operations_queue.pending_site_visit_approvals} Pending
                </span>
              </strong>
              <p>
                Review agency site visit requests in First-Come-First-Served chronological order and inspect overlapping slot conflicts.
              </p>
            </div>
            <Link to="/real-estate/site-visits" className="caa-btn caa-btn-secondary">
              <span>Open Site Visits FCFS Queue</span>
              <ChevronRightIcon size={14} />
            </Link>
          </div>

          <section className="company-agency-card caa-panel">
            <header className="caa-panel-head">
              <div>
                <h2 className="caa-panel-title">
                  Agency Sale Booking Requests
                  <span className="caa-count-chip is-warning">
                    {summary.operations_queue.pending_agency_booking_requests} Pending
                  </span>
                </h2>
                <p className="company-agency-subtitle">
                  Approve or reject incoming partner Sale booking requests, set token &amp; agreement terms, verify payment proof, and confirm final bookings.
                </p>
              </div>
            </header>

            {bookingRequestNotifications.length === 0 ? (
              <div className="caa-empty">
                <p className="company-agency-subtitle">
                  {summary.operations_queue.pending_agency_booking_requests > 0
                    ? `${summary.operations_queue.pending_agency_booking_requests} agency booking request(s) pending review.`
                    : "No incoming agency booking request notifications yet."}
                </p>
              </div>
            ) : (
              <div className="company-agency-table-wrap caa-br-wrap">
                <table className="company-agency-table caa-br-table">
                  <colgroup>
                    <col className="caa-br-col-req" />
                    <col className="caa-br-col-prop" />
                    <col className="caa-br-col-pay" />
                    <col className="caa-br-col-agr" />
                    <col className="caa-br-col-status" />
                    <col className="caa-br-col-action" />
                  </colgroup>
                  <thead>
                    <tr>
                      <th>Request / Booking</th>
                      <th>Property, Buyer &amp; Terms</th>
                      <th>Payment &amp; Installments</th>
                      <th>Agreement</th>
                      <th>Status</th>
                      <th className="caa-th-right">Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {bookingRequestNotifications.map((notif) => {
                      const reqId = notif.related_record_id || "";
                      const serverReq = reqId ? serverBookingRequestsById.get(reqId) : undefined;
                      const isHighlighted = Boolean(recordIdParam && reqId === recordIdParam);
                      const decided = reqId ? decidedBookingStatuses[reqId] : undefined;
                      const resolvedStatus = reqId ? resolveBookingRequestStatus(reqId) : "Requested";
                      const liveBooking = decided?.bookingId ? bookingsById.get(decided.bookingId) : undefined;
                      const prop = liveBooking?.property_id ? propertiesById.get(liveBooking.property_id) : undefined;
                      const proofs = liveBooking ? paymentProofsByBookingId[liveBooking.id] || [] : [];
                      const collSummary = liveBooking ? collectionsByBookingId[liveBooking.id] : undefined;
                      const bookingPlan = liveBooking ? paymentPlansByBookingId[liveBooking.id] : undefined;
                      const planMetrics = summarizeInstallmentPlanMetrics(bookingPlan, collSummary);
                      const verifiedPaid = proofs
                        .filter((p) => String(p.status || "").toLowerCase() === "verified")
                        .reduce((sum, p) => sum + Number(p.amount || 0), 0);
                      const hasPendingProof = proofs.some((p) => {
                        const st = String(p.status || "").toLowerCase();
                        return st === "pending" || st === "under verification";
                      });
                      const hasFailedProof =
                        !hasPendingProof &&
                        verifiedPaid === 0 &&
                        proofs.some((p) => {
                          const st = String(p.status || "").toLowerCase();
                          return st === "failed" || st === "rejected";
                        });
                      const agreedAmt = decided?.agreedPrice || (liveBooking?.agreed_price ? String(liveBooking.agreed_price) : "");
                      const tokenAmt = decided?.bookingAmount || (liveBooking?.booking_amount ? String(liveBooking.booking_amount) : "");
                      const parsedNotifAmounts = parseCompanyBookingNotificationAmounts(notif.message);
                      const propertyPriceNum = Number(
                        agreedAmt ||
                        liveBooking?.agreed_price ||
                        collSummary?.agreed_price ||
                        parsedNotifAmounts.proposedPrice ||
                        0
                      );
                      const tokenAmtNum = Number(tokenAmt || liveBooking?.booking_amount || 0);
                      const authoritativePaid = collSummary
                        ? Number(collSummary.net_collected ?? collSummary.total_verified ?? verifiedPaid)
                        : verifiedPaid;
                      const authoritativeRemaining = collSummary
                        ? Math.max(0, Number(collSummary.outstanding_balance ?? 0))
                        : Math.max(0, propertyPriceNum - authoritativePaid);
                      const pendingVerifAmt = collSummary
                        ? Math.max(0, Number(collSummary.pending_payments ?? 0))
                        : proofs
                          .filter((p) => {
                            const st = String(p.status || "").toLowerCase();
                            return st === "pending" || st === "under verification";
                          })
                          .reduce((s, p) => s + Number(p.amount || 0), 0);
                      const isBookingFullyPaid =
                        propertyPriceNum > 0 && authoritativePaid > 0 && authoritativeRemaining <= 0;
                      const derivedPaymentInput = isBookingFullyPaid
                        ? "Fully Paid"
                        : tokenAmtNum > 0 && authoritativePaid > tokenAmtNum
                          ? "Partial Payment"
                          : tokenAmtNum > 0 && authoritativePaid >= tokenAmtNum
                            ? "Token Paid"
                            : authoritativePaid > 0
                              ? "Partial Payment"
                              : hasPendingProof || pendingVerifAmt > 0
                                ? "Under Verification"
                                : hasFailedProof
                                  ? "Failed"
                                  : undefined;
                      const paymentStageLabel = resolveAgencyBookingDisplayStatus(
                        isBookingFullyPaid ? "Completed" : resolvedStatus,
                        derivedPaymentInput
                      );
                      const agreementStageLabel = resolveSaleAgreementDisplayStatus(
                        decided?.agreementStatus
                      );
                      const badgeClass = getBookingBadgeClass(
                        isBookingFullyPaid ? "Confirmed" : resolvedStatus
                      );
                      const isApprovedOrConfirmed =
                        resolvedStatus === "Approved" || resolvedStatus === "Confirmed";
                      const paymentPref =
                        liveBooking?.payment_preference || collSummary?.payment_preference || null;

                      return (
                        <tr key={notif.id} className={isHighlighted ? "caa-row-highlight" : undefined}>
                          <td>
                            <div className="caa-ref">
                              <code>{serverReq?.request_reference || `#${reqId ? reqId.slice(0, 8).toUpperCase() : notif.id.slice(0, 8).toUpperCase()}`}</code>
                              <NewRequestTag createdAt={notif.created_at} show={resolvedStatus === "Requested"} />
                            </div>
                            {decided?.bookingId && (
                              <div className="caa-meta">
                                Booking {serverReq?.booking_reference || `#${decided.bookingId.slice(0, 8).toUpperCase()}`}
                              </div>
                            )}
                            <div className="caa-meta">
                              {notif.created_at ? formatBookingDateTime(notif.created_at) : "—"}
                            </div>
                          </td>
                          <td>
                            <div className="caa-prop-name">
                              {prop
                                ? `${prop.name} (${prop.city})`
                                : serverReq?.property.name
                                  ? `${serverReq.property.name}${serverReq.property.city ? ` (${serverReq.property.city})` : ""}`
                                  : notif.title}
                            </div>
                            {serverReq ? (
                              <div className="caa-buyer">
                                <div className="caa-buyer-name">
                                  <span className="caa-buyer-label">Buyer</span>
                                  {serverReq.buyer.name}
                                </div>
                                <div className="caa-meta">
                                  {serverReq.buyer.phone || "—"}
                                  {serverReq.buyer.alternate_phone ? ` · Alt ${serverReq.buyer.alternate_phone}` : ""}
                                  {" · "}
                                  {serverReq.buyer.email || "—"}
                                </div>
                                <div className="caa-meta">
                                  Agency <span className="caa-meta-strong">{serverReq.agency.name || "Partner agency"}</span>
                                  {(paymentPref || serverReq.payment_preference) && (
                                    <>
                                      {" · "}Payment <span className="caa-meta-strong">{paymentPref || serverReq.payment_preference}</span>
                                    </>
                                  )}
                                </div>
                              </div>
                            ) : (
                              <div className="caa-meta caa-buyer">
                                {liveBooking
                                  ? `Buyer: ${liveBooking.buyer_name}${paymentPref ? ` · ${paymentPref}` : ""} · `
                                  : ""}
                                {notif.message}
                              </div>
                            )}
                            <div className="caa-terms">
                              {(agreedAmt || parsedNotifAmounts.proposedPrice) && (
                                <span className="caa-term">
                                  {agreedAmt ? "Price " : "Proposed "}
                                  <b>{formatInrCurrency(agreedAmt || parsedNotifAmounts.proposedPrice)}</b>
                                </span>
                              )}
                              {isApprovedOrConfirmed && tokenAmt ? (
                                <span className="caa-term">
                                  Confirmed token <b>{formatInrCurrency(tokenAmt)}</b>
                                </span>
                              ) : resolvedStatus === "Requested" ? (
                                <span className="caa-term is-warning">
                                  {parsedNotifAmounts.provisionalToken
                                    ? `Provisional Token: ${formatInrCurrency(parsedNotifAmounts.provisionalToken)} (Pending Company Confirmation)`
                                    : "Token: Pending Company Determination"}
                                </span>
                              ) : null}
                              {paymentPref === "Installments" ? (
                                <span className={`agency-badge ${planMetrics.hasPlan ? "active" : "pending"}`}>
                                  {planMetrics.hasPlan
                                    ? `Installments: ${planMetrics.completedCount}/${planMetrics.totalScheduled} paid · ${planMetrics.pendingCount} pending`
                                    : "Installments: Schedule Not Set"}
                                </span>
                              ) : paymentPref === "Full Payment" ? (
                                <span className="agency-badge pending">Full Payment</span>
                              ) : resolvedStatus === "Requested" ? (
                                <span className="agency-badge pending">Preference: Syncs on Approval</span>
                              ) : null}
                            </div>
                          </td>
                          <td>
                            <span className={`agency-badge ${getBadgeToneClass(paymentStageLabel)}`}>
                              {paymentStageLabel}
                            </span>
                            {(liveBooking || proofs.length > 0) && (
                              <dl className="caa-amounts">
                                <div>
                                  <dt>Paid</dt>
                                  <dd>
                                    {formatInrCurrency(authoritativePaid)}
                                    <span className="caa-amount-note"> · {proofs.length} tx</span>
                                  </dd>
                                </div>
                                {propertyPriceNum > 0 && (
                                  <div>
                                    <dt>Remaining</dt>
                                    <dd className={isBookingFullyPaid ? "is-success" : "is-warning"}>
                                      {formatInrCurrency(authoritativeRemaining)}
                                    </dd>
                                  </div>
                                )}
                                {pendingVerifAmt > 0 && (
                                  <div>
                                    <dt>Verifying</dt>
                                    <dd className="is-info">{formatInrCurrency(pendingVerifAmt)}</dd>
                                  </div>
                                )}
                                {planMetrics.nextInstallment && (
                                  <div>
                                    <dt>Next due</dt>
                                    <dd>
                                      {planMetrics.nextInstallment.dueDate}
                                      <span className="caa-amount-note">
                                        {" "}· {formatInrCurrency(planMetrics.nextInstallment.payableAmount)}
                                      </span>
                                    </dd>
                                  </div>
                                )}
                              </dl>
                            )}
                          </td>
                          <td>
                            <span
                              className={`agency-badge ${agreementStageLabel === "Agreement Completed" ? "active" : "pending"}`}
                            >
                              {agreementStageLabel}
                            </span>
                          </td>
                          <td>
                            <span className={`agency-badge ${badgeClass}`}>
                              {isBookingFullyPaid ? "Completed" : resolvedStatus}
                            </span>
                            {serverReq?.contact && (
                              <div className="company-booking-contact">
                                <Link
                                  to={`/real-estate/contacts?search=${encodeURIComponent(serverReq.buyer.email || serverReq.contact.name)}`}
                                  className="company-booking-contact-link"
                                  title="Open this buyer in Contacts"
                                >
                                  Contact added
                                </Link>
                                <span className="company-booking-contact-portal">
                                  Portal: {serverReq.contact.portal_status || "Not Invited"}
                                </span>
                              </div>
                            )}
                            {resolvedStatus === "Rejected" && serverReq?.rejection_reason && (
                              <div className="caa-meta">{serverReq.rejection_reason}</div>
                            )}
                          </td>
                          <td className="caa-td-actions">
                            {reqId && (
                              <div className="caa-row-actions">
                                {resolvedStatus === "Requested" && perms.updateBookings && (
                                  <>
                                    <button
                                      type="button"
                                      className="caa-btn caa-btn-sm caa-btn-primary"
                                      disabled={submitting}
                                      onClick={() => openBookingDecisionModal(reqId, "Approve")}
                                    >
                                      Approve
                                    </button>
                                    <button
                                      type="button"
                                      className="caa-btn caa-btn-sm caa-btn-danger"
                                      disabled={submitting}
                                      onClick={() => openBookingDecisionModal(reqId, "Reject")}
                                    >
                                      Reject
                                    </button>
                                  </>
                                )}
                                {resolvedStatus === "Approved" && perms.updateBookings && (
                                  <button
                                    type="button"
                                    className="caa-btn caa-btn-sm caa-btn-primary"
                                    disabled={submitting}
                                    onClick={() => {
                                      setConfirmBookingRequestId(reqId);
                                      handleConfirmBooking(reqId);
                                    }}
                                  >
                                    Confirm Booking
                                  </button>
                                )}
                                {resolvedStatus === "Confirmed" && (() => {
                                  const existingComm = liveBooking?.id
                                    ? checkDuplicateCommissionForBooking(trackedCommissions, liveBooking.id)
                                    : null;
                                  return existingComm ? (
                                    <button
                                      type="button"
                                      className="caa-btn caa-btn-sm caa-btn-ghost"
                                      onClick={() => handleSelectTab("commissions")}
                                    >
                                      Commission: {mapCommissionStatusLabel(existingComm.status)}
                                    </button>
                                  ) : liveBooking && perms.manageCommissions ? (
                                    <button
                                      type="button"
                                      className="caa-btn caa-btn-sm caa-btn-primary-soft"
                                      onClick={() =>
                                        openCommissionCalculatorFromBooking({
                                          agencyId: serverReq?.agency?.id,
                                          bookingId: liveBooking.id,
                                          bookingReference:
                                            serverReq?.booking_reference ||
                                            serverReq?.request_reference ||
                                            undefined,
                                          propertyId: liveBooking.property_id,
                                          propertyTitle: prop?.name || liveBooking.property_name,
                                          buyerName: liveBooking.buyer_name,
                                          agreedPrice: propertyPriceNum > 0 ? propertyPriceNum : liveBooking.agreed_price,
                                          txType: "Sale",
                                        })
                                      }
                                    >
                                      Calculate Commission
                                    </button>
                                  ) : null;
                                })()}
                                <button
                                  type="button"
                                  className="caa-btn caa-btn-sm caa-btn-secondary"
                                  onClick={() => {
                                    setShowCreatePlanForm(false);
                                    setPlanError(null);
                                    setReviewBookingReqId(reqId);
                                    if (liveBooking) {
                                      void refreshBookingInstallmentDetails(liveBooking);
                                    }
                                  }}
                                >
                                  Review Details
                                </button>
                              </div>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {/* Finance Payment Verification & Booking Confirmation Controls */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: 16 }}>
            <div className="company-agency-card">
              <h3 className="agency-card-title" style={{ color: "inherit", marginBottom: 8 }}>
                Pending Payment Proofs ({discoveredPendingPayments.length > 0 ? `${discoveredPendingPayments.length} Loaded` : `${summary.operations_queue.pending_payment_verifications} Pending`})
              </h3>
              <p className="company-agency-subtitle" style={{ marginTop: 0, fontSize: "0.8rem" }}>
                Token and installment payments transferred to company accounts appear here for finance verification before balance credit or final booking confirmation.
              </p>

              {discoveredPendingPayments.length > 0 ? (
                <div style={{ display: "flex", flexDirection: "column", gap: 8, marginBottom: 12 }}>
                  {discoveredPendingPayments.map(({ payment, booking, reqId }) => (
                    <div
                      key={payment.id}
                      style={{
                        padding: "10px 12px",
                        borderRadius: 8,
                        background: "var(--ag-surface-2)",
                        border: "1px solid var(--ag-border-subtle)",
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        gap: 10,
                        flexWrap: "wrap",
                      }}
                    >
                      <div style={{ fontSize: "0.8rem" }}>
                        <strong>₹{Number(payment.amount || 0).toLocaleString("en-IN")}</strong> via {payment.payment_method}
                        {payment.transaction_reference && (
                          <span> · UTR: <code>{payment.transaction_reference}</code></span>
                        )}
                        <div className="company-agency-subtitle" style={{ fontSize: "0.72rem", marginTop: 2 }}>
                          {booking ? `${booking.buyer_name} · ` : ""}
                          Booking #{payment.booking_id.slice(0, 8).toUpperCase()}
                          {reqId ? ` (Req #${reqId.slice(0, 8).toUpperCase()})` : ""} ·{" "}
                          <span className="agency-badge pending">{payment.status}</span>
                        </div>
                      </div>
                      <div style={{ display: "flex", gap: 6 }}>
                        <button
                          type="button"
                          className="agency-btn-action"
                          style={{ padding: "4px 10px", fontSize: "0.75rem" }}
                          disabled={submitting}
                          onClick={() => {
                            setModalError(null);
                            setPaymentConfirmNotes("");
                            setPaymentConfirmModal({
                              paymentId: payment.id,
                              decision: "Verify",
                              bookingId: payment.booking_id,
                              amount: payment.amount,
                              method: payment.payment_method,
                              reference: payment.transaction_reference,
                            });
                          }}
                        >
                          Verify
                        </button>
                        <button
                          type="button"
                          className="company-agency-btn-secondary"
                          style={{ padding: "4px 10px", fontSize: "0.75rem", color: "#ef4444" }}
                          disabled={submitting}
                          onClick={() => {
                            setModalError(null);
                            setPaymentConfirmNotes("");
                            setPaymentConfirmModal({
                              paymentId: payment.id,
                              decision: "Reject",
                              bookingId: payment.booking_id,
                              amount: payment.amount,
                              method: payment.payment_method,
                              reference: payment.transaction_reference,
                            });
                          }}
                        >
                          Reject
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              ) : summary.operations_queue.pending_payment_verifications === 0 ? (
                <div style={{ padding: "10px 12px", borderRadius: 8, background: "rgba(16, 185, 129, 0.12)", border: "1px solid rgba(16, 185, 129, 0.25)", color: "#10b981", fontSize: "0.82rem", marginBottom: 10 }}>
                  ✓ No pending agency token payments awaiting verification.
                </div>
              ) : null}

              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <input
                  type="text"
                  className="company-agency-input"
                  placeholder="Manual Payment UUID lookup..."
                  value={verifyPaymentId}
                  onChange={(e) => setVerifyPaymentId(e.target.value)}
                />
                <input
                  type="text"
                  className="company-agency-input"
                  placeholder="Finance verification notes (optional)..."
                  value={verifyPaymentNotes}
                  onChange={(e) => setVerifyPaymentNotes(e.target.value)}
                />
                {perms.verifyPayments ? (
                  <div style={{ display: "flex", gap: 8 }}>
                    <button
                      type="button"
                      className="agency-btn-action"
                      disabled={submitting}
                      onClick={() => handleVerifyPayment("Verify")}
                    >
                      Verify Payment
                    </button>
                    <button
                      type="button"
                      className="company-agency-btn-secondary"
                      disabled={submitting}
                      onClick={() => handleVerifyPayment("Reject")}
                    >
                      Reject Proof
                    </button>
                  </div>
                ) : (
                  <p className="company-agency-subtitle" role="note" style={{ margin: 0 }}>
                    Payment verification is limited to roles with the booking payment verification permission.
                  </p>
                )}
              </div>
            </div>

            <div className="company-agency-card">
              <h3 className="agency-card-title" style={{ color: "inherit", marginBottom: 8 }}>
                Final Sale Booking Confirmation
              </h3>
              <p className="company-agency-subtitle" style={{ marginTop: 0 }}>
                Confirm an approved Sale Booking Request once the buyer/agency signs the agreement and the token amount is verified.
              </p>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <input
                  type="text"
                  className="company-agency-input"
                  style={{ flex: 1, minWidth: 200 }}
                  placeholder="Approved Sale Booking Request UUID..."
                  value={confirmBookingRequestId}
                  onChange={(e) => setConfirmBookingRequestId(e.target.value)}
                />
                <button
                  type="button"
                  className="agency-btn-action"
                  disabled={submitting || !perms.updateBookings}
                  title={perms.updateBookings ? undefined : "Requires permission to update bookings"}
                  onClick={() => handleConfirmBooking()}
                >
                  Confirm Booking
                </button>
              </div>
            </div>
          </div>

          {/* Rent / Lease Booking Requests */}
          <div className="company-agency-card">
            <div className="agency-card-head">
              <div>
                <h2 className="agency-card-title" style={{ color: "inherit" }}>
                  Rent &amp; Lease Booking Requests ({tenantRentalRequests.length})
                </h2>
                <p className="company-agency-subtitle">
                  Approve or reject incoming rent/lease booking requests and create rental agreements from approved holds.
                </p>
              </div>
              <Link
                to="/real-estate/rentals"
                className="company-agency-btn-secondary"
                style={{ textDecoration: "none", display: "inline-flex", alignItems: "center", gap: 6 }}
              >
                <span>Open Rentals Portal</span>
                <ChevronRightIcon size={14} />
              </Link>
            </div>

            {tenantRentalRequests.length === 0 ? (
              <p className="company-agency-subtitle" style={{ margin: 0 }}>
                No rental or lease booking requests found.
              </p>
            ) : (
              <div className="company-agency-table-wrap">
                <table className="company-agency-table">
                  <thead>
                    <tr>
                      <th>Customer &amp; Property</th>
                      <th>Type &amp; Terms</th>
                      <th>Status</th>
                      <th style={{ textAlign: "right" }}>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tenantRentalRequests.slice(0, 12).map((req) => {
                      const prop = propertiesById.get(req.property_id);
                      const statusLower = String(req.status || "").toLowerCase();
                      return (
                        <tr key={req.id}>
                          <td>
                            <strong>{req.customer_name}</strong>
                            <div className="company-agency-subtitle" style={{ fontSize: "0.75rem" }}>
                              {prop ? `${prop.name} (${prop.city})` : `Property #${req.property_id.slice(0, 8)}`}
                            </div>
                          </td>
                          <td>
                            <div>
                              <strong>{req.booking_type}</strong> · ₹{Number(req.proposed_rent_amount || 0).toLocaleString("en-IN")} / mo
                            </div>
                            <div className="company-agency-subtitle" style={{ fontSize: "0.75rem" }}>
                              Deposit: ₹{Number(req.proposed_deposit_amount || 0).toLocaleString("en-IN")}
                            </div>
                          </td>
                          <td>
                            <span
                              className={`agency-badge ${statusLower === "approved" || statusLower === "activated"
                                ? "active"
                                : statusLower === "rejected" || statusLower === "cancelled" || statusLower === "expired"
                                  ? "rejected"
                                  : "pending"
                                }`}
                            >
                              {req.status}
                            </span>
                          </td>
                          <td style={{ textAlign: "right" }}>
                            <div style={{ display: "inline-flex", gap: 6, flexWrap: "wrap", justifyContent: "flex-end" }}>
                              {req.status === "Requested" && (
                                <>
                                  <button
                                    type="button"
                                    className="agency-btn-action"
                                    style={{ padding: "4px 10px", fontSize: "0.75rem" }}
                                    onClick={() => {
                                      setModalError(null);
                                      setRentalDecisionReason("");
                                      setRentalDecisionTarget({ req, decision: "Approve" });
                                    }}
                                  >
                                    Approve
                                  </button>
                                  <button
                                    type="button"
                                    className="company-agency-btn-secondary"
                                    style={{ padding: "4px 10px", fontSize: "0.75rem", color: "#ef4444" }}
                                    onClick={() => {
                                      setModalError(null);
                                      setRentalDecisionReason("");
                                      setRentalDecisionTarget({ req, decision: "Reject" });
                                    }}
                                  >
                                    Reject
                                  </button>
                                </>
                              )}
                              {req.status === "Approved" && !req.rental_agreement_id && (
                                <button
                                  type="button"
                                  className="agency-btn-action"
                                  style={{ padding: "4px 10px", fontSize: "0.75rem" }}
                                  disabled={submitting}
                                  onClick={() => void handleCreateRentalAgreementFromReq(req.id)}
                                >
                                  Create Agreement
                                </button>
                              )}
                              {req.rental_agreement_id && (
                                <>
                                  <Link
                                    to={`/real-estate/rentals/${req.rental_agreement_id}`}
                                    className="company-agency-btn-secondary"
                                    style={{ padding: "4px 10px", fontSize: "0.75rem", textDecoration: "none" }}
                                  >
                                    View Agreement
                                  </Link>
                                  <button
                                    type="button"
                                    className="company-agency-btn-secondary"
                                    hidden={!perms.manageCommissions}
                                    style={{ padding: "4px 9px", fontSize: "0.72rem", borderColor: "rgba(139, 92, 246, 0.45)", color: "#a78bfa" }}
                                    onClick={() =>
                                      openCommissionCalculatorFromBooking({
                                        rentalId: req.rental_agreement_id || undefined,
                                        propertyId: req.property_id,
                                        buyerName: req.customer_name,
                                        agreedPrice: req.proposed_rent_amount,
                                        monthlyRent: req.proposed_rent_amount,
                                        txType: req.booking_type === "Lease" ? "Lease" : "Rent",
                                      })
                                    }
                                  >
                                    Calculate Commission →
                                  </button>
                                </>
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
        </div>
      ) : activeTab === "commissions" ? (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {/* Separate Ledger Banner & Summary KPIs */}
          <div
            className="company-agency-card"
            style={{
              borderColor: "rgba(139, 92, 246, 0.35)",
              background: "var(--ag-surface-1)",
            }}
          >
            <div className="agency-card-head" style={{ marginBottom: 12 }}>
              <div>
                <h2 className="agency-card-title" style={{ color: "inherit" }}>
                  Agency Commission Management &amp; Payout Ledger
                </h2>
                <p className="company-agency-subtitle" style={{ marginBottom: 0 }}>
                  Calculate, approve, reject/reverse, and record payout proof for broker agency commissions.
                  This ledger is strictly separate from property booking tokens and customer installment schedules.
                </p>
              </div>
              <button
                type="button"
                className="company-agency-btn-secondary"
                onClick={() => void Promise.all([refreshCommissionsSummaryOnly(), loadAll({ silent: true })])}
                style={{ display: "inline-flex", alignItems: "center", gap: 6 }}
              >
                <RefreshIcon size={14} />
                <span>Refresh Totals</span>
              </button>
            </div>

            <div className="agency-stat-grid" style={{ marginBottom: 12 }}>
              <div className="company-agency-stat-card">
                <span className="company-agency-stat-label">Total Commission Entries</span>
                <span className="company-agency-stat-value">
                  {commissions ? formatCount(commissions.total_entries) : "—"}
                </span>
                <span className="company-agency-stat-sub">
                  {commissions
                    ? `${formatCount(commissions.eligible_count ?? 0)} eligible · ${formatCount(commissions.approved_count ?? 0)} approved · ${formatCount(commissions.paid_count ?? 0)} paid`
                    : `${trackedCommissions.length} tracked locally (summary unavailable)`}
                </span>
              </div>
              <div className="company-agency-stat-card">
                <span className="company-agency-stat-label">Eligible – Pending Approval</span>
                <span className="company-agency-stat-value" style={{ color: "#f59e0b" }}>
                  {commissions ? formatInrCurrency(commissions.eligible_total) : "—"}
                </span>
                <span className="company-agency-stat-sub">
                  {commissions
                    ? `${formatCount(commissions.eligible_count ?? 0)} awaiting approval`
                    : "Awaiting company approval"}
                </span>
              </div>
              <div className="company-agency-stat-card">
                <span className="company-agency-stat-label">Approved – Unpaid</span>
                <span className="company-agency-stat-value" style={{ color: "#3b82f6" }}>
                  {commissions ? formatInrCurrency(commissions.approved_total) : "—"}
                </span>
                <span className="company-agency-stat-sub">
                  {commissions
                    ? `${formatCount(commissions.approved_count ?? 0)} ready for payout & UTR logging`
                    : "Ready for external transfer & UTR logging"}
                </span>
              </div>
              <div className="company-agency-stat-card">
                <span className="company-agency-stat-label">Paid Total</span>
                <span className="company-agency-stat-value" style={{ color: "#10b981" }}>
                  {commissions ? formatInrCurrency(commissions.paid_total) : "—"}
                </span>
                <span className="company-agency-stat-sub">
                  {commissions
                    ? `${formatCount(commissions.paid_count ?? 0)} settled with UTR reference`
                    : "Verified payout reference recorded"}
                </span>
              </div>
            </div>

            {commissionLedgerGap > 0 && (
              <div
                role="status"
                style={{
                  padding: "9px 12px",
                  borderRadius: 8,
                  border: "1px solid rgba(245, 158, 11, 0.35)",
                  background: "rgba(245, 158, 11, 0.08)",
                  fontSize: "0.78rem",
                  color: "var(--ag-text-soft)",
                }}
              >
                <strong>
                  {formatCount(commissionLedgerGap)} commission {commissionLedgerGap === 1 ? "entry is" : "entries are"} not listed below.
                </strong>{" "}
                The totals above include {commissionLedgerGap === 1 ? "it" : "them"}, but the server does not yet send the full entry list.
              </div>
            )}
          </div>

          {/* Commission Calculator Form */}
          <div className="company-agency-card">
            <div className="agency-card-head">
              <div>
                <h3 className="agency-card-title" style={{ color: "inherit" }}>
                  Calculate &amp; Create Agency Commission Entry
                </h3>
                <p className="company-agency-subtitle" style={{ marginBottom: 0 }}>
                  Uses the partner agency&apos;s actual signed agreement commission terms (Sale, Rent, or Lease) — never a hardcoded rate.
                </p>
              </div>
              {selectedCommConn && (
                <button
                  type="button"
                  className="company-agency-btn-secondary"
                  onClick={() => void openConnModal(selectedCommConn)}
                >
                  Inspect / Renegotiate Agreement Terms
                </button>
              )}
            </div>

            <form onSubmit={handleCreateCommissionEntry} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 12 }}>
                <div className="agency-form-group">
                  <label>Partner Agency Connection *</label>
                  <select
                    className="company-agency-input"
                    value={commConnId}
                    onChange={(e) => setCommConnId(e.target.value)}
                    required
                  >
                    <option value="">Select agency connection...</option>
                    {connections.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.agency_name || c.agency_code || c.id.slice(0, 8)} ({c.status})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="agency-form-group">
                  <label>Transaction Type *</label>
                  <select
                    className="company-agency-input"
                    value={commTxType}
                    onChange={(e) => {
                      const next = e.target.value as "Sale" | "Rent" | "Lease";
                      setCommTxType(next);
                      setCommBookingId("");
                      setCommRentalId("");
                    }}
                  >
                    <option value="Sale">Sale</option>
                    <option value="Rent">Rent</option>
                    <option value="Lease">Lease</option>
                  </select>
                </div>

                {commTxType === "Sale" ? (
                  <div className="agency-form-group">
                    <label>Confirmed Sale Booking (Recommended)</label>
                    <select
                      className="company-agency-input"
                      value={commBookingId}
                      onChange={(e) => handleSelectCommissionBooking(e.target.value)}
                    >
                      <option value="">Manual / Custom confirmed value...</option>
                      {confirmedSaleBookingsForCommission.map((b) => {
                        const prop = b.property_id ? propertiesById.get(b.property_id) : undefined;
                        const meta = bookingReqMetaByBookingId.get(b.id);
                        const existing = checkDuplicateCommissionForBooking(trackedCommissions, b.id);
                        const agencyTag = meta?.agencyName
                          ? selectedCommConn && meta.agencyId === selectedCommConn.agency_id
                            ? ` · ${meta.agencyName}`
                            : ` · Other Agency: ${meta.agencyName}`
                          : "";
                        return (
                          <option key={b.id} value={b.id}>
                            {meta?.bookingReference || `#${b.id.slice(0, 8).toUpperCase()}`} · {prop?.name || b.property_name || "Property"} ·{" "}
                            {b.buyer_name} ({formatInrCurrency(b.agreed_price)}){agencyTag}
                            {existing ? ` [${mapCommissionStatusLabel(existing.status)}]` : ""}
                          </option>
                        );
                      })}
                    </select>
                  </div>
                ) : (
                  <div className="agency-form-group">
                    <label>Approved / Created {commTxType} Agreement</label>
                    <select
                      className="company-agency-input"
                      value={commRentalId}
                      onChange={(e) => handleSelectCommissionRental(e.target.value)}
                    >
                      <option value="">Manual / Custom rent or lease value...</option>
                      {eligibleRentalAgreementsForCommission.map((ag) => {
                        const existing = checkDuplicateCommissionForBooking(
                          trackedCommissions,
                          null,
                          ag.agreementId
                        );
                        return (
                          <option key={ag.agreementId} value={ag.agreementId}>
                            #{ag.agreementId.slice(0, 8).toUpperCase()} ({ag.status}) · {ag.propertyName || "Property"} ·{" "}
                            {ag.customerName} ({formatInrCurrency(ag.rentAmount)}/mo)
                            {existing ? ` [${mapCommissionStatusLabel(existing.status)}]` : ""}
                          </option>
                        );
                      })}
                    </select>
                  </div>
                )}

                <div className="agency-form-group">
                  <label>
                    {commTxType !== "Sale" && activeAgreementRule?.structure === "one_month_rent"
                      ? "Monthly Rent / Commissionable Value (₹) *"
                      : "Commissionable Transaction Value (₹) *"}
                  </label>
                  <input
                    type="number"
                    min="1"
                    step="0.01"
                    className="company-agency-input"
                    placeholder="e.g. 7900000"
                    value={commTxValue}
                    onChange={(e) => {
                      const nextVal = e.target.value;
                      setCommTxValue(nextVal);
                      if (commTxType !== "Sale" && activeAgreementRule?.structure === "one_month_rent") {
                        setCommMonthlyRent(nextVal);
                      }
                    }}
                    required
                  />
                </div>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12 }}>
                <div className="agency-form-group">
                  <label>Tax / TDS Deduction (₹)</label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    className="company-agency-input"
                    value={commTaxDeduction}
                    onChange={(e) => setCommTaxDeduction(e.target.value)}
                  />
                </div>
                <div className="agency-form-group">
                  <label>Other Deductions (₹)</label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    className="company-agency-input"
                    value={commOtherDeductions}
                    onChange={(e) => setCommOtherDeductions(e.target.value)}
                  />
                </div>
                <div className="agency-form-group" style={{ gridColumn: "span 2" }}>
                  <label>Calculation / Approval Notes (Optional)</label>
                  <input
                    type="text"
                    className="company-agency-input"
                    placeholder="e.g. Confirmed sale villa #401, net of TDS"
                    value={commCalcNotes}
                    onChange={(e) => setCommCalcNotes(e.target.value)}
                  />
                </div>
              </div>

              {/* Active Agreement Rule + Live Preview Box */}
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))",
                  gap: 12,
                }}
              >
                <div
                  style={{
                    padding: 12,
                    borderRadius: 8,
                    background: "var(--ag-surface-2)",
                    border: "1px solid var(--ag-border-subtle)",
                    fontSize: "0.8rem",
                  }}
                >
                  <strong style={{ color: "var(--ag-text)" }}>
                    Active Agreement Rule ({commTxType})
                  </strong>
                  {loadingCommVersions && commConnId ? (
                    <p style={{ margin: "6px 0 0 0", color: "var(--ag-text-muted)" }}>
                      Loading agreement versions...
                    </p>
                  ) : !commConnId ? (
                    <p style={{ margin: "6px 0 0 0", color: "var(--ag-text-muted)" }}>
                      Select an agency connection to inspect configured {commTxType.toLowerCase()} terms.
                    </p>
                  ) : !activeAgreementRule ? (
                    <p style={{ margin: "6px 0 0 0", color: "#ef4444" }}>
                      No {commTxType.toLowerCase()} commission rule found on the active agreement version.
                      Use &ldquo;Inspect / Renegotiate Agreement Terms&rdquo; to configure one before calculating.
                    </p>
                  ) : (
                    <div style={{ marginTop: 6, display: "flex", flexDirection: "column", gap: 3, color: "var(--ag-text-soft)" }}>
                      {!resolvedCommRuleBundle.isAccepted && (
                        <div style={{ color: "#ef4444", fontWeight: 600 }}>
                          Unsigned / Unaccepted Version: Mutually sign &amp; activate this connection before recording commissions.
                        </div>
                      )}
                      <div>
                        <strong>Rate / Structure:</strong> {formatCommissionRuleSummary(activeAgreementRule)}
                      </div>
                      <div>
                        <strong>Basis:</strong> {activeAgreementRule.calculation_basis || "agreed_transaction_value"} ·{" "}
                        <strong>Trigger:</strong> {activeAgreementRule.trigger_event || "booking_confirmed"}
                      </div>
                      <div>
                        <strong>Eligibility:</strong> {activeAgreementRule.eligibility_conditions || "Verified confirmation"} ·{" "}
                        <strong>Due:</strong> {activeAgreementRule.payment_due_days ?? 15} days
                      </div>
                      {activeAgreementRule.tax_and_deduction_terms && (
                        <div>
                          <strong>Tax Terms:</strong> {activeAgreementRule.tax_and_deduction_terms}
                        </div>
                      )}
                    </div>
                  )}
                </div>

                <div
                  style={{
                    padding: 12,
                    borderRadius: 8,
                    background: "var(--ag-surface-2)",
                    border: duplicateCommissionForSelectedBooking
                      ? "1px solid rgba(239, 68, 68, 0.5)"
                      : "1px solid var(--ag-border-subtle)",
                    fontSize: "0.8rem",
                  }}
                >
                  <strong style={{ color: "var(--ag-text)" }}>Live Commission Preview</strong>
                  <div style={{ marginTop: 6, display: "flex", flexDirection: "column", gap: 4, color: "var(--ag-text-soft)" }}>
                    <div>{commissionCalculationPreview.formulaLabel}</div>
                    <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
                      <span>
                        Gross: <strong>{formatInrCurrency(commissionCalculationPreview.grossCommission)}</strong>
                      </span>
                      <span>
                        Deductions:{" "}
                        <strong>
                          {formatInrCurrency(
                            commissionCalculationPreview.taxDeduction + commissionCalculationPreview.otherDeductions
                          )}
                        </strong>
                      </span>
                      <span style={{ color: "#10b981" }}>
                        Net Payable: <strong>{formatInrCurrency(commissionCalculationPreview.netPayable)}</strong>
                      </span>
                    </div>
                    {bookingAgencyMismatch && selectedBookingAgencyMeta && (
                      <div style={{ color: "#ef4444", fontWeight: 600, marginTop: 2, display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
                        <span>
                          Agency Mismatch: Selected booking belongs to {selectedBookingAgencyMeta.agencyName || "another agency"}, not {selectedCommConn?.agency_name || "the selected agency"}.
                        </span>
                        {connectionsByAgencyId.get(selectedBookingAgencyMeta.agencyId) && (
                          <button
                            type="button"
                            className="company-agency-btn-secondary"
                            style={{ padding: "2px 8px", fontSize: "0.72rem" }}
                            onClick={() => {
                              const targetConn = connectionsByAgencyId.get(selectedBookingAgencyMeta.agencyId);
                              if (targetConn) setCommConnId(targetConn.id);
                            }}
                          >
                            Switch to {selectedBookingAgencyMeta.agencyName || "Booking Agency"}
                          </button>
                        )}
                      </div>
                    )}
                    {!bookingAgencyMismatch && duplicateCommissionForSelectedBooking && (
                      <div style={{ color: "#ef4444", fontWeight: 600, marginTop: 2 }}>
                        Duplicate Blocked: Commission #{duplicateCommissionForSelectedBooking.id.slice(0, 8).toUpperCase()} (
                        {mapCommissionStatusLabel(duplicateCommissionForSelectedBooking.status)}) is already recorded for this booking.
                      </div>
                    )}
                    {!bookingAgencyMismatch && !duplicateCommissionForSelectedBooking && commissionCalculationPreview.validationError && commConnId && (
                      <div style={{ color: "#f59e0b", marginTop: 2 }}>
                        {commissionCalculationPreview.validationError}
                      </div>
                    )}
                  </div>
                </div>
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
                <button
                  type="submit"
                  className="agency-btn-action"
                  title={perms.manageCommissions ? undefined : "Requires permission to manage agency commissions"}
                  disabled={
                    submitting ||
                    !perms.manageCommissions ||
                    !commConnId ||
                    !resolvedCommRuleBundle.isAccepted ||
                    Boolean(bookingAgencyMismatch) ||
                    Boolean(duplicateCommissionForSelectedBooking) ||
                    !commissionCalculationPreview.isValid
                  }
                >
                  {submitting ? "Calculating..." : "Calculate & Record Eligible Commission"}
                </button>
              </div>
            </form>
          </div>

          {/* Commission Approval & Payout Ledger Table + Manual Entry Lookup */}
          <div className="company-agency-card">
            <div className="agency-card-head" style={{ flexWrap: "wrap", gap: 10 }}>
              <div>
                <h3 className="agency-card-title" style={{ color: "inherit" }}>
                  Commission Approval &amp; Payout History ({filteredTrackedCommissions.length})
                </h3>
                <p className="company-agency-subtitle" style={{ marginBottom: 0 }}>
                  Two-step financial control: 1) Approve eligible commission · 2) Record payment after external bank transfer (requires UTR &amp; date).
                </p>
              </div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                <select
                  aria-label="Filter commission by agency"
                  className="company-agency-input"
                  style={{ width: "auto", fontSize: "0.78rem", padding: "6px 10px" }}
                  value={commAgencyFilter}
                  onChange={(e) => setCommAgencyFilter(e.target.value)}
                >
                  <option value="all">All Agencies</option>
                  {connections.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.agency_name || c.agency_code || c.id.slice(0, 8)}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Filter commission by status"
                  className="company-agency-input"
                  style={{ width: "auto", fontSize: "0.78rem", padding: "6px 10px" }}
                  value={commStatusFilter}
                  onChange={(e) => setCommStatusFilter(e.target.value as any)}
                >
                  <option value="all">All Statuses</option>
                  <option value="Eligible">Eligible · Pending Approval</option>
                  <option value="Approved">Approved · Unpaid</option>
                  <option value="Paid">Paid</option>
                  <option value="Reversed">Rejected / Reversed</option>
                  <option value="Unsynced">Status Unsynced · Verify</option>
                </select>
              </div>
            </div>

            {filteredTrackedCommissions.length === 0 ? (
              <div style={{ padding: 24, textAlign: "center", color: "var(--ag-text-muted)" }}>
                No commission entries match the current filter in this workspace yet. Calculate a commission above to add one.
              </div>
            ) : (
              <div className="company-agency-table-wrap">
                <table className="company-agency-table">
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Agency &amp; Booking</th>
                      <th>Rule &amp; Breakdown</th>
                      <th>Net Payable</th>
                      <th>Status</th>
                      <th>Payout Reference &amp; Proof</th>
                      <th style={{ textAlign: "right" }}>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredTrackedCommissions.map((entry) => {
                      const conn = entry.connection_id ? connectionsById.get(entry.connection_id) : undefined;
                      const parsedNotes = parseCommissionPaymentNotes(entry.notes);
                      const derivedStates = resolveCommissionApprovalAndPaymentStates(entry.status);
                      const statusLower = String(entry.status || "").toLowerCase();
                      return (
                        <tr key={entry.id}>
                          <td style={{ whiteSpace: "nowrap" }}>
                            {new Date(entry.created_at).toLocaleDateString()}
                          </td>
                          <td>
                            <strong>
                              {entry.agency_name || conn?.agency_name || conn?.agency_code || "Partner Agency"}
                            </strong>
                            <div className="company-agency-subtitle" style={{ fontSize: "0.75rem" }}>
                              {entry.property_title ? `${entry.property_title}` : entry.source === "audit_recovery" ? "Server Audit Entry" : "Manual Commission"}
                              {entry.client_name ? ` · Client: ${entry.client_name}` : ""}
                            </div>
                            {(entry.booking_id || entry.rental_agreement_id) && (
                              <div style={{ fontSize: "0.72rem", color: "#60a5fa" }}>
                                {resolveCommissionBookingReference(entry)}
                              </div>
                            )}
                          </td>
                          <td>
                            <div>
                              <strong>{entry.transaction_type}</strong>
                              {entry.rate_or_value !== undefined && entry.rate_or_value !== null && (
                                <span className="company-agency-subtitle" style={{ marginLeft: 4 }}>
                                  ({entry.structure === "fixed"
                                    ? `Fixed ${formatInrCurrency(entry.rate_or_value)}`
                                    : entry.structure === "one_month_rent"
                                      ? "1 mo rent"
                                      : `${entry.rate_or_value}%`}
                                  )
                                </span>
                              )}
                            </div>
                            <div className="company-agency-subtitle" style={{ fontSize: "0.73rem" }}>
                              Gross: {formatInrCurrency(entry.gross_commission)}
                              {Number(entry.tax_deduction || 0) + Number(entry.other_deductions || 0) > 0
                                ? ` · Deductions: ${formatInrCurrency(
                                  Number(entry.tax_deduction || 0) + Number(entry.other_deductions || 0)
                                )}`
                                : ""}
                            </div>
                          </td>
                          <td>
                            <strong style={{ color: "var(--ag-text)" }}>
                              {formatInrCurrency(entry.net_payable)}
                            </strong>
                            {entry.payment_due_days && (
                              <div className="company-agency-subtitle" style={{ fontSize: "0.72rem" }}>
                                Terms: Net {entry.payment_due_days}d
                              </div>
                            )}
                          </td>
                          <td>
                            <span className={`agency-badge ${getCommissionBadgeToneClass(entry.status)}`}>
                              {mapCommissionStatusLabel(entry.status)}
                            </span>
                            <div className="company-agency-subtitle" style={{ fontSize: "0.7rem", marginTop: 3 }}>
                              Approval: <strong>{derivedStates.approvalStatus}</strong> · Pay:{" "}
                              <strong>{derivedStates.paymentStatus}</strong>
                            </div>
                          </td>
                          <td>
                            {entry.payout_reference ? (
                              <div style={{ fontSize: "0.76rem" }}>
                                <div>
                                  <strong>UTR/Ref:</strong> <code>{entry.payout_reference}</code>
                                </div>
                                {(entry.payment_method || parsedNotes.paymentMethod) && (
                                  <div className="company-agency-subtitle" style={{ fontSize: "0.72rem" }}>
                                    {entry.payment_method || parsedNotes.paymentMethod}
                                    {(entry.payment_date || parsedNotes.paymentDate)
                                      ? ` · ${entry.payment_date || parsedNotes.paymentDate}`
                                      : ""}
                                  </div>
                                )}
                              </div>
                            ) : (
                              <span className="company-agency-subtitle" style={{ fontSize: "0.75rem" }}>
                                {parsedNotes.remarks || entry.notes || "—"}
                              </span>
                            )}
                          </td>
                          <td style={{ textAlign: "right" }}>
                            <div style={{ display: "inline-flex", gap: 6, flexWrap: "wrap", justifyContent: "flex-end" }}>
                              {perms.manageCommissions && canCompanyTransitionCommission(entry.status, "Approve") && (
                                <button
                                  type="button"
                                  className="agency-btn-action"
                                  style={{ padding: "4px 10px", fontSize: "0.75rem" }}
                                  disabled={submitting}
                                  onClick={() => {
                                    setModalError(null);
                                    setCommApproveNotes("");
                                    setCommApproveTarget(entry);
                                  }}
                                >
                                  Approve
                                </button>
                              )}
                              {perms.manageCommissions && canCompanyTransitionCommission(entry.status, "MarkPaid") && (
                                <button
                                  type="button"
                                  className="agency-btn-action"
                                  style={{ padding: "4px 10px", fontSize: "0.75rem", background: "#2563eb" }}
                                  disabled={submitting}
                                  onClick={() => {
                                    setModalError(null);
                                    setCommPayMethod("bank_transfer");
                                    setCommPayDate(getLocalIsoDate());
                                    setCommPayAmount(
                                      Number(entry.net_payable || 0) > 0 ? String(entry.net_payable) : ""
                                    );
                                    setCommPayReference("");
                                    setCommPayNotes("");
                                    setCommPayConfirmed(false);
                                    setCommPayTarget(entry);
                                  }}
                                >
                                  Record Payment
                                </button>
                              )}
                              {perms.manageCommissions && canCompanyTransitionCommission(entry.status, "Reverse") && (
                                <button
                                  type="button"
                                  className="company-agency-btn-secondary"
                                  style={{ padding: "4px 10px", fontSize: "0.75rem", color: "#ef4444", borderColor: "rgba(239, 68, 68, 0.4)" }}
                                  disabled={submitting}
                                  onClick={() => {
                                    setModalError(null);
                                    setCommReverseNotes("");
                                    setCommReverseTarget(entry);
                                  }}
                                >
                                  Reject / Reverse
                                </button>
                              )}
                              {statusLower === "paid" && (
                                <span style={{ fontSize: "0.75rem", color: "#10b981", fontWeight: 600 }}>
                                  Settled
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
        </div>
      ) : activeTab === "invitations" ? (
        <div className="company-agency-card">
          {invitations.length === 0 ? (
            <p className="company-agency-subtitle" style={{ textAlign: "center", padding: 24 }}>
              No invitations sent yet.
            </p>
          ) : (
            <div className="company-agency-table-wrap">
              <table className="company-agency-table">
                <thead>
                  <tr>
                    <th>Agency Name</th>
                    <th>Email</th>
                    <th>Permissions</th>
                    <th>Scope</th>
                    <th>Status</th>
                    <th>Expires</th>
                  </tr>
                </thead>
                <tbody>
                  {invitations.map((inv) => (
                    <tr key={inv.id}>
                      <td>
                        <strong>{inv.invited_agency_name}</strong>
                      </td>
                      <td>{inv.invited_email}</td>
                      <td>
                        {[
                          inv.permissions?.sale && "Sale",
                          inv.permissions?.rent && "Rent",
                          inv.permissions?.lease && "Lease",
                        ]
                          .filter(Boolean)
                          .join(", ") || "—"}
                      </td>
                      <td>{inv.sharing_scope}</td>
                      <td>
                        <span className={`agency-badge ${(inv.status || "sent").toLowerCase()}`}>
                          {inv.status}
                        </span>
                      </td>
                      <td>{inv.expires_at ? new Date(inv.expires_at).toLocaleDateString() : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : (
        <div className="company-agency-card" style={{ maxWidth: 640 }}>
          <div className="agency-card-head">
            <div>
              <h2 className="agency-card-title" style={{ color: "inherit" }}>
                Real Estate Business Profile
              </h2>
              <p className="company-agency-subtitle">
                Business Type: <strong>{businessProfile?.business_type || "real_estate_company"}</strong> · Dashboard:{" "}
                <strong>{businessProfile?.dashboard_type || "real_estate_company"}</strong>
              </p>
            </div>
          </div>
          <form onSubmit={handleSaveProfile} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div className="agency-form-group">
              <label>RERA Registration Number</label>
              <input
                type="text"
                value={reraNo}
                onChange={(e) => setReraNo(e.target.value)}
                className="company-agency-input"
              />
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
              <div className="agency-form-group">
                <label>City</label>
                <input
                  type="text"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="company-agency-input"
                />
              </div>
              <div className="agency-form-group">
                <label>State</label>
                <input
                  type="text"
                  value={stateVal}
                  onChange={(e) => setStateVal(e.target.value)}
                  className="company-agency-input"
                />
              </div>
            </div>
            {!perms.updateProfile && (
              <p className="company-agency-subtitle" role="note" style={{ margin: 0 }}>
                The business profile is read-only for your role. Only a Tenant Owner or Tenant Admin can change it.
              </p>
            )}
            <button
              type="submit"
              className="agency-btn-action"
              disabled={submitting || !perms.updateProfile}
              style={{ alignSelf: "flex-end" }}
            >
              Save Business Profile
            </button>
          </form>
        </div>
      )}

      {/* Invite Modal */}
      {showInviteModal && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => !submitting && setShowInviteModal(false)}>
          <div className="agency-modal" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Invite Real Estate Agency</h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setShowInviteModal(false)}>
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSendInvite}>
              <div className="agency-modal-body">
                {modalError && (
                  <div className="agency-login-alert" style={{ marginBottom: 10 }}>
                    <AlertCircleIcon size={16} />
                    <span>{modalError}</span>
                  </div>
                )}
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                  <div className="agency-form-group">
                    <label>Agency Name *</label>
                    <input
                      type="text"
                      className="company-agency-input"
                      value={agencyName}
                      onChange={(e) => setAgencyName(e.target.value)}
                      required
                    />
                  </div>
                  <div className="agency-form-group">
                    <label>Primary Contact Name *</label>
                    <input
                      type="text"
                      className="company-agency-input"
                      value={contactName}
                      onChange={(e) => setContactName(e.target.value)}
                      required
                    />
                  </div>
                </div>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                  <div className="agency-form-group">
                    <label>Email *</label>
                    <input
                      type="email"
                      className="company-agency-input"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      required
                    />
                  </div>
                  <div className="agency-form-group">
                    <label>Phone *</label>
                    <input
                      type="tel"
                      className="company-agency-input"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      required
                      minLength={7}
                    />
                  </div>
                </div>
                <div>
                  <button type="button" className="agency-btn-secondary" onClick={() => void handleLookup()} style={{ fontSize: "0.75rem", padding: "5px 10px" }}>
                    Check Existing Global Agency
                  </button>
                  {lookupResult && <p style={{ margin: "6px 0 0 0", fontSize: "0.75rem", color: "#2563eb" }}>{lookupResult}</p>}
                </div>
                <div style={{ display: "flex", gap: 16 }}>
                  <label style={{ color: "var(--ag-text-body)" }}><input type="checkbox" checked={canSale} onChange={(e) => setCanSale(e.target.checked)} /> Sale</label>
                  <label style={{ color: "var(--ag-text-body)" }}><input type="checkbox" checked={canRent} onChange={(e) => setCanRent(e.target.checked)} /> Rent</label>
                  <label style={{ color: "var(--ag-text-body)" }}><input type="checkbox" checked={canLease} onChange={(e) => setCanLease(e.target.checked)} /> Lease</label>
                </div>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                  <div className="agency-form-group">
                    <label>Property Sharing Scope</label>
                    <select
                      className="company-agency-input"
                      value={sharingScope}
                      onChange={(e) => setSharingScope(e.target.value as "all_eligible" | "selected_properties")}
                    >
                      <option value="all_eligible">All Eligible Properties</option>
                      <option value="selected_properties">Selected Properties</option>
                    </select>
                  </div>
                  {canSale && (
                    <div className="agency-form-group" style={{ gridColumn: "1 / -1", borderTop: "1px solid var(--ag-border-subtle)", paddingTop: 10 }}>
                      <label>Sale Commission Rule *</label>
                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                        <select
                          aria-label="Sale commission structure"
                          className="company-agency-input"
                          value={saleStructure}
                          onChange={(e) => setSaleStructure(e.target.value as "percentage" | "fixed")}
                        >
                          <option value="percentage">Percentage (% of value)</option>
                          <option value="fixed">Fixed Amount (₹)</option>
                        </select>
                        <input
                          type="number"
                          step="0.01"
                          min="0.01"
                          className="company-agency-input"
                          placeholder={saleStructure === "fixed" ? "Fixed ₹ (e.g. 150000)" : "Rate % (e.g. 2 or 2.5)"}
                          value={salePct}
                          onChange={(e) => setSalePct(e.target.value)}
                          required={canSale}
                        />
                      </div>
                    </div>
                  )}
                  {canRent && (
                    <div className="agency-form-group">
                      <label>Rent Commission Rule *</label>
                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                        <select
                          aria-label="Rent commission structure"
                          className="company-agency-input"
                          value={rentStructure}
                          onChange={(e) => setRentStructure(e.target.value as "one_month_rent" | "percentage" | "fixed")}
                        >
                          <option value="one_month_rent">One Month Rent (x months)</option>
                          <option value="percentage">Percentage (%)</option>
                          <option value="fixed">Fixed Amount (₹)</option>
                        </select>
                        <input
                          type="number"
                          step="0.01"
                          min="0.01"
                          className="company-agency-input"
                          placeholder={rentStructure === "one_month_rent" ? "Months (e.g. 1)" : "Value"}
                          value={rentRuleValue}
                          onChange={(e) => setRentRuleValue(e.target.value)}
                        />
                      </div>
                    </div>
                  )}
                  {canLease && (
                    <div className="agency-form-group">
                      <label>Lease Commission Rule *</label>
                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                        <select
                          aria-label="Lease commission structure"
                          className="company-agency-input"
                          value={leaseStructure}
                          onChange={(e) => setLeaseStructure(e.target.value as "percentage" | "fixed" | "one_month_rent")}
                        >
                          <option value="percentage">Percentage (%)</option>
                          <option value="fixed">Fixed Amount (₹)</option>
                          <option value="one_month_rent">Months of Rent</option>
                        </select>
                        <input
                          type="number"
                          step="0.01"
                          min="0.01"
                          className="company-agency-input"
                          placeholder="Configured value"
                          value={leaseRuleValue}
                          onChange={(e) => setLeaseRuleValue(e.target.value)}
                          required={canLease && leaseStructure !== "one_month_rent"}
                        />
                      </div>
                    </div>
                  )}
                  <div className="agency-form-group" style={{ gridColumn: "1 / -1" }}>
                    <label>Commission Basis, Trigger &amp; Payout Terms</label>
                    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 8 }}>
                      <select
                        aria-label="Calculation basis"
                        className="company-agency-input"
                        value={inviteCalcBasis}
                        onChange={(e) => setInviteCalcBasis(e.target.value)}
                      >
                        <option value="agreed_transaction_value">Agreed Transaction Value</option>
                        <option value="base_property_price">Base Property Price</option>
                        <option value="gross_lease_value">Gross Lease Value</option>
                      </select>
                      <select
                        aria-label="Trigger event"
                        className="company-agency-input"
                        value={inviteTriggerEvent}
                        onChange={(e) => setInviteTriggerEvent(e.target.value)}
                      >
                        <option value="booking_confirmed">Trigger: Booking Confirmed</option>
                        <option value="agreement_signed">Trigger: Agreement Signed</option>
                        <option value="full_payment_verified">Trigger: Full Payment Verified</option>
                      </select>
                      <input
                        type="number"
                        min="1"
                        className="company-agency-input"
                        placeholder="Due days (e.g. 15)"
                        value={inviteDueDays}
                        onChange={(e) => setInviteDueDays(e.target.value)}
                      />
                    </div>
                  </div>
                  <div className="agency-form-group">
                    <label>Eligibility Conditions</label>
                    <input
                      type="text"
                      className="company-agency-input"
                      placeholder="e.g. Verified booking & signed agreement"
                      value={inviteEligibility}
                      onChange={(e) => setInviteEligibility(e.target.value)}
                    />
                  </div>
                  <div className="agency-form-group">
                    <label>Tax / TDS Terms (Optional)</label>
                    <input
                      type="text"
                      className="company-agency-input"
                      placeholder="e.g. TDS u/s 194H as applicable"
                      value={inviteTaxTerms}
                      onChange={(e) => setInviteTaxTerms(e.target.value)}
                    />
                  </div>
                </div>
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setShowInviteModal(false)}>Cancel</button>
                <button type="submit" className="agency-btn-action" disabled={submitting}>
                  {submitting ? "Sending..." : "Send Invitation"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Company Agreement Sign & Counterproposal Modal */}
      {selectedConn && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => !submitting && setSelectedConn(null)}>
          <div className="agency-modal" role="dialog" aria-modal="true" style={{ maxWidth: 640 }} onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Agreement: {selectedConn.agency_name || selectedConn.agency_code || "Agency"}</h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setSelectedConn(null)}>
                <XIcon size={18} />
              </button>
            </div>
            <div className="agency-modal-body">
              {modalError && (
                <div className="agency-login-alert" style={{ marginBottom: 10 }}>
                  <AlertCircleIcon size={16} />
                  <span>{modalError}</span>
                </div>
              )}

              <div
                style={{
                  padding: "10px 12px",
                  borderRadius: 8,
                  background: "var(--ag-surface-2)",
                  border: "1px solid var(--ag-border-subtle)",
                  fontSize: "0.8rem",
                  marginBottom: 10,
                }}
              >
                <strong>Connection Status:</strong> {selectedConn.status} ·{" "}
                <strong>Scope:</strong> {selectedConn.sharing_scope === "all_eligible" ? "All Eligible Properties" : "Selected Properties"} ·{" "}
                <strong>Notice Period:</strong> {selectedConn.termination_notice_days || 30} days
              </div>

              {loadingVersions ? (
                <p style={{ color: "var(--ag-text-muted)" }}>Loading agreement versions...</p>
              ) : versions.length === 0 ? (
                <p style={{ color: "var(--ag-text-muted)" }}>No agreement versions available.</p>
              ) : (
                versions.map((v) => {
                  const displayStatus = resolveConnectionAgreementDisplayStatus(v);
                  const saleTerm = v.commission_terms?.sale;
                  return (
                    <div
                      key={v.id}
                      style={{
                        padding: 12,
                        borderRadius: 8,
                        background: "var(--ag-surface-2)",
                        border: "1px solid var(--ag-border-subtle)",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                        <strong style={{ color: "var(--ag-text)" }}>
                          Version #{v.version_number} ({v.proposed_by_side})
                        </strong>
                        <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                          <span className={`agency-badge ${v.company_signed && v.agency_signed ? "active" : "pending"}`}>
                            {displayStatus}
                          </span>
                          {v.agreement_text && (
                            <button
                              type="button"
                              className="agency-btn-secondary"
                              style={{ padding: "3px 8px", fontSize: "0.72rem" }}
                              onClick={() =>
                                downloadAgreementTextDocument(
                                  `agency-partnership-v${v.version_number}.txt`,
                                  v.agreement_text || ""
                                )
                              }
                            >
                              Download Agreement
                            </button>
                          )}
                        </div>
                      </div>
                      {v.change_summary && (
                        <p style={{ margin: "6px 0 0 0", fontSize: "0.78rem", color: "var(--ag-text-soft)" }}>{v.change_summary}</p>
                      )}
                      {(v.commission_terms?.sale || v.commission_terms?.rent || v.commission_terms?.lease) && (
                        <div style={{ fontSize: "0.75rem", color: "var(--ag-text-soft)", marginTop: 6, display: "flex", flexDirection: "column", gap: 2 }}>
                          {v.commission_terms?.sale && (
                            <div>
                              <strong>Sale Rule:</strong> {formatCommissionRuleSummary(v.commission_terms.sale)} ·{" "}
                              Basis: {v.commission_terms.sale.calculation_basis} · Due: {v.commission_terms.sale.payment_due_days}d
                            </div>
                          )}
                          {v.commission_terms?.rent && (
                            <div>
                              <strong>Rent Rule:</strong> {formatCommissionRuleSummary(v.commission_terms.rent)} ·{" "}
                              Due: {v.commission_terms.rent.payment_due_days}d
                            </div>
                          )}
                          {v.commission_terms?.lease && (
                            <div>
                              <strong>Lease Rule:</strong> {formatCommissionRuleSummary(v.commission_terms.lease)} ·{" "}
                              Due: {v.commission_terms.lease.payment_due_days}d
                            </div>
                          )}
                          {(saleTerm?.eligibility_conditions || saleTerm?.tax_and_deduction_terms) && (
                            <div style={{ color: "var(--ag-text-muted)" }}>
                              Eligibility: {saleTerm.eligibility_conditions || "—"}
                              {saleTerm.tax_and_deduction_terms ? ` · Tax: ${saleTerm.tax_and_deduction_terms}` : ""}
                            </div>
                          )}
                        </div>
                      )}
                      {(v.effective_from || v.effective_to) && (
                        <div style={{ fontSize: "0.75rem", color: "var(--ag-text-muted)", marginTop: 4 }}>
                          Effective: {v.effective_from ? new Date(v.effective_from).toLocaleDateString() : "Immediate"} to{" "}
                          {v.effective_to ? new Date(v.effective_to).toLocaleDateString() : "Ongoing"}
                        </div>
                      )}
                      <div style={{ fontSize: "0.75rem", color: "var(--ag-text-muted)", marginTop: 6 }}>
                        Company Signed: {v.company_signed ? `Yes (${v.company_signature_name})` : "Pending"} | Agency Signed:{" "}
                        {v.agency_signed ? `Yes (${v.agency_signature_name})` : "Pending"}
                      </div>
                      {v.agreement_text && (
                        <pre
                          style={{
                            margin: "8px 0 0 0",
                            padding: 8,
                            borderRadius: 6,
                            background: "var(--ag-input-bg)",
                            border: "1px solid var(--ag-border-subtle)",
                            color: "var(--ag-text-body)",
                            fontSize: "0.74rem",
                            whiteSpace: "pre-wrap",
                            maxHeight: 150,
                            overflowY: "auto",
                          }}
                        >
                          {v.agreement_text}
                        </pre>
                      )}
                    </div>
                  );
                })
              )}

              {!perms.manageConnections ? (
                <p className="company-agency-subtitle" role="note" style={{ margin: 0 }}>
                  Signing, counterproposing and activating agency agreements is limited to roles with the agency
                  connection management permission. You can review the agreement history above.
                </p>
              ) : counterMode ? (
                <form onSubmit={handleCounterpropose} style={{ display: "flex", flexDirection: "column", gap: 10, borderTop: "1px solid var(--ag-border-subtle)", paddingTop: 12 }}>
                  <strong style={{ color: "var(--ag-text)" }}>Submit Counterproposal</strong>
                  {selectedConn.permissions?.sale && (
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                      <select
                        aria-label="Counterproposal sale commission structure"
                        className="company-agency-input"
                        value={counterSaleStructure}
                        onChange={(e) => setCounterSaleStructure(e.target.value as "percentage" | "fixed")}
                      >
                        <option value="percentage">Sale: Percentage (%)</option>
                        <option value="fixed">Sale: Fixed Amount (₹)</option>
                      </select>
                      <input
                        type="number"
                        step="0.01"
                        min="0.01"
                        className="company-agency-input"
                        placeholder={counterSaleStructure === "fixed" ? "Sale Fixed Amount (₹)" : "Sale Commission %"}
                        value={counterSalePct}
                        onChange={(e) => setCounterSalePct(e.target.value)}
                        required
                      />
                    </div>
                  )}
                  {selectedConn.permissions?.rent && (
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                      <select
                        aria-label="Counterproposal rent commission structure"
                        className="company-agency-input"
                        value={counterRentStructure}
                        onChange={(e) => setCounterRentStructure(e.target.value as "one_month_rent" | "percentage" | "fixed")}
                      >
                        <option value="one_month_rent">Rent: Months of Rent</option>
                        <option value="percentage">Rent: Percentage (%)</option>
                        <option value="fixed">Rent: Fixed (₹)</option>
                      </select>
                      <input
                        type="number"
                        step="0.01"
                        min="0.01"
                        className="company-agency-input"
                        placeholder="Rent Rule Value"
                        value={counterRentVal}
                        onChange={(e) => setCounterRentVal(e.target.value)}
                      />
                    </div>
                  )}
                  {selectedConn.permissions?.lease && (
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                      <select
                        aria-label="Counterproposal lease commission structure"
                        className="company-agency-input"
                        value={counterLeaseStructure}
                        onChange={(e) => setCounterLeaseStructure(e.target.value as "percentage" | "fixed" | "one_month_rent")}
                      >
                        <option value="percentage">Lease: Percentage (%)</option>
                        <option value="fixed">Lease: Fixed (₹)</option>
                        <option value="one_month_rent">Lease: Months of Rent</option>
                      </select>
                      <input
                        type="number"
                        step="0.01"
                        min="0.01"
                        className="company-agency-input"
                        placeholder="Lease Rule Value"
                        value={counterLeaseVal}
                        onChange={(e) => setCounterLeaseVal(e.target.value)}
                      />
                    </div>
                  )}
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    <input
                      type="text"
                      className="company-agency-input"
                      placeholder="Eligibility condition"
                      value={counterEligibility}
                      onChange={(e) => setCounterEligibility(e.target.value)}
                    />
                    <input
                      type="number"
                      min="1"
                      className="company-agency-input"
                      placeholder="Payment due days"
                      value={counterDueDays}
                      onChange={(e) => setCounterDueDays(e.target.value)}
                    />
                  </div>
                  <input
                    type="text"
                    className="company-agency-input"
                    placeholder="Tax / TDS terms (optional)"
                    value={counterTaxTerms}
                    onChange={(e) => setCounterTaxTerms(e.target.value)}
                  />
                  <textarea
                    rows={2}
                    className="company-agency-input"
                    placeholder="Summary of requested changes (min 5 chars)..."
                    value={counterSummary}
                    onChange={(e) => setCounterSummary(e.target.value)}
                    required
                  />
                  <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
                    <button type="button" className="agency-btn-secondary" onClick={() => setCounterMode(false)}>Cancel</button>
                    <button type="submit" className="agency-btn-action" disabled={submitting}>Submit Counterproposal</button>
                  </div>
                </form>
              ) : (
                selectedConn.status !== "Active" &&
                selectedConn.status !== "Rejected" &&
                selectedConn.status !== "Terminated" && (
                  <form onSubmit={handleCompanySign} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                    <label
                      style={{
                        display: "flex",
                        alignItems: "flex-start",
                        gap: 8,
                        fontSize: "0.8rem",
                        color: "var(--ag-text-soft)",
                        cursor: "pointer",
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={companySignConfirmed}
                        onChange={(e) => setCompanySignConfirmed(e.target.checked)}
                        style={{ marginTop: 3 }}
                      />
                      <span>I confirm that the company has reviewed and accepts the latest agreement version terms above.</span>
                    </label>
                    <div style={{ display: "flex", gap: 8 }}>
                      <input
                        type="text"
                        className="company-agency-input"
                        placeholder="Authorized company signatory name..."
                        value={signatureName}
                        onChange={(e) => setSignatureName(e.target.value)}
                        required
                        style={{ flex: 1 }}
                      />
                      <button type="submit" className="agency-btn-action" disabled={submitting || !companySignConfirmed}>
                        {submitting ? "Signing..." : "Confirm & Sign"}
                      </button>
                    </div>
                  </form>
                )
              )}
            </div>
            <div className="agency-modal-foot">
              {perms.manageConnections &&
                selectedConn.status !== "Active" &&
                selectedConn.status !== "Rejected" &&
                selectedConn.status !== "Terminated" &&
                !counterMode && (
                  <button type="button" className="agency-btn-secondary" onClick={() => setCounterMode(true)}>
                    Counterpropose
                  </button>
                )}
              <button type="button" className="agency-btn-secondary" onClick={() => setSelectedConn(null)}>Close</button>
            </div>
          </div>
        </div>
      )}

      {/* Company Offer Decision Modal */}
      {offerActionId && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => !submitting && setOfferActionId(null)}>
          <div className="agency-modal" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Offer Decision (#{offerActionId.slice(0, 8).toUpperCase()})</h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setOfferActionId(null)}>
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSubmitOfferDecision}>
              <div className="agency-modal-body">
                <div className="agency-form-group">
                  <label>Decision *</label>
                  <select
                    className="company-agency-input"
                    value={offerDecisionType}
                    onChange={(e) =>
                      setOfferDecisionType(e.target.value as "Accept" | "Reject" | "Counteroffer")
                    }
                  >
                    <option value="Accept">Accept Client Offer</option>
                    <option value="Counteroffer">Send Counteroffer</option>
                    <option value="Reject">Reject Offer</option>
                  </select>
                </div>
                {offerDecisionType === "Counteroffer" && (
                  <div className="agency-form-group">
                    <label>Counteroffer Price (₹) *</label>
                    <input
                      type="number"
                      min="1"
                      className="company-agency-input"
                      value={offerCounterPrice}
                      onChange={(e) => setOfferCounterPrice(e.target.value)}
                      required
                    />
                  </div>
                )}
                <div className="agency-form-group">
                  <label>Response Notes (Shared with Agency)</label>
                  <textarea
                    rows={3}
                    className="company-agency-input"
                    value={offerNotes}
                    onChange={(e) => setOfferNotes(e.target.value)}
                    placeholder="Add payment terms, counter rationale, or response notes..."
                  />
                </div>
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setOfferActionId(null)}>
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={submitting}>
                  {submitting ? "Submitting..." : `Confirm ${offerDecisionType}`}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Company Sale Booking Request Decision Modal */}
      {bookingActionId && (() => {
        const decisionReqNotif = bookingRequestNotifications.find(
          (n) => n.related_record_id === bookingActionId
        );
        const decisionParsedAmounts = parseCompanyBookingNotificationAmounts(
          decisionReqNotif?.message
        );
        const decisionRecord = decidedBookingStatuses[bookingActionId];
        const decisionLiveBooking = decisionRecord?.bookingId
          ? bookingsById.get(decisionRecord.bookingId)
          : undefined;
        return (
          <div className="agency-modal-backdrop" role="presentation" onClick={() => !submitting && setBookingActionId(null)}>
            <div className="agency-modal" role="dialog" aria-modal="true" style={{ maxWidth: 640 }} onClick={(e) => e.stopPropagation()}>
              <div className="agency-modal-head">
                <h3>Review &amp; Decide Sale Booking Request (#{bookingActionId.slice(0, 8).toUpperCase()})</h3>
                <button type="button" className="agency-toggle-btn" onClick={() => setBookingActionId(null)}>
                  <XIcon size={18} />
                </button>
              </div>
              <form onSubmit={handleSubmitBookingDecision}>
                <div className="agency-modal-body">
                  {modalError && (
                    <div className="agency-login-alert" style={{ marginBottom: 12 }}>
                      <AlertCircleIcon size={16} />
                      <span>{modalError}</span>
                    </div>
                  )}
                  {decisionReqNotif && (
                    <div
                      style={{
                        padding: "10px 12px",
                        borderRadius: 8,
                        background: "var(--ag-surface-2)",
                        border: "1px solid var(--ag-border-subtle)",
                        fontSize: "0.8rem",
                        color: "var(--ag-text-soft)",
                        marginBottom: 12,
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                        <strong style={{ color: "var(--ag-text)" }}>{decisionReqNotif.title}</strong>
                        <span>Submitted: {decisionReqNotif.created_at ? formatBookingDateTime(decisionReqNotif.created_at) : "—"}</span>
                      </div>
                      {decisionReqNotif.message && (
                        <div style={{ marginTop: 4 }}>{decisionReqNotif.message}</div>
                      )}
                      <div style={{ marginTop: 6, display: "flex", gap: 12, flexWrap: "wrap" }}>
                        {decisionParsedAmounts.proposedPrice && (
                          <span>
                            <strong>Proposed Price:</strong>{" "}
                            {formatInrCurrency(decisionParsedAmounts.proposedPrice)}
                          </span>
                        )}
                        {decisionParsedAmounts.provisionalToken && (
                          <span>
                            <strong>Provisional Token (Request):</strong>{" "}
                            {formatInrCurrency(decisionParsedAmounts.provisionalToken)}
                          </span>
                        )}
                        <span>
                          <strong>Payment Preference:</strong>{" "}
                          {decisionLiveBooking?.payment_preference || "Preserved from agency request on approval"}
                        </span>
                      </div>
                      <div className="company-agency-subtitle" style={{ marginTop: 4, fontSize: "0.72rem" }}>
                        Note: Incoming notification payloads omit partner agency name and site visit reference prior to approval; approving binds the request to a booking record.
                      </div>
                    </div>
                  )}
                  <div className="agency-form-group">
                    <label>Decision *</label>
                    <select
                      className="company-agency-input"
                      value={bookingDecisionType}
                      onChange={(e) => setBookingDecisionType(e.target.value as "Approve" | "Reject")}
                    >
                      <option value="Approve">Approve Request, Assign Token &amp; Hold Property</option>
                      <option value="Reject">Reject Booking Request</option>
                    </select>
                  </div>
                  {bookingDecisionType === "Approve" ? (
                    <>
                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                        <div className="agency-form-group">
                          <label>Confirmed Property Price (₹ — Optional)</label>
                          <input
                            type="number"
                            min="1"
                            step="1"
                            className="company-agency-input"
                            value={bookingAgreedPrice}
                            onChange={(e) => setBookingAgreedPrice(e.target.value)}
                            placeholder={
                              decisionParsedAmounts.proposedPrice
                                ? `Leave blank to confirm ${formatInrCurrency(decisionParsedAmounts.proposedPrice)}`
                                : "Leave blank to keep proposed price"
                            }
                          />
                        </div>
                        <div className="agency-form-group">
                          <label>Company-Assigned Booking Token (₹)</label>
                          <input
                            type="number"
                            min="1"
                            step="1"
                            className="company-agency-input"
                            value={bookingTokenAmount}
                            onChange={(e) => setBookingTokenAmount(e.target.value)}
                            placeholder="Enter token required from agency"
                          />
                        </div>
                      </div>
                      <p className="company-agency-subtitle" style={{ margin: "2px 0 8px", fontSize: "0.75rem" }}>
                        Assign the final booking token amount (<code>booking_amount</code>) the agency must pay (for example, ₹1,00,000 on a ₹79,00,000 property). Leaving this blank accepts the provisional request amount.
                      </p>
                      <div style={{ display: "grid", gridTemplateColumns: "1fr 2fr", gap: 10 }}>
                        <div className="agency-form-group">
                          <label>Hold Duration (Hours)</label>
                          <input
                            type="number"
                            min="1"
                            max="720"
                            className="company-agency-input"
                            value={bookingHoldHours}
                            onChange={(e) => setBookingHoldHours(e.target.value)}
                          />
                        </div>
                        <div className="agency-form-group">
                          <label>Approval Notes (Optional)</label>
                          <input
                            type="text"
                            className="company-agency-input"
                            value={bookingCompanyNotes}
                            onChange={(e) => setBookingCompanyNotes(e.target.value)}
                            placeholder="Internal review or token assignment notes..."
                          />
                        </div>
                      </div>
                      <div className="agency-form-group">
                        <label>Token Payment &amp; Settlement Instructions</label>
                        <textarea
                          rows={3}
                          className="company-agency-input"
                          value={bookingInstructions}
                          onChange={(e) => setBookingInstructions(e.target.value)}
                          placeholder="Company bank/escrow transfer instructions for token payment..."
                        />
                      </div>
                      <div className="agency-form-group">
                        <label>Sale Agreement Terms (Prepared for Buyer/Agency Signature)</label>
                        <textarea
                          rows={4}
                          className="company-agency-input"
                          value={bookingAgreementText}
                          onChange={(e) => setBookingAgreementText(e.target.value)}
                          placeholder="Enter standard sale booking agreement terms..."
                        />
                      </div>
                    </>
                  ) : (
                    <div className="agency-form-group">
                      <label>Rejection Reason *</label>
                      <textarea
                        rows={3}
                        className="company-agency-input"
                        value={bookingRejectReason}
                        onChange={(e) => setBookingRejectReason(e.target.value)}
                        placeholder="Explain why this booking request cannot be approved..."
                        required
                      />
                    </div>
                  )}

                  <label
                    style={{
                      display: "flex",
                      alignItems: "flex-start",
                      gap: 8,
                      fontSize: "0.82rem",
                      color: "var(--ag-text-soft)",
                      marginTop: 12,
                      padding: "10px 12px",
                      borderRadius: 8,
                      background: "var(--ag-surface-2)",
                      border: "1px solid var(--ag-border-subtle)",
                      cursor: "pointer",
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={bookingDecisionConfirmed}
                      onChange={(e) => setBookingDecisionConfirmed(e.target.checked)}
                      style={{ marginTop: 3 }}
                    />
                    <span>
                      {bookingDecisionType === "Approve"
                        ? "I confirm approving this booking request, placing the central property hold, and sharing token instructions with the agency."
                        : "I confirm rejecting this booking request and notifying the partner agency."}
                    </span>
                  </label>
                </div>
                <div className="agency-modal-foot">
                  <button type="button" className="agency-btn-secondary" onClick={() => setBookingActionId(null)}>
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="agency-btn-action"
                    disabled={submitting || !bookingDecisionConfirmed || resolveBookingRequestStatus(bookingActionId) !== "Requested"}
                  >
                    {submitting ? "Submitting..." : `Confirm ${bookingDecisionType}`}
                  </button>
                </div>
              </form>
            </div>
          </div>
        );
      })()}

      {/* Modal: Review Booking Request, Token Payments, Installment Schedule & Sale Agreement Details */}
      {reviewBookingReqId && (() => {
        const reqNotif = bookingRequestNotifications.find((n) => n.related_record_id === reviewBookingReqId);
        const decided = decidedBookingStatuses[reviewBookingReqId];
        const resolvedStatus = resolveBookingRequestStatus(reviewBookingReqId);
        const liveBooking = decided?.bookingId ? bookingsById.get(decided.bookingId) : undefined;
        const prop = liveBooking?.property_id ? propertiesById.get(liveBooking.property_id) : undefined;
        const proofs = liveBooking ? paymentProofsByBookingId[liveBooking.id] || [] : [];
        const collSummary = liveBooking ? collectionsByBookingId[liveBooking.id] : undefined;
        const bookingPlan = liveBooking ? paymentPlansByBookingId[liveBooking.id] : undefined;
        const planMetrics = summarizeInstallmentPlanMetrics(bookingPlan, collSummary);
        const installmentsById = new Map(planMetrics.rows.map((r) => [r.id, r]));
        const verifiedPaid = proofs
          .filter((p) => String(p.status || "").toLowerCase() === "verified")
          .reduce((sum, p) => sum + Number(p.amount || 0), 0);
        const agreedVal = decided?.agreedPrice || (liveBooking?.agreed_price ? String(liveBooking.agreed_price) : "");
        const tokenVal = decided?.bookingAmount || (liveBooking?.booking_amount ? String(liveBooking.booking_amount) : "");
        const parsedAmounts = parseCompanyBookingNotificationAmounts(reqNotif?.message);
        const propertyPriceNum = Number(
          agreedVal ||
          liveBooking?.agreed_price ||
          collSummary?.agreed_price ||
          parsedAmounts.proposedPrice ||
          0
        );
        const tokenAmtNum = Number(tokenVal || liveBooking?.booking_amount || 0);
        const authoritativePaid = collSummary
          ? Number(collSummary.net_collected ?? collSummary.total_verified ?? verifiedPaid)
          : verifiedPaid;
        const authoritativeRemaining = collSummary
          ? Math.max(0, Number(collSummary.outstanding_balance ?? 0))
          : Math.max(0, propertyPriceNum - authoritativePaid);
        const pendingVerifAmt = collSummary
          ? Math.max(0, Number(collSummary.pending_payments ?? 0))
          : proofs
            .filter((p) => ["pending", "under verification"].includes(String(p.status || "").toLowerCase()))
            .reduce((s, p) => s + Number(p.amount || 0), 0);
        const progressPct =
          propertyPriceNum > 0
            ? Math.min(100, Math.max(0, Math.round((authoritativePaid / propertyPriceNum) * 1000) / 10))
            : 0;
        const paymentPref =
          liveBooking?.payment_preference || collSummary?.payment_preference || null;
        const isBookingFullyPaid =
          propertyPriceNum > 0 && authoritativePaid > 0 && authoritativeRemaining <= 0;
        const isDecidedApproved =
          resolvedStatus === "Approved" || resolvedStatus === "Confirmed";
        const agreementTextToShow = decided?.agreementText || "";
        const draftTotalAmount = planDraftRows.reduce(
          (sum, row) => sum + (Number.isFinite(Number(row.amount)) ? Number(row.amount) : 0),
          0
        );

        return (
          <div className="agency-modal-backdrop" role="presentation" onClick={() => setReviewBookingReqId(null)}>
            <div className="agency-modal" role="dialog" aria-modal="true" style={{ maxWidth: 740 }} onClick={(e) => e.stopPropagation()}>
              <div className="agency-modal-head">
                <h3>Booking, Installments &amp; Agreement Details (#{reviewBookingReqId.slice(0, 8).toUpperCase()})</h3>
                <button type="button" className="agency-toggle-btn" onClick={() => setReviewBookingReqId(null)}>
                  <XIcon size={18} />
                </button>
              </div>
              <div className="agency-modal-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                <div style={{ padding: 12, borderRadius: 8, background: "var(--ag-surface-2)", border: "1px solid var(--ag-border-subtle)", fontSize: "0.84rem" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                    <strong>{prop ? `${prop.name} (${prop.city}) · ${prop.status}` : reqNotif?.title || "Sale Booking Request"}</strong>
                    <span className={`agency-badge ${getBookingBadgeClass(isBookingFullyPaid ? "Confirmed" : resolvedStatus)}`}>
                      {isBookingFullyPaid ? "Completed · Fully Paid" : resolvedStatus}
                    </span>
                  </div>
                  {reqNotif?.message && <p style={{ margin: "6px 0 0 0", color: "var(--ag-text-soft)" }}>{reqNotif.message}</p>}
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginTop: 10 }}>
                    <div><strong>Booking Request ID:</strong> <code>#{reviewBookingReqId.slice(0, 8).toUpperCase()}</code></div>
                    <div><strong>Booking ID:</strong> {decided?.bookingId ? `#${decided.bookingId.slice(0, 8).toUpperCase()}` : "Pending Approval"}</div>
                    <div><strong>Request Date:</strong> {reqNotif?.created_at ? new Date(reqNotif.created_at).toLocaleString() : "—"}</div>
                    <div>
                      <strong>Buyer Details:</strong>{" "}
                      {liveBooking
                        ? [liveBooking.buyer_name, liveBooking.buyer_email, liveBooking.buyer_phone]
                          .filter(Boolean)
                          .join(" · ")
                        : "Available after approval sync"}
                    </div>
                    <div>
                      <strong>Payment Preference:</strong>{" "}
                      {paymentPref || "Available after approval sync"}
                    </div>
                    <div>
                      <strong>{agreedVal ? "Property Price (Agreed):" : "Proposed Price:"}</strong>{" "}
                      {propertyPriceNum > 0
                        ? formatInrCurrency(propertyPriceNum)
                        : "Per notification details"}
                    </div>
                    <div>
                      <strong>Company-Confirmed Token:</strong>{" "}
                      {isDecidedApproved && tokenVal ? (
                        <strong style={{ color: "#38bdf8" }}>{formatInrCurrency(tokenVal)}</strong>
                      ) : resolvedStatus === "Requested" ? (
                        <span style={{ color: "#fbbf24" }}>Pending Company Determination</span>
                      ) : (
                        "See booking summary"
                      )}
                    </div>
                    {parsedAmounts.provisionalToken && (
                      <div>
                        <strong>Provisional Request Token:</strong>{" "}
                        {formatInrCurrency(parsedAmounts.provisionalToken)}
                      </div>
                    )}
                    <div>
                      <strong>Total Amount Paid:</strong>{" "}
                      <strong style={{ color: "#10b981" }}>{formatInrCurrency(authoritativePaid)}</strong>
                    </div>
                    <div>
                      <strong>Remaining Balance:</strong>{" "}
                      <strong style={{ color: isBookingFullyPaid ? "#10b981" : "#f59e0b" }}>
                        {formatInrCurrency(authoritativeRemaining)}
                      </strong>
                    </div>
                    <div><strong>Agreement Status:</strong> {resolveSaleAgreementDisplayStatus(decided?.agreementStatus)}</div>
                    {(decided?.holdExpiresAt || liveBooking?.hold_expires_at) && (
                      <div><strong>Hold Expires:</strong> {new Date(String(decided?.holdExpiresAt || liveBooking?.hold_expires_at)).toLocaleString()}</div>
                    )}
                    {decided?.rejectionReason && (
                      <div style={{ color: "#ef4444" }}><strong>Rejection Reason:</strong> {decided.rejectionReason}</div>
                    )}
                  </div>
                </div>

                {liveBooking && propertyPriceNum > 0 && (
                  <div className="agency-payment-summary-box">
                    <div className="agency-payment-summary-head">
                      <div>
                        <strong style={{ fontSize: "0.88rem", color: "var(--ag-text)" }}>
                          Payment Progress &amp; Collection Ledger
                        </strong>
                        <div style={{ fontSize: "0.75rem", color: "var(--ag-text-muted)" }}>
                          Token + Verified Installments vs. Remaining Property Balance
                        </div>
                      </div>
                      <button
                        type="button"
                        className="company-agency-btn-secondary"
                        style={{ padding: "4px 10px", fontSize: "0.74rem", minHeight: 28 }}
                        disabled={loadingPlanBookingId === liveBooking.id}
                        onClick={() => void refreshBookingInstallmentDetails(liveBooking)}
                      >
                        {loadingPlanBookingId === liveBooking.id ? "Syncing..." : "Refresh Ledger & Plan"}
                      </button>
                    </div>
                    <div className="agency-progress-wrap">
                      <div className="agency-progress-meta">
                        <span>Property Price: <strong>{formatInrCurrency(propertyPriceNum)}</strong></span>
                        <span>
                          Paid: <strong style={{ color: "#10b981" }}>{formatInrCurrency(authoritativePaid)} ({progressPct}%)</strong>
                        </span>
                        <span>
                          Remaining:{" "}
                          <strong style={{ color: isBookingFullyPaid ? "#10b981" : "#f59e0b" }}>
                            {formatInrCurrency(authoritativeRemaining)}
                          </strong>
                        </span>
                      </div>
                      <div className="agency-progress-track lg">
                        <div className="agency-progress-fill" style={{ width: `${progressPct}%` }} />
                      </div>
                    </div>
                    {pendingVerifAmt > 0 && (
                      <div style={{ fontSize: "0.76rem", color: "#60a5fa" }}>
                        Pending Finance Verification: <strong>{formatInrCurrency(pendingVerifAmt)}</strong> (not counted as paid until verified).
                      </div>
                    )}
                  </div>
                )}

                {liveBooking && (paymentPref === "Installments" || planMetrics.hasPlan) && (
                  <div className="agency-payment-summary-box">
                    <div className="agency-payment-summary-head">
                      <div>
                        <strong style={{ fontSize: "0.88rem", color: "var(--ag-text)" }}>
                          Installment Payment Schedule
                        </strong>
                        <div style={{ fontSize: "0.75rem", color: "var(--ag-text-muted)" }}>
                          {planMetrics.hasPlan
                            ? `${planMetrics.completedCount} completed · ${planMetrics.pendingCount} pending${planMetrics.overdueCount > 0 ? ` · ${planMetrics.overdueCount} overdue` : ""}`
                            : "No installment schedule configured yet on this booking."}
                        </div>
                      </div>
                      {planMetrics.nextInstallment && (
                        <span className="agency-badge pending">
                          Next Due: {planMetrics.nextInstallment.dueDate} ({formatInrCurrency(planMetrics.nextInstallment.payableAmount)})
                        </span>
                      )}
                    </div>

                    {liveBooking.installment_request_notes && (
                      <div style={{ fontSize: "0.78rem", color: "var(--ag-text-soft)", padding: "6px 8px", borderRadius: 6, background: "var(--ag-surface-2)" }}>
                        <strong>Installment Notes:</strong> {liveBooking.installment_request_notes}
                      </div>
                    )}

                    {tokenAmtNum > 0 && (
                      <div style={{ fontSize: "0.78rem", color: "var(--ag-text-soft)", display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 6, padding: "6px 8px", borderRadius: 6, background: "var(--ag-surface-2)" }}>
                        <span>
                          <strong>Initial Booking Token Advance:</strong> {formatInrCurrency(tokenAmtNum)}
                        </span>
                        <span className={`agency-badge ${authoritativePaid >= tokenAmtNum ? "active" : "pending"}`}>
                          {authoritativePaid >= tokenAmtNum ? "Token Paid" : "Token Pending"}
                        </span>
                      </div>
                    )}

                    {planMetrics.hasPlan ? (
                      <div className="company-agency-table-wrap">
                        <table className="company-agency-table">
                          <thead>
                            <tr>
                              <th># / Milestone</th>
                              <th>Due Date</th>
                              <th>Amount</th>
                              <th>Paid</th>
                              <th>Remaining</th>
                              <th>Status</th>
                            </tr>
                          </thead>
                          <tbody>
                            {planMetrics.rows.map((row) => (
                              <tr key={row.id}>
                                <td>
                                  <strong>{row.sequence}. {row.name}</strong>
                                  <div className="company-agency-subtitle" style={{ fontSize: "0.68rem" }}>
                                    ID: <code>{row.id}</code>
                                  </div>
                                </td>
                                <td>{row.dueDate}</td>
                                <td>{formatInrCurrency(row.amount)}</td>
                                <td style={{ color: "#10b981", fontWeight: 600 }}>
                                  {formatInrCurrency(row.netCollected)}
                                </td>
                                <td>
                                  <span style={{ color: row.outstandingBalance <= 0 ? "#10b981" : "#f59e0b", fontWeight: 600 }}>
                                    {formatInrCurrency(row.outstandingBalance)}
                                  </span>
                                  {row.pendingAmount > 0 && (
                                    <div style={{ fontSize: "0.68rem", color: "#60a5fa" }}>
                                      Verifying: {formatInrCurrency(row.pendingAmount)}
                                    </div>
                                  )}
                                </td>
                                <td>
                                  <span className={`agency-badge ${getBadgeToneClass(row.displayStatus)}`}>
                                    {row.displayStatus}
                                  </span>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <div>
                        {(liveBooking.status === "Pending" || liveBooking.status === "Confirmed") &&
                          authoritativeRemaining > 0 ? (
                          pendingVerifAmt > 0 ? (
                            <p className="company-agency-subtitle" style={{ margin: 0, fontSize: "0.78rem" }}>
                              Verify or reject pending payment proofs ({formatInrCurrency(pendingVerifAmt)}) before creating an installment schedule for the remaining property balance.
                            </p>
                          ) : !showCreatePlanForm ? (
                            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
                              <span className="company-agency-subtitle" style={{ fontSize: "0.78rem" }}>
                                Remaining balance eligible for structured scheduling: <strong>{formatInrCurrency(authoritativeRemaining)}</strong>
                              </span>
                              <button
                                type="button"
                                className="agency-btn-action"
                                style={{ padding: "5px 12px", fontSize: "0.75rem" }}
                                onClick={() => openCreateInstallmentPlanForm(authoritativeRemaining)}
                              >
                                + Create Installment Schedule
                              </button>
                            </div>
                          ) : (
                            <form
                              onSubmit={(e) => void handleCreateInstallmentPlanSubmit(e, liveBooking, authoritativeRemaining)}
                              style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 4 }}
                            >
                              {planError && (
                                <div className="agency-login-alert" style={{ marginBottom: 0 }}>
                                  <AlertCircleIcon size={15} />
                                  <span>{planError}</span>
                                </div>
                              )}
                              <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.76rem", color: "var(--ag-text-muted)", flexWrap: "wrap", gap: 6 }}>
                                <span>Target Remaining Balance: <strong>{formatInrCurrency(authoritativeRemaining)}</strong></span>
                                <span>
                                  Draft Total:{" "}
                                  <strong
                                    style={{
                                      color:
                                        Math.abs(draftTotalAmount - authoritativeRemaining) <= 0.01
                                          ? "#10b981"
                                          : "#f59e0b",
                                    }}
                                  >
                                    {formatInrCurrency(draftTotalAmount)}
                                  </strong>
                                </span>
                              </div>
                              {planDraftRows.map((row, idx) => (
                                <div
                                  key={idx}
                                  style={{
                                    display: "grid",
                                    gridTemplateColumns: "1.4fr 1fr 1fr auto",
                                    gap: 6,
                                    alignItems: "center",
                                  }}
                                >
                                  <input
                                    type="text"
                                    className="company-agency-input"
                                    placeholder={`Milestone ${idx + 1} name`}
                                    value={row.name}
                                    onChange={(e) => {
                                      const val = e.target.value;
                                      setPlanDraftRows((prev) =>
                                        prev.map((item, i) => (i === idx ? { ...item, name: val } : item))
                                      );
                                    }}
                                    required
                                  />
                                  <input
                                    type="number"
                                    className="company-agency-input"
                                    placeholder="Amount (₹)"
                                    value={row.amount}
                                    onChange={(e) => {
                                      const val = e.target.value;
                                      setPlanDraftRows((prev) =>
                                        prev.map((item, i) => (i === idx ? { ...item, amount: val } : item))
                                      );
                                    }}
                                    required
                                  />
                                  <input
                                    type="date"
                                    className="company-agency-input"
                                    value={row.due_date}
                                    onChange={(e) => {
                                      const val = e.target.value;
                                      setPlanDraftRows((prev) =>
                                        prev.map((item, i) => (i === idx ? { ...item, due_date: val } : item))
                                      );
                                    }}
                                    required
                                  />
                                  {planDraftRows.length > 1 && (
                                    <button
                                      type="button"
                                      className="company-agency-btn-secondary"
                                      style={{ padding: "6px 8px", fontSize: "0.74rem", color: "#ef4444" }}
                                      onClick={() =>
                                        setPlanDraftRows((prev) => prev.filter((_, i) => i !== idx))
                                      }
                                    >
                                      Remove
                                    </button>
                                  )}
                                </div>
                              ))}
                              <input
                                type="text"
                                className="company-agency-input"
                                placeholder="Schedule notes (optional)"
                                value={planDraftNotes}
                                onChange={(e) => setPlanDraftNotes(e.target.value)}
                              />
                              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", justifyContent: "space-between" }}>
                                <button
                                  type="button"
                                  className="company-agency-btn-secondary"
                                  style={{ padding: "5px 10px", fontSize: "0.74rem" }}
                                  onClick={() => {
                                    const unallocated = Math.max(0, authoritativeRemaining - draftTotalAmount);
                                    const nextDate = new Date();
                                    nextDate.setDate(nextDate.getDate() + 30 * (planDraftRows.length + 1));
                                    setPlanDraftRows((prev) => [
                                      ...prev,
                                      {
                                        name: `Installment ${prev.length + 1}`,
                                        amount: unallocated > 0 ? String(unallocated) : "",
                                        due_date: nextDate.toISOString().slice(0, 10),
                                        notes: "",
                                      },
                                    ]);
                                  }}
                                >
                                  + Add Installment Row
                                </button>
                                <div style={{ display: "flex", gap: 8 }}>
                                  <button
                                    type="button"
                                    className="company-agency-btn-secondary"
                                    style={{ padding: "5px 10px", fontSize: "0.74rem" }}
                                    onClick={() => {
                                      setShowCreatePlanForm(false);
                                      setPlanError(null);
                                    }}
                                  >
                                    Cancel
                                  </button>
                                  <button
                                    type="submit"
                                    className="agency-btn-action"
                                    style={{ padding: "5px 12px", fontSize: "0.75rem" }}
                                    disabled={savingPlan}
                                  >
                                    {savingPlan ? "Saving..." : "Save Installment Schedule"}
                                  </button>
                                </div>
                              </div>
                            </form>
                          )
                        ) : (
                          <p className="company-agency-subtitle" style={{ margin: 0, fontSize: "0.78rem" }}>
                            {authoritativeRemaining <= 0
                              ? "Remaining balance is ₹0 — no additional installments needed."
                              : "Approve the booking request before creating an installment schedule."}
                          </p>
                        )}
                      </div>
                    )}
                  </div>
                )}

                {decided?.paymentInstructions && (
                  <div style={{ padding: 10, borderRadius: 8, background: "rgba(59, 130, 246, 0.08)", border: "1px solid rgba(59, 130, 246, 0.25)", fontSize: "0.82rem" }}>
                    <strong>Token Payment Instructions:</strong>
                    <div style={{ marginTop: 4, color: "var(--ag-text-soft)" }}>{decided.paymentInstructions}</div>
                  </div>
                )}

                <div>
                  <strong style={{ fontSize: "0.86rem" }}>Payment History &amp; Verification ({proofs.length})</strong>
                  {proofs.length === 0 ? (
                    <p className="company-agency-subtitle" style={{ margin: "4px 0 0 0", fontSize: "0.8rem" }}>
                      {liveBooking
                        ? "No payment proofs submitted for this booking yet."
                        : "Approve the booking request first to generate a booking record and receive token payment proofs."}
                    </p>
                  ) : (
                    <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 6 }}>
                      {proofs.map((p) => {
                        const txLabel = mapTransactionStatusDisplayLabel(p.status);
                        const linkedMilestone = p.installment_id
                          ? installmentsById.get(p.installment_id)
                          : undefined;
                        return (
                          <div
                            key={p.id}
                            style={{
                              padding: "8px 10px",
                              borderRadius: 6,
                              background: "var(--ag-surface-2)",
                              border: "1px solid var(--ag-border-subtle)",
                              display: "flex",
                              justifyContent: "space-between",
                              alignItems: "center",
                              gap: 8,
                              flexWrap: "wrap",
                              fontSize: "0.8rem",
                            }}
                          >
                            <div>
                              <strong>{formatInrCurrency(p.amount)}</strong> · {p.payment_method}
                              {p.transaction_reference ? ` · Ref: ${p.transaction_reference}` : ""}
                              {linkedMilestone && (
                                <span style={{ color: "#38bdf8" }}>
                                  {" "}· Milestone: {linkedMilestone.sequence}. {linkedMilestone.name}
                                </span>
                              )}
                              <div className="company-agency-subtitle" style={{ fontSize: "0.72rem" }}>
                                {new Date(p.payment_date || p.created_at).toLocaleString()} {p.notes ? `· ${p.notes}` : ""}
                              </div>
                            </div>
                            <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                              <span className={`agency-badge ${getBadgeToneClass(txLabel)}`}>
                                {txLabel}
                              </span>
                              {["pending", "under verification"].includes(String(p.status || "").toLowerCase()) && (
                                <>
                                  <button
                                    type="button"
                                    className="agency-btn-action"
                                    style={{ padding: "3px 8px", fontSize: "0.72rem" }}
                                    onClick={() => {
                                      setModalError(null);
                                      setPaymentConfirmNotes("");
                                      setPaymentConfirmModal({
                                        paymentId: p.id,
                                        decision: "Verify",
                                        bookingId: p.booking_id,
                                        amount: p.amount,
                                        method: p.payment_method,
                                        reference: p.transaction_reference,
                                      });
                                    }}
                                  >
                                    Verify
                                  </button>
                                  <button
                                    type="button"
                                    className="company-agency-btn-secondary"
                                    style={{ padding: "3px 8px", fontSize: "0.72rem", color: "#ef4444" }}
                                    onClick={() => {
                                      setModalError(null);
                                      setPaymentConfirmNotes("");
                                      setPaymentConfirmModal({
                                        paymentId: p.id,
                                        decision: "Reject",
                                        bookingId: p.booking_id,
                                        amount: p.amount,
                                        method: p.payment_method,
                                        reference: p.transaction_reference,
                                      });
                                    }}
                                  >
                                    Reject
                                  </button>
                                </>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>

                <div>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                    <strong style={{ fontSize: "0.86rem" }}>Sale Agreement Document</strong>
                    {agreementTextToShow && (
                      <button
                        type="button"
                        className="agency-btn-secondary"
                        style={{ padding: "4px 10px", fontSize: "0.75rem" }}
                        onClick={() =>
                          downloadAgreementTextDocument(
                            `sale-agreement-${reviewBookingReqId.slice(0, 8)}.txt`,
                            agreementTextToShow
                          )
                        }
                      >
                        Download Agreement
                      </button>
                    )}
                  </div>
                  {agreementTextToShow ? (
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
                        maxHeight: 170,
                        overflowY: "auto",
                      }}
                    >
                      {agreementTextToShow}
                    </pre>
                  ) : (
                    <p className="company-agency-subtitle" style={{ margin: "4px 0 0 0", fontSize: "0.8rem" }}>
                      Agreement text will be available here once recorded during booking approval. (Backend API does not expose stored sale agreement text separately after page reload.)
                    </p>
                  )}
                </div>
              </div>
              <div className="agency-modal-foot">
                {resolvedStatus === "Approved" && (
                  <button
                    type="button"
                    className="agency-btn-action"
                    onClick={() => {
                      const target = reviewBookingReqId;
                      setReviewBookingReqId(null);
                      handleConfirmBooking(target);
                    }}
                  >
                    Proceed to Final Confirmation
                  </button>
                )}
                <button type="button" className="agency-btn-secondary" onClick={() => setReviewBookingReqId(null)}>
                  Close
                </button>
              </div>
            </div>
          </div>
        );
      })()}

      {/* Modal: Connection Lifecycle Action Confirmation (Replaces window.prompt) */}
      {connActionModal && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => !submitting && setConnActionModal(null)}>
          <div className="agency-modal" role="dialog" aria-modal="true" style={{ maxWidth: 460 }} onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Confirm Connection {connActionModal.action.charAt(0).toUpperCase() + connActionModal.action.slice(1)}</h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setConnActionModal(null)}>
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSubmitConnActionModal}>
              <div className="agency-modal-body">
                {modalError && (
                  <div className="agency-login-alert" style={{ marginBottom: 10 }}>
                    <AlertCircleIcon size={16} />
                    <span>{modalError}</span>
                  </div>
                )}
                <p style={{ marginTop: 0, fontSize: "0.875rem", color: "var(--ag-text-soft)" }}>
                  Partner Agency: <strong>{connActionModal.connName}</strong>
                </p>
                {connActionModal.action !== "activate" ? (
                  <div className="agency-form-group">
                    <label>Reason (min 5 characters) *</label>
                    <textarea
                      rows={3}
                      className="company-agency-input"
                      value={connActionReason}
                      onChange={(e) => setConnActionReason(e.target.value)}
                      placeholder={`Explain why this connection should be ${connActionModal.action}ed...`}
                      required
                    />
                  </div>
                ) : (
                  <p style={{ margin: 0, fontSize: "0.84rem", color: "var(--ag-text-soft)" }}>
                    Activating this connection enables shared property inventory, site visits, offers, and booking workflows with this agency.
                  </p>
                )}
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setConnActionModal(null)}>
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={submitting}>
                  {submitting ? "Updating..." : `Confirm ${connActionModal.action}`}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Token Payment Proof Verification Confirmation */}
      {paymentConfirmModal && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => !submitting && setPaymentConfirmModal(null)}>
          <div className="agency-modal" role="dialog" aria-modal="true" style={{ maxWidth: 460 }} onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Confirm Payment {paymentConfirmModal.decision}</h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setPaymentConfirmModal(null)}>
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSubmitPaymentConfirm}>
              <div className="agency-modal-body">
                {modalError && (
                  <div className="agency-login-alert" style={{ marginBottom: 10 }}>
                    <AlertCircleIcon size={16} />
                    <span>{modalError}</span>
                  </div>
                )}
                <div style={{ padding: 10, borderRadius: 8, background: "var(--ag-surface-2)", border: "1px solid var(--ag-border-subtle)", fontSize: "0.84rem", marginBottom: 10 }}>
                  <div><strong>Payment ID:</strong> <code>#{paymentConfirmModal.paymentId.slice(0, 8).toUpperCase()}</code></div>
                  {paymentConfirmModal.amount !== undefined && (
                    <div><strong>Amount:</strong> ₹{Number(paymentConfirmModal.amount).toLocaleString("en-IN")} ({paymentConfirmModal.method})</div>
                  )}
                  {paymentConfirmModal.reference && (
                    <div><strong>Reference / UTR:</strong> <code>{paymentConfirmModal.reference}</code></div>
                  )}
                </div>
                <div className="agency-form-group">
                  <label>Finance Verification Notes (Optional)</label>
                  <input
                    type="text"
                    className="company-agency-input"
                    value={paymentConfirmNotes}
                    onChange={(e) => setPaymentConfirmNotes(e.target.value)}
                    placeholder="Bank statement match reference or rejection reason..."
                  />
                </div>
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setPaymentConfirmModal(null)}>
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={submitting}>
                  {submitting ? "Processing..." : `Confirm ${paymentConfirmModal.decision}`}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Final Sale Booking Confirmation */}
      {confirmBookingTarget && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => !submitting && setConfirmBookingTarget(null)}>
          <div className="agency-modal" role="dialog" aria-modal="true" style={{ maxWidth: 480 }} onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Confirm Final Sale Booking</h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setConfirmBookingTarget(null)}>
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSubmitFinalConfirmBooking}>
              <div className="agency-modal-body">
                {modalError && (
                  <div className="agency-login-alert" style={{ marginBottom: 10 }}>
                    <AlertCircleIcon size={16} />
                    <span>{modalError}</span>
                  </div>
                )}
                <div style={{ padding: 12, borderRadius: 8, background: "var(--ag-surface-2)", border: "1px solid var(--ag-border-subtle)", fontSize: "0.84rem", display: "flex", flexDirection: "column", gap: 4 }}>
                  <div><strong>Request ID:</strong> <code>#{confirmBookingTarget.reqId.slice(0, 8).toUpperCase()}</code></div>
                  <div><strong>Property:</strong> {confirmBookingTarget.propertyLabel}</div>
                  <div><strong>Buyer:</strong> {confirmBookingTarget.buyerLabel}</div>
                  {confirmBookingTarget.agreedPrice && (
                    <div><strong>Agreed Sale Price:</strong> ₹{Number(confirmBookingTarget.agreedPrice).toLocaleString("en-IN")}</div>
                  )}
                  {confirmBookingTarget.bookingAmount && (
                    <div><strong>Required Token Amount:</strong> ₹{Number(confirmBookingTarget.bookingAmount).toLocaleString("en-IN")}</div>
                  )}
                  <div><strong>Verified Paid:</strong> ₹{confirmBookingTarget.verifiedPaid.toLocaleString("en-IN")}</div>
                  <div><strong>Agreement Status:</strong> {confirmBookingTarget.agreementStatusLabel}</div>
                </div>
                <p style={{ margin: "10px 0 0 0", fontSize: "0.8rem", color: "var(--ag-text-muted)" }}>
                  Confirming this booking marks the property as Booked and triggers commission eligibility tracking if payment and signed agreement checks pass on the backend.
                </p>
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setConfirmBookingTarget(null)}>
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={submitting}>
                  {submitting ? "Confirming..." : "Confirm Final Booking"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Rental Booking Request Decision Confirmation */}
      {rentalDecisionTarget && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => !submitting && setRentalDecisionTarget(null)}>
          <div className="agency-modal" role="dialog" aria-modal="true" style={{ maxWidth: 460 }} onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Confirm Rental Request {rentalDecisionTarget.decision}</h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setRentalDecisionTarget(null)}>
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSubmitRentalRequestDecision}>
              <div className="agency-modal-body">
                {modalError && (
                  <div className="agency-login-alert" style={{ marginBottom: 10 }}>
                    <AlertCircleIcon size={16} />
                    <span>{modalError}</span>
                  </div>
                )}
                <p style={{ marginTop: 0, fontSize: "0.84rem", color: "var(--ag-text-soft)" }}>
                  Customer: <strong>{rentalDecisionTarget.req.customer_name}</strong> · Proposed Rent: ₹
                  {Number(rentalDecisionTarget.req.proposed_rent_amount || 0).toLocaleString("en-IN")} / mo
                </p>
                {rentalDecisionTarget.decision === "Reject" && (
                  <div className="agency-form-group">
                    <label>Rejection Reason *</label>
                    <textarea
                      rows={3}
                      className="company-agency-input"
                      value={rentalDecisionReason}
                      onChange={(e) => setRentalDecisionReason(e.target.value)}
                      placeholder="Explain why this rental request cannot be approved..."
                      required
                    />
                  </div>
                )}
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setRentalDecisionTarget(null)}>
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={submitting}>
                  {submitting ? "Submitting..." : `Confirm ${rentalDecisionTarget.decision}`}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Approve Commission Entry */}
      {commApproveTarget && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => !submitting && setCommApproveTarget(null)}>
          <div className="agency-modal" role="dialog" aria-modal="true" style={{ maxWidth: 480 }} onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Approve Agency Commission</h3>
              <button
                type="button"
                className="agency-toggle-btn"
                disabled={submitting}
                onClick={() => !submitting && setCommApproveTarget(null)}
              >
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSubmitCommissionApprove}>
              <div className="agency-modal-body">
                {modalError && (
                  <div className="agency-login-alert" style={{ marginBottom: 10 }}>
                    <AlertCircleIcon size={16} />
                    <span>{modalError}</span>
                  </div>
                )}
                <div
                  style={{
                    padding: 12,
                    borderRadius: 8,
                    background: "var(--ag-surface-2)",
                    border: "1px solid var(--ag-border-subtle)",
                    fontSize: "0.82rem",
                    marginBottom: 12,
                    display: "flex",
                    flexDirection: "column",
                    gap: 5,
                  }}
                >
                  <div>
                    <strong>Commission ID:</strong> <code>#{commApproveTarget.id.slice(0, 8).toUpperCase()}</code>{" "}
                    <span className="company-agency-subtitle" style={{ fontSize: "0.72rem" }}>
                      ({commApproveTarget.id})
                    </span>
                  </div>
                  <div>
                    <strong>Agency Name:</strong>{" "}
                    {commApproveTarget.agency_name ||
                      (commApproveTarget.connection_id
                        ? connectionsById.get(commApproveTarget.connection_id)?.agency_name
                        : null) ||
                      "Partner Agency"}
                  </div>
                  <div>
                    <strong>Booking Reference:</strong>{" "}
                    <span>{resolveCommissionBookingReference(commApproveTarget)}</span>
                  </div>
                  <div>
                    <strong>Transaction Type:</strong> {commApproveTarget.transaction_type}
                  </div>
                  <div>
                    <strong>Commission Amount (Gross):</strong>{" "}
                    {Number(commApproveTarget.gross_commission || 0) > 0
                      ? formatInrCurrency(commApproveTarget.gross_commission)
                      : commApproveTarget.source === "manual_lookup"
                        ? "Verified on server"
                        : "—"}
                    {Number(commApproveTarget.tax_deduction || 0) + Number(commApproveTarget.other_deductions || 0) > 0
                      ? ` (Deductions: ${formatInrCurrency(
                        Number(commApproveTarget.tax_deduction || 0) +
                        Number(commApproveTarget.other_deductions || 0)
                      )})`
                      : ""}
                  </div>
                  <div style={{ color: "#10b981", fontWeight: 600 }}>
                    <strong>Net Payable:</strong>{" "}
                    {Number(commApproveTarget.net_payable || 0) > 0
                      ? formatInrCurrency(commApproveTarget.net_payable)
                      : commApproveTarget.source === "manual_lookup"
                        ? "Verified on server"
                        : "₹0"}
                  </div>
                </div>
                <p style={{ margin: "0 0 10px 0", fontSize: "0.8rem", color: "var(--ag-text-muted)" }}>
                  Approving moves this commission to <strong>Approved – Unpaid</strong> and notifies the partner agency. No payment proof is recorded until you record the actual payout with UTR reference and date.
                </p>
                <div className="agency-form-group">
                  <label>Approval Notes (Optional)</label>
                  <textarea
                    rows={2}
                    maxLength={1000}
                    className="company-agency-input"
                    value={commApproveNotes}
                    onChange={(e) => setCommApproveNotes(e.target.value)}
                    placeholder="e.g. Verified sale booking & signed agreement"
                  />
                </div>
              </div>
              <div className="agency-modal-foot">
                <button
                  type="button"
                  className="agency-btn-secondary"
                  disabled={submitting}
                  onClick={() => !submitting && setCommApproveTarget(null)}
                >
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={submitting}>
                  {submitting ? "Approving..." : "Confirm Approval"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Record Commission Payment / Mark Paid */}
      {commPayTarget && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => !submitting && setCommPayTarget(null)}>
          <div className="agency-modal" role="dialog" aria-modal="true" style={{ maxWidth: 520 }} onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Record Agency Commission Payment</h3>
              <button
                type="button"
                className="agency-toggle-btn"
                disabled={submitting}
                onClick={() => !submitting && setCommPayTarget(null)}
              >
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSubmitCommissionPay}>
              <div className="agency-modal-body" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                {modalError && (
                  <div className="agency-login-alert">
                    <AlertCircleIcon size={16} />
                    <span>{modalError}</span>
                  </div>
                )}
                <div
                  style={{
                    padding: 12,
                    borderRadius: 8,
                    background: "var(--ag-surface-2)",
                    border: "1px solid var(--ag-border-subtle)",
                    fontSize: "0.82rem",
                    display: "flex",
                    flexDirection: "column",
                    gap: 5,
                  }}
                >
                  <div>
                    <strong>Agency Name (Read-only):</strong>{" "}
                    {commPayTarget.agency_name ||
                      (commPayTarget.connection_id
                        ? connectionsById.get(commPayTarget.connection_id)?.agency_name
                        : null) ||
                      "Partner Agency"}
                  </div>
                  <div>
                    <strong>Commission ID (Read-only):</strong>{" "}
                    <code>#{commPayTarget.id.slice(0, 8).toUpperCase()}</code>{" "}
                    <span className="company-agency-subtitle" style={{ fontSize: "0.72rem" }}>
                      ({commPayTarget.id})
                    </span>
                  </div>
                  <div>
                    <strong>Related Booking Reference (Read-only):</strong>{" "}
                    {resolveCommissionBookingReference(commPayTarget)}
                    {commPayTarget.property_title ? ` · ${commPayTarget.property_title}` : ""}
                  </div>
                  <div style={{ color: "#3b82f6", fontWeight: 600 }}>
                    <strong>Approved Commission Amount (Net Payable):</strong>{" "}
                    {Number(commPayTarget.net_payable || 0) > 0
                      ? formatInrCurrency(commPayTarget.net_payable)
                      : commPayTarget.source === "manual_lookup"
                        ? "Verified on server (enter exact payout amount below)"
                        : "₹0"}
                  </div>
                </div>

                <div className="agency-form-group">
                  <label>Amount Being Paid (₹) *</label>
                  <input
                    type="number"
                    min="0.01"
                    step="0.01"
                    max={Number(commPayTarget.net_payable || 0) > 0 ? Number(commPayTarget.net_payable) : undefined}
                    className="company-agency-input"
                    value={commPayAmount}
                    onChange={(e) => setCommPayAmount(e.target.value)}
                    placeholder={
                      Number(commPayTarget.net_payable || 0) > 0
                        ? String(commPayTarget.net_payable)
                        : "Enter approved payout amount"
                    }
                    required
                  />
                  <span className="company-agency-subtitle" style={{ fontSize: "0.72rem", marginTop: 2 }}>
                    Full settlement required: the backend marks the full approved commission as Paid in one transaction (partial payouts are not supported).
                  </span>
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                  <div className="agency-form-group">
                    <label>Payment Method *</label>
                    <select
                      className="company-agency-input"
                      value={commPayMethod}
                      onChange={(e) => setCommPayMethod(e.target.value as CommissionPaymentMethod)}
                      required
                    >
                      <option value="bank_transfer">Bank Transfer</option>
                      <option value="neft_rtgs">NEFT / RTGS</option>
                      <option value="upi">UPI</option>
                      <option value="cheque">Cheque / DD</option>
                      <option value="other">Other</option>
                    </select>
                  </div>
                  <div className="agency-form-group">
                    <label>Payment Date *</label>
                    <input
                      type="date"
                      className="company-agency-input"
                      max={getLocalIsoDate()}
                      value={commPayDate}
                      onChange={(e) => setCommPayDate(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <div className="agency-form-group">
                  <label>Payment Reference / UTR Number *</label>
                  <input
                    type="text"
                    maxLength={120}
                    className="company-agency-input"
                    value={commPayReference}
                    onChange={(e) => setCommPayReference(e.target.value)}
                    placeholder="e.g. UTR-HDFC202612018891"
                    required
                  />
                </div>

                <div className="agency-form-group">
                  <label>Payment Notes (Optional)</label>
                  <textarea
                    rows={2}
                    maxLength={850}
                    className="company-agency-input"
                    value={commPayNotes}
                    onChange={(e) => setCommPayNotes(e.target.value)}
                    placeholder="Account suffix, invoice ref, or TDS certificate note..."
                  />
                </div>

                <label
                  style={{
                    display: "flex",
                    alignItems: "flex-start",
                    gap: 8,
                    fontSize: "0.78rem",
                    color: "var(--ag-text-soft)",
                    cursor: "pointer",
                  }}
                >
                  <input
                    type="checkbox"
                    checked={commPayConfirmed}
                    onChange={(e) => setCommPayConfirmed(e.target.checked)}
                    style={{ marginTop: 3 }}
                  />
                  <span>
                    I confirm the commission payout has been completed externally via bank/UPI/cheque transfer
                    and want to record this UTR reference as payout proof. (SCuilONE does not execute live bank transfers.)
                  </span>
                </label>
              </div>
              <div className="agency-modal-foot">
                <button
                  type="button"
                  className="agency-btn-secondary"
                  disabled={submitting}
                  onClick={() => !submitting && setCommPayTarget(null)}
                >
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={submitting}>
                  {submitting ? "Recording Payment..." : "Confirm Payout & Mark Paid"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Reject / Reverse Commission Entry */}
      {commReverseTarget && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => !submitting && setCommReverseTarget(null)}>
          <div className="agency-modal" role="dialog" aria-modal="true" style={{ maxWidth: 460 }} onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Reject / Reverse Commission</h3>
              <button
                type="button"
                className="agency-toggle-btn"
                disabled={submitting}
                onClick={() => !submitting && setCommReverseTarget(null)}
              >
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSubmitCommissionReverse}>
              <div className="agency-modal-body">
                {modalError && (
                  <div className="agency-login-alert" style={{ marginBottom: 10 }}>
                    <AlertCircleIcon size={16} />
                    <span>{modalError}</span>
                  </div>
                )}
                <p style={{ marginTop: 0, fontSize: "0.82rem", color: "var(--ag-text-soft)" }}>
                  Entry <code>#{commReverseTarget.id.slice(0, 8).toUpperCase()}</code> ({commReverseTarget.agency_name || "Agency"})
                  will transition to backend status <strong>Reversed</strong> (Rejected / Reversed), freeing any future corrected calculation if needed.
                </p>
                <div className="agency-form-group">
                  <label>Rejection / Reversal Reason *</label>
                  <textarea
                    rows={3}
                    maxLength={1000}
                    className="company-agency-input"
                    value={commReverseNotes}
                    onChange={(e) => setCommReverseNotes(e.target.value)}
                    placeholder="Explain why this commission entry is rejected or reversed..."
                    required
                  />
                </div>
              </div>
              <div className="agency-modal-foot">
                <button
                  type="button"
                  className="agency-btn-secondary"
                  disabled={submitting}
                  onClick={() => !submitting && setCommReverseTarget(null)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="agency-btn-action"
                  style={{ background: "#dc2626" }}
                  disabled={submitting}
                >
                  {submitting ? "Updating..." : "Confirm Reject / Reverse"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
