import { useCallback, useEffect, useState } from "react";
import { agencyApiClient } from "../services/agencyAuthService";
import {
  SIDEBAR_SOURCES,
  SIDEBAR_SOURCE_KEYS,
  isAgencyDataChange,
  readSidebarCounts,
  type AgencySidebarCounts,
  type SidebarSource,
} from "../utils/agencySidebarCounts";
import { AGENCY_ACTIVITY_EVENT, AGENCY_FALLBACK_POLL_MS, useLiveRefresh } from "./useLiveRefresh";

/** Fired when this tab saves something through the agency API. */
const AGENCY_DATA_SAVED_EVENT = "agency:data-saved";

const NO_COUNTS: AgencySidebarCounts = {};

/**
 * Counts for the agency sidebar badges.
 *
 * Reads them from the agency's own endpoints on entry, after a save, when the
 * layout sees a new notification, and on the slow fallback timer. It also picks
 * them up from the same responses when a page loads them, so a badge and its
 * page agree.
 */
export function useAgencySidebarCounts(agencyId: string | null): AgencySidebarCounts {
  // Tagged with their agency so one account's numbers are never shown to another.
  const [state, setState] = useState<{ agencyId: string | null; counts: AgencySidebarCounts }>({
    agencyId: null,
    counts: NO_COUNTS,
  });

  const merge = useCallback(
    (patch: AgencySidebarCounts) => {
      setState((prev) => {
        const base = prev.agencyId === agencyId ? prev.counts : NO_COUNTS;
        const keys = Object.keys(patch) as Array<keyof AgencySidebarCounts>;
        if (prev.agencyId === agencyId && keys.every((key) => base[key] === patch[key])) return prev;
        return { agencyId, counts: { ...base, ...patch } };
      });
    },
    [agencyId]
  );

  // Declared before the first load so that load's responses are seen.
  useEffect(() => {
    if (!agencyId) return;
    const interceptor = agencyApiClient.interceptors.response.use((response) => {
      const { method, url = "", params } = response.config;
      if (String(method).toLowerCase() === "get") {
        const counts = readSidebarCounts(url, params, response.data);
        if (counts) merge(counts);
      } else if (isAgencyDataChange(method, url)) {
        window.dispatchEvent(new CustomEvent(AGENCY_DATA_SAVED_EVENT));
      }
      return response;
    });
    return () => agencyApiClient.interceptors.response.eject(interceptor);
  }, [agencyId, merge]);

  const refresh = useCallback(async () => {
    if (!agencyId) return;
    const sources = Object.keys(SIDEBAR_SOURCES) as SidebarSource[];
    const results = await Promise.allSettled(
      sources.map((source) =>
        agencyApiClient.get(SIDEBAR_SOURCES[source], {
          params: source === "properties" ? { status: "Available" } : undefined,
        })
      )
    );
    let failed = false;
    results.forEach((result, index) => {
      const source = sources[index];
      if (result.status === "fulfilled" || !source) return;
      failed = true;
      // A temporary error keeps the last known number; a refusal removes it.
      const status = (result.reason as { response?: { status?: number } })?.response?.status;
      if (status === 401 || status === 403) {
        merge(Object.fromEntries(SIDEBAR_SOURCE_KEYS[source].map((key) => [key, undefined])));
      }
    });
    if (failed) throw new Error("Some sidebar counts could not be loaded");
  }, [agencyId, merge]);

  const { refreshNow } = useLiveRefresh(refresh, {
    intervalMs: AGENCY_FALLBACK_POLL_MS,
    minGapMs: 30000,
    events: [AGENCY_ACTIVITY_EVENT, AGENCY_DATA_SAVED_EVENT],
    enabled: Boolean(agencyId),
  });

  useEffect(() => {
    if (agencyId) void refreshNow();
  }, [agencyId, refreshNow]);

  return state.agencyId === agencyId ? state.counts : NO_COUNTS;
}
