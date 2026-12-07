/** Mirrors backend/app/routes/sales_targets.py (`/api/v1/sales-targets`). */

export const SALES_TARGET_METRICS = ["closed_won_value", "new_leads", "meetings_held"] as const;
export type SalesTargetMetric = (typeof SALES_TARGET_METRICS)[number];

export const SALES_TARGET_METRIC_LABELS: Record<SalesTargetMetric, string> = {
  closed_won_value: "Closed-won value",
  new_leads: "New leads",
  meetings_held: "Meetings held",
};

export const SALES_TARGET_PERIOD_TYPES = ["Month", "Quarter", "Year"] as const;
export type SalesTargetPeriodType = (typeof SALES_TARGET_PERIOD_TYPES)[number];

/** `SalesTargetCreateIn`. */
export interface SalesTargetInput {
  user_id: string;
  period_type: SalesTargetPeriodType;
  period_start: string;
  period_end: string;
  metric: SalesTargetMetric;
  target_value: number;
  currency: string;
}

/** `SalesTargetBulkIn`: 1 to 100 targets; with `upsert` an existing user/metric/period target is updated. */
export interface SalesTargetBulkInput {
  targets: SalesTargetInput[];
  upsert: boolean;
}

/** One computed row. Amounts are numbers; for the count metrics they are plain counts. */
export interface SalesTargetRow {
  id: string;
  user_id: string;
  user_name: string;
  period_type: SalesTargetPeriodType;
  period_start: string;
  period_end: string;
  metric: SalesTargetMetric;
  currency: string;
  target: number;
  achieved: number;
  attainment_percent: number;
  gap: number;
  open_pipeline: number;
  weighted_pipeline: number;
  projected_total: number;
  projected_total_label: string;
}

export interface SalesTargetListResponse {
  items: SalesTargetRow[];
}

export interface SalesTargetBulkResult {
  created: number;
  updated: number;
  items: SalesTargetRow[];
}

export interface TeamSalesTargetTotals {
  currency: string;
  target: number;
  achieved: number;
  open_pipeline: number;
  weighted_pipeline: number;
}

export interface TeamSalesTargetDashboard {
  metric: SalesTargetMetric;
  currencies: string[];
  /** Set (and `totals` null) when the targets use more than one currency. */
  mixed_currency_warning: string | null;
  totals: TeamSalesTargetTotals | null;
  items: SalesTargetRow[];
}
