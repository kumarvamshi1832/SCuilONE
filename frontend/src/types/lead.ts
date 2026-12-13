/* ─── Lead Types ─── */

export type LeadStatus = "New" | "Contacted" | "Qualified" | "Converted" | "Lost";

export type LeadSource =
  | "Website"
  | "Referral"
  | "Social Media"
  | "Walk-in"
  | "Phone Inquiry"
  | "Email Campaign"
  | "Property Portal"
  | "Other";

export interface Lead {
  id: string;
  tenant_id: string;
  account_id?: string | null;
  full_name: string;
  email?: string | null;
  phone?: string | null;
  source?: string | null;
  status: string;
  assigned_to?: string | null;
  notes?: string | null;
  first_contacted_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface CreateLeadRequest {
  full_name: string;
  email?: string | null;
  phone?: string | null;
  source?: string | null;
  status?: string;
  assigned_to?: string | null;
  notes?: string | null;
  override_capacity?: boolean;
  override_reason?: string | null;
  allow_duplicate?: boolean;
  duplicate_override_reason?: string | null;
}

export interface LeadConvertResponse {
  lead_id: string;
  lead_status: string;
  contact_id: string;
  contact_created: boolean;
  account_id?: string | null;
  account_created: boolean;
  deal_id?: string | null;
  deal_created: boolean;
  software_requirement_id?: string | null;
  software_requirement_created?: boolean;
}

export interface LeadConversionAuditItem {
  id: string;
  user_id?: string | null;
  action: string;
  module: string;
  record_id?: string | null;
  description?: string | null;
  before_data?: Record<string, unknown> | null;
  after_data?: Record<string, unknown> | null;
  created_at: string;
}

export interface UpdateLeadRequest {
  full_name?: string;
  email?: string | null;
  phone?: string | null;
  source?: string | null;
  status?: string;
  assigned_to?: string | null;
  notes?: string | null;
  override_capacity?: boolean;
  override_reason?: string | null;
}

export interface LeadConvertRequest {
  create_account: boolean;
  account_name?: string | null;
  create_deal: boolean;
  deal_name?: string | null;
  deal_amount?: number | null;
  deal_stage?: string;
  expected_close_date?: string | null;
  notes?: string | null;
  create_software_requirement?: boolean;
  software_requirement_title?: string | null;
  software_type?: string | null;
}
