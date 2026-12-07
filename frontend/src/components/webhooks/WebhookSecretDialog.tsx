import { useState } from "react";
import { Dialog, Notice } from "../software-delivery/lifecycleShared";

export interface SecretValue {
  label: string;
  value: string;
}

interface Props {
  title: string;
  values: SecretValue[];
  note?: string;
  onClose: () => void;
}

/**
 * Shows a freshly issued secret. The server returns it only in this response, so the value lives in component state
 * until the dialog closes and is never stored in the browser.
 */
export default function WebhookSecretDialog({ title, values, note, onClose }: Props) {
  const [copied, setCopied] = useState<string | null>(null);
  const [copyFailed, setCopyFailed] = useState(false);

  const copy = async (item: SecretValue) => {
    try {
      await navigator.clipboard.writeText(item.value);
      setCopied(item.label);
      setCopyFailed(false);
    } catch {
      setCopyFailed(true);
    }
  };

  return (
    <Dialog title={title} submitLabel="I have saved it" cancelLabel="Close" onClose={onClose} onSubmit={onClose} wide>
      <Notice tone="warn">Copy this now. It is shown only once and cannot be retrieved later.</Notice>
      {values.map((item, index) => (
        <div key={item.label} className="sw-form-group">
          <label htmlFor={`secret-${index}`}>{item.label}</label>
          <div className="swg-secret-row">
            <input id={`secret-${index}`} className="sw-form-input" readOnly value={item.value} onFocus={(e) => e.target.select()} />
            <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => void copy(item)}>
              {copied === item.label ? "Copied" : "Copy"}
            </button>
          </div>
        </div>
      ))}
      {copyFailed && <span className="swl-field-error" role="alert">Copying is blocked by the browser. Select the text and copy it manually.</span>}
      {note && <p className="swl-muted">{note}</p>}
    </Dialog>
  );
}
