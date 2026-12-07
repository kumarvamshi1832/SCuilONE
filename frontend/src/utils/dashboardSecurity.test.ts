import { FINANCIAL_MANAGEMENT_FIELDS, toSafeManagementDashboard } from "./dashboardSecurity";
import type { ManagementDashboard } from "../services/softwareDashboardService";

const assert = {
  equal<T>(actual: T, expected: T, message?: string): void {
    if (actual !== expected) throw new Error(`${message ?? "Assertion failed"}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
  },
};

const raw: ManagementDashboard = {
  total_software_leads: 12,
  qualified_opportunities: 7,
  estimates_sent: 5,
  estimates_accepted: 3,
  contracts_signed: 2,
  active_projects: 4,
  completed_projects: 1,
  delayed_projects: 1,
  total_invoiced: 987654.32,
  revenue_received: 555555.55,
  outstanding_payments: 432098.77,
  approved_project_expenses: 111111.11,
  net_margin_excl_unconfigured_labor: 444444.44,
  amc_renewals_due_30d: 2,
  support_sla_breaches: 0,
};

function run(): void {
  const hidden = toSafeManagementDashboard(raw, false);
  for (const field of FINANCIAL_MANAGEMENT_FIELDS) {
    assert.equal(field in hidden, false, `${field} must not be copied for a user without invoice access`);
  }
  assert.equal(JSON.stringify(hidden).includes("987654"), false, "no financial value may remain anywhere in the object");
  assert.equal(JSON.stringify(hidden).includes("555555"), false);
  assert.equal(hidden.active_projects, 4);
  assert.equal(hidden.support_sla_breaches, 0);
  console.log("✓ Test 1: users without invoice access get a view model with no financial fields or values");

  const full = toSafeManagementDashboard(raw, true);
  for (const field of FINANCIAL_MANAGEMENT_FIELDS) {
    assert.equal(full[field], raw[field], `${field} is kept for a user with invoice access`);
  }
  console.log("✓ Test 2: users with invoice access keep every figure unchanged");

  // The allow-list also protects against new financial fields the backend might add later.
  const withExtra = { ...raw, projected_profit: 1 } as ManagementDashboard;
  assert.equal("projected_profit" in toSafeManagementDashboard(withExtra, false), false, "unknown fields must not leak through");
  console.log("✓ Test 3: unknown extra fields are dropped for restricted users");

  console.log("All dashboardSecurity unit tests passed.");
}

run();
