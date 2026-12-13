import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import type { Lead, LeadConvertRequest, LeadConvertResponse } from "../../types/lead";
import { convertLead } from "../../services/leadService";
import { getIndustryConfig } from "../../config/industryConfig";

interface LeadConvertModalProps {
  lead: Lead;
  industrySlug: string;
  onClose: () => void;
  onConverted: (result: LeadConvertResponse) => void;
}

const DEFAULT_STAGES = [
  "Qualification",
  "Needs Analysis",
  "Proposal",
  "Negotiation",
  "Closed Won",
];

export default function LeadConvertModal({
  lead,
  industrySlug,
  onClose,
  onConverted,
}: LeadConvertModalProps) {
  const industryConfig = getIndustryConfig(industrySlug);
  const isRealEstate = industrySlug === "real-estate";
  const isSoftware = industrySlug.includes("software");

  const [createAccount, setCreateAccount] = useState(true);
  const [accountName, setAccountName] = useState(
    lead.full_name ? `${lead.full_name.trim()}` : ""
  );
  const [createDeal, setCreateDeal] = useState(true);
  const [dealName, setDealName] = useState(
    lead.full_name ? `${lead.full_name.trim()} — ${industryConfig.dealLabel.replace(/s$/, "")}` : ""
  );
  const [dealAmount, setDealAmount] = useState("");
  const [dealStage, setDealStage] = useState("Qualification");
  const [expectedCloseDate, setExpectedCloseDate] = useState("");
  const [createSoftwareReq, setCreateSoftwareReq] = useState(false);
  const [softwareReqTitle, setSoftwareReqTitle] = useState(
    lead.full_name ? `${lead.full_name.trim()} — Software Requirement` : ""
  );
  const [softwareType, setSoftwareType] = useState("Web Application");
  const [notes, setNotes] = useState(lead.notes || "");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<LeadConvertResponse | null>(null);

  const alreadyConverted = lead.status === "Converted";

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (loading || alreadyConverted) return;

    if (createAccount && !accountName.trim()) {
      setError(`Please provide a name for the converted ${industryConfig.accountLabel.replace(/s$/, "")}.`);
      return;
    }
    if (createDeal && !dealName.trim()) {
      setError("Please provide a deal title.");
      return;
    }
    if (createDeal && dealAmount.trim()) {
      const parsed = Number(dealAmount);
      if (Number.isNaN(parsed) || parsed < 0) {
        setError("Deal amount must be a valid non-negative number.");
        return;
      }
    }

    setLoading(true);
    setError(null);

    try {
      const payload: LeadConvertRequest = {
        create_account: createAccount,
        account_name: createAccount ? accountName.trim() : null,
        create_deal: createDeal,
        deal_name: createDeal ? dealName.trim() : null,
        deal_amount:
          createDeal && dealAmount.trim() !== "" ? Number(dealAmount) : null,
        deal_stage: dealStage,
        expected_close_date: expectedCloseDate ? expectedCloseDate : null,
        notes: notes.trim() || null,
        create_software_requirement: isSoftware ? createSoftwareReq : false,
        software_requirement_title:
          isSoftware && createSoftwareReq ? softwareReqTitle.trim() || null : null,
        software_type: isSoftware && createSoftwareReq ? softwareType || null : null,
      };
      const response = await convertLead(lead.id, payload);
      setResult(response);
      onConverted(response);
    } catch (err: any) {
      const status = err?.response?.status ?? err?.status;
      const detail =
        err?.response?.data?.detail ||
        err?.response?.data?.message ||
        err?.message;
      if (status === 409) {
        setError(detail || "This lead has already been converted.");
      } else if (status === 403) {
        setError(detail || "You do not have permission to convert leads.");
      } else {
        setError(detail || "Failed to convert lead. Please try again.");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div
        className="modal-content leads-modal-content lead-convert-modal"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-header">
          <div>
            <h2>Convert Lead</h2>
            <p className="lead-convert-subtitle">
              {isRealEstate
                ? "Convert lead into Contact, Owner / Builder Account, and Property Deal via backend workflow"
                : `Convert ${lead.full_name} into ${industryConfig.contactLabel}, ${industryConfig.accountLabel}, and ${industryConfig.dealLabel}`}
            </p>
          </div>
          <button type="button" className="btn-close" onClick={onClose} aria-label="Close">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        <div className="modal-body lead-convert-body">
          <div className="lead-convert-summary-bar">
            <div>
              <strong>{lead.full_name}</strong>
              <span>{lead.email || lead.phone || "No contact info"}</span>
            </div>
            <span className={`lead-status-badge ${alreadyConverted ? "status-converted" : "status-qualified"}`}>
              {lead.status}
            </span>
          </div>

          {error && (
            <div className="lead-convert-alert error" role="alert">
              {error}
            </div>
          )}

          {result ? (
            <div className="lead-convert-success-card">
              <div className="lead-convert-success-header">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="20" height="20">
                  <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
                  <polyline points="22 4 12 14.01 9 11.01" />
                </svg>
                <h3>Lead Converted Successfully</h3>
              </div>
              <div className="lead-convert-result-grid">
                <div className="lead-convert-result-item">
                  <span className="label">Lead Status</span>
                  <strong>{result.lead_status}</strong>
                </div>
                <div className="lead-convert-result-item">
                  <span className="label">Contact ({result.contact_created ? "Created" : "Linked Existing"})</span>
                  <code>{result.contact_id}</code>
                </div>
                {result.account_id && (
                  <div className="lead-convert-result-item">
                    <span className="label">
                      {industryConfig.accountLabel} ({result.account_created ? "Created" : "Linked"})
                    </span>
                    <code>{result.account_id}</code>
                  </div>
                )}
                {result.deal_id && (
                  <div className="lead-convert-result-item">
                    <span className="label">
                      {industryConfig.dealLabel} ({result.deal_created ? "Created" : "Linked"})
                    </span>
                    <code>{result.deal_id}</code>
                  </div>
                )}
                {result.software_requirement_id && (
                  <div className="lead-convert-result-item">
                    <span className="label">
                      Software Requirement ({result.software_requirement_created ? "Created" : "Linked"})
                    </span>
                    <code>{result.software_requirement_id}</code>
                  </div>
                )}
              </div>

              <div className="lead-convert-quick-links">
                <Link to={`/${industrySlug}/contacts`} className="btn-secondary" onClick={onClose}>
                  View {industryConfig.contactLabel}
                </Link>
                {result.account_id && (
                  <Link to={`/${industrySlug}/accounts`} className="btn-secondary" onClick={onClose}>
                    View {industryConfig.accountLabel}
                  </Link>
                )}
                {result.deal_id && (
                  <Link to={`/${industrySlug}/deals`} className="btn-secondary" onClick={onClose}>
                    View {industryConfig.dealLabel}
                  </Link>
                )}
                {result.software_requirement_id && (
                  <Link to={`/${industrySlug}/software-requirements`} className="btn-secondary" onClick={onClose}>
                    View Software Requirements
                  </Link>
                )}
                {isRealEstate && (
                  <Link
                    to={`/${industrySlug}/owner-dashboard`}
                    state={{ prefillOwner: { full_name: lead.full_name, email: lead.email || "", phone: lead.phone || "" } }}
                    className="btn-primary"
                    onClick={onClose}
                  >
                    Provision Managed Property Owner
                  </Link>
                )}
              </div>
            </div>
          ) : alreadyConverted ? (
            <div className="lead-convert-alert info">
              This lead is already marked as <strong>Converted</strong>. Open Lead Details to inspect linked records and conversion history.
            </div>
          ) : (
            <form id="lead-convert-form" onSubmit={handleSubmit} className="lead-convert-form">
              <div className="lead-convert-section">
                <label className="lead-convert-checkbox-row">
                  <input
                    type="checkbox"
                    checked={createAccount}
                    onChange={(e) => setCreateAccount(e.target.checked)}
                    disabled={loading}
                  />
                  <span>
                    Create / link {industryConfig.accountLabel}{" "}
                    {isRealEstate ? "(Owner / Builder record)" : "account"}
                  </span>
                </label>

                {createAccount && (
                  <div className="form-group">
                    <label htmlFor="convert-account-name">
                      {isRealEstate ? "Owner / Builder Account Name" : "Account Name"}
                    </label>
                    <input
                      id="convert-account-name"
                      type="text"
                      value={accountName}
                      onChange={(e) => setAccountName(e.target.value)}
                      placeholder="Enter owner or business account name"
                      disabled={loading}
                      required={createAccount}
                    />
                  </div>
                )}
              </div>

              <div className="lead-convert-section">
                <label className="lead-convert-checkbox-row">
                  <input
                    type="checkbox"
                    checked={createDeal}
                    onChange={(e) => setCreateDeal(e.target.checked)}
                    disabled={loading}
                  />
                  <span>Create {industryConfig.dealLabel.replace(/s$/, "")} opportunity</span>
                </label>

                {createDeal && (
                  <div className="lead-convert-grid">
                    <div className="form-group lead-convert-span-2">
                      <label htmlFor="convert-deal-name">Deal Title</label>
                      <input
                        id="convert-deal-name"
                        type="text"
                        value={dealName}
                        onChange={(e) => setDealName(e.target.value)}
                        placeholder="Enter deal name"
                        disabled={loading}
                        required={createDeal}
                      />
                    </div>

                    <div className="form-group">
                      <label htmlFor="convert-deal-amount">Estimated Value</label>
                      <input
                        id="convert-deal-amount"
                        type="number"
                        min="0"
                        step="0.01"
                        value={dealAmount}
                        onChange={(e) => setDealAmount(e.target.value)}
                        placeholder="0.00"
                        disabled={loading}
                      />
                    </div>

                    <div className="form-group">
                      <label htmlFor="convert-deal-stage">Initial Stage</label>
                      <select
                        id="convert-deal-stage"
                        value={dealStage}
                        onChange={(e) => setDealStage(e.target.value)}
                        disabled={loading}
                      >
                        {DEFAULT_STAGES.map((st) => (
                          <option key={st} value={st}>
                            {st}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div className="form-group">
                      <label htmlFor="convert-close-date">Expected Close Date</label>
                      <input
                        id="convert-close-date"
                        type="date"
                        value={expectedCloseDate}
                        onChange={(e) => setExpectedCloseDate(e.target.value)}
                        disabled={loading}
                      />
                    </div>
                  </div>
                )}
              </div>

              {isSoftware && (
                <div className="lead-convert-section">
                  <label className="lead-convert-checkbox-row">
                    <input
                      type="checkbox"
                      checked={createSoftwareReq}
                      onChange={(e) => setCreateSoftwareReq(e.target.checked)}
                      disabled={loading}
                    />
                    <span>Create Software Requirement from this lead</span>
                  </label>

                  {createSoftwareReq && (
                    <div className="lead-convert-grid">
                      <div className="form-group lead-convert-span-2">
                        <label htmlFor="convert-sw-req-title">Requirement Title</label>
                        <input
                          id="convert-sw-req-title"
                          type="text"
                          value={softwareReqTitle}
                          onChange={(e) => setSoftwareReqTitle(e.target.value)}
                          placeholder="e.g. Web & Mobile Platform Build"
                          disabled={loading}
                        />
                      </div>
                      <div className="form-group">
                        <label htmlFor="convert-sw-type">Software Type</label>
                        <input
                          id="convert-sw-type"
                          type="text"
                          value={softwareType}
                          onChange={(e) => setSoftwareType(e.target.value)}
                          placeholder="Web Application"
                          disabled={loading}
                        />
                      </div>
                    </div>
                  )}
                </div>
              )}

              <div className="form-group">
                <label htmlFor="convert-notes">Conversion Notes</label>
                <textarea
                  id="convert-notes"
                  rows={3}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Optional conversion notes attached to contact/deal..."
                  disabled={loading}
                />
              </div>
            </form>
          )}
        </div>

        <div className="modal-footer">
          <button type="button" className="btn-secondary" onClick={onClose}>
            {result ? "Done" : "Cancel"}
          </button>
          {!result && !alreadyConverted && (
            <button
              type="submit"
              form="lead-convert-form"
              className="btn-primary"
              disabled={loading}
            >
              {loading ? "Converting..." : "Convert Lead"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
