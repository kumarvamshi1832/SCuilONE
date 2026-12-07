import { portalApiClient } from "./customerPortalAuthService";
import { listChangeRequestNotices, requestNumberFromTitle, toChangeRequestNotice } from "./customerPortalChangeRequestService";

// Local assertion helper (the frontend has no Node typings; the other *.test.ts files do the same).
const assert = {
  equal<T>(actual: T, expected: T, message?: string): void {
    if (actual !== expected) throw new Error(`${message ?? "Assertion failed"}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
  },
};

// Minimal browser storage so the portal client module can load in Node.
class MemoryStorage {
  private store = new Map<string, string>();
  getItem(key: string): string | null {
    return this.store.has(key) ? (this.store.get(key) as string) : null;
  }
  setItem(key: string, value: string): void {
    this.store.set(key, value);
  }
  removeItem(key: string): void {
    this.store.delete(key);
  }
}
(globalThis as any).sessionStorage = (globalThis as any).sessionStorage ?? new MemoryStorage();
(globalThis as any).localStorage = (globalThis as any).localStorage ?? new MemoryStorage();

const note = (id: string, type: string, extra: Record<string, unknown> = {}) => ({
  id,
  title: `Title ${id}`,
  message: `Message ${id}`,
  notification_type: type,
  related_module: "software_change_requests",
  related_record_id: `cr-${id}`,
  is_read: false,
  created_at: "2026-01-01T00:00:00Z",
  ...extra,
});

async function run(): Promise<void> {
  // Filtering rules
  assert.equal(toChangeRequestNotice(note("1", "software_cr_approval"))!.changeRequestId, "cr-1");
  assert.equal(toChangeRequestNotice(note("2", "software_contract_signed")), null, "other notification types are ignored");
  assert.equal(toChangeRequestNotice(note("3", "software_cr_approval", { related_record_id: null })), null, "a notification without a request id cannot be decided");
  assert.equal(toChangeRequestNotice(note("4", "software_cr_approval", { related_module: "bookings" })), null, "the related module must match");
  console.log("✓ Test 1: only approval notifications that carry a change request id are used");

  assert.equal(requestNumberFromTitle("Change Request CR-202601-A1B2C3 Awaiting Approval"), "CR-202601-A1B2C3");
  assert.equal(requestNumberFromTitle("change request cr-202601-a1b2c3 awaiting approval"), "CR-202601-A1B2C3", "case is normalised");
  assert.equal(requestNumberFromTitle("Contract signed"), null, "no number in the text means no invented reference");
  console.log("✓ Test 1b: the request number is read from the title only when it is really there");

  // Paging: 100 + 30 notifications, 2 of the 130 are change requests.
  const calls: { offset: number; limit: number }[] = [];
  const all = Array.from({ length: 130 }, (_, i) =>
    i === 7 || i === 120 ? note(`cr${i}`, "software_cr_approval") : note(`n${i}`, "support", { related_module: "tickets", related_record_id: null })
  );
  (portalApiClient as any).get = async (_url: string, config: { params: { offset: number; limit: number } }) => {
    calls.push(config.params);
    const items = all.slice(config.params.offset, config.params.offset + config.params.limit);
    return { data: { items, total: all.length, unread_count: items.length } };
  };
  const result = await listChangeRequestNotices();
  assert.equal(result.items.length, 2, "both change requests are found across pages");
  assert.equal(result.scanned, 130);
  assert.equal(result.total, 130);
  assert.equal(calls.length, 2, "paging stops once everything was read");
  assert.equal(calls[1]!.offset, 100);
  assert.equal(calls[0]!.limit, 100, "the backend maximum page size is used");
  console.log("✓ Test 2: notifications are read page by page and change requests found on later pages");

  // Very large inbox: the scan is bounded and reported as incomplete.
  const big = Array.from({ length: 800 }, (_, i) => note(`b${i}`, "support", { related_module: "tickets", related_record_id: null }));
  let bigCalls = 0;
  (portalApiClient as any).get = async (_url: string, config: { params: { offset: number; limit: number } }) => {
    bigCalls += 1;
    return { data: { items: big.slice(config.params.offset, config.params.offset + config.params.limit), total: big.length, unread_count: 0 } };
  };
  const bounded = await listChangeRequestNotices();
  assert.equal(bigCalls, 5, "at most five pages are read");
  assert.equal(bounded.scanned, 500);
  assert.equal(bounded.total, 800, "the page can tell the customer that older notifications were not checked");
  console.log("✓ Test 3: the scan is bounded and reports when older notifications were not checked");

  // Errors propagate so the screen can show them
  (portalApiClient as any).get = async () => {
    throw { response: { status: 429 } };
  };
  let failed = false;
  try {
    await listChangeRequestNotices();
  } catch {
    failed = true;
  }
  assert.equal(failed, true);
  console.log("✓ Test 4: request failures reach the caller instead of being swallowed");

  console.log("All customerPortalChangeRequestService unit tests passed.");
}

run().catch((error) => {
  console.error(error);
  throw error;
});
