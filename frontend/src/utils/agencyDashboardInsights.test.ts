import {
  buildDailyActivity,
  computePeriodTrend,
  countByStatus,
  formatInrCompact,
  isSharedPropertyAvailable,
  istDateKey,
  parseApiTimestamp,
  selectUpcomingVisits,
  toAmount,
  buildAttentionItems,
} from "./agencyDashboardInsights";
import { formatSyncedAgo } from "../hooks/useLiveRefresh";

function assertEqual<T>(actual: T, expected: T, msg?: string): void {
  if (actual !== expected) {
    throw new Error(
      `Assertion failed: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}. ${msg || ""}`
    );
  }
}

function runTests(): void {
  // --- parseApiTimestamp: backend timestamps are UTC, with or without a zone marker ---
  assertEqual(parseApiTimestamp("2026-12-03T10:00:00")?.toISOString(), "2026-12-03T10:00:00.000Z", "naive ISO is UTC");
  assertEqual(parseApiTimestamp("2026-12-03 10:00:00")?.toISOString(), "2026-12-03T10:00:00.000Z", "space separator");
  assertEqual(parseApiTimestamp("2026-12-03T10:00:00Z")?.toISOString(), "2026-12-03T10:00:00.000Z", "explicit Z");
  assertEqual(
    parseApiTimestamp("2026-12-03T15:30:00+05:30")?.toISOString(),
    "2026-12-03T10:00:00.000Z",
    "offset respected"
  );
  assertEqual(parseApiTimestamp(""), null, "empty string");
  assertEqual(parseApiTimestamp(null), null, "null");
  assertEqual(parseApiTimestamp("not a date"), null, "garbage");

  // --- istDateKey: the IST calendar day, not the UTC one ---
  assertEqual(istDateKey(new Date("2026-12-02T18:29:59Z")), "2026-12-02", "23:59 IST stays on the 2nd");
  assertEqual(istDateKey(new Date("2026-12-02T18:30:00Z")), "2026-12-03", "00:00 IST rolls to the 3rd");

  // --- buildDailyActivity: real records bucketed per IST day, oldest first ---
  const now = new Date("2026-12-03T12:00:00Z");
  const daily = buildDailyActivity(
    [
      ["2026-12-03T05:00:00", "2026-12-03T06:00:00", "2026-12-01T20:00:00", "2026-11-01T00:00:00", null, "bad"],
      ["2026-12-02T10:00:00"],
    ],
    3,
    now
  );
  assertEqual(daily.length, 3, "one point per day");
  assertEqual(daily.map((d) => d.dateKey).join(","), "2026-12-01,2026-12-02,2026-12-03", "oldest first");
  assertEqual(daily[2]?.label, "3 Dec", "short label");
  assertEqual(daily[2]?.counts[0], 2, "two leads on 3 Dec");
  // 2026-12-01T20:00Z is 01:30 IST on 2 Dec.
  assertEqual(daily[1]?.counts[0], 1, "late-UTC record lands on the next IST day");
  assertEqual(daily[0]?.counts[0], 0, "nothing on 1 Dec");
  assertEqual(daily[1]?.counts[1], 1, "second series counted separately");
  assertEqual(
    daily.reduce((sum, d) => sum + (d.counts[0] ?? 0), 0),
    3,
    "records outside the window and unparseable values are ignored"
  );
  assertEqual(buildDailyActivity([[]], 14, now).every((d) => d.counts[0] === 0), true, "empty series gives zeros");

  // --- computePeriodTrend: never invents a percentage ---
  const noHistory = computePeriodTrend(["2026-12-02T00:00:00", "2026-12-01T00:00:00"], 7, now);
  assertEqual(noHistory.current, 2);
  assertEqual(noHistory.previous, 0);
  assertEqual(noHistory.direction, "up");
  assertEqual(noHistory.percent, null, "no earlier window means no percentage");

  const up = computePeriodTrend(
    ["2026-12-02T00:00:00", "2026-12-01T00:00:00", "2026-11-30T00:00:00", "2026-11-22T00:00:00", "2026-11-21T00:00:00"],
    7,
    now
  );
  assertEqual(up.current, 3);
  assertEqual(up.previous, 2);
  assertEqual(up.percent, 50, "3 vs 2 is +50%");
  assertEqual(up.direction, "up");

  const down = computePeriodTrend(["2026-12-02T00:00:00", "2026-11-22T00:00:00", "2026-11-21T00:00:00"], 7, now);
  assertEqual(down.percent, -50, "1 vs 2 is -50%");
  assertEqual(down.direction, "down");

  const flat = computePeriodTrend(["2026-12-02T00:00:00", "2026-11-22T00:00:00"], 7, now);
  assertEqual(flat.direction, "flat");
  assertEqual(flat.percent, 0);

  const ignored = computePeriodTrend(["2027-01-01T00:00:00", "2026-01-01T00:00:00", null, "x"], 7, now);
  assertEqual(ignored.current, 0, "future records are not counted");
  assertEqual(ignored.previous, 0, "records older than both windows are not counted");
  assertEqual(ignored.percent, null);

  // --- isSharedPropertyAvailable: only "Available" can be shared ---
  assertEqual(isSharedPropertyAvailable("Available"), true);
  assertEqual(isSharedPropertyAvailable("  available "), true);
  for (const status of ["Booked", "Reserved", "Sold", "Rented", "Leased", "Inactive", "Unavailable", "", null, undefined]) {
    assertEqual(isSharedPropertyAvailable(status), false, `status ${String(status)} must be hidden`);
  }

  // --- countByStatus ---
  const counts = countByStatus(["Booked", "Available", "booked", null, "Sold", "Booked"]);
  assertEqual(counts[0]?.status, "Booked");
  assertEqual(counts[0]?.count, 3, "case-insensitive grouping keeps the first label");
  assertEqual(counts.find((c) => c.status === "Unknown")?.count, 1, "missing status is Unknown");
  assertEqual(counts.reduce((sum, c) => sum + c.count, 0), 6, "every record counted once");

  // --- money ---
  assertEqual(toAmount("425000.00"), 425000);
  assertEqual(toAmount(""), 0);
  assertEqual(toAmount("abc"), 0);
  assertEqual(toAmount(null), 0);
  assertEqual(formatInrCompact("800000.00"), "₹8 L");
  assertEqual(formatInrCompact(425000), "₹4.25 L");
  assertEqual(formatInrCompact(12500000), "₹1.25 Cr");
  assertEqual(formatInrCompact(52000), "₹52 K");
  assertEqual(formatInrCompact(0), "₹0");
  assertEqual(formatInrCompact(950), "₹950");

  // --- selectUpcomingVisits: future, open, soonest first, no duplicates ---
  const upcoming = selectUpcomingVisits(
    [
      { id: "late", scheduledStart: "2026-12-10T05:00:00", status: "Scheduled" },
      { id: "soon", scheduledStart: "2026-12-04T05:00:00", status: "Scheduled" },
      { id: "soon", scheduledStart: "2026-12-04T05:00:00", status: "Scheduled" },
      { id: "past", scheduledStart: "2026-12-01T05:00:00", status: "Scheduled" },
      { id: "done", scheduledStart: "2026-12-05T05:00:00", status: "Completed" },
      { id: "cancelled", scheduledStart: "2026-12-05T05:00:00", status: "Cancelled" },
      { id: "rejected", scheduledStart: "2026-12-05T05:00:00", status: "Scheduled", companyApprovalStatus: "Rejected" },
      { id: "undated", scheduledStart: null, status: "Scheduled" },
    ],
    now
  );
  assertEqual(upcoming.map((v) => v.id).join(","), "soon,late");

  // --- formatSyncedAgo ---
  const t0 = new Date("2026-12-03T12:00:00Z");
  assertEqual(formatSyncedAgo(null), "");
  assertEqual(formatSyncedAgo(t0, t0.getTime() + 10_000), "just now");
  assertEqual(formatSyncedAgo(t0, t0.getTime() + 3 * 60_000), "3 min ago");
  assertEqual(formatSyncedAgo(t0, t0.getTime() + 2 * 3_600_000), "2 hr ago");

  // --- buildAttentionItems ---
  const token = {
    isTokenSettled: false,
    paymentStatusLabel: "Token Payment Pending",
    pendingVerificationAmount: 0,
    remainingBalance: 500,
    rejectedCount: 0,
    requestId: "r1",
    bookingId: "b1",
  };
  const attention = buildAttentionItems({
    tokens: [
      token,
      { ...token, isTokenSettled: true, paymentStatusLabel: "Partial Payment" },
      { ...token, pendingVerificationAmount: 100 },
      { ...token, paymentStatusLabel: "N/A", rejectedCount: 2 },
    ],
    bookingStatuses: ["Requested", "requested", "Approved"],
    upcomingVisitApprovals: ["Pending", "Approved", null],
    pendingConnections: 0,
  });
  assertEqual(
    attention.map((i) => `${i.group}:${i.key}:${i.count}`).join(","),
    "action:token-due:1,action:balance-due:1,pending:payment-verification:1,pending:booking-approval:2,pending:visit-approval:2"
  );
  assertEqual(attention[0]?.state?.focusRequestId, "r1");
  assertEqual(
    buildAttentionItems({ tokens: [], bookingStatuses: [], upcomingVisitApprovals: [], pendingConnections: 0 }).length,
    0
  );

  console.log("All agencyDashboardInsights unit tests passed.");
}

runTests();
