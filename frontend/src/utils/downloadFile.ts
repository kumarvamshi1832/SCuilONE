/**
 * Authenticated file download helpers.
 *
 * Protected PDF endpoints need the Authorization header, so they cannot be opened with a plain link. The file is
 * fetched as a Blob through the same axios client that carries the token, then saved through a temporary object URL
 * which is revoked afterwards so the browser can release the memory.
 */

/** The minimal slice of an axios client this helper needs (lets both the staff and the portal client be passed). */
export interface BlobFetcher {
  get<T = unknown>(url: string, config?: { responseType?: "blob" }): Promise<{ data: T; headers?: unknown; status?: number }>;
}

/** Characters that are illegal or unsafe in file names on common operating systems. */
const UNSAFE_FILENAME = /[\\/:*?"<>|\u0000-\u001f]+/g;

export function sanitizeFilename(name: string, fallback: string): string {
  const cleaned = name.trim().replace(UNSAFE_FILENAME, "_").replace(/\s+/g, "_").replace(/^\.+/, "");
  // A name made only of replaced characters ("_", "___") carries no information, so use the fallback instead.
  return /[^_]/.test(cleaned) ? cleaned.slice(0, 150) : fallback;
}

/**
 * Reads the file name from a `Content-Disposition` header value, supporting `filename*=UTF-8''...` and
 * `filename="..."`. Returns null when the header does not carry one.
 */
export function filenameFromDisposition(disposition: string | null | undefined): string | null {
  if (!disposition) return null;
  const extended = /filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)/.exec(disposition);
  if (extended && extended[1]) {
    try {
      return decodeURIComponent(extended[1].trim());
    } catch {
      // fall through to the plain form
    }
  }
  const quoted = /filename\s*=\s*"([^"]+)"/.exec(disposition);
  if (quoted && quoted[1]) return quoted[1].trim();
  const bare = /filename\s*=\s*([^;]+)/.exec(disposition);
  return bare && bare[1] ? bare[1].trim() : null;
}

/** Axios exposes headers either as a plain object or an AxiosHeaders instance with `get`. */
export function readHeader(headers: unknown, name: string): string | null {
  if (!headers || typeof headers !== "object") return null;
  const anyHeaders = headers as { get?: (key: string) => unknown } & Record<string, unknown>;
  if (typeof anyHeaders.get === "function") {
    const value = anyHeaders.get(name);
    if (typeof value === "string") return value;
  }
  const wanted = name.toLowerCase();
  for (const key of Object.keys(anyHeaders)) {
    if (key.toLowerCase() === wanted) {
      const value = anyHeaders[key];
      return typeof value === "string" ? value : null;
    }
  }
  return null;
}

/** Saves a Blob in the browser under `filename`. The object URL is always revoked. */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  try {
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.rel = "noopener";
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  } finally {
    // Revoke on the next tick so the download has started before the URL disappears.
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  }
}

/** A failed download of a blob request returns the JSON error body as a Blob; turn it back into a message. */
export async function readBlobError(error: unknown, fallback: string): Promise<string> {
  const response = (error as { response?: { status?: number; data?: unknown } } | null)?.response;
  if (!response) return "Unable to reach the server. Please check your connection and try again.";
  if (response.status === 403) return "You do not have permission to download this document.";
  if (response.status === 404) return "This document could not be found.";
  if (response.status === 429) return "Too many download requests. Please wait a minute and try again.";
  const data = response.data;
  if (typeof Blob !== "undefined" && data instanceof Blob) {
    try {
      const parsed = JSON.parse(await data.text()) as { detail?: unknown };
      if (typeof parsed.detail === "string" && parsed.detail.trim()) return parsed.detail;
    } catch {
      // not JSON; use the fallback below
    }
  }
  return fallback;
}

/**
 * Downloads `url` through `client` and saves it. `fallbackName` is used when the server sends no usable file name.
 * Rejects with an Error whose message is safe to show to the user.
 */
export async function downloadAuthenticatedFile(client: BlobFetcher, url: string, fallbackName: string): Promise<string> {
  let response: Awaited<ReturnType<BlobFetcher["get"]>>;
  try {
    response = await client.get<Blob>(url, { responseType: "blob" });
  } catch (error) {
    throw new Error(await readBlobError(error, "The document could not be downloaded."));
  }
  const blob = response.data as Blob;
  if (!(blob instanceof Blob) || blob.size === 0) {
    throw new Error("The server returned an empty document.");
  }
  const fromServer = filenameFromDisposition(readHeader(response.headers, "content-disposition"));
  const filename = sanitizeFilename(fromServer ?? fallbackName, fallbackName);
  saveBlob(blob, filename);
  return filename;
}
