import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  confirmAiRequirement,
  getAiConversation,
  getAiStatus,
  listAiConversations,
  reviseAiRequirement,
  sendAiMessage,
  startAiConversation,
  type AiConversation,
} from "../../services/customerPortalAiService";
import {
  PortalBadge,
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

const FIELD_LABELS: Record<string, string> = {
  project_type: "Project type",
  title: "Title",
  business_objective: "Business objective",
  features: "Key features",
  user_roles: "User roles",
  expected_users: "Expected users",
  platforms: "Platforms",
  integrations: "Integrations",
  security_requirements: "Security requirements",
  design_preferences: "Design preferences",
  technology_preferences: "Technology preferences",
  min_budget: "Minimum budget",
  max_budget: "Maximum budget",
  currency: "Currency",
  timeline: "Timeline",
  target_date: "Target date",
  priority: "Priority",
  other_business_requirements: "Other requirements",
  buy_or_rent: "Buy / rent",
  city: "City",
  locality: "Locality",
  property_type: "Property type",
  bedrooms: "Bedrooms",
  amenities: "Amenities",
  parking: "Parking",
  possession_timeline: "Possession timeline",
  additional_preferences: "Additional preferences",
  area_unit: "Area unit",
  min_area: "Minimum area",
  max_area: "Maximum area",
};

const SOFTWARE_TYPES = ["Website", "Web Application", "Mobile Application", "API Development", "Custom Software", "Enterprise Software", "Integration", "Maintenance", "Other"];

const labelFor = (key: string): string => FIELD_LABELS[key] ?? key.replace(/_/g, " ");
const showValue = (value: unknown): string => {
  if (value === null || value === undefined || value === "") return "—";
  if (Array.isArray(value)) return value.length ? value.join(", ") : "—";
  return String(value);
};

const STATUS_LABEL: Record<string, string> = {
  Active: "Collecting details",
  Ready_For_Confirmation: "Ready to confirm",
  Confirmed: "Confirmed",
  Revision_In_Progress: "Revision in progress",
  Closed: "Closed",
};

const splitList = (value: string): string[] => value.split(",").map((v) => v.trim()).filter(Boolean);

/**
 * Chat-style requirement collection. Replies come from the server (local AI model plus deterministic validation); when the
 * assistant is offline the page says so and still shows what the API returns instead of inventing answers.
 */
export default function CustomerPortalAiAssistant() {
  const status = usePortalLoad(getAiStatus, [], "The assistant status could not be checked.");
  const conversations = usePortalLoad(() => listAiConversations(), [], "Unable to load your earlier conversations.");
  const [conversation, setConversation] = useState<AiConversation | null>(null);
  const [draft, setDraft] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [reviseOpen, setReviseOpen] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [customerNotes, setCustomerNotes] = useState("");
  const [revise, setRevise] = useState({ message: "", projectType: "", objective: "", features: "", timeline: "", minBudget: "", maxBudget: "" });
  const chatEnd = useRef<HTMLDivElement | null>(null);

  const chat = usePortalAction();
  const open = usePortalAction();
  const confirm = usePortalAction();
  const reviseAction = usePortalAction();

  useEffect(() => {
    chatEnd.current?.scrollIntoView?.({ block: "end" });
  }, [conversation?.messages.length]);

  const startOrResume = (forceNew: boolean) =>
    open.run(
      () => startAiConversation({ force_new: forceNew }),
      (result) => {
        setConversation(result);
        setNotice(forceNew ? "Started a new conversation." : null);
        conversations.reload();
      },
      "The conversation could not be started."
    );

  const openExisting = (id: string) =>
    open.run(() => getAiConversation(id), setConversation, "The conversation could not be opened.");

  const send = () => {
    const text = draft.trim();
    if (!conversation || !text) return;
    void chat.run(
      () => sendAiMessage(conversation.id, text),
      (result) => {
        setConversation(result);
        setDraft("");
      },
      "Your message could not be sent."
    );
  };

  const submitConfirm = () => {
    if (!conversation) return;
    void confirm.run(
      () => confirmAiRequirement(conversation.id, customerNotes.trim() || null),
      (result) => {
        setConversation(result);
        setConfirmOpen(false);
        setCustomerNotes("");
        setNotice("Thank you. Your requirement was confirmed and shared with your software team.");
        conversations.reload();
      },
      "The requirement could not be confirmed."
    );
  };

  const reviseHasInput =
    revise.message.trim() !== "" || revise.projectType !== "" || revise.objective.trim() !== "" || revise.features.trim() !== "" || revise.timeline.trim() !== "" || revise.minBudget !== "" || revise.maxBudget !== "";

  const submitRevise = () => {
    if (!conversation) return;
    const updates: Record<string, unknown> = {};
    if (revise.projectType) updates.project_type = revise.projectType;
    if (revise.objective.trim()) updates.business_objective = revise.objective.trim();
    if (revise.features.trim()) updates.features = splitList(revise.features);
    if (revise.timeline.trim()) updates.timeline = revise.timeline.trim();
    if (revise.minBudget !== "") updates.min_budget = Number(revise.minBudget);
    if (revise.maxBudget !== "") updates.max_budget = Number(revise.maxBudget);
    void reviseAction.run(
      () =>
        reviseAiRequirement(conversation.id, {
          correction_message: revise.message.trim() || null,
          field_updates: Object.keys(updates).length ? updates : null,
        }),
      (result) => {
        setConversation(result);
        setReviseOpen(false);
        setRevise({ message: "", projectType: "", objective: "", features: "", timeline: "", minBudget: "", maxBudget: "" });
        setNotice("Your changes were applied. Please review the summary again.");
      },
      "Your changes could not be applied."
    );
  };

  const closed = conversation?.status === "Closed";
  const confirmed = conversation?.status === "Confirmed";
  const canSend = !!conversation && !closed && !confirmed;
  const extracted = Object.entries(conversation?.extracted_data_json ?? {}).filter(([, value]) => value !== null && value !== "" && !(Array.isArray(value) && value.length === 0));
  const revisionBudgetInvalid = revise.minBudget !== "" && revise.maxBudget !== "" && Number(revise.minBudget) > Number(revise.maxBudget);

  return (
    <div className="cp-tickets-page">
      <div className="cp-tickets-header">
        <div>
          <h1>AI Requirement Assistant</h1>
          <p>Describe your project in your own words. The assistant asks follow-up questions and prepares a summary for you to confirm.</p>
        </div>
      </div>

      <PortalNotice>
        Replies on this page are written automatically by an AI assistant and checked by the system. They are not messages from a person. To
        talk to your software team, use <Link to="/portal/chat">Messages</Link>.
      </PortalNotice>

      {status.loading ? null : status.error ? (
        <PortalNotice tone="warn">{status.error}</PortalNotice>
      ) : status.data ? (
        <PortalNotice tone={status.data.assistant_ready ? "good" : "warn"}>
          {status.data.message}
          {!status.data.assistant_ready && " You can still answer the questions below; the assistant will ask for the details it needs without AI help."}
        </PortalNotice>
      ) : null}
      {notice && <PortalNotice tone="good">{notice}</PortalNotice>}
      {open.error && <PortalNotice tone="warn">{open.error}</PortalNotice>}

      {!conversation ? (
        <div className="cps-panel">
          <div className="cps-head">
            <div>
              <h3>Your conversations</h3>
              <p>Continue where you left off or start a new one.</p>
            </div>
            <div className="cps-toolbar">
              <button type="button" className="btn-primary" disabled={open.busy} onClick={() => void startOrResume(false)}>
                {open.busy ? "Opening…" : "Start or resume"}
              </button>
              <button type="button" className="btn-secondary" disabled={open.busy} onClick={() => void startOrResume(true)}>
                New conversation
              </button>
            </div>
          </div>
          {conversations.loading ? (
            <PortalSkeleton rows={3} />
          ) : conversations.error ? (
            <PortalNotice tone="warn">{conversations.error}</PortalNotice>
          ) : (conversations.data ?? []).length === 0 ? (
            <PortalEmpty title="No conversations yet">Press “Start or resume” to begin.</PortalEmpty>
          ) : (
            <ul className="cps-list">
              {(conversations.data ?? []).map((item) => (
                <li key={item.id}>
                  <div>
                    <div className="cps-item-title">
                      {STATUS_LABEL[item.status] ?? item.status} · revision {item.revision_number}
                    </div>
                    <div className="cps-muted">Updated {formatPortalDateTime(item.updated_at)}</div>
                  </div>
                  <button type="button" className="btn-secondary" disabled={open.busy} onClick={() => void openExisting(item.id)}>
                    Open
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : (
        <div className="cps-row" style={{ alignItems: "start" }}>
          <div className="cps-panel" style={{ gridColumn: "span 2" }}>
            <div className="cps-head">
              <div>
                <h3>Conversation</h3>
                <PortalBadge status={STATUS_LABEL[conversation.status] ?? conversation.status} />
              </div>
              <button type="button" className="btn-secondary" onClick={() => { setConversation(null); setNotice(null); conversations.reload(); }}>
                All conversations
              </button>
            </div>

            <div className="cps-chat" role="log" aria-live="polite" aria-label="Conversation messages">
              {conversation.messages.length === 0 ? (
                <PortalEmpty title="Say hello">Tell the assistant what you would like to build.</PortalEmpty>
              ) : (
                conversation.messages.map((message) => (
                  <div key={message.id} className={`cps-bubble ${message.sender_role === "user" ? "user" : "assistant"}`}>
                    <span className="sr-only">{message.sender_role === "user" ? "You: " : "AI assistant: "}</span>
                    {message.content}
                    <small>{formatPortalDateTime(message.created_at)}</small>
                  </div>
                ))
              )}
              {chat.busy && <div className="cps-bubble assistant" aria-busy="true">Thinking…</div>}
              <div ref={chatEnd} />
            </div>

            {chat.error && <PortalNotice tone="warn">{chat.error}</PortalNotice>}
            {closed && <PortalNotice>This conversation is closed. Start a new one to continue.</PortalNotice>}
            {confirmed && <PortalNotice tone="good">This requirement is confirmed. Use “Change details” to revise it.</PortalNotice>}

            {canSend && (
              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  send();
                }}
              >
                <div className="cps-field">
                  <label htmlFor="ai-message">Your message</label>
                  <textarea
                    id="ai-message"
                    rows={3}
                    maxLength={4000}
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
                        e.preventDefault();
                        send();
                      }
                    }}
                    disabled={chat.busy}
                  />
                  <span className="cps-muted">Ctrl + Enter to send</span>
                </div>
                <button type="submit" className="btn-primary" disabled={chat.busy || draft.trim() === ""}>
                  {chat.busy ? "Sending…" : "Send"}
                </button>
              </form>
            )}
          </div>

          <div className="cps-panel">
            <h3>What I understood</h3>
            {extracted.length === 0 ? (
              <p className="cps-muted">Nothing captured yet.</p>
            ) : (
              <dl style={{ margin: "10px 0 0", display: "grid", gap: 8 }}>
                {extracted.map(([key, value]) => (
                  <div key={key}>
                    <dt className="cps-muted">{labelFor(key)}</dt>
                    <dd style={{ margin: 0 }}>{showValue(value)}</dd>
                  </div>
                ))}
              </dl>
            )}
            {conversation.missing_fields_json.length > 0 && (
              <PortalNotice tone="warn">Still needed: {conversation.missing_fields_json.map(labelFor).join(", ")}.</PortalNotice>
            )}
            {conversation.unclear_fields_json.length > 0 && (
              <PortalNotice tone="warn">Needs clarification: {conversation.unclear_fields_json.join("; ")}.</PortalNotice>
            )}

            <div className="cps-toolbar" style={{ marginTop: 14 }}>
              {conversation.status === "Ready_For_Confirmation" && (
                <button type="button" className="btn-primary" onClick={() => { confirm.setError(null); setConfirmOpen(true); }}>
                  Confirm requirement
                </button>
              )}
              {!closed && (
                <button type="button" className="btn-secondary" onClick={() => { reviseAction.setError(null); setReviseOpen(true); }}>
                  Change details
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {confirmOpen && conversation && (
        <PortalDialog title="Confirm requirement" submitLabel="Confirm and share" onClose={() => !confirm.busy && setConfirmOpen(false)} onSubmit={submitConfirm} busy={confirm.busy} error={confirm.error} wide>
          <PortalNotice>Confirming saves this requirement and shares it with your software team. You can still revise it later.</PortalNotice>
          {conversation.summary_text && <pre style={{ whiteSpace: "pre-wrap", fontFamily: "inherit", fontSize: "0.88rem" }}>{conversation.summary_text}</pre>}
          <div className="cps-field">
            <label htmlFor="ai-notes">Notes for the team (optional)</label>
            <textarea id="ai-notes" rows={3} maxLength={2000} value={customerNotes} onChange={(e) => setCustomerNotes(e.target.value)} />
          </div>
        </PortalDialog>
      )}

      {reviseOpen && conversation && (
        <PortalDialog
          title="Change details"
          submitLabel="Apply changes"
          onClose={() => !reviseAction.busy && setReviseOpen(false)}
          onSubmit={submitRevise}
          busy={reviseAction.busy}
          error={reviseAction.error}
          submitDisabled={!reviseHasInput || revisionBudgetInvalid}
          wide
        >
          <div className="cps-field">
            <label htmlFor="rv-msg">Tell the assistant what to correct</label>
            <textarea id="rv-msg" rows={3} maxLength={4000} value={revise.message} onChange={(e) => setRevise({ ...revise, message: e.target.value })} />
          </div>
          <p className="cps-muted">Or set specific fields directly (leave blank to keep the current value):</p>
          <div className="cps-row">
            <div className="cps-field">
              <label htmlFor="rv-type">Project type</label>
              <select id="rv-type" value={revise.projectType} onChange={(e) => setRevise({ ...revise, projectType: e.target.value })}>
                <option value="">Keep current</option>
                {SOFTWARE_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
            <div className="cps-field">
              <label htmlFor="rv-timeline">Timeline</label>
              <input id="rv-timeline" value={revise.timeline} onChange={(e) => setRevise({ ...revise, timeline: e.target.value })} />
            </div>
          </div>
          <div className="cps-field">
            <label htmlFor="rv-objective">Business objective</label>
            <textarea id="rv-objective" rows={2} value={revise.objective} onChange={(e) => setRevise({ ...revise, objective: e.target.value })} />
          </div>
          <div className="cps-field">
            <label htmlFor="rv-features">Key features (comma separated)</label>
            <input id="rv-features" value={revise.features} onChange={(e) => setRevise({ ...revise, features: e.target.value })} />
          </div>
          <div className="cps-row">
            <div className="cps-field">
              <label htmlFor="rv-min">Minimum budget</label>
              <input id="rv-min" type="number" min="0" value={revise.minBudget} onChange={(e) => setRevise({ ...revise, minBudget: e.target.value })} />
            </div>
            <div className="cps-field">
              <label htmlFor="rv-max">Maximum budget</label>
              <input id="rv-max" type="number" min="0" value={revise.maxBudget} onChange={(e) => setRevise({ ...revise, maxBudget: e.target.value })} />
            </div>
          </div>
          {revisionBudgetInvalid && <PortalNotice tone="warn">The minimum budget cannot be higher than the maximum.</PortalNotice>}
        </PortalDialog>
      )}
    </div>
  );
}
