import {
  AGENCY_INSTALLMENT_EMPTY_MESSAGE,
  assessSiteVisitConflict,
  buildAgencyInstallmentScheduleView,
  calculateAgencyCommissionPreview,
  canCompanyTransitionCommission,
  checkDuplicateCommissionForBooking,
  extractApprovedTokenNotifications,
  extractConflictCommissionStatus,
  formatApprovedTokenNotificationMessage,
  formatCommissionPaymentNotes,
  formatCommissionRuleSummary,
  formatDedupedLocation,
  formatInrCurrency,
  formatNotificationCompactTimeIst,
  formatNotificationMessage,
  formatSiteVisitTimeWindow,
  getBadgeToneClass,
  getCommissionBadgeToneClass,
  getInstallmentStatusBadgeClass,
  groupNotificationsByDay,
  isMarkPaidRequiresApprovalError,
  isValidCalendarIsoDate,
  isValidUuid,
  mapCommissionStatusLabel,
  mapTransactionStatusDisplayLabel,
  matchAgencyCommissionNotification,
  matchesCommissionStatusFilter,
  parseCommissionAuditLogEntry,
  parseCommissionPaymentNotes,
  parseCompanyBookingNotificationAmounts,
  reconcileTrackedBookingsWithBackend,
  resolveAgencyBookingDisplayStatus,
  resolveAgreementCommissionRule,
  resolveCombinedVisitStatus,
  resolveCommissionApprovalAndPaymentStates,
  resolveCommissionLookupId,
  resolveNotificationDestination,
  resolveConnectionAgreementDisplayStatus,
  resolveSaleAgreementDisplayStatus,
  resolveSalePaymentProgressSummary,
  resolveSaleTokenDisplayState,
  roundMoney2,
  sortTrackedCommissionsNewestFirst,
  sortVisitsFirstComeFirstServed,
  summarizeInstallmentPlanMetrics,
  upsertTrackedCompanyCommission,
  reconcileTrackedCommissionsWithServer,
  formatWorkflowApiError,
  validateCommissionPaymentSubmission,
  validateSelectedInstallmentPayment,
  validateTokenPaymentSubmission,
  type TrackedAgencyBookingRequest,
  type TrackedCompanyCommissionEntry,
} from "./agencyCollaborationView";
import type { SiteVisit } from "../types/siteVisit";
import type { Property } from "../types/property";
import type { CollectionSummary, PaymentPlan, PaymentPlanInstallment } from "../types/paymentPlan";

function assertEqual<T>(actual: T, expected: T, msg?: string): void {
  if (actual !== expected) {
    throw new Error(
      `Assertion failed: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}. ${msg || ""}`
    );
  }
}

function assert(cond: boolean, msg: string): void {
  if (!cond) {
    throw new Error(`Assertion failed: ${msg}`);
  }
}

function makeVisit(overrides: Partial<SiteVisit> & { id: string }): SiteVisit {
  const { id, ...rest } = overrides;
  return {
    id,
    tenant_id: "tenant-1",
    property_match_id: "match-1",
    assigned_to: "agent-1",
    scheduled_start: "2026-12-10T10:00:00Z",
    scheduled_end: "2026-12-10T11:00:00Z",
    status: "Scheduled",
    follow_up_required: false,
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
    ...rest,
  };
}

function makeProperty(overrides?: Partial<Property>): Property {
  return {
    id: "prop-1",
    tenant_id: "tenant-1",
    name: "Sunset Villa 4B",
    property_type: "Villa",
    listing_type: "Sale",
    address: "Jubilee Hills",
    city: "Hyderabad",
    state: "Telangana",
    country: "India",
    price: 15000000,
    currency: "INR",
    area_unit: "sqft",
    furnishing: "Unfurnished",
    status: "Available",
    created_at: "2026-11-01T00:00:00Z",
    updated_at: "2026-11-01T00:00:00Z",
    ...overrides,
  };
}

function makeTrackedBooking(
  overrides?: Partial<TrackedAgencyBookingRequest>
): TrackedAgencyBookingRequest {
  return {
    id: "req-1",
    kind: "Sale",
    propertyId: "prop-1",
    propertyName: "Sunset Villa 4B",
    propertyLocation: "Hyderabad",
    connectionId: "conn-1",
    leadId: "lead-1",
    leadName: "Aarav Rao",
    amount: "15000000",
    bookingTokenAmount: "500000",
    status: "Approved",
    agreementStatus: "Signed",
    paymentStatus: "Token Payment Pending",
    submittedAt: "2026-12-01T09:00:00Z",
    updatedAt: "2026-12-01T09:30:00Z",
    ...overrides,
  };
}

function runTests() {
  // 1. First-Come-First-Served chronological sorting uses backend created_at, not scheduled_start
  const visitEarlyRequestLaterSlot = makeVisit({
    id: "visit-b",
    created_at: "2026-12-01T08:00:00Z",
    scheduled_start: "2026-12-12T15:00:00Z",
  });
  const visitLateRequestEarlierSlot = makeVisit({
    id: "visit-a",
    created_at: "2026-12-01T09:15:00Z",
    scheduled_start: "2026-12-10T09:00:00Z",
  });
  const sorted = sortVisitsFirstComeFirstServed([
    visitLateRequestEarlierSlot,
    visitEarlyRequestLaterSlot,
  ]);
  assertEqual(sorted[0]!.id, "visit-b", "Earlier created_at must rank #1 in FCFS");
  assertEqual(sorted[1]!.id, "visit-a", "Later created_at must rank #2 in FCFS");

  // 2. FCFS rank & overlapping slot conflict assessment
  const overlap1 = makeVisit({
    id: "v-1",
    property_match_id: "",
    assigned_to: null,
    scheduled_start: "2026-12-10T10:00:00Z",
    scheduled_end: "2026-12-10T11:00:00Z",
    created_at: "2026-12-01T08:00:00Z",
    status: "Requested",
  });
  const overlap2 = makeVisit({
    id: "v-2",
    property_match_id: "",
    assigned_to: null,
    scheduled_start: "2026-12-10T10:30:00Z",
    scheduled_end: "2026-12-10T11:30:00Z",
    created_at: "2026-12-01T08:05:00Z",
    status: "Requested",
  });
  const otherPropertySameSlot = makeVisit({
    id: "v-3",
    property_match_id: "",
    assigned_to: null,
    scheduled_start: "2026-12-10T10:00:00Z",
    scheduled_end: "2026-12-10T11:00:00Z",
    created_at: "2026-12-01T07:50:00Z",
    status: "Scheduled",
  });
  const propLookup = (id: string) => (id === "v-3" ? "prop-other" : "prop-1");

  const firstAssess = assessSiteVisitConflict({
    allVisits: [overlap1, overlap2, otherPropertySameSlot],
    targetVisit: overlap1,
    resolvedProperty: makeProperty({ id: "prop-1", status: "Reserved" }),
    propertyIdLookup: propLookup,
  });
  assertEqual(firstAssess.fcfsRank, 1, "First request for prop-1 gets FCFS #1");
  assertEqual(firstAssess.hasEarlierRequestForSameSlot, false, "First request has no earlier overlapping request");
  assert(firstAssess.conflictingVisitIds.includes("v-2"), "Should flag overlapping v-2 on prop-1");
  assert(!firstAssess.conflictingVisitIds.includes("v-3"), "Must not flag unrelated prop-other");
  assertEqual(firstAssess.propertyUnavailable, true, "Reserved property triggers unavailability warning");
  assertEqual(firstAssess.propertyStatus, "Reserved");

  const secondAssess = assessSiteVisitConflict({
    allVisits: [overlap1, overlap2, otherPropertySameSlot],
    targetVisit: overlap2,
    resolvedProperty: makeProperty({ id: "prop-1", status: "Available" }),
    propertyIdLookup: propLookup,
  });
  assertEqual(secondAssess.fcfsRank, 2, "Second request for prop-1 gets FCFS #2");
  assertEqual(secondAssess.hasEarlierRequestForSameSlot, true, "Second overlapping request sees earlier v-1");
  assert(secondAssess.earlierRequestIds.includes("v-1"), "Earlier request ID list contains v-1");
  assertEqual(secondAssess.propertyUnavailable, false);

  // 3. Booking & token payment status display mapping (backend-supported states only)
  assertEqual(resolveAgencyBookingDisplayStatus("Requested"), "Pending Approval");
  assertEqual(resolveAgencyBookingDisplayStatus("Approved", "Token Payment Pending"), "Token Payment Pending");
  assertEqual(resolveAgencyBookingDisplayStatus("Approved", "Under Verification"), "Approved · Under Verification");
  assertEqual(resolveAgencyBookingDisplayStatus("Approved", "Failed"), "Approved · Payment Failed");
  assertEqual(resolveAgencyBookingDisplayStatus("Approved", "Token Paid"), "Approved · Token Verified");
  assertEqual(resolveAgencyBookingDisplayStatus("Confirmed"), "Booking Confirmed");
  assertEqual(resolveAgencyBookingDisplayStatus("Confirmed", "Fully Paid"), "Completed · Fully Paid");
  assertEqual(resolveAgencyBookingDisplayStatus("Rejected"), "Rejected");

  // 4. Agreement display status mapping (Sale + Connection Partnership)
  assertEqual(resolveSaleAgreementDisplayStatus(undefined), "Agreement Pending");
  assertEqual(resolveSaleAgreementDisplayStatus("Prepared"), "Agreement Generated");
  assertEqual(resolveSaleAgreementDisplayStatus("Signed"), "Signed");
  assertEqual(resolveSaleAgreementDisplayStatus("Rejected"), "Agreement Rejected");

  assertEqual(
    resolveConnectionAgreementDisplayStatus({
      status: "Proposed",
      company_signed: true,
      agency_signed: false,
    }),
    "Awaiting Agency Signature"
  );
  assertEqual(
    resolveConnectionAgreementDisplayStatus({
      status: "Proposed",
      company_signed: false,
      agency_signed: true,
    }),
    "Awaiting Tenant Signature"
  );
  assertEqual(
    resolveConnectionAgreementDisplayStatus({
      status: "Accepted",
      company_signed: true,
      agency_signed: true,
    }),
    "Agreement Completed"
  );

  // 5. Token payment validation & duplicate UTR protection
  const reqPendingApproval = makeTrackedBooking({ status: "Requested" });
  assertEqual(
    validateTokenPaymentSubmission({
      request: reqPendingApproval,
      amount: "500000",
      reference: "UTR123456",
    }).ok,
    false,
    "Cannot submit payment before company approves booking request"
  );

  const reqApproved = makeTrackedBooking({ status: "Approved" });
  assertEqual(
    validateTokenPaymentSubmission({
      request: reqApproved,
      amount: "0",
      reference: "UTR123456",
    }).ok,
    false,
    "Zero amount must fail validation"
  );
  assertEqual(
    validateTokenPaymentSubmission({
      request: reqApproved,
      amount: "500000",
      reference: "12",
    }).ok,
    false,
    "Short UTR < 3 chars must fail validation"
  );
  assertEqual(
    validateTokenPaymentSubmission({
      request: reqApproved,
      amount: "500000",
      reference: "utr-dup-01",
      existingTransactions: [
        {
          id: "pay-1",
          amount: "500000",
          payment_method: "UPI",
          transaction_reference: "UTR-DUP-01",
          status: "Pending",
          verified_at: null,
        },
      ],
    }).ok,
    false,
    "Duplicate non-rejected UTR reference must be blocked"
  );

  const resubmissionAfterReject = validateTokenPaymentSubmission({
    request: reqApproved,
    amount: "500000",
    reference: "UTR-RETRY-02",
    existingTransactions: [
      {
        id: "pay-2",
        amount: "500000",
        payment_method: "UPI",
        transaction_reference: "UTR-RETRY-02",
        status: "Rejected",
        verified_at: null,
      },
    ],
  });
  assertEqual(
    resubmissionAfterReject.ok,
    true,
    "Retry should be allowed if previous reference attempt was Rejected"
  );

  // 6. Company-controlled booking token resolution & reconciliation (zero 10% fallback)
  const provisionalReq = makeTrackedBooking({
    id: "req-provisional",
    status: "Requested",
    amount: "7900000",
    provisionalBookingAmount: "150000",
    bookingTokenAmount: undefined,
    isTokenCompanyConfirmed: false,
  });
  const pendingTokenState = resolveSaleTokenDisplayState(provisionalReq, undefined);
  assertEqual(pendingTokenState.isConfirmed, false, "Provisional request token must not be marked company-confirmed");
  assertEqual(pendingTokenState.confirmedAmount, null, "No confirmed token or 10% fallback while Pending Approval");
  assertEqual(pendingTokenState.provisionalAmount, "150000");
  assertEqual(pendingTokenState.label, "Pending Company Confirmation");

  const approvedWithoutSummaryState = resolveSaleTokenDisplayState(
    makeTrackedBooking({
      id: "req-approved-no-summary",
      status: "Approved",
      amount: "7900000",
      provisionalBookingAmount: "150000",
      bookingTokenAmount: undefined,
      isTokenCompanyConfirmed: false,
    }),
    undefined
  );
  assertEqual(
    approvedWithoutSummaryState.isConfirmed,
    false,
    "Approved request without payment-summary or company sync must show pending state instead of estimating 10%"
  );
  assertEqual(approvedWithoutSummaryState.confirmedAmount, null);

  const summaryMap = new Map([
    [
      "booking-uuid-1",
      {
        booking_id: "booking-uuid-1",
        booking_status: "Pending",
        agreed_price: "7800000",
        booking_amount: "450000",
        net_verified_paid: "0",
        under_verification_amount: "0",
        outstanding_balance: "7800000",
        payments: [],
      },
    ],
  ]);
  const reconciled = reconcileTrackedBookingsWithBackend(
    [provisionalReq],
    [
      {
        id: "notif-held-1",
        connection_id: "conn-1",
        property_id: "prop-1",
        event_type: "property_held",
        title: "Property held",
        message: "Temporary hold created",
        payload: { booking_id: "booking-uuid-1" },
        is_read: false,
        created_at: "2026-12-01T10:00:00Z",
      },
    ],
    summaryMap
  );
  assertEqual(reconciled.changed, true);
  assertEqual(reconciled.bookings[0]!.confirmedBookingId, "booking-uuid-1");
  assertEqual(reconciled.bookings[0]!.bookingTokenAmount, "450000");
  assertEqual(reconciled.bookings[0]!.provisionalBookingAmount, "150000");
  assertEqual(reconciled.bookings[0]!.isTokenCompanyConfirmed, true);

  const confirmedTokenState = resolveSaleTokenDisplayState(
    reconciled.bookings[0]!,
    summaryMap.get("booking-uuid-1")
  );
  assertEqual(confirmedTokenState.isConfirmed, true);
  assertEqual(confirmedTokenState.confirmedAmount, "450000");
  assertEqual(confirmedTokenState.label, "Company Confirmed");

  const parsedMsg = parseCompanyBookingNotificationAmounts(
    "Agency submitted a Sale booking request for Rajesh (Price: 7900000, Token: 150000)."
  );
  assertEqual(parsedMsg.proposedPrice, "7900000");
  assertEqual(parsedMsg.provisionalToken, "150000");
  assertEqual(parseCompanyBookingNotificationAmounts("No amounts here").proposedPrice, undefined);

  // 7. Remaining Property Balance & Payment Progress Scenarios (1-4)
  assertEqual(formatInrCurrency(7900000), "₹79,00,000");
  assertEqual(formatInrCurrency(100000), "₹1,00,000");
  assertEqual(formatInrCurrency(7800000), "₹78,00,000");
  assertEqual(formatInrCurrency(0), "₹0");

  // Scenario 1: Property ₹79,00,000 | Token Paid ₹1,00,000 | Expected Remaining ₹78,00,000
  const s1Summary = {
    booking_id: "b-s1",
    booking_status: "Pending",
    agreed_price: "7900000",
    booking_amount: "100000",
    net_verified_paid: "100000",
    under_verification_amount: "0",
    outstanding_balance: "7800000",
    payments: [
      {
        id: "pay-s1",
        amount: "100000",
        payment_method: "Bank Transfer",
        transaction_reference: "UTR-S1-TOKEN",
        status: "Verified",
        verified_at: "2026-12-01T10:00:00Z",
      },
    ],
  };
  const s1Progress = resolveSalePaymentProgressSummary(
    makeTrackedBooking({
      id: "req-s1",
      amount: "7500000", // Proposed differed from confirmed agreed_price; must use agreed_price
      agreedPrice: "7900000",
      isTokenCompanyConfirmed: true,
      bookingTokenAmount: "100000",
    }),
    s1Summary
  );
  assertEqual(s1Progress.propertyPrice, 7900000);
  assertEqual(s1Progress.confirmedToken, 100000);
  assertEqual(s1Progress.totalPaid, 100000);
  assertEqual(s1Progress.additionalPaid, 0);
  assertEqual(s1Progress.remainingBalance, 7800000);
  assertEqual(s1Progress.tokenStatusLabel, "Token Paid");
  assertEqual(s1Progress.overallPaymentStatusLabel, "Token Paid");

  // Scenario 2: Property ₹79,00,000 | Token ₹1,00,000 + Additional Confirmed ₹9,00,000 | Remaining ₹69,00,000
  const s2Summary = {
    booking_id: "b-s2",
    booking_status: "Confirmed",
    agreed_price: "7900000",
    booking_amount: "100000",
    net_verified_paid: "1000000",
    under_verification_amount: "0",
    outstanding_balance: "6900000",
    payments: [
      {
        id: "pay-s2-1",
        amount: "100000",
        payment_method: "UPI",
        transaction_reference: "UTR-S2-1",
        status: "Verified",
        verified_at: "2026-12-01T10:00:00Z",
      },
      {
        id: "pay-s2-2",
        amount: "900000",
        payment_method: "RTGS",
        transaction_reference: "UTR-S2-2",
        status: "Verified",
        verified_at: "2026-12-01T11:00:00Z",
      },
      {
        id: "pay-s2-fail",
        amount: "500000",
        payment_method: "UPI",
        transaction_reference: "UTR-S2-FAIL",
        status: "Failed",
        verified_at: null,
      },
    ],
  };
  const s2Progress = resolveSalePaymentProgressSummary(
    makeTrackedBooking({ id: "req-s2", status: "Confirmed", isTokenCompanyConfirmed: true }),
    s2Summary
  );
  assertEqual(s2Progress.propertyPrice, 7900000);
  assertEqual(s2Progress.confirmedToken, 100000);
  assertEqual(s2Progress.totalPaid, 1000000);
  assertEqual(s2Progress.additionalPaid, 900000);
  assertEqual(s2Progress.remainingBalance, 6900000);
  assertEqual(s2Progress.tokenStatusLabel, "Token Paid");
  assertEqual(s2Progress.overallPaymentStatusLabel, "Partial Payment");
  assertEqual(s2Progress.verifiedCount, 2);
  assertEqual(s2Progress.failedOrRejectedCount, 1);

  // Scenario 3: Property ₹79,00,000 | Pending ₹1,00,000 | Expected Remaining ₹79,00,000 (not credited)
  const s3Summary = {
    booking_id: "b-s3",
    booking_status: "Pending",
    agreed_price: "7900000",
    booking_amount: "100000",
    net_verified_paid: "0",
    under_verification_amount: "100000",
    outstanding_balance: "7900000",
    payments: [
      {
        id: "pay-s3-1",
        amount: "100000",
        payment_method: "Bank Transfer",
        transaction_reference: "UTR-S3-PENDING",
        status: "Under Verification",
        verified_at: null,
      },
    ],
  };
  const s3Progress = resolveSalePaymentProgressSummary(
    makeTrackedBooking({ id: "req-s3", status: "Approved", isTokenCompanyConfirmed: true }),
    s3Summary
  );
  assertEqual(s3Progress.totalPaid, 0);
  assertEqual(s3Progress.underVerificationAmount, 100000);
  assertEqual(s3Progress.remainingBalance, 7900000);
  assertEqual(s3Progress.progressPercent, 0);
  assertEqual(s3Progress.tokenStatusLabel, "Under Verification");
  assertEqual(s3Progress.overallPaymentStatusLabel, "Payment in Progress");

  // Scenario 4: All payments completed -> Expected Remaining ₹0 (100%)
  const s4Summary = {
    booking_id: "b-s4",
    booking_status: "Completed",
    agreed_price: "7900000",
    booking_amount: "100000",
    net_verified_paid: "7900000",
    under_verification_amount: "0",
    outstanding_balance: "0",
    payments: [
      {
        id: "pay-s4-1",
        amount: "100000",
        payment_method: "UPI",
        transaction_reference: "UTR-S4-1",
        status: "Verified",
        verified_at: "2026-12-01T10:00:00Z",
      },
      {
        id: "pay-s4-2",
        amount: "7800000",
        payment_method: "RTGS",
        transaction_reference: "UTR-S4-2",
        status: "Verified",
        verified_at: "2026-12-01T12:00:00Z",
      },
    ],
  };
  const s4Progress = resolveSalePaymentProgressSummary(
    makeTrackedBooking({ id: "req-s4", status: "Completed", isTokenCompanyConfirmed: true }),
    s4Summary
  );
  assertEqual(s4Progress.totalPaid, 7900000);
  assertEqual(s4Progress.additionalPaid, 7800000);
  assertEqual(s4Progress.remainingBalance, 0);
  assertEqual(s4Progress.progressPercent, 100);
  assertEqual(s4Progress.overallPaymentStatusLabel, "Fully Paid");

  // Installment Plan & Status Display Tests
  assertEqual(mapTransactionStatusDisplayLabel("Verified"), "Verified · Credited");
  assertEqual(mapTransactionStatusDisplayLabel("Under Verification"), "Payment Under Verification");
  assertEqual(mapTransactionStatusDisplayLabel("Pending"), "Payment Submitted");
  assertEqual(mapTransactionStatusDisplayLabel("Rejected"), "Payment Rejected");
  assertEqual(mapTransactionStatusDisplayLabel("Failed"), "Payment Failed");
  assertEqual(getBadgeToneClass("Installment Paid"), "active");
  assertEqual(getBadgeToneClass("Verified · Credited"), "active");
  assertEqual(getBadgeToneClass("Payment Under Verification"), "pending");
  assertEqual(getBadgeToneClass("Installment Pending"), "pending");
  assertEqual(getBadgeToneClass("Payment Rejected"), "rejected");

  const emptyMetrics = summarizeInstallmentPlanMetrics(null, null);
  assertEqual(emptyMetrics.hasPlan, false);
  assertEqual(emptyMetrics.totalScheduled, 0);
  assertEqual(emptyMetrics.nextInstallment, null);

  const inst1: PaymentPlanInstallment = {
    id: "inst-1",
    sequence: 1,
    name: "Installment 1",
    amount: "1000000",
    due_date: "2027-01-15",
    status: "Paid",
    total_verified: "1000000",
    net_collected: "1000000",
    outstanding_balance: "0",
  };
  const inst2: PaymentPlanInstallment = {
    id: "inst-2",
    sequence: 2,
    name: "Installment 2",
    amount: "3400000",
    due_date: "2027-02-15",
    status: "Pending",
    total_verified: "0",
    net_collected: "0",
    outstanding_balance: "3400000",
  };
  const inst3: PaymentPlanInstallment = {
    id: "inst-3",
    sequence: 3,
    name: "Installment 3",
    amount: "3400000",
    due_date: "2027-03-15",
    status: "Pending",
    total_verified: "0",
    net_collected: "0",
    outstanding_balance: "3400000",
  };
  const inst2PendingVerification = {
    ...inst2,
    pending_amount: "500000",
    payable_amount: "2900000",
    payment_state: "Pending Verification",
  };
  const partialCollection: CollectionSummary = {
    booking_id: "b-s2",
    payment_preference: "Installments",
    agreed_price: "7900000",
    total_verified: "1100000",
    total_processed_refunds: "0",
    net_collected: "1100000",
    outstanding_balance: "6800000",
    pending_payments: "500000",
    installments: [inst1, inst2PendingVerification, inst3],
  };

  // Scenario: ₹79L property, ₹1L token + ₹10L verified installment -> ₹68L remaining; ₹5L pending verification doesn't reduce balance
  const withInFlightPlan: PaymentPlan = {
    id: "plan-1",
    tenant_id: "tenant-1",
    booking_id: "b-s2",
    total_amount: "7800000",
    status: "Active",
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T11:00:00Z",
    installments: [inst1, inst2PendingVerification, inst3],
  };
  const partialMetrics = summarizeInstallmentPlanMetrics(withInFlightPlan, partialCollection);
  assertEqual(partialMetrics.hasPlan, true);
  assertEqual(partialMetrics.totalScheduled, 3);
  assertEqual(partialMetrics.completedCount, 1);
  assertEqual(partialMetrics.pendingCount, 2);
  assertEqual(partialMetrics.inFlightCount, 1);
  assertEqual(partialMetrics.totalCollectedOnPlan, 1000000);
  assertEqual(partialMetrics.totalOutstandingOnPlan, 6800000);
  assertEqual(partialMetrics.rows[0]?.displayStatus, "Installment Paid");
  assertEqual(partialMetrics.rows[1]?.displayStatus, "Payment Under Verification");
  assertEqual(partialMetrics.rows[2]?.displayStatus, "Installment Pending");
  assertEqual(partialMetrics.nextInstallment?.id, "inst-2");
  assertEqual(partialMetrics.nextInstallment?.dueDate, "2027-02-15");
  assertEqual(partialMetrics.nextInstallment?.payableAmount, 2900000);

  // Company-Assigned Token Notification Tests
  assertEqual(
    formatApprovedTokenNotificationMessage("100000"),
    "Your sale booking request has been approved. The company has assigned a booking token amount of ₹1,00,000. Please proceed with the payment."
  );
  assertEqual(formatApprovedTokenNotificationMessage(null), null);
  assertEqual(formatApprovedTokenNotificationMessage("0"), null);

  const awaitingTokenSummary = {
    booking_id: "b-assign-1",
    booking_status: "Pending",
    agreed_price: "7900000",
    booking_amount: "100000",
    net_verified_paid: "0",
    under_verification_amount: "0",
    outstanding_balance: "7900000",
    payments: [],
  };
  const assignedTokenNotices = extractApprovedTokenNotifications({
    requests: [
      makeTrackedBooking({
        id: "req-assign-1",
        status: "Approved",
        confirmedBookingId: "b-assign-1",
        paymentPreference: "Installments",
        paymentInstructions: "Transfer to Escrow Account A/C 1234",
        isTokenCompanyConfirmed: false,
      }),
      makeTrackedBooking({
        id: "req-pending-only",
        status: "Requested",
        isTokenCompanyConfirmed: false,
        provisionalBookingAmount: "50000",
      }),
    ],
    notifications: [
      {
        id: "notif-held-fallback",
        connection_id: "conn-1",
        event_type: "property_held",
        title: "Property 'Acer Villa' is now Reserved (Hold)",
        message: "Reserved by developer",
        property_id: "prop-fallback",
        payload: { booking_id: "b-fallback-1" },
        is_read: false,
        created_at: "2026-12-01T12:00:00Z",
      },
    ],
    summariesByBookingId: {
      "b-assign-1": awaitingTokenSummary,
      "b-fallback-1": {
        booking_id: "b-fallback-1",
        booking_status: "Confirmed",
        agreed_price: "7900000",
        booking_amount: "100000",
        net_verified_paid: "100000",
        under_verification_amount: "0",
        outstanding_balance: "7800000",
        payments: [
          {
            id: "pay-fb-1",
            amount: "100000",
            payment_method: "UPI",
            status: "Verified",
            transaction_reference: "UTR-FB-1",
            verified_at: "2026-12-01T11:30:00Z",
          },
        ],
      },
    },
  });
  assertEqual(assignedTokenNotices.length, 2);
  const fallbackNotice = assignedTokenNotices.find((n) => n.bookingId === "b-fallback-1");
  const primaryNotice = assignedTokenNotices.find((n) => n.bookingId === "b-assign-1");
  assert(Boolean(primaryNotice), "Expected approved company-assigned token notice for req-assign-1");
  assertEqual(primaryNotice?.confirmedPrice, 7900000);
  assertEqual(primaryNotice?.confirmedTokenAmount, "100000");
  assertEqual(primaryNotice?.paymentPreference, "Installments");
  assertEqual(primaryNotice?.isTokenSettled, false);
  assertEqual(primaryNotice?.remainingBalance, 7900000);
  assertEqual(
    primaryNotice?.bannerMessage,
    "Your sale booking request has been approved. The company has assigned a booking token amount of ₹1,00,000. Please proceed with the payment."
  );
  assert(Boolean(fallbackNotice), "Expected cross-session fallback notice from property_held + payment-summary");
  assertEqual(fallbackNotice?.propertyName, "Acer Villa");
  assertEqual(fallbackNotice?.isTokenSettled, true);
  assertEqual(fallbackNotice?.paymentStatusLabel, "Token Paid");
  assertEqual(fallbackNotice?.remainingBalance, 7800000);
  assertEqual(fallbackNotice?.bannerMessage, null);

  // Agency Installment Schedule & Selection Management Tests
  const emptyScheduleView = buildAgencyInstallmentScheduleView(
    makeTrackedBooking({ paymentPreference: "Installments" }),
    awaitingTokenSummary
  );
  assertEqual(emptyScheduleView.hasSchedule, false);
  assertEqual(emptyScheduleView.rows.length, 0);
  assertEqual(emptyScheduleView.totalInstallments, null);
  assertEqual(emptyScheduleView.installmentFrequency, null);
  assertEqual(emptyScheduleView.paymentPreference, "Installments");
  assertEqual(
    emptyScheduleView.emptyStateMessage,
    "Installment schedule has not been provided by the company yet."
  );
  assertEqual(
    emptyScheduleView.emptyStateMessage,
    AGENCY_INSTALLMENT_EMPTY_MESSAGE
  );

  // Forward-compatible real backend installment schedule rendering, month formatting, status & locking
  const dec1TodayMs = new Date(2026, 11, 1).getTime();
  const fullScheduleView = buildAgencyInstallmentScheduleView(
    makeTrackedBooking({ paymentPreference: "Installments" }),
    {
      booking_id: "b-sched-1",
      booking_status: "Confirmed",
      agreed_price: "7900000",
      booking_amount: "100000",
      net_verified_paid: "2100000",
      under_verification_amount: "3300000",
      outstanding_balance: "5800000",
      payment_preference: "Installments",
      installment_frequency: "Monthly",
      total_installments: 4,
      installments: [
        {
          id: "i-paid",
          sequence: 1,
          name: "Installment 1",
          amount: "1000000",
          paid_amount: "1000000",
          balance: "0",
          due_date: "2026-10-15",
          status: "Paid",
        },
        {
          id: "i-overdue",
          sequence: 2,
          name: "Installment 2",
          amount: "2000000",
          paid_amount: "500000",
          balance: "1500000",
          pending_amount: "0",
          due_date: "2026-11-15",
          status: "Partially Paid",
        },
        {
          id: "i-partial",
          sequence: 3,
          name: "Installment 3",
          amount: "2000000",
          paid_amount: "500000",
          balance: "1500000",
          pending_amount: "500000",
          due_date: "2027-01-15",
          status: "Partially Paid",
        },
        {
          id: "i-verifying",
          sequence: 4,
          name: "Installment 4",
          amount: "2800000",
          paid_amount: "0",
          balance: "2800000",
          pending_amount: "2800000",
          due_date: "2027-02-15",
          status: "Pending",
        },
      ],
      payments: [],
    },
    dec1TodayMs
  );
  assertEqual(fullScheduleView.hasSchedule, true);
  assertEqual(fullScheduleView.totalInstallments, 4);
  assertEqual(fullScheduleView.installmentFrequency, "Monthly");
  assertEqual(fullScheduleView.paidCount, 1);
  assertEqual(fullScheduleView.overdueCount, 1);
  assertEqual(fullScheduleView.partialCount, 1);
  assertEqual(fullScheduleView.pendingCount, 1);

  const rowPaid = fullScheduleView.rows[0];
  const rowOverdue = fullScheduleView.rows[1];
  const rowPartial = fullScheduleView.rows[2];
  const rowVerifying = fullScheduleView.rows[3];
  assert(Boolean(rowPaid && rowOverdue && rowPartial && rowVerifying), "Expected 4 normalized installment rows");
  assertEqual(rowPaid?.status, "Paid");
  assertEqual(rowPaid?.isSelectable, false);
  assertEqual(rowPaid?.month, "Oct 2026");
  assertEqual(getInstallmentStatusBadgeClass(rowPaid?.status), "active");
  assertEqual(rowOverdue?.status, "Overdue");
  assertEqual(rowOverdue?.isSelectable, true);
  assertEqual(rowOverdue?.payableAmount, 1500000);
  assertEqual(rowOverdue?.month, "Nov 2026");
  assertEqual(getInstallmentStatusBadgeClass(rowOverdue?.status), "rejected");
  assertEqual(rowPartial?.status, "Partially Paid");
  assertEqual(rowPartial?.isSelectable, true);
  assertEqual(rowPartial?.payableAmount, 1000000);
  assertEqual(rowPartial?.month, "Jan 2027");
  assertEqual(getInstallmentStatusBadgeClass(rowPartial?.status), "info");
  assertEqual(rowVerifying?.status, "Pending");
  assertEqual(rowVerifying?.isSelectable, false);
  assertEqual(rowVerifying?.payableAmount, 0);
  assertEqual(getInstallmentStatusBadgeClass(rowVerifying?.status), "pending");

  if (rowPaid && rowPartial && rowVerifying) {
    assertEqual(
      validateSelectedInstallmentPayment({
        selectedInstallment: rowPaid,
        amount: "1000000",
        installmentId: rowPaid.id,
      }).ok,
      false
    );
    assertEqual(
      validateSelectedInstallmentPayment({
        selectedInstallment: rowVerifying,
        amount: "2800000",
        installmentId: rowVerifying.id,
      }).ok,
      false
    );
    assertEqual(
      validateSelectedInstallmentPayment({
        selectedInstallment: rowPartial,
        amount: "999999",
        installmentId: rowPartial.id,
      }).ok,
      false
    );
    assertEqual(
      validateSelectedInstallmentPayment({
        selectedInstallment: rowPartial,
        amount: "1000000",
        installmentId: "i-other",
      }).ok,
      false
    );
    assertEqual(
      validateSelectedInstallmentPayment({
        selectedInstallment: rowPartial,
        amount: "1000000",
        installmentId: rowPartial.id,
      }).ok,
      true
    );
  }

  // Payment Deduplication & Rejected Balance Tracking Test (without overriding authoritative fields when omitted)
  const dedupProgress = resolveSalePaymentProgressSummary(
    makeTrackedBooking({ id: "req-dedup", amount: "7900000", agreedPrice: "7900000", bookingTokenAmount: "100000", isTokenCompanyConfirmed: true }),
    {
      booking_id: "b-dedup",
      booking_status: "Confirmed",
      agreed_price: "7900000",
      booking_amount: "100000",
      net_verified_paid: "100000",
      under_verification_amount: "500000",
      outstanding_balance: "7800000",
      payments: [
        { id: "tx-1", amount: "100000", payment_method: "UPI", status: "Verified" },
        { id: "tx-1", amount: "100000", payment_method: "UPI", status: "Verified" },
        { id: "tx-2", amount: "500000", payment_method: "NEFT", status: "Under Verification" },
        { id: "tx-3", amount: "250000", payment_method: "Cheque", status: "Rejected" },
      ],
    }
  );
  assertEqual(dedupProgress.verifiedCount, 1);
  assertEqual(dedupProgress.pendingCount, 1);
  assertEqual(dedupProgress.failedOrRejectedCount, 1);
  assertEqual(dedupProgress.rejectedAmount, 250000);
  assertEqual(dedupProgress.totalPaid, 100000);
  assertEqual(dedupProgress.underVerificationAmount, 500000);
  assertEqual(dedupProgress.remainingBalance, 7800000);

  // Agency Commission Configuration, Calculation, Duplicate Guard & Approval/Payout Tests
  const agreementVersions = [
    {
      id: "ver-1",
      version_number: 1,
      proposed_by_side: "company",
      commission_terms: {
        sale: {
          structure: "percentage" as const,
          value: 2,
          payer: "company" as const,
          calculation_basis: "agreed_transaction_value",
          eligibility_conditions: "Verified sale booking confirmation",
          trigger_event: "booking_confirmed",
          payment_due_days: 15,
          cancellation_refund_treatment: "Reversible before confirmation",
        },
      },
      responsibilities: {},
      termination_notice_days: 30,
      company_signed: true,
      agency_signed: true,
      created_at: "2026-12-01T08:00:00Z",
    },
    {
      id: "ver-2",
      version_number: 2,
      proposed_by_side: "company",
      commission_terms: {
        sale: {
          structure: "percentage" as const,
          value: 3.5,
          payer: "company" as const,
          calculation_basis: "agreed_transaction_value",
          eligibility_conditions: "Verified sale booking & full agreement signature",
          trigger_event: "booking_confirmed",
          payment_due_days: 21,
          tax_and_deduction_terms: "TDS u/s 194H",
          cancellation_refund_treatment: "Reversible before confirmation",
        },
        rent: {
          structure: "one_month_rent" as const,
          value: 1,
          payer: "company" as const,
          calculation_basis: "monthly_rent",
          eligibility_conditions: "Rental agreement executed",
          trigger_event: "rental_agreement_signed",
          payment_due_days: 10,
          cancellation_refund_treatment: "Reversible before move-in",
        },
        lease: {
          structure: "fixed" as const,
          value: 225000,
          payer: "company" as const,
          calculation_basis: "agreed_transaction_value",
          eligibility_conditions: "Lease registered",
          trigger_event: "lease_agreement_signed",
          payment_due_days: 30,
          cancellation_refund_treatment: "Pro-rata",
        },
      },
      responsibilities: {},
      termination_notice_days: 30,
      company_signed: true,
      agency_signed: true,
      created_at: "2026-12-01T09:00:00Z",
    },
  ];

  // Respect configured active version rate (3.5%, NOT hardcoded 2%)
  const resolvedV1Sale = resolveAgreementCommissionRule(agreementVersions, "ver-1", "Sale");
  assertEqual(resolvedV1Sale.version?.id, "ver-1");
  assertEqual(Number(resolvedV1Sale.rule?.value), 2);
  const previewV1 = calculateAgencyCommissionPreview({
    transactionValue: 7900000,
    rule: resolvedV1Sale.rule,
  });
  assertEqual(previewV1.isValid, true);
  assertEqual(previewV1.grossCommission, 158000);
  assertEqual(previewV1.netPayable, 158000);
  assertEqual(previewV1.formulaLabel, "₹79,00,000 × 2% = ₹1,58,000");

  const resolvedV2Sale = resolveAgreementCommissionRule(agreementVersions, "ver-2", "Sale");
  assertEqual(Number(resolvedV2Sale.rule?.value), 3.5);
  assertEqual(formatCommissionRuleSummary(resolvedV2Sale.rule), "3.5% of transaction value");
  const previewV2WithTax = calculateAgencyCommissionPreview({
    transactionValue: 7900000,
    rule: resolvedV2Sale.rule,
    taxDeduction: 13825,
    otherDeductions: 1000,
  });
  assertEqual(previewV2WithTax.isValid, true);
  assertEqual(previewV2WithTax.grossCommission, 276500);
  assertEqual(previewV2WithTax.netPayable, 261675);

  const resolvedV2Lease = resolveAgreementCommissionRule(agreementVersions, "ver-2", "Lease");
  assertEqual(formatCommissionRuleSummary(resolvedV2Lease.rule), "Fixed ₹2,25,000");
  const previewLease = calculateAgencyCommissionPreview({
    transactionValue: 5000000,
    rule: resolvedV2Lease.rule,
  });
  assertEqual(previewLease.isValid, true);
  assertEqual(previewLease.grossCommission, 225000);

  const resolvedV2Rent = resolveAgreementCommissionRule(agreementVersions, "ver-2", "Rent");
  const previewRent = calculateAgencyCommissionPreview({
    transactionValue: 45000,
    monthlyRent: 45000,
    rule: resolvedV2Rent.rule,
  });
  assertEqual(previewRent.isValid, true);
  assertEqual(previewRent.grossCommission, 45000);

  // Missing rule & invalid deduction guards
  assertEqual(
    calculateAgencyCommissionPreview({ transactionValue: 7900000, rule: null }).isValid,
    false
  );
  assertEqual(
    calculateAgencyCommissionPreview({
      transactionValue: 7900000,
      rule: resolvedV1Sale.rule,
      taxDeduction: 200000,
    }).isValid,
    false
  );

  // Two-step financial control transitions (cannot mark Paid before Approve)
  assertEqual(canCompanyTransitionCommission("Eligible", "Approve"), true);
  assertEqual(canCompanyTransitionCommission("Eligible", "MarkPaid"), false);
  assertEqual(canCompanyTransitionCommission("Eligible", "Reverse"), true);
  assertEqual(canCompanyTransitionCommission("Approved", "Approve"), false);
  assertEqual(canCompanyTransitionCommission("Approved", "MarkPaid"), true);
  assertEqual(canCompanyTransitionCommission("Approved", "Reverse"), true);
  assertEqual(canCompanyTransitionCommission("Paid", "MarkPaid"), false);
  assertEqual(canCompanyTransitionCommission("Paid", "Reverse"), false);
  assertEqual(canCompanyTransitionCommission("Reversed", "Approve"), false);

  assertEqual(mapCommissionStatusLabel("Eligible"), "Eligible · Awaiting Approval");
  assertEqual(mapCommissionStatusLabel("Approved"), "Approved · Unpaid");
  assertEqual(mapCommissionStatusLabel("Reversed"), "Rejected / Reversed");
  assertEqual(getCommissionBadgeToneClass("Paid"), "badge-success");
  assertEqual(getCommissionBadgeToneClass("Approved"), "badge-info");
  assertEqual(getCommissionBadgeToneClass("Eligible"), "badge-warning");
  assertEqual(getCommissionBadgeToneClass("Reversed"), "badge-danger");

  // Payment method/date/remarks roundtrip
  const encodedNotes = formatCommissionPaymentNotes({
    paymentMethod: "neft_rtgs",
    paymentDate: "2026-12-01",
    remarks: "Settled via HDFC NEFT",
  });
  const parsedNotes = parseCommissionPaymentNotes(encodedNotes);
  assertEqual(parsedNotes.paymentMethod, "NEFT / RTGS");
  assertEqual(parsedNotes.paymentDate, "2026-12-01");
  assertEqual(parsedNotes.remarks, "Settled via HDFC NEFT");

  // Duplicate booking commission guard (ignores Reversed, blocks Eligible/Approved/Paid)
  const commEntryActive: TrackedCompanyCommissionEntry = {
    id: "comm-1",
    connection_id: "conn-1",
    booking_id: "book-79l",
    payer: "company",
    transaction_type: "Sale",
    gross_commission: "158000",
    net_payable: "158000",
    status: "Approved",
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
  };
  let commCache: TrackedCompanyCommissionEntry[] = [];
  commCache = upsertTrackedCompanyCommission(commCache, commEntryActive);
  assert(Boolean(checkDuplicateCommissionForBooking(commCache, "book-79l")), "Should block duplicate commission on Approved booking");
  commCache = upsertTrackedCompanyCommission(commCache, { ...commEntryActive, status: "Reversed" });
  assertEqual(checkDuplicateCommissionForBooking(commCache, "book-79l"), null);

  // STEP 1 Bug Fixes: Timezone IST conversion (mixed Z vs naive UTC), Combined Site Visit Status, Notification ISO -> IST + Reason:
  const mixedSlot = formatSiteVisitTimeWindow("2026-12-01T10:30:00Z", "2026-12-01T11:30:00");
  assertEqual(mixedSlot.hasTimeInversionWarning, false);
  assertEqual(mixedSlot.label, "1 Dec 2026, 4:00 PM – 5:00 PM");

  assertEqual(
    formatNotificationCompactTimeIst("2026-12-03T11:02:34.562738 UTC"),
    "3 Dec, 4:32 PM IST"
  );
  const holdNotif = formatNotificationMessage(
    "'Acer' was placed on temporary hold until 2026-12-03T11:02:34.562738 UTC.",
    { eventType: "property_held" }
  );
  assertEqual(
    holdNotif.text,
    "'Acer' was placed on temporary hold until 3 Dec, 4:32 PM IST."
  );

  const rejectNotif = formatNotificationMessage("Customer asked for a different date", {
    eventType: "site_visit_reject",
  });
  assertEqual(rejectNotif.text, "Reason: Customer asked for a different date");

  const combinedCompletedUnsynced = resolveCombinedVisitStatus({
    status: "Completed",
    approvalStatus: "Pending Approval",
  });
  assertEqual(combinedCompletedUnsynced.label, "Completed (Approval Unsynced)");
  assertEqual(combinedCompletedUnsynced.badgeClass, "active");
  assert(
    combinedCompletedUnsynced.tooltip.includes("Completed") && combinedCompletedUnsynced.tooltip.includes("Pending"),
    "Expected explanatory tooltip for completed + pending approval reconciliation"
  );

  // STEP 4 Location deduplication check
  assertEqual(formatDedupedLocation("Hyderabad", "Hyderabad"), "Hyderabad");
  assertEqual(
    formatDedupedLocation("Banjara Hills, Hyderabad", "hyderabad"),
    "Banjara Hills, Hyderabad"
  );
  assertEqual(formatDedupedLocation(null, "Pune, Maharashtra", "Maharashtra"), "Pune, Maharashtra");

  // STEP 6 Notification grouping & click navigation tests
  const refNow = new Date("2026-12-03T12:00:00Z").getTime(); // 5:30 PM IST on 3 Dec
  const groupedNotifs = groupNotificationsByDay(
    [
      {
        id: "n-today",
        connection_id: null,
        event_type: "booking_approved",
        title: "Approved",
        message: "Approved today",
        property_id: null,
        payload: { booking_id: "b-1" },
        is_read: false,
        created_at: "2026-12-03T10:00:00Z",
      },
      {
        id: "n-yest",
        connection_id: null,
        event_type: "property_available",
        title: "Shared",
        message: "Shared yesterday",
        property_id: "p-1",
        payload: {},
        is_read: true,
        created_at: "2026-12-02T11:00:00Z",
      },
      {
        id: "n-old",
        connection_id: null,
        event_type: "commission_paid",
        title: "Paid",
        message: "Paid last week",
        property_id: null,
        payload: {},
        is_read: true,
        created_at: "2026-11-25T10:00:00Z",
      },
    ],
    refNow
  );
  assertEqual(groupedNotifs.length, 3);
  assertEqual(groupedNotifs[0]?.label, "Today");
  assertEqual(groupedNotifs[1]?.label, "Yesterday");
  assertEqual(groupedNotifs[2]?.label, "Earlier");

  assertEqual(resolveNotificationDestination(groupedNotifs[0]!.items[0]!).pathname, "/agency/bookings");
  assertEqual(resolveNotificationDestination(groupedNotifs[1]!.items[0]!).pathname, "/agency/properties");
  assertEqual(resolveNotificationDestination(groupedNotifs[2]!.items[0]!).pathname, "/agency/commissions");

  // Commission Approval, Payment Validation, Date, Status Filter & Agency Sync Tests
  assertEqual(
    calculateAgencyCommissionPreview({
      transactionValue: 7900000,
      rule: resolvedV1Sale.rule,
      taxDeduction: -500,
    }).isValid,
    false
  );
  assertEqual(isValidCalendarIsoDate("2026-12-03"), true);
  assertEqual(isValidCalendarIsoDate("2026-02-30"), false);
  assertEqual(isValidCalendarIsoDate("2026-12-04", "2026-12-03"), false);

  assertEqual(
    validateCommissionPaymentSubmission({
      entryStatus: "Approved",
      approvedAmount: "261675.00",
      amountBeingPaid: "261675.00",
      payoutReference: "UTR-HDFC20261203001",
      paymentDate: "2026-12-03",
      paymentMethod: "neft_rtgs",
      notes: "Full payout",
      confirmed: true,
      todayIso: "2026-12-03",
    }).ok,
    true
  );

  // Invalid UTR reference, invalid date, invalid amount, partial payment, duplicate/non-Approved state
  assertEqual(
    validateCommissionPaymentSubmission({
      entryStatus: "Approved",
      approvedAmount: "261675.00",
      amountBeingPaid: "261675.00",
      payoutReference: "   ",
      paymentDate: "2026-12-03",
      paymentMethod: "bank_transfer",
      confirmed: true,
      todayIso: "2026-12-03",
    }).ok,
    false
  );
  assertEqual(
    validateCommissionPaymentSubmission({
      entryStatus: "Approved",
      approvedAmount: "261675.00",
      amountBeingPaid: "0",
      payoutReference: "UTR-HDFC20261203001",
      paymentDate: "2026-12-03",
      paymentMethod: "bank_transfer",
      confirmed: true,
      todayIso: "2026-12-03",
    }).ok,
    false
  );
  assertEqual(
    validateCommissionPaymentSubmission({
      entryStatus: "Approved",
      approvedAmount: "261675.00",
      amountBeingPaid: "300000",
      payoutReference: "UTR-HDFC20261203001",
      paymentDate: "2026-12-03",
      paymentMethod: "bank_transfer",
      confirmed: true,
      todayIso: "2026-12-03",
    }).ok,
    false
  );
  assertEqual(
    validateCommissionPaymentSubmission({
      entryStatus: "Approved",
      approvedAmount: "261675.00",
      amountBeingPaid: "100000",
      payoutReference: "UTR-HDFC20261203001",
      paymentDate: "2026-12-03",
      paymentMethod: "bank_transfer",
      confirmed: true,
      todayIso: "2026-12-03",
    }).ok,
    false
  );
  assertEqual(
    validateCommissionPaymentSubmission({
      entryStatus: "Paid",
      approvedAmount: "261675.00",
      amountBeingPaid: "261675.00",
      payoutReference: "UTR-HDFC20261203001",
      paymentDate: "2026-12-03",
      paymentMethod: "bank_transfer",
      confirmed: true,
      todayIso: "2026-12-03",
    }).ok,
    false
  );
  assertEqual(
    validateCommissionPaymentSubmission({
      entryStatus: "Approved",
      approvedAmount: "0",
      amountBeingPaid: "158000",
      payoutReference: "UTR-MANUAL-001",
      paymentDate: "2026-12-03",
      paymentMethod: "upi",
      confirmed: true,
      isManualLookup: true,
      todayIso: "2026-12-03",
    }).ok,
    true
  );

  assertEqual(getCommissionBadgeToneClass("Rejected"), "badge-danger");
  assertEqual(matchesCommissionStatusFilter("Pending", "Eligible"), true);
  assertEqual(matchesCommissionStatusFilter("Rejected", "Reversed"), true);
  assertEqual(matchesCommissionStatusFilter("Approved", "Paid"), false);

  const paidDerived = resolveCommissionApprovalAndPaymentStates("Paid");
  assertEqual(paidDerived.approvalStatus, "Approved");
  assertEqual(paidDerived.paymentStatus, "Paid");
  const eligibleDerived = resolveCommissionApprovalAndPaymentStates("Eligible");
  assertEqual(eligibleDerived.approvalStatus, "Pending Approval");
  assertEqual(eligibleDerived.paymentStatus, "Unpaid");

  assertEqual(
    extractConflictCommissionStatus({
      response: { data: { detail: "Cannot approve commission from status 'Approved'." } },
    }),
    "Approved"
  );
  assertEqual(
    extractConflictCommissionStatus({
      response: { data: { detail: "Paid commission requires an adjustment entry rather than direct reversal." } },
    }),
    "Paid"
  );

  const sortedComms = sortTrackedCommissionsNewestFirst([
    { ...commEntryActive, id: "comm-old", created_at: "2026-12-01T09:00:00Z" },
    { ...commEntryActive, id: "comm-new", created_at: "2026-12-03T11:00:00Z" },
  ]);
  assertEqual(sortedComms[0]!.id, "comm-new");

  const matchedPaidNotif = matchAgencyCommissionNotification({
    item: {
      id: "comm-paid-1",
      company_tenant_id: "t-1",
      net_payable: "158000.00",
      status: "Paid",
    },
    connectionId: "conn-1",
    notifications: [
      {
        id: "notif-elig",
        connection_id: "conn-1",
        event_type: "commission_eligible",
        title: "Commission eligible (Sale): 158000.00",
        message: "Calculated from agreement v1",
        property_id: null,
        payload: { commission_entry_id: "comm-paid-1", net_payable: "158000.00" },
        is_read: true,
        created_at: "2026-12-01T10:00:00Z",
      },
      {
        id: "notif-paid",
        connection_id: "conn-1",
        event_type: "commission_paid",
        title: "Commission Paid: 158000.00",
        message: "Method: NEFT / RTGS | Paid Date: 2026-12-03 | Notes: UTR settled",
        property_id: null,
        payload: {},
        is_read: false,
        created_at: "2026-12-03T10:30:00Z",
      },
    ],
  });
  assertEqual(matchedPaidNotif?.id, "notif-paid");
  const parsedAgencyPaid = parseCommissionPaymentNotes(matchedPaidNotif?.message);
  assertEqual(parsedAgencyPaid.paymentMethod, "NEFT / RTGS");
  assertEqual(parsedAgencyPaid.paymentDate, "2026-12-03");

  // Commission Audit Log Recovery, UUID Prefix Resolution, Unsigned Version & One-Month-Rent Alignment Tests
  assertEqual(isValidUuid("ad2e19f6-6947-4eb8-8121-e64b1883d9ca"), true);
  assertEqual(isValidUuid("#AD2E19F6"), false);
  assertEqual(roundMoney2(1234.567), 1234.57);
  assertEqual(
    isMarkPaidRequiresApprovalError({
      response: { data: { detail: "Commission must be Approved before marking Paid." } },
    }),
    true
  );

  const recoveredAudit = parseCommissionAuditLogEntry({
    record_id: "ad2e19f6-6947-4eb8-8121-e64b1883d9ca",
    description:
      "Created commission entry ad2e19f6-6947-4eb8-8121-e64b1883d9ca for agency 9a8f7361-5059-4328-8ef1-d961eb2c2082: gross=170000.00, net=152000.00.",
    created_at: "2026-12-03T11:28:52",
  });
  assert(Boolean(recoveredAudit), "Expected valid commission audit log entry to parse");
  assertEqual(recoveredAudit!.id, "ad2e19f6-6947-4eb8-8121-e64b1883d9ca");
  assertEqual(recoveredAudit!.agency_id, "9a8f7361-5059-4328-8ef1-d961eb2c2082");
  assertEqual(recoveredAudit!.gross_commission, "170000.00");
  assertEqual(recoveredAudit!.net_payable, "152000.00");
  assertEqual(recoveredAudit!.status, "Unsynced");
  assertEqual(recoveredAudit!.source, "audit_recovery");

  // Existing local Paid / Sale entry must NOT be downgraded to Unsynced by audit recovery
  const existingPaidEntry: TrackedCompanyCommissionEntry = {
    id: "ad2e19f6-6947-4eb8-8121-e64b1883d9ca",
    connection_id: "conn-a",
    agency_id: "9a8f7361-5059-4328-8ef1-d961eb2c2082",
    booking_id: "ea4dcd4b-662f-4560-b998-46a9ed21838a",
    payer: "company",
    transaction_type: "Sale",
    gross_commission: "170000.00",
    net_payable: "152000.00",
    status: "Paid",
    payout_reference: "UTR-998877",
    created_at: "2026-12-03T11:28:52Z",
    updated_at: "2026-12-03T11:30:00Z",
    source: "workspace_created",
  };
  const protectedList = upsertTrackedCompanyCommission([existingPaidEntry], recoveredAudit!);
  assertEqual(protectedList.length, 1);
  assertEqual(protectedList[0]!.status, "Paid");
  assertEqual(protectedList[0]!.transaction_type, "Sale");
  assertEqual(protectedList[0]!.booking_id, "ea4dcd4b-662f-4560-b998-46a9ed21838a");

  // Unsynced row can attempt all server actions & validate payout when net is known
  assertEqual(canCompanyTransitionCommission("Unsynced", "Approve"), true);
  assertEqual(canCompanyTransitionCommission("Unsynced", "MarkPaid"), true);
  assertEqual(canCompanyTransitionCommission("Unsynced", "Reverse"), true);
  assertEqual(mapCommissionStatusLabel("Unsynced"), "Status Unsynced · Verify");
  assertEqual(
    validateCommissionPaymentSubmission({
      entryStatus: "Unsynced",
      approvedAmount: "152000.00",
      amountBeingPaid: "152000.00",
      payoutReference: "UTR-AUDIT-REC-01",
      paymentDate: "2026-12-03",
      paymentMethod: "neft_rtgs",
      confirmed: true,
      todayIso: "2026-12-03",
    }).ok,
    true
  );

  // Prefix & UUID lookup resolution
  const prefixResolved = resolveCommissionLookupId("#AD2E19F6", protectedList);
  assertEqual(prefixResolved.ok, true);
  if (prefixResolved.ok) {
    assertEqual(prefixResolved.id, "ad2e19f6-6947-4eb8-8121-e64b1883d9ca");
    assertEqual(prefixResolved.matchedEntry?.status, "Paid");
  }
  assertEqual(resolveCommissionLookupId("bad-id", protectedList).ok, false);
  const fullManualLookup = resolveCommissionLookupId(
    "613e5da9-96ef-4dd7-806f-b1fa2794fbb8",
    protectedList
  );
  assertEqual(fullManualLookup.ok, true);

  // one_month_rent must match backend 1x rent calculation even if rule value != 1
  const oneMonthLeasePreview = calculateAgencyCommissionPreview({
    transactionValue: 50000,
    monthlyRent: 50000,
    rule: { structure: "one_month_rent", value: "2.00" },
  });
  assertEqual(oneMonthLeasePreview.isValid, true);
  assertEqual(oneMonthLeasePreview.grossCommission, 50000);

  // Unsigned version detection
  const unsignedResolved = resolveAgreementCommissionRule(
    [
      {
        id: "ver-unsigned",
        company_signed: true,
        agency_signed: false,
        commission_terms: {
          sale: {
            structure: "percentage",
            value: 2,
            payer: "company",
            calculation_basis: "agreed_transaction_value",
            eligibility_conditions: "Verified sale booking confirmation",
            trigger_event: "booking_confirmed",
            payment_due_days: 15,
            cancellation_refund_treatment: "Reversible before confirmation",
          },
        },
      },
    ],
    null,
    "Sale"
  );
  assertEqual(unsignedResolved.isAccepted, false);

  // --- Commission ledger: the server's entry list is authoritative ---
  const staleCache: TrackedCompanyCommissionEntry[] = [
    {
      id: "a6f5a05c-af81-4552-b5b3-8eaae0e62226",
      agency_name: "EquityEdge",
      property_title: "Skyline 3BHK",
      payer: "company",
      transaction_type: "Sale",
      gross_commission: "400000",
      net_payable: "400000",
      status: "Eligible",
      created_at: "2026-12-01T14:31:19Z",
      updated_at: "2026-12-01T14:31:19Z",
      source: "workspace_created",
    },
    {
      id: "11111111-2222-4333-8444-555555555555",
      payer: "company",
      transaction_type: "Sale",
      gross_commission: "1",
      net_payable: "1",
      status: "Eligible",
      created_at: "2026-11-01T00:00:00Z",
      updated_at: "2026-11-01T00:00:00Z",
      source: "workspace_created",
    },
  ];
  const reconciledLedger = reconcileTrackedCommissionsWithServer(staleCache, [
    { id: "a6f5a05c-af81-4552-b5b3-8eaae0e62226", payer: "company", transaction_type: "Sale", net_payable: "400000.00", status: "Approved", approved_at: "2026-12-03T10:00:00Z", created_at: "2026-12-01T14:31:19Z" },
    { id: "6feb4f87-92de-4f8b-8e8a-8423c2d32975", payer: "company", transaction_type: "Sale", net_payable: "712000.00", status: "Eligible", created_at: "2026-11-30T21:37:00Z", connection_id: "530a5505-1be2-4ab7-9a0e-306b206d6a89" },
    { id: "99999999-2222-4333-8444-555555555555", payer: "customer", transaction_type: "Sale", net_payable: "5000", status: "Paid", created_at: "2026-12-02T00:00:00Z" },
  ]);
  assertEqual(reconciledLedger.length, 2); // stale cache-only row and customer-side row dropped
  assertEqual(reconciledLedger[0]!.id, "a6f5a05c-af81-4552-b5b3-8eaae0e62226"); // newest first
  assertEqual(reconciledLedger[0]!.status, "Approved"); // server status wins over cached "Eligible"
  assertEqual(reconciledLedger[0]!.property_title, "Skyline 3BHK"); // cache display details kept
  assertEqual(reconciledLedger[0]!.approved_at, "2026-12-03T10:00:00Z");
  assertEqual(reconciledLedger[1]!.id, "6feb4f87-92de-4f8b-8e8a-8423c2d32975"); // entry the cache never had now appears
  assertEqual(reconciledLedger[1]!.status, "Eligible");
  assertEqual(reconciledLedger[1]!.connection_id, "530a5505-1be2-4ab7-9a0e-306b206d6a89");
  // No server list (older backend): ledger left untouched
  assertEqual(reconcileTrackedCommissionsWithServer(staleCache, undefined), staleCache);

  // --- Acting on an audit-recovered row: the server's new status must stick ---
  const auditRecoveredApproved: TrackedCompanyCommissionEntry = {
    id: "a6f5a05c-af81-4552-b5b3-8eaae0e62226",
    payer: "company",
    transaction_type: "Commission",
    gross_commission: "400000",
    net_payable: "400000",
    status: "Approved",
    created_at: "2026-12-01T14:31:19Z",
    updated_at: "2026-12-01T14:31:19Z",
    source: "audit_recovery",
  };
  const afterReverse = upsertTrackedCompanyCommission([auditRecoveredApproved], {
    ...auditRecoveredApproved,
    status: "Reversed",
    notes: "Wrong agency",
    updated_at: "2026-12-03T14:20:00Z",
  });
  assertEqual(afterReverse[0]!.status, "Reversed");
  assertEqual(afterReverse[0]!.notes, "Wrong agency");
  const afterPaid = upsertTrackedCompanyCommission([auditRecoveredApproved], {
    ...auditRecoveredApproved,
    status: "Paid",
    payout_reference: "UTR123",
  });
  assertEqual(afterPaid[0]!.status, "Paid");
  // ...while a fresh audit placeholder still never downgrades a known status
  const afterAuditReload = upsertTrackedCompanyCommission(afterReverse, {
    ...auditRecoveredApproved,
    status: "Unsynced",
  });
  assertEqual(afterAuditReload[0]!.status, "Reversed");

  // --- Missing-permission 500 gets an actionable message instead of "Permission not found" ---
  const permMsg = formatWorkflowApiError(
    { response: { status: 500, data: { detail: "Permission not found" } } },
    "Failed to approve commission entry."
  );
  assertEqual(/permission setup/i.test(permMsg), true, "missing permission message mentions permission setup");
  assertEqual(
    formatWorkflowApiError({ response: { status: 409, data: { detail: "Cannot approve commission from status 'Approved'." } } }, "x"),
    "Cannot approve commission from status 'Approved'."
  );

  console.log("All agencyCollaborationWorkflow unit tests passed.");
}

runTests();
