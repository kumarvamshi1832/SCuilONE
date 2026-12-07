import { useState } from "react";
import { Pagination } from "../common/Pagination";
import { formatDate, ProgressBar } from "../software-delivery/lifecycleShared";
import { SALES_TARGET_METRIC_LABELS, type SalesTargetRow } from "../../types/salesTarget";
import { formatTargetValue } from "./SalesTargetProgress";

interface Props {
  rows: SalesTargetRow[];
  showUser?: boolean;
  /** Omit for read-only tables. */
  onEdit?: (row: SalesTargetRow) => void;
}

const PAGE_SIZE = 10;

/** The target endpoints return every row, so paging happens in the browser. */
export default function SalesTargetTable({ rows, showUser = false, onEdit }: Props) {
  const [page, setPage] = useState(1);
  const current = Math.min(page, Math.max(1, Math.ceil(rows.length / PAGE_SIZE)));
  const visible = rows.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE);
  const showPipeline = rows.some((row) => row.metric === "closed_won_value");

  return (
    <>
      <div className="swl-table-scroll">
        <table className={`sw-data-table${onEdit ? " swg-sticky-actions" : ""}`}>
          <thead>
            <tr>
              {showUser && <th>Team member</th>}
              <th>Metric</th>
              <th>Period</th>
              <th>Target</th>
              <th>Achieved</th>
              <th>Attainment</th>
              <th>Remaining</th>
              {showPipeline && <th>Weighted pipeline</th>}
              {showPipeline && <th>Projected</th>}
              {onEdit && <th aria-label="Actions" />}
            </tr>
          </thead>
          <tbody>
            {visible.map((row) => {
              const value = (amount: number) => formatTargetValue(amount, row.metric, row.currency);
              const isValue = row.metric === "closed_won_value";
              return (
                <tr key={row.id}>
                  {showUser && <td>{row.user_name}</td>}
                  <td>{SALES_TARGET_METRIC_LABELS[row.metric]}</td>
                  <td>
                    <span className="swg-nowrap">
                      {formatDate(row.period_start)} to {formatDate(row.period_end)}
                    </span>
                    <span className="swg-cell-sub">{row.period_type}</span>
                  </td>
                  <td className="swg-nowrap">{value(row.target)}</td>
                  <td className="swg-nowrap">{value(row.achieved)}</td>
                  <td className="swg-progress-cell">
                    <ProgressBar percent={row.attainment_percent} />
                    {row.attainment_percent > 100 && (
                      <span className="swg-cell-sub">{row.attainment_percent.toLocaleString("en-IN")}% of target</span>
                    )}
                  </td>
                  <td className="swg-nowrap">{value(row.gap)}</td>
                  {showPipeline && <td className="swg-nowrap">{isValue ? value(row.weighted_pipeline) : "—"}</td>}
                  {showPipeline && <td className="swg-nowrap">{isValue ? value(row.projected_total) : "—"}</td>}
                  {onEdit && (
                    <td>
                      <div className="swl-actions-cell">
                        <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => onEdit(row)}>
                          Edit
                        </button>
                      </div>
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {rows.length > PAGE_SIZE && (
        <Pagination currentPage={current} totalItems={rows.length} pageSize={PAGE_SIZE} onPageChange={setPage} entityName="targets" />
      )}
    </>
  );
}
