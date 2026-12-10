import { useRef, useState } from "react";
import {
  decideChangeRequest,
  listChangeRequestNotices,
  markChangeRequestNoticeRead,
  requestNumberFromTitle,
  type ChangeRequestNotice,
} from "../../services/customerPortalChangeRequestService";
import { emitPortalNotificationsChanged } from "../../services/customerPortalNotificationService";
import { getPortalProjects } from "../../services/customerPortalCommercialService";
import { PORTAL_CR_PRIORITIES, createPortalChangeRequest, type PortalCrPriority } from "../../services/customerPortalSoftwareService";
import { describeDecisionFailure } from "../../utils/portalDecisionErrors";
import {
  PortalDialog,
  PortalEmpty,
  PortalNotice,
  PortalSkeleton,
  formatPortalDateTime,
  usePortalAction,
  usePortalLoad,
} from "../../components/portal/portalSoftwareShared";
import "./CustomerPortalTickets.css";
import "../../components/portal/PortalSoftware.css";

type Review = { notice: ChangeRequestNotice; decision: "Approved" | "Rejected" | null };

/**
 * Change requests the software team has assessed and sent for the customer's decision. There is no change-request list in the
 * API, so the requests are found through the customer's notifications, which carry the request id the decision endpoint needs.
 */
export default function CustomerPortalChangeRequests() {
  const notices = usePortalLoad(listChangeRequestNotices, [], "Unable to load your change requests.");
  const [review, setReview] = useState<Review | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const submittingRef = useRef(false);
  const [confirmed, setConfirmed] = useState(false);
  const [dialogError, setDialogError] = useState<string | null>(null);
  const [result, setResult] = useState<{ tone: "good" | "warn"; text: string } | null>(null);
  /** Notification ids that can no longer be decided (decided here, or refused by the server as already decided / missing). */
  const [settled, setSettled] = useState<Record<string, string>>({});
  const [showEarlier, setShowEarlier] = useState(false);

  // "Request a change": the customer raises a new change request against one of their projects.
  const projects = usePortalLoad(getPortalProjects, [], "Unable to load your projects.");
  const createAction = usePortalAction();
  const emptyChange = { projectId: "", title: "", description: "", reason: "", priority: "Medium" as PortalCrPriority };
  const [createOpen, setCreateOpen] = useState(false);
  const [change, setChange] = useState(emptyChange);
  const projectList = projects.data ?? [];
  const selectedProjectId = change.projectId || (projectList.length === 1 ? projectList[0]?.id ?? "" : "");
  const changeInvalid = !selectedProjectId || change.title.trim().length < 3 || change.description.trim().length < 5;

  const openCreate = () => {
    createAction.setError(null);
    setChange(emptyChange);
    setCreateOpen(true);
  };
  const closeCreate = () => {
    if (createAction.busy) return;
    setCreateOpen(false);
    createAction.setError(null);
  };
  const submitCreate = () =>
    createAction.run(
      () =>
        createPortalChangeRequest({
          project_id: selectedProjectId,
          title: change.title.trim(),
          description: change.description.trim(),
          reason: change.reason.trim() || null,
          priority: change.priority,
        }),
      (created) => {
        setCreateOpen(false);
        setChange(emptyChange);
        setResult({
          tone: "good",
          text: `Change request ${created.request_number} submitted. Your project team will assess the cost and timeline impact, then send it here for your approval.`,
        });
      },
      "The change request could not be submitted."
    );

  const all = notices.data?.items ?? [];
  const awaiting = all.filter((n) => !n.isRead && !settled[n.notificationId]);
  const earlier = all.filter((n) => n.isRead || settled[n.notificationId]);
  const truncated = !!notices.data && notices.data.scanned < notices.data.total;

  const close = () => {
    if (busy) return;
    setReview(null);
    setReason("");
    setConfirmed(false);
    setDialogError(null);
  };

  const submit = async () => {
    // A ref guards against a second click or Enter press before React has re-rendered with busy=true.
    if (!review || !review.decision || busy || submittingRef.current) return;
    const { notice, decision } = review;
    submittingRef.current = true;
    setBusy(true);
    setDialogError(null);
    try {
      const outcome = await decideChangeRequest(notice.changeRequestId, {
        decision,
        rejection_reason: decision === "Rejected" ? reason.trim() : null,
      });
      setSettled((current) => ({ ...current, [notice.notificationId]: `${decision} by you` }));
      setResult({
        tone: "good",
        text:
          `Change request ${outcome.request_number} is now ${outcome.status}.` +
          (outcome.contract_amendment_id ? " The agreed change was recorded as a contract amendment." : ""),
      });
      setReview(null);
      setReason("");
      setConfirmed(false);
      // Best effort: the decision is already saved, so a failure to mark the notification read must not look like a failed decision.
      try {
        await markChangeRequestNoticeRead(notice.notificationId);
        emitPortalNotificationsChanged();
      } catch {
        // the notification simply stays unread
      }
      notices.reload();
    } catch (error) {
      const failure = describeDecisionFailure(error, "change-request");
      if (failure.settled) {
        setSettled((current) => ({ ...current, [notice.notificationId]: "Not awaiting a decision" }));
        setResult({ tone: "warn", text: failure.message });
        setReview(null);
        notices.reload();
      } else {
        setDialogError(failure.message);
      }
    } finally {
      submittingRef.current = false;
      setBusy(false);
    }
  };

  const card = (notice: ChangeRequestNotice, canDecide: boolean) => {
    const number = requestNumberFromTitle(notice.title);
    return (
      <li key={notice.notificationId} className="cps-cr-card">
        <div className="cps-cr-body">
          <div className="cps-cr-meta">
            <span className="cps-badge info">{number ?? `Ref ${notice.changeRequestId.slice(0, 8)}`}</span>
            {!notice.isRead && !settled[notice.notificationId] ? <span className="cps-badge warn">Awaiting your decision</span> : null}
            {settled[notice.notificationId] ? <span className="cps-badge">{settled[notice.notificationId]}</span> : null}
          </div>
          <div className="cps-item-title">{notice.title}</div>
          <div className="cps-muted">{notice.message}</div>
          <div className="cps-muted">Notification sent {formatPortalDateTime(notice.createdAt)}</div>
        </div>
        <div className="cps-toolbar">
          <button
            type="button"
            className="btn-secondary"
            onClick={() => {
              setDialogError(null);
              setConfirmed(false);
              setReview({ notice, decision: null });
            }}
          >
            {canDecide ? "Review" : "View"}
          </button>
        </div>
      </li>
    );
  };

  return (
    <div className="cp-tickets-page">
      <div className="cp-tickets-header">
        <div>
          <h1>Change Requests</h1>
          <p>Review the cost and timeline impact of requested changes, then approve or reject them.</p>
        </div>
        <div className="cps-toolbar">
          <button type="button" className="btn-primary" onClick={openCreate}>
            Request a change
          </button>
          <button className="btn-secondary" onClick={notices.reload} disabled={notices.loading}>
            Refresh
          </button>
        </div>
      </div>

      {result && <PortalNotice tone={result.tone}>{result.text}</PortalNotice>}

      <div className="cps-panel">
        <div className="cps-head">
          <div>
            <h3>Awaiting your decision</h3>
            <p>Requests appear here when your software team sends their assessment for approval.</p>
          </div>
        </div>
        {notices.error ? (
          <PortalNotice tone="warn">{notices.error}</PortalNotice>
        ) : notices.loading ? (
          <PortalSkeleton rows={3} />
        ) : awaiting.length === 0 ? (
          <PortalEmpty title="Nothing is waiting for your decision">
            When a change request needs your approval, you will see it here and in your notifications.
          </PortalEmpty>
        ) : (
          <ul className="cps-list">{awaiting.map((notice) => card(notice, true))}</ul>
        )}
        {truncated && (
          <PortalNotice>
            Only your {notices.data?.scanned} most recent notifications were checked ({notices.data?.total} in total). Older change requests may
            not be listed.
          </PortalNotice>
        )}
      </div>

      {!notices.loading && earlier.length > 0 && (
        <div className="cps-panel">
          <div className="cps-head">
            <div>
              <h3>Earlier requests</h3>
              <p>Requests you have already opened or decided. The server rejects a second decision on the same request.</p>
            </div>
            <button type="button" className="btn-secondary" onClick={() => setShowEarlier((value) => !value)} aria-expanded={showEarlier}>
              {showEarlier ? "Hide" : `Show ${earlier.length}`}
            </button>
          </div>
          {showEarlier && <ul className="cps-list">{earlier.map((notice) => card(notice, !settled[notice.notificationId]))}</ul>}
        </div>
      )}

      {createOpen && (
        <PortalDialog
          title="Request a change"
          submitLabel="Submit request"
          onClose={closeCreate}
          onSubmit={() => void submitCreate()}
          busy={createAction.busy}
          error={createAction.error}
          submitDisabled={changeInvalid}
        >
          <PortalNotice>
            Describe the change you need. Your project team will assess the cost and timeline impact and ask for your approval before anything is changed.
          </PortalNotice>
          {projects.error ? (
            <PortalNotice tone="warn">{projects.error}</PortalNotice>
          ) : projects.loading ? (
            <PortalSkeleton rows={1} />
          ) : projectList.length === 0 ? (
            <PortalNotice tone="warn">You have no projects yet, so there is nothing to attach a change request to.</PortalNotice>
          ) : (
            <div className="cps-field">
              <label htmlFor="ncr-project">Project *</label>
              <select
                id="ncr-project"
                value={selectedProjectId}
                onChange={(e) => setChange({ ...change, projectId: e.target.value })}
                required
              >
                {projectList.length > 1 && <option value="">Select a project…</option>}
                {projectList.map((project) => (
                  <option key={project.id} value={project.id}>
                    {project.project_number ? `${project.project_number} · ` : ""}
                    {project.name}
                  </option>
                ))}
              </select>
            </div>
          )}
          <div className="cps-field">
            <label htmlFor="ncr-title">Title *</label>
            <input id="ncr-title" minLength={3} maxLength={255} value={change.title} onChange={(e) => setChange({ ...change, title: e.target.value })} required />
          </div>
          <div className="cps-field">
            <label htmlFor="ncr-desc">What should change? *</label>
            <textarea id="ncr-desc" rows={4} value={change.description} onChange={(e) => setChange({ ...change, description: e.target.value })} required />
          </div>
          <div className="cps-field">
            <label htmlFor="ncr-reason">Why is it needed?</label>
            <textarea id="ncr-reason" rows={2} value={change.reason} onChange={(e) => setChange({ ...change, reason: e.target.value })} />
          </div>
          <div className="cps-field">
            <label htmlFor="ncr-priority">Priority</label>
            <select id="ncr-priority" value={change.priority} onChange={(e) => setChange({ ...change, priority: e.target.value as PortalCrPriority })}>
              {PORTAL_CR_PRIORITIES.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>
        </PortalDialog>
      )}

      {review && (
        <PortalDialog
          title={review.decision === "Rejected" ? "Reject change request" : review.decision === "Approved" ? "Approve change request" : "Review change request"}
          submitLabel={review.decision === "Rejected" ? "Reject request" : "Approve request"}
          danger={review.decision === "Rejected"}
          onClose={close}
          onSubmit={() => void submit()}
          busy={busy}
          error={dialogError}
          submitDisabled={
            review.decision === null ||
            (review.decision === "Rejected" && reason.trim() === "") ||
            (review.decision === "Approved" && !confirmed) ||
            !!settled[review.notice.notificationId]
          }
          wide
        >
          <h3 style={{ marginTop: 0 }}>{review.notice.title}</h3>
          <div className="cps-info-block">
            <strong>From your notification</strong>
            <p>{review.notice.message}</p>
            <p className="cps-muted">
              Sent {formatPortalDateTime(review.notice.createdAt)} · Reference {requestNumberFromTitle(review.notice.title) ?? review.notice.changeRequestId.slice(0, 8)}
            </p>
          </div>
          <PortalNotice>
            The portal does not provide the full change request record (its description, technical impact or estimated hours), only the notification
            above. If you need more detail before deciding, ask your project team. Approving records the agreed cost and timeline change as an
            amendment to your contract; rejecting sends your reason back to the team.
          </PortalNotice>

          {settled[review.notice.notificationId] ? (
            <PortalNotice tone="warn">This request is no longer waiting for a decision ({settled[review.notice.notificationId]}).</PortalNotice>
          ) : (
            <>
              <div className="cps-toolbar" role="group" aria-label="Your decision">
                <button
                  type="button"
                  className={review.decision === "Approved" ? "btn-primary" : "btn-secondary"}
                  aria-pressed={review.decision === "Approved"}
                  onClick={() => setReview({ ...review, decision: "Approved" })}
                >
                  Approve
                </button>
                <button
                  type="button"
                  className={review.decision === "Rejected" ? "btn-primary" : "btn-secondary"}
                  style={review.decision === "Rejected" ? { background: "#dc2626" } : undefined}
                  aria-pressed={review.decision === "Rejected"}
                  onClick={() => setReview({ ...review, decision: "Rejected" })}
                >
                  Reject
                </button>
              </div>
              {review.decision === "Approved" && (
                <label className="cps-checkbox" style={{ marginTop: 14 }}>
                  <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
                  <span>I confirm that I am authorised to approve this change and understand it will be recorded on my contract. *</span>
                </label>
              )}
              {review.decision === "Rejected" && (
                <div className="cps-field" style={{ marginTop: 14 }}>
                  <label htmlFor="cr-reject-reason">Why are you rejecting it? *</label>
                  <textarea id="cr-reject-reason" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} required />
                  {reason.length > 0 && reason.trim() === "" && <span className="cps-muted">A reason is required; spaces alone are not accepted.</span>}
                </div>
              )}
            </>
          )}
        </PortalDialog>
      )}
    </div>
  );
}
