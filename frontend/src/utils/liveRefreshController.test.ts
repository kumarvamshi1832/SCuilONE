import {
  createLiveRefreshController,
  shouldReloadAfterCheck,
  type LiveRefreshConfig,
  type LiveRefreshEnv,
} from "./liveRefreshController";

function assertEqual<T>(actual: T, expected: T, msg?: string): void {
  if (actual !== expected) {
    throw new Error(
      `Assertion failed: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}. ${msg || ""}`
    );
  }
}

/** Fake browser: a clock with timers, a visibility flag and window/document events. */
function makeFakeEnv() {
  let now = 1_000_000;
  let visible = true;
  let nextId = 1;
  const timers = new Map<number, { at: number; fn: () => void }>();
  const windowListeners = new Map<string, Set<() => void>>();
  const documentListeners = new Map<string, Set<() => void>>();

  const subscribe = (map: Map<string, Set<() => void>>, name: string, fn: () => void) => {
    if (!map.has(name)) map.set(name, new Set());
    map.get(name)!.add(fn);
    return () => {
      map.get(name)!.delete(fn);
    };
  };
  const emit = (map: Map<string, Set<() => void>>, name: string) => {
    for (const fn of Array.from(map.get(name) || [])) fn();
  };

  const env: LiveRefreshEnv = {
    now: () => now,
    isVisible: () => visible,
    setTimer: (fn, ms) => {
      const id = nextId++;
      timers.set(id, { at: now + ms, fn });
      return id;
    },
    clearTimer: (handle) => {
      timers.delete(handle as number);
    },
    onWindow: (name, fn) => subscribe(windowListeners, name, fn),
    onDocument: (name, fn) => subscribe(documentListeners, name, fn),
  };

  /** Let pending promise callbacks run. */
  const flush = async () => {
    for (let i = 0; i < 20; i++) await Promise.resolve();
  };

  return {
    env,
    flush,
    /** Move the clock forward, firing due timers in order. */
    async advance(ms: number) {
      const target = now + ms;
      for (;;) {
        let next: { id: number; at: number; fn: () => void } | null = null;
        for (const [id, t] of timers) {
          if (t.at <= target && (!next || t.at < next.at)) next = { id, ...t };
        }
        if (!next) break;
        timers.delete(next.id);
        now = Math.max(now, next.at);
        next.fn();
        await flush();
      }
      now = target;
      await flush();
    },
    setVisible(next: boolean) {
      visible = next;
      emit(documentListeners, "visibilitychange");
      if (next) emit(windowListeners, "focus");
    },
    fire(name: string) {
      emit(windowListeners, name);
    },
    timerCount: () => timers.size,
    listenerCount: () => {
      let n = 0;
      for (const set of windowListeners.values()) n += set.size;
      for (const set of documentListeners.values()) n += set.size;
      return n;
    },
  };
}

/** A refresh function whose calls can be counted and finished by hand. */
function makeRefresh() {
  let calls = 0;
  let active = 0;
  let maxActive = 0;
  let pending: Array<{ resolve: () => void; reject: (e: unknown) => void }> = [];
  let auto: "resolve" | "reject" | "manual" = "resolve";
  const refresh = () => {
    calls += 1;
    active += 1;
    maxActive = Math.max(maxActive, active);
    return new Promise<void>((resolve, reject) => {
      const done = (fn: () => void) => () => {
        active -= 1;
        fn();
      };
      if (auto === "resolve") done(resolve)();
      else if (auto === "reject") done(() => reject(new Error("server down")))();
      else pending.push({ resolve: done(resolve), reject: done(() => reject(new Error("server down"))) });
    });
  };
  return {
    refresh,
    calls: () => calls,
    maxActive: () => maxActive,
    setMode(mode: "resolve" | "reject" | "manual") {
      auto = mode;
    },
    finishAll() {
      const list = pending;
      pending = [];
      for (const p of list) p.resolve();
    },
  };
}

const EVENT = "agency:activity-changed";
const CONFIG: LiveRefreshConfig = { intervalMs: 60000, minGapMs: 15000, events: [EVENT], refreshOnFocus: true };

async function setup(config: Partial<LiveRefreshConfig> = {}) {
  const fake = makeFakeEnv();
  const r = makeRefresh();
  const log = { started: 0, succeeded: 0, failed: 0, settled: 0 };
  const controller = createLiveRefreshController(
    r.refresh,
    {
      onStart: () => (log.started += 1),
      onSuccess: () => (log.succeeded += 1),
      onFailure: () => (log.failed += 1),
      onSettled: () => (log.settled += 1),
    },
    fake.env
  );
  controller.start({ ...CONFIG, ...config });
  await fake.flush();
  return { fake, r, log, controller };
}

async function run() {
  // --- the timer ---------------------------------------------------------
  {
    const { fake, r } = await setup();
    assertEqual(r.calls(), 0, "nothing runs at mount: the screen does its own first load");
    await fake.advance(59000);
    assertEqual(r.calls(), 0, "not before the interval");
    await fake.advance(1000);
    assertEqual(r.calls(), 1, "first poll at 60s");
    await fake.advance(60000);
    assertEqual(r.calls(), 2, "second poll 60s later");
    await fake.advance(180000);
    assertEqual(r.calls(), 5, "keeps polling every 60s");
  }

  // interval 0 = no timer at all, events still work
  {
    const { fake, r } = await setup({ intervalMs: 0 });
    assertEqual(fake.timerCount(), 0, "no timer when the interval is 0");
    await fake.advance(600000);
    assertEqual(r.calls(), 0);
    fake.fire(EVENT);
    await fake.flush();
    assertEqual(r.calls(), 1, "an event still refreshes");
  }

  // --- hidden tab --------------------------------------------------------
  {
    const { fake, r } = await setup();
    fake.setVisible(false);
    await fake.advance(300000);
    assertEqual(r.calls(), 0, "no requests while the tab is hidden");
    fake.setVisible(true);
    await fake.flush();
    assertEqual(r.calls(), 1, "exactly one refresh on return (visibilitychange + focus both fire)");
    await fake.advance(60000);
    assertEqual(r.calls(), 2, "the timer continues after the catch-up");
  }

  // a short trip away does not refetch
  {
    const { fake, r } = await setup();
    await fake.advance(60000);
    assertEqual(r.calls(), 1);
    await fake.advance(5000);
    fake.setVisible(false);
    await fake.advance(3000);
    fake.setVisible(true);
    await fake.flush();
    assertEqual(r.calls(), 1, "back within the minimum gap: no extra request");
    await fake.advance(52000);
    assertEqual(r.calls(), 2, "the timer was not disturbed");
  }

  // an event while hidden is not lost
  {
    const { fake, r } = await setup({ intervalMs: 0, refreshOnFocus: false });
    fake.setVisible(false);
    fake.fire(EVENT);
    await fake.flush();
    assertEqual(r.calls(), 0);
    fake.setVisible(true);
    await fake.flush();
    assertEqual(r.calls(), 1, "caught up on return even without refresh-on-focus");
    fake.setVisible(false);
    fake.setVisible(true);
    await fake.flush();
    assertEqual(r.calls(), 1, "nothing missed, nothing fetched");
  }

  // --- pause / resume (a form or dialog is open) --------------------------
  {
    const { fake, r, controller } = await setup();
    await fake.advance(60000);
    assertEqual(r.calls(), 1);
    controller.setEnabled(false);
    assertEqual(fake.timerCount(), 0, "no timer while paused");
    await fake.advance(200000);
    fake.fire(EVENT);
    await fake.flush();
    assertEqual(r.calls(), 1, "no requests while paused: the form is not touched");
    controller.setEnabled(true);
    await fake.advance(0);
    assertEqual(r.calls(), 2, "one catch-up refresh as soon as the form closes");
    await fake.advance(60000);
    assertEqual(r.calls(), 3, "polling carries on afterwards");
  }

  // pausing briefly does not restart the countdown or fetch early
  {
    const { fake, r, controller } = await setup();
    await fake.advance(40000);
    controller.setEnabled(false);
    await fake.advance(5000);
    controller.setEnabled(true);
    await fake.advance(0);
    assertEqual(r.calls(), 0, "nothing was due while paused");
    await fake.advance(15000);
    assertEqual(r.calls(), 1, "the poll happens when it was originally due (60s after mount)");
  }

  // a reload the screen did itself (after a save) counts as a sync
  {
    const { fake, r, controller } = await setup();
    controller.setEnabled(false);
    await fake.advance(200000);
    fake.fire(EVENT);
    controller.markSynced();
    controller.setEnabled(true);
    await fake.advance(0);
    assertEqual(r.calls(), 0, "no duplicate request right after the screen reloaded itself");
    await fake.advance(60000);
    assertEqual(r.calls(), 1, "next poll one interval after that reload");
  }

  // --- no overlapping requests --------------------------------------------
  {
    const { fake, r, controller, log } = await setup();
    r.setMode("manual");
    await fake.advance(60000);
    assertEqual(r.calls(), 1, "poll started and is still in flight");
    await fake.advance(300000);
    fake.setVisible(false);
    fake.setVisible(true);
    void controller.refreshNow();
    void controller.refreshNow();
    await fake.flush();
    assertEqual(r.calls(), 1, "timer, focus and manual triggers all join the request in flight");
    assertEqual(fake.timerCount(), 0, "no timer is armed while a request is in flight");
    r.finishAll();
    await fake.flush();
    assertEqual(log.settled, 1);
    await fake.advance(59000);
    assertEqual(r.calls(), 1, "the next poll is counted from when the slow answer arrived");
    await fake.advance(1000);
    assertEqual(r.calls(), 2);
    r.finishAll();
    await fake.flush();
    assertEqual(r.maxActive(), 1, "never two requests at once");
  }

  // a change signal during a refresh → exactly one follow-up
  {
    const { fake, r } = await setup();
    r.setMode("manual");
    fake.fire(EVENT);
    await fake.flush();
    assertEqual(r.calls(), 1);
    fake.fire(EVENT);
    fake.fire(EVENT);
    fake.fire(EVENT);
    await fake.flush();
    assertEqual(r.calls(), 1, "still one request while the first is in flight");
    r.finishAll();
    await fake.flush();
    assertEqual(r.calls(), 2, "one follow-up, because the first may have read older data");
    r.finishAll();
    await fake.flush();
    assertEqual(r.calls(), 2, "and only one");
    assertEqual(r.maxActive(), 1);
  }

  // the timer does not fire right after an event-driven refresh
  {
    const { fake, r } = await setup();
    await fake.advance(55000);
    fake.fire(EVENT);
    await fake.flush();
    assertEqual(r.calls(), 1);
    await fake.advance(10000);
    assertEqual(r.calls(), 1, "no duplicate 5s later: the countdown restarted");
    await fake.advance(50000);
    assertEqual(r.calls(), 2);
  }

  // --- errors -------------------------------------------------------------
  {
    const { fake, r, log } = await setup();
    r.setMode("reject");
    await fake.advance(60000);
    assertEqual(r.calls(), 1);
    assertEqual(log.failed, 1, "the failure is reported");
    assertEqual(log.settled, 1, "and the refresh is marked as finished");
    await fake.advance(60000);
    assertEqual(r.calls(), 2, "retried on the next tick");
    await fake.advance(60000);
    assertEqual(r.calls(), 2, "then backs off (2x)");
    await fake.advance(60000);
    assertEqual(r.calls(), 3);
    await fake.advance(239000);
    assertEqual(r.calls(), 3, "backs off further (4x)");
    await fake.advance(1000);
    assertEqual(r.calls(), 4);
    r.setMode("resolve");
    await fake.advance(240000);
    assertEqual(r.calls(), 5, "recovers");
    assertEqual(log.succeeded, 1);
    await fake.advance(60000);
    assertEqual(r.calls(), 6, "and returns to the normal interval");
  }

  // returning to the tab retries at once after a failure
  {
    const { fake, r, log } = await setup();
    r.setMode("reject");
    await fake.advance(60000);
    await fake.advance(60000);
    assertEqual(log.failed, 2);
    r.setMode("resolve");
    fake.setVisible(false);
    await fake.advance(20000);
    fake.setVisible(true);
    await fake.flush();
    assertEqual(log.succeeded, 1, "focus retries without waiting for the back-off");
  }

  // --- unmount ------------------------------------------------------------
  {
    const { fake, r, controller } = await setup();
    assertEqual(fake.timerCount(), 1);
    assertEqual(fake.listenerCount() > 0, true);
    controller.stop();
    assertEqual(fake.timerCount(), 0, "timer removed");
    assertEqual(fake.listenerCount(), 0, "listeners removed");
    await fake.advance(600000);
    fake.fire(EVENT);
    fake.setVisible(false);
    fake.setVisible(true);
    await fake.flush();
    assertEqual(r.calls(), 0, "nothing runs after unmount");
  }

  // unmount during a request: no follow-up, no new timer
  {
    const { fake, r, controller } = await setup();
    r.setMode("manual");
    fake.fire(EVENT);
    fake.fire(EVENT);
    await fake.flush();
    controller.stop();
    r.finishAll();
    await fake.flush();
    assertEqual(r.calls(), 1, "the queued follow-up is dropped");
    assertEqual(fake.timerCount(), 0, "nothing is re-armed");
  }

  // start → stop → start (React StrictMode mounts effects twice in development)
  {
    const { fake, r, controller } = await setup();
    controller.stop();
    controller.start(CONFIG);
    assertEqual(fake.timerCount(), 1, "one timer, not two");
    await fake.advance(60000);
    assertEqual(r.calls(), 1, "one request per tick");
    fake.fire(EVENT);
    await fake.flush();
    assertEqual(r.calls(), 2, "one request per event");
  }

  // --- dashboard: reload decision ------------------------------------------
  {
    const base = { lastFullLoadAt: 0, maxAgeMs: 300000 };
    assertEqual(
      shouldReloadAfterCheck({ ...base, previousSignature: "a", nextSignature: "b", now: 1000 }),
      "changed",
      "a different fingerprint reloads"
    );
    assertEqual(
      shouldReloadAfterCheck({ ...base, previousSignature: "a", nextSignature: "a", now: 1000 }),
      null,
      "same fingerprint, recent load: nothing to do"
    );
    assertEqual(
      shouldReloadAfterCheck({ ...base, previousSignature: "a", nextSignature: "a", now: 300000 }),
      "stale",
      "same fingerprint but an old load: reload anyway"
    );
  }

  console.log("liveRefreshController tests passed");
}

// A failed assertion rejects this promise; Node then exits with a non-zero code.
void run();
