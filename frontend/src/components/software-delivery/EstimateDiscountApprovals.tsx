import { useState } from "react";
import {
  decideEstimateDiscountApproval,
  getPendingDiscountApprovals,
  requestEstimateDiscountApproval,
} from "../../services/softwareEstimateService";
import type { SoftwareEstimate, SoftwareEstimateDiscountApproval } from "../../types/softwareEstimate";
import { hasFeaturePermission } from "../../utils/modulePermissions";
import {
  Dialog,
  EmptyState,
  LoadingRows,
  Notice,
  StatusBadge,
  blankToNull,
  formatDateTime,
  useAction,
  useLoad,
} from "./lifecycleShared";
import "../../pages/software/SoftwareLifecycle.css";

type Decision = "approve" | "reject";

interface DecisionDialogProps {
  approval: SoftwareEstimateDiscountApproval;
  estimateLabel: string;
  decision: Decision;
  onClose: () => void;
  onDone: (result: SoftwareEstimateDiscountApproval, decision: Decision) => void;
}

/** Confirms approving or rejecting a discount. The comment is optional on the server and is kept on the approval record. */
function DecisionDialog({ approval, estimateLabel, decision, onClose, onDone }: DecisionDialogProps) {
  const [comment, setComment] = useState("");
  const action = useAction();
  const rejecting = decision === "reject";

  return (
    <Dialog
      title={`${rejecting ? "Reject" : "Approve"} discount for ${estimateLabel}`}
      submitLabel={rejecting ? "Reject discount" : "Approve discount"}
      onClose={onClose}
      onSubmit={() =>
        void action.run(
          () => decideEstimateDiscountApproval(approval.estimate_id, approval.id, decision, { comment: blankToNull(comment) }),
          (result) => onDone(result, decision)
        )
      }
      busy={action.busy}
      error={action.error}
    >
      <Notice tone={rejecting ? "warn" : "info"}>
        {rejecting
          ? `The ${approval.effective_discount_percent}% discount will be rejected and the requester is notified. The estimate cannot be sent with this discount until it is approved or the discount is changed.`
          : `The ${approval.effective_discount_percent}% discount (approval level ${approval.required_level}) will be approved for revision ${approval.revision_number}. The decision is final.`}
      </Notice>
      <div className="sw-form-group">
        <label htmlFor="da-comment">Comment (optional)</label>
        <textarea id="da-comment" className="sw-form-textarea" rows={3} maxLength={1000} value={comment} onChange={(e) => setComment(e.target.value)} />
      </div>
    </Dialog>
  );
}

interface QueueProps {
  /** Loaded estimates, to show the estimate number and title next to each request. */
  estimates: SoftwareEstimate[];
  /** User names by id, to show who asked. */
  userNames: Map<string, string>;
  /** Bump to reload after something else changed an approval. */
  refreshKey?: number;
  /** Called after a decision; the host shows the message and may reload its list. */
  onDecided: (message: string) => void;
}

/**
 * Discount approvals waiting for the signed-in user. The server only lists requests whose approval level the user holds
 * and never the user's own, so every row here can be decided by this user.
 * GET /software-estimates/discount-approvals/pending
 */
export function DiscountApprovalQueuePanel({ estimates, userNames, refreshKey = 0, onDecided }: QueueProps) {
  const [localKey, setLocalKey] = useState(0);
  const queue = useLoad(() => getPendingDiscountApprovals(), [refreshKey, localKey]);
  const [review, setReview] = useState<{ approval: SoftwareEstimateDiscountApproval; decision: Decision } | null>(null);

  const rows = queue.data ?? [];
  const estimateById = new Map(estimates.map((estimate) => [estimate.id, estimate]));
  const labelFor = (approval: SoftwareEstimateDiscountApproval): string => {
    const estimate = estimateById.get(approval.estimate_id);
    return estimate ? `${estimate.estimate_number} · ${estimate.title}` : `Estimate ${approval.estimate_id.slice(0, 8)}`;
  };

  const reload = () => setLocalKey((key) => key + 1);

  return (
    <section className="swl-panel" aria-label="Discount approvals waiting for you">
      <div className="swl-panel-head">
        <div>
          <h3>
            Discount approvals waiting for you
            {rows.length > 0 ? <span className="sw-badge swl-tone-warn" style={{ marginLeft: 8 }}>{rows.length}</span> : null}
          </h3>
          <p>Requests from your team whose discount needs an approver at your level.</p>
        </div>
        <button type="button" className="sw-btn-secondary" onClick={reload} disabled={queue.loading}>
          {queue.loading ? "Refreshing…" : "Refresh"}
        </button>
      </div>

      {queue.error && (
        <Notice tone="warn">
          {queue.forbidden ? "You do not have access to discount approvals. " : ""}
          {queue.error}{" "}
          <button type="button" className="sw-btn-secondary swl-btn-small" onClick={reload}>
            Retry
          </button>
        </Notice>
      )}

      {queue.loading && !queue.data ? (
        <LoadingRows rows={2} />
      ) : queue.error ? null : rows.length === 0 ? (
        <EmptyState title="Nothing waiting">No discount approvals need your decision.</EmptyState>
      ) : (
        <div className="swl-table-scroll">
          <table className="sw-data-table">
            <thead>
              <tr>
                <th>Estimate</th>
                <th>Revision</th>
                <th>Requested by</th>
                <th>Requested</th>
                <th>Approval level</th>
                <th>Comment</th>
                <th style={{ textAlign: "right" }}>Discount</th>
                <th style={{ textAlign: "right" }}>Decision</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((approval) => (
                <tr key={approval.id}>
                  <td>
                    <strong>{labelFor(approval)}</strong>
                  </td>
                  <td>{approval.revision_number}</td>
                  <td>{userNames.get(approval.requested_by) ?? approval.requested_by.slice(0, 8)}</td>
                  <td>{formatDateTime(approval.created_at)}</td>
                  <td>{approval.required_level}</td>
                  <td>{approval.comment || "—"}</td>
                  <td style={{ textAlign: "right", fontWeight: 700 }}>{approval.effective_discount_percent}%</td>
                  <td>
                    <div className="swl-actions-cell">
                      <button
                        type="button"
                        className="sw-btn-primary swl-btn-small"
                        onClick={() => setReview({ approval, decision: "approve" })}
                        aria-label={`Approve discount for ${labelFor(approval)}`}
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        className="sw-btn-secondary swl-btn-small"
                        style={{ borderColor: "#ef4444", color: "#ef4444" }}
                        onClick={() => setReview({ approval, decision: "reject" })}
                        aria-label={`Reject discount for ${labelFor(approval)}`}
                      >
                        Reject
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {review && (
        <DecisionDialog
          approval={review.approval}
          estimateLabel={labelFor(review.approval)}
          decision={review.decision}
          onClose={() => {
            setReview(null);
            // A 409 means someone else already decided it, so re-read the queue.
            reload();
          }}
          onDone={(result, decision) => {
            setReview(null);
            reload();
            onDecided(
              `Discount ${decision === "approve" ? "approved" : "rejected"} for ${labelFor(review.approval)} (status now ${result.status}).`
            );
          }}
        />
      )}
    </section>
  );
}

interface RequestDialogProps {
  estimate: SoftwareEstimate;
  onClose: () => void;
  onDone: (result: SoftwareEstimateDiscountApproval) => void;
}

function RequestDialog({ estimate, onClose, onDone }: RequestDialogProps) {
  const [comment, setComment] = useState("");
  const action = useAction();
  return (
    <Dialog
      title={`Request discount approval for ${estimate.estimate_number}`}
      submitLabel="Send request"
      onClose={onClose}
      onSubmit={() =>
        void action.run(() => requestEstimateDiscountApproval(estimate.id, { comment: blankToNull(comment) }), onDone)
      }
      busy={action.busy}
      error={action.error}
    >
      <Notice>
        The server works out the discount on this estimate and who must approve it under your tenant&apos;s approval rules. If the discount
        needs no approval, you will be told. Editing the discount or the line items later cancels an approval.
      </Notice>
      <div className="sw-form-group">
        <label htmlFor="dr-comment">Comment for the approver (optional)</label>
        <textarea id="dr-comment" className="sw-form-textarea" rows={3} maxLength={1000} value={comment} onChange={(e) => setComment(e.target.value)} />
      </div>
    </Dialog>
  );
}

interface SectionProps {
  estimate: SoftwareEstimate;
  /** Called after a request was sent so the host can refresh the approvals queue. */
  onRequested: (message: string) => void;
}

/**
 * "Request discount approval" action for a Draft estimate that carries a discount, with the answer the server gave.
 * The estimate record does not include approval history, and there is no endpoint that lists one estimate's approvals,
 * so only the requests sent from this dialog (this session) are shown here.
 * POST /software-estimates/{id}/discount-approvals/request needs software_estimate.update.
 */
export function EstimateDiscountApprovalSection({ estimate, onRequested }: SectionProps) {
  const canRequest = hasFeaturePermission("software_estimate.update");
  const [open, setOpen] = useState(false);
  const [sent, setSent] = useState<SoftwareEstimateDiscountApproval[]>([]);

  const hasDiscount =
    Number(estimate.discount_amount || 0) > 0 || (estimate.items || []).some((item) => Number(item.discount_percent || 0) > 0);
  const mine = sent.filter((approval) => approval.estimate_id === estimate.id);

  if (!canRequest || estimate.status !== "Draft" || (!hasDiscount && mine.length === 0)) return null;

  return (
    <section className="swl-panel" aria-label="Discount approval" style={{ marginTop: 16 }}>
      <div className="swl-panel-head">
        <div>
          <h3>Discount approval</h3>
          <p>A large discount may need sign-off before the estimate can be sent.</p>
        </div>
        <button type="button" className="sw-btn-secondary" onClick={() => setOpen(true)}>
          Request discount approval
        </button>
      </div>
      {mine.length > 0 ? (
        <div className="swl-table-scroll">
          <table className="sw-data-table">
            <thead>
              <tr>
                <th>Requested</th>
                <th>Revision</th>
                <th>Approval level</th>
                <th>Status</th>
                <th>Comment</th>
                <th style={{ textAlign: "right" }}>Discount</th>
              </tr>
            </thead>
            <tbody>
              {mine.map((approval) => (
                <tr key={approval.id}>
                  <td>{formatDateTime(approval.created_at)}</td>
                  <td>{approval.revision_number}</td>
                  <td>{approval.required_level}</td>
                  <td>
                    <StatusBadge status={approval.status} />
                  </td>
                  <td>{approval.comment || "—"}</td>
                  <td style={{ textAlign: "right", fontWeight: 700 }}>{approval.effective_discount_percent}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="swl-muted">No request sent from this screen yet. The decision is made by the approver; you are notified.</p>
      )}
      {open && (
        <RequestDialog
          estimate={estimate}
          onClose={() => setOpen(false)}
          onDone={(result) => {
            setOpen(false);
            setSent((prev) => [result, ...prev.filter((item) => item.id !== result.id)]);
            onRequested(`Discount approval requested for ${estimate.estimate_number} (${result.effective_discount_percent}%, level ${result.required_level}).`);
          }}
        />
      )}
    </section>
  );
}
