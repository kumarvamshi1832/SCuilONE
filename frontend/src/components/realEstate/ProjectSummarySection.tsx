import React, { useCallback, useEffect, useState } from "react";
import { getProjectSummary } from "../../services/projectService";
import type { ProjectSummary } from "../../types/building";
import { describeRealEstateError } from "../../utils/realEstateErrors";
import { formatInr } from "../../utils/money";
import { InventoryFigures } from "./InventoryFigures";
import "./realEstatePanels.css";

interface ProjectSummarySectionProps {
  projectId: string;
  /** project.view. */
  canView: boolean;
}

/** Live project-wide inventory rollup and verified earnings from GET /api/v1/projects/{id}/summary. */
export const ProjectSummarySection: React.FC<ProjectSummarySectionProps> = ({ projectId, canView }) => {
  const [summary, setSummary] = useState<ProjectSummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!canView) return;
    setLoading(true);
    setError(null);
    try {
      setSummary(await getProjectSummary(projectId));
    } catch (err) {
      setSummary(null);
      setError(describeRealEstateError(err, "Unable to load the project inventory summary.").message);
    } finally {
      setLoading(false);
    }
  }, [projectId, canView]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!canView) {
    return (
      <section className="re-section" aria-label="Project inventory summary">
        <div className="re-banner is-error" role="alert">
          Access denied: you do not have permission to view the project inventory summary.
        </div>
      </section>
    );
  }

  return (
    <section className="re-section" aria-label="Project inventory summary" style={{ marginBottom: "var(--ui-sp-4)" }}>
      <div className="re-section-head">
        <h4 className="re-section-title">Inventory and verified earnings</h4>
        <button type="button" className="re-btn is-sm" onClick={() => void load()} disabled={loading}>
          {loading ? "Refreshing..." : "Refresh"}
        </button>
      </div>
      {loading && !summary ? (
        <p className="re-muted">Loading project summary...</p>
      ) : error ? (
        <div className="re-banner is-error" role="alert">
          {error}
        </div>
      ) : summary ? (
        summary.actual_buildings === 0 ? (
          <div className="re-banner">This project has no buildings yet, so there is no inventory to summarise.</div>
        ) : (
          <>
            <div className="re-actions" style={{ marginBottom: "var(--ui-sp-3)" }}>
              <span className="re-pill">{summary.actual_buildings} building{summary.actual_buildings === 1 ? "" : "s"}</span>
              <span className="re-pill">Construction: {summary.construction_status}</span>
              <span className="re-pill">Status: {summary.status}</span>
            </div>
            <InventoryFigures data={summary} />
            {summary.buildings.length > 0 && (
              <div className="re-table-wrap" style={{ marginTop: "var(--ui-sp-3)" }}>
                <table className="re-table">
                  <thead>
                    <tr>
                      <th>Building</th>
                      <th className="is-num">Units</th>
                      <th className="is-num">Available</th>
                      <th className="is-num">Reserved</th>
                      <th className="is-num">Booked</th>
                      <th className="is-num">Sold</th>
                      <th className="is-num">Rented/leased</th>
                      <th className="is-num">Inactive</th>
                      <th className="is-num">Total earned</th>
                    </tr>
                  </thead>
                  <tbody>
                    {summary.buildings.map((b) => (
                      <tr key={b.building_id}>
                        <td>
                          {b.building_name}
                          {b.building_code ? ` (${b.building_code})` : ""}
                        </td>
                        <td className="is-num">{b.total_units}</td>
                        <td className="is-num">{b.available}</td>
                        <td className="is-num">{b.reserved}</td>
                        <td className="is-num">{b.booked}</td>
                        <td className="is-num">{b.sold}</td>
                        <td className="is-num">{b.rented_or_leased}</td>
                        <td className="is-num">{b.inactive}</td>
                        <td className="is-num">{formatInr(b.total_earned)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )
      ) : null}
    </section>
  );
};
