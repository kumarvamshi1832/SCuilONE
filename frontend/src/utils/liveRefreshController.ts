/**
 * Scheduling rules behind `useLiveRefresh`, kept free of React and the DOM so
 * they can be unit-tested with a fake clock (see liveRefreshController.test.ts).
 *
 * What it guarantees:
 *  - one refresh at a time: a trigger that arrives while a refresh is in flight
 *    never starts a second request;
 *  - a fallback timer, measured from the end of the previous attempt, so a slow
 *    server is never asked again before it has answered;
 *  - nothing runs while the tab is hidden or the screen has paused refresh
 *    (a form or dialog is open) — the trigger is remembered instead and one
 *    catch-up refresh runs as soon as the screen can refresh again;
 *  - a change signal that arrives during a refresh leads to exactly one more
 *    refresh afterwards, because the one in flight may have read older data;
 *  - a failed refresh is reported, keeps the timer alive and backs off
 *    (×1, ×2, ×4 of the interval) instead of hammering a failing server;
 *  - `stop()` removes every timer and listener.
 */

export interface LiveRefreshEnv {
  now: () => number;
  isVisible: () => boolean;
  setTimer: (fn: () => void, ms: number) => unknown;
  clearTimer: (handle: unknown) => void;
  /** Subscribe to a window event; returns the unsubscribe function. */
  onWindow: (name: string, fn: () => void) => () => void;
  /** Subscribe to a document event; returns the unsubscribe function. */
  onDocument: (name: string, fn: () => void) => () => void;
}

export interface LiveRefreshConfig {
  /** Fallback poll interval. 0 turns the timer off (event / focus driven only). */
  intervalMs: number;
  /** Minimum age of the last attempt before returning to the tab refreshes again. */
  minGapMs: number;
  /** Window events that mean "something changed, refresh now". */
  events: string[];
  /** Refresh when the tab becomes visible or the window regains focus. */
  refreshOnFocus: boolean;
}

export interface LiveRefreshCallbacks {
  onStart?: () => void;
  onSuccess?: () => void;
  onFailure?: (error: unknown) => void;
  onSettled?: () => void;
}

export interface LiveRefreshController {
  /** Attach timers and listeners. Safe to call again with a new config. */
  start: (config: LiveRefreshConfig) => void;
  /** Detach every timer and listener. A refresh already in flight is left to finish. */
  stop: () => void;
  /** Pause (false) or resume (true) background refresh. Resuming catches up on missed triggers. */
  setEnabled: (enabled: boolean) => void;
  /** Run a refresh now, even when paused or hidden. Joins the one in flight, if any. */
  refreshNow: () => Promise<void>;
  /** Ask for a refresh as a change signal would: honours pause, visibility and the in-flight guard. */
  requestRefresh: () => void;
  /** Record a successful load made outside the controller (initial load, reload after a save). */
  markSynced: () => void;
  /** True while a refresh is in flight. */
  isRefreshing: () => boolean;
}

/** Lowest poll interval the controller accepts, whatever the caller passes. */
export const MIN_LIVE_INTERVAL_MS = 5000;

type Trigger = "interval" | "focus" | "event";

export function createLiveRefreshController(
  refresh: () => Promise<unknown>,
  callbacks: LiveRefreshCallbacks,
  env: LiveRefreshEnv
): LiveRefreshController {
  let config: LiveRefreshConfig = { intervalMs: 0, minGapMs: 0, events: [], refreshOnFocus: false };
  let started = false;
  let enabled = true;
  let inFlight: Promise<void> | null = null;
  /** When the last attempt finished (or was recorded through markSynced). */
  let lastAttemptAt: number | null = null;
  /** A trigger arrived while refresh was paused or the tab was hidden. */
  let missed = false;
  /** A change signal arrived while a refresh was in flight. */
  let queued = false;
  let consecutiveFailures = 0;
  let timer: unknown = null;
  let unsubscribers: Array<() => void> = [];

  const canRun = () => started && enabled && env.isVisible();

  const clearTimer = () => {
    if (timer !== null) {
      env.clearTimer(timer);
      timer = null;
    }
  };

  const schedule = () => {
    clearTimer();
    if (!started || !enabled || config.intervalMs <= 0) return;
    const interval = Math.max(MIN_LIVE_INTERVAL_MS, config.intervalMs);
    const backoff = consecutiveFailures > 1 ? Math.min(4, 2 ** (consecutiveFailures - 1)) : 1;
    const dueAt = (lastAttemptAt ?? env.now()) + interval * backoff;
    timer = env.setTimer(onTimerDue, Math.max(0, dueAt - env.now()));
  };

  const run = (): Promise<void> => {
    if (inFlight) return inFlight;
    missed = false;
    queued = false;
    clearTimer();
    callbacks.onStart?.();
    const attempt = (async () => {
      try {
        await refresh();
        consecutiveFailures = 0;
        callbacks.onSuccess?.();
      } catch (error) {
        consecutiveFailures += 1;
        callbacks.onFailure?.(error);
      } finally {
        inFlight = null;
        lastAttemptAt = env.now();
        callbacks.onSettled?.();
        if (started) {
          if (queued && canRun()) {
            void run();
          } else {
            if (queued) missed = true;
            queued = false;
            schedule();
          }
        }
      }
    })();
    inFlight = attempt;
    return attempt;
  };

  const request = (trigger: Trigger) => {
    if (!started) return;
    if (!enabled || !env.isVisible()) {
      missed = true;
      return;
    }
    if (inFlight) {
      if (trigger === "event") queued = true;
      return;
    }
    if (trigger === "focus" && !missed) {
      const age = lastAttemptAt === null ? Infinity : env.now() - lastAttemptAt;
      if (age < config.minGapMs) return;
    }
    void run();
  };

  function onTimerDue() {
    timer = null;
    request("interval");
  }

  const stop = () => {
    started = false;
    queued = false;
    clearTimer();
    for (const unsubscribe of unsubscribers) unsubscribe();
    unsubscribers = [];
  };

  const start = (nextConfig: LiveRefreshConfig) => {
    if (started) stop();
    config = nextConfig;
    started = true;
    // The screen loads its own data when it mounts; count from there.
    if (lastAttemptAt === null) lastAttemptAt = env.now();

    if (config.refreshOnFocus) {
      const onVisibleOrFocus = () => {
        if (env.isVisible()) request("focus");
      };
      unsubscribers.push(env.onWindow("focus", onVisibleOrFocus));
      unsubscribers.push(env.onDocument("visibilitychange", onVisibleOrFocus));
    } else {
      // Still catch up on signals that arrived while the tab was hidden.
      const onVisible = () => {
        if (env.isVisible() && missed) request("focus");
      };
      unsubscribers.push(env.onDocument("visibilitychange", onVisible));
    }
    for (const name of config.events) {
      unsubscribers.push(env.onWindow(name, () => request("event")));
    }

    if (missed && canRun() && !inFlight) void run();
    else schedule();
  };

  const setEnabled = (next: boolean) => {
    if (enabled === next) return;
    enabled = next;
    if (!started) return;
    if (!next) {
      clearTimer();
      return;
    }
    if (inFlight) return; // The run in flight reschedules when it settles.
    if (missed && env.isVisible()) void run();
    else schedule();
  };

  const markSynced = () => {
    lastAttemptAt = env.now();
    missed = false;
    consecutiveFailures = 0;
    if (!inFlight) schedule();
  };

  return {
    start,
    stop,
    setEnabled,
    refreshNow: () => run(),
    requestRefresh: () => request("event"),
    markSynced,
    isRefreshing: () => inFlight !== null,
  };
}

/**
 * Whether the dashboard's light check should be followed by a full reload:
 * yes when the fingerprint of counts/notifications changed, and also when the
 * last full reload is older than `maxAgeMs` — a status can change without any
 * count or notification changing, and must still reach the screen eventually.
 */
export function shouldReloadAfterCheck(input: {
  previousSignature: string;
  nextSignature: string;
  lastFullLoadAt: number;
  now: number;
  maxAgeMs: number;
}): "changed" | "stale" | null {
  if (input.nextSignature !== input.previousSignature) return "changed";
  if (input.maxAgeMs > 0 && input.now - input.lastFullLoadAt >= input.maxAgeMs) return "stale";
  return null;
}
