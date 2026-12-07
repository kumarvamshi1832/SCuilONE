import { formatDate, formatMoney, ProgressBar } from "../software-delivery/lifecycleShared";
import { SALES_TARGET_METRIC_LABELS, type SalesTargetMetric, type SalesTargetRow } from "../../types/salesTarget";

/** Money metrics are shown in the target's currency; the count metrics are plain numbers. */
export function formatTargetValue(value: number, metric: SalesTargetMetric, currency: string): string {
  return metric === "closed_won_value" ? formatMoney(value, currency) : value.toLocaleString("en-IN");
}

/** One target as a card: achieved against target, the remaining gap and (for value targets) the pipeline forecast. */
export default function SalesTargetProgress({ row }: { row: SalesTargetRow }) {
  const money = (value: number) => formatTargetValue(value, row.metric, row.currency);
  return (
    <article className="swl-panel" aria-label={`${SALES_TARGET_METRIC_LABELS[row.metric]} target`}>
      <div className="swl-panel-head">
        <div>
          <h3>{SALES_TARGET_METRIC_LABELS[row.metric]}</h3>
          <p>
            {row.period_type}: {formatDate(row.period_start)} to {formatDate(row.period_end)}
          </p>
        </div>
      </div>
      <div className="swg-target-figures">
        <strong>{money(row.achieved)}</strong>
        <span className="swl-muted">of {money(row.target)}</span>
      </div>
      <ProgressBar percent={row.attainment_percent} />
      <dl className="swl-kv" style={{ marginTop: 14 }}>
        <div>
          <dt>Attainment</dt>
          <dd>{row.attainment_percent.toLocaleString("en-IN")}%</dd>
        </div>
        <div>
          <dt>Remaining</dt>
          <dd>{money(row.gap)}</dd>
        </div>
        {row.metric === "closed_won_value" && (
          <>
            <div>
              <dt>Open pipeline</dt>
              <dd>{money(row.open_pipeline)}</dd>
            </div>
            <div>
              <dt title={row.projected_total_label}>Projected total</dt>
              <dd>{money(row.projected_total)}</dd>
            </div>
          </>
        )}
      </dl>
      {row.metric === "closed_won_value" && <p className="swl-muted">{row.projected_total_label}</p>}
    </article>
  );
}
