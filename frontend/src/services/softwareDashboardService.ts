import { apiClient } from "./authService";

/**
 * Software role dashboards (backend/app/routes/software_dashboards.py). Every figure is computed by the server for
 * the signed-in tenant; nothing is estimated or defaulted in the browser.
 *
 *   GET /software-dashboards/management       software_project.view   ?date_from&date_to (limits total_invoiced only)
 *   GET /software-dashboards/sales            software_estimate.view
 *   GET /software-dashboards/project-manager  software_project.view
 *   GET /software-dashboards/finance          software_invoice.view
 *   GET /software-dashboards/support          support_ticket.view
 *
 * NOTE: the management endpoint also returns revenue/expense figures although it only requires
 * software_project.view, so the screen hides those tiles unless the user also has software_invoice.view.
 * Amounts are summed as stored; the backend performs no currency conversion.
 */
const BASE = "/api/v1/software-dashboards";

export interface ManagementDashboard {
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
}

export interface SalesDashboard {
  total_leads: number;
  total_opportunities: number;
  requirements_by_status: Record<string, number>;
  estimates_by_status: Record<string, number>;
  contracts_signed: number;
  sales_pipeline_value: number;
  lost_opportunities_by_reason: { reason: string; count: number }[];
}

export interface ProjectManagerDashboard {
  active_projects: number;
  phases_by_status: Record<string, number>;
  pending_tasks: number;
  delayed_tasks: number;
  upcoming_milestones_14d: number;
  change_requests_by_status: Record<string, number>;
  pending_customer_approvals: number;
}

export interface FinanceDashboard {
  invoices_by_status: Record<string, number>;
  overdue_invoices: number;
  total_invoiced: number;
  total_received: number;
  total_credit_notes: number;
  outstanding_balance: number;
  approved_expenses: number;
}

export interface SupportDashboard {
  open_tickets: number;
  high_priority_tickets: number;
  sla_approaching_4h: number;
  sla_breaches: number;
  warranty_cases: number;
  amc_cases: number;
}

export interface ManagementDateRange {
  date_from?: string;
  date_to?: string;
}

export const getManagementDashboard = async (range: ManagementDateRange = {}): Promise<ManagementDashboard> =>
  (await apiClient.get<ManagementDashboard>(`${BASE}/management`, { params: range })).data;

export const getSalesDashboard = async (): Promise<SalesDashboard> => (await apiClient.get<SalesDashboard>(`${BASE}/sales`)).data;

export const getProjectManagerDashboard = async (): Promise<ProjectManagerDashboard> =>
  (await apiClient.get<ProjectManagerDashboard>(`${BASE}/project-manager`)).data;

export const getFinanceDashboard = async (): Promise<FinanceDashboard> => (await apiClient.get<FinanceDashboard>(`${BASE}/finance`)).data;

export const getSupportDashboard = async (): Promise<SupportDashboard> => (await apiClient.get<SupportDashboard>(`${BASE}/support`)).data;
