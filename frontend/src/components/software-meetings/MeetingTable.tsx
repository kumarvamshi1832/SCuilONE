import { useState } from "react";
import type { SoftwareMeeting } from "../../types/softwareMeeting";
import { formatServerDateTime } from "../../utils/serverDate";
import { Pagination } from "../common/Pagination";
import { StatusBadge } from "../software-delivery/lifecycleShared";
import { linkedLabels, ownerLabel, type MeetingLookups } from "./meetingData";

export interface MeetingActions {
  onView: (meeting: SoftwareMeeting) => void;
  onEdit: (meeting: SoftwareMeeting) => void;
  onComplete: (meeting: SoftwareMeeting) => void;
  onCancel: (meeting: SoftwareMeeting) => void;
}

interface Props extends MeetingActions {
  meetings: SoftwareMeeting[];
  lookups: MeetingLookups;
  currentUserId: string | null;
  canUpdate: boolean;
}

const PAGE_SIZE = 10;

export default function MeetingTable({ meetings, lookups, currentUserId, canUpdate, onView, onEdit, onComplete, onCancel }: Props) {
  const [page, setPage] = useState(1);
  const current = Math.min(page, Math.max(1, Math.ceil(meetings.length / PAGE_SIZE)));
  const visible = meetings.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE);

  return (
    <>
      <div className="swl-table-scroll">
        <table className="sw-data-table">
          <thead>
            <tr><th>Meeting</th><th>Starts</th><th>Owner</th><th>Linked to</th><th>Status</th><th aria-label="Actions" /></tr>
          </thead>
          <tbody>
            {visible.map((meeting) => (
              <tr key={meeting.id}>
                <td>
                  <strong>{meeting.subject}</strong>
                  <span className="swg-cell-sub">{meeting.meeting_type}{meeting.next_step ? ` · Next: ${meeting.next_step}` : ""}</span>
                </td>
                <td className="swg-nowrap">{formatServerDateTime(meeting.scheduled_start)}</td>
                <td>{ownerLabel(meeting, lookups, currentUserId)}</td>
                <td>
                  {linkedLabels(meeting, lookups).map((label) => <span key={label} className="swg-cell-sub">{label}</span>)}
                  {linkedLabels(meeting, lookups).length === 0 && "—"}
                </td>
                <td>
                  <StatusBadge status={meeting.status} />
                  {meeting.outcome && <span className="swg-cell-sub">{meeting.outcome}</span>}
                </td>
                <td>
                  <div className="swl-actions-cell">
                    <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => onView(meeting)}>View</button>
                    {canUpdate && meeting.status === "Scheduled" && (
                      <>
                        <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => onComplete(meeting)}>Complete</button>
                        <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => onEdit(meeting)}>Edit</button>
                        <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => onCancel(meeting)}>Cancel</button>
                      </>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {meetings.length > PAGE_SIZE && (
        <Pagination currentPage={current} totalItems={meetings.length} pageSize={PAGE_SIZE} onPageChange={setPage} entityName="meetings" />
      )}
    </>
  );
}
