import { useRef, useState, type FormEvent, type ReactNode } from "react";
import CrmFormModal from "../../common/CrmFormModal";
import { createActivity } from "../../../services/activityService";
import { getLead, updateLead } from "../../../services/leadService";
import type { Lead } from "../../../types/lead";
import type { User } from "../../../types/user";
import type { ActivityPriority } from "../../../types/activity";
import { getApiErrorMessage } from "../../../utils/apiError";
import {
  appendNote,
  CALL_DIRECTIONS,
  CALL_OUTCOMES,
  CALL_STATUSES,
  encodeDetails,
  FOLLOW_UP_TYPES,
  MEETING_TYPES,
  NOTE_CATEGORIES,
  toDateInput,
  toNaiveUtc,
  toTimeInput,
} from "../../../utils/leadWorkspace";

export interface WorkspaceUser {
  userId: string;
  fullName: string;
}

interface ActionModalProps {
  lead: Lead;
  users: User[];
  me: WorkspaceUser;
  onClose: () => void;
  /** `warning` is set when the main record saved but a follow-on request failed. */
  onSaved: (message: string, warning?: string) => void;
}

const local = (date: string, time: string) => new Date(`${date}T${time}`);

/** One submit at a time; keeps the form open and shows the server's message on failure. */
export function useSubmit() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inFlight = useRef(false);

  const run = async (action: () => Promise<void>, fallback: string) => {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(getApiErrorMessage(err, fallback));
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  };

  return { busy, error, setError, run };
}

export function ModalFrame({
  title,
  description,
  formId,
  submitLabel,
  busy,
  error,
  onClose,
  onSubmit,
  children,
}: {
  title: string;
  description?: string;
  formId: string;
  submitLabel: string;
  busy: boolean;
  error: string | null;
  onClose: () => void;
  onSubmit: () => void;
  children: ReactNode;
}) {
  const close = () => {
    if (!busy) onClose();
  };
  return (
    <CrmFormModal
      title={title}
      description={description}
      onClose={close}
      closeDisabled={busy}
      footer={
        <>
          <button type="button" className="crm-btn crm-btn-secondary" onClick={close} disabled={busy}>
            Cancel
          </button>
          <button type="submit" form={formId} className="crm-btn crm-btn-primary" disabled={busy}>
            {busy ? "Saving…" : submitLabel}
          </button>
        </>
      }
    >
      {error && (
        <div className="crm-alert crm-alert-error" role="alert">
          {error}
        </div>
      )}
      <form
        id={formId}
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          onSubmit();
        }}
      >
        <div className="crm-form-grid">{children}</div>
      </form>
    </CrmFormModal>
  );
}

export function Field({
  id,
  label,
  required,
  full,
  help,
  children,
}: {
  id: string;
  label: string;
  required?: boolean;
  full?: boolean;
  help?: string;
  children: ReactNode;
}) {
  return (
    <div className={`crm-field${full ? " crm-field-full" : ""}`}>
      <label htmlFor={id}>
        {label}
        {required && <span className="crm-required">*</span>}
      </label>
      {children}
      {help && <span className="crm-field-help">{help}</span>}
    </div>
  );
}

export function UserOptions({ users, me }: { users: User[]; me: WorkspaceUser }) {
  const active = users.filter((u) => (u.status || "").toLowerCase() !== "inactive");
  // The users list needs its own permission; without it you can still assign to yourself.
  if (!active.length) return me.userId ? <option value={me.userId}>{me.fullName || "Me"}</option> : null;
  return (
    <>
      {active.map((u) => (
        <option key={u.id} value={u.id}>
          {u.full_name || u.email}
        </option>
      ))}
    </>
  );
}

const options = (values: readonly string[]) =>
  values.map((value) => (
    <option key={value} value={value}>
      {value}
    </option>
  ));

/* ───────────── Log call ───────────── */

export function CallLogModal({ lead, me, onClose, onSaved }: ActionModalProps) {
  const now = new Date();
  const [form, setForm] = useState({
    phone: lead.phone || "",
    direction: "Outgoing",
    date: toDateInput(now),
    time: toTimeInput(now),
    duration: "",
    status: "Connected",
    outcome: "",
    summary: "",
    followUp: "",
    notes: "",
  });
  const { busy, error, setError, run } = useSubmit();
  const set = (key: keyof typeof form, value: string) => setForm((prev) => ({ ...prev, [key]: value }));

  const submit = () => {
    const when = local(form.date, form.time);
    if (Number.isNaN(when.getTime())) return setError("Enter the date and time of the call.");
    if (when.getTime() > Date.now() + 60000) return setError("A logged call cannot be in the future.");
    if (!form.outcome) return setError("Select the call outcome.");
    const followUpAt = form.followUp ? new Date(form.followUp) : null;
    if (followUpAt && followUpAt.getTime() <= Date.now()) return setError("The next follow-up must be in the future.");

    void run(async () => {
      await createActivity({
        title: `${form.direction} call - ${form.outcome}`,
        activity_type: "Call",
        status: "Completed",
        due_date: toNaiveUtc(when),
        assigned_to: me.userId || null,
        lead_id: lead.id,
        description: encodeDetails(
          [
            ["Direction", form.direction],
            ["Phone", form.phone],
            ["Call status", form.status],
            ["Outcome", form.outcome],
            ["Duration", form.duration ? `${form.duration} min` : ""],
          ],
          [
            ["Summary", form.summary],
            ["Notes", form.notes],
          ]
        ),
      });

      // The call is saved at this point, so a follow-up failure must not invite a second submit.
      let warning: string | undefined;
      if (followUpAt) {
        try {
          await createActivity({
            title: `Follow up with ${lead.full_name}`.slice(0, 200),
            activity_type: "Task",
            due_date: toNaiveUtc(followUpAt),
            assigned_to: me.userId || lead.assigned_to || null,
            lead_id: lead.id,
            description: encodeDetails(
              [["Follow-up type", "Call"]],
              [["Description", `After ${form.direction.toLowerCase()} call: ${form.outcome}`]]
            ),
          });
        } catch (err) {
          warning = `The call was saved, but the follow-up was not: ${getApiErrorMessage(err)}`;
        }
      }
      onSaved("Call logged", warning);
    }, "The call could not be saved.");
  };

  return (
    <ModalFrame
      title="Log Call"
      description="Records a call that already happened. No call is placed from here."
      formId="lead-call-form"
      submitLabel="Save call"
      busy={busy}
      error={error}
      onClose={onClose}
      onSubmit={submit}
    >
      <Field id="call-lead" label="Lead">
        <input id="call-lead" value={lead.full_name} readOnly />
      </Field>
      <Field id="call-phone" label="Phone number">
        <input id="call-phone" type="tel" value={form.phone} onChange={(e) => set("phone", e.target.value)} maxLength={30} />
      </Field>
      <Field id="call-direction" label="Direction" required>
        <select id="call-direction" value={form.direction} onChange={(e) => set("direction", e.target.value)}>
          {options(CALL_DIRECTIONS)}
        </select>
      </Field>
      <Field id="call-status" label="Call status" required>
        <select id="call-status" value={form.status} onChange={(e) => set("status", e.target.value)}>
          {options(CALL_STATUSES)}
        </select>
      </Field>
      <Field id="call-date" label="Call date" required>
        <input id="call-date" type="date" value={form.date} max={toDateInput(now)} onChange={(e) => set("date", e.target.value)} required />
      </Field>
      <Field id="call-time" label="Call time" required>
        <input id="call-time" type="time" value={form.time} onChange={(e) => set("time", e.target.value)} required />
      </Field>
      <Field id="call-duration" label="Duration (minutes)">
        <input id="call-duration" type="number" min={0} max={1440} step={1} value={form.duration} onChange={(e) => set("duration", e.target.value)} />
      </Field>
      <Field id="call-outcome" label="Outcome" required>
        <select id="call-outcome" value={form.outcome} onChange={(e) => set("outcome", e.target.value)} required>
          <option value="">Select outcome</option>
          {options(CALL_OUTCOMES)}
        </select>
      </Field>
      <Field id="call-summary" label="Discussion summary" full>
        <textarea id="call-summary" rows={3} value={form.summary} onChange={(e) => set("summary", e.target.value)} maxLength={4000} />
      </Field>
      <Field id="call-follow-up" label="Next follow-up" help="Creates a follow-up task assigned to you.">
        <input id="call-follow-up" type="datetime-local" value={form.followUp} onChange={(e) => set("followUp", e.target.value)} />
      </Field>
      <Field id="call-notes" label="Additional notes" full>
        <textarea id="call-notes" rows={2} value={form.notes} onChange={(e) => set("notes", e.target.value)} maxLength={4000} />
      </Field>
    </ModalFrame>
  );
}

/* ───────────── Meeting ───────────── */

export function MeetingModal({ lead, users, me, onClose, onSaved }: ActionModalProps) {
  const [form, setForm] = useState({
    title: `Meeting with ${lead.full_name}`.slice(0, 200),
    type: "Office Meeting",
    record: "Scheduled",
    date: "",
    start: "",
    end: "",
    location: "",
    assignedTo: lead.assigned_to || me.userId,
    agenda: "",
    description: "",
    outcome: "",
  });
  const { busy, error, setError, run } = useSubmit();
  const set = (key: keyof typeof form, value: string) => setForm((prev) => ({ ...prev, [key]: value }));
  const held = form.record === "Completed";

  const submit = () => {
    if (!form.title.trim()) return setError("Enter a meeting title.");
    const start = local(form.date, form.start);
    const end = local(form.date, form.end);
    if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return setError("Enter the date, start time and end time.");
    if (end <= start) return setError("The end time must be after the start time.");
    if (!held && start.getTime() <= Date.now()) return setError("A scheduled meeting must be in the future.");
    if (held && start.getTime() > Date.now()) return setError("A completed meeting cannot be in the future.");

    void run(async () => {
      await createActivity({
        title: form.title.trim(),
        activity_type: "Meeting",
        status: held ? "Completed" : "Pending",
        due_date: toNaiveUtc(start),
        assigned_to: form.assignedTo || null,
        lead_id: lead.id,
        description: encodeDetails(
          [
            ["Meeting type", form.type],
            ["Location", form.location],
            ["Ends", form.end],
          ],
          [
            ["Agenda", form.agenda],
            ["Description", form.description],
            ["Outcome notes", held ? form.outcome : ""],
          ]
        ),
      });
      onSaved(held ? "Meeting recorded" : "Meeting scheduled");
    }, "The meeting could not be saved.");
  };

  return (
    <ModalFrame
      title="Schedule Meeting"
      description={`Meeting with ${lead.full_name}. Site visits are booked separately.`}
      formId="lead-meeting-form"
      submitLabel={held ? "Save meeting" : "Schedule meeting"}
      busy={busy}
      error={error}
      onClose={onClose}
      onSubmit={submit}
    >
      <Field id="meeting-title" label="Meeting title" required full>
        <input id="meeting-title" value={form.title} onChange={(e) => set("title", e.target.value)} maxLength={200} required />
      </Field>
      <Field id="meeting-type" label="Meeting type" required>
        <select id="meeting-type" value={form.type} onChange={(e) => set("type", e.target.value)}>
          {options(MEETING_TYPES)}
        </select>
      </Field>
      <Field id="meeting-record" label="Status" help="Saved meetings cannot be rescheduled or marked complete yet.">
        <select id="meeting-record" value={form.record} onChange={(e) => set("record", e.target.value)}>
          <option value="Scheduled">Scheduled</option>
          <option value="Completed">Completed (already held)</option>
        </select>
      </Field>
      <Field id="meeting-date" label="Meeting date" required>
        <input id="meeting-date" type="date" value={form.date} onChange={(e) => set("date", e.target.value)} required />
      </Field>
      <Field id="meeting-assignee" label="Assigned employee">
        <select id="meeting-assignee" value={form.assignedTo} onChange={(e) => set("assignedTo", e.target.value)}>
          <option value="">Unassigned</option>
          <UserOptions users={users} me={me} />
        </select>
      </Field>
      <Field id="meeting-start" label="Start time" required>
        <input id="meeting-start" type="time" value={form.start} onChange={(e) => set("start", e.target.value)} required />
      </Field>
      <Field id="meeting-end" label="End time" required>
        <input id="meeting-end" type="time" value={form.end} onChange={(e) => set("end", e.target.value)} required />
      </Field>
      <Field id="meeting-location" label="Location or link" full>
        <input id="meeting-location" value={form.location} onChange={(e) => set("location", e.target.value)} maxLength={300} />
      </Field>
      <Field id="meeting-agenda" label="Agenda" full>
        <textarea id="meeting-agenda" rows={2} value={form.agenda} onChange={(e) => set("agenda", e.target.value)} maxLength={4000} />
      </Field>
      <Field id="meeting-description" label="Description" full>
        <textarea id="meeting-description" rows={2} value={form.description} onChange={(e) => set("description", e.target.value)} maxLength={4000} />
      </Field>
      {held && (
        <Field id="meeting-outcome" label="Meeting notes and outcome" full>
          <textarea id="meeting-outcome" rows={3} value={form.outcome} onChange={(e) => set("outcome", e.target.value)} maxLength={4000} />
        </Field>
      )}
    </ModalFrame>
  );
}

/* ───────────── Follow-up ───────────── */

export function FollowUpModal({ lead, users, me, onClose, onSaved }: ActionModalProps) {
  const [form, setForm] = useState({
    title: `Follow up with ${lead.full_name}`.slice(0, 200),
    date: "",
    time: "10:00",
    type: "Call",
    priority: "Medium",
    assignedTo: lead.assigned_to || me.userId,
    description: "",
  });
  const { busy, error, setError, run } = useSubmit();
  const set = (key: keyof typeof form, value: string) => setForm((prev) => ({ ...prev, [key]: value }));

  const submit = () => {
    if (!form.title.trim()) return setError("Enter a follow-up title.");
    const due = local(form.date, form.time);
    if (Number.isNaN(due.getTime())) return setError("Enter the follow-up date and time.");
    if (due.getTime() <= Date.now()) return setError("The follow-up must be in the future.");

    void run(async () => {
      await createActivity({
        title: form.title.trim(),
        activity_type: "Task",
        priority: form.priority as ActivityPriority,
        due_date: toNaiveUtc(due),
        assigned_to: form.assignedTo || null,
        lead_id: lead.id,
        description: encodeDetails([["Follow-up type", form.type]], [["Description", form.description]]),
      });
      onSaved("Follow-up created");
    }, "The follow-up could not be saved.");
  };

  return (
    <ModalFrame
      title="Create Follow-up"
      description="The assignee is notified in the app now. Timed reminders are not available."
      formId="lead-follow-up-form"
      submitLabel="Create follow-up"
      busy={busy}
      error={error}
      onClose={onClose}
      onSubmit={submit}
    >
      <Field id="fu-title" label="Title" required full>
        <input id="fu-title" value={form.title} onChange={(e) => set("title", e.target.value)} maxLength={200} required />
      </Field>
      <Field id="fu-date" label="Date" required>
        <input id="fu-date" type="date" value={form.date} min={toDateInput(new Date())} onChange={(e) => set("date", e.target.value)} required />
      </Field>
      <Field id="fu-time" label="Time" required>
        <input id="fu-time" type="time" value={form.time} onChange={(e) => set("time", e.target.value)} required />
      </Field>
      <Field id="fu-type" label="Type">
        <select id="fu-type" value={form.type} onChange={(e) => set("type", e.target.value)}>
          {options(FOLLOW_UP_TYPES)}
        </select>
      </Field>
      <Field id="fu-priority" label="Priority">
        <select id="fu-priority" value={form.priority} onChange={(e) => set("priority", e.target.value)}>
          {options(["High", "Medium", "Low"])}
        </select>
      </Field>
      <Field id="fu-assignee" label="Assigned employee" full>
        <select id="fu-assignee" value={form.assignedTo} onChange={(e) => set("assignedTo", e.target.value)}>
          <option value="">Lead owner (automatic)</option>
          <UserOptions users={users} me={me} />
        </select>
      </Field>
      <Field id="fu-description" label="Description" full>
        <textarea id="fu-description" rows={3} value={form.description} onChange={(e) => set("description", e.target.value)} maxLength={4000} />
      </Field>
    </ModalFrame>
  );
}

/* ───────────── Note ───────────── */

export function NoteModal({ lead, me, onClose, onSaved }: Omit<ActionModalProps, "users">) {
  const [form, setForm] = useState({ title: "", category: "General", body: "" });
  const { busy, error, setError, run } = useSubmit();
  const set = (key: keyof typeof form, value: string) => setForm((prev) => ({ ...prev, [key]: value }));

  const submit = () => {
    if (!form.title.trim() || !form.body.trim()) return setError("Enter a title and a description.");
    void run(async () => {
      // Append to the latest saved text so a note added elsewhere meanwhile is not overwritten.
      const latest = await getLead(lead.id);
      await updateLead(lead.id, {
        notes: appendNote(latest.notes, { ...form, author: me.fullName || "Unknown user" }),
      });
      onSaved("Note added");
    }, "The note could not be saved.");
  };

  return (
    <ModalFrame
      title="Add Note"
      description="Saved in the lead's notes with your name and the time."
      formId="lead-note-form"
      submitLabel="Add note"
      busy={busy}
      error={error}
      onClose={onClose}
      onSubmit={submit}
    >
      <Field id="note-title" label="Title" required>
        <input id="note-title" value={form.title} onChange={(e) => set("title", e.target.value)} maxLength={150} required />
      </Field>
      <Field id="note-category" label="Category">
        <select id="note-category" value={form.category} onChange={(e) => set("category", e.target.value)}>
          {options(NOTE_CATEGORIES)}
        </select>
      </Field>
      <Field id="note-body" label="Description" required full>
        <textarea id="note-body" rows={5} value={form.body} onChange={(e) => set("body", e.target.value)} maxLength={4000} required />
      </Field>
      <Field id="note-author" label="Created by">
        <input id="note-author" value={me.fullName || "Unknown user"} readOnly />
      </Field>
      <Field id="note-date" label="Created date">
        <input id="note-date" value={new Date().toLocaleDateString(undefined, { dateStyle: "medium" })} readOnly />
      </Field>
    </ModalFrame>
  );
}
