import { useState } from "react";
import { bulkSetSalesTargets, createSalesTarget } from "../../services/salesTargetService";
import {
  SALES_TARGET_METRICS,
  SALES_TARGET_METRIC_LABELS,
  SALES_TARGET_PERIOD_TYPES,
  type SalesTargetInput,
  type SalesTargetMetric,
  type SalesTargetPeriodType,
  type SalesTargetRow,
} from "../../types/salesTarget";
import type { User } from "../../types/user";
import { Dialog, useAction } from "../software-delivery/lifecycleShared";
import { localDateKey } from "../software-growth/growthShared";

export type SalesTargetFormMode = { kind: "create" } | { kind: "bulk" } | { kind: "edit"; row: SalesTargetRow };

/** What was just saved, so the page can make sure its filters still show it. */
export interface SavedTargets {
  metric: SalesTargetMetric;
  periodStart: string;
  periodEnd: string;
  userNames: string[];
}

interface Props {
  mode: SalesTargetFormMode;
  users: User[];
  defaultMetric: SalesTargetMetric;
  onClose: () => void;
  onSaved: (message: string, saved: SavedTargets) => void;
}

const MAX_BULK = 100;
const MAX_VALUE = 999_999_999_999.99;

/** First and last day of the month, quarter or calendar year that contains `anchor` (YYYY-MM-DD). */
export function periodBounds(type: SalesTargetPeriodType, anchor: string): { start: string; end: string } {
  const [year = 0, month = 1] = anchor.split("-").map(Number);
  const firstMonth = type === "Month" ? month - 1 : type === "Quarter" ? Math.floor((month - 1) / 3) * 3 : 0;
  const length = type === "Month" ? 1 : type === "Quarter" ? 3 : 12;
  return {
    start: localDateKey(new Date(year, firstMonth, 1)),
    end: localDateKey(new Date(year, firstMonth + length, 0)),
  };
}

function parseTargetValue(raw: string): number | null {
  if (raw.trim() === "") return null;
  const value = Number(raw);
  if (!Number.isFinite(value) || value < 0 || value > MAX_VALUE) return null;
  return Math.round(value * 100) / 100;
}

/**
 * Create one target, set the same period for several people at once, or edit an existing target. Editing goes through
 * the bulk upsert because the API has no update route; the user, metric and period identify the target and stay locked.
 */
export default function SalesTargetForm({ mode, users, defaultMetric, onClose, onSaved }: Props) {
  const editing = mode.kind === "edit" ? mode.row : null;
  const initialBounds = periodBounds("Month", localDateKey());
  const [userId, setUserId] = useState(editing?.user_id ?? "");
  const [selected, setSelected] = useState<string[]>([]);
  const [overrides, setOverrides] = useState<Record<string, string>>({});
  const [metric, setMetric] = useState<SalesTargetMetric>(editing?.metric ?? defaultMetric);
  const [periodType, setPeriodType] = useState<SalesTargetPeriodType>(editing?.period_type ?? "Month");
  const [start, setStart] = useState(editing?.period_start ?? initialBounds.start);
  const [end, setEnd] = useState(editing?.period_end ?? initialBounds.end);
  const [value, setValue] = useState(editing ? String(editing.target) : "");
  const [currency, setCurrency] = useState(editing?.currency ?? "INR");
  const [upsert, setUpsert] = useState(true);
  const action = useAction();

  const changePeriodType = (next: SalesTargetPeriodType) => {
    setPeriodType(next);
    if (!editing && start) {
      const bounds = periodBounds(next, start);
      setStart(bounds.start);
      setEnd(bounds.end);
    }
  };

  const toggleUser = (id: string) =>
    setSelected((prev) => (prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]));

  const submit = () => {
    if (end < start) {
      action.setError("The period end date cannot be before the start date.");
      return;
    }
    const code = currency.trim().toUpperCase();
    if (code.length < 3 || code.length > 10) {
      action.setError("Enter a currency code of 3 to 10 characters, for example INR.");
      return;
    }
    const base = { period_type: periodType, period_start: start, period_end: end, metric, currency: code };
    const saved = (userNames: string[]): SavedTargets => ({ metric, periodStart: start, periodEnd: end, userNames });

    if (mode.kind === "bulk") {
      if (selected.length === 0) {
        action.setError("Select at least one team member.");
        return;
      }
      if (selected.length > MAX_BULK) {
        action.setError(`A bulk update can set at most ${MAX_BULK} targets.`);
        return;
      }
      const targets: SalesTargetInput[] = [];
      for (const id of selected) {
        const amount = parseTargetValue(overrides[id]?.trim() ? overrides[id] : value);
        if (amount === null) {
          const name = users.find((u) => u.id === id)?.full_name ?? "a selected member";
          action.setError(`Enter a target of zero or more for ${name}.`);
          return;
        }
        targets.push({ ...base, user_id: id, target_value: amount });
      }
      void action.run(
        () => bulkSetSalesTargets({ targets, upsert }),
        (result) =>
          onSaved(
            `Targets saved: ${result.created} created, ${result.updated} updated.`,
            saved(users.filter((u) => selected.includes(u.id)).map((u) => u.full_name))
          )
      );
      return;
    }

    const amount = parseTargetValue(value);
    if (amount === null) {
      action.setError("Enter a target value of zero or more.");
      return;
    }
    const payload: SalesTargetInput = { ...base, user_id: userId, target_value: amount };
    if (editing) {
      void action.run(
        () => bulkSetSalesTargets({ targets: [payload], upsert: true }),
        () => onSaved(`Target updated for ${editing.user_name}.`, saved([editing.user_name]))
      );
    } else {
      void action.run(
        () => createSalesTarget(payload),
        (row) => onSaved(`Target created for ${row.user_name}.`, saved([row.user_name]))
      );
    }
  };

  const title = mode.kind === "bulk" ? "Set targets in bulk" : editing ? "Edit sales target" : "New sales target";
  const valueLabel = metric === "closed_won_value" ? "Target value" : "Target count";

  return (
    <Dialog
      title={title}
      submitLabel={editing ? "Save changes" : mode.kind === "bulk" ? "Save targets" : "Create target"}
      onClose={onClose}
      onSubmit={submit}
      busy={action.busy}
      error={action.error}
      submitDisabled={!start || !end || (mode.kind === "bulk" ? selected.length === 0 : !userId || !value.trim())}
      wide={mode.kind === "bulk"}
    >
      {mode.kind === "bulk" ? (
        <fieldset className="swg-fieldset sw-form-group">
          <legend>Team members * ({selected.length} selected)</legend>
          <div className="swg-check-grid">
            {users.map((user) => (
              <label key={user.id} className="swl-checkbox">
                <input type="checkbox" checked={selected.includes(user.id)} onChange={() => toggleUser(user.id)} />
                <span>{user.full_name}</span>
              </label>
            ))}
          </div>
        </fieldset>
      ) : (
        <div className="sw-form-group">
          <label htmlFor="st-user">Team member *</label>
          <select id="st-user" className="sw-form-select" value={userId} onChange={(e) => setUserId(e.target.value)} disabled={!!editing} required>
            <option value="">Select a team member</option>
            {editing && !users.some((u) => u.id === editing.user_id) && <option value={editing.user_id}>{editing.user_name}</option>}
            {users.map((user) => (
              <option key={user.id} value={user.id}>{user.full_name}</option>
            ))}
          </select>
        </div>
      )}

      <div className="sw-form-row">
        <div className="sw-form-group">
          <label htmlFor="st-metric">Metric *</label>
          <select id="st-metric" className="sw-form-select" value={metric} onChange={(e) => setMetric(e.target.value as SalesTargetMetric)} disabled={!!editing}>
            {SALES_TARGET_METRICS.map((m) => (
              <option key={m} value={m}>{SALES_TARGET_METRIC_LABELS[m]}</option>
            ))}
          </select>
        </div>
        <div className="sw-form-group">
          <label htmlFor="st-period">Period type *</label>
          <select id="st-period" className="sw-form-select" value={periodType} onChange={(e) => changePeriodType(e.target.value as SalesTargetPeriodType)}>
            {SALES_TARGET_PERIOD_TYPES.map((p) => (
              <option key={p} value={p}>{p}</option>
            ))}
          </select>
        </div>
      </div>

      <div className="sw-form-row">
        <div className="sw-form-group">
          <label htmlFor="st-start">Period start *</label>
          <input id="st-start" className="sw-form-input" type="date" value={start} onChange={(e) => setStart(e.target.value)} disabled={!!editing} required />
        </div>
        <div className="sw-form-group">
          <label htmlFor="st-end">Period end *</label>
          <input id="st-end" className="sw-form-input" type="date" value={end} min={start || undefined} onChange={(e) => setEnd(e.target.value)} disabled={!!editing} required />
        </div>
      </div>

      <div className="sw-form-row">
        <div className="sw-form-group">
          <label htmlFor="st-value">{mode.kind === "bulk" ? `${valueLabel} for everyone` : `${valueLabel} *`}</label>
          <input id="st-value" className="sw-form-input" type="number" min="0" step="0.01" value={value} onChange={(e) => setValue(e.target.value)} />
        </div>
        <div className="sw-form-group">
          <label htmlFor="st-currency">Currency *</label>
          <input id="st-currency" className="sw-form-input" value={currency} maxLength={10} onChange={(e) => setCurrency(e.target.value.toUpperCase())} required />
        </div>
      </div>

      {mode.kind === "bulk" && selected.length > 0 && (
        <fieldset className="swg-fieldset sw-form-group">
          <legend>Individual values (leave blank to use the value above)</legend>
          <div className="swg-bulk-values">
            {selected.map((id) => (
              <label key={id} className="swg-bulk-row">
                <span>{users.find((u) => u.id === id)?.full_name}</span>
                <input className="sw-form-input" type="number" min="0" step="0.01" placeholder={value || "Value"} value={overrides[id] ?? ""} onChange={(e) => setOverrides({ ...overrides, [id]: e.target.value })} />
              </label>
            ))}
          </div>
        </fieldset>
      )}

      {mode.kind === "bulk" && (
        <label className="swl-checkbox">
          <input type="checkbox" checked={upsert} onChange={(e) => setUpsert(e.target.checked)} />
          <span>Update targets that already exist for the same person, metric and period</span>
        </label>
      )}
      {editing && <p className="swl-muted">The member, metric and dates identify this target and cannot be changed.</p>}
    </Dialog>
  );
}
