import { useMemo, useRef, useState } from "react";
import { getPortalProjects } from "../../services/customerPortalCommercialService";
import { acceptPortalAmc, listPortalWarranties } from "../../services/customerPortalSoftwareService";
import { describeDecisionFailure } from "../../utils/portalDecisionErrors";
import {
  PortalBadge,
  PortalDialog,
  PortalEmpty,
  PortalNotice,
  PortalSkeleton,
  formatPortalDate,
  formatPortalDateTime,
  usePortalLoad,
} from "../../components/portal/portalSoftwareShared";
import "./CustomerPortalTickets.css";
import "../../components/portal/PortalSoftware.css";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

interface AcceptedAmc {
  id: string;
  amcNumber: string;
  status: string;
  acceptedAt: string;
}

/** Warranty coverage for delivered projects, plus acceptance of a maintenance contract (AMC) the software team has offered. */
export default function CustomerPortalWarranties() {
  const warranties = usePortalLoad(listPortalWarranties, [], "Unable to load your warranties.");
  // Project names make the warranty rows readable; if this lookup fails the rows fall back to a generic label.
  const projects = usePortalLoad(getPortalProjects, [], "Unable to load your projects.");
  const projectLabel = useMemo(() => {
    const map = new Map<string, string>();
    for (const project of projects.data ?? []) map.set(project.id, `${project.project_number} · ${project.name}`);
    return map;
  }, [projects.data]);

  const [amcId, setAmcId] = useState("");
  const [busy, setBusy] = useState(false);
  const submittingRef = useRef(false);
  const [confirming, setConfirming] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastSuccess, setLastSuccess] = useState<string | null>(null);
  const [accepted, setAccepted] = useState<AcceptedAmc[]>([]);

  const rows = warranties.data ?? [];
  const trimmed = amcId.trim();
  const idValid = UUID.test(trimmed);
  const alreadyAcceptedHere = accepted.some((item) => item.id.toLowerCase() === trimmed.toLowerCase());

  const accept = async () => {
    // A ref guards against a double click or Enter press before React re-renders with busy=true.
    if (!idValid || busy || submittingRef.current || alreadyAcceptedHere) return;
    submittingRef.current = true;
    setBusy(true);
    try {
      const result = await acceptPortalAmc(trimmed);
      setAccepted((current) => [{ id: result.id, amcNumber: result.amc_number, status: result.status, acceptedAt: new Date().toISOString() }, ...current]);
      setLastSuccess(`Maintenance contract ${result.amc_number} is now ${result.status}.`);
      setAmcId("");
      setConfirming(false);
      setConfirmed(false);
      // Accepting a maintenance contract can change what the customer sees, so refresh the records this page shows.
      warranties.reload();
      projects.reload();
    } catch (err) {
      const message = describeDecisionFailure(err, "amc").message;
      // A mistyped reference can be corrected, so show the problem next to the field again rather than leaving the dialog open.
      setConfirming(false);
      setConfirmed(false);
      setError(message);
    } finally {
      submittingRef.current = false;
      setBusy(false);
    }
  };

  return (
    <div className="cp-tickets-page">
      <div className="cp-tickets-header">
        <div>
          <h1>Warranty &amp; Maintenance</h1>
          <p>See what is covered after delivery and accept a maintenance contract offered by your software team.</p>
        </div>
        <button
          className="btn-secondary"
          onClick={() => {
            warranties.reload();
            projects.reload();
          }}
          disabled={warranties.loading}
        >
          Refresh
        </button>
      </div>

      <div className="cps-panel">
        <h3>Warranties</h3>
        {warranties.error ? (
          <PortalNotice tone="warn">{warranties.error}</PortalNotice>
        ) : warranties.loading ? (
          <PortalSkeleton rows={3} />
        ) : rows.length === 0 ? (
          <PortalEmpty title="No warranties yet">A warranty starts once a project has been handed over to you.</PortalEmpty>
        ) : (
          <div className="cps-table-wrap">
            <table className="cps-table">
              <thead>
                <tr>
                  <th>Project</th>
                  <th>Status</th>
                  <th>From</th>
                  <th>Until</th>
                  <th>Covered services</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((warranty) => (
                  <tr key={warranty.id}>
                    <td>{projectLabel.get(warranty.project_id) ?? "Your project"}</td>
                    <td>
                      <PortalBadge status={warranty.status} />
                    </td>
                    <td>{formatPortalDate(warranty.start_date)}</td>
                    <td>{formatPortalDate(warranty.end_date)}</td>
                    <td style={{ whiteSpace: "pre-wrap" }}>{warranty.covered_services || "Not specified"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {projects.error && !warranties.error && <p className="cps-muted">Project names could not be loaded, so projects are shown generically.</p>}
      </div>

      <div className="cps-panel">
        <h3>Accept a maintenance contract (AMC)</h3>
        <PortalNotice>
          The portal cannot list maintenance offers, so there is nothing to browse here. When your software team sends you an offer, they give you its
          reference ID (a code like <code>1b4e28ba-2fa1-11d2-883f-0016d3cca427</code>). Paste it below to accept it. Ask your account manager if you
          have not received one. The offer&apos;s price and terms are shown in the document they send you; the portal returns only its number and status.
        </PortalNotice>
        {lastSuccess && <PortalNotice tone="good">{lastSuccess}</PortalNotice>}
        {error && <PortalNotice tone="warn">{error}</PortalNotice>}
        {accepted.length > 0 && (
          <ul className="cps-list" style={{ marginBottom: 14 }}>
            {accepted.map((item) => (
              <li key={item.id}>
                <div>
                  <div className="cps-item-title">Maintenance contract {item.amcNumber}</div>
                  <div className="cps-muted">Accepted {formatPortalDateTime(item.acceptedAt)}</div>
                </div>
                <PortalBadge status={item.status} />
              </li>
            ))}
          </ul>
        )}
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (!idValid || alreadyAcceptedHere) return;
            setError(null);
            setLastSuccess(null);
            setConfirmed(false);
            setConfirming(true);
          }}
        >
          <div className="cps-field">
            <label htmlFor="amc-id">AMC reference ID</label>
            <input
              id="amc-id"
              placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
              value={amcId}
              onChange={(e) => {
                setAmcId(e.target.value);
                setError(null);
              }}
              autoComplete="off"
              spellCheck={false}
              aria-invalid={trimmed !== "" && !idValid ? true : undefined}
            />
            {trimmed !== "" && !idValid && <span className="cps-muted">That does not look like a valid reference ID.</span>}
            {alreadyAcceptedHere && <span className="cps-muted">You already accepted this one in this session.</span>}
          </div>
          <button type="submit" className="btn-primary" disabled={!idValid || alreadyAcceptedHere}>
            Review and accept
          </button>
        </form>
      </div>

      {confirming && (
        <PortalDialog
          title="Accept maintenance contract"
          submitLabel="Accept maintenance contract"
          onClose={() => {
            if (!busy) {
              setConfirming(false);
              setConfirmed(false);
            }
          }}
          onSubmit={() => void accept()}
          busy={busy}
          submitDisabled={!confirmed}
        >
          <p>You are about to accept the maintenance contract with this reference:</p>
          <p>
            <code style={{ wordBreak: "break-all" }}>{trimmed}</code>
          </p>
          <PortalNotice>
            Accepting makes the contract active. The portal does not show the offer&apos;s price or terms, so check them in the document your software team
            sent you before you accept.
          </PortalNotice>
          <label className="cps-checkbox">
            <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
            <span>I have reviewed the offer and I am authorised to accept it for my organisation. *</span>
          </label>
        </PortalDialog>
      )}
    </div>
  );
}
