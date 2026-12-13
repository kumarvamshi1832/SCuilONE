import { apiClient } from "./authService";
import { agencyApiClient } from "./agencyAuthService";
import type { AuditLog, AuditLogsResponse } from "../types/auditLog";
import type {
  AgencyDashboardSummary,
  CompanyDashboardSummary,
  AgencyTeamMember,
  AgencyTeamMemberCreateRequest,
  AgencyLead,
  AgencyLeadCreateRequest,
  AgencyLeadUpdateRequest,
  AgencyRequirement,
  AgencyRequirementCreateRequest,
  AgencyRequirementUpdateRequest,
  CrossCompanyPropertyMatch,
  AgencyShortlistAddRequest,
  AgencyShortlistRecord,
  AgencyOwnSiteVisit,
  AgencySiteVisitRequest,
  CompanySiteVisitDecisionRequest,
  SiteVisitFeedbackRequest,
  AgencyOfferCreateRequest,
  CompanyOfferDecisionRequest,
  AgencySaleBookingRequestCreate,
  AgencySaleBookingRequestRecord,
  CompanySaleBookingDecisionRequest,
  AgencyPaymentEvidenceRequest,
  AgencyRentalBookingRequestCreate,
  AgencyBookingPaymentSummary,
  AgencyCustomerCommissionCreate,
  AgencyCommissionsSummaryResponse,
  CompanyCommissionsSummaryResponse,
  CompanyCommissionCalculateRequest,
  CompanyCommissionActionRequest,
  LeaseEscalationPreviewRequest,
  LeaseEscalationPreviewResponse,
  EntityAwareSupportCreateRequest,
} from "../types/agencyWorkflow";

/* --------------------------------------------------------------------------
   Dashboards
   -------------------------------------------------------------------------- */

export async function getAgencyDashboardSummary(): Promise<AgencyDashboardSummary> {
  const response = await agencyApiClient.get<AgencyDashboardSummary>(
    "/api/v1/agency-dashboard/summary"
  );
  return response.data;
}

export async function getCompanyDashboardSummary(): Promise<CompanyDashboardSummary> {
  const response = await apiClient.get<CompanyDashboardSummary>(
    "/api/v1/company-dashboard/summary"
  );
  return response.data;
}

/* --------------------------------------------------------------------------
   Team Members
   -------------------------------------------------------------------------- */

export async function createAgencyTeamMember(
  payload: AgencyTeamMemberCreateRequest
): Promise<AgencyTeamMember> {
  const response = await agencyApiClient.post<AgencyTeamMember>(
    "/api/v1/agency/team-members",
    payload
  );
  return response.data;
}

/* --------------------------------------------------------------------------
   Leads, Requirements, Matching & Shortlists
   -------------------------------------------------------------------------- */

export async function createAgencyLead(
  payload: AgencyLeadCreateRequest
): Promise<AgencyLead> {
  const response = await agencyApiClient.post<AgencyLead>(
    "/api/v1/agency/leads",
    payload
  );
  return response.data;
}

export async function listAgencyLeads(): Promise<{ items: AgencyLead[] }> {
  const response = await agencyApiClient.get<{ items: AgencyLead[] }>(
    "/api/v1/agency/leads"
  );
  return response.data;
}

export async function updateAgencyLead(
  leadId: string,
  payload: AgencyLeadUpdateRequest
): Promise<AgencyLead> {
  const response = await agencyApiClient.patch<AgencyLead>(
    `/api/v1/agency/leads/${leadId}`,
    payload
  );
  return response.data;
}

export async function deleteAgencyLead(
  leadId: string
): Promise<{ deleted: boolean; id: string }> {
  const response = await agencyApiClient.delete<{ deleted: boolean; id: string }>(
    `/api/v1/agency/leads/${leadId}`
  );
  return response.data;
}

export async function listAgencyRequirements(
  agencyLeadId?: string
): Promise<{ items: AgencyRequirement[]; total: number }> {
  const response = await agencyApiClient.get<{ items: AgencyRequirement[]; total: number }>(
    "/api/v1/agency/requirements",
    { params: agencyLeadId ? { agency_lead_id: agencyLeadId } : undefined }
  );
  return response.data;
}

export async function createAgencyRequirement(
  payload: AgencyRequirementCreateRequest
): Promise<AgencyRequirement> {
  const response = await agencyApiClient.post<AgencyRequirement>(
    "/api/v1/agency/requirements",
    payload
  );
  return response.data;
}

export async function updateAgencyRequirement(
  requirementId: string,
  payload: AgencyRequirementUpdateRequest
): Promise<AgencyRequirement> {
  const response = await agencyApiClient.patch<AgencyRequirement>(
    `/api/v1/agency/requirements/${requirementId}`,
    payload
  );
  return response.data;
}

export async function deleteAgencyRequirement(
  requirementId: string
): Promise<{ deleted: boolean; id: string }> {
  const response = await agencyApiClient.delete<{ deleted: boolean; id: string }>(
    `/api/v1/agency/requirements/${requirementId}`
  );
  return response.data;
}

export async function getCrossCompanyMatches(
  requirementId: string
): Promise<{ items: CrossCompanyPropertyMatch[]; total: number }> {
  const response = await agencyApiClient.get<{
    items: CrossCompanyPropertyMatch[];
    total: number;
  }>(`/api/v1/agency/requirements/${requirementId}/matches`);
  return response.data;
}

export async function listAgencyShortlists(): Promise<{ items: AgencyShortlistRecord[]; total: number }> {
  const response = await agencyApiClient.get("/api/v1/agency/shortlists");
  return response.data;
}

export async function listAgencyOwnSiteVisits(): Promise<{ items: AgencyOwnSiteVisit[]; total: number }> {
  const response = await agencyApiClient.get("/api/v1/agency/own-site-visits");
  return response.data;
}

export async function addAgencyShortlist(
  payload: AgencyShortlistAddRequest
): Promise<{ id: string; property_id: string; status: string }> {
  const response = await agencyApiClient.post(
    "/api/v1/agency/shortlists",
    payload
  );
  return response.data;
}

/* --------------------------------------------------------------------------
   Site Visits & Feedback
   -------------------------------------------------------------------------- */

export async function agencyRequestSiteVisit(
  payload: AgencySiteVisitRequest
): Promise<{ id: string; company_approval_status: string; status: string }> {
  const response = await agencyApiClient.post(
    "/api/v1/agency/site-visits/request",
    payload
  );
  return response.data;
}

export async function companySiteVisitDecision(
  visitId: string,
  payload: CompanySiteVisitDecisionRequest
): Promise<{ id: string; company_approval_status: string; status: string }> {
  const response = await apiClient.post(
    `/api/v1/company/site-visits/${visitId}/decision`,
    payload
  );
  return response.data;
}

export async function agencySiteVisitFeedback(
  visitId: string,
  payload: SiteVisitFeedbackRequest
): Promise<{ id: string; status: string; agency_feedback: string }> {
  const response = await agencyApiClient.post(
    `/api/v1/agency/site-visits/${visitId}/feedback`,
    payload
  );
  return response.data;
}

export async function companySiteVisitFeedback(
  visitId: string,
  payload: SiteVisitFeedbackRequest
): Promise<{ id: string; status: string; company_feedback: string }> {
  const response = await apiClient.post(
    `/api/v1/company/site-visits/${visitId}/feedback`,
    payload
  );
  return response.data;
}

/* --------------------------------------------------------------------------
   Agency Offers & Decisions
   -------------------------------------------------------------------------- */

export async function agencySubmitOffer(
  payload: AgencyOfferCreateRequest
): Promise<{ id: string; offered_price: string; status: string; version_number: number }> {
  const response = await agencyApiClient.post(
    "/api/v1/agency/offers",
    payload
  );
  return response.data;
}

export async function companyOfferDecision(
  offerId: string,
  payload: CompanyOfferDecisionRequest
): Promise<{
  id: string;
  offered_price: string;
  status: string;
  offer_type: string;
  version_number: number;
}> {
  const response = await apiClient.post(
    `/api/v1/company/offers/${offerId}/decision`,
    payload
  );
  return response.data;
}

/* --------------------------------------------------------------------------
   Agency Sale & Rental Booking Requests & Agreements
   -------------------------------------------------------------------------- */

export async function agencySubmitSaleBookingRequest(
  payload: AgencySaleBookingRequestCreate
): Promise<{
  id: string;
  status: string;
  property_id: string;
  customer_name?: string;
  customer_email?: string | null;
  customer_phone?: string | null;
}> {
  const response = await agencyApiClient.post(
    "/api/v1/agency/sale-booking-requests",
    payload
  );
  return response.data;
}

/** The agency's own Sale booking requests with the company's decision and booking progress. */
export async function agencyListSaleBookingRequests(
  status?: string
): Promise<AgencySaleBookingRequestRecord[]> {
  const response = await agencyApiClient.get<{ items: AgencySaleBookingRequestRecord[] }>(
    "/api/v1/agency/sale-booking-requests",
    { params: status ? { status } : undefined }
  );
  return Array.isArray(response.data?.items) ? response.data.items : [];
}

/** Agency Sale booking requests sent to this company, with buyer, contact and portal status. */
export async function companyListAgencyBookingRequests(
  status?: string
): Promise<AgencySaleBookingRequestRecord[]> {
  const response = await apiClient.get<{ items: AgencySaleBookingRequestRecord[] }>(
    "/api/v1/company/agency-booking-requests",
    { params: status ? { status } : undefined }
  );
  return Array.isArray(response.data?.items) ? response.data.items : [];
}

export async function agencySubmitRentalBookingRequest(
  payload: AgencyRentalBookingRequestCreate
): Promise<{ id: string; booking_type: string; status: string; hold_expires_at: string | null }> {
  const response = await agencyApiClient.post(
    "/api/v1/agency/rental-booking-requests",
    payload
  );
  return response.data;
}

export async function companySaleBookingDecision(
  requestId: string,
  payload: CompanySaleBookingDecisionRequest
): Promise<{
  id: string;
  status: string;
  booking_id: string | null;
  hold_expires_at: string | null;
  agreement_status: string;
  contact_id?: string | null;
  contact_created?: boolean;
}> {
  const response = await apiClient.post(
    `/api/v1/company/agency-booking-requests/${requestId}/decision`,
    payload
  );
  return response.data;
}

export async function agencySignSaleAgreement(
  requestId: string,
  customerSignedName: string
): Promise<{ id: string; agreement_status: string; customer_signed_name: string }> {
  const response = await agencyApiClient.post(
    `/api/v1/agency/sale-booking-requests/${requestId}/sign-agreement`,
    { customer_signed_name: customerSignedName }
  );
  return response.data;
}

export async function agencySubmitPaymentEvidence(
  requestId: string,
  payload: AgencyPaymentEvidenceRequest
): Promise<{ payment_id: string; status: string; amount: string }> {
  const response = await agencyApiClient.post(
    `/api/v1/agency/sale-booking-requests/${requestId}/payment-evidence`,
    payload
  );
  return response.data;
}

export async function companyVerifyPayment(
  paymentId: string,
  decision: "Verify" | "Reject",
  notes?: string
): Promise<{ payment_id: string; status: string }> {
  const response = await apiClient.post(
    `/api/v1/company/payments/${paymentId}/verify`,
    { decision, notes }
  );
  return response.data;
}

export async function companyConfirmSaleBooking(
  requestId: string
): Promise<{ booking_id: string; status: string; contact_id: string | null }> {
  const response = await apiClient.post(
    `/api/v1/company/agency-booking-requests/${requestId}/confirm`
  );
  return response.data;
}

export async function getAgencyBookingPaymentSummary(
  bookingId: string
): Promise<AgencyBookingPaymentSummary> {
  const response = await agencyApiClient.get<AgencyBookingPaymentSummary>(
    `/api/v1/agency/bookings/${bookingId}/payment-summary`
  );
  return response.data;
}

/* --------------------------------------------------------------------------
   Entity-Aware After-Sales Support
   -------------------------------------------------------------------------- */

export async function createRoutedSupportRequest(
  payload: EntityAwareSupportCreateRequest
): Promise<any> {
  const response = await apiClient.post(
    "/api/v1/company/after-sales/support-requests",
    payload
  );
  return response.data;
}

/* --------------------------------------------------------------------------
   Commissions (Company & Agency Side)
   -------------------------------------------------------------------------- */

export async function companyCreateCommission(
  payload: CompanyCommissionCalculateRequest
): Promise<{ id: string; gross_commission: string; net_payable: string; status: string }> {
  const response = await apiClient.post(
    "/api/v1/company/commissions",
    payload
  );
  return response.data;
}

export async function companyCommissionAction(
  entryId: string,
  payload: CompanyCommissionActionRequest
): Promise<{ id: string; status: string; payout_reference: string | null }> {
  const response = await apiClient.post(
    `/api/v1/company/commissions/${entryId}/action`,
    payload
  );
  return response.data;
}

export async function companyGetCommissionsSummary(): Promise<CompanyCommissionsSummaryResponse> {
  const response = await apiClient.get<CompanyCommissionsSummaryResponse>(
    "/api/v1/company/commissions/summary"
  );
  return response.data;
}

/**
 * Recover company-created commission entries from the backend Audit Logs endpoint
 * (`module=agency_commission_entries`), so cross-session / post-reload ledgers never appear blank
 * even though `/api/v1/company/commissions/summary` returns aggregates without `items[]`.
 */
export async function companyListCommissionAuditEntries(
  pageSize = 100
): Promise<AuditLog[]> {
  try {
    const response = await apiClient.get<AuditLogsResponse>("/api/v1/audit-logs/", {
      params: {
        module: "agency_commission_entries",
        action: "CREATE",
        page: 1,
        page_size: Math.min(Math.max(pageSize, 1), 100),
      },
    });
    return Array.isArray(response.data?.items) ? response.data.items : [];
  } catch {
    return [];
  }
}

export async function agencyCreateCustomerCommission(
  payload: AgencyCustomerCommissionCreate
): Promise<any> {
  const response = await agencyApiClient.post(
    "/api/v1/agency/commissions/customer-side",
    payload
  );
  return response.data;
}

export async function agencyMarkCustomerCommissionPaid(
  entryId: string,
  payoutReference: string,
  notes?: string
): Promise<any> {
  const response = await agencyApiClient.post(
    `/api/v1/agency/commissions/${entryId}/mark-customer-paid`,
    { payout_reference: payoutReference, notes }
  );
  return response.data;
}

export async function agencyGetCommissionsSummary(): Promise<AgencyCommissionsSummaryResponse> {
  const response = await agencyApiClient.get<AgencyCommissionsSummaryResponse>(
    "/api/v1/agency/commissions/summary"
  );
  return response.data;
}

/* --------------------------------------------------------------------------
   Lease Escalation Preview Schedule
   -------------------------------------------------------------------------- */

export async function previewLeaseEscalation(
  payload: LeaseEscalationPreviewRequest
): Promise<LeaseEscalationPreviewResponse> {
  const response = await agencyApiClient.post<any>(
    "/api/v1/rentals/lease-escalation/preview",
    payload
  );
  const raw = response.data;
  const rawSchedule = Array.isArray(raw?.schedule) ? raw.schedule : [];
  if (rawSchedule.length > 0 && "month" in rawSchedule[0] && !("year" in rawSchedule[0])) {
    const freq = Math.max(1, Number(raw?.escalation_frequency_months || payload.escalation_frequency_months || 12));
    const grouped: LeaseEscalationPreviewResponse["schedule"] = [];
    for (let i = 0; i < rawSchedule.length; i += freq) {
      const slice = rawSchedule.slice(i, i + freq);
      const totalCents = slice.reduce((sum: number, item: any) => sum + Math.round(Number(item.lease_amount || 0) * 100), 0);
      grouped.push({
        year: Math.floor(i / freq) + 1,
        month_start: Number(slice[0].month),
        month_end: Number(slice[slice.length - 1].month),
        monthly_rent: String(slice[0].lease_amount ?? "0.00"),
        total_for_period: (totalCents / 100).toFixed(2),
      });
    }
    return { ...raw, schedule: grouped };
  }
  return raw;
}
