"""Best-effort Travel Insurance email alerts (no WhatsApp, no raw passport numbers in emails)."""
from __future__ import annotations

import logging
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.insurance import InsCustomer
from app.services.email_service import send_notification_email

logger = logging.getLogger(__name__)


def _customer_email(db: Session, tenant_id: UUID, customer_id: UUID) -> str | None:
    row = (
        db.query(InsCustomer.email)
        .filter(
            InsCustomer.id == customer_id,
            InsCustomer.tenant_id == tenant_id,
            InsCustomer.deleted_at.is_(None),
        )
        .first()
    )
    if row and row[0]:
        return str(row[0]).strip().lower()
    return None


def send_travel_claim_alert(
    db: Session,
    tenant_id: UUID,
    claim,
    policy,
    event_label: str,
) -> int:
    """Send safe claim status alert to customer email. Never raises."""
    email = _customer_email(db, tenant_id, policy.customer_id)
    if not email:
        return 0

    subject = f"Travel Claim {event_label}: {claim.claim_number}"
    amt_str = (
        f"{policy.currency} {Decimal(str(claim.approved_amount)):,.2f}"
        if claim.approved_amount is not None
        else "Pending"
    )
    body = (
        f"Dear Customer,\n\n"
        f"Your travel insurance claim update:\n"
        f"- Claim Number: {claim.claim_number}\n"
        f"- Policy Number: {policy.policy_number}\n"
        f"- Claim Type: {claim.claim_type}\n"
        f"- Destination: {policy.destination_country}\n"
        f"- Status: {claim.status}\n"
        f"- Approved Amount: {amt_str}\n\n"
        f"Please log in to the Customer Portal for details.\n"
    )
    try:
        send_notification_email(email, subject, body)
        return 1
    except Exception as exc:  # pragma: no cover - safety net
        logger.warning("Travel claim alert email failed (%s): %s", event_label, type(exc).__name__)
        return 0


def send_travel_policy_reminder(
    db: Session,
    tenant_id: UUID,
    policy,
    event_label: str,
    key_date,
) -> int:
    """Send safe upcoming trip / policy expiry reminder email. Never raises."""
    email = _customer_email(db, tenant_id, policy.customer_id)
    if not email:
        return 0

    subject = f"Travel Policy {event_label}: {policy.policy_number}"
    body = (
        f"Dear Customer,\n\n"
        f"Travel policy update:\n"
        f"- Policy Number: {policy.policy_number}\n"
        f"- Destination: {policy.destination_country}\n"
        f"- Status: {policy.status}\n"
        f"- Trip Window: {policy.trip_start_date.isoformat()} to {policy.trip_end_date.isoformat()}\n"
        f"- Key Date: {key_date.isoformat() if key_date else '-'}\n\n"
        f"Please log in to the Customer Portal to view your policy schedule.\n"
    )
    try:
        send_notification_email(email, subject, body)
        return 1
    except Exception as exc:  # pragma: no cover - safety net
        logger.warning("Travel policy reminder email failed (%s): %s", event_label, type(exc).__name__)
        return 0


def send_travel_suggestion_alert(
    db: Session,
    tenant_id: UUID,
    suggestion,
    event_label: str,
) -> int:
    """Send safe travel plan suggestion alert email. Never raises."""
    email = _customer_email(db, tenant_id, suggestion.customer_id)
    if not email:
        return 0

    subject = f"Travel Plan Suggestion {event_label}"
    total_str = f"INR {Decimal(str(suggestion.quoted_total_premium)):,.2f}"
    body = (
        f"Dear Customer,\n\n"
        f"A travel insurance plan suggestion update is available:\n"
        f"- Status: {suggestion.status}\n"
        f"- Quoted Total: {total_str}\n\n"
        f"Please log in to the Customer Portal to review your options.\n"
    )
    try:
        send_notification_email(email, subject, body)
        return 1
    except Exception as exc:  # pragma: no cover - safety net
        logger.warning("Travel suggestion alert email failed (%s): %s", event_label, type(exc).__name__)
        return 0
