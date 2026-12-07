import { useState, type FormEvent } from "react";
import { useOutletContext } from "react-router-dom";
import { agencyUpgradeToPaid } from "../../services/agencyCollaborationService";
import { updateCachedAgencyActorMe } from "../../services/agencyAuthService";
import type { AgencyActorMeResponse } from "../../types/agency";
import {
  ZapIcon,
  CheckCircleIcon,
  CheckIcon,
  AlertCircleIcon,
  XIcon,
} from "../../components/common/SupportPortalIcons";
import PageHeader from "../../components/common/PageHeader";

export default function AgencyUpgrade() {
  const outletContext = useOutletContext<{ agencyMe?: AgencyActorMeResponse | null } | null>();
  const agencyMe = outletContext?.agencyMe;

  const [billingCycle, setBillingCycle] = useState<"monthly" | "annual">("monthly");
  const [showEnterpriseModal, setShowEnterpriseModal] = useState(false);
  const [selectedPlan, setSelectedPlan] = useState<"free" | "pro" | "enterprise">("pro");

  const [companyName, setCompanyName] = useState("");
  const [gstNumber, setGstNumber] = useState("");
  const [reraNumber, setReraNumber] = useState("");
  const [city, setCity] = useState("");
  const [stateVal, setStateVal] = useState("");
  const [officeAddress, setOfficeAddress] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [localMode, setLocalMode] = useState<string | null>(null);

  const isPaid = (localMode || agencyMe?.operating_mode) === "paid_tenant";

  const handleUpgrade = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const res = await agencyUpgradeToPaid({
        company_name: companyName.trim() || undefined,
        gst_number: gstNumber.trim() || undefined,
        rera_registration_number: reraNumber.trim() || undefined,
        city: city.trim() || undefined,
        state: stateVal.trim() || undefined,
        office_address: officeAddress.trim() || undefined,
      });
      setLocalMode("paid_tenant");
      if (agencyMe) {
        updateCachedAgencyActorMe({
          ...agencyMe,
          operating_mode: "paid_tenant",
          tenant_id: res.tenant_id || agencyMe.tenant_id,
        });
        window.dispatchEvent(new CustomEvent("agency:auth-changed"));
      }
      setSuccess(
        res.message ||
          "🎉 Congratulations! Agency successfully upgraded to Agency Pro Workspace (₹2,499/mo). Your independent CRM workspace is now active!"
      );
      setTimeout(() => {
        window.location.reload();
      }, 1500);
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to upgrade agency workspace.");
    } finally {
      setSubmitting(false);
    }
  };

  const scrollToForm = () => {
    document.getElementById("agency-upgrade-form")?.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <div className="agency-upgrade-page">
      {/* ─── Header & Billing Cycle Switch ─── */}
      <PageHeader
        badge={
          <div className="agency-upgrade-badge">
            <ZapIcon size={14} /> Agency Subscription Tiers
          </div>
        }
        title="Upgrade Agency Workspace"
        subtitle="Choose the right subscription for your brokerage: stay on Free Collaboration or upgrade to a dedicated CRM workspace."
        actions={
          <div className="agency-segmented" role="group" aria-label="Billing cycle">
            <button
              type="button"
              onClick={() => setBillingCycle("monthly")}
              className={`agency-segmented-btn ${billingCycle === "monthly" ? "is-active" : ""}`}
              aria-pressed={billingCycle === "monthly"}
            >
              Monthly
            </button>
            <button
              type="button"
              onClick={() => setBillingCycle("annual")}
              className={`agency-segmented-btn ${billingCycle === "annual" ? "is-active" : ""}`}
              aria-pressed={billingCycle === "annual"}
            >
              <span>Annual</span>
              <span className="agency-segmented-chip">Save 20%</span>
            </button>
          </div>
        }
      />

      {success && (
        <div className="agency-login-alert is-success" role="status">
          <CheckCircleIcon size={18} />
          <span>{success}</span>
        </div>
      )}

      {error && (
        <div className="agency-login-alert" role="alert">
          <AlertCircleIcon size={18} />
          <span>{error}</span>
        </div>
      )}

      {/* ─── Plan Comparison Cards (3 Tiers with Level Alignment) ─── */}
      <div className="agency-plan-grid">
        {/* Tier 1: Free Collaboration */}
        <div
          onClick={() => setSelectedPlan("free")}
          className={`agency-plan-card ${!isPaid && selectedPlan === "free" ? "is-selected" : ""}`}
        >
          <div className="agency-plan-tags">
            {!isPaid ? <span className="agency-plan-tag is-accent">CURRENT PLAN</span> : <span />}
          </div>

          <div className="agency-plan-title">
            <h3>Free Collaboration</h3>
          </div>

          <div className="agency-plan-desc">
            <p>
              Essential B2B partner workspace to collaborate with real estate companies and co-broke properties.
            </p>
          </div>

          <div className="agency-plan-divider" />

          <div className="agency-plan-price">
            <span className="agency-plan-amount">₹0</span>
            <span className="ag-meta-lg"> / free forever</span>
          </div>

          <div className="agency-plan-features">
            <div className="agency-plan-feature">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Up to 5 Team Members</strong> on agency roster</span>
            </div>
            <div className="agency-plan-feature">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Company Shared Inventory</strong> access</span>
            </div>
            <div className="agency-plan-feature">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Site Visit Walkthroughs</strong> &amp; feedback</span>
            </div>
            <div className="agency-plan-feature">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Client Offers &amp; Counteroffers</strong></span>
            </div>
            <div className="agency-plan-feature">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Digital Agreement Signing</strong> &amp; token proof</span>
            </div>
            <div className="agency-plan-feature">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Commission &amp; Brokerage Ledger</strong></span>
            </div>
            <div className="agency-plan-feature is-excluded">
              <span className="agency-plan-check is-none" aria-hidden="true">—</span>
              <span>Independent Real Estate CRM suite</span>
            </div>
            <div className="agency-plan-feature is-excluded">
              <span className="agency-plan-check is-none" aria-hidden="true">—</span>
              <span>Direct Property Listings &amp; Inventory</span>
            </div>
            <div className="agency-plan-feature is-excluded">
              <span className="agency-plan-check is-none" aria-hidden="true">—</span>
              <span>Owner Mandates &amp; Owner Portal</span>
            </div>
          </div>

          <div className="agency-plan-cta">
            <button type="button" className="agency-btn-secondary agency-plan-btn is-static" disabled>
              {isPaid ? "Included in Workspace" : "Active Plan"}
            </button>
          </div>
        </div>

        {/* Tier 2: Paid Dedicated Workspace (PRO) */}
        <div
          onClick={() => {
            setSelectedPlan("pro");
            if (!isPaid) scrollToForm();
          }}
          className={`agency-plan-card is-featured ${
            isPaid ? "is-current" : selectedPlan === "pro" ? "is-selected" : ""
          }`}
        >
          <div className="agency-plan-tags">
            {isPaid ? (
              <div className="agency-plan-tag-row">
                <span className="agency-plan-tag is-success">
                  <CheckIcon size={12} /> CURRENT PLAN
                </span>
                <span className="agency-plan-tag is-accent">ACTIVE WORKSPACE</span>
              </div>
            ) : (
              <div className="agency-plan-tag-row">
                <span className="agency-plan-tag is-solid">
                  <ZapIcon size={12} /> MOST POPULAR
                </span>
                {selectedPlan === "pro" && <span className="agency-plan-tag is-accent">SELECTED</span>}
              </div>
            )}
          </div>

          <div className="agency-plan-title">
            <h3>Agency Pro Workspace</h3>
            <ZapIcon size={16} className="ag-tone-warning" />
          </div>

          <div className="agency-plan-desc">
            <p>
              Full standalone Real Estate CRM workspace with unlimited team members, direct listing management, and owner mandates.
            </p>
          </div>

          <div className="agency-plan-divider" />

          <div className="agency-plan-price">
            <span className="agency-plan-amount is-accent">
              {billingCycle === "annual" ? "₹1,999" : "₹2,499"}
            </span>
            <span className="ag-meta-lg">
              / month {billingCycle === "annual" ? "(billed annually)" : ""}
            </span>
          </div>

          <div className="agency-plan-features">
            <div className="agency-plan-feature is-strong">
              <span className="agency-plan-check is-accent" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Everything in Free Collaboration</strong></span>
            </div>
            <div className="agency-plan-feature is-strong">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Unlimited Team Members &amp; Agents</strong> (no seat limits)</span>
            </div>
            <div className="agency-plan-feature is-strong">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Independent Real Estate CRM Suite</strong> (Deals, Leads, Pipelines)</span>
            </div>
            <div className="agency-plan-feature is-strong">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Direct Property Inventory &amp; Listings</strong> (publish own properties)</span>
            </div>
            <div className="agency-plan-feature is-strong">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Direct Owner Mandates &amp; dedicated Owner Portal</strong></span>
            </div>
            <div className="agency-plan-feature is-strong">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Dedicated Tenant Isolation</strong> &amp; Dual Portal Login</span>
            </div>
            <div className="agency-plan-feature is-strong">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Preserves All Existing Data</strong> (leads, offers, agreements, commissions)</span>
            </div>
            <div className="agency-plan-feature is-strong">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Priority Support &amp; Analytics</strong></span>
            </div>
          </div>

          <div className="agency-plan-cta">
            {isPaid ? (
              <button type="button" className="agency-btn-action agency-plan-btn is-active-plan" disabled>
                <CheckIcon size={14} /> Currently Active Plan
              </button>
            ) : (
              <button
                type="button"
                className="agency-btn-action agency-plan-btn"
                onClick={() => {
                  setSelectedPlan("pro");
                  scrollToForm();
                }}
              >
                Upgrade to Agency Pro →
              </button>
            )}
          </div>
        </div>

        {/* Tier 3: Enterprise Brokerage Network */}
        <div
          onClick={() => {
            setSelectedPlan("enterprise");
            setShowEnterpriseModal(true);
          }}
          className={`agency-plan-card ${selectedPlan === "enterprise" ? "is-selected" : ""}`}
        >
          <div className="agency-plan-tags">
            <span className="agency-plan-tag">ENTERPRISE</span>
          </div>

          <div className="agency-plan-title">
            <h3>Enterprise Network</h3>
          </div>

          <div className="agency-plan-desc">
            <p>
              For multi-branch brokerages, franchise networks, and high-volume real estate advisory firms.
            </p>
          </div>

          <div className="agency-plan-divider" />

          <div className="agency-plan-price">
            <span className="agency-plan-amount">
              {billingCycle === "annual" ? "₹5,999" : "₹6,999"}
            </span>
            <span className="ag-meta-lg"> / month</span>
          </div>

          <div className="agency-plan-features">
            <div className="agency-plan-feature">
              <span className="agency-plan-check is-accent" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Everything in Agency Pro</strong></span>
            </div>
            <div className="agency-plan-feature">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Multi-Branch &amp; Multi-City Hierarchy</strong></span>
            </div>
            <div className="agency-plan-feature">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Custom REST API &amp; Webhooks</strong></span>
            </div>
            <div className="agency-plan-feature">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>White-Label Domain &amp; Client Branding</strong></span>
            </div>
            <div className="agency-plan-feature">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Custom Commission Rules &amp; Tiered Splits</strong></span>
            </div>
            <div className="agency-plan-feature">
              <span className="agency-plan-check" aria-hidden="true"><CheckIcon size={12} /></span>
              <span><strong>Dedicated Account Manager &amp; 99.9% SLA</strong></span>
            </div>
          </div>

          <div className="agency-plan-cta">
            <button
              type="button"
              className="agency-btn-secondary agency-plan-btn"
              onClick={() => setShowEnterpriseModal(true)}
            >
              Contact Enterprise Sales
            </button>
          </div>
        </div>
      </div>

      {/* ─── Detailed Feature Comparison Matrix ─── */}
      <div className="agency-card agency-compare-card">
        <div className="agency-compare-head">
          <h2 className="agency-card-title">Plan Feature Comparison</h2>
          <p className="agency-card-desc">
            Detailed feature breakdown across Free Collaboration, Agency Pro, and Enterprise.
          </p>
        </div>

        <div className="agency-table-wrap">
          <table className="agency-table agency-compare-table">
            <thead>
              <tr>
                <th scope="col">CAPABILITY / FEATURE</th>
                <th scope="col">FREE COLLABORATION</th>
                <th scope="col" className="is-pro">AGENCY PRO (PAID)</th>
                <th scope="col">ENTERPRISE</th>
              </tr>
            </thead>
            <tbody>
              {[
                { feature: "Team Member / Agent Seats", free: "Max 5 Members", pro: "Unlimited", ent: "Unlimited (Multi-branch)", proHighlight: true },
                { feature: "Company Co-Broking & Shared Inventory", free: "✓ Included", pro: "✓ Included", ent: "✓ Included" },
                { feature: "Lead & Client Matching", free: "✓ Included", pro: "✓ Included", ent: "✓ Included" },
                { feature: "Site Visit Walkthroughs & Client Offers", free: "✓ Included", pro: "✓ Included", ent: "✓ Included" },
                { feature: "Digital Agreement Signing & Payment Proof", free: "✓ Included", pro: "✓ Included", ent: "✓ Included" },
                { feature: "Commissions & Brokerage Ledger", free: "✓ Included", pro: "✓ Included", ent: "✓ Advanced Splits" },
                { feature: "Independent Real Estate CRM Suite", free: "—", pro: "✓ Full CRM Suite", ent: "✓ Full CRM Suite", proHighlight: true },
                { feature: "Direct Property Listings & Publishing", free: "—", pro: "✓ Direct Publishing", ent: "✓ Multi-city Inventory", proHighlight: true },
                { feature: "Property Owner Mandates & Owner Portal", free: "—", pro: "✓ Dedicated Portal", ent: "✓ White-Label Portal", proHighlight: true },
                { feature: "Dedicated Tenant Isolation & Dual Login", free: "—", pro: "✓ Dedicated Tenant", ent: "✓ Dedicated Tenant", proHighlight: true },
                { feature: "Support & Account Management", free: "Standard", pro: "Priority Support", ent: "24/7 Dedicated Manager", proHighlight: true },
              ].map((row) => (
                <tr key={row.feature}>
                  <th scope="row">{row.feature}</th>
                  <td className={row.free.startsWith("✓") ? "is-yes" : "is-muted"}>{row.free}</td>
                  <td className={`is-pro ${row.proHighlight ? "is-highlight" : "is-yes"}`}>{row.pro}</td>
                  <td className={row.ent.startsWith("✓") ? "is-yes" : ""}>{row.ent}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* ─── Upgrade Registration Form ─── */}
      <div id="agency-upgrade-form" className="agency-card agency-upgrade-card">
        <div className="agency-card-head">
          <div>
            <h2 className="agency-card-title agency-upgrade-card-title">
              <ZapIcon size={18} className="ag-tone-warning" /> Complete Paid Workspace Registration
            </h2>
            <p className="agency-card-desc">
              Preserves your agency code <strong>({agencyMe?.agency_code || "AGY"})</strong>, all existing company connections, client leads, and commission history.
            </p>
          </div>
        </div>

        {isPaid ? (
          <div className="agency-upgrade-active">
            <CheckCircleIcon size={32} className="ag-tone-success" />
            <div>
              <div className="agency-upgrade-active-head">
                <strong>Agency Pro Workspace Active</strong>
                <span className="agency-plan-tag is-success-solid">₹2,499 / mo Plan Active</span>
              </div>
              <p>
                Your agency operates on a dedicated independent CRM workspace with unlimited team members, direct property inventory &amp; publishing, owner mandates, and priority support.
              </p>
            </div>
          </div>
        ) : (
          <form onSubmit={handleUpgrade} className="agency-upgrade-form">
            <div className="agency-form-grid-auto">
              <div className="agency-form-group">
                <label htmlFor="agency-upgrade-company">Legal Agency / Company Name</label>
                <input
                  id="agency-upgrade-company"
                  type="text"
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                  placeholder={agencyMe?.display_name || "e.g. Rock's Real Estate Pvt Ltd"}
                  className="agency-form-control"
                />
              </div>
              <div className="agency-form-group">
                <label htmlFor="agency-upgrade-rera">RERA Registration No. (Optional)</label>
                <input
                  id="agency-upgrade-rera"
                  type="text"
                  value={reraNumber}
                  onChange={(e) => setReraNumber(e.target.value)}
                  placeholder="e.g. PRM/KA/RERA/1251/..."
                  className="agency-form-control"
                />
              </div>
            </div>

            <div className="agency-form-grid-auto is-narrow">
              <div className="agency-form-group">
                <label htmlFor="agency-upgrade-gst">GST Number (Optional)</label>
                <input
                  id="agency-upgrade-gst"
                  type="text"
                  value={gstNumber}
                  onChange={(e) => setGstNumber(e.target.value)}
                  placeholder="22AAAAA0000A1Z5"
                  className="agency-form-control"
                />
              </div>
              <div className="agency-form-group">
                <label htmlFor="agency-upgrade-city">City</label>
                <input
                  id="agency-upgrade-city"
                  type="text"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  placeholder="e.g. Hyderabad"
                  className="agency-form-control"
                />
              </div>
              <div className="agency-form-group">
                <label htmlFor="agency-upgrade-state">State</label>
                <input
                  id="agency-upgrade-state"
                  type="text"
                  value={stateVal}
                  onChange={(e) => setStateVal(e.target.value)}
                  placeholder="e.g. Telangana"
                  className="agency-form-control"
                />
              </div>
            </div>

            <div className="agency-form-group">
              <label htmlFor="agency-upgrade-address">Office Address</label>
              <textarea
                id="agency-upgrade-address"
                rows={2}
                value={officeAddress}
                onChange={(e) => setOfficeAddress(e.target.value)}
                placeholder="Suite / Floor, Commercial Complex, Area..."
                className="agency-form-textarea"
              />
            </div>

            <div className="agency-upgrade-form-foot">
              <div className="ag-meta-lg">
                Selected Tier: <strong className="ag-tone-accent">Agency Pro Workspace</strong> ({billingCycle === "annual" ? "₹1,999/mo billed annually" : "₹2,499/mo"})
              </div>
              <button type="submit" className="agency-btn-action agency-upgrade-submit" disabled={submitting}>
                {submitting ? "Provisioning Workspace..." : "Confirm & Launch Paid Workspace →"}
              </button>
            </div>
          </form>
        )}
      </div>

      {/* Enterprise Contact Modal */}
      {showEnterpriseModal && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => setShowEnterpriseModal(false)}>
          <div
            className="agency-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="agency-enterprise-title"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="agency-modal-head">
              <div>
                <h3 id="agency-enterprise-title">Enterprise Brokerage Inquiries</h3>
                <p className="agency-card-desc">For multi-city networks, custom APIs, and white-label setups.</p>
              </div>
              <button
                type="button"
                className="agency-toggle-btn"
                onClick={() => setShowEnterpriseModal(false)}
                aria-label="Close"
              >
                <XIcon size={18} />
              </button>
            </div>
            <div className="agency-modal-body">
              <p className="agency-confirm-text">
                Our enterprise architecture team assists large brokerages with custom branch rollouts, data migrations, RERA compliance workflows, and API integrations.
              </p>
              <div className="agency-contact-card">
                <div className="ag-meta-lg">Enterprise Sales Direct Desk:</div>
                <div className="agency-contact-card-value">sales@scuilone.com</div>
                <div className="agency-contact-card-sub">Phone: +91 (800) 234-5678 · Mon–Sat 9AM–7PM IST</div>
              </div>
            </div>
            <div className="agency-modal-foot">
              <button type="button" className="agency-btn-action" onClick={() => setShowEnterpriseModal(false)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
