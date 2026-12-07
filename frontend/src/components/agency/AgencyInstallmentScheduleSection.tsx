import { useEffect } from "react";
import type { AgencyBookingPaymentSummary } from "../../types/agencyWorkflow";
import {
  type AgencyInstallmentScheduleRow,
  type TrackedAgencyBookingRequest,
  buildAgencyInstallmentScheduleView,
  formatInrCurrency,
  getBadgeToneClass,
  getInstallmentStatusBadgeClass,
  resolveSalePaymentProgressSummary,
} from "../../utils/agencyCollaborationView";
import { AlertCircleIcon } from "../common/SupportPortalIcons";

interface AgencyInstallmentScheduleSectionProps {
  title?: string;
  subtitle?: string;
  request?: TrackedAgencyBookingRequest | null;
  paymentSummary?: AgencyBookingPaymentSummary | null;
  bookingId?: string | null;
  summaryLoading?: boolean;
  summaryError?: string | null;
  selectedInstallmentId?: string | null;
  onSelectInstallment?: (row: AgencyInstallmentScheduleRow) => void;
  onSyncSummary?: () => void;
}

export default function AgencyInstallmentScheduleSection({
  title = "Payment Details & Installment Schedule",
  subtitle = "Calculated strictly from verified & credited backend payments (pending and rejected proofs do not reduce balance).",
  request,
  paymentSummary,
  bookingId,
  summaryLoading = false,
  summaryError = null,
  selectedInstallmentId = null,
  onSelectInstallment,
  onSyncSummary,
}: AgencyInstallmentScheduleSectionProps) {
  const progress = resolveSalePaymentProgressSummary(request, paymentSummary);
  const schedule = buildAgencyInstallmentScheduleView(request, paymentSummary);
  const targetBookingId = bookingId || request?.confirmedBookingId || paymentSummary?.booking_id;

  useEffect(() => {
    if (!summaryLoading && targetBookingId && !schedule.hasSchedule) {
      console.debug(
        `[AgencyInstallmentScheduleSection] GET /api/v1/agency/bookings/${targetBookingId}/payment-summary did not return installment schedule rows; showing friendly empty state.`
      );
    }
  }, [summaryLoading, targetBookingId, schedule.hasSchedule]);

  return (
    <div className="agency-payment-summary-box">
      <div className="agency-payment-summary-head">
        <div>
          <strong style={{ fontSize: "0.92rem", color: "var(--ag-text)" }}>
            {title}
          </strong>
          <div className="ag-meta">
            {subtitle}
          </div>
        </div>
        <div className="ag-row-wrap ag-row-center">
          <span className={`agency-badge ${getBadgeToneClass(progress.overallPaymentStatusLabel)}`}>
            {progress.overallPaymentStatusLabel}
          </span>
          {targetBookingId && onSyncSummary && (
            <button
              type="button"
              className="agency-btn-secondary agency-btn-sm"
              disabled={summaryLoading}
              onClick={onSyncSummary}
            >
              {summaryLoading ? "Syncing..." : "Sync Summary"}
            </button>
          )}
        </div>
      </div>

      {summaryLoading && (
        <div className="ag-meta">
          Loading authoritative payment summary &amp; installment details from server...
        </div>
      )}

      {summaryError && (
        <div className="agency-alert agency-alert-error" style={{ marginBottom: 0 }}>
          <div className="agency-alert-content">
            <AlertCircleIcon size={15} />
            <span>{summaryError}</span>
          </div>
        </div>
      )}

      <div className="agency-payment-summary-grid">
        <div className="agency-payment-summary-item">
          <span className="agency-payment-summary-label">Total Property Price</span>
          <span className="agency-payment-summary-value">
            {formatInrCurrency(progress.propertyPrice)}
          </span>
        </div>

        <div className="agency-payment-summary-item">
          <span className="agency-payment-summary-label">Confirmed Token</span>
          <span className="agency-payment-summary-value ag-tone-accent">
            {progress.isTokenConfirmed && progress.confirmedToken !== null
              ? formatInrCurrency(progress.confirmedToken)
              : "Pending"}
          </span>
          <span className="agency-amount-subnote">
            <span className={`agency-badge ${getBadgeToneClass(progress.tokenStatusLabel)}`}>
              {progress.tokenStatusLabel}
            </span>
          </span>
        </div>

        <div className="agency-payment-summary-item">
          <span className="agency-payment-summary-label">Verified Amount Paid</span>
          <span className="agency-payment-summary-value ag-tone-success">
            {formatInrCurrency(progress.totalPaid)}
          </span>
          {progress.additionalPaid > 0 && (
            <span className="agency-amount-subnote ag-tone-success">
              Includes +{formatInrCurrency(progress.additionalPaid)} installments/addl.
            </span>
          )}
        </div>

        <div className="agency-payment-summary-item">
          <span className="agency-payment-summary-label">Pending Verification</span>
          <span
            className="agency-payment-summary-value"
            style={{ color: progress.underVerificationAmount > 0 ? "var(--ag-accent-text)" : "var(--ag-text-muted)" }}
          >
            {formatInrCurrency(progress.underVerificationAmount)}
          </span>
          <span className="agency-amount-subnote">
            {progress.pendingCount > 0
              ? `${progress.pendingCount} proof(s) awaiting finance check`
              : "Not credited until verified"}
          </span>
        </div>

        <div className="agency-payment-summary-item">
          <span className="agency-payment-summary-label">Rejected Payments</span>
          <span
            className="agency-payment-summary-value"
            style={{ color: progress.failedOrRejectedCount > 0 ? "var(--ag-danger)" : "var(--ag-text-muted)" }}
          >
            {formatInrCurrency(progress.rejectedAmount)}
          </span>
          <span className="agency-amount-subnote">
            {progress.failedOrRejectedCount} rejected/failed attempt(s)
          </span>
        </div>

        <div
          className={`agency-payment-summary-item ${
            progress.remainingBalance <= 0 && progress.totalPaid > 0
              ? "settled-highlight"
              : "remaining-highlight"
          }`}
        >
          <span className="agency-payment-summary-label">Remaining Balance</span>
          <span
            className="agency-payment-summary-value"
            style={{
              color:
                progress.remainingBalance <= 0 && progress.totalPaid > 0
                  ? "var(--ag-success)"
                  : "var(--ag-warning)",
            }}
          >
            {formatInrCurrency(progress.remainingBalance)}
          </span>
        </div>

        <div className="agency-payment-summary-item">
          <span className="agency-payment-summary-label">Payment Preference</span>
          <span className="agency-payment-summary-value" style={{ fontSize: "0.86rem" }}>
            {schedule.paymentPreference || "Not exposed by API"}
          </span>
        </div>

        <div className="agency-payment-summary-item">
          <span className="agency-payment-summary-label">Total Installments</span>
          <span className="agency-payment-summary-value" style={{ fontSize: "0.88rem" }}>
            {schedule.totalInstallments !== null ? schedule.totalInstallments : "—"}
          </span>
        </div>

        <div className="agency-payment-summary-item">
          <span className="agency-payment-summary-label">Installment Frequency</span>
          <span className="agency-payment-summary-value" style={{ fontSize: "0.86rem" }}>
            {schedule.installmentFrequency || "—"}
          </span>
        </div>
      </div>

      <div className="agency-progress-wrap">
        <div className="agency-progress-meta">
          <span>
            Property Price: <strong>{formatInrCurrency(progress.propertyPrice)}</strong>
          </span>
          <span>
            Verified Paid:{" "}
            <strong className="ag-tone-success">
              {formatInrCurrency(progress.totalPaid)} ({progress.progressPercent}%)
            </strong>
          </span>
          <span>
            Remaining:{" "}
            <strong
              style={{
                color:
                  progress.remainingBalance <= 0 && progress.totalPaid > 0
                    ? "var(--ag-success)"
                    : "var(--ag-warning)",
              }}
            >
              {formatInrCurrency(progress.remainingBalance)}
            </strong>
          </span>
        </div>
        <div className="agency-progress-track lg">
          <div
            className="agency-progress-fill"
            style={{ width: `${progress.progressPercent}%` }}
          />
        </div>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 4 }}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 8,
            flexWrap: "wrap",
          }}
        >
          <strong style={{ fontSize: "0.86rem", color: "var(--ag-text)" }}>
            Installment Schedule
          </strong>
          {schedule.hasSchedule && (
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap", fontSize: "0.74rem" }}>
              <span className="agency-badge active">{schedule.paidCount} Paid</span>
              {schedule.partialCount > 0 && (
                <span className="agency-badge info">{schedule.partialCount} Partially Paid</span>
              )}
              {schedule.pendingCount > 0 && (
                <span className="agency-badge pending">{schedule.pendingCount} Pending</span>
              )}
              {schedule.overdueCount > 0 && (
                <span className="agency-badge rejected">{schedule.overdueCount} Overdue</span>
              )}
            </div>
          )}
        </div>

        {schedule.hasSchedule ? (
          <div className="agency-table-wrap">
            <table className="agency-table">
              <thead>
                <tr>
                  <th>Installment #</th>
                  <th>Month</th>
                  <th>Due Date</th>
                  <th>Amount</th>
                  <th>Paid Amount</th>
                  <th>Balance</th>
                  <th>Status</th>
                  {onSelectInstallment && <th className="agency-col-actions">Action</th>}
                </tr>
              </thead>
              <tbody>
                {schedule.rows.map((row) => {
                  const isSelected = Boolean(selectedInstallmentId && selectedInstallmentId === row.id);
                  return (
                    <tr
                      key={row.id}
                      className={isSelected ? "agency-installment-row-selected" : undefined}
                    >
                      <td>
                        <strong>{row.label}</strong>
                        {row.name !== row.label && (
                          <div className="ag-meta">
                            {row.name}
                          </div>
                        )}
                      </td>
                      <td>{row.month}</td>
                      <td>{row.dueDateFormatted}</td>
                      <td>
                        <strong>{formatInrCurrency(row.amount)}</strong>
                      </td>
                      <td style={{ color: row.paidAmount > 0 ? "var(--ag-success)" : "var(--ag-text-muted)", fontWeight: 600 }}>
                        {formatInrCurrency(row.paidAmount)}
                        {row.statusNote && (
                          <div style={{ fontSize: "0.7rem", color: "var(--ag-accent-text)", fontWeight: 500 }}>
                            {row.statusNote}
                          </div>
                        )}
                      </td>
                      <td
                        style={{
                          color: row.balance <= 0 ? "var(--ag-success)" : "var(--ag-warning)",
                          fontWeight: 600,
                        }}
                      >
                        {formatInrCurrency(row.balance)}
                      </td>
                      <td>
                        <span className={`agency-badge ${getInstallmentStatusBadgeClass(row.status)}`}>
                          {row.status}
                        </span>
                      </td>
                      {onSelectInstallment && (
                        <td className="ag-text-right">
                          {row.isSelectable ? (
                            <button
                              type="button"
                              className={`${isSelected ? "agency-btn-secondary" : "agency-btn-action"} agency-btn-sm`}
                              onClick={() => onSelectInstallment(row)}
                            >
                              {isSelected ? "Selected ✓" : "Select / Pay"}
                            </button>
                          ) : (
                            <span className="ag-meta">
                              {row.status === "Paid"
                                ? "Paid"
                                : row.status === "Cancelled"
                                ? "Cancelled"
                                : "Verifying"}
                            </span>
                          )}
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="agency-installment-empty-box" role="status">
            <div style={{ fontWeight: 600, color: "var(--ag-text)" }}>
              {schedule.emptyStateMessage}
            </div>
            <div style={{ fontSize: "0.76rem", color: "var(--ag-text-muted)", marginTop: 4, lineHeight: 1.45 }}>
              Once the company assigns an installment schedule, payable installments and due dates will appear here automatically.
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
