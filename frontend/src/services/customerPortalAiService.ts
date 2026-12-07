import { apiClient } from "./authService";
import { portalApiClient } from "./customerPortalAuthService";

/**
 * AI requirement assistant (backend/app/routes/customer_portal.py, section 11, prefix /api/v1/customer-portal/ai).
 * Backed by a local Ollama model on the server. The server validates and normalises everything the model extracts;
 * the browser only displays what the API returns and never invents assistant replies.
 *
 *   GET  /ai/status                                   customer token   {available, assistant_ready, message}   30/min
 *   POST /ai/conversations                            customer token   -> 201; resumes the open conversation unless force_new   20/min
 *   GET  /ai/conversations?status=                    customer token   own conversations, newest first
 *   GET  /ai/conversations/{id}                       customer token   full conversation with messages
 *   POST /ai/conversations/{id}/messages              customer token   {message 1-4000}; 409 when Closed/Confirmed; 429 at the per-conversation cap   15/min
 *   POST /ai/conversations/{id}/confirm               customer token   {confirmed: true, customer_notes?}; creates/updates the requirement   10/min
 *   POST /ai/conversations/{id}/revise                customer token   {correction_message? | field_updates?}; 409 when Closed   10/min
 *   GET  /ai/diagnostics                              STAFF token      audit.view; model/latency details for administrators only
 */
const BASE = "/api/v1/customer-portal/ai";

export interface AiStatus {
  available: boolean;
  assistant_ready: boolean;
  message: string;
}

export interface AiMessage {
  id: string;
  conversation_id: string;
  sender_role: "user" | "assistant" | string;
  content: string;
  extracted_delta_json: Record<string, unknown> | null;
  created_at: string;
}

export interface AiConversationSummary {
  id: string;
  industry_type: string;
  /** Active | Ready_For_Confirmation | Confirmed | Revision_In_Progress | Closed */
  status: string;
  revision_number: number;
  confirmed_revision_number: number | null;
  missing_fields_json: string[];
  unclear_fields_json: string[];
  buyer_requirement_id: string | null;
  software_requirement_id: string | null;
  confirmed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AiConversation extends AiConversationSummary {
  extracted_data_json: Record<string, unknown>;
  summary_text: string | null;
  revision_history_json: Record<string, unknown>[];
  messages: AiMessage[];
}

export interface AiDiagnostics {
  available: boolean;
  ollama_version: string | null;
  configured_model: string;
  model_present: boolean;
  latency_ms: number | null;
  error: string | null;
}

export const getAiStatus = async (): Promise<AiStatus> => (await portalApiClient.get<AiStatus>(`${BASE}/status`)).data;

export const listAiConversations = async (status?: string): Promise<AiConversationSummary[]> => {
  const response = await portalApiClient.get<AiConversationSummary[]>(`${BASE}/conversations`, { params: status ? { status } : undefined });
  return Array.isArray(response.data) ? response.data : [];
};

export const startAiConversation = async (options: { force_new?: boolean; initial_message?: string | null } = {}): Promise<AiConversation> =>
  (await portalApiClient.post<AiConversation>(`${BASE}/conversations`, options)).data;

export const getAiConversation = async (conversationId: string): Promise<AiConversation> =>
  (await portalApiClient.get<AiConversation>(`${BASE}/conversations/${conversationId}`)).data;

export const sendAiMessage = async (conversationId: string, message: string): Promise<AiConversation> =>
  (await portalApiClient.post<AiConversation>(`${BASE}/conversations/${conversationId}/messages`, { message })).data;

export const confirmAiRequirement = async (conversationId: string, customerNotes?: string | null): Promise<AiConversation> =>
  (await portalApiClient.post<AiConversation>(`${BASE}/conversations/${conversationId}/confirm`, { confirmed: true, customer_notes: customerNotes || null })).data;

export const reviseAiRequirement = async (
  conversationId: string,
  payload: { correction_message?: string | null; field_updates?: Record<string, unknown> | null }
): Promise<AiConversation> =>
  (await portalApiClient.post<AiConversation>(`${BASE}/conversations/${conversationId}/revise`, payload)).data;

/** Staff-only. Uses the CRM user token; the server requires audit.view. */
export const getStaffAiDiagnostics = async (): Promise<AiDiagnostics> => (await apiClient.get<AiDiagnostics>(`${BASE}/diagnostics`)).data;
