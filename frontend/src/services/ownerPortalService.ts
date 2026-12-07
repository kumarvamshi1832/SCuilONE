import axios from "axios";
import { apiClient } from "./authService";
import { rateLimitMessage } from "../utils/rateLimit";
import type {
  OwnerLoginRequest,
  OwnerLoginResponse,
  OwnerStatementsResponse,
  ApproveMandateResponse,
  CreatePropertyOwnerRequest,
  CreatePropertyOwnerResponse,
  CreateOwnerMandateRequest,
  CreateOwnerMandateResponse,
  CreateOwnerPayoutRequest,
  CreateOwnerPayoutResponse,
  MarkOwnerPayoutPaidRequest,
  MarkOwnerPayoutPaidResponse,
} from "../types/ownerPortal";

const API_BASE_URL = String(import.meta.env.VITE_API_BASE_URL ?? "")
  .trim()
  .replace(/\/+$/, "");

const OWNER_TOKEN_KEY = "owner_portal_access_token";
const OWNER_REFRESH_KEY = "owner_portal_refresh_token";
const OWNER_ID_KEY = "owner_portal_owner_id";
const OWNER_EMAIL_KEY = "owner_portal_email";

const ownerPortalClient = axios.create({
  baseURL: API_BASE_URL || undefined,
  headers: {
    "Content-Type": "application/json",
    Accept: "application/json",
  },
  timeout: 15000,
});

ownerPortalClient.interceptors.request.use((config) => {
  const token =
    sessionStorage.getItem(OWNER_TOKEN_KEY) ||
    localStorage.getItem(OWNER_TOKEN_KEY);
  if (token) {
    if (typeof config.headers.set === "function") {
      config.headers.set("Authorization", `Bearer ${token}`);
    } else {
      config.headers["Authorization"] = `Bearer ${token}`;
    }
  }
  return config;
});

function extractOwnerApiError(error: unknown, fallback: string): Error {
  const rateLimited = rateLimitMessage(error);
  if (rateLimited) return new Error(rateLimited);
  if (axios.isAxiosError(error) && error.response) {
    const data = error.response.data as Record<string, unknown> | undefined;
    if (typeof data?.detail === "string" && data.detail.trim()) {
      return new Error(data.detail);
    }
    if (typeof data?.message === "string" && data.message.trim()) {
      return new Error(data.message);
    }
    if (Array.isArray(data?.detail) && data.detail.length > 0) {
      const first = data.detail[0] as { msg?: string } | undefined;
      if (first?.msg) return new Error(first.msg);
    }
  }
  if (error instanceof Error) return error;
  return new Error(fallback);
}

export function saveOwnerSession(
  data: OwnerLoginResponse,
  email: string,
  rememberMe: boolean = true
): void {
  const target = rememberMe ? localStorage : sessionStorage;
  const secondary = rememberMe ? sessionStorage : localStorage;

  secondary.removeItem(OWNER_TOKEN_KEY);
  secondary.removeItem(OWNER_REFRESH_KEY);
  secondary.removeItem(OWNER_ID_KEY);
  secondary.removeItem(OWNER_EMAIL_KEY);

  target.setItem(OWNER_TOKEN_KEY, data.access_token);
  target.setItem(OWNER_REFRESH_KEY, data.refresh_token);
  target.setItem(OWNER_ID_KEY, data.owner_id);
  target.setItem(OWNER_EMAIL_KEY, email.trim().toLowerCase());
}

export function clearOwnerSession(): void {
  [localStorage, sessionStorage].forEach((store) => {
    store.removeItem(OWNER_TOKEN_KEY);
    store.removeItem(OWNER_REFRESH_KEY);
    store.removeItem(OWNER_ID_KEY);
    store.removeItem(OWNER_EMAIL_KEY);
  });
}

export function isOwnerPortalAuthenticated(): boolean {
  return Boolean(
    sessionStorage.getItem(OWNER_TOKEN_KEY) ||
      localStorage.getItem(OWNER_TOKEN_KEY)
  );
}

export function getOwnerSessionInfo(): { ownerId: string; email: string } {
  const ownerId =
    sessionStorage.getItem(OWNER_ID_KEY) ||
    localStorage.getItem(OWNER_ID_KEY) ||
    "";
  const email =
    sessionStorage.getItem(OWNER_EMAIL_KEY) ||
    localStorage.getItem(OWNER_EMAIL_KEY) ||
    "";
  return { ownerId, email };
}

/* ─── Owner Portal Endpoints ─── */

export async function ownerPortalLogin(
  payload: OwnerLoginRequest,
  rememberMe: boolean = true
): Promise<OwnerLoginResponse> {
  try {
    const response = await ownerPortalClient.post<OwnerLoginResponse>(
      "/api/v1/owner-portal/auth/login",
      {
        email: payload.email.trim().toLowerCase(),
        password: payload.password,
      }
    );
    saveOwnerSession(response.data, payload.email, rememberMe);
    return response.data;
  } catch (err) {
    throw extractOwnerApiError(err, "Invalid owner email or password.");
  }
}

export async function getOwnerStatements(): Promise<OwnerStatementsResponse> {
  try {
    const response = await ownerPortalClient.get<OwnerStatementsResponse>(
      "/api/v1/owner-portal/statements"
    );
    return response.data;
  } catch (err) {
    if (axios.isAxiosError(err) && err.response?.status === 401) {
      clearOwnerSession();
    }
    throw extractOwnerApiError(err, "Failed to load owner statements.");
  }
}

export async function approveOwnerMandate(
  mandateId: string
): Promise<ApproveMandateResponse> {
  try {
    const response = await ownerPortalClient.post<ApproveMandateResponse>(
      `/api/v1/owner-portal/mandates/${encodeURIComponent(mandateId.trim())}/approve`,
      {}
    );
    return response.data;
  } catch (err) {
    if (axios.isAxiosError(err) && err.response?.status === 401) {
      clearOwnerSession();
    }
    throw extractOwnerApiError(err, "Failed to approve mandate.");
  }
}

/* ─── CRM Staff / Paid Agency Property Owner Management Endpoints ─── */

export async function createPropertyOwner(
  payload: CreatePropertyOwnerRequest
): Promise<CreatePropertyOwnerResponse> {
  try {
    const response = await apiClient.post<CreatePropertyOwnerResponse>(
      "/api/v1/property-owners",
      payload
    );
    return response.data;
  } catch (err) {
    throw extractOwnerApiError(err, "Failed to create property owner.");
  }
}

export async function createOwnerMandate(
  payload: CreateOwnerMandateRequest
): Promise<CreateOwnerMandateResponse> {
  try {
    const response = await apiClient.post<CreateOwnerMandateResponse>(
      "/api/v1/owner-mandates",
      payload
    );
    return response.data;
  } catch (err) {
    throw extractOwnerApiError(err, "Failed to create owner mandate.");
  }
}

export async function createOwnerPayout(
  payload: CreateOwnerPayoutRequest
): Promise<CreateOwnerPayoutResponse> {
  try {
    const response = await apiClient.post<CreateOwnerPayoutResponse>(
      "/api/v1/owner-payouts",
      payload
    );
    return response.data;
  } catch (err) {
    throw extractOwnerApiError(err, "Failed to create owner payout ledger.");
  }
}

export async function markOwnerPayoutPaid(
  ledgerId: string,
  payload: MarkOwnerPayoutPaidRequest
): Promise<MarkOwnerPayoutPaidResponse> {
  try {
    const response = await apiClient.post<MarkOwnerPayoutPaidResponse>(
      `/api/v1/owner-payouts/${encodeURIComponent(ledgerId.trim())}/mark-paid`,
      payload
    );
    return response.data;
  } catch (err) {
    throw extractOwnerApiError(err, "Failed to mark payout as paid.");
  }
}
