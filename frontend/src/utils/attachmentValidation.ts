/**
 * Client-side validation for URL-based attachments. The backend accepts a file name (1-255 characters), a URL (at least
 * one character), an optional MIME type (up to 120 characters) and an optional non-negative size in bytes. The browser adds
 * stricter, user-friendly checks (http/https only, no credentials in the URL) so a mistyped link is caught before it is stored.
 */

export interface AttachmentDraft {
  name: string;
  url: string;
  mime: string;
  size: string;
}

export type AttachmentErrors = Partial<Record<keyof AttachmentDraft, string>>;

const MIME = /^[a-z0-9][a-z0-9!#$&^_.+-]*\/[a-z0-9][a-z0-9!#$&^_.+-]*$/i;

/** Registered top-level media types (IANA). The backend stores any text up to 120 characters; this keeps typos out. */
export const SUPPORTED_MIME_TOP_LEVEL = ["application", "audio", "font", "image", "message", "model", "multipart", "text", "video"] as const;

/** Suggestions shown in the type field. Any valid type with a supported top level is also accepted. */
export const COMMON_MIME_TYPES = [
  "application/pdf",
  "application/msword",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/vnd.ms-excel",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "application/vnd.ms-powerpoint",
  "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  "application/zip",
  "application/json",
  "text/plain",
  "text/csv",
  "image/png",
  "image/jpeg",
  "image/svg+xml",
  "video/mp4",
] as const;

/** The backend column is a 32-bit integer, although its schema accepts any non-negative whole number. */
export const MAX_ATTACHMENT_BYTES = 2_147_483_647;

/** Returns the normalised URL when it is a plain http(s) link without embedded credentials, otherwise null. */
export function normalizeAttachmentUrl(value: string): string | null {
  const trimmed = value.trim();
  if (!trimmed) return null;
  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    return null;
  }
  if (parsed.protocol !== "https:" && parsed.protocol !== "http:") return null;
  if (!parsed.hostname) return null;
  if (parsed.username || parsed.password) return null;
  return parsed.toString();
}

export function validateAttachment(draft: AttachmentDraft): AttachmentErrors {
  const errors: AttachmentErrors = {};
  const name = draft.name.trim();
  if (!name) errors.name = "Enter a file name.";
  else if (name.length > 255) errors.name = "The file name can have at most 255 characters.";

  if (!draft.url.trim()) errors.url = "Enter the file link.";
  else if (!normalizeAttachmentUrl(draft.url)) errors.url = "Enter a valid http(s) link without a username or password.";

  const mime = draft.mime.trim();
  if (mime) {
    const top = mime.split("/")[0]?.toLowerCase() ?? "";
    if (mime.length > 120 || !MIME.test(mime)) errors.mime = "Use a type like application/pdf.";
    else if (!(SUPPORTED_MIME_TOP_LEVEL as readonly string[]).includes(top)) errors.mime = `"${top}" is not a recognised content type family (for example application, image, text or video).`;
  }

  const size = draft.size.trim();
  if (size) {
    const value = Number(size);
    if (!Number.isInteger(value) || value < 0) errors.size = "The size must be a whole number of bytes (0 or more).";
    else if (value > MAX_ATTACHMENT_BYTES) errors.size = "The size is too large to store (the limit is 2,147,483,647 bytes, about 2 GB).";
  }
  return errors;
}

export const hasAttachmentErrors = (errors: AttachmentErrors): boolean => Object.keys(errors).length > 0;
