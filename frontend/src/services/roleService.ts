import { getRoles as getSystemRoleNames, getRoleCatalog, getUsers } from "./userService";
import { TENANT_ROLE_DESCRIPTIONS, isTenantRoleName } from "../config/tenantRoles";

export interface RoleDetail {
  id: string;
  name: string;
  description: string;
  users_count: number;
  permissions_count: number;
  is_system_role: boolean;
}

export interface CreateRoleRequest {
  name: string;
  description: string;
  permission_ids: string[];
}

export interface UpdateRoleRequest {
  name: string;
  description: string;
  permission_ids: string[];
}

const describeRole = (name: string): string =>
  isTenantRoleName(name) ? TENANT_ROLE_DESCRIPTIONS[name] : `${name} system role`;

/** Whether a role name is one of the seven tenant roles (exact backend names only). */
export const isTenantRole = (roleName: string): boolean => isTenantRoleName(roleName);

/**
 * Retrieve the tenant roles with active user counts and permission counts.
 * Backend routes: GET /api/v1/users/roles/catalog (same role list and permission mappings the Add User form uses),
 * falling back to GET /api/v1/users/roles. Nothing is deleted or changed on the server.
 */
export const getRoles = async (): Promise<RoleDetail[]> => {
  const [catalog, users] = await Promise.all([
    getRoleCatalog().catch(() => null),
    getUsers().catch(() => []),
  ]);
  const roleNames = catalog ? catalog.map((entry) => entry.name as string) : (await getSystemRoleNames()).filter(isTenantRole);
  const permissionCounts = new Map((catalog ?? []).map((entry) => [entry.name as string, entry.permission_count]));

  const userCounts = users.reduce((acc, user) => {
    const r = user.role || "User";
    acc[r] = (acc[r] || 0) + 1;
    return acc;
  }, {} as Record<string, number>);

  return roleNames.map((name, idx) => ({
    id: `role-${idx + 1}-${name.toLowerCase()}`,
    name,
    description: describeRole(name),
    users_count: userCounts[name] || 0,
    permissions_count: permissionCounts.get(name) ?? 0,
    is_system_role: true,
  }));
};

export const getRoleById = async (roleName: string): Promise<RoleDetail> => {
  const roles = await getRoles();
  const match = roles.find((r) => r.name.toLowerCase() === roleName.toLowerCase());
  if (match) return match;
  return {
    id: `role-${roleName.toLowerCase()}`,
    name: roleName,
    description: describeRole(roleName),
    users_count: 0,
    permissions_count: 0,
    is_system_role: true,
  };
};

export const getRolePermissions = async (roleName: string): Promise<string[]> => {
  const catalog = await getRoleCatalog();
  const match = catalog.find((entry) => entry.name === roleName);
  return match ? match.permissions.map((permission) => permission.name) : [];
};

export const createRole = async (_data: CreateRoleRequest): Promise<RoleDetail> => {
  throw new Error("System roles are managed by platform RBAC architecture and cannot be created dynamically.");
};

export const updateRole = async (_roleId: string, _data: UpdateRoleRequest): Promise<RoleDetail> => {
  throw new Error("System roles are managed by platform RBAC architecture and cannot be modified dynamically.");
};
