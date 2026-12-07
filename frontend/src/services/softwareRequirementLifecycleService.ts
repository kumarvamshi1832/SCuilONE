import { apiClient } from "./authService";
import type {
  RequirementAttachmentCreate,
  RequirementAttachmentResult,
  RequirementCompareResult,
  RequirementConvertResult,
  RequirementConvertToEstimateRequest,
  RequirementRevision,
  RequirementRevisionResult,
  RequirementRevisionUpdate,
  RequirementWorkflowAction,
  RequirementWorkflowResult,
} from "../types/softwareRequirementLifecycle";

/**
 * Requirement lifecycle API (backend/app/routes/software_delivery_lifecycle.py).
 *
 *   GET  /software-requirements/{id}/revisions                 software_requirement.view
 *   GET  /software-requirements/{id}/revisions/compare         software_requirement.view   ?from_rev&to_rev (>= 1)
 *   POST /software-requirements/{id}/revisions                 software_requirement.update -> 201
 *   POST /software-requirements/{id}/workflow                  software_requirement.update (409 for an illegal move)
 *   POST /software-requirements/{id}/attachments               software_requirement.update -> 201 (a URL, not an upload)
 *   POST /software-requirements/{id}/convert-to-estimate       software_estimate.create    -> 201
 *                                                               (409 unless Approved, or when already converted)
 */
const REQUIREMENTS = "/api/v1/software-requirements";

export const getRequirementRevisions = async (requirementId: string): Promise<RequirementRevision[]> => {
  const response = await apiClient.get<RequirementRevision[]>(`${REQUIREMENTS}/${requirementId}/revisions`);
  return Array.isArray(response.data) ? response.data : [];
};

export const compareRequirementRevisions = async (
  requirementId: string,
  fromRevision: number,
  toRevision: number
): Promise<RequirementCompareResult> =>
  (
    await apiClient.get<RequirementCompareResult>(`${REQUIREMENTS}/${requirementId}/revisions/compare`, {
      params: { from_rev: fromRevision, to_rev: toRevision },
    })
  ).data;

export const createRequirementRevision = async (requirementId: string, payload: RequirementRevisionUpdate): Promise<RequirementRevisionResult> =>
  (await apiClient.post<RequirementRevisionResult>(`${REQUIREMENTS}/${requirementId}/revisions`, payload)).data;

export const transitionRequirementWorkflow = async (requirementId: string, payload: RequirementWorkflowAction): Promise<RequirementWorkflowResult> =>
  (await apiClient.post<RequirementWorkflowResult>(`${REQUIREMENTS}/${requirementId}/workflow`, payload)).data;

export const addRequirementAttachment = async (requirementId: string, payload: RequirementAttachmentCreate): Promise<RequirementAttachmentResult> =>
  (await apiClient.post<RequirementAttachmentResult>(`${REQUIREMENTS}/${requirementId}/attachments`, payload)).data;

export const convertRequirementToEstimate = async (
  requirementId: string,
  payload: RequirementConvertToEstimateRequest
): Promise<RequirementConvertResult> =>
  (await apiClient.post<RequirementConvertResult>(`${REQUIREMENTS}/${requirementId}/convert-to-estimate`, payload)).data;
