import { FormEvent, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTheme } from "../../context/ThemeContext";
import {
  changeTemporaryPassword,
  fetchCurrentAuthUser,
  logoutUserSession,
} from "../../services/authService";
import { invalidateVerifiedSessionCache, verifyExistingSession } from "../../services/authSession";
import "./AcceptInvitation.css";

type GateState =
  | { status: "checking" }
  | { status: "no-session" }
  | { status: "error"; message: string }
  | { status: "ready" };

function hasCrmToken(): boolean {
  return Boolean(
    sessionStorage.getItem("access_token") || localStorage.getItem("access_token")
  );
}

/**
 * Forced first-login password change for a CRM user whose account is flagged
 * must_change_password (POST /api/v1/auth/change-temporary-password).
 *
 * The page is only usable with a signed-in CRM session. After a successful change the
 * backend revokes every refresh session, so the user is signed out and asked to log in
 * again with the new password; no session is kept alive past the change.
 */
export default function ChangeTemporaryPassword() {
  const navigate = useNavigate();
  const { theme, toggleTheme } = useTheme();

  const [gate, setGate] = useState<GateState>(
    hasCrmToken() ? { status: "checking" } : { status: "no-session" }
  );
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showCurrent, setShowCurrent] = useState(false);
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!hasCrmToken()) {
      setGate({ status: "no-session" });
      return;
    }
    let active = true;
    fetchCurrentAuthUser()
      .then(async (me) => {
        if (!active) return;
        if (me.user?.must_change_password) {
          setGate({ status: "ready" });
          return;
        }
        // Nothing to change: continue into the workspace the session belongs to.
        const result = await verifyExistingSession({ force: true });
        if (!active) return;
        if (result.status === "authenticated") {
          navigate(result.session.destination, { replace: true });
        } else {
          setGate({ status: "no-session" });
        }
      })
      .catch((err: unknown) => {
        if (!active) return;
        const status = (err as { response?: { status?: number } })?.response?.status;
        if (status === 401) {
          setGate({ status: "no-session" });
        } else if (status === 403) {
          setGate({
            status: "error",
            message: "You do not have access to this page. Contact your administrator.",
          });
        } else {
          setGate({
            status: "error",
            message: "Unable to verify your session right now. Please try again.",
          });
        }
      });
    return () => {
      active = false;
    };
  }, [navigate]);

  // Same rules the backend enforces (app/core/password_policy.py).
  const rules = useMemo(
    () => ({
      minLength: newPassword.length >= 15,
      hasUpper: /[A-Z]/.test(newPassword),
      hasLower: /[a-z]/.test(newPassword),
      hasNumber: /[0-9]/.test(newPassword),
      hasSpecial: /[!-/:-@[-`{-~]/.test(newPassword),
      passwordsMatch: Boolean(newPassword && confirmPassword && newPassword === confirmPassword),
      differsFromCurrent: Boolean(newPassword && newPassword !== currentPassword),
    }),
    [newPassword, confirmPassword, currentPassword]
  );

  const allRulesSatisfied =
    Boolean(currentPassword) &&
    rules.minLength &&
    rules.hasUpper &&
    rules.hasLower &&
    rules.hasNumber &&
    rules.hasSpecial &&
    rules.passwordsMatch &&
    rules.differsFromCurrent;

  const ruleItems: Array<{ key: string; met: boolean; label: string }> = [
    { key: "len", met: rules.minLength, label: "At least 15 characters" },
    { key: "up", met: rules.hasUpper, label: "One uppercase letter" },
    { key: "low", met: rules.hasLower, label: "One lowercase letter" },
    { key: "num", met: rules.hasNumber, label: "At least one number" },
    { key: "spec", met: rules.hasSpecial, label: "One special character" },
    { key: "diff", met: rules.differsFromCurrent, label: "Different from the temporary password" },
    { key: "match", met: rules.passwordsMatch, label: "Passwords match" },
  ];

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (submitting) return;
    setFormError(null);

    if (!currentPassword) {
      setFormError("Enter your current temporary password.");
      return;
    }
    if (!allRulesSatisfied) {
      setFormError("Your new password does not meet all of the requirements below.");
      return;
    }

    try {
      setSubmitting(true);
      await changeTemporaryPassword({
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
    } catch (err) {
      const apiError = err as { message?: string; status?: number };
      if (apiError.status === 401) {
        setFormError("Your session has expired. Please sign in again.");
      } else if (apiError.status === 403) {
        setFormError(apiError.message || "You are not allowed to change this password.");
      } else if (apiError.status === 429) {
        setFormError("Too many attempts. Please wait a minute and try again.");
      } else {
        setFormError(apiError.message || "Unable to change your password. Please try again.");
      }
      setSubmitting(false);
      return;
    }

    // The backend revoked all refresh sessions: end this session and sign in fresh.
    setCurrentPassword("");
    setNewPassword("");
    setConfirmPassword("");
    invalidateVerifiedSessionCache();
    try {
      await logoutUserSession();
    } finally {
      navigate("/login", {
        replace: true,
        state: {
          message: "Password changed successfully. Please sign in with your new password.",
        },
      });
    }
  };

  const renderReveal = (shown: boolean, toggle: () => void, label: string) => (
    <button
      type="button"
      className="auth-input-reveal-btn"
      onClick={toggle}
      aria-label={shown ? `Hide ${label}` : `Show ${label}`}
    >
      {shown ? (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24" />
          <line x1="1" y1="1" x2="23" y2="23" />
        </svg>
      ) : (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
          <circle cx="12" cy="12" r="3" />
        </svg>
      )}
    </button>
  );

  return (
    <div className={`auth-setup-wrapper ${theme}`}>
      <button
        className="auth-theme-toggle"
        onClick={toggleTheme}
        aria-label="Toggle theme"
        type="button"
      >
        {theme === "light" ? (
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
          </svg>
        ) : (
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="12" cy="12" r="5" />
            <line x1="12" y1="1" x2="12" y2="3" />
            <line x1="12" y1="21" x2="12" y2="23" />
            <line x1="4.22" y1="4.22" x2="5.64" y2="5.64" />
            <line x1="18.36" y1="18.36" x2="19.78" y2="19.78" />
            <line x1="1" y1="12" x2="3" y2="12" />
            <line x1="21" y1="12" x2="23" y2="12" />
            <line x1="4.22" y1="19.78" x2="5.64" y2="18.36" />
            <line x1="18.36" y1="5.64" x2="19.78" y2="4.22" />
          </svg>
        )}
      </button>

      <div className="auth-setup-card">
        <div className="auth-brand-row">
          <div className="auth-logo-badge" aria-hidden="true">S</div>
          <div>
            <h1 className="auth-brand-title">SCuilONE</h1>
          </div>
          <span className="auth-brand-tag">CRM</span>
        </div>

        {gate.status === "checking" && (
          <div style={{ textAlign: "center", padding: "40px 10px" }} role="status" aria-live="polite">
            <svg
              className="auth-spinner"
              viewBox="0 0 24 24"
              fill="none"
              style={{ width: "32px", height: "32px", color: "var(--auth-color-primary)", margin: "0 auto 16px" }}
            >
              <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" strokeDasharray="32" strokeLinecap="round" />
            </svg>
            <p style={{ margin: 0, color: "var(--auth-text-muted)", fontSize: "14px" }}>
              Checking your account...
            </p>
          </div>
        )}

        {gate.status === "no-session" && (
          <div>
            <div className="auth-alert-box error" style={{ padding: "16px", marginBottom: "20px" }} role="alert">
              <span>Your session has expired or is missing. Please sign in again to change your password.</span>
            </div>
            <Link to="/login" className="auth-submit-btn" style={{ textDecoration: "none" }}>
              Go to Login
            </Link>
          </div>
        )}

        {gate.status === "error" && (
          <div>
            <div className="auth-alert-box error" style={{ padding: "16px", marginBottom: "20px" }} role="alert">
              <span>{gate.message}</span>
            </div>
            <Link to="/login" className="auth-submit-btn" style={{ textDecoration: "none" }}>
              Go to Login
            </Link>
          </div>
        )}

        {gate.status === "ready" && (
          <>
            <h2 className="auth-card-title">Change Your Temporary Password</h2>
            <p className="auth-card-subtext">
              For your security you must replace the temporary password before using your workspace.
              You will be asked to sign in again afterwards.
            </p>

            {formError && (
              <div className="auth-alert-box error" role="alert">
                <span>{formError}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} noValidate>
              <div className="auth-form-group">
                <label className="auth-form-label" htmlFor="temp-current-password">
                  Current Temporary Password
                </label>
                <div className="auth-input-container">
                  <input
                    id="temp-current-password"
                    type={showCurrent ? "text" : "password"}
                    className="auth-input"
                    value={currentPassword}
                    onChange={(e) => {
                      setCurrentPassword(e.target.value);
                      setFormError(null);
                    }}
                    disabled={submitting}
                    autoComplete="current-password"
                    maxLength={128}
                    required
                  />
                  {renderReveal(showCurrent, () => setShowCurrent((v) => !v), "current password")}
                </div>
              </div>

              <div className="auth-form-group">
                <label className="auth-form-label" htmlFor="temp-new-password">
                  New Password
                </label>
                <div className="auth-input-container">
                  <input
                    id="temp-new-password"
                    type={showNew ? "text" : "password"}
                    className="auth-input"
                    value={newPassword}
                    onChange={(e) => {
                      setNewPassword(e.target.value);
                      setFormError(null);
                    }}
                    disabled={submitting}
                    autoComplete="new-password"
                    maxLength={128}
                    required
                  />
                  {renderReveal(showNew, () => setShowNew((v) => !v), "new password")}
                </div>
              </div>

              <div className="auth-form-group">
                <label className="auth-form-label" htmlFor="temp-confirm-password">
                  Confirm New Password
                </label>
                <div className="auth-input-container">
                  <input
                    id="temp-confirm-password"
                    type={showConfirm ? "text" : "password"}
                    className="auth-input"
                    value={confirmPassword}
                    onChange={(e) => {
                      setConfirmPassword(e.target.value);
                      setFormError(null);
                    }}
                    disabled={submitting}
                    autoComplete="new-password"
                    maxLength={128}
                    required
                  />
                  {renderReveal(showConfirm, () => setShowConfirm((v) => !v), "confirmation")}
                </div>
              </div>

              <div className="auth-req-box">
                <div className="auth-req-title">Password Requirements:</div>
                <ul className="auth-req-list">
                  {ruleItems.map((item) => (
                    <li key={item.key} className={`auth-req-item ${item.met ? "met" : ""}`}>
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true">
                        {item.met ? (
                          <polyline points="20 6 9 17 4 12" />
                        ) : (
                          <circle cx="12" cy="12" r="4" fill="currentColor" />
                        )}
                      </svg>
                      <span>{item.label}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <button
                type="submit"
                className="auth-submit-btn"
                disabled={submitting || !allRulesSatisfied}
              >
                {submitting ? <span>Changing Password...</span> : <span>Change Password</span>}
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
