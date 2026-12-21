"""Best-effort email alerts for Personal Accident (PA) claims & policy lifecycle reminders."""
from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.personal_accident import PaClaim, PaPolicy, PaPolicyNominee
from app.services.email_service import send_notification_email

logger = logging.getLogger("scuilone.pa.email")


def send_pa_claim_alert(
    db: Session,
    tenant_id: UUID,
    claim: PaClaim,
    policy: PaPolicy | None,
    event_label: str,
) -> None:
    """Send best-effort email alerts to reporter and active nominees. Never raises on SMTP error."""
    if policy is None:
        policy = (
            db.query(PaPolicy)
            .filter(PaPolicy.id == claim.policy_id, PaPolicy.tenant_id == tenant_id)
            .first()
        )
    policy_number = policy.policy_number if policy else "-"

    nominees = (
        db.query(PaPolicyNominee)
        .filter(
            PaPolicyNominee.tenant_id == tenant_id,
            PaPolicyNominee.policy_id == claim.policy_id,
            PaPolicyNominee.deleted_at.is_(None),
        )
        .all()
    )

    recipients: list[str] = []
    seen: set[str] = set()
    for raw_email in [claim.reporter_email, *(n.email for n in nominees)]:
        if not raw_email or not raw_email.strip():
            continue
        clean = raw_email.strip()
        key = clean.lower()
        if key not in seen:
            seen.add(key)
            recipients.append(clean)

    if not recipients:
        return

    subject = f"PA Claim {claim.claim_number}: {event_label}"
    payout_str = f"INR {claim.payout_amount}" if claim.payout_amount is not None else "Pending"
    body = (
        f"Dear Claimant / Nominee,\n\n"
        f"There is an update on Personal Accident Claim {claim.claim_number}.\n"
        f"Policy Number: {policy_number}\n"
        f"Claim Type: {claim.claim_type}\n"
        f"Claim Status: {claim.status}\n"
        f"Total Payout Amount: {payout_str}\n\n"
        f"Please contact our claims team or log in for further assistance.\n"
    )

    for recipient in recipients:
        try:
            send_notification_email(recipient, subject, body)
        except Exception:
            logger.warning("PA claim email alert failed (claim=%s)", claim.claim_number)


def send_pa_policy_reminder(
    db: Session,
    tenant_id: UUID,
    policy: PaPolicy,
    event_label: str,
    key_date: str,
) -> bool:
    """Send best-effort PA renewal/grace/lapse email reminder. Never raises on SMTP error."""
    from app.models.insurance import InsCustomer

    cust = (
        db.query(InsCustomer.email)
        .filter(
            InsCustomer.id == policy.customer_id,
            InsCustomer.tenant_id == tenant_id,
            InsCustomer.deleted_at.is_(None),
        )
        .first()
    )
    recipient = cust[0].strip() if cust and cust[0] and cust[0].strip() else None
    if not recipient:
        return False

    body = (
        f"Dear Policyholder,\n\n"
        f"{event_label}\n"
        f"Policy Number: {policy.policy_number}\n"
        f"Current Status: {policy.status}\n"
        f"Key Date: {key_date}\n\n"
        f"Please log in to the Customer Portal or contact support for assistance.\n"
    )
    try:
        send_notification_email(recipient, event_label, body)
        return True
    except Exception:
        logger.warning("PA policy reminder email failed (policy=%s)", policy.policy_number)
        return False
