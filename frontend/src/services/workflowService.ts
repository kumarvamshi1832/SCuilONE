import { apiClient } from "./authService";
import type {
  Workflow,
  WorkflowCreateRequest,
  WorkflowExecution,
  WorkflowUpdateRequest,
} from "../types/workflow";

const BASE_URL = "/api/v1/workflows";

export const getWorkflows = async (): Promise<Workflow[]> => {
  const response = await apiClient.get<Workflow[]>(`${BASE_URL}/`);
  return response.data;
};

export const getWorkflow = async (id: string): Promise<Workflow> => {
  const response = await apiClient.get<Workflow>(`${BASE_URL}/${id}`);
  return response.data;
};

export const createWorkflow = async (
  data: WorkflowCreateRequest
): Promise<Workflow> => {
  const response = await apiClient.post<Workflow>(`${BASE_URL}/`, data);
  return response.data;
};

export const updateWorkflow = async (
  id: string,
  data: WorkflowUpdateRequest
): Promise<Workflow> => {
  const response = await apiClient.put<Workflow>(`${BASE_URL}/${id}`, data);
  return response.data;
};

export const activateWorkflow = async (id: string): Promise<Workflow> => {
  const response = await apiClient.patch<Workflow>(
    `${BASE_URL}/${id}/activate`,
    {}
  );
  return response.data;
};

export const deactivateWorkflow = async (id: string): Promise<Workflow> => {
  const response = await apiClient.patch<Workflow>(
    `${BASE_URL}/${id}/deactivate`,
    {}
  );
  return response.data;
};

export const deleteWorkflow = async (id: string): Promise<void> => {
  await apiClient.delete(`${BASE_URL}/${id}`);
};

export const getWorkflowExecutions = async (
  id: string,
  limit = 50,
  offset = 0
): Promise<WorkflowExecution[]> => {
  const response = await apiClient.get<WorkflowExecution[]>(
    `${BASE_URL}/${id}/executions`,
    { params: { limit, offset } }
  );
  return response.data;
};
