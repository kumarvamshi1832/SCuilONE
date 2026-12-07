import { useCallback, useEffect, useState } from "react";
import { getAgencyMe, hasDedicatedAgencyToken } from "../services/agencyAuthService";
import type { VerifiedAuthSession } from "../services/authSession";
import { isAgencyPortalSession } from "../utils/authRouting";
import { isVerifiedPaidAgencyActor } from "../utils/agencyCrmWorkspace";

export type AgencyCrmAccess = "not_agency" | "checking" | "allowed" | "denied" | "error";

/**
 * Asks the server whether an Agency Portal session belongs to a paid agency
 * workspace. Access stays closed until the server has said yes.
 */
export function useAgencyCrmAccess(session: VerifiedAuthSession | null): {
  access: AgencyCrmAccess;
  retry: () => void;
} {
  const agencySession =
    session && session.kind === "crm" && isAgencyPortalSession(session) ? session : null;
  const tenantId = agencySession ? agencySession.tenant?.id || agencySession.tenantId : null;
  // One answer per signed-in account: a routine session re-check does not ask again.
  const accountKey = agencySession
    ? `${tenantId ?? ""}|${String(agencySession.user?.id ?? agencySession.user?.email ?? "")}`
    : null;

  const [answer, setAnswer] = useState<{ key: string; access: AgencyCrmAccess } | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (accountKey === null) {
      setAnswer(null);
      return;
    }
    if (hasDedicatedAgencyToken() || !tenantId) {
      setAnswer({ key: accountKey, access: "denied" });
      return;
    }

    const controller = new AbortController();
    getAgencyMe(controller.signal)
      .then((actor) => {
        if (controller.signal.aborted) return;
        const paid = isVerifiedPaidAgencyActor(actor, tenantId, hasDedicatedAgencyToken());
        setAnswer({ key: accountKey, access: paid ? "allowed" : "denied" });
      })
      .catch((error: { response?: { status?: number } }) => {
        if (controller.signal.aborted) return;
        const status = error?.response?.status;
        const refused = status === 401 || status === 403 || status === 404;
        setAnswer({ key: accountKey, access: refused ? "denied" : "error" });
      });

    return () => controller.abort();
  }, [accountKey, tenantId, attempt]);

  const retry = useCallback(() => {
    setAnswer(null);
    setAttempt((value) => value + 1);
  }, []);

  if (accountKey === null) return { access: "not_agency", retry };
  return { access: answer?.key === accountKey ? answer.access : "checking", retry };
}
