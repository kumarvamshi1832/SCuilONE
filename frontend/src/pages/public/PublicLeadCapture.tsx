import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import {
  PUBLIC_LEAD_LIMITS,
  PublicLeadCaptureError,
  buildPublicLeadRequest,
  normalizeLeadSource,
  submitPublicLead,
  validatePublicLeadForm,
} from "../../services/publicLeadCaptureService";
import type {
  PublicLeadFormErrors,
  PublicLeadFormValues,
} from "../../types/publicLeadCapture";
import "./PublicLeadCapture.css";

const EMPTY_VALUES: PublicLeadFormValues = {
  full_name: "",
  email: "",
  phone: "",
  notes: "",
  website_url: "",
};

const FIELD_ORDER: Array<keyof PublicLeadFormValues> = ["full_name", "email", "phone", "notes"];

type View =
  | { name: "form" }
  | { name: "success"; duplicate: boolean; message?: string }
  | { name: "unavailable"; message: string };

/**
 * Public enquiry form for a tenant: /public/leads/:tenantSlug.
 * No CRM, portal, agency or owner session is required or read. The tenant is whatever the URL says
 * (UUID, configured public slug or company name — the backend resolves it); no tenant lookup is made.
 */
export default function PublicLeadCapture() {
  const { tenantSlug: pathTenant = "" } = useParams<{ tenantSlug: string }>();
  const [searchParams] = useSearchParams();
  const source = normalizeLeadSource(searchParams.get("source"));
  // /public/leads/:tenantSlug and /public-url/:tenantSlug carry the tenant in the path;
  // /public-url?tenant=<slug> carries it in the query string.
  const tenantSlug = (pathTenant || searchParams.get("tenant") || "").trim();

  const [values, setValues] = useState<PublicLeadFormValues>(EMPTY_VALUES);
  const [errors, setErrors] = useState<PublicLeadFormErrors>({});
  const [view, setView] = useState<View>(
    tenantSlug
      ? { name: "form" }
      : {
          name: "unavailable",
          message: "This link is incomplete. Please use the full link provided by the company.",
        },
  );
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<PublicLeadCaptureError | null>(null);
  const [cooldown, setCooldown] = useState(0);

  // A ref, not state: two quick clicks or Enter presses must not both reach the network.
  const inFlight = useRef(false);
  const fieldRefs = useRef<Partial<Record<keyof PublicLeadFormValues, HTMLElement | null>>>({});

  useEffect(() => {
    const previous = document.title;
    document.title = "Contact us";
    return () => {
      document.title = previous;
    };
  }, []);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = window.setTimeout(() => setCooldown((s) => s - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [cooldown]);

  const setField = useCallback((name: keyof PublicLeadFormValues, value: string) => {
    setValues((prev) => ({ ...prev, [name]: value }));
    setErrors((prev) => (prev[name] ? { ...prev, [name]: undefined } : prev));
  }, []);

  const focusFirstError = (found: PublicLeadFormErrors) => {
    const first = FIELD_ORDER.find((name) => found[name]);
    if (first) fieldRefs.current[first]?.focus();
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (inFlight.current || cooldown > 0) return;

    const found = validatePublicLeadForm(values);
    setErrors(found);
    if (Object.values(found).some(Boolean)) {
      setSubmitError(null);
      focusFirstError(found);
      return;
    }

    inFlight.current = true;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const outcome = await submitPublicLead(tenantSlug, buildPublicLeadRequest(values, source));
      setValues(EMPTY_VALUES);
      setErrors({});
      if (outcome.kind === "duplicate") {
        setView({ name: "success", duplicate: true, message: outcome.message });
      } else {
        setView({ name: "success", duplicate: false });
      }
    } catch (error) {
      const failure =
        error instanceof PublicLeadCaptureError
          ? error
          : new PublicLeadCaptureError("server", "Something went wrong. Please try again.");
      if (failure.kind === "invalid_tenant" || failure.kind === "invalid_key") {
        setView({ name: "unavailable", message: failure.message });
      } else if (failure.kind === "validation" && failure.fieldErrors) {
        setErrors(failure.fieldErrors);
        setSubmitError(failure);
        focusFirstError(failure.fieldErrors);
      } else {
        setSubmitError(failure);
        if (failure.kind === "rate_limited") setCooldown(failure.retryAfterSeconds ?? 30);
      }
    } finally {
      inFlight.current = false;
      setSubmitting(false);
    }
  };

  const startAgain = () => {
    setView({ name: "form" });
    setSubmitError(null);
  };

  return (
    <main className="plc-page">
      <div className="plc-card">
        {view.name === "form" && (
          <>
            <header className="plc-header">
              <h1 className="plc-title">Get in touch</h1>
              <p className="plc-subtitle">
                Tell us a little about what you need and a member of our team will get back to you.
              </p>
            </header>

            {submitError && (
              <div className="plc-alert plc-alert-error" role="alert" data-testid="plc-error">
                <p>{submitError.message}</p>
                {submitError.kind === "rate_limited" && cooldown > 0 && (
                  <p className="plc-alert-note">You can try again in {cooldown}s.</p>
                )}
              </div>
            )}

            <form className="plc-form" onSubmit={handleSubmit} noValidate aria-busy={submitting}>
              <div className="plc-field">
                <label htmlFor="plc-full-name">
                  Full name <span className="plc-required" aria-hidden="true">*</span>
                </label>
                <input
                  id="plc-full-name"
                  ref={(el) => { fieldRefs.current.full_name = el; }}
                  type="text"
                  name="full_name"
                  autoComplete="name"
                  required
                  maxLength={PUBLIC_LEAD_LIMITS.fullNameMax}
                  value={values.full_name}
                  onChange={(e) => setField("full_name", e.target.value)}
                  aria-invalid={Boolean(errors.full_name)}
                  aria-describedby={errors.full_name ? "plc-full-name-error" : undefined}
                  disabled={submitting}
                />
                {errors.full_name && (
                  <p id="plc-full-name-error" className="plc-field-error">{errors.full_name}</p>
                )}
              </div>

              <div className="plc-row">
                <div className="plc-field">
                  <label htmlFor="plc-email">Email</label>
                  <input
                    id="plc-email"
                    ref={(el) => { fieldRefs.current.email = el; }}
                    type="email"
                    name="email"
                    autoComplete="email"
                    inputMode="email"
                    value={values.email}
                    onChange={(e) => setField("email", e.target.value)}
                    aria-invalid={Boolean(errors.email)}
                    aria-describedby={errors.email ? "plc-email-error" : undefined}
                    disabled={submitting}
                  />
                  {errors.email && <p id="plc-email-error" className="plc-field-error">{errors.email}</p>}
                </div>

                <div className="plc-field">
                  <label htmlFor="plc-phone">Phone</label>
                  <input
                    id="plc-phone"
                    ref={(el) => { fieldRefs.current.phone = el; }}
                    type="tel"
                    name="phone"
                    autoComplete="tel"
                    inputMode="tel"
                    maxLength={PUBLIC_LEAD_LIMITS.phoneMax}
                    value={values.phone}
                    onChange={(e) => setField("phone", e.target.value)}
                    aria-invalid={Boolean(errors.phone)}
                    aria-describedby={errors.phone ? "plc-phone-error" : undefined}
                    disabled={submitting}
                  />
                  {errors.phone && <p id="plc-phone-error" className="plc-field-error">{errors.phone}</p>}
                </div>
              </div>

              <div className="plc-field">
                <label htmlFor="plc-notes">How can we help?</label>
                <textarea
                  id="plc-notes"
                  ref={(el) => { fieldRefs.current.notes = el; }}
                  name="notes"
                  rows={5}
                  maxLength={PUBLIC_LEAD_LIMITS.notesMax}
                  value={values.notes}
                  onChange={(e) => setField("notes", e.target.value)}
                  aria-invalid={Boolean(errors.notes)}
                  aria-describedby={errors.notes ? "plc-notes-error" : "plc-notes-count"}
                  disabled={submitting}
                />
                <div className="plc-field-foot">
                  {errors.notes ? (
                    <p id="plc-notes-error" className="plc-field-error">{errors.notes}</p>
                  ) : (
                    <span />
                  )}
                  <span id="plc-notes-count" className="plc-count">
                    {values.notes.length}/{PUBLIC_LEAD_LIMITS.notesMax}
                  </span>
                </div>
              </div>

              {/* Honeypot: invisible to people and assistive tech, never focusable. Bots fill it. */}
              <div className="plc-honeypot" aria-hidden="true">
                <label htmlFor="plc-website-url">Website</label>
                <input
                  id="plc-website-url"
                  type="text"
                  name="website_url"
                  tabIndex={-1}
                  autoComplete="off"
                  maxLength={PUBLIC_LEAD_LIMITS.websiteUrlMax}
                  value={values.website_url}
                  onChange={(e) => setField("website_url", e.target.value)}
                />
              </div>

              <button type="submit" className="plc-submit" disabled={submitting || cooldown > 0}>
                {submitting ? (
                  <>
                    <span className="plc-spinner" aria-hidden="true" /> Sending…
                  </>
                ) : submitError && submitError.kind !== "validation" ? (
                  "Try again"
                ) : (
                  "Send enquiry"
                )}
              </button>
              <p className="plc-privacy">We only use your details to respond to your enquiry.</p>
            </form>
          </>
        )}

        {view.name === "success" && (
          <div className="plc-result" role="status" data-testid="plc-success">
            <div className={`plc-icon ${view.duplicate ? "plc-icon-info" : "plc-icon-ok"}`} aria-hidden="true">
              {view.duplicate ? "i" : "✓"}
            </div>
            <h1 className="plc-title">{view.duplicate ? "We already have your enquiry" : "Thank you"}</h1>
            <p className="plc-subtitle">
              {view.duplicate
                ? view.message
                : "Your enquiry has been received. A member of our team will be in touch shortly."}
            </p>
            <button type="button" className="plc-link-button" onClick={startAgain}>
              Send another enquiry
            </button>
          </div>
        )}

        {view.name === "unavailable" && (
          <div className="plc-result" role="alert" data-testid="plc-unavailable">
            <div className="plc-icon plc-icon-warn" aria-hidden="true">!</div>
            <h1 className="plc-title">This form is unavailable</h1>
            <p className="plc-subtitle">{view.message}</p>
          </div>
        )}
      </div>
    </main>
  );
}
