import { useState } from "react";
import { listMeetings } from "../../services/softwareMeetingService";
import type { SoftwareMeeting } from "../../types/softwareMeeting";
import { formatServerTime } from "../../utils/serverDate";
import { LoadingRows, useLoad } from "../software-delivery/lifecycleShared";
import { LoadError, localDateKey } from "../software-growth/growthShared";
import { meetingDayKey, shiftDateKey } from "./meetingData";

interface Props {
  /** Bumped by the page after any change so the month is fetched again. */
  version: number;
  canCreate: boolean;
  onOpen: (meeting: SoftwareMeeting) => void;
  onSchedule: (day: string) => void;
}

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

/** Whole weeks (Monday first) covering the month that starts at `first`. */
function monthGrid(first: Date): string[] {
  const offset = (first.getDay() + 6) % 7;
  const days = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
  const cells = Math.ceil((offset + days) / 7) * 7;
  return Array.from({ length: cells }, (_, i) => localDateKey(new Date(first.getFullYear(), first.getMonth(), 1 - offset + i)));
}

export default function MeetingCalendar({ version, canCreate, onOpen, onSchedule }: Props) {
  const [month, setMonth] = useState(() => new Date(new Date().getFullYear(), new Date().getMonth(), 1));
  const days = monthGrid(month);
  const from = days[0] ?? localDateKey(month);
  const to = days[days.length - 1] ?? from;
  // The API filters on UTC dates, so one extra day is fetched on each side and meetings are placed by local day.
  const meetings = useLoad(() => listMeetings({ from_date: shiftDateKey(from, -1), to_date: shiftDateKey(to, 1) }), [from, to, version]);
  const byDay = new Map<string, SoftwareMeeting[]>();
  for (const meeting of meetings.data ?? []) {
    const key = meetingDayKey(meeting);
    byDay.set(key, [...(byDay.get(key) ?? []), meeting]);
  }
  const today = localDateKey();
  const prefix = localDateKey(month).slice(0, 7);
  const step = (delta: number) => setMonth((m) => new Date(m.getFullYear(), m.getMonth() + delta, 1));

  return (
    <section className="swl-panel" aria-label="Meeting calendar">
      <div className="swl-panel-head">
        <div>
          <h3 aria-live="polite">{month.toLocaleDateString(undefined, { month: "long", year: "numeric" })}</h3>
          <p>{canCreate ? "Select a meeting to open it, or a date number to schedule on that day." : "Select a meeting to open it."}</p>
        </div>
        <div className="swg-calendar-nav">
          <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => step(-1)}>‹ Previous</button>
          <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => setMonth(new Date(new Date().getFullYear(), new Date().getMonth(), 1))}>Today</button>
          <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => step(1)}>Next ›</button>
        </div>
      </div>
      {meetings.error ? (
        <LoadError message={meetings.error} forbidden={meetings.forbidden} onRetry={meetings.reload} />
      ) : meetings.loading ? (
        <LoadingRows />
      ) : (
        <div className="swg-calendar-scroll">
          <div className="swg-calendar">
            {WEEKDAYS.map((d) => <div key={d} className="swg-calendar-head">{d}</div>)}
            {days.map((day) => (
              <div key={day} className={`swg-calendar-day${day.startsWith(prefix) ? "" : " outside"}${day === today ? " today" : ""}`}>
                {canCreate ? (
                  <button type="button" className="swg-calendar-date" aria-label={`Schedule a meeting on ${day}`} onClick={() => onSchedule(day)}>
                    {Number(day.slice(8))}
                  </button>
                ) : (
                  <span className="swg-calendar-date">{Number(day.slice(8))}</span>
                )}
                {(byDay.get(day) ?? []).map((meeting) => (
                  <button key={meeting.id} type="button" className={`swg-calendar-event ${meeting.status.toLowerCase().replace(/\s+/g, "-")}`} title={`${meeting.subject} (${meeting.status})`} onClick={() => onOpen(meeting)}>
                    {formatServerTime(meeting.scheduled_start)} {meeting.subject}
                  </button>
                ))}
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
