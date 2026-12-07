
import { apiClient } from "./authService";

export interface UserProfile {
  id?: string;
  full_name: string;
  email: string;
  phone?: string | null;
  job_title?: string | null;
  role?: string | null;
  status?: string | null;
  tenant_id?: string;
  photo_url?: string | null;
  profile_completed?: boolean;
  created_at?: string;
}

export interface ProfileUpdate {
  full_name: string;
  phone?: string;
  job_title?: string;
}

export interface PhotoUploadResponse {
  message: string;
  photo_url: string;
}

const getHeaders = () => {
  const token = sessionStorage.getItem("access_token");
  return {
    headers: {
      Authorization: token ? `Bearer ${token}` : "",
    },
  };
};

export async function getMyProfile(): Promise<UserProfile> {
  const response = await apiClient.get<UserProfile>(
    "/api/v1/users/me",
    getHeaders()
  );

  return response.data;
}

export interface ChangePasswordPayload {
  current_password: string;
  new_password: string;
  confirm_password: string;
}

/**
 * PUT /api/v1/users/me/change-password (any active staff user).
 * Backend rules: new password 15-128 chars with upper, lower, number and special character, no common/sequential/
 * repeated patterns, different from the current password and equal to the confirmation. HTTP 400 when the current
 * password is wrong; HTTP 422 with the first failing rule otherwise.
 */
export async function changeMyPassword(
  payload: ChangePasswordPayload
): Promise<{ message: string }> {
  const response = await apiClient.put<{ message: string }>(
    "/api/v1/users/me/change-password",
    payload,
    getHeaders()
  );

  return response.data;
}

export async function updateMyProfile(
  data: ProfileUpdate
): Promise<UserProfile> {
  const response = await apiClient.put<UserProfile>(
    "/api/v1/users/me",
    data,
    getHeaders()
  );

  return response.data;
}

export async function uploadMyProfilePhoto(
  file: File
): Promise<PhotoUploadResponse> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await apiClient.post<PhotoUploadResponse>(
    "/api/v1/users/me/photo",
    formData,
    getHeaders()
  );

  return response.data;
}