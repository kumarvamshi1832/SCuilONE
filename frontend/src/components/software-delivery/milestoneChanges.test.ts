import { buildMilestoneChanges } from "./MilestonesTab";

// Local assertion helper (the frontend has no Node typings; the other *.test.ts files do the same).
const assert = {
  equal<T>(actual: T, expected: T, message?: string): void {
    if (actual !== expected) throw new Error(`${message ?? "Assertion failed"}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
  },
};

const item = {
  id: "m1",
  name: "Beta release",
  sequence: 2,
  phaseId: null,
  status: "In Progress",
  dueDate: "2026-03-01",
  completionDate: null,
  completionCondition: "QA signed off",
  deliverables: null,
  responsibleUserId: "u1",
  requiresApproval: true,
  customerVisible: true,
};

const unchangedForm = {
  name: "Beta release",
  status: "In Progress" as const,
  dueDate: "2026-03-01",
  completionDate: "",
  delayReason: "",
  completionCondition: "QA signed off",
  deliverables: "",
  responsibleId: "u1",
  requiresApproval: true,
  customerVisible: true,
};

function run(): void {
  assert.equal(Object.keys(buildMilestoneChanges(item, unchangedForm)).length, 0, "an untouched form sends nothing");
  console.log("✓ Test 1: an unchanged form produces no update");

  const statusOnly = buildMilestoneChanges(item, { ...unchangedForm, status: "Awaiting Approval" });
  assert.equal(JSON.stringify(statusOnly), JSON.stringify({ status: "Awaiting Approval" }), "only the changed field is sent");
  console.log("✓ Test 2: only the changed field is sent, so unrelated fields are not re-submitted");

  const cleared = buildMilestoneChanges(item, { ...unchangedForm, dueDate: "", responsibleId: "", completionCondition: "" });
  assert.equal(cleared.due_date, null, "clearing a date sends null, not an empty string");
  assert.equal(cleared.responsible_user_id, null);
  assert.equal(cleared.completion_condition, null);
  console.log("✓ Test 3: cleared optional fields are sent as null");

  const completed = buildMilestoneChanges(item, { ...unchangedForm, status: "Completed", completionDate: "2026-02-20" });
  assert.equal(completed.status, "Completed");
  assert.equal(completed.completion_date, "2026-02-20");
  const notCompleted = buildMilestoneChanges(item, { ...unchangedForm, completionDate: "2026-02-20" });
  assert.equal("completion_date" in notCompleted, false, "a completion date is only sent when the status is Completed");
  console.log("✓ Test 4: the completion date is sent only together with the Completed status");

  const delayed = buildMilestoneChanges(item, { ...unchangedForm, status: "Delayed", delayReason: "  Vendor late  " });
  assert.equal(delayed.delay_reason, "Vendor late");
  assert.equal("delay_reason" in buildMilestoneChanges(item, { ...unchangedForm, delayReason: "x" }), false, "a delay reason is only sent for Delayed");
  console.log("✓ Test 5: the delay reason is trimmed and sent only for Delayed");

  const flags = buildMilestoneChanges(item, { ...unchangedForm, requiresApproval: false, customerVisible: false });
  assert.equal(flags.requires_customer_approval, false);
  assert.equal(flags.is_customer_visible, false);
  console.log("✓ Test 6: switching a flag off is sent as false");

  console.log("All milestoneChanges unit tests passed.");
}

run();
