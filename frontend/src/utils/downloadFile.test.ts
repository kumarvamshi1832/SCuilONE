import { downloadAuthenticatedFile, filenameFromDisposition, readHeader, sanitizeFilename } from "./downloadFile";

// Local assertion helper (the frontend has no Node typings; the other *.test.ts files do the same).
const assert = {
  equal<T>(actual: T, expected: T, message?: string): void {
    if (actual !== expected) {
      throw new Error(`${message ?? "Assertion failed"}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
    }
  },
};

/** Minimal browser doubles so the download path runs in Node. */
interface FakeLink {
  href: string;
  download: string;
  rel: string;
  clicked: boolean;
  click(): void;
}

const created: string[] = [];
const revoked: string[] = [];
const links: FakeLink[] = [];

(globalThis as any).URL.createObjectURL = (blob: Blob) => {
  const url = `blob:test/${created.length + 1}-${blob.size}`;
  created.push(url);
  return url;
};
(globalThis as any).URL.revokeObjectURL = (url: string) => {
  revoked.push(url);
};
(globalThis as any).document = {
  body: { appendChild: () => undefined, removeChild: () => undefined },
  createElement: (): FakeLink => {
    const link: FakeLink = {
      href: "",
      download: "",
      rel: "",
      clicked: false,
      click() {
        this.clicked = true;
      },
    };
    links.push(link);
    return link;
  },
};
(globalThis as any).window = { setTimeout: (fn: () => void) => fn() };

async function run(): Promise<void> {
  // Content-Disposition parsing
  assert.equal(filenameFromDisposition('attachment; filename="CNT-2026-001.pdf"'), "CNT-2026-001.pdf");
  assert.equal(filenameFromDisposition("attachment; filename=plain.pdf"), "plain.pdf");
  assert.equal(filenameFromDisposition("attachment; filename*=UTF-8''Estimate%20%E2%82%B9.pdf"), "Estimate ₹.pdf");
  assert.equal(filenameFromDisposition(null), null);
  assert.equal(filenameFromDisposition("inline"), null);
  console.log("✓ Test 1: file names are read from Content-Disposition (quoted, bare and RFC 5987 forms)");

  // Sanitising
  assert.equal(sanitizeFilename('..\\evil/name:?*.pdf', "x.pdf"), "_evil_name_.pdf");
  assert.equal(sanitizeFilename("   ", "fallback.pdf"), "fallback.pdf");
  assert.equal(sanitizeFilename("A B  C.pdf", "x.pdf"), "A_B_C.pdf");
  console.log("✓ Test 2: unsafe path characters are removed from the saved file name");

  // Headers: plain object and AxiosHeaders-like object
  assert.equal(readHeader({ "Content-Disposition": "x" }, "content-disposition"), "x");
  assert.equal(readHeader({ get: (k: string) => (k === "content-disposition" ? "y" : undefined) }, "content-disposition"), "y");
  assert.equal(readHeader(undefined, "content-disposition"), null);
  console.log("✓ Test 3: headers are read case-insensitively from plain and Axios header objects");

  // Successful download: blob saved with the server name, object URL revoked
  const pdf = new Blob(["%PDF-1.4 test"], { type: "application/pdf" });
  let requested: { url: string; responseType?: string } | null = null;
  const okClient = {
    get: async (url: string, config?: { responseType?: "blob" }) => {
      requested = { url, responseType: config?.responseType };
      return { data: pdf, headers: { "content-disposition": 'attachment; filename="INV-77.pdf"' } };
    },
  };
  const name = await downloadAuthenticatedFile(okClient as any, "/api/v1/software-invoices/abc/pdf", "fallback.pdf");
  assert.equal(name, "INV-77.pdf");
  assert.equal(requested!.url, "/api/v1/software-invoices/abc/pdf");
  assert.equal(requested!.responseType, "blob", "the request must ask for a blob so the PDF bytes are not corrupted");
  assert.equal(links[0]!.download, "INV-77.pdf");
  assert.equal(links[0]!.clicked, true);
  assert.equal(created.length, 1);
  assert.equal(revoked.length, 1, "the object URL must be revoked");
  assert.equal(revoked[0], created[0]);
  console.log("✓ Test 4: a PDF is requested as a blob, saved under the server's file name and its object URL revoked");

  // Falls back to the supplied name when the header is missing
  const noHeader = { get: async () => ({ data: pdf, headers: {} }) };
  assert.equal(await downloadAuthenticatedFile(noHeader as any, "/x", "CNT-9.pdf"), "CNT-9.pdf");
  console.log("✓ Test 5: the fallback file name is used when the server sends none");

  // Empty body is an error and nothing is saved
  const before = created.length;
  const empty = { get: async () => ({ data: new Blob([]), headers: {} }) };
  let message = "";
  try {
    await downloadAuthenticatedFile(empty as any, "/x", "a.pdf");
  } catch (error) {
    message = (error as Error).message;
  }
  assert.equal(message, "The server returned an empty document.");
  assert.equal(created.length, before, "nothing may be saved for an empty response");
  console.log("✓ Test 6: an empty response is reported and not saved");

  // Error responses: 403 / 404 / JSON detail inside a Blob
  const failing = (status: number, data?: unknown) => ({
    get: async () => {
      throw { response: { status, data } };
    },
  });
  const messageFor = async (client: unknown): Promise<string> => {
    try {
      await downloadAuthenticatedFile(client as any, "/x", "a.pdf");
    } catch (error) {
      return (error as Error).message;
    }
    return "";
  };
  assert.equal(await messageFor(failing(403)), "You do not have permission to download this document.");
  assert.equal(await messageFor(failing(404)), "This document could not be found.");
  assert.equal(await messageFor(failing(429)), "Too many download requests. Please wait a minute and try again.");
  assert.equal(await messageFor(failing(409, new Blob([JSON.stringify({ detail: "Contract is a draft." })]))), "Contract is a draft.");
  assert.equal(await messageFor({ get: async () => { throw new Error("offline"); } }), "Unable to reach the server. Please check your connection and try again.");
  console.log("✓ Test 7: permission, missing, rate-limit, blob-wrapped JSON and network errors become readable messages");

  console.log("All downloadFile unit tests passed.");
}

run().catch((error) => {
  console.error(error);
  throw error;
});
