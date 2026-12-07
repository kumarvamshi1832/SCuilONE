import { useEffect, useState } from "react";
import { formatSyncedAgo, type LiveRefreshState } from "../../hooks/useLiveRefresh";

interface AgencyLiveIndicatorProps {
  /** State returned by useLiveRefresh for this screen. */
  live: Pick<LiveRefreshState, "lastSyncedAt" | "failed">;
  /** True while background refresh is held back (a form or dialog is open). */
  paused?: boolean;
  /** Explains what keeps the screen current; shown as the tooltip. */
  hint?: string;
}

/**
 * "Live · updated 2 min ago" status for screens kept fresh by useLiveRefresh.
 * It only reports what the hook measured: when the last successful server
 * refresh finished, whether the latest attempt failed, or that refresh is paused.
 */
export default function AgencyLiveIndicator({ live, paused = false, hint }: AgencyLiveIndicatorProps) {
  const [, setTick] = useState(0);

  // Re-render twice a minute so the "updated … ago" text stays truthful.
  useEffect(() => {
    const id = window.setInterval(() => setTick((n) => n + 1), 30000);
    return () => window.clearInterval(id);
  }, []);

  const syncedAgo = formatSyncedAgo(live.lastSyncedAt);
  const label = live.failed
    ? "Refresh failed"
    : paused
      ? "Updates paused"
      : syncedAgo
        ? `Live · updated ${syncedAgo}`
        : "Live";
  const title = live.failed
    ? "The last background refresh failed. It will be tried again automatically."
    : paused
      ? "Background updates wait while you are filling in a form."
      : hint || "This list refreshes from the server while the tab is open.";

  return (
    <span
      className={`ag-live ${live.failed ? "is-error" : paused ? "is-paused" : ""}`}
      role="status"
      title={title}
    >
      <span className="ag-live-dot" aria-hidden="true" />
      <span className="ag-live-text">{label}</span>
    </span>
  );
}
