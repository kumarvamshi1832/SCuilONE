/**
 * Friendly handling of the backend's SlowAPI rate limiting (HTTP 429).
 *
 * SlowAPI answers `{"error": "Rate limit exceeded: 5 per 1 minute"}` (a body key none of the other error helpers read)
 * and, because the limiter runs with headers enabled, adds a `Retry-After` header in seconds. Rate limits currently
 * apply to the agency login, owner-portal login, invitation onboarding and invitation preview endpoints.
 */

interface RateLimitLikeError {
  response?: {
    status?: number;
    data?: unknown;
    headers?: Record<string, unknown> | { get?: (name: string) => unknown };
  };
}

function readRetryAfterSeconds(error: RateLimitLikeError): number | null {
  const headers = error.response?.headers;
  if (!headers) return null;
  let raw: unknown;
  if (typeof (headers as { get?: unknown }).get === "function") {
    raw = (headers as { get: (name: string) => unknown }).get("retry-after");
  } else {
    const record = headers as Record<string, unknown>;
    raw = record["retry-after"] ?? record["Retry-After"];
  }
  const seconds = Number(raw);
  return Number.isFinite(seconds) && seconds > 0 ? Math.ceil(seconds) : null;
}

export function isRateLimitError(error: unknown): boolean {
  return Boolean(error && typeof error === "object" && (error as RateLimitLikeError).response?.status === 429);
}

/** Human-readable explanation for a 429, or null when the error is not a rate-limit response. */
export function rateLimitMessage(error: unknown): string | null {
  if (!isRateLimitError(error)) return null;
  const seconds = readRetryAfterSeconds(error as RateLimitLikeError);
  if (seconds === null) return "Too many attempts. Please wait a minute and try again.";
  if (seconds < 60) return `Too many attempts. Please wait ${seconds} second${seconds === 1 ? "" : "s"} and try again.`;
  const minutes = Math.ceil(seconds / 60);
  return `Too many attempts. Please wait ${minutes} minute${minutes === 1 ? "" : "s"} and try again.`;
}
