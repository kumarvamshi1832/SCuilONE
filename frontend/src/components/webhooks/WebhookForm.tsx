import { useState } from "react";
import { createWebhookEndpoint } from "../../services/webhookService";
import { ALL_EVENTS, WEBHOOK_EVENTS, type WebhookChannel, type WebhookEndpointWithSecret } from "../../types/webhook";
import { Dialog, useAction } from "../software-delivery/lifecycleShared";

interface Props {
  onClose: () => void;
  onCreated: (endpoint: WebhookEndpointWithSecret) => void;
}

/** New outgoing endpoint. The server enforces HTTPS and refuses local or private network addresses. */
export default function WebhookForm({ onClose, onCreated }: Props) {
  const [name, setName] = useState("");
  const [channel, setChannel] = useState<WebhookChannel>("generic");
  const [url, setUrl] = useState("");
  const [allEvents, setAllEvents] = useState(false);
  const [events, setEvents] = useState<string[]>([]);
  const action = useAction();

  const toggle = (event: string) =>
    setEvents((prev) => (prev.includes(event) ? prev.filter((item) => item !== event) : [...prev, event]));

  const submit = () => {
    const trimmedName = name.trim();
    const trimmedUrl = url.trim();
    if (trimmedName.length < 2) {
      action.setError("Enter a name of at least 2 characters.");
      return;
    }
    if (!/^https:\/\/\S+$/i.test(trimmedUrl) || trimmedUrl.length < 10) {
      action.setError("Enter a full address starting with https://");
      return;
    }
    const subscribed = allEvents ? [ALL_EVENTS] : events;
    if (subscribed.length === 0) {
      action.setError("Select at least one event.");
      return;
    }
    void action.run(
      () => createWebhookEndpoint({ name: trimmedName, channel_type: channel, url: trimmedUrl, subscribed_events: subscribed }),
      onCreated
    );
  };

  return (
    <Dialog title="New webhook endpoint" submitLabel="Create endpoint" onClose={onClose} onSubmit={submit} busy={action.busy} error={action.error} wide>
      <div className="sw-form-row">
        <div className="sw-form-group">
          <label htmlFor="wh-name">Name *</label>
          <input id="wh-name" className="sw-form-input" value={name} maxLength={150} onChange={(e) => setName(e.target.value)} required />
        </div>
        <div className="sw-form-group">
          <label htmlFor="wh-channel">Channel *</label>
          <select id="wh-channel" className="sw-form-select" value={channel} onChange={(e) => setChannel(e.target.value as WebhookChannel)}>
            <option value="generic">Generic (signed JSON)</option>
            <option value="slack">Slack incoming webhook</option>
          </select>
        </div>
      </div>
      <div className="sw-form-group">
        <label htmlFor="wh-url">Endpoint URL *</label>
        <input id="wh-url" className="sw-form-input" type="url" value={url} maxLength={500} placeholder="https://" onChange={(e) => setUrl(e.target.value)} required />
      </div>
      <fieldset className="swg-fieldset sw-form-group">
        <legend>Events *</legend>
        <label className="swl-checkbox" style={{ marginBottom: 8 }}>
          <input type="checkbox" checked={allEvents} onChange={(e) => setAllEvents(e.target.checked)} />
          <span>All events</span>
        </label>
        <div className="swg-check-grid">
          {WEBHOOK_EVENTS.map((event) => (
            <label key={event} className="swl-checkbox">
              <input type="checkbox" checked={allEvents || events.includes(event)} disabled={allEvents} onChange={() => toggle(event)} />
              <span>{event}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <p className="swl-muted">An endpoint cannot be edited after it is created. To change it, disable it and create a new one.</p>
    </Dialog>
  );
}
