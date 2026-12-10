import React, { useEffect, useRef } from "react";
import "./realEstatePanels.css";

interface ReModalProps {
  title: string;
  onClose: () => void;
  wide?: boolean;
  children: React.ReactNode;
  footer?: React.ReactNode;
}

/** Accessible modal shell (Escape and backdrop close) shared by the real-estate detail dialogs. */
export const ReModal: React.FC<ReModalProps> = ({ title, onClose, wide = true, children, footer }) => {
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    closeRef.current?.focus();
  }, []);

  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="re-confirm-overlay" onClick={onClose}>
      <div
        className={`re-confirm-card${wide ? " is-wide" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="re-section-head" style={{ marginBottom: 0 }}>
          <h3>{title}</h3>
          <button type="button" ref={closeRef} className="re-btn is-sm" onClick={onClose} aria-label="Close dialog">
            Close
          </button>
        </div>
        <div>{children}</div>
        {footer && (
          <div className="re-actions" style={{ justifyContent: "flex-end" }}>
            {footer}
          </div>
        )}
      </div>
    </div>
  );
};
