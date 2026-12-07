import { useState } from "react";
import { ALL_EVENTS, type WebhookEndpoint } from "../../types/webhook";
import { formatServerDate } from "../../utils/serverDate";
import { Pagination } from "../common/Pagination";
import { StatusBadge } from "../software-delivery/lifecycleShared";

interface Props {
  endpoints: WebhookEndpoint[];
  onHistory: (endpoint: WebhookEndpoint) => void;
  onTest: (endpoint: WebhookEndpoint) => void;
  onRotate: (endpoint: WebhookEndpoint) => void;
  onDisable: (endpoint: WebhookEndpoint) => void;
}

const PAGE_SIZE = 10;

export default function WebhookEndpointTable({ endpoints, onHistory, onTest, onRotate, onDisable }: Props) {
  const [page, setPage] = useState(1);
  const current = Math.min(page, Math.max(1, Math.ceil(endpoints.length / PAGE_SIZE)));
  const visible = endpoints.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE);

  return (
    <>
      <div className="swl-table-scroll">
        <table className="sw-data-table">
          <thead>
            <tr>
              <th>Endpoint</th>
              <th>Events</th>
              <th>Status</th>
              <th>Created</th>
              <th aria-label="Actions" />
            </tr>
          </thead>
          <tbody>
            {visible.map((endpoint) => (
              <tr key={endpoint.id}>
                <td>
                  <strong>{endpoint.name}</strong>
                  <span className="swg-cell-sub swg-url">{endpoint.url}</span>
                  <span className="swg-cell-sub">{endpoint.channel_type === "slack" ? "Slack" : "Generic JSON"}</span>
                </td>
                <td>
                  <div className="swg-tags">
                    {endpoint.subscribed_events.map((event) => (
                      <span key={event} className="swg-tag">{event === ALL_EVENTS ? "All events" : event}</span>
                    ))}
                  </div>
                </td>
                <td><StatusBadge status={endpoint.is_active ? "Active" : "Disabled"} /></td>
                <td className="swg-nowrap">{formatServerDate(endpoint.created_at)}</td>
                <td>
                  <div className="swl-actions-cell">
                    <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => onHistory(endpoint)}>Deliveries</button>
                    {endpoint.is_active && (
                      <>
                        <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => onTest(endpoint)}>Test</button>
                        <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => onRotate(endpoint)}>Rotate secret</button>
                        <button type="button" className="sw-btn-secondary swl-btn-small" onClick={() => onDisable(endpoint)}>Disable</button>
                      </>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {endpoints.length > PAGE_SIZE && (
        <Pagination currentPage={current} totalItems={endpoints.length} pageSize={PAGE_SIZE} onPageChange={setPage} entityName="endpoints" />
      )}
    </>
  );
}
