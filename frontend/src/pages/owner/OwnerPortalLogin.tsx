import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  BuildingIcon,
  LockIcon,
  MailIcon,
  EyeIcon,
  EyeOffIcon,
  MoonIcon,
  SunIcon,
} from "../../components/common/SupportPortalIcons";
import { ownerPortalLogin } from "../../services/ownerPortalService";
import { useTheme } from "../../context/ThemeContext";
import "./OwnerPortal.css";

export default function OwnerPortalLogin() {
  const navigate = useNavigate();
  const location = useLocation();
  const { theme, toggleTheme } = useTheme();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fromPath =
    (location.state as { from?: string } | null)?.from ||
    "/owner-portal/dashboard";

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (loading) return;

    const trimmedEmail = email.trim().toLowerCase();
    if (!trimmedEmail || !password) {
      setError("Please enter both your email address and password.");
      return;
    }

    setLoading(true);
    setError(null);

    try {
      await ownerPortalLogin({ email: trimmedEmail, password }, rememberMe);
      navigate(fromPath, { replace: true });
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Sign in failed. Verify your Owner Portal credentials."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className={`owner-login-page ${theme}`}>
      <button
        type="button"
        className="owner-login-theme-toggle"
        onClick={toggleTheme}
        aria-label="Toggle theme"
      >
        {theme === "dark" ? <SunIcon size={18} /> : <MoonIcon size={18} />}
      </button>

      <div className="owner-login-card">
        <div className="owner-login-header">
          <div className="owner-brand-badge">
            <BuildingIcon size={24} />
          </div>
          <span className="owner-pill-tag">SCuilONE Real Estate</span>
          <h1>Property Owner Portal</h1>
          <p>
            View your property performance, approve management mandates, and
            reconcile rental payouts.
          </p>
        </div>

        {error && (
          <div className="owner-alert owner-alert-error" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="owner-login-form" noValidate>
          <div className="owner-field">
            <label htmlFor="owner-email">Owner Email</label>
            <div className="owner-input-wrap">
              <MailIcon size={16} />
              <input
                id="owner-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="owner@example.com"
                autoComplete="email"
                required
              />
            </div>
          </div>

          <div className="owner-field">
            <label htmlFor="owner-password">Password</label>
            <div className="owner-input-wrap">
              <LockIcon size={16} />
              <input
                id="owner-password"
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your portal password"
                autoComplete="current-password"
                required
              />
              <button
                type="button"
                className="owner-eye-btn"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? "Hide password" : "Show password"}
              >
                {showPassword ? <EyeOffIcon size={16} /> : <EyeIcon size={16} />}
              </button>
            </div>
          </div>

          <label className="owner-remember-row">
            <input
              type="checkbox"
              checked={rememberMe}
              onChange={(e) => setRememberMe(e.target.checked)}
            />
            <span>Keep me signed in on this device</span>
          </label>

          <button
            type="submit"
            className="owner-primary-btn"
            disabled={loading}
          >
            {loading ? "Signing in..." : "Sign In to Owner Portal"}
          </button>
        </form>

        <div className="owner-login-footer">
          <span>Are you a Real Estate Company or Agency staff member?</span>
          <div className="owner-login-links">
            <Link to="/login">CRM Login</Link>
            <span>•</span>
            <Link to="/agency/login">Agency Portal</Link>
          </div>
        </div>
      </div>
    </div>
  );
}
