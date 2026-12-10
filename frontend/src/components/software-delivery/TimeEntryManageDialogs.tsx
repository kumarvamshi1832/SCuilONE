import { useState } from "react";
import { deleteTimeEntry, updateTimeEntry } from "../../services/softwareTimeEntryService";
import type { SoftwareTimeEntry } from "../../types/softwareTimeEntry";
import { validateManualDuration } from "../../utils/softwareTimeTrackingUtils";
import { Dialog, Notice, useAction } from "./lifecycleShared";
import "../../pages/software/SoftwareLifecycle.css";

interface EditProps {
  entry: SoftwareTimeEntry;
  /** What the entry is logged against, for the dialog title. */
  targetLabel: string;
  onClose: () => void;
  onSaved: (entry: SoftwareTimeEntry) => void;
}

/**
 * Edit a logged time entry: PATCH /software-time-entries/{id} (activity.update). The server refuses Invoiced entries and
 * leaves the billing status as it was.
 */
export function TimeEntryEditDialog({ entry, targetLabel, onClose, onSaved }: EditProps) {
  const total = entry.duration_minutes ?? 0;
  const [hours, setHours] = useState(String(Math.floor(total / 60)));
  const [minutes, setMinutes] = useState(String(total % 60));
  const [workDate, setWorkDate] = useState(entry.work_date);
  const [notes, setNotes] = useState(entry.notes ?? "");
  const [billable, setBillable] = useState(entry.is_billable);
  const action = useAction();

  const submit = () => {
    const h = Number(hours);
    const m = Number(minutes);
    const durationError = validateManualDuration(h, m);
    if (durationError) return action.setError(durationError);
    if (!workDate) return action.setError("Choose the work date.");
    void action.run(
      () =>
        updateTimeEntry(entry.id, {
          duration_minutes: h * 60 + m,
          work_date: workDate,
          notes: notes.trim(),
          is_billable: billable,
        }),
      onSaved
    );
  };

  return (
    <Dialog title={`Edit time entry: ${targetLabel}`} submitLabel="Save changes" onClose={onClose} onSubmit={submit} busy={action.busy} error={action.error}>
      <Notice>Changing an entry does not change its billing status ({entry.billing_status}). Invoiced entries cannot be edited.</Notice>
      <div className="swl-form-grid">
        <div className="sw-form-group">
          <label htmlFor="te-hours">Duration (hours)</label>
          <input id="te-hours" type="number" min="0" max="24" step="1" className="sw-form-input" value={hours} onChange={(e) => setHours(e.target.value)} />
        </div>
        <div className="sw-form-group">
          <label htmlFor="te-minutes">Duration (minutes)</label>
          <input id="te-minutes" type="number" min="0" max="59" step="1" className="sw-form-input" value={minutes} onChange={(e) => setMinutes(e.target.value)} />
        </div>
        <div className="sw-form-group">
          <label htmlFor="te-date">Work date *</label>
          <input id="te-date" type="date" className="sw-form-input" value={workDate} onChange={(e) => setWorkDate(e.target.value)} required />
        </div>
        <div className="sw-form-group">
          <label className="swl-checkbox" style={{ marginTop: 24 }}>
            <input type="checkbox" checked={billable} onChange={(e) => setBillable(e.target.checked)} />
            <span>Billable to the client</span>
          </label>
        </div>
      </div>
      <div className="sw-form-group">
        <label htmlFor="te-notes">Notes</label>
        <textarea id="te-notes" className="sw-form-textarea" rows={3} maxLength={2000} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </div>
    </Dialog>
  );
}

interface DeleteProps {
  entry: SoftwareTimeEntry;
  targetLabel: string;
  onClose: () => void;
  onDeleted: (entry: SoftwareTimeEntry) => void;
}

/** Confirm and delete a time entry: DELETE /software-time-entries/{id} (activity.delete). Invoiced entries are refused. */
export function TimeEntryDeleteDialog({ entry, targetLabel, onClose, onDeleted }: DeleteProps) {
  const action = useAction();
  return (
    <Dialog
      title="Delete time entry"
      submitLabel="Delete entry"
      onClose={onClose}
      onSubmit={() =>
        void action.run(
          () => deleteTimeEntry(entry.id),
          () => onDeleted(entry)
        )
      }
      busy={action.busy}
      error={action.error}
    >
      <Notice tone="warn">
        This permanently removes {entry.duration_minutes ?? 0} minutes logged on {entry.work_date} against &quot;{targetLabel}&quot;. The hours on the
        linked project task are recalculated. This cannot be undone.
      </Notice>
    </Dialog>
  );
}
