import { portalApiClient } from "./customerPortalAuthService";

/**
 * Customer-portal software CRM API (backend/app/routes/software_portal.py, prefix /api/v1/customer-portal/software).
 * Uses the PORTAL client (customer token) - never the staff client. Every route is scoped by the backend to the signed-in
 * customer's own tenant/account/contact, so another customer's id answers 404.
 *
 *   POST /requirements                                      15/min   customer submits a new requirement (saved as Draft)
 *   GET  /requirements                                      30/min   customer-safe list (no internal notes)
 *   GET  /requirements/{id}/revisions                       30/min   revisions + customer-visible attachments
 *   POST /requirements/{id}/decision                        15/min   {target_status: Approved|Rejected, rejection_reason}
 *                                                                    409 unless the requirement is in "Customer Review"
 *   GET  /projects/{id}/overview                            30/min   phases, milestones, tasks, deliverables, handover
 *   POST /projects/{id}/milestones/{mid}/approve            15/min   409 when already approved
 *   POST /projects/{id}/handover/accept?acceptance_notes=   15/min   409 unless the handover is "Submitted"
 *   POST /projects/{id}/feedback                            15/min   {category, rating 1-5?, comments}
 *   POST /change-requests                                   15/min   {project_id, title, description, reason?, priority}
 *   POST /change-requests/{id}/decision                     15/min   409 unless "Awaiting Customer Approval"
 *   POST /contracts/{id}/sign                               10/min   evidence based; 409 unless Sent / Under Review
 *   GET  /warranties                                        30/min
 *   GET  /amcs                                              30/min   offered and active maintenance contracts (never Draft)
 *   POST /amcs/{id}/accept                                  15/min   409 unless "Pending Customer Acceptance"
 */
const BASE = "/api/v1/customer-portal/software";

/* ------------------------------------------------------------------ requirements */

export interface PortalSoftwareRequirement {
  id: string;
  title: string;
  description: string;
  software_type: string;
  priority: string;
  approval_status: string;
  current_revision: number;
  customer_visible_notes: string | null;
  target_date: string | null;
  approved_at: string | null;
}

export interface PortalRequirementRevisionItem {
  revision_number: number;
  status_at_revision: string | null;
  change_summary: string | null;
  customer_visible_notes: string | null;
  created_at: string;
}

export interface PortalRequirementAttachment {
  id: string;
  file_name: string;
  file_url: string;
  revision_number: number;
}

export interface PortalRequirementRevisionsResponse {
  requirement_id: string;
  revisions: PortalRequirementRevisionItem[];
  attachments: PortalRequirementAttachment[];
}

export interface PortalRequirementDecisionResult {
  requirement_id: string;
  approval_status: string;
  approved_at: string | null;
}

/** Priorities the portal endpoint accepts (differs from the staff list, which has "Critical"). */
export const PORTAL_REQUIREMENT_PRIORITIES = ["Low", "Medium", "High", "Urgent"] as const;
export type PortalRequirementPriority = (typeof PORTAL_REQUIREMENT_PRIORITIES)[number];

/** Limits from PortalSoftwareRequirementCreate (backend/app/schemas/software_crm_lifecycle.py). */
export const PORTAL_REQUIREMENT_LIMITS = {
  titleMin: 3,
  titleMax: 200,
  descriptionMin: 5,
  descriptionMax: 10000,
  listMax: 1000,
  notesMax: 4000,
} as const;

export interface PortalSoftwareRequirementCreate {
  title: string;
  description: string;
  software_type: string;
  platforms?: string | null;
  integrations?: string | null;
  min_budget?: number | null;
  max_budget?: number | null;
  currency: string;
  target_date?: string | null;
  priority: PortalRequirementPriority;
  customer_visible_notes?: string | null;
}

/** POST /requirements (15/min). Saved as a Draft for the software team; answers 201 with the customer-safe record. */
export const createPortalSoftwareRequirement = async (payload: PortalSoftwareRequirementCreate): Promise<PortalSoftwareRequirement> =>
  (await portalApiClient.post<PortalSoftwareRequirement>(`${BASE}/requirements`, payload)).data;

export const listPortalSoftwareRequirements = async (): Promise<PortalSoftwareRequirement[]> => {
  const response = await portalApiClient.get<PortalSoftwareRequirement[]>(`${BASE}/requirements`);
  return Array.isArray(response.data) ? response.data : [];
};

export const getPortalRequirementRevisionHistory = async (requirementId: string): Promise<PortalRequirementRevisionsResponse> =>
  (await portalApiClient.get<PortalRequirementRevisionsResponse>(`${BASE}/requirements/${requirementId}/revisions`)).data;

export const decidePortalSoftwareRequirement = async (
  requirementId: string,
  decision: { target_status: "Approved" | "Rejected"; rejection_reason?: string | null }
): Promise<PortalRequirementDecisionResult> =>
  (await portalApiClient.post<PortalRequirementDecisionResult>(`${BASE}/requirements/${requirementId}/decision`, decision)).data;

/* ------------------------------------------------------------------ project progress */

export interface PortalProgressOverview {
  project: {
    id: string;
    project_number: string;
    name: string;
    status: string;
    start_date: string | null;
    target_end_date: string | null;
    overall_progress_percent: number;
    health: string;
  };
  phases: { id: string; sequence: number; name: string; status: string; progress_percent: number }[];
  milestones: {
    id: string;
    name: string;
    status: string;
    due_date: string | null;
    completion_date: string | null;
    requires_customer_approval: boolean;
    customer_approved_at: string | null;
  }[];
  tasks: { id: string; title: string; status: string; priority: string; due_date: string | null }[];
  deliverables: { id: string; file_name: string; file_url: string }[];
  handover: {
    status: string;
    final_deliverables_summary: string | null;
    deliverable_urls: unknown;
    deployment_url: string | null;
    documentation_ref: string | null;
    credentials_handover_status: string | null;
    warranty_start_date: string | null;
    warranty_end_date: string | null;
    customer_accepted_at: string | null;
  } | null;
}

export const getPortalProjectOverview = async (projectId: string): Promise<PortalProgressOverview> =>
  (await portalApiClient.get<PortalProgressOverview>(`${BASE}/projects/${projectId}/overview`)).data;

/** A meeting marked "visible to customer" (GET /software/projects/{id}/meetings). Times are naive UTC. */
export interface PortalProjectMeeting {
  id: string;
  meeting_type: string;
  subject: string;
  scheduled_start: string | null;
  scheduled_end: string | null;
  location_or_link: string | null;
  status: string;
  outcome: string | null;
  next_step: string | null;
}

export const getPortalProjectMeetings = async (projectId: string): Promise<{ project_id: string; items: PortalProjectMeeting[] }> =>
  (await portalApiClient.get<{ project_id: string; items: PortalProjectMeeting[] }>(`${BASE}/projects/${projectId}/meetings`)).data;

export const approvePortalMilestone = async (
  projectId: string,
  milestoneId: string
): Promise<{ milestone_id: string; status: string; customer_approved_at: string }> =>
  (await portalApiClient.post(`${BASE}/projects/${projectId}/milestones/${milestoneId}/approve`)).data;

export const acceptPortalHandover = async (
  projectId: string,
  acceptanceNotes?: string | null
): Promise<{ handover_id: string; status: string; customer_accepted_at: string }> =>
  (
    await portalApiClient.post(`${BASE}/projects/${projectId}/handover/accept`, null, {
      // The backend declares acceptance_notes as a query parameter, not a JSON body field.
      params: acceptanceNotes && acceptanceNotes.trim() ? { acceptance_notes: acceptanceNotes.trim() } : undefined,
    })
  ).data;

export interface PortalFeedbackCreate {
  category?: string;
  /** 1-5 */
  rating?: number | null;
  /** 1-5000 characters */
  comments: string;
}

export const submitPortalProjectFeedback = async (
  projectId: string,
  payload: PortalFeedbackCreate
): Promise<{ id: string; project_id: string; rating: number | null; created_at: string }> =>
  (await portalApiClient.post(`${BASE}/projects/${projectId}/feedback`, payload)).data;

/* ------------------------------------------------------------------ change requests */

export const PORTAL_CR_PRIORITIES = ["Low", "Medium", "High", "Urgent"] as const;
export type PortalCrPriority = (typeof PORTAL_CR_PRIORITIES)[number];

export interface PortalChangeRequestCreate {
  project_id: string;
  /** 3-255 characters */
  title: string;
  /** min 5 characters */
  description: string;
  reason?: string | null;
  priority?: PortalCrPriority;
  attachments?: string[] | null;
}

export const createPortalChangeRequest = async (
  payload: PortalChangeRequestCreate
): Promise<{ id: string; request_number: string; status: string }> =>
  (await portalApiClient.post(`${BASE}/change-requests`, payload)).data;

export const decidePortalChangeRequest = async (
  changeRequestId: string,
  decision: { decision: "Approved" | "Rejected"; rejection_reason?: string | null }
): Promise<{ id: string; request_number: string; status: string; contract_amendment_id: string | null }> =>
  (await portalApiClient.post(`${BASE}/change-requests/${changeRequestId}/decision`, decision)).data;

/* ------------------------------------------------------------------ contract signing, warranties, AMC */

export interface PortalContractSignEvidence {
  /** 2-180 characters */
  signer_name: string;
  signer_reference?: string | null;
  document_url?: string | null;
  /** must be true */
  consent_accepted: boolean;
  consent_text?: string;
}

export const signPortalSoftwareContract = async (
  contractId: string,
  payload: PortalContractSignEvidence
): Promise<{ contract_id: string; status: string; signed_at: string; document_sha256: string }> =>
  (await portalApiClient.post(`${BASE}/contracts/${contractId}/sign`, payload)).data;

export interface PortalWarranty {
  id: string;
  project_id: string;
  start_date: string;
  end_date: string;
  covered_services: string | null;
  status: string;
}

export const listPortalWarranties = async (): Promise<PortalWarranty[]> => {
  const response = await portalApiClient.get<PortalWarranty[]>(`${BASE}/warranties`);
  return Array.isArray(response.data) ? response.data : [];
};

/** Item of GET /api/v1/customer-portal/software/amcs (30/min). Drafts are never returned. */
export interface PortalAmc {
  id: string;
  amc_number: string;
  project_id: string;
  project_name: string | null;
  project_code: string | null;
  start_date: string;
  end_date: string;
  maintenance_frequency: string | null;
  contract_amount: number;
  currency: string;
  covered_services: string | null;
  /** e.g. "Pending Customer Acceptance" | "Active" | ... (written by the backend) */
  status: string;
  customer_accepted_at: string | null;
}

export const listPortalAmcs = async (): Promise<PortalAmc[]> => {
  const response = await portalApiClient.get<PortalAmc[]>(`${BASE}/amcs`);
  return Array.isArray(response.data) ? response.data : [];
};

export const acceptPortalAmc = async (amcId: string): Promise<{ id: string; amc_number: string; status: string }> =>
  (await portalApiClient.post(`${BASE}/amcs/${amcId}/accept`)).data;
