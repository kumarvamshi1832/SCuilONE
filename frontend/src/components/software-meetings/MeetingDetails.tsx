import type { SoftwareMeeting } from "../../types/softwareMeeting";
import { formatServerDateTime } from "../../utils/serverDate";
import { StatusBadge } from "../software-delivery/lifecycleShared";
import type { MeetingActions } from "./MeetingTable";
import { linkedLabels, ownerLabel, type MeetingLookups } from "./meetingData";

interface Props extends Omit<MeetingActions, "onView"> {
  meeting: SoftwareMeeting;
  lookups: MeetingLookups;
  currentUserId: string | null;
  canUpdate: boolean;
  onClose: () => void;
}

/** Read-only view of one meeting, built from the list response (there is no single-meeting route). */
export default function MeetingDetails({ meeting, lookups, currentUserId, canUpdate, onClose, onEdit, onComplete, onCancel }: Props) {
  const attendees = meeting.attendees.map((attendee) => {
    const isUser = attendee.attendee_type === "internal_user";
    const options = isUser ? lookups.users : lookups.records.contact_id;
    const id = isUser ? attendee.user_id : attendee.contact_id;
    return options.find((o) => o.id === id)?.label ?? (isUser ? "Team member" : "Contact");
  });
  const link = meeting.location_or_link ?? "";
  const rows: Array<[string, string]> = [
    ["Starts", formatServerDateTime(meeting.scheduled_start)],
    ["Ends", formatServerDateTime(meeting.scheduled_end)],
    ["Actual duration", meeting.actual_duration_minutes ? `${meeting.actual_duration_minutes} min` : "—"],
    ["Owner", ownerLabel(meeting, lookups, currentUserId)],
    ["Attendees", attendees.join(", ") || "—"],
    ["Linked to", linkedLabels(meeting, lookups).join(", ") || "—"],
    ["Outcome", meeting.outcome || "—"],
    ["Notes", meeting.notes || "—"],
    ["Next step", meeting.next_step || "—"],
    ["Visible to customer", meeting.visible_to_customer ? "Yes" : "No"],
  ];

  return (
    <div className="sw-modal-overlay" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="sw-modal-card" style={{ maxWidth: 580 }} role="dialog" aria-modal="true" aria-label={meeting.subject}>
        <div className="sw-modal-header">
          <h2>{meeting.subject}</h2>
          <button type="button" className="sw-btn-icon" aria-label="Close dialog" onClick={onClose}>✕</button>
        </div>
        <div className="sw-modal-body">
          <p>{meeting.meeting_type} <StatusBadge status={meeting.status} /></p>
          <dl className="swl-kv">
            <div>
              <dt>Location or link</dt>
              <dd>{/^https?:\/\//i.test(link) ? <a href={link} target="_blank" rel="noopener noreferrer">{link}</a> : link || "—"}</dd>
            </div>
            {rows.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd style={{ whiteSpace: "pre-wrap" }}>{value}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="sw-modal-footer">
          <button type="button" className="sw-btn-secondary" onClick={onClose}>Close</button>
          {canUpdate && meeting.status === "Scheduled" && (
            <>
              <button type="button" className="sw-btn-secondary" onClick={() => onCancel(meeting)}>Cancel meeting</button>
              <button type="button" className="sw-btn-secondary" onClick={() => onEdit(meeting)}>Edit</button>
              <button type="button" className="sw-btn-primary" onClick={() => onComplete(meeting)}>Complete</button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
