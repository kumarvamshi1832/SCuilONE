import { apiClient } from "./authService";
import { User, Role } from "../types/user";
import { TENANT_ROLE_NAMES, isTenantRoleName } from "../config/tenantRoles";

const getHeaders = () => {
  const token = sessionStorage.getItem("access_token");
  return {
    headers: {
      Authorization: token ? `Bearer ${token}` : "",
    },
  };
};

export const getUsers = async (): Promise<User[]> => {
  try {
    const response = await apiClient.get<User[]>("/api/v1/users/", getHeaders());
    return response.data;
  } catch (error: any) {
    if (error?.status === 405 || error?.response?.status === 405) {
      throw new Error("Users API endpoint is currently unavailable (Not Implemented).");
    }
    throw error;
  }
};

export const getUserById = async (userId: string): Promise<User> => {
  const response = await apiClient.get<User>(`/api/v1/users/${userId}`, getHeaders());
  return response.data;
};

export const updateUserRole = async (
  userId: string,
  newRole: Role,
  newStatus: string
): Promise<User> => {
  const response = await apiClient.put<User>(
    `/api/v1/users/${userId}`,
    { role: newRole, status: newStatus },
    getHeaders()
  );
  return response.data;
};

export const deleteUser = async (userId: string): Promise<void> => {
  await apiClient.delete(`/api/v1/users/${userId}`, getHeaders());
};

export interface CreateUserData {
  full_name: string;
  email: string;
  role: Role;
}

export interface CreateUserResponse {
  message: string;
  user: User;
  invitation_sent?: boolean;
}

export const createUser = async (data: CreateUserData): Promise<CreateUserResponse> => {
  const response = await apiClient.post<CreateUserResponse>("/api/v1/users/", data, getHeaders());
  return response.data;
};

export interface ResendInvitationResponse {
  message: string;
  email: string;
  invitation_sent: boolean;
}

export const resendUserInvitation = async (userId: string): Promise<ResendInvitationResponse> => {
  const response = await apiClient.post<ResendInvitationResponse>(
    `/api/v1/users/${userId}/resend-invitation`,
    {},
    getHeaders()
  );
  return response.data;
};

export const getRoles = async (): Promise<Role[]> => {
  try {
    const response = await apiClient.get<Role[]>("/api/v1/users/roles", getHeaders());
    // The backend already returns only the seven tenant roles; keep that guarantee on this side too.
    return response.data.filter(isTenantRoleName);
  } catch (error) {
    return [...TENANT_ROLE_NAMES];
  }
};

export interface RoleCatalogPermission {
  name: string;
  description: string;
}

export interface RoleCatalogEntry {
  name: Role;
  /** Whether the signed-in user may assign this role (enforced again by the backend). */
  assignable: boolean;
  permission_count: number;
  permissions: RoleCatalogPermission[];
}

/** The seven tenant roles with their existing permission mappings. Read-only. */
export const getRoleCatalog = async (): Promise<RoleCatalogEntry[]> => {
  const response = await apiClient.get<RoleCatalogEntry[]>("/api/v1/users/roles/catalog", getHeaders());
  return response.data.filter((entry) => isTenantRoleName(entry.name));
};
