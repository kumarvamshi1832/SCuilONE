import axios from "axios";
import { apiClient } from "./authService";
import { agencyApiClient } from "./agencyAuthService";
import type {
  RealEstateBusinessProfileResponse,
  RealEstateBusinessProfileUpdate,
  AgencyInviteCreateRequest,
  AgencyInvitationItem,
  AgencyInvitationPreviewResponse,
  InvitationOnboardingRequest,
  CompanyAgencyConnection,
  AgencyAgreementVersion,
  AgencySharedProperty,
  AgencyNotificationsResponse,
} from "../types/agency";

/* --------------------------------------------------------------------------
   Real Estate Business Profile
   -------------------------------------------------------------------------- */

export async function getRealEstateBusinessProfile(): Promise<RealEstateBusinessProfileResponse> {
  const response = await apiClient.get<RealEstateBusinessProfileResponse>(
    "/api/v1/real-estate/business-profile"
  );
  return response.data;
}

export async function updateRealEstateBusinessProfile(
  payload: RealEstateBusinessProfileUpdate
): Promise<{ message: string; business_type: string; display_name: string | null }> {
  const response = await apiClient.patch(
    "/api/v1/real-estate/business-profile",
    payload
  );
  return response.data;
}

/* --------------------------------------------------------------------------
   Agency Invitation Preview & Onboarding (Public / Token-based)
   -------------------------------------------------------------------------- */

export async function previewAgencyInvitation(
  token: string
): Promise<AgencyInvitationPreviewResponse> {
  const response = await axios.get<AgencyInvitationPreviewResponse>(
    `/api/v1/agency-invitations/preview/${encodeURIComponent(token)}`
  );
  return response.data;
}

export async function completeAgencyOnboarding(
  payload: InvitationOnboardingRequest
): Promise<any> {
  const response = await axios.post(
    "/api/v1/agency-invitations/onboard",
    payload
  );
  return response.data;
}

/* --------------------------------------------------------------------------
   Company-Side Agency Management (Used by Real Estate Company Staff)
   -------------------------------------------------------------------------- */

export async function lookupExistingAgency(
  email: string,
  phone?: string
): Promise<{ found: boolean; message: string; agency?: any }> {
  const params: Record<string, string> = { email };
  if (phone) params.phone = phone;
  const response = await apiClient.get("/api/v1/company/agencies/lookup", {
    params,
  });
  return response.data;
}

export async function companyInviteAgency(
  payload: AgencyInviteCreateRequest
): Promise<any> {
  const response = await apiClient.post(
    "/api/v1/company/agencies/invitations",
    payload
  );
  return response.data;
}

export async function companyListAgencyInvitations(): Promise<{
  items: AgencyInvitationItem[];
}> {
  const response = await apiClient.get<{ items: AgencyInvitationItem[] }>(
    "/api/v1/company/agencies/invitations"
  );
  return response.data;
}

export async function companyListConnections(): Promise<{
  items: CompanyAgencyConnection[];
}> {
  const response = await apiClient.get<{ items: CompanyAgencyConnection[] }>(
    "/api/v1/company/agency-connections"
  );
  return response.data;
}

export async function companyListAgreementVersions(
  connectionId: string
): Promise<{ items: AgencyAgreementVersion[] }> {
  const response = await apiClient.get<{ items: AgencyAgreementVersion[] }>(
    `/api/v1/company/agency-connections/${connectionId}/agreements`
  );
  return response.data;
}

export async function companyCounterproposeAgreement(
  connectionId: string,
  payload: any
): Promise<AgencyAgreementVersion> {
  const response = await apiClient.post<AgencyAgreementVersion>(
    `/api/v1/company/agency-connections/${connectionId}/counterpropose`,
    payload
  );
  return response.data;
}

export async function companySignAgreement(
  connectionId: string,
  signatureName: string
): Promise<{ connection: CompanyAgencyConnection; agreement_version: AgencyAgreementVersion }> {
  const response = await apiClient.post(
    `/api/v1/company/agency-connections/${connectionId}/sign`,
    { signature_name: signatureName, accepted_terms: true }
  );
  return response.data;
}

export async function companyActivateConnection(
  connectionId: string
): Promise<CompanyAgencyConnection> {
  const response = await apiClient.post<CompanyAgencyConnection>(
    `/api/v1/company/agency-connections/${connectionId}/activate`
  );
  return response.data;
}

export async function companySuspendConnection(
  connectionId: string,
  reason: string
): Promise<CompanyAgencyConnection> {
  const response = await apiClient.post<CompanyAgencyConnection>(
    `/api/v1/company/agency-connections/${connectionId}/suspend`,
    { reason }
  );
  return response.data;
}

export async function companyResumeConnection(
  connectionId: string,
  reason: string
): Promise<CompanyAgencyConnection> {
  const response = await apiClient.post<CompanyAgencyConnection>(
    `/api/v1/company/agency-connections/${connectionId}/resume`,
    { reason }
  );
  return response.data;
}

export async function companyTerminateConnection(
  connectionId: string,
  reason: string,
  postTerminationPolicy?: "preserve_active_transactions" | "company_direct_takeover"
): Promise<CompanyAgencyConnection> {
  const response = await apiClient.post<CompanyAgencyConnection>(
    `/api/v1/company/agency-connections/${connectionId}/terminate`,
    { reason, post_termination_policy: postTerminationPolicy }
  );
  return response.data;
}

export async function companyRejectConnection(
  connectionId: string,
  reason: string
): Promise<CompanyAgencyConnection> {
  const response = await apiClient.post<CompanyAgencyConnection>(
    `/api/v1/company/agency-connections/${connectionId}/reject`,
    { reason }
  );
  return response.data;
}

export async function companyUpdatePropertyAccess(
  connectionId: string,
  payload: {
    sharing_scope?: "all_eligible" | "selected_properties";
    grant_property_ids?: string[];
    revoke_property_ids?: string[];
    notes?: string;
  }
): Promise<any> {
  const response = await apiClient.put(
    `/api/v1/company/agency-connections/${connectionId}/property-access`,
    payload
  );
  return response.data;
}

/* --------------------------------------------------------------------------
   Agency-Side Operations (Used by Authenticated Agency Actors)
   -------------------------------------------------------------------------- */

export async function agencySearchCompanies(
  query?: string
): Promise<{ items: Array<{ tenant_id: string; name: string; industry: string }> }> {
  const params: Record<string, string> = {};
  if (query) params.q = query;
  const response = await agencyApiClient.get(
    "/api/v1/agency/companies/search",
    { params }
  );
  return response.data;
}

export async function agencyRequestConnection(payload: {
  company_tenant_id: string;
  can_sale: boolean;
  can_rent: boolean;
  can_lease: boolean;
  sharing_scope?: "all_eligible" | "selected_properties";
  commission_terms?: any;
  responsibilities?: any;
  agreement_text?: string;
  start_date?: string;
  expiry_date?: string;
  termination_notice_days?: number;
  notes?: string;
}): Promise<CompanyAgencyConnection> {
  const response = await agencyApiClient.post<CompanyAgencyConnection>(
    "/api/v1/agency/connections/request",
    payload
  );
  return response.data;
}

export async function agencyListConnections(): Promise<{
  items: CompanyAgencyConnection[];
}> {
  const response = await agencyApiClient.get<{ items: CompanyAgencyConnection[] }>(
    "/api/v1/agency/connections"
  );
  return response.data;
}

export async function agencyListAgreementVersions(
  connectionId: string
): Promise<{ items: AgencyAgreementVersion[] }> {
  const response = await agencyApiClient.get<{ items: AgencyAgreementVersion[] }>(
    `/api/v1/agency/connections/${connectionId}/agreements`
  );
  return response.data;
}

export async function agencyCounterproposeAgreement(
  connectionId: string,
  payload: any
): Promise<AgencyAgreementVersion> {
  const response = await agencyApiClient.post<AgencyAgreementVersion>(
    `/api/v1/agency/connections/${connectionId}/counterpropose`,
    payload
  );
  return response.data;
}

export async function agencySignAgreement(
  connectionId: string,
  signatureName: string
): Promise<{ connection: CompanyAgencyConnection; agreement_version: AgencyAgreementVersion }> {
  const response = await agencyApiClient.post(
    `/api/v1/agency/connections/${connectionId}/sign`,
    { signature_name: signatureName, accepted_terms: true }
  );
  return response.data;
}

export async function agencyRejectConnection(
  connectionId: string,
  reason: string
): Promise<CompanyAgencyConnection> {
  const response = await agencyApiClient.post<CompanyAgencyConnection>(
    `/api/v1/agency/connections/${connectionId}/reject`,
    { reason }
  );
  return response.data;
}

export async function agencyListSharedProperties(params?: {
  company_tenant_id?: string;
  listing_type?: string;
  city?: string;
  status?: string;
}): Promise<{ items: AgencySharedProperty[]; total: number }> {
  const response = await agencyApiClient.get<{ items: AgencySharedProperty[]; total: number }>(
    "/api/v1/agency/shared-properties",
    { params }
  );
  const rawItems = Array.isArray(response.data?.items) ? response.data.items : [];
  const items: AgencySharedProperty[] = rawItems.map((item) => ({
    ...item,
    id: item.id || item.property_id || "",
    company_tenant_id: item.company_tenant_id || item.source_company_tenant_id || "",
    company_name: item.company_name || item.source_company_name || "",
    currency: item.currency || "₹",
  }));
  return {
    items,
    total: typeof response.data?.total === "number" ? response.data.total : items.length,
  };
}

export async function agencyListNotifications(
  unreadOnly: boolean = false,
  options?: { skip?: number; limit?: number }
): Promise<AgencyNotificationsResponse> {
  const params: Record<string, any> = { unread_only: unreadOnly };
  if (typeof options?.skip === "number") params.skip = options.skip;
  if (typeof options?.limit === "number") params.limit = options.limit;
  const response = await agencyApiClient.get<AgencyNotificationsResponse>(
    "/api/v1/agency/notifications",
    { params }
  );
  return response.data;
}

export async function agencyMarkAllNotificationsRead(): Promise<{
  message: string;
  marked_count: number;
}> {
  const response = await agencyApiClient.post(
    "/api/v1/agency/notifications/read-all"
  );
  return response.data;
}

export async function agencyMarkNotificationRead(
  notificationId: string
): Promise<{ message: string; notification_id: string }> {
  const response = await agencyApiClient.post(
    `/api/v1/agency/notifications/${notificationId}/read`
  );
  return response.data;
}

export async function agencyUpgradeToPaid(payload: {
  company_name?: string | null;
  gst_number?: string | null;
  rera_registration_number?: string | null;
  city?: string | null;
  state?: string | null;
  office_address?: string | null;
}): Promise<any> {
  const response = await agencyApiClient.post(
    "/api/v1/agency/upgrade-to-paid",
    payload
  );
  return response.data;
}
