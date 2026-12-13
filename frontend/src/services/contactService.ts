import { apiClient } from "./authService";
import type { Contact, ContactCreate, ContactRelationship, ContactUpdate } from "../types/contact";

const getHeaders = () => {
  const token =
    sessionStorage.getItem("access_token") ||
    localStorage.getItem("access_token");
  return token
    ? {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }
    : {};
};

/* ─── Endpoints ─── */

const CONTACTS_ENDPOINTS = {
  LIST: "/api/v1/contacts/",
  MY_CONTACTS: "/api/v1/contacts/my-contacts",
  DETAIL: (id: string) => `/api/v1/contacts/${id}`,
} as const;

/* ─── Service Functions ─── */

export const getContacts = async (params?: { contact_origin?: string }): Promise<Contact[]> => {
  const response = await apiClient.get<any>(CONTACTS_ENDPOINTS.LIST, {
    ...getHeaders(),
    ...(params?.contact_origin ? { params: { contact_origin: params.contact_origin } } : {}),
  });
  if (Array.isArray(response.data)) {
    return response.data;
  }
  if (response.data && Array.isArray(response.data.data)) {
    return response.data.data;
  }
  if (response.data && Array.isArray(response.data.items)) {
    return response.data.items;
  }
  if (response.data && Array.isArray(response.data.results)) {
    return response.data.results;
  }
  return [];
};

export const getMyContacts = async (): Promise<Contact[]> => {
  const response = await apiClient.get<any>(CONTACTS_ENDPOINTS.MY_CONTACTS, getHeaders());
  if (Array.isArray(response.data)) return response.data;
  if (response.data && Array.isArray(response.data.data)) return response.data.data;
  if (response.data && Array.isArray(response.data.items)) return response.data.items;
  return [];
};

export const getContact = async (id: string): Promise<Contact> => {
  const response = await apiClient.get<any>(CONTACTS_ENDPOINTS.DETAIL(id), getHeaders());
  return response.data?.data || response.data;
};

export const createContact = async (data: ContactCreate): Promise<Contact> => {
  const response = await apiClient.post<Contact>(CONTACTS_ENDPOINTS.LIST, data, getHeaders());
  return response.data;
};

export const updateContact = async (id: string, data: ContactUpdate): Promise<Contact> => {
  const response = await apiClient.put<Contact>(CONTACTS_ENDPOINTS.DETAIL(id), data, getHeaders());
  return response.data;
};

export const deleteContact = async (id: string): Promise<void> => {
  await apiClient.delete(CONTACTS_ENDPOINTS.DETAIL(id), getHeaders());
};

/** Agency origin, linked bookings and customer portal status for contacts that have any. */
export const getContactRelationships = async (): Promise<ContactRelationship[]> => {
  // The server has no such route (it answers 404/405, or 422 when "relationships" is read as a contact id).
  // After the first answer like that, fail without another request; callers already treat a failure as "no extra details".
  if (relationshipsUnsupported) throw new Error("Contact relationship details are not available on this server.");
  try {
    const response = await apiClient.get<{ items: ContactRelationship[] }>(
      "/api/v1/contacts/relationships",
      getHeaders()
    );
    return Array.isArray(response.data?.items) ? response.data.items : [];
  } catch (err: any) {
    const status = err?.response?.status;
    if (status === 404 || status === 405 || status === 422) relationshipsUnsupported = true;
    throw err;
  }
};

let relationshipsUnsupported = false;
