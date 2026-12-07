import { testWebhookEndpoint } from "../../services/webhookService";
import { ALL_EVENTS, type WebhookEndpoint, type WebhookTestResult } from "../../types/webhook";
import { Dialog, Notice, useAction } from "../software-delivery/lifecycleShared";

interface Props {
  endpoint: WebhookEndpoint;
  endpoints: WebhookEndpoint[];
  onClose: () => void;
  onQueued: (result: WebhookTestResult) => void;
}

/** The event the server picks for a test: the endpoint's first subscription, or `lead.created` for "all events". */
export function testEventFor(endpoint: WebhookEndpoint): string {
  const first = endpoint.subscribed_events[0];
  return first && first !== ALL_EVENTS ? first : "lead.created";
}

/**
 * The test route queues the event for every active endpoint subscribed to it, not only the chosen one, so the dialog
 * names each endpoint that will receive it before anything is sent.
 */
export default function WebhookTestDialog({ endpoint, endpoints, onClose, onQueued }: Props) {
  const action = useAction();
  const event = testEventFor(endpoint);
  const receivers = endpoints.filter(
    (item) => item.is_active && (item.subscribed_events.includes(event) || item.subscribed_events.includes(ALL_EVENTS))
  );

  return (
    <Dialog
      title={`Test ${endpoint.name}`}
      submitLabel="Queue test event"
      onClose={onClose}
      onSubmit={() => void action.run(() => testWebhookEndpoint(endpoint.id), onQueued)}
      busy={action.busy}
      error={action.error}
    >
      <p>
        A test <strong>{event}</strong> event with a sample payload will be queued. It is delivered by the server's
        background worker, so check the delivery history for the result.
      </p>
      {receivers.length > 1 && (
        <Notice tone="warn">
          The server sends the test to every active endpoint subscribed to {event}: {receivers.map((r) => r.name).join(", ")}.
        </Notice>
      )}
    </Dialog>
  );
}
