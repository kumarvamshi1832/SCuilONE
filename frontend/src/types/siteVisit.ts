/** Same values as the backend SiteVisitStatus. "Requested" is a visit the customer asked for from the portal; staff confirm it. */
export const SITE_VISIT_STATUSES = [
  "Requested",
  "Scheduled",
  "Completed",
  "Cancelled",
  "Rescheduled",
  "No-show",
] as const;
export type SiteVisitStatus = (typeof SITE_VISIT_STATUSES)[number];

export const SITE_VISIT_OUTCOMES = [
  "Interested",
  "Follow-up Required",
  "Not Interested",
  "Negotiation",
  "Other",
] as const;
export type SiteVisitOutcome = (typeof SITE_VISIT_OUTCOMES)[number];

export const INTEREST_LEVELS = [
  "High",
  "Medium",
  "Low",
  "Interested",
  "Maybe",
  "Not Interested",
] as const;
export type InterestLevel = (typeof INTEREST_LEVELS)[number];

export interface RelatedDealSummary {
  id: string;
  name: string;
  stage: string;
  amount?: number | null;
}

export interface RelatedTransactionSummary {
  kind: "Booking" | "Rental" | "Offer";
  id: string;
  title: string;
  status: string;
  amount?: number | null;
  route: string;
}

export interface SiteVisit {
  id: string;
  tenant_id: string;
  property_match_id: string | null;
  /** Set on agency visits or enriched internal visits. */
  property_id?: string | null;
  customer_name?: string | null;
  customer_phone?: string | null;
  customer_email?: string | null;
  customer_lead_status?: string | null;
  customer_source_label?: string | null;
  contact_id?: string | null;
  lead_id?: string | null;
  account_id?: string | null;
  company_approval_status?: string | null;
  /** The tenant's own listing, requested from its agency portal and handled like any internal visit. */
  is_own_listing_visit?: boolean;
  assigned_to?: string | null;
  created_by?: string | null;
  scheduled_start: string;
  scheduled_end: string;
  status: SiteVisitStatus | string;
  outcome?: SiteVisitOutcome | string | null;
  buyer_feedback?: string | null;
  interest_level?: InterestLevel | string | null;
  follow_up_required: boolean;
  follow_up_date?: string | null;
  cancellation_reason?: string | null;
  visit_instructions?: string | null;
  agency_feedback?: string | null;
  company_feedback?: string | null;
  customer_rating?: number | null;
  customer_portal_feedback?: string | null;
  customer_decision?: string | null;
  photo_count?: number;
  property_unit_number?: string | null;
  property_address?: string | null;
  property_city?: string | null;
  property_state?: string | null;
  property_postal_code?: string | null;
  property_price?: number | null;
  property_bedrooms?: number | null;
  property_area?: number | null;
  property_area_unit?: string | null;
  property_type?: string | null;
  property_status?: string | null;
  property_primary_image_url?: string | null;
  related_deal?: RelatedDealSummary | null;
  related_transaction?: RelatedTransactionSummary | null;
  created_at: string;
  updated_at: string;
  // Enriched UI fields
  property_name?: string | null;
  buyer_name?: string;
  assigned_to_name?: string;
}

export interface SiteVisitCreate {
  property_match_id: string;
  scheduled_start: string;
  scheduled_end: string;
  assigned_to?: string | null;
  visit_instructions?: string | null;
  notify_customer?: boolean;
}

export interface SiteVisitUpdate {
  scheduled_start?: string;
  scheduled_end?: string;
  assigned_to?: string | null;
  status?: SiteVisitStatus | string;
  outcome?: SiteVisitOutcome | string | null;
  buyer_feedback?: string | null;
  interest_level?: InterestLevel | string | null;
  follow_up_required?: boolean;
  follow_up_date?: string | null;
  cancellation_reason?: string | null;
  visit_instructions?: string | null;
}

export interface SiteVisitImage {
  id: string;
  tenant_id: string;
  site_visit_id: string;
  uploaded_by?: string | null;
  image_url: string;
  public_id: string;
  caption?: string | null;
  created_at: string;
}
