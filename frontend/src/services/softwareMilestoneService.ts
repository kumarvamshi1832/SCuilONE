import { apiClient } from "./authService";

/**
 * Technical milestones and task attachments (backend/app/routes/software_delivery_lifecycle.py).
 *
 *   GET   /software-projects/{id}/technical-milestones                   software_project.view
 *   POST  /software-projects/{id}/technical-milestones                   software_project.update -> 201
 *   PATCH /software-projects/{id}/technical-milestones/{milestoneId}     software_project.update
 *          (409 when status "Completed" is requested for a milestone that needs customer approval and has none)
 *   POST  /software-projects/{id}/tasks/{taskId}/attachments             software_project.update -> 201 (URL based)
 */
const PROJECTS = "/api/v1/software-projects";

export const MILESTONE_STATUSES = ["Pending", "In Progress", "Awaiting Approval", "Approved", "Completed", "Delayed"] as const;
export type MilestoneStatus = (typeof MILESTONE_STATUSES)[number];

export interface TechnicalMilestone {
  id: string;
  sequence: number;
  name: string;
  phase_id: string | null;
  status: string;
  due_date: string | null;
  completion_date: string | null;
  completion_condition: string | null;
  deliverables: string | null;
  responsible_user_id: string | null;
  requires_customer_approval: boolean;
  customer_approved_at: string | null;
  is_customer_visible: boolean;
  delay_reason: string | null;
}

export interface TechnicalMilestoneCreate {
  phase_id?: string | null;
  /** >= 1 */
  sequence?: number;
  /** 2-200 characters */
  name: string;
  completion_condition?: string | null;
  deliverables?: string | null;
  due_date?: string | null;
  responsible_user_id?: string | null;
  requires_customer_approval?: boolean;
  is_customer_visible?: boolean;
}

export interface TechnicalMilestoneUpdate {
  name?: string;
  completion_condition?: string | null;
  deliverables?: string | null;
  due_date?: string | null;
  completion_date?: string | null;
  status?: MilestoneStatus;
  responsible_user_id?: string | null;
  requires_customer_approval?: boolean;
  is_customer_visible?: boolean;
  delay_reason?: string | null;
}

export interface TechnicalMilestoneCreated {
  id: string;
  project_id: string;
  name: string;
  status: string;
  due_date: string | null;
  requires_customer_approval: boolean;
  is_customer_visible: boolean;
}

export interface TechnicalMilestoneUpdated {
  id: string;
  status: string;
  completion_date: string | null;
}

export interface TaskAttachmentCreate {
  file_name: string;
  file_url: string;
  mime_type?: string | null;
  file_size?: number | null;
  is_customer_visible?: boolean;
}

export interface TaskAttachmentCreated {
  id: string;
  file_name: string;
  is_customer_visible: boolean;
}

/**
 * `GET /software-projects/{id}/technical-milestones` exists on the backend. If a server without it answers 404/405,
 * the list falls back to the "not available" notice automatically.
 */
const MILESTONE_LIST_ROUTE_AVAILABLE = true;

/** Set once the server answers that it has no milestone list route, so the screen stops re-requesting it. */
let milestoneListUnsupported = !MILESTONE_LIST_ROUTE_AVAILABLE;

/**
 * Returns `null` (instead of throwing) when the server has no list route for technical milestones
 * (it answers 404/405), so the screen can say so rather than show a failed request.
 */
export const listTechnicalMilestones = async (projectId: string): Promise<TechnicalMilestone[] | null> => {
  if (milestoneListUnsupported) return null;
  try {
    return (await apiClient.get<TechnicalMilestone[]>(`${PROJECTS}/${projectId}/technical-milestones`)).data;
  } catch (err: any) {
    const status = err?.response?.status;
    if (status === 404 || status === 405) {
      milestoneListUnsupported = true;
      return null;
    }
    throw err;
  }
};

export const createTechnicalMilestone = async (projectId: string, payload: TechnicalMilestoneCreate): Promise<TechnicalMilestoneCreated> =>
  (await apiClient.post<TechnicalMilestoneCreated>(`${PROJECTS}/${projectId}/technical-milestones`, payload)).data;

export const updateTechnicalMilestone = async (
  projectId: string,
  milestoneId: string,
  payload: TechnicalMilestoneUpdate
): Promise<TechnicalMilestoneUpdated> =>
  (await apiClient.patch<TechnicalMilestoneUpdated>(`${PROJECTS}/${projectId}/technical-milestones/${milestoneId}`, payload)).data;

export const addTaskAttachment = async (projectId: string, taskId: string, payload: TaskAttachmentCreate): Promise<TaskAttachmentCreated> =>
  (await apiClient.post<TaskAttachmentCreated>(`${PROJECTS}/${projectId}/tasks/${taskId}/attachments`, payload)).data;
