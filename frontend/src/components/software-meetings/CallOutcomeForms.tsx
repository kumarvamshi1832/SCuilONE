import { useState } from "react";
import { completeMeeting, logQuickCall } from "../../services/softwareMeetingService";
import type { MeetingLinkKey, MeetingLinks, SoftwareMeeting } from "../../types/softwareMeeting";
import { parseServerDate } from "../../utils/serverDate";
import { Dialog, blankToNull, useAction } from "../software-delivery/lifecycleShared";
import { MeetingLinkFields } from "./MeetingForm";
import type { MeetingLookups } from "./meetingData";

const QUICK_CALL_LINKS: MeetingLinkKey[] = ["lead_id", "contact_id", "account_id", "deal_id", "project_id"];

interface FollowUpProps {
  nextStep: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}

/** The server only creates a follow-up task when there is a next step to name it after. */
function FollowUpToggle({ nextStep, checked, onChange }: FollowUpProps) {
  const possible = nextStep.trim().length > 0;
  return (
    <label className="swl-checkbox">
      <input type="checkbox" checked={possible && checked} disabled={!possible} onChange={(e) => onChange(e.target.checked)} />
      <span>Create a follow-up task from the next step{possible ? "" : " (enter a next step first)"}</span>
    </label>
  );
}

const savedMessage = (meeting: SoftwareMeeting, base: string) => (meeting.follow_up_task_id ? `${base} A follow-up task was created.` : base);

/* ------------------------------------------------------------------ quick call */

interface QuickCallProps {
  lookups: MeetingLookups;
  initialLinks?: MeetingLinks;
  onClose: () => void;
  onSaved: (message: string) => void;
}

export function QuickCallForm({ lookups, initialLinks, onClose, onSaved }: QuickCallProps) {
  const [subject, setSubject] = useState("");
  const [outcome, setOutcome] = useState("");
  const [minutes, setMinutes] = useState("5");
  const [notes, setNotes] = useState("");
  const [nextStep, setNextStep] = useState("");
  const [followUp, setFollowUp] = useState(false);
  const [links, setLinks] = useState<MeetingLinks>(initialLinks ?? {});
  const action = useAction();

  const submit = () => {
    const duration = Number(minutes);
    if (subject.trim().length < 2) {
      action.setError("Enter a subject of at least 2 characters.");
      return;
    }
    if (!outcome.trim()) {
      action.setError("Enter the outcome of the call.");
      return;
    }
    if (!Number.isInteger(duration) || duration < 1 || duration > 480) {
      action.setError("Duration must be between 1 and 480 minutes.");
      return;
    }
    void action.run(
      () =>
        logQuickCall({
          ...links,
          subject: subject.trim(),
          outcome: outcome.trim(),
          actual_duration_minutes: duration,
          notes: blankToNull(notes),
          next_step: blankToNull(nextStep),
          create_follow_up_task: followUp && nextStep.trim().length > 0,
        }),
      (meeting) => onSaved(savedMessage(meeting, "Call logged."))
    );
  };

  return (
    <Dialog title="Log a call" submitLabel="Log call" onClose={onClose} onSubmit={submit} busy={action.busy} error={action.error} wide>
      <p className="swl-muted">Records a call that has just taken place, owned by you and marked completed.</p>
      <div className="swl-form-grid">
        <div className="sw-form-group">
          <label htmlFor="qc-subject">Subject *</label>
          <input id="qc-subject" className="sw-form-input" value={subject} maxLength={255} onChange={(e) => setSubject(e.target.value)} required />
        </div>
        <div className="sw-form-group">
          <label htmlFor="qc-outcome">Outcome *</label>
          <input id="qc-outcome" className="sw-form-input" value={outcome} maxLength={120} placeholder="e.g. Interested, call back" onChange={(e) => setOutcome(e.target.value)} required />
        </div>
        <div className="sw-form-group">
          <label htmlFor="qc-minutes">Duration (minutes) *</label>
          <input id="qc-minutes" type="number" min={1} max={480} className="sw-form-input" value={minutes} onChange={(e) => setMinutes(e.target.value)} required />
        </div>
      </div>
      <div className="sw-form-group">
        <label htmlFor="qc-notes">Notes</label>
        <textarea id="qc-notes" className="sw-form-textarea" rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </div>
      <div className="sw-form-group">
        <label htmlFor="qc-next">Next step</label>
        <input id="qc-next" className="sw-form-input" value={nextStep} maxLength={500} onChange={(e) => setNextStep(e.target.value)} />
      </div>
      <FollowUpToggle nextStep={nextStep} checked={followUp} onChange={setFollowUp} />
      <h4 className="swl-subhead">Link to records</h4>
      <MeetingLinkFields keys={QUICK_CALL_LINKS} values={links} lookups={lookups} onChange={setLinks} />
    </Dialog>
  );
}

/* ------------------------------------------------------------------ complete */

interface CompleteProps {
  meeting: SoftwareMeeting;
  onClose: () => void;
  onSaved: (message: string) => void;
}

function scheduledMinutes(meeting: SoftwareMeeting): string {
  const start = parseServerDate(meeting.scheduled_start);
  const end = parseServerDate(meeting.scheduled_end);
  if (!start || !end) return "";
  const minutes = Math.round((end.getTime() - start.getTime()) / 60000);
  return minutes >= 1 && minutes <= 1440 ? String(minutes) : "";
}

export function CompleteMeetingForm({ meeting, onClose, onSaved }: CompleteProps) {
  const [outcome, setOutcome] = useState("");
  const [minutes, setMinutes] = useState(() => scheduledMinutes(meeting));
  const [notes, setNotes] = useState(meeting.notes ?? "");
  const [nextStep, setNextStep] = useState(meeting.next_step ?? "");
  const [followUp, setFollowUp] = useState(false);
  const [due, setDue] = useState("");
  const action = useAction();
  const wantsFollowUp = followUp && nextStep.trim().length > 0;

  const submit = () => {
    const duration = minutes.trim() === "" ? null : Number(minutes);
    if (!outcome.trim()) {
      action.setError("Enter the outcome.");
      return;
    }
    if (duration !== null && (!Number.isInteger(duration) || duration < 1 || duration > 1440)) {
      action.setError("Duration must be between 1 and 1440 minutes.");
      return;
    }
    void action.run(
      () =>
        completeMeeting(meeting.id, {
          outcome: outcome.trim(),
          actual_duration_minutes: duration,
          // null keeps the stored text; an emptied field is sent as "" so that it is cleared.
          notes: notes.trim() === (meeting.notes ?? "") ? null : notes.trim(),
          next_step: nextStep.trim() === (meeting.next_step ?? "") ? null : nextStep.trim(),
          create_follow_up_task: wantsFollowUp,
          follow_up_due_date: wantsFollowUp && due ? new Date(`${due}T17:00`).toISOString() : null,
        }),
      (saved) => onSaved(savedMessage(saved, "Meeting completed."))
    );
  };

  return (
    <Dialog title={`Complete: ${meeting.subject}`} submitLabel="Mark completed" onClose={onClose} onSubmit={submit} busy={action.busy} error={action.error}>
      <div className="swl-form-grid">
        <div className="sw-form-group">
          <label htmlFor="cm-outcome">Outcome *</label>
          <input id="cm-outcome" className="sw-form-input" value={outcome} maxLength={120} onChange={(e) => setOutcome(e.target.value)} required />
        </div>
        <div className="sw-form-group">
          <label htmlFor="cm-minutes">Actual duration (minutes)</label>
          <input id="cm-minutes" type="number" min={1} max={1440} className="sw-form-input" value={minutes} onChange={(e) => setMinutes(e.target.value)} />
        </div>
      </div>
      <div className="sw-form-group">
        <label htmlFor="cm-notes">Notes</label>
        <textarea id="cm-notes" className="sw-form-textarea" rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </div>
      <div className="sw-form-group">
        <label htmlFor="cm-next">Next step</label>
        <input id="cm-next" className="sw-form-input" value={nextStep} maxLength={500} onChange={(e) => setNextStep(e.target.value)} />
      </div>
      <FollowUpToggle nextStep={nextStep} checked={followUp} onChange={setFollowUp} />
      {wantsFollowUp && (
        <div className="sw-form-group">
          <label htmlFor="cm-due">Task due date (two days from now if left empty)</label>
          <input id="cm-due" type="date" className="sw-form-input" value={due} onChange={(e) => setDue(e.target.value)} />
        </div>
      )}
    </Dialog>
  );
}
