import React, { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import type {
  Property,
  PropertyImage,
  PropertyImageCategory,
  PropertyInsights,
} from "../../types/property";
import { PROPERTY_IMAGE_CATEGORIES } from "../../types/property";
import type { PropertyMatch } from "../../types/propertyMatch";
import { handleImageError, resolveImageUrl } from "../../utils/imageUrl";

interface PropertyDetailWorkspaceProps {
  property: Property;
  insights: PropertyInsights | null;
  loadingInsights: boolean;
  images: PropertyImage[];
  loadingImages: boolean;
  matches: PropertyMatch[];
  buildingName?: string | null;
  assignedToName?: string | null;
  canUpdate: boolean;
  canDelete: boolean;
  uploadCategory: string;
  uploadingImage: boolean;
  onUploadCategoryChange: (cat: string) => void;
  onUploadImages: (e: React.ChangeEvent<HTMLInputElement>) => void;
  onSetPrimary: (imageId: string) => void;
  onMoveImage: (index: number, direction: -1 | 1) => void;
  onImageCategoryChange: (imageId: string, category: PropertyImageCategory) => void;
  onDeleteImage: (imageId: string) => void;
  onPreviewImage: (url: string) => void;
  onRefreshInsights: () => void;
  onBack: () => void;
  onEdit: (property: Property) => void;
  onDelete: (property: Property) => void;
  onToast: (msg: string, type?: "success" | "error") => void;
  formatPrice: (val: number | string, curr?: string) => string;
}

type DetailTab = "details" | "images" | "visits" | "bookings" | "price_history" | "location" | "notes";

function formatShortDateTime(iso?: string | null): string {
  if (!iso) return "Not recorded";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "Not recorded";
  return d.toLocaleString("en-IN", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function statusToneClass(status?: string | null): string {
  const s = (status || "").toLowerCase();
  if (["available", "confirmed", "completed", "accepted", "active"].includes(s)) return "tone-emerald";
  if (["reserved", "scheduled", "shortlisted", "visit scheduled", "matched", "pending"].includes(s)) return "tone-blue";
  if (["rented", "leased", "sold"].includes(s)) return "tone-purple";
  if (["cancelled", "rejected", "declined", "inactive"].includes(s)) return "tone-rose";
  return "tone-slate";
}

export default function PropertyDetailWorkspace({
  property,
  insights,
  loadingInsights,
  images,
  loadingImages,
  matches,
  buildingName,
  assignedToName,
  canUpdate,
  canDelete,
  uploadCategory,
  uploadingImage,
  onUploadCategoryChange,
  onUploadImages,
  onSetPrimary,
  onMoveImage,
  onImageCategoryChange,
  onDeleteImage,
  onPreviewImage,
  onRefreshInsights,
  onBack,
  onEdit,
  onDelete,
  onToast,
  formatPrice,
}: PropertyDetailWorkspaceProps) {
  const navigate = useNavigate();
  const { industry } = useParams<{ industry?: string }>();
  const [activeTab, setActiveTab] = useState<DetailTab>("details");
  const [slideIdx, setSlideIdx] = useState(0);
  const [moreOpen, setMoreOpen] = useState(false);

  const sortedImages = useMemo(() => {
    return [...images].sort((a, b) => {
      if (a.is_primary && !b.is_primary) return -1;
      if (!a.is_primary && b.is_primary) return 1;
      return (a.sort_order ?? 0) - (b.sort_order ?? 0);
    });
  }, [images]);

  useEffect(() => {
    setSlideIdx(0);
    setActiveTab("details");
    setMoreOpen(false);
  }, [property.id]);

  useEffect(() => {
    if (slideIdx >= sortedImages.length && sortedImages.length > 0) {
      setSlideIdx(0);
    }
  }, [sortedImages.length, slideIdx]);

  const activeImage = sortedImages[slideIdx] || null;
  const heroBgUrl = sortedImages[0]?.image_url ? resolveImageUrl(sortedImages[0].image_url) : "";

  const pricePerSqFt = useMemo(() => {
    const p = Number(property.price);
    const a = Number(property.area);
    if (!Number.isFinite(p) || !Number.isFinite(a) || p <= 0 || a <= 0) return null;
    const perUnit = Math.round(p / a);
    const unitLabel = property.area_unit || "Sq.Ft";
    const symbol = (property.currency || "INR") === "INR" ? "₹" : `${property.currency} `;
    return `${symbol}${perUnit.toLocaleString("en-IN")} / ${unitLabel}`;
  }, [property.price, property.area, property.area_unit, property.currency]);

  const listingLabel = property.listing_type
    ? `For ${property.listing_type}`
    : "For Sale";

  const frequencySuffix =
    property.price_frequency && property.price_frequency !== "One-time"
      ? ` / ${property.price_frequency.replace("ly", "").toLowerCase()}`
      : "";

  const resolvedBuildingName =
    insights?.building?.name || buildingName || "Standalone / Direct";
  const resolvedAgentName =
    insights?.assigned_to_name || assignedToName || "Unassigned";

  const matchCount = insights ? insights.counts.matched_buyers : matches.length;
  const offersCount = insights ? insights.counts.offers_count : 0;
  const visitsCount = insights ? insights.counts.site_visits_count : 0;
  const bookingsCount = insights ? insights.counts.bookings_count : 0;

  const baseIndustryPath = industry ? `/${industry}` : "/real-estate";

  const handleShare = async () => {
    const summary = `${property.name} (${listingLabel}) — ${formatPrice(property.price, property.currency)} • ${property.address}, ${property.city}\n${window.location.href}`;
    try {
      await navigator.clipboard.writeText(summary);
      onToast("Property summary & link copied to clipboard!");
    } catch {
      onToast("Unable to copy to clipboard.", "error");
    }
  };

  const propertyTags = useMemo(() => {
    const tags: { label: string; tone: string }[] = [
      { label: listingLabel, tone: "tone-blue" },
      { label: property.property_type, tone: "tone-emerald" },
    ];
    if (property.furnishing) tags.push({ label: property.furnishing, tone: "tone-purple" });
    if (property.city) tags.push({ label: property.city, tone: "tone-slate" });
    if (property.unit_number) tags.push({ label: `Unit ${property.unit_number}`, tone: "tone-amber" });
    if (property.require_owner_approval) {
      tags.push({ label: "Owner Approval Required", tone: "tone-amber" });
    }
    return tags;
  }, [property, listingLabel]);

  const matchedPreview = insights?.matching_requirements || [];
  const activitiesPreview = insights?.activities || [];

  const visibleThumbnails = sortedImages.slice(0, 4);
  const overflowCount = Math.max(0, sortedImages.length - 4);

  return (
    <div className="pd-workspace">
      {/* ─── Breadcrumb & Hero Card ─── */}
      <div className="pd-breadcrumb">
        <button type="button" className="pd-crumb-link" onClick={onBack}>
          Properties
        </button>
        <span className="pd-crumb-sep">&rsaquo;</span>
        <span className="pd-crumb-current">Property Details</span>
      </div>

      <section className="pd-hero">
        {heroBgUrl && (
          <div
            className="pd-hero-backdrop"
            style={{ backgroundImage: `url("${heroBgUrl}")` }}
            aria-hidden="true"
          />
        )}
        <div className="pd-hero-scrim" aria-hidden="true" />

        <div className="pd-hero-content">
          <div className="pd-hero-left">
            <button type="button" className="pd-back-btn" onClick={onBack}>
              <span>&larr;</span> Back to Properties
            </button>

            <div className="pd-hero-title-block">
              <div className="pd-hero-badges">
                <span className="pd-badge pd-badge-listing">{listingLabel}</span>
                <span className={`pd-badge ${statusToneClass(property.status)}`}>
                  {property.status}
                </span>
                {property.unit_number && (
                  <span className="pd-badge tone-slate">Unit {property.unit_number}</span>
                )}
              </div>
              <h1 className="pd-hero-title">{property.name}</h1>
              <p className="pd-hero-location">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="14" height="14">
                  <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" />
                  <circle cx="12" cy="10" r="3" />
                </svg>
                {property.address}, {property.city}, {property.state}
              </p>
            </div>

            <div className="pd-hero-price-box">
              <div className="pd-hero-price">
                {formatPrice(property.price, property.currency)}
                {frequencySuffix && <span className="pd-price-freq">{frequencySuffix}</span>}
              </div>
              {pricePerSqFt && <div className="pd-hero-ppsf">{pricePerSqFt}</div>}
            </div>
          </div>

          <div className="pd-hero-actions">
            {canUpdate && (
              <button
                type="button"
                className="pd-hero-btn pd-hero-btn-primary"
                onClick={() => onEdit(property)}
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="14" height="14">
                  <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" />
                  <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" />
                </svg>
                Edit Property
              </button>
            )}

            <button
              type="button"
              className="pd-hero-btn"
              onClick={handleShare}
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="14" height="14">
                <circle cx="18" cy="5" r="3" />
                <circle cx="6" cy="12" r="3" />
                <circle cx="18" cy="19" r="3" />
                <line x1="8.59" y1="13.51" x2="15.42" y2="17.49" />
                <line x1="15.41" y1="6.51" x2="8.59" y2="10.49" />
              </svg>
              Share
            </button>

            <div className="pd-more-wrap">
              <button
                type="button"
                className="pd-hero-btn"
                onClick={() => setMoreOpen((v) => !v)}
              >
                More &#9662;
              </button>
              {moreOpen && (
                <div className="pd-more-menu" onMouseLeave={() => setMoreOpen(false)}>
                  <button
                    type="button"
                    className="pd-more-item"
                    onClick={() => {
                      setMoreOpen(false);
                      onRefreshInsights();
                    }}
                  >
                    Refresh Insights
                  </button>
                  <button
                    type="button"
                    className="pd-more-item"
                    onClick={() => {
                      setMoreOpen(false);
                      setActiveTab("images");
                    }}
                  >
                    Manage Gallery ({sortedImages.length})
                  </button>
                  {canDelete && (
                    <button
                      type="button"
                      className="pd-more-item danger"
                      onClick={() => {
                        setMoreOpen(false);
                        onDelete(property);
                      }}
                    >
                      Delete Property
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* ─── Row 1: Gallery + Property Overview + Owner Details & Tags ─── */}
      <section className="pd-grid-top">
        {/* Card 1: Photo Carousel */}
        <div className="pd-card pd-gallery-card">
          {loadingImages && sortedImages.length === 0 ? (
            <div className="pd-gallery-empty">Loading property media...</div>
          ) : activeImage ? (
            <>
              <div className="pd-carousel-stage">
                <img
                  src={resolveImageUrl(activeImage.image_url)}
                  alt={`${property.name} photo ${slideIdx + 1}`}
                  onError={handleImageError}
                  onClick={() => onPreviewImage(activeImage.image_url)}
                  className="pd-carousel-img"
                />
                {sortedImages.length > 1 && (
                  <>
                    <button
                      type="button"
                      className="pd-carousel-arrow prev"
                      aria-label="Previous image"
                      onClick={() =>
                        setSlideIdx((prev) =>
                          prev === 0 ? sortedImages.length - 1 : prev - 1
                        )
                      }
                    >
                      &lsaquo;
                    </button>
                    <button
                      type="button"
                      className="pd-carousel-arrow next"
                      aria-label="Next image"
                      onClick={() =>
                        setSlideIdx((prev) => (prev + 1) % sortedImages.length)
                      }
                    >
                      &rsaquo;
                    </button>
                  </>
                )}
                <div className="pd-carousel-counter">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="13" height="13">
                    <rect x="3" y="5" width="18" height="14" rx="2" />
                    <circle cx="12" cy="12" r="3" />
                  </svg>
                  {slideIdx + 1} / {sortedImages.length}
                </div>
                {activeImage.image_type && (
                  <span className="pd-carousel-tag">{activeImage.image_type}</span>
                )}
              </div>

              <div className="pd-thumb-strip">
                {visibleThumbnails.map((img, idx) => (
                  <button
                    key={img.id}
                    type="button"
                    className={`pd-thumb-btn ${idx === slideIdx ? "active" : ""}`}
                    onClick={() => setSlideIdx(idx)}
                  >
                    <img
                      src={resolveImageUrl(img.image_url)}
                      alt={img.image_type || "Property thumbnail"}
                      onError={handleImageError}
                    />
                  </button>
                ))}
                {overflowCount > 0 ? (
                  <button
                    type="button"
                    className="pd-thumb-more"
                    onClick={() => setActiveTab("images")}
                  >
                    <strong>+{overflowCount}</strong>
                    <span>More</span>
                  </button>
                ) : (
                  <button
                    type="button"
                    className="pd-thumb-more"
                    onClick={() => setActiveTab("images")}
                  >
                    <strong>+</strong>
                    <span>Manage</span>
                  </button>
                )}
              </div>
            </>
          ) : (
            <div className="pd-gallery-empty">
              <div className="pd-empty-icon">📷</div>
              <p>No photos uploaded for this property yet.</p>
              <button
                type="button"
                className="pd-link-btn"
                onClick={() => setActiveTab("images")}
              >
                + Upload Photos
              </button>
            </div>
          )}
        </div>

        {/* Card 2: Property Overview */}
        <div className="pd-card">
          <div className="pd-card-header">
            <span className="pd-card-title-icon tone-blue">🏠</span>
            <h3>Property Overview</h3>
          </div>
          <div className="pd-spec-list">
            <div className="pd-spec-row">
              <span className="pd-spec-label">Property Type</span>
              <span className="pd-spec-val">{property.property_type}</span>
            </div>
            <div className="pd-spec-row">
              <span className="pd-spec-label">BHK / Config</span>
              <span className="pd-spec-val">
                {property.bedrooms ? `${property.bedrooms} BHK` : "N/A"}
                {property.bathrooms ? ` • ${property.bathrooms} Bath` : ""}
              </span>
            </div>
            <div className="pd-spec-row">
              <span className="pd-spec-label">Built-up Area</span>
              <span className="pd-spec-val">
                {property.area
                  ? `${Number(property.area).toLocaleString("en-IN")} ${property.area_unit}`
                  : "Not specified"}
              </span>
            </div>
            <div className="pd-spec-row">
              <span className="pd-spec-label">Building / Tower</span>
              <span className="pd-spec-val">{resolvedBuildingName}</span>
            </div>
            <div className="pd-spec-row">
              <span className="pd-spec-label">Furnishing</span>
              <span className="pd-spec-val">{property.furnishing || "Unfurnished"}</span>
            </div>
            <div className="pd-spec-row">
              <span className="pd-spec-label">Availability</span>
              <span className={`pd-inline-pill ${statusToneClass(property.status)}`}>
                {property.status}
              </span>
            </div>
            <div className="pd-spec-row">
              <span className="pd-spec-label">Price Period</span>
              <span className="pd-spec-val">{property.price_frequency || "One-time"}</span>
            </div>
          </div>
        </div>

        {/* Column 3: Owner / Seller Details + Property Tags */}
        <div className="pd-right-col">
          <div className="pd-card">
            <div className="pd-card-header">
              <span className="pd-card-title-icon tone-purple">👤</span>
              <h3>Owner / Seller Details</h3>
            </div>
            <div className="pd-spec-list compact">
              <div className="pd-spec-row">
                <span className="pd-spec-label">Owner Name</span>
                <span className="pd-spec-val">
                  {property.owner_name || property.developer_name || "On File"}
                </span>
              </div>
              <div className="pd-spec-row">
                <span className="pd-spec-label">Developer</span>
                <span className="pd-spec-val">{property.developer_name || "Direct Owner"}</span>
              </div>
              <div className="pd-spec-row">
                <span className="pd-spec-label">Project</span>
                <span className="pd-spec-val">
                  {insights?.building?.project_name || "Independent"}
                </span>
              </div>
              <div className="pd-spec-row">
                <span className="pd-spec-label">Assigned Agent</span>
                <span className="pd-spec-val">{resolvedAgentName}</span>
              </div>
            </div>
          </div>

          <div className="pd-card">
            <div className="pd-card-header">
              <span className="pd-card-title-icon tone-blue">🏷️</span>
              <h3>Property Tags</h3>
            </div>
            <div className="pd-tags-wrap">
              {propertyTags.map((tag) => (
                <span key={tag.label} className={`pd-tag-pill ${tag.tone}`}>
                  {tag.label}
                </span>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* ─── Row 2: Property Performance + Matching Requirements + Related Activities ─── */}
      <section className="pd-grid-mid">
        {/* Card 1: Property Performance */}
        <div className="pd-card">
          <div className="pd-card-header">
            <span className="pd-card-title-icon tone-blue">📊</span>
            <h3>Property Performance</h3>
          </div>
          <div className="pd-perf-grid">
            <div className="pd-perf-item">
              <span className="pd-perf-icon tone-blue">🎯</span>
              <span className="pd-perf-label">Matched Buyers</span>
              <strong className="pd-perf-value">
                {loadingInsights && !insights ? "…" : matchCount}
              </strong>
              <span className="pd-perf-sub tone-blue">Active matches</span>
            </div>
            <div className="pd-perf-item">
              <span className="pd-perf-icon tone-purple">💼</span>
              <span className="pd-perf-label">Offers Received</span>
              <strong className="pd-perf-value">
                {loadingInsights && !insights ? "…" : offersCount}
              </strong>
              <span className="pd-perf-sub tone-purple">Recorded offers</span>
            </div>
            <div className="pd-perf-item">
              <span className="pd-perf-icon tone-emerald">📅</span>
              <span className="pd-perf-label">Site Visits</span>
              <strong className="pd-perf-value">
                {loadingInsights && !insights ? "…" : visitsCount}
              </strong>
              <span className="pd-perf-sub tone-emerald">Scheduled &amp; done</span>
            </div>
            <div className="pd-perf-item">
              <span className="pd-perf-icon tone-amber">🔖</span>
              <span className="pd-perf-label">Bookings</span>
              <strong className="pd-perf-value">
                {loadingInsights && !insights ? "…" : bookingsCount}
              </strong>
              <span className="pd-perf-sub tone-amber">Sales &amp; rentals</span>
            </div>
          </div>
        </div>

        {/* Card 2: Matching Requirements */}
        <div className="pd-card">
          <div className="pd-card-header between">
            <div className="pd-card-header-left">
              <span className="pd-card-title-icon tone-purple">🔗</span>
              <h3>Matching Requirements</h3>
              <span className="pd-count-pill">{matchCount}</span>
            </div>
            <button
              type="button"
              className="pd-view-all-btn"
              onClick={() => navigate(`${baseIndustryPath}/buyer-requirements`)}
            >
              View All &rarr;
            </button>
          </div>

          {loadingInsights && !insights ? (
            <div className="pd-muted-empty">Checking matched buyer requirements...</div>
          ) : matchedPreview.length === 0 ? (
            <div className="pd-muted-empty">
              <p>
                <strong>{matchCount}</strong> requirement matches recorded for this unit.
              </p>
              <button
                type="button"
                className="pd-link-btn"
                onClick={() => navigate(`${baseIndustryPath}/buyer-requirements`)}
              >
                Open Buyer Requirements &rarr;
              </button>
            </div>
          ) : (
            <div className="pd-match-list">
              {matchedPreview.slice(0, 3).map((m) => (
                <div key={m.match_id} className="pd-match-row">
                  <div className="pd-match-icon">🏠</div>
                  <div className="pd-match-body">
                    <div className="pd-match-top">
                      <span className="pd-match-title">
                        {m.title}
                        {m.budget_label ? ` (${m.budget_label})` : ""}
                      </span>
                      <span className={`pd-badge-sm ${statusToneClass(m.status)}`}>
                        {m.status}
                      </span>
                    </div>
                    <div className="pd-match-sub">
                      <span>{m.buyer_name}</span>
                      <span>{m.fit_score}% Fit</span>
                    </div>
                    <div className="pd-fit-bar">
                      <div
                        className="pd-fit-fill"
                        style={{ width: `${Math.min(100, Math.max(8, m.fit_score))}%` }}
                      />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Card 3: Related Activities */}
        <div className="pd-card">
          <div className="pd-card-header between">
            <div className="pd-card-header-left">
              <span className="pd-card-title-icon tone-amber">⚡</span>
              <h3>Related Activities</h3>
            </div>
            <button
              type="button"
              className="pd-view-all-btn"
              onClick={() => setActiveTab("visits")}
            >
              View All &rarr;
            </button>
          </div>

          {loadingInsights && !insights ? (
            <div className="pd-muted-empty">Loading timeline...</div>
          ) : activitiesPreview.length === 0 ? (
            <div className="pd-muted-empty">
              No visits, bookings, or audit updates recorded yet.
            </div>
          ) : (
            <div className="pd-activity-list">
              {activitiesPreview.slice(0, 4).map((act) => (
                <div key={act.id} className="pd-activity-item">
                  <span className={`pd-act-dot ${act.category}`} />
                  <div className="pd-act-content">
                    <div className="pd-act-title">{act.title}</div>
                    <div className="pd-act-time">{formatShortDateTime(act.timestamp)}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* ─── Row 3: Tabbed Workspace + Schedule Site Visit CTA ─── */}
      <section className="pd-bottom-row">
        <div className="pd-tabs-shell">
          <div className="pd-tabs-header">
            <div className="pd-tabs-nav" role="tablist">
              {(
                [
                  { id: "details", label: "Details" },
                  { id: "images", label: `Images (${sortedImages.length})` },
                  { id: "visits", label: `Site Visits (${visitsCount})` },
                  { id: "bookings", label: `Bookings (${bookingsCount})` },
                  { id: "price_history", label: "Price History" },
                  { id: "location", label: "Location & Map" },
                  { id: "notes", label: "Notes" },
                ] as { id: DetailTab; label: string }[]
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={activeTab === tab.id}
                  className={`pd-tab-btn ${activeTab === tab.id ? "active" : ""}`}
                  onClick={() => setActiveTab(tab.id)}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            <button
              type="button"
              className="pd-cta-visit-btn"
              onClick={() => navigate(`${baseIndustryPath}/site-visits`)}
            >
              <span>📅</span> Schedule Site Visit &rarr;
            </button>
          </div>

          <div className="pd-tabs-body">
            {activeTab === "details" && (
              <div className="pd-details-tab">
                <div className="pd-details-block">
                  <h4>📄 Detailed Description</h4>
                  <p className="pd-description-text">
                    {property.description ||
                      `${property.bedrooms ? `${property.bedrooms} BHK ` : ""}${property.property_type} listed ${listingLabel.toLowerCase()} in ${property.city}, ${property.state}.`}
                  </p>
                </div>

                <div className="pd-details-grid">
                  <div className="pd-details-subcard">
                    <h5>Address &amp; Location</h5>
                    <p>{property.address}</p>
                    <p>
                      {property.city}, {property.state}
                      {property.postal_code ? ` - ${property.postal_code}` : ""}
                      {property.country ? `, ${property.country}` : ""}
                    </p>
                  </div>

                  <div className="pd-details-subcard">
                    <h5>Pricing &amp; Governance Policy</h5>
                    <div className="pd-policy-row">
                      <span>Listing Price</span>
                      <strong>
                        {formatPrice(property.price, property.currency)}
                        {frequencySuffix}
                      </strong>
                    </div>
                    {property.minimum_acceptable_price != null && (
                      <div className="pd-policy-row">
                        <span>Min. Acceptable Price</span>
                        <strong>{formatPrice(property.minimum_acceptable_price, property.currency)}</strong>
                      </div>
                    )}
                    {property.security_deposit != null && (
                      <div className="pd-policy-row">
                        <span>Security Deposit</span>
                        <strong>{formatPrice(property.security_deposit, property.currency)}</strong>
                      </div>
                    )}
                    <div className="pd-policy-row">
                      <span>Owner Offer Approval</span>
                      <strong>{property.require_owner_approval ? "Required" : "Not Required"}</strong>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {activeTab === "images" && (
              <div className="pd-images-tab">
                <div className="image-upload-toolbar">
                  <div className="upload-controls-left">
                    <select
                      className="upload-cat-select"
                      value={uploadCategory}
                      onChange={(e) => onUploadCategoryChange(e.target.value)}
                    >
                      {PROPERTY_IMAGE_CATEGORIES.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>

                    <label className="btn-upload-trigger">
                      <input
                        type="file"
                        accept="image/*"
                        multiple
                        style={{ display: "none" }}
                        onChange={onUploadImages}
                        disabled={uploadingImage}
                      />
                      {uploadingImage ? "Uploading..." : "+ Upload Photos"}
                    </label>
                  </div>
                </div>

                {loadingImages ? (
                  <div className="pd-muted-empty">Loading gallery photos...</div>
                ) : sortedImages.length === 0 ? (
                  <div className="pd-muted-empty">
                    No photos uploaded yet. Choose a category above and click Upload Photos.
                  </div>
                ) : (
                  <div className="images-manager-grid">
                    {sortedImages.map((img, idx) => (
                      <div key={img.id} className="image-manager-card">
                        <div className="img-wrapper" onClick={() => onPreviewImage(img.image_url)}>
                          <img
                            src={resolveImageUrl(img.image_url)}
                            alt={img.image_type}
                            onError={handleImageError}
                          />
                          {img.is_primary && <span className="primary-badge">PRIMARY</span>}
                        </div>
                        <div className="img-card-actions">
                          <select
                            className="img-cat-pill"
                            value={img.image_type}
                            onChange={(e) =>
                              onImageCategoryChange(img.id, e.target.value as PropertyImageCategory)
                            }
                          >
                            {PROPERTY_IMAGE_CATEGORIES.map((c) => (
                              <option key={c} value={c}>
                                {c}
                              </option>
                            ))}
                          </select>

                          <div className="img-action-btns">
                            {!img.is_primary && (
                              <button
                                type="button"
                                className="btn-make-cover"
                                title="Set as cover image"
                                onClick={() => onSetPrimary(img.id)}
                              >
                                Make Cover
                              </button>
                            )}
                            <button
                              type="button"
                              className="btn-move"
                              disabled={idx === 0}
                              title="Move Earlier"
                              onClick={() => onMoveImage(idx, -1)}
                            >
                              &larr;
                            </button>
                            <button
                              type="button"
                              className="btn-move"
                              disabled={idx === sortedImages.length - 1}
                              title="Move Later"
                              onClick={() => onMoveImage(idx, 1)}
                            >
                              &rarr;
                            </button>
                            <button
                              type="button"
                              className="btn-del-img"
                              title="Delete Image"
                              onClick={() => onDeleteImage(img.id)}
                            >
                              &times;
                            </button>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {activeTab === "visits" && (
              <div className="pd-list-tab">
                {!insights?.site_visits?.length ? (
                  <div className="pd-muted-empty">
                    No site visits scheduled for this property yet.
                  </div>
                ) : (
                  <div className="pd-mini-table-wrap">
                    <table className="pd-mini-table">
                      <thead>
                        <tr>
                          <th>Scheduled</th>
                          <th>Visitor</th>
                          <th>Assigned To</th>
                          <th>Status</th>
                          <th>Outcome</th>
                        </tr>
                      </thead>
                      <tbody>
                        {insights.site_visits.map((v) => (
                          <tr key={v.id}>
                            <td>{formatShortDateTime(v.scheduled_start)}</td>
                            <td>{v.customer_name || "Prospect / Lead"}</td>
                            <td>{v.assigned_to_name || "Unassigned"}</td>
                            <td>
                              <span className={`pd-badge-sm ${statusToneClass(v.status)}`}>
                                {v.status}
                              </span>
                            </td>
                            <td>{v.outcome || "—"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {activeTab === "bookings" && (
              <div className="pd-list-tab">
                {!insights?.bookings?.length && !insights?.offers?.length ? (
                  <div className="pd-muted-empty">
                    No bookings, rental agreements, or offers recorded for this property yet.
                  </div>
                ) : (
                  <div className="pd-bookings-stack">
                    {insights?.bookings?.length > 0 && (
                      <div className="pd-mini-table-wrap">
                        <table className="pd-mini-table">
                          <thead>
                            <tr>
                              <th>Type</th>
                              <th>Party</th>
                              <th>Amount</th>
                              <th>Status</th>
                              <th>Date</th>
                            </tr>
                          </thead>
                          <tbody>
                            {insights.bookings.map((b) => (
                              <tr key={b.id}>
                                <td>{b.kind}</td>
                                <td>{b.party_name}</td>
                                <td>{formatPrice(b.amount, property.currency)}</td>
                                <td>
                                  <span className={`pd-badge-sm ${statusToneClass(b.status)}`}>
                                    {b.status}
                                  </span>
                                </td>
                                <td>{formatShortDateTime(b.date)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}

                    {insights?.offers?.length > 0 && (
                      <div className="pd-mini-table-wrap">
                        <h5 className="pd-subtable-title">Offers Submitted ({insights.offers.length})</h5>
                        <table className="pd-mini-table">
                          <thead>
                            <tr>
                              <th>Buyer</th>
                              <th>Offered Price</th>
                              <th>Status</th>
                              <th>Submitted</th>
                            </tr>
                          </thead>
                          <tbody>
                            {insights.offers.map((off) => (
                              <tr key={off.id}>
                                <td>{off.customer_name || "Buyer"}</td>
                                <td>{formatPrice(off.offered_price, property.currency)}</td>
                                <td>
                                  <span className={`pd-badge-sm ${statusToneClass(off.status)}`}>
                                    {off.status}
                                  </span>
                                </td>
                                <td>{formatShortDateTime(off.created_at)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}

            {activeTab === "price_history" && (
              <div className="pd-list-tab">
                {!insights?.price_history?.length ? (
                  <div className="pd-muted-empty">
                    No price changes recorded in the audit trail for this property.
                  </div>
                ) : (
                  <div className="pd-activity-list">
                    {insights.price_history.map((ph) => (
                      <div key={ph.id} className="pd-activity-item">
                        <span className="pd-act-dot audit" />
                        <div className="pd-act-content">
                          <div className="pd-act-title">
                            {ph.previous_price != null
                              ? `${formatPrice(ph.previous_price, property.currency)} → ${formatPrice(ph.new_price, property.currency)}`
                              : `Set to ${formatPrice(ph.new_price, property.currency)}`}
                          </div>
                          <div className="pd-act-time">
                            {ph.description} • {formatShortDateTime(ph.changed_at)}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {activeTab === "location" && (() => {
              const fullAddress = [
                property.unit_number ? `Unit ${property.unit_number}` : null,
                property.address,
                property.city,
                property.state,
                property.postal_code,
                property.country,
              ]
                .filter(Boolean)
                .join(", ");
              const mapsSearchUrl = fullAddress
                ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(fullAddress)}`
                : null;
              const mapsEmbedUrl = fullAddress
                ? `https://maps.google.com/maps?q=${encodeURIComponent(fullAddress)}&output=embed`
                : null;

              return (
                <div className="pd-map-tab">
                  <div className="pd-map-pin-card">
                    <div className="pd-map-pin-info">
                      <span className="pd-map-pin-icon" aria-hidden="true">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="18" height="18">
                          <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" />
                          <circle cx="12" cy="10" r="3" />
                        </svg>
                      </span>
                      <div>
                        <strong>{property.name}</strong>
                        <span>{fullAddress || "No address recorded on file."}</span>
                      </div>
                    </div>
                    {mapsSearchUrl && (
                      <a
                        href={mapsSearchUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="pd-open-maps-btn"
                      >
                        Open in Google Maps &nearr;
                      </a>
                    )}
                  </div>

                  {mapsEmbedUrl ? (
                    <iframe
                      title={`Google Map for ${property.name}`}
                      className="pd-map-iframe"
                      src={mapsEmbedUrl}
                      loading="lazy"
                      allowFullScreen
                      referrerPolicy="no-referrer-when-downgrade"
                    />
                  ) : (
                    <div className="pd-muted-empty">
                      Add an address, city, or state on this property to preview it on Google Maps.
                    </div>
                  )}
                </div>
              );
            })()}

            {activeTab === "notes" && (
              <div className="pd-notes-tab">
                <div className="pd-details-grid">
                  <div className="pd-details-subcard">
                    <h5>Offer Hold &amp; Approval Rules</h5>
                    <div className="pd-policy-row">
                      <span>Hold on Offer Acceptance</span>
                      <strong>{property.hold_on_offer_acceptance ? "Yes" : "No"}</strong>
                    </div>
                    {property.offer_hold_hours != null && (
                      <div className="pd-policy-row">
                        <span>Offer Hold Duration</span>
                        <strong>{property.offer_hold_hours} hrs</strong>
                      </div>
                    )}
                    {property.minimum_term_months != null && (
                      <div className="pd-policy-row">
                        <span>Minimum Lease Term</span>
                        <strong>{property.minimum_term_months} months</strong>
                      </div>
                    )}
                    {property.maximum_term_months != null && (
                      <div className="pd-policy-row">
                        <span>Maximum Lease Term</span>
                        <strong>{property.maximum_term_months} months</strong>
                      </div>
                    )}
                  </div>

                  <div className="pd-details-subcard">
                    <h5>Record Metadata</h5>
                    <div className="pd-policy-row">
                      <span>Property ID</span>
                      <code>{property.id.slice(0, 8)}...</code>
                    </div>
                    <div className="pd-policy-row">
                      <span>Created On</span>
                      <strong>{formatShortDateTime(property.created_at)}</strong>
                    </div>
                    <div className="pd-policy-row">
                      <span>Last Updated</span>
                      <strong>{formatShortDateTime(property.updated_at)}</strong>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
