import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { registerUser } from "../../services/authService";
import type { RegisterRequest } from "../../types/auth";
import { useTheme } from "../../context/ThemeContext";

import backdropDark from "../../assets/login-full-backdrop.jpg";
import backdropLight from "../../assets/login-full-backdrop-light.jpg";

import "./Register.css";

const industries = [
  "Real Estate",
  "Education Consulting",
  "Training Institute",
  "Digital Marketing Agency",
  "Software Company",
  "Insurance Agency",
  "Automobile Dealer",
  "Interior Designer",
  "Travel Company",
  "B2B Sales",
];

export interface RegisterProps {
  defaultIndustry?: string;
  defaultBusinessType?: "real_estate_company" | "real_estate_agency";
  mode?: "standard" | "agency";
}

function validatePasswordPolicy(
  password: string,
  identifiers: string[]
): string | null {
  if (password.length < 15) {
    return "Password must be at least 15 characters long.";
  }
  if (password.length > 128) {
    return "Password must not exceed 128 characters.";
  }
  if (!/[A-Z]/.test(password)) {
    return "Password must include at least one uppercase letter.";
  }
  if (!/[a-z]/.test(password)) {
    return "Password must include at least one lowercase letter.";
  }
  if (!/\d/.test(password)) {
    return "Password must include at least one digit.";
  }
  if (!/[^A-Za-z0-9\s]/.test(password)) {
    return "Password must include at least one special character (e.g. !@#$%).";
  }
  if (/(.)\1\1\1/.test(password)) {
    return "Password must not contain 4 or more identical characters in a row.";
  }
  const lower = password.toLowerCase();
  for (const rawIdent of identifiers) {
    for (const part of rawIdent.toLowerCase().split(/[@._\-\s]+/)) {
      if (part.length >= 3 && lower.includes(part)) {
        return "Password must not contain parts of your name, company name, or email.";
      }
    }
  }
  return null;
}

export default function Register({
  defaultIndustry = "",
  defaultBusinessType = "real_estate_company",
  mode = "standard",
}: RegisterProps) {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { theme, toggleTheme } = useTheme();
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  // Custom Industry dropdown state
  const [industryOpen, setIndustryOpen] = useState(false);
  const [industryClosing, setIndustryClosing] = useState(false);
  const [highlightedIndex, setHighlightedIndex] = useState<number>(-1);
  const [dropdownMaxHeight, setDropdownMaxHeight] = useState<number>(230);

  const cardRef = useRef<HTMLDivElement>(null);
  const industryContainerRef = useRef<HTMLDivElement>(null);
  const industryTriggerRef = useRef<HTMLButtonElement>(null);
  const industryOptionRefs = useRef<Array<HTMLLIElement | null>>([]);
  const closeTimerRef = useRef<number | null>(null);

  const queryAccountType = searchParams.get("account_type");
  const queryIndustry = searchParams.get("industry");
  const queryBusinessType = searchParams.get("business_type");
  const wantsAgencyFlow =
    queryAccountType === "agency" ||
    queryBusinessType === "real_estate_agency" ||
    defaultBusinessType === "real_estate_agency" ||
    mode === "agency";
  const resolvedBusinessType: "real_estate_company" | "real_estate_agency" =
    wantsAgencyFlow ? "real_estate_agency" : "real_estate_company";
  const resolvedIndustry =
    (queryIndustry && industries.includes(queryIndustry) ? queryIndustry : "") ||
    (defaultIndustry && industries.includes(defaultIndustry) ? defaultIndustry : "") ||
    (wantsAgencyFlow ? "Real Estate" : "");

  const [formData, setFormData] = useState({
    company_name: "",
    company_email: "",
    phone: "",
    industry: resolvedIndustry,
    business_type: resolvedBusinessType,
    rera_registration_number: "",
    city: "",
    state: "",
    office_address: "",
    full_name: "",
    email: "",
    password: "",
    confirm_password: "",
  });

  const isRealEstateIndustry = formData.industry === "Real Estate";
  const isAgencyRegistration =
    isRealEstateIndustry && formData.business_type === "real_estate_agency";

  const handleChange = (
    e: ChangeEvent<HTMLInputElement | HTMLSelectElement>
  ) => {
    setFormData((prev) => ({ ...prev, [e.target.name]: e.target.value }));
    setError("");
  };

  const updateDropdownBounds = useCallback(() => {
    const triggerEl = industryContainerRef.current;
    if (!triggerEl) return;

    const triggerRect = triggerEl.getBoundingClientRect();
    const cardEl = cardRef.current;
    const cardStyles = cardEl ? window.getComputedStyle(cardEl) : null;
    const isCardScrollable =
      cardStyles && (cardStyles.overflowY === "auto" || cardStyles.overflowY === "scroll");

    const bottomLimit =
      cardEl && isCardScrollable
        ? Math.min(window.innerHeight, cardEl.getBoundingClientRect().bottom)
        : window.innerHeight;

    const availableBelow = bottomLimit - triggerRect.bottom - 14;
    setDropdownMaxHeight(Math.min(230, Math.max(128, Math.floor(availableBelow))));
  }, []);

  const closeIndustryDropdown = useCallback((restoreFocus = false) => {
    if (!industryOpen && !industryClosing) return;
    setIndustryClosing(true);
    if (closeTimerRef.current !== null) {
      window.clearTimeout(closeTimerRef.current);
    }
    closeTimerRef.current = window.setTimeout(() => {
      setIndustryOpen(false);
      setIndustryClosing(false);
      closeTimerRef.current = null;
    }, 130);
    if (restoreFocus) {
      industryTriggerRef.current?.focus();
    }
  }, [industryClosing, industryOpen]);

  const openIndustryDropdown = useCallback(() => {
    if (loading) return;
    if (closeTimerRef.current !== null) {
      window.clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
    updateDropdownBounds();
    setIndustryClosing(false);
    setIndustryOpen(true);
    const currentIdx = industries.indexOf(formData.industry);
    setHighlightedIndex(currentIdx >= 0 ? currentIdx : 0);
  }, [formData.industry, loading, updateDropdownBounds]);

  const handleSelectIndustry = useCallback(
    (selected: string) => {
      setFormData((prev) => ({ ...prev, industry: selected }));
      setError("");
      closeIndustryDropdown(true);
    },
    [closeIndustryDropdown]
  );

  const handleIndustryKeyDown = (e: KeyboardEvent<HTMLButtonElement>) => {
    if (loading) return;

    if (!industryOpen || industryClosing) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp" || e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openIndustryDropdown();
      }
      return;
    }

    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      closeIndustryDropdown(true);
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      setHighlightedIndex((prev) => (prev + 1) % industries.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setHighlightedIndex((prev) => (prev - 1 + industries.length) % industries.length);
    } else if (e.key === "Home") {
      e.preventDefault();
      setHighlightedIndex(0);
    } else if (e.key === "End") {
      e.preventDefault();
      setHighlightedIndex(industries.length - 1);
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      e.stopPropagation();
      const targetIndex = highlightedIndex >= 0 ? highlightedIndex : 0;
      const option = industries[targetIndex];
      if (option) {
        handleSelectIndustry(option);
      }
    } else if (e.key === "Tab") {
      closeIndustryDropdown(false);
    }
  };

  useEffect(() => {
    if (!industryOpen) return;

    const handleOutsideClick = (event: MouseEvent | TouchEvent) => {
      if (
        industryContainerRef.current &&
        !industryContainerRef.current.contains(event.target as Node)
      ) {
        closeIndustryDropdown(false);
      }
    };

    const handleResize = () => updateDropdownBounds();

    document.addEventListener("mousedown", handleOutsideClick);
    document.addEventListener("touchstart", handleOutsideClick);
    window.addEventListener("resize", handleResize);
    return () => {
      document.removeEventListener("mousedown", handleOutsideClick);
      document.removeEventListener("touchstart", handleOutsideClick);
      window.removeEventListener("resize", handleResize);
    };
  }, [closeIndustryDropdown, industryOpen, updateDropdownBounds]);

  useEffect(() => {
    if (industryOpen && highlightedIndex >= 0) {
      industryOptionRefs.current[highlightedIndex]?.scrollIntoView({
        block: "nearest",
      });
    }
  }, [highlightedIndex, industryOpen]);

  useEffect(() => {
    return () => {
      if (closeTimerRef.current !== null) {
        window.clearTimeout(closeTimerRef.current);
      }
    };
  }, []);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setMessage("");

    const email = formData.email.trim().toLowerCase();
    const companyEmail = formData.company_email.trim().toLowerCase();
    const companyName = formData.company_name.trim();
    const fullName = formData.full_name.trim();
    const phone = formData.phone.trim();

    if (!companyName) {
      setError(
        isAgencyRegistration
          ? "Please enter your agency name."
          : "Please enter your company name."
      );
      return;
    }
    if (!formData.industry) {
      setError("Please select an industry.");
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(companyEmail)) {
      setError("Please enter a valid company/agency email address.");
      return;
    }
    if (!phone || phone.replace(/\D/g, "").length < 7) {
      setError("Please enter a valid contact phone number.");
      return;
    }
    if (!fullName) {
      setError("Please enter the owner/contact person's full name.");
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      setError("Please enter a valid owner email address.");
      return;
    }
    if (isAgencyRegistration) {
      if (!formData.city.trim() || !formData.state.trim()) {
        setError("Please enter both City and State for Real Estate Agency registration.");
        return;
      }
    }
    const passwordPolicyError = validatePasswordPolicy(formData.password, [
      email,
      companyEmail,
      companyName,
      fullName,
    ]);
    if (passwordPolicyError) {
      setError(passwordPolicyError);
      return;
    }
    if (formData.password !== formData.confirm_password) {
      setError("Passwords do not match.");
      return;
    }

    setLoading(true);

    try {
      const payload: RegisterRequest = {
        company_name: companyName,
        company_email: companyEmail,
        phone,
        industry: formData.industry,
        ...(formData.industry === "Real Estate"
          ? formData.business_type === "real_estate_agency"
            ? {
                business_type: "real_estate_agency" as const,
                ...(formData.rera_registration_number.trim()
                  ? { rera_registration_number: formData.rera_registration_number.trim() }
                  : {}),
                ...(formData.city.trim() ? { city: formData.city.trim() } : {}),
                ...(formData.state.trim() ? { state: formData.state.trim() } : {}),
                ...(formData.office_address.trim()
                  ? { office_address: formData.office_address.trim() }
                  : {}),
              }
            : { business_type: "real_estate_company" as const }
          : {}),
        full_name: fullName,
        email: email,
        password: formData.password,
        confirm_password: formData.confirm_password,
      };

      const response = await registerUser(payload);

      setMessage(
        response.message || "Registration successful. Please verify your email."
      );
      sessionStorage.setItem("verification_email", email);
      sessionStorage.setItem("otp_flow", "email");

      setTimeout(() => navigate("/mfa"), 1200);
    } catch (err) {
      const apiError = err as { message?: string };
      setError(apiError.message || "Registration failed. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  const currentBackdrop = theme === "dark" ? backdropDark : backdropLight;

  return (
    <div className={`register-page-root ${theme}`}>
      {/* Background Image Viewport */}
      <div
        className="register-viewport-container"
        style={{ backgroundImage: `url(${currentBackdrop})` }}
      >
        {/* Ambient Scrim Overlay */}
        <div className="register-ambient-scrim" aria-hidden="true" />

        {/* TOP NAVBAR (Identical to Login) */}
        <header className="register-top-navbar">
          {/* Left Brand Identity */}
          <div className="brand-badge-container">
            <div className="brand-logo-squircle" aria-hidden="true">
              <span className="brand-logo-glyph">S</span>
            </div>
            <div className="brand-text-block">
              <span className="brand-heading-primary">SCuilONE</span>
              <span className="brand-sub-label">CRM</span>
            </div>
          </div>

          {/* Right Theme Switcher Pill */}
          <div className="navbar-theme-action">
            <button
              type="button"
              className="theme-toggle-pill"
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === "light" ? "dark" : "light"} mode`}
              title={`Switch to ${theme === "light" ? "dark" : "light"} mode`}
            >
              <span className={`toggle-icon sun-icon ${theme === "light" ? "active" : ""}`}>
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
              </span>
              <span className={`toggle-icon moon-icon ${theme === "dark" ? "active" : ""}`}>
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
                </svg>
              </span>
            </button>
          </div>
        </header>

        {/* MAIN TWO-PANEL CONTENT SPLIT */}
        <main className="register-content-split">
          {/* LEFT BRANDING HERO SECTION (Identical to Login) */}
          <section className="left-branding-hero">
            <div className="hero-typography-group">
              <h1 className="hero-main-heading">
                <span className="heading-line-one">One Platform.</span>
                <span className="heading-line-two">Every Industry.</span>
              </h1>
              <p className="hero-description-paragraph">
                Connect teams, manage relationships<br />
                and grow your business with SCuilONE CRM.
              </p>
            </div>

            {/* 2x2 Feature Grid */}
            <div className="features-grid-2x2" aria-label="Platform Highlights">
              {/* Feature 1 */}
              <div className="feature-grid-item">
                <div className="feature-icon-badge badge-color-blue" aria-hidden="true">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
                    <circle cx="9" cy="7" r="4" />
                    <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
                    <path d="M16 3.13a4 4 0 0 1 0 7.75" />
                  </svg>
                </div>
                <div className="feature-text-block">
                  <h2 className="feature-item-title">Multi-Industry Platform</h2>
                  <p className="feature-item-desc">Adaptable for any business type</p>
                </div>
              </div>

              {/* Feature 2 */}
              <div className="feature-grid-item">
                <div className="feature-icon-badge badge-color-purple" aria-hidden="true">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <line x1="18" y1="20" x2="18" y2="10" />
                    <line x1="12" y1="20" x2="12" y2="4" />
                    <line x1="6" y1="20" x2="6" y2="14" />
                  </svg>
                </div>
                <div className="feature-text-block">
                  <h2 className="feature-item-title">Unified CRM Solution</h2>
                  <p className="feature-item-desc">Manage leads, customers and sales</p>
                </div>
              </div>

              {/* Feature 3 */}
              <div className="feature-grid-item">
                <div className="feature-icon-badge badge-color-teal" aria-hidden="true">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
                    <path d="m9 12 2 2 4-4" />
                  </svg>
                </div>
                <div className="feature-text-block">
                  <h2 className="feature-item-title">Secure & Scalable</h2>
                  <p className="feature-item-desc">Enterprise-grade security and performance</p>
                </div>
              </div>

              {/* Feature 4 */}
              <div className="feature-grid-item">
                <div className="feature-icon-badge badge-color-amber" aria-hidden="true">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
                  </svg>
                </div>
                <div className="feature-text-block">
                  <h2 className="feature-item-title">Drive Business Growth</h2>
                  <p className="feature-item-desc">Turn relationships into revenue</p>
                </div>
              </div>
            </div>
          </section>

          {/* RIGHT TRANSPARENT GLASS REGISTRATION CARD */}
          <section className="right-interactive-card-area register-card-wrapper">
            <div ref={cardRef} className="register-card-glassmorphism">
              {/* Card Header */}
              <div className="register-card-header">
                <span className="card-welcome-tag">
                  {isAgencyRegistration ? "AGENCY WORKSPACE" : "GET STARTED"}
                </span>
                <h2 className="card-title-main">
                  <span className="title-prefix">
                    {isAgencyRegistration ? "Register your " : "Create your "}
                  </span>
                  <span className="title-crm-accent">
                    {isAgencyRegistration ? "agency" : "account"}
                  </span>
                </h2>
                <p className="card-subtitle-desc">
                  {isAgencyRegistration
                    ? "Launch your Real Estate Agency workspace on SCuilONE CRM"
                    : "Join your SCuilONE CRM workspace"}
                </p>
              </div>

              {/* Registration Form */}
              <form onSubmit={handleSubmit} className="register-interactive-form" noValidate>
                {/* COMPANY / AGENCY DETAILS SECTION */}
                <div className="form-category-block">
                  <span className="category-section-title">
                    {isAgencyRegistration ? "AGENCY DETAILS" : "COMPANY DETAILS"}
                  </span>
                  <div className="form-fields-2col">
                    {/* Company / Agency Name */}
                    <div className="form-group-item">
                      <label htmlFor="company_name" className="input-field-label">
                        {isAgencyRegistration ? "Agency Name" : "Company Name"}
                      </label>
                      <div className="input-box-container">
                        <span className="input-leading-icon" aria-hidden="true">
                          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                            <path d="M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18Z" />
                            <path d="M6 12H4a2 2 0 0 0-2 2v8" />
                            <path d="M20 22v-8a2 2 0 0 0-2-2h-2" />
                            <path d="M10 6h4" />
                            <path d="M10 10h4" />
                            <path d="M10 14h4" />
                            <path d="M10 18h4" />
                          </svg>
                        </span>
                        <input
                          id="company_name"
                          name="company_name"
                          type="text"
                          className="styled-input-control"
                          placeholder={
                            isAgencyRegistration
                              ? "Enter agency name"
                              : "Enter company name"
                          }
                          value={formData.company_name}
                          onChange={handleChange}
                          disabled={loading}
                          required
                        />
                      </div>
                    </div>

                    {/* Industry Dropdown */}
                    <div
                      className={`form-group-item ${industryOpen ? "has-open-dropdown" : ""
                        }`}
                    >
                      <label htmlFor="industry" className="input-field-label">
                        Industry
                      </label>
                      <div
                        ref={industryContainerRef}
                        className={`input-box-container select-box-container ${industryOpen && !industryClosing ? "is-open" : ""
                          }`}
                      >
                        <span className="input-leading-icon" aria-hidden="true">
                          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                            <rect width="20" height="14" x="2" y="7" rx="2" ry="2" />
                            <path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16" />
                          </svg>
                        </span>
                        <button
                          ref={industryTriggerRef}
                          id="industry"
                          type="button"
                          role="combobox"
                          aria-haspopup="listbox"
                          aria-expanded={industryOpen && !industryClosing}
                          aria-controls="industry-listbox"
                          aria-activedescendant={
                            industryOpen && highlightedIndex >= 0
                              ? `industry-option-${highlightedIndex}`
                              : undefined
                          }
                          aria-required="true"
                          className="styled-select-trigger"
                          onClick={() => {
                            if (industryOpen && !industryClosing) {
                              closeIndustryDropdown(false);
                            } else {
                              openIndustryDropdown();
                            }
                          }}
                          onKeyDown={handleIndustryKeyDown}
                          disabled={loading}
                        >
                          <span
                            className={`selected-value-display ${!formData.industry ? "is-placeholder" : ""
                              }`}
                          >
                            {formData.industry || "Select Industry"}
                          </span>
                        </button>
                        <span
                          className={`select-trailing-arrow ${industryOpen && !industryClosing ? "is-open" : ""
                            }`}
                          aria-hidden="true"
                        >
                          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                            <polyline points="6 9 12 15 18 9" />
                          </svg>
                        </span>

                        {industryOpen && (
                          <ul
                            id="industry-listbox"
                            role="listbox"
                            aria-label="Industry options"
                            className={`custom-dropdown-menu ${industryClosing ? "is-closing" : ""
                              }`}
                            style={{ maxHeight: `${dropdownMaxHeight}px` }}
                          >
                            {industries.map((ind, idx) => {
                              const isSelected = formData.industry === ind;
                              const isHighlighted = highlightedIndex === idx;
                              return (
                                <li
                                  key={ind}
                                  id={`industry-option-${idx}`}
                                  ref={(el) => {
                                    industryOptionRefs.current[idx] = el;
                                  }}
                                  role="option"
                                  aria-selected={isSelected}
                                  className={`custom-dropdown-item ${isSelected ? "is-selected" : ""
                                    } ${isHighlighted ? "is-highlighted" : ""}`}
                                  onMouseEnter={() => setHighlightedIndex(idx)}
                                  onMouseDown={(e) => {
                                    // Prevent blur before selection on touch/mouse devices
                                    e.preventDefault();
                                  }}
                                  onClick={() => handleSelectIndustry(ind)}
                                >
                                  <span className="dropdown-item-label">{ind}</span>
                                  {isSelected && (
                                    <svg
                                      className="dropdown-item-check"
                                      viewBox="0 0 24 24"
                                      fill="none"
                                      stroke="currentColor"
                                      strokeWidth="2.5"
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      aria-hidden="true"
                                    >
                                      <polyline points="20 6 9 17 4 12" />
                                    </svg>
                                  )}
                                </li>
                              );
                            })}
                          </ul>
                        )}
                      </div>
                    </div>

                    {isRealEstateIndustry && (
                      <div
                        className={`form-group-item ${!isAgencyRegistration ? "form-group-span-2" : ""}`}
                      >
                        <label htmlFor="business_type" className="input-field-label">
                          Real Estate Business Type
                        </label>
                        <div className="input-box-container select-box-container">
                          <select
                            id="business_type"
                            name="business_type"
                            className="styled-select-control agency-native-select"
                            value={formData.business_type}
                            onChange={handleChange}
                            disabled={loading}
                          >
                            <option value="real_estate_company">
                              Real Estate Company / Developer
                            </option>
                            <option value="real_estate_agency">
                              Real Estate Agency / Brokerage
                            </option>
                          </select>
                          <span className="select-trailing-arrow" aria-hidden="true">
                            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                              <polyline points="6 9 12 15 18 9" />
                            </svg>
                          </span>
                        </div>
                      </div>
                    )}

                    {isAgencyRegistration && (
                      <>
                        <div className="form-group-item">
                          <label htmlFor="rera_registration_number" className="input-field-label">
                            RERA / License Number
                          </label>
                          <div className="input-box-container">
                            <span className="input-leading-icon" aria-hidden="true">
                              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                                <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
                              </svg>
                            </span>
                            <input
                              id="rera_registration_number"
                              name="rera_registration_number"
                              type="text"
                              className="styled-input-control"
                              placeholder="e.g. RERA-MH-2026-001"
                              value={formData.rera_registration_number}
                              onChange={handleChange}
                              disabled={loading}
                            />
                          </div>
                        </div>

                        <div className="form-group-item">
                          <label htmlFor="city" className="input-field-label">
                            City *
                          </label>
                          <div className="input-box-container">
                            <span className="input-leading-icon" aria-hidden="true">
                              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                                <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" />
                                <circle cx="12" cy="10" r="3" />
                              </svg>
                            </span>
                            <input
                              id="city"
                              name="city"
                              type="text"
                              className="styled-input-control"
                              placeholder="Enter city"
                              value={formData.city}
                              onChange={handleChange}
                              disabled={loading}
                              required
                            />
                          </div>
                        </div>

                        <div className="form-group-item">
                          <label htmlFor="state" className="input-field-label">
                            State *
                          </label>
                          <div className="input-box-container">
                            <span className="input-leading-icon" aria-hidden="true">
                              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                                <polygon points="3 6 9 3 15 6 21 3 21 18 15 21 9 18 3 21" />
                              </svg>
                            </span>
                            <input
                              id="state"
                              name="state"
                              type="text"
                              className="styled-input-control"
                              placeholder="Enter state"
                              value={formData.state}
                              onChange={handleChange}
                              disabled={loading}
                              required
                            />
                          </div>
                        </div>

                        <div className="form-group-item form-group-span-2">
                          <label htmlFor="office_address" className="input-field-label">
                            Office Address
                          </label>
                          <div className="input-box-container">
                            <span className="input-leading-icon" aria-hidden="true">
                              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                                <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
                                <polyline points="9 22 9 12 15 12 15 22" />
                              </svg>
                            </span>
                            <input
                              id="office_address"
                              name="office_address"
                              type="text"
                              className="styled-input-control"
                              placeholder="Enter registered office street / suite address"
                              value={formData.office_address}
                              onChange={handleChange}
                              disabled={loading}
                            />
                          </div>
                        </div>
                      </>
                    )}

                    {/* Company / Agency Email */}
                    <div className="form-group-item">
                      <label htmlFor="company_email" className="input-field-label">
                        {isAgencyRegistration ? "Agency Email" : "Company Email"}
                      </label>
                      <div className="input-box-container">
                        <span className="input-leading-icon" aria-hidden="true">
                          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                            <rect width="20" height="16" x="2" y="4" rx="2" />
                            <path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7" />
                          </svg>
                        </span>
                        <input
                          id="company_email"
                          name="company_email"
                          type="email"
                          className="styled-input-control"
                          placeholder={isAgencyRegistration ? "Enter agency email" : "Enter company email"}
                          value={formData.company_email}
                          onChange={handleChange}
                          disabled={loading}
                          required
                        />
                      </div>
                    </div>

                    {/* Phone Number */}
                    <div className="form-group-item">
                      <label htmlFor="phone" className="input-field-label">
                        Phone Number
                      </label>
                      <div className="input-box-container">
                        <span className="input-leading-icon" aria-hidden="true">
                          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                            <path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z" />
                          </svg>
                        </span>
                        <input
                          id="phone"
                          name="phone"
                          type="tel"
                          className="styled-input-control"
                          placeholder="Enter phone number"
                          value={formData.phone}
                          onChange={handleChange}
                          disabled={loading}
                          required
                        />
                      </div>
                    </div>
                  </div>
                </div>

                {/* OWNER DETAILS SECTION */}
                <div className="form-category-block">
                  <span className="category-section-title">OWNER DETAILS</span>
                  <div className="form-fields-2col">
                    {/* Full Name */}
                    <div className="form-group-item">
                      <label htmlFor="full_name" className="input-field-label">
                        Full Name
                      </label>
                      <div className="input-box-container">
                        <span className="input-leading-icon" aria-hidden="true">
                          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                            <path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" />
                            <circle cx="12" cy="7" r="4" />
                          </svg>
                        </span>
                        <input
                          id="full_name"
                          name="full_name"
                          type="text"
                          className="styled-input-control"
                          placeholder="Enter full name"
                          value={formData.full_name}
                          onChange={handleChange}
                          disabled={loading}
                          required
                        />
                      </div>
                    </div>

                    {/* Email */}
                    <div className="form-group-item">
                      <label htmlFor="email" className="input-field-label">
                        Email
                      </label>
                      <div className="input-box-container">
                        <span className="input-leading-icon" aria-hidden="true">
                          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                            <rect width="20" height="16" x="2" y="4" rx="2" />
                            <path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7" />
                          </svg>
                        </span>
                        <input
                          id="email"
                          name="email"
                          type="email"
                          className="styled-input-control"
                          placeholder="Enter email"
                          value={formData.email}
                          onChange={handleChange}
                          disabled={loading}
                          required
                        />
                      </div>
                    </div>

                    {/* Password */}
                    <div className="form-group-item">
                      <label htmlFor="password" className="input-field-label">
                        Password
                      </label>
                      <div className="input-box-container">
                        <span className="input-leading-icon" aria-hidden="true">
                          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                            <rect width="18" height="11" x="3" y="11" rx="2" ry="2" />
                            <path d="M7 11V7a5 5 0 0 1 10 0v4" />
                          </svg>
                        </span>
                        <input
                          id="password"
                          name="password"
                          type={showPassword ? "text" : "password"}
                          className="styled-input-control with-trailing-action"
                          placeholder="Enter password"
                          value={formData.password}
                          onChange={handleChange}
                          disabled={loading}
                          required
                        />
                        <button
                          type="button"
                          className="input-trailing-reveal-btn"
                          onClick={() => setShowPassword(!showPassword)}
                          aria-label={showPassword ? "Hide password" : "Show password"}
                        >
                          {showPassword ? (
                            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                              <path d="M9.88 9.88a3 3 0 1 0 4.24 4.24" />
                              <path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68" />
                              <path d="M6.61 6.61A13.526 13.526 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61" />
                              <line x1="2" x2="22" y1="2" y2="22" />
                            </svg>
                          ) : (
                            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                              <path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z" />
                              <circle cx="12" cy="12" r="3" />
                            </svg>
                          )}
                        </button>
                      </div>
                    </div>

                    {/* Confirm Password */}
                    <div className="form-group-item">
                      <label htmlFor="confirm_password" className="input-field-label">
                        Confirm Password
                      </label>
                      <div className="input-box-container">
                        <span className="input-leading-icon" aria-hidden="true">
                          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                            <rect width="18" height="11" x="3" y="11" rx="2" ry="2" />
                            <path d="M7 11V7a5 5 0 0 1 10 0v4" />
                          </svg>
                        </span>
                        <input
                          id="confirm_password"
                          name="confirm_password"
                          type={showConfirmPassword ? "text" : "password"}
                          className="styled-input-control with-trailing-action"
                          placeholder="Confirm password"
                          value={formData.confirm_password}
                          onChange={handleChange}
                          disabled={loading}
                          required
                        />
                        <button
                          type="button"
                          className="input-trailing-reveal-btn"
                          onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                          aria-label={showConfirmPassword ? "Hide password" : "Show password"}
                        >
                          {showConfirmPassword ? (
                            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                              <path d="M9.88 9.88a3 3 0 1 0 4.24 4.24" />
                              <path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68" />
                              <path d="M6.61 6.61A13.526 13.526 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61" />
                              <line x1="2" x2="22" y1="2" y2="22" />
                            </svg>
                          ) : (
                            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                              <path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z" />
                              <circle cx="12" cy="12" r="3" />
                            </svg>
                          )}
                        </button>
                      </div>
                    </div>
                  </div>

                  {/* Password Policy Live Helper */}
                  <div className="password-policy-strip" aria-label="Password requirements">
                    <span className={`policy-chip ${formData.password.length >= 15 ? "met" : ""}`}>
                      15+ chars
                    </span>
                    <span className={`policy-chip ${/[A-Z]/.test(formData.password) && /[a-z]/.test(formData.password) ? "met" : ""}`}>
                      Upper &amp; lower
                    </span>
                    <span className={`policy-chip ${/\d/.test(formData.password) ? "met" : ""}`}>
                      Number
                    </span>
                    <span className={`policy-chip ${/[^A-Za-z0-9\s]/.test(formData.password) ? "met" : ""}`}>
                      Symbol
                    </span>
                  </div>
                </div>

                {/* Persistent Error Alert */}
                {error && (
                  <div className="auth-alert-message" role="alert" aria-live="assertive">
                    <div className="alert-content-left">
                      <svg className="alert-warning-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <circle cx="12" cy="12" r="10" />
                        <line x1="12" y1="8" x2="12" y2="12" />
                        <line x1="12" y1="16" x2="12.01" y2="16" />
                      </svg>
                      <span className="alert-text">{error}</span>
                    </div>
                    <button
                      type="button"
                      className="alert-close-btn"
                      onClick={() => setError("")}
                      aria-label="Dismiss error"
                    >
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <line x1="18" y1="6" x2="6" y2="18" />
                        <line x1="6" y1="6" x2="18" y2="18" />
                      </svg>
                    </button>
                  </div>
                )}

                {/* Success Alert */}
                {message && (
                  <div className="auth-alert-success" role="status">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
                      <polyline points="22 4 12 14.01 9 11.01" />
                    </svg>
                    <span>{message}</span>
                  </div>
                )}

                {/* Submit CTA Button */}
                <button
                  type="submit"
                  className="login-submit-button"
                  disabled={loading}
                  aria-busy={loading}
                >
                  {loading ? (
                    <span className="button-spinner-state">
                      <svg className="spinner-animation" viewBox="0 0 24 24" fill="none">
                        <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" strokeDasharray="32" strokeLinecap="round" />
                      </svg>
                      <span>Creating Account...</span>
                    </span>
                  ) : (
                    <span className="button-normal-state">
                      <span>Create Account</span>
                      <span className="button-arrow" aria-hidden="true">→</span>
                    </span>
                  )}
                </button>
              </form>

              {/* Already Have an Account Row (Matching Login Style) */}
              <div className="register-prompt-container register-signin-prompt">
                <span className="register-prompt-text">Already have an account?</span>
                <button
                  type="button"
                  className="register-action-btn"
                  onClick={() => navigate("/login")}
                >
                  Sign In
                </button>
                {isAgencyRegistration && (
                  <>
                    <span className="register-prompt-divider">•</span>
                    <button
                      type="button"
                      className="register-action-btn"
                      onClick={() => navigate("/agency/login")}
                    >
                      Agency Portal
                    </button>
                  </>
                )}
              </div>
            </div>
          </section>
        </main>
      </div>
    </div>
  );
}