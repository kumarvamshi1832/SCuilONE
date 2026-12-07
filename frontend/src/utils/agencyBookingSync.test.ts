import { mergeServerSaleBookingRequests, trackedBookingFromServerRecord } from "./agencyBookingSync";
import type { AgencySaleBookingRequestRecord } from "../types/agencyWorkflow";
import type { TrackedAgencyBookingRequest } from "./agencyCollaborationView";

function assertEqual<T>(actual: T, expected: T, msg?: string): void {
  if (actual !== expected) {
    throw new Error(
      `Assertion failed: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}. ${msg || ""}`
    );
  }
}

function makeRecord(overrides: Partial<AgencySaleBookingRequestRecord> & { id: string }): AgencySaleBookingRequestRecord {
  return {
    request_reference: "REQ-1",
    status: "Requested",
    created_at: "2026-12-01T10:00:00",
    reviewed_at: null,
    agency: { id: "agency-1", name: "EquityEdge", contact_name: null },
    property: { id: "prop-1", name: "Skyline 4B", city: "Hyderabad", unit_number: "4B", status: "Reserved" },
    buyer: { name: "Vanya", email: null, phone: null, alternate_phone: null, address: null },
    proposed_price: "9000000.00",
    booking_amount: "100000.00",
    payment_preference: "Installments",
    hold_expires_at: null,
    agreement_status: "Not Prepared",
    rejection_reason: null,
    booking_id: null,
    booking_reference: null,
    booking_status: null,
    agreed_price: null,
    confirmed_booking_amount: null,
    ...overrides,
  };
}

function makeTracked(overrides: Partial<TrackedAgencyBookingRequest> & { id: string }): TrackedAgencyBookingRequest {
  return {
    kind: "Sale",
    propertyId: "prop-1",
    propertyName: "Skyline 4B",
    leadName: "Vanya",
    amount: "9000000.00",
    status: "Requested",
    submittedAt: "2026-12-01T10:00:00",
    updatedAt: "2026-12-01T10:00:00",
    ...overrides,
  };
}

function runTests(): void {
  // --- trackedBookingFromServerRecord ---
  const fresh = trackedBookingFromServerRecord(makeRecord({ id: "r1" }));
  assertEqual(fresh.id, "r1");
  assertEqual(fresh.kind, "Sale");
  assertEqual(fresh.propertyName, "Skyline 4B");
  assertEqual(fresh.propertyLocation, "Hyderabad");
  assertEqual(fresh.leadName, "Vanya");
  assertEqual(fresh.amount, "9000000.00", "proposed price until the company agrees a price");
  assertEqual(fresh.agreedPrice, undefined);
  assertEqual(fresh.provisionalBookingAmount, "100000.00");
  assertEqual(fresh.bookingTokenAmount, undefined, "token is not confirmed until the company says so");
  assertEqual(fresh.isTokenCompanyConfirmed, false);
  assertEqual(fresh.paymentPreference, "Installments");
  assertEqual(fresh.submittedAt, "2026-12-01T10:00:00");

  const approved = trackedBookingFromServerRecord(
    makeRecord({
      id: "r2",
      status: "Approved",
      reviewed_at: "2026-12-02T09:00:00",
      agreed_price: "8800000.00",
      confirmed_booking_amount: "150000.00",
      booking_id: "booking-9",
      agreement_status: "Prepared",
      payment_preference: "Something Else",
    })
  );
  assertEqual(approved.amount, "8800000.00", "agreed price wins once set");
  assertEqual(approved.agreedPrice, "8800000.00");
  assertEqual(approved.bookingTokenAmount, "150000.00");
  assertEqual(approved.isTokenCompanyConfirmed, true);
  assertEqual(approved.confirmedBookingId, "booking-9");
  assertEqual(approved.agreementStatus, "Prepared");
  assertEqual(approved.updatedAt, "2026-12-02T09:00:00");
  assertEqual(approved.paymentPreference, undefined, "unknown payment preference is not guessed");

  // --- merge: nothing from the server changes nothing ---
  const ledger = [makeTracked({ id: "a" })];
  assertEqual(mergeServerSaleBookingRequests(ledger, null).changed, false);
  assertEqual(mergeServerSaleBookingRequests(ledger, []).bookings, ledger, "same array returned when unchanged");
  assertEqual(
    mergeServerSaleBookingRequests(ledger, [makeRecord({ id: "a" })]).changed,
    false,
    "identical server state is not a change"
  );

  // --- merge: requests this browser never tracked are added, newest first ---
  const added = mergeServerSaleBookingRequests(
    [makeTracked({ id: "a", submittedAt: "2026-12-01T10:00:00" })],
    [
      makeRecord({ id: "a" }),
      makeRecord({ id: "b", created_at: "2026-12-03T08:00:00", status: "Confirmed", booking_id: "booking-b" }),
      makeRecord({ id: "c", created_at: "2026-11-20T08:00:00", status: "Rejected", rejection_reason: "Unit withdrawn" }),
    ]
  );
  assertEqual(added.changed, true);
  assertEqual(added.bookings.map((b) => b.id).join(","), "b,a,c", "sorted newest first");
  assertEqual(added.bookings[0]?.confirmedBookingId, "booking-b");
  assertEqual(added.bookings[2]?.rejectionReason, "Unit withdrawn");
  assertEqual(ledger.length, 1, "input ledger is not mutated");

  // --- merge: status only moves forward ---
  const forward = mergeServerSaleBookingRequests(
    [makeTracked({ id: "a", status: "Requested" })],
    [makeRecord({ id: "a", status: "Approved", booking_id: "booking-a", agreed_price: "8500000.00" })]
  );
  assertEqual(forward.bookings[0]?.status, "Approved");
  assertEqual(forward.bookings[0]?.confirmedBookingId, "booking-a");
  assertEqual(forward.bookings[0]?.agreedPrice, "8500000.00");
  assertEqual(forward.bookings[0]?.amount, "8500000.00");

  const noDowngrade = mergeServerSaleBookingRequests(
    [makeTracked({ id: "a", status: "Confirmed" })],
    [makeRecord({ id: "a", status: "Approved" })]
  );
  assertEqual(noDowngrade.changed, false, "a stale server row never downgrades a confirmed request");

  const terminal = mergeServerSaleBookingRequests(
    [makeTracked({ id: "a", status: "Approved" })],
    [makeRecord({ id: "a", status: "Cancelled" })]
  );
  assertEqual(terminal.bookings[0]?.status, "Cancelled", "a terminal server status always applies");

  // --- merge: richer local detail is kept ---
  const keepLocal = mergeServerSaleBookingRequests(
    [
      makeTracked({
        id: "a",
        status: "Approved",
        agreedPrice: "8700000.00",
        amount: "8700000.00",
        leadName: "Vanya R",
        agreementStatus: "Signed",
        agreementText: "Local terms",
        customerSignedName: "Vanya R",
      }),
    ],
    [makeRecord({ id: "a", status: "Approved", agreed_price: "8800000.00", agreement_status: "Prepared" })]
  );
  assertEqual(keepLocal.changed, false);
  assertEqual(keepLocal.bookings[0]?.agreementStatus, "Signed", "a recorded signature is never replaced");
  assertEqual(keepLocal.bookings[0]?.agreedPrice, "8700000.00", "an existing agreed price is not overwritten");
  assertEqual(keepLocal.bookings[0]?.agreementText, "Local terms");

  const signedOnServer = mergeServerSaleBookingRequests(
    [makeTracked({ id: "a", status: "Approved", agreementStatus: "Prepared" })],
    [makeRecord({ id: "a", status: "Approved", agreement_status: "Signed" })]
  );
  assertEqual(signedOnServer.bookings[0]?.agreementStatus, "Signed", "server signature is picked up");

  // --- merge: company-confirmed token replaces the provisional one and keeps it for reference ---
  const token = mergeServerSaleBookingRequests(
    [makeTracked({ id: "a", status: "Approved", bookingTokenAmount: "100000.00" })],
    [makeRecord({ id: "a", status: "Approved", confirmed_booking_amount: "150000.00" })]
  );
  assertEqual(token.bookings[0]?.bookingTokenAmount, "150000.00");
  assertEqual(token.bookings[0]?.provisionalBookingAmount, "100000.00");
  assertEqual(token.bookings[0]?.isTokenCompanyConfirmed, true);

  const tokenAlreadyConfirmed = mergeServerSaleBookingRequests(
    [makeTracked({ id: "a", status: "Approved", bookingTokenAmount: "150000.00", isTokenCompanyConfirmed: true })],
    [makeRecord({ id: "a", status: "Approved", confirmed_booking_amount: "150000.00" })]
  );
  assertEqual(tokenAlreadyConfirmed.changed, false, "a token already confirmed locally is left alone");

  // --- merge: a missing buyer name is filled once, then the ledger is stable ---
  const nameless = mergeServerSaleBookingRequests(
    [makeTracked({ id: "a", leadName: undefined })],
    [makeRecord({ id: "a" })]
  );
  assertEqual(nameless.changed, true);
  assertEqual(nameless.bookings[0]?.leadName, "Vanya");
  assertEqual(
    mergeServerSaleBookingRequests(nameless.bookings, [makeRecord({ id: "a" })]).changed,
    false,
    "a second merge of the same server state changes nothing"
  );

  // --- merge: malformed server rows are skipped ---
  const malformed = mergeServerSaleBookingRequests(ledger, [
    { ...makeRecord({ id: "x" }), id: "" },
  ]);
  assertEqual(malformed.changed, false);

  console.log("All agencyBookingSync unit tests passed.");
}

runTests();
