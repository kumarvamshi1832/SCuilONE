import React, { useCallback, useEffect, useState } from "react";
import { getRentalSettlement, previewRentalSettlement } from "../../services/rentalService";
import type {
  RentalArrearsItem,
  RentalSettlement,
  RentalSettlementPreview,
  RentalSettlementPreviewInput,
} from "../../types/rental";
import { formatBookingDateTime } from "../../utils/bookingJourney";
import { formatDay, formatRent } from "../../utils/rentalHelpers";
import { describeRealEstateError } from "../../utils/realEstateErrors";
import { ReModal } from "../realEstate/ReModal";
import { RentalStatusBadge } from "./RentalWidgets";
import "../realEstate/realEstatePanels.css";

const ArrearsTable: React.FC<{ items: RentalArrearsItem[] }> = ({ items }) => {
  if (items.length === 0) return <p className="re-muted">No unpaid rent items.</p>;
  return (
    <div className="re-table-wrap">
      <table className="re-table">
        <thead>
          <tr>
            <th>#</th>
            <th>Charge</th>
            <th>Due</th>
            <th className="is-num">Scheduled</th>
            <th className="is-num">Late fee</th>
            <th className="is-num">Verified paid</th>
            <th className="is-num">Outstanding</th>
          </tr>
        </thead>
        <tbody>
          {items.map((it) => (
            <tr key={it.schedule_id}>
              <td>{it.sequence}</td>
              <td>{it.charge_type}</td>
              <td>{formatDay(it.due_date)}</td>
              <td className="is-num">{formatRent(it.scheduled_amount)}</td>
              <td className="is-num">{formatRent(it.late_fee_amount)}</td>
              <td className="is-num">{formatRent(it.verified_paid)}</td>
              <td className="is-num">{formatRent(it.outstanding)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

interface FigureRow {
  label: string;
  value: string;
  emphasis?: boolean;
}

const Figures: React.FC<{ rows: FigureRow[] }> = ({ rows }) => (
  <div className="re-stat-grid">
    {rows.map((r) => (
      <div key={r.label} className={`re-stat${r.emphasis ? " is-accent" : ""}`}>
        <div className="re-stat-label">{r.label}</div>
        <div className="re-stat-value">{r.value}</div>
      </div>
    ))}
  </div>
);

const AMOUNT_RE = /^\d+(\.\d{1,2})?$/;

/**
 * Read-only "what would the settlement be" dialog: POST /rentals/agreements/{id}/settlement/preview (booking.view).
 * Every figure shown is the backend's response; nothing is calculated here and nothing is saved.
 */
export const RentalSettlementPreviewDialog: React.FC<{
  agreementId: string;
  exitRequestId: string;
  onClose: () => void;
}> = ({ agreementId, exitRequestId, onClose }) => {
  const [utility, setUtility] = useState("0");
  const [notice, setNotice] = useState("0");
  const [other, setOther] = useState("0");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<RentalSettlementPreview | null>(null);

  const run = async (e: React.FormEvent) => {
    e.preventDefault();
    const next: Record<string, string> = {};
    const check = (key: string, raw: string) => {
      if (raw.trim() !== "" && !AMOUNT_RE.test(raw.trim())) next[key] = "Enter a valid amount with at most 2 decimals.";
    };
    check("utility", utility);
    check("notice", notice);
    check("other", other);
    setErrors(next);
    if (Object.keys(next).length > 0) return;
    const body: RentalSettlementPreviewInput = {
      exit_request_id: exitRequestId,
      utility_charges: Number(utility.trim() || 0),
      notice_shortfall_charge: Number(notice.trim() || 0),
      other_charges: Number(other.trim() || 0),
    };
    setBusy(true);
    setError(null);
    try {
      setPreview(await previewRentalSettlement(agreementId, body));
    } catch (err) {
      setPreview(null);
      setError(describeRealEstateError(err, "The settlement preview could not be calculated.").message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <ReModal title="Preview the settlement" onClose={onClose}>
      <div className="re-panel">
        <p className="re-muted">
          This is a read-only calculation by the server using the current deposit balance, unpaid rent (including late
          fees), move-out inspection damages and exit charges. Nothing is saved or approved.
        </p>
        <form onSubmit={run} noValidate>
          <div className="re-form-grid">
            <div className="re-field">
              <label htmlFor="rsp-utility">Utility charges (INR)</label>
              <input id="rsp-utility" inputMode="decimal" value={utility} onChange={(e) => setUtility(e.target.value)} aria-invalid={Boolean(errors.utility)} />
              {errors.utility && <span className="re-field-error">{errors.utility}</span>}
            </div>
            <div className="re-field">
              <label htmlFor="rsp-notice">Extra notice-shortfall charge (INR)</label>
              <input id="rsp-notice" inputMode="decimal" value={notice} onChange={(e) => setNotice(e.target.value)} aria-invalid={Boolean(errors.notice)} />
              {errors.notice && <span className="re-field-error">{errors.notice}</span>}
            </div>
            <div className="re-field">
              <label htmlFor="rsp-other">Other charges (INR)</label>
              <input id="rsp-other" inputMode="decimal" value={other} onChange={(e) => setOther(e.target.value)} aria-invalid={Boolean(errors.other)} />
              {errors.other && <span className="re-field-error">{errors.other}</span>}
            </div>
          </div>
          <div className="re-actions" style={{ marginTop: "var(--ui-sp-3)" }}>
            <button type="submit" className="re-btn is-primary" disabled={busy}>
              {busy ? "Calculating..." : preview ? "Recalculate preview" : "Preview settlement"}
            </button>
          </div>
        </form>

        {error && (
          <div className="re-banner is-error" role="alert">
            {error}
          </div>
        )}

        {preview && (
          <>
            <div className="re-banner is-info" role="status">
              Preview only. Use "Calculate settlement" to save it for review.
            </div>
            <Figures
              rows={[
                { label: "Deposit held", value: formatRent(preview.deposit_balance) },
                { label: "Rent arrears", value: formatRent(preview.rent_arrears) },
                { label: "Principal arrears", value: formatRent(preview.principal_arrears) },
                { label: "Late-fee arrears", value: formatRent(preview.late_fee_arrears) },
                { label: "Utility charges", value: formatRent(preview.utility_charges) },
                { label: "Damage charges", value: formatRent(preview.damage_charges) },
                { label: "Early-exit charge", value: formatRent(preview.early_exit_charge) },
                { label: "Notice-shortfall charge", value: formatRent(preview.notice_shortfall_charge) },
                { label: "Other charges", value: formatRent(preview.other_charges) },
                { label: "Total deductions", value: formatRent(preview.deductions_total) },
                { label: "Refund to tenant", value: formatRent(preview.refund_amount), emphasis: true },
                { label: "Due from tenant", value: formatRent(preview.amount_due_from_tenant), emphasis: true },
              ]}
            />
            <div>
              <h4 className="re-section-title" style={{ marginBottom: "var(--ui-sp-2)" }}>
                Unpaid rent items
              </h4>
              <ArrearsTable items={preview.arrears_items} />
            </div>
          </>
        )}
      </div>
    </ReModal>
  );
};

/**
 * Settlement details from GET /rentals/settlements/{id} (booking.view): the saved figures, status trail and the
 * calculation snapshot the backend stored at calculation time. Re-read from the server each time it opens.
 */
export const RentalSettlementDetailsDialog: React.FC<{
  settlementId: string;
  onClose: () => void;
}> = ({ settlementId, onClose }) => {
  const [settlement, setSettlement] = useState<RentalSettlement | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setSettlement(await getRentalSettlement(settlementId));
    } catch (err) {
      setSettlement(null);
      setError(describeRealEstateError(err, "The settlement could not be loaded.").message);
    } finally {
      setLoading(false);
    }
  }, [settlementId]);

  useEffect(() => {
    void load();
  }, [load]);

  const snap = settlement?.calculation_snapshot ?? null;

  return (
    <ReModal title="Settlement details" onClose={onClose}>
      {loading ? (
        <p className="re-muted">Loading settlement...</p>
      ) : error ? (
        <div className="re-panel">
          <div className="re-banner is-error" role="alert">
            {error}
          </div>
          <div className="re-actions">
            <button type="button" className="re-btn is-sm" onClick={() => void load()}>
              Retry
            </button>
          </div>
        </div>
      ) : settlement ? (
        <div className="re-panel">
          <dl className="re-kv">
            <dt>Status</dt>
            <dd>
              <RentalStatusBadge status={settlement.status} />
            </dd>
            {snap?.exit_date && (
              <>
                <dt>Exit date</dt>
                <dd>{formatDay(snap.exit_date)}</dd>
              </>
            )}
            {snap?.calculated_at && (
              <>
                <dt>Calculated</dt>
                <dd>{formatBookingDateTime(snap.calculated_at)}</dd>
              </>
            )}
            {settlement.approved_at && (
              <>
                <dt>Approved</dt>
                <dd>{formatBookingDateTime(settlement.approved_at)}</dd>
              </>
            )}
            {settlement.refunded_at && (
              <>
                <dt>Refunded</dt>
                <dd>{formatBookingDateTime(settlement.refunded_at)}</dd>
              </>
            )}
            {settlement.refund_reference && (
              <>
                <dt>Refund reference</dt>
                <dd>{settlement.refund_reference}</dd>
              </>
            )}
            {settlement.notes && (
              <>
                <dt>Notes</dt>
                <dd>{settlement.notes}</dd>
              </>
            )}
          </dl>
          <Figures
            rows={[
              { label: "Deposit held", value: formatRent(settlement.deposit_balance) },
              { label: "Rent arrears", value: formatRent(settlement.rent_arrears) },
              ...(snap?.principal_arrears !== undefined ? [{ label: "Principal arrears", value: formatRent(snap.principal_arrears) }] : []),
              ...(snap?.late_fee_arrears !== undefined ? [{ label: "Late-fee arrears", value: formatRent(snap.late_fee_arrears) }] : []),
              { label: "Utility charges", value: formatRent(settlement.utility_charges) },
              { label: "Damage charges", value: formatRent(settlement.damage_charges) },
              { label: "Early-exit charge", value: formatRent(settlement.early_exit_charge) },
              { label: "Notice-shortfall charge", value: formatRent(settlement.notice_shortfall_charge) },
              { label: "Other charges", value: formatRent(settlement.other_charges) },
              { label: "Total deductions", value: formatRent(settlement.deductions_total) },
              { label: "Refund to tenant", value: formatRent(settlement.refund_amount), emphasis: true },
              { label: "Due from tenant", value: formatRent(settlement.amount_due_from_tenant), emphasis: true },
            ]}
          />
          {snap?.arrears_items && (
            <div>
              <h4 className="re-section-title" style={{ marginBottom: "var(--ui-sp-2)" }}>
                Unpaid rent items at calculation
              </h4>
              <ArrearsTable items={snap.arrears_items} />
            </div>
          )}
        </div>
      ) : null}
    </ReModal>
  );
};
