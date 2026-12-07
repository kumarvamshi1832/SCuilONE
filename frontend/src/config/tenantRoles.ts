/**
 * The seven tenant (customer CRM) roles. This is the only role list on the frontend: the Roles page, Add User and
 * Edit User all derive from it (and from the backend `GET /api/v1/users/roles[/catalog]`, which returns the same
 * seven names). Names are the exact backend role identifiers - do not rename or add entries here.
 */
export const TENANT_ROLE_NAMES = [
  "Tenant Owner",
  "Tenant Admin",
  "Manager",
  "Sales User",
  "Operations User",
  "Support User",
  "Read-only / Auditor",
] as const;

export type TenantRoleName = (typeof TENANT_ROLE_NAMES)[number];

export const TENANT_ROLE_DESCRIPTIONS: Record<TenantRoleName, string> = {
  "Tenant Owner": "Full control of the organisation, including users and contractual or financial commitments.",
  "Tenant Admin": "Tenant administration: users, configuration, and all business modules.",
  Manager: "Operational delivery management and team leadership across business modules.",
  "Sales User": "Pipeline work: leads, contacts, deals, bookings and customer communication.",
  "Operations User": "Service delivery, bookings and payments verification, and resource coordination.",
  "Support User": "Customer support cases, tickets and read access to related records.",
  "Read-only / Auditor": "Read-only monitoring, audit trail inspection and governance review.",
};

export const isTenantRoleName = (name: string): name is TenantRoleName =>
  (TENANT_ROLE_NAMES as readonly string[]).includes(name);
