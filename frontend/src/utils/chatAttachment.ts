import { CHAT_ATTACHMENT_MAX_BYTES } from "../types/customerChat";

/**
 * Client-side checks for chat file uploads. They mirror backend/app/routes/customer_chat.py
 * (extension AND content type must be allowed, non-empty, at most 10 MB) so obvious problems are
 * reported before a request is sent. The backend stays the authority.
 */

const MIME_BY_EXTENSION: Record<string, string[]> = {
  ".jpg": ["image/jpeg", "image/jpg"],
  ".jpeg": ["image/jpeg", "image/jpg"],
  ".png": ["image/png"],
  ".webp": ["image/webp"],
  ".gif": ["image/gif"],
  ".pdf": ["application/pdf"],
  ".doc": ["application/msword"],
  ".docx": ["application/vnd.openxmlformats-officedocument.wordprocessingml.document"],
  ".xls": ["application/vnd.ms-excel"],
  ".xlsx": ["application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"],
  ".txt": ["text/plain"],
  ".csv": ["text/csv"],
};

const ALLOWED_MIME_TYPES = new Set(Object.values(MIME_BY_EXTENSION).flat());

/** Value for the file input `accept` attribute. */
export const CHAT_ATTACHMENT_ACCEPT = Object.keys(MIME_BY_EXTENSION).join(",");

export const CHAT_ATTACHMENT_HELP =
  "Images (JPG, PNG, WebP, GIF) and documents (PDF, DOC, DOCX, XLS, XLSX, TXT, CSV), up to 10 MB.";

export const formatChatFileSize = (bytes: number): string => {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
};

/** Returns an error message, or null when the file can be sent. */
export function validateChatAttachment(file: File | null | undefined): string | null {
  if (!file) return "Choose a file to send.";
  const dot = file.name.lastIndexOf(".");
  const extension = dot >= 0 ? file.name.slice(dot).toLowerCase() : "";
  if (!(extension in MIME_BY_EXTENSION)) {
    return `Unsupported file extension "${extension || "none"}". ${CHAT_ATTACHMENT_HELP}`;
  }
  // The backend checks extension and content type independently, so each is checked on its own.
  const mime = (file.type || "").toLowerCase().split(";")[0]?.trim() ?? "";
  if (!mime) return "The file type could not be detected. Choose a different file.";
  if (!ALLOWED_MIME_TYPES.has(mime)) return `Unsupported file type "${file.type}". ${CHAT_ATTACHMENT_HELP}`;
  if (file.size === 0) return "The selected file is empty.";
  if (file.size > CHAT_ATTACHMENT_MAX_BYTES) {
    return `File is too large (${formatChatFileSize(file.size)}). The maximum size is 10 MB.`;
  }
  return null;
}
