import type { ManagementDashboard } from "../services/softwareDashboardService";

/**
 * The management dashboard endpoint only requires software_project.view, yet it returns revenue and expense totals.
 * The browser cannot make that response private; it can only avoid keeping or showing the figures. This function builds the
 * view model from an explicit allow-list, so for users without invoice access the financial fields never reach component
 * state, charts, tooltips or copied text.
 *
 * Authorisation of the response itself is a backend concern and is reported as such.
 */
export type SafeManagementDashboard = Omit<
  ManagementDashboard,
  "total_invoiced" | "revenue_received" | "outstanding_payments" | "approved_project_expenses" | "net_margin_excl_unconfigured_labor"
> &
  Partial<
    Pick<
      ManagementDashboard,
      "total_invoiced" | "revenue_received" | "outstanding_payments" | "approved_project_expenses" | "net_margin_excl_unconfigured_labor"
    >
  >;

export const FINANCIAL_MANAGEMENT_FIELDS = [
  "total_invoiced",
  "revenue_received",
  "outstanding_payments",
  "approved_project_expenses",
  "net_margin_excl_unconfigured_labor",
] as const;

export function toSafeManagementDashboard(raw: ManagementDashboard, canSeeFinancials: boolean): SafeManagementDashboard {
  const safe: SafeManagementDashboard = {
    total_software_leads: raw.total_software_leads,
    qualified_opportunities: raw.qualified_opportunities,
    estimates_sent: raw.estimates_sent,
    estimates_accepted: raw.estimates_accepted,
    contracts_signed: raw.contracts_signed,
    active_projects: raw.active_projects,
    completed_projects: raw.completed_projects,
    delayed_projects: raw.delayed_projects,
    amc_renewals_due_30d: raw.amc_renewals_due_30d,
    support_sla_breaches: raw.support_sla_breaches,
  };
  if (canSeeFinancials) {
    safe.total_invoiced = raw.total_invoiced;
    safe.revenue_received = raw.revenue_received;
    safe.outstanding_payments = raw.outstanding_payments;
    safe.approved_project_expenses = raw.approved_project_expenses;
    safe.net_margin_excl_unconfigured_labor = raw.net_margin_excl_unconfigured_labor;
  }
  return safe;
}
