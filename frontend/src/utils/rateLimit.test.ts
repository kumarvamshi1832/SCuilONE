import { isRateLimitError, rateLimitMessage } from "./rateLimit";

// Local assertion helper (the frontend has no Node typings; the other *.test.ts files do the same).
const assert = {
  equal<T>(actual: T, expected: T, message?: string): void {
    if (actual !== expected) {
      throw new Error(`${message ?? "Assertion failed"}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
    }
  },
};

/**
 * SlowAPI answers HTTP 429 with {"error": "Rate limit exceeded: ..."} and a Retry-After header (seconds).
 * Other error shapes must not be mistaken for rate limiting.
 */
function run(): void {
  const withHeaders = (status: number, headers?: Record<string, unknown>) => ({
    response: { status, data: { error: "Rate limit exceeded: 5 per 1 minute" }, headers },
  });

  assert.equal(isRateLimitError(withHeaders(429)), true);
  assert.equal(isRateLimitError(withHeaders(401)), false);
  assert.equal(isRateLimitError(null), false);
  assert.equal(isRateLimitError(new Error("boom")), false);
  console.log("✓ Test 1: only HTTP 429 is treated as a rate-limit error");

  assert.equal(rateLimitMessage(withHeaders(401)), null);
  assert.equal(rateLimitMessage(withHeaders(500)), null);
  assert.equal(rateLimitMessage(undefined), null);
  console.log("✓ Test 2: non-429 errors produce no rate-limit message");

  assert.equal(rateLimitMessage(withHeaders(429)), "Too many attempts. Please wait a minute and try again.");
  assert.equal(
    rateLimitMessage(withHeaders(429, { "retry-after": "1" })),
    "Too many attempts. Please wait 1 second and try again."
  );
  assert.equal(
    rateLimitMessage(withHeaders(429, { "retry-after": "42" })),
    "Too many attempts. Please wait 42 seconds and try again."
  );
  console.log("✓ Test 3: Retry-After seconds are shown, with a safe default when the header is missing");

  assert.equal(
    rateLimitMessage(withHeaders(429, { "retry-after": "60" })),
    "Too many attempts. Please wait 1 minute and try again."
  );
  assert.equal(
    rateLimitMessage(withHeaders(429, { "Retry-After": "130" })),
    "Too many attempts. Please wait 3 minutes and try again."
  );
  console.log("✓ Test 4: longer waits are rounded up to whole minutes; header name casing is irrelevant");

  const axiosHeaders = { get: (name: string) => (name === "retry-after" ? "7" : undefined) };
  assert.equal(
    rateLimitMessage({ response: { status: 429, headers: axiosHeaders } }),
    "Too many attempts. Please wait 7 seconds and try again."
  );
  assert.equal(
    rateLimitMessage(withHeaders(429, { "retry-after": "not-a-number" })),
    "Too many attempts. Please wait a minute and try again."
  );
  assert.equal(
    rateLimitMessage(withHeaders(429, { "retry-after": "0" })),
    "Too many attempts. Please wait a minute and try again."
  );
  console.log("✓ Test 5: AxiosHeaders objects are supported and invalid values fall back to the default");

  console.log("All rateLimit unit tests passed.");
}

run();
