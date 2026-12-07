import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  createProperty,
  deleteProperty,
  getProperties,
  updateProperty,
} from "../../services/propertyService";
import {
  AREA_UNITS,
  FURNISHING_TYPES,
  LISTING_TYPES,
  PRICE_FREQUENCIES,
  PROPERTY_TYPES,
} from "../../types/property";
import type { Property, PropertyCreate, PropertyUpdate } from "../../types/property";
import type { ModulePermissions } from "../../utils/modulePermissions";
import {
  BOOKING_MANAGED_PROPERTY_STATUSES,
  MANUAL_EDITABLE_PROPERTY_STATUSES,
  OWN_PROPERTY_CURRENCIES,
  OWN_PROPERTY_FILTER_STATUSES,
  createInitialOwnPropertyForm,
  filterAgencyOwnedProperties,
  formatGroupedPriceDisplay,
  getCurrencySymbol,
  sanitizePriceInput,
  validateAndBuildOwnPropertyPayload,
  type OwnPropertyFormValues,
} from "../../utils/agencyOwnPropertiesAccess";
import { formatWorkflowApiError } from "../../utils/agencyCollaborationView";
import {
  AlertCircleIcon,
  CheckIcon,
  EditIcon,
  HomeIcon,
  PlusIcon,
  RefreshIcon,
  SearchIcon,
  TrashIcon,
  XIcon,
} from "../common/SupportPortalIcons";

const PROPERTY_MODAL_STEPS = [
  { id: 0, label: "Basics" },
  { id: 1, label: "Pricing" },
  { id: 2, label: "Location" },
  { id: 3, label: "Extras" },
] as const;

interface AgencyOwnPropertiesTabProps {
  verifiedTenantId: string;
  permissions: ModulePermissions;
  onNotice: (message: string) => void;
  onAccessDenied?: (reason: string) => void;
}

function formatPropertyAmount(val: number | string, curr: string = "INR"): string {
  const num = Number(val);
  if (!Number.isFinite(num)) return `${curr} 0`;
  if (curr === "INR") {
    return `₹${num.toLocaleString("en-IN")}`;
  }
  return `${curr} ${num.toLocaleString()}`;
}

function formatPropertyStatusBadgeClass(status: string): string {
  const key = status.toLowerCase();
  if (key === "available") return "agency-badge active";
  if (key === "reserved") return "agency-badge pending";
  if (key === "sold" || key === "rented" || key === "leased") return "agency-badge info";
  return "agency-badge terminated";
}

function extractPropertyError(err: unknown, fallback: string): string {
  const errObj = err as { response?: { status?: number; data?: { detail?: unknown } }; message?: string };
  const detail = errObj?.response?.data?.detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string; loc?: unknown[] } | string;
    if (typeof first === "string") return first;
    if (first && typeof first.msg === "string") {
      const loc = Array.isArray(first.loc) ? first.loc[first.loc.length - 1] : "";
      return loc && loc !== "body" && loc !== "query" ? `${String(loc)}: ${first.msg}` : first.msg;
    }
  }
  return formatWorkflowApiError(err, fallback);
}

export default function AgencyOwnPropertiesTab({
  verifiedTenantId,
  permissions,
  onNotice,
  onAccessDenied,
}: AgencyOwnPropertiesTabProps) {
  const [properties, setProperties] = useState<Property[]>([]);
  const [baselineProperties, setBaselineProperties] = useState<Property[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [searchTerm, setSearchTerm] = useState("");
  const [cityFilter, setCityFilter] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [debouncedCity, setDebouncedCity] = useState("");
  const [propertyTypeFilter, setPropertyTypeFilter] = useState("");
  const [listingTypeFilter, setListingTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  // Add / Edit modal
  const [formModalOpen, setFormModalOpen] = useState(false);
  const [editingProperty, setEditingProperty] = useState<Property | null>(null);
  const [formValues, setFormValues] = useState<OwnPropertyFormValues>(() =>
    createInitialOwnPropertyForm(null)
  );
  const [formStep, setFormStep] = useState<number>(0);
  const [touchedFields, setTouchedFields] = useState<Record<string, boolean>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  // Delete modal
  const [deletingProperty, setDeletingProperty] = useState<Property | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  const requestSeqRef = useRef(0);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(searchTerm.trim());
      setDebouncedCity(cityFilter.trim());
    }, 250);
    return () => window.clearTimeout(timer);
  }, [searchTerm, cityFilter]);

  const hasActiveFilters = Boolean(
    debouncedSearch || debouncedCity || propertyTypeFilter || listingTypeFilter || statusFilter
  );

  const loadProperties = useCallback(async () => {
    if (!verifiedTenantId || !permissions.view) {
      setProperties([]);
      setBaselineProperties([]);
      setLoading(false);
      return;
    }

    const seq = ++requestSeqRef.current;
    setLoading(true);
    setError(null);

    try {
      const filteredPromise = getProperties({
        search: debouncedSearch || undefined,
        city: debouncedCity || undefined,
        property_type: propertyTypeFilter || undefined,
        listing_type: listingTypeFilter || undefined,
        status: statusFilter || undefined,
        limit: 100,
      });

      const baselinePromise = hasActiveFilters
        ? getProperties({ limit: 100 })
        : filteredPromise;

      const [filteredRaw, baselineRaw] = await Promise.all([filteredPromise, baselinePromise]);
      if (seq !== requestSeqRef.current) return;

      const scopedFiltered = filterAgencyOwnedProperties(filteredRaw, verifiedTenantId);
      const scopedBaseline = filterAgencyOwnedProperties(baselineRaw, verifiedTenantId);

      setProperties(scopedFiltered);
      setBaselineProperties(scopedBaseline);
    } catch (err: unknown) {
      if (seq !== requestSeqRef.current) return;
      const errStatus = (err as { response?: { status?: number } })?.response?.status;
      const msg = extractPropertyError(err, "Failed to load your agency's properties.");
      setError(msg);
      if (errStatus === 403 && onAccessDenied) {
        onAccessDenied(msg);
      }
    } finally {
      if (seq === requestSeqRef.current) {
        setLoading(false);
      }
    }
  }, [
    verifiedTenantId,
    permissions.view,
    debouncedSearch,
    debouncedCity,
    propertyTypeFilter,
    listingTypeFilter,
    statusFilter,
    hasActiveFilters,
    onAccessDenied,
  ]);

  useEffect(() => {
    void loadProperties();
  }, [loadProperties]);

  const summary = useMemo(() => {
    const list = baselineProperties.length > 0 || !hasActiveFilters ? baselineProperties : properties;
    const total = list.length;
    const available = list.filter((p) => p.status === "Available").length;
    const reserved = list.filter((p) => p.status === "Reserved").length;
    const closed = list.filter((p) =>
      p.status === "Sold" || p.status === "Rented" || p.status === "Leased"
    ).length;
    return { total, available, reserved, closed };
  }, [baselineProperties, properties, hasActiveFilters]);

  const handleOpenCreate = () => {
    if (!permissions.create) return;
    setEditingProperty(null);
    setFormValues(createInitialOwnPropertyForm(null));
    setFormStep(0);
    setTouchedFields({});
    setFormError(null);
    setFormModalOpen(true);
  };

  const handleOpenEdit = (prop: Property) => {
    if (!permissions.update || prop.tenant_id !== verifiedTenantId) return;
    setEditingProperty(prop);
    setFormValues(createInitialOwnPropertyForm(prop));
    setFormStep(0);
    setTouchedFields({});
    setFormError(null);
    setFormModalOpen(true);
  };

  const markFieldTouched = (field: string) => {
    setTouchedFields((prev) => (prev[field] ? prev : { ...prev, [field]: true }));
  };

  const stepValidation = useMemo(() => {
    const errors: Record<string, string> = {};
    const trimmedName = formValues.name.trim();
    if (!trimmedName) errors.name = "Property Name is required.";
    else if (trimmedName.length > 200) errors.name = "Max 200 characters allowed.";

    if (formValues.area.trim()) {
      const a = Number(formValues.area);
      if (!Number.isFinite(a) || a <= 0) errors.area = "Area must be greater than 0.";
    }
    if (formValues.bedrooms.trim()) {
      const b = Number(formValues.bedrooms);
      if (!Number.isInteger(b) || b < 0 || b > 100) errors.bedrooms = "Whole number (0–100).";
    }
    if (formValues.bathrooms.trim()) {
      const ba = Number(formValues.bathrooms);
      if (!Number.isInteger(ba) || ba < 0 || ba > 100) errors.bathrooms = "Whole number (0–100).";
    }

    const priceNum = Number(formValues.price);
    if (!formValues.price.trim()) {
      errors.price = formValues.listing_type === "Sale" ? "Sale Price is required." : "Rent / Lease Amount is required.";
    } else if (!Number.isFinite(priceNum) || priceNum <= 0) {
      errors.price = "Price must be greater than 0.";
    }

    const isRental = formValues.listing_type === "Rent" || formValues.listing_type === "Lease";
    if (isRental && formValues.security_deposit.trim()) {
      const dep = Number(formValues.security_deposit);
      if (!Number.isFinite(dep) || dep < 0) errors.security_deposit = "Deposit cannot be negative.";
    }
    if (isRental && formValues.minimum_term_months.trim() && formValues.maximum_term_months.trim()) {
      if (Number(formValues.minimum_term_months) > Number(formValues.maximum_term_months)) {
        errors.maximum_term_months = "Max term must be >= Min term.";
      }
    }

    if (!formValues.address.trim()) errors.address = "Street Address is required.";
    if (!formValues.city.trim()) errors.city = "City is required.";
    if (!formValues.state.trim()) errors.state = "State is required.";

    if (formValues.minimum_acceptable_price.trim()) {
      const minP = Number(formValues.minimum_acceptable_price);
      if (!Number.isFinite(minP) || minP <= 0) {
        errors.minimum_acceptable_price = "Floor price must be greater than 0.";
      } else if (Number.isFinite(priceNum) && priceNum > 0 && minP > priceNum) {
        errors.minimum_acceptable_price = "Floor price cannot exceed listing price.";
      }
    }

    const stepHasError = [
      Boolean(errors.name || errors.area || errors.bedrooms || errors.bathrooms),
      Boolean(errors.price || errors.security_deposit || errors.maximum_term_months),
      Boolean(errors.address || errors.city || errors.state),
      Boolean(errors.minimum_acceptable_price),
    ];

    return { errors, stepHasError };
  }, [formValues]);

  const overallPropertyValidation = useMemo(
    () => validateAndBuildOwnPropertyPayload(formValues, editingProperty),
    [formValues, editingProperty]
  );

  const handleNextStep = () => {
    const stepFields: string[][] = [
      ["name", "area", "bedrooms", "bathrooms"],
      ["price", "security_deposit", "maximum_term_months"],
      ["address", "city", "state"],
      ["minimum_acceptable_price"],
    ];
    const currentFields = stepFields[formStep] || [];
    const nextTouched = { ...touchedFields };
    for (const f of currentFields) nextTouched[f] = true;
    setTouchedFields(nextTouched);
    if (stepValidation.stepHasError[formStep]) return;
    setFormError(null);
    setFormStep((prev) => Math.min(3, prev + 1));
  };

  const handleListingTypeChange = (nextListingType: string) => {
    const isRental = nextListingType === "Rent" || nextListingType === "Lease";
    setFormValues((prev) => ({
      ...prev,
      listing_type: nextListingType,
      price_frequency: isRental
        ? prev.price_frequency === "One-time"
          ? "Monthly"
          : prev.price_frequency
        : "One-time",
      security_deposit: isRental ? prev.security_deposit : "",
      minimum_term_months: isRental ? prev.minimum_term_months : "",
      maximum_term_months: isRental ? prev.maximum_term_months : "",
    }));
  };

  const handleFormSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (editingProperty && !permissions.update) return;
    if (!editingProperty && !permissions.create) return;

    const validation = validateAndBuildOwnPropertyPayload(formValues, editingProperty);
    if (!validation.ok) {
      setFormError(validation.error);
      return;
    }

    setSaving(true);
    setFormError(null);

    try {
      if (editingProperty) {
        if (editingProperty.tenant_id !== verifiedTenantId) {
          setFormError("Cannot modify a property outside your agency workspace.");
          return;
        }
        const updated = await updateProperty(
          editingProperty.id,
          validation.payload as PropertyUpdate
        );
        if (updated.tenant_id !== verifiedTenantId || String(updated.id).startsWith("prop-")) {
          setFormError("Server verification mismatch while updating property.");
          return;
        }
        setFormModalOpen(false);
        setEditingProperty(null);
        onNotice(`Property "${updated.name}" updated.`);
      } else {
        const created = await createProperty(validation.payload as PropertyCreate);
        if (created.tenant_id !== verifiedTenantId || String(created.id).startsWith("prop-")) {
          setFormError("Property service did not confirm creation for your agency workspace.");
          return;
        }
        setFormModalOpen(false);
        onNotice(`Property "${created.name}" added to your agency inventory.`);
      }

      await loadProperties();
    } catch (err: unknown) {
      setFormError(
        extractPropertyError(
          err,
          editingProperty ? "Failed to update property." : "Failed to create property."
        )
      );
    } finally {
      setSaving(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deletingProperty || !permissions.delete) return;
    if (deletingProperty.tenant_id !== verifiedTenantId) {
      setDeleteError("Cannot delete a property outside your agency workspace.");
      return;
    }

    setDeleting(true);
    setDeleteError(null);
    try {
      const targetName = deletingProperty.name;
      await deleteProperty(deletingProperty.id);
      setDeletingProperty(null);
      onNotice(`Property "${targetName}" deleted.`);
      await loadProperties();
    } catch (err: unknown) {
      setDeleteError(extractPropertyError(err, "Failed to delete property."));
    } finally {
      setDeleting(false);
    }
  };

  const clearFilters = () => {
    setSearchTerm("");
    setCityFilter("");
    setDebouncedSearch("");
    setDebouncedCity("");
    setPropertyTypeFilter("");
    setListingTypeFilter("");
    setStatusFilter("");
  };

  const isEditingLockedTransaction =
    Boolean(editingProperty) &&
    BOOKING_MANAGED_PROPERTY_STATUSES.has(String(editingProperty?.status || ""));

  return (
    <div className="ag-page">
      {/* Summary KPI Row */}
      <div className="agency-stat-grid" style={{ marginBottom: 0 }}>
        <div className="agency-stat-card">
          <span className="agency-stat-label">Total Own Properties</span>
          <span className="agency-stat-value ag-tone-accent">
            {loading && baselineProperties.length === 0 ? "..." : summary.total}
          </span>
          <span className="agency-stat-sub">Direct listings in your paid agency</span>
        </div>
        <div className="agency-stat-card">
          <span className="agency-stat-label">Available</span>
          <span className="agency-stat-value ag-tone-success">
            {loading && baselineProperties.length === 0 ? "..." : summary.available}
          </span>
          <span className="agency-stat-sub">Ready for client matching &amp; mandates</span>
        </div>
        <div className="agency-stat-card">
          <span className="agency-stat-label">Reserved</span>
          <span className="agency-stat-value ag-tone-warning">
            {loading && baselineProperties.length === 0 ? "..." : summary.reserved}
          </span>
          <span className="agency-stat-sub">Held under active offers or bookings</span>
        </div>
        <div className="agency-stat-card">
          <span className="agency-stat-label">Closed (Sold / Rented)</span>
          <span className="agency-stat-value" style={{ color: "var(--ag-teal-text)" }}>
            {loading && baselineProperties.length === 0 ? "..." : summary.closed}
          </span>
          <span className="agency-stat-sub">Completed sales and active leases</span>
        </div>
      </div>

      {/* Filters & Action Bar */}
      <div className="agency-card" style={{ padding: "16px 18px" }}>
        <div style={{ display: "flex", gap: "12px", flexWrap: "wrap", alignItems: "center" }}>
          <div style={{ flex: "1 1 210px" }} className="agency-input-wrap">
            <SearchIcon size={16} className="agency-input-icon" />
            <input
              type="text"
              placeholder="Search by name, unit, address, city..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              aria-label="Search own properties"
            />
          </div>

          <div style={{ flex: "0 1 150px" }} className="agency-input-wrap agency-input-wrap--plain">
            <input
              type="text"
              placeholder="Filter by city..."
              value={cityFilter}
              onChange={(e) => setCityFilter(e.target.value)}
              aria-label="Filter own properties by city"
            />
          </div>

          <div style={{ minWidth: 150 }} className="agency-input-wrap agency-input-wrap--plain">
            <select
              value={propertyTypeFilter}
              onChange={(e) => setPropertyTypeFilter(e.target.value)}
              aria-label="Filter by property type"
            >
              <option value="">All Property Types</option>
              {PROPERTY_TYPES.map((pt) => (
                <option key={pt} value={pt}>
                  {pt}
                </option>
              ))}
            </select>
          </div>

          <div style={{ minWidth: 150 }} className="agency-input-wrap agency-input-wrap--plain">
            <select
              value={listingTypeFilter}
              onChange={(e) => setListingTypeFilter(e.target.value)}
              aria-label="Filter by listing type"
            >
              <option value="">All Listing Types</option>
              {LISTING_TYPES.map((lt) => (
                <option key={lt} value={lt}>
                  For {lt}
                </option>
              ))}
            </select>
          </div>

          <div style={{ minWidth: 140 }} className="agency-input-wrap agency-input-wrap--plain">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              aria-label="Filter by status"
            >
              <option value="">All Statuses</option>
              {OWN_PROPERTY_FILTER_STATUSES.map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>
          </div>

          {(searchTerm || cityFilter || propertyTypeFilter || listingTypeFilter || statusFilter) && (
            <button type="button" className="agency-btn-secondary" onClick={clearFilters}>
              Clear
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="agency-login-alert" role="alert" style={{ justifyContent: "space-between" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <AlertCircleIcon size={18} />
            <span>{error}</span>
          </div>
          <button type="button" className="agency-btn-secondary" onClick={() => void loadProperties()}>
            Retry
          </button>
        </div>
      )}

      {/* Own Properties Inventory Table */}
      <div className="agency-card">
        <div className="agency-card-head">
          <div>
            <h2 className="agency-card-title">Own Properties ({properties.length})</h2>
            <p className="agency-card-desc">
              Properties created and managed directly inside your Paid Agency workspace.
            </p>
          </div>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <button
              type="button"
              className="agency-btn-secondary"
              onClick={() => void loadProperties()}
              disabled={loading}
            >
              <RefreshIcon size={14} />
              <span>Refresh</span>
            </button>
            {permissions.create && (
              <button type="button" className="agency-btn-action" onClick={handleOpenCreate}>
                <PlusIcon size={15} />
                <span>Add Property</span>
              </button>
            )}
          </div>
        </div>

        {loading ? (
          <p style={{ color: "var(--ag-text-muted)", textAlign: "center", padding: "36px 0" }}>
            Loading your agency properties...
          </p>
        ) : properties.length === 0 ? (
          <div className="agency-empty-state">
            <div className="agency-empty-icon">
              <HomeIcon size={28} />
            </div>
            <h3>
              {hasActiveFilters ? "No matching properties found" : "No own properties added yet"}
            </h3>
            <p>
              {hasActiveFilters
                ? "Try clearing or adjusting your search and filters."
                : "Add your agency's direct listings or owner-mandated properties here."}
            </p>
            {hasActiveFilters ? (
              <button type="button" className="agency-btn-secondary" onClick={clearFilters}>
                Clear Filters
              </button>
            ) : (
              permissions.create && (
                <button type="button" className="agency-btn-action" onClick={handleOpenCreate}>
                  <PlusIcon size={15} />
                  <span>Add Your First Property</span>
                </button>
              )
            )}
          </div>
        ) : (
          <div className="agency-table-wrap">
            <table className="agency-table">
              <thead>
                <tr>
                  <th>Property &amp; Unit</th>
                  <th>Type</th>
                  <th>Listing</th>
                  <th>Price</th>
                  <th>Location</th>
                  <th>Specs</th>
                  <th>Status</th>
                  {(permissions.update || permissions.delete) && (
                    <th className="agency-col-actions">Actions</th>
                  )}
                </tr>
              </thead>
              <tbody>
                {properties.map((p) => {
                  const isBookingManaged = BOOKING_MANAGED_PROPERTY_STATUSES.has(p.status);
                  const specParts = [
                    p.area ? `${p.area} ${p.area_unit}` : null,
                    p.bedrooms !== null && p.bedrooms !== undefined ? `${p.bedrooms} BHK` : null,
                    p.bathrooms !== null && p.bathrooms !== undefined ? `${p.bathrooms} Bath` : null,
                  ].filter(Boolean);

                  return (
                    <tr key={p.id}>
                      <td>
                        <div className="ag-stack-tight">
                          <strong className="ag-tone-strong">{p.name}</strong>
                          <span className="ag-meta">
                            {p.unit_number ? `Unit ${p.unit_number} · ` : ""}
                            {p.owner_name ? `Owner: ${p.owner_name}` : p.furnishing}
                          </span>
                        </div>
                      </td>
                      <td>{p.property_type}</td>
                      <td>
                        <span className="agency-badge info">{p.listing_type}</span>
                      </td>
                      <td>
                        <div className="ag-stack-tight">
                          <strong className="ag-tone-strong">
                            {formatPropertyAmount(p.price, p.currency)}
                          </strong>
                          {p.price_frequency && p.listing_type !== "Sale" && (
                            <span className="ag-meta">
                              / {p.price_frequency.toLowerCase()}
                            </span>
                          )}
                        </div>
                      </td>
                      <td>
                        <div className="ag-stack-tight">
                          <span>
                            {p.city}, {p.state}
                          </span>
                          <span className="ag-meta">
                            {p.address}
                          </span>
                        </div>
                      </td>
                      <td style={{ fontSize: "0.8125rem", color: "var(--ag-text-soft)" }}>
                        {specParts.length > 0 ? specParts.join(" · ") : "—"}
                      </td>
                      <td>
                        <span className={formatPropertyStatusBadgeClass(p.status)}>{p.status}</span>
                      </td>
                      {(permissions.update || permissions.delete) && (
                        <td className="ag-text-right">
                          <div style={{ display: "inline-flex", gap: 6 }}>
                            {permissions.update && (
                              <button
                                type="button"
                                className="agency-btn-secondary"
                                style={{ padding: "5px 10px", fontSize: "0.75rem", minHeight: 32 }}
                                onClick={() => handleOpenEdit(p)}
                                title="Edit Property"
                              >
                                <EditIcon size={13} />
                                <span>Edit</span>
                              </button>
                            )}
                            {permissions.delete && (
                              <button
                                type="button"
                                className="agency-btn-secondary"
                                style={{
                                  padding: "5px 10px",
                                  fontSize: "0.75rem",
                                  minHeight: 32,
                                  color: "var(--ag-danger)",
                                  borderColor: "color-mix(in srgb, var(--ag-danger-solid) 30%, transparent)",
                                  opacity: isBookingManaged ? 0.45 : 1,
                                  cursor: isBookingManaged ? "not-allowed" : "pointer",
                                }}
                                disabled={isBookingManaged}
                                onClick={() => {
                                  setDeleteError(null);
                                  setDeletingProperty(p);
                                }}
                                title={
                                  isBookingManaged
                                    ? `Cannot delete property with status ${p.status}; set status to Inactive or complete transaction lifecycle.`
                                    : "Delete Property"
                                }
                              >
                                <TrashIcon size={13} />
                                <span>Delete</span>
                              </button>
                            )}
                          </div>
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add / Edit Property Stepper Modal */}
      {formModalOpen && (
        <div
          className="agency-modal-backdrop"
          role="presentation"
          onClick={() => !saving && setFormModalOpen(false)}
        >
          <div
            className="agency-modal"
            role="dialog"
            aria-modal="true"
            style={{ maxWidth: 680 }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="agency-modal-head">
              <h3>{editingProperty ? `Edit Property: ${editingProperty.name}` : "Add Own Property"}</h3>
              <button
                type="button"
                className="agency-toggle-btn"
                onClick={() => !saving && setFormModalOpen(false)}
                aria-label="Close property modal"
              >
                <XIcon size={18} />
              </button>
            </div>

            <div className="agency-stepper" role="tablist" aria-label="Property creation steps">
              {PROPERTY_MODAL_STEPS.map((step, idx) => {
                const isActive = formStep === step.id;
                const hasErr = stepValidation.stepHasError[step.id];
                const isDone = !hasErr && formStep > step.id;
                return (
                  <button
                    key={step.id}
                    type="button"
                    role="tab"
                    aria-selected={isActive}
                    className={`agency-step-btn ${isActive ? "active" : ""} ${isDone ? "completed" : ""} ${hasErr && idx <= formStep ? "has-error" : ""}`.trim()}
                    onClick={() => setFormStep(step.id)}
                  >
                    <span className="agency-step-num">
                      {isDone ? <CheckIcon size={12} /> : idx + 1}
                    </span>
                    <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {step.label}
                    </span>
                  </button>
                );
              })}
            </div>

            <form
              onSubmit={handleFormSubmit}
              noValidate
              style={{ display: "flex", flexDirection: "column", overflow: "hidden", flex: 1, minHeight: 0 }}
            >
              <div className="agency-modal-body">
                {formError && (
                  <div className="agency-login-alert" role="alert" style={{ marginBottom: 0 }}>
                    <AlertCircleIcon size={16} />
                    <span>{formError}</span>
                  </div>
                )}

                {isEditingLockedTransaction && (
                  <div
                    style={{
                      padding: "10px 12px",
                      borderRadius: 8,
                      background: "color-mix(in srgb, var(--ag-warning-solid) 12%, transparent)",
                      border: "1px solid color-mix(in srgb, var(--ag-warning-solid) 30%, transparent)",
                      fontSize: "0.8125rem",
                      color: "var(--ag-warning)",
                    }}
                  >
                    This property is currently <strong>{editingProperty?.status}</strong> under an active transaction. Listing type and status cannot be modified manually.
                  </div>
                )}

                {formStep === 0 && (
                  <>
                    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 12 }}>
                      <div className="agency-form-group">
                        <label>Property Name *</label>
                        <div className="agency-input-wrap agency-input-wrap--plain">
                          <input
                            type="text"
                            maxLength={200}
                            placeholder="e.g. Skyline Heights Villa 12"
                            value={formValues.name}
                            onBlur={() => markFieldTouched("name")}
                            onChange={(e) => {
                              markFieldTouched("name");
                              setFormValues((p) => ({ ...p, name: e.target.value }));
                            }}
                          />
                        </div>
                        {touchedFields.name && stepValidation.errors.name && (
                          <span className="agency-field-error">{stepValidation.errors.name}</span>
                        )}
                      </div>
                      <div className="agency-form-group">
                        <label>Unit Number (Optional)</label>
                        <div className="agency-input-wrap agency-input-wrap--plain">
                          <input
                            type="text"
                            maxLength={50}
                            placeholder="e.g. A-402"
                            value={formValues.unit_number}
                            onChange={(e) => setFormValues((p) => ({ ...p, unit_number: e.target.value }))}
                          />
                        </div>
                      </div>
                    </div>

                    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: 12 }}>
                      <div className="agency-form-group">
                        <label>Property Type *</label>
                        <div className="agency-input-wrap agency-input-wrap--plain">
                          <select
                            value={formValues.property_type}
                            onChange={(e) => setFormValues((p) => ({ ...p, property_type: e.target.value }))}
                          >
                            {PROPERTY_TYPES.map((pt) => (
                              <option key={pt} value={pt}>
                                {pt}
                              </option>
                            ))}
                          </select>
                        </div>
                      </div>
                      <div className="agency-form-group">
                        <label>Listing Type *</label>
                        <div className="agency-input-wrap agency-input-wrap--plain">
                          <select
                            value={formValues.listing_type}
                            disabled={isEditingLockedTransaction}
                            onChange={(e) => handleListingTypeChange(e.target.value)}
                          >
                            {LISTING_TYPES.map((lt) => (
                              <option key={lt} value={lt}>
                                {lt}
                              </option>
                            ))}
                          </select>
                        </div>
                      </div>
                      <div className="agency-form-group">
                        <label>Status</label>
                        <div className="agency-input-wrap agency-input-wrap--plain">
                          <select
                            value={formValues.status}
                            disabled={isEditingLockedTransaction}
                            onChange={(e) => setFormValues((p) => ({ ...p, status: e.target.value }))}
                          >
                            {isEditingLockedTransaction && editingProperty ? (
                              <option value={editingProperty.status}>{editingProperty.status}</option>
                            ) : (
                              MANUAL_EDITABLE_PROPERTY_STATUSES.map((st) => (
                                <option key={st} value={st}>
                                  {st}
                                </option>
                              ))
                            )}
                          </select>
                        </div>
                      </div>
                    </div>

                    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))", gap: 12 }}>
                      <div className="agency-form-group">
                        <label>Area</label>
                        <div className="agency-input-wrap agency-input-wrap--plain">
                          <input
                            type="number"
                            min="0.01"
                            step="0.01"
                            placeholder="e.g. 1650"
                            value={formValues.area}
                            onBlur={() => markFieldTouched("area")}
                            onChange={(e) => {
                              markFieldTouched("area");
                              setFormValues((p) => ({ ...p, area: e.target.value }));
                            }}
                          />
                        </div>
                        {touchedFields.area && stepValidation.errors.area && (
                          <span className="agency-field-error">{stepValidation.errors.area}</span>
                        )}
                      </div>
                      <div className="agency-form-group">
                        <label>Area Unit</label>
                        <div className="agency-input-wrap agency-input-wrap--plain">
                          <select
                            value={formValues.area_unit}
                            onChange={(e) => setFormValues((p) => ({ ...p, area_unit: e.target.value }))}
                          >
                            {AREA_UNITS.map((u) => (
                              <option key={u} value={u}>
                                {u}
                              </option>
                            ))}
                          </select>
                        </div>
                      </div>
                      <div className="agency-form-group">
                        <label>Bedrooms</label>
                        <div className="agency-input-wrap agency-input-wrap--plain">
                          <input
                            type="number"
                            min="0"
                            max="100"
                            placeholder="e.g. 3"
                            value={formValues.bedrooms}
                            onBlur={() => markFieldTouched("bedrooms")}
                            onChange={(e) => {
                              markFieldTouched("bedrooms");
                              setFormValues((p) => ({ ...p, bedrooms: e.target.value }));
                            }}
                          />
                        </div>
                        {touchedFields.bedrooms && stepValidation.errors.bedrooms && (
                          <span className="agency-field-error">{stepValidation.errors.bedrooms}</span>
                        )}
                      </div>
                      <div className="agency-form-group">
                        <label>Bathrooms</label>
                        <div className="agency-input-wrap agency-input-wrap--plain">
                          <input
                            type="number"
                            min="0"
                            max="100"
                            placeholder="e.g. 2"
                            value={formValues.bathrooms}
                            onBlur={() => markFieldTouched("bathrooms")}
                            onChange={(e) => {
                              markFieldTouched("bathrooms");
                              setFormValues((p) => ({ ...p, bathrooms: e.target.value }));
                            }}
                          />
                        </div>
                        {touchedFields.bathrooms && stepValidation.errors.bathrooms && (
                          <span className="agency-field-error">{stepValidation.errors.bathrooms}</span>
                        )}
                      </div>
                    </div>
                  </>
                )}

                {formStep === 1 && (
                  <>
                    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: 12 }}>
                      <div className="agency-form-group">
                        <label>Currency *</label>
                        <div className="agency-input-wrap agency-input-wrap--plain">
                          <select
                            aria-label="Currency"
                            value={formValues.currency || "INR"}
                            onChange={(e) => setFormValues((p) => ({ ...p, currency: e.target.value }))}
                          >
                            {OWN_PROPERTY_CURRENCIES.map((curr) => (
                              <option key={curr.code} value={curr.code}>
                                {curr.label}
                              </option>
                            ))}
                          </select>
                        </div>
                      </div>

                      <div className="agency-form-group">
                        <label>
                          {formValues.listing_type === "Sale" ? "Sale Price *" : "Rent / Lease Amount *"}
                        </label>
                        <div className="agency-input-wrap agency-price-input-group">
                          <span className="agency-price-prefix" aria-hidden="true">
                            {getCurrencySymbol(formValues.currency)}
                          </span>
                          <input
                            type="text"
                            inputMode="decimal"
                            placeholder={formValues.currency === "INR" ? "e.g. 75,00,000" : "e.g. 250,000"}
                            value={formatGroupedPriceDisplay(formValues.price, formValues.currency)}
                            onBlur={() => markFieldTouched("price")}
                            onChange={(e) => {
                              markFieldTouched("price");
                              setFormValues((p) => ({ ...p, price: sanitizePriceInput(e.target.value) }));
                            }}
                          />
                        </div>
                        {touchedFields.price && stepValidation.errors.price && (
                          <span className="agency-field-error">{stepValidation.errors.price}</span>
                        )}
                      </div>

                      <div className="agency-form-group">
                        <label>Price Frequency</label>
                        <div className="agency-input-wrap agency-input-wrap--plain">
                          <select
                            value={formValues.price_frequency}
                            disabled={formValues.listing_type === "Sale"}
                            onChange={(e) =>
                              setFormValues((p) => ({
                                ...p,
                                price_frequency: e.target.value as OwnPropertyFormValues["price_frequency"],
                              }))
                            }
                          >
                            {formValues.listing_type === "Sale" ? (
                              <option value="One-time">One-time</option>
                            ) : (
                              PRICE_FREQUENCIES.filter((f) => f !== "One-time").map((freq) => (
                                <option key={freq} value={freq}>
                                  {freq}
                                </option>
                              ))
                            )}
                          </select>
                        </div>
                      </div>
                    </div>

                    {(formValues.listing_type === "Rent" || formValues.listing_type === "Lease") && (
                      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 12 }}>
                        <div className="agency-form-group">
                          <label>Security Deposit</label>
                          <div className="agency-input-wrap agency-price-input-group">
                            <span className="agency-price-prefix" aria-hidden="true">
                              {getCurrencySymbol(formValues.currency)}
                            </span>
                            <input
                              type="text"
                              inputMode="decimal"
                              placeholder="Optional"
                              value={formatGroupedPriceDisplay(formValues.security_deposit, formValues.currency)}
                              onBlur={() => markFieldTouched("security_deposit")}
                              onChange={(e) => {
                                markFieldTouched("security_deposit");
                                setFormValues((p) => ({
                                  ...p,
                                  security_deposit: sanitizePriceInput(e.target.value),
                                }));
                              }}
                            />
                          </div>
                          {touchedFields.security_deposit && stepValidation.errors.security_deposit && (
                            <span className="agency-field-error">{stepValidation.errors.security_deposit}</span>
                          )}
                        </div>
                        <div className="agency-form-group">
                          <label>Min Term (Months)</label>
                          <div className="agency-input-wrap agency-input-wrap--plain">
                            <input
                              type="number"
                              min="1"
                              max="600"
                              placeholder="e.g. 11"
                              value={formValues.minimum_term_months}
                              onChange={(e) =>
                                setFormValues((p) => ({ ...p, minimum_term_months: e.target.value }))
                              }
                            />
                          </div>
                        </div>
                        <div className="agency-form-group">
                          <label>Max Term (Months)</label>
                          <div className="agency-input-wrap agency-input-wrap--plain">
                            <input
                              type="number"
                              min="1"
                              max="600"
                              placeholder="e.g. 36"
                              value={formValues.maximum_term_months}
                              onBlur={() => markFieldTouched("maximum_term_months")}
                              onChange={(e) => {
                                markFieldTouched("maximum_term_months");
                                setFormValues((p) => ({ ...p, maximum_term_months: e.target.value }));
                              }}
                            />
                          </div>
                          {touchedFields.maximum_term_months && stepValidation.errors.maximum_term_months && (
                            <span className="agency-field-error">{stepValidation.errors.maximum_term_months}</span>
                          )}
                        </div>
                      </div>
                    )}
                  </>
                )}

                {formStep === 2 && (
                  <>
                    <div className="agency-form-group">
                      <label>Street Address *</label>
                      <div className="agency-input-wrap agency-input-wrap--plain">
                        <input
                          type="text"
                          placeholder="Full street address"
                          value={formValues.address}
                          onBlur={() => markFieldTouched("address")}
                          onChange={(e) => {
                            markFieldTouched("address");
                            setFormValues((p) => ({ ...p, address: e.target.value }));
                          }}
                        />
                      </div>
                      {touchedFields.address && stepValidation.errors.address && (
                        <span className="agency-field-error">{stepValidation.errors.address}</span>
                      )}
                    </div>

                    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 12 }}>
                      <div className="agency-form-group">
                        <label>City *</label>
                        <div className="agency-input-wrap agency-input-wrap--plain">
                          <input
                            type="text"
                            maxLength={100}
                            placeholder="City"
                            value={formValues.city}
                            onBlur={() => markFieldTouched("city")}
                            onChange={(e) => {
                              markFieldTouched("city");
                              setFormValues((p) => ({ ...p, city: e.target.value }));
                            }}
                          />
                        </div>
                        {touchedFields.city && stepValidation.errors.city && (
                          <span className="agency-field-error">{stepValidation.errors.city}</span>
                        )}
                      </div>
                      <div className="agency-form-group">
                        <label>State *</label>
                        <div className="agency-input-wrap agency-input-wrap--plain">
                          <input
                            type="text"
                            maxLength={100}
                            placeholder="State"
                            value={formValues.state}
                            onBlur={() => markFieldTouched("state")}
                            onChange={(e) => {
                              markFieldTouched("state");
                              setFormValues((p) => ({ ...p, state: e.target.value }));
                            }}
                          />
                        </div>
                        {touchedFields.state && stepValidation.errors.state && (
                          <span className="agency-field-error">{stepValidation.errors.state}</span>
                        )}
                      </div>
                      <div className="agency-form-group">
                        <label>Postal Code</label>
                        <div className="agency-input-wrap agency-input-wrap--plain">
                          <input
                            type="text"
                            maxLength={20}
                            placeholder="PIN / ZIP"
                            value={formValues.postal_code}
                            onChange={(e) => setFormValues((p) => ({ ...p, postal_code: e.target.value }))}
                          />
                        </div>
                      </div>
                    </div>
                  </>
                )}

                {formStep === 3 && (
                  <>
                    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: 12 }}>
                      <div className="agency-form-group">
                        <label>Furnishing</label>
                        <div className="agency-input-wrap agency-input-wrap--plain">
                          <select
                            value={formValues.furnishing}
                            onChange={(e) => setFormValues((p) => ({ ...p, furnishing: e.target.value }))}
                          >
                            {FURNISHING_TYPES.map((f) => (
                              <option key={f} value={f}>
                                {f}
                              </option>
                            ))}
                          </select>
                        </div>
                      </div>
                      <div className="agency-form-group">
                        <label>Owner Name</label>
                        <div className="agency-input-wrap agency-input-wrap--plain">
                          <input
                            type="text"
                            maxLength={200}
                            placeholder="Property owner name"
                            value={formValues.owner_name}
                            onChange={(e) => setFormValues((p) => ({ ...p, owner_name: e.target.value }))}
                          />
                        </div>
                      </div>
                      <div className="agency-form-group">
                        <label>Min Acceptable Price</label>
                        <div className="agency-input-wrap agency-price-input-group">
                          <span className="agency-price-prefix" aria-hidden="true">
                            {getCurrencySymbol(formValues.currency)}
                          </span>
                          <input
                            type="text"
                            inputMode="decimal"
                            placeholder="Optional floor price"
                            value={formatGroupedPriceDisplay(
                              formValues.minimum_acceptable_price,
                              formValues.currency
                            )}
                            onBlur={() => markFieldTouched("minimum_acceptable_price")}
                            onChange={(e) => {
                              markFieldTouched("minimum_acceptable_price");
                              setFormValues((p) => ({
                                ...p,
                                minimum_acceptable_price: sanitizePriceInput(e.target.value),
                              }));
                            }}
                          />
                        </div>
                        {touchedFields.minimum_acceptable_price && stepValidation.errors.minimum_acceptable_price && (
                          <span className="agency-field-error">
                            {stepValidation.errors.minimum_acceptable_price}
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="agency-form-group">
                      <label>Description / Notes</label>
                      <div className="agency-input-wrap agency-input-wrap--plain">
                        <textarea
                          rows={3}
                          placeholder="Property highlights, amenities, floor details..."
                          value={formValues.description}
                          onChange={(e) => setFormValues((p) => ({ ...p, description: e.target.value }))}
                        />
                      </div>
                    </div>
                  </>
                )}
              </div>

              <div className="agency-modal-foot" style={{ flexDirection: "column", alignItems: "stretch", gap: 8 }}>
                {!overallPropertyValidation.ok && (
                  <div className="agency-disabled-hint ag-text-right">
                    {overallPropertyValidation.error}
                  </div>
                )}
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                  <div>
                    {formStep > 0 && (
                      <button
                        type="button"
                        className="agency-btn-secondary"
                        onClick={() => setFormStep((prev) => Math.max(0, prev - 1))}
                        disabled={saving}
                      >
                        Back
                      </button>
                    )}
                  </div>
                  <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                    <button
                      type="button"
                      className="agency-btn-secondary"
                      onClick={() => setFormModalOpen(false)}
                      disabled={saving}
                    >
                      Cancel
                    </button>
                    {formStep < 3 ? (
                      <button
                        type="button"
                        className="agency-btn-action"
                        onClick={handleNextStep}
                        disabled={saving}
                      >
                        Next: {PROPERTY_MODAL_STEPS[formStep + 1]?.label} →
                      </button>
                    ) : (
                      <button
                        type="submit"
                        className="agency-btn-action"
                        disabled={saving || !overallPropertyValidation.ok}
                      >
                        {saving ? "Saving..." : editingProperty ? "Save Changes" : "Create Property"}
                      </button>
                    )}
                  </div>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {deletingProperty && (
        <div
          className="agency-modal-backdrop"
          role="presentation"
          onClick={() => !deleting && setDeletingProperty(null)}
        >
          <div
            className="agency-modal"
            role="dialog"
            aria-modal="true"
            style={{ maxWidth: 460 }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="agency-modal-head">
              <h3>Delete Property</h3>
              <button
                type="button"
                className="agency-toggle-btn"
                onClick={() => !deleting && setDeletingProperty(null)}
aria-label="Close"
              >
                <XIcon size={18} />
              </button>
            </div>
            <div className="agency-modal-body">
              {deleteError && (
                <div className="agency-login-alert" role="alert" style={{ marginBottom: 0 }}>
                  <AlertCircleIcon size={16} />
                  <span>{deleteError}</span>
                </div>
              )}
              <p style={{ margin: 0, fontSize: "0.9rem", color: "var(--ag-text-body)", lineHeight: 1.5 }}>
                Are you sure you want to delete <strong>{deletingProperty.name}</strong>? This action cannot be undone.
              </p>
            </div>
            <div className="agency-modal-foot">
              <button
                type="button"
                className="agency-btn-secondary"
                onClick={() => setDeletingProperty(null)}
                disabled={deleting}
              >
                Cancel
              </button>
              <button
                type="button"
                className="agency-btn-action"
                style={{ background: "linear-gradient(135deg, var(--ag-danger-solid), var(--ag-danger-solid))" }}
                onClick={() => void handleConfirmDelete()}
                disabled={deleting}
              >
                {deleting ? "Deleting..." : "Confirm Delete"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
