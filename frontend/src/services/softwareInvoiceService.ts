import { apiClient } from "./authService";
import type {
  SoftwareInvoice,
  SoftwareInvoiceCreate,
  GenerateInvoiceFromTimeRequest,
  GenerateInvoicePreview,
  SoftwareInvoiceStatusUpdate,
  SoftwareInvoicePaymentCreate,
  SoftwareInvoicePaymentReverse,
  SoftwareInvoicePaymentVerify,
  SoftwarePendingPaymentVerification,
  SoftwareInvoiceRefundCreate,
  SoftwareCreditNoteCreate,
  SoftwareInvoiceFilterParams,
  BillingSummaryResponse,
} from "../types/softwareInvoice";
import {
  executeSoftwareRequest,
  notifySoftwareDataChanged,
  type SoftwareRequestOptions,
} from "./softwareRequestManager";

const BASE_URL = "/api/v1/software-invoices";

export const getSoftwareInvoices = async (
  params?: SoftwareInvoiceFilterParams,
  options?: SoftwareRequestOptions
): Promise<SoftwareInvoice[]> => {
  const query = new URLSearchParams();
  if (params?.status) query.append("status", params.status);
  if (params?.project_id) query.append("project_id", params.project_id);
  if (params?.overdue) query.append("overdue", "true");

  const qs = query.toString();
  const url = qs ? `${BASE_URL}/?${qs}` : `${BASE_URL}/`;
  const requestKey = `invoices:${url}`;

  return executeSoftwareRequest(
    "software_invoices",
    requestKey,
    async () => {
      const response = await apiClient.get<SoftwareInvoice[]>(url, { signal: options?.signal });
      return Array.isArray(response.data) ? response.data : [];
    },
    options
  );
};

export const getSoftwareInvoice = async (
  invoiceId: string
): Promise<SoftwareInvoice> => {
  const response = await apiClient.get<SoftwareInvoice>(
    `${BASE_URL}/${invoiceId}`
  );
  return response.data;
};

export const createSoftwareInvoice = async (
  data: SoftwareInvoiceCreate
): Promise<SoftwareInvoice> => {
  const response = await apiClient.post<SoftwareInvoice>(
    `${BASE_URL}/`,
    data
  );
  notifySoftwareDataChanged("software_invoices");
  return response.data;
};

/** Preview a Monthly Retainer / T&M period invoice without saving it. */
export const previewInvoiceFromTime = async (
  data: GenerateInvoiceFromTimeRequest
): Promise<GenerateInvoicePreview> => {
  const response = await apiClient.post<GenerateInvoicePreview>(
    `${BASE_URL}/generate-from-time`,
    { ...data, dry_run: true }
  );
  return response.data;
};

/** Create a Monthly Retainer / T&M invoice for a billing period. */
export const generateInvoiceFromTime = async (
  data: GenerateInvoiceFromTimeRequest
): Promise<SoftwareInvoice> => {
  const response = await apiClient.post<SoftwareInvoice>(
    `${BASE_URL}/generate-from-time`,
    { ...data, dry_run: false }
  );
  notifySoftwareDataChanged("software_invoices");
  return response.data;
};

export const updateSoftwareInvoiceStatus = async (
  invoiceId: string,
  data: SoftwareInvoiceStatusUpdate
): Promise<SoftwareInvoice> => {
  const response = await apiClient.patch<SoftwareInvoice>(
    `${BASE_URL}/${invoiceId}/status`,
    data
  );
  notifySoftwareDataChanged("software_invoices");
  return response.data;
};

export const recordSoftwareInvoicePayment = async (
  invoiceId: string,
  data: SoftwareInvoicePaymentCreate
): Promise<SoftwareInvoice> => {
  const response = await apiClient.post<SoftwareInvoice>(
    `${BASE_URL}/${invoiceId}/payments`,
    data
  );
  notifySoftwareDataChanged("software_invoices");
  return response.data;
};

export const reverseSoftwareInvoicePayment = async (
  invoiceId: string,
  paymentId: string,
  data: SoftwareInvoicePaymentReverse
): Promise<SoftwareInvoice> => {
  const response = await apiClient.post<SoftwareInvoice>(
    `${BASE_URL}/${invoiceId}/payments/${paymentId}/reverse`,
    data
  );
  notifySoftwareDataChanged("software_invoices");
  return response.data;
};

/** Customer-submitted payments waiting for staff review (software_invoice.view). */
export const getPendingSoftwarePaymentVerifications = async (
  options?: SoftwareRequestOptions
): Promise<SoftwarePendingPaymentVerification[]> => {
  const response = await apiClient.get<SoftwarePendingPaymentVerification[]>(
    `${BASE_URL}/payments/pending-verification`,
    { signal: options?.signal }
  );
  return Array.isArray(response.data) ? response.data : [];
};

/** Approve or reject a customer-submitted payment (software_invoice.payment.create). Returns the updated invoice. */
export const verifySoftwareInvoicePayment = async (
  invoiceId: string,
  paymentId: string,
  data: SoftwareInvoicePaymentVerify
): Promise<SoftwareInvoice> => {
  const response = await apiClient.post<SoftwareInvoice>(
    `${BASE_URL}/${invoiceId}/payments/${paymentId}/verify`,
    data
  );
  notifySoftwareDataChanged("software_invoices");
  return response.data;
};

export const refundSoftwareInvoicePayment = async (
  invoiceId: string,
  paymentId: string,
  data: SoftwareInvoiceRefundCreate
): Promise<SoftwareInvoice> => {
  const response = await apiClient.post<SoftwareInvoice>(
    `${BASE_URL}/${invoiceId}/payments/${paymentId}/refunds`,
    data
  );
  notifySoftwareDataChanged("software_invoices");
  return response.data;
};

export const createSoftwareInvoiceCreditNote = async (
  invoiceId: string,
  data: SoftwareCreditNoteCreate
): Promise<SoftwareInvoice> => {
  const response = await apiClient.post<SoftwareInvoice>(
    `${BASE_URL}/${invoiceId}/credit-notes`,
    data
  );
  notifySoftwareDataChanged("software_invoices");
  return response.data;
};

export const getBillingSummary = async (
  projectId?: string,
  options?: SoftwareRequestOptions
): Promise<BillingSummaryResponse> => {
  const url = projectId
    ? `${BASE_URL}/summary?project_id=${encodeURIComponent(projectId)}`
    : `${BASE_URL}/summary`;
  const requestKey = `invoices-summary:${url}`;

  return executeSoftwareRequest(
    "software_invoices",
    requestKey,
    async () => {
      const response = await apiClient.get<BillingSummaryResponse>(url, { signal: options?.signal });
      return response.data || { items: [] };
    },
    options
  );
};
