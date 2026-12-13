import React, { useMemo, useState } from "react";
import type { BuyerRequirement } from "../../types/buyerRequirement";
import type { Property } from "../../types/property";
import type { PropertyMatch } from "../../types/propertyMatch";
import type { User } from "../../types/user";

export interface ScheduleFormState {
  requirementId: string;
  matchId: string;
  assignedTo: string;
  visitDate: string;
  startTime: string;
  endTime: string;
  visitInstructions: string;
  notifyCustomer: boolean;
  downloadCalendar: boolean;
}

interface SiteVisitScheduleScreenProps {
  form: ScheduleFormState;
  fieldErrors: Partial<Record<"requirementId" | "matchId" | "visitDate" | "startTime" | "endTime", string>>;
  formError: string | null;
  refsLoading: boolean;
  matchesLoadFailed: boolean;
  submitting: boolean;
  schedulableRequirements: BuyerRequirement[];
  matchesForSelectedRequirement: PropertyMatch[];
  selectedMatch: PropertyMatch | null;
  propertyMap: Map<string, Property>;
  eligibleAgents: User[];
  defaultAgentName: string | null;
  requirementLabel: (r: BuyerRequirement) => string;
  customerInfoForMatch: (matchId: string) => {
    name: string;
    phone: string;
    email?: string | null;
  };
  todayInputValue: string;
  onUpdateField: <K extends keyof ScheduleFormState>(field: K, value: ScheduleFormState[K]) => void;
  onReset: () => void;
  onCancel: () => void;
  onSubmit: (e: React.FormEvent<HTMLFormElement>) => void;
}

const getInitials = (name: string): string => {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "CU";
  if (parts.length === 1) return parts[0]!.slice(0, 2).toUpperCase();
  return `${parts[0]![0]}${parts[parts.length - 1]![0]}`.toUpperCase();
};

export const SiteVisitScheduleScreen: React.FC<SiteVisitScheduleScreenProps> = ({
  form,
  fieldErrors,
  formError,
  refsLoading,
  matchesLoadFailed,
  submitting,
  schedulableRequirements,
  matchesForSelectedRequirement,
  selectedMatch,
  propertyMap,
  eligibleAgents,
  defaultAgentName,
  requirementLabel,
  customerInfoForMatch,
  todayInputValue,
  onUpdateField,
  onReset,
  onCancel,
  onSubmit,
}) => {
  const [mapQueryOpen, setMapQueryOpen] = useState(false);

  const selectedProperty = useMemo(() => {
    if (!selectedMatch) return null;
    const mapped = propertyMap.get(selectedMatch.property_id);
    if (mapped) return mapped;
    if (selectedMatch.property_name) {
      return {
        id: selectedMatch.property_id,
        name: selectedMatch.property_name,
        unit_number: selectedMatch.property_unit_number,
        address: selectedMatch.property_address || "",
        city: selectedMatch.property_city || "",
        state: selectedMatch.property_state || "",
        postal_code: selectedMatch.property_postal_code,
        price: selectedMatch.property_price ?? 0,
        bedrooms: selectedMatch.property_bedrooms,
        area: selectedMatch.property_area,
        area_unit: selectedMatch.property_area_unit || "sqft",
        primary_image_url: selectedMatch.property_primary_image_url || undefined,
      } as Partial<Property> as Property;
    }
    return null;
  }, [selectedMatch, propertyMap]);
  const selectedCustomer = selectedMatch ? customerInfoForMatch(selectedMatch.id) : null;

  const fullAddress = selectedProperty
    ? [
        selectedProperty.unit_number,
        selectedProperty.address,
        selectedProperty.city,
        selectedProperty.state,
        selectedProperty.postal_code,
      ]
        .filter(Boolean)
        .join(", ")
    : "";

  const mapsLink = fullAddress
    ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(fullAddress)}`
    : null;

  return (
    <div className="sv-schedule-screen">
      <div className="sv-breadcrumb">
        <button type="button" className="sv-crumb-link" onClick={onCancel}>
          &larr; Site Visits
        </button>
        <span>&rsaquo;</span>
        <span>Schedule Site Visit</span>
      </div>

      {/* Hero Header */}
      <div className="sv-hero-banner sv-hero-compact">
        <div className="sv-hero-left">
          <div className="sv-hero-icon-badge" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="22" height="22">
              <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
              <line x1="16" y1="2" x2="16" y2="6" />
              <line x1="8" y1="2" x2="8" y2="6" />
              <line x1="3" y1="10" x2="21" y2="10" />
            </svg>
          </div>
          <div>
            <h1>Schedule Site Visit</h1>
            <p>Plan a property visit with your matched buyer and notify them cleanly.</p>
          </div>
        </div>
      </div>

      {!refsLoading && schedulableRequirements.length === 0 && (
        <div className="sv-form-notice" style={{ marginBottom: 16 }}>
          {matchesLoadFailed
            ? "Property matches could not be loaded. Refresh and try again."
            : "No buyer has a matched property yet. Go to Buyer Requirements > Find Matches and match a property first."}
        </div>
      )}

      {/* Selected Property & Customer Preview Cards */}
      <div className="sv-sched-preview-row">
        <div className="sv-card sv-sched-preview-card">
          {selectedProperty?.primary_image_url ? (
            <img
              src={selectedProperty.primary_image_url}
              alt={selectedProperty.name}
              className="sv-sched-prop-thumb"
            />
          ) : (
            <div className="sv-sched-prop-thumb sv-thumb-fallback">Property</div>
          )}
          <div className="sv-sched-preview-body">
            <span className="sv-chip-soft">Property</span>
            <h4>{selectedProperty ? selectedProperty.name : "Select a matched property below"}</h4>
            <p className="sv-muted">
              {selectedProperty
                ? [selectedProperty.city, selectedProperty.state].filter(Boolean).join(", ")
                : "Choose customer & property"}
            </p>
            {selectedProperty && (
              <div className="sv-prop-specs">
                {selectedProperty.bedrooms && <span>{selectedProperty.bedrooms} BHK</span>}
                {selectedProperty.area && (
                  <span>
                    {selectedProperty.area} {selectedProperty.area_unit}
                  </span>
                )}
                <span>₹{Number(selectedProperty.price).toLocaleString("en-IN")}</span>
              </div>
            )}
          </div>
        </div>

        <div className="sv-card sv-sched-preview-card">
          <div className="sv-avatar-circle">
            {getInitials(selectedCustomer?.name || "Customer")}
          </div>
          <div className="sv-sched-preview-body">
            <span className="sv-chip-soft">Customer</span>
            <h4>{selectedCustomer?.name || "Select a customer / lead below"}</h4>
            <p className="sv-muted">{selectedCustomer?.phone || "No phone on file"}</p>
            <p className="sv-muted">{selectedCustomer?.email || "No email on file"}</p>
          </div>
        </div>
      </div>

      {/* Form + Location Split */}
      <form onSubmit={onSubmit} noValidate>
        {formError && (
          <div className="sv-form-alert" role="alert" style={{ marginBottom: 14 }}>
            {formError}
          </div>
        )}

        <div className="sv-sched-main-grid">
          {/* Left: Visit Details Form */}
          <section className="sv-card">
            <div className="sv-card-head">
              <h3>Visit Details</h3>
            </div>

            <div className="sv-form-grid-2">
              <div className="form-group">
                <label htmlFor="sv-requirement">Customer / Lead *</label>
                <select
                  id="sv-requirement"
                  value={form.requirementId}
                  onChange={(e) => onUpdateField("requirementId", e.target.value)}
                  disabled={refsLoading || submitting}
                  aria-invalid={!!fieldErrors.requirementId}
                >
                  <option value="">
                    {refsLoading ? "Loading customers..." : "Select customer / lead"}
                  </option>
                  {schedulableRequirements.map((r) => (
                    <option key={r.id} value={r.id}>
                      {requirementLabel(r)}
                    </option>
                  ))}
                </select>
                {fieldErrors.requirementId && (
                  <span className="sv-field-error">{fieldErrors.requirementId}</span>
                )}
              </div>

              <div className="form-group">
                <label htmlFor="sv-property">Property *</label>
                <select
                  id="sv-property"
                  value={form.matchId}
                  onChange={(e) => onUpdateField("matchId", e.target.value)}
                  disabled={!form.requirementId || submitting}
                  aria-invalid={!!fieldErrors.matchId}
                >
                  <option value="">
                    {form.requirementId ? "Select property" : "Select a customer first"}
                  </option>
                  {matchesForSelectedRequirement.map((m) => {
                    const prop = propertyMap.get(m.property_id);
                    const pName = prop?.name || m.property_name;
                    const pCity = prop?.city || m.property_city;
                    return (
                      <option key={m.id} value={m.id}>
                        {pName
                          ? `${pName}${pCity ? ` (${pCity})` : ""}`
                          : `Property match #${m.id.substring(0, 8)}`}
                      </option>
                    );
                  })}
                </select>
                {fieldErrors.matchId && (
                  <span className="sv-field-error">{fieldErrors.matchId}</span>
                )}
              </div>
            </div>

            <div className="sv-schedule-grid">
              <div className="form-group">
                <label htmlFor="sv-date">Visit Date *</label>
                <input
                  id="sv-date"
                  type="date"
                  value={form.visitDate}
                  onChange={(e) => onUpdateField("visitDate", e.target.value)}
                  min={todayInputValue}
                  disabled={submitting}
                  aria-invalid={!!fieldErrors.visitDate}
                />
                {fieldErrors.visitDate && (
                  <span className="sv-field-error">{fieldErrors.visitDate}</span>
                )}
              </div>
              <div className="form-group">
                <label htmlFor="sv-start">Start Time *</label>
                <input
                  id="sv-start"
                  type="time"
                  value={form.startTime}
                  onChange={(e) => onUpdateField("startTime", e.target.value)}
                  disabled={submitting}
                  aria-invalid={!!fieldErrors.startTime}
                />
                {fieldErrors.startTime && (
                  <span className="sv-field-error">{fieldErrors.startTime}</span>
                )}
              </div>
              <div className="form-group">
                <label htmlFor="sv-end">End Time *</label>
                <input
                  id="sv-end"
                  type="time"
                  value={form.endTime}
                  onChange={(e) => onUpdateField("endTime", e.target.value)}
                  disabled={submitting}
                  aria-invalid={!!fieldErrors.endTime}
                />
                {fieldErrors.endTime && (
                  <span className="sv-field-error">{fieldErrors.endTime}</span>
                )}
              </div>
            </div>

            <div className="form-group">
              <label htmlFor="sv-agent">Assigned Sales Agent</label>
              <select
                id="sv-agent"
                value={form.assignedTo}
                onChange={(e) => onUpdateField("assignedTo", e.target.value)}
                disabled={submitting}
              >
                <option value="">
                  {defaultAgentName
                    ? `Default — ${defaultAgentName}`
                    : "Default — property match salesperson"}
                </option>
                {eligibleAgents.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name || u.email}
                  </option>
                ))}
              </select>
            </div>

            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="sv-instructions">Visit Notes / Instructions (Optional)</label>
              <textarea
                id="sv-instructions"
                rows={3}
                maxLength={3000}
                value={form.visitInstructions}
                onChange={(e) => onUpdateField("visitInstructions", e.target.value)}
                disabled={submitting}
                placeholder="Add gate pass instructions, special buyer notes, or viewing checklist..."
              />
            </div>
          </section>

          {/* Right: Property Location Card */}
          <section className="sv-card">
            <div className="sv-card-head">
              <h3>Property Location</h3>
              {mapsLink && (
                <a
                  href={mapsLink}
                  target="_blank"
                  rel="noreferrer"
                  className="sv-link-btn"
                >
                  Open in Maps &nearr;
                </a>
              )}
            </div>

            <div className="sv-map-card">
              <div className="sv-map-pin-badge">
                <svg viewBox="0 0 24 24" fill="currentColor" width="22" height="22">
                  <path d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7zm0 9.5A2.5 2.5 0 1 1 12 6.5a2.5 2.5 0 0 1 0 5z" />
                </svg>
                <div>
                  <strong>{selectedProperty ? selectedProperty.name : "Property Address"}</strong>
                  <span>{fullAddress || "Select a property to view its full address."}</span>
                </div>
              </div>
              {mapsLink && !mapQueryOpen && (
                <button
                  type="button"
                  className="sv-act-btn is-sm"
                  onClick={() => setMapQueryOpen(true)}
                >
                  Load Embedded Map
                </button>
              )}
              {mapsLink && mapQueryOpen && (
                <iframe
                  title="Property map"
                  className="sv-map-iframe"
                  src={`https://maps.google.com/maps?q=${encodeURIComponent(fullAddress)}&output=embed`}
                  loading="lazy"
                />
              )}
            </div>
          </section>
        </div>

        {/* Bottom Quick Options & Actions */}
        <div className="sv-sched-footer-grid">
          <section className="sv-card sv-quick-options-card">
            <h4>Quick Options</h4>
            <div className="sv-quick-checks">
              <label className="sv-check-row">
                <input
                  type="checkbox"
                  checked={form.notifyCustomer}
                  onChange={(e) => onUpdateField("notifyCustomer", e.target.checked)}
                  disabled={submitting}
                />
                <span>Notify Customer in Portal</span>
              </label>
              <label className="sv-check-row">
                <input
                  type="checkbox"
                  checked={form.downloadCalendar}
                  onChange={(e) => onUpdateField("downloadCalendar", e.target.checked)}
                  disabled={submitting}
                />
                <span>Download Calendar Invite (.ics)</span>
              </label>
            </div>
          </section>

          <div className="sv-card sv-sched-submit-card">
            <button
              type="button"
              className="sv-act-btn"
              onClick={onCancel}
              disabled={submitting}
            >
              Cancel
            </button>
            <button
              type="button"
              className="sv-act-btn"
              onClick={onReset}
              disabled={submitting}
            >
              Reset Form
            </button>
            <button
              type="submit"
              className="btn-schedule-visit"
              disabled={submitting || refsLoading || schedulableRequirements.length === 0}
            >
              {submitting ? "Scheduling..." : "Schedule Visit →"}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
};
