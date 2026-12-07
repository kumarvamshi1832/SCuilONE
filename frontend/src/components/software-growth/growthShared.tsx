/**
 * Small helpers shared by the sales target, webhook, meeting and GST screens. Dialogs, notices, empty/loading states
 * and data loading come from `software-delivery/lifecycleShared`, so these screens look like the other software pages.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import "../../pages/software/SoftwareModules.css";
import "../../pages/software/SoftwareLifecycle.css";
import "./SoftwareGrowth.css";

export interface ToastState {
  id: number;
  tone: "success" | "error";
  message: string;
}

export function useToast() {
  const [toast, setToast] = useState<ToastState | null>(null);
  const counter = useRef(0);

  const show = useCallback((message: string, tone: ToastState["tone"] = "success") => {
    counter.current += 1;
    setToast({ id: counter.current, tone, message });
  }, []);
  const dismiss = useCallback(() => setToast(null), []);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), toast.tone === "error" ? 8000 : 4500);
    return () => window.clearTimeout(timer);
  }, [toast]);

  return { toast, show, dismiss };
}

export function Toast({ toast, onDismiss }: { toast: ToastState | null; onDismiss: () => void }) {
  return (
    <div className="swg-toast-region" aria-live="polite">
      {toast && (
        <div key={toast.id} className={`swg-toast ${toast.tone}`} role={toast.tone === "error" ? "alert" : "status"}>
          <span>{toast.message}</span>
          <button type="button" aria-label="Dismiss notification" onClick={onDismiss}>
            ✕
          </button>
        </div>
      )}
    </div>
  );
}

export function Forbidden({ children }: { children: string }) {
  return (
    <div className="sw-module-page">
      <div className="sw-forbidden-card" role="alert">
        <h3>Access restricted</h3>
        <p>{children}</p>
      </div>
    </div>
  );
}

/** Failed load: the server's message plus a way to try again. */
export function LoadError({ message, forbidden, onRetry }: { message: string; forbidden?: boolean; onRetry: () => void }) {
  return (
    <div className="swl-notice warn swg-load-error" role="alert">
      <span>{forbidden ? `You do not have permission to view this. ${message}` : message}</span>
      {!forbidden && (
        <button type="button" className="sw-btn-secondary swl-btn-small" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}

/** Today's date in the viewer's time zone as YYYY-MM-DD (the value format of `<input type="date">`). */
export function localDateKey(date: Date = new Date()): string {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}
