import React, { useMemo, useState } from "react";
import { parseBackendDate } from "../../utils/bookingJourney";
import type { SiteVisit } from "../../types/siteVisit";

interface SiteVisitCalendarAndInsightsProps {
  visits: SiteVisit[];
  selectedDate: string | null;
  onSelectDate: (isoDate: string | null) => void;
  stats: {
    total: number;
    scheduled: number;
    completed: number;
    cancelled: number;
    requested: number;
  };
}

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

const toDayKey = (d: Date): string => {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
};

export const SiteVisitCalendarCard: React.FC<{
  visits: SiteVisit[];
  selectedDate: string | null;
  onSelectDate: (isoDate: string | null) => void;
}> = ({ visits, selectedDate, onSelectDate }) => {
  const [cursor, setCursor] = useState(() => {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), 1);
  });

  const visitsByDay = useMemo(() => {
    const map = new Map<string, Set<string>>();
    for (const v of visits) {
      const dt = parseBackendDate(v.scheduled_start);
      if (!dt) continue;
      const key = toDayKey(dt);
      const set = map.get(key) || new Set<string>();
      set.add(v.status);
      map.set(key, set);
    }
    return map;
  }, [visits]);

  const monthLabel = cursor.toLocaleDateString("en-US", {
    month: "long",
    year: "numeric",
  });

  const cells = useMemo(() => {
    const year = cursor.getFullYear();
    const month = cursor.getMonth();
    const firstWeekday = new Date(year, month, 1).getDay();
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const prevMonthDays = new Date(year, month, 0).getDate();

    const list: Array<{ date: Date; key: string; inMonth: boolean }> = [];
    for (let i = firstWeekday - 1; i >= 0; i--) {
      const d = new Date(year, month - 1, prevMonthDays - i);
      list.push({ date: d, key: toDayKey(d), inMonth: false });
    }
    for (let day = 1; day <= daysInMonth; day++) {
      const d = new Date(year, month, day);
      list.push({ date: d, key: toDayKey(d), inMonth: true });
    }
    while (list.length % 7 !== 0) {
      const nextDay = list.length - (firstWeekday + daysInMonth) + 1;
      const d = new Date(year, month + 1, nextDay);
      list.push({ date: d, key: toDayKey(d), inMonth: false });
    }
    return list;
  }, [cursor]);

  const todayKey = toDayKey(new Date());

  return (
    <section className="sv-side-card" aria-label="Site Visit Calendar">
      <div className="sv-side-card-head">
        <div className="sv-side-card-title">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="16" height="16">
            <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
            <line x1="16" y1="2" x2="16" y2="6" />
            <line x1="8" y1="2" x2="8" y2="6" />
            <line x1="3" y1="10" x2="21" y2="10" />
          </svg>
          <h3>Site Visit Calendar</h3>
        </div>
        {selectedDate && (
          <button
            type="button"
            className="sv-link-btn"
            onClick={() => onSelectDate(null)}
          >
            All dates
          </button>
        )}
      </div>

      <div className="sv-cal-nav">
        <button
          type="button"
          className="sv-cal-nav-btn"
          aria-label="Previous month"
          onClick={() =>
            setCursor((c) => new Date(c.getFullYear(), c.getMonth() - 1, 1))
          }
        >
          &lsaquo;
        </button>
        <span className="sv-cal-month">{monthLabel}</span>
        <button
          type="button"
          className="sv-cal-nav-btn"
          aria-label="Next month"
          onClick={() =>
            setCursor((c) => new Date(c.getFullYear(), c.getMonth() + 1, 1))
          }
        >
          &rsaquo;
        </button>
      </div>

      <div className="sv-cal-grid sv-cal-weekdays">
        {WEEKDAYS.map((w) => (
          <div key={w} className="sv-cal-weekday">
            {w}
          </div>
        ))}
      </div>

      <div className="sv-cal-grid">
        {cells.map((cell) => {
          const statuses = visitsByDay.get(cell.key);
          const isToday = cell.key === todayKey;
          const isSelected = cell.key === selectedDate;
          const hasScheduled = statuses?.has("Scheduled") || statuses?.has("Rescheduled");
          const hasCompleted = statuses?.has("Completed");
          const hasCancelled = statuses?.has("Cancelled") || statuses?.has("No-show");
          const hasRequested = statuses?.has("Requested");

          return (
            <button
              key={cell.key}
              type="button"
              onClick={() => onSelectDate(isSelected ? null : cell.key)}
              className={[
                "sv-cal-day",
                !cell.inMonth ? "is-outside" : "",
                isToday ? "is-today" : "",
                isSelected ? "is-selected" : "",
                statuses ? "has-visits" : "",
              ]
                .filter(Boolean)
                .join(" ")}
              title={statuses ? `${statuses.size > 0 ? Array.from(statuses).join(", ") : ""}` : undefined}
            >
              <span>{cell.date.getDate()}</span>
              {statuses && (
                <span className="sv-cal-dots">
                  {hasRequested && <i className="dot-requested" />}
                  {hasScheduled && <i className="dot-scheduled" />}
                  {hasCompleted && <i className="dot-completed" />}
                  {hasCancelled && <i className="dot-cancelled" />}
                </span>
              )}
            </button>
          );
        })}
      </div>

      <div className="sv-cal-legend">
        <span><i className="dot-scheduled" /> Scheduled</span>
        <span><i className="dot-completed" /> Completed</span>
        <span><i className="dot-cancelled" /> Cancelled</span>
        <span><i className="dot-requested" /> Requested</span>
      </div>
    </section>
  );
};

export const SiteVisitInsightsStack: React.FC<
  Pick<SiteVisitCalendarAndInsightsProps, "stats">
> = ({ stats }) => {
  const successRate =
    stats.total > 0 ? Math.round((stats.completed / stats.total) * 100) : 0;
  const radius = 44;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (successRate / 100) * circumference;

  const steps = [
    {
      label: "Schedule Visit",
      done: stats.total > 0,
    },
    {
      label: "Conduct Visit",
      done: stats.completed > 0 || stats.scheduled > 0,
    },
    {
      label: "Update Feedback",
      done: stats.completed > 0,
    },
    {
      label: "Convert to Booking",
      done: false,
    },
  ];

  return (
    <div className="sv-insights-stack">
      <section className="sv-side-card" aria-label="Site Visit Insights">
        <div className="sv-side-card-head">
          <div className="sv-side-card-title">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="16" height="16">
              <line x1="18" y1="20" x2="18" y2="10" />
              <line x1="12" y1="20" x2="12" y2="4" />
              <line x1="6" y1="20" x2="6" y2="14" />
            </svg>
            <h3>Site Visit Insights</h3>
          </div>
        </div>

        <div className="sv-donut-wrap">
          <svg viewBox="0 0 112 112" className="sv-donut-svg">
            <circle
              cx="56"
              cy="56"
              r={radius}
              className="sv-donut-track"
            />
            <circle
              cx="56"
              cy="56"
              r={radius}
              className="sv-donut-progress"
              strokeDasharray={circumference}
              strokeDashoffset={strokeDashoffset}
            />
          </svg>
          <div className="sv-donut-center">
            <strong>{successRate}%</strong>
          </div>
        </div>

        <div className="sv-insights-caption">
          <strong>Visit Completion Rate</strong>
          <span>
            {stats.requested > 0
              ? `${stats.requested} pending portal confirmation`
              : `${stats.scheduled} active scheduled visits`}
          </span>
        </div>

        <div className="sv-insights-metrics">
          <div className="sv-insight-pill">
            <span className="sv-insight-num">{stats.total}</span>
            <span className="sv-insight-lbl">Total Visits</span>
          </div>
          <div className="sv-insight-pill is-success">
            <span className="sv-insight-num">{stats.completed}</span>
            <span className="sv-insight-lbl">Successful</span>
          </div>
        </div>
      </section>

      <section className="sv-side-card" aria-label="Site Visit Workflow">
        <div className="sv-side-card-head">
          <div className="sv-side-card-title">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="16" height="16">
              <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
              <polyline points="22 4 12 14.01 9 11.01" />
            </svg>
            <h3>Site Visit Workflow</h3>
          </div>
        </div>
        <ol className="sv-workflow-list">
          {steps.map((step, idx) => (
            <li key={step.label} className={step.done ? "is-done" : ""}>
              <span className="sv-wf-dot">{step.done ? "✓" : idx + 1}</span>
              <span>{step.label}</span>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
};
