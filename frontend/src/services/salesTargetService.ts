import { apiClient } from "./authService";
import type {
  SalesTargetBulkInput,
  SalesTargetBulkResult,
  SalesTargetInput,
  SalesTargetListResponse,
  SalesTargetMetric,
  SalesTargetRow,
  TeamSalesTargetDashboard,
} from "../types/salesTarget";

/**
 * Sales targets API (`/api/v1/sales-targets`).
 *
 *  GET  /my               any active CRM user: own targets
 *  GET  /team-dashboard   sales_target.manage
 *  POST /                 sales_target.manage (409 when the user/metric/period target already exists)
 *  POST /bulk             sales_target.manage (create, or update when `upsert` is true)
 *
 * The backend has no update-by-id or delete route: a target is changed through the bulk upsert.
 */
const BASE = "/api/v1/sales-targets";

export const getMySalesTargets = async (metric?: SalesTargetMetric): Promise<SalesTargetRow[]> =>
  (await apiClient.get<SalesTargetListResponse>(`${BASE}/my`, { params: { metric } })).data.items;

export const getTeamSalesTargets = async (params: {
  metric: SalesTargetMetric;
  period_start?: string;
  period_end?: string;
}): Promise<TeamSalesTargetDashboard> =>
  (await apiClient.get<TeamSalesTargetDashboard>(`${BASE}/team-dashboard`, { params })).data;

export const createSalesTarget = async (payload: SalesTargetInput): Promise<SalesTargetRow> =>
  (await apiClient.post<SalesTargetRow>(`${BASE}/`, payload)).data;

export const bulkSetSalesTargets = async (payload: SalesTargetBulkInput): Promise<SalesTargetBulkResult> =>
  (await apiClient.post<SalesTargetBulkResult>(`${BASE}/bulk`, payload)).data;
