import { hasFeaturePermission } from "./modulePermissions";

// Local assertion helper (the frontend has no Node typings; the other *.test.ts files do the same).
const assert = {
  equal<T>(actual: T, expected: T, message?: string): void {
    if (actual !== expected) {
      throw new Error(`${message ?? "Assertion failed"}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
    }
  },
};

/**
 * The CRM session carries the server-verified role but no permission list, so the UI resolves feature permissions
 * from the role grants the backend seeds (backend/app/database/seed_role_permissions.py). These expectations mirror
 * that file; a drift here would show or hide actions that the API then accepts or rejects.
 */
class MemoryStorage {
  private store = new Map<string, string>();
  getItem(key: string): string | null {
    return this.store.has(key) ? (this.store.get(key) as string) : null;
  }
  setItem(key: string, value: string): void {
    this.store.set(key, value);
  }
  removeItem(key: string): void {
    this.store.delete(key);
  }
  clear(): void {
    this.store.clear();
  }
}

const session = new MemoryStorage();
(globalThis as any).sessionStorage = session;
(globalThis as any).localStorage = new MemoryStorage();

const signInAs = (role: string | null) => {
  session.clear();
  if (role) session.setItem("user", JSON.stringify({ role, full_name: "Test User" }));
};

const SENSITIVE = [
  "agency_connection.manage",
  "agency_commission.manage",
  "owner.manage",
  "owner_mandate.manage",
  "owner_payout.manage",
  "business_profile.update",
] as const;

function run(): void {
  // Contractual / financial commitments: Tenant Owner and Tenant Admin only.
  for (const role of ["Tenant Owner", "Tenant Admin"]) {
    signInAs(role);
    for (const permission of SENSITIVE) assert.equal(hasFeaturePermission(permission), true, `${role} ${permission}`);
  }
  for (const role of ["Manager", "Sales User", "Operations User", "Support User", "Read-only / Auditor"]) {
    signInAs(role);
    for (const permission of SENSITIVE) assert.equal(hasFeaturePermission(permission), false, `${role} ${permission}`);
  }
  console.log("✓ Test 1: contract, commission, owner-finance and profile permissions are Owner/Admin only");

  // Sales User keeps its real operational permissions but not payment verification.
  signInAs("Sales User");
  assert.equal(hasFeaturePermission("booking.update"), true);
  assert.equal(hasFeaturePermission("site_visit.update"), true);
  assert.equal(hasFeaturePermission("buyer_requirement.update"), true);
  assert.equal(hasFeaturePermission("support_ticket.create"), true);
  assert.equal(hasFeaturePermission("booking.payment.verify"), false);
  assert.equal(hasFeaturePermission("support_ticket.update"), false);
  console.log("✓ Test 2: Sales User keeps booking / visit / offer / ticket-create access, not verification");

  // Operations verifies payments but does not update site visits or offers.
  signInAs("Operations User");
  assert.equal(hasFeaturePermission("booking.payment.verify"), true);
  assert.equal(hasFeaturePermission("booking.update"), true);
  assert.equal(hasFeaturePermission("site_visit.update"), false);
  assert.equal(hasFeaturePermission("buyer_requirement.update"), false);
  console.log("✓ Test 3: Operations User verifies payments but cannot update visits or offers");

  // Software delivery lifecycle.
  signInAs("Manager");
  assert.equal(hasFeaturePermission("software_project.update"), true);
  assert.equal(hasFeaturePermission("software_invoice.create"), true);
  assert.equal(hasFeaturePermission("software_invoice.payment.create"), true, "Manager approves customer payments");
  signInAs("Tenant Owner");
  assert.equal(hasFeaturePermission("software_invoice.payment.create"), true, "Owner approves customer payments");
  signInAs("Sales User");
  assert.equal(hasFeaturePermission("software_invoice.payment.create"), false, "Sales cannot approve customer payments");
  assert.equal(hasFeaturePermission("software_project.update"), true);
  assert.equal(hasFeaturePermission("software_invoice.create"), false, "only Owner/Admin/Manager approve expenses");
  assert.equal(hasFeaturePermission("software_invoice.view"), true);
  signInAs("Operations User");
  assert.equal(hasFeaturePermission("software_invoice.view"), false, "Operations has no invoice access");
  signInAs("Support User");
  assert.equal(hasFeaturePermission("software_project.view"), true);
  assert.equal(hasFeaturePermission("software_project.update"), false);
  assert.equal(hasFeaturePermission("support_ticket.update"), true);
  signInAs("Read-only / Auditor");
  assert.equal(hasFeaturePermission("software_project.view"), true);
  assert.equal(hasFeaturePermission("software_project.update"), false);
  assert.equal(hasFeaturePermission("support_ticket.create"), false);
  assert.equal(hasFeaturePermission("support_ticket.view"), true);
  console.log("✓ Test 4: software delivery and support permissions follow the seeded role grants");

  // Requirement lifecycle, estimates and audit access (mirrors seed_role_permissions.py).
  for (const role of ["Tenant Owner", "Tenant Admin", "Manager", "Sales User", "Operations User"]) {
    signInAs(role);
    assert.equal(hasFeaturePermission("software_requirement.update"), true, `${role} requirement.update`);
    assert.equal(hasFeaturePermission("software_estimate.create"), true, `${role} estimate.create`);
  }
  for (const role of ["Support User", "Read-only / Auditor"]) {
    signInAs(role);
    assert.equal(hasFeaturePermission("software_requirement.view"), true, `${role} requirement.view`);
    assert.equal(hasFeaturePermission("software_requirement.update"), false, `${role} requirement.update`);
    assert.equal(hasFeaturePermission("software_estimate.create"), false, `${role} estimate.create`);
  }
  for (const role of ["Tenant Owner", "Tenant Admin", "Manager", "Read-only / Auditor"]) {
    signInAs(role);
    assert.equal(hasFeaturePermission("audit.view"), true, `${role} audit.view`);
  }
  for (const role of ["Sales User", "Operations User", "Support User"]) {
    signInAs(role);
    assert.equal(hasFeaturePermission("audit.view"), false, `${role} audit.view`);
  }
  console.log("✓ Test 4b: requirement, estimate and audit permissions follow the seeded role grants");

  // No session, and unknown permissions, are denied.
  signInAs(null);
  assert.equal(hasFeaturePermission("owner.manage"), false);
  signInAs("Tenant Owner");
  assert.equal(hasFeaturePermission("totally.unknown"), false);
  console.log("✓ Test 5: signed-out users and unknown permissions are denied");

  // An explicit permission list on the stored user is authoritative over the role defaults.
  session.clear();
  session.setItem("user", JSON.stringify({ role: "Manager", permissions: [{ name: "owner.manage" }] }));
  assert.equal(hasFeaturePermission("owner.manage"), true);
  assert.equal(hasFeaturePermission("booking.update"), false);
  console.log("✓ Test 6: an explicit permission list overrides the role defaults");

  console.log("All modulePermissions unit tests passed.");
}

run();
