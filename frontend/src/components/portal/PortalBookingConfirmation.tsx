import { useCallback, useEffect, useState } from "react";
import { confirmBookingRequest, getConfirmationStatus } from "../../services/customerPortalJourneyService";
import type { BookingRequestDetail, PortalConfirmationStatus } from "../../types/customerBookingJourney";
import { getApiErrorMessage } from "../../utils/apiError";
import { formatBookingDateTime, formatBookingMoney } from "../../utils/bookingJourney";
import { ReConfirmDialog } from "../realEstate/ReConfirmDialog";
import "../realEstate/realEstatePanels.css";

interface PortalBookingConfirmationProps {
  detail: BookingRequestDetail;
  /** Re-fetches the request so the new status comes from the API. */
  onChanged: () => Promise<void>;
  notify: (message: string, type?: "success" | "error") => void;
}

/**
 * Final confirmation of an approved booking request, from the customer portal (customer token only).
 * The checklist and the "can confirm" decision are exactly what GET .../confirmation-status returns; the confirm
 * button only appears enabled when the backend says every requirement is met, and the backend re-checks on POST.
 */
export default function PortalBookingConfirmation({ detail, onChanged, notify }: PortalBookingConfirmationProps) {
  const relevant = detail.status === "Approved" || detail.status === "Confirmed";
  const [status, setStatus] = useState<PortalConfirmationStatus | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  // Reload whenever the request, its agreement or any payment changes (the page refreshes them in the background).
  const signature = `${detail.id}|${detail.status}|${detail.updated_at}|${detail.agreement_status}|${detail.payments.map((p) => `${p.id}:${p.status}`).join(",")}`;

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setStatus(await getConfirmationStatus(detail.id));
    } catch (err) {
      setStatus(null);
      setError(getApiErrorMessage(err, "Unable to check the confirmation requirements."));
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signature]);

  useEffect(() => {
    if (relevant) void load();
  }, [relevant, load]);

  if (!relevant) return null;

  const confirm = async () => {
    setBusy(true);
    setActionError(null);
    try {
      await confirmBookingRequest(detail.id);
      setAsking(false);
      notify("Your booking is confirmed.");
      await onChanged();
      await load();
    } catch (err) {
      setAsking(false);
      const message = getApiErrorMessage(err, "The booking could not be confirmed.");
      setActionError(message);
      notify(message, "error");
      await load();
    } finally {
      setBusy(false);
    }
  };

  const unmet = status ? status.checks.filter((c) => !c.met) : [];

  return (
    <section className="cp-panel" aria-label="Final booking confirmation">
      <h2 className="cp-panel-title">Final confirmation</h2>
      <div className="re-panel">
        {loading && !status ? (
          <p className="re-muted">Checking what is needed to confirm your booking...</p>
        ) : error ? (
          <>
            <div className="re-banner is-error" role="alert">
              {error}
            </div>
            <div className="re-actions">
              <button type="button" className="re-btn is-sm" onClick={() => void load()}>
                Retry
              </button>
            </div>
          </>
        ) : status ? (
          status.already_confirmed ? (
            <div className="re-banner is-success" role="status">
              Your booking is confirmed
              {status.final_confirmed_at ? ` on ${formatBookingDateTime(status.final_confirmed_at)}` : ""}
              {status.confirmed_by ? ` (confirmed by ${status.confirmed_by.toLowerCase()})` : ""}.
            </div>
          ) : (
            <>
              <p className="re-muted">
                Your booking is confirmed once every requirement below is met. Staff verify the agreement and payment;
                you submit your buyer details and then confirm here.
              </p>
              {(status.booking_amount !== undefined && status.booking_amount !== null) || status.verified_paid !== undefined ? (
                <dl className="re-kv">
                  {status.booking_amount !== undefined && status.booking_amount !== null && (
                    <>
                      <dt>Booking amount required</dt>
                      <dd>{formatBookingMoney(status.booking_amount)}</dd>
                    </>
                  )}
                  {status.verified_paid !== undefined && (
                    <>
                      <dt>Verified payments (net of refunds)</dt>
                      <dd>{formatBookingMoney(status.verified_paid)}</dd>
                    </>
                  )}
                </dl>
              ) : null}
              <ul className="re-timeline" aria-label="Confirmation requirements">
                {status.checks.map((c) => (
                  <li key={c.key} className={`re-timeline-item${c.met ? "" : " is-current"}`}>
                    <span className={`re-pill ${c.met ? "is-success" : "is-warning"}`}>{c.met ? "Done" : "Pending"}</span>{" "}
                    <strong>{c.label}</strong>
                    {!c.met && c.message && <div className="re-muted">{c.message}</div>}
                  </li>
                ))}
              </ul>
              {actionError && (
                <div className="re-banner is-error" role="alert">
                  {actionError}
                </div>
              )}
              <div className="re-actions">
                <button
                  type="button"
                  className="re-btn is-primary"
                  disabled={!status.can_confirm || busy}
                  onClick={() => {
                    setActionError(null);
                    setAsking(true);
                  }}
                >
                  Confirm my booking
                </button>
                <button type="button" className="re-btn" onClick={() => void load()} disabled={loading}>
                  {loading ? "Checking..." : "Check again"}
                </button>
                {!status.can_confirm && unmet.length > 0 && (
                  <span className="re-muted">
                    {unmet.length} requirement{unmet.length === 1 ? "" : "s"} still pending.
                  </span>
                )}
              </div>
            </>
          )
        ) : null}
      </div>

      {asking && (
        <ReConfirmDialog
          title="Confirm your booking"
          confirmLabel="Yes, confirm booking"
          busy={busy}
          onConfirm={() => void confirm()}
          onCancel={() => setAsking(false)}
        >
          <p className="re-muted">
            You are confirming this booking. This cannot be undone from the portal. You can then continue with the
            remaining payments.
          </p>
        </ReConfirmDialog>
      )}
    </section>
  );
}
