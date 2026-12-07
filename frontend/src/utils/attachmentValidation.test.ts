import { hasAttachmentErrors, normalizeAttachmentUrl, validateAttachment } from "./attachmentValidation";

// Local assertion helper (the frontend has no Node typings; the other *.test.ts files do the same).
const assert = {
  equal<T>(actual: T, expected: T, message?: string): void {
    if (actual !== expected) throw new Error(`${message ?? "Assertion failed"}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
  },
};

function run(): void {
  assert.equal(normalizeAttachmentUrl("https://files.example.com/spec.pdf"), "https://files.example.com/spec.pdf");
  assert.equal(normalizeAttachmentUrl("  http://example.com/a b.pdf "), "http://example.com/a%20b.pdf");
  assert.equal(normalizeAttachmentUrl("javascript:alert(1)"), null, "script URLs must be refused");
  assert.equal(normalizeAttachmentUrl("ftp://example.com/x"), null);
  assert.equal(normalizeAttachmentUrl("https://user:secret@example.com/x"), null, "credentials in a link must be refused");
  assert.equal(normalizeAttachmentUrl("not a url"), null);
  assert.equal(normalizeAttachmentUrl(""), null);
  console.log("✓ Test 1: only plain http(s) links without credentials are accepted");

  const ok = { name: "Spec.pdf", url: "https://example.com/spec.pdf", mime: "application/pdf", size: "1024" };
  assert.equal(hasAttachmentErrors(validateAttachment(ok)), false);
  assert.equal(hasAttachmentErrors(validateAttachment({ ...ok, mime: "", size: "" })), false, "type and size are optional");
  console.log("✓ Test 2: a complete attachment passes and type/size are optional");

  assert.equal(validateAttachment({ ...ok, name: "   " }).name, "Enter a file name.");
  assert.equal(validateAttachment({ ...ok, name: "x".repeat(256) }).name, "The file name can have at most 255 characters.");
  assert.equal(validateAttachment({ ...ok, url: "" }).url, "Enter the file link.");
  assert.equal(validateAttachment({ ...ok, url: "ftp://x.y/z" }).url, "Enter a valid http(s) link without a username or password.");
  assert.equal(validateAttachment({ ...ok, mime: "pdf" }).mime, "Use a type like application/pdf.");
  assert.equal(validateAttachment({ ...ok, size: "-1" }).size, "The size must be a whole number of bytes (0 or more).");
  assert.equal(validateAttachment({ ...ok, size: "1.5" }).size, "The size must be a whole number of bytes (0 or more).");
  assert.equal(validateAttachment({ ...ok, size: "0" }).size, undefined, "zero bytes is allowed by the backend (ge=0)");
  assert.equal(validateAttachment({ ...ok, size: "2147483647" }).size, undefined, "the largest value the 32-bit column can hold");
  assert.equal(
    validateAttachment({ ...ok, size: "2147483648" }).size,
    "The size is too large to store (the limit is 2,147,483,647 bytes, about 2 GB).",
    "one byte more would overflow the backend integer column"
  );
  assert.equal(hasAttachmentErrors(validateAttachment({ ...ok, mime: "image/svg+xml" })), false);
  assert.equal(hasAttachmentErrors(validateAttachment({ ...ok, mime: "application/vnd.ms-excel" })), false);
  assert.equal(
    validateAttachment({ ...ok, mime: "document/pdf" }).mime,
    '"document" is not a recognised content type family (for example application, image, text or video).'
  );
  assert.equal(validateAttachment({ ...ok, mime: "x".repeat(121) + "/y" }).mime, "Use a type like application/pdf.");
  console.log("✓ Test 3: each invalid field reports its own message, matching the backend limits");

  console.log("All attachmentValidation unit tests passed.");
}

run();
