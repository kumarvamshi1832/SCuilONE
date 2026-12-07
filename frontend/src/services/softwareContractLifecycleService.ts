import { apiClient } from "./authService";
import type {
  ContractAmendmentCreate,
  ContractAmendmentResult,
  ContractRenewalCreate,
  ContractRenewalResult,
  ContractSignEvidence,
  ContractSignResult,
  ContractTerminationRequest,
  ContractTerminationResult,
  ContractVersion,
} from "../types/softwareContractLifecycle";

/**
 * Contract lifecycle API (backend/app/routes/software_delivery_lifecycle.py, PHASE 7).
 *
 *   GET  /software-contracts/{id}/versions        software_contract.view
 *   POST /software-contracts/{id}/amendments      software_contract.update   -> 201
 *   POST /software-contracts/{id}/sign-evidence   software_contract.update
 *   POST /software-contracts/{id}/renew           software_contract.create   -> 201
 *   POST /software-contracts/{id}/terminate       software_contract.update   (409 when already cancelled)
 */
const CONTRACTS = "/api/v1/software-contracts";

export const getContractVersions = async (contractId: string): Promise<ContractVersion[]> => {
  const response = await apiClient.get<ContractVersion[]>(`${CONTRACTS}/${contractId}/versions`);
  return Array.isArray(response.data) ? response.data : [];
};

export const createContractAmendment = async (contractId: string, payload: ContractAmendmentCreate): Promise<ContractAmendmentResult> =>
  (await apiClient.post<ContractAmendmentResult>(`${CONTRACTS}/${contractId}/amendments`, payload)).data;

export const recordContractSignEvidence = async (contractId: string, payload: ContractSignEvidence): Promise<ContractSignResult> =>
  (await apiClient.post<ContractSignResult>(`${CONTRACTS}/${contractId}/sign-evidence`, payload)).data;

export const renewSoftwareContract = async (contractId: string, payload: ContractRenewalCreate): Promise<ContractRenewalResult> =>
  (await apiClient.post<ContractRenewalResult>(`${CONTRACTS}/${contractId}/renew`, payload)).data;

export const terminateSoftwareContract = async (
  contractId: string,
  payload: ContractTerminationRequest
): Promise<ContractTerminationResult> =>
  (await apiClient.post<ContractTerminationResult>(`${CONTRACTS}/${contractId}/terminate`, payload)).data;
