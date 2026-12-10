/** Mirrors backend/app/routes/webhooks.py (`/api/v1/webhooks`). */

/** `SUPPORTED_WEBHOOK_EVENTS` in backend/app/services/webhook_service.py. No endpoint lists them. */
export const WEBHOOK_EVENTS = [
  "lead.created",
  "lead.converted",
  "estimate.sent",
  "estimate.accepted",
  "contract.signed",
  "project.created",
  "milestone.approved",
  "invoice.sent",
  "invoice.paid",
  "support_ticket.created",
] as const;

/** Subscribes an endpoint to every event. */
export const ALL_EVENTS = "*";

export type WebhookChannel = "generic" | "slack";

export interface WebhookEndpoint {
  id: string;
  tenant_id: string;
  name: string;
  channel_type: WebhookChannel;
  url: string;
  subscribed_events: string[];
  is_active: boolean;
  created_at: string | null;
}

/** Returned only by create and rotate-secret; the secret cannot be read again afterwards. */
export interface WebhookEndpointWithSecret extends WebhookEndpoint {
  signing_secret: string;
}

/** `WebhookCreateIn`. */
export interface WebhookCreateInput {
  name: string;
  channel_type: WebhookChannel;
  url: string;
  subscribed_events: string[];
}

export interface WebhookTestResult {
  queued: number;
  event_name: string;
}

export type WebhookDeliveryStatus = "Pending" | "Delivered" | "Failed" | "Dead";

export interface WebhookDelivery {
  id: string;
  event_id: string;
  event_name: string;
  status: WebhookDeliveryStatus;
  attempts: number;
  last_response_code: number | null;
  last_error: string | null;
  next_retry_at: string | null;
  delivered_at: string | null;
  created_at: string | null;
}

export type InboundProvider = "github" | "jira";

export const INBOUND_TARGET_STATUSES = ["Todo", "In Progress", "In Review", "Completed"] as const;
export type InboundTargetStatus = (typeof INBOUND_TARGET_STATUSES)[number];

/** `ProjectInboundWebhookUpsertIn`. Omit `secret` to have the server generate one (12 to 200 characters otherwise). */
export interface InboundWebhookInput {
  provider: InboundProvider;
  target_status: InboundTargetStatus;
  secret?: string;
}

/** A saved integration as listed by `GET /inbound`. The secret is not returned. */
export interface InboundWebhookConfig {
  id: string;
  project_id: string;
  project_number: string;
  project_name: string;
  provider: InboundProvider;
  target_status: InboundTargetStatus;
  is_active: boolean;
  /** Path on the API host. */
  webhook_url: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface InboundWebhookResult {
  id: string;
  project_id: string;
  provider: InboundProvider;
  target_status: InboundTargetStatus;
  /** Path on the API host. */
  webhook_url: string;
  secret: string;
}
