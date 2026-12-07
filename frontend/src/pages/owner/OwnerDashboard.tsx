import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import {
  approveOwnerMandate,
  getOwnerSessionInfo,
  getOwnerStatements,
} from "../../services/ownerPortalService";
import type { OwnerStatementsResponse } from "../../types/ownerPortal";
import "./OwnerPortal.css";

function toAmount(val: string | number | null | undefined): number {
  const num = Number(val ?? 0);
  return Number.isFinite(num) ? num : 0;
}

function formatCurrency(val: string | number | null | undefined): string {
  const num = toAmount(val);
  return num.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

export default function OwnerDashboard() {
  const [searchParams] = useSearchParams();
  const { ownerId, email } = getOwnerSessionInfo();

  const [statements, setStatements] = useState<OwnerStatementsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [propertySearch, setPropertySearch] = useState("");
  const [payoutStatusFilter, setPayoutStatusFilter] = useState("ALL");

  const [mandateIdInput, setMandateIdInput] = useState(
    () => searchParams.get("mandateId") || ""
  );
  const [approvingMandate, setApprovingMandate] = useState(false);
  const [mandateMessage, setMandateMessage] = useState<string | null>(null);
  const [mandateError, setMandateError] = useState<string | null>(null);

  const loadStatements = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getOwnerStatements();
      setStatements(data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load owner statements."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadStatements();
  }, [loadStatements]);

  const properties = statements?.properties || [];
  const payouts = statements?.payouts || [];

  const totals = useMemo(() => {
    return payouts.reduce(
      (acc, p) => {
        acc.rent += toAmount(p.rent_collected);
        acc.fee += toAmount(p.management_fee);
        acc.net += toAmount(p.net_owner_payout);
        acc.receivable += toAmount(p.management_fee_receivable);
        return acc;
      },
      { rent: 0, fee: 0, net: 0, receivable: 0 }
    );
  }, [payouts]);

  const filteredProperties = useMemo(() => {
    const q = propertySearch.trim().toLowerCase();
    if (!q) return properties;
    return properties.filter(
      (p) =>
        p.name.toLowerCase().includes(q) ||
        p.status.toLowerCase().includes(q) ||
        p.listing_type.toLowerCase().includes(q) ||
        p.id.toLowerCase().includes(q)
    );
  }, [properties, propertySearch]);

  const filteredPayouts = useMemo(() => {
    if (payoutStatusFilter === "ALL") return payouts;
    return payouts.filter(
      (p) => p.status.toLowerCase() === payoutStatusFilter.toLowerCase()
    );
  }, [payouts, payoutStatusFilter]);

  const uniqueStatuses = useMemo(
    () => Array.from(new Set(payouts.map((p) => p.status).filter(Boolean))),
    [payouts]
  );

  const handleApproveMandate = async (e: FormEvent) => {
    e.preventDefault();
    const id = mandateIdInput.trim();
    if (!id) {
      setMandateError("Please enter the Mandate ID shared by your agency.");
      return;
    }

    setApprovingMandate(true);
    setMandateError(null);
    setMandateMessage(null);

    try {
      const res = await approveOwnerMandate(id);
      setMandateMessage(
        `Mandate ${res.id} approved and marked as ${res.status}.`
      );
      setMandateIdInput("");
      await loadStatements();
    } catch (err) {
      setMandateError(
        err instanceof Error ? err.message : "Could not approve mandate."
      );
    } finally {
      setApprovingMandate(false);
    }
  };

  return (
    <>
      <div className="owner-card-header">
        <div>
          <h2>Owner Portfolio &amp; Financial Statements</h2>
          <p>
            Signed in as <strong>{email || ownerId || "Property Owner"}</strong>
          </p>
        </div>
        <button
          type="button"
          className="owner-secondary-btn"
          onClick={loadStatements}
          disabled={loading}
        >
          {loading ? "Refreshing..." : "Refresh Statements"}
        </button>
      </div>

      {error && (
        <div className="owner-alert owner-alert-error" role="alert">
          {error}
        </div>
      )}

      {/* KPI Metrics */}
      <section className="owner-kpi-grid" aria-label="Owner Financial Summary">
        <div className="owner-kpi-card">
          <span className="owner-kpi-label">Managed Properties</span>
          <strong className="owner-kpi-value">{properties.length}</strong>
          <span className="owner-kpi-hint">Linked via active/approved mandates</span>
        </div>

        <div className="owner-kpi-card">
          <span className="owner-kpi-label">Total Rent Collected</span>
          <strong className="owner-kpi-value">
            {formatCurrency(totals.rent)}
          </strong>
          <span className="owner-kpi-hint">
            Across {payouts.length} payout statement{payouts.length === 1 ? "" : "s"}
          </span>
        </div>

        <div className="owner-kpi-card">
          <span className="owner-kpi-label">Net Owner Payout</span>
          <strong className="owner-kpi-value">
            {formatCurrency(totals.net)}
          </strong>
          <span className="owner-kpi-hint">Authorized collection net remittance</span>
        </div>

        <div className="owner-kpi-card">
          <span className="owner-kpi-label">Management Fees / Receivable</span>
          <strong className="owner-kpi-value">
            {formatCurrency(totals.fee)} / {formatCurrency(totals.receivable)}
          </strong>
          <span className="owner-kpi-hint">
            Deducted fee vs direct-to-owner receivable
          </span>
        </div>
      </section>

      {/* Mandate Approval Card */}
      <section className="owner-card">
        <div className="owner-card-header">
          <div>
            <h3>Approve Management Mandate</h3>
            <p>
              Enter a Mandate ID provided by your managing agency to activate
              property management authorization.
            </p>
          </div>
          {searchParams.get("mandateId") && (
            <span className="owner-badge warning">Pre-filled from link</span>
          )}
        </div>

        {mandateError && (
          <div className="owner-alert owner-alert-error" role="alert">
            {mandateError}
          </div>
        )}
        {mandateMessage && (
          <div className="owner-alert owner-alert-success" role="status">
            {mandateMessage}
          </div>
        )}

        <form onSubmit={handleApproveMandate} className="owner-filter-row">
          <input
            type="text"
            className="owner-control"
            style={{ flex: 1, minWidth: 240 }}
            value={mandateIdInput}
            onChange={(e) => setMandateIdInput(e.target.value)}
            placeholder="Paste Mandate UUID (e.g. from onboarding email)"
            disabled={approvingMandate}
          />
          <button
            type="submit"
            className="owner-primary-btn"
            disabled={approvingMandate}
          >
            {approvingMandate ? "Approving..." : "Approve Mandate"}
          </button>
        </form>
        <p style={{ margin: "12px 0 0", fontSize: "0.8rem", opacity: 0.78 }}>
          Your managing agency or real estate company creates property listings, shares authorized units, schedules client site visits, and records collections on your behalf. Approved mandates, linked properties, and payout ledgers appear below.
        </p>
      </section>

      {/* Properties Table */}
      <section className="owner-card">
        <div className="owner-card-header">
          <div>
            <h3>Linked Properties ({filteredProperties.length})</h3>
            <p>Properties associated with your owner account mandates</p>
          </div>
          <input
            type="search"
            className="owner-control"
            placeholder="Filter by name, status, listing..."
            value={propertySearch}
            onChange={(e) => setPropertySearch(e.target.value)}
          />
        </div>

        {loading ? (
          <div className="owner-empty-box">Loading property portfolio...</div>
        ) : filteredProperties.length === 0 ? (
          <div className="owner-empty-box">
            No properties matched or assigned to your approved mandates yet.
          </div>
        ) : (
          <div className="owner-table-wrap">
            <table className="owner-table">
              <thead>
                <tr>
                  <th>Property Name</th>
                  <th>Listing Type</th>
                  <th>Status</th>
                  <th>Property ID</th>
                </tr>
              </thead>
              <tbody>
                {filteredProperties.map((prop) => (
                  <tr key={prop.id}>
                    <td>
                      <strong>{prop.name}</strong>
                    </td>
                    <td>{prop.listing_type}</td>
                    <td>
                      <span
                        className={`owner-badge ${
                          prop.status.toLowerCase() === "available" ||
                          prop.status.toLowerCase() === "rented"
                            ? "success"
                            : ""
                        }`}
                      >
                        {prop.status}
                      </span>
                    </td>
                    <td>
                      <code>{prop.id}</code>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Payout Ledgers Table */}
      <section className="owner-card">
        <div className="owner-card-header">
          <div>
            <h3>Owner Payout &amp; Commission Ledgers ({filteredPayouts.length})</h3>
            <p>
              Monthly rental collection and agency fee reconciliation statements
            </p>
          </div>
          <select
            className="owner-control"
            value={payoutStatusFilter}
            onChange={(e) => setPayoutStatusFilter(e.target.value)}
            aria-label="Filter payout status"
          >
            <option value="ALL">All Statuses</option>
            {uniqueStatuses.map((status) => (
              <option key={status} value={status}>
                {status}
              </option>
            ))}
          </select>
        </div>

        {loading ? (
          <div className="owner-empty-box">Loading payout statements...</div>
        ) : filteredPayouts.length === 0 ? (
          <div className="owner-empty-box">
            No payout statements recorded for your account yet.
          </div>
        ) : (
          <div className="owner-table-wrap">
            <table className="owner-table">
              <thead>
                <tr>
                  <th>Collection Mode</th>
                  <th>Rent Collected</th>
                  <th>Management Fee</th>
                  <th>Net Owner Payout</th>
                  <th>Fee Receivable</th>
                  <th>Status</th>
                  <th>Bank Transfer Ref</th>
                </tr>
              </thead>
              <tbody>
                {filteredPayouts.map((payout) => (
                  <tr key={payout.id}>
                    <td>
                      {payout.collection_mode === "direct_to_owner"
                        ? "Direct to Owner"
                        : "Authorized Collection"}
                    </td>
                    <td>{formatCurrency(payout.rent_collected)}</td>
                    <td>{formatCurrency(payout.management_fee)}</td>
                    <td>
                      <strong>{formatCurrency(payout.net_owner_payout)}</strong>
                    </td>
                    <td>{formatCurrency(payout.management_fee_receivable)}</td>
                    <td>
                      <span
                        className={`owner-badge ${
                          payout.status.toLowerCase() === "paid" ||
                          payout.status.toLowerCase().includes("settled")
                            ? "success"
                            : "warning"
                        }`}
                      >
                        {payout.status}
                      </span>
                    </td>
                    <td>{payout.bank_transfer_reference || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
