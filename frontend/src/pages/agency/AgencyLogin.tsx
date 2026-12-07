import React, { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { agencyLogin } from "../../services/agencyAuthService";
import { rateLimitMessage } from "../../utils/rateLimit";
import {
  BuildingIcon,
  AlertCircleIcon,
  LockIcon,
  MailIcon,
  ChevronRightIcon,
} from "../../components/common/SupportPortalIcons";
import AgencyAuthAside from "../../components/agency/AgencyAuthAside";
import "./AgencyLogin.css";

export default function AgencyLogin() {
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const requestedPath = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname;
  const redirectTarget =
    requestedPath &&
    requestedPath.startsWith("/agency/") &&
    requestedPath !== "/agency/login" &&
    requestedPath !== "/agency/onboard"
      ? requestedPath
      : "/agency/dashboard";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !password) {
      setError("Please enter your email and password.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      await agencyLogin(email.trim(), password);
      navigate(redirectTarget, { replace: true });
    } catch (err: any) {
      const msg =
        rateLimitMessage(err) ||
        err.response?.data?.detail ||
        err.message ||
        "Failed to sign in. Please check your credentials.";
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="agency-login-page">
      <AgencyAuthAside />
      <main className="agency-login-main">
      <div className="agency-login-card">
        <div className="agency-login-header">
          <div className="agency-brand-badge">
            <BuildingIcon size={28} />
          </div>
          <h1>Agency Portal</h1>
          <p>Sign in to your collaboration workspace to access shared property inventory, manage client requirements, and submit offers.</p>
        </div>

        {error && (
          <div className="agency-login-alert" role="alert">
            <AlertCircleIcon size={18} />
            <span>
              {error}{" "}
              {error.toLowerCase().includes("/api/v1/auth/login") && (
                <Link to="/login" className="agency-login-alert-link">
                  Sign in at CRM Login →
                </Link>
              )}
            </span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="agency-login-form">
          <div className="agency-form-group">
            <label htmlFor="agency-email">Agency Email</label>
            <div className="agency-input-wrap">
              <MailIcon size={18} className="agency-input-icon" />
              <input
                id="agency-email"
                type="email"
                placeholder="agent@agency.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoComplete="email"
                autoFocus
              />
            </div>
          </div>

          <div className="agency-form-group">
            <label htmlFor="agency-password">Password</label>
            <div className="agency-input-wrap">
              <LockIcon size={18} className="agency-input-icon" />
              <input
                id="agency-password"
                type="password"
                placeholder="••••••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="current-password"
              />
            </div>
          </div>

          <button
            type="submit"
            className="agency-btn-primary"
            disabled={loading}
          >
            {loading ? "Signing in..." : "Sign In to Agency Portal"}
            <ChevronRightIcon size={16} />
          </button>
        </form>

        <div className="agency-login-footer">
          <p>
            Have a full SCuilONE Company / Paid Agency Workspace?{" "}
            <Link to="/login">Sign in here</Link>
          </p>
          <p className="agency-login-subtext">
            Want to launch a Paid Agency Workspace?{" "}
            <Link to="/agency/register">Register agency</Link>
          </p>
          <p className="agency-login-subtext">
            Received an invitation token?{" "}
            <Link to="/agency/onboard">Complete onboarding</Link>
          </p>
        </div>
      </div>
      </main>
    </div>
  );
}
