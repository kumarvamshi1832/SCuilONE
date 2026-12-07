import { useState } from "react";
import { COMMON_MIME_TYPES, hasAttachmentErrors, normalizeAttachmentUrl, validateAttachment, type AttachmentDraft } from "../../utils/attachmentValidation";
import { Notice, blankToNull, formatDateTime, useAction } from "./lifecycleShared";

export interface AttachmentPayload {
  file_name: string;
  file_url: string;
  mime_type: string | null;
  file_size: number | null;
  is_customer_visible: boolean;
}

/** One attachment the server accepted during this visit (taken from the API response, never invented). */
export interface SubmittedAttachment {
  id: string;
  fileName: string;
  fileUrl: string;
  customerVisible: boolean;
  /** e.g. "Revision v3" or "Task: Build login" - where it was attached. */
  context: string;
  /** Content type and size exactly as submitted (the server stores them but does not echo them back). */
  mimeType: string | null;
  fileSize: number | null;
  /**
   * When it was saved. "server" means the API returned the time; "device" means the API returned none, so this is the moment
   * this browser received the confirmation.
   */
  submittedAt: string;
  submittedAtSource: "server" | "device";
}

interface AttachmentFormProps {
  /** Sends the attachment through the existing endpoint; must reject on failure so the error is shown here. */
  onSubmit: (payload: AttachmentPayload) => Promise<void>;
  /** Initial value of the "visible to the customer" switch (requirements: true, tasks: false, matching the backend defaults). */
  defaultCustomerVisible: boolean;
  idPrefix: string;
  submitLabel?: string;
}

const EMPTY: AttachmentDraft = { name: "", url: "", mime: "", size: "" };

/**
 * Shared "attach a file by link" form. The backend stores a name, a link and optional metadata - it does not receive file
 * contents - so the form says so, validates each field and blocks double submission.
 */
export default function AttachmentForm({ onSubmit, defaultCustomerVisible, idPrefix, submitLabel = "Add attachment" }: AttachmentFormProps) {
  const [draft, setDraft] = useState<AttachmentDraft>(EMPTY);
  const [visible, setVisible] = useState(defaultCustomerVisible);
  const [touched, setTouched] = useState(false);
  const action = useAction();

  const errors = validateAttachment(draft);
  const show = (field: keyof AttachmentDraft): string | undefined => (touched ? errors[field] : undefined);
  const set = (field: keyof AttachmentDraft, value: string) => setDraft((current) => ({ ...current, [field]: value }));

  const submit = () => {
    setTouched(true);
    if (hasAttachmentErrors(errors)) return;
    void action.run(
      () =>
        onSubmit({
          file_name: draft.name.trim(),
          file_url: normalizeAttachmentUrl(draft.url) ?? draft.url.trim(),
          mime_type: blankToNull(draft.mime),
          file_size: draft.size.trim() === "" ? null : Number(draft.size),
          is_customer_visible: visible,
        }),
      () => {
        setDraft(EMPTY);
        setTouched(false);
        setVisible(defaultCustomerVisible);
      }
    );
  };

  const field = (name: keyof AttachmentDraft, label: string, props: Record<string, string | number | undefined> = {}) => (
    <div className="sw-form-group">
      <label htmlFor={`${idPrefix}-${name}`}>{label}</label>
      <input
        id={`${idPrefix}-${name}`}
        className="sw-form-input"
        value={draft[name]}
        onChange={(event) => set(name, event.target.value)}
        aria-invalid={show(name) ? true : undefined}
        aria-describedby={show(name) ? `${idPrefix}-${name}-error` : undefined}
        {...props}
      />
      {show(name) ? (
        <span id={`${idPrefix}-${name}-error`} className="swl-field-error" role="alert">
          {show(name)}
        </span>
      ) : null}
    </div>
  );

  return (
    <form
      noValidate
      className="swl-attachment-form"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <Notice>
        Attachments are saved as a link plus its details. The file itself is not uploaded here, so host the file first and paste its link.
      </Notice>
      <div className="sw-form-row">
        {field("name", "File name *", { maxLength: 255 })}
        {field("url", "File link * (https://…)", { type: "url", inputMode: "url", autoComplete: "off" })}
      </div>
      <div className="sw-form-row">
        {field("mime", "Content type (optional)", { maxLength: 120, placeholder: "application/pdf", list: `${idPrefix}-mime-list` })}
        {field("size", "Size in bytes (optional)", { type: "number", min: 0, step: 1, max: 2147483647 })}
      </div>
      <datalist id={`${idPrefix}-mime-list`}>
        {COMMON_MIME_TYPES.map((type) => (
          <option key={type} value={type} />
        ))}
      </datalist>
      <label className="swl-checkbox">
        <input type="checkbox" checked={visible} onChange={(event) => setVisible(event.target.checked)} />
        <span>Visible to the customer in their portal</span>
      </label>
      {action.error ? <Notice tone="warn">{action.error}</Notice> : null}
      <div className="swl-toolbar" style={{ marginTop: 10 }}>
        <button type="submit" className="sw-btn-primary" disabled={action.busy}>
          {action.busy ? "Saving…" : submitLabel}
        </button>
      </div>
    </form>
  );
}

/** Attachments accepted by the server during this visit, clearly separated from anything stored earlier. */
export function SubmittedAttachmentList({ items }: { items: SubmittedAttachment[] }) {
  return (
    <div className="swl-submitted">
      <h4>Added during this visit</h4>
      <p className="swl-muted">
        Only the link and its details are stored; the file itself is not uploaded or checked. The current API cannot list attachments saved
        earlier, so only the ones the server confirmed during this visit appear here, and they are not reloaded after you leave this screen.
      </p>
      {items.length === 0 ? (
        <p className="swl-muted">Nothing added yet.</p>
      ) : (
        <ul className="swl-attachment-cards">
          {items.map((item) => (
            <li key={item.id}>
              <div style={{ minWidth: 0 }}>
                <a href={item.fileUrl} target="_blank" rel="noopener noreferrer">
                  {item.fileName}
                </a>
                <div className="swl-muted">
                  {item.context}
                  {item.mimeType ? ` · ${item.mimeType}` : ""}
                  {item.fileSize !== null ? ` · ${item.fileSize.toLocaleString("en-IN")} bytes` : ""}
                </div>
                <div className="swl-muted">
                  {item.submittedAtSource === "server"
                    ? `Saved ${formatDateTime(item.submittedAt)} (server time)`
                    : `Confirmed ${formatDateTime(item.submittedAt)} on this device (the server returned no time)`}
                </div>
              </div>
              <div className="swl-attachment-tags">
                <span className={`sw-badge ${item.customerVisible ? "swl-tone-info" : "swl-tone-neutral"}`}>
                  {item.customerVisible ? "Visible to the customer" : "Internal only"}
                </span>
                <span className="sw-badge swl-tone-good">Link saved</span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
