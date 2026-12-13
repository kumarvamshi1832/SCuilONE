/**
 * Real Estate Agency Workflows, Pipelines, Commissions & Owner Mandate Types.
 * Mirrors backend/app/schemas/agency_workflow.py and backend/app/schemas/finance_portals.py.
 */

export interface AgencyDashboardSummary {
  agency_id: string;
  agency_code?: string | null;
  operating_mode: "free_external" | "paid_tenant" | string;
  can_manage_independent_crm?: boolean;
  connections: {
    total: number;
    active: number;
    pending: number;
    suspended: number;
    terminated: number;
  };
  authorized_inventory_count: number;
  pipeline: {
    leads: number;
    active_requirements: number;
    shortlists: number;
    site_visits: number;
    offers: number;
    sale_booking_requests: number;
    confirmed_or_pending_bookings: number;
  };
  team_members_active: number;
}

export interface CompanyDashboardSummary {
  company_tenant_id: string;
  inventory: {
    total: number;
    available: number;
    reserved: number;
    booked?: number;
    sold?: number;
    booked_or_sold: number;
    rented_or_leased: number;
  };
  agencies: {
    active: number;
    pending: number;
    suspended: number;
    terminated: number;
  };
  bookings: {
    total: number;
    direct: number;
    agency_sourced: number;
  };
  operations_queue: {
    pending_site_visit_approvals: number;
    pending_offers: number;
    pending_agency_booking_requests: number;
    pending_payment_verifications: number;
    open_company_support_requests: number;
  };
}

export interface AgencyTeamMember {
  id: string;
  full_name: string;
  email: string;
  role: "agency_owner" | "agency_agent" | string;
  status: "Active" | "Inactive" | string;
}

export interface AgencyTeamMemberCreateRequest {
  full_name: string;
  email: string;
  phone?: string | null;
  password: string;
  role?: "agency_owner" | "agency_agent";
}

export type AgencyLeadStatus =
  | "New"
  | "Qualified"
  | "Shortlisting"
  | "Visiting"
  | "Negotiating"
  | "Booked"
  | "Closed"
  | "Lost";

export interface AgencyLead {
  id: string;
  agency_id?: string;
  full_name: string;
  email?: string | null;
  phone?: string | null;
  status: AgencyLeadStatus | string;
  source?: string;
  notes?: string | null;
  customer_consent_given?: boolean;
  customer_consent_given_at?: string | null;
  requirements_count?: number;
  shortlists_count?: number;
  requirements?: AgencyRequirement[];
  created_at?: string | null;
  updated_at?: string | null;
}

export interface AgencyLeadCreateRequest {
  full_name: string;
  email?: string | null;
  phone?: string | null;
  source?: string;
  notes?: string | null;
  customer_consent_given?: boolean;
}

export interface AgencyLeadUpdateRequest {
  full_name?: string;
  email?: string | null;
  phone?: string | null;
  source?: string;
  status?: AgencyLeadStatus | string;
  notes?: string | null;
  customer_consent_given?: boolean;
}

export interface AgencyRequirement {
  id: string;
  agency_id?: string;
  agency_lead_id: string;
  lead_name?: string | null;
  transaction_type: "Sale" | "Rent" | "Lease";
  property_type?: string | null;
  city?: string | null;
  preferred_locality?: string | null;
  bedrooms?: number | null;
  min_budget?: number | string | null;
  max_budget?: number | string | null;
  min_area?: number | string | null;
  max_area?: number | string | null;
  preferred_amenities?: string[] | null;
  lease_duration_months?: number | null;
  lock_in_months?: number | null;
  notes?: string | null;
  status?: "Active" | "Fulfilled" | "Closed" | "Cancelled" | string;
  revision_number?: number;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface AgencyRequirementCreateRequest {
  agency_lead_id: string;
  transaction_type: "Sale" | "Rent" | "Lease";
  property_type?: string | null;
  city?: string | null;
  preferred_locality?: string | null;
  bedrooms?: number | null;
  min_budget?: number | string | null;
  max_budget?: number | string | null;
  min_area?: number | string | null;
  max_area?: number | string | null;
  preferred_amenities?: string[] | null;
  lease_duration_months?: number | null;
  lock_in_months?: number | null;
  notes?: string | null;
}

export interface AgencyRequirementUpdateRequest {
  transaction_type?: "Sale" | "Rent" | "Lease";
  property_type?: string | null;
  city?: string | null;
  preferred_locality?: string | null;
  bedrooms?: number | null;
  min_budget?: number | string | null;
  max_budget?: number | string | null;
  min_area?: number | string | null;
  max_area?: number | string | null;
  preferred_amenities?: string[] | null;
  lease_duration_months?: number | null;
  lock_in_months?: number | null;
  status?: "Active" | "Fulfilled" | "Closed" | "Cancelled";
  notes?: string | null;
}

export interface CrossCompanyPropertyMatch {
  property_id: string;
  connection_id?: string | null;
  source_company_tenant_id?: string;
  company_tenant_id?: string;
  source_company_name?: string;
  company_name?: string;
  source_agency?: string;
  source_type?: "connected_company" | "own_agency" | string;
  name?: string;
  property_name?: string;
  unit_number?: string | null;
  property_type: string;
  listing_type: string;
  status?: string;
  price?: string | number | null;
  currency?: string;
  address?: string | null;
  city: string;
  state?: string | null;
  bedrooms?: number | null;
  area?: number | string | null;
  area_unit?: string | null;
  area_sqft?: number | string | null;
  match_score?: number;
  match_status?: string;
  match_reasons?: string[];
}

export interface AgencyShortlistAddRequest {
  agency_requirement_id: string;
  /** Omitted (null) for a paid agency's own listing. */
  connection_id?: string | null;
  property_id: string;
  notes?: string | null;
}

export interface AgencyShortlistRecord {
  id: string;
  agency_requirement_id: string;
  agency_lead_id: string;
  property_id: string;
  connection_id: string | null;
  source_type: "connected_company" | "own_agency";
  status: string;
  created_at: string;
}

/** A site visit on a paid agency's own listing, as its team currently has it in the CRM. */
export interface AgencyOwnSiteVisit {
  id: string;
  property_id: string;
  property_name: string;
  property_location: string;
  company_name: string;
  agency_lead_id: string | null;
  lead_name: string | null;
  scheduled_start: string;
  scheduled_end: string;
  status: string;
  company_approval_status: string;
  assigned_to_name: string | null;
  visit_instructions: string | null;
  cancellation_reason: string | null;
  agency_feedback: string | null;
  interest_level: string | null;
  updated_at: string | null;
}

export interface AgencySiteVisitRequest {
  connection_id?: string | null;
  property_id: string;
  agency_lead_id: string;
  scheduled_start: string;
  scheduled_end: string;
  notes?: string | null;
}

export interface CompanySiteVisitDecisionRequest {
  decision: "Approve" | "Reject" | "Reschedule";
  assigned_to?: string | null;
  scheduled_start?: string | null;
  scheduled_end?: string | null;
  visit_instructions?: string | null;
  reason?: string | null;
}

export interface SiteVisitFeedbackRequest {
  feedback: string;
  interest_level?: "High" | "Medium" | "Low" | "Not Interested" | null;
  mark_completed?: boolean;
}

export interface AgencyOfferCreateRequest {
  connection_id: string;
  property_id: string;
  agency_lead_id: string;
  offered_price: number | string;
  price_frequency?: "One-Time" | "Monthly" | "Yearly";
  terms?: string | null;
  expires_in_hours?: number;
}

export interface CompanyOfferDecisionRequest {
  decision: "Accept" | "Reject" | "Counteroffer";
  counter_price?: number | string | null;
  response_notes?: string | null;
}

export interface AgencySaleBookingRequestCreate {
  connection_id: string;
  property_id: string;
  agency_lead_id: string;
  agency_requirement_id?: string | null;
  accepted_offer_id?: string | null;
  proposed_price: number | string;
  booking_amount: number | string;
  payment_preference?: "Full Payment" | "Installments";
  customer_consent_confirmed: boolean;
  agency_notes?: string | null;
  /** The actual buyer's details. Each falls back to the agency lead when left out. */
  customer_name?: string | null;
  customer_email?: string | null;
  customer_phone?: string | null;
  customer_alt_phone?: string | null;
  customer_address?: string | null;
}

/** Customer portal state of a tenant contact. */
export type PortalInvitationStatus =
  | "Not Invited"
  | "Invitation Pending"
  | "Invitation Sent"
  | "Registered"
  | "Invitation Expired"
  | "Invitation Failed"
  | "Suspended";

export interface ContactPortalState {
  portal_status: PortalInvitationStatus;
  contact_status: "Active" | "Pending Invitation";
  portal_user_id: string | null;
  invited_at: string | null;
  invitation_expires_at: string | null;
  last_error: string | null;
}

/** An agency Sale booking request, as listed for the company (tenant) or the agency. */
export interface AgencySaleBookingRequestRecord {
  id: string;
  request_reference: string;
  status: "Requested" | "Approved" | "Confirmed" | "Rejected" | "Expired" | "Cancelled" | string;
  created_at: string | null;
  reviewed_at: string | null;
  agency: { id: string; name: string | null; contact_name: string | null };
  property: { id: string; name: string | null; city: string | null; unit_number: string | null; status: string | null };
  buyer: {
    name: string;
    email: string | null;
    phone: string | null;
    alternate_phone: string | null;
    address: string | null;
  };
  proposed_price: string;
  booking_amount: string;
  payment_preference: "Full Payment" | "Installments" | string;
  hold_expires_at: string | null;
  agreement_status: string;
  rejection_reason: string | null;
  booking_id: string | null;
  booking_reference: string | null;
  booking_status: string | null;
  agreed_price: string | null;
  confirmed_booking_amount: string | null;
  agency_notes?: string | null;
  company_notes?: string | null;
  payment_instructions?: string | null;
  agency_lead_id?: string;
  /** Company view only: the tenant contact linked to the approved booking. */
  contact?: ({ id: string; name: string } & Partial<ContactPortalState>) | null;
}

export interface CompanySaleBookingDecisionRequest {
  decision: "Approve" | "Reject";
  agreed_price?: number | string | null;
  booking_amount?: number | string | null;
  hold_hours?: number;
  payment_instructions?: string | null;
  agreement_text?: string | null;
  company_notes?: string | null;
  rejection_reason?: string | null;
}

export interface SaleAgreementSignRequest {
  customer_signed_name: string;
}

export interface AgencyPaymentEvidenceRequest {
  amount: number | string;
  payment_method: string;
  transaction_reference: string;
  installment_id?: string | null;
  notes?: string | null;
}

export interface CompanyPaymentVerifyRequest {
  decision: "Verify" | "Reject";
  notes?: string | null;
}

export interface AgencyRentalBookingRequestCreate {
  connection_id: string;
  property_id: string;
  agency_lead_id: string;
  booking_type?: "Rent" | "Lease";
  proposed_rent_amount: number | string;
  proposed_deposit_amount: number | string;
  advance_amount?: number | string;
  duration_months?: number | null;
  lock_in_months?: number;
  notice_period_days?: number;
  escalation_frequency_months?: number | null;
  escalation_percent?: number | string | null;
  maintenance_responsibility?: "tenant" | "owner" | "shared";
  desired_start_date?: string | null;
  notes?: string | null;
}

export interface AgencyBookingInstallmentItem {
  id: string;
  sequence?: number;
  installment_number?: number;
  name?: string | null;
  month?: string | null;
  due_date?: string | null;
  amount: string | number;
  paid_amount?: string | number | null;
  total_verified?: string | number | null;
  net_collected?: string | number | null;
  balance?: string | number | null;
  outstanding_balance?: string | number | null;
  outstanding_amount?: string | number | null;
  pending_amount?: string | number | null;
  payable_amount?: string | number | null;
  status?: string | null;
  payment_state?: string | null;
  notes?: string | null;
}

export interface AgencyBookingPaymentSummary {
  booking_id: string;
  booking_status: string;
  agreed_price: string;
  booking_amount: string;
  net_verified_paid: string;
  under_verification_amount: string;
  outstanding_balance: string;
  payment_preference?: "Full Payment" | "Installments" | string | null;
  total_installments?: number | null;
  installment_frequency?: string | null;
  installments?: AgencyBookingInstallmentItem[] | null;
  payment_plan?: {
    id?: string;
    status?: string;
    total_installments?: number | null;
    installment_frequency?: string | null;
    installments?: AgencyBookingInstallmentItem[] | null;
  } | null;
  payments: Array<{
    id: string;
    amount: string;
    payment_method: string;
    status: string;
    verified_at?: string | null;
    transaction_reference?: string | null;
    installment_id?: string | null;
    payment_date?: string | null;
    notes?: string | null;
  }>;
}

export interface AgencyCustomerCommissionCreate {
  connection_id?: string | null;
  transaction_type: "Sale" | "Rent" | "Lease";
  transaction_value: number | string;
  commission_structure?: "percentage" | "fixed" | "one_month_rent" | "custom";
  commission_rate_or_value?: number | string;
  booking_id?: string | null;
  rental_agreement_id?: string | null;
  customer_name?: string | null;
  tax_deduction?: number | string;
  other_deductions?: number | string;
  payment_received?: boolean;
  payout_reference?: string | null;
  notes?: string | null;
}

export interface AgencyCommissionsSummaryResponse {
  total_entries: number;
  eligible_total: string;
  approved_total: string;
  paid_total: string;
  by_payer?: Record<
    string,
    {
      count: number;
      paid_total: string;
      pending_total: string;
    }
  >;
  items?: Array<{
    id: string;
    company_tenant_id: string;
    payer: string;
    transaction_type: string;
    net_payable: string;
    status: string;
    payout_reference?: string | null;
    connection_id?: string | null;
    booking_id?: string | null;
    rental_agreement_id?: string | null;
    transaction_value?: string | number | null;
    commission_structure?: string | null;
    commission_rate_or_value?: string | number | null;
    gross_commission?: string | number | null;
    approved_at?: string | null;
    paid_at?: string | null;
    notes?: string | null;
    created_at?: string | null;
  }>;
}

export interface CompanyCommissionsSummaryResponse {
  /** Entries the company is responsible for (customer-side brokerage is not included). */
  total_entries: number;
  customer_side_entries?: number;
  eligible_total: string;
  approved_total: string;
  paid_total: string;
  /** Still to be paid out: eligible + approved. */
  payable_total?: string;
  eligible_count?: number;
  approved_count?: number;
  paid_count?: number;
  /** The company's commission entries (newest first). Older backends omit this list. */
  items?: Array<{
    id: string;
    agency_id?: string | null;
    connection_id?: string | null;
    booking_id?: string | null;
    rental_agreement_id?: string | null;
    payer?: string | null;
    transaction_type: string;
    transaction_value?: string | number | null;
    commission_structure?: string | null;
    commission_rate_or_value?: string | number | null;
    gross_commission?: string | number | null;
    tax_deduction?: string | number | null;
    other_deductions?: string | number | null;
    net_payable: string;
    status: string;
    payout_reference?: string | null;
    approved_at?: string | null;
    paid_at?: string | null;
    notes?: string | null;
    created_at?: string | null;
    updated_at?: string | null;
  }>;
}

export interface CompanyCommissionCalculateRequest {
  connection_id: string;
  transaction_type: "Sale" | "Rent" | "Lease";
  transaction_value: number | string;
  booking_id?: string | null;
  rental_agreement_id?: string | null;
  tax_deduction?: number | string;
  other_deductions?: number | string;
  notes?: string | null;
}

export interface CompanyCommissionActionRequest {
  action: "Approve" | "MarkPaid" | "Reverse";
  payout_reference?: string | null;
  notes?: string | null;
}

export interface LeaseEscalationPreviewRequest {
  base_rent: number | string;
  duration_months: number;
  escalation_frequency_months?: number;
  escalation_percent?: number | string;
}

export interface LeaseEscalationPeriod {
  year: number;
  month_start: number;
  month_end: number;
  monthly_rent: string;
  total_for_period: string;
}

export interface LeaseEscalationPreviewResponse {
  base_rent: string;
  duration_months: number;
  escalation_frequency_months: number;
  escalation_percent: string;
  schedule: LeaseEscalationPeriod[];
}

export interface FreeAgencyUpgradeRequest {
  company_name?: string | null;
  gst_number?: string | null;
  rera_registration_number?: string | null;
  city?: string | null;
  state?: string | null;
  office_address?: string | null;
}

export interface EntityAwareSupportCreateRequest {
  booking_id: string;
  issue_type:
    | "property_defect"
    | "rental_maintenance"
    | "booking_clarification"
    | "agency_complaint"
    | "payment_verification";
  subject: string;
  description: string;
  priority?: "Low" | "Medium" | "High" | "Urgent";
}
