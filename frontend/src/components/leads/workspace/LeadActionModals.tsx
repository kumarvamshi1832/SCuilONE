import { useRef, useState, type FormEvent, type ReactNode } from "react";
import CrmFormModal from "../../common/CrmFormModal";
import { createActivity } from "../../../services/activityService";
import { getLead, updateLead } from "../../../services/leadService";
import { completeMeeting, createMeeting, logQuickCall } from "../../../services/softwareMeetingService";
import type { Lead } from "../../../types/lead";
import type { User } from "../../../types/user";
import type { ActivityPriority } from "../../../types/activity";
import { MEETING_TYPES as SOFTWARE_MEETING_TYPES, type MeetingType, type SoftwareMeeting } from "../../../types/softwareMeeting";
import { getApiErrorMessage } from "../../../utils/apiError";
import {
  appendNote,
  CALL_DIRECTIONS,
  CALL_OUTCOMES,
  CALL_STATUSES,
  encodeDetails,
  FOLLOW_UP_TYPES,
  NOTE_CATEGORIES,
  toDateInput,
  toNaiveUtc,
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
  const [form, setForm] = useState({
    phone: lead.phone || "",
    direction: "Outgoing",
    duration: "5",
    status: "Connected",
    outcome: "",
    summary: "",
    nextStep: "",
    createFollowUp: false,
    followUp: "",
    notes: "",
  });
  const { busy, error, setError, run } = useSubmit();
  const set = (key: keyof typeof form, value: string | boolean) =>
    setForm((prev) => ({ ...prev, [key]: value }));

  const submit = () => {
    if (!form.outcome) return setError("Select the call outcome.");
    const parsedDuration = form.duration.trim() ? Number(form.duration) : 1;
    if (!Number.isInteger(parsedDuration) || parsedDuration < 1 || parsedDuration > 480) {
      return setError("Duration must be a whole number between 1 and 480 minutes.");
    }
    const followUpAt = form.followUp ? new Date(form.followUp) : null;
    if (followUpAt && followUpAt.getTime() <= Date.now()) {
      return setError("The next follow-up must be in the future.");
    }

    const metaParts = [
      form.phone.trim() ? `Phone: ${form.phone.trim()}` : "",
      form.status ? `Call status: ${form.status}` : "",
    ].filter(Boolean);
    const combinedNotes = [metaParts.join(" | "), form.summary.trim(), form.notes.trim()]
      .filter(Boolean)
      .join("\n\n");

    void run(async () => {
      await logQuickCall({
        subject: `${form.direction} call - ${form.outcome}`.slice(0, 255),
        outcome: form.outcome,
        actual_duration_minutes: parsedDuration,
        notes: combinedNotes || null,
        next_step: form.nextStep.trim() || null,
        create_follow_up_task: !followUpAt && form.createFollowUp && Boolean(form.nextStep.trim()),
        lead_id: lead.id,
      });

      // The call is saved at this point, so a follow-up failure must not invite a second submit.
      let warning: string | undefined;
      if (followUpAt) {
        try {
          await createActivity({
            title: (form.nextStep.trim() || `Follow up with ${lead.full_name}`).slice(0, 200),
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
      description="Records a quick call log on this lead and marks first contact."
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
      <Field id="call-duration" label="Duration (minutes)" required>
        <input id="call-duration" type="number" min={1} max={480} step={1} value={form.duration} onChange={(e) => set("duration", e.target.value)} required />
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
      <Field id="call-next-step" label="Next step" full>
        <input id="call-next-step" value={form.nextStep} onChange={(e) => set("nextStep", e.target.value)} placeholder="e.g., Send brochure & cost sheet" maxLength={500} />
      </Field>
      <Field id="call-follow-up" label="Follow-up due date (optional)" help="Creates a follow-up task assigned to you at this exact date/time.">
        <input id="call-follow-up" type="datetime-local" value={form.followUp} onChange={(e) => set("followUp", e.target.value)} />
      </Field>
      {!form.followUp && form.nextStep.trim() && (
        <Field id="call-auto-followup" label="Quick follow-up task">
          <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.88rem", cursor: "pointer", paddingTop: 8 }}>
            <input
              id="call-auto-followup"
              type="checkbox"
              checked={form.createFollowUp}
              onChange={(e) => set("createFollowUp", e.target.checked)}
            />
            Create follow-up task from Next step (due in 2 days)
          </label>
        </Field>
      )}
      <Field id="call-notes" label="Additional notes" full>
        <textarea id="call-notes" rows={2} value={form.notes} onChange={(e) => set("notes", e.target.value)} maxLength={4000} />
      </Field>
    </ModalFrame>
  );
}

/* ───────────── Meeting ───────────── */

export function MeetingModal({ lead, users, me, onClose, onSaved }: ActionModalProps) {
  const tomorrow = new Date(Date.now() + 24 * 60 * 60 * 1000);
  const [form, setForm] = useState({
    title: `Meeting with ${lead.full_name}`.slice(0, 200),
    type: "Meeting" as MeetingType,
    record: "Scheduled",
    date: toDateInput(tomorrow),
    start: "10:00",
    end: "11:00",
    location: "",
    assignedTo: lead.assigned_to || me.userId,
    agenda: "",
    nextStep: "",
    outcome: "",
  });
  const { busy, error, setError, run } = useSubmit();
  const set = (key: keyof typeof form, value: string) => setForm((prev) => ({ ...prev, [key]: value }));
  const held = form.record === "Completed";

  const submit = () => {
    if (form.title.trim().length < 2) return setError("Enter a meeting title (at least 2 characters).");
    const start = local(form.date, form.start);
    const end = local(form.date, form.end);
    if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return setError("Enter the date, start time and end time.");
    if (end <= start) return setError("The end time must be after the start time.");
    if (!held && start.getTime() <= Date.now()) return setError("A scheduled meeting must be in the future.");
    if (held && start.getTime() > Date.now()) return setError("A completed meeting cannot be in the future.");

    void run(async () => {
      const created = await createMeeting({
        meeting_type: form.type,
        subject: form.title.trim(),
        scheduled_start: toNaiveUtc(start),
        scheduled_end: toNaiveUtc(end),
        location_or_link: form.location.trim() || null,
        notes: form.agenda.trim() || null,
        next_step: form.nextStep.trim() || null,
        visible_to_customer: false,
        owner_id: form.assignedTo || null,
        lead_id: lead.id,
      });
      if (held) {
        const durationMins = Math.max(1, Math.min(1440, Math.round((end.getTime() - start.getTime()) / 60000)));
        await completeMeeting(created.id, {
          outcome: form.outcome.trim() || "Completed",
          actual_duration_minutes: durationMins,
          notes: form.agenda.trim() || null,
          next_step: form.nextStep.trim() || null,
          create_follow_up_task: false,
        });
      }
      onSaved(held ? "Meeting recorded" : "Meeting scheduled");
    }, "The meeting could not be saved.");
  };

  return (
    <ModalFrame
      title="Schedule Meeting"
      description={`Meeting with ${lead.full_name}.`}
      formId="lead-meeting-form"
      submitLabel={held ? "Save meeting" : "Schedule meeting"}
      busy={busy}
      error={error}
      onClose={onClose}
      onSubmit={submit}
    >
      <Field id="meeting-title" label="Meeting title" required full>
        <input id="meeting-title" value={form.title} onChange={(e) => set("title", e.target.value)} maxLength={255} required />
      </Field>
      <Field id="meeting-type" label="Meeting type" required>
        <select id="meeting-type" value={form.type} onChange={(e) => set("type", e.target.value as MeetingType)}>
          {options(SOFTWARE_MEETING_TYPES)}
        </select>
      </Field>
      <Field id="meeting-record" label="Status">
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
        <input id="meeting-location" value={form.location} onChange={(e) => set("location", e.target.value)} placeholder="Office, site address, or Google Meet link" maxLength={500} />
      </Field>
      <Field id="meeting-agenda" label="Agenda / Notes" full>
        <textarea id="meeting-agenda" rows={2} value={form.agenda} onChange={(e) => set("agenda", e.target.value)} maxLength={4000} />
      </Field>
      <Field id="meeting-next-step" label="Next step" full>
        <input id="meeting-next-step" value={form.nextStep} onChange={(e) => set("nextStep", e.target.value)} maxLength={500} />
      </Field>
      {held && (
        <Field id="meeting-outcome" label="Outcome" full>
          <input id="meeting-outcome" value={form.outcome} onChange={(e) => set("outcome", e.target.value)} placeholder="e.g., Interested, Proposal requested" maxLength={120} />
        </Field>
      )}
    </ModalFrame>
  );
}

/* ───────────── Complete Meeting ───────────── */

export function CompleteMeetingModal({
  meeting,
  onClose,
  onSaved,
}: {
  meeting: SoftwareMeeting;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const [outcome, setOutcome] = useState("Completed - Interested");
  const [duration, setDuration] = useState("30");
  const [notes, setNotes] = useState(meeting.notes || "");
  const [nextStep, setNextStep] = useState(meeting.next_step || "");
  const [createFollowUp, setCreateFollowUp] = useState(false);
  const { busy, error, setError, run } = useSubmit();

  const submit = () => {
    if (!outcome.trim()) return setError("Enter an outcome.");
    const parsedDuration = duration.trim() ? Number(duration) : null;
    if (parsedDuration !== null && (!Number.isInteger(parsedDuration) || parsedDuration < 1 || parsedDuration > 1440)) {
      return setError("Duration must be between 1 and 1440 minutes.");
    }
    void run(async () => {
      await completeMeeting(meeting.id, {
        outcome: outcome.trim(),
        actual_duration_minutes: parsedDuration,
        notes: notes.trim() || null,
        next_step: nextStep.trim() || null,
        create_follow_up_task: createFollowUp && Boolean(nextStep.trim()),
      });
      onSaved("Meeting marked complete");
    }, "Could not complete meeting.");
  };

  return (
    <ModalFrame
      title="Complete Meeting"
      description={meeting.subject}
      formId="lead-complete-meeting-form"
      submitLabel="Mark complete"
      busy={busy}
      error={error}
      onClose={onClose}
      onSubmit={submit}
    >
      <Field id="cm-outcome" label="Outcome" required>
        <input id="cm-outcome" value={outcome} onChange={(e) => setOutcome(e.target.value)} maxLength={120} required />
      </Field>
      <Field id="cm-duration" label="Duration (minutes)">
        <input id="cm-duration" type="number" min={1} max={1440} value={duration} onChange={(e) => setDuration(e.target.value)} />
      </Field>
      <Field id="cm-notes" label="Outcome notes" full>
        <textarea id="cm-notes" rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </Field>
      <Field id="cm-next-step" label="Next step" full>
        <input id="cm-next-step" value={nextStep} onChange={(e) => setNextStep(e.target.value)} maxLength={500} />
      </Field>
      {nextStep.trim() && (
        <Field id="cm-follow-up" label="Follow-up" full>
          <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.88rem", cursor: "pointer" }}>
            <input type="checkbox" checked={createFollowUp} onChange={(e) => setCreateFollowUp(e.target.checked)} />
            Create follow-up task from Next step
          </label>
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
