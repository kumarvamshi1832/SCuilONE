import React, { useState } from "react";
import { CheckIcon } from "./SupportPortalIcons";

export interface ShortIdProps {
  id: string | null | undefined;
  prefix?: string;
  chars?: number;
  className?: string;
  titlePrefix?: string;
}

export const ShortId: React.FC<ShortIdProps> = ({
  id,
  prefix,
  chars = 8,
  className = "",
  titlePrefix = "Full ID",
}) => {
  const [copied, setCopied] = useState(false);
  const cleanId = String(id || "").trim();
  if (!cleanId) return <span>—</span>;

  const safeChars = Math.max(6, Math.min(8, chars));
  const shortCode = `#${cleanId.slice(0, safeChars).toUpperCase()}`;

  const handleCopy = async (e: React.MouseEvent<HTMLButtonElement>) => {
    e.stopPropagation();
    e.preventDefault();
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(cleanId);
      } else {
        const el = document.createElement("textarea");
        el.value = cleanId;
        el.style.position = "fixed";
        el.style.opacity = "0";
        document.body.appendChild(el);
        el.select();
        document.execCommand("copy");
        document.body.removeChild(el);
      }
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Ignore clipboard failures in restricted environments
    }
  };

  return (
    <span
      className={`agency-short-id ${className}`.trim()}
      title={`${titlePrefix}: ${cleanId}`}
    >
      {prefix && <span className="agency-short-id-prefix">{prefix}</span>}
      <code className="agency-short-id-code">{shortCode}</code>
      <button
        type="button"
        className={`agency-short-id-copy ${copied ? "copied" : ""}`}
        onClick={handleCopy}
        title={copied ? "Copied full UUID!" : `Copy full UUID (${cleanId})`}
        aria-label={copied ? `Copied ${cleanId}` : `Copy ID ${shortCode}`}
      >
        {copied ? (
          <CheckIcon size={11} />
        ) : (
          <svg
            width="11"
            height="11"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <rect width="14" height="14" x="8" y="8" rx="2" ry="2" />
            <path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2" />
          </svg>
        )}
      </button>
    </span>
  );
};

export default ShortId;
