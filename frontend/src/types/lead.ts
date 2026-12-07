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
  email?: string;
  phone?: string;
  source?: string;
  status: string;
  assigned_to?: string | null;
  notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface CreateLeadRequest {
  full_name: string;
  email?: string;
  phone?: string;
  source?: string;
  status?: string;
  account_id?: string | null;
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
  email?: string;
  phone?: string;
  source?: string;
  status?: string;
  account_id?: string | null;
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
