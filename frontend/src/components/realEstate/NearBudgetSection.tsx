import React, { useCallback, useEffect, useState } from "react";
import { getNearbyBudgetProperties } from "../../services/propertyMatchService";
import type { Property } from "../../types/property";
import { describeRealEstateError } from "../../utils/realEstateErrors";
import "./realEstatePanels.css";

interface NearBudgetSectionProps {
  requirementId: string;
  requirementStatus: string;
  minBudget?: number | string | null;
  maxBudget?: number | string | null;
  budgetFrequency?: string | null;
  /** property_match.view. */
  canView: boolean;
  formatPrice: (value: number | string, currency?: string) => string;
  /** Renders one property (the host page supplies its own card, images and match action). */
  renderProperty: (property: Property) => React.ReactNode;
  /** Lets the host resolve images / details for the returned properties. */
  onLoaded?: (properties: Property[]) => void;
}

/**
 * "Just above budget" properties from GET /api/v1/property-matches/nearby-budget/{requirement_id}.
 * Loaded on request so opening a requirement does not trigger an extra query. The backend decides what counts as
 * "just above"; this component only shows the budget the requirement already carries and the list returned.
 */
export const NearBudgetSection: React.FC<NearBudgetSectionProps> = ({
  requirementId,
  requirementStatus,
  minBudget,
  maxBudget,
  budgetFrequency,
  canView,
  formatPrice,
  renderProperty,
  onLoaded,
}) => {
  const [items, setItems] = useState<Property[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // A different requirement starts from a clean slate.
  useEffect(() => {
    setItems(null);
    setError(null);
    setLoading(false);
  }, [requirementId]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getNearbyBudgetProperties(requirementId);
      setItems(data);
      onLoaded?.(data);
    } catch (err) {
      setItems(null);
      setError(describeRealEstateError(err, "Unable to load properties just above this budget.").message);
    } finally {
      setLoading(false);
    }
  }, [requirementId, onLoaded]);

  const hasMax = maxBudget !== null && maxBudget !== undefined && maxBudget !== "";
  const hasMin = minBudget !== null && minBudget !== undefined && minBudget !== "";
  const budgetText = hasMax
    ? `${hasMin ? `${formatPrice(minBudget as number | string)} to ` : "Up to "}${formatPrice(maxBudget as number | string)}${
        budgetFrequency && budgetFrequency !== "One-time" ? ` (${budgetFrequency.toLowerCase()})` : ""
      }`
    : null;

  if (!canView) return null;

  return (
    <section className="re-section" style={{ marginTop: "32px" }} aria-label="Properties just above budget">
      <div className="re-section-head">
        <div>
          <h4 className="re-section-title">
            Just above budget{items ? ` (${items.length})` : ""}
          </h4>
          <p className="re-muted">
            Available properties priced above this requirement's maximum budget, within the backend's near-budget
            allowance and matching the requirement's type, location and size.
          </p>
        </div>
        <button
          type="button"
          className="re-btn is-sm"
          onClick={() => void load()}
          disabled={loading || requirementStatus === "Closed"}
        >
          {loading ? "Loading..." : items ? "Refresh" : "Show properties just above budget"}
        </button>
      </div>

      {budgetText && (
        <p className="re-muted" style={{ marginBottom: "var(--ui-sp-3)" }}>
          Requirement budget: <strong>{budgetText}</strong>
        </p>
      )}

      {requirementStatus === "Closed" ? (
        <div className="re-banner">Closed requirements have no near-budget properties.</div>
      ) : !hasMax && items === null && !error ? (
        <div className="re-banner">
          This requirement has no maximum budget, so there is no "just above budget" range to search.
        </div>
      ) : error ? (
        <div className="re-banner is-error" role="alert">
          {error}
        </div>
      ) : loading && items === null ? (
        <p className="re-muted">Loading properties...</p>
      ) : items === null ? null : items.length === 0 ? (
        <div className="re-banner">No available properties were found just above this budget.</div>
      ) : (
        <div className="matched-properties-grid">
          {items.map((p) => (
            <React.Fragment key={p.id}>{renderProperty(p)}</React.Fragment>
          ))}
        </div>
      )}
    </section>
  );
};
