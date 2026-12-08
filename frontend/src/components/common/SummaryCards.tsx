import type { LucideIcon } from "lucide-react";
// The same card styles as the Leads summary, so the CRM lists look alike.
import "../leads/LeadsDashboard.css";

export interface SummaryCard {
  title: string;
  /** null when the figure could not be loaded. */
  value: number | null;
  note: string;
  icon: LucideIcon;
  tone: "total" | "new" | "contacted" | "qualified" | "converted" | "lost";
}

interface SummaryCardsProps {
  label: string;
  cards: SummaryCard[];
  loading: boolean;
}

export default function SummaryCards({ label, cards, loading }: SummaryCardsProps) {
  if (loading) {
    return (
      <div className="lsd" aria-busy="true">
        <span className="ui-sr-only" role="status">Loading {label.toLowerCase()}…</span>
        <div className="lsd-cards">
          {cards.map((card) => <div key={card.title} className="ui-card lsd-card lsd-skeleton" />)}
        </div>
      </div>
    );
  }

  return (
    <div className="lsd">
      <ul className="lsd-cards" aria-label={label}>
        {cards.map(({ title, value, note, icon: Icon, tone }) => (
          <li key={title} className="ui-card lsd-card">
            <div className="lsd-card-head">
              <span className="lsd-card-title">{title}</span>
              <span className={`lsd-card-icon lsd-tone-${tone}`}><Icon aria-hidden="true" /></span>
            </div>
            <strong className="lsd-card-value ui-num">{value === null ? "—" : value.toLocaleString()}</strong>
            <span className="lsd-card-note">{note}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
