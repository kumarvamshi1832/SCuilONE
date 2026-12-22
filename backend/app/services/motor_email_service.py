"""Best-effort Motor / Vehicle Insurance email alerts (no WhatsApp, no PII/chassis/engine in emails)."""
from __future__ import annotations

import logging
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.insurance import InsCustomer
from app.services.email_service import send_notification_email

logger = logging.getLogger(__name__)


def send_motor_claim_alert(
    db: Session,
    tenant_id: UUID,
    claim,
    policy,
    event_label: str,
) -> int:
    """Send safe claim status alert to reporter_email + customer email. Never raises."""
    recipients: set[str] = set()
    if getattr(claim, "reporter_email", None):
        recipients.add(str(claim.reporter_email).strip().lower())
    cust = (
        db.query(InsCustomer.email)
        .filter(
            InsCustomer.id == policy.customer_id,
            InsCustomer.tenant_id == tenant_id,
            InsCustomer.deleted_at.is_(None),
        )
        .first()
    )
    if cust and cust[0]:
        recipients.add(str(cust[0]).strip().lower())

    if not recipients:
        return 0

    subject = f"Motor Claim {event_label}: {claim.claim_number}"
    amt_str = f"INR {Decimal(str(claim.approved_amount)):,.2f}" if claim.approved_amount is not None else "Pending"
    body = (
        f"Dear Customer,\n\n"
        f"Your motor insurance claim update:\n"
        f"- Claim Number: {claim.claim_number}\n"
        f"- Policy Number: {policy.policy_number}\n"
        f"- Vehicle Registration: {policy.registration_number}\n"
        f"- Status: {claim.status}\n"
        f"- Approved Amount: {amt_str}\n\n"
        f"Please log in to the Customer Portal for details.\n"
    )
    sent = 0
    for email in sorted(recipients):
        try:
            send_notification_email(email, subject, body)
            sent += 1
        except Exception as exc:  # pragma: no cover - safety net
            logger.warning("Motor claim alert email failed (%s): %s", event_label, type(exc).__name__)
    return sent


def send_motor_policy_reminder(
    db: Session,
    tenant_id: UUID,
    policy,
    event_label: str,
    key_date,
) -> int:
    """Send safe policy renewal/grace/lapse reminder email. Never raises."""
    cust = (
        db.query(InsCustomer.email)
        .filter(
            InsCustomer.id == policy.customer_id,
            InsCustomer.tenant_id == tenant_id,
            InsCustomer.deleted_at.is_(None),
        )
        .first()
    )
    if not cust or not cust[0]:
        return 0
    subject = f"Motor Policy {event_label}: {policy.policy_number}"
    body = (
        f"Dear Customer,\n\n"
        f"Motor policy status update:\n"
        f"- Policy Number: {policy.policy_number}\n"
        f"- Vehicle Registration: {policy.registration_number}\n"
        f"- Status: {policy.status}\n"
        f"- Key Date: {key_date.isoformat() if key_date else '-'}\n\n"
        f"Please log in to the Customer Portal to renew or manage your policy.\n"
    )
    try:
        send_notification_email(str(cust[0]).strip().lower(), subject, body)
        return 1
    except Exception as exc:  # pragma: no cover - safety net
        logger.warning("Motor policy reminder email failed (%s): %s", event_label, type(exc).__name__)
        return 0
