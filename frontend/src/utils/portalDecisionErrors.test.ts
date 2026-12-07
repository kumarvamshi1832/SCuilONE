import { describeDecisionFailure } from "./portalDecisionErrors";

const assert = {
  equal<T>(actual: T, expected: T, message?: string): void {
    if (actual !== expected) throw new Error(`${message ?? "Assertion failed"}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
  },
};

const failure = (status: number, detail?: unknown) => ({ response: { status, data: detail === undefined ? {} : { detail } } });

function run(): void {
  const conflict = describeDecisionFailure(failure(409, "Change request is not awaiting customer approval."), "change-request");
  assert.equal(conflict.message, "Change request is not awaiting customer approval.", "the server wording is preferred");
  assert.equal(conflict.settled, true, "a decided request must stop being offered");
  assert.equal(
    describeDecisionFailure(failure(409), "change-request").message,
    "This change request has already been decided or is no longer awaiting your approval."
  );
  console.log("✓ Test 1: duplicate or expired decisions (409) are explained and settle the item");

  const missing = describeDecisionFailure(failure(404, "Change request not found."), "change-request");
  assert.equal(missing.message, "This change request could not be found for your account. It may have been withdrawn.");
  assert.equal(missing.settled, true);
  const amcMissing = describeDecisionFailure(failure(404, "AMC not found."), "amc");
  assert.equal(amcMissing.message, "No maintenance contract with this reference was found for your account. Check the reference and try again.");
  assert.equal(amcMissing.settled, false, "a mistyped AMC reference must stay editable");
  console.log("✓ Test 2: unknown or foreign records (404) are explained per record type");

  assert.equal(describeDecisionFailure(failure(403), "amc").message, "You do not have permission to decide on this maintenance contract.");
  assert.equal(describeDecisionFailure(failure(401), "amc").message, "Your session has ended. Please sign in again.");
  assert.equal(describeDecisionFailure(failure(429), "amc").message, "Too many attempts. Please wait a minute and try again.");
  assert.equal(describeDecisionFailure({ message: "Network Error" }, "amc").message, "Unable to reach the server. Check your connection and try again.");
  assert.equal(describeDecisionFailure(failure(500), "change-request").settled, false);
  console.log("✓ Test 3: permission, session, rate-limit and network failures keep the item available");

  console.log("All portalDecisionErrors unit tests passed.");
}

run();
