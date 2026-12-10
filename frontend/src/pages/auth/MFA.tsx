import { FormEvent, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  verifyOTP,
  verifyMFA,
} from "../../services/authService";
import { completeAuthenticatedLogin } from "../../services/authSession";
import { useTheme } from "../../context/ThemeContext";
import MFASetup from "./MFASetup";
import "./MFA.css";

type OtpFlow = "email" | "mfa";

export default function MFA() {
  const navigate = useNavigate();
  const { theme } = useTheme();

  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [flow, setFlow] = useState<OtpFlow>("email");
  const [tempToken, setTempToken] = useState("");

  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const otpFlow = sessionStorage.getItem("otp_flow") as OtpFlow | null;

    if (otpFlow === "mfa") {
      const isSetupRequired =
        sessionStorage.getItem("mfa_setup_required") === "true";

      if (isSetupRequired) {
        navigate("/mfa-setup", { replace: true });
        return;
      }

      const mfaEmail = sessionStorage.getItem("mfa_email");
      const mfaTempToken =
        sessionStorage.getItem("mfa_temp_token") ||
        sessionStorage.getItem("mfa_token");

      if (!mfaEmail || !mfaTempToken) {
        navigate("/login");
        return;
      }

      setFlow("mfa");
      setEmail(mfaEmail);
      setTempToken(mfaTempToken);
    } else {
      const verificationEmail = sessionStorage.getItem("verification_email");

      if (!verificationEmail) {
        navigate("/register");
        return;
      }

      setFlow("email");
      setEmail(verificationEmail);
    }
  }, [navigate]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setMessage("");

    if (!otp.trim()) {
      setError("Please enter the verification code.");
      return;
    }

    if (!/^\d{6}$/.test(otp)) {
      setError("Code must be exactly 6 digits.");
      return;
    }

    setLoading(true);

    try {
      if (flow === "mfa") {
        const response = await verifyMFA({
          email,
          otp_code: otp,
          temp_token: tempToken,
        });

        if (email) {
          try {
            localStorage.setItem("scuilone_remember_email", email.trim().toLowerCase());
          } catch {}
        }

        // An invited user who already has MFA enabled receives an onboarding-purpose token.
        if (response.onboarding_required && response.access_token) {
          sessionStorage.setItem("onboarding_token", response.access_token);
          sessionStorage.removeItem("mfa_email");
          sessionStorage.removeItem("mfa_temp_token");
          sessionStorage.removeItem("mfa_token");
          sessionStorage.removeItem("mfa_setup_required");
          sessionStorage.removeItem("otp_flow");
          navigate("/complete-profile", { replace: true });
          return;
        }

        const authResult = await completeAuthenticatedLogin(response);
        if (!authResult.ok) {
          sessionStorage.removeItem("mfa_email");
          sessionStorage.removeItem("mfa_temp_token");
          sessionStorage.removeItem("mfa_token");
          sessionStorage.removeItem("mfa_setup_required");
          sessionStorage.removeItem("otp_flow");
          setError(authResult.message);
          return;
        }

        setMessage("MFA verified successfully!");
        setTimeout(() => navigate(authResult.session.destination, { replace: true }), 800);
      } else {
        await verifyOTP({
          email,
          otp,
        });

        const verifiedEmail = (sessionStorage.getItem("verification_email") || email || "").trim().toLowerCase();
        if (verifiedEmail) {
          try {
            localStorage.setItem("scuilone_remember_email", verifiedEmail);
          } catch {}
        }

        sessionStorage.removeItem("verification_email");
        sessionStorage.removeItem("otp_flow");

        setMessage("Email verified successfully!");
        setTimeout(
          () =>
            navigate("/login", {
              state: {
                email: verifiedEmail,
                message: "Email verified successfully! Please log in.",
              },
            }),
          800
        );
      }
    } catch (err) {
      const apiError = err as { message?: string };
      setError(apiError.message || "Invalid verification code.");
    } finally {
      setLoading(false);
    }
  };

  const handleResend = () => {
    setError("");
    setMessage("Resend is not available. Please go back and register again to receive a new code.");
  };

  const title = flow === "mfa" ? "Two-Factor Authentication" : "Verify your email";
  const description =
    flow === "mfa"
      ? "Enter the 6-digit code to complete login."
      : "Enter the 6-digit code sent to your email.";

  if (
    sessionStorage.getItem("otp_flow") === "mfa" &&
    sessionStorage.getItem("mfa_setup_required") === "true"
  ) {
    return <MFASetup />;
  }

  return (
    <div className={`mfa-page-root ${theme}`}>
      <div className="mfa-card">
        <div className="mfa-logo-container">
          <div className="mfa-logo-badge" aria-hidden="true">S</div>
          <h1 className="mfa-logo-text">SCuilONE</h1>
        </div>

        <h2 className="mfa-heading">{title}</h2>
        <p className="mfa-subtext">{description}</p>

        <div className="mfa-email-badge" title={email}>{email}</div>

        {error && <div className="mfa-error-box" role="alert">{error}</div>}
        {message && <div className="mfa-success-box" role="status">{message}</div>}

        <form onSubmit={handleSubmit}>
          <label className="mfa-label" htmlFor="otp-input">
            Verification Code
          </label>
          <input
            id="otp-input"
            type="text"
            inputMode="numeric"
            pattern="[0-9]*"
            maxLength={6}
            placeholder="000000"
            autoComplete="one-time-code"
            value={otp}
            onChange={(e) => {
              setOtp(e.target.value.replace(/\D/g, ""));
              setError("");
            }}
            className="mfa-otp-input"
            required
            aria-required="true"
          />

          <button type="submit" disabled={loading} className="mfa-verify-btn" aria-busy={loading}>
            {loading ? "Verifying…" : "Verify Code"}
          </button>
        </form>

        <div className="mfa-resend-row">
          <span className="mfa-resend-text">
            Didn't receive the code?
          </span>
          <button
            type="button"
            onClick={handleResend}
            className="mfa-link-btn"
          >
            Resend code
          </button>
        </div>

        <button
          type="button"
          onClick={() => navigate(flow === "mfa" ? "/login" : "/register")}
          className="mfa-back-btn"
        >
          ← Go back
        </button>
      </div>
    </div>
  );
}