import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { getAccounts } from "../../services/accountService";
import { getProperties } from "../../services/propertyService";
import { listRentalAgreements, listRentalPayments } from "../../services/rentalService";
import { hasFeaturePermission } from "../../utils/modulePermissions";
import {
  createOwnerMandate,
  createOwnerPayout,
  createPropertyOwner,
  markOwnerPayoutPaid,
} from "../../services/ownerPortalService";
import type { Account } from "../../types/account";
import type { Property } from "../../types/property";
import type { RentalAgreement, RentalPayment } from "../../types/rental";
import type {
  CollectionAuthority,
  ManagementFeeType,
  RegisteredMandateRecord,
  RegisteredOwnerRecord,
  RegisteredPayoutRecord,
} from "../../types/ownerPortal";
import "./OwnerPortal.css";

type ActiveTab = "owners" | "mandates" | "payouts" | "crm-accounts";

/** Backend rule (owner payouts): only Verified Rent payments are paid out - never deposits or other receipts. */
const isPayoutEligiblePayment = (payment: RentalPayment): boolean =>
  payment.status === "Verified" && payment.payment_type === "Rent";

const formatMoney = (value: string | number): string => {
  const amount = typeof value === "number" ? value : Number(value);
  return Number.isFinite(amount)
    ? amount.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : String(value);
};

function getTenantStorageSuffix(): string {
  try {
    const raw = sessionStorage.getItem("tenant") || localStorage.getItem("tenant");
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed?.id) return String(parsed.id);
    }
  } catch {}
  return "default";
}

function readCachedList<T>(key: string): T[] {
  try {
    const raw = localStorage.getItem(`${key}_${getTenantStorageSuffix()}`);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function writeCachedList<T>(key: string, items: T[]): void {
  try {
    localStorage.setItem(
      `${key}_${getTenantStorageSuffix()}`,
      JSON.stringify(items.slice(0, 50))
    );
  } catch {}
}

export default function CrmOwnersConsole() {
  const { industry = "real-estate" } = useParams();
  const location = useLocation();
  const prefill = (
    location.state as {
      prefillOwner?: { full_name?: string; email?: string; phone?: string };
    } | null
  )?.prefillOwner;

  /**
   * Owner finance is permissioned per action by the backend (display gating only; the API re-checks every request):
   * owner.manage (create owners + portal access), owner_mandate.manage, owner_payout.manage (record / mark paid).
   * These are granted to Tenant Owner and Tenant Admin only.
   */
  const canManageOwners = hasFeaturePermission("owner.manage");
  const canManageMandates = hasFeaturePermission("owner_mandate.manage");
  const canManagePayouts = hasFeaturePermission("owner_payout.manage");

  const [activeTab, setActiveTab] = useState<ActiveTab>("owners");

  // Existing CRM data from verified GET endpoints
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [properties, setProperties] = useState<Property[]>([]);
  const [rentals, setRentals] = useState<RentalAgreement[]>([]);
  const [loadingContext, setLoadingContext] = useState(true);
  const [contextError, setContextError] = useState<string | null>(null);

  // Locally tracked records created via backend POST endpoints
  // (Backend finance_portals.py currently provides POST write endpoints without staff GET list endpoints)
  const [registeredOwners, setRegisteredOwners] = useState<RegisteredOwnerRecord[]>(
    () => readCachedList<RegisteredOwnerRecord>("scuilone_registered_owners")
  );
  const [registeredMandates, setRegisteredMandates] = useState<RegisteredMandateRecord[]>(
    () => readCachedList<RegisteredMandateRecord>("scuilone_registered_mandates")
  );
  const [registeredPayouts, setRegisteredPayouts] = useState<RegisteredPayoutRecord[]>(
    () => readCachedList<RegisteredPayoutRecord>("scuilone_registered_payouts")
  );

  // Tab 1: Create Property Owner form state
  const [ownerFullName, setOwnerFullName] = useState(prefill?.full_name || "");
  const [ownerEmail, setOwnerEmail] = useState(prefill?.email || "");
  const [ownerPhone, setOwnerPhone] = useState(prefill?.phone || "");
  const [ownerPan, setOwnerPan] = useState("");
  const [ownerPortalPassword, setOwnerPortalPassword] = useState("");
  const [ownerBankUpi, setOwnerBankUpi] = useState("");
  const [ownerSaving, setOwnerSaving] = useState(false);

  // Tab 2: Create Owner Mandate form state
  const [mandateOwnerId, setMandateOwnerId] = useState("");
  const [mandatePropertyId, setMandatePropertyId] = useState("");
  const [mandateFeeType, setMandateFeeType] = useState<ManagementFeeType>("percentage");
  const [mandateFeeValue, setMandateFeeValue] = useState("10");
  const [mandateAuthority, setMandateAuthority] =
    useState<CollectionAuthority>("authorized_collection");
  const [mandateNoticeDays, setMandateNoticeDays] = useState("30");
  const [mandateText, setMandateText] = useState("");
  const [mandateStartsAt, setMandateStartsAt] = useState("");
  const [mandateExpiresAt, setMandateExpiresAt] = useState("");
  const [mandateSaving, setMandateSaving] = useState(false);

  // Tab 3: Record Payout + Mark Paid form state
  const [payoutMandateId, setPayoutMandateId] = useState("");
  const [payoutRentalId, setPayoutRentalId] = useState("");
  const [payoutPaymentId, setPayoutPaymentId] = useState("");
  const [agreementPayments, setAgreementPayments] = useState<RentalPayment[]>([]);
  const [paymentsLoading, setPaymentsLoading] = useState(false);
  const [paymentsError, setPaymentsError] = useState<string | null>(null);
  const [paymentsReloadKey, setPaymentsReloadKey] = useState(0);
  const [payoutCommissionDeduction, setPayoutCommissionDeduction] = useState("0");
  const [payoutApprovedExpenses, setPayoutApprovedExpenses] = useState("0");
  const [payoutNotes, setPayoutNotes] = useState("");
  const [payoutSaving, setPayoutSaving] = useState(false);

  const [markPaidLedgerId, setMarkPaidLedgerId] = useState("");
  const [bankRefInput, setBankRefInput] = useState("");
  const [markPaidNotes, setMarkPaidNotes] = useState("");
  const [markPaidSaving, setMarkPaidSaving] = useState(false);

  const [feedback, setFeedback] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);

  const loadWorkspaceData = useCallback(async () => {
    setLoadingContext(true);
    setContextError(null);
    try {
      const [accs, props, agreements] = await Promise.all([
        getAccounts().catch(() => []),
        getProperties({ limit: 100 }).catch(() => []),
        listRentalAgreements().catch(() => []),
      ]);
      setAccounts(accs);
      setProperties(props);
      setRentals(agreements);
    } catch (err) {
      setContextError(
        err instanceof Error ? err.message : "Failed to load Real Estate records."
      );
    } finally {
      setLoadingContext(false);
    }
  }, []);

  useEffect(() => {
    loadWorkspaceData();
  }, [loadWorkspaceData]);

  const handleCreateOwner = async (e: FormEvent) => {
    e.preventDefault();
    if (!canManageOwners) {
      setFeedback({ type: "error", text: "You do not have permission to create property owners." });
      return;
    }
    if (!ownerFullName.trim() || !ownerEmail.trim()) {
      setFeedback({ type: "error", text: "Owner Full Name and Email are required." });
      return;
    }
    if (ownerPortalPassword && ownerPortalPassword.length < 12) {
      setFeedback({
        type: "error",
        text: "If specifying a portal password, it must be at least 12 characters.",
      });
      return;
    }

    setOwnerSaving(true);
    setFeedback(null);
    try {
      const res = await createPropertyOwner({
        full_name: ownerFullName.trim(),
        email: ownerEmail.trim().toLowerCase(),
        phone: ownerPhone.trim() || null,
        pan_number: ownerPan.trim() || null,
        portal_password: ownerPortalPassword || null,
        payout_details: ownerBankUpi.trim()
          ? { bank_or_upi_reference: ownerBankUpi.trim() }
          : null,
      });

      const created: RegisteredOwnerRecord = {
        id: res.id,
        full_name: res.full_name,
        email: ownerEmail.trim().toLowerCase(),
        phone: ownerPhone.trim() || undefined,
        portal_enabled: res.portal_enabled,
        email_sent: res.email_sent,
        created_at: new Date().toISOString(),
      };
      const updated = [created, ...registeredOwners.filter((o) => o.id !== created.id)];
      setRegisteredOwners(updated);
      writeCachedList("scuilone_registered_owners", updated);
      setMandateOwnerId(res.id);

      setFeedback({
        type: "success",
        text: `Property Owner "${res.full_name}" created (ID: ${res.id}). Portal ${
          res.portal_enabled ? "enabled" : "pending"
        }${res.email_sent ? " & welcome email sent" : ""}.`,
      });
      setOwnerFullName("");
      setOwnerEmail("");
      setOwnerPhone("");
      setOwnerPan("");
      setOwnerPortalPassword("");
      setOwnerBankUpi("");
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to register Property Owner.",
      });
    } finally {
      setOwnerSaving(false);
    }
  };

  const handleCreateMandate = async (e: FormEvent) => {
    e.preventDefault();
    if (!canManageMandates) {
      setFeedback({ type: "error", text: "You do not have permission to create owner mandates." });
      return;
    }
    if (!mandateOwnerId.trim() || !mandatePropertyId.trim()) {
      setFeedback({
        type: "error",
        text: "Please enter an Owner ID and select a Property.",
      });
      return;
    }
    const feeVal = Number(mandateFeeValue);
    if (Number.isNaN(feeVal) || feeVal < 0) {
      setFeedback({ type: "error", text: "Management fee value must be non-negative." });
      return;
    }

    if (mandateStartsAt && mandateExpiresAt && mandateExpiresAt <= mandateStartsAt) {
      setFeedback({ type: "error", text: "The mandate expiry date must be after its start date." });
      return;
    }

    setMandateSaving(true);
    setFeedback(null);
    try {
      const res = await createOwnerMandate({
        owner_id: mandateOwnerId.trim(),
        property_id: mandatePropertyId.trim(),
        management_fee_type: mandateFeeType,
        management_fee_value: feeVal,
        collection_authority: mandateAuthority,
        starts_at: mandateStartsAt || null,
        expires_at: mandateExpiresAt || null,
        termination_notice_days: Number(mandateNoticeDays) || 30,
        agreement_text: mandateText.trim() || null,
      });

      const matchedProperty = properties.find((p) => p.id === mandatePropertyId);
      const record: RegisteredMandateRecord = {
        id: res.id,
        owner_id: mandateOwnerId.trim(),
        property_id: mandatePropertyId.trim(),
        property_name: matchedProperty?.name,
        status: res.status,
        collection_authority: res.collection_authority,
        management_fee_type: mandateFeeType,
        management_fee_value: feeVal,
        created_at: new Date().toISOString(),
      };
      const updated = [record, ...registeredMandates.filter((m) => m.id !== record.id)];
      setRegisteredMandates(updated);
      writeCachedList("scuilone_registered_mandates", updated);
      setPayoutMandateId(res.id);

      setFeedback({
        type: "success",
        text: `Mandate ${res.id} created (${res.status}). Share this Mandate ID with the owner to approve on Owner Portal.`,
      });
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to create owner mandate.",
      });
    } finally {
      setMandateSaving(false);
    }
  };

  // Payments the backend can pay out: Verified Rent payments of the selected agreement.
  const eligiblePayments = agreementPayments.filter(isPayoutEligiblePayment);
  const selectedPayment = agreementPayments.find((p) => p.id === payoutPaymentId) ?? null;

  useEffect(() => {
    let cancelled = false;
    setAgreementPayments([]);
    setPayoutPaymentId("");
    setPaymentsError(null);
    if (!payoutRentalId) {
      setPaymentsLoading(false);
      return;
    }
    setPaymentsLoading(true);
    listRentalPayments(payoutRentalId)
      .then((rows) => {
        if (cancelled) return;
        setAgreementPayments(rows);
        const eligible = rows.filter(isPayoutEligiblePayment);
        // Exactly one eligible payment: select it, mirroring the server's own auto-resolution.
        const onlyPayment = eligible.length === 1 ? eligible[0] : undefined;
        if (onlyPayment) setPayoutPaymentId(onlyPayment.id);
      })
      .catch((err) => {
        if (cancelled) return;
        setPaymentsError(
          err?.response?.data?.detail && typeof err.response.data.detail === "string"
            ? err.response.data.detail
            : "Could not load this agreement's payments."
        );
      })
      .finally(() => {
        if (!cancelled) setPaymentsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [payoutRentalId, paymentsReloadKey]);

  const handleCreatePayout = async (e: FormEvent) => {
    e.preventDefault();
    if (!canManagePayouts) {
      setFeedback({ type: "error", text: "You do not have permission to record owner payouts." });
      return;
    }
    if (!payoutMandateId.trim() || !payoutRentalId.trim()) {
      setFeedback({
        type: "error",
        text: "Mandate ID and Rental Agreement are required to record a payout.",
      });
      return;
    }
    if (!paymentsError && !paymentsLoading && eligiblePayments.length === 0) {
      setFeedback({
        type: "error",
        text: "This agreement has no Verified Rent payment. A payout can only be recorded from a verified rent payment.",
      });
      return;
    }
    if (eligiblePayments.length > 1 && !payoutPaymentId) {
      setFeedback({
        type: "error",
        text: "Several verified rent payments exist for this agreement. Select the payment to pay out.",
      });
      return;
    }
    const commission = Number(payoutCommissionDeduction || "0");
    const expenses = Number(payoutApprovedExpenses || "0");
    if (!Number.isFinite(commission) || commission < 0 || !Number.isFinite(expenses) || expenses < 0) {
      setFeedback({
        type: "error",
        text: "Commission deduction and approved expenses must be zero or positive amounts.",
      });
      return;
    }

    setPayoutSaving(true);
    setFeedback(null);
    try {
      // The amount is NOT sent: the server reads it from the verified payment record.
      const res = await createOwnerPayout({
        mandate_id: payoutMandateId.trim(),
        rental_agreement_id: payoutRentalId.trim(),
        rental_payment_id: payoutPaymentId || null,
        commission_deduction: commission,
        approved_expenses: expenses,
        notes: payoutNotes.trim() || null,
      });

      const record: RegisteredPayoutRecord = {
        ...res,
        mandate_id: payoutMandateId.trim(),
        rental_agreement_id: payoutRentalId.trim(),
        bank_transfer_reference: null,
        created_at: new Date().toISOString(),
      };
      const updated = [record, ...registeredPayouts.filter((p) => p.id !== record.id)];
      setRegisteredPayouts(updated);
      writeCachedList("scuilone_registered_payouts", updated);
      setMarkPaidLedgerId(res.id);

      setFeedback({
        type: "success",
        text: `Payout ledger ${res.id} recorded (${res.status} — Net Payout: ${res.net_owner_payout}).`,
      });
      setPayoutNotes("");
      // Reload the agreement's payments so the payment just reconciled is not offered again.
      setPaymentsReloadKey((key) => key + 1);
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to create payout ledger.",
      });
    } finally {
      setPayoutSaving(false);
    }
  };

  const handleMarkPaid = async (e: FormEvent) => {
    e.preventDefault();
    if (!canManagePayouts) {
      setFeedback({ type: "error", text: "You do not have permission to mark owner payouts as paid." });
      return;
    }
    if (!markPaidLedgerId.trim() || !bankRefInput.trim()) {
      setFeedback({
        type: "error",
        text: "Payout Ledger ID and Bank Transfer Reference are required.",
      });
      return;
    }

    setMarkPaidSaving(true);
    setFeedback(null);
    try {
      const res = await markOwnerPayoutPaid(markPaidLedgerId.trim(), {
        bank_transfer_reference: bankRefInput.trim(),
        notes: markPaidNotes.trim() || null,
      });

      const updated = registeredPayouts.map((p) =>
        p.id === res.id
          ? {
              ...p,
              status: res.status,
              bank_transfer_reference: res.bank_transfer_reference,
            }
          : p
      );
      setRegisteredPayouts(updated);
      writeCachedList("scuilone_registered_payouts", updated);

      setFeedback({
        type: "success",
        text: `Payout ${res.id} marked ${res.status} (Ref: ${res.bank_transfer_reference}).`,
      });
      setBankRefInput("");
      setMarkPaidNotes("");
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to mark payout as paid.",
      });
    } finally {
      setMarkPaidSaving(false);
    }
  };

  return (
    <div style={{ padding: "24px", display: "flex", flexDirection: "column", gap: "20px" }}>
      <div className="owner-card-header">
        <div>
          <h2>Property Owners &amp; Mandates Dashboard</h2>
          <p>
            Onboard property owners, issue management mandates, and reconcile rental payouts
          </p>
        </div>
        <div className="owner-filter-row">
          <Link to="/owner-portal/login" target="_blank" className="owner-secondary-btn">
            Open Owner Portal ↗
          </Link>
          <button
            type="button"
            className="owner-secondary-btn"
            onClick={loadWorkspaceData}
            disabled={loadingContext}
          >
            {loadingContext ? "Refreshing..." : "Refresh Data"}
          </button>
        </div>
      </div>

      {contextError && (
        <div className="owner-alert owner-alert-error" role="alert">
          {contextError}
        </div>
      )}

      {feedback && (
        <div
          className={`owner-alert ${
            feedback.type === "success" ? "owner-alert-success" : "owner-alert-error"
          }`}
          role="status"
        >
          {feedback.text}
        </div>
      )}

      <div className="owner-kpi-grid">
        <div className="owner-kpi-card">
          <span className="owner-kpi-label">CRM Owners &amp; Builders</span>
          <strong className="owner-kpi-value">{accounts.length}</strong>
          <span className="owner-kpi-hint">Accounts in Real Estate CRM</span>
        </div>
        <div className="owner-kpi-card">
          <span className="owner-kpi-label">Active Properties</span>
          <strong className="owner-kpi-value">{properties.length}</strong>
          <span className="owner-kpi-hint">Available for management mandates</span>
        </div>
        <div className="owner-kpi-card">
          <span className="owner-kpi-label">Rental Agreements</span>
          <strong className="owner-kpi-value">{rentals.length}</strong>
          <span className="owner-kpi-hint">Eligible for owner payout runs</span>
        </div>
        <div className="owner-kpi-card">
          <span className="owner-kpi-label">Onboarded Portal Owners</span>
          <strong className="owner-kpi-value">{registeredOwners.length}</strong>
          <span className="owner-kpi-hint">Registered for Owner Portal access</span>
        </div>
      </div>

      <div className="owner-tabs" role="tablist">
        <button
          type="button"
          className={`owner-tab-btn ${activeTab === "owners" ? "active" : ""}`}
          onClick={() => setActiveTab("owners")}
        >
          1. Register Property Owner
        </button>
        <button
          type="button"
          className={`owner-tab-btn ${activeTab === "mandates" ? "active" : ""}`}
          onClick={() => setActiveTab("mandates")}
        >
          2. Create Owner Mandate
        </button>
        <button
          type="button"
          className={`owner-tab-btn ${activeTab === "payouts" ? "active" : ""}`}
          onClick={() => setActiveTab("payouts")}
        >
          3. Owner Payouts &amp; Reconciliation
        </button>
        <button
          type="button"
          className={`owner-tab-btn ${activeTab === "crm-accounts" ? "active" : ""}`}
          onClick={() => setActiveTab("crm-accounts")}
        >
          CRM Owners &amp; Builders ({accounts.length})
        </button>
      </div>

      {activeTab === "owners" && (
        <section className="owner-card">
          <div className="owner-card-header">
            <div>
              <h3>Register Property Owner (Portal Access)</h3>
              <p>Add a property owner and give them access to the Owner Portal.</p>
            </div>
          </div>

          {!canManageOwners && (
            <div className="owner-alert owner-alert-info" role="note">
              Creating property owners and enabling owner portal access is limited to a Tenant Owner or Tenant Admin.
            </div>
          )}
          <form onSubmit={handleCreateOwner} className="owner-form-grid">
            <div className="owner-field">
              <label htmlFor="po-name">Full Name *</label>
              <input
                id="po-name"
                type="text"
                value={ownerFullName}
                onChange={(e) => setOwnerFullName(e.target.value)}
                placeholder="Rajesh Sharma"
                required
              />
            </div>

            <div className="owner-field">
              <label htmlFor="po-email">Portal Login Email *</label>
              <input
                id="po-email"
                type="email"
                value={ownerEmail}
                onChange={(e) => setOwnerEmail(e.target.value)}
                placeholder="owner@example.com"
                required
              />
            </div>

            <div className="owner-field">
              <label htmlFor="po-phone">Phone Number</label>
              <input
                id="po-phone"
                type="tel"
                value={ownerPhone}
                onChange={(e) => setOwnerPhone(e.target.value)}
                placeholder="+91 9876543210"
              />
            </div>

            <div className="owner-field">
              <label htmlFor="po-pan">PAN / Tax ID</label>
              <input
                id="po-pan"
                type="text"
                value={ownerPan}
                onChange={(e) => setOwnerPan(e.target.value)}
                placeholder="ABCDE1234F"
              />
            </div>

            <div className="owner-field">
              <label htmlFor="po-pass">Initial Portal Password (12+ chars optional)</label>
              <input
                id="po-pass"
                type="password"
                value={ownerPortalPassword}
                onChange={(e) => setOwnerPortalPassword(e.target.value)}
                placeholder="Leave blank or set 12+ character password"
              />
            </div>

            <div className="owner-field">
              <label htmlFor="po-bank">Payout Bank / UPI Details</label>
              <input
                id="po-bank"
                type="text"
                value={ownerBankUpi}
                onChange={(e) => setOwnerBankUpi(e.target.value)}
                placeholder="HDFC ****4321 / owner@upi"
              />
            </div>

            <div className="owner-form-span-2">
              <button type="submit" className="owner-primary-btn" disabled={ownerSaving || !canManageOwners}>
                {ownerSaving ? "Registering Owner..." : "Register Property Owner"}
              </button>
            </div>
          </form>

          {registeredOwners.length > 0 && (
            <div className="owner-table-wrap">
              <table className="owner-table">
                <thead>
                  <tr>
                    <th>Owner Name</th>
                    <th>Email</th>
                    <th>Owner ID</th>
                    <th>Portal</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {registeredOwners.map((owner) => (
                    <tr key={owner.id}>
                      <td>
                        <strong>{owner.full_name}</strong>
                      </td>
                      <td>{owner.email}</td>
                      <td>
                        <code>{owner.id}</code>
                      </td>
                      <td>
                        <span className="owner-badge success">
                          {owner.portal_enabled ? "Enabled" : "Disabled"}
                        </span>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="owner-secondary-btn"
                          onClick={() => {
                            setMandateOwnerId(owner.id);
                            setActiveTab("mandates");
                          }}
                        >
                          Assign Mandate →
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {activeTab === "mandates" && (
        <section className="owner-card">
          <div className="owner-card-header">
            <div>
              <h3>Create Property Owner Mandate</h3>
              <p>
                Link a property owner to a property, with the fee structure and collection
                authority.
              </p>
            </div>
          </div>

          {!canManageMandates && (
            <div className="owner-alert owner-alert-info" role="note">
              Creating owner management mandates is limited to a Tenant Owner or Tenant Admin.
            </div>
          )}
          <form onSubmit={handleCreateMandate} className="owner-form-grid">
            <div className="owner-field">
              <label htmlFor="m-owner-id">Property Owner ID *</label>
              <input
                id="m-owner-id"
                type="text"
                list="registered-owners-list"
                value={mandateOwnerId}
                onChange={(e) => setMandateOwnerId(e.target.value)}
                placeholder="Paste Owner UUID or pick registered owner"
                required
              />
              <datalist id="registered-owners-list">
                {registeredOwners.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.full_name} ({o.email})
                  </option>
                ))}
              </datalist>
            </div>

            <div className="owner-field">
              <label htmlFor="m-prop-id">Property *</label>
              <select
                id="m-prop-id"
                value={mandatePropertyId}
                onChange={(e) => setMandatePropertyId(e.target.value)}
                required
              >
                <option value="">Select property...</option>
                {properties.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} — {p.listing_type} ({p.status})
                  </option>
                ))}
              </select>
            </div>

            <div className="owner-field">
              <label htmlFor="m-fee-type">Management Fee Type</label>
              <select
                id="m-fee-type"
                value={mandateFeeType}
                onChange={(e) => setMandateFeeType(e.target.value as ManagementFeeType)}
              >
                <option value="percentage">Percentage (%)</option>
                <option value="fixed">Fixed Amount</option>
              </select>
            </div>

            <div className="owner-field">
              <label htmlFor="m-fee-val">Management Fee Value</label>
              <input
                id="m-fee-val"
                type="number"
                step="0.01"
                min="0"
                value={mandateFeeValue}
                onChange={(e) => setMandateFeeValue(e.target.value)}
                required
              />
            </div>

            <div className="owner-field">
              <label htmlFor="m-auth">Collection Authority</label>
              <select
                id="m-auth"
                value={mandateAuthority}
                onChange={(e) =>
                  setMandateAuthority(e.target.value as CollectionAuthority)
                }
              >
                <option value="authorized_collection">
                  Option A — Agency Authorized Collection
                </option>
                <option value="direct_to_owner">
                  Option B — Direct to Owner (Fee Receivable)
                </option>
              </select>
            </div>

            <div className="owner-field">
              <label htmlFor="m-notice">Termination Notice (Days)</label>
              <input
                id="m-notice"
                type="number"
                min="0"
                value={mandateNoticeDays}
                onChange={(e) => setMandateNoticeDays(e.target.value)}
              />
            </div>

            <div className="owner-field">
              <label htmlFor="m-starts">Start Date (Optional)</label>
              <input
                id="m-starts"
                type="date"
                value={mandateStartsAt}
                onChange={(e) => setMandateStartsAt(e.target.value)}
              />
            </div>

            <div className="owner-field">
              <label htmlFor="m-expires">Expiry Date (Optional)</label>
              <input
                id="m-expires"
                type="date"
                min={mandateStartsAt || undefined}
                value={mandateExpiresAt}
                onChange={(e) => setMandateExpiresAt(e.target.value)}
              />
            </div>

            <div className="owner-field owner-form-span-2">
              <label htmlFor="m-terms">Agreement Terms / Notes</label>
              <textarea
                id="m-terms"
                rows={2}
                value={mandateText}
                onChange={(e) => setMandateText(e.target.value)}
                placeholder="Optional mandate scope and remittance terms..."
              />
            </div>

            <div className="owner-form-span-2">
              <button type="submit" className="owner-primary-btn" disabled={mandateSaving || !canManageMandates}>
                {mandateSaving ? "Creating Mandate..." : "Create Mandate"}
              </button>
            </div>
          </form>

          {registeredMandates.length > 0 && (
            <div className="owner-table-wrap">
              <table className="owner-table">
                <thead>
                  <tr>
                    <th>Mandate ID</th>
                    <th>Property</th>
                    <th>Authority</th>
                    <th>Fee</th>
                    <th>Status</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {registeredMandates.map((m) => (
                    <tr key={m.id}>
                      <td>
                        <code>{m.id}</code>
                      </td>
                      <td>{m.property_name || m.property_id}</td>
                      <td>{m.collection_authority}</td>
                      <td>
                        {m.management_fee_value}
                        {m.management_fee_type === "percentage" ? "%" : ""}
                      </td>
                      <td>
                        <span className="owner-badge warning">{m.status}</span>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="owner-secondary-btn"
                          onClick={() => {
                            setPayoutMandateId(m.id);
                            setActiveTab("payouts");
                          }}
                        >
                          Record Payout →
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {activeTab === "payouts" && (
        <div style={{ display: "flex", flexDirection: "column", gap: "20px" }}>
          <section className="owner-card">
            <div className="owner-card-header">
              <div>
                <h3>Record Owner Payout Statement</h3>
                <p>Create a payout statement for an owner against an active mandate.</p>
              </div>
            </div>

            {!canManagePayouts && (
              <div className="owner-alert owner-alert-info" role="note">
                Recording and paying owner payouts is limited to a Tenant Owner or Tenant Admin.
              </div>
            )}
            <form onSubmit={handleCreatePayout} className="owner-form-grid">
              <div className="owner-field">
                <label htmlFor="p-mandate">Mandate ID *</label>
                <input
                  id="p-mandate"
                  type="text"
                  list="registered-mandates-list"
                  value={payoutMandateId}
                  onChange={(e) => setPayoutMandateId(e.target.value)}
                  placeholder="Active Mandate UUID"
                  required
                />
                <datalist id="registered-mandates-list">
                  {registeredMandates.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.property_name || m.property_id} ({m.collection_authority})
                    </option>
                  ))}
                </datalist>
              </div>

              <div className="owner-field">
                <label htmlFor="p-rental">Rental Agreement *</label>
                <select
                  id="p-rental"
                  value={payoutRentalId}
                  onChange={(e) => setPayoutRentalId(e.target.value)}
                  required
                >
                  <option value="">Select rental agreement...</option>
                  {rentals.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.customer_name} — {r.agreement_type} ({r.status})
                    </option>
                  ))}
                </select>
              </div>

              <div className="owner-field">
                <label htmlFor="p-payment">Verified Rent Payment {eligiblePayments.length > 1 ? "*" : ""}</label>
                <select
                  id="p-payment"
                  value={payoutPaymentId}
                  onChange={(e) => setPayoutPaymentId(e.target.value)}
                  disabled={!payoutRentalId || paymentsLoading || eligiblePayments.length === 0}
                  required={eligiblePayments.length > 1}
                  aria-describedby="p-payment-help"
                >
                  <option value="">
                    {!payoutRentalId
                      ? "Select a rental agreement first"
                      : paymentsLoading
                      ? "Loading payments..."
                      : eligiblePayments.length === 0
                      ? "No verified rent payment"
                      : eligiblePayments.length === 1
                      ? "Use the verified payment"
                      : "Select the payment to pay out..."}
                  </option>
                  {eligiblePayments.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.payment_date} — ₹{formatMoney(p.amount)} ({p.payment_method})
                    </option>
                  ))}
                </select>
                <small id="p-payment-help" className="owner-field-help">
                  {paymentsError
                    ? `${paymentsError} The server will still resolve the payment if exactly one is eligible.`
                    : selectedPayment
                    ? `Amount collected: ₹${formatMoney(selectedPayment.amount)}, read from the verified payment record.`
                    : "The collected amount always comes from the verified payment record, not from this form."}
                </small>
              </div>

              <div className="owner-field">
                <label htmlFor="p-comm">Commission Deduction</label>
                <input
                  id="p-comm"
                  type="number"
                  step="0.01"
                  min="0"
                  value={payoutCommissionDeduction}
                  onChange={(e) => setPayoutCommissionDeduction(e.target.value)}
                />
              </div>

              <div className="owner-field">
                <label htmlFor="p-exp">Approved Expenses</label>
                <input
                  id="p-exp"
                  type="number"
                  step="0.01"
                  min="0"
                  value={payoutApprovedExpenses}
                  onChange={(e) => setPayoutApprovedExpenses(e.target.value)}
                />
              </div>

              <div className="owner-field">
                <label htmlFor="p-notes">Notes</label>
                <input
                  id="p-notes"
                  type="text"
                  value={payoutNotes}
                  onChange={(e) => setPayoutNotes(e.target.value)}
                  placeholder="Monthly rent reconciliation"
                />
              </div>

              <div className="owner-form-span-2">
                <button type="submit" className="owner-primary-btn" disabled={payoutSaving || !canManagePayouts}>
                  {payoutSaving ? "Generating Payout..." : "Create Payout Ledger"}
                </button>
              </div>
            </form>
          </section>

          <section className="owner-card">
            <div className="owner-card-header">
              <div>
                <h3>Mark Owner Payout Paid</h3>
                <p>Record the bank transfer reference once the owner has been paid.</p>
              </div>
            </div>

            <form onSubmit={handleMarkPaid} className="owner-form-grid">
              <div className="owner-field">
                <label htmlFor="mp-id">Payout Ledger ID *</label>
                <input
                  id="mp-id"
                  type="text"
                  value={markPaidLedgerId}
                  onChange={(e) => setMarkPaidLedgerId(e.target.value)}
                  placeholder="Ledger UUID"
                  required
                />
              </div>
              <div className="owner-field">
                <label htmlFor="mp-ref">Bank Transfer / UTR Reference *</label>
                <input
                  id="mp-ref"
                  type="text"
                  value={bankRefInput}
                  onChange={(e) => setBankRefInput(e.target.value)}
                  placeholder="UTR-99887766"
                  required
                />
              </div>
              <div className="owner-field owner-form-span-2">
                <label htmlFor="mp-notes">Settlement Notes</label>
                <input
                  id="mp-notes"
                  type="text"
                  value={markPaidNotes}
                  onChange={(e) => setMarkPaidNotes(e.target.value)}
                  placeholder="Optional settlement notes"
                />
              </div>
              <div className="owner-form-span-2">
                <button type="submit" className="owner-primary-btn" disabled={markPaidSaving || !canManagePayouts}>
                  {markPaidSaving ? "Updating Ledger..." : "Mark Payout Paid"}
                </button>
              </div>
            </form>

            {registeredPayouts.length > 0 && (
              <div className="owner-table-wrap">
                <table className="owner-table">
                  <thead>
                    <tr>
                      <th>Ledger ID</th>
                      <th>Collection Mode</th>
                      <th>Rent Collected</th>
                      <th>Management Fee</th>
                      <th>Net Payout</th>
                      <th>Status</th>
                      <th>Bank Ref</th>
                    </tr>
                  </thead>
                  <tbody>
                    {registeredPayouts.map((p) => (
                      <tr key={p.id}>
                        <td>
                          <code>{p.id}</code>
                        </td>
                        <td>{p.collection_mode}</td>
                        <td>{p.rent_collected}</td>
                        <td>{p.management_fee}</td>
                        <td>
                          <strong>{p.net_owner_payout}</strong>
                        </td>
                        <td>
                          <span
                            className={`owner-badge ${
                              p.status.toLowerCase() === "paid" ? "success" : "warning"
                            }`}
                          >
                            {p.status}
                          </span>
                        </td>
                        <td>{p.bank_transfer_reference || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}

      {activeTab === "crm-accounts" && (
        <section className="owner-card">
          <div className="owner-card-header">
            <div>
              <h3>CRM Owners &amp; Builders Accounts</h3>
              <p>Your owner and builder accounts, including those created from lead conversion.</p>
            </div>
            <Link to={`/${industry}/accounts`} className="owner-secondary-btn">
              Manage Accounts →
            </Link>
          </div>

          {loadingContext ? (
            <div className="owner-empty-box">Loading accounts...</div>
          ) : accounts.length === 0 ? (
            <div className="owner-empty-box">
              No Owners &amp; Builders accounts found yet. Convert a Lead or add an Account
              to populate this directory.
            </div>
          ) : (
            <div className="owner-table-wrap">
              <table className="owner-table">
                <thead>
                  <tr>
                    <th>Account Name</th>
                    <th>Email</th>
                    <th>Phone</th>
                    <th>City</th>
                    <th>Status</th>
                    <th>Quick Action</th>
                  </tr>
                </thead>
                <tbody>
                  {accounts.map((acc) => (
                    <tr key={acc.id}>
                      <td>
                        <strong>{acc.name}</strong>
                      </td>
                      <td>{acc.email || "—"}</td>
                      <td>{acc.phone || "—"}</td>
                      <td>{acc.city || "—"}</td>
                      <td>
                        <span className="owner-badge">{acc.status}</span>
                      </td>
                      <td>
                        {acc.email && (
                          <button
                            type="button"
                            className="owner-secondary-btn"
                            onClick={() => {
                              setOwnerFullName(acc.name);
                              setOwnerEmail(acc.email || "");
                              setOwnerPhone(acc.phone || "");
                              setActiveTab("owners");
                            }}
                          >
                            Onboard to Portal →
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
