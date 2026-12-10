import { useState } from "react";
import { getPendingSoftwarePaymentVerifications } from "../../services/softwareInvoiceService";
import type { SoftwareInvoice, SoftwarePendingPaymentVerification } from "../../types/softwareInvoice";
import { hasFeaturePermission } from "../../utils/modulePermissions";
import PaymentVerifyDialog, { ProofLink, type PaymentUnderReview } from "./PaymentVerifyDialog";
import { EmptyState, LoadingRows, Notice, StatusBadge, formatDate, formatDateTime, formatMoney, useLoad } from "./lifecycleShared";
import "../../pages/software/SoftwareLifecycle.css";

interface Props {
  /** Bump to reload the queue after something else changed a payment. */
  refreshKey?: number;
  /** Project names by id, to show next to the invoice number. */
  projectNames?: Map<string, string>;
  /** Called after a decision was saved, with the invoice the server returned. */
  onDecided: (invoice: SoftwareInvoice, decision: "Approve" | "Reject") => void;
  /** Opens the invoice detail, when the host page can. */
  onOpenInvoice?: (invoiceId: string) => void;
}

const toReview = (row: SoftwarePendingPaymentVerification): PaymentUnderReview => ({
  invoiceId: row.invoice_id,
  invoiceNumber: row.invoice_number,
  paymentId: row.payment_id,
  currency: row.currency,
  amount: row.amount,
  paymentMethod: row.payment_method,
  transactionReference: row.transaction_reference,
  paymentDate: row.payment_date,
  proofDocumentUrl: row.proof_document_url,
  customerNotes: row.notes,
});

/**
 * Queue of customer-submitted payments ("Under Verification") for staff to approve or reject.
 * GET /software-invoices/payments/pending-verification needs software_invoice.view; deciding needs
 * software_invoice.payment.create (the backend enforces both).
 */
export default function PaymentVerificationPanel({ refreshKey = 0, projectNames, onDecided, onOpenInvoice }: Props) {
  const canView = hasFeaturePermission("software_invoice.view");
  const canDecide = hasFeaturePermission("software_invoice.payment.create");
  const [localKey, setLocalKey] = useState(0);
  const queue = useLoad(() => getPendingSoftwarePaymentVerifications(), [refreshKey, localKey], canView);
  const [review, setReview] = useState<{ payment: PaymentUnderReview; decision: "Approve" | "Reject" } | null>(null);

  if (!canView) return null;

  const rows = queue.data ?? [];

  const closeDialog = () => {
    setReview(null);
    // A 409 means someone else already decided it, so always re-read the queue.
    setLocalKey((key) => key + 1);
  };

  return (
    <section className="swl-panel" aria-label="Payments awaiting verification">
      <div className="swl-panel-head">
        <div>
          <h3>
            Payments awaiting verification
            {rows.length > 0 ? <span className="sw-badge swl-tone-warn" style={{ marginLeft: 8 }}>{rows.length}</span> : null}
          </h3>
          <p>Payments submitted by customers through the portal. They count towards an invoice only once you approve them.</p>
        </div>
        <button type="button" className="sw-btn-secondary" onClick={() => setLocalKey((key) => key + 1)} disabled={queue.loading}>
          {queue.loading ? "Refreshing…" : "Refresh"}
        </button>
      </div>

      {queue.forbidden && <Notice tone="warn">You do not have permission to view payments awaiting verification.</Notice>}
      {queue.error && !queue.forbidden && (
        <Notice tone="warn">
          {queue.error}{" "}
          <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => setLocalKey((key) => key + 1)}>
            Retry
          </button>
        </Notice>
      )}
      {!canDecide && rows.length > 0 && (
        <Notice>You can see these payments but your role cannot approve or reject them (software_invoice.payment.create is required).</Notice>
      )}

      {queue.loading && !queue.data ? (
        <LoadingRows rows={3} />
      ) : queue.error ? null : rows.length === 0 ? (
        <EmptyState title="Nothing to verify">No customer payments are waiting for review.</EmptyState>
      ) : (
        <div className="swl-table-scroll">
          <table className="sw-data-table">
            <thead>
              <tr>
                <th>Invoice</th>
                <th>Submitted</th>
                <th>Method / reference</th>
                <th>Payment date</th>
                <th>Proof</th>
                <th>Status</th>
                <th style={{ textAlign: "right" }}>Amount</th>
                {canDecide && <th style={{ textAlign: "right" }}>Decision</th>}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.payment_id}>
                  <td>
                    {onOpenInvoice ? (
                      <button
                        type="button"
                        onClick={() => onOpenInvoice(row.invoice_id)}
                        style={{ background: "none", border: "none", padding: 0, color: "#0ea5e9", fontWeight: 700, cursor: "pointer" }}
                      >
                        {row.invoice_number}
                      </button>
                    ) : (
                      <strong>{row.invoice_number}</strong>
                    )}
                    <div className="swl-muted">
                      {projectNames?.get(row.project_id) ?? ""}
                      {projectNames?.get(row.project_id) ? " · " : ""}
                      Invoice total {formatMoney(row.invoice_total, row.currency)}
                    </div>
                  </td>
                  <td>{formatDateTime(row.created_at)}</td>
                  <td>
                    {row.payment_method}
                    <div className="swl-muted">{row.transaction_reference || "No reference"}</div>
                    {row.notes ? <div className="swl-muted">Note: {row.notes}</div> : null}
                  </td>
                  <td>{formatDate(row.payment_date)}</td>
                  <td>
                    <ProofLink url={row.proof_document_url} />
                  </td>
                  <td>
                    <StatusBadge status={row.status} />
                  </td>
                  <td style={{ textAlign: "right", fontWeight: 700 }}>{formatMoney(row.amount, row.currency)}</td>
                  {canDecide && (
                    <td>
                      <div className="swl-actions-cell">
                        <button
                          type="button"
                          className="sw-btn-primary swl-btn-small"
                          onClick={() => setReview({ payment: toReview(row), decision: "Approve" })}
                          aria-label={`Approve payment of ${formatMoney(row.amount, row.currency)} on ${row.invoice_number}`}
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          className="sw-btn-secondary swl-btn-small"
                          style={{ borderColor: "#ef4444", color: "#ef4444" }}
                          onClick={() => setReview({ payment: toReview(row), decision: "Reject" })}
                          aria-label={`Reject payment of ${formatMoney(row.amount, row.currency)} on ${row.invoice_number}`}
                        >
                          Reject
                        </button>
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {review && (
        <PaymentVerifyDialog
          payment={review.payment}
          decision={review.decision}
          onClose={closeDialog}
          onDone={(invoice, decision) => {
            setReview(null);
            setLocalKey((key) => key + 1);
            onDecided(invoice, decision);
          }}
        />
      )}
    </section>
  );
}
