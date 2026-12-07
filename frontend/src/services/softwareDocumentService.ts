import { apiClient } from "./authService";
import { portalApiClient } from "./customerPortalAuthService";
import { downloadAuthenticatedFile } from "../utils/downloadFile";

/**
 * Authenticated PDF downloads for software documents.
 *
 *  Staff   GET /api/v1/software-contracts/{id}/pdf   software_contract.view
 *          GET /api/v1/software-estimates/{id}/pdf   software_estimate.view
 *          GET /api/v1/software-invoices/{id}/pdf    software_invoice.view
 *  Portal  GET /api/v1/customer-portal/software/{contracts|estimates|invoices}/{id}/pdf
 *          (customer token; the backend refuses drafts and other customers' records)
 *
 * The server names the file from the document number (Content-Disposition); the fallback below is only used when
 * that header is missing.
 */
export type SoftwareDocumentKind = "contract" | "estimate" | "invoice";

const STAFF_PATH: Record<SoftwareDocumentKind, string> = {
  contract: "/api/v1/software-contracts",
  estimate: "/api/v1/software-estimates",
  invoice: "/api/v1/software-invoices",
};

const PORTAL_PATH: Record<SoftwareDocumentKind, string> = {
  contract: "/api/v1/customer-portal/software/contracts",
  estimate: "/api/v1/customer-portal/software/estimates",
  invoice: "/api/v1/customer-portal/software/invoices",
};

const fallbackName = (kind: SoftwareDocumentKind, reference: string | null | undefined, id: string): string =>
  `${(reference || `${kind}-${id.slice(0, 8)}`).replace(/\s+/g, "_")}.pdf`;

export const staffPdfUrl = (kind: SoftwareDocumentKind, id: string): string => `${STAFF_PATH[kind]}/${id}/pdf`;
export const portalPdfUrl = (kind: SoftwareDocumentKind, id: string): string => `${PORTAL_PATH[kind]}/${id}/pdf`;

export const downloadStaffSoftwarePdf = (kind: SoftwareDocumentKind, id: string, reference?: string | null): Promise<string> =>
  downloadAuthenticatedFile(apiClient, staffPdfUrl(kind, id), fallbackName(kind, reference, id));

export const downloadPortalSoftwarePdf = (kind: SoftwareDocumentKind, id: string, reference?: string | null): Promise<string> =>
  downloadAuthenticatedFile(portalApiClient, portalPdfUrl(kind, id), fallbackName(kind, reference, id));
