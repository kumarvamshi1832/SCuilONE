import { useRef, useState } from "react";
import {
  downloadPortalSoftwarePdf,
  downloadStaffSoftwarePdf,
  type SoftwareDocumentKind,
} from "../../services/softwareDocumentService";

interface PdfDownloadButtonProps {
  kind: SoftwareDocumentKind;
  id: string;
  /** Document number, used for the file name only when the server sends none. */
  reference?: string | null;
  /** "portal" uses the customer token; "staff" uses the CRM user token. */
  audience: "staff" | "portal";
  className?: string;
  label?: string;
}

/**
 * Downloads a protected PDF through the authenticated client (a plain link would be sent without the token).
 * Shows progress, blocks double clicks and reports a readable error next to the button.
 */
export default function PdfDownloadButton({ kind, id, reference, audience, className, label = "Download PDF" }: PdfDownloadButtonProps) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const busyRef = useRef(false);

  const handle = async () => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setError(null);
    try {
      if (audience === "portal") await downloadPortalSoftwarePdf(kind, id, reference);
      else await downloadStaffSoftwarePdf(kind, id, reference);
    } catch (err) {
      setError(err instanceof Error ? err.message : "The document could not be downloaded.");
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  };

  return (
    <span style={{ display: "inline-flex", flexDirection: "column", gap: 4, alignItems: "flex-start" }}>
      <button type="button" className={className ?? "sw-btn-secondary"} onClick={handle} disabled={busy} aria-busy={busy}>
        {busy ? "Preparing PDF…" : label}
      </button>
      {error ? (
        <span role="alert" style={{ fontSize: "0.78rem", color: "#dc2626", maxWidth: 280 }}>
          {error}
        </span>
      ) : null}
    </span>
  );
}
