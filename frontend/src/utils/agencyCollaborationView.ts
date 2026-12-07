import type {
  AgencyAgreementVersion,
  AgencyNotificationItem,
  AgencySharedProperty,
  CommissionRule,
  CompanyAgencyConnection,
} from "../types/agency";
import type {
  AgencyBookingInstallmentItem,
  AgencyBookingPaymentSummary,
  AgencyOwnSiteVisit,
} from "../types/agencyWorkflow";
import type { CollectionSummary, PaymentPlan, PaymentPlanInstallment } from "../types/paymentPlan";
import type { SiteVisit } from "../types/siteVisit";
import type { Property } from "../types/property";

/** Prefill payload passed from a genuinely Completed Site Visit to AgencyBookings. */
export interface AgencyBookingPrefillState {
  siteVisitId?: string | null;
  offerId?: string | null;
  requirementId?: string | null;
  propertyId: string;
  connectionId: string;
  propertyName: string;
  propertyLocation?: string;
  companyName?: string;
  listingType: "Sale" | "Rent" | "Lease" | string;
  suggestedPrice?: string | number;
  securityDeposit?: string | number | null;
  leadId?: string;
  leadName?: string;
  leadPhone?: string | null;
  leadEmail?: string | null;
  preferredBookingType?: "Sale" | "Rent" | "Lease";
}

export interface TrackedAgencySiteVisit {
  id: string;
  requirementId?: string | null;
  propertyId: string;
  connectionId: string;
  propertyName: string;
  propertyLocation?: string;
  companyName?: string;
  leadId?: string;
  leadName?: string;
  leadPhone?: string | null;
  leadEmail?: string | null;
  scheduledStart: string;
  scheduledEnd?: string;
  status: string;
  companyApprovalStatus: string;
  agencyFeedback?: string;
  interestLevel?: string;
  completedAt?: string | null;
  updatedAt: string;
  /** The agency's own listing: handled by its own team, with no partner connection. */
  ownListing?: boolean;
  assignedToName?: string | null;
  cancellationReason?: string | null;
}

export interface TrackedAgencyOffer {
  id: string;
  propertyId: string;
  connectionId: string;
  propertyName: string;
  propertyLocation?: string;
  companyName?: string;
  leadId?: string;
  leadName?: string;
  offeredPrice: string;
  priceFrequency: string;
  status: string;
  terms?: string;
  createdAt: string;
  updatedAt: string;
}

export interface TrackedAgencyBookingRequest {
  id: string;
  kind: "Sale" | "Rent" | "Lease";
  propertyId: string;
  propertyName: string;
  propertyLocation?: string;
  connectionId?: string;
  leadId?: string;
  leadName?: string;
  requirementId?: string | null;
  relatedSiteVisitId?: string | null;
  amount: string;
  agreedPrice?: string;
  provisionalBookingAmount?: string;
  bookingTokenAmount?: string;
  isTokenCompanyConfirmed?: boolean;
  netVerifiedPaid?: string;
  underVerificationAmount?: string;
  outstandingBalance?: string;
  paymentPreference?: "Full Payment" | "Installments";
  status: string;
  agreementStatus?: string;
  paymentStatus?: string;
  confirmedBookingId?: string | null;
  holdExpiresAt?: string | null;
  paymentInstructions?: string | null;
  agreementText?: string | null;
  customerSignedName?: string | null;
  customerSignedAt?: string | null;
  rejectionReason?: string | null;
  transactions?: AgencyBookingPaymentSummary["payments"];
  submittedAt: string;
  updatedAt: string;
}

export interface SaleTokenDisplayState {
  confirmedAmount: string | null;
  provisionalAmount: string | null;
  isConfirmed: boolean;
  label: string;
}

/**
 * Resolve confirmed vs provisional booking token state without fabricating or
 * computing percentage estimates when company confirmation is unavailable.
 */
export function resolveSaleTokenDisplayState(
  request?: Pick<
    TrackedAgencyBookingRequest,
    | "kind"
    | "status"
    | "bookingTokenAmount"
    | "provisionalBookingAmount"
    | "isTokenCompanyConfirmed"
  > | null,
  paymentSummary?: Pick<AgencyBookingPaymentSummary, "booking_amount"> | null
): SaleTokenDisplayState {
  const provisional =
    request?.provisionalBookingAmount ||
    (!request?.isTokenCompanyConfirmed &&
      request?.kind === "Sale" &&
      request?.bookingTokenAmount
      ? request.bookingTokenAmount
      : null);

  if (paymentSummary?.booking_amount !== undefined && paymentSummary?.booking_amount !== null) {
    const rawConfirmed = String(paymentSummary.booking_amount).trim();
    if (rawConfirmed && Number(rawConfirmed) > 0) {
      return {
        confirmedAmount: rawConfirmed,
        provisionalAmount: provisional,
        isConfirmed: true,
        label: "Company Confirmed",
      };
    }
  }

  if (request && request.kind !== "Sale") {
    return {
      confirmedAmount: request.bookingTokenAmount || null,
      provisionalAmount: null,
      isConfirmed: Boolean(request.bookingTokenAmount),
      label: request.kind === "Lease" ? "Security Deposit" : "Deposit",
    };
  }

  if (request?.isTokenCompanyConfirmed && request.bookingTokenAmount && Number(request.bookingTokenAmount) > 0) {
    return {
      confirmedAmount: request.bookingTokenAmount,
      provisionalAmount: provisional,
      isConfirmed: true,
      label: "Company Confirmed",
    };
  }

  const statusLower = String(request?.status || "").trim().toLowerCase();
  if (statusLower === "rejected" || statusLower === "cancelled" || statusLower === "expired") {
    return {
      confirmedAmount: null,
      provisionalAmount: provisional,
      isConfirmed: false,
      label: "Not Applicable",
    };
  }

  return {
    confirmedAmount: null,
    provisionalAmount: provisional,
    isConfirmed: false,
    label: "Pending Company Confirmation",
  };
}

/**
 * Extract read-only price/token summary strings from existing company booking request notification messages.
 */
export function parseCompanyBookingNotificationAmounts(message?: string | null): {
  proposedPrice?: string;
  provisionalToken?: string;
} {
  if (!message) return {};
  const priceMatch = message.match(/\bPrice:\s*([0-9]+(?:\.[0-9]+)?)/i);
  const tokenMatch = message.match(/\bToken:\s*([0-9]+(?:\.[0-9]+)?)/i);
  return {
    proposedPrice: priceMatch?.[1],
    provisionalToken: tokenMatch?.[1],
  };
}

/**
 * Format numeric amounts consistently using Indian numbering (e.g. ₹79,00,000).
 */
export function formatInrCurrency(amount?: string | number | null): string {
  if (amount === undefined || amount === null || String(amount).trim() === "") {
    return "—";
  }
  const n = Number(amount);
  if (!Number.isFinite(n)) return "—";
  return `₹${n.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
}

export interface SalePaymentProgressSummary {
  propertyPrice: number;
  confirmedToken: number | null;
  isTokenConfirmed: boolean;
  provisionalToken: number | null;
  totalPaid: number;
  additionalPaid: number;
  underVerificationAmount: number;
  rejectedAmount: number;
  remainingBalance: number;
  progressPercent: number;
  verifiedCount: number;
  pendingCount: number;
  failedOrRejectedCount: number;
  tokenStatusLabel: string;
  overallPaymentStatusLabel: string;
  hasAuthoritativeSummary: boolean;
}

/**
 * Derive confirmed property price, total credited payments, additional payments,
 * remaining balance, and payment progress strictly from backend payment-summary
 * data (preferring backend-returned `agreed_price`, `net_verified_paid`, and
 * `outstanding_balance`, never counting pending or failed/rejected payments).
 */
export function resolveSalePaymentProgressSummary(
  request?: Pick<
    TrackedAgencyBookingRequest,
    | "kind"
    | "status"
    | "amount"
    | "agreedPrice"
    | "bookingTokenAmount"
    | "provisionalBookingAmount"
    | "isTokenCompanyConfirmed"
    | "netVerifiedPaid"
    | "underVerificationAmount"
    | "outstandingBalance"
    | "paymentStatus"
    | "transactions"
  > | null,
  paymentSummary?: AgencyBookingPaymentSummary | null
): SalePaymentProgressSummary {
  const rawPrice =
    paymentSummary?.agreed_price ??
    request?.agreedPrice ??
    request?.amount ??
    0;
  const parsedPrice = Number(rawPrice);
  const propertyPrice =
    Number.isFinite(parsedPrice) && parsedPrice > 0 ? parsedPrice : 0;

  const tokenState = resolveSaleTokenDisplayState(request, paymentSummary);
  const confirmedTokenNum =
    tokenState.isConfirmed && tokenState.confirmedAmount
      ? Number(tokenState.confirmedAmount)
      : null;
  const confirmedToken =
    confirmedTokenNum !== null && Number.isFinite(confirmedTokenNum) && confirmedTokenNum > 0
      ? confirmedTokenNum
      : null;

  const provisionalNum = tokenState.provisionalAmount
    ? Number(tokenState.provisionalAmount)
    : null;
  const provisionalToken =
    provisionalNum !== null && Number.isFinite(provisionalNum) && provisionalNum > 0
      ? provisionalNum
      : null;

  const transactions =
    Array.isArray(paymentSummary?.payments)
      ? paymentSummary.payments
      : Array.isArray(request?.transactions)
        ? request.transactions
        : [];

  let verifiedCount = 0;
  let pendingCount = 0;
  let failedOrRejectedCount = 0;
  let verifiedTxSum = 0;
  let pendingTxSum = 0;
  let rejectedTxSum = 0;
  const seenTxIds = new Set<string>();

  for (const tx of transactions) {
    const txId = tx.id ? String(tx.id) : "";
    if (txId) {
      if (seenTxIds.has(txId)) continue;
      seenTxIds.add(txId);
    }
    const st = String(tx.status || "").trim().toLowerCase();
    const amt = Number(tx.amount || 0);
    const validAmt = Number.isFinite(amt) && amt > 0 ? amt : 0;
    if (st === "verified") {
      verifiedCount += 1;
      verifiedTxSum += validAmt;
    } else if (st === "pending" || st === "under verification") {
      pendingCount += 1;
      pendingTxSum += validAmt;
    } else if (st === "failed" || st === "rejected") {
      failedOrRejectedCount += 1;
      rejectedTxSum += validAmt;
    }
  }

  let totalPaid = 0;
  if (
    paymentSummary?.net_verified_paid !== undefined &&
    paymentSummary?.net_verified_paid !== null &&
    String(paymentSummary.net_verified_paid).trim() !== ""
  ) {
    const parsedPaid = Number(paymentSummary.net_verified_paid);
    totalPaid = Number.isFinite(parsedPaid) && parsedPaid > 0 ? parsedPaid : 0;
  } else if (
    request?.netVerifiedPaid !== undefined &&
    String(request.netVerifiedPaid).trim() !== ""
  ) {
    const parsedPaid = Number(request.netVerifiedPaid);
    totalPaid = Number.isFinite(parsedPaid) && parsedPaid > 0 ? parsedPaid : 0;
  } else {
    totalPaid = verifiedTxSum;
  }

  let underVerificationAmount = 0;
  if (
    paymentSummary?.under_verification_amount !== undefined &&
    paymentSummary?.under_verification_amount !== null &&
    String(paymentSummary.under_verification_amount).trim() !== ""
  ) {
    const parsedPending = Number(paymentSummary.under_verification_amount);
    underVerificationAmount =
      Number.isFinite(parsedPending) && parsedPending > 0 ? parsedPending : 0;
  } else if (
    request?.underVerificationAmount !== undefined &&
    String(request.underVerificationAmount).trim() !== ""
  ) {
    const parsedPending = Number(request.underVerificationAmount);
    underVerificationAmount =
      Number.isFinite(parsedPending) && parsedPending > 0 ? parsedPending : 0;
  } else {
    underVerificationAmount = pendingTxSum;
  }

  let remainingBalance = Math.max(0, propertyPrice - totalPaid);
  if (
    paymentSummary?.outstanding_balance !== undefined &&
    paymentSummary?.outstanding_balance !== null &&
    String(paymentSummary.outstanding_balance).trim() !== ""
  ) {
    const parsedOutstanding = Number(paymentSummary.outstanding_balance);
    if (Number.isFinite(parsedOutstanding)) {
      remainingBalance = Math.max(0, parsedOutstanding);
    }
  } else if (
    request?.outstandingBalance !== undefined &&
    String(request.outstandingBalance).trim() !== ""
  ) {
    const parsedOutstanding = Number(request.outstandingBalance);
    if (Number.isFinite(parsedOutstanding)) {
      remainingBalance = Math.max(0, parsedOutstanding);
    }
  }

  const additionalPaid =
    confirmedToken !== null && totalPaid > confirmedToken
      ? totalPaid - confirmedToken
      : confirmedToken === null && totalPaid > 0
        ? totalPaid
        : 0;

  const progressPercent =
    propertyPrice > 0
      ? Math.min(100, Math.max(0, Math.round((totalPaid / propertyPrice) * 1000) / 10))
      : 0;

  const statusLower = String(request?.status || paymentSummary?.booking_status || "")
    .trim()
    .toLowerCase();
  const isTerminal =
    statusLower === "rejected" || statusLower === "cancelled" || statusLower === "expired";

  let tokenStatusLabel = "Token Payment Pending";
  if (isTerminal) {
    tokenStatusLabel = request?.status || "Cancelled";
  } else if (!tokenState.isConfirmed || confirmedToken === null) {
    tokenStatusLabel = "Pending Company Confirmation";
  } else if (totalPaid >= confirmedToken) {
    tokenStatusLabel = "Token Paid";
  } else if (underVerificationAmount > 0) {
    tokenStatusLabel = "Under Verification";
  } else if (failedOrRejectedCount > 0 && totalPaid === 0) {
    tokenStatusLabel = "Payment Failed";
  }

  let overallPaymentStatusLabel = "Token Payment Pending";
  if (isTerminal) {
    overallPaymentStatusLabel = "N/A";
  } else if (propertyPrice > 0 && remainingBalance <= 0 && totalPaid > 0) {
    overallPaymentStatusLabel = "Fully Paid";
  } else if (confirmedToken !== null && totalPaid > confirmedToken) {
    overallPaymentStatusLabel = "Partial Payment";
  } else if (confirmedToken !== null && totalPaid >= confirmedToken) {
    overallPaymentStatusLabel = "Token Paid";
  } else if (totalPaid > 0) {
    overallPaymentStatusLabel = "Partial Payment";
  } else if (underVerificationAmount > 0) {
    overallPaymentStatusLabel = "Payment in Progress";
  } else if (failedOrRejectedCount > 0) {
    overallPaymentStatusLabel = "Payment Failed";
  } else if (statusLower === "requested" || statusLower === "submitted") {
    overallPaymentStatusLabel = "Pending Approval";
  }

  return {
    propertyPrice,
    confirmedToken,
    isTokenConfirmed: tokenState.isConfirmed,
    provisionalToken,
    totalPaid,
    additionalPaid,
    underVerificationAmount,
    rejectedAmount: rejectedTxSum,
    remainingBalance,
    progressPercent,
    verifiedCount,
    pendingCount,
    failedOrRejectedCount,
    tokenStatusLabel,
    overallPaymentStatusLabel,
    hasAuthoritativeSummary: Boolean(paymentSummary || request?.netVerifiedPaid !== undefined),
  };
}

export interface InstallmentScheduleDisplayRow {
  id: string;
  sequence: number;
  name: string;
  amount: number;
  dueDate: string;
  netCollected: number;
  outstandingBalance: number;
  pendingAmount: number;
  payableAmount: number;
  rawStatus: string;
  displayStatus: string;
}

export interface InstallmentPlanMetricsSummary {
  hasPlan: boolean;
  planStatus: string | null;
  totalScheduled: number;
  completedCount: number;
  pendingCount: number;
  overdueCount: number;
  inFlightCount: number;
  totalScheduledAmount: number;
  totalCollectedOnPlan: number;
  totalOutstandingOnPlan: number;
  nextInstallment: InstallmentScheduleDisplayRow | null;
  rows: InstallmentScheduleDisplayRow[];
}

export function mapTransactionStatusDisplayLabel(status?: string | null): string {
  const lower = String(status || "").trim().toLowerCase();
  if (lower === "verified") return "Verified · Credited";
  if (lower === "under verification") return "Payment Under Verification";
  if (lower === "pending") return "Payment Submitted";
  if (lower === "rejected") return "Payment Rejected";
  if (lower === "failed") return "Payment Failed";
  return String(status || "Pending");
}

function mapInstallmentDisplayStatus(
  inst: PaymentPlanInstallment & { pending_amount?: number | string; payment_state?: string }
): string {
  const raw = String(inst.status || "").trim().toLowerCase();
  const state = String(inst.payment_state || "").trim().toLowerCase();
  const pendingAmt = Number(inst.pending_amount ?? 0);
  if (raw === "paid") return "Installment Paid";
  if (raw === "cancelled") return "Cancelled";
  if (state === "pending verification" || (pendingAmt > 0 && raw !== "partially paid")) {
    return "Payment Under Verification";
  }
  if (raw === "overdue") return "Overdue";
  if (raw === "partially paid") return "Partially Paid";
  return "Installment Pending";
}

/**
 * Summarize real backend `PaymentPlan` / `CollectionSummary` installments strictly
 * without generating synthetic rows or due dates.
 */
export function summarizeInstallmentPlanMetrics(
  plan?: PaymentPlan | null,
  collections?: CollectionSummary | null
): InstallmentPlanMetricsSummary {
  const rawList: Array<
    PaymentPlanInstallment & {
      pending_amount?: number | string;
      payable_amount?: number | string;
      payment_state?: string;
    }
  > =
    Array.isArray(plan?.installments) && plan.installments.length > 0
      ? plan.installments
      : Array.isArray(collections?.installments)
        ? collections.installments
        : [];

  if (!plan && rawList.length === 0) {
    return {
      hasPlan: false,
      planStatus: null,
      totalScheduled: 0,
      completedCount: 0,
      pendingCount: 0,
      overdueCount: 0,
      inFlightCount: 0,
      totalScheduledAmount: 0,
      totalCollectedOnPlan: 0,
      totalOutstandingOnPlan: 0,
      nextInstallment: null,
      rows: [],
    };
  }

  const rows: InstallmentScheduleDisplayRow[] = [...rawList]
    .sort((a, b) => a.sequence - b.sequence)
    .map((inst) => {
      const amount = Number(inst.amount || 0);
      const netCollected = Number(inst.net_collected ?? inst.total_verified ?? 0);
      const outstandingBalance =
        inst.outstanding_balance !== undefined
          ? Number(inst.outstanding_balance || 0)
          : Math.max(0, amount - netCollected);
      const pendingAmount = Number(inst.pending_amount ?? 0);
      const payableAmount =
        inst.payable_amount !== undefined
          ? Number(inst.payable_amount || 0)
          : Math.max(0, outstandingBalance - pendingAmount);

      return {
        id: inst.id,
        sequence: inst.sequence,
        name: inst.name,
        amount: Number.isFinite(amount) ? amount : 0,
        dueDate: inst.due_date,
        netCollected: Number.isFinite(netCollected) ? netCollected : 0,
        outstandingBalance: Number.isFinite(outstandingBalance) ? outstandingBalance : 0,
        pendingAmount: Number.isFinite(pendingAmount) ? pendingAmount : 0,
        payableAmount: Number.isFinite(payableAmount) ? payableAmount : 0,
        rawStatus: inst.status,
        displayStatus: mapInstallmentDisplayStatus(inst),
      };
    });

  let completedCount = 0;
  let pendingCount = 0;
  let overdueCount = 0;
  let inFlightCount = 0;
  let totalScheduledAmount = 0;
  let totalCollectedOnPlan = 0;
  let totalOutstandingOnPlan = 0;

  for (const row of rows) {
    totalScheduledAmount += row.amount;
    totalCollectedOnPlan += row.netCollected;
    totalOutstandingOnPlan += row.outstandingBalance;
    const rawLower = row.rawStatus.trim().toLowerCase();
    if (rawLower === "paid") {
      completedCount += 1;
    } else if (rawLower !== "cancelled") {
      pendingCount += 1;
      if (rawLower === "overdue") overdueCount += 1;
      if (row.pendingAmount > 0) inFlightCount += 1;
    }
  }

  const nextInstallment =
    rows
      .filter((r) => {
        const st = r.rawStatus.trim().toLowerCase();
        return st !== "paid" && st !== "cancelled";
      })
      .sort((a, b) => a.dueDate.localeCompare(b.dueDate) || a.sequence - b.sequence)[0] || null;

  return {
    hasPlan: Boolean(plan || rows.length > 0),
    planStatus: plan?.status || (rows.length > 0 ? "Active" : null),
    totalScheduled: rows.length,
    completedCount,
    pendingCount,
    overdueCount,
    inFlightCount,
    totalScheduledAmount,
    totalCollectedOnPlan,
    totalOutstandingOnPlan,
    nextInstallment,
    rows,
  };
}

export interface SharedCompanyBookingDecision {
  status: string;
  bookingId?: string | null;
  agreedPrice?: string | null;
  bookingAmount?: string | null;
  holdExpiresAt?: string | null;
  paymentInstructions?: string | null;
  agreementText?: string | null;
  agreementStatus?: string | null;
  rejectionReason?: string | null;
}

interface AgencyActivityStore {
  visits: TrackedAgencySiteVisit[];
  offers: TrackedAgencyOffer[];
  bookings: TrackedAgencyBookingRequest[];
}

const EMPTY_STORE: AgencyActivityStore = {
  visits: [],
  offers: [],
  bookings: [],
};

function getActivityStorageKey(agencyId?: string | null): string | null {
  if (!agencyId) return null;
  return `scuilone_agency_activity_${agencyId}`;
}

export function readAgencyActivityStore(agencyId?: string | null): AgencyActivityStore {
  const key = getActivityStorageKey(agencyId);
  if (!key) return EMPTY_STORE;
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return EMPTY_STORE;
    const parsed = JSON.parse(raw) as Partial<AgencyActivityStore>;
    return {
      visits: Array.isArray(parsed.visits) ? parsed.visits : [],
      offers: Array.isArray(parsed.offers) ? parsed.offers : [],
      bookings: Array.isArray(parsed.bookings) ? parsed.bookings : [],
    };
  } catch {
    return EMPTY_STORE;
  }
}

export function writeAgencyActivityStore(
  agencyId: string | null | undefined,
  store: AgencyActivityStore
): void {
  const key = getActivityStorageKey(agencyId);
  if (!key) return;
  try {
    localStorage.setItem(
      key,
      JSON.stringify({
        visits: store.visits.slice(0, 100),
        offers: store.offers.slice(0, 100),
        bookings: store.bookings.slice(0, 100),
      })
    );
  } catch {
    // Ignore storage quota issues cleanly.
  }
}

export function upsertTrackedVisit(
  agencyId: string | null | undefined,
  visit: TrackedAgencySiteVisit
): TrackedAgencySiteVisit[] {
  const store = readAgencyActivityStore(agencyId);
  const idx = store.visits.findIndex((item) => item.id === visit.id);
  const next =
    idx >= 0
      ? store.visits.map((item, i) => (i === idx ? { ...item, ...visit } : item))
      : [visit, ...store.visits];
  writeAgencyActivityStore(agencyId, { ...store, visits: next });
  return next;
}

export function upsertTrackedOffer(
  agencyId: string | null | undefined,
  offer: TrackedAgencyOffer
): TrackedAgencyOffer[] {
  const store = readAgencyActivityStore(agencyId);
  const idx = store.offers.findIndex((item) => item.id === offer.id);
  const next =
    idx >= 0
      ? store.offers.map((item, i) => (i === idx ? { ...item, ...offer } : item))
      : [offer, ...store.offers];
  writeAgencyActivityStore(agencyId, { ...store, offers: next });
  return next;
}

export function upsertTrackedBookingRequest(
  agencyId: string | null | undefined,
  booking: TrackedAgencyBookingRequest
): TrackedAgencyBookingRequest[] {
  const store = readAgencyActivityStore(agencyId);
  const idx = store.bookings.findIndex((item) => item.id === booking.id);
  const next =
    idx >= 0
      ? store.bookings.map((item, i) => (i === idx ? { ...item, ...booking } : item))
      : [booking, ...store.bookings];
  writeAgencyActivityStore(agencyId, { ...store, bookings: next });
  return next;
}

export function getPrimaryPropertyImage(prop?: AgencySharedProperty | null): string | null {
  if (!prop?.images || !Array.isArray(prop.images) || prop.images.length === 0) return null;
  const primary = prop.images.find((img) => img.is_primary && img.image_url);
  return primary?.image_url || prop.images[0]?.image_url || null;
}

export function formatDedupedLocation(...parts: Array<string | null | undefined>): string {
  const seen = new Set<string>();
  const cleanParts: string[] = [];
  for (const part of parts) {
    if (!part) continue;
    const segments = String(part)
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    for (const seg of segments) {
      const key = seg.toLowerCase();
      if (!seen.has(key)) {
        seen.add(key);
        cleanParts.push(seg);
      }
    }
  }
  return cleanParts.join(", ");
}

export function formatPropertyLocation(prop?: AgencySharedProperty | null): string {
  if (!prop) return "";
  return formatDedupedLocation(prop.address, prop.city, prop.state);
}

export function isOwnListingMatch(match: { connection_id?: string | null; source_type?: string }): boolean {
  return !match.connection_id && match.source_type === "own_agency";
}

export function toTrackedOwnVisit(record: AgencyOwnSiteVisit): TrackedAgencySiteVisit {
  return {
    id: record.id,
    propertyId: record.property_id,
    connectionId: "",
    propertyName: record.property_name,
    propertyLocation: record.property_location,
    companyName: record.company_name,
    leadId: record.agency_lead_id || undefined,
    leadName: record.lead_name || undefined,
    scheduledStart: record.scheduled_start,
    scheduledEnd: record.scheduled_end,
    status: record.status,
    companyApprovalStatus: record.company_approval_status,
    agencyFeedback: record.agency_feedback || undefined,
    interestLevel: record.interest_level || undefined,
    completedAt: isVisitCompletedStatus(record.status) ? record.updated_at : null,
    updatedAt: record.updated_at || record.scheduled_start,
    ownListing: true,
    assignedToName: record.assigned_to_name,
    cancellationReason: record.cancellation_reason,
  };
}

/** Own-listing visits come from the server (newest first); browser-tracked partner visits follow unchanged. */
export function mergeOwnSiteVisits(
  tracked: TrackedAgencySiteVisit[],
  own: AgencyOwnSiteVisit[]
): TrackedAgencySiteVisit[] {
  const ownIds = new Set(own.map((record) => record.id));
  return [...own.map(toTrackedOwnVisit), ...tracked.filter((visit) => !ownIds.has(visit.id))];
}

export function isOpenVisitStatus(status?: string | null): boolean {
  return ["requested", "scheduled", "rescheduled"].includes(String(status || "").trim().toLowerCase());
}

export function isVisitCompletedStatus(status?: string | null): boolean {
  return String(status || "").trim().toLowerCase() === "completed";
}

export function formatApprovalStatusLabel(approvalStatus?: string | null): string {
  const raw = String(approvalStatus || "").trim();
  const lower = raw.toLowerCase();
  if (!raw || lower === "pending" || lower === "pending approval") return "Pending Approval";
  if (lower === "approved") return "Approved";
  if (lower === "rejected") return "Rejected";
  if (lower === "rescheduled") return "Rescheduled";
  return raw;
}

export function getBadgeToneClass(status?: string | null): string {
  const lower = String(status || "").trim().toLowerCase();
  if (
    lower === "completed" ||
    lower === "approved" ||
    lower === "accepted" ||
    lower === "confirmed" ||
    lower === "signed" ||
    lower === "verified" ||
    lower.startsWith("verified") ||
    lower === "fully paid" ||
    lower.includes("fully paid") ||
    lower === "paid" ||
    lower === "token paid" ||
    lower === "installment paid" ||
    lower === "partial payment" ||
    lower === "partially paid"
  ) {
    return "active";
  }
  if (
    lower === "rejected" ||
    lower === "cancelled" ||
    lower === "expired" ||
    lower === "failed" ||
    lower === "overdue" ||
    lower.includes("fail") ||
    lower.includes("reject")
  ) {
    return "rejected";
  }
  return "pending";
}

export function formatWorkflowApiError(err: unknown, fallback: string): string {
  if (!err || typeof err !== "object") return fallback;
  const anyErr = err as {
    response?: { status?: number; data?: { detail?: unknown; message?: string } };
    message?: string;
  };
  const status = anyErr.response?.status;
  const detail = anyErr.response?.data?.detail;
  const serverMsg =
    typeof detail === "string" && detail.trim()
      ? detail.trim()
      : Array.isArray(detail) && detail[0]?.msg
        ? String(detail[0].msg)
        : typeof anyErr.response?.data?.message === "string"
          ? anyErr.response.data.message.trim()
          : "";

  // The backend answers 500 "Permission not found" when a route's permission row was never seeded
  // into the database: a server setup problem, not something the user can retry their way out of.
  if (/^permission not found$/i.test(serverMsg)) {
    return "This action is not set up on the server yet (its permission is missing). Ask your administrator to run the permission setup, then try again.";
  }
  if (status === 401) {
    return serverMsg || "Your session has expired. Please sign in again.";
  }
  if (status === 403) {
    return serverMsg || "You do not have permission to perform this action.";
  }
  if (status === 404) {
    return serverMsg || "Requested record was not found or is no longer accessible.";
  }
  if (status === 409) {
    return serverMsg || "Action blocked due to a status conflict or duplicate request.";
  }
  if (status && status >= 500) {
    return serverMsg || "Server error encountered while processing request. Please try again.";
  }
  if (serverMsg) return serverMsg;
  if (typeof anyErr.message === "string" && anyErr.message.trim()) return anyErr.message;
  return fallback;
}

export interface EnrichedAgencyNotification {
  notification: AgencyNotificationItem;
  headline: string;
  property: AgencySharedProperty | null;
  propertyName: string | null;
  companyName: string | null;
  occurrences: number;
}

export function enrichAndDeduplicateNotifications(
  items: AgencyNotificationItem[],
  propertiesById: Map<string, AgencySharedProperty>,
  connectionsById: Map<string, CompanyAgencyConnection>
): EnrichedAgencyNotification[] {
  const dedupeMap = new Map<string, EnrichedAgencyNotification>();

  const sorted = [...items].sort((a, b) => {
    const ta = a.created_at ? new Date(a.created_at).getTime() : 0;
    const tb = b.created_at ? new Date(b.created_at).getTime() : 0;
    return tb - ta;
  });

  for (const notif of sorted) {
    const prop = notif.property_id ? propertiesById.get(notif.property_id) || null : null;
    const conn = notif.connection_id ? connectionsById.get(notif.connection_id) || null : null;
    const propertyName = prop?.name || (notif.payload?.property_name ? String(notif.payload.property_name) : null);
    const companyName = prop?.company_name || conn?.company_name || null;

    const dedupeKey = [
      notif.event_type || "",
      notif.property_id || "",
      notif.connection_id || "",
      notif.message || "",
    ].join("|");

    const existing = dedupeMap.get(dedupeKey);
    if (existing) {
      existing.occurrences += 1;
      continue;
    }

    const evt = String(notif.event_type || "").toLowerCase();
    let headline = notif.title;
    if (propertyName) {
      if (evt === "site_visit_approve") {
        headline = `Site visit approved for ${propertyName}`;
      } else if (evt === "site_visit_reject") {
        headline = `Site visit rejected for ${propertyName}`;
      } else if (evt === "site_visit_reschedule") {
        headline = `Site visit rescheduled for ${propertyName}`;
      } else if (evt.includes("visit") && evt.includes("complet")) {
        headline = `Site visit completed for ${propertyName}`;
      } else if (evt === "offer_accept") {
        headline = `Property offer accepted for ${propertyName}`;
      } else if (evt === "offer_reject") {
        headline = `Property offer rejected for ${propertyName}`;
      } else if (evt === "offer_counteroffer") {
        headline = `Counteroffer received for ${propertyName}`;
      } else if (evt.includes("booking") && evt.includes("reject")) {
        headline = `Booking request declined for ${propertyName}`;
      } else if (evt.includes("booking")) {
        headline = `Booking update for ${propertyName}`;
      } else if (!headline.toLowerCase().includes(propertyName.toLowerCase())) {
        headline = `${headline} — ${propertyName}`;
      }
    }

    dedupeMap.set(dedupeKey, {
      notification: notif,
      headline,
      property: prop,
      propertyName,
      companyName,
      occurrences: 1,
    });
  }

  return Array.from(dedupeMap.values());
}

function parseIsoTimestampMs(value?: string | null): number | null {
  if (!value) return null;
  const ms = new Date(value).getTime();
  return Number.isFinite(ms) ? ms : null;
}

function numbersMatch(a?: string | number | null, b?: string | number | null): boolean {
  const na = Number(a);
  const nb = Number(b);
  return Number.isFinite(na) && Number.isFinite(nb) && Math.abs(na - nb) < 0.01;
}

function deriveBookingAndPaymentStatusFromSummary(
  summary: AgencyBookingPaymentSummary,
  currentAgreementStatus?: string,
  currentPaymentStatus?: string
): { status: string; agreementStatus?: string; paymentStatus: string } {
  const bStatus = String(summary.booking_status || "").trim().toLowerCase();
  const netVerified = Number(summary.net_verified_paid || 0);
  const underVerification = Number(summary.under_verification_amount || 0);
  const bookingAmount = Number(summary.booking_amount || 0);
  const outstanding = Number(summary.outstanding_balance || 0);
  const hasRejectedPayment =
    Array.isArray(summary.payments) &&
    summary.payments.some((p) => String(p.status || "").toLowerCase() === "rejected");
  const hasFailedPayment =
    Array.isArray(summary.payments) &&
    summary.payments.some((p) => String(p.status || "").toLowerCase() === "failed");

  const isFullPaid = netVerified > 0 && outstanding <= 0;

  const status =
    bStatus === "completed" || (bStatus === "confirmed" && isFullPaid)
      ? "Completed"
      : bStatus === "confirmed"
        ? "Confirmed"
        : bStatus === "cancelled" || bStatus === "expired"
          ? "Rejected"
          : "Approved";

  const agreementStatus =
    status === "Confirmed" || status === "Completed" ? "Signed" : currentAgreementStatus;

  let paymentStatus = currentPaymentStatus || "Pending Agreement";
  if (isFullPaid) {
    paymentStatus = "Fully Paid";
  } else if (netVerified > 0 && bookingAmount > 0 && netVerified > bookingAmount) {
    paymentStatus = "Partial Payment";
  } else if (netVerified > 0 && bookingAmount > 0 && netVerified >= bookingAmount) {
    paymentStatus = "Token Paid";
  } else if (netVerified > 0) {
    paymentStatus = "Partial Payment";
  } else if (underVerification > 0) {
    paymentStatus = "Under Verification";
  } else if (hasFailedPayment && netVerified <= 0) {
    paymentStatus = "Payment Failed";
  } else if (hasRejectedPayment && netVerified <= 0) {
    paymentStatus = "Rejected";
  } else if (agreementStatus === "Signed" && paymentStatus === "Pending Agreement") {
    paymentStatus = "Token Payment Pending";
  }

  return { status, agreementStatus, paymentStatus };
}

/**
 * Read all company booking decisions from localStorage.
 * Used for cross-portal synchronization when both portals run on the same origin.
 */
export function readAllCompanyBookingDecisions(): Record<string, SharedCompanyBookingDecision> {
  const result: Record<string, SharedCompanyBookingDecision> = {};
  if (typeof window === "undefined" || !window.localStorage) return result;
  try {
    const sharedRaw = localStorage.getItem("scuilone_shared_booking_decisions");
    if (sharedRaw) {
      const parsed = JSON.parse(sharedRaw);
      if (parsed && typeof parsed === "object") {
        Object.assign(result, parsed);
      }
    }
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      if (key && (key.startsWith("scuilone_company_booking_decisions_") || key.includes("booking_decisions"))) {
        const raw = localStorage.getItem(key);
        if (raw) {
          const parsed = JSON.parse(raw);
          if (parsed && typeof parsed === "object") {
            Object.assign(result, parsed);
          }
        }
      }
    }
  } catch {
    // Ignore storage errors cleanly
  }
  return result;
}

/**
 * Reconcile locally tracked agency booking requests against live backend notifications
 * (`property_held`, `property_booked`, `booking_request_rejected`, `payment_verified`,
 * `payment_rejected`), agency-authorized `Booking` summaries from
 * `GET /api/v1/agency/bookings/{booking_id}/payment-summary`, and shared company decisions.
 */
export function reconcileTrackedBookingsWithBackend(
  requests: TrackedAgencyBookingRequest[],
  notifications: AgencyNotificationItem[],
  bookingSummariesById: Map<string, AgencyBookingPaymentSummary>
): { bookings: TrackedAgencyBookingRequest[]; changed: boolean } {
  if (requests.length === 0) {
    return { bookings: requests, changed: false };
  }

  const next = requests.map((item) => ({ ...item }));
  let changed = false;
  const usedBookingIds = new Set<string>();

  // Pass 0: Sync with company booking decisions stored in localStorage
  const companyDecisions = readAllCompanyBookingDecisions();
  for (const req of next) {
    const decision = companyDecisions[req.id];
    if (decision && decision.status) {
      const rawLower = String(decision.status).trim().toLowerCase();
      const targetStatus =
        rawLower === "approved"
          ? "Approved"
          : rawLower === "rejected"
            ? "Rejected"
            : rawLower === "confirmed"
              ? "Confirmed"
              : decision.status;

      if (req.status !== targetStatus) {
        req.status = targetStatus;
        req.updatedAt = new Date().toISOString();
        changed = true;
      }
      if (decision.bookingId && !req.confirmedBookingId) {
        req.confirmedBookingId = decision.bookingId;
        changed = true;
      }
      if (decision.agreedPrice && req.agreedPrice !== decision.agreedPrice) {
        req.agreedPrice = decision.agreedPrice;
        req.amount = decision.agreedPrice;
        changed = true;
      }
      if (decision.bookingAmount && (req.bookingTokenAmount !== decision.bookingAmount || !req.isTokenCompanyConfirmed)) {
        if (!req.provisionalBookingAmount && req.bookingTokenAmount && !req.isTokenCompanyConfirmed) {
          req.provisionalBookingAmount = req.bookingTokenAmount;
        }
        req.bookingTokenAmount = decision.bookingAmount;
        req.isTokenCompanyConfirmed = true;
        changed = true;
      }
      if (decision.holdExpiresAt && req.holdExpiresAt !== decision.holdExpiresAt) {
        req.holdExpiresAt = decision.holdExpiresAt;
        changed = true;
      }
      if (decision.paymentInstructions && req.paymentInstructions !== decision.paymentInstructions) {
        req.paymentInstructions = decision.paymentInstructions;
        changed = true;
      }
      if (decision.agreementText && req.agreementText !== decision.agreementText) {
        req.agreementText = decision.agreementText;
        changed = true;
      }
      if (decision.rejectionReason && req.rejectionReason !== decision.rejectionReason) {
        req.rejectionReason = decision.rejectionReason;
        changed = true;
      }
      if (
        decision.agreementStatus &&
        req.agreementStatus !== "Signed" &&
        req.agreementStatus !== decision.agreementStatus
      ) {
        req.agreementStatus = decision.agreementStatus;
        changed = true;
      }
    }
  }

  // Pass 1: Refresh any request already bound to a verified company Booking ID.
  for (const req of next) {
    if (!req.confirmedBookingId) continue;
    usedBookingIds.add(req.confirmedBookingId);
    const summary = bookingSummariesById.get(req.confirmedBookingId);
    if (!summary || req.kind !== "Sale") continue;

    const derived = deriveBookingAndPaymentStatusFromSummary(
      summary,
      req.agreementStatus,
      req.paymentStatus
    );
    const txChanged =
      JSON.stringify(req.transactions || []) !== JSON.stringify(summary.payments || []);
    if (
      req.status !== derived.status ||
      req.paymentStatus !== derived.paymentStatus ||
      req.agreementStatus !== derived.agreementStatus ||
      req.agreedPrice !== summary.agreed_price ||
      req.bookingTokenAmount !== summary.booking_amount ||
      req.netVerifiedPaid !== summary.net_verified_paid ||
      req.underVerificationAmount !== summary.under_verification_amount ||
      req.outstandingBalance !== summary.outstanding_balance ||
      !req.isTokenCompanyConfirmed ||
      txChanged
    ) {
      if (!req.provisionalBookingAmount && req.bookingTokenAmount && !req.isTokenCompanyConfirmed) {
        req.provisionalBookingAmount = req.bookingTokenAmount;
      }
      req.status = derived.status;
      req.paymentStatus = derived.paymentStatus;
      req.agreementStatus = derived.agreementStatus;
      req.agreedPrice = summary.agreed_price;
      req.bookingTokenAmount = summary.booking_amount;
      req.netVerifiedPaid = summary.net_verified_paid;
      req.underVerificationAmount = summary.under_verification_amount;
      req.outstandingBalance = summary.outstanding_balance;
      req.isTokenCompanyConfirmed = true;
      req.transactions = Array.isArray(summary.payments) ? summary.payments : [];
      req.updatedAt = new Date().toISOString();
      changed = true;
    }
  }

  // Sort notifications oldest-first so rejections/approvals apply deterministically in order.
  const chronologicalNotifs = [...notifications].sort((a, b) => {
    const ta = parseIsoTimestampMs(a.created_at) ?? 0;
    const tb = parseIsoTimestampMs(b.created_at) ?? 0;
    return ta - tb;
  });

  // Pass 2: Match chronological rejection and agency-owned approval/booking notifications.
  for (const notif of chronologicalNotifs) {
    const evt = String(notif.event_type || "").trim().toLowerCase();
    const propId = notif.property_id || "";
    if (!propId) continue;

    if (evt === "booking_request_rejected") {
      const candidates = next
        .filter((r) => {
          if (r.kind !== "Sale" || r.confirmedBookingId) return false;
          if (r.propertyId !== propId) return false;
          if (String(r.status || "").toLowerCase() !== "requested") return false;
          return true;
        })
        .sort((a, b) => (parseIsoTimestampMs(b.submittedAt) ?? 0) - (parseIsoTimestampMs(a.submittedAt) ?? 0));

      const target = candidates[0];
      if (target) {
        target.status = "Rejected";
        target.agreementStatus = "Cancelled";
        target.paymentStatus = "N/A";
        target.updatedAt = notif.created_at || new Date().toISOString();
        changed = true;
      }
      continue;
    }

    if (evt === "property_held" || evt === "property_booked") {
      const rawBookingId = notif.payload?.booking_id;
      const bookingId = typeof rawBookingId === "string" ? rawBookingId : "";
      if (!bookingId || usedBookingIds.has(bookingId)) continue;

      const summary = bookingSummariesById.get(bookingId);

      const candidates = next.filter((r) => {
        if (r.kind !== "Sale" || r.confirmedBookingId) return false;
        if (r.propertyId !== propId) return false;
        const currentStatus = String(r.status || "").toLowerCase();
        return currentStatus === "requested" || currentStatus === "submitted";
      });

      if (candidates.length === 0) continue;

      const scored = candidates
        .map((r) => {
          let score = 0;
          if (summary) {
            if (numbersMatch(r.bookingTokenAmount, summary.booking_amount)) score += 2;
            if (numbersMatch(r.amount, summary.agreed_price)) score += 1;
          }
          const subTs = parseIsoTimestampMs(r.submittedAt) ?? 0;
          return { r, score, subTs };
        })
        .sort((a, b) => b.score - a.score || b.subTs - a.subTs);

      const winner = scored[0]?.r;
      if (!winner) continue;

      usedBookingIds.add(bookingId);
      winner.confirmedBookingId = bookingId;

      if (summary) {
        if (!winner.provisionalBookingAmount && winner.bookingTokenAmount && !winner.isTokenCompanyConfirmed) {
          winner.provisionalBookingAmount = winner.bookingTokenAmount;
        }
        const derived = deriveBookingAndPaymentStatusFromSummary(
          summary,
          winner.agreementStatus,
          winner.paymentStatus
        );
        winner.status = derived.status;
        winner.paymentStatus = derived.paymentStatus;
        winner.agreementStatus = derived.agreementStatus;
        winner.agreedPrice = summary.agreed_price;
        winner.bookingTokenAmount = summary.booking_amount;
        winner.netVerifiedPaid = summary.net_verified_paid;
        winner.underVerificationAmount = summary.under_verification_amount;
        winner.outstandingBalance = summary.outstanding_balance;
        winner.isTokenCompanyConfirmed = true;
        winner.transactions = Array.isArray(summary.payments) ? summary.payments : [];
      } else {
        winner.status = "Approved";
        if (!winner.agreementStatus || winner.agreementStatus.toLowerCase().includes("pending")) {
          winner.agreementStatus = winner.agreementStatus === "Prepared" ? "Prepared" : "Pending Preparation";
        }
      }

      winner.updatedAt = notif.created_at || new Date().toISOString();
      changed = true;
      continue;
    }

    if (evt === "payment_verified" || evt === "payment_rejected") {
      const target = next
        .filter((r) => {
          if (r.kind !== "Sale" || r.propertyId !== propId) return false;
          if (String(r.status || "").toLowerCase() === "rejected") return false;
          // If bound to a verified summary, Pass 1 already set exact payment status.
          if (r.confirmedBookingId && bookingSummariesById.has(r.confirmedBookingId)) {
            return false;
          }
          return true;
        })
        .sort((a, b) => (parseIsoTimestampMs(b.updatedAt) ?? 0) - (parseIsoTimestampMs(a.updatedAt) ?? 0))[0];

      if (target) {
        const nextPayStatus = evt === "payment_verified" ? "Verified Paid" : "Rejected";
        if (target.paymentStatus !== nextPayStatus) {
          target.paymentStatus = nextPayStatus;
          target.updatedAt = notif.created_at || target.updatedAt;
          changed = true;
        }
      }
    }
  }

  return { bookings: next, changed };
}

/**
 * Display status label restricted strictly to states backed by existing backend models/endpoints.
 */
export function resolveAgencyBookingDisplayStatus(
  status?: string | null,
  paymentStatus?: string | null
): string {
  const lower = String(status || "").trim().toLowerCase();
  const payLower = String(paymentStatus || "").trim().toLowerCase();

  if (!lower || lower === "requested" || lower === "submitted") {
    return "Pending Approval";
  }
  if (lower === "rejected") return "Rejected";
  if (lower === "cancelled") return "Cancelled";
  if (lower === "expired") return "Expired";
  if (lower === "completed" || (lower === "confirmed" && (payLower === "fully paid" || payLower === "verified paid"))) {
    return "Completed · Fully Paid";
  }
  if (lower === "confirmed") return "Booking Confirmed";
  if (lower === "approved") {
    if (payLower === "under verification" || payLower === "payment verification") {
      return "Approved · Under Verification";
    }
    if (payLower === "payment failed" || payLower === "failed") {
      return "Approved · Payment Failed";
    }
    if (payLower === "token paid" || payLower === "payment completed" || payLower === "fully paid" || payLower === "verified paid") {
      return "Approved · Token Verified";
    }
    if (payLower === "partial payment" || payLower === "partially paid" || payLower === "payment in progress") {
      return "Approved · Partial Payment";
    }
    if (payLower === "token payment pending" || payLower === "payment pending") {
      return "Token Payment Pending";
    }
    return "Approved";
  }
  return String(status || "Requested");
}

/** Map backend AgencySaleBookingRequest.agreement_status to clear UI label. */
export function resolveSaleAgreementDisplayStatus(agreementStatus?: string | null): string {
  const lower = String(agreementStatus || "").trim().toLowerCase();
  if (!lower || lower === "not prepared" || lower === "pending preparation" || lower === "pending signature") {
    return "Agreement Pending";
  }
  if (lower === "prepared") return "Agreement Generated";
  if (lower === "signed") return "Signed";
  if (lower === "cancelled" || lower === "rejected") return "Agreement Rejected";
  return String(agreementStatus || "Agreement Pending");
}

/** Map backend AgencyAgreementVersion (status + company_signed + agency_signed) to clear UI label. */
export function resolveConnectionAgreementDisplayStatus(
  version?: Pick<AgencyAgreementVersion, "status" | "company_signed" | "agency_signed"> | null
): string {
  if (!version) return "Agreement Pending";
  const st = String(version.status || "").trim().toLowerCase();
  if (st === "rejected") return "Agreement Rejected";
  if (st === "superseded") return "Superseded";
  if (st === "accepted" || (version.company_signed && version.agency_signed)) {
    return "Agreement Completed";
  }
  if (version.company_signed && !version.agency_signed) {
    return "Awaiting Agency Signature";
  }
  if (!version.company_signed && version.agency_signed) {
    return "Awaiting Tenant Signature";
  }
  if (st === "proposed" || st === "counterproposed") return "Agreement Generated";
  return version.status || "Agreement Pending";
}

/** Validate token payment evidence submission before calling POST /payment-evidence. */
export function validateTokenPaymentSubmission(params: {
  request?: TrackedAgencyBookingRequest | null;
  amount: string;
  reference: string;
  existingTransactions?: AgencyBookingPaymentSummary["payments"];
}): { ok: true; numericAmount: number; trimmedReference: string } | { ok: false; error: string } {
  const { request, amount, reference, existingTransactions } = params;
  if (request) {
    const reqStatus = String(request.status || "").trim().toLowerCase();
    if (reqStatus === "requested" || reqStatus === "submitted") {
      return {
        ok: false,
        error: "Company must approve the booking request and reserve the property before submitting payment proof.",
      };
    }
    if (reqStatus === "rejected" || reqStatus === "cancelled" || reqStatus === "expired") {
      return {
        ok: false,
        error: `Cannot submit payment proof for a ${request.status} booking request.`,
      };
    }
  }

  const numericAmount = Number(amount);
  if (!Number.isFinite(numericAmount) || numericAmount <= 0) {
    return { ok: false, error: "Enter a valid positive payment amount." };
  }

  const trimmedReference = reference.trim();
  if (trimmedReference.length < 3) {
    return { ok: false, error: "Enter a valid transaction reference / UTR (min 3 characters)." };
  }

  const txs = existingTransactions || request?.transactions || [];
  const dupTx = txs.find(
    (tx) =>
      String(tx.transaction_reference || "").trim().toLowerCase() === trimmedReference.toLowerCase() &&
      String(tx.status || "").toLowerCase() !== "rejected" &&
      String(tx.status || "").toLowerCase() !== "failed"
  );
  if (dupTx) {
    return {
      ok: false,
      error: `Transaction reference "${trimmedReference}" is already recorded (${dupTx.status}).`,
    };
  }

  return { ok: true, numericAmount, trimmedReference };
}

/**
 * Sort site visits strictly First-Come-First-Served by actual backend `created_at`
 * timestamp (earliest request first, tie-broken deterministically by `scheduled_start` then `id`).
 */
export function sortVisitsFirstComeFirstServed<
  T extends Pick<SiteVisit, "id" | "created_at" | "scheduled_start">
>(visits: T[]): T[] {
  return [...visits].sort((a, b) => {
    const ca = parseIsoTimestampMs(a.created_at) ?? Number.MAX_SAFE_INTEGER;
    const cb = parseIsoTimestampMs(b.created_at) ?? Number.MAX_SAFE_INTEGER;
    if (ca !== cb) return ca - cb;
    const sa = parseIsoTimestampMs(a.scheduled_start) ?? Number.MAX_SAFE_INTEGER;
    const sb = parseIsoTimestampMs(b.scheduled_start) ?? Number.MAX_SAFE_INTEGER;
    if (sa !== sb) return sa - sb;
    return String(a.id).localeCompare(String(b.id));
  });
}

export interface SiteVisitConflictAssessment {
  fcfsRank: number;
  hasEarlierRequestForSameSlot: boolean;
  conflictingVisitIds: string[];
  earlierRequestIds: string[];
  propertyUnavailable: boolean;
  propertyStatus?: string;
}

/**
 * Assess visible time-slot conflicts and FCFS queue priority for a site visit using
 * actual backend `created_at`, `(scheduled_start, scheduled_end)`, `status`, and `Property.status`.
 * Advisory only: never overrides backend booking/scheduling decisions.
 */
export function assessSiteVisitConflict(params: {
  allVisits: SiteVisit[];
  targetVisit: SiteVisit;
  resolvedProperty?: Property | null;
  propertyIdLookup?: (visitId: string) => string | undefined;
}): SiteVisitConflictAssessment {
  const { allVisits, targetVisit, resolvedProperty, propertyIdLookup } = params;
  const activeVisits = allVisits.filter((v) => {
    const st = String(v.status || "").trim().toLowerCase();
    return st === "requested" || st === "scheduled" || st === "rescheduled";
  });

  const tStart = parseIsoTimestampMs(targetVisit.scheduled_start);
  const tEnd = parseIsoTimestampMs(targetVisit.scheduled_end);
  const targetCreated = parseIsoTimestampMs(targetVisit.created_at) ?? Number.MAX_SAFE_INTEGER;
  const targetPropId = resolvedProperty?.id || propertyIdLookup?.(targetVisit.id);

  const fcfsScope = targetPropId
    ? activeVisits.filter((v) => propertyIdLookup?.(v.id) === targetPropId)
    : activeVisits;
  const sortedFcfs = sortVisitsFirstComeFirstServed(fcfsScope.length > 0 ? fcfsScope : activeVisits);
  const rankIdx = sortedFcfs.findIndex((v) => v.id === targetVisit.id);
  const fcfsRank = rankIdx >= 0 ? rankIdx + 1 : 0;

  const conflictingVisitIds: string[] = [];
  const earlierRequestIds: string[] = [];

  for (const other of activeVisits) {
    if (other.id === targetVisit.id) continue;
    const oStart = parseIsoTimestampMs(other.scheduled_start);
    const oEnd = parseIsoTimestampMs(other.scheduled_end);
    const overlapsTime =
      tStart !== null && tEnd !== null && oStart !== null && oEnd !== null && tStart < oEnd && oStart < tEnd;
    if (!overlapsTime) continue;

    const sameAgent =
      Boolean(targetVisit.assigned_to && other.assigned_to) &&
      targetVisit.assigned_to === other.assigned_to;
    const otherPropId = propertyIdLookup?.(other.id);
    const sameProperty =
      (Boolean(targetVisit.property_match_id && other.property_match_id) &&
        targetVisit.property_match_id === other.property_match_id) ||
      (Boolean(targetPropId && otherPropId) && targetPropId === otherPropId);
    const fallbackUnresolvedPartner =
      !targetPropId && !otherPropId && !targetVisit.property_match_id && !other.property_match_id;

    if (sameAgent || sameProperty || fallbackUnresolvedPartner) {
      conflictingVisitIds.push(other.id);
      const oCreated = parseIsoTimestampMs(other.created_at) ?? Number.MAX_SAFE_INTEGER;
      if (oCreated < targetCreated) {
        earlierRequestIds.push(other.id);
      }
    }
  }

  const propStatus = resolvedProperty?.status;
  const propertyUnavailable = Boolean(
    propStatus && String(propStatus).trim().toLowerCase() !== "available"
  );

  return {
    fcfsRank,
    hasEarlierRequestForSameSlot: earlierRequestIds.length > 0,
    conflictingVisitIds,
    earlierRequestIds,
    propertyUnavailable,
    propertyStatus: propStatus,
  };
}

/** Trigger a client-side text download of real backend-supplied agreement terms. */
export function downloadAgreementTextDocument(filename: string, content: string): boolean {
  if (!content.trim() || typeof window === "undefined" || typeof document === "undefined") {
    return false;
  }
  const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
  return true;
}

export interface ApprovedCompanyTokenNotificationItem {
  key: string;
  requestId: string | null;
  bookingId: string | null;
  propertyId: string | null;
  propertyName: string;
  confirmedPrice: number | null;
  confirmedTokenAmount: string | null;
  isTokenConfirmed: boolean;
  approvalStatusLabel: string;
  paymentStatusLabel: string;
  tokenStatusLabel: string;
  isTokenSettled: boolean;
  remainingBalance: number;
  totalPaid: number;
  pendingVerificationAmount: number;
  rejectedAmount: number;
  rejectedCount: number;
  hasInstallmentSchedule: boolean;
  installmentCount: number | null;
  paymentPreference: string | null;
  paymentInstructions: string | null;
  bannerMessage: string | null;
  updatedAt: string | null;
}

/** Format exact approved token notification banner using authoritative backend amount. */
export function formatApprovedTokenNotificationMessage(
  confirmedTokenAmount?: string | number | null
): string | null {
  if (confirmedTokenAmount === undefined || confirmedTokenAmount === null) return null;
  const num = Number(confirmedTokenAmount);
  if (!Number.isFinite(num) || num <= 0) return null;
  return `Your sale booking request has been approved. The company has assigned a booking token amount of ${formatInrCurrency(num)}. Please proceed with the payment.`;
}

/**
 * Derive Agency Dashboard / Bookings company-assigned token notification cards
 * strictly from reconciled requests, real notifications, and backend payment-summary responses.
 */
export function extractApprovedTokenNotifications(params: {
  requests: TrackedAgencyBookingRequest[];
  notifications: AgencyNotificationItem[];
  summariesByBookingId: Record<string, AgencyBookingPaymentSummary>;
  propertiesById?: Map<string, AgencySharedProperty>;
}): ApprovedCompanyTokenNotificationItem[] {
  const { requests, notifications, summariesByBookingId, propertiesById } = params;
  const items: ApprovedCompanyTokenNotificationItem[] = [];
  const seenBookingIds = new Set<string>();

  for (const req of requests) {
    if (req.kind !== "Sale") continue;
    const statusLower = String(req.status || "").trim().toLowerCase();
    if (
      statusLower === "requested" ||
      statusLower === "submitted" ||
      statusLower === "rejected" ||
      statusLower === "cancelled" ||
      statusLower === "expired"
    ) {
      continue;
    }
    const summary = req.confirmedBookingId
      ? summariesByBookingId[req.confirmedBookingId]
      : undefined;
    const tokenState = resolveSaleTokenDisplayState(req, summary);
    const progress = resolveSalePaymentProgressSummary(req, summary);
    const schedule = buildAgencyInstallmentScheduleView(req, summary);

    if (!tokenState.isConfirmed || !tokenState.confirmedAmount) {
      continue;
    }

    if (req.confirmedBookingId) {
      seenBookingIds.add(req.confirmedBookingId);
    }

    const isTokenSettled =
      progress.tokenStatusLabel === "Token Paid" ||
      progress.overallPaymentStatusLabel === "Fully Paid";

    const propFromMap = propertiesById?.get(req.propertyId);
    const propertyName = req.propertyName || propFromMap?.name || "Shared Property";

    items.push({
      key: req.confirmedBookingId || req.id,
      requestId: req.id,
      bookingId: req.confirmedBookingId || null,
      propertyId: req.propertyId,
      propertyName,
      confirmedPrice: progress.propertyPrice > 0 ? progress.propertyPrice : null,
      confirmedTokenAmount: tokenState.confirmedAmount,
      isTokenConfirmed: true,
      approvalStatusLabel: resolveAgencyBookingDisplayStatus(
        req.status,
        progress.overallPaymentStatusLabel
      ),
      paymentStatusLabel: progress.overallPaymentStatusLabel,
      tokenStatusLabel: progress.tokenStatusLabel,
      isTokenSettled,
      remainingBalance: progress.remainingBalance,
      totalPaid: progress.totalPaid,
      pendingVerificationAmount: progress.underVerificationAmount,
      rejectedAmount: progress.rejectedAmount,
      rejectedCount: progress.failedOrRejectedCount,
      hasInstallmentSchedule: schedule.hasSchedule,
      installmentCount: schedule.totalInstallments,
      paymentPreference: schedule.paymentPreference,
      paymentInstructions: req.paymentInstructions || null,
      bannerMessage: isTokenSettled
        ? null
        : formatApprovedTokenNotificationMessage(tokenState.confirmedAmount),
      updatedAt: req.updatedAt || req.submittedAt || null,
    });
  }

  // Fallback for fresh sessions where localStorage has no tracked request yet,
  // but real notifications + GET /api/v1/agency/bookings/{id}/payment-summary succeeded.
  for (const notif of notifications) {
    const evt = String(notif.event_type || "").trim().toLowerCase();
    if (evt !== "property_held" && evt !== "property_booked") continue;
    const rawBookingId = notif.payload?.booking_id;
    const bookingId = typeof rawBookingId === "string" ? rawBookingId : "";
    if (!bookingId || seenBookingIds.has(bookingId)) continue;
    const summary = summariesByBookingId[bookingId];
    if (!summary) continue;

    const bStatusLower = String(summary.booking_status || "").trim().toLowerCase();
    if (bStatusLower === "cancelled" || bStatusLower === "expired" || bStatusLower === "rejected") {
      continue;
    }

    const progress = resolveSalePaymentProgressSummary(null, summary);
    const schedule = buildAgencyInstallmentScheduleView(null, summary);
    if (!progress.isTokenConfirmed || !progress.confirmedToken) continue;

    seenBookingIds.add(bookingId);
    const isTokenSettled =
      progress.tokenStatusLabel === "Token Paid" ||
      progress.overallPaymentStatusLabel === "Fully Paid";
    const propFromMap = notif.property_id ? propertiesById?.get(notif.property_id) : undefined;
    const titleMatch = notif.title?.match(/'([^']+)'/);
    const propertyName = propFromMap?.name || titleMatch?.[1] || "Shared Property";

    items.push({
      key: bookingId,
      requestId: null,
      bookingId,
      propertyId: notif.property_id || null,
      propertyName,
      confirmedPrice: progress.propertyPrice > 0 ? progress.propertyPrice : null,
      confirmedTokenAmount: String(summary.booking_amount),
      isTokenConfirmed: true,
      approvalStatusLabel: resolveAgencyBookingDisplayStatus(
        summary.booking_status,
        progress.overallPaymentStatusLabel
      ),
      paymentStatusLabel: progress.overallPaymentStatusLabel,
      tokenStatusLabel: progress.tokenStatusLabel,
      isTokenSettled,
      remainingBalance: progress.remainingBalance,
      totalPaid: progress.totalPaid,
      pendingVerificationAmount: progress.underVerificationAmount,
      rejectedAmount: progress.rejectedAmount,
      rejectedCount: progress.failedOrRejectedCount,
      hasInstallmentSchedule: schedule.hasSchedule,
      installmentCount: schedule.totalInstallments,
      paymentPreference: schedule.paymentPreference,
      paymentInstructions: null,
      bannerMessage: isTokenSettled
        ? null
        : formatApprovedTokenNotificationMessage(summary.booking_amount),
      updatedAt: notif.created_at || null,
    });
  }

  return items.sort((a, b) => {
    const ta = a.updatedAt ? new Date(a.updatedAt).getTime() : 0;
    const tb = b.updatedAt ? new Date(b.updatedAt).getTime() : 0;
    return (Number.isFinite(tb) ? tb : 0) - (Number.isFinite(ta) ? ta : 0);
  });
}

export type AgencyInstallmentDisplayStatus =
  | "Paid"
  | "Pending"
  | "Partially Paid"
  | "Overdue"
  | "Cancelled";

export interface AgencyInstallmentScheduleRow {
  id: string;
  installmentNumber: number;
  label: string;
  name: string;
  month: string;
  dueDate: string | null;
  dueDateFormatted: string;
  amount: number;
  paidAmount: number;
  balance: number;
  pendingAmount: number;
  payableAmount: number;
  status: AgencyInstallmentDisplayStatus;
  isSelectable: boolean;
  statusNote: string | null;
}

export interface AgencyInstallmentScheduleView {
  hasSchedule: boolean;
  paymentPreference: string | null;
  totalInstallments: number | null;
  installmentFrequency: string | null;
  paidCount: number;
  pendingCount: number;
  partialCount: number;
  overdueCount: number;
  rows: AgencyInstallmentScheduleRow[];
  emptyStateMessage: string;
}

export const AGENCY_INSTALLMENT_EMPTY_MESSAGE =
  "Installment schedule has not been provided by the company yet.";

function parseDateOnlyParts(value?: string | null): Date | null {
  if (!value) return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(value).trim());
  if (!m) return null;
  const year = Number(m[1]);
  const month = Number(m[2]);
  const day = Number(m[3]);
  const dt = new Date(year, month - 1, day);
  return Number.isNaN(dt.getTime()) ? null : dt;
}

/** Format month label strictly from explicit backend `month` or `due_date`. Never invents months. */
export function formatInstallmentMonthLabel(
  month?: string | null,
  dueDate?: string | null
): string {
  if (month && month.trim()) {
    return month.trim();
  }
  const dt = parseDateOnlyParts(dueDate);
  if (!dt) return "—";
  return dt.toLocaleDateString("en-IN", { month: "short", year: "numeric" });
}

export function formatInstallmentDueDateLabel(dueDate?: string | null): string {
  if (!dueDate || !String(dueDate).trim()) return "—";
  const dt = parseDateOnlyParts(dueDate);
  if (!dt) return String(dueDate);
  return dt.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export function getInstallmentStatusBadgeClass(status?: string | null): string {
  const lower = String(status || "").trim().toLowerCase();
  if (lower === "paid") return "active";
  if (lower === "partially paid") return "info";
  if (lower === "overdue" || lower === "cancelled") return "rejected";
  return "pending";
}

function resolveAgencyInstallmentStatus(
  item: AgencyBookingInstallmentItem,
  amount: number,
  paidAmount: number,
  balance: number,
  todayMs?: number
): AgencyInstallmentDisplayStatus {
  const raw = String(item.status || "").trim().toLowerCase();
  const state = String(item.payment_state || "").trim().toLowerCase();
  if (raw === "cancelled" || state === "cancelled") return "Cancelled";
  if (raw === "paid" || state === "paid" || (amount > 0 && balance <= 0)) {
    return "Paid";
  }
  if (raw === "overdue" || state === "overdue") {
    return "Overdue";
  }
  const dueDt = parseDateOnlyParts(item.due_date);
  if (dueDt) {
    const now = new Date();
    const todayStart =
      todayMs ?? new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
    if (dueDt.getTime() < todayStart) {
      return "Overdue";
    }
  }
  if (raw === "partially paid" || state === "partially paid" || paidAmount > 0) {
    return "Partially Paid";
  }
  return "Pending";
}

/**
 * Normalize optional backend installment schedule rows returned by `payment-summary`
 * without inventing counts, months, amounts, or due dates.
 */
export function buildAgencyInstallmentScheduleView(
  request?: Pick<TrackedAgencyBookingRequest, "paymentPreference"> | null,
  paymentSummary?: AgencyBookingPaymentSummary | null,
  todayMs?: number
): AgencyInstallmentScheduleView {
  const rawInstallments: AgencyBookingInstallmentItem[] =
    Array.isArray(paymentSummary?.installments) && paymentSummary.installments.length > 0
      ? paymentSummary.installments
      : Array.isArray(paymentSummary?.payment_plan?.installments) &&
        paymentSummary.payment_plan.installments.length > 0
        ? paymentSummary.payment_plan.installments
        : [];

  const paymentPreference =
    (paymentSummary?.payment_preference && String(paymentSummary.payment_preference).trim()) ||
    request?.paymentPreference ||
    null;

  const rawFrequency =
    paymentSummary?.installment_frequency ??
    paymentSummary?.payment_plan?.installment_frequency ??
    null;
  const installmentFrequency =
    rawFrequency && String(rawFrequency).trim() ? String(rawFrequency).trim() : null;

  const rawTotalCount =
    paymentSummary?.total_installments ??
    paymentSummary?.payment_plan?.total_installments ??
    null;

  if (rawInstallments.length === 0) {
    return {
      hasSchedule: false,
      paymentPreference,
      totalInstallments:
        typeof rawTotalCount === "number" && Number.isFinite(rawTotalCount) && rawTotalCount > 0
          ? rawTotalCount
          : null,
      installmentFrequency,
      paidCount: 0,
      pendingCount: 0,
      partialCount: 0,
      overdueCount: 0,
      rows: [],
      emptyStateMessage: AGENCY_INSTALLMENT_EMPTY_MESSAGE,
    };
  }

  const rows: AgencyInstallmentScheduleRow[] = rawInstallments
    .map((item, idx) => {
      const installmentNumber =
        typeof item.installment_number === "number" && Number.isFinite(item.installment_number)
          ? item.installment_number
          : typeof item.sequence === "number" && Number.isFinite(item.sequence)
            ? item.sequence
            : idx + 1;

      const amount = Number(item.amount || 0);
      const validAmount = Number.isFinite(amount) && amount > 0 ? amount : 0;

      const rawPaid =
        item.net_collected ?? item.paid_amount ?? item.total_verified ?? 0;
      const parsedPaid = Number(rawPaid);
      const paidAmount = Number.isFinite(parsedPaid) && parsedPaid > 0 ? parsedPaid : 0;

      const rawBalance =
        item.outstanding_balance ?? item.balance ?? item.outstanding_amount;
      const parsedBalance =
        rawBalance !== undefined && rawBalance !== null && String(rawBalance).trim() !== ""
          ? Number(rawBalance)
          : Math.max(0, validAmount - paidAmount);
      const balance = Number.isFinite(parsedBalance) && parsedBalance > 0 ? parsedBalance : 0;

      const parsedPending = Number(item.pending_amount ?? 0);
      const pendingAmount =
        Number.isFinite(parsedPending) && parsedPending > 0 ? parsedPending : 0;

      const parsedPayable =
        item.payable_amount !== undefined &&
          item.payable_amount !== null &&
          String(item.payable_amount).trim() !== ""
          ? Number(item.payable_amount)
          : Math.max(0, balance - pendingAmount);
      const payableAmount =
        Number.isFinite(parsedPayable) && parsedPayable > 0 ? parsedPayable : 0;

      const status = resolveAgencyInstallmentStatus(
        item,
        validAmount,
        paidAmount,
        balance,
        todayMs
      );
      const isSelectable =
        Boolean(item.id) &&
        status !== "Paid" &&
        status !== "Cancelled" &&
        balance > 0 &&
        payableAmount > 0;

      const rawState = String(item.payment_state || "").trim().toLowerCase();
      let statusNote: string | null = null;
      if (pendingAmount > 0 && payableAmount <= 0 && status !== "Paid") {
        statusNote = "Full balance awaiting verification";
      } else if (pendingAmount > 0 || rawState === "pending verification") {
        statusNote =
          pendingAmount > 0
            ? `${formatInrCurrency(pendingAmount)} awaiting verification`
            : "Awaiting verification";
      }

      const name =
        item.name && item.name.trim()
          ? item.name.trim()
          : `Installment ${installmentNumber}`;

      return {
        id: item.id,
        installmentNumber,
        label: `Installment ${installmentNumber}`,
        name,
        month: formatInstallmentMonthLabel(item.month, item.due_date),
        dueDate: item.due_date || null,
        dueDateFormatted: formatInstallmentDueDateLabel(item.due_date),
        amount: validAmount,
        paidAmount,
        balance,
        pendingAmount,
        payableAmount,
        status,
        isSelectable,
        statusNote,
      };
    })
    .sort((a, b) => a.installmentNumber - b.installmentNumber);

  let paidCount = 0;
  let pendingCount = 0;
  let partialCount = 0;
  let overdueCount = 0;

  for (const row of rows) {
    if (row.status === "Paid") paidCount += 1;
    else if (row.status === "Overdue") overdueCount += 1;
    else if (row.status === "Partially Paid") partialCount += 1;
    else if (row.status === "Pending") pendingCount += 1;
  }

  return {
    hasSchedule: true,
    paymentPreference,
    totalInstallments:
      typeof rawTotalCount === "number" && Number.isFinite(rawTotalCount) && rawTotalCount > 0
        ? rawTotalCount
        : rows.length,
    installmentFrequency,
    paidCount,
    pendingCount,
    partialCount,
    overdueCount,
    rows,
    emptyStateMessage: AGENCY_INSTALLMENT_EMPTY_MESSAGE,
  };
}

/**
 * Enforce installment selection invariants before calling payment-evidence API:
 * paid/cancelled rows cannot be paid, amount stays locked to installment payable balance,
 * and installment ID must match the selected installment.
 */
export function validateSelectedInstallmentPayment(params: {
  selectedInstallment: AgencyInstallmentScheduleRow;
  amount: string | number;
  installmentId: string;
}): { ok: true } | { ok: false; error: string } {
  const { selectedInstallment, amount, installmentId } = params;
  if (selectedInstallment.status === "Paid" || selectedInstallment.balance <= 0) {
    return {
      ok: false,
      error: `${selectedInstallment.label} is already fully paid.`,
    };
  }
  if (selectedInstallment.status === "Cancelled") {
    return {
      ok: false,
      error: `${selectedInstallment.label} was cancelled and cannot receive payments.`,
    };
  }
  if (selectedInstallment.payableAmount <= 0) {
    return {
      ok: false,
      error: `${selectedInstallment.label} already has submitted payment evidence awaiting finance verification.`,
    };
  }
  if (installmentId.trim() !== selectedInstallment.id) {
    return {
      ok: false,
      error: `Installment ID must match selected ${selectedInstallment.label} (${selectedInstallment.id}).`,
    };
  }
  const numAmt = Number(amount);
  if (!Number.isFinite(numAmt) || numAmt <= 0) {
    return { ok: false, error: "Installment payment amount must be greater than zero." };
  }
  if (Math.abs(numAmt - selectedInstallment.payableAmount) > 0.01) {
    return {
      ok: false,
      error: `Amount is locked to ${selectedInstallment.label}'s remaining payable balance (${formatInrCurrency(selectedInstallment.payableAmount)}).`,
    };
  }
  return { ok: true };
}

export type CommissionRuleLike = Partial<CommissionRule> & {
  structure?: string | null;
  value?: string | number | null;
  calculation_basis?: string | null;
  eligibility_conditions?: string | null;
  trigger_event?: string | null;
  payment_due_days?: number | null;
  tax_and_deduction_terms?: string | null;
};

export interface CommissionCalculationPreview {
  structure: string;
  rateOrFixedValue: number | null;
  commissionableValue: number;
  grossCommission: number;
  taxDeduction: number;
  otherDeductions: number;
  netPayable: number;
  formulaLabel: string;
  isValid: boolean;
  validationError: string | null;
}

export function normalizeCommissionTxType(
  txType: string | null | undefined,
): "sale" | "rent" | "lease" {
  const cleaned = String(txType || "sale").trim().toLowerCase();
  if (cleaned === "rent" || cleaned === "lease") {
    return cleaned;
  }
  return "sale";
}

export interface AgreementVersionRuleSource {
  id: string;
  company_signed?: boolean | null;
  agency_signed?: boolean | null;
  commission_terms?: AgencyAgreementVersion["commission_terms"] | null;
}

export function resolveAgreementCommissionRule<T extends AgreementVersionRuleSource>(
  versions: T[],
  activeVersionId: string | null | undefined,
  txType: string | null | undefined,
): { version: T | null; rule: CommissionRuleLike | null; isAccepted: boolean } {
  if (!versions || versions.length === 0) {
    return { version: null, rule: null, isAccepted: false };
  }
  const acceptedVersion =
    (activeVersionId ? versions.find((v) => v.id === activeVersionId) : undefined) ||
    versions.find((v) => v.company_signed && v.agency_signed) ||
    null;
  const activeVersion =
    acceptedVersion ||
    versions[versions.length - 1] ||
    versions[0];
  if (!activeVersion) {
    return { version: null, rule: null, isAccepted: false };
  }
  const key = normalizeCommissionTxType(txType);
  const terms = activeVersion.commission_terms || {};
  const rule = (terms[key] as CommissionRuleLike | undefined) || null;
  return { version: activeVersion, rule, isAccepted: Boolean(acceptedVersion) };
}

export function formatCommissionRuleSummary(rule: CommissionRuleLike | null | undefined): string {
  if (!rule) return "Not configured on active agreement";
  const structure = String(rule.structure || "percentage").trim().toLowerCase();
  const rawVal = rule.value !== undefined && rule.value !== null ? String(rule.value).trim() : "";
  if (structure === "percentage") {
    return rawVal ? `${rawVal}% of transaction value` : "Percentage (value not set)";
  }
  if (structure === "fixed") {
    const num = Number(rawVal);
    return Number.isFinite(num) && num > 0
      ? `Fixed ${formatInrCurrency(num)}`
      : "Fixed amount (value not set)";
  }
  if (structure === "one_month_rent") {
    return "One month rent (100% of entered rent)";
  }
  return rawVal ? `Custom (${rawVal})` : "Custom rule";
}

export function calculateAgencyCommissionPreview(params: {
  transactionValue: number | string;
  rule: CommissionRuleLike | null | undefined;
  taxDeduction?: number | string | null;
  otherDeductions?: number | string | null;
  monthlyRent?: number | string | null;
}): CommissionCalculationPreview {
  const txVal = Number(params.transactionValue);
  const rawTax =
    params.taxDeduction === null || params.taxDeduction === undefined || String(params.taxDeduction).trim() === ""
      ? 0
      : Number(params.taxDeduction);
  const rawOther =
    params.otherDeductions === null || params.otherDeductions === undefined || String(params.otherDeductions).trim() === ""
      ? 0
      : Number(params.otherDeductions);
  const taxValid = Number.isFinite(rawTax) && rawTax >= 0;
  const otherValid = Number.isFinite(rawOther) && rawOther >= 0;
  const tax = taxValid ? rawTax : 0;
  const other = otherValid ? rawOther : 0;
  const rule = params.rule;

  if (!rule) {
    return {
      structure: "unconfigured",
      rateOrFixedValue: null,
      commissionableValue: Number.isFinite(txVal) && txVal > 0 ? txVal : 0,
      grossCommission: 0,
      taxDeduction: tax,
      otherDeductions: other,
      netPayable: 0,
      formulaLabel: "No agreement rule found for selected transaction type",
      isValid: false,
      validationError: "No commission rule is configured on the active agreement for this transaction type.",
    };
  }

  const structure = String(rule.structure || "percentage").trim().toLowerCase();
  const rawVal = rule.value !== undefined && rule.value !== null ? String(rule.value).trim() : "";
  const rateVal = Number(rawVal);

  if (!Number.isFinite(txVal) || txVal <= 0) {
    return {
      structure,
      rateOrFixedValue: Number.isFinite(rateVal) ? rateVal : null,
      commissionableValue: 0,
      grossCommission: 0,
      taxDeduction: tax,
      otherDeductions: other,
      netPayable: 0,
      formulaLabel: "Enter a positive commissionable property / agreement value",
      isValid: false,
      validationError: "Commissionable transaction value must be greater than zero.",
    };
  }

  if (!taxValid || !otherValid) {
    return {
      structure,
      rateOrFixedValue: Number.isFinite(rateVal) ? rateVal : null,
      commissionableValue: txVal,
      grossCommission: 0,
      taxDeduction: tax,
      otherDeductions: other,
      netPayable: 0,
      formulaLabel: "Deductions must be non-negative numbers",
      isValid: false,
      validationError: "Tax / TDS and other deductions must be zero or positive numbers.",
    };
  }

  const round2 = (n: number) => Math.round((n + Number.EPSILON) * 100) / 100;
  let gross = 0;
  let formulaLabel = "";

  if (structure === "percentage") {
    if (!rawVal || !Number.isFinite(rateVal) || rateVal <= 0) {
      return {
        structure,
        rateOrFixedValue: null,
        commissionableValue: txVal,
        grossCommission: 0,
        taxDeduction: tax,
        otherDeductions: other,
        netPayable: 0,
        formulaLabel: "Agreement percentage rate is missing",
        isValid: false,
        validationError: "Agreement commission percentage must be greater than zero.",
      };
    }
    gross = round2((txVal * rateVal) / 100);
    formulaLabel = `${formatInrCurrency(txVal)} × ${rateVal}% = ${formatInrCurrency(gross)}`;
  } else if (structure === "fixed") {
    if (!rawVal || !Number.isFinite(rateVal) || rateVal <= 0) {
      return {
        structure,
        rateOrFixedValue: null,
        commissionableValue: txVal,
        grossCommission: 0,
        taxDeduction: tax,
        otherDeductions: other,
        netPayable: 0,
        formulaLabel: "Fixed agreement commission amount is missing",
        isValid: false,
        validationError: "Fixed commission amount on agreement must be greater than zero.",
      };
    }
    gross = round2(rateVal);
    formulaLabel = `Fixed agreed commission = ${formatInrCurrency(gross)}`;
  } else if (structure === "one_month_rent") {
    const monthly = Number(params.monthlyRent);
    const rentBase = Number.isFinite(monthly) && monthly > 0 ? monthly : txVal;
    gross = round2(rentBase);
    formulaLabel = `${formatInrCurrency(rentBase)} × 1 month rent = ${formatInrCurrency(gross)}`;
  } else {
    if (!rawVal || !Number.isFinite(rateVal) || rateVal <= 0) {
      return {
        structure,
        rateOrFixedValue: null,
        commissionableValue: txVal,
        grossCommission: 0,
        taxDeduction: tax,
        otherDeductions: other,
        netPayable: 0,
        formulaLabel: "Custom commission rule has no numeric amount",
        isValid: false,
        validationError: "Custom agreement rule has no numeric value for automated calculation.",
      };
    }
    gross = round2(rateVal);
    formulaLabel = `Custom agreed commission = ${formatInrCurrency(gross)}`;
  }

  const totalDeductions = round2(tax + other);
  if (totalDeductions > gross) {
    return {
      structure,
      rateOrFixedValue: Number.isFinite(rateVal) ? rateVal : null,
      commissionableValue: txVal,
      grossCommission: gross,
      taxDeduction: tax,
      otherDeductions: other,
      netPayable: 0,
      formulaLabel,
      isValid: false,
      validationError: "Total deductions cannot exceed gross commission.",
    };
  }

  const netPayable = round2(gross - totalDeductions);
  return {
    structure,
    rateOrFixedValue: Number.isFinite(rateVal) ? rateVal : null,
    commissionableValue: txVal,
    grossCommission: gross,
    taxDeduction: tax,
    otherDeductions: other,
    netPayable,
    formulaLabel,
    isValid: true,
    validationError: null,
  };
}

export type CommissionPaymentMethod =
  | "bank_transfer"
  | "neft_rtgs"
  | "upi"
  | "cheque"
  | "other";

export function formatCommissionPaymentMethodLabel(method: string | null | undefined): string {
  const m = String(method || "").trim().toLowerCase();
  if (m === "bank_transfer" || m === "bank transfer") return "Bank Transfer";
  if (m === "neft_rtgs" || m === "neft/rtgs" || m === "rtgs" || m === "neft") return "NEFT / RTGS";
  if (m === "upi") return "UPI";
  if (m === "cheque") return "Cheque / DD";
  if (m === "other") return "Other";
  return method ? String(method) : "—";
}

export function formatCommissionPaymentNotes(params: {
  paymentMethod: string;
  paymentDate: string;
  remarks?: string | null;
}): string {
  const parts = [
    `Method: ${formatCommissionPaymentMethodLabel(params.paymentMethod)}`,
    `Paid Date: ${params.paymentDate.trim()}`,
  ];
  const cleanRemarks = String(params.remarks || "").trim();
  if (cleanRemarks) {
    parts.push(`Notes: ${cleanRemarks}`);
  }
  return parts.join(" | ");
}

export function parseCommissionPaymentNotes(notes: string | null | undefined): {
  paymentMethod: string | null;
  paymentDate: string | null;
  remarks: string | null;
} {
  const raw = String(notes || "").trim();
  if (!raw) {
    return { paymentMethod: null, paymentDate: null, remarks: null };
  }
  const methodMatch = raw.match(/Method:\s*([^|]+)/i);
  const dateMatch = raw.match(/Paid Date:\s*([^|]+)/i);
  const notesMatch = raw.match(/Notes:\s*(.+)$/i);
  if (!methodMatch && !dateMatch) {
    return { paymentMethod: null, paymentDate: null, remarks: raw };
  }
  return {
    paymentMethod: methodMatch?.[1] ? methodMatch[1].trim() : null,
    paymentDate: dateMatch?.[1] ? dateMatch[1].trim() : null,
    remarks: notesMatch?.[1] ? notesMatch[1].trim() : null,
  };
}

export function mapCommissionStatusLabel(status: string | null | undefined): string {
  const normalized = String(status || "").trim().toLowerCase();
  if (normalized === "eligible") return "Eligible · Awaiting Approval";
  if (normalized === "pending") return "Pending";
  if (normalized === "approved") return "Approved · Unpaid";
  if (normalized === "paid") return "Paid";
  if (normalized === "reversed") return "Rejected / Reversed";
  if (normalized === "rejected") return "Rejected";
  if (normalized === "adjusted") return "Adjusted";
  if (normalized === "unsynced") return "Status Unsynced · Verify";
  return status ? String(status) : "Unknown";
}

export function getCommissionBadgeToneClass(status: string | null | undefined): string {
  const normalized = String(status || "").trim().toLowerCase();
  if (normalized === "paid") return "badge-success";
  if (normalized === "approved") return "badge-info";
  if (normalized === "eligible" || normalized === "pending" || normalized === "unsynced") return "badge-warning";
  if (normalized === "reversed" || normalized === "rejected") return "badge-danger";
  return "badge-neutral";
}

export function canCompanyTransitionCommission(
  status: string | null | undefined,
  action: "Approve" | "MarkPaid" | "Reverse",
): boolean {
  const normalized = String(status || "").trim().toLowerCase();
  if (normalized === "unsynced") {
    return true;
  }
  if (action === "Approve") {
    return normalized === "pending" || normalized === "eligible";
  }
  if (action === "MarkPaid") {
    return normalized === "approved";
  }
  return normalized === "pending" || normalized === "eligible" || normalized === "approved";
}

export function matchesCommissionStatusFilter(
  status: string | null | undefined,
  filter: "all" | "Eligible" | "Approved" | "Paid" | "Reversed" | string,
): boolean {
  if (!filter || filter === "all") return true;
  const st = String(status || "").trim().toLowerCase();
  const f = String(filter).trim().toLowerCase();
  if (f === "eligible") return st === "eligible" || st === "pending";
  if (f === "reversed") return st === "reversed" || st === "rejected";
  return st === f;
}

export function resolveCommissionApprovalAndPaymentStates(status: string | null | undefined): {
  approvalStatus: string;
  paymentStatus: string;
} {
  const st = String(status || "").trim().toLowerCase();
  if (st === "paid") {
    return { approvalStatus: "Approved", paymentStatus: "Paid" };
  }
  if (st === "approved") {
    return { approvalStatus: "Approved", paymentStatus: "Unpaid" };
  }
  if (st === "eligible" || st === "pending") {
    return { approvalStatus: "Pending Approval", paymentStatus: "Unpaid" };
  }
  if (st === "reversed" || st === "rejected") {
    return { approvalStatus: "Rejected / Reversed", paymentStatus: "Cancelled" };
  }
  if (st === "adjusted") {
    return { approvalStatus: "Adjusted", paymentStatus: "Adjusted" };
  }
  if (st === "unsynced") {
    return { approvalStatus: "Verify Status", paymentStatus: "Verify Status" };
  }
  return {
    approvalStatus: status ? String(status) : "Unknown",
    paymentStatus: "Unknown",
  };
}

export interface TrackedCompanyCommissionEntry {
  id: string;
  connection_id?: string | null;
  agency_id?: string | null;
  agency_name?: string | null;
  booking_id?: string | null;
  booking_reference?: string | null;
  rental_agreement_id?: string | null;
  property_id?: string | null;
  property_title?: string | null;
  client_name?: string | null;
  payer: string;
  transaction_type: string;
  structure?: string | null;
  rate_or_value?: string | number | null;
  transaction_value?: string | number | null;
  gross_commission: string;
  tax_deduction?: string | number | null;
  other_deductions?: string | number | null;
  net_payable: string;
  status: string;
  payout_reference?: string | null;
  payment_method?: string | null;
  payment_date?: string | null;
  payment_due_days?: number | null;
  notes?: string | null;
  created_at: string;
  approved_at?: string | null;
  paid_at?: string | null;
  updated_at: string;
  source?: "workspace_created" | "manual_lookup" | "audit_recovery";
}

export function roundMoney2(value: number): number {
  if (!Number.isFinite(value)) return 0;
  return Math.round((value + Number.EPSILON) * 100) / 100;
}

const UUID_REGEX = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function isValidUuid(value: string | null | undefined): boolean {
  return UUID_REGEX.test(String(value || "").trim());
}

export function resolveCommissionLookupId(
  rawInput: string,
  tracked: TrackedCompanyCommissionEntry[],
):
  | { ok: true; id: string; matchedEntry: TrackedCompanyCommissionEntry | null }
  | { ok: false; error: string } {
  const cleaned = String(rawInput || "").trim().replace(/^#+/, "").trim();
  if (!cleaned) {
    return {
      ok: false,
      error: "Enter a Commission Entry UUID or short ID prefix (e.g. AD2E19F6) to act on.",
    };
  }
  const lower = cleaned.toLowerCase();
  if (isValidUuid(lower)) {
    const exact = tracked.find((e) => e.id.toLowerCase() === lower) || null;
    return { ok: true, id: exact?.id ?? lower, matchedEntry: exact };
  }
  if (/^[0-9a-f-]{6,35}$/i.test(lower)) {
    const matches = tracked.filter((e) => e.id.toLowerCase().startsWith(lower));
    const onlyMatch = matches[0];
    if (matches.length === 1 && onlyMatch) {
      return { ok: true, id: onlyMatch.id, matchedEntry: onlyMatch };
    }
    if (matches.length > 1) {
      return {
        ok: false,
        error: `Multiple commission entries start with '#${cleaned.toUpperCase()}'. Paste the full 36-character UUID instead.`,
      };
    }
    return {
      ok: false,
      error: `No local commission entry matches prefix '#${cleaned.toUpperCase()}'. Paste the full 36-character UUID.`,
    };
  }
  return {
    ok: false,
    error: "Enter a valid 36-character Commission Entry UUID (e.g. ad2e19f6-6947-4eb8-8121-e64b1883d9ca).",
  };
}

export function parseCommissionAuditLogEntry(log: {
  record_id?: string | null;
  description?: string | null;
  created_at?: string | null;
}): TrackedCompanyCommissionEntry | null {
  const desc = String(log.description || "");
  const match = desc.match(
    /Created\s+commission\s+entry\s+([0-9a-f-]{36})\s+for\s+agency\s+([0-9a-f-]{36})\s*:\s*gross=([0-9]+(?:\.[0-9]+)?)\s*,\s*net=([0-9]+(?:\.[0-9]+)?)/i
  );
  if (!match) return null;
  const rawEntryId = match[1] || "";
  const rawAgencyId = match[2] || "";
  const rawGross = match[3] || "";
  const rawNet = match[4] || "";
  const entryId = (isValidUuid(rawEntryId) ? rawEntryId : log.record_id || "").trim();
  const agencyId = rawAgencyId.trim();
  if (!isValidUuid(entryId) || !isValidUuid(agencyId) || !rawGross || !rawNet) return null;
  const createdAt = log.created_at || new Date().toISOString();
  return {
    id: entryId,
    agency_id: agencyId,
    payer: "company",
    transaction_type: "Commission",
    gross_commission: rawGross,
    net_payable: rawNet,
    status: "Unsynced",
    created_at: createdAt,
    updated_at: createdAt,
    source: "audit_recovery",
  };
}

export function isMarkPaidRequiresApprovalError(err: unknown): boolean {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  return typeof detail === "string" && /must be approved before marking paid/i.test(detail);
}

export function getLocalIsoDate(date: Date = new Date()): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function isValidCalendarIsoDate(value: string | null | undefined, maxIsoDate?: string): boolean {
  const trimmed = String(value || "").trim();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(trimmed)) return false;
  const [yStr, mStr, dStr] = trimmed.split("-");
  const y = Number(yStr);
  const m = Number(mStr);
  const d = Number(dStr);
  if (!Number.isInteger(y) || !Number.isInteger(m) || !Number.isInteger(d)) return false;
  if (m < 1 || m > 12 || d < 1 || d > 31) return false;
  const utc = new Date(Date.UTC(y, m - 1, d));
  if (utc.getUTCFullYear() !== y || utc.getUTCMonth() + 1 !== m || utc.getUTCDate() !== d) {
    return false;
  }
  if (maxIsoDate && /^\d{4}-\d{2}-\d{2}$/.test(maxIsoDate) && trimmed > maxIsoDate) {
    return false;
  }
  return true;
}

export function extractConflictCommissionStatus(err: unknown): string | null {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail !== "string") return null;
  const fromMatch = detail.match(/from\s+status\s+'([^']+)'/i);
  if (fromMatch?.[1]) return fromMatch[1];
  if (/paid commission requires an adjustment/i.test(detail)) return "Paid";
  return null;
}

export function sortTrackedCommissionsNewestFirst(
  entries: TrackedCompanyCommissionEntry[],
): TrackedCompanyCommissionEntry[] {
  return [...entries].sort((a, b) => {
    const tA = new Date(a.created_at || a.updated_at || 0).getTime() || 0;
    const tB = new Date(b.created_at || b.updated_at || 0).getTime() || 0;
    if (tB !== tA) return tB - tA;
    return String(a.id).localeCompare(String(b.id));
  });
}

export function validateCommissionPaymentSubmission(params: {
  entryStatus: string | null | undefined;
  approvedAmount: number | string | null | undefined;
  amountBeingPaid: number | string | null | undefined;
  payoutReference: string;
  paymentDate: string;
  paymentMethod: string;
  notes?: string | null;
  confirmed: boolean;
  isManualLookup?: boolean;
  todayIso?: string;
}):
  | { ok: true; trimmedReference: string; parsedAmount: number; formattedNotes: string }
  | { ok: false; error: string } {
  if (!canCompanyTransitionCommission(params.entryStatus, "MarkPaid")) {
    return {
      ok: false,
      error: `Cannot record payment from status '${mapCommissionStatusLabel(params.entryStatus)}'. Only Approved – Unpaid commissions can be marked Paid.`,
    };
  }
  if (!params.confirmed) {
    return {
      ok: false,
      error: "Please confirm that the external transfer has been completed before recording payment.",
    };
  }

  const trimmedRef = String(params.payoutReference || "").trim();
  if (!trimmedRef) {
    return { ok: false, error: "Payment / UTR reference must not be empty." };
  }
  if (trimmedRef.length < 3) {
    return { ok: false, error: "Payment / UTR reference must be at least 3 characters." };
  }
  if (trimmedRef.length > 120) {
    return { ok: false, error: "Payment / UTR reference must not exceed 120 characters." };
  }

  const todayIso = params.todayIso || getLocalIsoDate();
  if (!String(params.paymentDate || "").trim()) {
    return { ok: false, error: "Payment date is required." };
  }
  if (!isValidCalendarIsoDate(params.paymentDate)) {
    return { ok: false, error: "Enter a valid payment date (YYYY-MM-DD)." };
  }
  if (params.paymentDate.trim() > todayIso) {
    return { ok: false, error: "Payment date cannot be in the future." };
  }

  const parsedPay = Number(params.amountBeingPaid);
  if (!Number.isFinite(parsedPay) || parsedPay <= 0) {
    return { ok: false, error: "Payment amount must be greater than zero." };
  }

  const parsedApproved = Number(params.approvedAmount);
  const hasKnownApprovedAmount =
    !params.isManualLookup && Number.isFinite(parsedApproved) && parsedApproved > 0;
  if (hasKnownApprovedAmount) {
    if (parsedPay - parsedApproved > 0.01) {
      return {
        ok: false,
        error: `Payment amount (${formatInrCurrency(parsedPay)}) cannot exceed approved commission (${formatInrCurrency(parsedApproved)}).`,
      };
    }
    if (parsedApproved - parsedPay > 0.01) {
      return {
        ok: false,
        error: `Partial commission payments are not supported by the current backend API. Enter the full approved amount (${formatInrCurrency(parsedApproved)}).`,
      };
    }
  }

  const formattedNotes = formatCommissionPaymentNotes({
    paymentMethod: params.paymentMethod,
    paymentDate: params.paymentDate.trim(),
    remarks: params.notes,
  });
  if (formattedNotes.length > 1000) {
    return { ok: false, error: "Payment notes exceed the 1000-character limit." };
  }

  return {
    ok: true,
    trimmedReference: trimmedRef,
    parsedAmount: parsedPay,
    formattedNotes,
  };
}

export function matchAgencyCommissionNotification(params: {
  item: {
    id: string;
    company_tenant_id: string;
    connection_id?: string | null;
    net_payable: string;
    status: string;
  };
  notifications: AgencyNotificationItem[];
  connectionId?: string | null;
}): AgencyNotificationItem | null {
  const exactByEntry = params.notifications.find(
    (n) => String(n.payload?.commission_entry_id || "").trim() === params.item.id
  );
  const targetConnId = params.item.connection_id || params.connectionId || null;
  const statusLower = String(params.item.status || "").trim().toLowerCase();
  const netNum = Number(params.item.net_payable);

  const expectedEvent =
    statusLower === "paid"
      ? "commission_paid"
      : statusLower === "approved"
        ? "commission_approved"
        : statusLower === "reversed" || statusLower === "rejected"
          ? "commission_reversed"
          : null;

  if (expectedEvent && targetConnId) {
    const statusNotif = params.notifications.find((n) => {
      if (String(n.event_type || "").trim().toLowerCase() !== expectedEvent) return false;
      if (n.connection_id !== targetConnId) return false;
      if (!Number.isFinite(netNum)) return true;
      const titleMatch = String(n.title || "").match(/:\s*([0-9]+(?:\.[0-9]+)?)/);
      if (!titleMatch?.[1]) return true;
      return Math.abs(Number(titleMatch[1]) - netNum) < 0.01;
    });
    if (statusNotif) return statusNotif;
  }

  return exactByEntry || null;
}

function getCompanyCommissionCacheKey(scopeKey: string): string {
  return `scuilone_company_commissions_${scopeKey || "default"}`;
}

export function readCompanyCommissionCache(scopeKey: string): TrackedCompanyCommissionEntry[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(getCompanyCommissionCacheKey(scopeKey));
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as TrackedCompanyCommissionEntry[]) : [];
  } catch {
    return [];
  }
}

export function writeCompanyCommissionCache(
  scopeKey: string,
  entries: TrackedCompanyCommissionEntry[],
): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(getCompanyCommissionCacheKey(scopeKey), JSON.stringify(entries));
  } catch {
    // Ignore storage quota errors in workspace cache.
  }
}

export function upsertTrackedCompanyCommission(
  entries: TrackedCompanyCommissionEntry[],
  next: TrackedCompanyCommissionEntry,
): TrackedCompanyCommissionEntry[] {
  const existingIdx = entries.findIndex((item) => item.id.toLowerCase() === next.id.toLowerCase());
  if (existingIdx === -1) {
    return [next, ...entries];
  }
  const existing = entries[existingIdx];
  if (!existing) {
    return [next, ...entries];
  }
  // Only an audit placeholder (status "Unsynced") must not overwrite a known status. An entry that
  // was first recovered from the audit log keeps source "audit_recovery" after the user acts on it,
  // so the source alone must not block the live status the server just returned (Reversed, Paid...).
  const nextIsAudit = String(next.status || "").trim().toLowerCase() === "unsynced";
  const existingHasRealStatus =
    Boolean(existing.status) && existing.status.toLowerCase() !== "unsynced";
  const preserveExistingType =
    next.transaction_type === "Commission" &&
    existing.transaction_type &&
    existing.transaction_type !== "Commission";

  const merged: TrackedCompanyCommissionEntry = {
    ...existing,
    ...next,
    id: existing.id,
    agency_id: next.agency_id || existing.agency_id || null,
    agency_name: next.agency_name || existing.agency_name || null,
    connection_id: next.connection_id || existing.connection_id || null,
    booking_id: next.booking_id || existing.booking_id || null,
    booking_reference: next.booking_reference || existing.booking_reference || null,
    rental_agreement_id: next.rental_agreement_id || existing.rental_agreement_id || null,
    transaction_type: preserveExistingType ? existing.transaction_type : next.transaction_type,
    status: nextIsAudit && existingHasRealStatus ? existing.status : next.status,
    source: existing.source === "workspace_created" && nextIsAudit ? "workspace_created" : (next.source || existing.source),
    updated_at: next.updated_at || new Date().toISOString(),
  };
  const copy = [...entries];
  copy[existingIdx] = merged;
  return copy;
}

/** One commission entry as listed by `GET /api/v1/company/commissions/summary` (`items[]`). */
export interface ServerCompanyCommissionItem {
  id: string;
  agency_id?: string | null;
  connection_id?: string | null;
  booking_id?: string | null;
  rental_agreement_id?: string | null;
  payer?: string | null;
  transaction_type?: string | null;
  transaction_value?: string | number | null;
  commission_structure?: string | null;
  commission_rate_or_value?: string | number | null;
  gross_commission?: string | number | null;
  tax_deduction?: string | number | null;
  other_deductions?: string | number | null;
  net_payable: string | number;
  status: string;
  payout_reference?: string | null;
  approved_at?: string | null;
  paid_at?: string | null;
  notes?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

/**
 * When the server lists the company's commission entries, that list is the ledger: its status,
 * amounts and links win over anything cached in this browser, and cached entries the server no
 * longer returns are dropped (deleted, or recorded under another workspace). The cache only adds
 * display details the server does not send (property title, client name, payment method...).
 * Customer-side brokerage is never the company's to approve or pay, so it is left out.
 * Without a server list (`items` missing), the entries are returned unchanged.
 */
export function reconcileTrackedCommissionsWithServer(
  entries: TrackedCompanyCommissionEntry[],
  items: ServerCompanyCommissionItem[] | null | undefined,
): TrackedCompanyCommissionEntry[] {
  if (!Array.isArray(items)) return entries;
  const cachedById = new Map(entries.map((e) => [e.id.toLowerCase(), e] as const));
  const seen = new Set<string>();
  const result: TrackedCompanyCommissionEntry[] = [];
  for (const item of items) {
    const id = String(item?.id || "").trim();
    if (!id || seen.has(id.toLowerCase())) continue;
    if (String(item.payer || "").trim().toLowerCase() === "customer") continue;
    seen.add(id.toLowerCase());
    const cached = cachedById.get(id.toLowerCase());
    const nowIso = new Date().toISOString();
    result.push({
      ...(cached || {}),
      id,
      connection_id: item.connection_id ?? cached?.connection_id ?? null,
      agency_id: item.agency_id ?? cached?.agency_id ?? null,
      booking_id: item.booking_id ?? cached?.booking_id ?? null,
      rental_agreement_id: item.rental_agreement_id ?? cached?.rental_agreement_id ?? null,
      payer: item.payer || cached?.payer || "company",
      transaction_type:
        item.transaction_type ||
        (cached?.transaction_type && cached.transaction_type !== "Commission" ? cached.transaction_type : "") ||
        "Commission",
      structure: item.commission_structure ?? cached?.structure ?? null,
      rate_or_value: item.commission_rate_or_value ?? cached?.rate_or_value ?? null,
      transaction_value: item.transaction_value ?? cached?.transaction_value ?? null,
      gross_commission: String(item.gross_commission ?? cached?.gross_commission ?? item.net_payable ?? "0"),
      tax_deduction: item.tax_deduction ?? cached?.tax_deduction ?? null,
      other_deductions: item.other_deductions ?? cached?.other_deductions ?? null,
      net_payable: String(item.net_payable ?? "0"),
      status: String(item.status || cached?.status || "Unsynced"),
      payout_reference: item.payout_reference ?? cached?.payout_reference ?? null,
      approved_at: item.approved_at ?? cached?.approved_at ?? null,
      paid_at: item.paid_at ?? cached?.paid_at ?? null,
      notes: item.notes ?? cached?.notes ?? null,
      created_at: item.created_at || cached?.created_at || nowIso,
      updated_at: item.updated_at || cached?.updated_at || nowIso,
      source: "workspace_created",
    });
  }
  return sortTrackedCommissionsNewestFirst(result);
}

export function checkDuplicateCommissionForBooking(
  entries: TrackedCompanyCommissionEntry[],
  bookingId: string | null | undefined,
  rentalAgreementId?: string | null | undefined,
): TrackedCompanyCommissionEntry | null {
  const cleanBooking = String(bookingId || "").trim();
  const cleanRental = String(rentalAgreementId || "").trim();
  if (!cleanBooking && !cleanRental) return null;

  return (
    entries.find((entry) => {
      const st = String(entry.status || "").trim().toLowerCase();
      if (st === "reversed") return false;
      if (cleanBooking && entry.booking_id === cleanBooking) return true;
      if (cleanRental && entry.rental_agreement_id === cleanRental) return true;
      return false;
    }) || null
  );
}

/**
 * Parse backend timestamps reliably as UTC when no explicit timezone offset is present,
 * including strings with trailing " UTC" or space separators.
 */
export function parseAgencyUtcTimestamp(value?: string | null): Date | null {
  if (!value) return null;
  let cleaned = String(value).trim();
  if (!cleaned) return null;

  const hadExplicitUtcWord = /\s+(?:UTC|GMT)$/i.test(cleaned);
  cleaned = cleaned.replace(/\s+(?:UTC|GMT)$/i, "").trim();
  if (/^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}/.test(cleaned)) {
    cleaned = cleaned.replace(/\s+/, "T");
  }

  const hasZone = /([zZ]|[+-]\d{2}:?\d{2})$/.test(cleaned);
  const isoCandidate = hasZone ? cleaned : `${cleaned}Z`;
  const parsed = new Date(isoCandidate);
  if (!Number.isNaN(parsed.getTime())) {
    return parsed;
  }
  if (!hadExplicitUtcWord) {
    const fallback = new Date(cleaned);
    if (!Number.isNaN(fallback.getTime())) return fallback;
  }
  return null;
}

function getIstDateTimeParts(date: Date): {
  day: string;
  month: string;
  year: string;
  hour: string;
  minute: string;
  period: string;
  dateKey: string;
} {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata",
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  }).formatToParts(date);

  const pick = (type: string) => parts.find((p) => p.type === type)?.value || "";
  const keyParts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(date);

  const rawHour = pick("hour");
  const hour = rawHour === "0" ? "12" : rawHour;
  return {
    day: pick("day"),
    month: pick("month"),
    year: pick("year"),
    hour,
    minute: pick("minute"),
    period: pick("dayPeriod").toUpperCase() || "AM",
    dateKey: keyParts,
  };
}

/**
 * Format timestamp in IST, e.g. "1 Dec 2026, 4:00 PM" or with explicit "IST".
 */
export function formatIstDateTime(
  value?: string | null,
  options?: { includeYear?: boolean; includeZone?: boolean }
): string {
  const parsed = parseAgencyUtcTimestamp(value);
  if (!parsed) return value ? String(value) : "—";
  const p = getIstDateTimeParts(parsed);
  const includeYear = options?.includeYear !== false;
  const datePart = includeYear ? `${p.day} ${p.month} ${p.year}` : `${p.day} ${p.month}`;
  const timePart = `${p.hour}:${p.minute} ${p.period}${options?.includeZone ? " IST" : ""}`;
  return `${datePart}, ${timePart}`;
}

export function formatNotificationCompactTimeIst(value?: string | null): string {
  const parsed = parseAgencyUtcTimestamp(value);
  if (!parsed) return value ? String(value) : "—";
  const p = getIstDateTimeParts(parsed);
  return `${p.day} ${p.month}, ${p.hour}:${p.minute} ${p.period} IST`;
}

/**
 * Format site visit start & end times in the user's IST timezone consistently,
 * preventing mixed UTC/local parsing from displaying an end time earlier than start.
 */
export function formatSiteVisitTimeWindow(
  start?: string | null,
  end?: string | null
): {
  label: string;
  dateLabel: string;
  timeRangeLabel: string;
  hasTimeInversionWarning: boolean;
} {
  const startDate = parseAgencyUtcTimestamp(start);
  const endDate = parseAgencyUtcTimestamp(end);

  if (!startDate) {
    return {
      label: "Date & time TBD",
      dateLabel: "Date TBD",
      timeRangeLabel: "Time TBD",
      hasTimeInversionWarning: false,
    };
  }

  const sp = getIstDateTimeParts(startDate);
  const startDateStr = `${sp.day} ${sp.month} ${sp.year}`;
  const startTimeStr = `${sp.hour}:${sp.minute} ${sp.period}`;

  if (!endDate) {
    return {
      label: `${startDateStr}, ${startTimeStr} IST`,
      dateLabel: startDateStr,
      timeRangeLabel: `${startTimeStr} IST`,
      hasTimeInversionWarning: false,
    };
  }

  const ep = getIstDateTimeParts(endDate);
  const endTimeStr = `${ep.hour}:${ep.minute} ${ep.period}`;
  const hasTimeInversionWarning = endDate.getTime() < startDate.getTime();

  if (sp.dateKey === ep.dateKey && !hasTimeInversionWarning) {
    return {
      label: `${startDateStr}, ${startTimeStr} – ${endTimeStr}`,
      dateLabel: startDateStr,
      timeRangeLabel: `${startTimeStr} – ${endTimeStr} IST`,
      hasTimeInversionWarning: false,
    };
  }

  const endDateStr = `${ep.day} ${ep.month} ${ep.year}`;
  return {
    label: `${startDateStr}, ${startTimeStr} – ${endDateStr}, ${endTimeStr}`,
    dateLabel: startDateStr,
    timeRangeLabel: `${startTimeStr} – ${endDateStr}, ${endTimeStr} IST`,
    hasTimeInversionWarning,
  };
}

export interface CombinedVisitStatusDisplay {
  key:
  | "completed"
  | "pending_approval"
  | "approved_scheduled"
  | "rescheduled"
  | "rejected"
  | "cancelled"
  | "no-show";
  label: string;
  badgeClass: string;
  tooltip: string;
  helperText: string;
}

/**
 * Reconcile visit execution status and company approval status into one clear,
 * non-contradictory display badge with an explanatory tooltip (without mutating backend logic).
 */
export function resolveCombinedVisitStatus(params: {
  status?: string | null;
  approvalStatus?: string | null;
  ownListing?: boolean;
}): CombinedVisitStatusDisplay {
  const visitLower = String(params.status || "Scheduled").trim().toLowerCase();
  // Own listings are confirmed by the agency's own team, so no listing company is involved.
  if (params.ownListing) {
    if (visitLower === "requested") {
      return {
        key: "pending_approval",
        label: "Awaiting Team Confirmation",
        badgeClass: "pending",
        tooltip: "Your team confirms or reschedules this request in CRM Workspace, under Site Visits.",
        helperText: "Waiting for your team to confirm.",
      };
    }
    if (visitLower === "scheduled") {
      return {
        key: "approved_scheduled",
        label: "Confirmed",
        badgeClass: "info",
        tooltip: "Your team confirmed this time. Conduct the visit and record the outcome afterwards.",
        helperText: "Confirmed by your team.",
      };
    }
    if (visitLower === "completed") {
      return {
        key: "completed",
        label: "Completed",
        badgeClass: "active",
        tooltip: "The site visit was marked Completed.",
        helperText: "Walkthrough completed.",
      };
    }
    // Rescheduled, cancelled and no-show read the same for any listing.
    return resolveCombinedVisitStatus({ status: params.status });
  }
  const approvalLower = String(params.approvalStatus || "Pending Approval").trim().toLowerCase();

  if (visitLower === "completed") {
    if (approvalLower === "approved") {
      return {
        key: "completed",
        label: "Approved & Completed",
        badgeClass: "active",
        tooltip:
          "The listing company approved this site visit and the agency confirmed the walkthrough is Completed. Ready to proceed to booking.",
        helperText: "Walkthrough completed after approval. Ready for booking.",
      };
    }
    if (approvalLower === "pending" || approvalLower === "pending approval" || !approvalLower) {
      return {
        key: "completed",
        label: "Completed (Approval Unsynced)",
        badgeClass: "active",
        tooltip:
          "Walkthrough was marked Completed in the site visit log while the listing company's separate approval flag remained Pending. Proceed to booking if authorized.",
        helperText: "Walkthrough completed; company approval flag not separately updated.",
      };
    }
    return {
      key: "completed",
      label: "Completed",
      badgeClass: "active",
      tooltip: "Site visit walkthrough was marked Completed. Eligible to proceed to booking.",
      helperText: "Walkthrough confirmed Completed. Ready for booking.",
    };
  }

  if (approvalLower === "rejected" || visitLower === "rejected") {
    return {
      key: "rejected",
      label: "Declined by Company",
      badgeClass: "rejected",
      tooltip: "The listing company declined this site visit request. Booking cannot be initiated from a declined visit.",
      helperText: "Visit request was declined by the company.",
    };
  }

  if (visitLower === "cancelled") {
    return {
      key: "cancelled",
      label: "Cancelled",
      badgeClass: "rejected",
      tooltip: "This site visit was cancelled before the walkthrough was completed.",
      helperText: "Visit was cancelled.",
    };
  }

  if (visitLower === "no-show") {
    return {
      key: "no-show",
      label: "No-Show",
      badgeClass: "rejected",
      tooltip: "Client did not attend the scheduled site visit.",
      helperText: "Client marked as No-Show.",
    };
  }

  if (approvalLower === "rescheduled" || visitLower === "rescheduled") {
    return {
      key: "rescheduled",
      label: "Rescheduled",
      badgeClass: "info",
      tooltip: "The visit schedule was updated. Review the new IST time window and confirm with your client before attending.",
      helperText: "Visit schedule updated; confirm slot with your client.",
    };
  }

  if (approvalLower === "approved") {
    return {
      key: "approved_scheduled",
      label: "Approved · Scheduled",
      badgeClass: "info",
      tooltip: "Listing company approved this walkthrough time slot. Conduct the visit and mark it Completed afterwards.",
      helperText: "Approved by company. Conduct walkthrough, then complete visit.",
    };
  }

  return {
    key: "pending_approval",
    label: "Pending Company Approval",
    badgeClass: "pending",
    tooltip: "Site visit request sent to the listing company. Waiting for their approval or reschedule decision.",
    helperText: "Waiting for listing company approval.",
  };
}

export function prefixRejectionReason(note?: string | null): string {
  const clean = String(note || "").trim();
  if (!clean) return "";
  if (/^reason:\s*/i.test(clean)) {
    return `Reason: ${clean.replace(/^reason:\s*/i, "").trim()}`;
  }
  if (/^(?:rejection|cancellation|decline)\s+reason:\s*/i.test(clean)) {
    return `Reason: ${clean.replace(/^(?:rejection|cancellation|decline)\s+reason:\s*/i, "").trim()}`;
  }
  return `Reason: ${clean}`;
}

/**
 * Reformat raw ISO UTC timestamps inside backend messages into human-readable IST
 * (e.g. "until 2026-12-03T11:02:34.562738 UTC" -> "until 3 Dec, 4:32 PM IST"),
 * and prefix rejection notes with "Reason:".
 */
export function formatNotificationMessage(
  message?: string | null,
  options?: { eventType?: string | null; rejectionReason?: string | null }
): { text: string; reasonLine: string | null } {
  const raw = String(message || "");
  const isoPattern =
    /\b(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)(?:\s*(?:UTC|GMT))?\b/gi;

  const replaceIso = (input: string) =>
    input.replace(isoPattern, (fullMatch, isoGroup: string) => {
      const hasUtcTag = /\b(?:UTC|GMT)$/i.test(fullMatch);
      const parsed = parseAgencyUtcTimestamp(hasUtcTag && !/([zZ]|[+-]\d{2}:?\d{2})$/.test(isoGroup) ? `${isoGroup}Z` : fullMatch);
      if (!parsed) return fullMatch;
      return formatNotificationCompactTimeIst(parsed.toISOString());
    });

  let formattedText = replaceIso(raw).trim();
  const evtLower = String(options?.eventType || "").toLowerCase();
  const isRejectionEvent =
    evtLower.includes("reject") || evtLower.includes("declin") || evtLower.includes("reversed");

  const formattedExtraReason = options?.rejectionReason
    ? prefixRejectionReason(replaceIso(String(options.rejectionReason)))
    : null;

  if (isRejectionEvent && formattedText && !formattedExtraReason) {
    if (/^reason:\s*/i.test(formattedText) || /^(?:rejection|cancellation|decline)\s+reason:\s*/i.test(formattedText)) {
      formattedText = prefixRejectionReason(formattedText);
    } else if (/:\s+/.test(formattedText) && /^(?:declined|rejected|reversed|cancelled)/i.test(formattedText)) {
      const idx = formattedText.indexOf(":");
      const head = formattedText.slice(0, idx).trim();
      const body = formattedText.slice(idx + 1).trim();
      return {
        text: head,
        reasonLine: body ? prefixRejectionReason(body) : null,
      };
    } else {
      formattedText = prefixRejectionReason(formattedText);
    }
  }

  return {
    text: formattedText,
    reasonLine: formattedExtraReason,
  };
}

export type NotificationDayGroupLabel = "Today" | "Yesterday" | "Earlier";

export interface GroupedNotificationsBucket {
  label: NotificationDayGroupLabel;
  items: AgencyNotificationItem[];
}

export function groupNotificationsByDay(
  notifications: AgencyNotificationItem[],
  nowMs: number = Date.now()
): GroupedNotificationsBucket[] {
  const istKey = (d: Date) =>
    new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Kolkata",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(d);

  const todayDate = new Date(nowMs);
  const yesterdayDate = new Date(nowMs - 24 * 60 * 60 * 1000);
  const todayKey = istKey(todayDate);
  const yesterdayKey = istKey(yesterdayDate);

  const todayItems: AgencyNotificationItem[] = [];
  const yesterdayItems: AgencyNotificationItem[] = [];
  const earlierItems: AgencyNotificationItem[] = [];

  for (const item of notifications) {
    const parsed = parseAgencyUtcTimestamp(item.created_at);
    if (!parsed) {
      earlierItems.push(item);
      continue;
    }
    const key = istKey(parsed);
    if (key === todayKey) {
      todayItems.push(item);
    } else if (key === yesterdayKey) {
      yesterdayItems.push(item);
    } else {
      earlierItems.push(item);
    }
  }

  const buckets: GroupedNotificationsBucket[] = [];
  if (todayItems.length > 0) buckets.push({ label: "Today", items: todayItems });
  if (yesterdayItems.length > 0) buckets.push({ label: "Yesterday", items: yesterdayItems });
  if (earlierItems.length > 0) buckets.push({ label: "Earlier", items: earlierItems });
  return buckets;
}

export interface NotificationDestination {
  pathname: string;
  state?: Record<string, unknown>;
  actionLabel: string;
}

export function resolveNotificationDestination(
  notification: AgencyNotificationItem
): NotificationDestination {
  const evt = String(notification.event_type || "").toLowerCase();
  const payload = notification.payload || {};

  if (evt.includes("commission")) {
    return { pathname: "/agency/commissions", actionLabel: "View Commissions →" };
  }
  if (
    evt.includes("booking") ||
    evt.includes("payment") ||
    evt.includes("agreement") ||
    evt === "property_held" ||
    evt === "property_booked"
  ) {
    return {
      pathname: "/agency/bookings",
      state: {
        focusBookingId:
          typeof payload.booking_id === "string" ? payload.booking_id : undefined,
        focusRequestId:
          typeof payload.booking_request_id === "string"
            ? payload.booking_request_id
            : typeof payload.request_id === "string"
              ? payload.request_id
              : undefined,
      },
      actionLabel: "View Booking →",
    };
  }
  if (evt.includes("site_visit") || evt.includes("visit")) {
    return { pathname: "/agency/site-visits", actionLabel: "View Site Visits →" };
  }
  if (evt.includes("offer") || evt.includes("counter")) {
    return { pathname: "/agency/offers", actionLabel: "View Property Offers →" };
  }
  if (evt.includes("connection") || evt.includes("invite") || evt.includes("activate")) {
    return { pathname: "/agency/connections", actionLabel: "View Connections →" };
  }
  if (notification.property_id || evt.includes("property")) {
    return {
      pathname: "/agency/properties",
      state: notification.property_id ? { focusPropertyId: notification.property_id } : undefined,
      actionLabel: "View Shared Properties →",
    };
  }
  return { pathname: "/agency/dashboard", actionLabel: "Open Dashboard →" };
}
