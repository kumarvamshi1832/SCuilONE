import { apiClient } from "./authService";
import type {
  ProjectTimeSummary,
  ProjectTasksReport,
  SprintTimeSummary,
  TeamTimeSummary,
  BillingTimeSummary,
  DeliveryReportFilterParams,
  SoftwarePipelineReport,
  SoftwareEstimatesConversionReport,
  SoftwareContractValueReport,
  SoftwareProjectProfitabilityReport,
  SoftwareInvoiceAgeingReport,
  SoftwareManagementDashboard,
  SoftwareManagementDashboardParams,
  SoftwareSalesDashboard,
  SoftwareProjectManagerDashboard,
  SoftwareFinanceDashboard,
  SoftwareSupportDashboard,
} from "../types/softwareDeliveryReport";
import {
  executeSoftwareRequest,
  type SoftwareRequestOptions,
} from "./softwareRequestManager";

const BASE_URL = "/api/v1/software-reports";

export const getProjectTimeSummary = async (
  projectId: string,
  fromDateOrParams?: { from_date?: string; to_date?: string } | string,
  toDate?: string,
  options?: SoftwareRequestOptions
): Promise<ProjectTimeSummary> => {
  const fromDate = typeof fromDateOrParams === "object" ? fromDateOrParams.from_date : fromDateOrParams;
  const toDateResolved = typeof fromDateOrParams === "object" ? fromDateOrParams.to_date : toDate;

  const query = new URLSearchParams();
  if (fromDate) query.append("from_date", fromDate);
  if (toDateResolved) query.append("to_date", toDateResolved);

  const qs = query.toString();
  const url = `${BASE_URL}/projects/${projectId}/time-summary${qs ? `?${qs}` : ""}`;
  const requestKey = `report-proj:${url}`;

  return executeSoftwareRequest(
    "software_reports",
    requestKey,
    async () => {
      const response = await apiClient.get<ProjectTimeSummary>(url, { signal: options?.signal });
      return response.data;
    },
    options
  );
};

export const getProjectTasksReport = async (
  projectId: string,
  fromDate?: string,
  toDate?: string,
  options?: SoftwareRequestOptions
): Promise<ProjectTasksReport> => {
  const query = new URLSearchParams();
  if (fromDate) query.append("from_date", fromDate);
  if (toDate) query.append("to_date", toDate);

  const qs = query.toString();
  const url = `${BASE_URL}/projects/${projectId}/tasks${qs ? `?${qs}` : ""}`;
  const requestKey = `report-tasks:${url}`;

  return executeSoftwareRequest(
    "software_reports",
    requestKey,
    async () => {
      const response = await apiClient.get<ProjectTasksReport>(url, { signal: options?.signal });
      return response.data;
    },
    options
  );
};

export const getSprintTimeSummary = async (
  sprintId: string,
  fromDate?: string,
  toDate?: string,
  options?: SoftwareRequestOptions
): Promise<SprintTimeSummary> => {
  const query = new URLSearchParams();
  if (fromDate) query.append("from_date", fromDate);
  if (toDate) query.append("to_date", toDate);

  const qs = query.toString();
  const url = `${BASE_URL}/sprints/${sprintId}/time-summary${qs ? `?${qs}` : ""}`;
  const requestKey = `report-sprint:${url}`;

  return executeSoftwareRequest(
    "software_reports",
    requestKey,
    async () => {
      const response = await apiClient.get<SprintTimeSummary>(url, { signal: options?.signal });
      return response.data;
    },
    options
  );
};

export const getTeamTimeSummary = async (
  params?: DeliveryReportFilterParams,
  options?: SoftwareRequestOptions
): Promise<TeamTimeSummary> => {
  const query = new URLSearchParams();
  if (params?.from_date) query.append("from_date", params.from_date);
  if (params?.to_date) query.append("to_date", params.to_date);
  if (params?.project_id) query.append("project_id", params.project_id);

  const qs = query.toString();
  const url = `${BASE_URL}/team/time-summary${qs ? `?${qs}` : ""}`;
  const requestKey = `report-team:${url}`;

  return executeSoftwareRequest(
    "software_reports",
    requestKey,
    async () => {
      const response = await apiClient.get<TeamTimeSummary>(url, { signal: options?.signal });
      return response.data;
    },
    options
  );
};

export const getBillingTimeSummary = async (
  params?: DeliveryReportFilterParams,
  options?: SoftwareRequestOptions
): Promise<BillingTimeSummary> => {
  const query = new URLSearchParams();
  if (params?.from_date) query.append("from_date", params.from_date);
  if (params?.to_date) query.append("to_date", params.to_date);
  if (params?.project_id) query.append("project_id", params.project_id);

  const qs = query.toString();
  const url = `${BASE_URL}/billing/time-summary${qs ? `?${qs}` : ""}`;
  const requestKey = `report-billing:${url}`;

  return executeSoftwareRequest(
    "software_reports",
    requestKey,
    async () => {
      const response = await apiClient.get<BillingTimeSummary>(url, { signal: options?.signal });
      return response.data;
    },
    options
  );
};


/* ----------------------------------------------------------------------------------------------
 * Business reports under /api/v1/reports/software. No query filters exist on these endpoints, and
 * each needs its own permission, so they bypass the shared "software_reports" 403 cache: a refusal
 * on one report must not block the others.
 * -------------------------------------------------------------------------------------------- */
const BUSINESS_REPORTS_URL = "/api/v1/reports/software";

/** software_estimate.view */
export const getSoftwarePipelineReport = async (options?: SoftwareRequestOptions): Promise<SoftwarePipelineReport> => {
  const response = await apiClient.get<SoftwarePipelineReport>(`${BUSINESS_REPORTS_URL}/pipeline`, { signal: options?.signal });
  return response.data;
};

/** software_estimate.view */
export const getSoftwareEstimatesConversionReport = async (
  options?: SoftwareRequestOptions
): Promise<SoftwareEstimatesConversionReport> => {
  const response = await apiClient.get<SoftwareEstimatesConversionReport>(`${BUSINESS_REPORTS_URL}/estimates-conversion`, {
    signal: options?.signal,
  });
  return response.data;
};

/** software_contract.view */
export const getSoftwareContractValueReport = async (options?: SoftwareRequestOptions): Promise<SoftwareContractValueReport> => {
  const response = await apiClient.get<SoftwareContractValueReport>(`${BUSINESS_REPORTS_URL}/contract-value`, { signal: options?.signal });
  return response.data;
};

/** software_project.view */
export const getSoftwareProjectProfitabilityReport = async (
  options?: SoftwareRequestOptions
): Promise<SoftwareProjectProfitabilityReport> => {
  const response = await apiClient.get<SoftwareProjectProfitabilityReport>(`${BUSINESS_REPORTS_URL}/project-profitability`, {
    signal: options?.signal,
  });
  return response.data;
};

/** software_invoice.view */
export const getSoftwareInvoiceAgeingReport = async (options?: SoftwareRequestOptions): Promise<SoftwareInvoiceAgeingReport> => {
  const response = await apiClient.get<SoftwareInvoiceAgeingReport>(`${BUSINESS_REPORTS_URL}/invoice-ageing`, { signal: options?.signal });
  return response.data;
};

/* ----------------------------------------------------------------------------------------------
 * Role dashboards under /api/v1/software-dashboards. Permissions: management and project-manager need
 * software_project.view, sales software_estimate.view, finance software_invoice.view, support support_ticket.view.
 * -------------------------------------------------------------------------------------------- */
const DASHBOARDS_URL = "/api/v1/software-dashboards";

export const getSoftwareManagementDashboard = async (
  params?: SoftwareManagementDashboardParams,
  options?: SoftwareRequestOptions
): Promise<SoftwareManagementDashboard> => {
  const response = await apiClient.get<SoftwareManagementDashboard>(`${DASHBOARDS_URL}/management`, {
    params: { date_from: params?.date_from || undefined, date_to: params?.date_to || undefined },
    signal: options?.signal,
  });
  return response.data;
};

export const getSoftwareSalesDashboard = async (options?: SoftwareRequestOptions): Promise<SoftwareSalesDashboard> => {
  const response = await apiClient.get<SoftwareSalesDashboard>(`${DASHBOARDS_URL}/sales`, { signal: options?.signal });
  return response.data;
};

export const getSoftwareProjectManagerDashboard = async (
  options?: SoftwareRequestOptions
): Promise<SoftwareProjectManagerDashboard> => {
  const response = await apiClient.get<SoftwareProjectManagerDashboard>(`${DASHBOARDS_URL}/project-manager`, { signal: options?.signal });
  return response.data;
};

export const getSoftwareFinanceDashboard = async (options?: SoftwareRequestOptions): Promise<SoftwareFinanceDashboard> => {
  const response = await apiClient.get<SoftwareFinanceDashboard>(`${DASHBOARDS_URL}/finance`, { signal: options?.signal });
  return response.data;
};

export const getSoftwareSupportDashboard = async (options?: SoftwareRequestOptions): Promise<SoftwareSupportDashboard> => {
  const response = await apiClient.get<SoftwareSupportDashboard>(`${DASHBOARDS_URL}/support`, { signal: options?.signal });
  return response.data;
};
