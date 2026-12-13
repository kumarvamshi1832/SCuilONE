import { useState, useEffect } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { getTenantDetails } from "../../services/dashboardService";
import { getUsers } from "../../services/userService";
import {
  getCompanyDetails,
  removeCompanyLogo,
  updateCompanyDetails,
  uploadCompanyLogo,
} from "../../services/companyService";
import { readStoredUser, getUserRoleName } from "../../utils/industryAccess";
import { normalizeRoleKey } from "../../utils/authRouting";
import { getIndustryDisplayName, normalizeIndustry } from "../../utils/industryUtils";
import { CompanyDetails, TenantDetails } from "../../types/dashboard";
import { User } from "../../types/user";
import "./CompanyProfile.css";

interface CompanyForm {
  name: string;
  city: string;
  state: string;
  country: string;
  address: string;
}

const EMPTY_FORM: CompanyForm = { name: "", city: "", state: "", country: "", address: "" };

/** Keep the cached session copy in step so the rest of the app shows the saved company name and logo. */
function syncStoredTenant(saved: CompanyDetails) {
  const patch = {
    name: saved.name,
    city: saved.city,
    state: saved.state,
    country: saved.country,
    address: saved.address,
    logo_url: saved.logo_url ?? null,
  };
  for (const storage of [sessionStorage, localStorage]) {
    try {
      const tenantRaw = storage.getItem("tenant");
      if (tenantRaw) storage.setItem("tenant", JSON.stringify({ ...JSON.parse(tenantRaw), ...patch }));
      const userRaw = storage.getItem("user");
      if (userRaw) {
        const user = JSON.parse(userRaw);
        if (user?.tenant && typeof user.tenant === "object") {
          storage.setItem("user", JSON.stringify({ ...user, tenant: { ...user.tenant, ...patch } }));
        }
      }
    } catch {}
  }
  window.dispatchEvent(new Event("crm:tenant-updated"));
}

/** Empty values show muted "Not added yet" text; editors also get an "Add" link that opens edit mode. */
function EmptyFieldValue({ onAdd }: { onAdd?: () => void }) {
  return (
    <div className="company-field-empty">
      <span className="company-field-empty-text">Not added yet</span>
      {onAdd && (
        <button type="button" className="company-field-add-link" onClick={onAdd}>
          Add
        </button>
      )}
    </div>
  );
}

export default function CompanyProfile() {
  const navigate = useNavigate();
  const { industry: routeIndustry } = useParams();

  const [tenant, setTenant] = useState<TenantDetails | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [company, setCompany] = useState<CompanyDetails | null>(null);
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState<CompanyForm>(EMPTY_FORM);
  const [nameError, setNameError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [logoUploading, setLogoUploading] = useState(false);
  const [logoError, setLogoError] = useState<string | null>(null);
  const [logoLoadFailed, setLogoLoadFailed] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  // Only the Tenant Owner and Tenant Admin may edit. The server checks the role again on save.
  const canEdit = ["TENANT_OWNER", "TENANT_ADMIN"].includes(normalizeRoleKey(getUserRoleName(readStoredUser())));

  useEffect(() => {
    let isMounted = true;

    async function loadData() {
      try {
        setLoading(true);
        const [tenantData, usersData, companyData] = await Promise.allSettled([
          getTenantDetails(),
          getUsers(),
          getCompanyDetails(),
        ]);

        if (isMounted) {
          if (companyData.status === "fulfilled") {
            setCompany(companyData.value);
          }
          if (tenantData.status === "fulfilled") {
            setTenant(tenantData.value);
          }
          if (usersData.status === "fulfilled" && Array.isArray(usersData.value)) {
            setUsers(usersData.value);
          }
        }
      } catch {
        // Silently handle error, safe fallbacks are used
      } finally {
        if (isMounted) {
          setLoading(false);
        }
      }
    }

    void loadData();

    return () => {
      isMounted = false;
    };
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 3500);
    return () => window.clearTimeout(timer);
  }, [toast]);

  // Compute base path for Back to Dashboard
  const activeIndustry = routeIndustry || tenant?.industry || "real-estate";
  const normalizedIndustry = normalizeIndustry(activeIndustry);
  const basePath = `/${normalizedIndustry}`;

  // 1. Company Name
  const companyName = (() => {
    if (company?.name && company.name.trim()) {
      return company.name.trim();
    }
    if (tenant?.name && tenant.name.trim() && tenant.name !== "Unknown") {
      return tenant.name.trim();
    }
    try {
      const stored = sessionStorage.getItem("tenant");
      if (stored) {
        const parsed = JSON.parse(stored);
        if (parsed?.name && typeof parsed.name === "string" && parsed.name.trim()) {
          return parsed.name.trim();
        }
        if (parsed?.company_name && typeof parsed.company_name === "string" && parsed.company_name.trim()) {
          return parsed.company_name.trim();
        }
      }
    } catch {}
    try {
      const storedUser = sessionStorage.getItem("user");
      if (storedUser) {
        const parsedUser = JSON.parse(storedUser);
        if (parsedUser?.tenant?.name && typeof parsedUser.tenant.name === "string" && parsedUser.tenant.name.trim()) {
          return parsedUser.tenant.name.trim();
        }
        if (parsedUser?.company && typeof parsedUser.company === "string" && parsedUser.company.trim()) {
          return parsedUser.company.trim();
        }
      }
    } catch {}
    return "Not available";
  })();

  // 2. Industry Name
  const industryName = (() => {
    let raw = tenant?.industry;
    if (!raw) {
      try {
        const stored = sessionStorage.getItem("tenant");
        if (stored) {
          const parsed = JSON.parse(stored);
          if (parsed?.industry && typeof parsed.industry === "string") {
            raw = parsed.industry;
          }
        }
      } catch {}
    }
    if (!raw && routeIndustry) {
      raw = routeIndustry;
    }
    if (!raw) {
      try {
        const storedUser = sessionStorage.getItem("user");
        if (storedUser) {
          const parsedUser = JSON.parse(storedUser);
          if (parsedUser?.tenant?.industry && typeof parsedUser.tenant.industry === "string") {
            raw = parsedUser.tenant.industry;
          } else if (parsedUser?.industry && typeof parsedUser.industry === "string") {
            raw = parsedUser.industry;
          }
        }
      } catch {}
    }
    if (raw && typeof raw === "string" && raw.trim()) {
      const display = getIndustryDisplayName(raw.trim());
      if (display) return display;
    }
    return "Not available";
  })();

  // 3. Location fields (City, State, Country, Address). The server record wins; the cached session
  // values are only a fallback when the record could not be loaded. Empty stays empty.
  const { city, state, country, address, location } = (() => {
    const pick = (key: "city" | "state" | "country" | "address"): string => {
      if (company) return (company[key] || "").trim();
      const sources: unknown[] = [tenant];
      try {
        sources.push(JSON.parse(sessionStorage.getItem("tenant") || "null"));
      } catch {}
      try {
        sources.push(JSON.parse(sessionStorage.getItem("user") || "null")?.tenant);
      } catch {}
      for (const source of sources) {
        const value = (source as Record<string, unknown> | null)?.[key];
        if (typeof value === "string" && value.trim()) return value.trim();
      }
      return "";
    };

    const c = pick("city");
    const s = pick("state");
    return {
      city: c,
      state: s,
      country: pick("country"),
      address: pick("address"),
      location: [c, s].filter(Boolean).join(", "),
    };
  })();

  // 4. Tenant Owner
  const { ownerName, ownerEmail, ownerRole } = (() => {
    // Check users array for Tenant Owner
    const ownerUser = users.find((u) => {
      const r = String(u.role || "").toUpperCase();
      return r === "TENANT OWNER" || r === "TENANT_OWNER" || r.includes("OWNER");
    });

    if (ownerUser) {
      return {
        ownerName: ownerUser.full_name?.trim() || "Not available",
        ownerEmail: ownerUser.email?.trim() || "Not available",
        ownerRole: ownerUser.role?.trim() || "Tenant Owner",
      };
    }

    // Check if current authenticated user is Tenant Owner
    try {
      const storedUser = sessionStorage.getItem("user");
      if (storedUser) {
        const parsed = JSON.parse(storedUser);
        const r = String(parsed?.role?.name || parsed?.role || "").toUpperCase();
        if (r === "TENANT OWNER" || r === "TENANT_OWNER" || r.includes("OWNER")) {
          return {
            ownerName: (parsed.full_name || parsed.name || "").trim() || "Not available",
            ownerEmail: (parsed.email || "").trim() || "Not available",
            ownerRole: (parsed?.role?.name || parsed?.role || "Tenant Owner").trim(),
          };
        }
      }
    } catch {}

    // Check tenant record itself
    const anyTenant = tenant as any;
    if (anyTenant) {
      const name = anyTenant.owner_name || anyTenant.tenant_owner || anyTenant.owner?.full_name;
      if (name && typeof name === "string" && name.trim()) {
        return {
          ownerName: name.trim(),
          ownerEmail: anyTenant.owner_email || anyTenant.owner?.email || "Not available",
          ownerRole: "Tenant Owner",
        };
      }
    }

    return {
      ownerName: "Not available",
      ownerEmail: "Not available",
      ownerRole: "Not available",
    };
  })();

  const startEditing = () => {
    setForm({ name: companyName === "Not available" ? "" : companyName, city, state, country, address });
    setNameError(null);
    setSaveError(null);
    setEditing(true);
  };

  const cancelEditing = () => {
    if (saving) return;
    setEditing(false);
    setNameError(null);
    setSaveError(null);
  };

  const setField = (key: keyof CompanyForm) => (event: { target: { value: string } }) => {
    setForm((prev) => ({ ...prev, [key]: event.target.value }));
    if (key === "name") setNameError(null);
    setSaveError(null);
  };

  const companyLogoUrl = company?.logo_url ?? tenant?.logo_url ?? null;

  useEffect(() => {
    setLogoLoadFailed(false);
  }, [companyLogoUrl]);

  const handleLogoUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;

    setLogoUploading(true);
    setLogoError(null);
    try {
      const saved = await uploadCompanyLogo(file);
      setCompany(saved);
      setTenant((prev) =>
        prev
          ? { ...prev, name: saved.name, logo_url: saved.logo_url ?? null }
          : { id: saved.id, name: saved.name, industry: saved.industry, logo_url: saved.logo_url ?? null }
      );
      setLogoLoadFailed(false);
      syncStoredTenant(saved);
      setToast("Company logo updated successfully.");
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setLogoError(typeof detail === "string" ? detail : "Could not upload company logo.");
    } finally {
      setLogoUploading(false);
    }
  };

  const handleRemoveLogo = async () => {
    setLogoUploading(true);
    setLogoError(null);
    try {
      const saved = await removeCompanyLogo();
      setCompany(saved);
      setTenant((prev) => (prev ? { ...prev, logo_url: null } : prev));
      syncStoredTenant(saved);
      setToast("Company logo removed.");
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setLogoError(typeof detail === "string" ? detail : "Could not remove company logo.");
    } finally {
      setLogoUploading(false);
    }
  };

  const saveCompany = async () => {
    const name = form.name.trim();
    if (name.length < 2) {
      setNameError("Company name is required.");
      return;
    }
    setSaving(true);
    setSaveError(null);
    try {
      const saved = await updateCompanyDetails({
        name,
        city: form.city.trim() || null,
        state: form.state.trim() || null,
        country: form.country.trim() || null,
        address: form.address.trim() || null,
      });
      setCompany(saved);
      setTenant((prev) => (prev ? { ...prev, name: saved.name } : prev));
      syncStoredTenant(saved);
      setEditing(false);
      setToast("Company details updated successfully.");
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      const message =
        typeof detail === "string"
          ? detail
          : Array.isArray(detail) && typeof detail[0]?.msg === "string"
            ? String(detail[0].msg).replace(/^Value error, /, "")
            : "Could not save company details. Please try again.";
      if (err?.response?.status === 422 || err?.response?.status === 409) setNameError(message);
      else setSaveError(message);
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="company-profile-page">
        <div className="profile-card profile-message">Loading company details...</div>
      </div>
    );
  }

  return (
    <div className="company-profile-page">
      {/* Header section */}
      <div className="company-page-heading">
        <div className="company-heading-text">
          <span className="profile-eyebrow">COMPANY PROFILE</span>
          <h1>Company Details</h1>
          <p>View your company information and tenant details.</p>
        </div>

        <div className="company-heading-actions">
        {canEdit && !editing && (
          <button
            type="button"
            className="profile-primary-button company-edit-btn"
            onClick={startEditing}
          >
            <svg
              width="15"
              height="15"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
              style={{ marginRight: 6 }}
              aria-hidden="true"
            >
              <path d="M12 20h9" />
              <path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" />
            </svg>
            Edit Details
          </button>
        )}
        <button
          type="button"
          className="profile-secondary-button company-back-btn"
          onClick={() => navigate(`${basePath}/dashboard`)}
          title="Back to Dashboard"
          aria-label="Back to Dashboard"
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
            style={{ marginRight: 6 }}
            aria-hidden="true"
          >
            <line x1="19" y1="12" x2="5" y2="12" />
            <polyline points="12 19 5 12 12 5" />
          </svg>
          Back to Dashboard
        </button>
        </div>
      </div>

      {/* Company identity card */}
      <section className="profile-card profile-summary-card company-summary-card">
        <div className="profile-identity">
          <div className="company-avatar-wrapper">
            {companyLogoUrl && !logoLoadFailed ? (
              <img
                src={companyLogoUrl}
                alt={`${companyName} logo`}
                className="company-logo-img"
                onError={() => setLogoLoadFailed(true)}
              />
            ) : (
              <svg
                className="company-avatar-icon"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <rect x="4" y="2" width="16" height="20" rx="2" ry="2" />
                <path d="M9 22v-4h6v4" />
                <path d="M8 6h.01" />
                <path d="M16 6h.01" />
                <path d="M8 10h.01" />
                <path d="M16 10h.01" />
                <path d="M8 14h.01" />
                <path d="M16 14h.01" />
              </svg>
            )}
          </div>

          <div className="profile-identity-details">
            <h2>{companyName}</h2>

            <div className="company-location-row">
              <svg
                className="company-location-icon"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" />
                <circle cx="12" cy="10" r="3" />
              </svg>
              {location ? (
                <span>{location}</span>
              ) : (
                <span className="company-field-empty-text">Not added yet</span>
              )}
            </div>

            <div className="profile-badges">
              <span className="profile-role-badge">
                {industryName}
              </span>
              <span className="profile-status-badge is-active">
                <span className="profile-status-dot" />
                Active Organization
              </span>
            </div>

            <small className="profile-photo-hint">
              Verified tenant organization on SCuilONE Multi-Tenant Platform
            </small>

            {canEdit && (
              <div className="company-logo-controls">
                <label className="company-logo-upload-btn">
                  {logoUploading
                    ? "Uploading Logo..."
                    : companyLogoUrl
                    ? "Change Company Logo"
                    : "Upload Company Logo"}
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    style={{ display: "none" }}
                    disabled={logoUploading}
                    onChange={(e) => void handleLogoUpload(e)}
                  />
                </label>
                {companyLogoUrl && (
                  <button
                    type="button"
                    className="company-logo-remove-btn"
                    onClick={() => void handleRemoveLogo()}
                    disabled={logoUploading}
                  >
                    Remove Logo
                  </button>
                )}
                {logoError && (
                  <span className="company-field-error" role="alert">
                    {logoError}
                  </span>
                )}
              </div>
            )}
          </div>
        </div>
      </section>

      {/* Company information section */}
      <section className="profile-card profile-details-card company-details-card">
        <div className="profile-section-heading">
          <div>
            <h2>Company Information</h2>
            <p>General details and registered location of your tenant organization.</p>
          </div>
        </div>

        <div className="profile-fields-grid">
          <div className="profile-field">
            <label htmlFor="company_name">
              Company Name{editing && <span className="company-required" aria-hidden="true"> *</span>}
            </label>
            <input
              id="company_name"
              value={editing ? form.name : companyName}
              onChange={setField("name")}
              disabled={!editing}
              readOnly={!editing}
              maxLength={150}
              required={editing}
              aria-invalid={editing && !!nameError}
              aria-describedby={nameError ? "company_name_error" : undefined}
              className={editing && nameError ? "has-error" : undefined}
            />
            {editing && nameError && (
              <span id="company_name_error" className="company-field-error" role="alert">
                {nameError}
              </span>
            )}
          </div>

          <div className="profile-field">
            <label htmlFor="company_industry">Industry</label>
            <input
              id="company_industry"
              value={industryName}
              disabled
              readOnly
            />
          </div>

          {(
            [
              { key: "city", id: "company_city", label: "City", value: city, max: 100 },
              { key: "state", id: "company_state", label: "State", value: state, max: 100 },
              { key: "country", id: "company_country", label: "Country", value: country, max: 100 },
              { key: "address", id: "company_address", label: "Company Address", value: address, max: 500 },
            ] as const
          ).map((field) => (
            <div className="profile-field" key={field.key}>
              <label htmlFor={field.id}>{field.label}</label>
              {editing ? (
                <input
                  id={field.id}
                  value={form[field.key]}
                  onChange={setField(field.key)}
                  maxLength={field.max}
                  disabled={saving}
                />
              ) : field.value ? (
                <input id={field.id} value={field.value} disabled readOnly />
              ) : (
                <EmptyFieldValue onAdd={canEdit ? startEditing : undefined} />
              )}
            </div>
          ))}
        </div>

        {editing && (
          <div className="company-form-actions">
            {saveError && (
              <span className="company-field-error company-save-error" role="alert">
                {saveError}
              </span>
            )}
            <button
              type="button"
              className="profile-secondary-button"
              onClick={cancelEditing}
              disabled={saving}
            >
              Cancel
            </button>
            <button
              type="button"
              className="profile-primary-button"
              onClick={() => void saveCompany()}
              disabled={saving}
            >
              {saving ? "Saving..." : "Save"}
            </button>
          </div>
        )}

        {/* Tenant owner section */}
        <div className="profile-section-heading company-owner-heading">
          <div>
            <h2>Tenant Owner</h2>
            <p>Primary administrator and account owner for this tenant organization.</p>
          </div>
        </div>

        <div className="profile-fields-grid">
          <div className="profile-field">
            <label htmlFor="owner_name">Owner Full Name</label>
            <input
              id="owner_name"
              value={ownerName}
              disabled
              readOnly
            />
          </div>

          <div className="profile-field">
            <label htmlFor="owner_email">Owner Email</label>
            <input
              id="owner_email"
              value={ownerEmail}
              disabled
              readOnly
            />
          </div>

          <div className="profile-field">
            <label htmlFor="owner_role">Owner Role</label>
            <input
              id="owner_role"
              value={ownerRole}
              disabled
              readOnly
            />
          </div>
        </div>
      </section>

      {toast && (
        <div className="company-toast" role="status" aria-live="polite">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <polyline points="20 6 9 17 4 12" />
          </svg>
          {toast}
        </div>
      )}
    </div>
  );
}
