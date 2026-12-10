import { useState } from "react";
import { verifySoftwareInvoicePayment } from "../../services/softwareInvoiceService";
import type { SoftwareInvoice } from "../../types/softwareInvoice";
import { Dialog, Notice, blankToNull, formatMoney, useAction } from "./lifecycleShared";
import "../../pages/software/SoftwareLifecycle.css";

/** The payment under review, in the fields both the pending queue and an invoice's payment list share. */
export interface PaymentUnderReview {
  invoiceId: string;
  invoiceNumber: string;
  paymentId: string;
  currency: string;
  amount: number;
  paymentMethod: string;
  transactionReference?: string | null;
  paymentDate: string;
  proofDocumentUrl?: string | null;
  customerNotes?: string | null;
}

/** A customer-supplied link is only made clickable when it is a plain http(s) URL (never javascript: or data:). */
export function safeProofUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const parsed = new URL(value.trim());
    return parsed.protocol === "http:" || parsed.protocol === "https:" ? parsed.toString() : null;
  } catch {
    return null;
  }
}

export function ProofLink({ url }: { url: string | null | undefined }) {
  if (!url) return <span className="swl-muted">No proof attached</span>;
  const safe = safeProofUrl(url);
  if (!safe) return <span title="Not a web link, so it is shown as text">{url}</span>;
  return (
    <a href={safe} target="_blank" rel="noopener noreferrer">
      View proof
    </a>
  );
}

interface Props {
  payment: PaymentUnderReview;
  decision: "Approve" | "Reject";
  onClose: () => void;
  /** Called with the invoice returned by the server after the decision was saved. */
  onDone: (invoice: SoftwareInvoice, decision: "Approve" | "Reject") => void;
}

/**
 * Confirms and sends the decision on a customer-submitted payment (POST .../payments/{id}/verify).
 * Approving records the money as received; rejecting needs a reason (the backend requires at least 3 characters).
 */
export default function PaymentVerifyDialog({ payment, decision, onClose, onDone }: Props) {
  const [reason, setReason] = useState("");
  const [notes, setNotes] = useState("");
  const action = useAction();
  const rejecting = decision === "Reject";
  const money = formatMoney(payment.amount, payment.currency);

  const submit = () => {
    const trimmedReason = reason.trim();
    if (rejecting && trimmedReason.length < 3) {
      action.setError("Enter a rejection reason of at least 3 characters.");
      return;
    }
    void action.run(
      () =>
        verifySoftwareInvoicePayment(payment.invoiceId, payment.paymentId, {
          decision,
          rejection_reason: rejecting ? trimmedReason : null,
          notes: blankToNull(notes),
        }),
      (invoice) => onDone(invoice, decision)
    );
  };

  return (
    <Dialog
      title={`${rejecting ? "Reject" : "Approve"} payment for ${payment.invoiceNumber}`}
      submitLabel={rejecting ? "Reject payment" : "Approve payment"}
      onClose={onClose}
      onSubmit={submit}
      busy={action.busy}
      error={action.error}
    >
      <Notice tone={rejecting ? "warn" : "info"}>
        {rejecting
          ? `The payment of ${money} will be marked Rejected and will not count towards the invoice. The customer is notified with your reason.`
          : `The payment of ${money} will be recorded as received on ${payment.invoiceNumber} and the invoice balance and status will be updated. This cannot be undone here; a received payment can only be reversed later.`}
      </Notice>
      <dl className="swl-kv">
        <div>
          <dt>Amount</dt>
          <dd>{money}</dd>
        </div>
        <div>
          <dt>Method</dt>
          <dd>{payment.paymentMethod}</dd>
        </div>
        <div>
          <dt>Reference</dt>
          <dd>{payment.transactionReference || "—"}</dd>
        </div>
        <div>
          <dt>Payment date</dt>
          <dd>{payment.paymentDate}</dd>
        </div>
        <div>
          <dt>Proof of payment</dt>
          <dd>
            <ProofLink url={payment.proofDocumentUrl} />
          </dd>
        </div>
        {payment.customerNotes ? (
          <div>
            <dt>Customer notes</dt>
            <dd>{payment.customerNotes}</dd>
          </div>
        ) : null}
      </dl>
      {rejecting && (
        <div className="sw-form-group">
          <label htmlFor="pv-reason">Rejection reason * (the customer can see this)</label>
          <textarea
            id="pv-reason"
            className="sw-form-textarea"
            rows={3}
            minLength={3}
            maxLength={1000}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            required
          />
        </div>
      )}
      <div className="sw-form-group">
        <label htmlFor="pv-notes">Internal notes (optional)</label>
        <textarea id="pv-notes" className="sw-form-textarea" rows={2} maxLength={2000} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </div>
    </Dialog>
  );
}
