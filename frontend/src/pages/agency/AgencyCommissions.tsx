import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { AGENCY_ACTIVITY_EVENT, AGENCY_FALLBACK_POLL_MS, useLiveRefresh } from "../../hooks/useLiveRefresh";
import { Link } from "react-router-dom";
import {
  agencyGetCommissionsSummary,
  agencyCreateCustomerCommission,
  agencyMarkCustomerCommissionPaid,
} from "../../services/agencyWorkflowService";
import {
  agencyListAgreementVersions,
  agencyListConnections,
  agencyListNotifications,
} from "../../services/agencyCollaborationService";
import type {
  AgencyAgreementVersion,
  AgencyNotificationItem,
  CompanyAgencyConnection,
} from "../../types/agency";
import type { AgencyCommissionsSummaryResponse } from "../../types/agencyWorkflow";
import {
  formatCommissionRuleSummary,
  formatInrCurrency,
  formatNotificationCompactTimeIst,
  formatNotificationMessage,
  formatWorkflowApiError,
  getCommissionBadgeToneClass,
  mapCommissionStatusLabel,
  matchAgencyCommissionNotification,
  matchesCommissionStatusFilter,
  parseCommissionPaymentNotes,
  resolveAgreementCommissionRule,
  resolveCommissionApprovalAndPaymentStates,
} from "../../utils/agencyCollaborationView";
import { ShortId } from "../../components/common/ShortId";
import PageHeader from "../../components/common/PageHeader";
import {
  CoinsIcon,
  PlusIcon,
  RefreshIcon,
  AlertCircleIcon,
  CheckCircleIcon,
  XIcon,
  ChevronDownIcon,
} from "../../components/common/SupportPortalIcons";

export default function AgencyCommissions() {
  const [summary, setSummary] = useState<AgencyCommissionsSummaryResponse | null>(null);
  const [connections, setConnections] = useState<CompanyAgencyConnection[]>([]);
  const [versionsByConnId, setVersionsByConnId] = useState<Record<string, AgencyAgreementVersion[]>>({});
  const [commissionNotifications, setCommissionNotifications] = useState<AgencyNotificationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [payerFilter, setPayerFilter] = useState<"all" | "company" | "customer">("all");
  const [statusFilter, setStatusFilter] = useState<"all" | "Eligible" | "Approved" | "Paid" | "Reversed">("all");

  const [showCreateModal, setShowCreateModal] = useState(false);
  const [showActivity, setShowActivity] = useState(false);
  const [txType, setTxType] = useState<"Sale" | "Rent" | "Lease">("Sale");
  const [txValue, setTxValue] = useState("");
  const [rateOrValue, setRateOrValue] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [payoutRef, setPayoutRef] = useState("");
  const [alreadyPaid, setAlreadyPaid] = useState(false);

  const [customerPayTarget, setCustomerPayTarget] = useState<{
    id: string;
    netPayable: string;
    transactionType: string;
  } | null>(null);
  const [customerPayRef, setCustomerPayRef] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Each load gets a number; only the newest one may write to the screen, so a slow
  // background refresh can never overwrite the reload that follows a save.
  const loadSeqRef = useRef(0);
  const markSyncedRef = useRef<() => void>(() => {});

  const loadSummary = useCallback(async (options?: { silent?: boolean }) => {
    const silent = Boolean(options?.silent);
    const seq = ++loadSeqRef.current;
    const isLatest = () => seq === loadSeqRef.current;
    if (!silent) {
      setLoading(true);
      setError(null);
    }
    try {
      const [sumRes, connsRes, notifsRes] = await Promise.allSettled([
        agencyGetCommissionsSummary(),
        agencyListConnections(),
        agencyListNotifications(false, { skip: 0, limit: 100 }),
      ]);
      if (!isLatest()) return;

      if (sumRes.status === "fulfilled") {
        setSummary(sumRes.value);
      } else if (silent) {
        // Background refresh: keep what is on screen and let the caller know it failed.
        throw sumRes.reason;
      } else {
        setError(
          formatWorkflowApiError(sumRes.reason, "Failed to load commission summary.")
        );
      }

      const connItems =
        connsRes.status === "fulfilled" && Array.isArray(connsRes.value?.items)
          ? connsRes.value.items
          : [];
      setConnections(connItems);

      if (connItems.length > 0) {
        const versionEntries = await Promise.all(
          connItems.map(async (c) => {
            try {
              const res = await agencyListAgreementVersions(c.id);
              return [c.id, Array.isArray(res?.items) ? res.items : []] as const;
            } catch {
              return [c.id, [] as AgencyAgreementVersion[]] as const;
            }
          })
        );
        if (!isLatest()) return;
        const map: Record<string, AgencyAgreementVersion[]> = {};
        for (const [id, list] of versionEntries) {
          map[id] = list;
        }
        setVersionsByConnId(map);
      }

      const notifItems =
        notifsRes.status === "fulfilled" && Array.isArray(notifsRes.value?.items)
          ? [...notifsRes.value.items].sort((a, b) => {
              const tA = a.created_at ? new Date(a.created_at).getTime() : 0;
              const tB = b.created_at ? new Date(b.created_at).getTime() : 0;
              return (Number.isFinite(tB) ? tB : 0) - (Number.isFinite(tA) ? tA : 0);
            })
          : [];
      setCommissionNotifications(
        notifItems.filter((n) => String(n.event_type || "").toLowerCase().startsWith("commission"))
      );
      // A reload the page did itself counts as a sync: no background refresh right after it.
      if (!silent && sumRes.status === "fulfilled") markSyncedRef.current();
    } catch (err: any) {
      if (silent) throw err;
      if (isLatest()) setError(formatWorkflowApiError(err, "Failed to load commission summary."));
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSummary();
  }, [loadSummary]);

  // Company approvals and payouts usually arrive with a notification, so the ledger
  // is re-read as soon as the layout's notification poll sees a new one. It is also
  // re-read on a timer and when the tab is opened again, because a status can change
  // without a notification. Always quietly: no spinner, nothing on screen replaced if
  // the request fails, and never under an open form (it catches up when the form closes).
  const refreshLedgerSilently = useCallback(() => loadSummary({ silent: true }), [loadSummary]);
  const live = useLiveRefresh(refreshLedgerSilently, {
    intervalMs: AGENCY_FALLBACK_POLL_MS,
    events: [AGENCY_ACTIVITY_EVENT],
    enabled: !loading && !submitting && !showCreateModal && !customerPayTarget,
  });
  markSyncedRef.current = live.markSynced;

  const showToast = (msg: string) => {
    setNotice(msg);
    setTimeout(() => setNotice(null), 5000);
  };

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!txValue || Number(txValue) <= 0) {
      setError("Enter a valid transaction value.");
      return;
    }
    if (!rateOrValue || Number(rateOrValue) <= 0) {
      setError("Enter the agreed customer commission percentage.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await agencyCreateCustomerCommission({
        transaction_type: txType,
        transaction_value: Number(txValue),
        commission_structure: "percentage",
        commission_rate_or_value: Number(rateOrValue),
        customer_name: customerName.trim() || undefined,
        payment_received: alreadyPaid,
        payout_reference: alreadyPaid ? payoutRef.trim() || "CUST-PAID" : undefined,
      });
      setShowCreateModal(false);
      setTxValue("");
      setRateOrValue("");
      setCustomerName("");
      setPayoutRef("");
      setAlreadyPaid(false);
      showToast("Customer-side brokerage entry recorded.");
      void loadSummary();
    } catch (err: any) {
      setError(formatWorkflowApiError(err, "Failed to record customer commission."));
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmitCustomerMarkPaid = async (e: FormEvent) => {
    e.preventDefault();
    if (!customerPayTarget) return;
    if (!customerPayRef.trim()) {
      setError("Enter a customer payment reference or receipt ID.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await agencyMarkCustomerCommissionPaid(customerPayTarget.id, customerPayRef.trim());
      setCustomerPayTarget(null);
      setCustomerPayRef("");
      showToast("Customer-side brokerage marked as Paid.");
      void loadSummary();
    } catch (err: any) {
      setError(formatWorkflowApiError(err, "Failed to mark commission paid."));
    } finally {
      setSubmitting(false);
    }
  };

  const connectionsByCompanyTenantId = useMemo(() => {
    const map = new Map<string, CompanyAgencyConnection>();
    for (const c of connections) {
      if (c.company_tenant_id) {
        map.set(c.company_tenant_id, c);
      }
    }
    return map;
  }, [connections]);

  const notificationsByCommissionId = useMemo(() => {
    const map = new Map<string, AgencyNotificationItem>();
    for (const n of commissionNotifications) {
      const entryId = String(n.payload?.commission_entry_id || "").trim();
      if (entryId && !map.has(entryId)) {
        map.set(entryId, n);
      }
    }
    return map;
  }, [commissionNotifications]);

  const filteredItems = useMemo(() => {
    const items = summary?.items || [];
    return items.filter((item) => {
      if (payerFilter !== "all" && String(item.payer || "").toLowerCase() !== payerFilter) {
        return false;
      }
      if (!matchesCommissionStatusFilter(item.status, statusFilter)) {
        return false;
      }
      return true;
    });
  }, [summary?.items, payerFilter, statusFilter]);

  const totalEarned =
    (Number(summary?.eligible_total || 0) || 0) +
    (Number(summary?.approved_total || 0) || 0) +
    (Number(summary?.paid_total || 0) || 0);

  return (
    <div className="ag-page">
      <PageHeader
        title={<>Commissions &amp; Brokerage Ledger</>}
        subtitle="Track company-paid commissions and customer-side brokerage separately from property booking token payments."
        actions={
          <>
            <button
              type="button"
              className="agency-btn-secondary"
              onClick={() => void loadSummary()}
            >
              <RefreshIcon size={14} />
              <span>Refresh</span>
            </button>
            <button
              type="button"
              className="agency-btn-action"
              onClick={() => setShowCreateModal(true)}
            >
              <PlusIcon size={14} />
              <span>Record Customer Brokerage</span>
            </button>
          </>
        }
      />

      {notice && (
        <div className="agency-login-alert is-success" role="status">
          <CheckCircleIcon size={18} />
          <span>{notice}</span>
        </div>
      )}

      {error && (
        <div className="agency-login-alert">
          <AlertCircleIcon size={18} />
          <span>{error}</span>
        </div>
      )}

      <div className="agency-stat-grid">
        <div className="agency-stat-card">
          <span className="agency-stat-label">Total Commission Earned</span>
          <span className="agency-stat-value ag-tone-strong">
            {loading ? "..." : formatInrCurrency(totalEarned)}
          </span>
          <span className="agency-stat-sub">
            {summary?.total_entries ?? 0} active entry(ies) across partner companies
          </span>
        </div>
        <div className="agency-stat-card">
          <span className="agency-stat-label">Eligible · Pending Approval</span>
          <span className="agency-stat-value ag-tone-warning">
            {loading ? "..." : formatInrCurrency(summary?.eligible_total ?? 0)}
          </span>
          <span className="agency-stat-sub">Awaiting company approval</span>
        </div>
        <div className="agency-stat-card">
          <span className="agency-stat-label">Approved · Unpaid</span>
          <span className="agency-stat-value ag-tone-accent">
            {loading ? "..." : formatInrCurrency(summary?.approved_total ?? 0)}
          </span>
          <span className="agency-stat-sub">Approved · awaiting UTR transfer</span>
        </div>
        <div className="agency-stat-card">
          <span className="agency-stat-label">Paid Total</span>
          <span className="agency-stat-value ag-tone-success">
            {loading ? "..." : formatInrCurrency(summary?.paid_total ?? 0)}
          </span>
          <span className="agency-stat-sub">Settled payouts received</span>
        </div>
      </div>

      {summary?.by_payer && Object.keys(summary.by_payer).length > 0 && (
        <div className="agency-card agency-card-compact">
          <div className="agency-breakdown-row">
            <strong className="agency-breakdown-title">By Payer Breakdown:</strong>
            {Object.entries(summary.by_payer).map(([payerKey, stats]) => (
              <div key={payerKey} className="agency-breakdown-item">
                <span className="agency-breakdown-key">{payerKey}</span>:{" "}
                <span>{stats.count} entries</span> · Paid{" "}
                <strong className="ag-tone-success">{formatInrCurrency(stats.paid_total)}</strong> · Pending{" "}
                <strong className="ag-tone-warning">{formatInrCurrency(stats.pending_total)}</strong>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="agency-card">
        <div className="agency-card-head">
          <div>
            <h2 className="agency-card-title">Commission Entries</h2>
            <p className="agency-card-desc">
              Company commission payouts and separate customer-side brokerage records.
            </p>
          </div>
          <div className="ag-row-wrap">
            <select
              aria-label="Filter commissions by payer"
              className="agency-form-control agency-control-auto"
              value={payerFilter}
              onChange={(e) => setPayerFilter(e.target.value as any)}
            >
              <option value="all">All Payers</option>
              <option value="company">Company Commissions</option>
              <option value="customer">Customer Brokerage</option>
            </select>
            <select
              aria-label="Filter commissions by status"
              className="agency-form-control agency-control-auto"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as any)}
            >
              <option value="all">All Statuses</option>
              <option value="Eligible">Eligible · Awaiting Approval</option>
              <option value="Approved">Approved · Unpaid</option>
              <option value="Paid">Paid</option>
              <option value="Reversed">Rejected / Reversed</option>
            </select>
          </div>
        </div>

        {filteredItems.length === 0 ? (
          <div className="agency-empty-state">
            <div className="agency-empty-icon">
              <CoinsIcon size={28} />
            </div>
            <h3>
              {!summary?.items || summary.items.length === 0
                ? "No commission entries yet"
                : "No commission entries match the selected filters"}
            </h3>
            <p>
              {!summary?.items || summary.items.length === 0
                ? "Commissions appear after a booking is confirmed."
                : "Adjust or clear the payer and status filters to view all ledger records."}
            </p>
            {!summary?.items || summary.items.length === 0 ? (
              <Link to="/agency/bookings" className="agency-btn-action">
                Go to Bookings
              </Link>
            ) : (
              <button
                type="button"
                className="agency-btn-secondary"
                onClick={() => {
                  setPayerFilter("all");
                  setStatusFilter("all");
                }}
              >
                Reset Filters
              </button>
            )}
          </div>
        ) : (
          <div className="agency-table-wrap">
            <table className="agency-table agency-comm-table">
              <thead>
                <tr>
                  <th>Entry &amp; Company</th>
                  <th>Payer &amp; Rule</th>
                  <th>Net Payable</th>
                  <th>Status</th>
                  <th>Payout Reference &amp; Proof</th>
                  <th className="agency-col-actions">Action</th>
                </tr>
              </thead>
              <tbody>
                {filteredItems.map((item) => {
                  const conn = item.company_tenant_id
                    ? connectionsByCompanyTenantId.get(item.company_tenant_id)
                    : undefined;
                  const connVersions = conn ? versionsByConnId[conn.id] || [] : [];
                  const resolvedRule = resolveAgreementCommissionRule(
                    connVersions,
                    conn?.active_agreement_version_id,
                    item.transaction_type
                  );
                  const exactEligibleNotif = notificationsByCommissionId.get(item.id);
                  const latestNotif =
                    matchAgencyCommissionNotification({
                      item,
                      notifications: commissionNotifications,
                      connectionId: conn?.id || null,
                    }) || exactEligibleNotif;
                  const parsedNotes = parseCommissionPaymentNotes(
                    item.notes ||
                      (String(item.status || "").toLowerCase() === "paid"
                        ? latestNotif?.message
                        : undefined)
                  );
                  const derivedStates = resolveCommissionApprovalAndPaymentStates(item.status);
                  const bookingIdFromNotif =
                    typeof exactEligibleNotif?.payload?.booking_id === "string"
                      ? exactEligibleNotif.payload.booking_id
                      : null;
                  const resolvedBookingId = item.booking_id || bookingIdFromNotif;
                  const statusLower = String(item.status || "").trim().toLowerCase();
                  const canAgencyMarkCustomerPaid =
                    item.payer === "customer" &&
                    (statusLower === "eligible" ||
                      statusLower === "pending" ||
                      statusLower === "approved");

                  return (
                    <tr key={item.id}>
                      <td>
                        <ShortId id={item.id} titlePrefix="Commission Entry UUID" />
                        <div style={{ fontWeight: 600, color: "var(--ag-text)", marginTop: 4 }}>
                          {item.payer === "customer"
                            ? "Customer / Buyer Side"
                            : conn?.company_name || `Company Partner`}
                        </div>
                        {resolvedBookingId ? (
                          <div style={{ marginTop: 4 }}>
                            <ShortId id={resolvedBookingId} prefix="Booking:" titlePrefix="Booking UUID" />
                          </div>
                        ) : (
                          <div style={{ marginTop: 4, fontSize: "0.72rem", color: "var(--ag-text-muted)" }}>
                            Booking ID: Linked on Company Ledger
                          </div>
                        )}
                      </td>
                      <td>
                        <div className="agency-comm-payer">
                          <strong>{item.payer}</strong> · {item.transaction_type}
                        </div>
                        {item.payer === "company" && resolvedRule.rule && (
                          <div className="ag-meta">
                            Agreed: {formatCommissionRuleSummary(resolvedRule.rule)}
                          </div>
                        )}
                      </td>
                      <td>
                        <strong className="ag-tone-strong">
                          {formatInrCurrency(item.net_payable)}
                        </strong>
                        {item.gross_commission && Number(item.gross_commission) !== Number(item.net_payable) && (
                          <div className="ag-meta">
                            Gross: {formatInrCurrency(item.gross_commission)}
                          </div>
                        )}
                      </td>
                      <td>
                        <span className={`agency-badge ${getCommissionBadgeToneClass(item.status)}`}>
                          {mapCommissionStatusLabel(item.status)}
                        </span>
                        <div style={{ fontSize: "0.72rem", color: "var(--ag-text-muted)", marginTop: 4 }}>
                          Approval: <strong>{derivedStates.approvalStatus}</strong> · Payment:{" "}
                          <strong>{derivedStates.paymentStatus}</strong>
                        </div>
                      </td>
                      <td>
                        {item.payout_reference ? (
                          <div style={{ fontSize: "0.78rem" }}>
                            <div>
                              <strong>UTR/Ref:</strong> <code>{item.payout_reference}</code>
                            </div>
                            {(parsedNotes.paymentMethod || parsedNotes.paymentDate || item.paid_at) && (
                              <div className="ag-meta">
                                {parsedNotes.paymentMethod || "Verified Payout"}
                                {parsedNotes.paymentDate
                                  ? ` · ${parsedNotes.paymentDate}`
                                  : item.paid_at
                                    ? ` · ${new Date(item.paid_at).toLocaleDateString()}`
                                    : ""}
                              </div>
                            )}
                            {parsedNotes.remarks && (
                              <div style={{ fontSize: "0.72rem", color: "var(--ag-text-soft)", marginTop: 2 }}>
                                {parsedNotes.remarks}
                              </div>
                            )}
                          </div>
                        ) : latestNotif ? (
                          <div className="ag-meta">
                            {latestNotif.message}
                          </div>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="ag-text-right">
                        {canAgencyMarkCustomerPaid ? (
                          <button
                            type="button"
                            className="agency-btn-secondary"
                            onClick={() => {
                              setCustomerPayRef("");
                              setCustomerPayTarget({
                                id: item.id,
                                netPayable: String(item.net_payable),
                                transactionType: item.transaction_type,
                              });
                            }}
                          >
                            Mark Customer Paid
                          </button>
                        ) : statusLower === "paid" ? (
                          <span style={{ fontSize: "0.75rem", color: "var(--ag-success)", fontWeight: 600 }}>
                            Settled
                          </span>
                        ) : statusLower === "reversed" || statusLower === "rejected" ? (
                          <span style={{ fontSize: "0.75rem", color: "var(--ag-danger)", fontWeight: 600 }}>
                            {mapCommissionStatusLabel(item.status)}
                          </span>
                        ) : (
                          <span className="ag-meta">
                            Company Action
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Commission Notifications Timeline */}
      <div className="agency-card">
        <div className={`agency-card-head ag-disclosure-head${showActivity ? " is-open" : ""}`}>
          <div>
            <h2 className="agency-card-title">
              <button
                type="button"
                className="ag-disclosure"
                aria-expanded={showActivity}
                onClick={() => setShowActivity((open) => !open)}
              >
                Commission Activity &amp; Payout Notifications ({commissionNotifications.length})
              </button>
            </h2>
            <p className="agency-card-desc">
              Live backend notifications for eligible, approved, paid, or reversed commissions.
            </p>
          </div>
          <ChevronDownIcon size={20} className="ag-disclosure-chevron" />
        </div>
        {!showActivity ? null : commissionNotifications.length === 0 ? (
          <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--ag-text-muted)" }}>
            No commission status notifications received yet.
          </p>
        ) : (
          <div className="ag-stack">
            {commissionNotifications.slice(0, 10).map((n) => (
              <div
                key={n.id}
                style={{
                  padding: "10px 12px",
                  borderRadius: 8,
                  background: "var(--ag-surface-2)",
                  border: "1px solid var(--ag-border-subtle)",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "flex-start",
                  gap: 12,
                  flexWrap: "wrap",
                }}
              >
                <div>
                  <strong style={{ color: "var(--ag-text)", fontSize: "0.86rem" }}>{n.title}</strong>
                  {(() => {
                    const fmt = formatNotificationMessage(n.message, {
                      eventType: n.event_type,
                      rejectionReason:
                        (n.payload?.rejection_reason as string | undefined) ||
                        (n.payload?.reason as string | undefined),
                    });
                    return (
                      <>
                        <p style={{ margin: "4px 0 0 0", fontSize: "0.8rem", color: "var(--ag-text-soft)" }}>
                          {fmt.text}
                        </p>
                        {fmt.reasonLine && (
                          <p style={{ margin: "4px 0 0 0", fontSize: "0.8rem", color: "var(--ag-danger)", fontWeight: 500 }}>
                            {fmt.reasonLine}
                          </p>
                        )}
                      </>
                    );
                  })()}
                  {n.payload?.commission_entry_id && (
                    <div style={{ marginTop: 4, fontSize: "0.74rem", color: "var(--ag-text-muted)" }}>
                      Entry ID: <code>#{String(n.payload.commission_entry_id).slice(0, 8).toUpperCase()}</code>
                      {n.payload?.net_payable ? ` · Amount: ${formatInrCurrency(n.payload.net_payable)}` : ""}
                    </div>
                  )}
                </div>
                <span className="ag-meta">
                  {formatNotificationCompactTimeIst(n.created_at)}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {showCreateModal && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => !submitting && setShowCreateModal(false)}>
          <div className="agency-modal" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Record Customer-Side Brokerage</h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setShowCreateModal(false)} aria-label="Close">
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleCreate}>
              <div className="agency-modal-body">
                <div className="agency-form-grid-2">
                  <div className="agency-form-group">
                    <label>Transaction Type</label>
                    <select className="agency-input" value={txType} onChange={(e) => setTxType(e.target.value as "Sale" | "Rent" | "Lease")}>
                      <option value="Sale">Sale</option>
                      <option value="Rent">Rent</option>
                      <option value="Lease">Lease</option>
                    </select>
                  </div>
                  <div className="agency-form-group">
                    <label>Brokerage Rate (%) *</label>
                    <input className="agency-input" type="number" step="0.01" min="0.01" placeholder="e.g. 1" value={rateOrValue} onChange={(e) => setRateOrValue(e.target.value)} required />
                  </div>
                </div>
                <div className="agency-form-group">
                  <label>Transaction Value (₹) *</label>
                  <input className="agency-input" type="number" min="1" step="0.01" value={txValue} onChange={(e) => setTxValue(e.target.value)} required />
                </div>
                <div className="agency-form-group">
                  <label>Customer Name</label>
                  <input className="agency-input" type="text" value={customerName} onChange={(e) => setCustomerName(e.target.value)} />
                </div>
                <label className="agency-check">
                  <input type="checkbox" checked={alreadyPaid} onChange={(e) => setAlreadyPaid(e.target.checked)} /> Payment already received from customer
                </label>
                {alreadyPaid && (
                  <div className="agency-form-group">
                    <label>Receipt / UTR Reference</label>
                    <input className="agency-input" type="text" placeholder="Payout reference / UTR" value={payoutRef} onChange={(e) => setPayoutRef(e.target.value)} />
                  </div>
                )}
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setShowCreateModal(false)}>Cancel</button>
                <button type="submit" className="agency-btn-action" disabled={submitting}>Save Brokerage Entry</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {customerPayTarget && (
        <div className="agency-modal-backdrop" role="presentation" onClick={() => !submitting && setCustomerPayTarget(null)}>
          <div className="agency-modal" role="dialog" aria-modal="true" style={{ maxWidth: 440 }} onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-head">
              <h3>Record Customer Brokerage Receipt</h3>
              <button type="button" className="agency-toggle-btn" onClick={() => setCustomerPayTarget(null)} aria-label="Close">
                <XIcon size={18} />
              </button>
            </div>
            <form onSubmit={handleSubmitCustomerMarkPaid}>
              <div className="agency-modal-body">
                <p style={{ margin: 0, fontSize: "0.84rem", color: "var(--ag-text-soft)" }}>
                  Mark customer {customerPayTarget.transactionType} brokerage of{" "}
                  <strong>{formatInrCurrency(customerPayTarget.netPayable)}</strong> as Paid.
                </p>
                <div className="agency-form-group">
                  <label>Receipt / Bank Reference *</label>
                  <input
                    className="agency-input"
                    type="text"
                    value={customerPayRef}
                    onChange={(e) => setCustomerPayRef(e.target.value)}
                    placeholder="e.g. REC-2026-0041 or UPI ref"
                    required
                  />
                </div>
              </div>
              <div className="agency-modal-foot">
                <button type="button" className="agency-btn-secondary" onClick={() => setCustomerPayTarget(null)}>
                  Cancel
                </button>
                <button type="submit" className="agency-btn-action" disabled={submitting}>
                  {submitting ? "Saving..." : "Confirm Customer Paid"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
