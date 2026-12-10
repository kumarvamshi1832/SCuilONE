export interface BaseTimeTotals {
  total_tracked_minutes?: number;
  total_tracked_hours?: number;
  approved_billable_minutes?: number;
  approved_billable_hours?: number;
  non_billable_minutes: number;
  non_billable_hours: number;
  total_minutes: number;
  total_hours: number;
  billable_minutes: number;
  billable_hours: number;
  entry_count: number;
  total_logged_hours?: number;
}

export interface ProjectTimeSummary extends BaseTimeTotals {
  project_id: string;
}

export interface ProjectTaskReportItem {
  activity_id: string;
  task_title?: string;
  title?: string;
  status: string;
  total_minutes: number;
  total_hours: number;
  total_logged_hours?: number;
  billable_minutes: number;
  entry_count: number;
}

export interface ProjectTasksReport {
  project_id: string;
  tasks: ProjectTaskReportItem[];
}

export interface SprintTimeSummary extends BaseTimeTotals {
  sprint_id: string;
  sprint_name?: string;
  total_logged_hours?: number;
}

export interface TeamMemberTimeItem {
  user_id: string;
  user_name?: string;
  full_name?: string;
  total_minutes: number;
  total_hours: number;
  total_logged_hours?: number;
  billable_minutes: number;
  entry_count: number;
}

export interface TeamTimeSummary {
  project_id: string | null;
  team?: TeamMemberTimeItem[];
  team_members?: TeamMemberTimeItem[];
}

export interface BillingTimeSummary extends BaseTimeTotals {
  project_id: string | null;
}

export interface DeliveryReportFilterParams {
  from_date?: string;
  to_date?: string;
  project_id?: string;
}

/* ---------------------------------------------------------------------------------------------
 * Business reports: GET /api/v1/reports/software/*
 * These take no query filters; each covers the whole tenant. Amounts are returned as plain numbers
 * and the reports do not state a currency.
 * ------------------------------------------------------------------------------------------- */

/** GET /reports/software/pipeline (software_estimate.view) */
export interface SoftwarePipelineReport {
  requirements: { status: string; count: number }[];
  estimates: { status: string; count: number; total_amount: number }[];
  contracts: { status: string; count: number; contract_value: number }[];
}

/** GET /reports/software/estimates-conversion (software_estimate.view) */
export interface SoftwareEstimatesConversionReport {
  total_estimates: number;
  sent: number;
  accepted: number;
  rejected: number;
  expired: number;
  conversion_rate_pct: number;
  accepted_value: number;
}

/** GET /reports/software/contract-value (software_contract.view) */
export interface SoftwareContractValueReport {
  total_contracts: number;
  signed_contracts: number;
  total_signed_value: number;
  by_billing_type: Record<string, number>;
}

export interface SoftwareProjectProfitabilityItem {
  project_id: string;
  project_number?: string | null;
  name: string;
  status: string;
  budget: number;
  billed_amount: number;
  logged_hours: number;
  budget_variance: number;
}

/** GET /reports/software/project-profitability (software_project.view) */
export interface SoftwareProjectProfitabilityReport {
  projects: SoftwareProjectProfitabilityItem[];
}

export type SoftwareInvoiceAgeingBucket = "current" | "1_30_days" | "31_60_days" | "61_90_days" | "over_90_days";

/** GET /reports/software/invoice-ageing (software_invoice.view) */
export interface SoftwareInvoiceAgeingReport {
  as_of: string;
  buckets: Record<SoftwareInvoiceAgeingBucket, number>;
}

/* ---------------------------------------------------------------------------------------------
 * Role dashboards: GET /api/v1/software-dashboards/{management,sales,project-manager,finance,support}
 * Counts and amounts are computed by the server. Amounts carry no currency.
 * (`type` aliases rather than interfaces so they stay assignable to a plain record when rendered.)
 * ------------------------------------------------------------------------------------------- */
export type SoftwareManagementDashboard = {
  total_software_leads: number;
  qualified_opportunities: number;
  estimates_sent: number;
  estimates_accepted: number;
  contracts_signed: number;
  active_projects: number;
  completed_projects: number;
  delayed_projects: number;
  total_invoiced: number;
  revenue_received: number;
  outstanding_payments: number;
  approved_project_expenses: number;
  net_margin_excl_unconfigured_labor: number;
  amc_renewals_due_30d: number;
  support_sla_breaches: number;
};

export type SoftwareSalesDashboard = {
  total_leads: number;
  total_opportunities: number;
  requirements_by_status: Record<string, number>;
  estimates_by_status: Record<string, number>;
  contracts_signed: number;
  sales_pipeline_value: number;
  lost_opportunities_by_reason: { reason: string; count: number }[];
};

export type SoftwareProjectManagerDashboard = {
  active_projects: number;
  phases_by_status: Record<string, number>;
  pending_tasks: number;
  delayed_tasks: number;
  upcoming_milestones_14d: number;
  change_requests_by_status: Record<string, number>;
  pending_customer_approvals: number;
};

export type SoftwareFinanceDashboard = {
  invoices_by_status: Record<string, number>;
  overdue_invoices: number;
  total_invoiced: number;
  total_received: number;
  total_credit_notes: number;
  outstanding_balance: number;
  approved_expenses: number;
};

export type SoftwareSupportDashboard = {
  open_tickets: number;
  high_priority_tickets: number;
  sla_approaching_4h: number;
  sla_breaches: number;
  warranty_cases: number;
  amc_cases: number;
};

export type SoftwareDashboardKind = "management" | "sales" | "project-manager" | "finance" | "support";

export interface SoftwareManagementDashboardParams {
  /** Narrows total_invoiced only (invoice issue date). */
  date_from?: string;
  date_to?: string;
}
