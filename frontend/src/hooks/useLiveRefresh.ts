import { useCallback, useEffect, useRef, useState } from "react";
import {
  createLiveRefreshController,
  type LiveRefreshController,
  type LiveRefreshEnv,
} from "../utils/liveRefreshController";

/**
 * Fired on `window` by the agency layout when its existing unread-notification
 * poll sees a notification newer than the last one it knew about. The backend
 * writes a notification for most company-side changes that concern the agency
 * (approvals, holds, bookings, payouts), so screens refresh on this signal
 * straight away. It is a shortcut, not the only source of truth: every screen
 * also re-reads on a fallback timer, because a status can change without a
 * notification being written.
 */
export const AGENCY_ACTIVITY_EVENT = "agency:activity-changed";

/**
 * Fallback poll for screens that normally refresh on AGENCY_ACTIVITY_EVENT
 * (bookings, site visits, commissions). Slower than the availability poll
 * because these screens re-read several lists at once.
 */
export const AGENCY_FALLBACK_POLL_MS = 120000;

export interface UseLiveRefreshOptions {
  /** Poll interval while the tab is visible. Default 60s. 0 turns the timer off (event / focus driven only). */
  intervalMs?: number;
  /** Refresh when the tab becomes visible or the window regains focus. Default true. */
  refreshOnFocus?: boolean;
  /** Minimum gap before a focus / tab-visible event triggers another refresh. Default 15s. */
  minGapMs?: number;
  /** Window events that should trigger an immediate refresh (e.g. "agency:notifications-updated"). */
  events?: string[];
  /**
   * Set false to pause background refresh (e.g. while a form or dialog is open).
   * Anything missed while paused is caught up with one refresh on resume. Default true.
   */
  enabled?: boolean;
}

export interface LiveRefreshState {
  /** When the last refresh finished successfully. */
  lastSyncedAt: Date | null;
  /** True while a refresh is in flight. */
  refreshing: boolean;
  /** True when the most recent refresh attempt failed. */
  failed: boolean;
  /** Run a refresh now (joins the one already in flight, if any). */
  refreshNow: () => Promise<void>;
  /** Ask for a refresh the way a change signal does: waits while paused or hidden, never overlaps. */
  requestRefresh: () => void;
  /** Record a successful load made outside the hook (initial load, reload after a save). */
  markSynced: () => void;
}

const browserEnv: LiveRefreshEnv = {
  now: () => Date.now(),
  isVisible: () => document.visibilityState === "visible",
  setTimer: (fn, ms) => window.setTimeout(fn, ms),
  clearTimer: (handle) => window.clearTimeout(handle as number),
  onWindow: (name, fn) => {
    window.addEventListener(name, fn);
    return () => window.removeEventListener(name, fn);
  },
  onDocument: (name, fn) => {
    document.addEventListener(name, fn);
    return () => document.removeEventListener(name, fn);
  },
};

/**
 * Keeps a screen's data fresh from the real backend without WebSockets:
 * polls on a timer only while the tab is visible, refreshes when the tab
 * regains focus/visibility (throttled), listens for app events, never overlaps
 * two requests, catches up after a pause, and cleans everything up on unmount.
 * The rules themselves live in utils/liveRefreshController.ts.
 *
 * `refresh` must do the actual API calls and throw on failure; this hook never
 * fabricates data or status.
 */
export function useLiveRefresh(
  refresh: () => Promise<unknown>,
  options: UseLiveRefreshOptions = {}
): LiveRefreshState {
  const { intervalMs = 60000, minGapMs = 15000, events, enabled = true, refreshOnFocus = true } = options;

  const refreshRef = useRef(refresh);
  refreshRef.current = refresh;

  const mountedRef = useRef(true);

  const [lastSyncedAt, setLastSyncedAt] = useState<Date | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [failed, setFailed] = useState(false);

  const controllerRef = useRef<LiveRefreshController | null>(null);
  if (controllerRef.current === null) {
    controllerRef.current = createLiveRefreshController(
      () => refreshRef.current(),
      {
        onStart: () => {
          if (mountedRef.current) setRefreshing(true);
        },
        onSuccess: () => {
          if (!mountedRef.current) return;
          setLastSyncedAt(new Date());
          setFailed(false);
        },
        onFailure: () => {
          if (mountedRef.current) setFailed(true);
        },
        onSettled: () => {
          if (mountedRef.current) setRefreshing(false);
        },
      },
      browserEnv
    );
  }
  const controller = controllerRef.current;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  // Declared before the start effect so the controller knows about a pause
  // before it arms its first timer.
  useEffect(() => {
    controller.setEnabled(enabled);
  }, [controller, enabled]);

  const eventsKey = (events || []).join("|");

  useEffect(() => {
    controller.start({
      intervalMs,
      minGapMs,
      events: eventsKey ? eventsKey.split("|") : [],
      refreshOnFocus,
    });
    return () => controller.stop();
  }, [controller, intervalMs, minGapMs, eventsKey, refreshOnFocus]);

  const markSynced = useCallback(() => {
    controller.markSynced();
    if (!mountedRef.current) return;
    setLastSyncedAt(new Date());
    setFailed(false);
  }, [controller]);

  const refreshNow = useCallback(() => controller.refreshNow(), [controller]);
  const requestRefresh = useCallback(() => controller.requestRefresh(), [controller]);

  return { lastSyncedAt, refreshing, failed, refreshNow, requestRefresh, markSynced };
}

/** "just now", "2 min ago", "1 hr ago" for the "Updated …" label. */
export function formatSyncedAgo(at: Date | null, now: number = Date.now()): string {
  if (!at) return "";
  const seconds = Math.max(0, Math.round((now - at.getTime()) / 1000));
  if (seconds < 45) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  return `${hours} hr ago`;
}

export default useLiveRefresh;
