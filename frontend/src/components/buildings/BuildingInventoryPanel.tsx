import React, { useCallback, useEffect, useMemo, useState } from "react";
import type {
  Building,
  BuildingGenerateUnitsResult,
  BuildingReleaseForSaleResult,
  BuildingSummary,
  BuildingUnitItem,
} from "../../types/building";
import {
  AREA_UNITS,
  FURNISHING_TYPES,
  LISTING_TYPES,
  PROPERTY_IMAGE_CATEGORIES,
  PROPERTY_TYPES,
  type PropertyImage,
  type PropertyUpdate,
} from "../../types/property";
import {
  generateBuildingUnits,
  getBuildingSummary,
  getBuildingUnits,
  releaseBuildingForSale,
} from "../../services/buildingService";
import {
  deletePropertyImage,
  getPropertyImages,
  updateProperty,
  updatePropertyImage,
  uploadPropertyImages,
} from "../../services/propertyService";
import {
  InventoryFigures,
} from "../realEstate/InventoryFigures";
import "../realEstate/realEstatePanels.css";

interface BuildingInventoryPanelProps {
  building: Building;
  canView: boolean;
  canUpdate: boolean;
  onChanged?: () => void;
  onToast?: (message: string, type?: "success" | "error") => void;
}

const DEFAULT_GENERATION = {
  start_floor: 1,
  end_floor: 5,
  units_per_floor: 4,
  prefix: "",
  property_type: "Apartment",
  listing_type: "Sale",
};

const LOCKED_LIFECYCLE_STATUSES = new Set([
  "Reserved",
  "Booked",
  "Sold",
  "Rented",
  "Leased",
]);

const LEGEND_ITEMS: Array<{ code: string; label: string; toneClass: string }> = [
  { code: "A", label: "Available", toneClass: "tone-a" },
  { code: "R", label: "Reserved", toneClass: "tone-r" },
  { code: "B", label: "Booked", toneClass: "tone-b" },
  { code: "S", label: "Sold", toneClass: "tone-s" },
  { code: "L", label: "Rented / Leased", toneClass: "tone-l" },
  { code: "I", label: "Inactive", toneClass: "tone-i" },
];

const extractApiError = (err: any, fallback: string): string =>
  err?.response?.data?.detail || err?.message || fallback;

const getStatusCode = (unit: Pick<BuildingUnitItem, "status" | "status_code">): string => {
  if (unit.status_code) return unit.status_code.toUpperCase();
  const status = unit.status;
  if (status === "Available") return "A";
  if (status === "Reserved") return "R";
  if (status === "Booked") return "B";
  if (status === "Sold") return "S";
  if (status === "Rented" || status === "Leased") return "L";
  return "I";
};

const getToneClass = (code: string): string => {
  switch (code) {
    case "A":
      return "tone-a";
    case "R":
      return "tone-r";
    case "B":
      return "tone-b";
    case "S":
      return "tone-s";
    case "L":
      return "tone-l";
    default:
      return "tone-i";
  }
};

const formatMoney = (value: string | number | null | undefined, currency = "INR"): string => {
  const num = Number(value ?? 0);
  if (!Number.isFinite(num)) return "₹0";
  try {
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: currency || "INR",
      maximumFractionDigits: 0,
    }).format(num);
  } catch {
    return `₹${Math.round(num).toLocaleString("en-IN")}`;
  }
};

const formatDateTime = (value: string | null | undefined): string => {
  if (!value) return "—";
  const dt = new Date(value);
  if (Number.isNaN(dt.getTime())) return value;
  return dt.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
};

interface UnitEditDraft {
  name: string;
  price: string;
  status: string;
  bedrooms: string;
  bathrooms: string;
  area: string;
  area_unit: string;
  property_type: string;
  listing_type: string;
  furnishing: string;
  description: string;
}

const buildUnitDraft = (unit: BuildingUnitItem): UnitEditDraft => ({
  name: unit.name || "",
  price: Number(unit.price) > 0 ? String(Number(unit.price)) : "",
  status: unit.status || "Inactive",
  bedrooms: unit.bedrooms !== null && unit.bedrooms !== undefined ? String(unit.bedrooms) : "",
  bathrooms: unit.bathrooms !== null && unit.bathrooms !== undefined ? String(unit.bathrooms) : "",
  area: unit.area !== null && unit.area !== undefined ? String(unit.area) : "",
  area_unit: unit.area_unit || "sqft",
  property_type: unit.property_type || "Apartment",
  listing_type: unit.listing_type || "Sale",
  furnishing: unit.furnishing || "Unfurnished",
  description: unit.description || "",
});

export const BuildingInventoryPanel: React.FC<BuildingInventoryPanelProps> = ({
  building,
  canView,
  canUpdate,
  onChanged,
  onToast,
}) => {
  const [summary, setSummary] = useState<BuildingSummary | null>(null);
  const [units, setUnits] = useState<BuildingUnitItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [summaryError, setSummaryError] = useState<string | null>(null);

  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [showGenerateTools, setShowGenerateTools] = useState(false);

  const [selectedUnit, setSelectedUnit] = useState<BuildingUnitItem | null>(null);
  const [unitDraft, setUnitDraft] = useState<UnitEditDraft | null>(null);
  const [savingUnit, setSavingUnit] = useState(false);
  const [unitModalError, setUnitModalError] = useState<string | null>(null);

  const [unitImages, setUnitImages] = useState<PropertyImage[]>([]);
  const [loadingImages, setLoadingImages] = useState(false);
  const [uploadingImages, setUploadingImages] = useState(false);
  const [imageCategory, setImageCategory] = useState<string>("Interior");
  const [imageError, setImageError] = useState<string | null>(null);

  const [genForm, setGenForm] = useState({
    ...DEFAULT_GENERATION,
    end_floor:
      building.total_floors && building.total_floors >= 1
        ? building.total_floors
        : DEFAULT_GENERATION.end_floor,
    prefix: building.building_code ? `${building.building_code}-` : "",
  });
  const [generating, setGenerating] = useState(false);
  const [genError, setGenError] = useState<string | null>(null);
  const [genResult, setGenResult] = useState<BuildingGenerateUnitsResult | null>(null);

  const [markCompleted, setMarkCompleted] = useState(true);
  const [releasing, setReleasing] = useState(false);
  const [releaseError, setReleaseError] = useState<string | null>(null);
  const [releaseResult, setReleaseResult] = useState<BuildingReleaseForSaleResult | null>(null);

  const loadInventory = useCallback(async () => {
    if (!canView) return;
    setLoading(true);
    setSummaryError(null);
    try {
      const data = await getBuildingUnits(building.id);
      setSummary(data.summary);
      setUnits(data.units);
      setShowGenerateTools((prev) => (data.units.length === 0 ? true : prev));
      setSelectedUnit((current) => {
        if (!current) return null;
        const refreshed = data.units.find((u) => u.id === current.id) || null;
        if (refreshed) {
          setUnitDraft(buildUnitDraft(refreshed));
        }
        return refreshed;
      });
    } catch (err: any) {
      if (err?.response?.status === 404) {
        try {
          const fallbackSummary = await getBuildingSummary(building.id);
          setSummary(fallbackSummary);
          setUnits([]);
          setShowGenerateTools(true);
          return;
        } catch (innerErr) {
          setSummaryError(extractApiError(innerErr, "Could not load building inventory."));
        }
      } else {
        setSummaryError(extractApiError(err, "Could not load building inventory."));
      }
    } finally {
      setLoading(false);
    }
  }, [building.id, canView]);

  useEffect(() => {
    setGenResult(null);
    setGenError(null);
    setReleaseResult(null);
    setReleaseError(null);
    setStatusFilter("ALL");
    setSelectedUnit(null);
    setUnitDraft(null);
    setGenForm({
      ...DEFAULT_GENERATION,
      end_floor:
        building.total_floors && building.total_floors >= 1
          ? building.total_floors
          : DEFAULT_GENERATION.end_floor,
      prefix: building.building_code ? `${building.building_code}-` : "",
    });
    loadInventory();
  }, [building.id, building.total_floors, building.building_code, loadInventory]);

  useEffect(() => {
    if (!selectedUnit) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setSelectedUnit(null);
        setUnitDraft(null);
        setUnitModalError(null);
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [selectedUnit]);

  const codeCounts = useMemo(() => {
    const counts: Record<string, number> = { A: 0, R: 0, B: 0, S: 0, L: 0, I: 0 };
    for (const unit of units) {
      const code = getStatusCode(unit);
      counts[code] = (counts[code] || 0) + 1;
    }
    return counts;
  }, [units]);

  const floorGroups = useMemo(() => {
    const filtered =
      statusFilter === "ALL"
        ? units
        : units.filter((u) => getStatusCode(u) === statusFilter);

    const map = new Map<number | "other", BuildingUnitItem[]>();
    for (const unit of filtered) {
      const key = unit.floor_number !== null && unit.floor_number !== undefined ? unit.floor_number : "other";
      const list = map.get(key) || [];
      list.push(unit);
      map.set(key, list);
    }

    const entries = Array.from(map.entries()).sort(([a], [b]) => {
      if (a === "other" && b === "other") return 0;
      if (a === "other") return 1;
      if (b === "other") return -1;
      return b - a;
    });

    return entries.map(([floor, items]) => ({
      floor,
      label: floor === "other" ? "Other Units" : floor === 0 ? "Ground Floor" : `Floor ${floor}`,
      items,
    }));
  }, [units, statusFilter]);

  const unitNamePreview = useMemo(() => {
    const start = Math.max(0, Math.floor(genForm.start_floor || 1));
    const end =
      genForm.end_floor !== null && genForm.end_floor !== undefined
        ? Math.max(start, Math.floor(genForm.end_floor))
        : start;
    const perFloor = Math.max(1, Math.min(50, Math.floor(genForm.units_per_floor || 1)));
    const prefix = genForm.prefix.trim();
    const fmt = (floor: number, idx: number) => {
      const pos = String(idx).padStart(2, "0");
      return `${prefix}${floor}${pos}`;
    };
    const total = (end - start + 1) * perFloor;
    const samples = [fmt(start, 1)];
    if (perFloor >= 2) samples.push(fmt(start, 2));
    if (total > 2) samples.push("...");
    if (total > 1) samples.push(fmt(end, perFloor));
    return { total, samples };
  }, [genForm.start_floor, genForm.end_floor, genForm.units_per_floor, genForm.prefix]);

  const loadSelectedUnitImages = useCallback(async (unitId: string) => {
    setLoadingImages(true);
    setImageError(null);
    try {
      const imgs = await getPropertyImages(unitId);
      setUnitImages(imgs);
    } catch (err: any) {
      setImageError(extractApiError(err, "Could not load flat images."));
      setUnitImages([]);
    } finally {
      setLoadingImages(false);
    }
  }, []);

  const openUnitModal = (unit: BuildingUnitItem) => {
    setSelectedUnit(unit);
    setUnitDraft(buildUnitDraft(unit));
    setUnitModalError(null);
    setImageError(null);
    setUnitImages([]);
    void loadSelectedUnitImages(unit.id);
  };

  const closeUnitModal = () => {
    setSelectedUnit(null);
    setUnitDraft(null);
    setUnitModalError(null);
    setImageError(null);
    setUnitImages([]);
  };

  const handleUploadUnitImages = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const fileList = e.target.files;
    if (!selectedUnit || !fileList || fileList.length === 0) return;
    const files = Array.from(fileList);
    e.target.value = "";

    setUploadingImages(true);
    setImageError(null);
    try {
      await uploadPropertyImages(selectedUnit.id, files, imageCategory);
      await loadSelectedUnitImages(selectedUnit.id);
      await loadInventory();
      onChanged?.();
      onToast?.(`Uploaded ${files.length} flat image(s).`, "success");
    } catch (err: any) {
      const msg = extractApiError(err, "Failed to upload flat image(s).");
      setImageError(msg);
      onToast?.(msg, "error");
    } finally {
      setUploadingImages(false);
    }
  };

  const handleSetPrimaryUnitImage = async (imageId: string) => {
    if (!selectedUnit) return;
    setImageError(null);
    try {
      await updatePropertyImage(selectedUnit.id, imageId, { is_primary: true });
      await loadSelectedUnitImages(selectedUnit.id);
      await loadInventory();
      onToast?.("Primary flat image updated.", "success");
    } catch (err: any) {
      const msg = extractApiError(err, "Could not set primary image.");
      setImageError(msg);
    }
  };

  const handleDeleteUnitImage = async (imageId: string) => {
    if (!selectedUnit) return;
    setImageError(null);
    try {
      await deletePropertyImage(selectedUnit.id, imageId);
      await loadSelectedUnitImages(selectedUnit.id);
      await loadInventory();
      onToast?.("Flat image removed.", "success");
    } catch (err: any) {
      const msg = extractApiError(err, "Could not delete image.");
      setImageError(msg);
    }
  };

  const handleSaveUnit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedUnit || !unitDraft || !canUpdate) return;

    const parsedPrice = unitDraft.price.trim() === "" ? 0 : Number(unitDraft.price);
    if (!Number.isFinite(parsedPrice) || parsedPrice < 0) {
      setUnitModalError("Enter a valid non-negative unit price.");
      return;
    }

    const isLifecycleLocked = LOCKED_LIFECYCLE_STATUSES.has(selectedUnit.status);
    if (!isLifecycleLocked && unitDraft.status === "Available" && parsedPrice <= 0) {
      setUnitModalError("Set a price greater than 0 before marking this unit Available.");
      return;
    }

    const payload: PropertyUpdate = {
      name: unitDraft.name.trim() || selectedUnit.name,
      price: parsedPrice,
      property_type: unitDraft.property_type,
      listing_type: unitDraft.listing_type,
      furnishing: unitDraft.furnishing,
      area_unit: unitDraft.area_unit,
      description: unitDraft.description.trim() || null,
      bedrooms: unitDraft.bedrooms.trim() === "" ? null : Number(unitDraft.bedrooms),
      bathrooms: unitDraft.bathrooms.trim() === "" ? null : Number(unitDraft.bathrooms),
      area: unitDraft.area.trim() === "" ? null : Number(unitDraft.area),
    };

    if (!isLifecycleLocked) {
      payload.status = unitDraft.status;
    }

    setSavingUnit(true);
    setUnitModalError(null);
    try {
      await updateProperty(selectedUnit.id, payload);
      onToast?.(
        `Updated ${selectedUnit.unit_number || selectedUnit.name}.`,
        "success"
      );
      await loadInventory();
      onChanged?.();
      closeUnitModal();
    } catch (err: any) {
      const msg = extractApiError(
        err,
        "Failed to update flat details. Check price role permissions."
      );
      setUnitModalError(msg);
      onToast?.(msg, "error");
    } finally {
      setSavingUnit(false);
    }
  };

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canUpdate) return;
    setGenerating(true);
    setGenError(null);
    setGenResult(null);
    try {
      const result = await generateBuildingUnits(building.id, {
        start_floor: genForm.start_floor,
        end_floor: genForm.end_floor || undefined,
        units_per_floor: genForm.units_per_floor,
        prefix: genForm.prefix.trim() || undefined,
        property_type: genForm.property_type,
        listing_type: genForm.listing_type,
      });
      setGenResult(result);
      onToast?.(
        `Created ${result.created_count} unit(s), skipped ${result.skipped_existing_count} existing.`,
        "success"
      );
      await loadInventory();
      onChanged?.();
    } catch (err: any) {
      const msg = extractApiError(err, "Failed to generate units.");
      setGenError(msg);
      onToast?.(msg, "error");
    } finally {
      setGenerating(false);
    }
  };

  const handleRelease = async () => {
    if (!canUpdate) return;
    setReleasing(true);
    setReleaseError(null);
    setReleaseResult(null);
    try {
      const result = await releaseBuildingForSale(building.id, {
        mark_building_completed: markCompleted,
      });
      setReleaseResult(result);
      onToast?.(
        result.released_count > 0
          ? `Released ${result.released_count} unit(s) for sale.`
          : "No priced Inactive units were ready to release.",
        result.released_count > 0 ? "success" : "error"
      );
      await loadInventory();
      onChanged?.();
    } catch (err: any) {
      const msg = extractApiError(err, "Failed to release units for sale.");
      setReleaseError(msg);
      onToast?.(msg, "error");
    } finally {
      setReleasing(false);
    }
  };

  if (!canView) {
    return (
      <div className="re-banner is-error">
        You do not have permission to view building inventory.
      </div>
    );
  }

  const hasUnits = units.length > 0;
  const hasInactiveUnits = (summary?.inactive ?? codeCounts.I ?? 0) > 0;

  return (
    <div className="re-panel">
      <div className="re-section">
        <div className="re-section-head">
          <div>
            <h4>Live inventory and verified earnings</h4>
            {summary && (
              <p className="re-note">
                Total Building Revenue Earned: <strong>{formatMoney(summary.total_earned)}</strong>
              </p>
            )}
          </div>
          <button
            type="button"
            className="re-btn is-sm"
            onClick={loadInventory}
            disabled={loading}
          >
            {loading ? "Refreshing..." : "Refresh"}
          </button>
        </div>
        {summaryError && <div className="re-banner is-error">{summaryError}</div>}
        {summary ? (
          <InventoryFigures data={summary} />
        ) : (
          !summaryError && <div className="re-banner">Loading inventory summary...</div>
        )}
      </div>

      {/* Building Floor Blocks Grid */}
      <div className="re-section">
        <div className="re-section-head">
          <div>
            <h4>Flat Inventory Grid</h4>
            <p className="re-note">
              Click any flat block to inspect buyer/sale details or edit room specs and price.
            </p>
          </div>
          {canUpdate && hasUnits && (
            <button
              type="button"
              className="re-btn is-sm"
              onClick={() => setShowGenerateTools((v) => !v)}
            >
              {showGenerateTools ? "Hide unit generator" : "+ Generate more units"}
            </button>
          )}
        </div>

        <div className="re-blocks-toolbar">
          <div className="re-blocks-legend" role="tablist" aria-label="Filter flats by status">
            <button
              type="button"
              className={`re-blocks-filter ${statusFilter === "ALL" ? "is-active" : ""}`}
              onClick={() => setStatusFilter("ALL")}
            >
              <span>All</span>
              <span>({units.length})</span>
            </button>
            {LEGEND_ITEMS.map((item) => {
              const count = codeCounts[item.code] || 0;
              return (
                <button
                  key={item.code}
                  type="button"
                  className={`re-blocks-filter ${statusFilter === item.code ? "is-active" : ""}`}
                  onClick={() =>
                    setStatusFilter((prev) => (prev === item.code ? "ALL" : item.code))
                  }
                >
                  <span className={`re-blocks-filter-badge ${item.toneClass}`}>
                    {item.code}
                  </span>
                  <span>
                    {item.label} ({count})
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        {loading && !hasUnits ? (
          <div className="re-banner">Loading building flats...</div>
        ) : !hasUnits ? (
          <div className="re-banner is-info">
            No units created in this building yet. Use the unit generator below to create flats by floor.
          </div>
        ) : floorGroups.length === 0 ? (
          <div className="re-banner">No flats match this status filter.</div>
        ) : (
          <div className="re-floor-list">
            {floorGroups.map((group) => (
              <div key={String(group.floor)} className="re-floor-row">
                <div className="re-floor-label">
                  <strong>{group.label}</strong>
                  <span>
                    {group.items.length} {group.items.length === 1 ? "flat" : "flats"}
                  </span>
                </div>
                <div className="re-unit-grid">
                  {group.items.map((unit) => {
                    const code = getStatusCode(unit);
                    const toneClass = getToneClass(code);
                    const numericPrice = Number(unit.price || 0);
                    const agreedPrice = unit.booking ? Number(unit.booking.agreed_price || 0) : 0;
                    const displayPrice =
                      agreedPrice > 0
                        ? formatMoney(agreedPrice, unit.currency)
                        : numericPrice > 0
                        ? formatMoney(numericPrice, unit.currency)
                        : "Set price";

                    const metaLine = unit.booking
                      ? `${unit.booking.buyer_name} · ${formatDateTime(unit.booking.booking_date)}`
                      : unit.rental
                      ? unit.rental.customer_name
                      : [
                          unit.bedrooms ? `${unit.bedrooms} BHK` : unit.property_type,
                          unit.area ? `${unit.area} ${unit.area_unit}` : null,
                        ]
                          .filter(Boolean)
                          .join(" · ");

                    return (
                      <button
                        key={unit.id}
                        type="button"
                        className={`re-unit-block ${toneClass}`}
                        onClick={() => openUnitModal(unit)}
                        title={`${unit.unit_number || unit.name} — ${unit.status}`}
                      >
                        <div className="re-unit-block-top">
                          <span className="re-unit-num">
                            {unit.unit_number || unit.name}
                          </span>
                          <span className="re-unit-code" aria-label={unit.status}>
                            {code}
                          </span>
                        </div>
                        {unit.primary_image_url && (
                          <div className="re-unit-thumb-wrap">
                            <img
                              src={unit.primary_image_url}
                              alt={unit.unit_number || unit.name}
                              className="re-unit-thumb"
                            />
                            {(unit.image_count ?? 0) > 1 && (
                              <span className="re-unit-photo-count">
                                {unit.image_count} photos
                              </span>
                            )}
                          </div>
                        )}
                        <div
                          className={`re-unit-block-price ${
                            numericPrice <= 0 && agreedPrice <= 0 ? "is-unpriced" : ""
                          }`}
                        >
                          {displayPrice}
                        </div>
                        <div className="re-unit-block-meta">{metaLine || unit.status}</div>
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Release for Sale (only highlighted while priced/unpriced Inactive units exist or when release result shown) */}
      {canUpdate && (hasInactiveUnits || releaseResult) && (
        <div className="re-section">
          <h4>Release for sale</h4>
          <p className="re-note">
            Marks every priced Inactive unit in this building as Available ({codeCounts.I || 0}{" "}
            Inactive right now). Units without a price stay Inactive until priced.
          </p>
          <label
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              fontSize: "var(--ui-fs-13)",
              color: "var(--ui-text-2)",
            }}
          >
            <input
              type="checkbox"
              checked={markCompleted}
              onChange={(e) => setMarkCompleted(e.target.checked)}
              disabled={releasing}
            />
            Also mark this building&apos;s construction status as Completed
          </label>
          <div className="re-actions">
            <button
              type="button"
              className="re-btn is-primary"
              onClick={handleRelease}
              disabled={releasing}
            >
              {releasing ? "Releasing..." : "Release for sale"}
            </button>
          </div>
          {releaseError && <div className="re-banner is-error">{releaseError}</div>}
          {releaseResult && (
            <div className="re-banner is-success">
              Construction status: <strong>{releaseResult.construction_status}</strong>.{" "}
              Released <strong>{releaseResult.released_count}</strong> unit(s);{" "}
              {releaseResult.skipped_unpriced_count} skipped without a price.
              {releaseResult.skipped_unpriced_units.length > 0 && (
                <div style={{ marginTop: 6 }}>
                  Needs pricing:{" "}
                  {releaseResult.skipped_unpriced_units
                    .map((u) => u.unit_number || u.name)
                    .join(", ")}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Generate Shell Units (expanded only when building has 0 units or user clicks "+ Generate more units") */}
      {canUpdate && showGenerateTools && (
        <form className="re-section" onSubmit={handleGenerate}>
          <div className="re-section-head">
            <div>
              <h4>Generate shell units</h4>
              <p className="re-note">
                Creates Inactive flats with no price. Units whose number already exists are skipped.
              </p>
            </div>
            {hasUnits && (
              <button
                type="button"
                className="re-btn is-sm"
                onClick={() => setShowGenerateTools(false)}
              >
                Close generator
              </button>
            )}
          </div>
          <div className="re-form-grid">
            <div className="re-field">
              <label htmlFor="re-gen-start">Start floor</label>
              <input
                id="re-gen-start"
                type="number"
                min={0}
                max={200}
                required
                value={genForm.start_floor}
                onChange={(e) =>
                  setGenForm((f) => ({ ...f, start_floor: Number(e.target.value) }))
                }
                disabled={generating}
              />
            </div>
            <div className="re-field">
              <label htmlFor="re-gen-end">End floor (optional)</label>
              <input
                id="re-gen-end"
                type="number"
                min={0}
                max={200}
                value={genForm.end_floor ?? ""}
                onChange={(e) =>
                  setGenForm((f) => ({
                    ...f,
                    end_floor: e.target.value === "" ? 1 : Number(e.target.value),
                  }))
                }
                disabled={generating}
              />
            </div>
            <div className="re-field">
              <label htmlFor="re-gen-per">Units per floor</label>
              <input
                id="re-gen-per"
                type="number"
                min={1}
                max={50}
                required
                value={genForm.units_per_floor}
                onChange={(e) =>
                  setGenForm((f) => ({ ...f, units_per_floor: Number(e.target.value) }))
                }
                disabled={generating}
              />
            </div>
            <div className="re-field">
              <label htmlFor="re-gen-prefix">Unit prefix (optional)</label>
              <input
                id="re-gen-prefix"
                type="text"
                maxLength={20}
                placeholder={building.building_code || "e.g. A"}
                value={genForm.prefix}
                onChange={(e) =>
                  setGenForm((f) => ({ ...f, prefix: e.target.value }))
                }
                disabled={generating}
              />
            </div>
            <div className="re-field">
              <label htmlFor="re-gen-type">Property type</label>
              <select
                id="re-gen-type"
                value={genForm.property_type}
                onChange={(e) =>
                  setGenForm((f) => ({ ...f, property_type: e.target.value }))
                }
                disabled={generating}
              >
                {PROPERTY_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
            <div className="re-field">
              <label htmlFor="re-gen-listing">Listing type</label>
              <select
                id="re-gen-listing"
                value={genForm.listing_type}
                onChange={(e) =>
                  setGenForm((f) => ({ ...f, listing_type: e.target.value }))
                }
                disabled={generating}
              >
                {LISTING_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="re-unit-preview">
            Will generate up to <strong>{unitNamePreview.total}</strong> unit(s):{" "}
            <strong>{unitNamePreview.samples.join(", ")}</strong>
          </div>

          <div className="re-actions">
            <button type="submit" className="re-btn is-primary" disabled={generating}>
              {generating ? "Generating..." : "Generate units"}
            </button>
          </div>
          {genError && <div className="re-banner is-error">{genError}</div>}
          {genResult && (
            <div className="re-banner is-success">
              Created <strong>{genResult.created_count}</strong> unit(s);{" "}
              {genResult.skipped_existing_count} already existed.
            </div>
          )}
        </form>
      )}

      {/* Unit Detail & Quick Edit Modal */}
      {selectedUnit && unitDraft && (
        <div
          className="re-unit-modal-overlay"
          onClick={closeUnitModal}
          role="dialog"
          aria-modal="true"
          aria-label={`Flat ${selectedUnit.unit_number || selectedUnit.name} details`}
        >
          <div className="re-unit-modal" onClick={(e) => e.stopPropagation()}>
            <div className="re-unit-modal-head">
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <h3>{selectedUnit.unit_number || selectedUnit.name}</h3>
                  <span
                    className={`re-blocks-filter-badge ${getToneClass(
                      getStatusCode(selectedUnit)
                    )}`}
                  >
                    {getStatusCode(selectedUnit)}
                  </span>
                  <span className="re-pill">{selectedUnit.status}</span>
                </div>
                <p className="re-note" style={{ marginTop: 4 }}>
                  {building.name}
                  {selectedUnit.floor_number !== null && selectedUnit.floor_number !== undefined
                    ? ` · ${
                        selectedUnit.floor_number === 0
                          ? "Ground Floor"
                          : `Floor ${selectedUnit.floor_number}`
                      }`
                    : ""}
                  {` · Revenue Collected: ${formatMoney(
                    selectedUnit.unit_revenue_collected,
                    selectedUnit.currency
                  )}`}
                </p>
              </div>
              <button
                type="button"
                className="re-btn is-sm"
                onClick={closeUnitModal}
              >
                Close
              </button>
            </div>

            {/* Sale / Booking Ledger when unit has a purchaser */}
            {selectedUnit.booking && (
              <div className="re-purchase-card">
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: 8,
                    flexWrap: "wrap",
                  }}
                >
                  <h4>
                    {selectedUnit.booking.status === "Sold"
                      ? "Sale Ledger (Sold)"
                      : `Booking Ledger (${selectedUnit.booking.status})`}
                  </h4>
                  <span className="re-pill is-success">
                    {selectedUnit.booking.payment_preference}
                  </span>
                </div>
                <dl className="re-kv">
                  <dt>Buyer Name</dt>
                  <dd>
                    <strong>{selectedUnit.booking.buyer_name}</strong>
                  </dd>
                  {(selectedUnit.booking.buyer_phone || selectedUnit.booking.buyer_email) && (
                    <>
                      <dt>Buyer Contact</dt>
                      <dd>
                        {[selectedUnit.booking.buyer_phone, selectedUnit.booking.buyer_email]
                          .filter(Boolean)
                          .join(" · ")}
                      </dd>
                    </>
                  )}
                  <dt>Sold / Agreed Price</dt>
                  <dd>
                    <strong>
                      {formatMoney(selectedUnit.booking.agreed_price, selectedUnit.currency)}
                    </strong>
                  </dd>
                  <dt>Booking Amount</dt>
                  <dd>
                    {formatMoney(selectedUnit.booking.booking_amount, selectedUnit.currency)}
                  </dd>
                  <dt>Verified Paid</dt>
                  <dd>
                    <strong>
                      {formatMoney(selectedUnit.booking.total_paid, selectedUnit.currency)}
                    </strong>
                  </dd>
                  <dt>Balance Due</dt>
                  <dd>
                    {formatMoney(selectedUnit.booking.balance_due, selectedUnit.currency)}
                  </dd>
                  <dt>Booked / Sold Date</dt>
                  <dd>{formatDateTime(selectedUnit.booking.booking_date)}</dd>
                  {selectedUnit.booking.last_payment_date && (
                    <>
                      <dt>Last Payment</dt>
                      <dd>
                        {formatDateTime(selectedUnit.booking.last_payment_date)}
                        {selectedUnit.booking.last_payment_method
                          ? ` via ${selectedUnit.booking.last_payment_method}`
                          : ""}
                        {selectedUnit.booking.last_payment_reference
                          ? ` (${selectedUnit.booking.last_payment_reference})`
                          : ""}
                      </dd>
                    </>
                  )}
                </dl>
              </div>
            )}

            {/* Rental / Lease Ledger when unit is leased/rented */}
            {selectedUnit.rental && (
              <div className="re-purchase-card">
                <h4>
                  Rental Ledger ({selectedUnit.rental.agreement_type} · {selectedUnit.rental.status})
                </h4>
                <dl className="re-kv">
                  <dt>Tenant Name</dt>
                  <dd>
                    <strong>{selectedUnit.rental.customer_name}</strong>
                  </dd>
                  {(selectedUnit.rental.customer_phone || selectedUnit.rental.customer_email) && (
                    <>
                      <dt>Tenant Contact</dt>
                      <dd>
                        {[selectedUnit.rental.customer_phone, selectedUnit.rental.customer_email]
                          .filter(Boolean)
                          .join(" · ")}
                      </dd>
                    </>
                  )}
                  <dt>Rent Amount</dt>
                  <dd>
                    <strong>
                      {formatMoney(selectedUnit.rental.rent_amount, selectedUnit.currency)}
                    </strong>
                  </dd>
                  <dt>Deposit</dt>
                  <dd>
                    {formatMoney(selectedUnit.rental.deposit_amount, selectedUnit.currency)}
                  </dd>
                  <dt>Term</dt>
                  <dd>
                    {formatDateTime(selectedUnit.rental.agreement_start)} to{" "}
                    {formatDateTime(selectedUnit.rental.agreement_end)}
                  </dd>
                  <dt>Total Rent Collected</dt>
                  <dd>
                    <strong>
                      {formatMoney(selectedUnit.rental.total_rent_collected, selectedUnit.currency)}
                    </strong>
                  </dd>
                </dl>
              </div>
            )}

            {/* Flat / Unit Photos */}
            <div className="re-unit-photos-section">
              <div className="re-unit-photos-head">
                <h4>Flat Photos ({unitImages.length})</h4>
                {canUpdate && (
                  <div className="re-unit-upload-bar">
                    <select
                      aria-label="Photo category"
                      value={imageCategory}
                      onChange={(e) => setImageCategory(e.target.value)}
                      disabled={uploadingImages}
                    >
                      {PROPERTY_IMAGE_CATEGORIES.map((cat) => (
                        <option key={cat} value={cat}>
                          {cat}
                        </option>
                      ))}
                    </select>
                    <label
                      className="re-btn is-sm is-primary"
                      style={{ cursor: uploadingImages ? "not-allowed" : "pointer" }}
                    >
                      {uploadingImages ? "Uploading..." : "+ Add Photos"}
                      <input
                        type="file"
                        accept="image/jpeg,image/png,image/webp"
                        multiple
                        style={{ display: "none" }}
                        disabled={uploadingImages}
                        onChange={handleUploadUnitImages}
                      />
                    </label>
                  </div>
                )}
              </div>

              {imageError && <div className="re-banner is-error">{imageError}</div>}

              {loadingImages ? (
                <div className="re-note">Loading flat photos...</div>
              ) : unitImages.length === 0 ? (
                <div className="re-note">
                  No photos uploaded for this flat yet.
                  {canUpdate ? " Click + Add Photos to upload interior, exterior, or floor plan images." : ""}
                </div>
              ) : (
                <div className="re-unit-gallery">
                  {unitImages.map((img) => (
                    <div key={img.id} className="re-unit-photo-card">
                      <a href={img.image_url} target="_blank" rel="noreferrer">
                        <img
                          src={img.image_url}
                          alt={`${selectedUnit.unit_number || selectedUnit.name} ${img.image_type}`}
                          className="re-unit-photo-img"
                        />
                      </a>
                      <div className="re-unit-photo-meta">
                        <span>{img.image_type}</span>
                        {img.is_primary && <span className="re-pill is-success">Primary</span>}
                      </div>
                      {canUpdate && (
                        <div className="re-unit-photo-actions">
                          {!img.is_primary && (
                            <button
                              type="button"
                              className="re-unit-photo-btn"
                              onClick={() => void handleSetPrimaryUnitImage(img.id)}
                            >
                              Set Primary
                            </button>
                          )}
                          <button
                            type="button"
                            className="re-unit-photo-btn is-danger"
                            onClick={() => void handleDeleteUnitImage(img.id)}
                          >
                            Remove
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Inline Edit Unit Form */}
            <form onSubmit={handleSaveUnit} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div className="re-form-grid">
                <div className="re-field">
                  <label htmlFor="unit-edit-name">Flat Title</label>
                  <input
                    id="unit-edit-name"
                    type="text"
                    required
                    value={unitDraft.name}
                    onChange={(e) => setUnitDraft((d) => (d ? { ...d, name: e.target.value } : d))}
                    disabled={!canUpdate || savingUnit}
                  />
                </div>
                <div className="re-field">
                  <label htmlFor="unit-edit-price">Price ({selectedUnit.currency || "INR"})</label>
                  <input
                    id="unit-edit-price"
                    type="number"
                    min={0}
                    step="1"
                    placeholder="Enter price"
                    value={unitDraft.price}
                    onChange={(e) => setUnitDraft((d) => (d ? { ...d, price: e.target.value } : d))}
                    disabled={!canUpdate || savingUnit}
                  />
                </div>
                <div className="re-field">
                  <label htmlFor="unit-edit-status">Status</label>
                  {LOCKED_LIFECYCLE_STATUSES.has(selectedUnit.status) ? (
                    <input
                      id="unit-edit-status"
                      type="text"
                      value={`${selectedUnit.status} (Managed by Booking/Rental)`}
                      disabled
                    />
                  ) : (
                    <select
                      id="unit-edit-status"
                      value={unitDraft.status}
                      onChange={(e) =>
                        setUnitDraft((d) => (d ? { ...d, status: e.target.value } : d))
                      }
                      disabled={!canUpdate || savingUnit}
                    >
                      <option value="Inactive">Inactive (I)</option>
                      <option value="Available">Available (A)</option>
                    </select>
                  )}
                </div>
                <div className="re-field">
                  <label htmlFor="unit-edit-bedrooms">Bedrooms (BHK)</label>
                  <input
                    id="unit-edit-bedrooms"
                    type="number"
                    min={0}
                    max={50}
                    value={unitDraft.bedrooms}
                    onChange={(e) =>
                      setUnitDraft((d) => (d ? { ...d, bedrooms: e.target.value } : d))
                    }
                    disabled={!canUpdate || savingUnit}
                  />
                </div>
                <div className="re-field">
                  <label htmlFor="unit-edit-bathrooms">Bathrooms</label>
                  <input
                    id="unit-edit-bathrooms"
                    type="number"
                    min={0}
                    max={50}
                    value={unitDraft.bathrooms}
                    onChange={(e) =>
                      setUnitDraft((d) => (d ? { ...d, bathrooms: e.target.value } : d))
                    }
                    disabled={!canUpdate || savingUnit}
                  />
                </div>
                <div className="re-field">
                  <label htmlFor="unit-edit-area">Area</label>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 90px", gap: 6 }}>
                    <input
                      id="unit-edit-area"
                      type="number"
                      min={0}
                      step="any"
                      value={unitDraft.area}
                      onChange={(e) =>
                        setUnitDraft((d) => (d ? { ...d, area: e.target.value } : d))
                      }
                      disabled={!canUpdate || savingUnit}
                    />
                    <select
                      aria-label="Area unit"
                      value={unitDraft.area_unit}
                      onChange={(e) =>
                        setUnitDraft((d) => (d ? { ...d, area_unit: e.target.value } : d))
                      }
                      disabled={!canUpdate || savingUnit}
                    >
                      {AREA_UNITS.map((u) => (
                        <option key={u} value={u}>
                          {u}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
                <div className="re-field">
                  <label htmlFor="unit-edit-type">Property Type</label>
                  <select
                    id="unit-edit-type"
                    value={unitDraft.property_type}
                    onChange={(e) =>
                      setUnitDraft((d) => (d ? { ...d, property_type: e.target.value } : d))
                    }
                    disabled={!canUpdate || savingUnit}
                  >
                    {PROPERTY_TYPES.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="re-field">
                  <label htmlFor="unit-edit-listing">Listing Type</label>
                  <select
                    id="unit-edit-listing"
                    value={unitDraft.listing_type}
                    onChange={(e) =>
                      setUnitDraft((d) => (d ? { ...d, listing_type: e.target.value } : d))
                    }
                    disabled={!canUpdate || savingUnit}
                  >
                    {LISTING_TYPES.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="re-field">
                  <label htmlFor="unit-edit-furnishing">Furnishing</label>
                  <select
                    id="unit-edit-furnishing"
                    value={unitDraft.furnishing}
                    onChange={(e) =>
                      setUnitDraft((d) => (d ? { ...d, furnishing: e.target.value } : d))
                    }
                    disabled={!canUpdate || savingUnit}
                  >
                    {FURNISHING_TYPES.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="re-field">
                <label htmlFor="unit-edit-desc">Description</label>
                <textarea
                  id="unit-edit-desc"
                  rows={2}
                  value={unitDraft.description}
                  onChange={(e) =>
                    setUnitDraft((d) => (d ? { ...d, description: e.target.value } : d))
                  }
                  disabled={!canUpdate || savingUnit}
                />
              </div>

              {unitModalError && <div className="re-banner is-error">{unitModalError}</div>}

              <div className="re-actions" style={{ justifyContent: "flex-end" }}>
                <button
                  type="button"
                  className="re-btn"
                  onClick={closeUnitModal}
                  disabled={savingUnit}
                >
                  Cancel
                </button>
                {canUpdate && (
                  <button type="submit" className="re-btn is-primary" disabled={savingUnit}>
                    {savingUnit ? "Saving..." : "Save Flat Changes"}
                  </button>
                )}
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
