import { Building2, ClipboardList, Wallet } from "lucide-react";

const HIGHLIGHTS = [
  {
    icon: Building2,
    title: "Shared inventory",
    text: "Browse the live properties partner companies share with your agency.",
  },
  {
    icon: ClipboardList,
    title: "Requirements & matches",
    text: "Capture what each client needs and shortlist the properties that fit.",
  },
  {
    icon: Wallet,
    title: "Visits to commissions",
    text: "Schedule site visits, follow bookings and track what you have earned.",
  },
] as const;

/**
 * Brand panel shown beside the agency sign-in and onboarding forms.
 * Presentational only: it describes the portal and holds no state.
 */
export default function AgencyAuthAside() {
  return (
    <aside className="agency-auth-aside" aria-label="About the agency portal">
      <div className="agency-auth-lockup">
        <span className="agency-auth-mark" aria-hidden="true">
          <Building2 size={20} strokeWidth={2} />
        </span>
        <span className="agency-auth-lockup-text">
          <strong>SCuilONE</strong>
          <span>Agency Portal</span>
        </span>
      </div>

      <div className="agency-auth-pitch">
        <h2>One workspace for every deal you close with your partner companies.</h2>
        <ul className="agency-auth-points">
          {HIGHLIGHTS.map(({ icon: Icon, title, text }) => (
            <li key={title}>
              <span className="agency-auth-point-icon" aria-hidden="true">
                <Icon size={18} strokeWidth={1.9} />
              </span>
              <span>
                <strong>{title}</strong>
                <span>{text}</span>
              </span>
            </li>
          ))}
        </ul>
      </div>

      <p className="agency-auth-foot">Real estate collaboration, built for agencies.</p>
    </aside>
  );
}
