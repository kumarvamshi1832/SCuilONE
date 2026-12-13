/**
 * Software CRM delivery lifecycle - types mirroring the backend contract.
 *
 * Sources of truth (read-only):
 *  - backend/app/schemas/software_crm_lifecycle.py     request bodies and their Literal values
 *  - backend/app/routes/software_delivery_lifecycle.py  project phases/tasks/health/handover/change requests/expenses
 *  - backend/app/routes/software_support_sla.py         warranties, AMCs, SLA policies and ticket SLA actions
 *  - backend/app/services/software_crm_service.py       project health and financial summary payloads
 *
 * Decimals are serialised by the backend as JSON numbers and dates as ISO `YYYY-MM-DD` strings.
 */

export type LifecyclePriority = "Low" | "Medium" | "High" | "Urgent";

/* ------------------------------------------------------------------ project phases */

export const PROJECT_PHASE_STATUSES = ["Not Started", "In Progress", "Completed", "Delayed", "On Hold"] as const;
export type ProjectPhaseStatus = (typeof PROJECT_PHASE_STATUSES)[number];

export interface ProjectPhase {
  id: string;
  sequence: number;
  name: string;
  description: string | null;
  status: ProjectPhaseStatus | string;
  progress_percent: number;
  planned_start_date: string | null;
  planned_end_date: string | null;
  actual_start_date: string | null;
  actual_completion_date: string | null;
  assigned_user_id: string | null;
  is_customer_visible: boolean;
  completion_notes: string | null;
}

export interface ProjectPhaseCreate {
  sequence: number;
  name: string;
  description?: string | null;
  planned_start_date?: string | null;
  planned_end_date?: string | null;
  planned_duration_days?: number | null;
  assigned_user_id?: string | null;
  is_customer_visible?: boolean;
}

export interface ProjectPhaseUpdate {
  name?: string;
  description?: string | null;
  planned_start_date?: string | null;
  planned_end_date?: string | null;
  planned_duration_days?: number | null;
  actual_start_date?: string | null;
  actual_completion_date?: string | null;
  status?: ProjectPhaseStatus;
  progress_percent?: number;
  assigned_user_id?: string | null;
  is_customer_visible?: boolean;
  completion_notes?: string | null;
}

/* ------------------------------------------------------------------ project tasks */

export const PROJECT_TASK_STATUSES = ["Todo", "In Progress", "Blocked", "In Review", "Completed", "Cancelled"] as const;
export type ProjectTaskStatus = (typeof PROJECT_TASK_STATUSES)[number];
export const LIFECYCLE_PRIORITIES: readonly LifecyclePriority[] = ["Low", "Medium", "High", "Urgent"];

export interface ProjectTask {
  id: string;
  title: string;
  phase_id: string | null;
  sprint_id: string | null;
  parent_task_id: string | null;
  change_request_id: string | null;
  status: ProjectTaskStatus | string;
  priority: LifecyclePriority | string;
  due_date: string | null;
  estimated_hours: number;
  actual_hours: number;
  is_billable: boolean;
  is_customer_visible: boolean;
  external_system?: string | null;
  external_id?: string | null;
  external_url?: string | null;
}

export interface ProjectTaskCreate {
  phase_id?: string | null;
  sprint_id?: string | null;
  parent_task_id?: string | null;
  change_request_id?: string | null;
  activity_id?: string | null;
  title: string;
  description?: string | null;
  priority?: LifecyclePriority;
  assigned_user_id?: string | null;
  start_date?: string | null;
  due_date?: string | null;
  estimated_hours?: number;
  is_billable?: boolean;
  is_customer_visible?: boolean;
}

export interface ProjectTaskUpdate {
  phase_id?: string | null;
  sprint_id?: string | null;
  title?: string;
  description?: string | null;
  priority?: LifecyclePriority;
  status?: ProjectTaskStatus;
  assigned_user_id?: string | null;
  start_date?: string | null;
  due_date?: string | null;
  estimated_hours?: number;
  is_billable?: boolean;
  is_customer_visible?: boolean;
  completion_evidence?: string | null;
}

/* ------------------------------------------------------------------ project health & financials */

export type ProjectHealth = "On Track" | "At Risk" | "Delayed" | "Completed";

export interface ProjectHealthResponse {
  project_id: string;
  project_status: string;
  overall_progress_percent: number;
  health: ProjectHealth | string;
  calculation_rule: string;
  tasks: { total: number; completed: number; delayed_count: number; completion_percent: number };
  milestones: {
    total: number;
    completed: number;
    overdue_count: number;
    upcoming_14d_count: number;
    completion_percent: number;
  };
  phases: Array<{
    phase_id: string;
    sequence: number;
    name: string;
    status: string;
    progress_percent: number;
    planned_start_date: string | null;
    planned_end_date: string | null;
    actual_start_date: string | null;
    actual_completion_date: string | null;
  }>;
  dates: { planned_start_date: string | null; planned_end_date: string | null; actual_end_date: string | null };
  handover_status: string | null;
}

export interface ProjectFinancialSummary {
  project_id: string;
  currency: string;
  contract_value: number;
  approved_change_request_value: number;
  total_contracted_value: number;
  total_invoiced_amount: number;
  total_credit_notes: number;
  net_invoiced_amount: number;
  amount_received: number;
  outstanding_amount: number;
  time_tracking: {
    total_logged_hours: number;
    approved_hours: number;
    approved_billable_hours: number;
    approved_non_billable_hours: number;
    pending_approval_hours: number;
    rejected_hours: number;
  };
  customer_billable_value: number | null;
  approved_expenses: number;
  pending_expenses: number;
  estimated_project_cost: number | null;
  actual_approved_non_labor_cost: number;
  /** e.g. "unavailable_no_cost_rate_configured": internal employee cost is never guessed by the backend. */
  employee_cost_status: string;
  internal_employee_cost: number | null;
  profitability_status: string;
  actual_profit: number | null;
}

/* ------------------------------------------------------------------ change requests */

export interface ChangeRequestSummary {
  id: string;
  request_number: string;
  project_id: string;
  title: string;
  priority: LifecyclePriority | string;
  /** Submitted -> Impact Assessment | Awaiting Customer Approval -> Approved | Rejected (final: Completed, Cancelled) */
  status: string;
  additional_cost: number;
  additional_estimated_hours: number;
  timeline_impact_days: number;
}

export const CHANGE_REQUEST_FINAL_STATUSES = ["Approved", "Rejected", "Completed", "Cancelled"] as const;

export interface ChangeRequestCreate {
  project_id: string;
  title: string;
  description: string;
  reason?: string | null;
  priority?: LifecyclePriority;
  attachments?: string[] | null;
}

export interface ChangeRequestImpactUpdate {
  technical_impact: string;
  additional_cost: number;
  currency?: string;
  additional_estimated_hours: number;
  timeline_impact_days: number;
  new_target_end_date?: string | null;
  send_for_customer_approval?: boolean;
}

export interface ChangeRequestDecision {
  decision: "Approved" | "Rejected";
  rejection_reason?: string | null;
  create_contract_amendment?: boolean;
  create_project_task?: boolean;
}

export interface ChangeRequestDecisionResult {
  id: string;
  request_number: string;
  status: string;
  contract_amendment_id: string | null;
  created_task_id: string | null;
}

/* ------------------------------------------------------------------ expenses */

export const PROJECT_EXPENSE_CATEGORIES = [
  "Third-Party API",
  "Cloud Hosting",
  "Software License",
  "Domain",
  "External Vendor",
  "Other",
] as const;
export type ProjectExpenseCategory = (typeof PROJECT_EXPENSE_CATEGORIES)[number];

export interface ProjectExpense {
  id: string;
  category: ProjectExpenseCategory | string;
  description: string;
  amount: number;
  currency: string;
  expense_date: string;
  vendor_reference: string | null;
  receipt_url: string | null;
  /** Pending -> Approved | Rejected */
  approval_status: string;
}

export interface ProjectExpenseCreate {
  category: ProjectExpenseCategory;
  description: string;
  amount: number;
  currency?: string;
  expense_date: string;
  vendor_reference?: string | null;
  receipt_url?: string | null;
}

/* ------------------------------------------------------------------ handover */

export const CREDENTIALS_HANDOVER_STATUSES = [
  "Not Started",
  "Prepared",
  "Handed Over Out-of-Band",
  "Verified",
] as const;
export type CredentialsHandoverStatus = (typeof CREDENTIALS_HANDOVER_STATUSES)[number];

export interface ProjectHandoverUpsert {
  final_deliverables_summary?: string | null;
  deliverable_urls?: string[] | null;
  deployment_url?: string | null;
  deployment_environment?: string | null;
  deployment_notes?: string | null;
  source_code_repo_ref?: string | null;
  documentation_ref?: string | null;
  credentials_handover_status?: CredentialsHandoverStatus;
  warranty_start_date?: string | null;
  warranty_end_date?: string | null;
  submit_for_customer_acceptance?: boolean;
}

export interface ProjectHandoverResult {
  id: string;
  project_id: string;
  /** Draft -> Submitted -> (customer acceptance) -> Completed */
  status: string;
  credentials_handover_status: string;
  warranty_start_date: string | null;
  warranty_end_date: string | null;
}

export interface ProjectHandoverCompleteResult {
  project_id: string;
  handover_status: string;
  warranty_id: string | null;
}

/* ------------------------------------------------------------------ warranties, AMCs, SLA */

export interface SoftwareWarranty {
  id: string;
  project_id: string;
  contract_id: string | null;
  start_date: string;
  end_date: string;
  covered_services: string | null;
  excluded_services: string | null;
  status: string;
}

export interface WarrantyCreate {
  project_id: string;
  contract_id?: string | null;
  start_date: string;
  end_date: string;
  covered_services?: string | null;
  excluded_services?: string | null;
}

export const AMC_FREQUENCIES = ["Monthly", "Quarterly", "Half-Yearly", "Yearly"] as const;
export type AmcFrequency = (typeof AMC_FREQUENCIES)[number];

export interface SoftwareAmc {
  id: string;
  amc_number: string;
  project_id: string;
  start_date: string;
  end_date: string;
  maintenance_frequency: AmcFrequency | string;
  contract_amount: number;
  currency: string;
  status: string;
  parent_amc_id: string | null;
}

export interface AmcCreate {
  project_id: string;
  contract_id?: string | null;
  start_date: string;
  end_date: string;
  covered_services?: string | null;
  maintenance_frequency?: AmcFrequency;
  contract_amount: number;
  currency?: string;
  send_to_customer?: boolean;
}

export interface AmcRenewRequest {
  new_start_date: string;
  new_end_date: string;
  contract_amount: number;
  covered_services?: string | null;
}

export interface AmcRenewResult {
  original_amc_id: string;
  renewed_amc_id: string;
  amc_number: string;
  status: string;
}

export const SLA_SEVERITIES = ["S1", "S2", "S3", "S4"] as const;
export type SlaSeverity = (typeof SLA_SEVERITIES)[number];

export interface SlaPolicy {
  id: string;
  name: string;
  priority: LifecyclePriority | string;
  severity: SlaSeverity | string;
  first_response_minutes: number;
  resolution_minutes: number;
  business_hours_start: number;
  business_hours_end: number;
  business_days: number[];
  is_active: boolean;
}

export interface SlaPolicyCreate {
  name: string;
  priority: LifecyclePriority;
  severity?: SlaSeverity;
  first_response_minutes: number;
  resolution_minutes: number;
  business_hours_start?: number;
  business_hours_end?: number;
  business_days?: number[];
  escalation_user_id?: string | null;
}

export const SOFTWARE_TICKET_TYPES = [
  "Bug",
  "Technical Issue",
  "Feature Request",
  "Configuration Request",
  "General Query",
  "Maintenance Request",
] as const;
export type SoftwareTicketType = (typeof SOFTWARE_TICKET_TYPES)[number];

export interface SoftwareSupportTicketCreate {
  subject: string;
  description: string;
  ticket_type?: SoftwareTicketType;
  priority?: LifecyclePriority;
  severity?: SlaSeverity;
  software_contract_id?: string | null;
  software_project_id?: string | null;
  warranty_id?: string | null;
  amc_id?: string | null;
  account_id?: string | null;
  contact_id?: string | null;
}

export interface SoftwareSupportTicketCreated {
  id: string;
  ticket_number: string;
  ticket_type: string;
  priority: string;
  severity: string;
  sla_policy_id: string | null;
  first_response_due_at: string | null;
  resolution_due_at: string | null;
}
