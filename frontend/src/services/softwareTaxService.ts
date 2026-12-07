import { apiClient } from "./authService";
import type { GstState, TaxProfileInput, TaxProfileResponse } from "../types/softwareTax";

/**
 * India GST settings (`/api/v1/software-tax`). Reading the profile needs `software_invoice.view`; saving it needs
 * `industry_config.update`. The state-code list needs no permission. A profile cannot be deleted.
 */
const BASE = "/api/v1/software-tax";

export const getGstStates = async (): Promise<GstState[]> =>
  (await apiClient.get<{ items: GstState[] }>(`${BASE}/state-codes`)).data.items;

export const getTaxProfile = async (): Promise<TaxProfileResponse> =>
  (await apiClient.get<TaxProfileResponse>(`${BASE}/profile`)).data;

export const saveTaxProfile = async (payload: TaxProfileInput): Promise<TaxProfileResponse> =>
  (await apiClient.put<TaxProfileResponse>(`${BASE}/profile`, payload)).data;
