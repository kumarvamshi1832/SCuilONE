from __future__ import annotations

import logging
import os
import uuid
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.customer_portal_lifecycle import CustomerPortalNotification
from app.models.notification import Notification
from app.services.email_service import send_notification_email
from app.services.outbox_service import enqueue_outbox_event

logger = logging.getLogger("scuilone.software_notifications")


def _resolve_customer_emails_and_portal_users(
    db: Session,
    tenant_id: UUID,
    account_id: UUID | None,
    contact_id: UUID | None,
) -> tuple[list[str], list[CustomerPortalUser]]:
    emails: list[str] = []
    seen_emails: set[str] = set()

    def _add_email(val: str | None) -> None:
        if val and val.strip():
            norm = val.strip().lower()
            if norm not in seen_emails:
                seen_emails.add(norm)
                emails.append(val.strip())

    if contact_id:
        c = db.query(Contact).filter(Contact.id == contact_id, Contact.tenant_id == tenant_id).first()
        if c:
            _add_email(getattr(c, "email", None))
    if account_id:
        a = db.query(Account).filter(Account.id == account_id, Account.tenant_id == tenant_id).first()
        if a:
            _add_email(getattr(a, "email", None))

    conds = []
    if account_id:
        conds.append(CustomerPortalUser.account_id == account_id)
    if contact_id:
        conds.append(CustomerPortalUser.contact_id == contact_id)
    portal_users: list[CustomerPortalUser] = []
    if conds:
        portal_users = (
            db.query(CustomerPortalUser)
            .filter(
                CustomerPortalUser.tenant_id == tenant_id,
                CustomerPortalUser.status == "Active",
                or_(*conds),
            )
            .all()
        )
        for pu in portal_users:
            _add_email(getattr(pu, "email", None))

    return emails, portal_users


def notify_software_customer(
    db: Session,
    *,
    tenant_id: UUID,
    account_id: UUID | None,
    contact_id: UUID | None,
    title: str,
    message: str,
    event_type: str,
    related_module: str,
    related_record_id: UUID,
    send_email: bool = True,
) -> None:
    """Safely notify customer via in-app portal notification, outbox, and email without ever blocking main flow."""
    try:
        emails, portal_users = _resolve_customer_emails_and_portal_users(db, tenant_id, account_id, contact_id)
        for pu in portal_users:
            db.add(
                CustomerPortalNotification(
                    tenant_id=tenant_id,
                    portal_user_id=pu.id,
                    title=title[:200],
                    message=message,
                    notification_type=event_type[:60],
                    related_module=related_module[:60],
                    related_record_id=related_record_id,
                    is_read=False,
                )
            )
        if send_email:
            for em in emails:
                try:
                    with db.begin_nested():
                        enqueue_outbox_event(
                            db,
                            channel="email",
                            event_type=event_type[:80],
                            title=title[:200],
                            message=message,
                            tenant_id=tenant_id,
                            recipient_email=em[:255],
                            idempotency_key=f"{event_type}:{related_record_id}:{em}:{uuid.uuid4().hex[:8]}",
                        )
                except Exception:
                    logger.exception("Outbox enqueue failed for %s (%s)", event_type, em)
                if os.getenv("SCUILONE_DISABLE_LIVE_SMTP", "0") != "1":
                    try:
                        send_notification_email(em, title, message)
                    except Exception:
                        logger.exception("Live SMTP failed for %s (%s)", event_type, em)
    except Exception:
        logger.exception("Non-blocking customer notification failed for %s (%s)", event_type, related_record_id)


def notify_software_staff(
    db: Session,
    *,
    tenant_id: UUID,
    user_id: UUID | None,
    title: str,
    message: str,
    event_type: str,
    related_module: str,
    related_record_id: UUID,
) -> None:
    """Safely create an in-app staff Notification without ever blocking the main flow."""
    if not user_id:
        return
    try:
        from app.models.user import User

        recipient = (
            db.query(User)
            .filter(
                User.id == user_id,
                User.tenant_id == tenant_id,
                User.status == "Active",
            )
            .first()
        )
        if not recipient:
            return
        db.add(
            Notification(
                tenant_id=tenant_id,
                recipient_user_id=recipient.id,
                workflow_id=None,
                title=title[:200],
                message=message,
                notification_type=event_type[:50],
                related_module=related_module[:50],
                related_record_id=related_record_id,
                is_read=False,
            )
        )
    except Exception:
        logger.exception("Non-blocking staff notification failed for %s (%s)", event_type, related_record_id)


def notify_software_staff_with_fallback(
    db: Session,
    *,
    tenant_id: UUID,
    candidate_user_ids: list[UUID | None],
    title: str,
    message: str,
    event_type: str,
    related_module: str,
    related_record_id: UUID,
) -> None:
    """Notify the first active candidate staff member, or fall back to active tenant staff if none match."""
    from app.models.user import User

    seen: set[UUID] = set()
    active_ids: list[UUID] = []
    for uid in candidate_user_ids:
        if uid and uid not in seen:
            seen.add(uid)
            user_row = (
                db.query(User.id)
                .filter(User.id == uid, User.tenant_id == tenant_id, User.status == "Active")
                .first()
            )
            if user_row:
                active_ids.append(user_row[0])

    if not active_ids:
        fallback = (
            db.query(User.id)
            .filter(User.tenant_id == tenant_id, User.status == "Active")
            .order_by(User.created_at.asc())
            .first()
        )
        if fallback:
            active_ids.append(fallback[0])

    for uid in active_ids:
        notify_software_staff(
            db,
            tenant_id=tenant_id,
            user_id=uid,
            title=title,
            message=message,
            event_type=event_type,
            related_module=related_module,
            related_record_id=related_record_id,
        )
