import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  previewAgencyInvitation,
  completeAgencyOnboarding,
} from "../../services/agencyCollaborationService";
import { setAgencyAuthSession } from "../../services/agencyAuthService";
import { rateLimitMessage } from "../../utils/rateLimit";
import type { AgencyInvitationPreviewResponse } from "../../types/agency";
import {
  CheckCircleIcon,
  AlertCircleIcon,
  ShieldCheckIcon,
  ChevronRightIcon,
  LockIcon,
  UserIcon,
} from "../../components/common/SupportPortalIcons";
import AgencyAuthAside from "../../components/agency/AgencyAuthAside";
import "./AgencyLogin.css";

export default function AgencyOnboarding() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const tokenParam = searchParams.get("token") || "";

  const [token, setToken] = useState(tokenParam);
  const [preview, setPreview] = useState<AgencyInvitationPreviewResponse | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);

  const [onboardingChoice, setOnboardingChoice] = useState<"free_external" | "paid_tenant">("free_external");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [reraNumber, setReraNumber] = useState("");
  const [city, setCity] = useState("");
  const [stateVal, setStateVal] = useState("");
  const [officeAddress, setOfficeAddress] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitSuccess, setSubmitSuccess] = useState<string | null>(null);

  const loadPreview = async (tok: string) => {
    if (!tok.trim()) return;
    setLoadingPreview(true);
    setPreviewError(null);
    try {
      const data = await previewAgencyInvitation(tok.trim());
      setPreview(data);
    } catch (err: any) {
      setPreview(null);
      setPreviewError(
        rateLimitMessage(err) ||
          err.response?.data?.detail ||
          "Invalid or expired invitation token."
      );
    } finally {
      setLoadingPreview(false);
    }
  };

  useEffect(() => {
    if (tokenParam) {
      void loadPreview(tokenParam);
    }
  }, [tokenParam]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!token.trim()) {
      setSubmitError("Please enter your invitation token.");
      return;
    }
    if (onboardingChoice === "free_external" && (!password || password.length < 12)) {
      setSubmitError("Password must be at least 12 characters long.");
      return;
    }

    setSubmitting(true);
    setSubmitError(null);
    try {
      const res = await completeAgencyOnboarding({
        token: token.trim(),
        onboarding_choice: onboardingChoice,
        password: password || undefined,
        full_name: fullName.trim() || undefined,
        rera_registration_number: reraNumber.trim() || undefined,
        city: city.trim() || undefined,
        state: stateVal.trim() || undefined,
        office_address: officeAddress.trim() || undefined,
      });

      if (res.auth) {
        setAgencyAuthSession(res.auth);
        setSubmitSuccess("Onboarding complete! Redirecting to your Agency Portal...");
        setTimeout(() => {
          navigate("/agency/dashboard", { replace: true });
        }, 1500);
      } else {
        setSubmitSuccess(res.message || "Onboarding complete. You can now sign in.");
      }
    } catch (err: any) {
      setSubmitError(
        rateLimitMessage(err) ||
          err.response?.data?.detail ||
          err.message ||
          "Failed to complete onboarding."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="agency-login-page">
      <AgencyAuthAside />
      <main className="agency-login-main">
      <div className="agency-login-card agency-onboard-card">
        <div className="agency-login-header">
          <div className="agency-brand-badge">
            <ShieldCheckIcon size={28} />
          </div>
          <h1>Agency Onboarding</h1>
          <p>Complete your agency collaboration setup to access shared inventory and submit client proposals.</p>
        </div>

        {submitSuccess && (
          <div className="agency-login-alert is-success" role="status">
            <CheckCircleIcon size={18} />
            <span>{submitSuccess}</span>
          </div>
        )}

        {submitError && (
          <div className="agency-login-alert">
            <AlertCircleIcon size={18} />
            <span>{submitError}</span>
          </div>
        )}

        {!preview && (
          <div className="agency-onboard-token-box">
            <div className="agency-form-group">
              <label htmlFor="onboard-invitation-token">Invitation Token</label>
              <div className="agency-input-wrap agency-input-wrap--plain">
                <input
                  id="onboard-invitation-token"
                  type="text"
                  placeholder="Paste your invitation token here"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                />
              </div>
            </div>
            <button
              type="button"
              className="agency-btn-primary agency-onboard-verify-btn"
              onClick={() => void loadPreview(token)}
              disabled={loadingPreview || !token.trim()}
            >
              {loadingPreview ? "Verifying..." : "Verify Invitation"}
            </button>
            {previewError && (
              <p className="agency-field-error" role="alert">
                {previewError}
              </p>
            )}
          </div>
        )}

        {preview && (
          <div className="agency-invite-summary">
            <div className="agency-invite-summary-head">
              <strong className="agency-invite-company">
                {preview.company_name || "Real Estate Company"}
              </strong>
              <span className="agency-invite-badge">
                Invitation Verified
              </span>
            </div>
            <p className="agency-invite-agency">
              Invited Agency: <strong>{preview.invited_agency_name}</strong>
            </p>
            <div className="agency-invite-perms">
              {preview.proposed_permissions.sale && (
                <span className="agency-invite-perm">
                  ✓ Sale Allowed
                </span>
              )}
              {preview.proposed_permissions.rent && (
                <span className="agency-invite-perm">
                  ✓ Rent Allowed
                </span>
              )}
              {preview.proposed_permissions.lease && (
                <span className="agency-invite-perm">
                  ✓ Lease Allowed
                </span>
              )}
            </div>
          </div>
        )}

        {preview && (
          <form onSubmit={handleSubmit} className="agency-login-form">
            <div className="agency-form-group">
              <label>Onboarding Option</label>
              <div className="agency-choice-grid">
                <button
                  type="button"
                  className={`agency-choice-btn${onboardingChoice === "free_external" ? " active" : ""}`}
                  aria-pressed={onboardingChoice === "free_external"}
                  onClick={() => setOnboardingChoice("free_external")}
                >
                  <strong>Free External</strong>
                  <span className="agency-choice-sub">Direct Collaboration</span>
                </button>
                <button
                  type="button"
                  className={`agency-choice-btn${onboardingChoice === "paid_tenant" ? " active" : ""}`}
                  aria-pressed={onboardingChoice === "paid_tenant"}
                  onClick={() => setOnboardingChoice("paid_tenant")}
                >
                  <strong>Paid Workspace</strong>
                  <span className="agency-choice-sub">Full CRM Workspace</span>
                </button>
              </div>
            </div>

            <div className="agency-form-group">
              <label htmlFor="onboard-full-name">Full Name</label>
              <div className="agency-input-wrap">
                <UserIcon size={18} className="agency-input-icon" />
                <input
                  id="onboard-full-name"
                  type="text"
                  placeholder="Your full name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                />
              </div>
            </div>

            {onboardingChoice === "free_external" && (
              <div className="agency-form-group">
                <label htmlFor="onboard-password">Set Portal Password (min 12 characters)</label>
                <div className="agency-input-wrap">
                  <LockIcon size={18} className="agency-input-icon" />
                  <input
                    id="onboard-password"
                    type="password"
                    placeholder="••••••••••••"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                    minLength={12}
                  />
                </div>
              </div>
            )}

            <div className="agency-onboard-row-2">
              <div className="agency-form-group">
                <label htmlFor="onboard-city">City</label>
                <div className="agency-input-wrap agency-input-wrap--plain">
                  <input
                    id="onboard-city"
                    type="text"
                    placeholder="e.g. Mumbai"
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                  />
                </div>
              </div>
              <div className="agency-form-group">
                <label htmlFor="onboard-state">State</label>
                <div className="agency-input-wrap agency-input-wrap--plain">
                  <input
                    id="onboard-state"
                    type="text"
                    placeholder="e.g. Maharashtra"
                    value={stateVal}
                    onChange={(e) => setStateVal(e.target.value)}
                  />
                </div>
              </div>
            </div>

            <div className="agency-form-group">
              <label htmlFor="onboard-rera">RERA Registration Number (Optional)</label>
              <div className="agency-input-wrap agency-input-wrap--plain">
                <input
                  id="onboard-rera"
                  type="text"
                  placeholder="e.g. PRM/KA/RERA/..."
                  value={reraNumber}
                  onChange={(e) => setReraNumber(e.target.value)}
                />
              </div>
            </div>

            <div className="agency-form-group">
              <label htmlFor="onboard-office-address">Office Address (Optional)</label>
              <div className="agency-input-wrap agency-input-wrap--plain">
                <textarea
                  id="onboard-office-address"
                  placeholder="Physical office address"
                  value={officeAddress}
                  onChange={(e) => setOfficeAddress(e.target.value)}
                  rows={2}
                />
              </div>
            </div>

            <button
              type="submit"
              className="agency-btn-primary"
              disabled={submitting}
            >
              {submitting ? "Completing setup..." : "Activate Agency Account"}
              <ChevronRightIcon size={16} />
            </button>
          </form>
        )}

        <div className="agency-login-footer">
          <p>
            Already have an active agency account?{" "}
            <Link to="/agency/login">Sign in here</Link>
          </p>
        </div>
      </div>
      </main>
    </div>
  );
}
