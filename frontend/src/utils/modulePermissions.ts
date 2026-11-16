/**
 * Centralized CRM module permission resolution (Accounts, Deals).
 *
 * Why this exists
 * ---------------
 * The CRM session is rebuilt from `GET /auth/me` on every verification, and `/auth/me` returns the
 * server-verified role but NOT a permission list. The stored `user` therefore normally has no
 * `permissions` array, which made the per-module helpers deny everything (even for Tenant Owner)
 * while the sidebar (which special-cases the Tenant Owner/Admin role) still showed the menu item.
 *
 * Resolution order
 * ----------------
 * 1. If the stored user carries an explicit permission list, that list is authoritative.
 * 2. Otherwise fall back to the grants the backend seeds for the server-verified role
 *    (backend/app/database/seed_role_permissions.py). View/create/update/delete are granted
 *    individually — no role is granted "everything" by default.
 *
 * This is display/UX gating only. The backend re-checks every request with `require_permission`,
 * so a role that is not actually authorised still receives HTTP 403, which the pages show as-is.
 * Roles are identified from the server-verified role name, never from e-mail addresses.
 */

import { classifyCrmRole, extractRawRole, type CrmRoleCategory } from "./authRouting";

export type ModuleAction = "view" | "create" | "update" | "delete";

export interface ModulePermissions {
  view: boolean;
  create: boolean;
  update: boolean;
  delete: boolean;
}

export type PermissionModule = "account" | "deal";

const ALL: ModuleAction[] = ["view", "create", "update", "delete"];
const CRU: ModuleAction[] = ["view", "create", "update"];
const VIEW: ModuleAction[] = ["view"];

/** Mirrors backend seed_role_permissions.py for the account.* and deal.* permissions. */
const ROLE_DEFAULTS: Record<PermissionModule, Record<CrmRoleCategory, ModuleAction[]>> = {
  account: {
    TENANT_ADMIN: ALL,
    MANAGER: ALL,
    SALES_USER: CRU,
    OPERATIONS_USER: CRU,
    SUPPORT_USER: CRU,
    AUDITOR: VIEW,
  },
  deal: {
    TENANT_ADMIN: ALL,
    MANAGER: ALL,
    SALES_USER: CRU,
    OPERATIONS_USER: VIEW,
    SUPPORT_USER: VIEW,
    AUDITOR: VIEW,
  },
};

const NO_ACCESS: ModulePermissions = { view: false, create: false, update: false, delete: false };

function readStoredUser(): Record<string, unknown> | null {
  try {
    // The CRM session lives in sessionStorage, or localStorage for persistent logins.
    const raw = sessionStorage.getItem("user") || localStorage.getItem("user");
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? (parsed as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

function extractPermissionNames(user: Record<string, unknown>): string[] {
  const role = user.role;
  const list: unknown[] = Array.isArray(user.permissions)
    ? user.permissions
    : role && typeof role === "object" && Array.isArray((role as Record<string, unknown>).permissions)
    ? ((role as Record<string, unknown>).permissions as unknown[])
    : Array.isArray(user.role_permissions)
    ? (user.role_permissions as unknown[])
    : [];

  return list
    .map((item) => {
      if (typeof item === "string") return item;
      if (item && typeof item === "object" && typeof (item as { name?: unknown }).name === "string") {
        return (item as { name: string }).name;
      }
      return "";
    })
    .map((name) => name.trim().toLowerCase())
    .filter(Boolean);
}

function listAllows(names: string[], permission: string): boolean {
  const target = permission.trim().toLowerCase();
  const resource = target.split(".")[0];
  return names.some((n) => n === target || n === "*" || n === "all" || n === `${resource}.*`);
}

/**
 * Role-based fallback for a single permission string such as "account.view".
 * Returns null when the permission is not covered by this helper.
 */
export function roleFallbackAllows(permission: string, rawRole?: string | null): boolean | null {
  const [resource, action] = permission.trim().toLowerCase().split(".");
  if (resource !== "account" && resource !== "deal") return null;
  if (!ALL.includes(action as ModuleAction)) return null;
  const category = classifyCrmRole(rawRole);
  if (!category) return false;
  return ROLE_DEFAULTS[resource][category].includes(action as ModuleAction);
}

/** Resolve view/create/update/delete for a module for the currently signed-in CRM user. */
export function resolveModulePermissions(module: PermissionModule): ModulePermissions {
  const user = readStoredUser();
  if (!user) return { ...NO_ACCESS };

  const names = extractPermissionNames(user);
  if (names.length > 0) {
    return {
      view: listAllows(names, `${module}.view`),
      create: listAllows(names, `${module}.create`),
      update: listAllows(names, `${module}.update`),
      delete: listAllows(names, `${module}.delete`),
    };
  }

  const category = classifyCrmRole(extractRawRole(user));
  if (!category) return { ...NO_ACCESS };
  const granted = ROLE_DEFAULTS[module][category];
  return {
    view: granted.includes("view"),
    create: granted.includes("create"),
    update: granted.includes("update"),
    delete: granted.includes("delete"),
  };
}
