
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import logging
import secrets
import socket
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta
from typing import Callable

from sqlalchemy.orm import Session

from app.core.mfa import _fernet
from app.core.timeutils import utcnow_naive
from app.models.software_growth_and_integrations import WebhookDelivery, WebhookEndpoint

logger = logging.getLogger("scuilone.webhooks")

SUPPORTED_WEBHOOK_EVENTS: frozenset[str] = frozenset({
    "lead.created",
    "lead.converted",
    "estimate.sent",
    "estimate.accepted",
    "contract.signed",
    "project.created",
    "milestone.approved",
    "invoice.sent",
    "invoice.paid",
    "support_ticket.created",
})

MAX_RESPONSE_BYTES = 4096
DEFAULT_TIMEOUT_SECONDS = 5


def encrypt_secret(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    return _fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")


def generate_webhook_secret() -> str:
    return f"whsec_{secrets.token_hex(24)}"


def sign_webhook_payload(secret: str, timestamp: str, body: bytes) -> str:
    """Compute HMAC-SHA256 over `<timestamp>.<body>` and return `sha256=<hex>`."""
    msg = f"{timestamp}.".encode("utf-8") + body
    digest = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_webhook_signature(secret: str, timestamp: str, body: bytes, signature_header: str) -> bool:
    expected = sign_webhook_payload(secret, timestamp, body)
    return hmac.compare_digest(expected, signature_header or "")


def verify_github_signature(secret: str, body: bytes, signature_header: str | None) -> bool:
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)


def _check_ip_allowed(ip_str: str) -> None:
    ip_obj = ipaddress.ip_address(ip_str)
    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        raise ValueError(f"Webhook target IP '{ip_str}' is in a blocked private/local range.")


def validate_webhook_url(url: str, *, resolver: Callable | None = None) -> str:
    """Enforce HTTPS-only and block localhost/private/link-local IPs after DNS resolution (SSRF protection)."""
    cleaned = (url or "").strip()
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme.lower() != "https":
        raise ValueError("Webhook URL must use https://")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ValueError("Webhook URL must include a valid hostname.")
    if host in ("localhost", "localhost.localdomain") or host.endswith(".localhost"):
        raise ValueError("Webhook URL cannot target localhost.")

    # Direct IP literal check
    try:
        _check_ip_allowed(host)
        return cleaned
    except ValueError as exc:
        if "blocked private/local range" in str(exc):
            raise

    # Resolve hostname and inspect all returned IPs
    resolve_fn = resolver or socket.getaddrinfo
    try:
        infos = resolve_fn(host, parsed.port or 443, type=socket.SOCK_STREAM)
    except Exception as exc:
        raise ValueError(f"Could not resolve webhook host '{host}': {exc}") from exc
    if not infos:
        raise ValueError(f"No IP addresses resolved for webhook host '{host}'.")
    for info in infos:
        sockaddr = info[4]
        if sockaddr and sockaddr[0]:
            _check_ip_allowed(sockaddr[0])
    return cleaned


def format_slack_message(event_name: str, payload: dict) -> dict:
    """Format a concise human-readable Slack incoming-webhook payload."""
    title = payload.get("title") or payload.get("name") or payload.get("invoice_number") or payload.get("contract_number") or ""
    project = payload.get("project_name") or ""
    if event_name == "milestone.approved" and title and project:
        text = f"{title} approved for Project {project}"
    elif event_name == "invoice.paid" and title:
        text = f"Invoice {title} marked Paid ({payload.get('currency', '')} {payload.get('total_amount', '')})".strip()
    elif title and project:
        text = f"[{event_name}] {title} (Project {project})"
    elif title:
        text = f"[{event_name}] {title}"
    else:
        text = f"[{event_name}] SCuilONE event triggered"
    return {"text": text}


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, f"Redirects are blocked for webhooks (HTTP {code})", headers, fp)


def _default_http_sender(url: str, body: bytes, headers: dict[str, str], timeout: int = DEFAULT_TIMEOUT_SECONDS) -> tuple[int, str]:
    validate_webhook_url(url)
    opener = urllib.request.build_opener(_NoRedirectHandler())
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read(MAX_RESPONSE_BYTES)
            return int(resp.status), raw.decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return int(exc.code), str(exc.reason)


def enqueue_webhook_event(db: Session, tenant_id: uuid.UUID, event_name: str, payload: dict) -> list[WebhookDelivery]:
    """Safely queue outgoing webhook deliveries for active matching endpoints; never raises."""
    if event_name not in SUPPORTED_WEBHOOK_EVENTS:
        return []
    created: list[WebhookDelivery] = []
    try:
        endpoints = (
            db.query(WebhookEndpoint)
            .filter(WebhookEndpoint.tenant_id == tenant_id, WebhookEndpoint.is_active.is_(True))
            .all()
        )
        now = utcnow_naive()
        for ep in endpoints:
            events = ep.subscribed_events if isinstance(ep.subscribed_events, list) else []
            if event_name not in events and "*" not in events:
                continue
            delivery = WebhookDelivery(
                tenant_id=tenant_id,
                endpoint_id=ep.id,
                event_id=f"evt_{uuid.uuid4().hex}",
                event_name=event_name,
                payload=payload,
                status="Pending",
                attempts=0,
                max_attempts=5,
                next_retry_at=now,
            )
            db.add(delivery)
            created.append(delivery)
        if created:
            db.flush()
    except Exception:
        logger.exception("Failed to enqueue webhook event %s for tenant %s", event_name, tenant_id)
    return created


def deliver_pending_webhooks_job(
    db: Session,
    today=None,
    dry_run: bool = False,
    *,
    now: datetime | None = None,
    sender: Callable | None = None,
) -> dict:
    """Deliver pending/retryable webhook deliveries with exponential backoff (2**attempts min)."""
    now = now or utcnow_naive()
    send_fn = sender or _default_http_sender
    summary = {"delivered": 0, "failed_retry_scheduled": 0, "dead": 0, "dry_run": dry_run}

    deliveries = (
        db.query(WebhookDelivery)
        .filter(
            WebhookDelivery.status.in_(("Pending", "Failed")),
            (WebhookDelivery.next_retry_at.is_(None)) | (WebhookDelivery.next_retry_at <= now),
        )
        .order_by(WebhookDelivery.created_at.asc())
        .all()
    )

    for d in deliveries:
        ep = db.query(WebhookEndpoint).filter(WebhookEndpoint.id == d.endpoint_id, WebhookEndpoint.is_active.is_(True)).first()
        if not ep:
            if not dry_run:
                d.status = "Dead"
                d.last_error = "Endpoint inactive or deleted"
            summary["dead"] += 1
            continue

        if dry_run:
            summary["delivered"] += 1
            continue

        secret = decrypt_secret(ep.secret_encrypted)
        ts = str(int(now.timestamp()))
        wire_payload = (
            format_slack_message(d.event_name, d.payload)
            if ep.channel_type == "slack"
            else {"event_id": d.event_id, "event": d.event_name, "data": d.payload}
        )
        body = json.dumps(wire_payload, sort_keys=True, default=str).encode("utf-8")
        sig = sign_webhook_payload(secret, ts, body)
        headers = {
            "Content-Type": "application/json",
            "X-SCuilONE-Event": d.event_name,
            "X-SCuilONE-Event-ID": d.event_id,
            "X-SCuilONE-Timestamp": ts,
            "X-SCuilONE-Signature": sig,
        }

        d.attempts = (d.attempts or 0) + 1
        try:
            code, err_text = send_fn(ep.url, body, headers)
            d.last_response_code = code
            if 200 <= code < 300:
                d.status = "Delivered"
                d.delivered_at = now
                d.last_error = None
                d.next_retry_at = None
                summary["delivered"] += 1
            else:
                raise RuntimeError(f"HTTP {code}: {err_text[:200]}")
        except Exception as exc:
            d.last_error = str(exc)[:500]
            if d.attempts >= (d.max_attempts or 5):
                d.status = "Dead"
                d.next_retry_at = None
                summary["dead"] += 1
            else:
                d.status = "Failed"
                backoff_minutes = 2 ** d.attempts
                d.next_retry_at = now + timedelta(minutes=backoff_minutes)
                summary["failed_retry_scheduled"] += 1

    if not dry_run:
        db.commit()
    return summary
