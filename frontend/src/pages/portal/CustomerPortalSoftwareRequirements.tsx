import { useState } from "react";
import {
  decidePortalSoftwareRequirement,
  getPortalRequirementRevisionHistory,
  listPortalSoftwareRequirements,
  type PortalSoftwareRequirement,
} from "../../services/customerPortalSoftwareService";
import {
  PortalBadge,
  PortalDialog,
  PortalEmpty,
  PortalNotice,
  PortalSkeleton,
  formatPortalDate,
  formatPortalDateTime,
  usePortalAction,
  usePortalLoad,
} from "../../components/portal/portalSoftwareShared";
import PortalRequirementSubmitDialog from "../../components/portal/PortalRequirementSubmitDialog";
import "./CustomerPortalTickets.css";
import "../../components/portal/PortalSoftware.css";

/** Requirements for the customer's projects: submit a new one, review revisions the team shares, then approve or reject. */
export default function CustomerPortalSoftwareRequirements() {
  const list = usePortalLoad(listPortalSoftwareRequirements, [], "Unable to load your requirements.");
  const action = usePortalAction();
  const [viewing, setViewing] = useState<PortalSoftwareRequirement | null>(null);
  const [deciding, setDeciding] = useState<{ item: PortalSoftwareRequirement; decision: "Approved" | "Rejected" } | null>(null);
  const [reason, setReason] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const history = usePortalLoad(
    () => (viewing ? getPortalRequirementRevisionHistory(viewing.id) : Promise.resolve(null)),
    [viewing?.id],
    "Unable to load the revision history."
  );

  const rows = list.data ?? [];
  const awaiting = rows.filter((r) => r.approval_status === "Customer Review");

  const closeDecision = () => {
    if (action.busy) return;
    setDeciding(null);
    action.setError(null);
  };

  const submitDecision = () => {
    if (!deciding) return;
    const { item, decision } = deciding;
    void action.run(
      () => decidePortalSoftwareRequirement(item.id, { target_status: decision, rejection_reason: decision === "Rejected" ? reason.trim() : null }),
      (result) => {
        setDeciding(null);
        setReason("");
        setNotice(`"${item.title}" is now ${result.approval_status}.`);
        list.reload();
      },
      "Your decision could not be recorded."
    );
  };

  return (
    <div className="cp-tickets-page">
      <div className="cp-tickets-header">
        <div>
          <h1>Project Requirements</h1>
          <p>Review the requirements your software team has prepared, see how they changed, and approve them to move forward.</p>
        </div>
        <div className="cps-toolbar">
          <button className="btn-secondary" onClick={list.reload} disabled={list.loading}>
            Refresh
          </button>
          <button type="button" className="btn-primary" onClick={() => setCreating(true)}>
            New requirement
          </button>
        </div>
      </div>

      {notice && <PortalNotice tone="good">{notice}</PortalNotice>}
      {awaiting.length > 0 && (
        <PortalNotice tone="warn">
          {awaiting.length} requirement{awaiting.length === 1 ? " is" : "s are"} waiting for your review.
        </PortalNotice>
      )}

      <div className="cps-panel">
        {list.error ? (
          <PortalNotice tone="warn">{list.error}</PortalNotice>
        ) : list.loading ? (
          <PortalSkeleton rows={4} />
        ) : rows.length === 0 ? (
          <PortalEmpty title="No requirements yet">Use "New requirement" to tell your software team what you need, or wait for them to share one with you.</PortalEmpty>
        ) : (
          <div className="cps-table-wrap">
            <table className="cps-table">
              <thead>
                <tr>
                  <th>Requirement</th>
                  <th>Type</th>
                  <th>Priority</th>
                  <th>Revision</th>
                  <th>Status</th>
                  <th>Target date</th>
                  <th aria-label="Actions" />
                </tr>
              </thead>
              <tbody>
                {rows.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <strong>{item.title}</strong>
                    </td>
                    <td>{item.software_type}</td>
                    <td>{item.priority}</td>
                    <td>v{item.current_revision}</td>
                    <td>
                      <PortalBadge status={item.approval_status} />
                    </td>
                    <td>{formatPortalDate(item.target_date)}</td>
                    <td>
                      <div className="cps-toolbar">
                        <button type="button" className="btn-secondary" onClick={() => setViewing(item)}>
                          Details
                        </button>
                        {item.approval_status === "Customer Review" && (
                          <>
                            <button type="button" className="btn-primary" onClick={() => { action.setError(null); setDeciding({ item, decision: "Approved" }); }}>
                              Approve
                            </button>
                            <button type="button" className="btn-secondary" onClick={() => { action.setError(null); setReason(""); setDeciding({ item, decision: "Rejected" }); }}>
                              Reject
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {viewing && (
        <div className="modal-backdrop" role="presentation" onMouseDown={(e) => e.target === e.currentTarget && setViewing(null)}>
          <div className="modal-dialog" style={{ maxWidth: 780, width: "100%" }} role="dialog" aria-modal="true" aria-label={viewing.title}>
            <div className="modal-header">
              <div>
                <h2>{viewing.title}</h2>
                <PortalBadge status={viewing.approval_status} />
              </div>
              <button type="button" className="modal-close-btn" onClick={() => setViewing(null)} aria-label="Close">
                ✕
              </button>
            </div>
            <div className="modal-body" style={{ maxHeight: "72vh", overflowY: "auto" }}>
              <p style={{ whiteSpace: "pre-wrap" }}>{viewing.description}</p>
              {viewing.customer_visible_notes && <PortalNotice>{viewing.customer_visible_notes}</PortalNotice>}
              {viewing.approved_at && <p className="cps-muted">Approved on {formatPortalDateTime(viewing.approved_at)}</p>}

              <h3>Revision history</h3>
              {history.loading ? (
                <PortalSkeleton rows={2} />
              ) : history.error ? (
                <PortalNotice tone="warn">{history.error}</PortalNotice>
              ) : !history.data || history.data.revisions.length === 0 ? (
                <PortalEmpty title="No revisions recorded" />
              ) : (
                <ul className="cps-list">
                  {[...history.data.revisions].reverse().map((revision) => (
                    <li key={revision.revision_number}>
                      <div>
                        <div className="cps-item-title">Revision v{revision.revision_number}</div>
                        <div className="cps-muted">{revision.change_summary || "No summary provided."}</div>
                        {revision.customer_visible_notes && <div className="cps-muted">{revision.customer_visible_notes}</div>}
                      </div>
                      <span className="cps-muted">{formatPortalDateTime(revision.created_at)}</span>
                    </li>
                  ))}
                </ul>
              )}

              {history.data && history.data.attachments.length > 0 && (
                <>
                  <h3 style={{ marginTop: 16 }}>Attachments</h3>
                  <ul className="cps-list">
                    {history.data.attachments.map((file) => (
                      <li key={file.id}>
                        <a href={file.file_url} target="_blank" rel="noopener noreferrer">
                          {file.file_name}
                        </a>
                        <span className="cps-muted">Revision v{file.revision_number}</span>
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </div>
            <div className="modal-footer">
              <button type="button" className="btn-secondary" onClick={() => setViewing(null)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {creating && (
        <PortalRequirementSubmitDialog
          onClose={() => setCreating(false)}
          onCreated={(created) => {
            setCreating(false);
            setNotice(`"${created.title}" was submitted to your software team. It stays a ${created.approval_status} until they review it.`);
            list.reload();
          }}
        />
      )}

      {deciding && (
        <PortalDialog
          title={deciding.decision === "Approved" ? "Approve requirement" : "Reject requirement"}
          submitLabel={deciding.decision === "Approved" ? "Approve" : "Reject"}
          danger={deciding.decision === "Rejected"}
          onClose={closeDecision}
          onSubmit={submitDecision}
          busy={action.busy}
          error={action.error}
          submitDisabled={deciding.decision === "Rejected" && reason.trim() === ""}
        >
          <p>
            <strong>{deciding.item.title}</strong> (v{deciding.item.current_revision})
          </p>
          {deciding.decision === "Approved" ? (
            <PortalNotice>Approving confirms this requirement is accurate. Your team will then prepare an estimate.</PortalNotice>
          ) : (
            <div className="cps-field">
              <label htmlFor="req-reject">What should change? *</label>
              <textarea id="req-reject" rows={4} value={reason} onChange={(e) => setReason(e.target.value)} required />
            </div>
          )}
        </PortalDialog>
      )}
    </div>
  );
}
