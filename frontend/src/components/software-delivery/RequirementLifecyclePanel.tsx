import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  addRequirementAttachment,
  compareRequirementRevisions,
  convertRequirementToEstimate,
  createRequirementRevision,
  getRequirementRevisions,
  transitionRequirementWorkflow,
} from "../../services/softwareRequirementLifecycleService";
import {
  REQUIREMENT_TRANSITIONS,
  REVISION_PRIORITIES,
  type EstimateBillingType,
  type RequirementCompareResult,
  type RequirementDiff,
  type RequirementRevisionUpdate,
  type RequirementWorkflowStatus,
  type RevisionPriority,
} from "../../types/softwareRequirementLifecycle";
import { hasFeaturePermission } from "../../utils/modulePermissions";
import {
  Dialog,
  EmptyState,
  LoadingRows,
  Notice,
  StatusBadge,
  blankToNull,
  formatDate,
  formatDateTime,
  useAction,
  useLoad,
} from "./lifecycleShared";
import AttachmentForm, { SubmittedAttachmentList, type AttachmentPayload, type SubmittedAttachment } from "./AttachmentForm";
import "../../pages/software/SoftwareLifecycle.css";
import type { SoftwareBillingCycle, SoftwareRetainerTerms, SoftwareUnusedHoursPolicy } from "../../types/softwareEstimate";
import { getRetainerError, getRetainerPayload, readRetainerTerms, retainerCycleUnit } from "../../utils/softwareRetainer";

interface RequirementLike {
  id: string;
  title: string;
  description: string;
  software_type: string;
  platforms?: string | null;
  integrations?: string | null;
  min_budget?: number | null;
  max_budget?: number | null;
  currency: string;
  target_date?: string | null;
  priority: string;
}

interface Props {
  requirement: RequirementLike;
  /** Resolves a user id to a display name (the revision API returns only the author's id). */
  userName?: (id: string | null) => string | null;
  /** Called after a change that alters the requirement itself (revision / conversion). */
  onChanged: (message?: string) => void;
}

type SectionKey = "history" | "workflow" | "attachments" | "estimate";
const SECTIONS: { key: SectionKey; label: string }[] = [
  { key: "history", label: "Revisions" },
  { key: "workflow", label: "Approval workflow" },
  { key: "attachments", label: "Attachments" },
  { key: "estimate", label: "Convert to estimate" },
];

const SOFTWARE_TYPES = [
  "Web Application",
  "Mobile Application",
  "Website",
  "API Development",
  "Custom Software",
  "Enterprise Software",
  "Integration",
  "Maintenance",
  "Other",
];

const FIELD_LABELS: Record<string, string> = {
  title: "Title",
  description: "Description",
  software_type: "Software type",
  platforms: "Platforms",
  integrations: "Integrations",
  min_budget: "Minimum budget",
  max_budget: "Maximum budget",
  currency: "Currency",
  target_date: "Target date",
  priority: "Priority",
  status: "Status",
  approval_status: "Approval status",
  internal_notes: "Internal notes",
  customer_visible_notes: "Customer-visible notes",
};

const labelFor = (field: string): string => FIELD_LABELS[field] ?? field.replace(/_/g, " ");

const display = (value: unknown): string => {
  if (value === null || value === undefined || value === "") return "—";
  if (Array.isArray(value)) return value.join(", ") || "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
};

const splitList = (value: string): string[] =>
  value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);

function DiffTable({ diff }: { diff: RequirementDiff | null | undefined }) {
  const entries = Object.entries(diff ?? {});
  if (entries.length === 0) return <p className="swl-muted">No tracked field changed.</p>;
  return (
    <div className="swl-table-scroll">
      <table className="sw-data-table swl-diff-table">
        <thead>
          <tr>
            <th>Field</th>
            <th>Before</th>
            <th>After</th>
          </tr>
        </thead>
        <tbody>
          {entries.map(([field, change]) => (
            <tr key={field}>
              <th scope="row">{labelFor(field)}</th>
              <td className="swl-diff-old">{display(change.old)}</td>
              <td className="swl-diff-new">{display(change.new)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function RequirementLifecyclePanel({ requirement, userName, onChanged }: Props) {
  const { industry } = useParams<{ industry: string }>();
  const canView = hasFeaturePermission("software_requirement.view");
  const canUpdate = hasFeaturePermission("software_requirement.update");
  const canConvert = hasFeaturePermission("software_estimate.create");

  const [section, setSection] = useState<SectionKey>("history");
  const [reloadKey, setReloadKey] = useState(0);
  const revisions = useLoad(() => getRequirementRevisions(requirement.id), [requirement.id, reloadKey], canView);
  const action = useAction();
  const [notice, setNotice] = useState<string | null>(null);
  /** Approval status confirmed by a workflow/revision response in this session (the requirement API does not return it). */
  const [sessionStatus, setSessionStatus] = useState<string | null>(null);
  const [converted, setConverted] = useState<{ estimateId: string; estimateNumber: string } | null>(null);

  const rows = revisions.data ?? [];
  const latest = rows.length ? rows[rows.length - 1] : undefined;
  const recorded = typeof latest?.snapshot?.approval_status === "string" ? (latest.snapshot.approval_status as string) : latest?.status_at_revision ?? null;
  const approvalStatus = sessionStatus ?? recorded ?? "Draft";
  /** null when no revision has been recorded; the requirement record itself does not return a revision number. */
  const currentRevision = latest?.revision_number ?? null;
  const statusSource = sessionStatus
    ? "confirmed by the server in this session"
    : recorded
    ? `as recorded in revision v${latest?.revision_number}`
    : "no revision recorded yet, so the default is shown";
  const authorOf = (id: string | null): string => (id ? userName?.(id) ?? "Another team member" : "System");

  /* ---- revision dialog ---- */
  const [revising, setRevising] = useState<null | {
    title: string;
    description: string;
    softwareType: string;
    platforms: string;
    integrations: string;
    minBudget: string;
    maxBudget: string;
    currency: string;
    targetDate: string;
    priority: string;
    internalNotes: string;
    customerNotes: string;
    summary: string;
  }>(null);

  const openRevision = () => {
    action.setError(null);
    setRevising({
      title: requirement.title ?? "",
      description: requirement.description ?? "",
      softwareType: requirement.software_type ?? "",
      platforms: requirement.platforms ?? "",
      integrations: requirement.integrations ?? "",
      minBudget: requirement.min_budget != null ? String(requirement.min_budget) : "",
      maxBudget: requirement.max_budget != null ? String(requirement.max_budget) : "",
      currency: requirement.currency ?? "INR",
      targetDate: requirement.target_date ?? "",
      priority: requirement.priority ?? "Medium",
      internalNotes: "",
      customerNotes: "",
      summary: "",
    });
  };

  /** Only fields that actually changed are sent, so the revision's diff shows exactly what the user edited. */
  const revisionPayload = useMemo<RequirementRevisionUpdate>(() => {
    if (!revising) return {};
    const payload: RequirementRevisionUpdate = {};
    if (revising.title.trim() !== (requirement.title ?? "")) payload.title = revising.title.trim();
    if (revising.description !== (requirement.description ?? "")) payload.description = revising.description;
    if (revising.softwareType && revising.softwareType !== requirement.software_type) payload.software_type = revising.softwareType;
    if (revising.platforms.trim() !== (requirement.platforms ?? "").trim()) payload.platforms = splitList(revising.platforms);
    if (revising.integrations.trim() !== (requirement.integrations ?? "").trim()) payload.integrations = splitList(revising.integrations);
    const minBudget = revising.minBudget.trim() === "" ? null : Number(revising.minBudget);
    const maxBudget = revising.maxBudget.trim() === "" ? null : Number(revising.maxBudget);
    if (minBudget !== (requirement.min_budget ?? null)) payload.min_budget = minBudget;
    if (maxBudget !== (requirement.max_budget ?? null)) payload.max_budget = maxBudget;
    if (revising.currency.trim() && revising.currency.trim() !== requirement.currency) payload.currency = revising.currency.trim().toUpperCase();
    const target = revising.targetDate === "" ? null : revising.targetDate;
    if (target !== (requirement.target_date ?? null)) payload.target_date = target;
    if (revising.priority !== requirement.priority && (REVISION_PRIORITIES as readonly string[]).includes(revising.priority)) {
      payload.priority = revising.priority as RevisionPriority;
    }
    if (revising.internalNotes.trim()) payload.internal_notes = revising.internalNotes.trim();
    if (revising.customerNotes.trim()) payload.customer_visible_notes = revising.customerNotes.trim();
    if (revising.summary.trim()) payload.change_summary = revising.summary.trim();
    return payload;
  }, [revising, requirement]);

  const revisionHasChanges = Object.keys(revisionPayload).some((key) => key !== "change_summary");
  const budgetInvalid =
    !!revising &&
    ((revising.minBudget !== "" && Number(revising.minBudget) < 0) ||
      (revising.maxBudget !== "" && Number(revising.maxBudget) < 0) ||
      (revising.minBudget !== "" && revising.maxBudget !== "" && Number(revising.minBudget) > Number(revising.maxBudget)));
  const titleInvalid = !!revising && revising.title.trim().length < 2;

  const submitRevision = () =>
    action.run(
      () => createRequirementRevision(requirement.id, revisionPayload),
      (result) => {
        setRevising(null);
        setSessionStatus(result.approval_status);
        setComparison(null);
        setFromRev("");
        setToRev("");
        setReloadKey((key) => key + 1);
        const message = `Revision v${result.revision_number} created. Approval status is ${result.approval_status}.`;
        setNotice(message);
        onChanged(message);
      }
    );

  /* ---- compare ---- */
  const [fromRev, setFromRev] = useState<number | "">("");
  const [toRev, setToRev] = useState<number | "">("");
  const [comparison, setComparison] = useState<RequirementCompareResult | null>(null);
  const compareAction = useAction();

  const runCompare = () => {
    if (fromRev === "" || toRev === "") return;
    setComparison(null);
    void compareAction.run(() => compareRequirementRevisions(requirement.id, fromRev, toRev), setComparison);
  };

  /* ---- workflow ---- */
  const [rejecting, setRejecting] = useState<string | null>(null);
  const [workflowNotes, setWorkflowNotes] = useState("");
  const workflowAction = useAction();
  const nextStatuses = REQUIREMENT_TRANSITIONS[approvalStatus] ?? [];

  const moveTo = (target: RequirementWorkflowStatus, reason?: string) =>
    workflowAction.run(
      () =>
        transitionRequirementWorkflow(requirement.id, {
          target_status: target,
          notes: blankToNull(workflowNotes),
          rejection_reason: reason ? reason.trim() : null,
        }),
      (result) => {
        setSessionStatus(result.approval_status);
        setRejecting(null);
        setWorkflowNotes("");
        setNotice(
          result.approval_status === "Customer Review"
            ? "Sent for customer review. The customer has been notified."
            : `Approval status is now ${result.approval_status}.`
        );
        onChanged();
      }
    );

  const [rejectReason, setRejectReason] = useState("");

  /* ---- attachments: the API cannot list earlier ones, so only server-confirmed submissions of this visit are shown ---- */
  const [attached, setAttached] = useState<SubmittedAttachment[]>([]);

  const submitAttachment = async (payload: AttachmentPayload): Promise<void> => {
    const result = await addRequirementAttachment(requirement.id, payload);
    setAttached((current) => [
      {
        id: result.id,
        fileName: result.file_name,
        fileUrl: result.file_url,
        customerVisible: result.is_customer_visible,
        context: `Revision v${result.revision_number}`,
        mimeType: payload.mime_type,
        fileSize: payload.file_size,
        submittedAt: result.created_at,
        submittedAtSource: "server",
      },
      ...current,
    ]);
    setNotice(`Attachment "${result.file_name}" saved to revision v${result.revision_number}.`);
  };

  /* ---- convert ---- */
  const [retainer, setRetainer] = useState<SoftwareRetainerTerms>(() => readRetainerTerms({}));
  const [convertForm, setConvertForm] = useState<{ title: string; billing: EstimateBillingType; rate: string; currency: string; expiry: string; terms: string }>({
    title: "",
    billing: "Fixed Price",
    rate: "",
    currency: requirement.currency ?? "INR",
    expiry: "",
    terms: "",
  });
  const convertAction = useAction();
  const convertInvalid =
    (convertForm.billing === "Time & Material" && !(Number(convertForm.rate) > 0)) ||
    (convertForm.billing === "Monthly Retainer" && getRetainerError(retainer) !== null) ||
    convertForm.title.length > 255;
  const setRetainerNumber = (field: "retainer_amount" | "included_hours" | "overage_hourly_rate", value: string) =>
    setRetainer((prev) => ({ ...prev, [field]: value === "" ? null : Number(value) }));

  const submitConvert = () =>
    convertAction.run(
      () =>
        convertRequirementToEstimate(requirement.id, {
          title: blankToNull(convertForm.title),
          billing_type: convertForm.billing,
          hourly_rate: convertForm.billing === "Time & Material" ? Number(convertForm.rate) : null,
          ...getRetainerPayload(convertForm.billing, retainer),
          currency: blankToNull(convertForm.currency)?.toUpperCase() ?? null,
          expiry_date: convertForm.expiry === "" ? null : convertForm.expiry,
          terms_and_conditions: blankToNull(convertForm.terms),
        }),
      (result) => {
        setConverted({ estimateId: result.estimate_id, estimateNumber: result.estimate_number });
        setSessionStatus("Converted");
        setReloadKey((key) => key + 1);
        const message = `Estimate ${result.estimate_number} created as a draft from this requirement.`;
        setNotice(message);
        onChanged(message);
      }
    );

  if (!canView) return null;

  return (
    <section className="swl-panel" aria-label="Requirement lifecycle">
      <div className="swl-panel-head">
        <div>
          <h3>Requirement lifecycle</h3>
          <p>
            {currentRevision !== null ? `Latest recorded revision v${currentRevision}` : "No revision recorded yet"} · Approval status:{" "}
            <StatusBadge status={approvalStatus} />
            <span className="swl-muted"> ({statusSource})</span>
          </p>
        </div>
        {canUpdate && (
          <button type="button" className="sw-btn-primary" onClick={openRevision}>
            Create revision
          </button>
        )}
      </div>

      {notice && <Notice>{notice}</Notice>}
      {revisions.forbidden && <Notice tone="warn">You do not have permission to view requirement revisions.</Notice>}
      {revisions.error && !revisions.forbidden && <Notice tone="warn">{revisions.error}</Notice>}

      <div className="swl-tabs" role="tablist" aria-label="Requirement lifecycle sections">
        {SECTIONS.map((item) => (
          <button
            key={item.key}
            type="button"
            role="tab"
            aria-selected={section === item.key}
            className={`swl-tab${section === item.key ? " active" : ""}`}
            onClick={() => setSection(item.key)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {section === "history" && (
        <div role="tabpanel">
          {latest && (
            <div className="swl-latest-card" aria-label="Latest revision">
              <div>
                <span className="swl-muted">Latest revision</span>
                <strong>v{latest.revision_number}</strong>
              </div>
              <div>
                <span className="swl-muted">Recorded status</span>
                <StatusBadge status={latest.status_at_revision} />
              </div>
              <div>
                <span className="swl-muted">Saved by</span>
                <strong>{authorOf(latest.created_by)}</strong>
              </div>
              <div>
                <span className="swl-muted">Saved on</span>
                <strong>{formatDateTime(latest.created_at)}</strong>
              </div>
            </div>
          )}
          <p className="swl-muted" style={{ marginTop: 0 }}>
            The requirement record does not return its revision number, approval status or linked estimate, so these values come from the
            revision history and from the actions you take on this screen.
          </p>

          {revisions.loading ? (
            <LoadingRows rows={3} />
          ) : rows.length === 0 && !revisions.error ? (
            <EmptyState title="No revisions recorded yet">The first revision is saved when this requirement is changed through a revision.</EmptyState>
          ) : (
            <ol className="swl-timeline">
              {[...rows].reverse().map((revision, index) => {
                const changed = revision.changes_diff ? Object.keys(revision.changes_diff).length : 0;
                return (
                  <li key={revision.id}>
                    <div className="swl-timeline-head">
                      <strong>Revision v{revision.revision_number}</strong>
                      {index === 0 ? <span className="sw-badge swl-tone-info">Latest</span> : null}
                      <StatusBadge status={revision.status_at_revision} />
                      <span className="swl-muted">
                        {authorOf(revision.created_by)} · {formatDateTime(revision.created_at)}
                      </span>
                    </div>
                    <p>{revision.change_summary || (revision.changes_diff ? "No summary provided." : "Initial baseline snapshot.")}</p>
                    {changed > 0 ? (
                      <details>
                        <summary>
                          {changed} field{changed === 1 ? "" : "s"} changed
                        </summary>
                        <DiffTable diff={revision.changes_diff} />
                      </details>
                    ) : null}
                    {revision.customer_visible_notes ? <p className="swl-muted">Customer note: {revision.customer_visible_notes}</p> : null}
                    {revision.internal_notes ? <p className="swl-muted">Internal note: {revision.internal_notes}</p> : null}
                  </li>
                );
              })}
            </ol>
          )}

          {rows.length >= 2 && (
            <div className="swl-compare">
              <h4>Compare two revisions</h4>
              <div className="swl-toolbar">
                <label>
                  From{" "}
                  <select className="sw-form-select" value={fromRev} onChange={(e) => setFromRev(e.target.value === "" ? "" : Number(e.target.value))}>
                    <option value="">Select…</option>
                    {rows.map((r) => (
                      <option key={r.id} value={r.revision_number}>
                        v{r.revision_number}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  To{" "}
                  <select className="sw-form-select" value={toRev} onChange={(e) => setToRev(e.target.value === "" ? "" : Number(e.target.value))}>
                    <option value="">Select…</option>
                    {rows.map((r) => (
                      <option key={r.id} value={r.revision_number}>
                        v{r.revision_number}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="button"
                  className="sw-btn-secondary"
                  onClick={() => {
                    const previous = rows[rows.length - 2];
                    if (previous && latest) {
                      setFromRev(previous.revision_number);
                      setToRev(latest.revision_number);
                      setComparison(null);
                    }
                  }}
                >
                  Latest vs previous
                </button>
                <button type="button" className="sw-btn-secondary" disabled={fromRev === "" || toRev === "" || fromRev === toRev || compareAction.busy} onClick={runCompare}>
                  {compareAction.busy ? "Comparing…" : "Compare"}
                </button>
              </div>
              {fromRev !== "" && toRev !== "" && fromRev === toRev && <Notice>Pick two different revisions to see what changed.</Notice>}
              {compareAction.error && <Notice tone="warn">{compareAction.error}</Notice>}
              {comparison && (
                <>
                  <p className="swl-muted">
                    Changes from v{comparison.from_revision} to v{comparison.to_revision}: {Object.keys(comparison.diff).length} field
                    {Object.keys(comparison.diff).length === 1 ? "" : "s"}
                  </p>
                  <DiffTable diff={comparison.diff} />
                </>
              )}
            </div>
          )}
        </div>
      )}

      {section === "workflow" && (
        <div role="tabpanel">
          <Notice>
            The requirement list does not return its approval status. The status shown is the one recorded in the latest revision, updated with
            every change made from this screen.
          </Notice>
          {!canUpdate ? (
            <p className="swl-muted">You can view the approval status but need requirement update access to change it.</p>
          ) : nextStatuses.length === 0 ? (
            <p className="swl-muted">No further approval steps are available from “{approvalStatus}”.</p>
          ) : (
            <>
              <div className="sw-form-group">
                <label htmlFor="wf-notes">Notes (optional)</label>
                <textarea id="wf-notes" className="sw-form-textarea" value={workflowNotes} onChange={(e) => setWorkflowNotes(e.target.value)} />
              </div>
              <div className="swl-toolbar">
                {nextStatuses.map((target) =>
                  target === "Rejected" ? (
                    <button
                      key={target}
                      type="button"
                      className="sw-btn-secondary"
                      disabled={workflowAction.busy}
                      onClick={() => {
                        workflowAction.setError(null);
                        setRejectReason("");
                        setRejecting(target);
                      }}
                    >
                      Reject
                    </button>
                  ) : (
                    <button key={target} type="button" className={target === "Approved" ? "sw-btn-primary" : "sw-btn-secondary"} disabled={workflowAction.busy} onClick={() => void moveTo(target)}>
                      {workflowAction.busy ? "Working…" : `Move to ${target}`}
                    </button>
                  )
                )}
              </div>
              {workflowAction.error && !rejecting && <Notice tone="warn">{workflowAction.error}</Notice>}
            </>
          )}
        </div>
      )}

      {section === "attachments" && (
        <div role="tabpanel">
          {canUpdate ? (
            <AttachmentForm idPrefix="req-att" defaultCustomerVisible onSubmit={submitAttachment} />
          ) : (
            <p className="swl-muted">You need requirement update access to add attachments.</p>
          )}
          <SubmittedAttachmentList items={attached} />
        </div>
      )}

      {section === "estimate" && (
        <div role="tabpanel">
          {converted ? (
            <Notice>
              Estimate {converted.estimateNumber} was created.{" "}
              {industry ? <Link to={`/${industry}/software-estimates`}>Open estimates</Link> : null}
            </Notice>
          ) : null}
          {!canConvert ? (
            <p className="swl-muted">Creating an estimate needs estimate create access.</p>
          ) : (
            <>
              {approvalStatus !== "Approved" && (
                <Notice tone="warn">
                  The requirement must be Approved before it can be converted (current: {approvalStatus}). The server rejects the request otherwise.
                </Notice>
              )}
              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  if (!convertInvalid) void submitConvert();
                }}
              >
                <div className="sw-form-group">
                  <label htmlFor="cv-title">Estimate title</label>
                  <input id="cv-title" className="sw-form-input" maxLength={255} placeholder="Defaults to “Estimate — requirement title”" value={convertForm.title} onChange={(e) => setConvertForm({ ...convertForm, title: e.target.value })} />
                </div>
                <div className="sw-form-row">
                  <div className="sw-form-group">
                    <label htmlFor="cv-billing">Billing type</label>
                    <select id="cv-billing" className="sw-form-select" value={convertForm.billing} onChange={(e) => setConvertForm({ ...convertForm, billing: e.target.value as EstimateBillingType })}>
                      <option value="Fixed Price">Fixed Price</option>
                      <option value="Time & Material">Time &amp; Material</option>
                      <option value="Monthly Retainer">Monthly Retainer</option>
                    </select>
                  </div>
                  {convertForm.billing === "Time & Material" && (
                    <div className="sw-form-group">
                      <label htmlFor="cv-rate">Hourly rate *</label>
                      <input id="cv-rate" className="sw-form-input" type="number" min="0.01" step="0.01" value={convertForm.rate} onChange={(e) => setConvertForm({ ...convertForm, rate: e.target.value })} />
                    </div>
                  )}
                </div>
                {convertForm.billing === "Monthly Retainer" && (
                  <>
                    <div className="sw-form-row">
                      <div className="sw-form-group">
                        <label htmlFor="cv-fee">Retainer fee per {retainerCycleUnit(retainer.billing_cycle)} *</label>
                        <input id="cv-fee" className="sw-form-input" type="number" min="0.01" step="0.01" value={retainer.retainer_amount ?? ""} onChange={(e) => setRetainerNumber("retainer_amount", e.target.value)} />
                      </div>
                      <div className="sw-form-group">
                        <label htmlFor="cv-cycle">Billing cycle *</label>
                        <select id="cv-cycle" className="sw-form-select" value={retainer.billing_cycle ?? "Monthly"} onChange={(e) => setRetainer((prev) => ({ ...prev, billing_cycle: e.target.value as SoftwareBillingCycle }))}>
                          <option value="Monthly">Monthly</option>
                          <option value="Quarterly">Quarterly</option>
                          <option value="Annual">Annual</option>
                        </select>
                      </div>
                    </div>
                    <div className="sw-form-row">
                      <div className="sw-form-group">
                        <label htmlFor="cv-hours">Included hours</label>
                        <input id="cv-hours" className="sw-form-input" type="number" min="0" step="0.5" value={retainer.included_hours ?? ""} onChange={(e) => setRetainerNumber("included_hours", e.target.value)} />
                      </div>
                      <div className="sw-form-group">
                        <label htmlFor="cv-extra">Extra hour rate</label>
                        <input id="cv-extra" className="sw-form-input" type="number" min="0.01" step="0.01" value={retainer.overage_hourly_rate ?? ""} onChange={(e) => setRetainerNumber("overage_hourly_rate", e.target.value)} />
                      </div>
                      <div className="sw-form-group">
                        <label htmlFor="cv-unused">Unused hours</label>
                        <select id="cv-unused" className="sw-form-select" value={retainer.unused_hours_policy ?? "Expire"} onChange={(e) => setRetainer((prev) => ({ ...prev, unused_hours_policy: e.target.value as SoftwareUnusedHoursPolicy }))}>
                          <option value="Expire">Expire</option>
                          <option value="Carry Forward">Carry Forward</option>
                        </select>
                      </div>
                    </div>
                  </>
                )}
                <div className="sw-form-row">
                  <div className="sw-form-group">
                    <label htmlFor="cv-cur">Currency</label>
                    <input id="cv-cur" className="sw-form-input" maxLength={10} value={convertForm.currency} onChange={(e) => setConvertForm({ ...convertForm, currency: e.target.value })} />
                  </div>
                  <div className="sw-form-group">
                    <label htmlFor="cv-exp">Expiry date</label>
                    <input id="cv-exp" className="sw-form-input" type="date" value={convertForm.expiry} onChange={(e) => setConvertForm({ ...convertForm, expiry: e.target.value })} />
                  </div>
                </div>
                <div className="sw-form-group">
                  <label htmlFor="cv-terms">Terms &amp; conditions</label>
                  <textarea id="cv-terms" className="sw-form-textarea" value={convertForm.terms} onChange={(e) => setConvertForm({ ...convertForm, terms: e.target.value })} />
                </div>
                <p className="swl-muted">The draft estimate total is taken from the requirement's budget; line items are added on the Estimates page.</p>
                {convertAction.error && <Notice tone="warn">{convertAction.error}</Notice>}
                <div className="swl-toolbar" style={{ marginTop: 10 }}>
                  <button type="submit" className="sw-btn-primary" disabled={convertInvalid || convertAction.busy}>
                    {convertAction.busy ? "Creating…" : "Create estimate"}
                  </button>
                </div>
              </form>
            </>
          )}
        </div>
      )}

      {revising && (
        <Dialog
          title="Create requirement revision"
          submitLabel="Save revision"
          onClose={() => !action.busy && setRevising(null)}
          onSubmit={submitRevision}
          busy={action.busy}
          error={action.error}
          submitDisabled={!revisionHasChanges || budgetInvalid || titleInvalid}
          wide
        >
          <Notice>
            Saving records the next revision. If the requirement is Approved or Converted it returns to Draft for re-approval. Only changed
            fields are recorded.
          </Notice>
          <div className="sw-form-group">
            <label htmlFor="rv-title">Title *</label>
            <input id="rv-title" className="sw-form-input" maxLength={255} value={revising.title} onChange={(e) => setRevising({ ...revising, title: e.target.value })} />
          </div>
          <div className="sw-form-group">
            <label htmlFor="rv-desc">Description</label>
            <textarea id="rv-desc" className="sw-form-textarea" value={revising.description} onChange={(e) => setRevising({ ...revising, description: e.target.value })} />
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="rv-type">Software type</label>
              <select id="rv-type" className="sw-form-select" value={revising.softwareType} onChange={(e) => setRevising({ ...revising, softwareType: e.target.value })}>
                {!SOFTWARE_TYPES.includes(revising.softwareType) && revising.softwareType ? <option value={revising.softwareType}>{revising.softwareType}</option> : null}
                {SOFTWARE_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
            <div className="sw-form-group">
              <label htmlFor="rv-priority">Priority</label>
              <select id="rv-priority" className="sw-form-select" value={revising.priority} onChange={(e) => setRevising({ ...revising, priority: e.target.value })}>
                {!(REVISION_PRIORITIES as readonly string[]).includes(revising.priority) ? <option value={revising.priority}>{revising.priority} (unchanged)</option> : null}
                {REVISION_PRIORITIES.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="rv-plat">Platforms (comma separated)</label>
              <input id="rv-plat" className="sw-form-input" value={revising.platforms} onChange={(e) => setRevising({ ...revising, platforms: e.target.value })} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="rv-int">Integrations (comma separated)</label>
              <input id="rv-int" className="sw-form-input" value={revising.integrations} onChange={(e) => setRevising({ ...revising, integrations: e.target.value })} />
            </div>
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="rv-min">Minimum budget</label>
              <input id="rv-min" className="sw-form-input" type="number" min="0" step="0.01" value={revising.minBudget} onChange={(e) => setRevising({ ...revising, minBudget: e.target.value })} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="rv-max">Maximum budget</label>
              <input id="rv-max" className="sw-form-input" type="number" min="0" step="0.01" value={revising.maxBudget} onChange={(e) => setRevising({ ...revising, maxBudget: e.target.value })} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="rv-cur">Currency</label>
              <input id="rv-cur" className="sw-form-input" maxLength={10} value={revising.currency} onChange={(e) => setRevising({ ...revising, currency: e.target.value })} />
            </div>
          </div>
          {budgetInvalid && <Notice tone="warn">Budgets cannot be negative and the minimum cannot exceed the maximum.</Notice>}
          <div className="sw-form-group">
            <label htmlFor="rv-target">Target date {requirement.target_date ? `(was ${formatDate(requirement.target_date)})` : ""}</label>
            <input id="rv-target" className="sw-form-input" type="date" value={revising.targetDate} onChange={(e) => setRevising({ ...revising, targetDate: e.target.value })} />
          </div>
          <div className="sw-form-group">
            <label htmlFor="rv-summary">Change summary</label>
            <input id="rv-summary" className="sw-form-input" maxLength={500} placeholder="Why was this changed?" value={revising.summary} onChange={(e) => setRevising({ ...revising, summary: e.target.value })} />
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="rv-int-notes">Internal notes</label>
              <textarea id="rv-int-notes" className="sw-form-textarea" value={revising.internalNotes} onChange={(e) => setRevising({ ...revising, internalNotes: e.target.value })} />
            </div>
            <div className="sw-form-group">
              <label htmlFor="rv-cust-notes">Notes visible to the customer</label>
              <textarea id="rv-cust-notes" className="sw-form-textarea" value={revising.customerNotes} onChange={(e) => setRevising({ ...revising, customerNotes: e.target.value })} />
            </div>
          </div>
        </Dialog>
      )}

      {rejecting && (
        <Dialog
          title="Reject requirement"
          submitLabel="Reject requirement"
          onClose={() => !workflowAction.busy && setRejecting(null)}
          onSubmit={() => void moveTo("Rejected", rejectReason)}
          busy={workflowAction.busy}
          error={workflowAction.error}
          submitDisabled={rejectReason.trim() === ""}
        >
          <div className="sw-form-group">
            <label htmlFor="rj-reason">Rejection reason *</label>
            <textarea id="rj-reason" className="sw-form-textarea" value={rejectReason} onChange={(e) => setRejectReason(e.target.value)} required />
          </div>
        </Dialog>
      )}
    </section>
  );
}
