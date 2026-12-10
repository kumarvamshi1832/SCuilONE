import { useMemo, useRef, useState } from "react";
import { getPortalProjects } from "../../services/customerPortalCommercialService";
import { acceptPortalAmc, listPortalAmcs, listPortalWarranties } from "../../services/customerPortalSoftwareService";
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

  // Offered and active maintenance contracts (GET /customer-portal/software/amcs).
  const amcs = usePortalLoad(listPortalAmcs, [], "Unable to load your maintenance contracts.");
  /** Reference the confirmation dialog is asking about. */
  const [confirmId, setConfirmId] = useState("");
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
  const amcRows = amcs.data ?? [];
  const confirmRow = amcRows.find((row) => row.id.toLowerCase() === confirmId.toLowerCase());

  const accept = async () => {
    // A ref guards against a double click or Enter press before React re-renders with busy=true.
    if (!UUID.test(confirmId) || busy || submittingRef.current) return;
    submittingRef.current = true;
    setBusy(true);
    try {
      const result = await acceptPortalAmc(confirmId);
      setAccepted((current) => [{ id: result.id, amcNumber: result.amc_number, status: result.status, acceptedAt: new Date().toISOString() }, ...current]);
      setLastSuccess(`Maintenance contract ${result.amc_number} is now ${result.status}.`);
      setAmcId("");
      setConfirming(false);
      setConfirmed(false);
      // Accepting a maintenance contract can change what the customer sees, so refresh the records this page shows.
      warranties.reload();
      projects.reload();
      amcs.reload();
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
            amcs.reload();
          }}
          disabled={warranties.loading}
        >
          Refresh
        </button>
      </div>

      {lastSuccess && <PortalNotice tone="good">{lastSuccess}</PortalNotice>}
      {error && <PortalNotice tone="warn">{error}</PortalNotice>}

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
        <h3>Maintenance contracts (AMC)</h3>
        {amcs.error ? (
          <PortalNotice tone="warn">{amcs.error}</PortalNotice>
        ) : amcs.loading ? (
          <PortalSkeleton rows={3} />
        ) : amcRows.length === 0 ? (
          <PortalEmpty title="No maintenance contracts yet">
            When your software team offers a maintenance contract it appears here for you to review and accept.
          </PortalEmpty>
        ) : (
          <div className="cps-table-wrap">
            <table className="cps-table">
              <thead>
                <tr>
                  <th>Contract</th>
                  <th>Project</th>
                  <th>Status</th>
                  <th>From</th>
                  <th>Until</th>
                  <th>Frequency</th>
                  <th>Amount</th>
                  <th>Covered services</th>
                  <th>
                    <span className="sr-only">Action</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {amcRows.map((amc) => (
                  <tr key={amc.id}>
                    <td>{amc.amc_number}</td>
                    <td>{amc.project_name ? `${amc.project_code ? `${amc.project_code} · ` : ""}${amc.project_name}` : projectLabel.get(amc.project_id) ?? "Your project"}</td>
                    <td>
                      <PortalBadge status={amc.status} />
                      {amc.customer_accepted_at && <div className="cps-muted">Accepted {formatPortalDate(amc.customer_accepted_at)}</div>}
                    </td>
                    <td>{formatPortalDate(amc.start_date)}</td>
                    <td>{formatPortalDate(amc.end_date)}</td>
                    <td>{amc.maintenance_frequency || "Not specified"}</td>
                    <td>
                      {amc.currency} {Number(amc.contract_amount).toFixed(2)}
                    </td>
                    <td style={{ whiteSpace: "pre-wrap" }}>{amc.covered_services || "Not specified"}</td>
                    <td>
                      {amc.status === "Pending Customer Acceptance" && (
                        <button
                          type="button"
                          className="btn-primary"
                          onClick={() => {
                            setError(null);
                            setLastSuccess(null);
                            setConfirmed(false);
                            setConfirmId(amc.id);
                            setConfirming(true);
                          }}
                        >
                          Review and accept
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="cps-panel">
        <h3>Accept with a reference ID</h3>
        <PortalNotice>
          If your software team sent you a maintenance offer reference ID (a code like <code>1b4e28ba-2fa1-11d2-883f-0016d3cca427</code>), you can paste
          it below instead of using the list above.
        </PortalNotice>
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
            setConfirmId(trimmed);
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
          {confirmRow ? (
            <>
              <p>
                You are about to accept maintenance contract <strong>{confirmRow.amc_number}</strong> ({confirmRow.currency}{" "}
                {Number(confirmRow.contract_amount).toFixed(2)}, {formatPortalDate(confirmRow.start_date)} to {formatPortalDate(confirmRow.end_date)}).
              </p>
              {confirmRow.covered_services && <p style={{ whiteSpace: "pre-wrap" }}>Covered services: {confirmRow.covered_services}</p>}
            </>
          ) : (
            <>
              <p>You are about to accept the maintenance contract with this reference:</p>
              <p>
                <code style={{ wordBreak: "break-all" }}>{confirmId}</code>
              </p>
            </>
          )}
          <PortalNotice>Accepting makes the contract active and cannot be undone from the portal.</PortalNotice>
          <label className="cps-checkbox">
            <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
            <span>I have reviewed the offer and I am authorised to accept it for my organisation. *</span>
          </label>
        </PortalDialog>
      )}
    </div>
  );
}
