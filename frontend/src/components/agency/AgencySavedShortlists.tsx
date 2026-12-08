import { useCallback, useEffect, useMemo, useState } from "react";
import { agencyListSharedProperties } from "../../services/agencyCollaborationService";
import { listOwnPropertyInventory } from "../../services/paidAgencyDashboardService";
import type { AgencyLead, AgencyRequirement, AgencyShortlistRecord } from "../../types/agencyWorkflow";
import { buildSavedShortlistRows, type ShortlistProperty } from "../../utils/agencyShortlists";
import {
  extractApiError,
  formatRequirementDate,
  getRequirementTypeLabel,
} from "../../utils/agencyWorkflowUtils";

interface Props {
  /** Null while loading, or when the list could not be read. */
  records: AgencyShortlistRecord[] | null;
  error: string | null;
  loading: boolean;
  requirements: AgencyRequirement[];
  leadsById: Record<string, AgencyLead>;
  onOpenMatches: (requirement: AgencyRequirement) => void;
  onRetry: () => void;
}

const PREVIEW_COUNT = 8;

export default function AgencySavedShortlists({
  records,
  error,
  loading,
  requirements,
  leadsById,
  onOpenMatches,
  onRetry,
}: Props) {
  const [ownProperties, setOwnProperties] = useState<ShortlistProperty[]>([]);
  const [partnerProperties, setPartnerProperties] = useState<ShortlistProperty[]>([]);
  const [namesLoading, setNamesLoading] = useState(false);
  const [namesError, setNamesError] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);

  // Each list is only read when a saved record needs it, so free agencies never ask for own inventory.
  const needsOwn = Boolean(records?.some((r) => r.source_type === "own_agency"));
  const needsPartner = Boolean(records?.some((r) => r.source_type !== "own_agency"));
  // Re-read names when a property that was not shortlisted before appears.
  const propertyKey = records?.map((r) => r.property_id).sort().join(",") ?? "";

  const loadNames = useCallback(async () => {
    setNamesLoading(true);
    const failures: string[] = [];
    await Promise.all([
      needsOwn
        ? listOwnPropertyInventory()
            .then((inventory) => setOwnProperties(inventory.rows))
            .catch((err) => void failures.push(extractApiError(err, "Your own listings could not be loaded.")))
        : Promise.resolve(),
      needsPartner
        ? agencyListSharedProperties()
            .then((res) => setPartnerProperties(res.items))
            .catch((err) => void failures.push(extractApiError(err, "Partner listings could not be loaded.")))
        : Promise.resolve(),
    ]);
    setNamesError(failures.join(" ") || null);
    setNamesLoading(false);
  }, [needsOwn, needsPartner]);

  useEffect(() => {
    if (propertyKey) void loadNames();
  }, [propertyKey, loadNames]);

  const rows = useMemo(
    () => buildSavedShortlistRows(records ?? [], ownProperties, partnerProperties),
    [records, ownProperties, partnerProperties]
  );
  const requirementsById = useMemo(() => new Map(requirements.map((r) => [r.id, r])), [requirements]);
  const visibleRows = showAll ? rows : rows.slice(0, PREVIEW_COUNT);

  return (
    <div className="agency-card agency-saved">
      <div className="agency-card-head">
        <div>
          <h2 className="agency-card-title">
            Saved shortlists
            {records && <span className="agency-req-count">{records.length}</span>}
          </h2>
          <p className="agency-card-desc">Properties kept for your clients, and where each one comes from.</p>
        </div>
      </div>

      {(error || namesError) && (
        <div className="agency-alert agency-alert-error" role="alert">
          <div className="agency-alert-content">
            <span>{error || namesError}</span>
          </div>
          <button type="button" className="agency-btn-secondary" onClick={error ? onRetry : () => void loadNames()}>
            Retry
          </button>
        </div>
      )}

      {loading && !records ? (
        <div className="agency-loading-box">Loading saved shortlists...</div>
      ) : !records ? null : records.length === 0 ? (
        <div className="agency-empty-state">
          <h3>Nothing shortlisted yet</h3>
          <p>Use Find matches on a requirement, then shortlist the listings worth showing your client.</p>
        </div>
      ) : (
        <>
          <ul className="agency-saved-list">
            {visibleRows.map((row) => {
              const requirement = requirementsById.get(row.requirementId);
              const client = requirement?.lead_name || leadsById[row.leadId]?.full_name || "Client";
              const shortId = row.propertyId.slice(0, 8).toUpperCase();
              return (
                <li key={row.id} className="agency-saved-row">
                  <div className="agency-saved-main">
                    <p className="agency-saved-name">
                      {row.propertyName ?? `Property #${shortId}`}
                      <span className={`agency-badge ${row.isOwn ? "badge-success" : "badge-info"}`}>
                        {row.sourceLabel}
                      </span>
                    </p>
                    <p className="agency-saved-meta">
                      For {client}
                      {requirement ? ` (${getRequirementTypeLabel(requirement.transaction_type).toLowerCase()})` : ""}
                      {row.location ? ` · ${row.location}` : ""}
                      {row.companyName ? ` · ${row.companyName}` : ""}
                      {` · Saved ${formatRequirementDate(row.createdAt)}`}
                    </p>
                    {!row.propertyName && !namesLoading && !namesError && (
                      <p className="agency-saved-meta">
                        Details unavailable: it may have been removed or is no longer shared with you.
                      </p>
                    )}
                  </div>
                  {requirement && (
                    <button type="button" className="agency-btn-secondary" onClick={() => onOpenMatches(requirement)}>
                      View matches
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
          {rows.length > PREVIEW_COUNT && (
            <button type="button" className="agency-btn-secondary" onClick={() => setShowAll((v) => !v)}>
              {showAll ? "Show fewer" : `Show all ${rows.length}`}
            </button>
          )}
        </>
      )}
    </div>
  );
}
