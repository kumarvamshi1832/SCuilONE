import { apiClient } from "./authService";
import type {
  AmcCreate,
  AmcRenewRequest,
  AmcRenewResult,
  ChangeRequestCreate,
  ChangeRequestDecision,
  ChangeRequestDecisionResult,
  ChangeRequestImpactUpdate,
  ChangeRequestSummary,
  ProjectExpense,
  ProjectExpenseCreate,
  ProjectFinancialSummary,
  ProjectHandoverCompleteResult,
  ProjectHandoverResult,
  ProjectHandoverUpsert,
  ProjectHealthResponse,
  ProjectPhase,
  ProjectPhaseCreate,
  ProjectPhaseUpdate,
  ProjectTask,
  ProjectTaskCreate,
  ProjectTaskUpdate,
  SlaPolicy,
  SlaPolicyCreate,
  SoftwareAmc,
  SoftwareSupportTicketCreate,
  SoftwareSupportTicketCreated,
  SoftwareWarranty,
  WarrantyCreate,
} from "../types/softwareLifecycle";

/**
 * Software CRM delivery lifecycle API.
 *
 *  Projects   /api/v1/software-projects/{id}/...   permissions: software_project.view | software_project.update
 *             financial-dashboard needs software_invoice.view; expense decisions need software_invoice.create
 *  Changes    /api/v1/software-change-requests     permissions: software_project.view | software_project.update
 *  Support    /api/v1/software-support/...         warranties: software_project.*, AMCs: software_contract.*,
 *                                                   SLA policies and ticket actions: support_ticket.*
 *
 * All calls are tenant-scoped by the backend. Errors are thrown as-is (axios) so callers can show the server's
 * `detail` (see extractBackendDetail in softwareRequestManager).
 */

const PROJECTS = "/api/v1/software-projects";
const CHANGES = "/api/v1/software-change-requests";
const SUPPORT = "/api/v1/software-support";

/* ------------------------------------------------------------------ phases */

export const listProjectPhases = async (projectId: string): Promise<ProjectPhase[]> =>
  (await apiClient.get<ProjectPhase[]>(`${PROJECTS}/${projectId}/phases`)).data;

export const createProjectPhase = async (projectId: string, payload: ProjectPhaseCreate) =>
  (await apiClient.post<{ id: string; name: string; status: string }>(`${PROJECTS}/${projectId}/phases`, payload)).data;

export const updateProjectPhase = async (projectId: string, phaseId: string, payload: ProjectPhaseUpdate) =>
  (await apiClient.patch(`${PROJECTS}/${projectId}/phases/${phaseId}`, payload)).data;

/* ------------------------------------------------------------------ tasks */

export const listProjectTasks = async (
  projectId: string,
  params: { status?: string; limit?: number; offset?: number } = {}
): Promise<ProjectTask[]> =>
  (await apiClient.get<ProjectTask[]>(`${PROJECTS}/${projectId}/tasks`, { params })).data;

export const createProjectTask = async (projectId: string, payload: ProjectTaskCreate) =>
  (await apiClient.post<{ id: string; title: string; status: string }>(`${PROJECTS}/${projectId}/tasks`, payload)).data;

export const updateProjectTask = async (projectId: string, taskId: string, payload: ProjectTaskUpdate) =>
  (await apiClient.patch(`${PROJECTS}/${projectId}/tasks/${taskId}`, payload)).data;

/* ------------------------------------------------------------------ health & financials */

export const getProjectHealth = async (projectId: string): Promise<ProjectHealthResponse> =>
  (await apiClient.get<ProjectHealthResponse>(`${PROJECTS}/${projectId}/health`)).data;

export const getProjectFinancialDashboard = async (projectId: string): Promise<ProjectFinancialSummary> =>
  (await apiClient.get<ProjectFinancialSummary>(`${PROJECTS}/${projectId}/financial-dashboard`)).data;

/* ------------------------------------------------------------------ change requests */

export const listChangeRequests = async (
  params: { project_id?: string; status?: string } = {}
): Promise<ChangeRequestSummary[]> =>
  (await apiClient.get<ChangeRequestSummary[]>(CHANGES, { params })).data;

export const createChangeRequest = async (payload: ChangeRequestCreate) =>
  (await apiClient.post<{ id: string; request_number: string; status: string }>(CHANGES, payload)).data;

export const assessChangeRequestImpact = async (crId: string, payload: ChangeRequestImpactUpdate) =>
  (await apiClient.post<{ id: string; request_number: string; status: string }>(`${CHANGES}/${crId}/impact`, payload)).data;

export const decideChangeRequest = async (
  crId: string,
  payload: ChangeRequestDecision
): Promise<ChangeRequestDecisionResult> =>
  (await apiClient.post<ChangeRequestDecisionResult>(`${CHANGES}/${crId}/decision`, payload)).data;

/* ------------------------------------------------------------------ expenses */

export const listProjectExpenses = async (projectId: string): Promise<ProjectExpense[]> =>
  (await apiClient.get<ProjectExpense[]>(`${PROJECTS}/${projectId}/expenses`)).data;

export const createProjectExpense = async (projectId: string, payload: ProjectExpenseCreate) =>
  (await apiClient.post<{ id: string; approval_status: string }>(`${PROJECTS}/${projectId}/expenses`, payload)).data;

export const decideProjectExpense = async (
  projectId: string,
  expenseId: string,
  payload: { decision: "Approved" | "Rejected"; rejection_reason?: string | null }
) => (await apiClient.post<{ id: string; approval_status: string }>(
  `${PROJECTS}/${projectId}/expenses/${expenseId}/decision`,
  payload
)).data;

/* ------------------------------------------------------------------ handover */

export const upsertProjectHandover = async (
  projectId: string,
  payload: ProjectHandoverUpsert
): Promise<ProjectHandoverResult> =>
  (await apiClient.put<ProjectHandoverResult>(`${PROJECTS}/${projectId}/handover`, payload)).data;

export const completeProjectHandover = async (
  projectId: string,
  overrideUnpaid?: boolean
): Promise<ProjectHandoverCompleteResult> =>
  (
    await apiClient.post<ProjectHandoverCompleteResult>(
      `${PROJECTS}/${projectId}/handover/complete`,
      undefined,
      overrideUnpaid !== undefined ? { params: { override_unpaid: overrideUnpaid } } : undefined
    )
  ).data;

/* ------------------------------------------------------------------ warranties, AMCs, SLA, tickets */

export const listWarranties = async (params: { project_id?: string } = {}): Promise<SoftwareWarranty[]> =>
  (await apiClient.get<SoftwareWarranty[]>(`${SUPPORT}/warranties`, { params })).data;

export const createWarranty = async (payload: WarrantyCreate) =>
  (await apiClient.post<{ id: string; status: string }>(`${SUPPORT}/warranties`, payload)).data;

export const listAmcs = async (params: { project_id?: string; status?: string } = {}): Promise<SoftwareAmc[]> =>
  (await apiClient.get<SoftwareAmc[]>(`${SUPPORT}/amcs`, { params })).data;

export const createAmc = async (payload: AmcCreate) =>
  (await apiClient.post<{ id: string; amc_number?: string; status: string }>(`${SUPPORT}/amcs`, payload)).data;

export const renewAmc = async (amcId: string, payload: AmcRenewRequest): Promise<AmcRenewResult> =>
  (await apiClient.post<AmcRenewResult>(`${SUPPORT}/amcs/${amcId}/renew`, payload)).data;

export const listSlaPolicies = async (): Promise<SlaPolicy[]> =>
  (await apiClient.get<SlaPolicy[]>(`${SUPPORT}/sla-policies`)).data;

export const createSlaPolicy = async (payload: SlaPolicyCreate) =>
  (await apiClient.post<{ id: string; name: string }>(`${SUPPORT}/sla-policies`, payload)).data;

export const createSoftwareSupportTicket = async (
  payload: SoftwareSupportTicketCreate
): Promise<SoftwareSupportTicketCreated> =>
  (await apiClient.post<SoftwareSupportTicketCreated>(`${SUPPORT}/tickets`, payload)).data;

export const pauseTicketSla = async (ticketId: string) =>
  (await apiClient.post<{ ticket_id: string; sla_paused_at: string | null }>(`${SUPPORT}/tickets/${ticketId}/sla/pause`)).data;

export const resumeTicketSla = async (ticketId: string) =>
  (await apiClient.post<Record<string, unknown>>(`${SUPPORT}/tickets/${ticketId}/sla/resume`)).data;

export const recordTicketFirstResponse = async (ticketId: string) =>
  (await apiClient.post<{
    ticket_id: string;
    first_responded_at: string | null;
    first_response_breached?: boolean;
    already_recorded?: boolean;
  }>(`${SUPPORT}/tickets/${ticketId}/first-response`)).data;

export const escalateTicket = async (ticketId: string, escalateToUserId?: string) =>
  (await apiClient.post<{ ticket_id: string; escalated_at: string | null; escalated_to_user_id: string | null }>(
    `${SUPPORT}/tickets/${ticketId}/escalate`,
    undefined,
    { params: escalateToUserId ? { escalate_to_user_id: escalateToUserId } : undefined }
  )).data;

export const reopenTicket = async (ticketId: string) =>
  (await apiClient.post<{ ticket_id: string; status: string; reopen_count: number }>(
    `${SUPPORT}/tickets/${ticketId}/reopen`
  )).data;
