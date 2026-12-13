import React from "react";

export interface PropertyGoogleMapProps {
  propertyName: string;
  unitNumber?: string | null;
  address?: string | null;
  city?: string | null;
  state?: string | null;
  postalCode?: string | null;
  country?: string | null;
  height?: number;
  compact?: boolean;
}

export function formatPropertyAddress(props: {
  unitNumber?: string | null;
  address?: string | null;
  city?: string | null;
  state?: string | null;
  postalCode?: string | null;
  country?: string | null;
}): string {
  return [
    props.unitNumber ? `Unit ${props.unitNumber}` : null,
    props.address,
    props.city,
    props.state,
    props.postalCode,
    props.country,
  ]
    .filter((part): part is string => Boolean(part && String(part).trim()))
    .join(", ");
}

export function getGoogleMapsSearchUrl(fullAddress: string): string {
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(fullAddress)}`;
}

export function getGoogleMapsEmbedUrl(fullAddress: string): string {
  return `https://maps.google.com/maps?q=${encodeURIComponent(fullAddress)}&output=embed`;
}

/**
 * Displays a property's formatted address, a direct "Open in Google Maps" link,
 * and an embedded Google Maps iframe matching the Staff Site Visits & Property map experience.
 */
const PropertyGoogleMap: React.FC<PropertyGoogleMapProps> = ({
  propertyName,
  unitNumber,
  address,
  city,
  state,
  postalCode,
  country,
  height = 300,
  compact = false,
}) => {
  const fullAddress = formatPropertyAddress({
    unitNumber,
    address,
    city,
    state,
    postalCode,
    country,
  });

  if (!fullAddress) {
    return (
      <div
        style={{
          padding: compact ? "14px 12px" : "24px 16px",
          borderRadius: 10,
          border: "1px dashed var(--cp-border, rgba(148, 163, 184, 0.35))",
          textAlign: "center",
          fontSize: "0.85rem",
          color: "var(--cp-text-muted, #64748b)",
        }}
      >
        Location details are not on file for this property yet.
      </div>
    );
  }

  const mapsSearchUrl = getGoogleMapsSearchUrl(fullAddress);
  const mapsEmbedUrl = getGoogleMapsEmbedUrl(fullAddress);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: compact ? 10 : 14 }}>
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 10,
          padding: compact ? "10px 12px" : "12px 14px",
          borderRadius: 10,
          background: "rgba(59, 130, 246, 0.08)",
          border: "1px solid rgba(59, 130, 246, 0.25)",
        }}
      >
        <div style={{ display: "flex", alignItems: "flex-start", gap: 10, minWidth: 0, flex: "1 1 220px" }}>
          <span
            aria-hidden="true"
            style={{
              width: 30,
              height: 30,
              borderRadius: 8,
              background: "rgba(59, 130, 246, 0.16)",
              color: "#3b82f6",
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              flexShrink: 0,
            }}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="16" height="16">
              <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" />
              <circle cx="12" cy="10" r="3" />
            </svg>
          </span>
          <div style={{ minWidth: 0 }}>
            <div style={{ fontWeight: 600, fontSize: compact ? "0.84rem" : "0.92rem", color: "var(--cp-text-main, #0f172a)" }}>
              {propertyName}
            </div>
            <div style={{ fontSize: compact ? "0.78rem" : "0.83rem", color: "var(--cp-text-muted, #64748b)", marginTop: 2, overflowWrap: "anywhere" }}>
              {fullAddress}
            </div>
          </div>
        </div>

        <a
          href={mapsSearchUrl}
          target="_blank"
          rel="noopener noreferrer"
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 5,
            padding: compact ? "6px 10px" : "7px 12px",
            borderRadius: 8,
            border: "1px solid var(--cp-border, rgba(148, 163, 184, 0.35))",
            background: "var(--cp-bg-surface, #ffffff)",
            color: "var(--cp-primary, #2563eb)",
            fontSize: "0.8rem",
            fontWeight: 600,
            textDecoration: "none",
            whiteSpace: "nowrap",
          }}
        >
          Open in Google Maps &#8599;
        </a>
      </div>

      <iframe
        title={`Google Map for ${propertyName}`}
        src={mapsEmbedUrl}
        loading="lazy"
        allowFullScreen
        referrerPolicy="no-referrer-when-downgrade"
        style={{
          width: "100%",
          height,
          border: "1px solid var(--cp-border, rgba(148, 163, 184, 0.3))",
          borderRadius: 10,
          background: "var(--cp-bg-muted, #0f172a)",
        }}
      />
    </div>
  );
};

export default PropertyGoogleMap;
