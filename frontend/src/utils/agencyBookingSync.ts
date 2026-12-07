import type { AgencySaleBookingRequestRecord } from "../types/agencyWorkflow";
import type { TrackedAgencyBookingRequest } from "./agencyCollaborationView";

/**
 * The Bookings screen keeps its request ledger in this browser's storage. On a
 * new device or after clearing site data that ledger is empty, although the
 * server still has every Sale booking request the agency submitted.
 *
 * This merges the server's list (GET /api/v1/agency/sale-booking-requests) into
 * the tracked ledger so those requests are visible and actionable everywhere:
 *  - requests missing locally are added from the server record;
 *  - requests already tracked keep their richer local detail and only take
 *    server facts that are missing or further along (never a downgrade).
 */

const TERMINAL_STATUSES = new Set(["rejected", "expired", "cancelled"]);

function statusRank(status?: string | null): number {
  const lower = String(status || "").trim().toLowerCase();
  if (lower === "confirmed" || lower === "completed") return 2;
  if (lower === "approved") return 1;
  return 0;
}

function hasValue(value?: string | number | null): value is string | number {
  return value !== undefined && value !== null && String(value).trim() !== "";
}

function normalizePaymentPreference(
  value?: string | null
): TrackedAgencyBookingRequest["paymentPreference"] {
  return value === "Full Payment" || value === "Installments" ? value : undefined;
}

export function trackedBookingFromServerRecord(
  record: AgencySaleBookingRequestRecord
): TrackedAgencyBookingRequest {
  const submittedAt = record.created_at || new Date(0).toISOString();
  const confirmedToken = hasValue(record.confirmed_booking_amount)
    ? String(record.confirmed_booking_amount)
    : undefined;
  return {
    id: record.id,
    kind: "Sale",
    propertyId: record.property?.id || "",
    propertyName: record.property?.name || "Property",
    propertyLocation: record.property?.city || undefined,
    leadId: record.agency_lead_id || undefined,
    leadName: record.buyer?.name || undefined,
    amount: String(hasValue(record.agreed_price) ? record.agreed_price : record.proposed_price),
    agreedPrice: hasValue(record.agreed_price) ? String(record.agreed_price) : undefined,
    provisionalBookingAmount: hasValue(record.booking_amount) ? String(record.booking_amount) : undefined,
    bookingTokenAmount: confirmedToken,
    isTokenCompanyConfirmed: Boolean(confirmedToken),
    paymentPreference: normalizePaymentPreference(record.payment_preference),
    status: record.status || "Requested",
    agreementStatus: record.agreement_status || undefined,
    confirmedBookingId: record.booking_id || null,
    holdExpiresAt: record.hold_expires_at || null,
    paymentInstructions: record.payment_instructions || null,
    rejectionReason: record.rejection_reason || null,
    submittedAt,
    updatedAt: record.reviewed_at || submittedAt,
  };
}

export function mergeServerSaleBookingRequests(
  tracked: TrackedAgencyBookingRequest[],
  serverRecords: AgencySaleBookingRequestRecord[] | null | undefined
): { bookings: TrackedAgencyBookingRequest[]; changed: boolean } {
  if (!Array.isArray(serverRecords) || serverRecords.length === 0) {
    return { bookings: tracked, changed: false };
  }

  let changed = false;
  const next = tracked.map((item) => ({ ...item }));
  const indexById = new Map<string, number>();
  next.forEach((item, index) => indexById.set(item.id, index));

  for (const record of serverRecords) {
    if (!record?.id) continue;
    const index = indexById.get(record.id);

    if (index === undefined) {
      indexById.set(record.id, next.length);
      next.push(trackedBookingFromServerRecord(record));
      changed = true;
      continue;
    }

    const local = next[index];
    if (!local) continue;
    const serverStatusLower = String(record.status || "").trim().toLowerCase();
    const localStatusLower = String(local.status || "").trim().toLowerCase();

    const serverIsTerminal = TERMINAL_STATUSES.has(serverStatusLower);
    if (
      record.status &&
      serverStatusLower !== localStatusLower &&
      (serverIsTerminal || statusRank(record.status) > statusRank(local.status))
    ) {
      local.status = record.status;
      changed = true;
    }
    if (record.booking_id && !local.confirmedBookingId) {
      local.confirmedBookingId = record.booking_id;
      changed = true;
    }
    if (hasValue(record.agreed_price) && !hasValue(local.agreedPrice)) {
      local.agreedPrice = String(record.agreed_price);
      local.amount = String(record.agreed_price);
      changed = true;
    }
    if (hasValue(record.confirmed_booking_amount) && !local.isTokenCompanyConfirmed) {
      if (!hasValue(local.provisionalBookingAmount) && hasValue(local.bookingTokenAmount)) {
        local.provisionalBookingAmount = local.bookingTokenAmount;
      }
      local.bookingTokenAmount = String(record.confirmed_booking_amount);
      local.isTokenCompanyConfirmed = true;
      changed = true;
    }
    // A signature recorded on the server is final; never replace a local "Signed" with less.
    const serverAgreementLower = String(record.agreement_status || "").trim().toLowerCase();
    const localAgreementLower = String(local.agreementStatus || "").trim().toLowerCase();
    if (
      record.agreement_status &&
      serverAgreementLower !== localAgreementLower &&
      localAgreementLower !== "signed" &&
      (serverAgreementLower === "signed" || serverAgreementLower === "prepared")
    ) {
      local.agreementStatus = record.agreement_status;
      changed = true;
    }
    if (record.hold_expires_at && !local.holdExpiresAt) {
      local.holdExpiresAt = record.hold_expires_at;
      changed = true;
    }
    if (record.payment_instructions && !local.paymentInstructions) {
      local.paymentInstructions = record.payment_instructions;
      changed = true;
    }
    if (record.rejection_reason && !local.rejectionReason) {
      local.rejectionReason = record.rejection_reason;
      changed = true;
    }
    if (!hasValue(local.leadName) && record.buyer?.name) {
      local.leadName = record.buyer.name;
      changed = true;
    }
  }

  if (!changed) return { bookings: tracked, changed: false };

  // Newest submissions first, matching how the ledger is displayed.
  next.sort((a, b) => String(b.submittedAt || "").localeCompare(String(a.submittedAt || "")));
  return { bookings: next, changed: true };
}
