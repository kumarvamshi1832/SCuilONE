import { apiClient } from "./authService";
import type { CompanyDetails, CompanyUpdatePayload } from "../types/dashboard";

/** The signed-in user's own company. The server picks the tenant from the access token. */
export const getCompanyDetails = async (): Promise<CompanyDetails> => {
  const response = await apiClient.get<CompanyDetails>("/api/v1/tenant/company");
  return response.data;
};

/** Tenant Owner / Tenant Admin only: the server enforces the role. */
export const updateCompanyDetails = async (payload: CompanyUpdatePayload): Promise<CompanyDetails> => {
  const response = await apiClient.put<CompanyDetails>("/api/v1/tenant/company", payload);
  return response.data;
};

/** Tenant Owner / Tenant Admin only: upload company logo image (PNG, JPEG, WebP <= 5MB). */
export const uploadCompanyLogo = async (file: File): Promise<CompanyDetails> => {
  const formData = new FormData();
  formData.append("file", file);
  const response = await apiClient.post<CompanyDetails>("/api/v1/tenant/company/logo", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return response.data;
};

/** Tenant Owner / Tenant Admin only: clear uploaded company logo. */
export const removeCompanyLogo = async (): Promise<CompanyDetails> => {
  const response = await apiClient.delete<CompanyDetails>("/api/v1/tenant/company/logo");
  return response.data;
};
