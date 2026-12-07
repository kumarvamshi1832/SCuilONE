import { Link } from "react-router-dom";
import type { AttentionItem } from "../../utils/agencyDashboardInsights";
import { CheckCircleIcon, ChevronRightIcon } from "../common/SupportPortalIcons";

interface Props {
  items: AttentionItem[];
  loading: boolean;
  /** Some source could not be read, so an empty list must not be reported as "all clear". */
  incomplete: boolean;
  /** Shown in the paid workspace, where visits and some payments are tracked per browser. */
  note?: string;
}

const STATUS: Record<AttentionItem["group"], string> = {
  action: "Action needed",
  pending: "Waiting",
};

/** Action center: open items first by who has the next step, counted from loaded records only. */
export default function AgencyNeedsAttention({ items, loading, incomplete, note }: Props) {
  const ordered = [
    ...items.filter((item) => item.group === "action"),
    ...items.filter((item) => item.group === "pending"),
  ];
  const actionCount = items.filter((item) => item.group === "action").length;

  return (
    <section className="agency-card agd-panel agd-attention" aria-labelledby="agd-attention-title">
      <div className="agency-card-head">
        <div>
          <h2 id="agd-attention-title" className="agency-card-title">
            Action center
          </h2>
          <p className="agency-card-desc">Bookings, payments and approvals that are still open.</p>
        </div>
        {!loading && actionCount > 0 && (
          <span className="agd-attention-total">
            {actionCount} {actionCount === 1 ? "needs" : "need"} you
          </span>
        )}
      </div>
      <div className="agd-panel-body">
        {loading ? (
          <div className="agd-attention-list" aria-hidden="true">
            <span className="ag-skeleton" style={{ width: "100%", height: 52 }} />
            <span className="ag-skeleton" style={{ width: "100%", height: 52 }} />
            <span className="ag-skeleton" style={{ width: "100%", height: 52 }} />
          </div>
        ) : (
          <>
            {ordered.length === 0 && !incomplete && (
              <div className="agd-attention-clear">
                <span className="agd-attention-clear-icon" aria-hidden="true">
                  <CheckCircleIcon size={22} />
                </span>
                <div>
                  <strong>You are all caught up</strong>
                  <span>No booking, payment or approval is waiting right now.</span>
                </div>
              </div>
            )}
            {ordered.length > 0 && (
              <ul className="agd-attention-list">
                {ordered.map((item) => (
                  <li key={item.key}>
                    <Link to={item.to} state={item.state} className={`agd-attention-row is-${item.group}`}>
                      <strong className="agd-attention-count">{item.count}</strong>
                      <span className="agd-attention-label">{item.label}</span>
                      <span className="agd-attention-status">{STATUS[item.group]}</span>
                      <ChevronRightIcon size={16} />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
            {incomplete && (
              <p className="agd-attention-note" role="status">
                Some information could not be loaded, so this list may be incomplete.
              </p>
            )}
            {note && <p className="agd-attention-note">{note}</p>}
          </>
        )}
      </div>
    </section>
  );
}
