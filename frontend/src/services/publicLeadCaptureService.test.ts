import { AxiosError, AxiosHeaders, type AxiosInstance, type AxiosResponse, type InternalAxiosRequestConfig } from "axios";
import {
  DEFAULT_LEAD_SOURCE,
  PublicLeadCaptureError,
  buildPublicLeadCaptureUrl,
  buildPublicLeadRequest,
  normalizeLeadSource,
  publicLeadClient,
  submitPublicLead,
  validatePublicLeadForm,
} from "./publicLeadCaptureService";
import type { PublicLeadFormValues } from "../types/publicLeadCapture";

// Local assertion helpers (the frontend has no Node typings; the other *.test.ts files do the same).
function assertEqual<T>(actual: T, expected: T, message: string): void {
  if (actual !== expected) {
    throw new Error(`${message}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
  }
}
function assertTrue(value: unknown, message: string): void {
  if (!value) throw new Error(`${message}: expected a truthy value`);
}

const VALID: PublicLeadFormValues = {
  full_name: "Asha Rao",
  email: "asha@example.com",
  phone: "+91 98765 43210",
  notes: "Looking for a 3BHK",
  website_url: "",
};

type PostCall = { url: string; body: unknown; config: unknown };

/** A fake client: records the call and answers with a canned response or error. */
function fakeClient(answer: () => { status: number; data?: unknown; headers?: Record<string, string> } | "network") {
  const calls: PostCall[] = [];
  const client = {
    post: async (url: string, body?: unknown, config?: unknown) => {
      calls.push({ url, body, config });
      const result = answer();
      const request = { url, headers: new AxiosHeaders() } as InternalAxiosRequestConfig;
      if (result === "network") {
        throw new AxiosError("Network Error", "ERR_NETWORK", request);
      }
      const response = {
        status: result.status,
        statusText: "",
        data: result.data,
        headers: result.headers ?? {},
        config: request,
      } as AxiosResponse;
      if (result.status >= 400) {
        throw new AxiosError("failed", "ERR_BAD_REQUEST", request, undefined, response);
      }
      return response;
    },
  } as unknown as Pick<AxiosInstance, "post">;
  return { client, calls };
}

async function expectFailure(client: Pick<AxiosInstance, "post">): Promise<PublicLeadCaptureError> {
  try {
    await submitPublicLead("acme", buildPublicLeadRequest(VALID, DEFAULT_LEAD_SOURCE), client);
  } catch (error) {
    assertTrue(error instanceof PublicLeadCaptureError, "failure is a PublicLeadCaptureError");
    return error as PublicLeadCaptureError;
  }
  throw new Error("expected submitPublicLead to reject");
}

async function run(): Promise<void> {
  /* ── validation ── */
  assertEqual(Object.keys(validatePublicLeadForm(VALID)).length, 0, "valid form has no errors");
  assertTrue(validatePublicLeadForm({ ...VALID, full_name: "" }).full_name, "missing full name is rejected");
  assertTrue(validatePublicLeadForm({ ...VALID, full_name: "   " }).full_name, "blank full name is rejected");
  assertTrue(validatePublicLeadForm({ ...VALID, full_name: "A" }).full_name, "1-character name is rejected");
  assertEqual(validatePublicLeadForm({ ...VALID, full_name: "Al" }).full_name, undefined, "2-character name is accepted");
  assertTrue(validatePublicLeadForm({ ...VALID, full_name: "x".repeat(151) }).full_name, "151-character name is rejected");
  assertTrue(validatePublicLeadForm({ ...VALID, email: "not-an-email" }).email, "invalid email is rejected");
  assertTrue(validatePublicLeadForm({ ...VALID, email: "a@b" }).email, "email without a domain suffix is rejected");
  assertEqual(validatePublicLeadForm({ ...VALID, email: "" }).email, undefined, "email is optional");
  assertEqual(validatePublicLeadForm({ ...VALID, phone: "" }).phone, undefined, "phone is optional");
  assertTrue(validatePublicLeadForm({ ...VALID, phone: "1".repeat(31) }).phone, "31-character phone is rejected");
  assertTrue(validatePublicLeadForm({ ...VALID, notes: "n".repeat(2001) }).notes, "2001-character notes are rejected");
  assertEqual(validatePublicLeadForm({ ...VALID, notes: "n".repeat(2000) }).notes, undefined, "2000-character notes are accepted");

  /* ── request building: exact backend field names ── */
  const full = buildPublicLeadRequest({ ...VALID, full_name: "  Asha Rao  " }, "Website Form");
  assertEqual(full.full_name, "Asha Rao", "name is trimmed");
  assertEqual(full.email, "asha@example.com", "email is sent");
  assertEqual(full.source, "Website Form", "default source is sent");
  assertEqual(full.website_url, "", "honeypot is sent empty");
  const minimal = buildPublicLeadRequest({ ...VALID, email: "", phone: " ", notes: "" }, "");
  assertEqual("email" in minimal, false, "blank email is omitted");
  assertEqual("phone" in minimal, false, "blank phone is omitted");
  assertEqual("notes" in minimal, false, "blank notes are omitted");
  assertEqual(minimal.source, DEFAULT_LEAD_SOURCE, "blank source falls back to the default");
  assertEqual(normalizeLeadSource(null), DEFAULT_LEAD_SOURCE, "null source falls back to the default");
  assertEqual(normalizeLeadSource("x".repeat(150)).length, 100, "source is clamped to 100 characters");

  /* ── share link ── */
  assertEqual(
    buildPublicLeadCaptureUrl("11111111-2222-3333-4444-555555555555", "https://crm.example.com/"),
    "https://crm.example.com/public/leads/11111111-2222-3333-4444-555555555555",
    "share link uses the origin and the tenant id",
  );

  /* ── no authentication on the public client ── */
  const requestInterceptors = (publicLeadClient.interceptors.request as unknown as { handlers: unknown[] }).handlers;
  assertEqual(requestInterceptors.length, 0, "public client has no request interceptors (no token is attached)");
  const defaultHeaders = publicLeadClient.defaults.headers as unknown as Record<string, unknown>;
  assertEqual(defaultHeaders["Authorization"], undefined, "public client has no default Authorization header");
  assertEqual(publicLeadClient.defaults.withCredentials, false, "public client sends no cookies");

  /* ── submission outcomes ── */
  const created = fakeClient(() => ({ status: 201, data: { status: "created", lead_id: "L1", assigned: true } }));
  assertEqual((await submitPublicLead("acme corp", buildPublicLeadRequest(VALID, "Website Form"), created.client)).kind, "created", "created outcome");
  assertEqual(created.calls[0]?.url, "/api/v1/public/leads/acme%20corp", "tenant slug comes from the URL and is encoded");
  assertEqual(created.calls[0]?.config, undefined, "no per-request config, so no Authorization or capture-key header");

  const duplicate = fakeClient(() => ({ status: 201, data: { status: "received", duplicate: true, message: "We already have your inquiry." } }));
  const dupOutcome = await submitPublicLead("acme", buildPublicLeadRequest(VALID, "Website Form"), duplicate.client);
  assertEqual(dupOutcome.kind, "duplicate", "duplicate outcome");
  assertEqual(dupOutcome.kind === "duplicate" ? dupOutcome.message : "", "We already have your inquiry.", "duplicate message comes from the backend");

  const honeypot = fakeClient(() => ({ status: 201, data: { status: "received", accepted: true } }));
  const spamOutcome = await submitPublicLead("acme", buildPublicLeadRequest({ ...VALID, website_url: "http://spam.example" }, "Website Form"), honeypot.client);
  assertEqual(spamOutcome.kind, "received", "honeypot submission is accepted without claiming a lead was created");
  assertEqual((honeypot.calls[0]?.body as { website_url?: string }).website_url, "http://spam.example", "honeypot value is passed through to the backend");

  /* ── failures ── */
  assertEqual((await expectFailure(fakeClient(() => ({ status: 404, data: { detail: "Tenant not found or inactive" } })).client)).kind, "invalid_tenant", "404 -> invalid tenant");
  assertEqual((await expectFailure(fakeClient(() => ({ status: 401, data: { detail: "Invalid lead capture key" } })).client)).kind, "invalid_key", "401 -> invalid key");
  const limited = await expectFailure(fakeClient(() => ({ status: 429, data: {}, headers: { "retry-after": "42" } })).client);
  assertEqual(limited.kind, "rate_limited", "429 -> rate limited");
  assertEqual(limited.retryAfterSeconds, 42, "retry-after is read from the response");
  const invalid = await expectFailure(fakeClient(() => ({ status: 422, data: { detail: [{ loc: ["body", "email"], msg: "value is not a valid email address" }] } })).client);
  assertEqual(invalid.kind, "validation", "422 -> validation");
  assertEqual(invalid.fieldErrors?.email, "value is not a valid email address", "422 field errors are mapped to form fields");
  assertEqual((await expectFailure(fakeClient(() => ({ status: 500, data: {} })).client)).kind, "server", "500 -> server");
  assertEqual((await expectFailure(fakeClient(() => "network").client)).kind, "network", "no response -> network");

  console.log("All publicLeadCaptureService unit tests passed.");
}

run().catch((error) => {
  throw error;
});
