/** Mirrors backend/app/routes/software_tax.py (`/api/v1/software-tax`). */

export interface GstState {
  code: string;
  name: string;
}

export interface TaxProfile {
  id: string;
  tenant_id: string;
  legal_name: string;
  gstin: string;
  state_code: string;
  state_name: string | null;
  registered_address: string | null;
  default_sac_code: string | null;
  /** Decimal sent as a string, for example "18.00". */
  default_gst_rate: string;
  updated_at: string | null;
  compliance_note: string;
}

export interface TaxProfileResponse {
  configured: boolean;
  profile: TaxProfile | null;
}

/** `TenantTaxProfileUpsert`. The GSTIN's first two digits must equal `state_code`. */
export interface TaxProfileInput {
  legal_name: string;
  gstin: string;
  state_code: string;
  registered_address: string | null;
  default_sac_code: string | null;
  default_gst_rate: string;
}
