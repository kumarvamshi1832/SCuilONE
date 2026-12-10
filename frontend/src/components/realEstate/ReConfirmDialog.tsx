import React, { useEffect, useRef } from "react";
import "./realEstatePanels.css";

interface ReConfirmDialogProps {
  title: string;
  confirmLabel: string;
  busy?: boolean;
  danger?: boolean;
  confirmDisabled?: boolean;
  wide?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
  children: React.ReactNode;
}

/** Small accessible confirmation dialog shared by the real-estate panels. Escape cancels. */
export const ReConfirmDialog: React.FC<ReConfirmDialogProps> = ({
  title,
  confirmLabel,
  busy = false,
  danger = false,
  confirmDisabled = false,
  wide = false,
  onConfirm,
  onCancel,
  children,
}) => {
  const cancelRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    cancelRef.current?.focus();
  }, []);

  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape" && !busy) onCancel();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [busy, onCancel]);

  return (
    <div
      className="re-confirm-overlay"
      onClick={() => {
        if (!busy) onCancel();
      }}
    >
      <div
        className={`re-confirm-card${wide ? " is-wide" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
      >
        <h3>{title}</h3>
        <div>{children}</div>
        <div className="re-actions" style={{ justifyContent: "flex-end" }}>
          <button type="button" ref={cancelRef} className="re-btn" onClick={onCancel} disabled={busy}>
            Cancel
          </button>
          <button
            type="button"
            className={`re-btn ${danger ? "is-danger" : "is-primary"}`}
            onClick={onConfirm}
            disabled={busy || confirmDisabled}
          >
            {busy ? "Working..." : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
};
