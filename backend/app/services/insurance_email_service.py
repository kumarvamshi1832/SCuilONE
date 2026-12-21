"""Best-effort email alerts for Health Insurance (wraps existing email_service.send_notification_email)."""
from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.insurance import InsCustomer
from app.services.email_service import send_notification_email

logger = logging.getLogger("scuilone.insurance.email")


def get_customer_email(db: Session, tenant_id: UUID, customer_id: UUID | None) -> str | None:
    if not customer_id:
        return None
    row = (
        db.query(InsCustomer.email)
        .filter(InsCustomer.id == customer_id, InsCustomer.tenant_id == tenant_id)
        .first()
    )
    return row[0].strip() if row and row[0] else None


def send_insurance_email_alert(recipient_email: str | None, title: str, message_text: str) -> bool:
    """Best-effort email sender; never raises so SMTP issues never break committed transactions."""
    if not recipient_email or not recipient_email.strip():
        return False
    try:
        send_notification_email(recipient_email.strip(), title, message_text)
        return True
    except Exception:
        logger.warning("Insurance email alert failed (title=%s)", title)
        return False
