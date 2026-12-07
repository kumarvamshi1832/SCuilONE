import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { getApiErrorMessage } from "../../utils/apiError";
import "./PortalSoftware.css";

/** Status text -> colour. Unknown statuses stay neutral so a new backend status never breaks the screen. */
const BADGE_TONE: Record<string, "good" | "info" | "warn" | "bad"> = {
  approved: "good", signed: "good", active: "good", completed: "good", accepted: "good", "customer accepted": "good", confirmed: "good", "on track": "good",
  "in progress": "info", submitted: "info", "customer review": "warn", "awaiting approval": "warn", "awaiting customer approval": "warn",
  "pending customer acceptance": "warn", "at risk": "warn", "on hold": "warn", delayed: "bad", rejected: "bad", expired: "bad", cancelled: "bad", terminated: "bad",
};

export function PortalBadge({ status }: { status: string | null | undefined }) {
  const label = status || "—";
  const tone = BADGE_TONE[label.toLowerCase()];
  return <span className={`cps-badge${tone ? ` ${tone}` : ""}`}>{label}</span>;
}

export function PortalNotice({ tone = "info", children }: { tone?: "info" | "warn" | "good"; children: ReactNode }) {
  return (
    <div className={`cps-notice ${tone}`} role={tone === "warn" ? "alert" : "status"}>
      {children}
    </div>
  );
}

export function PortalEmpty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="cps-empty">
      <strong>{title}</strong>
      {children}
    </div>
  );
}

export function PortalSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="cps-skeleton" />
      ))}
    </div>
  );
}

export function PortalProgress({ percent }: { percent: number }) {
  const value = Math.max(0, Math.min(100, Number.isFinite(percent) ? percent : 0));
  return (
    <div className="cps-progress" role="progressbar" aria-valuenow={Math.round(value)} aria-valuemin={0} aria-valuemax={100}>
      <div style={{ width: `${value}%` }} />
    </div>
  );
}

interface PortalDialogProps {
  title: string;
  submitLabel: string;
  onClose: () => void;
  onSubmit: () => void;
  busy?: boolean;
  error?: string | null;
  submitDisabled?: boolean;
  danger?: boolean;
  wide?: boolean;
  children: ReactNode;
}

/** Modal on the portal's existing modal-* styles; Escape closes it and it cannot be dismissed mid-submit. */
export function PortalDialog({ title, submitLabel, onClose, onSubmit, busy, error, submitDisabled, danger, wide, children }: PortalDialogProps) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !busy) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [busy, onClose]);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!busy) onSubmit();
  };

  return (
    <div className="modal-backdrop" style={{ zIndex: 1300 }} role="presentation" onMouseDown={(e) => e.target === e.currentTarget && !busy && onClose()}>
      <div className="modal-dialog" style={wide ? { maxWidth: 720, width: "100%" } : undefined} role="dialog" aria-modal="true" aria-label={title}>
        <div className="modal-header">
          <h2>{title}</h2>
          <button type="button" className="modal-close-btn" onClick={onClose} disabled={busy} aria-label="Close dialog">
            ✕
          </button>
        </div>
        <form onSubmit={submit}>
          <div className="modal-body">
            {error ? <PortalNotice tone="warn">{error}</PortalNotice> : null}
            {children}
          </div>
          <div className="modal-footer">
            <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>
              Cancel
            </button>
            <button type="submit" className="btn-primary" style={danger ? { background: "#dc2626" } : undefined} disabled={busy || submitDisabled}>
              {busy ? "Please wait…" : submitLabel}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export const portalError = (err: unknown, fallback: string): string => getApiErrorMessage(err, fallback);

/* ------------------------------------------------------------------ data hooks (portal wording for errors) */

export interface PortalLoad<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  reload: () => void;
}

/** Loads on mount and when `deps` change; stale responses are ignored. */
export function usePortalLoad<T>(loader: () => Promise<T>, deps: unknown[], fallback = "Unable to load this information."): PortalLoad<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const loaderRef = useRef(loader);
  loaderRef.current = loader;

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    loaderRef
      .current()
      .then((result) => {
        if (!cancelled) setData(result);
      })
      .catch((err) => {
        if (cancelled) return;
        setData(null);
        setError(portalError(err, fallback));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);

  const reload = useCallback(() => setTick((value) => value + 1), []);
  return { data, loading, error, reload };
}

/** Wraps a mutation: ignores a second click while one is running and reports the server's message. */
export function usePortalAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const busyRef = useRef(false);
  const run = useCallback(async <R,>(work: () => Promise<R>, onSuccess?: (result: R) => void, fallback = "The action could not be completed."): Promise<R | undefined> => {
    if (busyRef.current) return undefined;
    busyRef.current = true;
    setBusy(true);
    setError(null);
    try {
      const result = await work();
      onSuccess?.(result);
      return result;
    } catch (err) {
      setError(portalError(err, fallback));
      return undefined;
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }, []);
  return { busy, error, setError, run };
}

export const formatPortalDate = (value: string | null | undefined): string => {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
};

export const formatPortalDateTime = (value: string | null | undefined): string => {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime())
    ? value
    : parsed.toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
};
