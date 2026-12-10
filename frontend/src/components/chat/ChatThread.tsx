import { useEffect, useRef, useState } from "react";
import type { ChangeEvent, KeyboardEvent } from "react";
import type { ChatMessage } from "../../types/customerChat";
import { CHAT_ATTACHMENT_CAPTION_MAX_LENGTH, CHAT_MESSAGE_MAX_LENGTH } from "../../types/customerChat";
import { normalizeAttachmentUrl } from "../../utils/attachmentValidation";
import {
  CHAT_ATTACHMENT_ACCEPT,
  CHAT_ATTACHMENT_HELP,
  formatChatFileSize,
  validateChatAttachment,
} from "../../utils/chatAttachment";
import { dayKey, formatDayLabel, formatMessageDateTime } from "../../utils/messageTime";
import "./ChatThread.css";

export type ChatPerspective = "staff" | "customer";

interface ChatThreadProps {
  messages: ChatMessage[];
  /** Whose screen this is. Messages written by the viewer's own side are aligned right. */
  perspective: ChatPerspective;
  /** Label above each bubble. */
  senderLabel: (message: ChatMessage) => string;
  /** Marks a bubble as written by the viewer themself. */
  isOwn: (message: ChatMessage) => boolean;
  emptyText?: string;
}

/** Image preview / file download link for a message that carries an attachment. Only http(s) links are rendered. */
function MessageAttachment({ message }: { message: ChatMessage }) {
  const attachment = message.attachment;
  if (!attachment) return null;
  const href = normalizeAttachmentUrl(attachment.url);
  const name = attachment.name || "Attachment";
  const size = typeof attachment.size_bytes === "number" ? formatChatFileSize(attachment.size_bytes) : null;
  if (!href) {
    return <p className="chat-attachment-unavailable">{name} (link unavailable)</p>;
  }
  const isImage = message.message_type === "image" || (attachment.mime_type ?? "").startsWith("image/");
  if (isImage) {
    return (
      <a className="chat-attachment-image-link" href={href} target="_blank" rel="noopener noreferrer" aria-label={`Open image ${name}`}>
        <img className="chat-attachment-image" src={href} alt={name} loading="lazy" />
        <span className="chat-attachment-caption-line">{name}{size ? ` · ${size}` : ""}</span>
      </a>
    );
  }
  return (
    <a className="chat-attachment-file" href={href} target="_blank" rel="noopener noreferrer" aria-label={`Download ${name}`}>
      <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
        <polyline points="14 2 14 8 20 8" />
      </svg>
      <span className="chat-attachment-file-meta">
        <span className="chat-attachment-file-name">{name}</span>
        {size && <span className="chat-attachment-file-size">{size}</span>}
      </span>
    </a>
  );
}

/** Read-only map link for a shared location message. */
function MessageLocation({ message }: { message: ChatMessage }) {
  const location = message.location;
  if (!location) return null;
  const href = normalizeAttachmentUrl(location.maps_url);
  const label = location.label || `${location.latitude}, ${location.longitude}`;
  return href ? (
    <a className="chat-attachment-file" href={href} target="_blank" rel="noopener noreferrer">
      <span className="chat-attachment-file-meta">
        <span className="chat-attachment-file-name">Shared location</span>
        <span className="chat-attachment-file-size">{label}</span>
      </span>
    </a>
  ) : (
    <p className="chat-attachment-unavailable">Shared location: {label}</p>
  );
}

/** Scrollable message list with day dividers. Sticks to the bottom unless the reader scrolled up. */
export function ChatThread({ messages, perspective, senderLabel, isOwn, emptyText }: ChatThreadProps) {
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const stickToBottom = useRef(true);
  const lastCount = useRef(0);

  const onScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
  };

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    // First render of a conversation, or a new message while the reader is at the bottom.
    if (lastCount.current === 0 || stickToBottom.current) {
      el.scrollTop = el.scrollHeight;
    }
    lastCount.current = messages.length;
  }, [messages]);

  let previousDay = "";
  return (
    <div className="chat-thread" ref={scrollRef} onScroll={onScroll} role="log" aria-live="polite" aria-label="Messages">
      {messages.length === 0 && <p className="chat-thread-empty">{emptyText ?? "No messages yet."}</p>}
      {messages.map((message) => {
        const day = dayKey(message.created_at);
        const showDay = day !== previousDay;
        previousDay = day;
        const own = isOwn(message);
        const fromCustomer = message.sender_type === "Customer";
        const side = (perspective === "staff" ? !fromCustomer : fromCustomer) ? "right" : "left";
        return (
          <div key={message.id}>
            {showDay && <div className="chat-day-divider"><span>{formatDayLabel(message.created_at)}</span></div>}
            <div className={`chat-row ${side}`}>
              <div className={`chat-bubble ${fromCustomer ? "customer" : "staff"} ${own ? "own" : ""}`}>
                <div className="chat-bubble-meta">
                  <span className="chat-bubble-sender">{senderLabel(message)}</span>
                  <span className={`chat-role-tag ${fromCustomer ? "customer" : "staff"}`}>
                    {fromCustomer ? "Customer" : "Staff"}
                  </span>
                </div>
                <MessageAttachment message={message} />
                <MessageLocation message={message} />
                {message.content && <p className="chat-bubble-text">{message.content}</p>}
                <time className="chat-bubble-time" dateTime={message.created_at}>
                  {formatMessageDateTime(message.created_at)}
                </time>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

interface ChatComposerProps {
  onSend: (content: string) => Promise<void>;
  /** When provided, a file can be attached and sent (with the typed text as caption). Must throw an Error with a readable message on failure. */
  onSendAttachment?: (file: File, caption: string) => Promise<void>;
  /** When set the composer is locked and this text explains why. */
  disabledReason?: string | null;
  placeholder?: string;
}

/** Message box. Enter sends, Shift+Enter inserts a new line. The draft is kept when sending fails. */
export function ChatComposer({ onSend, onSendAttachment, disabledReason, placeholder }: ChatComposerProps) {
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const sendingRef = useRef(false);

  const trimmed = text.trim();
  const locked = Boolean(disabledReason);
  const tooLong = text.length > (file ? CHAT_ATTACHMENT_CAPTION_MAX_LENGTH : CHAT_MESSAGE_MAX_LENGTH);
  const maxLength = file ? CHAT_ATTACHMENT_CAPTION_MAX_LENGTH : CHAT_MESSAGE_MAX_LENGTH;
  const canSend = file ? !tooLong : Boolean(trimmed) && !tooLong;

  const clearFile = () => {
    setFile(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const onFileChosen = (event: ChangeEvent<HTMLInputElement>) => {
    const chosen = event.target.files?.[0] ?? null;
    if (!chosen) return;
    const problem = validateChatAttachment(chosen);
    if (problem) {
      setError(problem);
      clearFile();
      return;
    }
    setError(null);
    setFile(chosen);
  };

  const submit = async () => {
    if (sendingRef.current || locked || !canSend) return;
    sendingRef.current = true;
    setSending(true);
    setError(null);
    try {
      if (file) {
        if (!onSendAttachment) throw new Error("Attachments are not available here.");
        await onSendAttachment(file, trimmed);
        clearFile();
      } else {
        await onSend(trimmed);
      }
      setText("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "The message could not be sent.");
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void submit();
    }
  };

  return (
    <div className="chat-composer">
      {locked && <div className="chat-composer-locked" role="status">{disabledReason}</div>}
      {error && <div className="chat-composer-error" role="alert">{error}</div>}
      {file && (
        <div className="chat-composer-file" role="status">
          <span className="chat-composer-file-name">{file.name}</span>
          <span className="chat-composer-file-size">{formatChatFileSize(file.size)}</span>
          <button type="button" className="chat-composer-file-remove" onClick={clearFile} disabled={sending} aria-label="Remove attachment">
            Remove
          </button>
        </div>
      )}
      <div className="chat-composer-row">
        {onSendAttachment && (
          <>
            <input
              ref={fileInputRef}
              type="file"
              className="chat-composer-file-input"
              accept={CHAT_ATTACHMENT_ACCEPT}
              onChange={onFileChosen}
              disabled={locked || sending}
              aria-label="Attach a file"
              tabIndex={-1}
            />
            <button
              type="button"
              className="chat-attach-btn"
              onClick={() => fileInputRef.current?.click()}
              disabled={locked || sending}
              title={CHAT_ATTACHMENT_HELP}
              aria-label={`Attach a file. ${CHAT_ATTACHMENT_HELP}`}
            >
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
              </svg>
            </button>
          </>
        )}
        <textarea
          className="chat-composer-input"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={onKeyDown}
          rows={2}
          placeholder={
            locked
              ? "Messaging is unavailable"
              : file
              ? "Add a caption (optional)…"
              : placeholder ?? "Write a message…  (Enter to send, Shift+Enter for a new line)"
          }
          disabled={locked || sending}
          aria-label="Message"
        />
        <button
          type="button"
          className="chat-send-btn"
          onClick={() => void submit()}
          disabled={locked || sending || !canSend}
        >
          {sending ? "Sending…" : "Send"}
        </button>
      </div>
      {tooLong && (
        <div className="chat-composer-error" role="alert">
          {file ? "Captions" : "Messages"} can be at most {maxLength.toLocaleString()} characters ({text.length.toLocaleString()} entered).
        </div>
      )}
    </div>
  );
}
