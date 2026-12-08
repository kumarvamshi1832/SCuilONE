/**
 * Response shapes of the tenant-CRM endpoints the Paid Agency dashboard reads.
 * Each interface lists only keys the backend actually returns:
 *  - reports summary: backend/app/routes/reports.py (get_reports_summary)
 *  - site visits:     backend/app/schemas/site_visit.py (SiteVisitResponse)
 *  - activities:      backend/app/schemas/activity.py (ActivityResponse)
 *  - properties:      backend/app/schemas/property.py (PropertyResponse); see types/property.ts
 */

export interface CrmStatusCount {
  status: string;
  count: number;
}

export interface CrmPipelineStageCount {
  pipeline_name: string;
  stage_name: string;
  count: number;
}

export interface CrmReportsSummary {
  filters: { start_date: string | null; end_date: string | null };
  sales: {
    total_deals: number;
    won_deals: number;
    lost_deals: number;
    open_deals: number;
    won_revenue: number;
  };
  leads: {
    total_leads: number;
    qualified_leads: number;
    /** Qualified leads as a percentage of all CRM leads (not a lead-to-deal rate). */
    conversion_rate: number;
    status_breakdown: CrmStatusCount[];
  };
  pipeline: CrmPipelineStageCount[];
  tasks: {
    total_tasks: number;
    pending_tasks: number;
    completed_tasks: number;
    overdue_tasks: number;
    status_breakdown: CrmStatusCount[];
  };
}

/** Own-tenant site visit. The API returns no property or client name for these rows. */
export interface CrmSiteVisit {
  id: string;
  tenant_id: string;
  property_match_id: string | null;
  assigned_to: string | null;
  created_by: string | null;
  scheduled_start: string;
  scheduled_end: string;
  status: "Requested" | "Scheduled" | "Completed" | "Cancelled" | "Rescheduled" | "No-show" | string;
  outcome: string | null;
  buyer_feedback: string | null;
  interest_level: string | null;
  follow_up_required: boolean;
  follow_up_date: string | null;
  cancellation_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface CrmActivity {
  id: string;
  tenant_id: string;
  title: string;
  description: string | null;
  activity_type: "Task" | "Call" | "Meeting" | string;
  status: "Pending" | "In Progress" | "Completed" | "Cancelled" | string;
  priority: "Low" | "Medium" | "High" | string;
  due_date: string | null;
  assigned_to: string | null;
  created_at: string;
  updated_at: string;
}

/** The subset of PropertyResponse the agency screens read. */
export interface CrmOwnPropertyRow {
  id: string;
  status: string;
  listing_type: string;
  /** Used to name saved shortlists. */
  name?: string;
  city?: string | null;
  unit_number?: string | null;
}

export interface OwnPropertyInventory {
  rows: CrmOwnPropertyRow[];
  /** True when the page cap was reached, so the counts are a lower bound. */
  truncated: boolean;
}

/** Own-CRM site visits from two capped reads. */
export interface CrmSiteVisitList {
  visits: CrmSiteVisit[];
  /** The upcoming read filled its page, so there may be more upcoming visits. */
  upcomingTruncated: boolean;
  /** The newest-first read filled its page, so older visits were not checked. */
  recentTruncated: boolean;
}

/** One dashboard data source: what state it is in and, when ready, its data. */
export type CrmSourceState<T> =
  | { status: "loading" }
  /** `stale`: a later reload failed and this is the data from the last successful one. */
  | { status: "ready"; data: T; stale?: boolean }
  | { status: "denied"; message: string }
  | { status: "error"; message: string };
