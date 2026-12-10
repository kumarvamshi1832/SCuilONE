import { apiClient } from "./authService";
import type {
  InboundWebhookConfig,
  InboundWebhookInput,
  InboundWebhookResult,
  WebhookCreateInput,
  WebhookDelivery,
  WebhookEndpoint,
  WebhookEndpointWithSecret,
  WebhookTestResult,
} from "../types/webhook";

/**
 * Webhooks API (`/api/v1/webhooks`). Every staff route needs `webhook.manage`.
 *
 * The API can create, list, test, rotate the secret of and disable an endpoint, and list its last 100 deliveries.
 * It has no edit, delete or re-enable route. Saved GitHub/Jira integrations can be listed, but not their secrets.
 * The `/inbound/github|jira/{project_id}` receivers are called by those services, never by this app.
 */
const BASE = "/api/v1/webhooks";

export const listWebhookEndpoints = async (): Promise<WebhookEndpoint[]> =>
  (await apiClient.get<{ items: WebhookEndpoint[] }>(`${BASE}/`)).data.items;

export const createWebhookEndpoint = async (payload: WebhookCreateInput): Promise<WebhookEndpointWithSecret> =>
  (await apiClient.post<WebhookEndpointWithSecret>(`${BASE}/`, payload)).data;

export const testWebhookEndpoint = async (endpointId: string): Promise<WebhookTestResult> =>
  (await apiClient.post<WebhookTestResult>(`${BASE}/${endpointId}/test`)).data;

export const rotateWebhookSecret = async (endpointId: string): Promise<WebhookEndpointWithSecret> =>
  (await apiClient.post<WebhookEndpointWithSecret>(`${BASE}/${endpointId}/rotate-secret`)).data;

export const disableWebhookEndpoint = async (endpointId: string): Promise<WebhookEndpoint> =>
  (await apiClient.post<WebhookEndpoint>(`${BASE}/${endpointId}/disable`)).data;

export const listWebhookDeliveries = async (endpointId: string): Promise<WebhookDelivery[]> =>
  (await apiClient.get<{ items: WebhookDelivery[] }>(`${BASE}/${endpointId}/deliveries`)).data.items;

export const listInboundWebhooks = async (): Promise<InboundWebhookConfig[]> =>
  (await apiClient.get<{ items: InboundWebhookConfig[] }>(`${BASE}/inbound`)).data.items;

export const configureInboundWebhook = async (
  projectId: string,
  payload: InboundWebhookInput
): Promise<InboundWebhookResult> =>
  (await apiClient.post<InboundWebhookResult>(`${BASE}/projects/${projectId}/inbound`, payload)).data;

/** The address to paste into GitHub or Jira: the configured API origin, otherwise the origin serving this app. */
export function inboundWebhookAddress(path: string): string {
  const configured = String(import.meta.env.VITE_API_BASE_URL ?? "").trim().replace(/\/+$/, "");
  const origin = /^https?:\/\//i.test(configured) ? configured : `${window.location.origin}${configured}`;
  return `${origin}${path}`;
}
