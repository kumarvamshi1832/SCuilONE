/**
 * Software contract lifecycle contracts (versions, amendments, sign evidence, renewal, termination).
 * Mirrors backend/app/schemas/software_crm_lifecycle.py and the response dicts in
 * backend/app/routes/software_delivery_lifecycle.py (PHASE 7).
 */

export interface ContractVersion {
  id: string;
  version_number: number;
  is_amendment: boolean;
  amendment_reason: string | null;
  additional_cost: number;
  additional_days: number | null;
  status: string;
  document_url: string | null;
  document_sha256: string | null;
  signer_name: string | null;
  signed_at: string | null;
  created_at: string;
}

export interface ContractAmendmentCreate {
  change_request_id?: string | null;
  /** min length 3 */
  amendment_reason: string;
  /** >= 0 */
  additional_cost?: number;
  /** >= 0 */
  additional_days?: number;
  document_url?: string | null;
  warranty_terms?: string | null;
  ip_ownership_terms?: string | null;
  confidentiality_terms?: string | null;
  support_maintenance_terms?: string | null;
}

export interface ContractAmendmentResult {
  id: string;
  contract_id: string;
  version_number: number;
  document_sha256: string | null;
  status: string;
}

export interface ContractSignEvidence {
  /** 2-180 characters */
  signer_name: string;
  signer_reference?: string | null;
  document_url?: string | null;
  /** must be true, otherwise the backend answers 422 */
  consent_accepted: boolean;
  consent_text?: string;
}

export interface ContractSignResult {
  contract_id: string;
  status: string;
  signer_name: string;
  signed_at: string;
  signed_document_sha256: string;
}

export interface ContractRenewalCreate {
  new_start_date: string;
  new_end_date: string;
  /** > 0 */
  new_contract_value: number;
  warranty_terms?: string | null;
  support_maintenance_terms?: string | null;
  notes?: string | null;
}

export interface ContractRenewalResult {
  original_contract_id: string;
  renewed_contract_id: string;
  contract_number: string;
}

export interface ContractTerminationRequest {
  termination_date: string;
  /** min length 5 */
  termination_reason: string;
}

export interface ContractTerminationResult {
  contract_id: string;
  status: string;
  termination_date: string;
}

export const DEFAULT_CONSENT_TEXT = "I accept the terms, scope, and deliverables of this software contract.";
