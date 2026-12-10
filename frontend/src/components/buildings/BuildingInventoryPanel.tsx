import React, { useCallback, useEffect, useState } from "react";
import {
  generateBuildingUnits,
  getBuildingSummary,
  releaseBuildingForSale,
} from "../../services/buildingService";
import type {
  Building,
  BuildingGenerateUnitsPayload,
  BuildingGenerateUnitsResult,
  BuildingReleaseForSaleResult,
  BuildingSummary,
} from "../../types/building";
import { LISTING_TYPES, PROPERTY_TYPES } from "../../types/property";
import { describeRealEstateError } from "../../utils/realEstateErrors";
import { formatInr } from "../../utils/money";
import { InventoryFigures } from "../realEstate/InventoryFigures";
import { ReConfirmDialog } from "../realEstate/ReConfirmDialog";
import "../realEstate/realEstatePanels.css";

interface BuildingInventoryPanelProps {
  building: Building;
  /** building.view (the page already requires it; kept explicit so the panel never assumes it). */
  canView: boolean;
  /** building.update: gates generate-units and release-for-sale. */
  canUpdate: boolean;
  /** Called after a successful mutation so the host page can refresh the building list / record. */
  onChanged: () => void;
  onToast: (text: string, type?: "success" | "error") => void;
}

const MAX_RESULT_ROWS = 200;

export const BuildingInventoryPanel: React.FC<BuildingInventoryPanelProps> = ({
  building,
  canView,
  canUpdate,
  onChanged,
  onToast,
}) => {
  const [summary, setSummary] = useState<BuildingSummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Generate units form (strings so the inputs can be cleared; sent as numbers).
  const [startFloor, setStartFloor] = useState("1");
  const [endFloor, setEndFloor] = useState("");
  const [unitsPerFloor, setUnitsPerFloor] = useState("2");
  const [prefix, setPrefix] = useState("");
  const [propertyType, setPropertyType] = useState<string>("Apartment");
  const [listingType, setListingType] = useState<string>("Sale");
  const [genErrors, setGenErrors] = useState<Record<string, string>>({});
  const [genConfirm, setGenConfirm] = useState<BuildingGenerateUnitsPayload | null>(null);
  const [generating, setGenerating] = useState(false);
  const [genError, setGenError] = useState<string | null>(null);
  const [genResult, setGenResult] = useState<BuildingGenerateUnitsResult | null>(null);

  // Release for sale
  const [markCompleted, setMarkCompleted] = useState(false);
  const [releaseConfirm, setReleaseConfirm] = useState(false);
  const [releasing, setReleasing] = useState(false);
  const [releaseError, setReleaseError] = useState<string | null>(null);
  const [releaseResult, setReleaseResult] = useState<BuildingReleaseForSaleResult | null>(null);

  const loadSummary = useCallback(async () => {
    if (!canView) return;
    setLoading(true);
    setLoadError(null);
    try {
      setSummary(await getBuildingSummary(building.id));
    } catch (err) {
      setSummary(null);
      setLoadError(describeRealEstateError(err, "Unable to load the building inventory summary.").message);
    } finally {
      setLoading(false);
    }
  }, [building.id, canView]);

  useEffect(() => {
    setGenResult(null);
    setReleaseResult(null);
    setGenError(null);
    setReleaseError(null);
    void loadSummary();
  }, [loadSummary]);

  const parseIntField = (raw: string): number | null => {
    const t = raw.trim();
    return /^\d+$/.test(t) ? Number(t) : null;
  };

  const requestGenerate = (e: React.FormEvent) => {
    e.preventDefault();
    const errors: Record<string, string> = {};
    const start = parseIntField(startFloor);
    const end = endFloor.trim() === "" ? undefined : parseIntField(endFloor);
    const perFloor = parseIntField(unitsPerFloor);
    if (start === null || start < 1 || start > 200) errors.startFloor = "Enter a whole number from 1 to 200.";
    if (end === null || (end !== undefined && (end < 1 || end > 200))) errors.endFloor = "Enter a whole number from 1 to 200, or leave blank.";
    if (start !== null && end !== undefined && end !== null && end < start) {
      errors.endFloor = "End floor cannot be less than start floor.";
    }
    if (perFloor === null || perFloor < 1 || perFloor > 50) errors.unitsPerFloor = "Enter a whole number from 1 to 50.";
    if (prefix.length > 20) errors.prefix = "Prefix can be at most 20 characters.";
    setGenErrors(errors);
    if (Object.keys(errors).length > 0 || start === null || perFloor === null) return;

    const payload: BuildingGenerateUnitsPayload = {
      start_floor: start,
      units_per_floor: perFloor,
      property_type: propertyType,
      listing_type: listingType,
    };
    if (end !== undefined && end !== null) payload.end_floor = end;
    // Blank prefix means "use the backend default" (building code + "-"); an explicit value is sent as typed.
    if (prefix.trim() !== "") payload.prefix = prefix.trim();
    setGenError(null);
    setGenConfirm(payload);
  };

  const confirmGenerate = async () => {
    if (!genConfirm) return;
    setGenerating(true);
    setGenError(null);
    try {
      const result = await generateBuildingUnits(building.id, genConfirm);
      setGenResult(result);
      setGenConfirm(null);
      onToast(
        `Generated ${result.created_count} unit${result.created_count === 1 ? "" : "s"} (${result.skipped_existing_count} already existed).`,
        "success"
      );
      onChanged();
      await loadSummary();
    } catch (err) {
      const info = describeRealEstateError(err, "Unable to generate units.");
      setGenConfirm(null);
      setGenError(info.message);
      onToast(info.message, "error");
    } finally {
      setGenerating(false);
    }
  };

  const confirmRelease = async () => {
    setReleasing(true);
    setReleaseError(null);
    try {
      const result = await releaseBuildingForSale(building.id, { mark_building_completed: markCompleted });
      setReleaseResult(result);
      setReleaseConfirm(false);
      onToast(
        `Released ${result.released_count} unit${result.released_count === 1 ? "" : "s"} (${result.skipped_unpriced_count} skipped, no price).`,
        "success"
      );
      onChanged();
      await loadSummary();
    } catch (err) {
      const info = describeRealEstateError(err, "Unable to release units for sale.");
      setReleaseConfirm(false);
      setReleaseError(info.message);
      onToast(info.message, "error");
    } finally {
      setReleasing(false);
    }
  };

  if (!canView) {
    return (
      <div className="re-banner is-error" role="alert">
        Access denied: you do not have permission to view building inventory.
      </div>
    );
  }

  return (
    <div className="re-panel">
      <section className="re-section" aria-label="Live inventory summary">
        <div className="re-section-head">
          <h4 className="re-section-title">Live inventory and verified earnings</h4>
          <button type="button" className="re-btn is-sm" onClick={() => void loadSummary()} disabled={loading}>
            {loading ? "Refreshing..." : "Refresh"}
          </button>
        </div>
        {loading && !summary ? (
          <p className="re-muted">Loading inventory summary...</p>
        ) : loadError ? (
          <div className="re-banner is-error" role="alert">
            {loadError}
          </div>
        ) : summary ? (
          summary.total_units === 0 ? (
            <div className="re-banner">
              This building has no units yet. {canUpdate ? "Generate shell units below to start building its inventory." : ""}
            </div>
          ) : (
            <InventoryFigures data={summary} />
          )
        ) : null}
      </section>

      {canUpdate ? (
        <>
          <section className="re-section" aria-label="Generate units">
            <div className="re-section-head">
              <h4 className="re-section-title">Generate shell units</h4>
            </div>
            <p className="re-muted" style={{ marginBottom: "var(--ui-sp-3)" }}>
              Creates Inactive units (for example A-101, A-102, A-201) with no price. Enter room details and pricing on
              each unit, then release the building for sale. Units whose number already exists are skipped.
            </p>
            <form onSubmit={requestGenerate} noValidate>
              <div className="re-form-grid">
                <div className="re-field">
                  <label htmlFor="bld-gen-start">Start floor</label>
                  <input
                    id="bld-gen-start"
                    inputMode="numeric"
                    value={startFloor}
                    onChange={(e) => setStartFloor(e.target.value)}
                    aria-invalid={Boolean(genErrors.startFloor)}
                  />
                  {genErrors.startFloor && <span className="re-field-error">{genErrors.startFloor}</span>}
                </div>
                <div className="re-field">
                  <label htmlFor="bld-gen-end">End floor (optional)</label>
                  <input
                    id="bld-gen-end"
                    inputMode="numeric"
                    placeholder={`Default ${Math.max(1, building.total_floors)}`}
                    value={endFloor}
                    onChange={(e) => setEndFloor(e.target.value)}
                    aria-invalid={Boolean(genErrors.endFloor)}
                  />
                  {genErrors.endFloor && <span className="re-field-error">{genErrors.endFloor}</span>}
                </div>
                <div className="re-field">
                  <label htmlFor="bld-gen-per">Units per floor</label>
                  <input
                    id="bld-gen-per"
                    inputMode="numeric"
                    value={unitsPerFloor}
                    onChange={(e) => setUnitsPerFloor(e.target.value)}
                    aria-invalid={Boolean(genErrors.unitsPerFloor)}
                  />
                  {genErrors.unitsPerFloor && <span className="re-field-error">{genErrors.unitsPerFloor}</span>}
                </div>
                <div className="re-field">
                  <label htmlFor="bld-gen-prefix">Unit prefix (optional)</label>
                  <input
                    id="bld-gen-prefix"
                    maxLength={20}
                    placeholder={building.building_code ? `Default ${building.building_code}-` : "No prefix"}
                    value={prefix}
                    onChange={(e) => setPrefix(e.target.value)}
                    aria-invalid={Boolean(genErrors.prefix)}
                  />
                  {genErrors.prefix && <span className="re-field-error">{genErrors.prefix}</span>}
                </div>
                <div className="re-field">
                  <label htmlFor="bld-gen-type">Property type</label>
                  <select id="bld-gen-type" value={propertyType} onChange={(e) => setPropertyType(e.target.value)}>
                    {PROPERTY_TYPES.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="re-field">
                  <label htmlFor="bld-gen-listing">Listing type</label>
                  <select id="bld-gen-listing" value={listingType} onChange={(e) => setListingType(e.target.value)}>
                    {LISTING_TYPES.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="re-actions" style={{ marginTop: "var(--ui-sp-3)" }}>
                <button type="submit" className="re-btn is-primary" disabled={generating}>
                  Generate units
                </button>
              </div>
            </form>
            {genError && (
              <div className="re-banner is-error" role="alert" style={{ marginTop: "var(--ui-sp-3)" }}>
                {genError}
              </div>
            )}
            {genResult && (
              <div style={{ marginTop: "var(--ui-sp-3)" }}>
                <div className="re-banner is-success" role="status">
                  Created {genResult.created_count} unit{genResult.created_count === 1 ? "" : "s"}; skipped{" "}
                  {genResult.skipped_existing_count} that already existed. {genResult.building_name} now has{" "}
                  {genResult.total_building_units} unit{genResult.total_building_units === 1 ? "" : "s"}.
                </div>
                {genResult.created_units.length > 0 && (
                  <div className="re-table-wrap" style={{ marginTop: "var(--ui-sp-2)" }}>
                    <table className="re-table">
                      <thead>
                        <tr>
                          <th>Unit</th>
                          <th>Name</th>
                          <th>Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {genResult.created_units.slice(0, MAX_RESULT_ROWS).map((u) => (
                          <tr key={u.id}>
                            <td>{u.unit_number || "-"}</td>
                            <td>{u.name}</td>
                            <td>
                              <span className="re-pill">{u.status}</span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {genResult.created_units.length > MAX_RESULT_ROWS && (
                  <p className="re-muted" style={{ marginTop: "var(--ui-sp-2)" }}>
                    Showing the first {MAX_RESULT_ROWS} of {genResult.created_units.length} created units.
                  </p>
                )}
              </div>
            )}
          </section>

          <section className="re-section" aria-label="Release for sale">
            <div className="re-section-head">
              <h4 className="re-section-title">Release for sale</h4>
            </div>
            <p className="re-muted" style={{ marginBottom: "var(--ui-sp-3)" }}>
              Marks every priced Inactive unit in this building as Available, even while the parent project is still
              under construction. Units without a price stay Inactive and are listed in the result.
            </p>
            <label className="re-check">
              <input type="checkbox" checked={markCompleted} onChange={(e) => setMarkCompleted(e.target.checked)} />
              <span>Also mark this building's construction status as Completed</span>
            </label>
            <div className="re-actions" style={{ marginTop: "var(--ui-sp-3)" }}>
              <button
                type="button"
                className="re-btn is-primary"
                onClick={() => {
                  setReleaseError(null);
                  setReleaseConfirm(true);
                }}
                disabled={releasing}
              >
                Release for sale
              </button>
            </div>
            {releaseError && (
              <div className="re-banner is-error" role="alert" style={{ marginTop: "var(--ui-sp-3)" }}>
                {releaseError}
              </div>
            )}
            {releaseResult && (
              <div style={{ marginTop: "var(--ui-sp-3)" }}>
                <div className="re-banner is-success" role="status">
                  Released {releaseResult.released_count} unit{releaseResult.released_count === 1 ? "" : "s"};{" "}
                  {releaseResult.skipped_unpriced_count} skipped because no price is set. Construction status:{" "}
                  {releaseResult.construction_status}.
                </div>
                {releaseResult.released_units.length > 0 && (
                  <div className="re-table-wrap" style={{ marginTop: "var(--ui-sp-2)" }}>
                    <table className="re-table">
                      <thead>
                        <tr>
                          <th>Released unit</th>
                          <th>Name</th>
                          <th className="is-num">Price</th>
                        </tr>
                      </thead>
                      <tbody>
                        {releaseResult.released_units.slice(0, MAX_RESULT_ROWS).map((u) => (
                          <tr key={u.id}>
                            <td>{u.unit_number || "-"}</td>
                            <td>{u.name}</td>
                            <td className="is-num">{u.price !== undefined ? formatInr(u.price) : "-"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {releaseResult.skipped_unpriced_units.length > 0 && (
                  <div className="re-table-wrap" style={{ marginTop: "var(--ui-sp-2)" }}>
                    <table className="re-table">
                      <thead>
                        <tr>
                          <th>Skipped (no price)</th>
                          <th>Name</th>
                        </tr>
                      </thead>
                      <tbody>
                        {releaseResult.skipped_unpriced_units.slice(0, MAX_RESULT_ROWS).map((u) => (
                          <tr key={u.id}>
                            <td>{u.unit_number || "-"}</td>
                            <td>{u.name}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </section>
        </>
      ) : (
        <p className="re-muted">You have view-only access: generating units and releasing for sale need building update permission.</p>
      )}

      {genConfirm && (
        <ReConfirmDialog
          title="Generate shell units"
          confirmLabel="Generate units"
          busy={generating}
          onConfirm={() => void confirmGenerate()}
          onCancel={() => setGenConfirm(null)}
        >
          <p className="re-muted">
            This creates Inactive, unpriced units in <strong>{building.name}</strong> from floor {genConfirm.start_floor}
            {genConfirm.end_floor !== undefined && genConfirm.end_floor !== null ? ` to floor ${genConfirm.end_floor}` : " to the building's top floor"},{" "}
            {genConfirm.units_per_floor} per floor, as {genConfirm.property_type} / {genConfirm.listing_type}. Existing
            unit numbers are skipped. Continue?
          </p>
        </ReConfirmDialog>
      )}

      {releaseConfirm && (
        <ReConfirmDialog
          title="Release building for sale"
          confirmLabel="Release units"
          busy={releasing}
          onConfirm={() => void confirmRelease()}
          onCancel={() => setReleaseConfirm(false)}
        >
          <p className="re-muted">
            All priced Inactive units in <strong>{building.name}</strong> become Available for customers.
            {markCompleted ? " The building's construction status will also be set to Completed." : ""} Unpriced units
            are left Inactive. Continue?
          </p>
        </ReConfirmDialog>
      )}
    </div>
  );
};
