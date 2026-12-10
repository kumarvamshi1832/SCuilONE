import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { extractBackendDetail } from "../../services/softwareRequestManager";
import { rateLimitMessage } from "../../utils/rateLimit";

/** Server message for any failed request; HTTP 429 (rate limit) gets its own wording with the wait time. */
const describeError = (err: unknown): string => rateLimitMessage(err) ?? extractBackendDetail(err);

/* ------------------------------------------------------------------ formatting */

export function formatMoney(value: number | null | undefined, currency = "INR"): string {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  try {
    return new Intl.NumberFormat("en-IN", { style: "currency", currency, maximumFractionDigits: 2 }).format(Number(value));
  } catch {
    // Unknown currency code from the backend: show the plain number with its code rather than failing the page.
    return `${currency} ${Number(value).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
  }
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function formatMinutes(minutes: number): string {
  if (minutes < 60) return `${minutes} min`;
  const hours = minutes / 60;
  if (hours < 24) return `${Number.isInteger(hours) ? hours : hours.toFixed(1)} h`;
  const days = hours / 24;
  return `${Number.isInteger(days) ? days : days.toFixed(1)} d`;
}

/** Empty strings must be sent as null so optional backend fields are cleared instead of stored as "". */
export const blankToNull = (value: string): string | null => (value.trim() === "" ? null : value.trim());

/* ------------------------------------------------------------------ status badge */

type Tone = "good" | "info" | "warn" | "bad" | "neutral";

const TONES: Record<string, Tone> = {
  // success
  completed: "good", approved: "good", active: "good", verified: "good", "on track": "good", renewed: "good",
  // in flight
  "in progress": "info", "in review": "info", submitted: "info", "impact assessment": "info", open: "info",
  // waiting / attention
  "awaiting customer approval": "warn", "awaiting approval": "warn", pending: "warn", "on hold": "warn",
  "at risk": "warn", blocked: "warn", prepared: "warn", "handed over out-of-band": "info", "under verification": "warn",
  // problems
  delayed: "bad", rejected: "bad", cancelled: "bad", expired: "bad", terminated: "bad", failed: "bad",
  // neutral
  "not started": "neutral", todo: "neutral", draft: "neutral",
};

export function StatusBadge({ status }: { status: string | null | undefined }) {
  const label = status || "—";
  const tone = TONES[label.toLowerCase()] ?? "neutral";
  return <span className={`sw-badge swl-tone-${tone}`}>{label}</span>;
}

/* ------------------------------------------------------------------ UI primitives */

export function Notice({ tone = "info", children }: { tone?: "info" | "warn"; children: ReactNode }) {
  return (
    <div className={`swl-notice ${tone}`} role={tone === "warn" ? "alert" : "note"}>
      <span>{children}</span>
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="swl-empty">
      <strong>{title}</strong>
      {children}
    </div>
  );
}

export function LoadingRows({ rows = 4 }: { rows?: number }) {
  return (
    <div aria-busy="true" aria-live="polite">
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="swl-skeleton" style={{ width: `${95 - index * 9}%` }} />
      ))}
      <span className="sr-only" style={{ position: "absolute", left: -9999 }}>Loading…</span>
    </div>
  );
}

export function ProgressBar({ percent }: { percent: number }) {
  const clamped = Math.max(0, Math.min(100, Number.isFinite(percent) ? percent : 0));
  return (
    <div className="swl-progress-row">
      <div className="swl-progress" role="progressbar" aria-valuenow={Math.round(clamped)} aria-valuemin={0} aria-valuemax={100}>
        <span style={{ width: `${clamped}%` }} />
      </div>
      <small>{clamped.toFixed(0)}%</small>
    </div>
  );
}

export function Metric({ label, value, sub }: { label: string; value: ReactNode; sub?: ReactNode }) {
  return (
    <div className="swl-metric">
      <span className="swl-metric-label">{label}</span>
      <span className="swl-metric-value">{value}</span>
      {sub ? <span className="swl-metric-sub">{sub}</span> : null}
    </div>
  );
}

/* ------------------------------------------------------------------ dialog */

interface DialogProps {
  title: string;
  submitLabel: string;
  onClose: () => void;
  onSubmit: () => void;
  busy?: boolean;
  error?: string | null;
  submitDisabled?: boolean;
  wide?: boolean;
  /** Dismiss button text; set it when "Cancel" would be ambiguous (for example when confirming a cancellation). */
  cancelLabel?: string;
  children: ReactNode;
}

/** Modal form on the shared `sw-modal-*` styles: Escape closes it, and it cannot be dismissed mid-submit. */
export function Dialog({ title, submitLabel, onClose, onSubmit, busy, error, submitDisabled, wide, cancelLabel = "Cancel", children }: DialogProps) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !busy) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [busy, onClose]);

  return (
    <div
      className="sw-modal-overlay"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) onClose();
      }}
    >
      <div className="sw-modal-card" style={{ maxWidth: wide ? 760 : 580 }} role="dialog" aria-modal="true" aria-label={title}>
        <form
          className="sw-modal-form"
          onSubmit={(event) => {
            event.preventDefault();
            if (!busy) onSubmit();
          }}
        >
          <div className="sw-modal-header">
            <h2>{title}</h2>
            <button type="button" className="sw-btn-icon" aria-label="Close dialog" onClick={onClose} disabled={busy}>
              ✕
            </button>
          </div>
          <div className="sw-modal-body">
            {error ? (
              <div className="sw-error-banner" role="alert">
                {error}
              </div>
            ) : null}
            {children}
          </div>
          <div className="sw-modal-footer">
            <button type="button" className="sw-btn-secondary" onClick={onClose} disabled={busy}>
              {cancelLabel}
            </button>
            <button type="submit" className="sw-btn-primary" disabled={busy || submitDisabled}>
              {busy ? "Saving…" : submitLabel}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ data loading */

export interface LoadState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  forbidden: boolean;
  reload: () => void;
}

/**
 * Loads data when `deps` change. Stale responses are ignored (no state updates after unmount or after the inputs
 * changed), and a 403 is surfaced separately so a screen can explain the missing permission instead of "failing".
 */
export function useLoad<T>(loader: () => Promise<T>, deps: unknown[], enabled = true): LoadState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(enabled);
  const [error, setError] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const [tick, setTick] = useState(0);
  const loaderRef = useRef(loader);
  loaderRef.current = loader;

  useEffect(() => {
    if (!enabled) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    setForbidden(false);
    loaderRef
      .current()
      .then((result) => {
        if (!cancelled) setData(result);
      })
      .catch((err) => {
        if (cancelled) return;
        setData(null);
        setForbidden(err?.response?.status === 403);
        setError(describeError(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick, enabled]);

  const reload = useCallback(() => setTick((value) => value + 1), []);
  return { data, loading, error, forbidden, reload };
}

/** Wraps a mutation: prevents double submission, reports server errors and runs a follow-up on success. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // A ref (not state) is the guard: state updates are asynchronous, so two quick clicks could both pass a state check.
  const busyRef = useRef(false);
  const run = useCallback(async <R,>(work: () => Promise<R>, onSuccess?: (result: R) => void): Promise<R | undefined> => {
    if (busyRef.current) return undefined;
    busyRef.current = true;
    setBusy(true);
    setError(null);
    try {
      const result = await work();
      onSuccess?.(result);
      return result;
    } catch (err) {
      setError(describeError(err));
      return undefined;
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }, []);
  return { busy, error, setError, run };
}
