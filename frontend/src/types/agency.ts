/**
 * Real Estate Agency Collaboration & Management Types.
 * Mirrors backend/app/schemas/agency.py and backend/app/models/agency.py.
 */

export type RealEstateBusinessType = "real_estate_company" | "real_estate_agency";
export type AgencyOperatingMode = "free_external" | "paid_tenant";

export interface RealEstateBusinessProfile {
  id: string;
  legal_name: string;
  display_name: string | null;
  rera_registration_number: string | null;
  gst_number: string | null;
  pan_number: string | null;
  website: string | null;
  city: string | null;
  state: string | null;
  country: string | null;
  office_address: string | null;
  operating_cities: string[];
  specializations: string[];
  verification_status: string;
  conversion_locked: boolean;
}

export interface RealEstateBusinessProfileResponse {
  tenant_id: string;
  tenant_name: string;
  industry: string;
  business_type: RealEstateBusinessType | string;
  dashboard_type: string;
  agency_id: string | null;
  agency_code: string | null;
  profile: RealEstateBusinessProfile | null;
}

export interface RealEstateBusinessProfileUpdate {
  display_name?: string | null;
  rera_registration_number?: string | null;
  gst_number?: string | null;
  pan_number?: string | null;
  website?: string | null;
  city?: string | null;
  state?: string | null;
  country?: string | null;
  office_address?: string | null;
  operating_cities?: string[];
  specializations?: string[];
}

export type CommissionStructure = "percentage" | "fixed" | "one_month_rent" | "custom";
export type CommissionPayer = "company" | "customer" | "owner" | "split";

export interface CommissionRule {
  structure: CommissionStructure;
  value?: number | string | null;
  payer: CommissionPayer;
  calculation_basis: string;
  eligibility_conditions: string;
  trigger_event: string;
  payment_due_days: number;
  tax_and_deduction_terms?: string | null;
  cancellation_refund_treatment: string;
}

export interface CommissionTermsBundle {
  sale?: CommissionRule | null;
  rent?: CommissionRule | null;
  lease?: CommissionRule | null;
}

export interface AgencyInviteCreateRequest {
  agency_name: string;
  contact_name: string;
  email: string;
  phone: string;
  business_details?: Record<string, any> | null;
  can_sale: boolean;
  can_rent: boolean;
  can_lease: boolean;
  sharing_scope: "all_eligible" | "selected_properties";
  property_ids?: string[];
  commission_terms: CommissionTermsBundle;
  responsibilities?: Record<string, any>;
  agreement_text?: string | null;
  start_date?: string | null;
  expiry_date?: string | null;
  termination_notice_days?: number;
  expires_in_hours?: number;
}

export interface AgencyInvitationItem {
  id: string;
  invited_agency_name: string;
  invited_email: string;
  existing_agency_id: string | null;
  status: "Sent" | "Opened" | "Accepted" | "Rejected" | "Expired" | "Cancelled" | string;
  onboarding_choice?: "free_external" | "paid_tenant" | null;
  permissions: {
    sale: boolean;
    rent: boolean;
    lease: boolean;
  };
  sharing_scope: "all_eligible" | "selected_properties" | string;
  expires_at: string;
}

export interface AgencyInvitationPreviewResponse {
  invitation_id: string;
  company_name: string | null;
  invited_agency_name: string;
  existing_agency_detected: boolean;
  options: Array<{ choice: "free_external" | "paid_tenant"; label: string }>;
  proposed_permissions: { sale: boolean; rent: boolean; lease: boolean };
  proposed_sharing_scope: string;
  proposed_commission_terms: CommissionTermsBundle;
  proposed_responsibilities: Record<string, any>;
  expires_at: string;
}

export interface InvitationOnboardingRequest {
  token: string;
  onboarding_choice: "free_external" | "paid_tenant";
  password?: string | null;
  full_name?: string | null;
  rera_registration_number?: string | null;
  city?: string | null;
  state?: string | null;
  office_address?: string | null;
}

export interface AgencyAuthTokens {
  access_token: string;
  refresh_token: string;
  refresh_token_expires_at: string;
  token_type: string;
}

export interface AgencyInfo {
  id: string;
  agency_code: string;
  display_name: string;
  operating_mode: AgencyOperatingMode;
}

export interface AgencyMemberInfo {
  id: string;
  full_name: string;
  email: string;
  role: "agency_owner" | "agency_agent" | string;
}

export interface AgencyLoginResponse extends AgencyAuthTokens {
  agency: AgencyInfo;
  member: AgencyMemberInfo;
}

export interface AgencyActorMeResponse {
  agency_id: string;
  agency_code: string;
  display_name: string | null;
  operating_mode: AgencyOperatingMode;
  tenant_id: string | null;
  email: string;
  role: string;
  can_manage_independent_crm: boolean;
}

export interface CompanyAgencyConnection {
  id: string;
  company_tenant_id: string;
  company_name: string | null;
  agency_id: string;
  agency_code: string | null;
  agency_name: string | null;
  agency_operating_mode: AgencyOperatingMode | null;
  initiated_by: "company" | "agency" | string;
  status:
    | "Sent"
    | "Pending"
    | "Counterproposed"
    | "Agreement Pending"
    | "Active"
    | "Suspended"
    | "Terminated"
    | "Rejected"
    | string;
  permissions: {
    sale: boolean;
    rent: boolean;
    lease: boolean;
  };
  sharing_scope: "all_eligible" | "selected_properties" | string;
  active_agreement_version_id: string | null;
  starts_at: string | null;
  expires_at: string | null;
  termination_notice_days: number;
  post_termination_policy: string | null;
  activated_at: string | null;
  suspended_at: string | null;
  terminated_at: string | null;
  created_at: string | null;
}

export interface AgencyAgreementVersion {
  id: string;
  connection_id: string;
  version_number: number;
  proposed_by_side: "company" | "agency" | string;
  status: "Draft" | "Proposed" | "Accepted" | "Superseded" | "Rejected" | string;
  permissions: {
    sale: boolean;
    rent: boolean;
    lease: boolean;
  };
  sharing_scope: "all_eligible" | "selected_properties" | string;
  commission_terms: CommissionTermsBundle;
  responsibilities: Record<string, any>;
  agreement_text: string | null;
  effective_from: string | null;
  effective_to: string | null;
  termination_notice_days: number;
  change_summary: string | null;
  company_signed: boolean;
  company_signature_name: string | null;
  company_accepted_at: string | null;
  agency_signed: boolean;
  agency_signature_name: string | null;
  agency_accepted_at: string | null;
  created_at: string | null;
}

export interface AgencySharedProperty {
  id: string;
  property_id?: string;
  connection_id?: string;
  company_tenant_id: string;
  source_company_tenant_id?: string;
  company_name?: string;
  source_company_name?: string;
  name: string;
  property_type: string;
  listing_type: "Sale" | "Rent" | "Lease" | string;
  status: string;
  price: string | number;
  security_deposit?: string | number | null;
  currency: string;
  city: string;
  state?: string;
  address?: string;
  bedrooms?: number;
  bathrooms?: number;
  area?: string | number | null;
  area_unit?: string | null;
  area_sqft?: number;
  unit_number?: string;
  images?: Array<{ id: string; image_url: string; is_primary?: boolean }>;
  created_at?: string;
}

export interface AgencyNotificationItem {
  id: string;
  connection_id: string | null;
  property_id: string | null;
  event_type: string;
  title: string;
  message: string;
  payload: Record<string, any>;
  is_read: boolean;
  created_at: string | null;
}

export interface AgencyNotificationsResponse {
  items: AgencyNotificationItem[];
  total?: number;
  all_count?: number;
  unread_count?: number;
  skip?: number;
  limit?: number;
}
