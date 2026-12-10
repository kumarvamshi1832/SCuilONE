import axios, { type AxiosInstance } from "axios";
import type {
  PublicLeadCaptureErrorKind,
  PublicLeadCaptureOutcome,
  PublicLeadCaptureRequest,
  PublicLeadCaptureResponse,
  PublicLeadFormErrors,
  PublicLeadFormValues,
} from "../types/publicLeadCapture";

/*
 * Public lead capture. The visitor is anonymous, so this deliberately does NOT use the shared
 * `apiClient` from authService: that client attaches the staff Authorization header, and its 401
 * handler would try to refresh or sign out a staff member who merely opened the public form.
 * A bare axios instance sends no token and no cookies.
 *
 * The backend can require an `X-Lead-Capture-Key` header (tenant setting `public_lead_capture_key`).
 * A key must never ship in browser code, so none is sent. See "Remaining limitations" in
 * docs/backend-frontend-gap-analysis.md.
 */

export const DEFAULT_LEAD_SOURCE = "Website Form";

export const PUBLIC_LEAD_LIMITS = {
  fullNameMin: 2,
  fullNameMax: 150,
  phoneMax: 30,
  notesMax: 2000,
  sourceMax: 100,
  websiteUrlMax: 255,
} as const;

/** Exported so tests can assert it carries no auth interceptors or default Authorization header. */
export const publicLeadClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? "",
  headers: { Accept: "application/json" },
  withCredentials: false,
  timeout: 20000,
});

export class PublicLeadCaptureError extends Error {
  readonly kind: PublicLeadCaptureErrorKind;
  readonly status?: number;
  /** Seconds the server asked the visitor to wait (429 only). */
  readonly retryAfterSeconds?: number;
  /** Field-level problems the backend reported (422 only), keyed by backend field name. */
  readonly fieldErrors?: PublicLeadFormErrors;

  constructor(
    kind: PublicLeadCaptureErrorKind,
    message: string,
    extra: { status?: number; retryAfterSeconds?: number; fieldErrors?: PublicLeadFormErrors } = {},
  ) {
    super(message);
    this.name = "PublicLeadCaptureError";
    this.kind = kind;
    this.status = extra.status;
    this.retryAfterSeconds = extra.retryAfterSeconds;
    this.fieldErrors = extra.fieldErrors;
  }
}

/* ─── Validation (mirrors PublicLeadCaptureRequest) ─── */

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

export function validatePublicLeadForm(values: PublicLeadFormValues): PublicLeadFormErrors {
  const errors: PublicLeadFormErrors = {};
  const name = values.full_name.trim();
  const email = values.email.trim();
  const phone = values.phone.trim();

  if (!name) {
    errors.full_name = "Please enter your full name.";
  } else if (name.length < PUBLIC_LEAD_LIMITS.fullNameMin) {
    errors.full_name = `Your name must be at least ${PUBLIC_LEAD_LIMITS.fullNameMin} characters.`;
  } else if (name.length > PUBLIC_LEAD_LIMITS.fullNameMax) {
    errors.full_name = `Your name can be at most ${PUBLIC_LEAD_LIMITS.fullNameMax} characters.`;
  }

  if (email && !EMAIL_PATTERN.test(email)) {
    errors.email = "Please enter a valid email address.";
  }

  if (phone.length > PUBLIC_LEAD_LIMITS.phoneMax) {
    errors.phone = `Your phone number can be at most ${PUBLIC_LEAD_LIMITS.phoneMax} characters.`;
  }

  if (values.notes.length > PUBLIC_LEAD_LIMITS.notesMax) {
    errors.notes = `Your message can be at most ${PUBLIC_LEAD_LIMITS.notesMax} characters.`;
  }

  return errors;
}

/** Clamp a `?source=` value from the share link to what the backend accepts. */
export function normalizeLeadSource(raw: string | null | undefined): string {
  const value = (raw ?? "").trim().slice(0, PUBLIC_LEAD_LIMITS.sourceMax);
  return value || DEFAULT_LEAD_SOURCE;
}

/** Build the request body from the form: blank optional fields are omitted, text is trimmed. */
export function buildPublicLeadRequest(
  values: PublicLeadFormValues,
  source: string,
): PublicLeadCaptureRequest {
  const email = values.email.trim();
  const phone = values.phone.trim();
  const notes = values.notes.trim();
  return {
    full_name: values.full_name.trim(),
    ...(email ? { email } : {}),
    ...(phone ? { phone } : {}),
    ...(notes ? { notes } : {}),
    source: normalizeLeadSource(source),
    website_url: values.website_url,
  };
}

/* ─── Response / error mapping ─── */

function describeOutcome(data: PublicLeadCaptureResponse): PublicLeadCaptureOutcome {
  if ("duplicate" in data && data.duplicate) {
    return { kind: "duplicate", message: data.message };
  }
  if (data.status === "created") {
    return { kind: "created" };
  }
  return { kind: "received" };
}

function fieldErrorsFromDetail(detail: unknown): PublicLeadFormErrors | undefined {
  if (!Array.isArray(detail)) return undefined;
  const known: Array<keyof PublicLeadFormValues> = ["full_name", "email", "phone", "notes", "website_url"];
  const out: PublicLeadFormErrors = {};
  for (const item of detail) {
    const loc = Array.isArray((item as { loc?: unknown[] })?.loc) ? (item as { loc: unknown[] }).loc : [];
    const field = loc[loc.length - 1];
    const msg = (item as { msg?: unknown })?.msg;
    if (typeof field === "string" && (known as string[]).includes(field) && typeof msg === "string") {
      out[field as keyof PublicLeadFormValues] = msg;
    }
  }
  return Object.keys(out).length ? out : undefined;
}

function toPublicLeadError(error: unknown): PublicLeadCaptureError {
  if (!axios.isAxiosError(error) || !error.response) {
    return new PublicLeadCaptureError(
      "network",
      "We could not reach the server. Please check your connection and try again.",
    );
  }
  const { status, data, headers } = error.response;
  switch (status) {
    case 404:
      return new PublicLeadCaptureError(
        "invalid_tenant",
        "This contact form is not available. The link may be incorrect or the company may no longer accept enquiries here.",
        { status },
      );
    case 401:
      return new PublicLeadCaptureError(
        "invalid_key",
        "This contact form is not configured for public use yet. Please contact the company directly.",
        { status },
      );
    case 429: {
      const retryAfter = Number(headers?.["retry-after"]);
      return new PublicLeadCaptureError(
        "rate_limited",
        "Too many submissions were sent from your connection. Please wait a moment and try again.",
        { status, retryAfterSeconds: Number.isFinite(retryAfter) && retryAfter > 0 ? retryAfter : undefined },
      );
    }
    case 422:
      return new PublicLeadCaptureError(
        "validation",
        "Some of the details you entered need attention.",
        { status, fieldErrors: fieldErrorsFromDetail((data as { detail?: unknown })?.detail) },
      );
    default:
      return new PublicLeadCaptureError(
        "server",
        "Something went wrong on our side. Please try again in a moment.",
        { status },
      );
  }
}

/** POST /api/v1/public/leads/{tenant_slug}. Resolves with what happened; rejects with PublicLeadCaptureError. */
export async function submitPublicLead(
  tenantSlug: string,
  payload: PublicLeadCaptureRequest,
  client: Pick<AxiosInstance, "post"> = publicLeadClient,
): Promise<PublicLeadCaptureOutcome> {
  try {
    const response = await client.post<PublicLeadCaptureResponse>(
      `/api/v1/public/leads/${encodeURIComponent(tenantSlug)}`,
      payload,
    );
    return describeOutcome(response.data);
  } catch (error) {
    throw toPublicLeadError(error);
  }
}

/** The link staff share: this app's origin plus the tenant UUID the backend accepts as `tenant_slug`. */
export function buildPublicLeadCaptureUrl(tenantId: string, origin: string = window.location.origin): string {
  return `${origin.replace(/\/+$/, "")}/public/leads/${encodeURIComponent(tenantId)}`;
}
