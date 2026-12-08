import { useState } from "react";
import { createMeeting, updateMeeting } from "../../services/softwareMeetingService";
import {
  MEETING_TYPES,
  type MeetingAttendeeInput,
  type MeetingLinkKey,
  type MeetingLinks,
  type MeetingType,
  type MeetingUpdateInput,
  type SoftwareMeeting,
} from "../../types/softwareMeeting";
import { Dialog, blankToNull, useAction } from "../software-delivery/lifecycleShared";
import { LINK_KEYS, LINK_LABELS, fromLocalInput, toLocalInput, type MeetingLookups } from "./meetingData";

/* ------------------------------------------------------------------ linked records (also used by the call forms) */

interface LinkFieldsProps {
  keys: MeetingLinkKey[];
  values: MeetingLinks;
  lookups: MeetingLookups;
  onChange: (values: MeetingLinks) => void;
}

export function MeetingLinkFields({ keys, values, lookups, onChange }: LinkFieldsProps) {
  const available = keys.filter((key) => lookups.records[key].length > 0);
  if (available.length === 0) return <p className="swl-muted">There are no records you can link to yet.</p>;
  return (
    <div className="swl-form-grid">
      {available.map((key) => (
        <div key={key} className="sw-form-group">
          <label htmlFor={`mt-${key}`}>{LINK_LABELS[key]}</label>
          <select id={`mt-${key}`} className="sw-form-select" value={values[key] ?? ""} onChange={(e) => onChange({ ...values, [key]: e.target.value || null })}>
            <option value="">None</option>
            {lookups.records[key].map((option) => <option key={option.id} value={option.id}>{option.label}</option>)}
          </select>
        </div>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ attendees */

interface AttendeePickerProps {
  id: string;
  title: string;
  options: { id: string; label: string }[];
  value: string[];
  onChange: (value: string[]) => void;
}

function AttendeePicker({ id, title, options, value, onChange }: AttendeePickerProps) {
  const toggle = (optionId: string, checked: boolean) =>
    onChange(checked ? [...value, optionId] : value.filter((item) => item !== optionId));
  return (
    <div className="sw-attendees" role="group" aria-labelledby={id}>
      <div className="sw-attendees-head">
        <span id={id}>{title}</span>
        <span className="sw-attendees-count">{value.length} selected</span>
      </div>
      <div className="sw-attendees-list">
        {options.map((option) => (
          <label key={option.id} className="sw-attendee" title={option.label}>
            <input type="checkbox" checked={value.includes(option.id)} onChange={(e) => toggle(option.id, e.target.checked)} />
            <span>{option.label}</span>
          </label>
        ))}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ schedule / edit */

interface Props {
  meeting?: SoftwareMeeting;
  lookups: MeetingLookups;
  currentUserId: string | null;
  /** YYYY-MM-DD preselected from the calendar. */
  day?: string;
  onClose: () => void;
  onSaved: (meeting: SoftwareMeeting) => void;
}

export default function MeetingForm({ meeting, lookups, currentUserId, day, onClose, onSaved }: Props) {
  const [type, setType] = useState<MeetingType>((meeting?.meeting_type as MeetingType) ?? "Meeting");
  const [subject, setSubject] = useState(meeting?.subject ?? "");
  const [start, setStart] = useState(meeting ? toLocalInput(meeting.scheduled_start) : day ? `${day}T10:00` : "");
  const [end, setEnd] = useState(toLocalInput(meeting?.scheduled_end));
  const [location, setLocation] = useState(meeting?.location_or_link ?? "");
  const [notes, setNotes] = useState(meeting?.notes ?? "");
  const [nextStep, setNextStep] = useState(meeting?.next_step ?? "");
  const [visible, setVisible] = useState(meeting?.visible_to_customer ?? false);
  const [ownerId, setOwnerId] = useState(meeting?.owner_id ?? currentUserId ?? "");
  const [links, setLinks] = useState<MeetingLinks>({});
  const [attendeeUsers, setAttendeeUsers] = useState<string[]>([]);
  const [attendeeContacts, setAttendeeContacts] = useState<string[]>([]);
  const action = useAction();
  const contacts = lookups.records.contact_id;

  const submit = () => {
    if (subject.trim().length < 2) {
      action.setError("Enter a subject of at least 2 characters.");
      return;
    }
    if (!start) {
      action.setError("Choose when the meeting starts.");
      return;
    }
    if (end && new Date(end) <= new Date(start)) {
      action.setError("The end must be after the start.");
      return;
    }

    if (meeting) {
      // Only changed fields are sent: the API leaves everything else untouched.
      const changes: MeetingUpdateInput = {};
      if (type !== meeting.meeting_type) changes.meeting_type = type;
      if (subject.trim() !== meeting.subject) changes.subject = subject.trim();
      if (start !== toLocalInput(meeting.scheduled_start)) changes.scheduled_start = fromLocalInput(start);
      if (end !== toLocalInput(meeting.scheduled_end)) changes.scheduled_end = end ? fromLocalInput(end) : null;
      if (location.trim() !== (meeting.location_or_link ?? "")) changes.location_or_link = blankToNull(location);
      if (notes.trim() !== (meeting.notes ?? "")) changes.notes = blankToNull(notes);
      if (nextStep.trim() !== (meeting.next_step ?? "")) changes.next_step = blankToNull(nextStep);
      if (visible !== meeting.visible_to_customer) changes.visible_to_customer = visible;
      if (ownerId && ownerId !== meeting.owner_id) changes.owner_id = ownerId;
      if (Object.keys(changes).length === 0) {
        onClose();
        return;
      }
      void action.run(() => updateMeeting(meeting.id, changes), onSaved);
      return;
    }

    const attendees: MeetingAttendeeInput[] = [
      ...attendeeUsers.map((id) => ({ attendee_type: "internal_user" as const, user_id: id })),
      ...attendeeContacts.map((id) => ({ attendee_type: "external_contact" as const, contact_id: id })),
    ];
    void action.run(
      () =>
        createMeeting({
          ...links,
          meeting_type: type,
          subject: subject.trim(),
          scheduled_start: fromLocalInput(start),
          scheduled_end: end ? fromLocalInput(end) : null,
          location_or_link: blankToNull(location),
          notes: blankToNull(notes),
          next_step: blankToNull(nextStep),
          visible_to_customer: visible,
          owner_id: ownerId || null,
          attendees,
        }),
      onSaved
    );
  };

  return (
    <Dialog title={meeting ? "Edit meeting" : "Schedule meeting"} submitLabel={meeting ? "Save changes" : "Schedule"} onClose={onClose} onSubmit={submit} busy={action.busy} error={action.error} wide>
      <div className="swl-form-grid">
        <div className="sw-form-group">
          <label htmlFor="mt-type">Type *</label>
          <select id="mt-type" className="sw-form-select" value={type} onChange={(e) => setType(e.target.value as MeetingType)}>
            {MEETING_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </div>
        <div className="sw-form-group">
          <label htmlFor="mt-subject">Subject *</label>
          <input id="mt-subject" className="sw-form-input" value={subject} maxLength={255} onChange={(e) => setSubject(e.target.value)} required />
        </div>
        <div className="sw-form-group">
          <label htmlFor="mt-start">Starts *</label>
          <input id="mt-start" type="datetime-local" className="sw-form-input" value={start} onChange={(e) => setStart(e.target.value)} required />
        </div>
        <div className="sw-form-group">
          <label htmlFor="mt-end">Ends</label>
          <input id="mt-end" type="datetime-local" className="sw-form-input" value={end} min={start || undefined} onChange={(e) => setEnd(e.target.value)} />
        </div>
        <div className="sw-form-group">
          <label htmlFor="mt-location">Location or link</label>
          <input id="mt-location" className="sw-form-input" value={location} maxLength={500} onChange={(e) => setLocation(e.target.value)} />
        </div>
        {lookups.users.length > 0 && (
          <div className="sw-form-group">
            <label htmlFor="mt-owner">Owner</label>
            <select id="mt-owner" className="sw-form-select" value={ownerId} onChange={(e) => setOwnerId(e.target.value)}>
              {!lookups.users.some((u) => u.id === ownerId) && <option value={ownerId}>Current owner</option>}
              {lookups.users.map((u) => <option key={u.id} value={u.id}>{u.label}</option>)}
            </select>
          </div>
        )}
      </div>
      <div className="sw-form-group">
        <label htmlFor="mt-notes">Agenda / notes</label>
        <textarea id="mt-notes" className="sw-form-textarea" rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </div>
      <div className="sw-form-group">
        <label htmlFor="mt-next">Next step</label>
        <input id="mt-next" className="sw-form-input" value={nextStep} maxLength={500} onChange={(e) => setNextStep(e.target.value)} />
      </div>
      <label className="swl-checkbox">
        <input type="checkbox" checked={visible} onChange={(e) => setVisible(e.target.checked)} />
        <span>Visible to the customer</span>
      </label>

      {meeting ? (
        <p className="swl-muted">Linked records and attendees are set when a meeting is scheduled and cannot be changed afterwards.</p>
      ) : (
        <>
          <h4 className="swl-subhead">Link to records</h4>
          <MeetingLinkFields keys={LINK_KEYS} values={links} lookups={lookups} onChange={setLinks} />
          {(lookups.users.length > 0 || contacts.length > 0) && (
            <div className="swl-form-grid">
              {lookups.users.length > 0 && (
                <AttendeePicker id="mt-team" title="Team attendees" options={lookups.users} value={attendeeUsers} onChange={setAttendeeUsers} />
              )}
              {contacts.length > 0 && (
                <AttendeePicker id="mt-guests" title="Customer attendees" options={contacts} value={attendeeContacts} onChange={setAttendeeContacts} />
              )}
            </div>
          )}
        </>
      )}
    </Dialog>
  );
}
