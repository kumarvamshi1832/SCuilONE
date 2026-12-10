import axios from "axios";
import { shareInFlightGets } from "./shareInFlightGets";
import { clearCrmAuthStorage } from "../utils/authRouting";
import {
  clearPlatformSession,
  getPlatformRefreshToken,
} from "./platformApiClient";
import type {
  CheckEmailRequest,
  CheckEmailResponse,
  RegisterRequest,
  VerifyOTPRequest,
  ResendOTPRequest,
  LoginRequest,
  VerifyMFARequest,
  MFAEnrollmentStartRequest,
  MFAEnrollmentStartResponse,
  MFAEnrollmentVerifyRequest,
  MFAEnrollmentVerifyResponse,
  ForgotPasswordRequest,
  VerifyResetOTPRequest,
  VerifyResetOTPResponse,
  ResetPasswordRequest,
  TokenResponse,
  MessageResponse,
  AcceptInvitationRequest,
  AcceptInvitationResponse,
  ChangeTemporaryPasswordRequest,
  ChangeTemporaryPasswordResponse,
} from "../types/auth";

/* ─── Axios Client ─── */

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? "",
  headers: {
    Accept: "application/json",
  },
});

// Identical GETs issued at the same moment share one network call (never cached afterwards).
shareInFlightGets(apiClient);

// Attach Authorization header from sessionStorage or localStorage to all authenticated API requests
apiClient.interceptors.request.use(
  (config) => {
    const requestUrl = config.url || "";
    const isAuthEndpoint =
      requestUrl.includes("/api/v1/auth/login") ||
      requestUrl.includes("/api/v1/auth/register") ||
      requestUrl.includes("/api/v1/auth/check-email") ||
      requestUrl.includes("/api/v1/auth/verify-otp") ||
      requestUrl.includes("/api/v1/auth/resend-otp") ||
      requestUrl.includes("/api/v1/auth/verify-mfa") ||
      requestUrl.includes("/api/v1/auth/mfa") ||
      requestUrl.includes("/api/v1/auth/forgot-password") ||
      requestUrl.includes("/api/v1/auth/verify-reset-otp") ||
      requestUrl.includes("/api/v1/auth/reset-password") ||
      requestUrl.includes("/api/v1/auth/accept-invitation");

    if (!config.headers) {
      config.headers = new axios.AxiosHeaders();
    }

    if (!isAuthEndpoint) {
      const primaryStorage = sessionStorage.getItem("access_token")
        ? sessionStorage
        : localStorage;
      const token = primaryStorage.getItem("access_token");
      if (token) {
        if (typeof config.headers.set === "function") {
          config.headers.set("Authorization", `Bearer ${token}`);
        } else {
          config.headers["Authorization"] = `Bearer ${token}`;
        }
      }

      // Ensure X-Tenant-ID header is attached from the same storage scope as the active token
      let tenantId: string | null = primaryStorage.getItem("tenant_id");
      if (!tenantId) {
        try {
          const userStr = primaryStorage.getItem("user");
          if (userStr) {
            const userObj = JSON.parse(userStr);
            tenantId = userObj.tenant_id || userObj.tenant?.id || null;
          }
        } catch { }
      }
      if (!tenantId) {
        try {
          const tenantStr = primaryStorage.getItem("tenant");
          if (tenantStr) {
            const tObj = JSON.parse(tenantStr);
            tenantId = tObj.id || null;
          }
        } catch { }
      }

      if (tenantId) {
        if (typeof config.headers.set === "function") {
          config.headers.set("X-Tenant-ID", tenantId);
        } else {
          config.headers["X-Tenant-ID"] = tenantId;
        }
      }
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Token refresh queue handling to avoid concurrent refresh calls
let isRefreshing = false;
let refreshSubscribers: ((newToken: string) => void)[] = [];

function onTokenRefreshed(newToken: string) {
  refreshSubscribers.forEach((cb) => cb(newToken));
  refreshSubscribers = [];
}

function addRefreshSubscriber(cb: (newToken: string) => void) {
  refreshSubscribers.push(cb);
}

// Graceful session handling on 401 Unauthorized with automatic refresh token support
apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;
    if (!originalRequest) {
      return Promise.reject(error);
    }

    if (error.response && error.response.status === 401) {
      const requestUrl = originalRequest.url || "";
      const isAuthEndpoint =
        requestUrl.includes("/api/v1/auth/login") ||
        requestUrl.includes("/api/v1/auth/register") ||
        requestUrl.includes("/api/v1/auth/check-email") ||
        requestUrl.includes("/api/v1/auth/verify-otp") ||
        requestUrl.includes("/api/v1/auth/resend-otp") ||
        requestUrl.includes("/api/v1/auth/verify-mfa") ||
        requestUrl.includes("/api/v1/auth/mfa") ||
        requestUrl.includes("/api/v1/auth/forgot-password") ||
        requestUrl.includes("/api/v1/auth/verify-reset-otp") ||
        requestUrl.includes("/api/v1/auth/reset-password") ||
        requestUrl.includes("/api/v1/auth/refresh");

      const publicPaths = [
        "/login",
        "/register",
        "/mfa",
        "/mfa-setup",
        "/forgot-password",
        "/verify-reset-otp",
        "/reset-password",
        "/accept-invitation",
        "/set-password",
        "/complete-profile",
      ];
      const isPublicPage = publicPaths.some(
        (path) =>
          window.location.pathname === path ||
          window.location.pathname.startsWith(`${path}/`)
      );

      // Never auto-logout if user is already on a public auth page or endpoint
      if (isAuthEndpoint || isPublicPage) {
        return Promise.reject(error);
      }

      const sessionRefresh = sessionStorage.getItem("refresh_token");
      const refreshInSessionStorage = Boolean(
        sessionRefresh || sessionStorage.getItem("access_token")
      );
      const refreshToken = refreshInSessionStorage
        ? sessionRefresh
        : localStorage.getItem("refresh_token");

      // Attempt token refresh if a refresh token is present and not already retried
      if (refreshToken && !originalRequest._retry) {
        if (isRefreshing) {
          return new Promise((resolve) => {
            addRefreshSubscriber((newToken: string) => {
              if (originalRequest.headers && typeof originalRequest.headers.set === "function") {
                originalRequest.headers.set("Authorization", `Bearer ${newToken}`);
              } else if (originalRequest.headers) {
                originalRequest.headers["Authorization"] = `Bearer ${newToken}`;
              }
              resolve(apiClient(originalRequest));
            });
          });
        }

        originalRequest._retry = true;
        isRefreshing = true;

        try {
          const refreshResponse = await axios.post(
            `${import.meta.env.VITE_API_BASE_URL ?? ""}/api/v1/auth/refresh`,
            { refresh_token: refreshToken }
          );

          const newAccessToken = refreshResponse.data?.access_token;
          if (newAccessToken) {
            const refreshStorage = refreshInSessionStorage ? sessionStorage : localStorage;
            refreshStorage.setItem("access_token", newAccessToken);
            if (refreshResponse.data?.refresh_token) {
              refreshStorage.setItem("refresh_token", refreshResponse.data.refresh_token);
            }

            isRefreshing = false;
            onTokenRefreshed(newAccessToken);

            if (originalRequest.headers && typeof originalRequest.headers.set === "function") {
              originalRequest.headers.set("Authorization", `Bearer ${newAccessToken}`);
            } else if (originalRequest.headers) {
              originalRequest.headers["Authorization"] = `Bearer ${newAccessToken}`;
            }
            return apiClient(originalRequest);
          }

          // Refresh answered without a usable access token: release the refresh lock so
          // later 401s are not queued forever, and surface the original error.
          isRefreshing = false;
          refreshSubscribers = [];
        } catch {
          isRefreshing = false;
          refreshSubscribers = [];
          // Refresh failed, clear ONLY this tab's CRM session keys and redirect once
          const clearScope = refreshInSessionStorage ? "session" : "all";
          clearCrmAuthStorage({ scope: clearScope });
          clearPlatformSession({ scope: clearScope });
          window.location.href = "/login";
          return Promise.reject(error);
        }
      }

      // If no refresh token exists, only redirect if it is a core identity endpoint
      const isCoreIdentityEndpoint =
        requestUrl.includes("/api/v1/users/me") ||
        requestUrl.includes("/api/v1/auth/me");

      if (isCoreIdentityEndpoint) {
        const hasSessionCrmToken = Boolean(sessionStorage.getItem("access_token"));
        const hasSession =
          hasSessionCrmToken || Boolean(localStorage.getItem("access_token"));
        if (hasSession) {
          const clearScope = hasSessionCrmToken ? "session" : "all";
          clearCrmAuthStorage({ scope: clearScope });
          clearPlatformSession({ scope: clearScope });
          window.location.href = "/login";
        }
      }
    }
    return Promise.reject(error);
  }
);

/* ─── Endpoints ─── */

const AUTH_ENDPOINTS = {
  CHECK_EMAIL: "/api/v1/auth/check-email",
  REGISTER: "/api/v1/auth/register",
  VERIFY_OTP: "/api/v1/auth/verify-otp",
  RESEND_OTP: "/api/v1/auth/resend-otp",
  LOGIN: "/api/v1/auth/login",
  VERIFY_MFA: "/api/v1/auth/mfa/verify",
  MFA_ENROLL_START: "/api/v1/auth/mfa/enroll/start",
  MFA_ENROLL_VERIFY: "/api/v1/auth/mfa/enroll/verify",
  FORGOT_PASSWORD: "/api/v1/auth/forgot-password",
  VERIFY_RESET_OTP: "/api/v1/auth/verify-reset-otp",
  RESET_PASSWORD: "/api/v1/auth/reset-password",
  ME: "/api/v1/auth/me",
} as const;

/* ─── Error Handler ─── */

function handleApiError(error: unknown): never {
  if (axios.isAxiosError(error)) {
    if (error.response) {
      const data = error.response.data as Record<string, unknown> | undefined;
      const status = error.response.status;

      let message = "Something went wrong. Please try again.";

      if (data) {
        if (typeof data.message === "string" && data.message.trim()) {
          message = data.message;
        } else if (typeof data.detail === "string" && data.detail.trim()) {
          message = data.detail;
        } else if (Array.isArray(data.detail) && data.detail.length > 0) {
          const formatted = data.detail
            .map((item) => {
              if (typeof item === "string") return item;
              if (item && typeof item === "object") {
                const errItem = item as { loc?: unknown[]; msg?: string };
                const msg = errItem.msg || "";
                const field = Array.isArray(errItem.loc)
                  ? String(errItem.loc[errItem.loc.length - 1] || "")
                  : "";
                if (field && field !== "body" && msg) {
                  return `${field.replace(/_/g, " ")}: ${msg}`;
                }
                return msg;
              }
              return "";
            })
            .filter(Boolean);
          if (formatted.length > 0) {
            message = formatted.join(" • ");
          }
        }
      }

      if (status === 401) {
        message = message || "Invalid email or password. Please check your credentials and try again.";
      } else if (status === 403) {
        message = message || "Access denied. Contact your administrator.";
      } else if (status === 404) {
        message = message || "Resource not found.";
      } else if (status >= 500) {
        message =
          typeof data?.detail === "string" && data.detail.trim().length > 0 && !data.detail.includes("Traceback")
            ? data.detail
            : "Server error (500). Please try again later or contact your administrator.";
      }

      throw { message, status, detail: data };
    }

    if (error.request) {
      throw {
        message:
          "Unable to reach the server. Please check your internet connection.",
        status: 0,
      };
    }
  }

  throw {
    message:
      error instanceof Error
        ? error.message
        : "An unexpected error occurred. Please try again.",
    status: -1,
  };
}

/* ─── Service Functions ─── */

export async function checkEmail(
  data: CheckEmailRequest
): Promise<CheckEmailResponse> {
  try {
    const response = await apiClient.post<CheckEmailResponse>(
      AUTH_ENDPOINTS.CHECK_EMAIL,
      data
    );
    return response.data;
  } catch (error) {
    handleApiError(error);
  }
}

export async function registerUser(
  data: RegisterRequest
): Promise<MessageResponse> {
  try {
    const response = await apiClient.post<MessageResponse>(
      AUTH_ENDPOINTS.REGISTER,
      data
    );
    return response.data;
  } catch (error) {
    handleApiError(error);
  }
}

export async function verifyOTP(
  data: VerifyOTPRequest
): Promise<MessageResponse> {
  try {
    const response = await apiClient.post<MessageResponse>(
      AUTH_ENDPOINTS.VERIFY_OTP,
      data
    );
    return response.data;
  } catch (error) {
    handleApiError(error);
  }
}

export async function resendOTP(
  data: ResendOTPRequest
): Promise<MessageResponse> {
  try {
    const response = await apiClient.post<MessageResponse>(
      AUTH_ENDPOINTS.RESEND_OTP,
      data
    );
    return response.data;
  } catch (error) {
    handleApiError(error);
  }
}

export async function loginUser(
  data: LoginRequest
): Promise<TokenResponse> {
  try {
    const response = await apiClient.post<TokenResponse>(
      AUTH_ENDPOINTS.LOGIN,
      data
    );
    return response.data;
  } catch (error) {
    handleApiError(error);
  }
}

export async function verifyMFA(
  data: VerifyMFARequest
): Promise<TokenResponse> {
  try {
    const payload: { mfa_token: string; code: string; email?: string } = {
      mfa_token: data.mfa_token || data.temp_token || "",
      code: data.code || data.otp_code || "",
    };
    if (data.email) {
      payload.email = data.email;
    }
    const response = await apiClient.post<TokenResponse>(
      AUTH_ENDPOINTS.VERIFY_MFA,
      payload
    );
    return response.data;
  } catch (error) {
    handleApiError(error);
  }
}

export async function startMFAEnrollment(
  data: MFAEnrollmentStartRequest
): Promise<MFAEnrollmentStartResponse> {
  try {
    const response = await apiClient.post<MFAEnrollmentStartResponse>(
      AUTH_ENDPOINTS.MFA_ENROLL_START,
      data
    );
    return response.data;
  } catch (error) {
    handleApiError(error);
  }
}

export async function verifyMFAEnrollment(
  data: MFAEnrollmentVerifyRequest
): Promise<MFAEnrollmentVerifyResponse> {
  try {
    const response = await apiClient.post<MFAEnrollmentVerifyResponse>(
      AUTH_ENDPOINTS.MFA_ENROLL_VERIFY,
      data
    );
    return response.data;
  } catch (error) {
    handleApiError(error);
  }
}

export async function forgotPassword(
  data: ForgotPasswordRequest
): Promise<MessageResponse> {
  try {
    const response = await apiClient.post<MessageResponse>(
      AUTH_ENDPOINTS.FORGOT_PASSWORD,
      data
    );
    return response.data;
  } catch (error) {
    handleApiError(error);
  }
}

export async function verifyResetOTP(
  data: VerifyResetOTPRequest
): Promise<VerifyResetOTPResponse> {
  try {
    const response = await apiClient.post<VerifyResetOTPResponse>(
      AUTH_ENDPOINTS.VERIFY_RESET_OTP,
      data
    );
    return response.data;
  } catch (error) {
    handleApiError(error);
  }
}

export async function resetPassword(
  data: ResetPasswordRequest
): Promise<MessageResponse> {
  try {
    const response = await apiClient.post<MessageResponse>(
      AUTH_ENDPOINTS.RESET_PASSWORD,
      data
    );
    return response.data;
  } catch (error) {
    handleApiError(error);
  }
}

export interface CompleteProfileRequest {
  full_name: string;
  phone: string;
  job_title: string;
}

export interface CompleteProfileResponse {
  message: string;
  profile_completed: boolean;
  status: string;
  login_required: boolean;
}

/**
 * POST /api/v1/auth/accept-invitation (public; the one-time invitation token is the credential).
 * The backend sets the password and answers with an MFA challenge (enrollment for new users).
 */
export async function acceptInvitation(
  data: AcceptInvitationRequest
): Promise<AcceptInvitationResponse> {
  try {
    const response = await apiClient.post<AcceptInvitationResponse>(
      "/api/v1/auth/accept-invitation",
      data
    );
    return response.data;
  } catch (error) {
    handleApiError(error);
  }
}

/**
 * POST /api/v1/auth/change-temporary-password. Uses the signed-in CRM user's token and
 * is only accepted while the account is flagged must_change_password.
 */
export async function changeTemporaryPassword(
  data: ChangeTemporaryPasswordRequest
): Promise<ChangeTemporaryPasswordResponse> {
  try {
    const response = await apiClient.post<ChangeTemporaryPasswordResponse>(
      "/api/v1/auth/change-temporary-password",
      data
    );
    return response.data;
  } catch (error) {
    handleApiError(error);
  }
}

export async function completeUserProfile(data: CompleteProfileRequest, token: string): Promise<CompleteProfileResponse> {
  try {
    const response = await apiClient.post<CompleteProfileResponse>(
      "/api/v1/auth/complete-profile",
      data,
      {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }
    );
    return response.data;
  } catch (error) {
    handleApiError(error);
  }
}

export interface AuthMeResponse {
  message?: string;
  user?: {
    user_id?: string;
    id?: string;
    tenant_id?: string;
    role?: string | null;
    email?: string;
    status?: string;
    must_change_password?: boolean;
    profile_completed?: boolean;
    token_purpose?: string;
  };
}

export interface TenantBillingProfileResponse {
  tenant_id: string;
  company_name: string;
  industry?: string | null;
  billing_email?: string | null;
}

export interface RealEstateBusinessProfileResponse {
  tenant_id: string;
  tenant_name: string;
  industry?: string | null;
  business_type?: string | null;
  dashboard_type?: string | null;
  agency_id?: string | null;
  agency_code?: string | null;
}

export interface AgencyActorContextResponse {
  agency_id: string;
  agency_code: string;
  display_name?: string | null;
  operating_mode: "free_external" | "paid_tenant" | string;
  tenant_id?: string | null;
  email: string;
  role: string;
  can_manage_independent_crm: boolean;
}

export async function fetchCurrentAuthUser(
  token?: string
): Promise<AuthMeResponse> {
  if (token) {
    const baseUrl = String(import.meta.env.VITE_API_BASE_URL ?? "")
      .trim()
      .replace(/\/+$/, "");
    const response = await axios.get<AuthMeResponse>(
      `${baseUrl}/api/v1/auth/me`,
      {
        headers: {
          Accept: "application/json",
          Authorization: `Bearer ${token}`,
        },
      }
    );
    return response.data;
  }

  const response = await apiClient.get<AuthMeResponse>(AUTH_ENDPOINTS.ME);
  return response.data;
}

export async function fetchTenantBillingProfile(
  token?: string,
  tenantId?: string | null
): Promise<TenantBillingProfileResponse> {
  if (token) {
    const baseUrl = String(import.meta.env.VITE_API_BASE_URL ?? "")
      .trim()
      .replace(/\/+$/, "");
    const headers: Record<string, string> = {
      Accept: "application/json",
      Authorization: `Bearer ${token}`,
    };
    if (tenantId) {
      headers["X-Tenant-ID"] = tenantId;
    }
    const response = await axios.get<TenantBillingProfileResponse>(
      `${baseUrl}/api/v1/subscription/billing-profile`,
      { headers }
    );
    return response.data;
  }

  const response = await apiClient.get<TenantBillingProfileResponse>(
    "/api/v1/subscription/billing-profile"
  );
  return response.data;
}

export async function fetchRealEstateBusinessProfile(
  token?: string,
  tenantId?: string | null
): Promise<RealEstateBusinessProfileResponse> {
  if (token) {
    const baseUrl = String(import.meta.env.VITE_API_BASE_URL ?? "")
      .trim()
      .replace(/\/+$/, "");
    const headers: Record<string, string> = {
      Accept: "application/json",
      Authorization: `Bearer ${token}`,
    };
    if (tenantId) {
      headers["X-Tenant-ID"] = tenantId;
    }
    const response = await axios.get<RealEstateBusinessProfileResponse>(
      `${baseUrl}/api/v1/real-estate/business-profile`,
      { headers }
    );
    return response.data;
  }

  const response = await apiClient.get<RealEstateBusinessProfileResponse>(
    "/api/v1/real-estate/business-profile"
  );
  return response.data;
}

export async function fetchAgencyActorContext(
  token?: string
): Promise<AgencyActorContextResponse> {
  if (token) {
    const baseUrl = String(import.meta.env.VITE_API_BASE_URL ?? "")
      .trim()
      .replace(/\/+$/, "");
    const response = await axios.get<AgencyActorContextResponse>(
      `${baseUrl}/api/v1/agency-auth/me`,
      {
        headers: {
          Accept: "application/json",
          Authorization: `Bearer ${token}`,
        },
      }
    );
    return response.data;
  }

  const response = await apiClient.get<AgencyActorContextResponse>(
    "/api/v1/agency-auth/me"
  );
  return response.data;
}

export async function logoutUserSession(): Promise<void> {
  const hasSessionCrm = Boolean(
    sessionStorage.getItem("access_token") || sessionStorage.getItem("refresh_token")
  );
  const crmRefreshToken = hasSessionCrm
    ? sessionStorage.getItem("refresh_token")
    : localStorage.getItem("refresh_token");
  const platformInSession = Boolean(
    sessionStorage.getItem("platform_access_token") ||
      sessionStorage.getItem("platform_refresh_token")
  );
  const platformRefreshToken = getPlatformRefreshToken();
  const uniqueTokens = Array.from(
    new Set(
      [crmRefreshToken, platformRefreshToken].filter(
        (t): t is string => Boolean(t && t.trim())
      )
    )
  );

  try {
    if (uniqueTokens.length > 0) {
      const baseUrl = String(import.meta.env.VITE_API_BASE_URL ?? "")
        .trim()
        .replace(/\/+$/, "");
      await Promise.allSettled(
        uniqueTokens.map((refreshToken) =>
          axios.post(
            `${baseUrl}/api/v1/auth/logout`,
            { refresh_token: refreshToken },
            {
              headers: {
                Accept: "application/json",
                "Content-Type": "application/json",
              },
            }
          )
        )
      );
    }
  } finally {
    clearCrmAuthStorage({ scope: hasSessionCrm ? "session" : "all" });
    clearPlatformSession({ scope: platformInSession ? "session" : "all" });
    if (
      typeof window !== "undefined" &&
      typeof CustomEvent === "function" &&
      typeof window.dispatchEvent === "function"
    ) {
      window.dispatchEvent(new CustomEvent("agency:auth-changed"));
    }
  }
}

export { apiClient };