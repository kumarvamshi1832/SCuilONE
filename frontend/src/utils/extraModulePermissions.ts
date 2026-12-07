/**
 * UX-only permission resolution for the newer CRM modules (custom fields, emails, forecast,
 * trash, task center). Backend `require_permission` stays authoritative: a 403 is always shown.
 *
 * Resolution order mirrors utils/modulePermissions.ts:
 *  1. an explicit permission list on the stored user is authoritative;
 *  2. otherwise the grants the backend seeds for the verified role
 *     (backend/app/database/seed_role_permissions.py) are used.
 */
import { classifyCrmRole, extractRawRole, type CrmRoleCategory } from "./authRouting";

export type ExtraPermission =
  | "custom_field.view"
  | "custom_field.manage"
  | "email.view"
  | "email.create"
  | "email.delete"
  | "email.manage"
  | "forecast.view"
  | "trash.view"
  | "trash.restore"
  | "trash.purge"
  | "lead.view"
  | "lead.update"
  | "activity.view"
  | "activity.create"
  | "activity.update"
  | "pipeline.view"
  | "pipeline.update"
  | "booking.view"
  | "booking.create"
  | "booking.update"
  | "site_visit.create"
  | "site_visit.update";

const SEEDED: Record<CrmRoleCategory, ExtraPermission[]> = {
  TENANT_ADMIN: [
    "custom_field.view", "custom_field.manage", "email.view", "email.create", "email.delete", "email.manage",
    "forecast.view", "trash.view", "trash.restore", "trash.purge", "lead.view", "lead.update",
    "activity.view", "activity.create", "activity.update", "pipeline.view", "pipeline.update",
    "booking.view", "booking.create", "booking.update",
    "site_visit.create", "site_visit.update",
  ],
  MANAGER: [
    "custom_field.view", "email.view", "email.create", "forecast.view", "trash.view", "trash.restore",
    "lead.view", "lead.update", "activity.view", "activity.create", "activity.update", "pipeline.view", "pipeline.update",
    "booking.view", "booking.create", "booking.update",
    "site_visit.create", "site_visit.update",
  ],
  SALES_USER: [
    "custom_field.view", "email.view", "email.create", "lead.view", "lead.update", "activity.view", "activity.create", "activity.update", "pipeline.view",
    "booking.view", "booking.create", "booking.update",
    "site_visit.create", "site_visit.update",
  ],
  OPERATIONS_USER: ["lead.view", "activity.view", "activity.create", "activity.update", "pipeline.view", "booking.view", "booking.update", "site_visit.create"],
  SUPPORT_USER: ["lead.view", "activity.view", "activity.create", "activity.update", "pipeline.view", "booking.view"],
  AUDITOR: ["lead.view", "activity.view", "pipeline.view", "booking.view"],
};

function readUser(): Record<string, unknown> | null {
  try {
    const raw = sessionStorage.getItem("user") || localStorage.getItem("user");
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? (parsed as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

function explicitNames(user: Record<string, unknown>): string[] {
  const role = user.role;
  const list: unknown[] = Array.isArray(user.permissions)
    ? user.permissions
    : role && typeof role === "object" && Array.isArray((role as Record<string, unknown>).permissions)
    ? ((role as Record<string, unknown>).permissions as unknown[])
    : Array.isArray(user.role_permissions)
    ? (user.role_permissions as unknown[])
    : [];
  return list
    .map((i) => (typeof i === "string" ? i : i && typeof i === "object" ? String((i as { name?: unknown }).name ?? "") : ""))
    .map((n) => n.trim().toLowerCase())
    .filter(Boolean);
}

/** True when the signed-in CRM user should be shown UI that needs `permission`. */
export function hasExtraPermission(permission: ExtraPermission): boolean {
  const user = readUser();
  if (!user) return false;
  if (user.is_superuser === true || user.is_admin === true) return true;
  const names = explicitNames(user);
  if (names.length > 0) {
    const resource = permission.split(".")[0];
    return names.some((n) => n === permission || n === "*" || n === "all" || n === `${resource}.*`);
  }
  const category = classifyCrmRole(extractRawRole(user));
  return category ? SEEDED[category].includes(permission) : false;
}
