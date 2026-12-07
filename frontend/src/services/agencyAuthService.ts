import axios, { type AxiosInstance, type InternalAxiosRequestConfig } from "axios";
import type { AgencyLoginResponse, AgencyActorMeResponse } from "../types/agency";
import {
  clearCrmAuthStorage,
  clearDedicatedAgencyAuthStorage,
  type AuthStorageScope,
} from "../utils/authRouting";
import { clearPlatformSession } from "./platformApiClient";
import { shareInFlightGets } from "./shareInFlightGets";

export const AGENCY_ACCESS_TOKEN_KEY = "scuilone_agency_access_token";
export const AGENCY_REFRESH_TOKEN_KEY = "scuilone_agency_refresh_token";
export const AGENCY_DATA_KEY = "scuilone_agency_data";
export const AGENCY_MEMBER_KEY = "scuilone_agency_member";

type RetryableRequestConfig = InternalAxiosRequestConfig & { _retry?: boolean };

function setAuthHeader(config: InternalAxiosRequestConfig, token: string): void {
  if (config.headers && typeof config.headers.set === "function") {
    config.headers.set("Authorization", `Bearer ${token}`);
  } else if (config.headers) {
    config.headers["Authorization"] = `Bearer ${token}`;
  }
}

function readPaidAgencyCrmTokenFrom(storage: Storage): string | null {
  try {
    const rawTenant = storage.getItem("tenant");
    if (!rawTenant) return null;
    const tenant = JSON.parse(rawTenant);
    if (tenant?.business_type === "real_estate_agency") {
      return storage.getItem("access_token");
    }
  } catch {
    return null;
  }
  return null;
}

function getDedicatedAgencyTokenStorage(): Storage | null {
  if (sessionStorage.getItem(AGENCY_ACCESS_TOKEN_KEY)) {
    return sessionStorage;
  }
  // Tab-scoped Paid CRM session in sessionStorage must never be shadowed by stale localStorage agency tokens.
  if (readPaidAgencyCrmTokenFrom(sessionStorage)) {
    return null;
  }
  if (localStorage.getItem(AGENCY_ACCESS_TOKEN_KEY)) {
    return localStorage;
  }
  return null;
}

export function hasDedicatedAgencyToken(): boolean {
  return Boolean(getDedicatedAgencyTokenStorage());
}

export function getPaidAgencyCrmToken(): string | null {
  if (sessionStorage.getItem(AGENCY_ACCESS_TOKEN_KEY)) {
    return null;
  }
  const sessionPaidToken = readPaidAgencyCrmTokenFrom(sessionStorage);
  if (sessionPaidToken) {
    return sessionPaidToken;
  }
  if (localStorage.getItem(AGENCY_ACCESS_TOKEN_KEY)) {
    return null;
  }
  return readPaidAgencyCrmTokenFrom(localStorage);
}

export function hasPaidAgencyCrmSession(): boolean {
  return !hasDedicatedAgencyToken() && Boolean(getPaidAgencyCrmToken());
}

export function hasSessionScopedAgencyAuth(): boolean {
  return Boolean(
    sessionStorage.getItem(AGENCY_ACCESS_TOKEN_KEY) ||
      readPaidAgencyCrmTokenFrom(sessionStorage)
  );
}

export function getAgencyAccessToken(): string | null {
  const dedicatedStorage = getDedicatedAgencyTokenStorage();
  if (dedicatedStorage) {
    return dedicatedStorage.getItem(AGENCY_ACCESS_TOKEN_KEY);
  }
  return getPaidAgencyCrmToken();
}

export function getAgencyRefreshToken(): string | null {
  const dedicatedStorage = getDedicatedAgencyTokenStorage();
  if (dedicatedStorage) {
    return dedicatedStorage.getItem(AGENCY_REFRESH_TOKEN_KEY);
  }
  return (
    sessionStorage.getItem(AGENCY_REFRESH_TOKEN_KEY) ||
    localStorage.getItem(AGENCY_REFRESH_TOKEN_KEY)
  );
}

export function getAgencyData(): any | null {
  try {
    const dedicatedStorage = getDedicatedAgencyTokenStorage();
    const raw =
      dedicatedStorage?.getItem(AGENCY_DATA_KEY) ??
      sessionStorage.getItem(AGENCY_DATA_KEY) ??
      localStorage.getItem(AGENCY_DATA_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function getAgencyMember(): any | null {
  const dedicatedStorage = getDedicatedAgencyTokenStorage();
  if (!dedicatedStorage) {
    return null;
  }
  try {
    const raw = dedicatedStorage.getItem(AGENCY_MEMBER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function getCachedAgencyActorMe(): AgencyActorMeResponse | null {
  const dedicatedStorage = getDedicatedAgencyTokenStorage();
  if (dedicatedStorage) {
    let agency: any = null;
    let member: any = null;
    try {
      const rawAgency = dedicatedStorage.getItem(AGENCY_DATA_KEY);
      const rawMember = dedicatedStorage.getItem(AGENCY_MEMBER_KEY);
      agency = rawAgency ? JSON.parse(rawAgency) : null;
      member = rawMember ? JSON.parse(rawMember) : null;
    } catch {
      agency = null;
    }
    if (agency?.id) {
      return {
        agency_id: String(agency.id),
        agency_code: String(agency.agency_code || ""),
        display_name: agency.display_name ?? null,
        operating_mode: agency.operating_mode === "paid_tenant" ? "paid_tenant" : "free_external",
        tenant_id: agency.tenant_id ? String(agency.tenant_id) : null,
        email: String(member?.email || ""),
        role: String(member?.role || "agency_agent"),
        can_manage_independent_crm: agency.operating_mode === "paid_tenant",
      };
    }
    return null;
  }

  if (hasPaidAgencyCrmSession()) {
    try {
      const crmStorage = readPaidAgencyCrmTokenFrom(sessionStorage)
        ? sessionStorage
        : localStorage;
      const rawTenant = crmStorage.getItem("tenant");
      const rawUser = crmStorage.getItem("user");
      const tenant = rawTenant ? JSON.parse(rawTenant) : null;
      const user = rawUser ? JSON.parse(rawUser) : null;
      if (tenant?.agency_id) {
        return {
          agency_id: String(tenant.agency_id),
          agency_code: String(tenant.agency_code || ""),
          display_name: tenant.name ?? null,
          operating_mode: "paid_tenant",
          tenant_id: tenant.id ? String(tenant.id) : null,
          email: String(user?.email || ""),
          role: String(user?.role || "agency_owner"),
          can_manage_independent_crm: true,
        };
      }
    } catch {
      return null;
    }
  }
  return null;
}

export function updateCachedAgencyActorMe(me: AgencyActorMeResponse): void {
  try {
    const targetStorage = getDedicatedAgencyTokenStorage();
    if (!targetStorage) return;

    const rawExistingAgency = targetStorage.getItem(AGENCY_DATA_KEY);
    const existingAgency = rawExistingAgency ? JSON.parse(rawExistingAgency) : {};
    targetStorage.setItem(
      AGENCY_DATA_KEY,
      JSON.stringify({
        ...existingAgency,
        id: me.agency_id,
        agency_code: me.agency_code,
        display_name: me.display_name,
        operating_mode: me.operating_mode,
        tenant_id: me.tenant_id,
      })
    );

    const rawExistingMember = targetStorage.getItem(AGENCY_MEMBER_KEY);
    const existingMember = rawExistingMember ? JSON.parse(rawExistingMember) : {};
    targetStorage.setItem(
      AGENCY_MEMBER_KEY,
      JSON.stringify({
        ...existingMember,
        email: me.email,
        role: me.role,
      })
    );
  } catch {
    /* ignore storage quota/parse errors */
  }
}

export function isAgencyLoggedIn(): boolean {
  return Boolean(getAgencyAccessToken());
}

function dispatchAgencyAuthChanged(): void {
  if (
    typeof window !== "undefined" &&
    typeof CustomEvent === "function" &&
    typeof window.dispatchEvent === "function"
  ) {
    window.dispatchEvent(new CustomEvent("agency:auth-changed"));
  }
}

export function setAgencyAuthSession(
  authData: AgencyLoginResponse,
  rememberMe: boolean = false
): void {
  // Default to per-tab sessionStorage so Free Collaboration and Paid Collaboration
  // remain completely isolated across separate browser tabs.
  const scope: AuthStorageScope = rememberMe ? "local" : "session";
  clearDedicatedAgencyAuthStorage({ scope });
  clearCrmAuthStorage({ keepMfaTemp: false, scope });
  isPaidCrmRefreshing = false;
  paidCrmRefreshSubscribers = [];
  sessionVerifyPromise = null;

  const targetStorage = rememberMe ? localStorage : sessionStorage;

  targetStorage.setItem(AGENCY_ACCESS_TOKEN_KEY, authData.access_token);
  targetStorage.setItem(AGENCY_REFRESH_TOKEN_KEY, authData.refresh_token);
  targetStorage.setItem(AGENCY_DATA_KEY, JSON.stringify(authData.agency));
  targetStorage.setItem(AGENCY_MEMBER_KEY, JSON.stringify(authData.member));

  dispatchAgencyAuthChanged();
}

export function agencyLogout(options?: {
  includePaidCrm?: boolean;
  scope?: AuthStorageScope;
}): void {
  const dedicatedStorage = getDedicatedAgencyTokenStorage();
  const inferredScope: AuthStorageScope = options?.scope
    ? options.scope
    : dedicatedStorage === sessionStorage || Boolean(readPaidAgencyCrmTokenFrom(sessionStorage))
      ? "session"
      : dedicatedStorage === localStorage || Boolean(readPaidAgencyCrmTokenFrom(localStorage))
        ? "local"
        : "session";

  const wasPaidCrm = hasPaidAgencyCrmSession();
  clearDedicatedAgencyAuthStorage({ scope: inferredScope });
  isPaidCrmRefreshing = false;
  paidCrmRefreshSubscribers = [];
  sessionVerifyPromise = null;

  if (options?.includePaidCrm && wasPaidCrm) {
    clearCrmAuthStorage({ keepMfaTemp: false, scope: inferredScope });
    clearPlatformSession({ scope: inferredScope });
  }

  dispatchAgencyAuthChanged();
}

/**
 * Dedicated Axios client for Agency Portal requests.
 * Uses Agency JWT token in the Authorization header.
 */
export const agencyApiClient: AxiosInstance = axios.create({
  baseURL: "",
  headers: {
    "Content-Type": "application/json",
  },
});

// Identical GETs issued at the same moment share one network call (never cached afterwards).
shareInFlightGets(agencyApiClient);

agencyApiClient.interceptors.request.use(
  (config) => {
    const token = getAgencyAccessToken();
    if (token) {
      setAuthHeader(config, token);
    }
    return config;
  },
  (error) => Promise.reject(error)
);

let isPaidCrmRefreshing = false;
let paidCrmRefreshSubscribers: Array<(newToken: string | null) => void> = [];
let sessionVerifyPromise: Promise<boolean> | null = null;

function notifyPaidCrmSubscribers(newToken: string | null): void {
  paidCrmRefreshSubscribers.forEach((cb) => cb(newToken));
  paidCrmRefreshSubscribers = [];
}

/**
 * Verify whether a dedicated Free External Agency JWT is genuinely valid against /api/v1/agency-auth/me.
 * Returns false ONLY on a confirmed HTTP 401 from /api/v1/agency-auth/me; returns true on 200 or
 * transient non-401 failures (403/404/500/network) so temporary errors never wipe a valid session.
 */
async function confirmFreeAgencySessionValid(): Promise<boolean> {
  const dedicatedStorage = getDedicatedAgencyTokenStorage();
  const token = dedicatedStorage?.getItem(AGENCY_ACCESS_TOKEN_KEY) || null;
  if (!token) return false;

  if (sessionVerifyPromise) {
    return sessionVerifyPromise;
  }

  sessionVerifyPromise = axios
    .get<AgencyActorMeResponse>("/api/v1/agency-auth/me", {
      headers: { Authorization: `Bearer ${token}` },
    })
    .then(() => true)
    .catch((verifyErr: any) => {
      if (verifyErr?.response?.status === 401) {
        return false;
      }
      // Preserve session on 403/404/500/network errors
      return true;
    })
    .finally(() => {
      sessionVerifyPromise = null;
    });

  return sessionVerifyPromise;
}

agencyApiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config as RetryableRequestConfig | undefined;
    if (axios.isCancel(error) || error?.code === "ERR_CANCELED") {
      return Promise.reject(error);
    }

    // Only HTTP 401 indicates authentication failure; never clear session on 403, 404, 500, or network errors.
    if (error.response?.status !== 401 || !originalRequest) {
      return Promise.reject(error);
    }

    const requestUrl = originalRequest.url || "";
    const isAuthAttempt =
      requestUrl.includes("/api/v1/agency-auth/login") ||
      requestUrl.includes("/api/v1/agency-invitations/");

    if (isAuthAttempt) {
      return Promise.reject(error);
    }

    // Path 1: Paid Agency workspace authenticated via CRM access_token + /api/v1/auth/refresh
    if (hasPaidAgencyCrmSession()) {
      const paidInSession = Boolean(readPaidAgencyCrmTokenFrom(sessionStorage));
      const paidStorage = paidInSession ? sessionStorage : localStorage;
      const paidScope: AuthStorageScope = paidInSession ? "session" : "local";
      const crmRefreshToken = paidStorage.getItem("refresh_token");

      if (crmRefreshToken && !originalRequest._retry) {
        if (isPaidCrmRefreshing) {
          return new Promise((resolve, reject) => {
            paidCrmRefreshSubscribers.push((newToken) => {
              if (!newToken) {
                reject(error);
                return;
              }
              setAuthHeader(originalRequest, newToken);
              resolve(agencyApiClient(originalRequest));
            });
          });
        }

        originalRequest._retry = true;
        isPaidCrmRefreshing = true;

        try {
          const refreshResponse = await axios.post(
            `${import.meta.env.VITE_API_BASE_URL ?? ""}/api/v1/auth/refresh`,
            { refresh_token: crmRefreshToken }
          );
          const newAccessToken = refreshResponse.data?.access_token;
          if (newAccessToken) {
            paidStorage.setItem("access_token", newAccessToken);
            if (refreshResponse.data?.refresh_token) {
              paidStorage.setItem("refresh_token", refreshResponse.data.refresh_token);
            }
            isPaidCrmRefreshing = false;
            notifyPaidCrmSubscribers(newAccessToken);
            setAuthHeader(originalRequest, newAccessToken);
            return agencyApiClient(originalRequest);
          }

          isPaidCrmRefreshing = false;
          notifyPaidCrmSubscribers(null);
        } catch (refreshErr: any) {
          isPaidCrmRefreshing = false;
          notifyPaidCrmSubscribers(null);
          const refreshStatus = refreshErr?.response?.status;
          if (refreshStatus === 401 || refreshStatus === 403) {
            agencyLogout({ includePaidCrm: true, scope: paidScope });
          }
          return Promise.reject(refreshErr);
        }
      }

      if (requestUrl.includes("/api/v1/agency-auth/me")) {
        agencyLogout({ includePaidCrm: true, scope: paidScope });
      }
      return Promise.reject(error);
    }

    // Path 2: Free External Agency session (no refresh route exposed on backend; verify before wiping)
    const dedicatedScope: AuthStorageScope =
      getDedicatedAgencyTokenStorage() === sessionStorage ? "session" : "local";

    if (requestUrl.includes("/api/v1/agency-auth/me")) {
      agencyLogout({ includePaidCrm: false, scope: dedicatedScope });
      return Promise.reject(error);
    }

    const stillValid = await confirmFreeAgencySessionValid();
    if (!stillValid) {
      agencyLogout({ includePaidCrm: false, scope: dedicatedScope });
    }

    return Promise.reject(error);
  }
);

export async function agencyLogin(email: string, password: string): Promise<AgencyLoginResponse> {
  const response = await axios.post<AgencyLoginResponse>("/api/v1/agency-auth/login", {
    email,
    password,
  });
  setAgencyAuthSession(response.data);
  return response.data;
}

export async function getAgencyMe(signal?: AbortSignal): Promise<AgencyActorMeResponse> {
  const response = await agencyApiClient.get<AgencyActorMeResponse>("/api/v1/agency-auth/me", {
    signal,
  });
  return response.data;
}
