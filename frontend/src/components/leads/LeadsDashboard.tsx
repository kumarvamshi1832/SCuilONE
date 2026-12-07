import { BadgeCheck, PhoneCall, Trophy, UserPlus, UserX, Users } from "lucide-react";
import type { Lead } from "../../types/lead";
import { formatShare, summarizeLeads } from "../../utils/leadSummary";
import "./LeadsDashboard.css";

interface LeadsDashboardProps {
  /** Every lead the API returned, before search, filters and pagination. */
  leads: Lead[];
  loading: boolean;
  /** How this industry names its leads, e.g. "property" or "sales". */
  leadNoun: string;
}

export default function LeadsDashboard({ leads, loading, leadNoun }: LeadsDashboardProps) {
  if (loading) {
    return (
      <div className="lsd" aria-busy="true">
        <span className="ui-sr-only" role="status">Loading lead summary…</span>
        <div className="lsd-cards">
          {Array.from({ length: 6 }, (_, i) => <div key={i} className="ui-card lsd-card lsd-skeleton" />)}
        </div>
      </div>
    );
  }

  const { total, statuses, qualification } = summarizeLeads(leads);
  const countOf = (status: string) => statuses.find((s) => s.status === status)?.count ?? 0;
  const ofAll = (count: number) => (total > 0 ? `${formatShare(count, total)} of all leads` : "No leads yet");

  const cards = [
    { title: "Total Leads", value: total, note: `All registered ${leadNoun} leads`, icon: Users, tone: "total" },
    { title: "New Leads", value: countOf("New"), note: ofAll(countOf("New")), icon: UserPlus, tone: "new" },
    { title: "Contacted Leads", value: countOf("Contacted"), note: ofAll(countOf("Contacted")), icon: PhoneCall, tone: "contacted" },
    { title: "Qualified Leads", value: qualification.qualified.count, note: ofAll(qualification.qualified.count), icon: BadgeCheck, tone: "qualified" },
    { title: "Converted Leads", value: qualification.converted.count, note: ofAll(qualification.converted.count), icon: Trophy, tone: "converted" },
    { title: "Lost Leads", value: qualification.unqualified.count, note: ofAll(qualification.unqualified.count), icon: UserX, tone: "lost" },
  ];

  return (
    <div className="lsd">
      <ul className="lsd-cards" aria-label="Lead summary">
        {cards.map(({ title, value, note, icon: Icon, tone }) => (
          <li key={title} className="ui-card lsd-card">
            <div className="lsd-card-head">
              <span className="lsd-card-title">{title}</span>
              <span className={`lsd-card-icon lsd-tone-${tone}`}><Icon aria-hidden="true" /></span>
            </div>
            <strong className="lsd-card-value ui-num">{value.toLocaleString()}</strong>
            <span className="lsd-card-note">{note}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
