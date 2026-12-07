import { getPortalProjectMeetings } from "../../services/customerPortalSoftwareService";
import { formatServerDateTime } from "../../utils/serverDate";
import { PortalBadge, PortalEmpty, PortalNotice, PortalSkeleton, usePortalLoad } from "./portalSoftwareShared";
import "./PortalSoftware.css";

/** Meetings the delivery team marked visible to the customer. Read only: the portal API has no meeting actions. */
export default function PortalProjectMeetings({ projectId }: { projectId: string }) {
  const meetings = usePortalLoad(() => getPortalProjectMeetings(projectId), [projectId], "Unable to load project meetings.");
  const rows = meetings.data?.items ?? [];

  return (
    <section className="cps-panel" aria-label="Project meetings">
      <div className="cps-head">
        <div>
          <h3>Meetings</h3>
          <p>Meetings and calls your delivery team has shared with you.</p>
        </div>
        {meetings.error && (
          <div className="cps-toolbar">
            <button type="button" className="btn-secondary" onClick={meetings.reload}>Retry</button>
          </div>
        )}
      </div>

      {meetings.error ? (
        <PortalNotice tone="warn">{meetings.error}</PortalNotice>
      ) : meetings.loading ? (
        <PortalSkeleton rows={2} />
      ) : rows.length === 0 ? (
        <PortalEmpty title="No meetings shared yet" />
      ) : (
        <div className="cp-table-responsive">
          <table className="cp-tickets-table">
            <thead>
              <tr><th>Meeting</th><th>Starts</th><th>Status</th><th>Next step</th></tr>
            </thead>
            <tbody>
              {rows.map((meeting) => (
                <tr key={meeting.id}>
                  <td>
                    <strong>{meeting.subject}</strong>
                    <div style={{ fontSize: "0.8rem", opacity: 0.75 }}>
                      {meeting.meeting_type}
                      {meeting.location_or_link && (
                        <>
                          {" · "}
                          {/^https?:\/\//i.test(meeting.location_or_link) ? (
                            <a href={meeting.location_or_link} target="_blank" rel="noopener noreferrer">Join link</a>
                          ) : (
                            meeting.location_or_link
                          )}
                        </>
                      )}
                    </div>
                  </td>
                  <td>{formatServerDateTime(meeting.scheduled_start)}</td>
                  <td>
                    <PortalBadge status={meeting.status} />
                    {meeting.outcome && <div style={{ fontSize: "0.8rem", opacity: 0.75 }}>{meeting.outcome}</div>}
                  </td>
                  <td>{meeting.next_step || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
