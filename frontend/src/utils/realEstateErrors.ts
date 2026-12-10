import { getApiErrorMessage } from "./apiError";

export interface RealEstateErrorInfo {
  message: string;
  status: number | null;
  /** True for HTTP 401/403: show an access-denied message, never an empty list. */
  accessDenied: boolean;
}

/**
 * Turns an axios error into text for the real-estate panels. 401/403 become an explicit access-denied message
 * (keeping the backend detail when it gave one) so a permission problem is never shown as "no data".
 */
export function describeRealEstateError(err: unknown, fallback: string): RealEstateErrorInfo {
  const e = err as { response?: { status?: number; data?: { detail?: unknown } } };
  const status = typeof e?.response?.status === "number" ? e.response.status : null;
  const base = getApiErrorMessage(err, fallback);
  if (status === 401 || status === 403) {
    const detail = e?.response?.data?.detail;
    const backend = typeof detail === "string" && detail.trim() ? ` (${detail.trim()})` : "";
    const lead =
      status === 401
        ? "Your session is not authorised for this request. Please sign in again."
        : "Access denied: you do not have permission for this action, or the module is not enabled for your account.";
    return { message: `${lead}${backend}`, status, accessDenied: true };
  }
  return { message: base, status, accessDenied: false };
}
