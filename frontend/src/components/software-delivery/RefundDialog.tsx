import { useState } from "react";
import { refundSoftwareInvoicePayment } from "../../services/softwareInvoiceService";
import type { SoftwareInvoice, SoftwareInvoicePayment } from "../../types/softwareInvoice";
import { Dialog, formatMoney, useAction } from "./lifecycleShared";
import "../../pages/software/SoftwareLifecycle.css";

const METHODS = ["Bank Transfer", "Wire Transfer", "UPI", "Credit Card", "Debit Card", "Cheque", "Direct Debit", "Cash"];

/**
 * What can still be returned from a payment. Only a received payment can be refunded (the backend answers 409 for
 * reversed, rejected or still-unverified ones), so those show nothing.
 */
export const refundableAmount = (payment: SoftwareInvoicePayment): number =>
  (payment.status || "Received") !== "Received"
    ? 0
    : Math.round((Number(payment.amount) - Number(payment.refunded_amount || 0)) * 100) / 100;

export const hasRefundablePayment = (invoice: SoftwareInvoice): boolean =>
  invoice.status !== "Draft" &&
  invoice.status !== "Void" &&
  (invoice.payments || []).some((payment) => refundableAmount(payment) > 0);

/** Today in the user's own timezone, as YYYY-MM-DD. */
const today = () => new Date().toLocaleDateString("en-CA");

interface Props {
  invoice: SoftwareInvoice;
  /** Preselected payment; the first refundable one otherwise. */
  paymentId?: string;
  onClose: () => void;
  onSaved: (invoice: SoftwareInvoice, amount: number) => void;
}

export default function RefundDialog({ invoice, paymentId, onClose, onSaved }: Props) {
  const payments = (invoice.payments || []).filter((payment) => refundableAmount(payment) > 0);
  const initial = payments.find((payment) => payment.id === paymentId) ?? payments[0];
  const [selectedId, setSelectedId] = useState(initial?.id ?? "");
  const [amount, setAmount] = useState(initial ? String(refundableAmount(initial)) : "");
  const [method, setMethod] = useState<string>(initial?.payment_method || METHODS[0] || "Bank Transfer");
  const [reference, setReference] = useState("");
  const [date, setDate] = useState(today);
  const [reason, setReason] = useState("");
  const action = useAction();

  const payment = payments.find((item) => item.id === selectedId);
  const available = payment ? refundableAmount(payment) : 0;
  const money = (value: number) => formatMoney(value, invoice.currency);

  const choosePayment = (id: string) => {
    const next = payments.find((item) => item.id === id);
    setSelectedId(id);
    if (next) {
      setAmount(String(refundableAmount(next)));
      setMethod(next.payment_method);
    }
  };

  const submit = () => {
    const value = Number(amount);
    if (!payment) return action.setError("Choose the payment to refund.");
    if (!(value > 0)) return action.setError("Enter a refund amount greater than zero.");
    if (value > available) return action.setError(`You can refund up to ${money(available)} from this payment.`);
    if (!date) return action.setError("Choose the refund date.");
    if (reason.trim().length < 3) return action.setError("Enter a reason of at least 3 characters.");
    void action.run(
      () =>
        refundSoftwareInvoicePayment(invoice.id, payment.id, {
          amount: value,
          refund_method: method || "Bank Transfer",
          transaction_reference: reference.trim() || null,
          refund_date: date,
          reason: reason.trim(),
        }),
      (updated) => onSaved(updated, value)
    );
  };

  return (
    <Dialog title={`Refund for ${invoice.invoice_number}`} submitLabel="Record refund" onClose={onClose} onSubmit={submit} busy={action.busy} error={action.error}>
      <p className="swl-muted">
        This records money you have returned to the customer; it does not send any money. A credit note is issued for the same amount, so nothing becomes due again.
      </p>
      <div className="sw-form-group">
        <label htmlFor="rf-payment">Payment *</label>
        <select id="rf-payment" className="sw-form-select" value={selectedId} onChange={(e) => choosePayment(e.target.value)}>
          {payments.map((item) => (
            <option key={item.id} value={item.id}>
              {item.payment_date} · {item.payment_method} · {money(refundableAmount(item))} refundable
            </option>
          ))}
        </select>
      </div>
      <div className="swl-form-grid">
        <div className="sw-form-group">
          <label htmlFor="rf-amount">Refund amount ({invoice.currency}) *</label>
          <input id="rf-amount" type="number" step="0.01" min="0.01" max={available} className="sw-form-input" value={amount} onChange={(e) => setAmount(e.target.value)} required />
        </div>
        <div className="sw-form-group">
          <label htmlFor="rf-date">Refund date *</label>
          <input id="rf-date" type="date" className="sw-form-input" value={date} min={payment?.payment_date} max={today()} onChange={(e) => setDate(e.target.value)} required />
        </div>
        <div className="sw-form-group">
          <label htmlFor="rf-method">Refund method *</label>
          <select id="rf-method" className="sw-form-select" value={method} onChange={(e) => setMethod(e.target.value)}>
            {method && !METHODS.includes(method) && <option value={method}>{method}</option>}
            {METHODS.map((item) => <option key={item} value={item}>{item}</option>)}
          </select>
        </div>
        <div className="sw-form-group">
          <label htmlFor="rf-reference">Transaction reference</label>
          <input id="rf-reference" className="sw-form-input" maxLength={150} value={reference} onChange={(e) => setReference(e.target.value)} />
        </div>
      </div>
      <div className="sw-form-group">
        <label htmlFor="rf-reason">Reason * (the customer can see this on the credit note)</label>
        <textarea id="rf-reason" className="sw-form-textarea" rows={3} minLength={3} maxLength={1000} value={reason} onChange={(e) => setReason(e.target.value)} required />
      </div>
    </Dialog>
  );
}
