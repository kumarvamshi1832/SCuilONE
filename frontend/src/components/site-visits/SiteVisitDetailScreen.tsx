import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { getPropertyImages } from "../../services/propertyService";
import { createDeal } from "../../services/dealService";
import {
  deleteSiteVisitImage,
  getSiteVisitImages,
  updateSiteVisit,
  uploadSiteVisitImages,
} from "../../services/siteVisitService";
import { resolveModulePermissions } from "../../utils/modulePermissions";
import { parseBackendDate } from "../../utils/bookingJourney";
import { followUpState } from "../../utils/siteVisitHelpers";
import SiteVisitJourney from "./SiteVisitJourney";
import SiteVisitHistory from "../history/SiteVisitHistory";
import { FollowUpBadge, SiteVisitStatusBadge } from "./SiteVisitWidgets";
import type { Property, PropertyImage } from "../../types/property";
import type { Deal } from "../../types/deal";
import type { SiteVisit, SiteVisitImage } from "../../types/siteVisit";

interface SiteVisitDetailScreenProps {
  visit: SiteVisit;
  property: Property | null;
  customer: {
    name: string;
    phone: string;
    email?: string | null;
    leadStatus?: string | null;
    sourceLabel: string;
    contactId?: string | null;
    leadId?: string | null;
    accountId?: string | null;
  };
  assignedAgentName: string;
  journeyVisits: SiteVisit[];
  deals: Deal[];
  canUpdate: boolean;
  isPartnerVisit: boolean;
  resolveUser: (id?: string | null) => string | null;
  onBack: () => void;
  onOpenUpdateModal: (statusOverride?: string) => void;
  onOpenPartnerDecision: () => void;
  onVisitUpdated: (updated: SiteVisit) => void;
  onToast: (msg: string, type?: "success" | "error") => void;
}

const getInitials = (name: string): string => {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "CU";
  if (parts.length === 1) return parts[0]!.slice(0, 2).toUpperCase();
  return `${parts[0]![0]}${parts[parts.length - 1]![0]}`.toUpperCase();
};

export const SiteVisitDetailScreen: React.FC<SiteVisitDetailScreenProps> = ({
  visit,
  property,
  customer,
  assignedAgentName,
  journeyVisits,
  deals,
  canUpdate,
  isPartnerVisit,
  resolveUser,
  onBack,
  onOpenUpdateModal,
  onOpenPartnerDecision,
  onVisitUpdated,
  onToast,
}) => {
  const navigate = useNavigate();
  const { industry = "real-estate" } = useParams();

  const [propImages, setPropImages] = useState<PropertyImage[]>([]);
  const [imgIdx, setImgIdx] = useState(0);

  const [visitPhotos, setVisitPhotos] = useState<SiteVisitImage[]>([]);
  const [photosLoading, setPhotosLoading] = useState(false);
  const [uploadingPhotos, setUploadingPhotos] = useState(false);
  const [photoError, setPhotoError] = useState<string | null>(null);

  const [confirmingPortal, setConfirmingPortal] = useState(false);

  const [editingNotes, setEditingNotes] = useState(false);
  const [notesDraft, setNotesDraft] = useState(visit.visit_instructions || "");
  const [savingNotes, setSavingNotes] = useState(false);
  const [creatingDeal, setCreatingDeal] = useState(false);
  const [createdDeal, setCreatedDeal] = useState<{
    id: string;
    name: string;
    stage: string;
    amount?: number | null;
  } | null>(null);

  const canCreateDeal = useMemo(() => resolveModulePermissions("deal").create, []);

  useEffect(() => {
    setNotesDraft(visit.visit_instructions || "");
    setEditingNotes(false);
    setCreatedDeal(null);
  }, [visit.id, visit.visit_instructions]);

  useEffect(() => {
    setImgIdx(0);
    const propId = property?.id || visit.property_id;
    if (!propId) {
      setPropImages([]);
      return;
    }
    let cancelled = false;
    getPropertyImages(propId)
      .then((imgs) => !cancelled && setPropImages(imgs))
      .catch(() => !cancelled && setPropImages([]));
    return () => {
      cancelled = true;
    };
  }, [property?.id, visit.property_id]);

  const loadVisitPhotos = useCallback(async () => {
    setPhotosLoading(true);
    setPhotoError(null);
    try {
      const rows = await getSiteVisitImages(visit.id);
      setVisitPhotos(rows);
    } catch {
      setVisitPhotos([]);
    } finally {
      setPhotosLoading(false);
    }
  }, [visit.id]);

  useEffect(() => {
    void loadVisitPhotos();
  }, [loadVisitPhotos]);

  const propertySlides = useMemo(() => {
    if (propImages.length > 0) return propImages.map((i) => i.image_url);
    if (property?.primary_image_url) return [property.primary_image_url];
    if (visit.property_primary_image_url) return [visit.property_primary_image_url];
    return [];
  }, [propImages, property?.primary_image_url, visit.property_primary_image_url]);

  const relatedDeal = useMemo(() => {
    if (createdDeal) return createdDeal;
    if (visit.related_deal) return visit.related_deal;
    return (
      deals.find(
        (d) =>
          (customer.contactId && d.contact_id === customer.contactId) ||
          (customer.leadId && d.lead_id === customer.leadId) ||
          (customer.accountId && d.account_id === customer.accountId)
      ) || null
    );
  }, [createdDeal, visit.related_deal, deals, customer.contactId, customer.leadId, customer.accountId]);

  const handleQuickCreateDeal = async () => {
    if (!canCreateDeal || creatingDeal) return;
    const pName = property?.name || visit.property_name || "Property";
    const cName = customer.name || visit.customer_name || "Buyer";
    const price = property?.price ?? visit.property_price ?? null;
    setCreatingDeal(true);
    try {
      const saved = await createDeal({
        name: `${pName} - ${cName}`,
        contact_id: visit.contact_id ?? customer.contactId ?? null,
        lead_id: visit.lead_id ?? customer.leadId ?? null,
        account_id: visit.account_id ?? customer.accountId ?? null,
        assigned_to: visit.assigned_to ?? null,
        amount: price !== null ? Number(price) : null,
        stage: "Negotiation",
        booking_id:
          visit.related_transaction?.kind === "Booking" ? visit.related_transaction.id : null,
      });
      setCreatedDeal({
        id: saved.id,
        name: saved.name,
        stage: saved.stage,
        amount: saved.amount,
      });
      onVisitUpdated({
        ...visit,
        related_deal: {
          id: saved.id,
          name: saved.name,
          stage: saved.stage,
          amount: saved.amount,
        },
      });
      onToast(`Created deal "${saved.name}".`);
    } catch (err: any) {
      onToast(err?.response?.data?.detail || "Could not create deal.", "error");
    } finally {
      setCreatingDeal(false);
    }
  };

  const startDt = parseBackendDate(visit.scheduled_start);
  const endDt = parseBackendDate(visit.scheduled_end);
  const dateLabel = startDt
    ? startDt.toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
      })
    : visit.scheduled_start;
  const timeLabel =
    startDt && endDt
      ? `${startDt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} - ${endDt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`
      : "";

  const isClosed = ["Completed", "Cancelled", "No-show"].includes(visit.status);
  const followState = followUpState(visit);
  const shortId = visit.id.slice(0, 8).toUpperCase();

  const handleConfirmPortalVisit = async () => {
    if (!canUpdate || confirmingPortal) return;
    setConfirmingPortal(true);
    try {
      const updated = await updateSiteVisit(visit.id, { status: "Scheduled" });
      onVisitUpdated(updated);
      onToast("Customer site visit request confirmed and customer notified.");
    } catch (err: any) {
      const msg =
        err?.response?.data?.detail ||
        err?.message ||
        "Could not confirm site visit.";
      onToast(msg, "error");
    } finally {
      setConfirmingPortal(false);
    }
  };

  const handlePhotoFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0 || !canUpdate) return;
    const files = Array.from(fileList);
    setUploadingPhotos(true);
    setPhotoError(null);
    try {
      await uploadSiteVisitImages(visit.id, files);
      await loadVisitPhotos();
      onToast(`Uploaded ${files.length} site visit photo(s).`);
    } catch (err: any) {
      const msg =
        err?.response?.data?.detail ||
        err?.message ||
        "Failed to upload site visit photo(s).";
      setPhotoError(msg);
      onToast(msg, "error");
    } finally {
      setUploadingPhotos(false);
    }
  };

  const handleDeletePhoto = async (photoId: string) => {
    if (!canUpdate) return;
    try {
      await deleteSiteVisitImage(visit.id, photoId);
      setVisitPhotos((prev) => prev.filter((p) => p.id !== photoId));
      onToast("Site visit photo removed.");
    } catch (err: any) {
      onToast(err?.response?.data?.detail || "Could not remove photo.", "error");
    }
  };

  const handleSaveNotes = async () => {
    if (!canUpdate || savingNotes) return;
    setSavingNotes(true);
    try {
      const updated = await updateSiteVisit(visit.id, {
        visit_instructions: notesDraft.trim() || null,
      });
      onVisitUpdated(updated);
      setEditingNotes(false);
      onToast("Visit notes updated.");
    } catch (err: any) {
      onToast(err?.response?.data?.detail || "Could not update notes.", "error");
    } finally {
      setSavingNotes(false);
    }
  };

  return (
    <div className="sv-detail-screen">
      {/* Breadcrumb */}
      <div className="sv-breadcrumb">
        <button type="button" className="sv-crumb-link" onClick={onBack}>
          &larr; Site Visits
        </button>
        <span>&rsaquo;</span>
        <span>View Details</span>
      </div>

      {/* Header + Action Toolbar */}
      <div className="sv-detail-header">
        <div className="sv-detail-title-group">
          <div className="sv-detail-icon-badge" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="22" height="22">
              <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
              <line x1="16" y1="2" x2="16" y2="6" />
              <line x1="8" y1="2" x2="8" y2="6" />
              <line x1="3" y1="10" x2="21" y2="10" />
            </svg>
          </div>
          <div>
            <h1>Site Visit #{shortId}</h1>
            <div className="sv-detail-submeta">
              <SiteVisitStatusBadge status={visit.status} />
              <span className="sv-detail-datetime">
                {dateLabel}
                {timeLabel ? ` · ${timeLabel}` : ""}
              </span>
            </div>
          </div>
        </div>

        <div className="sv-detail-actions no-print">
          {canUpdate && visit.status === "Requested" && !isPartnerVisit && (
            <button
              type="button"
              className="sv-act-btn is-confirm"
              onClick={() => void handleConfirmPortalVisit()}
              disabled={confirmingPortal}
            >
              {confirmingPortal ? "Confirming..." : "Confirm Visit"}
            </button>
          )}
          {canUpdate && isPartnerVisit && (
            <button
              type="button"
              className="sv-act-btn is-primary"
              onClick={onOpenPartnerDecision}
            >
              Partner Decision
            </button>
          )}
          {canUpdate && !isClosed && (
            <>
              <button
                type="button"
                className="sv-act-btn is-primary"
                onClick={() => onOpenUpdateModal("Rescheduled")}
              >
                Reschedule
              </button>
              <button
                type="button"
                className="sv-act-btn is-danger"
                onClick={() => onOpenUpdateModal("Cancelled")}
              >
                Cancel Visit
              </button>
            </>
          )}
          {canUpdate && (
            <button
              type="button"
              className="sv-act-btn is-accent"
              onClick={() =>
                onOpenUpdateModal(visit.status === "Completed" ? undefined : "Completed")
              }
            >
              Add Feedback
            </button>
          )}
          <button
            type="button"
            className="sv-act-btn"
            onClick={() => window.print()}
          >
            Print
          </button>
        </div>
      </div>

      {/* Top 3 Cards */}
      <div className="sv-detail-grid-3">
        {/* 1. Property Details */}
        <section className="sv-card">
          <div className="sv-card-head">
            <h3>Property Details</h3>
          </div>
          <div className="sv-prop-preview">
            <div className="sv-prop-carousel">
              {propertySlides.length > 0 ? (
                <>
                  <img
                    src={propertySlides[imgIdx % propertySlides.length]}
                    alt={property?.name || "Property"}
                  />
                  {propertySlides.length > 1 && (
                    <>
                      <button
                        type="button"
                        className="sv-carousel-btn prev"
                        aria-label="Previous image"
                        onClick={() =>
                          setImgIdx(
                            (i) => (i - 1 + propertySlides.length) % propertySlides.length
                          )
                        }
                      >
                        &lsaquo;
                      </button>
                      <button
                        type="button"
                        className="sv-carousel-btn next"
                        aria-label="Next image"
                        onClick={() =>
                          setImgIdx((i) => (i + 1) % propertySlides.length)
                        }
                      >
                        &rsaquo;
                      </button>
                      <span className="sv-carousel-count">
                        {(imgIdx % propertySlides.length) + 1} / {propertySlides.length}
                      </span>
                    </>
                  )}
                </>
              ) : (
                <div className="sv-prop-placeholder">No property photo</div>
              )}
            </div>
            <div className="sv-prop-info">
              <h4>
                {property?.name ||
                  visit.property_name ||
                  (isPartnerVisit ? "Agency Collaboration Visit" : "Property")}
              </h4>
              <p className="sv-muted">
                {[
                  property?.unit_number ?? visit.property_unit_number,
                  property?.address ?? visit.property_address,
                  property?.city ?? visit.property_city,
                  property?.state ?? visit.property_state,
                ]
                  .filter(Boolean)
                  .join(", ") || "Location details on file"}
              </p>
              <div className="sv-prop-specs">
                {(property?.bedrooms ?? visit.property_bedrooms) && (
                  <span>{property?.bedrooms ?? visit.property_bedrooms} BHK</span>
                )}
                {(property?.area ?? visit.property_area) && (
                  <span>
                    {property?.area ?? visit.property_area}{" "}
                    {property?.area_unit ?? visit.property_area_unit ?? "sqft"}
                  </span>
                )}
                {(property?.price ?? visit.property_price) !== null &&
                  (property?.price ?? visit.property_price) !== undefined && (
                    <span>
                      ₹{Number(property?.price ?? visit.property_price).toLocaleString("en-IN")}
                    </span>
                  )}
              </div>
              <button
                type="button"
                className="sv-act-btn is-primary is-sm"
                onClick={() => navigate(`/${industry}/properties`)}
              >
                View Property &rarr;
              </button>
            </div>
          </div>
        </section>

        {/* 2. Customer Details */}
        <section className="sv-card">
          <div className="sv-card-head">
            <h3>Customer Details</h3>
            <span className="sv-chip-soft">{customer.sourceLabel}</span>
          </div>
          <div className="sv-customer-profile">
            <div className="sv-avatar-circle">{getInitials(customer.name || "Customer")}</div>
            <div>
              <h4>{customer.name || "Not specified"}</h4>
              <p className="sv-muted">{customer.phone || "No phone on file"}</p>
              <p className="sv-muted">{customer.email || "No email on file"}</p>
            </div>
          </div>
          <div className="sv-kv-row">
            <span>Lead / Buyer Status</span>
            <span className="sv-pill-green">{customer.leadStatus || visit.status}</span>
          </div>
        </section>

        {/* 3. Visit Schedule */}
        <section className="sv-card">
          <div className="sv-card-head">
            <h3>Visit Schedule</h3>
          </div>
          <dl className="sv-kv-list">
            <div>
              <dt>Date</dt>
              <dd>{dateLabel}</dd>
            </div>
            <div>
              <dt>Time</dt>
              <dd>{timeLabel || "—"}</dd>
            </div>
            <div>
              <dt>Assigned To</dt>
              <dd>{assignedAgentName}</dd>
            </div>
            <div>
              <dt>Outcome</dt>
              <dd>{visit.outcome || "Pending"}</dd>
            </div>
            <div>
              <dt>Follow-up</dt>
              <dd>
                {visit.follow_up_required ? (
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <FollowUpBadge visit={visit} />
                    {followState === "overdue" ? "(Overdue)" : ""}
                  </span>
                ) : (
                  "Not required"
                )}
              </dd>
            </div>
          </dl>
        </section>
      </div>

      {/* Middle 3 Cards */}
      <div className="sv-detail-grid-3">
        {/* 4. Visit Timeline */}
        <section className="sv-card">
          <div className="sv-card-head">
            <h3>Visit Timeline</h3>
          </div>
          <div className="sv-timeline-stack">
            <SiteVisitJourney
              visits={journeyVisits}
              currentId={visit.id}
              propertyName={property?.name || "Property"}
              resolveUser={resolveUser}
            />
            <SiteVisitHistory visitId={visit.id} resolveUser={resolveUser} />
          </div>
        </section>

        {/* 5. Customer & Staff Feedback */}
        <section className="sv-card">
          <div className="sv-card-head">
            <h3>Customer Feedback</h3>
            {visit.interest_level && (
              <span className="sv-chip-soft">{visit.interest_level}</span>
            )}
          </div>

          {visit.status !== "Completed" &&
          !visit.buyer_feedback &&
          !visit.customer_portal_feedback ? (
            <div className="sv-info-banner">
              Feedback will appear here after the visit is conducted.
            </div>
          ) : null}

          {visit.customer_rating !== null && visit.customer_rating !== undefined && (
            <div className="sv-portal-feedback-box">
              <div className="sv-stars-row">
                <span>Portal Rating:</span>
                <strong>
                  {"★".repeat(Math.max(0, Math.min(5, visit.customer_rating)))}
                  {"☆".repeat(Math.max(0, 5 - Math.min(5, visit.customer_rating)))} (
                  {visit.customer_rating}/5)
                </strong>
              </div>
              {visit.customer_portal_feedback && (
                <p>{visit.customer_portal_feedback}</p>
              )}
              {visit.customer_decision && (
                <span className="sv-muted">Decision: {visit.customer_decision}</span>
              )}
            </div>
          )}

          <div className="sv-feedback-box">
            <span className="sv-field-mini-label">Staff Notes / Buyer Observations</span>
            <p className="sv-feedback-text">
              {visit.buyer_feedback || "No feedback recorded yet."}
            </p>
          </div>

          {visit.cancellation_reason && (
            <div className="sv-cancel-box">
              <strong>Cancellation Reason:</strong> {visit.cancellation_reason}
            </div>
          )}
        </section>

        {/* 6. Site Visit Photos */}
        <section className="sv-card">
          <div className="sv-card-head">
            <h3>Site Visit Photos ({visitPhotos.length})</h3>
            {canUpdate && (
              <label className="sv-act-btn is-primary is-sm" style={{ cursor: "pointer" }}>
                {uploadingPhotos ? "Uploading..." : "Upload Photos"}
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  multiple
                  style={{ display: "none" }}
                  disabled={uploadingPhotos}
                  onChange={(e) => {
                    void handlePhotoFiles(e.target.files);
                    e.target.value = "";
                  }}
                />
              </label>
            )}
          </div>

          {photoError && <div className="sv-form-alert">{photoError}</div>}

          {photosLoading ? (
            <p className="sv-muted">Loading photos...</p>
          ) : visitPhotos.length === 0 ? (
            <label
              className="sv-photo-dropzone"
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                if (canUpdate) void handlePhotoFiles(e.dataTransfer.files);
              }}
            >
              <strong>Drag &amp; drop photos here or click to upload</strong>
              <span>JPG, PNG, WebP · Max 5MB each</span>
              {canUpdate && (
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  multiple
                  style={{ display: "none" }}
                  disabled={uploadingPhotos}
                  onChange={(e) => {
                    void handlePhotoFiles(e.target.files);
                    e.target.value = "";
                  }}
                />
              )}
            </label>
          ) : (
            <div className="sv-photo-grid">
              {visitPhotos.map((img) => (
                <div key={img.id} className="sv-photo-tile">
                  <a href={img.image_url} target="_blank" rel="noreferrer">
                    <img src={img.image_url} alt={img.caption || "Site visit photo"} />
                  </a>
                  {canUpdate && (
                    <button
                      type="button"
                      className="sv-photo-del"
                      title="Delete photo"
                      onClick={() => void handleDeletePhoto(img.id)}
                    >
                      &times;
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Bottom 3 Cards */}
      <div className="sv-detail-grid-3">
        {/* 7. Related Deal & Real Estate Transaction */}
        <section className="sv-card">
          <div className="sv-card-head">
            <h3>Related Deal</h3>
            <button
              type="button"
              className="sv-link-btn"
              onClick={() => navigate(`/${industry}/deals`)}
            >
              View Deals &rarr;
            </button>
          </div>
          {relatedDeal ? (
            <div className="sv-related-deal-row" onClick={() => navigate(`/${industry}/deals`)}>
              <div>
                <strong>{relatedDeal.name}</strong>
                <div className="sv-muted">
                  {relatedDeal.amount
                    ? `₹${Number(relatedDeal.amount).toLocaleString("en-IN")}`
                    : "Amount not set"}
                </div>
              </div>
              <span className="sv-chip-soft">{relatedDeal.stage}</span>
            </div>
          ) : (
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}>
              <p className="sv-muted" style={{ margin: 0 }}>
                No CRM deal created for this visit yet.
              </p>
              {canCreateDeal && (
                <button
                  type="button"
                  className="sv-act-btn is-primary is-sm"
                  onClick={() => void handleQuickCreateDeal()}
                  disabled={creatingDeal}
                >
                  {creatingDeal ? "Creating..." : "+ Create Deal"}
                </button>
              )}
            </div>
          )}

          {visit.related_transaction && (
            <div
              className="sv-related-deal-row"
              style={{ marginTop: 10 }}
              onClick={() => navigate(`/${industry}/${visit.related_transaction!.route}`)}
            >
              <div>
                <strong>{visit.related_transaction.title}</strong>
                <div className="sv-muted">
                  {visit.related_transaction.kind}
                  {visit.related_transaction.amount
                    ? ` · ₹${Number(visit.related_transaction.amount).toLocaleString("en-IN")}`
                    : ""}
                </div>
              </div>
              <span className="sv-pill-green">{visit.related_transaction.status}</span>
            </div>
          )}
        </section>

        {/* 8. Notes / Visit Instructions */}
        <section className="sv-card">
          <div className="sv-card-head">
            <h3>Notes &amp; Instructions</h3>
            {canUpdate && !editingNotes && (
              <button
                type="button"
                className="sv-link-btn"
                onClick={() => setEditingNotes(true)}
              >
                Edit
              </button>
            )}
          </div>
          {editingNotes ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <textarea
                className="sv-notes-input"
                rows={3}
                value={notesDraft}
                onChange={(e) => setNotesDraft(e.target.value)}
                disabled={savingNotes}
                placeholder="Add instructions or buyer notes..."
              />
              <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => {
                    setEditingNotes(false);
                    setNotesDraft(visit.visit_instructions || "");
                  }}
                  disabled={savingNotes}
                >
                  Cancel
                </button>
                <button
                  type="button"
                  className="btn-primary"
                  onClick={() => void handleSaveNotes()}
                  disabled={savingNotes}
                >
                  {savingNotes ? "Saving..." : "Save Notes"}
                </button>
              </div>
            </div>
          ) : (
            <p className="sv-feedback-text">
              {visit.visit_instructions || "No special visit instructions added."}
            </p>
          )}
        </section>

        {/* 9. Next Step Card */}
        <section className="sv-card sv-next-step-card">
          <div>
            <strong>
              {visit.status === "Requested"
                ? "Next Step: Confirm Customer Portal Request"
                : visit.status === "Completed"
                ? "Next Step: Create Booking if Customer is Interested"
                : "Next Step: Conduct Visit & Update Feedback"}
            </strong>
            <p className="sv-muted" style={{ margin: "4px 0 0" }}>
              {visit.status === "Completed"
                ? "Proceed to Bookings or Property Offers when ready."
                : "Keep schedule and feedback updated so Customer Portal stays in sync."}
            </p>
          </div>
          {visit.status === "Completed" ? (
            <button
              type="button"
              className="sv-act-btn is-confirm"
              onClick={() => navigate(`/${industry}/bookings`)}
            >
              Open Bookings &rarr;
            </button>
          ) : canUpdate ? (
            <button
              type="button"
              className="sv-act-btn is-confirm"
              onClick={() =>
                visit.status === "Requested" && !isPartnerVisit
                  ? void handleConfirmPortalVisit()
                  : onOpenUpdateModal("Completed")
              }
            >
              {visit.status === "Requested" && !isPartnerVisit
                ? "Confirm Now →"
                : "Log Feedback →"}
            </button>
          ) : null}
        </section>
      </div>
    </div>
  );
};
