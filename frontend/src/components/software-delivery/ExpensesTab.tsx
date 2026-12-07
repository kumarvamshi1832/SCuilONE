import { useState } from "react";
import {
  createProjectExpense,
  decideProjectExpense,
  listProjectExpenses,
} from "../../services/softwareLifecycleService";
import { extractBackendDetail } from "../../services/softwareRequestManager";
import {
  PROJECT_EXPENSE_CATEGORIES,
  type ProjectExpense,
  type ProjectExpenseCategory,
} from "../../types/softwareLifecycle";
import {
  Dialog,
  EmptyState,
  formatDate,
  formatMoney,
  LoadingRows,
  Metric,
  Notice,
  StatusBadge,
  blankToNull,
  useAction,
  useLoad,
} from "./lifecycleShared";

interface Props {
  projectId: string;
  currency: string;
  /** software_project.update: submit expenses. */
  canSubmit: boolean;
  /** software_invoice.create: approve / reject expenses (Tenant Owner/Admin and Manager). */
  canDecide: boolean;
  onChanged: () => void;
}

interface ExpenseForm {
  category: ProjectExpenseCategory;
  description: string;
  amount: string;
  expenseDate: string;
  vendor: string;
  receiptUrl: string;
}

const today = () => new Date().toISOString().slice(0, 10);

export default function ExpensesTab({ projectId, currency, canSubmit, canDecide, onChanged }: Props) {
  const expenses = useLoad(() => listProjectExpenses(projectId), [projectId]);
  const [creating, setCreating] = useState<ExpenseForm | null>(null);
  const [rejecting, setRejecting] = useState<{ expense: ProjectExpense; reason: string } | null>(null);
  const [rowBusy, setRowBusy] = useState<string | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const action = useAction();

  const rows = expenses.data ?? [];
  const sumBy = (status: string) =>
    rows.filter((e) => e.approval_status === status).reduce((total, e) => total + e.amount, 0);

  const closeDialogs = () => {
    setCreating(null);
    setRejecting(null);
    action.setError(null);
  };

  const submitCreate = () => {
    if (!creating) return;
    const amount = Number(creating.amount);
    if (!Number.isFinite(amount) || amount <= 0) {
      action.setError("Amount must be greater than zero.");
      return;
    }
    void action.run(
      () =>
        createProjectExpense(projectId, {
          category: creating.category,
          description: creating.description.trim(),
          amount,
          currency,
          expense_date: creating.expenseDate,
          vendor_reference: blankToNull(creating.vendor),
          receipt_url: blankToNull(creating.receiptUrl),
        }),
      () => {
        closeDialogs();
        setNotice("Expense submitted for approval.");
        expenses.reload();
        onChanged();
      }
    );
  };

  const decide = async (expense: ProjectExpense, decision: "Approved" | "Rejected", reason?: string) => {
    if (rowBusy) return;
    setRowBusy(expense.id);
    setRowError(null);
    setNotice(null);
    try {
      await decideProjectExpense(projectId, expense.id, { decision, rejection_reason: reason ?? null });
      setRejecting(null);
      setNotice(`Expense ${decision.toLowerCase()}.`);
      expenses.reload();
      onChanged();
    } catch (err) {
      setRowError(extractBackendDetail(err));
    } finally {
      setRowBusy(null);
    }
  };

  return (
    <section className="swl-panel" aria-labelledby="exp-heading">
      <div className="swl-panel-head">
        <div>
          <h3 id="exp-heading">Project Expenses</h3>
          <p>Third-party costs (hosting, licences, vendors). Only approved expenses count towards project cost.</p>
        </div>
        {canSubmit && (
          <button type="button" className="sw-btn-primary" onClick={() => { action.setError(null); setCreating({ category: "Cloud Hosting", description: "", amount: "", expenseDate: today(), vendor: "", receiptUrl: "" }); }}>
            + Submit Expense
          </button>
        )}
      </div>

      <div className="swl-metrics" style={{ marginBottom: 14 }}>
        <Metric label="Approved" value={formatMoney(sumBy("Approved"), currency)} />
        <Metric label="Pending approval" value={formatMoney(sumBy("Pending"), currency)} />
        <Metric label="Rejected" value={formatMoney(sumBy("Rejected"), currency)} />
      </div>

      {!canDecide && rows.some((e) => e.approval_status === "Pending") && (
        <Notice>Approving or rejecting expenses is limited to a Tenant Owner, Tenant Admin or Manager.</Notice>
      )}
      {notice && <Notice>{notice}</Notice>}
      {rowError && <Notice tone="warn">{rowError}</Notice>}
      {expenses.error && <Notice tone="warn">{expenses.error}</Notice>}

      {expenses.loading ? (
        <LoadingRows />
      ) : rows.length === 0 && !expenses.error ? (
        <EmptyState title="No expenses recorded" />
      ) : (
        <div className="swl-table-scroll">
          <table className="sw-data-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Category</th>
                <th>Description</th>
                <th style={{ textAlign: "right" }}>Amount</th>
                <th>Status</th>
                {canDecide && <th aria-label="Actions" />}
              </tr>
            </thead>
            <tbody>
              {rows.map((expense) => (
                <tr key={expense.id}>
                  <td>{formatDate(expense.expense_date)}</td>
                  <td>{expense.category}</td>
                  <td>
                    {expense.description}
                    {expense.vendor_reference ? <div className="swl-muted">Ref: {expense.vendor_reference}</div> : null}
                    {expense.receipt_url ? (
                      <div>
                        <a href={expense.receipt_url} target="_blank" rel="noopener noreferrer">Receipt</a>
                      </div>
                    ) : null}
                  </td>
                  <td style={{ textAlign: "right" }}>{formatMoney(expense.amount, expense.currency)}</td>
                  <td><StatusBadge status={expense.approval_status} /></td>
                  {canDecide && (
                    <td>
                      {expense.approval_status === "Pending" && (
                        <div className="swl-actions-cell">
                          <button type="button" className="sw-btn-primary swl-btn-small" disabled={rowBusy === expense.id} onClick={() => void decide(expense, "Approved")}>
                            Approve
                          </button>
                          <button type="button" className="sw-btn-secondary swl-btn-small" disabled={rowBusy === expense.id} onClick={() => setRejecting({ expense, reason: "" })}>
                            Reject
                          </button>
                        </div>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {creating && (
        <Dialog title="Submit Expense" submitLabel="Submit Expense" onClose={closeDialogs} onSubmit={submitCreate} busy={action.busy} error={action.error} submitDisabled={creating.description.trim().length < 3 || !creating.amount}>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="ex-cat">Category *</label>
              <select id="ex-cat" className="sw-form-select" value={creating.category} onChange={(e) => setCreating({ ...creating, category: e.target.value as ProjectExpenseCategory })}>
                {PROJECT_EXPENSE_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
            <div className="sw-form-group">
              <label htmlFor="ex-date">Expense date *</label>
              <input id="ex-date" className="sw-form-input" type="date" value={creating.expenseDate} onChange={(e) => setCreating({ ...creating, expenseDate: e.target.value })} required />
            </div>
          </div>
          <div className="sw-form-group">
            <label htmlFor="ex-desc">Description *</label>
            <textarea id="ex-desc" className="sw-form-textarea" value={creating.description} onChange={(e) => setCreating({ ...creating, description: e.target.value })} required />
          </div>
          <div className="sw-form-row">
            <div className="sw-form-group">
              <label htmlFor="ex-amount">Amount ({currency}) *</label>
              <input id="ex-amount" className="sw-form-input" type="number" min="0.01" step="0.01" value={creating.amount} onChange={(e) => setCreating({ ...creating, amount: e.target.value })} required />
            </div>
            <div className="sw-form-group">
              <label htmlFor="ex-ref">Vendor reference</label>
              <input id="ex-ref" className="sw-form-input" maxLength={180} value={creating.vendor} onChange={(e) => setCreating({ ...creating, vendor: e.target.value })} />
            </div>
          </div>
          <div className="sw-form-group">
            <label htmlFor="ex-receipt">Receipt URL</label>
            <input id="ex-receipt" className="sw-form-input" type="url" placeholder="https://" value={creating.receiptUrl} onChange={(e) => setCreating({ ...creating, receiptUrl: e.target.value })} />
          </div>
        </Dialog>
      )}

      {rejecting && (
        <Dialog title="Reject Expense" submitLabel="Reject Expense" onClose={closeDialogs} onSubmit={() => void decide(rejecting.expense, "Rejected", rejecting.reason.trim() || undefined)} busy={rowBusy === rejecting.expense.id}>
          <p className="swl-muted">
            {rejecting.expense.category}: {formatMoney(rejecting.expense.amount, rejecting.expense.currency)}
          </p>
          <div className="sw-form-group">
            <label htmlFor="ex-reason">Reason (optional)</label>
            <textarea id="ex-reason" className="sw-form-textarea" value={rejecting.reason} onChange={(e) => setRejecting({ ...rejecting, reason: e.target.value })} />
          </div>
        </Dialog>
      )}
    </section>
  );
}
