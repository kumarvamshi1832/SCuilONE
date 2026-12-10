import { FormEvent, useMemo, useRef, useState } from "react";
import { submitPortalInvoicePayment } from "../../services/customerPortalCommercialService";
import type { PortalInvoice } from "../../types/customerPortal";
import { getPortalErrorMessage } from "../../utils/apiError";
import { normalizeAttachmentUrl } from "../../utils/attachmentValidation";

/** Invoice statuses that accept a customer payment (backend: "Sent" or "Partially Paid"). */
export const PAYABLE_INVOICE_STATUSES = ["Sent", "Partially Paid"];

/** Common methods. The backend accepts any text of 1-30 characters. */
const PAYMENT_METHODS = [
  "Bank Transfer",
  "Wire Transfer",
  "UPI",
  "Credit Card",
  "Debit Card",
  "Cheque",
  "Direct Debit",
  "Cash",
];

const money = (value: number | string): number => {
  const n = Number(value);
  return Number.isFinite(n) ? Math.round(n * 100) / 100 : 0;
};

const todayIso = (): string => {
  const d = new Date();
  const month = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${month}-${day}`;
};

/** Amount the customer can still submit: balance due minus payments already waiting for verification. */
export const getSubmittableAmount = (invoice: PortalInvoice): number => {
  const pending = (invoice.payments ?? [])
    .filter((p) => p.status === "Under Verification")
    .reduce((sum, p) => sum + money(p.amount), 0);
  return Math.max(Math.round((money(invoice.balance_due) - pending) * 100) / 100, 0);
};

interface Props {
  invoice: PortalInvoice;
  /** Called with the refreshed invoice returned by the backend after a successful submission. */
  onSubmitted: (invoice: PortalInvoice) => void;
}

/**
 * Lets a customer report a payment against a Sent / Partially Paid invoice. The payment is stored as
 * "Under Verification" until the company confirms it; nothing here marks the invoice as paid.
 */
export default function PortalInvoicePaymentForm({ invoice, onSubmitted }: Props) {
  const submittable = useMemo(() => getSubmittableAmount(invoice), [invoice]);
  const payable = PAYABLE_INVOICE_STATUSES.includes(invoice.status);

  const [open, setOpen] = useState(false);
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState(PAYMENT_METHODS[0] ?? "Bank Transfer");
  const [reference, setReference] = useState("");
  const [paymentDate, setPaymentDate] = useState(todayIso());
  const [proofUrl, setProofUrl] = useState("");
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const busyRef = useRef(false);

  if (!payable) return null;

  const pendingCount = (invoice.payments ?? []).filter((p) => p.status === "Under Verification").length;

  const reset = () => {
    setAmount("");
    setReference("");
    setProofUrl("");
    setNotes("");
    setPaymentDate(todayIso());
    setMethod(PAYMENT_METHODS[0] ?? "Bank Transfer");
  };

  const validate = (): string | null => {
    const value = Number(amount);
    if (!amount.trim() || !Number.isFinite(value) || value <= 0) return "Enter an amount greater than zero.";
    if (!/^\d+(\.\d{1,2})?$/.test(amount.trim())) return "The amount can have at most two decimal places.";
    if (value > submittable + 0.001) {
      return `The amount cannot exceed ${invoice.currency} ${submittable.toFixed(2)}, the part of this invoice that has not been paid or submitted yet.`;
    }
    if (!method.trim() || method.trim().length > 30) return "Choose a payment method (30 characters at most).";
    if (reference.trim().length > 150) return "The transaction reference can have at most 150 characters.";
    if (!paymentDate) return "Choose the payment date.";
    if (paymentDate > todayIso()) return "The payment date cannot be in the future.";
    if (invoice.issue_date && paymentDate < invoice.issue_date) return "The payment date cannot be before the invoice issue date.";
    if (proofUrl.trim()) {
      if (!normalizeAttachmentUrl(proofUrl)) return "Enter a valid http(s) link to your proof of payment, without a username or password.";
      if (proofUrl.trim().length > 500) return "The proof link can have at most 500 characters.";
    }
    if (notes.length > 2000) return "Notes can have at most 2,000 characters.";
    return null;
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (busyRef.current) return;
    setSuccess(null);
    const problem = validate();
    if (problem) {
      setError(problem);
      return;
    }
    busyRef.current = true;
    setBusy(true);
    setError(null);
    try {
      const updated = await submitPortalInvoicePayment(invoice.id, {
        amount: Math.round(Number(amount) * 100) / 100,
        payment_method: method.trim(),
        transaction_reference: reference.trim() || null,
        payment_date: paymentDate,
        notes: notes.trim() || null,
        proof_document_url: proofUrl.trim() ? normalizeAttachmentUrl(proofUrl) : null,
      });
      setSuccess("Payment submitted. It will show as Under Verification until the company confirms it.");
      reset();
      setOpen(false);
      onSubmitted(updated);
    } catch (err) {
      setError(getPortalErrorMessage(err, "Your payment could not be submitted. Please try again."));
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  };

  return (
    <div
      style={{
        border: "1px solid var(--cp-border)",
        background: "var(--cp-surface-2)",
        borderRadius: 8,
        padding: 14,
        marginBottom: 20,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
        <div>
          <h3 style={{ fontSize: "0.95rem", fontWeight: 700, margin: 0 }}>Pay this invoice</h3>
          <div style={{ fontSize: "0.8125rem", color: "var(--cp-text-muted)", marginTop: 2 }}>
            {submittable > 0
              ? `You can report up to ${invoice.currency} ${submittable.toFixed(2)}.`
              : "The full balance has already been paid or submitted for verification."}
            {pendingCount > 0 ? ` ${pendingCount} payment${pendingCount > 1 ? "s are" : " is"} waiting for verification.` : ""}
          </div>
        </div>
        {submittable > 0 && (
          <button
            type="button"
            className="btn-primary"
            onClick={() => {
              setOpen((v) => !v);
              setError(null);
              setSuccess(null);
              if (!open && !amount) setAmount(submittable.toFixed(2));
            }}
            aria-expanded={open}
          >
            {open ? "Cancel" : "Submit a payment"}
          </button>
        )}
      </div>

      {success && (
        <div role="status" style={{ marginTop: 10, fontSize: "0.8125rem", color: "#15803d", fontWeight: 600 }}>
          {success}
        </div>
      )}

      {open && (
        <form onSubmit={handleSubmit} noValidate style={{ marginTop: 14 }}>
          <p style={{ fontSize: "0.8125rem", color: "var(--cp-text-muted)", margin: "0 0 12px" }}>
            Pay the company using your bank or card, then enter the details here so they can confirm it. Submitting does not move
            money by itself.
          </p>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12 }}>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="inv-pay-amount">Amount ({invoice.currency}) *</label>
              <input
                id="inv-pay-amount"
                type="number"
                inputMode="decimal"
                min="0.01"
                step="0.01"
                value={amount}
                onChange={(e) => {
                  setAmount(e.target.value);
                  setError(null);
                }}
                disabled={busy}
                required
              />
            </div>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="inv-pay-method">Payment method *</label>
              <select
                id="inv-pay-method"
                className="cp-select"
                value={method}
                onChange={(e) => setMethod(e.target.value)}
                disabled={busy}
                style={{ width: "100%" }}
              >
                {PAYMENT_METHODS.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="inv-pay-date">Payment date *</label>
              <input
                id="inv-pay-date"
                type="date"
                value={paymentDate}
                min={invoice.issue_date || undefined}
                max={todayIso()}
                onChange={(e) => {
                  setPaymentDate(e.target.value);
                  setError(null);
                }}
                disabled={busy}
                required
              />
            </div>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="inv-pay-ref">Transaction reference</label>
              <input
                id="inv-pay-ref"
                type="text"
                maxLength={150}
                placeholder="e.g. bank UTR or transaction ID"
                value={reference}
                onChange={(e) => {
                  setReference(e.target.value);
                  setError(null);
                }}
                disabled={busy}
              />
            </div>
          </div>

          <div className="form-group" style={{ marginTop: 12, marginBottom: 0 }}>
            <label htmlFor="inv-pay-proof">Link to proof of payment (optional)</label>
            <input
              id="inv-pay-proof"
              type="url"
              maxLength={500}
              placeholder="https://… (receipt or screenshot you have uploaded somewhere)"
              value={proofUrl}
              onChange={(e) => {
                setProofUrl(e.target.value);
                setError(null);
              }}
              disabled={busy}
            />
          </div>

          <div className="form-group" style={{ marginTop: 12, marginBottom: 0 }}>
            <label htmlFor="inv-pay-notes">Notes (optional)</label>
            <textarea
              id="inv-pay-notes"
              rows={2}
              maxLength={2000}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              disabled={busy}
            />
          </div>

          {error && (
            <div role="alert" style={{ marginTop: 10, fontSize: "0.8125rem", color: "#dc2626", fontWeight: 600 }}>
              {error}
            </div>
          )}

          <div style={{ marginTop: 14, display: "flex", gap: 8 }}>
            <button type="submit" className="btn-primary" disabled={busy}>
              {busy ? "Submitting…" : "Submit payment for verification"}
            </button>
            <button type="button" className="btn-secondary" onClick={() => setOpen(false)} disabled={busy}>
              Cancel
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
