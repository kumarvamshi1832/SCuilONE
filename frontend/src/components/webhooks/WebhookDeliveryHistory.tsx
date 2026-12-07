import { useState } from "react";
import { listWebhookDeliveries } from "../../services/webhookService";
import type { WebhookDeliveryStatus, WebhookEndpoint } from "../../types/webhook";
import { formatServerDateTime } from "../../utils/serverDate";
import { Pagination } from "../common/Pagination";
import { EmptyState, LoadingRows, StatusBadge, useLoad } from "../software-delivery/lifecycleShared";
import { LoadError } from "../software-growth/growthShared";

const STATUSES: WebhookDeliveryStatus[] = ["Pending", "Delivered", "Failed", "Dead"];
const PAGE_SIZE = 10;

/** Recent deliveries of one endpoint (the API returns the newest 100). */
export default function WebhookDeliveryHistory({ endpoint, onClose }: { endpoint: WebhookEndpoint; onClose: () => void }) {
  const deliveries = useLoad(() => listWebhookDeliveries(endpoint.id), [endpoint.id]);
  const [status, setStatus] = useState<WebhookDeliveryStatus | "">("");
  const [page, setPage] = useState(1);
  const rows = (deliveries.data ?? []).filter((row) => !status || row.status === status);
  const current = Math.min(page, Math.max(1, Math.ceil(rows.length / PAGE_SIZE)));
  const visible = rows.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE);

  return (
    <section className="swl-panel" aria-labelledby="wh-history">
      <div className="swl-panel-head">
        <div>
          <h3 id="wh-history">Delivery history: {endpoint.name}</h3>
          <p>Newest 100 deliveries. Queued deliveries are sent by the server's background worker, with retries.</p>
        </div>
        <div className="swg-header-actions">
          <button type="button" className="sw-btn-secondary swl-btn-small" onClick={deliveries.reload} disabled={deliveries.loading}>Refresh</button>
          <button type="button" className="sw-btn-secondary swl-btn-small" onClick={onClose}>Close</button>
        </div>
      </div>

      <div className="swl-toolbar">
        <div>
          <label htmlFor="wh-status">Status</label>
          <select id="wh-status" className="sw-filter-select" value={status} onChange={(e) => { setStatus(e.target.value as WebhookDeliveryStatus | ""); setPage(1); }}>
            <option value="">All statuses</option>
            {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
      </div>

      {deliveries.error ? (
        <LoadError message={deliveries.error} forbidden={deliveries.forbidden} onRetry={deliveries.reload} />
      ) : deliveries.loading ? (
        <LoadingRows />
      ) : rows.length === 0 ? (
        <EmptyState title="No deliveries">{status ? "No delivery has this status." : "Nothing has been queued for this endpoint yet."}</EmptyState>
      ) : (
        <>
          <div className="swl-table-scroll">
            <table className="sw-data-table">
              <thead>
                <tr><th>Event</th><th>Status</th><th>Attempts</th><th>Response</th><th>Queued</th><th>Delivered / next retry</th></tr>
              </thead>
              <tbody>
                {visible.map((row) => (
                  <tr key={row.id}>
                    <td>
                      {row.event_name}
                      <span className="swg-cell-sub">{row.event_id}</span>
                    </td>
                    <td><StatusBadge status={row.status === "Dead" ? "Failed" : row.status} />{row.status === "Dead" && <span className="swg-cell-sub">Gave up</span>}</td>
                    <td>{row.attempts}</td>
                    <td>
                      {row.last_response_code ?? "—"}
                      {row.last_error && <span className="swg-cell-sub swg-url">{row.last_error}</span>}
                    </td>
                    <td className="swg-nowrap">{formatServerDateTime(row.created_at)}</td>
                    <td className="swg-nowrap">
                      {row.delivered_at ? formatServerDateTime(row.delivered_at) : row.next_retry_at ? `Retry ${formatServerDateTime(row.next_retry_at)}` : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {rows.length > PAGE_SIZE && (
            <Pagination currentPage={current} totalItems={rows.length} pageSize={PAGE_SIZE} onPageChange={setPage} entityName="deliveries" />
          )}
        </>
      )}
    </section>
  );
}
