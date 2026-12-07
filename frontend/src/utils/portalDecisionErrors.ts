/**
 * Readable messages for failed customer decisions (change requests, AMC acceptance). The backend answers:
 *   404 - the record is not found for this customer (it never existed, belongs to someone else, or was removed)
 *   409 - the record is not in a state that accepts the action (already decided, expired, or withdrawn)
 *   403 - the customer session may not perform the action
 *   401 - the session has ended
 *   429 - rate limited
 * The server's own `detail` text is preferred when present because it is the most specific.
 */
export type DecisionKind = "change-request" | "amc";

export interface DecisionFailure {
  message: string;
  /** True when the item should stop being offered (it cannot be decided any more). */
  settled: boolean;
}

const SUBJECT: Record<DecisionKind, { noun: string; settled: string; missing: string }> = {
  "change-request": {
    noun: "change request",
    settled: "This change request has already been decided or is no longer awaiting your approval.",
    missing: "This change request could not be found for your account. It may have been withdrawn.",
  },
  amc: {
    noun: "maintenance contract",
    settled: "This maintenance contract is not waiting for your acceptance. It may already be accepted, expired or withdrawn.",
    missing: "No maintenance contract with this reference was found for your account. Check the reference and try again.",
  },
};

export function describeDecisionFailure(error: unknown, kind: DecisionKind): DecisionFailure {
  const response = (error as { response?: { status?: number; data?: { detail?: unknown } } } | null)?.response;
  const copy = SUBJECT[kind];
  if (!response) return { message: "Unable to reach the server. Check your connection and try again.", settled: false };

  const detail = typeof response.data?.detail === "string" && response.data.detail.trim() ? response.data.detail.trim() : null;
  switch (response.status) {
    case 401:
      return { message: "Your session has ended. Please sign in again.", settled: false };
    case 403:
      return { message: detail ?? `You do not have permission to decide on this ${copy.noun}.`, settled: false };
    case 404:
      return { message: copy.missing, settled: kind === "change-request" };
    case 409:
      return { message: detail ?? copy.settled, settled: true };
    case 422:
      return { message: detail ?? "Some of the information is not valid. Please check it and try again.", settled: false };
    case 429:
      return { message: "Too many attempts. Please wait a minute and try again.", settled: false };
    default:
      return { message: detail ?? `The ${copy.noun} could not be updated. Please try again.`, settled: false };
  }
}
