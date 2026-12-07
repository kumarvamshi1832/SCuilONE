import type { ReactNode } from "react";

export interface BarListRow {
  key: string;
  label: string;
  value: number;
  /** Opens the list this row summarises. */
  onSelect: () => void;
  /** Accessible name and tooltip, e.g. "View New leads". */
  actionLabel: string;
  /** Colour role of the part in the "split" form (e.g. "success", "neutral"). */
  tone?: string;
}

interface BarListCardProps {
  title: string;
  /** Short total shown beside the title, e.g. "16 leads". */
  meta?: string;
  /** One line under the title saying what the breakdown shows. */
  caption?: string;
  rows: BarListRow[];
  emptyText: string;
  /**
   * How the breakdown is drawn. The numbers and click-throughs are the same in every form.
   * - "list": ranked horizontal bars, for comparing categories (default).
   * - "columns": one column per row in the given order, for ordered stages.
   * - "split": one segmented bar and a legend, for a whole split into a few parts.
   */
  form?: "list" | "columns" | "split";
  /** Replaces the rows (loading and error states). */
  children?: ReactNode;
}

const pct = (value: number, total: number) => Math.round((value / Math.max(1, total)) * 100);

/**
 * A breakdown card. Presentation only: it renders the numbers it is given, and every row is a
 * button that opens the matching list.
 */
export default function BarListCard({
  title,
  meta,
  caption,
  rows,
  emptyText,
  form = "list",
  children,
}: BarListCardProps) {
  const total = rows.reduce((sum, row) => sum + row.value, 0);
  const max = rows.reduce((largest, row) => Math.max(largest, row.value), 0);

  const body = () => {
    if (children) return <div className="ui-barlist-state">{children}</div>;
    if (rows.length === 0 || total === 0) {
      return (
        <div className="ui-barlist-state ui-barlist-empty">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M3 3v18h18" />
            <path d="M7 15v2M12 11v6M17 7v10" />
          </svg>
          <p>{emptyText}</p>
        </div>
      );
    }

    if (form === "columns") {
      // A few round gridlines so a column's height can be read against something.
      const step = max <= 4 ? 1 : Math.ceil(max / 4);
      const top = Math.max(step, Math.ceil(max / step) * step);
      const ticks: number[] = [];
      for (let t = 0; t <= top; t += step) ticks.push(t);
      return (
        <div className="ui-cols" style={{ ["--cols" as string]: rows.length }}>
          <div className="ui-cols-plot">
            <div className="ui-cols-grid" aria-hidden="true">
              {ticks.map((t) => (
                <span key={t} className="ui-cols-tick" style={{ bottom: `${(t / top) * 100}%` }}>
                  <span className="ui-num">{t}</span>
                </span>
              ))}
            </div>
            <ul className="ui-cols-bars">
              {rows.map((row) => {
                const share = pct(row.value, total);
                return (
                  <li key={row.key}>
                    <button
                      type="button"
                      className="ui-cols-hit"
                      onClick={row.onSelect}
                      aria-label={`${row.label}: ${row.value} of ${total}, ${share} percent. ${row.actionLabel}`}
                    >
                      <span
                        className="ui-cols-bar"
                        style={{ height: `${row.value > 0 ? Math.max((row.value / top) * 100, 2) : 0}%` }}
                      >
                        <span className="ui-cols-value ui-num">{row.value}</span>
                      </span>
                      <span className="ui-tip" role="presentation">
                        <strong>{row.label}</strong>
                        <span className="ui-num">
                          {row.value} of {total} · {share}%
                        </span>
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
          <ul className="ui-cols-labels" aria-hidden="true">
            {rows.map((row) => (
              <li key={row.key} title={row.label}>
                {row.label}
              </li>
            ))}
          </ul>
        </div>
      );
    }

    if (form === "split") {
      return (
        <div className="ui-split">
          <div className="ui-split-bar" aria-hidden="true">
            {rows
              .filter((row) => row.value > 0)
              .map((row) => {
                const share = pct(row.value, total);
                return (
                  <span
                    key={row.key}
                    className={`ui-split-seg ui-tone--${row.tone || "neutral"}`}
                    style={{ flexGrow: row.value }}
                    title={`${row.label}: ${row.value} (${share}%)`}
                  >
                    {share >= 14 && <span className="ui-split-share ui-num">{share}%</span>}
                  </span>
                );
              })}
          </div>
          <ul className="ui-split-legend">
            {rows.map((row) => {
              const share = pct(row.value, total);
              return (
                <li key={row.key}>
                  <button
                    type="button"
                    className={`ui-split-row${row.value === 0 ? " is-zero" : ""}`}
                    onClick={row.onSelect}
                    title={row.actionLabel}
                    aria-label={`${row.label}: ${row.value} of ${total}, ${share} percent. ${row.actionLabel}`}
                  >
                    <span className={`ui-split-dot ui-tone--${row.tone || "neutral"}`} aria-hidden="true" />
                    <span className="ui-split-label">{row.label}</span>
                    <span className="ui-split-value ui-num">{row.value}</span>
                    <span className="ui-split-pct ui-num">{share}%</span>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      );
    }

    return (
      <ul className="ui-barlist">
        {rows.map((row) => {
          const share = pct(row.value, total);
          const width = max > 0 ? (row.value / max) * 100 : 0;
          return (
            <li key={row.key}>
              <button
                type="button"
                className="ui-barlist-row"
                onClick={row.onSelect}
                title={`${row.actionLabel}: ${row.value} of ${total} (${share}%)`}
                aria-label={`${row.label}: ${row.value} of ${total}, ${share} percent. ${row.actionLabel}`}
              >
                <span className="ui-barlist-label">{row.label}</span>
                <span className="ui-barlist-track" aria-hidden="true">
                  <span
                    className="ui-barlist-bar"
                    style={{ width: `${row.value > 0 ? Math.max(width, 2) : 0}%` }}
                  />
                </span>
                <span className="ui-barlist-value ui-num">{row.value}</span>
                <span className="ui-barlist-share ui-num">{share}%</span>
              </button>
            </li>
          );
        })}
      </ul>
    );
  };

  return (
    <section className={`ui-card ui-barlist-card ui-barlist-card--${form}`}>
      <div className="ui-card-head">
        <div className="ui-card-head-text">
          <h3 className="ui-card-title">{title}</h3>
          {caption && <p className="ui-card-caption">{caption}</p>}
        </div>
        {meta && <span className="ui-card-meta ui-num">{meta}</span>}
      </div>
      {body()}
    </section>
  );
}
