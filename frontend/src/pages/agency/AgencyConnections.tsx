import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useOutletContext } from "react-router-dom";
import {
  agencySearchCompanies,
  agencyRequestConnection,
  agencyListConnections,
  agencyListAgreementVersions,
  agencyCounterproposeAgreement,
  agencySignAgreement,
  agencyRejectConnection,
} from "../../services/agencyCollaborationService";
import { hasDedicatedAgencyToken } from "../../services/agencyAuthService";
import { getProperties } from "../../services/propertyService";
import { createOwnerMandate, createPropertyOwner } from "../../services/ownerPortalService";
import { hasFeaturePermission } from "../../utils/modulePermissions";
import {
  downloadAgreementTextDocument,
  formatIstDateTime,
  formatWorkflowApiError,
  resolveConnectionAgreementDisplayStatus,
} from "../../utils/agencyCollaborationView";
import PageHeader from "../../components/common/PageHeader";
import type {
  AgencyActorMeResponse,
  CompanyAgencyConnection,
  AgencyAgreementVersion,
} from "../../types/agency";
import type { Property } from "../../types/property";
import type { CollectionAuthority, ManagementFeeType } from "../../types/ownerPortal";
import {
  BuildingIcon,
  SearchIcon,
  RefreshIcon,
  AlertCircleIcon,
  CheckCircleIcon,
  FileSignatureIcon,
  PlusIcon,
  XIcon,
} from "../../components/common/SupportPortalIcons";

type ConnectionTone = "active" | "yours" | "theirs" | "closed";

/** Plain-language status for a company partnership: who has to act next, and what the button does. */
function describeConnection(c: CompanyAgencyConnection): {
  tone: ConnectionTone;
  label: string;
  detail: (companyName: string) => string;
  action: string;
} {
  const status = String(c.status || "Pending").trim().toLowerCase();
  const sentByAgency = c.initiated_by !== "company";
  if (status === "active") {
    return { tone: "active", label: "Active", detail: () => "Listings are shared with you", action: "View agreement" };
  }
  if (status === "counterproposed") {
    return {
      tone: "yours",
      label: "New terms proposed",
      detail: (n) => `${n} changed the terms. Review and sign to go live.`,
      action: "Review terms",
    };
  }
  if (status === "agreement pending") {
    return {
      tone: "yours",
      label: "Ready to sign",
      detail: () => "Terms are agreed. Sign the agreement to go live.",
      action: "Sign agreement",
    };
  }
  if (status === "pending" || status === "sent") {
    return sentByAgency
      ? {
          tone: "theirs",
          label: "Request sent",
          detail: (n) => `Waiting for ${n} to respond`,
          action: "View request",
        }
      : {
          tone: "yours",
          label: "Invitation received",
          detail: (n) => `${n} wants to partner with you`,
          action: "Review invitation",
        };
  }
  if (status === "suspended") {
    return { tone: "closed", label: "Suspended", detail: (n) => `${n} has paused sharing`, action: "View agreement" };
  }
  if (status === "rejected") {
    return { tone: "closed", label: "Declined", detail: () => "The request was declined", action: "View request" };
  }
  if (status === "terminated") {
    return { tone: "closed", label: "Ended", detail: () => "This partnership has ended", action: "View agreement" };
  }
  return { tone: "theirs", label: c.status || "Pending", detail: () => "", action: "View details" };
}

export default function AgencyConnections() {
  const outletContext = useOutletContext<{ agencyMe?: AgencyActorMeResponse | null } | null>();
  const agencyMe = outletContext?.agencyMe;
  const isPaidCrmWorkspace =
    agencyMe?.operating_mode === "paid_tenant" && !hasDedicatedAgencyToken();
  // Backend: POST /property-owners needs owner.manage and POST /owner-mandates needs owner_mandate.manage; both are
  // granted to Tenant Owner / Tenant Admin only (display gating - the API re-checks every request).
  const canManageOwners = hasFeaturePermission("owner.manage");
  const canManageMandates = hasFeaturePermission("owner_mandate.manage");

  const [connections, setConnections] = useState<CompanyAgencyConnection[]>([]);
  const [companies, setCompanies] = useState<
    Array<{ tenant_id: string; name: string; industry: string }>
  >([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Request connection modal
  const [requestCompany, setRequestCompany] = useState<{
    tenant_id: string;
    name: string;
  } | null>(null);
  const [canSale, setCanSale] = useState(true);
  const [canRent, setCanRent] = useState(false);
  const [canLease, setCanLease] = useState(false);
  const [sharingScope, setSharingScope] = useState<"all_eligible" | "selected_properties">("all_eligible");
  const [saleCommissionPct, setSaleCommissionPct] = useState("2");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Agreement modal
  const [selectedConn, setSelectedConn] = useState<CompanyAgencyConnection | null>(null);
  const [versions, setVersions] = useState<AgencyAgreementVersion[]>([]);
  const [loadingVersions, setLoadingVersions] = useState(false);
  const [signatureName, setSignatureName] = useState("");
  const [counterMode, setCounterMode] = useState(false);
  const [counterSummary, setCounterSummary] = useState("");
  const [counterSalePct, setCounterSalePct] = useState("2.5");
  const [rejectReason, setRejectReason] = useState("");
  const [showRejectBox, setShowRejectBox] = useState(false);
  const [signConfirmed, setSignConfirmed] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);

  // Property Owner Onboarding & Mandate creation (Paid CRM Agency workspaces only)
  const [ownProperties, setOwnProperties] = useState<Property[]>([]);
  const [ownerModalOpen, setOwnerModalOpen] = useState(false);
  const [ownerFullName, setOwnerFullName] = useState("");
  const [ownerEmail, setOwnerEmail] = useState("");
  const [ownerPhone, setOwnerPhone] = useState("");
  const [ownerPortalPassword, setOwnerPortalPassword] = useState("");
  const [ownerBusy, setOwnerBusy] = useState(false);
  const [ownerError, setOwnerError] = useState<string | null>(null);
  const [createdOwners, setCreatedOwners] = useState<Array<{ id: string; full_name: string; email: string }>>([]);

  const [mandateModalOpen, setMandateModalOpen] = useState(false);
  const [mandateOwnerId, setMandateOwnerId] = useState("");
  const [mandatePropertyId, setMandatePropertyId] = useState("");
  const [mandateFeeType, setMandateFeeType] = useState<ManagementFeeType>("percentage");
  const [mandateFeeValue, setMandateFeeValue] = useState("10");
  const [mandateAuthority, setMandateAuthority] = useState<CollectionAuthority>("authorized_collection");
  const [mandateBusy, setMandateBusy] = useState(false);
  const [mandateError, setMandateError] = useState<string | null>(null);
  const [lastCreatedMandateId, setLastCreatedMandateId] = useState<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [connsRes, compRes, propsRes] = await Promise.all([
        agencyListConnections(),
        agencySearchCompanies(searchQuery || undefined).catch(() => ({ items: [] })),
        isPaidCrmWorkspace ? getProperties({ limit: 100 }).catch(() => []) : Promise.resolve([]),
      ]);
      setConnections(connsRes.items || []);
      setCompanies(compRes.items || []);
      setOwnProperties(Array.isArray(propsRes) ? propsRes : []);
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to load company connections.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [isPaidCrmWorkspace]);

  const showToast = (msg: string) => {
    setNotice(msg);
    setTimeout(() => setNotice(null), 5000);
  };

  const handleSearchCompanies = async (e: FormEvent) => {
    e.preventDefault();
    setSearching(true);
    try {
      const res = await agencySearchCompanies(searchQuery.trim() || undefined);
      setCompanies(res.items || []);
    } catch (err: any) {
      setError(err.response?.data?.detail || "Company search failed.");
    } finally {
      setSearching(false);
    }
  };

  const handleSendRequest = async (e: FormEvent) => {
    e.preventDefault();
    if (!requestCompany) return;
    setSubmitting(true);
    setModalError(null);
    setError(null);
    try {
      await agencyRequestConnection({
        company_tenant_id: requestCompany.tenant_id,
        can_sale: canSale,
        can_rent: canRent,
        can_lease: canLease,
        sharing_scope: sharingScope,
        commission_terms: {
          sale: canSale
            ? {
              structure: "percentage",
              value: Number(saleCommissionPct || 2),
              payer: "company",
              calculation_basis: "agreed_transaction_value",
              eligibility_conditions: "Verified booking/agreement confirmation",
              trigger_event: "booking_confirmed",
              payment_due_days: 15,
              cancellation_refund_treatment: "Reversible if cancelled before confirmation",
            }
            : null,
        },
        notes: notes.trim() || undefined,
      });
      setRequestCompany(null);
      setNotes("");
      showToast(`Partnership request sent to ${requestCompany.name}.`);
      void loadData();
    } catch (err: any) {
      setModalError(formatWorkflowApiError(err, "Failed to send partnership request."));
    } finally {
      setSubmitting(false);
    }
  };

  const handleCreateOwner = async (e: FormEvent) => {
    e.preventDefault();
    setOwnerError(null);
    if (!canManageOwners) {
      setOwnerError("You do not have permission to onboard property owners.");
      return;
    }
    if (!ownerFullName.trim() || !ownerEmail.trim()) {
      setOwnerError("Owner full name and email are required.");
      return;
    }
    setOwnerBusy(true);
    try {
      const res = await createPropertyOwner({
        full_name: ownerFullName.trim(),
        email: ownerEmail.trim().toLowerCase(),
        phone: ownerPhone.trim() || undefined,
        portal_password: ownerPortalPassword.trim() || undefined,
      });
      setCreatedOwners((prev) => [{ id: res.id, full_name: res.full_name, email: ownerEmail.trim().toLowerCase() }, ...prev]);
      setMandateOwnerId(res.id);
      setOwnerModalOpen(false);
      setOwnerFullName("");
      setOwnerEmail("");
      setOwnerPhone("");
      setOwnerPortalPassword("");
      showToast(
        `Property Owner "${res.full_name}" onboarded (${res.email_sent ? "welcome email sent" : "portal enabled"}).`
      );
    } catch (err: any) {
      setOwnerError(err?.response?.data?.detail || "Failed to onboard property owner.");
    } finally {
      setOwnerBusy(false);
    }
  };

  const handleCreateMandate = async (e: FormEvent) => {
    e.preventDefault();
    setMandateError(null);
    if (!canManageMandates) {
      setMandateError("You do not have permission to create owner mandates.");
      return;
    }
    const feeVal = Number(mandateFeeValue);
    if (!mandateOwnerId.trim() || !mandatePropertyId) {
      setMandateError("Select or enter both Property Owner ID and Property.");
      return;
    }
    if (!Number.isFinite(feeVal) || feeVal < 0) {
      setMandateError("Enter a valid management fee value.");
      return;
    }
    setMandateBusy(true);
    try {
      const res = await createOwnerMandate({
        owner_id: mandateOwnerId.trim(),
        property_id: mandatePropertyId,
        management_fee_type: mandateFeeType,
        management_fee_value: feeVal,
        collection_authority: mandateAuthority,
      });
      setLastCreatedMandateId(res.id);
      setMandateModalOpen(false);
      showToast(`Owner mandate #${res.id.slice(0, 8).toUpperCase()} created (${res.status}).`);
    } catch (err: any) {
      setMandateError(err?.response?.data?.detail || "Failed to create owner mandate.");
    } finally {
      setMandateBusy(false);
    }
  };

  const connectionByCompany = useMemo(() => {
    const map = new Map<string, CompanyAgencyConnection>();
    for (const c of connections) {
      const prev = map.get(c.company_tenant_id);
      // prefer a live connection over a closed one for the same company
      if (!prev || describeConnection(prev).tone === "closed") map.set(c.company_tenant_id, c);
    }
    return map;
  }, [connections]);

  const openAgreementModal = async (conn: CompanyAgencyConnection) => {
    setSelectedConn(conn);
    setCounterMode(false);
    setShowRejectBox(false);
    setSignConfirmed(false);
    setModalError(null);
    setLoadingVersions(true);
    try {
      const res = await agencyListAgreementVersions(conn.id);
      setVersions(res.items || []);
    } catch (err: any) {
      setModalError(formatWorkflowApiError(err, "Failed to load agreement history."));
    } finally {
      setLoadingVersions(false);
    }
  };

  const handleSign = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedConn || !signatureName.trim()) {
      setModalError("Enter your authorized legal signature name.");
      return;
    }
    if (!signConfirmed) {
      setModalError("Please check the confirmation box confirming you reviewed the agreement terms.");
      return;
    }
    setSubmitting(true);
    setModalError(null);
    try {
      await agencySignAgreement(selectedConn.id, signatureName.trim());
      setSignatureName("");
      setSignConfirmed(false);
      showToast("Agreement signed successfully!");
      const res = await agencyListAgreementVersions(selectedConn.id);
      setVersions(res.items || []);
      void loadData();
    } catch (err: any) {
      setModalError(formatWorkflowApiError(err, "Failed to sign agreement."));
    } finally {
      setSubmitting(false);
    }
  };

  const handleCounterpropose = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedConn || counterSummary.trim().length < 5) {
      setModalError("Change summary must be at least 5 characters.");
      return;
    }
    setSubmitting(true);
    setModalError(null);
    try {
      await agencyCounterproposeAgreement(selectedConn.id, {
        can_sale: Boolean(selectedConn.permissions?.sale),
        can_rent: Boolean(selectedConn.permissions?.rent),
        can_lease: Boolean(selectedConn.permissions?.lease),
        sharing_scope: selectedConn.sharing_scope === "selected_properties" ? "selected_properties" : "all_eligible",
        commission_terms: {
          sale: {
            structure: "percentage",
            value: Number(counterSalePct || 2),
            payer: "company",
            calculation_basis: "agreed_transaction_value",
            eligibility_conditions: "Verified booking/agreement confirmation",
            trigger_event: "booking_confirmed",
            payment_due_days: 15,
            cancellation_refund_treatment: "Reversible if cancelled before confirmation",
          },
        },
        responsibilities: {},
        termination_notice_days: selectedConn.termination_notice_days || 30,
        change_summary: counterSummary.trim(),
      });
      setCounterMode(false);
      setCounterSummary("");
      showToast("Counterproposal submitted to company.");
      const res = await agencyListAgreementVersions(selectedConn.id);
      setVersions(res.items || []);
      void loadData();
    } catch (err: any) {
      setModalError(formatWorkflowApiError(err, "Failed to submit counterproposal."));
    } finally {
      setSubmitting(false);
    }
  };

  const handleReject = async () => {
    if (!selectedConn || rejectReason.trim().length < 5) {
      setModalError("Provide a rejection reason (min 5 characters).");
      return;
    }
    setSubmitting(true);
    setModalError(null);
    try {
      await agencyRejectConnection(selectedConn.id, rejectReason.trim());
      setSelectedConn(null);
      setRejectReason("");
      showToast("Connection declined.");
      void loadData();
    } catch (err: any) {
      setModalError(formatWorkflowApiError(err, "Failed to decline connection."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="ag-page">
      <PageHeader
        title={<>Company Connections &amp; Agreements</>}
        subtitle="Discover Real Estate Companies, request partnerships, negotiate versioned commission agreements, and sign terms."
        actions={
          <button
            type="button"
            className="agency-btn-secondary"
            onClick={() => void loadData()}
          >
            <RefreshIcon size={14} />
            <span>Refresh</span>
          </button>
        }
      />

      {notice && (
        <div className="agency-login-alert is-success" role="status">
          <CheckCircleIcon size={18} />
          <span>{notice}</span>
        </div>
      )}

      {error && (
        <div className="agency-login-alert">
          <AlertCircleIcon size={18} />
          <span>{error}</span>
        </div>
      )}

      {/* Existing Connections */}
      <div className="agency-card">
        <div className="agency-card-head">
          <div>
            <h2 className="agency-card-title">Your partner companies</h2>
            <p className="agency-card-desc">
              Companies whose listings you can work on, and requests still waiting on someone.
            </p>
          </div>
        </div>

        {loading ? (
          <p style={{ color: "var(--ag-text-muted)", textAlign: "center", padding: "24px 0" }}>Loading partnerships...</p>
        ) : connections.length === 0 ? (
          <div className="agency-empty-state">
            <div className="agency-empty-icon">
              <BuildingIcon size={28} />
            </div>
            <h3>No partner companies yet</h3>
            <p>Find a real estate company below and send a partnership request to start working on their listings.</p>
            <button
              type="button"
              className="agency-btn-action"
              onClick={() => {
                document.getElementById("company-directory-search")?.scrollIntoView({ behavior: "smooth" });
                document.getElementById("company-directory-input")?.focus({ preventScroll: true });
              }}
            >
              <SearchIcon size={15} />
              <span>Find a company</span>
            </button>
          </div>
        ) : (
          <ul className="agency-conn-list">
            {connections.map((c) => {
              const name = c.company_name || `Company #${c.company_tenant_id.slice(0, 6)}`;
              const view = describeConnection(c);
              const verbs = [
                c.permissions?.sale ? "sell" : null,
                c.permissions?.rent ? "rent out" : null,
                c.permissions?.lease ? "lease" : null,
              ].filter(Boolean) as string[];
              const verbText =
                verbs.length === 0
                  ? null
                  : verbs.length === 1
                    ? verbs[0]
                    : `${verbs.slice(0, -1).join(", ")} and ${verbs[verbs.length - 1]}`;
              const scopeText =
                c.sharing_scope === "all_eligible"
                  ? `all of ${name}'s eligible properties`
                  : `the properties ${name} chooses to share`;
              const youCan = view.tone === "active" ? "You can" : view.tone === "closed" ? "You could" : "You'll be able to";

              return (
                <li key={c.id} className={`agency-conn-row tone-${view.tone}`}>
                  <div className="agency-conn-main">
                    <h3 className="agency-conn-name">{name}</h3>
                    <p className="agency-conn-terms">
                      {verbText ? `${youCan} ${verbText} ${scopeText}.` : "No listing permissions agreed yet."}
                    </p>
                    <p className="agency-conn-origin">
                      {c.initiated_by === "company" ? `${name} invited you` : "You sent the request"}
                      {c.activated_at && view.tone === "active"
                        ? `, partners since ${formatIstDateTime(c.activated_at, { includeYear: true }).split(",")[0]}`
                        : ""}
                      {c.expires_at && view.tone === "active"
                        ? `, until ${formatIstDateTime(c.expires_at, { includeYear: true }).split(",")[0]}`
                        : ""}
                    </p>
                  </div>

                  <div className="agency-conn-status">
                    <span className="agency-conn-state">
                      <span className="agency-conn-dot" aria-hidden="true" />
                      {view.label}
                    </span>
                    <span className="agency-conn-next">{view.detail(name)}</span>
                  </div>

                  <div className="agency-conn-actions">
                    {view.tone === "active" && (
                      <Link to="/agency/properties" className="agency-btn-secondary">
                        Browse listings
                      </Link>
                    )}
                    <button
                      type="button"
                      className={view.tone === "yours" ? "agency-btn-action" : "agency-btn-secondary"}
                      onClick={() => void openAgreementModal(c)}
                    >
                      <FileSignatureIcon size={14} />
                      <span>{view.action}</span>
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Discover Companies */}
      <div id="company-directory-search" className="agency-card">
        <div className="agency-card-head">
          <div>
            <h2 className="agency-card-title">Find a company to partner with</h2>
            <p className="agency-card-desc">Real estate companies registered on the platform.</p>
          </div>
          <form onSubmit={handleSearchCompanies} className="agency-conn-search" role="search">
            <div className="agency-req-search">
              <SearchIcon size={15} />
              <input
                id="company-directory-input"
                type="search"
                placeholder="Company name"
                aria-label="Search companies by name"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
            </div>
            <button type="submit" className="agency-btn-secondary" disabled={searching}>
              {searching ? "Searching..." : "Search"}
            </button>
          </form>
        </div>

        {companies.length === 0 ? (
          <p className="agency-conn-empty">
            {searchQuery.trim()
              ? `No company called "${searchQuery.trim()}". Check the spelling or search for part of the name.`
              : "No companies to show yet."}
          </p>
        ) : (
          <ul className="agency-dir-list">
            {companies.map((comp) => {
              const existing = connectionByCompany.get(comp.tenant_id);
              const existingView = existing ? describeConnection(existing) : null;
              const canRequest = !existingView || existingView.tone === "closed";
              return (
                <li key={comp.tenant_id} className="agency-dir-row">
                  <div>
                    <strong className="agency-dir-name">{comp.name}</strong>
                    <span className="agency-dir-industry">{comp.industry}</span>
                  </div>
                  {canRequest ? (
                    <button
                      type="button"
                      className="agency-btn-action"
                      onClick={() => setRequestCompany({ tenant_id: comp.tenant_id, name: comp.name })}
                    >
                      <PlusIcon size={14} />
                      <span>{existingView ? "Request again" : "Request partnership"}</span>
                    </button>
                  ) : (
                    <span className={`agency-conn-state tone-${existingView!.tone}`}>
                      <span className="agency-conn-dot" aria-hidden="true" />
                      {existingView!.tone === "active" ? "Already a partner" : existingView!.label}
                    </span>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Property Owner Collaboration & Mandates */}
      <div className="agency-card">
        <div className="agency-card-head">
          <div>
            <h2 className="agency-card-title">Property Owner Onboarding &amp; Mandates</h2>
            <p className="agency-card-desc">
              Onboard Property Owners to the Owner Portal and link properties via Management Mandates.
            </p>
          </div>
          {isPaidCrmWorkspace && (canManageOwners || canManageMandates) && (
            <div className="ag-row-wrap">
              {canManageOwners && (
                <button
                  type="button"
                  className="agency-btn-secondary"
                  onClick={() => {
                    setOwnerError(null);
                    setOwnerModalOpen(true);
                  }}
                >
                  <PlusIcon size={14} />
                  <span>Onboard Property Owner</span>
                </button>
              )}
              {canManageMandates && (
                <button
                  type="button"
                  className="agency-btn-action"
                  onClick={() => {
                    setMandateError(null);
                    if (!mandatePropertyId && ownProperties[0]?.id) {
                      setMandatePropertyId(ownProperties[0].id);
                    }
                    setMandateModalOpen(true);
                  }}
                >
                  <FileSignatureIcon size={14} />
                  <span>Create Owner Mandate</span>
                </button>
              )}
            </div>
          )}
        </div>

        {!isPaidCrmWorkspace ? (
          <div
            style={{
              padding: "14px 16px",
              borderRadius: 10,
              background: "color-mix(in srgb, var(--ag-accent) 8%, transparent)",
              border: "1px solid color-mix(in srgb, var(--ag-accent) 22%, transparent)",
              fontSize: "0.875rem",
              color: "var(--ag-text-soft)",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: 12,
            }}
          >
            <span>
              Independent Property Owner onboarding and Mandate management are available in Paid Agency Workspaces. In Free Collaboration mode, collaborate directly with Real Estate Companies above.
            </span>
            <Link to="/agency/upgrade" className="agency-btn-action">
              Explore Paid Upgrade
            </Link>
          </div>
        ) : (
          <div className="ag-stack">
            {lastCreatedMandateId && (
              <div
                style={{
                  padding: "12px 16px",
                  borderRadius: 10,
                  background: "color-mix(in srgb, var(--ag-success-solid) 12%, transparent)",
                  border: "1px solid color-mix(in srgb, var(--ag-success-solid) 30%, transparent)",
                  fontSize: "0.8125rem",
                  color: "var(--ag-text-body)",
                }}
              >
                <strong>Owner Portal Mandate Link:</strong> Share this URL so the property owner can sign in at{" "}
                <code>/owner-portal/login</code> and approve Mandate <code>{lastCreatedMandateId}</code>:{" "}
                <div style={{ marginTop: 4, wordBreak: "break-all" }}>
                  <a
                    href={`${window.location.origin}/owner-portal/login?mandateId=${encodeURIComponent(lastCreatedMandateId)}`}
                    target="_blank"
                    rel="noreferrer"
                    className="ag-tone-accent"
                  >
                    {`${window.location.origin}/owner-portal/login?mandateId=${lastCreatedMandateId}`}
                  </a>
                </div>
              </div>
            )}

            {createdOwners.length > 0 && (
              <div className="agency-table-wrap">
                <table className="agency-table">
                  <thead>
                    <tr>
                      <th>Owner Name</th>
                      <th>Email</th>
                      <th>Owner ID</th>
                      <th className="agency-col-actions">Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {createdOwners.map((ow) => (
                      <tr key={ow.id}>
                        <td><strong>{ow.full_name}</strong></td>
                        <td>{ow.email}</td>
                        <td><code>{ow.id}</code></td>
                        <td className="ag-text-right">
                          <button
                            type="button"
                            className="agency-btn-secondary agency-btn-sm"
                            onClick={() => {
                              setMandateOwnerId(ow.id);
                              setMandateError(null);
                              setMandateModalOpen(true);
                            }}
                          >
                            Link Property Mandate
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Request Connection Modal */}
      {requestCompany && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => !submitting && setRequestCompany(null)}>
          <div className="agency-modal" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Connect with {requestCompany.name}</h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setRequestCompany(null)} aria-label="Close">
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSendRequest}>
              <div className="agency-modal-body">
                {modalError && (
                  <div className="agency-login-alert" style={{ marginBottom: 10 }}>
                    <AlertCircleIcon size={16} />
                    <span>{modalError}</span>
                  </div>
                )}
                <div className="agency-form-group">
                  <label>Requested Permissions</label>
                  <div style={{ display: "flex", gap: 16, marginTop: 6 }}>
                    <label className="agency-check">
                      <input type="checkbox" checked={canSale} onChange={(e) => setCanSale(e.target.checked)} /> Sale
                    </label>
                    <label className="agency-check">
                      <input type="checkbox" checked={canRent} onChange={(e) => setCanRent(e.target.checked)} /> Rent
                    </label>
                    <label className="agency-check">
                      <input type="checkbox" checked={canLease} onChange={(e) => setCanLease(e.target.checked)} /> Lease
                    </label>
                  </div>
                </div>
                <div className="agency-form-group">
                  <label>Inventory Scope</label>
                  <select
                    value={sharingScope}
                    onChange={(e) => setSharingScope(e.target.value as "all_eligible" | "selected_properties")}
                    className="agency-form-control"
                  >
                    <option value="all_eligible">All Eligible Properties</option>
                    <option value="selected_properties">Selected Properties Only</option>
                  </select>
                </div>
                {canSale && (
                  <div className="agency-form-group">
                    <label>Proposed Sale Commission (%)</label>
                    <input
                      type="number"
                      step="0.1"
                      value={saleCommissionPct}
                      onChange={(e) => setSaleCommissionPct(e.target.value)}
                      className="agency-form-control"
                    />
                  </div>
                )}
                <div className="agency-form-group">
                  <label>Introduction Notes</label>
                  <textarea
                    rows={3}
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder="Share agency expertise, active cities, or client pipeline summary..."
                    className="agency-form-textarea"
                  />
                </div>
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setRequestCompany(null)}>Cancel</button>
                <button type="submit" className="agency-btn-action" disabled={submitting}>
                  {submitting ? "Sending..." : "Send Connection Request"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Agreement Versions & Signing Modal */}
      {selectedConn && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => !submitting && setSelectedConn(null)}>
          <div className="agency-modal" style={{ maxWidth: 680 }} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Agreement: {selectedConn.company_name || "Company Partnership"}</h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setSelectedConn(null)} aria-label="Close">
                <XIcon size={18} />
              </button>
            </div>
            <div className="agency-modal-body">
              {modalError && (
                <div className="agency-login-alert" style={{ marginBottom: 12 }}>
                  <AlertCircleIcon size={16} />
                  <span>{modalError}</span>
                </div>
              )}

              <div
                style={{
                  padding: "10px 12px",
                  borderRadius: 8,
                  background: "var(--ag-surface-2)",
                  border: "1px solid var(--ag-border-subtle)",
                  fontSize: "0.8rem",
                  marginBottom: 12,
                }}
              >
                <strong>Connection Status:</strong> {selectedConn.status} ·{" "}
                <strong>Sharing Scope:</strong> {selectedConn.sharing_scope === "all_eligible" ? "All Eligible" : "Selected Properties"} ·{" "}
                <strong>Notice Period:</strong> {selectedConn.termination_notice_days || 30} days
              </div>

              {loadingVersions ? (
                <p className="ag-tone-muted">Loading agreement versions...</p>
              ) : versions.length === 0 ? (
                <p className="ag-tone-muted">No agreement versions found.</p>
              ) : (
                <div className="ag-stack">
                  {versions.map((v) => {
                    const displayStatus = resolveConnectionAgreementDisplayStatus(v);
                    const saleTerm = v.commission_terms?.sale;
                    return (
                      <div key={v.id} style={{ padding: 14, borderRadius: 10, background: "var(--ag-surface-2)", border: "1px solid var(--ag-border-subtle)" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8, gap: 8, flexWrap: "wrap" }}>
                          <strong>Version #{v.version_number} ({v.proposed_by_side})</strong>
                          <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                            <span className={`agency-badge ${v.company_signed && v.agency_signed ? "active" : "pending"}`}>{displayStatus}</span>
                            {v.agreement_text && (
                              <button
                                type="button"
                                className="agency-btn-secondary"
                                style={{ padding: "3px 8px", fontSize: "0.72rem" }}
                                onClick={() =>
                                  downloadAgreementTextDocument(
                                    `company-agreement-v${v.version_number}.txt`,
                                    v.agreement_text || ""
                                  )
                                }
                              >
                                Download Agreement
                              </button>
                            )}
                          </div>
                        </div>
                        {v.change_summary && <p style={{ margin: "0 0 8px 0", fontSize: "0.8125rem", color: "var(--ag-text-soft)" }}>{v.change_summary}</p>}
                        {saleTerm && (
                          <div style={{ fontSize: "0.75rem", color: "var(--ag-text-soft)", marginBottom: 6 }}>
                            Sale Commission: {saleTerm.value ?? "N/A"}% ({saleTerm.structure}, payer: {saleTerm.payer})
                          </div>
                        )}
                        {(v.effective_from || v.effective_to) && (
                          <div style={{ fontSize: "0.75rem", color: "var(--ag-text-muted)", marginBottom: 6 }}>
                            Effective: {v.effective_from ? new Date(v.effective_from).toLocaleDateString() : "Immediate"} to{" "}
                            {v.effective_to ? new Date(v.effective_to).toLocaleDateString() : "Ongoing"}
                          </div>
                        )}
                        <div style={{ fontSize: "0.75rem", color: "var(--ag-text-muted)", display: "flex", gap: 16, flexWrap: "wrap" }}>
                          <span>Company Signed: {v.company_signed ? `Yes (${v.company_signature_name})` : "Pending"}</span>
                          <span>Agency Signed: {v.agency_signed ? `Yes (${v.agency_signature_name})` : "Pending"}</span>
                        </div>
                        {v.agreement_text && (
                          <pre
                            style={{
                              margin: "8px 0 0 0",
                              padding: 10,
                              borderRadius: 8,
                              background: "var(--ag-input-bg)",
                              border: "1px solid var(--ag-border-subtle)",
                              color: "var(--ag-text-body)",
                              fontSize: "0.74rem",
                              whiteSpace: "pre-wrap",
                              maxHeight: 150,
                              overflowY: "auto",
                            }}
                          >
                            {v.agreement_text}
                          </pre>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}

              {counterMode ? (
                <form onSubmit={handleCounterpropose} style={{ display: "flex", flexDirection: "column", gap: 10, borderTop: "1px solid var(--ag-border-subtle)", paddingTop: 14, marginTop: 12 }}>
                  <strong>Submit Counterproposal</strong>
                  <input
                    type="number"
                    step="0.1"
                    placeholder="Proposed Sale Commission %"
                    value={counterSalePct}
                    onChange={(e) => setCounterSalePct(e.target.value)}
                    className="agency-form-control"
                  />
                  <textarea
                    rows={2}
                    placeholder="Summary of requested changes (min 5 chars)..."
                    value={counterSummary}
                    onChange={(e) => setCounterSummary(e.target.value)}
                    required
                    className="agency-form-textarea"
                  />
                  <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
                    <button type="button" className="agency-btn-secondary" onClick={() => setCounterMode(false)}>Cancel</button>
                    <button type="submit" className="agency-btn-action" disabled={submitting}>Submit Counterproposal</button>
                  </div>
                </form>
              ) : showRejectBox ? (
                <div style={{ display: "flex", flexDirection: "column", gap: 10, borderTop: "1px solid var(--ag-border-subtle)", paddingTop: 14, marginTop: 12 }}>
                  <input
                    type="text"
                    placeholder="Reason for rejecting connection (min 5 chars)..."
                    value={rejectReason}
                    onChange={(e) => setRejectReason(e.target.value)}
                    className="agency-form-control"
                  />
                  <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
                    <button type="button" className="agency-btn-secondary" onClick={() => setShowRejectBox(false)}>Cancel</button>
                    <button type="button" className="agency-btn-action" style={{ background: "var(--ag-danger-solid)" }} onClick={() => void handleReject()} disabled={submitting}>
                      Confirm Reject
                    </button>
                  </div>
                </div>
              ) : (
                selectedConn.status !== "Active" && selectedConn.status !== "Rejected" && selectedConn.status !== "Terminated" && (
                  <form onSubmit={handleSign} style={{ display: "flex", flexDirection: "column", gap: 10, borderTop: "1px solid var(--ag-border-subtle)", paddingTop: 14, marginTop: 12 }}>
                    <label style={{ display: "flex", alignItems: "flex-start", gap: 8, fontSize: "0.8rem", color: "var(--ag-text-soft)", cursor: "pointer" }}>
                      <input
                        type="checkbox"
                        checked={signConfirmed}
                        onChange={(e) => setSignConfirmed(e.target.checked)}
                        style={{ marginTop: 3 }}
                      />
                      <span>I confirm that the agency has reviewed and accepts the agreement terms and commission schedule above.</span>
                    </label>
                    <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                      <input
                        type="text"
                        placeholder="Type full legal signature name to accept..."
                        value={signatureName}
                        onChange={(e) => setSignatureName(e.target.value)}
                        required
                        style={{ flex: 1, padding: "8px 12px", borderRadius: 8, background: "var(--ag-input-bg)", border: "1px solid var(--ag-border-subtle)", color: "var(--ag-text-body)" }}
                      />
                      <button type="submit" className="agency-btn-action" disabled={submitting || !signConfirmed}>
                        {submitting ? "Signing..." : "Confirm & Sign"}
                      </button>
                    </div>
                  </form>
                )
              )}
            </div>
            <div className="agency-modal-foot">
              {selectedConn.status !== "Active" && selectedConn.status !== "Rejected" && selectedConn.status !== "Terminated" && (
                <>
                  <button type="button" className="agency-btn-secondary" onClick={() => setShowRejectBox(true)}>Reject</button>
                  <button type="button" className="agency-btn-secondary" onClick={() => setCounterMode(true)}>Counterpropose</button>
                </>
              )}
              <button type="button" className="agency-btn-secondary" onClick={() => setSelectedConn(null)}>Close</button>
            </div>
          </div>
        </div>
      )}

      {/* Onboard Property Owner Modal (Paid Agency) */}
      {ownerModalOpen && (
        <div className="agency-modal-backdrop" onClick={() => !ownerBusy && setOwnerModalOpen(false)}>
          <div className="agency-modal" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Onboard Property Owner</h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setOwnerModalOpen(false)} disabled={ownerBusy} aria-label="Close">
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleCreateOwner}>
              <div className="agency-modal-body">
                {ownerError && <div className="agency-login-alert">{ownerError}</div>}
                <div className="agency-form-group">
                  <label>Full Name *</label>
                  <div className="agency-input-wrap">
                    <input
                      type="text"
                      value={ownerFullName}
                      onChange={(e) => setOwnerFullName(e.target.value)}
                      required
                    />
                  </div>
                </div>
                <div className="agency-form-group">
                  <label>Email Address *</label>
                  <div className="agency-input-wrap">
                    <input
                      type="email"
                      value={ownerEmail}
                      onChange={(e) => setOwnerEmail(e.target.value)}
                      required
                    />
                  </div>
                </div>
                <div className="agency-form-group">
                  <label>Phone Number</label>
                  <div className="agency-input-wrap">
                    <input
                      type="text"
                      value={ownerPhone}
                      onChange={(e) => setOwnerPhone(e.target.value)}
                    />
                  </div>
                </div>
                <div className="agency-form-group">
                  <label>Initial Owner Portal Password</label>
                  <div className="agency-input-wrap">
                    <input
                      type="password"
                      placeholder="Set portal login password for owner..."
                      value={ownerPortalPassword}
                      onChange={(e) => setOwnerPortalPassword(e.target.value)}
                    />
                  </div>
                </div>
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setOwnerModalOpen(false)} disabled={ownerBusy}>
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={ownerBusy}>
                  {ownerBusy ? "Onboarding..." : "Create Owner Account"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Create Owner Mandate Modal (Paid Agency) */}
      {mandateModalOpen && (
        <div className="agency-modal-backdrop" onClick={() => !mandateBusy && setMandateModalOpen(false)}>
          <div className="agency-modal" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Create Property Owner Mandate</h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setMandateModalOpen(false)} disabled={mandateBusy} aria-label="Close">
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleCreateMandate}>
              <div className="agency-modal-body">
                {mandateError && <div className="agency-login-alert">{mandateError}</div>}
                <div className="agency-form-group">
                  <label>Property Owner UUID *</label>
                  <div className="agency-input-wrap">
                    <input
                      type="text"
                      placeholder="Paste Property Owner ID..."
                      value={mandateOwnerId}
                      onChange={(e) => setMandateOwnerId(e.target.value)}
                      required
                    />
                  </div>
                </div>
                <div className="agency-form-group">
                  <label>Property to Manage *</label>
                  <div className="agency-input-wrap">
                    <select
                      value={mandatePropertyId}
                      onChange={(e) => setMandatePropertyId(e.target.value)}
                      required
                    >
                      <option value="">-- Select Property --</option>
                      {ownProperties.map((prop) => (
                        <option key={prop.id} value={prop.id}>
                          {prop.name} ({prop.listing_type} · {prop.city || "Location N/A"})
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
                <div className="agency-form-grid-2">
                  <div className="agency-form-group">
                    <label>Fee Type</label>
                    <div className="agency-input-wrap">
                      <select
                        value={mandateFeeType}
                        onChange={(e) => setMandateFeeType(e.target.value as ManagementFeeType)}
                      >
                        <option value="percentage">Percentage (%)</option>
                        <option value="fixed">Fixed Amount</option>
                      </select>
                    </div>
                  </div>
                  <div className="agency-form-group">
                    <label>Fee Value</label>
                    <div className="agency-input-wrap">
                      <input
                        type="number"
                        step="0.1"
                        min="0"
                        value={mandateFeeValue}
                        onChange={(e) => setMandateFeeValue(e.target.value)}
                        required
                      />
                    </div>
                  </div>
                </div>
                <div className="agency-form-group">
                  <label>Collection Authority</label>
                  <div className="agency-input-wrap">
                    <select
                      value={mandateAuthority}
                      onChange={(e) => setMandateAuthority(e.target.value as CollectionAuthority)}
                    >
                      <option value="authorized_collection">Agency Authorized Collection</option>
                      <option value="direct_to_owner">Direct to Owner</option>
                    </select>
                  </div>
                </div>
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setMandateModalOpen(false)} disabled={mandateBusy}>
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={mandateBusy}>
                  {mandateBusy ? "Creating..." : "Create Mandate"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
