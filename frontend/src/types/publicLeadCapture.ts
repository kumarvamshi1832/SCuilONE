/**
 * Public lead capture — contract of POST /api/v1/public/leads/{tenant_slug}
 * (backend/app/routes/leads.py `capture_public_lead`, schema `PublicLeadCaptureRequest`).
 */

/** Request body. Field names are the backend's. */
export interface PublicLeadCaptureRequest {
  full_name: string;
  email?: string | null;
  phone?: string | null;
  notes?: string | null;
  source?: string | null;
  /** Honeypot. Legitimate visitors never see or fill it. */
  website_url?: string | null;
}

/** 201 — a new lead was created. */
export interface PublicLeadCreatedResponse {
  status: "created";
  lead_id: string;
  assigned: boolean;
}

/** 201 — the same email or phone is already on file; no new lead was created. */
export interface PublicLeadDuplicateResponse {
  status: "received";
  duplicate: true;
  message: string;
}

/** 201 — returned for a filled honeypot. Nothing was created. */
export interface PublicLeadAcceptedResponse {
  status: "received";
  accepted: true;
}

export type PublicLeadCaptureResponse =
  | PublicLeadCreatedResponse
  | PublicLeadDuplicateResponse
  | PublicLeadAcceptedResponse;

/** What the page needs to know after a successful HTTP call. */
export type PublicLeadCaptureOutcome =
  | { kind: "created" }
  | { kind: "duplicate"; message: string }
  /** Accepted without creating a record (honeypot). Shown like a normal thank-you. */
  | { kind: "received" };

export type PublicLeadCaptureErrorKind =
  | "invalid_tenant" // 404
  | "invalid_key" // 401
  | "rate_limited" // 429
  | "validation" // 422
  | "network" // no response
  | "server"; // 5xx and anything else

export interface PublicLeadFormValues {
  full_name: string;
  email: string;
  phone: string;
  notes: string;
  website_url: string;
}

export type PublicLeadFormErrors = Partial<Record<keyof PublicLeadFormValues, string>>;
