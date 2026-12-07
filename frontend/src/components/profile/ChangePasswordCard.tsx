import { useMemo, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { changeMyPassword } from "../../services/profileService";
import { signOutAndRedirect } from "../../services/authSession";
import { extractApiError } from "../../utils/agencyWorkflowUtils";

/**
 * Backend password policy (app/core/password_policy.py), mirrored here ONLY as live hints. The server remains the
 * authority: it also rejects common passwords, sequential/repeated characters and passwords containing the user's
 * own details, and its message is shown verbatim when it rejects a password.
 */
const MIN_LENGTH = 15;
const MAX_LENGTH = 128;

interface Rule {
  label: string;
  test: (value: string) => boolean;
}

const RULES: Rule[] = [
  { label: `At least ${MIN_LENGTH} characters`, test: (v) => v.length >= MIN_LENGTH && v.length <= MAX_LENGTH },
  { label: "An uppercase letter", test: (v) => /[A-Z]/.test(v) },
  { label: "A lowercase letter", test: (v) => /[a-z]/.test(v) },
  { label: "A number", test: (v) => /[0-9]/.test(v) },
  { label: "A special character", test: (v) => /[!-/:-@[-`{-~]/.test(v) },
];

/** FastAPI/Pydantic prefixes model-validator failures with "Value error, " - drop it for display. */
const cleanServerMessage = (message: string): string => message.replace(/^Value error,\s*/i, "");

export default function ChangePasswordCard() {
  const navigate = useNavigate();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [successMessage, setSuccessMessage] = useState("");

  const ruleResults = useMemo(() => RULES.map((rule) => ({ label: rule.label, met: rule.test(newPassword) })), [newPassword]);
  const allRulesMet = ruleResults.every((rule) => rule.met);
  const mismatch = confirmPassword.length > 0 && confirmPassword !== newPassword;
  const sameAsCurrent = newPassword.length > 0 && newPassword === currentPassword;
  const canSubmit =
    !submitting && currentPassword.length > 0 && allRulesMet && confirmPassword === newPassword && !sameAsCurrent;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canSubmit) return;
    setSubmitting(true);
    setError("");
    setSuccessMessage("");
    try {
      const result = await changeMyPassword({
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      setSuccessMessage(result.message || "Password changed successfully. Please log in again.");
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (err) {
      setError(cleanServerMessage(extractApiError(err, "Unable to change your password. Please try again.")));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSignOut() {
    await signOutAndRedirect();
    navigate("/login", { replace: true });
  }

  return (
    <form className="profile-card profile-details-card" onSubmit={handleSubmit} aria-labelledby="change-password-heading">
      <div className="profile-section-heading">
        <div>
          <h2 id="change-password-heading">Change Password</h2>
          <p>Use a strong, unique password that you do not use anywhere else.</p>
        </div>
      </div>

      {error && (
        <div className="profile-alert profile-alert-error" role="alert">
          {error}
        </div>
      )}
      {successMessage && (
        <div className="profile-alert profile-alert-success" role="status">
          {successMessage}{" "}
          <button type="button" className="profile-secondary-button" onClick={() => void handleSignOut()}>
            Sign in again
          </button>
        </div>
      )}

      <div className="profile-fields-grid">
        <div className="profile-field">
          <label htmlFor="current_password">Current Password</label>
          <input
            id="current_password"
            type="password"
            autoComplete="current-password"
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            maxLength={MAX_LENGTH}
            disabled={submitting}
            required
          />
        </div>

        <div className="profile-field">
          <label htmlFor="new_password">New Password</label>
          <input
            id="new_password"
            type="password"
            autoComplete="new-password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            maxLength={MAX_LENGTH}
            disabled={submitting}
            aria-describedby="password-rules"
            required
          />
          {sameAsCurrent && <small role="alert">The new password must be different from the current password.</small>}
        </div>

        <div className="profile-field">
          <label htmlFor="confirm_password">Confirm New Password</label>
          <input
            id="confirm_password"
            type="password"
            autoComplete="new-password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            maxLength={MAX_LENGTH}
            disabled={submitting}
            aria-invalid={mismatch}
            required
          />
          {mismatch && <small role="alert">The confirmation does not match the new password.</small>}
        </div>
      </div>

      <ul id="password-rules" className="profile-password-rules" aria-label="Password requirements">
        {ruleResults.map((rule) => (
          <li key={rule.label} className={rule.met ? "met" : ""}>
            <span aria-hidden="true">{rule.met ? "✓" : "•"}</span> {rule.label}
          </li>
        ))}
      </ul>

      <div className="profile-form-actions">
        <button type="submit" className="profile-primary-button" disabled={!canSubmit}>
          {submitting ? "Updating..." : "Update Password"}
        </button>
      </div>
    </form>
  );
}
