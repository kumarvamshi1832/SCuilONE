
import logging
import os
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.contact import Contact
from app.models.notification import Notification
from app.models.role import Role
from app.models.software_contract import SoftwareContract
from app.models.software_estimate import SoftwareEstimate
from app.models.software_invoice import (
    SoftwareCreditNote,
    SoftwareInvoice,
    SoftwareInvoicePayment,
)
from app.models.software_invoice_reminder import SoftwareInvoiceReminder
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole
from app.services.audit_service import log_audit
from app.services.email_service import send_customer_payment_reminder_email
from app.core.timeutils import utcnow_naive

logger = logging.getLogger("scuilone.worker")

BATCH_SIZE = 200
OPEN_INVOICE_STATUSES = ("Sent", "Partially Paid")
# An overdue invoice is escalated when it first passes each of these ages.
OVERDUE_ALERT_DAYS = (1, 7, 15, 30, 60)
DUE_SOON_DAYS = 3
# Managers are told when an unpaid invoice passes these ages.
ESCALATION_DAYS = (30, 60, 90)
ESCALATION_ROLES = ("Tenant Owner", "Tenant Admin", "Manager")
# Customers are emailed (only when enabled) at these ages, and once before the due date.
CUSTOMER_OVERDUE_DAYS = (3, 10, 30)
MAX_CUSTOMER_EMAILS_PER_RUN = 200


def _active_user_ids(db: Session, tenant_id: uuid.UUID, candidates: list) -> set:
    ids = {c for c in candidates if c is not None}
    if not ids:
        return set()

    rows = db.query(User.id).filter(
        User.tenant_id == tenant_id,
        User.id.in_(ids),
        User.status == "Active",
    ).all()
    return {row[0] for row in rows}


def _add_notification(
    db: Session,
    tenant_id: uuid.UUID,
    recipient_user_id: uuid.UUID,
    title: str,
    message: str,
    notification_type: str,
    related_module: str,
    related_record_id: uuid.UUID,
) -> None:
    db.add(
        Notification(
            tenant_id=tenant_id,
            recipient_user_id=recipient_user_id,
            workflow_id=None,
            title=title[:200],
            message=message,
            notification_type=notification_type,
            related_module=related_module,
            related_record_id=related_record_id,
            is_read=False,
        )
    )


def _already_notified(
    db: Session, notification_type: str, record_ids: list
) -> set:
    if not record_ids:
        return set()

    rows = db.query(Notification.related_record_id, Notification.title).filter(
        Notification.notification_type == notification_type,
        Notification.related_record_id.in_(record_ids),
    ).all()
    return {(row[0], row[1]) for row in rows}


def _balance_expression():
    """total - received - credited, computed in SQL so large tables stay fast."""
    received = (
        select(func.coalesce(func.sum(SoftwareInvoicePayment.amount), 0))
        .where(
            SoftwareInvoicePayment.invoice_id == SoftwareInvoice.id,
            SoftwareInvoicePayment.status == "Received",
        )
        .correlate(SoftwareInvoice)
        .scalar_subquery()
    )
    credited = (
        select(func.coalesce(func.sum(SoftwareCreditNote.amount), 0))
        .where(SoftwareCreditNote.invoice_id == SoftwareInvoice.id)
        .correlate(SoftwareInvoice)
        .scalar_subquery()
    )
    return SoftwareInvoice.total_amount - received - credited


# --------------------------------------------------------------------- jobs
def expire_sent_estimates(db: Session, today: date) -> dict:
    """Sent estimates whose validity date has passed become Expired."""
    expired = notified = 0

    while True:
        estimates = (
            db.query(SoftwareEstimate)
            .filter(
                SoftwareEstimate.status == "Sent",
                SoftwareEstimate.expiry_date.is_not(None),
                SoftwareEstimate.expiry_date < today,
            )
            .order_by(SoftwareEstimate.expiry_date.asc())
            .limit(BATCH_SIZE)
            .with_for_update(skip_locked=True)
            .all()
        )

        if not estimates:
            break

        for estimate in estimates:
            estimate.status = "Expired"
            expired += 1

            log_audit(
                db,
                tenant_id=estimate.tenant_id,
                user_id=None,
                action="AUTO_EXPIRE",
                module="software_estimates",
                record_id=estimate.id,
                description=(
                    f"Estimate {estimate.estimate_number} expired automatically "
                    f"on {today} (valid until {estimate.expiry_date})"
                ),
                before_data={"status": "Sent"},
                after_data={"status": "Expired"},
            )

            recipients = _active_user_ids(
                db, estimate.tenant_id, [estimate.assigned_to, estimate.created_by]
            )
            for recipient in recipients:
                _add_notification(
                    db,
                    estimate.tenant_id,
                    recipient,
                    f"Estimate {estimate.estimate_number} has expired",
                    (
                        f"Estimate {estimate.estimate_number} was valid until "
                        f"{estimate.expiry_date} and has been marked Expired."
                    ),
                    "estimate_expired",
                    "software_estimates",
                    estimate.id,
                )
                notified += 1

        db.commit()

    return {"expired": expired, "notifications": notified}


def overdue_invoice_alerts(db: Session, today: date) -> dict:
    """Notify the invoice owner when an unpaid invoice passes 1, 7, 15, 30, 60 days late."""
    balance = _balance_expression()
    rows = (
        db.query(SoftwareInvoice, balance.label("balance"))
        .filter(
            SoftwareInvoice.status.in_(OPEN_INVOICE_STATUSES),
            SoftwareInvoice.due_date.is_not(None),
            SoftwareInvoice.due_date < today,
            balance > 0,
        )
        .all()
    )

    candidates = []
    for invoice, open_amount in rows:
        days_late = (today - invoice.due_date).days
        bucket = max((d for d in OVERDUE_ALERT_DAYS if d <= days_late), default=None)
        if bucket is None:
            continue
        title = f"Invoice {invoice.invoice_number} is overdue ({bucket}+ days)"
        candidates.append((invoice, open_amount, days_late, title))

    seen = _already_notified(
        db, "invoice_overdue", [invoice.id for invoice, _, _, _ in candidates]
    )

    created = 0
    for invoice, open_amount, days_late, title in candidates:
        if (invoice.id, title) in seen:
            continue

        recipients = _active_user_ids(db, invoice.tenant_id, [invoice.created_by])
        for recipient in recipients:
            _add_notification(
                db,
                invoice.tenant_id,
                recipient,
                title,
                (
                    f"Invoice {invoice.invoice_number} was due on {invoice.due_date} "
                    f"and {open_amount:.2f} {invoice.currency} is still unpaid "
                    f"({days_late} days overdue)."
                ),
                "invoice_overdue",
                "software_invoices",
                invoice.id,
            )
            created += 1

    db.commit()
    return {"overdue_invoices": len(candidates), "notifications": created}


def upcoming_due_reminders(db: Session, today: date) -> dict:
    """Remind the invoice owner a few days before an unpaid invoice falls due."""
    balance = _balance_expression()
    rows = (
        db.query(SoftwareInvoice, balance.label("balance"))
        .filter(
            SoftwareInvoice.status.in_(OPEN_INVOICE_STATUSES),
            SoftwareInvoice.due_date.is_not(None),
            SoftwareInvoice.due_date >= today,
            SoftwareInvoice.due_date <= today + timedelta(days=DUE_SOON_DAYS),
            balance > 0,
        )
        .all()
    )

    candidates = [
        (
            invoice,
            open_amount,
            f"Invoice {invoice.invoice_number} is due on {invoice.due_date}",
        )
        for invoice, open_amount in rows
    ]
    seen = _already_notified(
        db, "invoice_due_soon", [invoice.id for invoice, _, _ in candidates]
    )

    created = 0
    for invoice, open_amount, title in candidates:
        if (invoice.id, title) in seen:
            continue

        recipients = _active_user_ids(db, invoice.tenant_id, [invoice.created_by])
        for recipient in recipients:
            _add_notification(
                db,
                invoice.tenant_id,
                recipient,
                title,
                (
                    f"{open_amount:.2f} {invoice.currency} is outstanding on invoice "
                    f"{invoice.invoice_number}, due {invoice.due_date}."
                ),
                "invoice_due_soon",
                "software_invoices",
                invoice.id,
            )
            created += 1

    db.commit()
    return {"due_soon_invoices": len(candidates), "notifications": created}


def escalate_overdue_invoices(db: Session, today: date) -> dict:
    """Tell the tenant's owners, admins and managers about invoices 30, 60 and 90+ days late."""
    balance = _balance_expression()
    rows = (
        db.query(SoftwareInvoice, balance.label("balance"))
        .filter(
            SoftwareInvoice.status.in_(OPEN_INVOICE_STATUSES),
            SoftwareInvoice.due_date.is_not(None),
            SoftwareInvoice.due_date <= today - timedelta(days=min(ESCALATION_DAYS)),
            balance > 0,
        )
        .all()
    )

    candidates = []
    for invoice, open_amount in rows:
        days_late = (today - invoice.due_date).days
        bucket = max((d for d in ESCALATION_DAYS if d <= days_late), default=None)
        if bucket is None:
            continue
        title = f"Escalation: invoice {invoice.invoice_number} is {bucket}+ days overdue"
        candidates.append((invoice, open_amount, days_late, title))

    seen = _already_notified(
        db, "invoice_overdue_escalation", [invoice.id for invoice, _, _, _ in candidates]
    )

    managers_by_tenant: dict = {}
    created = 0

    for invoice, open_amount, days_late, title in candidates:
        if (invoice.id, title) in seen:
            continue

        if invoice.tenant_id not in managers_by_tenant:
            managers_by_tenant[invoice.tenant_id] = [
                row[0]
                for row in db.query(User.id)
                .join(UserRole, UserRole.user_id == User.id)
                .join(Role, Role.id == UserRole.role_id)
                .filter(
                    User.tenant_id == invoice.tenant_id,
                    User.status == "Active",
                    Role.name.in_(ESCALATION_ROLES),
                )
                .distinct()
                .all()
            ]

        for recipient in managers_by_tenant[invoice.tenant_id]:
            _add_notification(
                db,
                invoice.tenant_id,
                recipient,
                title,
                (
                    f"Invoice {invoice.invoice_number} was due on {invoice.due_date}; "
                    f"{open_amount:.2f} {invoice.currency} is still unpaid "
                    f"({days_late} days overdue). Please follow up with the customer."
                ),
                "invoice_overdue_escalation",
                "software_invoices",
                invoice.id,
            )
            created += 1

    db.commit()
    return {"escalated_invoices": len(candidates), "notifications": created}


def _customer_reminders_enabled() -> bool:
    return os.getenv("WORKER_CUSTOMER_REMINDERS", "false").strip().lower() in {"1", "true", "yes", "on"}


def customer_payment_reminders(db: Session, today: date) -> dict:
    """Email customers about unpaid invoices. Off unless WORKER_CUSTOMER_REMINDERS=true.

    Sent once per invoice for: 3 days before the due date, and 3, 10 and 30 days
    after it. The recipient is the contract's contact, or the account's email.
    """
    if not _customer_reminders_enabled():
        return {"enabled": False, "sent": 0}

    dry_run = bool(db.info.get("dry_run"))
    balance = _balance_expression()

    rows = (
        db.query(
            SoftwareInvoice,
            balance.label("balance"),
            Contact.full_name,
            Contact.email,
            Account.name,
            Account.email,
            Tenant.name,
            User.email,
        )
        .join(SoftwareContract, SoftwareContract.id == SoftwareInvoice.software_contract_id)
        .outerjoin(Contact, Contact.id == SoftwareContract.contact_id)
        .outerjoin(Account, Account.id == SoftwareContract.account_id)
        .join(Tenant, Tenant.id == SoftwareInvoice.tenant_id)
        .outerjoin(User, User.id == SoftwareInvoice.created_by)
        .filter(
            SoftwareInvoice.status.in_(OPEN_INVOICE_STATUSES),
            SoftwareInvoice.due_date.is_not(None),
            SoftwareInvoice.due_date <= today + timedelta(days=DUE_SOON_DAYS),
            balance > 0,
        )
        .order_by(SoftwareInvoice.due_date.asc())
        .all()
    )

    candidates = []
    for invoice, open_amount, contact_name, contact_email, account_name, account_email, tenant_name, owner_email in rows:
        days_late = (today - invoice.due_date).days
        if days_late >= 0:
            bucket = max((d for d in CUSTOMER_OVERDUE_DAYS if d <= days_late), default=None)
            if bucket is None:
                continue  # due today or only a day or two late: no email yet
            kind = f"overdue_{bucket}"
        else:
            kind = "due_soon"
        candidates.append(
            (invoice, open_amount, kind, days_late, contact_name or account_name, (contact_email or account_email or "").strip(), tenant_name, owner_email)
        )

    already_sent = {
        (row[0], row[1])
        for row in db.query(SoftwareInvoiceReminder.invoice_id, SoftwareInvoiceReminder.kind)
        .filter(SoftwareInvoiceReminder.invoice_id.in_([c[0].id for c in candidates]))
        .all()
    } if candidates else set()

    sent = failed = skipped_no_email = would_send = 0

    for invoice, open_amount, kind, days_late, customer_name, email, tenant_name, owner_email in candidates:
        if (invoice.id, kind) in already_sent:
            continue

        if not email:
            skipped_no_email += 1
            continue

        if sent + would_send >= MAX_CUSTOMER_EMAILS_PER_RUN:
            logger.warning("Customer reminder limit reached for this run; the rest will go next run.")
            break

        if dry_run:
            would_send += 1
            continue

        try:
            send_customer_payment_reminder_email(
                recipient_email=email,
                customer_name=customer_name or "",
                business_name=tenant_name,
                invoice_number=invoice.invoice_number,
                outstanding_amount=f"{open_amount:.2f}",
                currency=invoice.currency,
                due_date=invoice.due_date.isoformat(),
                days_overdue=max(days_late, 0),
                reply_to=owner_email,
            )
        except Exception:
            failed += 1
            logger.exception("Could not email reminder for invoice %s", invoice.invoice_number)
            continue

        # Record right after sending so a crash can never cause a repeat email.
        db.add(
            SoftwareInvoiceReminder(
                tenant_id=invoice.tenant_id,
                invoice_id=invoice.id,
                kind=kind,
                recipient_email=email[:254],
            )
        )
        db.commit()
        sent += 1

    result = {"enabled": True, "sent": sent, "failed": failed, "skipped_no_email": skipped_no_email}
    if dry_run:
        result["would_send"] = would_send
    return result


def subscription_lifecycle_job(db: Session, today: date) -> dict:
    from datetime import datetime, time, timezone
    from app.services.subscription_service import process_subscription_lifecycle_transitions
    ref_dt = datetime.combine(today, time(12, 0), tzinfo=timezone.utc)
    if db.info.get("dry_run"):
        return {"dry_run": True, "trials_expired": 0}
    return process_subscription_lifecycle_transitions(db, reference_time=ref_dt)


def subscription_renewals_job(db: Session, today: date) -> dict:
    from app.services.subscription_service import generate_upcoming_renewal_invoices
    if db.info.get("dry_run"):
        return {"dry_run": True, "generated": 0}
    return generate_upcoming_renewal_invoices(db, today=today)


def subscription_reminders_job(db: Session, today: date) -> dict:
    from datetime import datetime, time, timezone
    from app.services.subscription_service import process_trial_and_post_trial_reminders
    ref_dt = datetime.combine(today, time(12, 0), tzinfo=timezone.utc)
    if db.info.get("dry_run"):
        return {"dry_run": True, "sent": 0}
    return process_trial_and_post_trial_reminders(db, reference_time=ref_dt)


def technical_monitoring_job(db: Session, today: date) -> dict:
    from app.services.monitoring_service import run_all_health_checks_and_detect_incidents
    if db.info.get("dry_run"):
        return {"dry_run": True, "checked": 0}
    res = run_all_health_checks_and_detect_incidents(db)
    return {
        "checked_services": len(res.get("services", [])),
        "resource_status": res.get("resources", {}).get("status", "Healthy"),
    }


JOBS = {
    "expire_estimates": expire_sent_estimates,
    "overdue_invoices": overdue_invoice_alerts,
    "due_reminders": upcoming_due_reminders,
    "escalate_overdue": escalate_overdue_invoices,
    "customer_reminders": customer_payment_reminders,
    "subscription_lifecycle": subscription_lifecycle_job,
    "subscription_renewals": subscription_renewals_job,
    "subscription_reminders": subscription_reminders_job,
    "technical_monitoring": technical_monitoring_job,
    "software_recurring_billing": lambda db, today, dry_run=False: __import__("app.services.recurring_billing_service", fromlist=["software_recurring_billing_job"]).software_recurring_billing_job(db, today=today, dry_run=dry_run),
    "software_meeting_reminders": lambda db, today, dry_run=False: software_meeting_reminders_job(db, today=today, dry_run=dry_run),
    "webhook_deliveries": lambda db, today, dry_run=False: __import__("app.services.webhook_service", fromlist=["deliver_pending_webhooks_job"]).deliver_pending_webhooks_job(db, today=today, dry_run=dry_run),
    "insurance_lifecycle": lambda db, today, dry_run=False: insurance_lifecycle_job(db, today=today, dry_run=dry_run),
    "term_life_lifecycle": lambda db, today, dry_run=False: term_life_lifecycle_job(db, today=today, dry_run=dry_run),
    "pa_lifecycle": lambda db, today, dry_run=False: pa_lifecycle_job(db, today=today, dry_run=dry_run),
    "motor_lifecycle": lambda db, today, dry_run=False: motor_lifecycle_job(db, today=today, dry_run=dry_run),
    "travel_lifecycle": lambda db, today, dry_run=False: travel_lifecycle_job(db, today=today, dry_run=dry_run),
}


def expire_customer_booking_holds(db: Session, today: date) -> dict:
    """Expire portal Sale, walk-in Sale, and Rent/Lease booking holds idempotently."""
    from app.services.real_estate_lifecycle import (
        expire_customer_booking_requests,
        expire_rental_booking_requests,
        expire_walkin_sale_bookings,
    )

    portal_res = expire_customer_booking_requests(db, batch_size=BATCH_SIZE)
    walkin_res = expire_walkin_sale_bookings(db, batch_size=BATCH_SIZE)
    rental_res = expire_rental_booking_requests(db, batch_size=BATCH_SIZE)
    return {
        "expired_holds": portal_res["expired_holds"],
        "expired_walkin_bookings": walkin_res["expired_walkin_bookings"],
        "walkin_payment_review": walkin_res["payment_review_required"],
        "expired_rental_booking_holds": rental_res["expired_rental_booking_holds"],
        "rental_payment_review": rental_res["payment_review_required"],
    }


def expire_walkin_sale_holds(db: Session, today: date) -> dict:
    """Expire walk-in Sale booking holds idempotently."""
    from app.services.real_estate_lifecycle import expire_walkin_sale_bookings

    return expire_walkin_sale_bookings(db, batch_size=BATCH_SIZE)


def expire_rental_booking_holds(db: Session, today: date) -> dict:
    """Expire Rent and Lease booking request holds idempotently."""
    from app.services.real_estate_lifecycle import expire_rental_booking_requests

    return expire_rental_booking_requests(db, batch_size=BATCH_SIZE)


def extend_open_ended_rental_schedules_job(db: Session, today: date) -> dict:
    """Automatically extend payment schedules for Active open-ended rental agreements."""
    from app.services.real_estate_lifecycle import extend_open_ended_rental_schedules

    return extend_open_ended_rental_schedules(db, today=today)


# Register after function definitions so module import order is deterministic.
JOBS["expire_customer_booking_holds"] = expire_customer_booking_holds
JOBS["expire_walkin_sale_holds"] = expire_walkin_sale_holds
JOBS["expire_rental_booking_holds"] = expire_rental_booking_holds
JOBS["extend_open_ended_rental_schedules"] = extend_open_ended_rental_schedules_job


def customer_booking_payment_reminders(db: Session, today: date) -> dict:
    """Notify portal customers about instalments due in three days and overdue milestones."""
    from app.models.payment_plan import PaymentPlan, PaymentPlanInstallment
    from app.models.booking import Booking
    from app.models.customer_booking_journey import CustomerBookingRequest
    from app.models.customer_portal_lifecycle import CustomerPortalNotification
    from app.models.payment import Payment
    from app.models.payment_refund import PaymentRefund
    from app.services.customer_portal_notifications import notify_customer

    sent = 0
    plans = db.query(PaymentPlan).filter(PaymentPlan.status == "Active").all()
    for plan in plans:
        booking = db.query(Booking).filter(Booking.id == plan.booking_id, Booking.tenant_id == plan.tenant_id, Booking.status == "Confirmed").first()
        if not booking:
            continue
        journey = db.query(CustomerBookingRequest).filter(CustomerBookingRequest.tenant_id == plan.tenant_id, CustomerBookingRequest.booking_id == booking.id).first()
        if not journey:
            continue
        installments = db.query(PaymentPlanInstallment).filter(PaymentPlanInstallment.tenant_id == plan.tenant_id, PaymentPlanInstallment.payment_plan_id == plan.id, PaymentPlanInstallment.status.in_(["Pending", "Partially Paid", "Overdue"])).all()
        for installment in installments:
            verified = db.query(Payment).filter(Payment.tenant_id == plan.tenant_id, Payment.booking_id == booking.id, Payment.installment_id == installment.id, Payment.status == "Verified").all()
            verified_total = sum((Decimal(str(p.amount)) for p in verified), Decimal("0.00"))
            ids = [p.id for p in verified]
            refunds = db.query(PaymentRefund).filter(PaymentRefund.tenant_id == plan.tenant_id, PaymentRefund.booking_id == booking.id, PaymentRefund.payment_id.in_(ids) if ids else PaymentRefund.payment_id == None, PaymentRefund.status == "Processed").all()
            net = max(Decimal("0.00"), verified_total - sum((Decimal(str(r.amount)) for r in refunds), Decimal("0.00")))
            if net >= Decimal(str(installment.amount)):
                installment.status = "Paid"
                continue
            days_until = (installment.due_date - today).days
            if days_until == DUE_SOON_DAYS:
                kind, title = "installment_due", "Instalment due in three days"
                message = f"Your instalment '{installment.name}' of {installment.amount} is due on {installment.due_date.isoformat()}."
            elif days_until < 0 and abs(days_until) in OVERDUE_ALERT_DAYS:
                kind, title = "installment_overdue", "Instalment payment overdue"
                message = f"Your instalment '{installment.name}' of {installment.amount} was due on {installment.due_date.isoformat()}. Please review your payment schedule."
                installment.status = "Overdue"
            else:
                continue
            exists = db.query(CustomerPortalNotification.id).filter(CustomerPortalNotification.tenant_id == plan.tenant_id, CustomerPortalNotification.portal_user_id == journey.portal_user_id, CustomerPortalNotification.notification_type == kind, CustomerPortalNotification.related_record_id == installment.id).first()
            if not exists:
                notify_customer(db, plan.tenant_id, journey.portal_user_id, title, message, kind, "payment_plan_installments", installment.id)
                sent += 1
    db.commit()
    return {"customer_installment_notifications": sent}


JOBS["customer_booking_payment_reminders"] = customer_booking_payment_reminders


def rental_lifecycle_job(db: Session, today: date) -> dict:
    """Mark rental dues overdue, expire agreements, and send idempotent reminders."""
    from app.models.rental import RentalAgreement, RentalPaymentSchedule, RentalPayment
    from app.models.property_offer import PropertyOffer
    from app.models.property_match import PropertyMatch
    from app.models.property import Property
    from app.models.lead import Lead
    from app.models.booking import Booking
    from app.models.buyer_requirement import BuyerRequirement
    from app.models.customer_portal import CustomerPortalUser
    from app.models.customer_portal_lifecycle import CustomerPortalNotification
    from app.models.notification import Notification
    from app.models.user import User

    now = utcnow_naive()
    overdue_updated = 0
    agreements_expired = 0
    reminders_sent = 0
    expiry_reminders_sent = 0
    offers_expired = 0
    property_holds_released = 0
    late_fees_applied = 0

    # Expire offers and release timed holds. Existing bookings keep the property Reserved.
    expired_offers = db.query(PropertyOffer).filter(
        PropertyOffer.status.in_(("Submitted", "Countered", "Pending Owner Approval", "Accepted")),
        PropertyOffer.expires_at.is_not(None),
        PropertyOffer.expires_at <= now,
    ).with_for_update(skip_locked=True).all()
    for offer in expired_offers:
        was_accepted = offer.status == "Accepted"
        if offer.status == "Accepted":
            linked_booking = db.query(Booking.id).filter(
                Booking.tenant_id == offer.tenant_id,
                Booking.accepted_offer_id == offer.id,
                Booking.status.in_(("Pending", "Confirmed", "Completed")),
            ).first()
            linked_agreement = db.query(RentalAgreement.id).filter(
                RentalAgreement.tenant_id == offer.tenant_id,
                RentalAgreement.accepted_offer_id == offer.id,
                RentalAgreement.status.in_(("Draft", "Pending Signature", "Active", "Termination Requested", "Expired")),
            ).first()
            if linked_booking or linked_agreement:
                continue
        offer.status = "Expired"
        offers_expired += 1
        match = db.query(PropertyMatch).filter(
            PropertyMatch.id == offer.property_match_id,
            PropertyMatch.tenant_id == offer.tenant_id,
        ).first()
        if match and was_accepted:
            match.status = "Matched"
            req = db.query(BuyerRequirement).filter(
                BuyerRequirement.id == match.buyer_requirement_id,
                BuyerRequirement.tenant_id == offer.tenant_id,
            ).first()
            if req and req.lead_id:
                lead = db.query(Lead).filter(Lead.id == req.lead_id, Lead.tenant_id == offer.tenant_id).first()
                if lead and lead.status == "Offer Accepted":
                    lead.status = "Qualified"
        if match and offer.hold_expires_at:
            prop = db.query(Property).filter(
                Property.id == match.property_id, Property.tenant_id == offer.tenant_id,
            ).with_for_update().first()
            active_booking = db.query(Booking.id).filter(
                Booking.tenant_id == offer.tenant_id, Booking.property_id == match.property_id,
                Booking.status.in_(("Pending", "Confirmed")),
            ).first()
            if prop and prop.offer_hold_expires_at == offer.hold_expires_at:
                prop.offer_hold_expires_at = None
                if prop.status == "Reserved" and not active_booking:
                    prop.status = "Available"
                    property_holds_released += 1

    expired_holds = db.query(Property).filter(
        Property.offer_hold_expires_at.is_not(None),
        Property.offer_hold_expires_at <= now,
    ).with_for_update(skip_locked=True).all()
    for prop in expired_holds:
        held_offer = db.query(PropertyOffer).join(PropertyMatch, PropertyMatch.id == PropertyOffer.property_match_id).filter(
            PropertyOffer.tenant_id == prop.tenant_id,
            PropertyMatch.tenant_id == prop.tenant_id,
            PropertyMatch.property_id == prop.id,
            PropertyOffer.status.in_(("Accepted", "Pending Owner Approval")),
            PropertyOffer.hold_expires_at.is_not(None),
            PropertyOffer.hold_expires_at <= now,
        ).with_for_update().all()
        for offer in held_offer:
            was_accepted = offer.status == "Accepted"
            linked_booking = db.query(Booking.id).filter(
                Booking.tenant_id == prop.tenant_id, Booking.accepted_offer_id == offer.id,
                Booking.status.in_(("Pending", "Confirmed", "Completed")),
            ).first()
            linked_agreement = db.query(RentalAgreement.id).filter(
                RentalAgreement.tenant_id == prop.tenant_id, RentalAgreement.accepted_offer_id == offer.id,
                RentalAgreement.status.in_(("Draft", "Pending Signature", "Active", "Termination Requested", "Expired")),
            ).first()
            if linked_booking or linked_agreement:
                continue
            offer.status = "Expired"
            match = db.query(PropertyMatch).filter(PropertyMatch.id == offer.property_match_id, PropertyMatch.tenant_id == prop.tenant_id).first()
            if match and was_accepted:
                match.status = "Matched"
                req = db.query(BuyerRequirement).filter(BuyerRequirement.id == match.buyer_requirement_id, BuyerRequirement.tenant_id == prop.tenant_id).first()
                if req and req.lead_id:
                    lead = db.query(Lead).filter(Lead.id == req.lead_id, Lead.tenant_id == prop.tenant_id).first()
                    if lead and lead.status == "Offer Accepted":
                        lead.status = "Qualified"
        active_booking = db.query(Booking.id).filter(
            Booking.tenant_id == prop.tenant_id,
            Booking.property_id == prop.id,
            Booking.status.in_(("Pending", "Confirmed")),
        ).first()
        prop.offer_hold_expires_at = None
        if prop.status == "Reserved" and not active_booking:
            prop.status = "Available"
            property_holds_released += 1

    schedules = db.query(RentalPaymentSchedule).filter(
        RentalPaymentSchedule.status.in_(("Pending", "Partially Paid", "Overdue")),
        RentalPaymentSchedule.due_date < today,
    ).all()
    for schedule in schedules:
        paid = db.query(func.coalesce(func.sum(RentalPayment.amount), 0)).filter(
            RentalPayment.tenant_id == schedule.tenant_id,
            RentalPayment.schedule_id == schedule.id,
            RentalPayment.status == "Verified",
        ).scalar() or 0
        agreement = db.query(RentalAgreement).filter(
            RentalAgreement.id == schedule.agreement_id,
            RentalAgreement.tenant_id == schedule.tenant_id,
        ).first()
        if agreement and schedule.charge_type == "Rent" and agreement.late_fee_amount > 0:
            grace_cutoff = schedule.due_date + timedelta(days=agreement.late_fee_grace_days or 0)
            if today > grace_cutoff and schedule.late_fee_applied_at is None and Decimal(str(paid)) < Decimal(str(schedule.amount)):
                if agreement.late_fee_type == "Percentage":
                    schedule.late_fee_amount = (Decimal(str(schedule.amount)) * Decimal(str(agreement.late_fee_amount)) / Decimal("100")).quantize(Decimal("0.01"))
                else:
                    schedule.late_fee_amount = Decimal(str(agreement.late_fee_amount)).quantize(Decimal("0.01"))
                schedule.late_fee_applied_at = now
                late_fees_applied += 1
        total_due = Decimal(str(schedule.amount)) + Decimal(str(schedule.late_fee_amount or 0))
        if Decimal(str(paid)) >= total_due:
            schedule.status = "Paid"
        else:
            schedule.status = "Overdue"
            overdue_updated += 1

    expiring = db.query(RentalAgreement).filter(
        RentalAgreement.status == "Active",
        RentalAgreement.agreement_end.is_not(None),
        RentalAgreement.agreement_end < today,
    ).with_for_update().all()
    for agreement in expiring:
        agreement.status = "Expired"
        agreements_expired += 1
        message = f"Your rental agreement has reached its end date ({agreement.agreement_end.isoformat()}). Please contact your property manager to confirm renewal or move-out arrangements. The property remains occupied until handover is completed."
        portal_user = db.query(CustomerPortalUser).filter(
            CustomerPortalUser.tenant_id == agreement.tenant_id,
            CustomerPortalUser.contact_id == agreement.contact_id,
            CustomerPortalUser.status == "Active",
        ).first() if agreement.contact_id else None
        if portal_user:
            exists_portal = db.query(CustomerPortalNotification.id).filter(
                CustomerPortalNotification.tenant_id == agreement.tenant_id,
                CustomerPortalNotification.portal_user_id == portal_user.id,
                CustomerPortalNotification.notification_type == "rental_agreement_expired",
                CustomerPortalNotification.related_record_id == agreement.id,
            ).first()
            if not exists_portal:
                db.add(CustomerPortalNotification(
                    tenant_id=agreement.tenant_id, portal_user_id=portal_user.id,
                    title="Rental agreement reached its end date", message=message,
                    notification_type="rental_agreement_expired", related_module="rental_agreements",
                    related_record_id=agreement.id, is_read=False,
                ))
        if agreement.created_by:
            recipient = db.query(User).filter(
                User.id == agreement.created_by,
                User.tenant_id == agreement.tenant_id,
                User.status == "Active",
            ).first()
            exists = db.query(Notification.id).filter(
                Notification.tenant_id == agreement.tenant_id,
                Notification.recipient_user_id == agreement.created_by,
                Notification.related_module == "rental_agreements",
                Notification.related_record_id == agreement.id,
                Notification.title == "Rental agreement expired",
            ).first()
            if recipient and not exists:
                db.add(Notification(
                    tenant_id=agreement.tenant_id,
                    recipient_user_id=recipient.id,
                    workflow_id=None,
                    title="Rental agreement expired",
                    message=f"Rental agreement {agreement.id} has passed its end date. Confirm tenant exit, renewal, or a revised agreement before releasing the property.",
                    notification_type="rental_lifecycle",
                    related_module="rental_agreements",
                    related_record_id=agreement.id,
                    is_read=False,
                ))

    expiring_soon = db.query(RentalAgreement).filter(
        RentalAgreement.status == "Active",
        RentalAgreement.agreement_end.in_((today + timedelta(days=30), today + timedelta(days=7))),
    ).all()
    for agreement in expiring_soon:
        days_left = (agreement.agreement_end - today).days
        title = f"Rental agreement expires in {days_left} days"
        message = f"Your rental agreement is scheduled to end on {agreement.agreement_end.isoformat()}. Please contact your property manager if you want to request a renewal."
        portal_user = db.query(CustomerPortalUser).filter(
            CustomerPortalUser.tenant_id == agreement.tenant_id,
            CustomerPortalUser.contact_id == agreement.contact_id,
            CustomerPortalUser.status == "Active",
        ).first() if agreement.contact_id else None
        if portal_user:
            exists_portal = db.query(CustomerPortalNotification.id).filter(
                CustomerPortalNotification.tenant_id == agreement.tenant_id,
                CustomerPortalNotification.portal_user_id == portal_user.id,
                CustomerPortalNotification.notification_type == "rental_agreement_expiry_reminder",
                CustomerPortalNotification.related_record_id == agreement.id,
                CustomerPortalNotification.title == title,
            ).first()
            if not exists_portal:
                db.add(CustomerPortalNotification(
                    tenant_id=agreement.tenant_id, portal_user_id=portal_user.id,
                    title=title, message=message,
                    notification_type="rental_agreement_expiry_reminder",
                    related_module="rental_agreements", related_record_id=agreement.id, is_read=False,
                ))
                expiry_reminders_sent += 1
        if agreement.created_by:
            recipient = db.query(User).filter(
                User.id == agreement.created_by,
                User.tenant_id == agreement.tenant_id,
                User.status == "Active",
            ).first()
            exists_staff = db.query(Notification.id).filter(
                Notification.tenant_id == agreement.tenant_id,
                Notification.recipient_user_id == agreement.created_by,
                Notification.related_module == "rental_agreements",
                Notification.related_record_id == agreement.id,
                Notification.title == title,
            ).first()
            if recipient and not exists_staff:
                db.add(Notification(
                    tenant_id=agreement.tenant_id, recipient_user_id=recipient.id,
                    workflow_id=None, title=title,
                    message=f"{agreement.customer_name}: {message}",
                    notification_type="rental_lifecycle", related_module="rental_agreements",
                    related_record_id=agreement.id, is_read=False,
                ))

    due_schedules = db.query(RentalPaymentSchedule).filter(
        RentalPaymentSchedule.status.in_(("Pending", "Partially Paid", "Overdue")),
        RentalPaymentSchedule.due_date.in_((today + timedelta(days=3), today - timedelta(days=1), today - timedelta(days=7), today - timedelta(days=15))),
    ).all()
    for schedule in due_schedules:
        agreement = db.query(RentalAgreement).filter(
            RentalAgreement.id == schedule.agreement_id,
            RentalAgreement.tenant_id == schedule.tenant_id,
        ).first()
        if not agreement:
            continue
        portal_user = db.query(CustomerPortalUser).filter(
            CustomerPortalUser.tenant_id == agreement.tenant_id,
            CustomerPortalUser.contact_id == agreement.contact_id,
            CustomerPortalUser.status == "Active",
        ).first() if agreement.contact_id else None
        due_days = (schedule.due_date - today).days
        kind = "rental_due_soon" if due_days > 0 else "rental_overdue"
        title = "Rental payment due in three days" if due_days > 0 else "Rental payment overdue"
        message = (f"Your {schedule.charge_type.lower()} payment of {schedule.amount} is due on {schedule.due_date.isoformat()}." if due_days > 0 else f"Your {schedule.charge_type.lower()} payment of {schedule.amount} was due on {schedule.due_date.isoformat()}. Late fee: {schedule.late_fee_amount}. Total due: {Decimal(str(schedule.amount)) + Decimal(str(schedule.late_fee_amount or 0))}. Please submit payment proof or contact your property manager.")
        if portal_user:
            exists = db.query(CustomerPortalNotification.id).filter(
                CustomerPortalNotification.tenant_id == agreement.tenant_id,
                CustomerPortalNotification.portal_user_id == portal_user.id,
                CustomerPortalNotification.notification_type == kind,
                CustomerPortalNotification.related_record_id == schedule.id,
            ).first()
            if not exists:
                db.add(CustomerPortalNotification(
                    tenant_id=agreement.tenant_id,
                    portal_user_id=portal_user.id,
                    title=title,
                    message=message,
                    notification_type=kind,
                    related_module="rental_payment_schedules",
                    related_record_id=schedule.id,
                    is_read=False,
                ))
                reminders_sent += 1
        if agreement.created_by:
            exists_staff = db.query(Notification.id).filter(
                Notification.tenant_id == agreement.tenant_id,
                Notification.recipient_user_id == agreement.created_by,
                Notification.notification_type == "rental_lifecycle",
                Notification.related_module == "rental_payment_schedules",
                Notification.related_record_id == schedule.id,
                Notification.title == title,
            ).first()
            if not exists_staff:
                recipient = db.query(User).filter(User.id == agreement.created_by, User.tenant_id == agreement.tenant_id, User.status == "Active").first()
                if recipient:
                    db.add(Notification(
                        tenant_id=agreement.tenant_id,
                        recipient_user_id=recipient.id,
                        workflow_id=None,
                        title=title,
                        message=f"{agreement.customer_name}: {message}",
                        notification_type="rental_lifecycle",
                        related_module="rental_payment_schedules",
                        related_record_id=schedule.id,
                        is_read=False,
                    ))
    db.commit()
    from app.services.real_estate_lifecycle import extend_open_ended_rental_schedules
    ext_res = extend_open_ended_rental_schedules(db, today=today)
    return {
        "overdue_schedule_items": overdue_updated,
        "late_fees_applied": late_fees_applied,
        "offers_expired": offers_expired,
        "property_holds_released": property_holds_released,
        "agreements_expired": agreements_expired,
        "payment_reminders_sent": reminders_sent,
        "agreement_expiry_reminders_sent": expiry_reminders_sent,
        "open_ended_agreements_extended": ext_res["extended_agreements"],
        "open_ended_schedules_created": ext_res["schedules_created"],
    }


JOBS["rental_lifecycle"] = rental_lifecycle_job


def process_notification_outbox_job(db: Session, today: date | None = None) -> dict:
    from app.services.outbox_service import process_notification_outbox
    result = process_notification_outbox(db)
    db.commit()
    return result


def expire_agency_invitations_and_connections_job(db: Session, today: date | None = None) -> dict:
    from app.services.outbox_service import expire_stale_agency_invitations_and_connections
    result = expire_stale_agency_invitations_and_connections(db, today=today)
    db.commit()
    return result


JOBS["process_notification_outbox"] = process_notification_outbox_job
JOBS["expire_agency_invitations_and_connections"] = expire_agency_invitations_and_connections_job


def real_estate_payment_email_reminders_job(db: Session, today: date | None = None) -> dict:
    """Send Real Estate payment reminder emails:
    - 5 days before due date (once per schedule/installment)
    - Daily once per day while overdue, including late fee / overdue charges and total payable.
    Covers both Rental/Lease schedules and Sale payment plan installments.
    """
    from datetime import datetime, timezone
    from app.models.booking import Booking
    from app.models.notification_outbox import NotificationOutbox
    from app.models.payment_plan import PaymentPlan, PaymentPlanInstallment
    from app.models.property import Property
    from app.models.rental import RentalAgreement, RentalPaymentSchedule
    from app.models.tenant import Tenant
    from app.services.email_service import send_real_estate_payment_reminder_email
    from app.services.outbox_service import enqueue_outbox_event

    today = today or date.today()
    now_utc = utcnow_naive()
    pre_due_sent = 0
    overdue_daily_sent = 0
    failed = 0

    def _dispatch_once(
        *,
        idem_key: str,
        tenant_id: uuid.UUID,
        recipient_email: str,
        customer_name: str,
        org_name: str,
        payment_label: str,
        property_name: str,
        due_date_iso: str,
        base_amt: Decimal,
        late_fee_amt: Decimal,
        days_overdue: int,
        days_until_due: int,
    ) -> None:
        nonlocal pre_due_sent, overdue_daily_sent, failed
        if not recipient_email or "@" not in recipient_email:
            return
        if db.query(NotificationOutbox.id).filter(NotificationOutbox.idempotency_key == idem_key).first():
            return
        total_amt = (base_amt + late_fee_amt).quantize(Decimal("0.01"))
        row = enqueue_outbox_event(
            db,
            channel="email",
            event_type="real_estate_payment_overdue" if days_overdue > 0 else "real_estate_payment_due_5d",
            tenant_id=tenant_id,
            recipient_email=recipient_email,
            title=f"{payment_label} ({'Overdue' if days_overdue > 0 else 'Due in 5 days'})",
            message=f"Property: {property_name}, Base: {base_amt:.2f}, Late Fee: {late_fee_amt:.2f}, Total: {total_amt:.2f}, Due: {due_date_iso}",
            idempotency_key=idem_key,
        )
        try:
            send_real_estate_payment_reminder_email(
                recipient_email=recipient_email,
                customer_name=customer_name,
                organization_name=org_name,
                payment_label=payment_label,
                property_name=property_name,
                due_date_iso=due_date_iso,
                base_amount=f"{base_amt:.2f}",
                late_fee_amount=f"{late_fee_amt:.2f}",
                total_payable=f"{total_amt:.2f}",
                days_overdue=days_overdue,
                days_until_due=days_until_due,
            )
            row.status = "Sent"
            row.attempts += 1
            row.sent_at = now_utc
            if days_overdue > 0:
                overdue_daily_sent += 1
            else:
                pre_due_sent += 1
        except Exception as exc:
            row.status = "Failed"
            row.attempts += 1
            row.last_error = str(exc)[:1000]
            failed += 1
        db.flush()

    # 1. Rental & Lease payment schedules
    schedules = (
        db.query(RentalPaymentSchedule)
        .filter(RentalPaymentSchedule.status.in_(("Pending", "Partially Paid", "Overdue")))
        .all()
    )
    for sched in schedules:
        days_until = (sched.due_date - today).days
        if days_until != 5 and days_until >= 0:
            continue
        agreement = db.query(RentalAgreement).filter(RentalAgreement.id == sched.agreement_id).first()
        if not agreement or agreement.status not in ("Active", "Termination Requested") or not agreement.customer_email:
            continue
        tenant = db.query(Tenant).filter(Tenant.id == sched.tenant_id).first()
        prop = db.query(Property).filter(Property.id == agreement.property_id).first()
        days_overdue = abs(days_until) if days_until < 0 else 0
        idem = (
            f"re_pay_overdue:rental:{sched.id}:{today.isoformat()}"
            if days_overdue > 0
            else f"re_pay_5d:rental:{sched.id}"
        )
        _dispatch_once(
            idem_key=idem,
            tenant_id=sched.tenant_id,
            recipient_email=agreement.customer_email,
            customer_name=agreement.customer_name or "Tenant",
            org_name=tenant.name if tenant else "SCuilONE Real Estate",
            payment_label=f"{agreement.agreement_type} {sched.charge_type} #{sched.sequence}",
            property_name=prop.name if prop else "Your Property",
            due_date_iso=sched.due_date.isoformat(),
            base_amt=Decimal(str(sched.amount)),
            late_fee_amt=Decimal(str(sched.late_fee_amount or "0.00")),
            days_overdue=days_overdue,
            days_until_due=max(days_until, 0),
        )

    # 2. Sale payment plan installments
    plans = db.query(PaymentPlan).filter(PaymentPlan.status == "Active").all()
    for plan in plans:
        booking = db.query(Booking).filter(Booking.id == plan.booking_id, Booking.status == "Confirmed").first()
        if not booking or not booking.buyer_email:
            continue
        tenant = db.query(Tenant).filter(Tenant.id == plan.tenant_id).first()
        prop = db.query(Property).filter(Property.id == booking.property_id).first()
        installments = (
            db.query(PaymentPlanInstallment)
            .filter(
                PaymentPlanInstallment.payment_plan_id == plan.id,
                PaymentPlanInstallment.status.in_(("Pending", "Partially Paid", "Overdue")),
            )
            .all()
        )
        for inst in installments:
            days_until = (inst.due_date - today).days
            if days_until != 5 and days_until >= 0:
                continue
            days_overdue = abs(days_until) if days_until < 0 else 0
            idem = (
                f"re_pay_overdue:sale:{inst.id}:{today.isoformat()}"
                if days_overdue > 0
                else f"re_pay_5d:sale:{inst.id}"
            )
            _dispatch_once(
                idem_key=idem,
                tenant_id=plan.tenant_id,
                recipient_email=booking.buyer_email,
                customer_name=booking.buyer_name or "Customer",
                org_name=tenant.name if tenant else "SCuilONE Real Estate",
                payment_label=f"Sale Installment: {inst.name}",
                property_name=prop.name if prop else "Your Property",
                due_date_iso=inst.due_date.isoformat(),
                base_amt=Decimal(str(inst.amount)),
                late_fee_amt=Decimal("0.00"),
                days_overdue=days_overdue,
                days_until_due=max(days_until, 0),
            )

    db.commit()
    return {
        "pre_due_5d_sent": pre_due_sent,
        "overdue_daily_sent": overdue_daily_sent,
        "failed": failed,
    }


JOBS["real_estate_payment_email_reminders"] = real_estate_payment_email_reminders_job


def recalculate_lead_scores_job(db: Session, today: date | None = None) -> dict:
    """Recalculate lead scores & stale decay across all active tenants."""
    from app.models.tenant import Tenant
    from app.services.lead_scoring import recalculate_tenant

    tenants = db.query(Tenant.id).filter(Tenant.status.in_(("Active", "Trial"))).all()
    total_scored = 0
    for (tid,) in tenants:
        total_scored += recalculate_tenant(db, tid)
    return {"tenants_checked": len(tenants), "leads_scored": total_scored}


JOBS["recalculate_lead_scores"] = recalculate_lead_scores_job


# =============================================================================
# SOFTWARE CRM LIFECYCLE BACKGROUND JOBS (PHASE 10)
# =============================================================================


def _all_active_tenant_user_ids(db: Session, tenant_id) -> list:
    rows = db.query(User.id).filter(User.tenant_id == tenant_id, User.status == "Active").all()
    return [row[0] for row in rows]


def _staff_already_notified(
    db: Session,
    tenant_id,
    recipient_user_id,
    notification_type: str,
    related_record_id,
    today: date,
) -> bool:
    day_start = datetime(today.year, today.month, today.day, tzinfo=timezone.utc)
    return (
        db.query(Notification.id)
        .filter(
            Notification.tenant_id == tenant_id,
            Notification.recipient_user_id == recipient_user_id,
            Notification.notification_type == notification_type,
            Notification.related_record_id == related_record_id,
            Notification.created_at >= day_start,
        )
        .first()
        is not None
    )


def _portal_already_notified(
    db: Session,
    tenant_id,
    portal_user_id,
    notification_type: str,
    related_record_id,
    today: date,
) -> bool:
    from app.models.customer_portal_lifecycle import CustomerPortalNotification

    day_start = datetime(today.year, today.month, today.day)
    return (
        db.query(CustomerPortalNotification.id)
        .filter(
            CustomerPortalNotification.tenant_id == tenant_id,
            CustomerPortalNotification.portal_user_id == portal_user_id,
            CustomerPortalNotification.notification_type == notification_type,
            CustomerPortalNotification.related_record_id == related_record_id,
            CustomerPortalNotification.created_at >= day_start,
        )
        .first()
        is not None
    )


def _find_portal_users_for_customer(db: Session, tenant_id, account_id, contact_id) -> list:
    from sqlalchemy import or_
    from app.models.customer_portal import CustomerPortalUser

    conds = []
    if account_id is not None:
        conds.append(CustomerPortalUser.account_id == account_id)
    if contact_id is not None:
        conds.append(CustomerPortalUser.contact_id == contact_id)
    if not conds:
        return []
    return (
        db.query(CustomerPortalUser)
        .filter(
            CustomerPortalUser.tenant_id == tenant_id,
            or_(*conds),
        )
        .all()
    )


def software_delivery_and_milestone_alerts_job(db: Session, today: date | None = None, dry_run: bool = False) -> dict:
    """Notify project managers about upcoming (7d) or overdue technical milestones and delayed projects."""
    from app.models.software_crm_lifecycle import SoftwareTechnicalMilestone
    from app.models.software_project import SoftwareProject

    today = today or datetime.now(timezone.utc).date()
    alerts = 0

    milestones = (
        db.query(SoftwareTechnicalMilestone)
        .filter(
            SoftwareTechnicalMilestone.status.notin_(["Completed", "Approved"]),
            SoftwareTechnicalMilestone.due_date.isnot(None),
            SoftwareTechnicalMilestone.due_date <= today + timedelta(days=7),
        )
        .all()
    )
    for ms in milestones:
        try:
            is_overdue = ms.due_date < today
            kind = "software_milestone_overdue" if is_overdue else "software_milestone_upcoming"
            if is_overdue and ms.status != "Delayed" and not dry_run:
                ms.status = "Delayed"
            recipient = ms.responsible_user_id
            if recipient and not _staff_already_notified(db, ms.tenant_id, recipient, kind, ms.id, today):
                if not dry_run:
                    _add_notification(
                        db, ms.tenant_id, recipient,
                        "Overdue Technical Milestone" if is_overdue else "Upcoming Technical Milestone",
                        f"Milestone '{ms.name}' is {'overdue' if is_overdue else 'due soon'} (due {ms.due_date}).",
                        kind, "software_technical_milestones", ms.id,
                    )
                alerts += 1
        except Exception:
            logger.exception("Software CRM worker item failed")
            continue

    delayed_projects = (
        db.query(SoftwareProject)
        .filter(
            SoftwareProject.status.notin_(["Completed", "Cancelled"]),
            SoftwareProject.target_end_date.isnot(None),
            SoftwareProject.target_end_date < today,
        )
        .all()
    )
    for proj in delayed_projects:
        try:
            if proj.project_manager_id and not _staff_already_notified(db, proj.tenant_id, proj.project_manager_id, "software_project_delayed", proj.id, today):
                if not dry_run:
                    _add_notification(
                        db, proj.tenant_id, proj.project_manager_id,
                        "Delayed Software Project",
                        f"Project '{proj.name}' has passed target end date ({proj.target_end_date}).",
                        "software_project_delayed", "software_projects", proj.id,
                    )
                alerts += 1
        except Exception:
            logger.exception("Software CRM worker item failed")
            continue

    if not dry_run:
        db.commit()
    return {"alerts_sent": alerts}


def software_warranty_and_amc_reminders_job(db: Session, today: date | None = None, dry_run: bool = False) -> dict:
    """Update warranty/AMC statuses AND deliver idempotent staff, customer-portal, and email-outbox reminders."""
    from app.models.software_crm_lifecycle import SoftwareAMC, SoftwareWarranty
    from app.models.software_project import SoftwareProject
    from app.services.customer_portal_notifications import notify_customer
    from app.services.outbox_service import enqueue_outbox_event

    today = today or datetime.now(timezone.utc).date()
    warranties_updated = 0
    warranty_notifications = 0
    amc_updated = 0
    amc_notifications = 0

    for w in db.query(SoftwareWarranty).filter(SoftwareWarranty.status.in_(["Active", "Expiring Soon"])).all():
        try:
            event_kind = None
            title = None
            msg = None
            if w.end_date < today:
                event_kind = "software_warranty_expired"
                title = "Software Warranty Expired"
                msg = f"Warranty for project {w.project_id} expired on {w.end_date}. Consider proposing an AMC."
                if not dry_run:
                    w.status = "Expired"
                warranties_updated += 1
            elif w.end_date <= today + timedelta(days=14):
                event_kind = "software_warranty_expiring"
                title = "Software Warranty Expiring Soon"
                msg = f"Warranty for project {w.project_id} expires on {w.end_date}."
                if w.status == "Active" and not dry_run:
                    w.status = "Expiring Soon"
                    warranties_updated += 1

            if not event_kind:
                continue

            proj = db.query(SoftwareProject).filter(
                SoftwareProject.id == w.project_id, SoftwareProject.tenant_id == w.tenant_id
            ).first()
            staff_recipients = [proj.project_manager_id] if (proj and proj.project_manager_id) else _all_active_tenant_user_ids(db, w.tenant_id)
            for uid in staff_recipients:
                if uid and not _staff_already_notified(db, w.tenant_id, uid, event_kind, w.id, today):
                    if not dry_run:
                        _add_notification(db, w.tenant_id, uid, title, msg, event_kind, "software_warranties", w.id)
                    warranty_notifications += 1

            for pu in _find_portal_users_for_customer(db, w.tenant_id, w.account_id, w.contact_id):
                if not _portal_already_notified(db, w.tenant_id, pu.id, event_kind, w.id, today):
                    if not dry_run:
                        notify_customer(db, w.tenant_id, pu.id, title, msg, event_kind, "software_warranties", w.id)
                        if getattr(pu, "email", None):
                            enqueue_outbox_event(
                                db, channel="email", event_type=event_kind, title=title, message=msg,
                                tenant_id=w.tenant_id, recipient_email=pu.email,
                                idempotency_key=f"{event_kind}:{w.id}:{pu.id}:{today.isoformat()}",
                            )
                    warranty_notifications += 1
        except Exception:
            logger.exception("Software CRM worker item failed")
            continue

    for amc in db.query(SoftwareAMC).filter(SoftwareAMC.status.in_(["Active", "Renewal Due"])).all():
        try:
            event_kind = None
            title = None
            msg = None
            if amc.end_date < today:
                event_kind = "software_amc_expired"
                title = f"AMC {amc.amc_number} Expired"
                msg = f"Annual Maintenance Contract {amc.amc_number} expired on {amc.end_date}."
                if not dry_run:
                    amc.status = "Expired"
                amc_updated += 1
            elif amc.end_date <= today + timedelta(days=30):
                event_kind = "software_amc_renewal_due"
                title = f"AMC {amc.amc_number} Renewal Due"
                msg = f"Annual Maintenance Contract {amc.amc_number} is due for renewal before {amc.end_date}."
                if amc.status == "Active" and not dry_run:
                    amc.status = "Renewal Due"
                    amc_updated += 1

            if not event_kind:
                continue

            delivered_any = False
            proj = db.query(SoftwareProject).filter(
                SoftwareProject.id == amc.project_id, SoftwareProject.tenant_id == amc.tenant_id
            ).first()
            staff_recipients = [proj.project_manager_id] if (proj and proj.project_manager_id) else _all_active_tenant_user_ids(db, amc.tenant_id)
            for uid in staff_recipients:
                if uid and not _staff_already_notified(db, amc.tenant_id, uid, event_kind, amc.id, today):
                    if not dry_run:
                        _add_notification(db, amc.tenant_id, uid, title, msg, event_kind, "software_amcs", amc.id)
                    amc_notifications += 1
                    delivered_any = True

            for pu in _find_portal_users_for_customer(db, amc.tenant_id, amc.account_id, amc.contact_id):
                if not _portal_already_notified(db, amc.tenant_id, pu.id, event_kind, amc.id, today):
                    if not dry_run:
                        notify_customer(db, amc.tenant_id, pu.id, title, msg, event_kind, "software_amcs", amc.id)
                        if getattr(pu, "email", None):
                            enqueue_outbox_event(
                                db, channel="email", event_type=event_kind, title=title, message=msg,
                                tenant_id=amc.tenant_id, recipient_email=pu.email,
                                idempotency_key=f"{event_kind}:{amc.id}:{pu.id}:{today.isoformat()}",
                            )
                    amc_notifications += 1
                    delivered_any = True

            if delivered_any and not dry_run:
                amc.last_reminder_sent_at = datetime.now(timezone.utc)
        except Exception:
            logger.exception("Software CRM worker item failed")
            continue

    if not dry_run:
        db.commit()
    return {
        "warranties_updated": warranties_updated,
        "warranty_notifications": warranty_notifications,
        "amc_updated": amc_updated,
        "amc_notifications": amc_notifications,
    }


def software_sla_monitor_and_escalation_job(db: Session, today: date | None = None, dry_run: bool = False) -> dict:
    """Detect BOTH first-response and resolution SLA breaches on open unpaused tickets and escalate safely."""
    from app.models.software_crm_lifecycle import SoftwareSLAPolicy
    from app.models.support_ticket import SupportTicket

    now = datetime.now(timezone.utc)
    today = today or datetime.now(timezone.utc).date()
    first_response_breaches = 0
    resolution_breaches = 0
    escalations = 0

    def _aware(dt: datetime) -> datetime:
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)

    tickets = (
        db.query(SupportTicket)
        .filter(
            SupportTicket.status.in_(["Open", "In Progress", "Pending"]),
            SupportTicket.sla_paused_at.is_(None),
        )
        .all()
    )
    for t in tickets:
        try:
            newly_breached_kind = None

            # A. First-response SLA check (only if no first response yet)
            if (
                t.first_responded_at is None
                and t.first_response_due_at is not None
                and not getattr(t, "first_response_breached", False)
                and _aware(t.first_response_due_at) < now
            ):
                if not dry_run:
                    t.first_response_breached = True
                first_response_breaches += 1
                newly_breached_kind = "software_sla_first_response_breach"

            # B. Resolution SLA check
            if (
                t.resolution_due_at is not None
                and not t.sla_breached
                and _aware(t.resolution_due_at) < now
            ):
                if not dry_run:
                    t.sla_breached = True
                resolution_breaches += 1
                newly_breached_kind = newly_breached_kind or "software_sla_resolution_breach"

            # C. Escalate once (no duplicate escalations)
            if newly_breached_kind and t.escalated_at is None:
                policy = (
                    db.query(SoftwareSLAPolicy)
                    .filter(SoftwareSLAPolicy.id == t.sla_policy_id, SoftwareSLAPolicy.tenant_id == t.tenant_id)
                    .first()
                    if t.sla_policy_id
                    else None
                )
                if not dry_run:
                    t.escalated_at = now
                    if policy and policy.escalation_user_id:
                        t.escalated_to_user_id = policy.escalation_user_id
                        if not _staff_already_notified(db, t.tenant_id, policy.escalation_user_id, newly_breached_kind, t.id, today):
                            _add_notification(
                                db, t.tenant_id, policy.escalation_user_id,
                                "Support SLA Breached — Escalation",
                                f"Ticket {t.ticket_number} ({t.priority}/{t.severity}) triggered {newly_breached_kind}.",
                                newly_breached_kind, "support_tickets", t.id,
                            )
                escalations += 1
        except Exception:
            logger.exception("Software CRM worker item failed")
            continue

    if not dry_run:
        db.commit()
    return {
        "first_response_breaches": first_response_breaches,
        "resolution_breaches": resolution_breaches,
        "escalations": escalations,
    }


JOBS["software_delivery_and_milestone_alerts"] = software_delivery_and_milestone_alerts_job
JOBS["software_warranty_and_amc_reminders"] = software_warranty_and_amc_reminders_job
JOBS["software_sla_monitor_and_escalation"] = software_sla_monitor_and_escalation_job


def lead_first_response_alerts_job(db: Session, today: date | None = None, dry_run: bool = False) -> dict:
    """Alert assignee and managers when a New lead has no first_contacted_at past tenant SLA hours."""
    from app.models.lead import Lead
    from app.models.tenant_industry_config import TenantIndustryConfig

    now = datetime.now(timezone.utc)
    today = today or now.date()
    default_sla_hours = 4
    alerted = 0

    new_leads = (
        db.query(Lead)
        .filter(
            Lead.status == "New",
            Lead.first_contacted_at.is_(None),
            Lead.created_at.is_not(None),
        )
        .all()
    )

    sla_cache: dict = {}
    manager_cache: dict = {}
    for lead in new_leads:
        if lead.tenant_id not in sla_cache:
            cfg = (
                db.query(TenantIndustryConfig)
                .filter(TenantIndustryConfig.tenant_id == lead.tenant_id)
                .first()
            )
            hours = default_sla_hours
            overrides = cfg.overrides if (cfg and isinstance(cfg.overrides, dict)) else {}
            nested = overrides.get("settings") if isinstance(overrides.get("settings"), dict) else {}
            sla_val = nested.get("lead_sla_hours", overrides.get("lead_sla_hours"))
            if sla_val is not None:
                try:
                    hours = max(1, int(sla_val))
                except (TypeError, ValueError):
                    hours = default_sla_hours
            sla_cache[lead.tenant_id] = hours

        sla_hours = sla_cache[lead.tenant_id]
        created = lead.created_at if lead.created_at.tzinfo else lead.created_at.replace(tzinfo=timezone.utc)
        if now - created < timedelta(hours=sla_hours):
            continue

        if lead.tenant_id not in manager_cache:
            mgrs = (
                db.query(User.id)
                .join(UserRole, UserRole.user_id == User.id)
                .join(Role, Role.id == UserRole.role_id)
                .filter(
                    User.tenant_id == lead.tenant_id,
                    User.status == "Active",
                    Role.name.in_(ESCALATION_ROLES),
                )
                .all()
            )
            manager_cache[lead.tenant_id] = [r[0] for r in mgrs]

        recipients = _active_user_ids(
            db,
            lead.tenant_id,
            ([lead.assigned_to] if lead.assigned_to else []) + manager_cache[lead.tenant_id],
        )
        for uid in recipients:
            if _staff_already_notified(db, lead.tenant_id, uid, "lead_first_response_sla", lead.id, today):
                continue
            if not dry_run:
                _add_notification(
                    db,
                    lead.tenant_id,
                    uid,
                    f"Unworked Lead SLA Alert: {lead.full_name}",
                    f"Lead '{lead.full_name}' has remained in 'New' status without first contact for over {sla_hours} hours.",
                    "lead_first_response_sla",
                    "leads",
                    lead.id,
                )
            alerted += 1

    if not dry_run:
        db.commit()
    return {"checked": len(new_leads), "alerts_sent": alerted}


JOBS["lead_first_response_alerts"] = lead_first_response_alerts_job


def software_meeting_reminders_job(
    db: Session,
    today: date | None = None,
    dry_run: bool = False,
    *,
    now: datetime | None = None,
    lead_minutes: int = 30,
) -> dict:
    """Idempotently notify internal attendees before upcoming Scheduled meetings."""
    from app.models.software_growth_and_integrations import SoftwareMeeting, SoftwareMeetingAttendee
    from app.services.software_notifications import notify_software_staff

    now = now or utcnow_naive()
    window_end = now + timedelta(minutes=lead_minutes)
    meetings = (
        db.query(SoftwareMeeting)
        .filter(
            SoftwareMeeting.status == "Scheduled",
            SoftwareMeeting.reminder_sent_at.is_(None),
            SoftwareMeeting.scheduled_start >= now,
            SoftwareMeeting.scheduled_start <= window_end,
        )
        .all()
    )
    reminded = 0
    for m in meetings:
        if dry_run:
            reminded += 1
            continue
        user_ids = {m.owner_id} if m.owner_id else set()
        atts = (
            db.query(SoftwareMeetingAttendee)
            .filter(
                SoftwareMeetingAttendee.tenant_id == m.tenant_id,
                SoftwareMeetingAttendee.meeting_id == m.id,
                SoftwareMeetingAttendee.attendee_type == "internal_user",
            )
            .all()
        )
        for a in atts:
            if a.user_id:
                user_ids.add(a.user_id)
        for uid in user_ids:
            notify_software_staff(
                db,
                tenant_id=m.tenant_id,
                user_id=uid,
                title=f"Upcoming {m.meeting_type}: {m.subject}",
                message=f"Starts at {m.scheduled_start.isoformat()}",
                event_type="software_meeting_reminder",
                related_module="software_meetings",
                related_record_id=m.id,
            )
        m.reminder_sent_at = now
        reminded += 1
    if not dry_run and reminded:
        db.commit()
    return {"reminded": reminded, "dry_run": dry_run, "lead_minutes": lead_minutes}


def insurance_lifecycle_job(
    db: Session,
    today: date | None = None,
    *,
    as_of: date | None = None,
    now: datetime | None = None,
    dry_run: bool = False,
) -> dict:
    """Idempotent Health Insurance automation job:
    1) Active -> Grace Period when end_date < as_of
    2) Active/Grace Period -> Lapsed when grace_period_end_date < as_of
    3) Idempotent renewal-due in-app notifications (30d, 7d, 1d, grace_period)
    4) Expired pending quote reporting + idempotent staff alert (without violating CHECK constraints)
    """
    from app.models.insurance import InsPlanSuggestion, InsPolicy

    effective_today = as_of or today or date.today()
    eval_now = now or utcnow_naive()

    moved_to_grace = 0
    lapsed = 0
    renewal_reminders_sent = 0
    expired_quotes_found = 0
    expired_quote_alerts_sent = 0

    def _tenant_insurance_staff_ids(tenant_id: uuid.UUID) -> list[uuid.UUID]:
        rows = (
            db.query(User.id)
            .join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .filter(
                User.tenant_id == tenant_id,
                User.status == "Active",
                Role.name.in_(("Tenant Owner", "Tenant Admin", "Manager", "sales_agent")),
            )
            .distinct()
            .all()
        )
        return [r[0] for r in rows]

    staff_cache: dict[uuid.UUID, list[uuid.UUID]] = {}

    def _staff_for(tenant_id: uuid.UUID) -> list[uuid.UUID]:
        if tenant_id not in staff_cache:
            staff_cache[tenant_id] = _tenant_insurance_staff_ids(tenant_id)
        return staff_cache[tenant_id]

    tenant_counts: dict[uuid.UUID, dict[str, int]] = {}

    def _bump(tid: uuid.UUID, key: str) -> None:
        if tid not in tenant_counts:
            tenant_counts[tid] = {"moved_to_grace": 0, "lapsed": 0, "expired_quotes": 0}
        tenant_counts[tid][key] += 1

    # 1. Active -> Grace Period
    active_expired = (
        db.query(InsPolicy)
        .filter(
            InsPolicy.status == "active",
            InsPolicy.end_date.is_not(None),
            InsPolicy.end_date < effective_today,
            InsPolicy.is_free_look_cancel.is_(False),
        )
        .all()
    )
    for pol in active_expired:
        if pol.grace_period_end_date is not None and pol.grace_period_end_date < effective_today:
            # Handled directly in step 2 (lapsed)
            continue
        moved_to_grace += 1
        _bump(pol.tenant_id, "moved_to_grace")
        if not dry_run:
            pol.status = "grace_period"
            if pol.grace_period_end_date is None:
                pol.grace_period_end_date = pol.end_date + timedelta(days=30)
            pol.updated_at = eval_now

    # 2. Grace Period / Active -> Lapsed
    lapsed_candidates = (
        db.query(InsPolicy)
        .filter(
            InsPolicy.status.in_(("active", "grace_period")),
            InsPolicy.grace_period_end_date.is_not(None),
            InsPolicy.grace_period_end_date < effective_today,
            InsPolicy.is_free_look_cancel.is_(False),
        )
        .all()
    )
    for pol in lapsed_candidates:
        lapsed += 1
        _bump(pol.tenant_id, "lapsed")
        if not dry_run:
            pol.status = "lapsed"
            pol.updated_at = eval_now

    # 3. Renewal-Due Reminders (30d / 7d / 1d / grace_period)
    reminder_candidates = (
        db.query(InsPolicy)
        .filter(
            InsPolicy.status.in_(("active", "grace_period")),
            InsPolicy.end_date.is_not(None),
            InsPolicy.is_free_look_cancel.is_(False),
        )
        .all()
    )
    if reminder_candidates:
        existing_notifs = _already_notified(
            db,
            "ins_policy_renewal_reminder",
            [p.id for p in reminder_candidates],
        )
        for pol in reminder_candidates:
            days_left = (pol.end_date - effective_today).days
            title = None
            msg = None
            if pol.status == "grace_period":
                title = f"Policy {pol.policy_number} in Grace Period"
                msg = f"Policy {pol.policy_number} expired on {pol.end_date.isoformat()} and is in grace period until {pol.grace_period_end_date.isoformat() if pol.grace_period_end_date else 'N/A'}."
            elif 0 <= days_left <= 1:
                title = f"Policy {pol.policy_number} renewal due in 1 day"
                msg = f"Policy {pol.policy_number} expires on {pol.end_date.isoformat()}."
            elif 2 <= days_left <= 7:
                title = f"Policy {pol.policy_number} renewal due in 7 days"
                msg = f"Policy {pol.policy_number} expires on {pol.end_date.isoformat()}."
            elif 8 <= days_left <= 30:
                title = f"Policy {pol.policy_number} renewal due in 30 days"
                msg = f"Policy {pol.policy_number} expires on {pol.end_date.isoformat()}."

            if not title or (pol.id, title) in existing_notifs:
                continue

            recipients = _staff_for(pol.tenant_id)
            if not recipients:
                continue
            renewal_reminders_sent += 1
            existing_notifs.add((pol.id, title))
            if not dry_run:
                for uid in recipients:
                    _add_notification(
                        db,
                        pol.tenant_id,
                        uid,
                        title,
                        msg,
                        "ins_policy_renewal_reminder",
                        "ins_policies",
                        pol.id,
                    )
                from app.services.insurance_email_service import get_customer_email, send_insurance_email_alert

                cust_email = get_customer_email(db, pol.tenant_id, pol.customer_id)
                if cust_email:
                    send_insurance_email_alert(
                        cust_email,
                        title,
                        (
                            f"Dear Customer,\n\n"
                            f"{msg}\n"
                            f"Please log in to the Customer Portal to renew your policy and upload payment proof.\n"
                        ),
                    )

    # 4. Expired Pending Quotes Reporting (without altering CHECK-constrained customer_decision)
    expired_quotes = (
        db.query(InsPlanSuggestion)
        .filter(
            InsPlanSuggestion.valid_until.is_not(None),
            InsPlanSuggestion.valid_until < eval_now,
            InsPlanSuggestion.customer_decision == "pending",
        )
        .all()
    )
    expired_quotes_found = len(expired_quotes)
    for sugg in expired_quotes:
        _bump(sugg.tenant_id, "expired_quotes")
    if expired_quotes:
        existing_quote_alerts = _already_notified(
            db,
            "ins_quote_expired",
            [q.id for q in expired_quotes],
        )
        for sugg in expired_quotes:
            q_title = f"Quote {sugg.id} expired"
            if (sugg.id, q_title) in existing_quote_alerts:
                continue
            recipients = _staff_for(sugg.tenant_id)
            if not recipients:
                continue
            expired_quote_alerts_sent += 1
            existing_quote_alerts.add((sugg.id, q_title))
            if not dry_run:
                for uid in recipients:
                    _add_notification(
                        db,
                        sugg.tenant_id,
                        uid,
                        q_title,
                        f"Plan suggestion quote expired on {sugg.valid_until.date().isoformat()} while pending customer decision.",
                        "ins_quote_expired",
                        "ins_plan_suggestions",
                        sugg.id,
                    )

    if not dry_run:
        for tid, counts in tenant_counts.items():
            log_audit(
                db,
                tid,
                None,
                "SYSTEM_LIFECYCLE",
                "ins_policies",
                None,
                (
                    f"Insurance lifecycle counts: moved_to_grace={counts['moved_to_grace']}, "
                    f"lapsed={counts['lapsed']}, expired_quotes={counts['expired_quotes']}."
                ),
            )
    if not dry_run and (moved_to_grace or lapsed or renewal_reminders_sent or expired_quote_alerts_sent or tenant_counts):
        db.commit()

    return {
        "as_of": effective_today.isoformat(),
        "moved_to_grace": moved_to_grace,
        "lapsed": lapsed,
        "renewal_reminders_sent": renewal_reminders_sent,
        "expired_quotes_found": expired_quotes_found,
        "expired_quote_alerts_sent": expired_quote_alerts_sent,
        "dry_run": dry_run,
    }


def term_life_lifecycle_job(
    db: Session,
    today: date | None = None,
    dry_run: bool = False,
) -> dict:
    """Idempotent Term Life policy lifecycle job:
    1. active -> grace_period (end_date < today, sets grace_period_end_date = end_date + 30d if missing)
    2. grace_period -> lapsed (grace_period_end_date < today)
    3. Idempotent in-app staff notifications + best-effort policyholder email reminders
    """
    from app.models.term_life import TlPolicy
    from app.services.term_life_email_service import send_term_life_policy_reminder

    effective_today = today or utcnow_naive().date()
    moved_to_grace = 0
    lapsed = 0
    reminders_sent = 0
    tenant_counts: dict[UUID, dict[str, int]] = {}
    staff_cache: dict[UUID, list[UUID]] = {}

    def _bump(tid: UUID, key: str) -> None:
        entry = tenant_counts.setdefault(tid, {"moved_to_grace": 0, "lapsed": 0, "reminders": 0})
        entry[key] += 1

    def _staff_for(tid: UUID) -> list[UUID]:
        if tid not in staff_cache:
            staff_cache[tid] = [
                r[0]
                for r in db.query(User.id)
                .filter(User.tenant_id == tid, User.status == "Active")
                .all()
            ]
        return staff_cache[tid]

    # 1. Active -> Grace Period
    active_expired = (
        db.query(TlPolicy)
        .filter(
            TlPolicy.status == "active",
            TlPolicy.end_date < effective_today,
            TlPolicy.is_free_look_cancel.is_(False),
            TlPolicy.deleted_at.is_(None),
        )
        .all()
    )
    grace_notified_policies: list[TlPolicy] = []
    for pol in active_expired:
        moved_to_grace += 1
        _bump(pol.tenant_id, "moved_to_grace")
        grace_notified_policies.append(pol)
        if not dry_run:
            pol.status = "grace_period"
            if pol.grace_period_end_date is None:
                pol.grace_period_end_date = pol.end_date + timedelta(days=30)
            pol.updated_at = utcnow_naive()

    # 2. Grace Period -> Lapsed (evaluate against current status or just-moved policies if grace also expired)
    grace_expired = (
        db.query(TlPolicy)
        .filter(
            TlPolicy.status == "grace_period",
            TlPolicy.grace_period_end_date.is_not(None),
            TlPolicy.grace_period_end_date < effective_today,
            TlPolicy.is_free_look_cancel.is_(False),
            TlPolicy.deleted_at.is_(None),
        )
        .all()
    )
    lapsed_policies: list[TlPolicy] = []
    for pol in grace_expired:
        lapsed += 1
        _bump(pol.tenant_id, "lapsed")
        lapsed_policies.append(pol)
        if not dry_run:
            pol.status = "lapsed"
            pol.updated_at = utcnow_naive()

    # Also handle policies that started active and had both end_date and grace_period_end_date < today
    if not dry_run:
        for pol in grace_notified_policies:
            if pol.grace_period_end_date is not None and pol.grace_period_end_date < effective_today and pol.status == "grace_period":
                pol.status = "lapsed"
                lapsed += 1
                _bump(pol.tenant_id, "lapsed")
                lapsed_policies.append(pol)

    # 3. Idempotent in-app notifications & best-effort email reminders
    candidate_policies = (
        db.query(TlPolicy)
        .filter(
            TlPolicy.status.in_(("active", "grace_period")),
            TlPolicy.is_free_look_cancel.is_(False),
            TlPolicy.deleted_at.is_(None),
        )
        .all()
    )
    seen_ids = {p.id for p in candidate_policies}
    for p in lapsed_policies:
        if p.id not in seen_ids:
            candidate_policies.append(p)
            seen_ids.add(p.id)

    if candidate_policies:
        existing_notifs = _already_notified(
            db,
            "tl_policy_renewal_reminder",
            [p.id for p in candidate_policies],
        )
        for pol in candidate_policies:
            days_left = (pol.end_date - effective_today).days
            title = None
            due_str = pol.end_date.isoformat()
            if pol.status == "lapsed":
                title = f"Term Life Policy {pol.policy_number} Lapsed"
                due_str = pol.grace_period_end_date.isoformat() if pol.grace_period_end_date else pol.end_date.isoformat()
            elif pol.status == "grace_period":
                title = f"Term Life Policy {pol.policy_number} in Grace Period"
                due_str = pol.grace_period_end_date.isoformat() if pol.grace_period_end_date else pol.end_date.isoformat()
            elif 0 <= days_left <= 1:
                title = f"Term Life Policy {pol.policy_number} renewal due in 1 day"
            elif 2 <= days_left <= 7:
                title = f"Term Life Policy {pol.policy_number} renewal due in 7 days"
            elif 8 <= days_left <= 30:
                title = f"Term Life Policy {pol.policy_number} renewal due in 30 days"

            if not title or (pol.id, title) in existing_notifs:
                continue

            recipients = _staff_for(pol.tenant_id)
            reminders_sent += 1
            _bump(pol.tenant_id, "reminders")
            existing_notifs.add((pol.id, title))
            if not dry_run:
                for uid in recipients:
                    _add_notification(
                        db,
                        pol.tenant_id,
                        uid,
                        title,
                        f"Policy {pol.policy_number} status={pol.status} (key date: {due_str}).",
                        "tl_policy_renewal_reminder",
                        "tl_policies",
                        pol.id,
                    )
                send_term_life_policy_reminder(db, pol.tenant_id, pol, title, due_str)

    if not dry_run:
        for tid, counts in tenant_counts.items():
            log_audit(
                db,
                tid,
                None,
                "SYSTEM_LIFECYCLE",
                "tl_policies",
                None,
                (
                    f"Term life lifecycle counts: moved_to_grace={counts['moved_to_grace']}, "
                    f"lapsed={counts['lapsed']}, reminders={counts['reminders']}."
                ),
            )
    if not dry_run and (moved_to_grace or lapsed or reminders_sent or tenant_counts):
        db.commit()

    return {
        "as_of": effective_today.isoformat(),
        "moved_to_grace": moved_to_grace,
        "lapsed": lapsed,
        "reminders_sent": reminders_sent,
        "dry_run": dry_run,
    }


def pa_lifecycle_job(
    db: Session,
    today: date | None = None,
    dry_run: bool = False,
) -> dict:
    """Idempotent Personal Accident (PA) policy lifecycle job:
    1. active -> grace_period (end_date < today, fills grace_period_end_date = end_date + 30d if missing)
    2. grace_period -> lapsed (grace_period_end_date < today)
    3. Idempotent in-app staff notifications + best-effort policyholder email reminders
    """
    from app.models.personal_accident import PaPolicy
    from app.services.pa_email_service import send_pa_policy_reminder

    effective_today = today or utcnow_naive().date()
    moved_to_grace = 0
    lapsed = 0
    reminders_sent = 0
    tenant_counts: dict[UUID, dict[str, int]] = {}
    staff_cache: dict[UUID, list[UUID]] = {}

    def _bump(tid: UUID, key: str) -> None:
        entry = tenant_counts.setdefault(tid, {"moved_to_grace": 0, "lapsed": 0, "reminders": 0})
        entry[key] += 1

    def _staff_for(tid: UUID) -> list[UUID]:
        if tid not in staff_cache:
            staff_cache[tid] = [
                r[0]
                for r in db.query(User.id)
                .filter(User.tenant_id == tid, User.status == "Active")
                .all()
            ]
        return staff_cache[tid]

    active_expired = (
        db.query(PaPolicy)
        .filter(
            PaPolicy.status == "active",
            PaPolicy.end_date < effective_today,
            PaPolicy.deleted_at.is_(None),
        )
        .all()
    )
    grace_moved: list[PaPolicy] = []
    for pol in active_expired:
        moved_to_grace += 1
        _bump(pol.tenant_id, "moved_to_grace")
        grace_moved.append(pol)
        if not dry_run:
            pol.status = "grace_period"
            if pol.grace_period_end_date is None:
                pol.grace_period_end_date = pol.end_date + timedelta(days=30)
            pol.updated_at = utcnow_naive()

    grace_expired = (
        db.query(PaPolicy)
        .filter(
            PaPolicy.status == "grace_period",
            PaPolicy.grace_period_end_date.is_not(None),
            PaPolicy.grace_period_end_date < effective_today,
            PaPolicy.deleted_at.is_(None),
        )
        .all()
    )
    lapsed_policies: list[PaPolicy] = []
    for pol in grace_expired:
        lapsed += 1
        _bump(pol.tenant_id, "lapsed")
        lapsed_policies.append(pol)
        if not dry_run:
            pol.status = "lapsed"
            pol.updated_at = utcnow_naive()

    if not dry_run:
        for pol in grace_moved:
            if pol.grace_period_end_date is not None and pol.grace_period_end_date < effective_today and pol.status == "grace_period":
                pol.status = "lapsed"
                lapsed += 1
                _bump(pol.tenant_id, "lapsed")
                lapsed_policies.append(pol)

    candidate_policies = (
        db.query(PaPolicy)
        .filter(
            PaPolicy.status.in_(("active", "grace_period")),
            PaPolicy.deleted_at.is_(None),
        )
        .all()
    )
    seen_ids = {p.id for p in candidate_policies}
    for p in lapsed_policies:
        if p.id not in seen_ids:
            candidate_policies.append(p)
            seen_ids.add(p.id)

    if candidate_policies:
        existing_notifs = _already_notified(
            db,
            "pa_policy_renewal_reminder",
            [p.id for p in candidate_policies],
        )
        for pol in candidate_policies:
            days_left = (pol.end_date - effective_today).days
            title = None
            due_str = pol.end_date.isoformat()
            if pol.status == "lapsed":
                title = f"PA Policy {pol.policy_number} Lapsed"
                due_str = pol.grace_period_end_date.isoformat() if pol.grace_period_end_date else pol.end_date.isoformat()
            elif pol.status == "grace_period":
                title = f"PA Policy {pol.policy_number} in Grace Period"
                due_str = pol.grace_period_end_date.isoformat() if pol.grace_period_end_date else pol.end_date.isoformat()
            elif 0 <= days_left <= 1:
                title = f"PA Policy {pol.policy_number} renewal due in 1 day"
            elif 2 <= days_left <= 7:
                title = f"PA Policy {pol.policy_number} renewal due in 7 days"
            elif 8 <= days_left <= 30:
                title = f"PA Policy {pol.policy_number} renewal due in 30 days"

            if not title or (pol.id, title) in existing_notifs:
                continue

            recipients = _staff_for(pol.tenant_id)
            reminders_sent += 1
            _bump(pol.tenant_id, "reminders")
            existing_notifs.add((pol.id, title))
            if not dry_run:
                for uid in recipients:
                    _add_notification(
                        db,
                        pol.tenant_id,
                        uid,
                        title,
                        f"PA Policy {pol.policy_number} status={pol.status} (key date: {due_str}).",
                        "pa_policy_renewal_reminder",
                        "pa_policies",
                        pol.id,
                    )
                send_pa_policy_reminder(db, pol.tenant_id, pol, title, due_str)

    if not dry_run:
        for tid, counts in tenant_counts.items():
            log_audit(
                db,
                tid,
                None,
                "SYSTEM_LIFECYCLE",
                "pa_policies",
                None,
                (
                    f"PA lifecycle counts: moved_to_grace={counts['moved_to_grace']}, "
                    f"lapsed={counts['lapsed']}, reminders={counts['reminders']}."
                ),
            )
    if not dry_run and (moved_to_grace or lapsed or reminders_sent or tenant_counts):
        db.commit()

    return {
        "as_of": effective_today.isoformat(),
        "moved_to_grace": moved_to_grace,
        "lapsed": lapsed,
        "reminders_sent": reminders_sent,
        "dry_run": dry_run,
    }



def motor_lifecycle_job(
    db: Session,
    today: date | None = None,
    dry_run: bool = False,
) -> dict:
    """Idempotent Motor policy lifecycle transition & renewal reminder job."""
    from collections import defaultdict
    from app.core.timeutils import utcnow_naive
    from app.models.motor import MotorPolicy
    from app.services.audit_service import log_audit
    from app.services.motor_email_service import send_motor_policy_reminder

    effective_today = today or date.today()
    moved_to_grace = 0
    lapsed = 0
    reminders_sent = 0
    tenant_counts: dict = defaultdict(lambda: {"moved_to_grace": 0, "lapsed": 0, "reminders": 0})
    staff_cache: dict = {}

    def _bump(tid, key: str) -> None:
        tenant_counts[tid][key] += 1

    def _staff_for(tid) -> list:
        if tid not in staff_cache:
            staff_cache[tid] = [
                r[0]
                for r in db.query(User.id)
                .filter(User.tenant_id == tid, User.status == "Active")
                .all()
            ]
        return staff_cache[tid]

    active_expired = (
        db.query(MotorPolicy)
        .filter(
            MotorPolicy.status == "active",
            MotorPolicy.end_date < effective_today,
            MotorPolicy.deleted_at.is_(None),
        )
        .all()
    )
    grace_moved: list[MotorPolicy] = []
    for pol in active_expired:
        moved_to_grace += 1
        _bump(pol.tenant_id, "moved_to_grace")
        grace_moved.append(pol)
        if not dry_run:
            pol.status = "grace_period"
            if pol.grace_period_end_date is None:
                pol.grace_period_end_date = pol.end_date + timedelta(days=30)
            pol.updated_at = utcnow_naive()

    grace_expired = (
        db.query(MotorPolicy)
        .filter(
            MotorPolicy.status == "grace_period",
            MotorPolicy.grace_period_end_date.is_not(None),
            MotorPolicy.grace_period_end_date < effective_today,
            MotorPolicy.deleted_at.is_(None),
        )
        .all()
    )
    lapsed_policies: list[MotorPolicy] = []
    for pol in grace_expired:
        lapsed += 1
        _bump(pol.tenant_id, "lapsed")
        lapsed_policies.append(pol)
        if not dry_run:
            pol.status = "lapsed"
            pol.updated_at = utcnow_naive()

    if not dry_run:
        for pol in grace_moved:
            if pol.grace_period_end_date is not None and pol.grace_period_end_date < effective_today and pol.status == "grace_period":
                pol.status = "lapsed"
                lapsed += 1
                _bump(pol.tenant_id, "lapsed")
                lapsed_policies.append(pol)

    candidate_policies = (
        db.query(MotorPolicy)
        .filter(
            MotorPolicy.status.in_(("active", "grace_period")),
            MotorPolicy.deleted_at.is_(None),
        )
        .all()
    )
    seen_ids = {p.id for p in candidate_policies}
    for p in lapsed_policies:
        if p.id not in seen_ids:
            candidate_policies.append(p)
            seen_ids.add(p.id)

    if candidate_policies:
        existing_notifs = _already_notified(
            db,
            "motor_policy_renewal_reminder",
            [p.id for p in candidate_policies],
        )
        for pol in candidate_policies:
            days_left = (pol.end_date - effective_today).days
            title = None
            key_date = pol.end_date
            if pol.status == "lapsed":
                title = f"Motor Policy {pol.policy_number} Lapsed"
                key_date = pol.grace_period_end_date or pol.end_date
            elif pol.status == "grace_period":
                title = f"Motor Policy {pol.policy_number} in Grace Period"
                key_date = pol.grace_period_end_date or pol.end_date
            elif 0 <= days_left <= 1:
                title = f"Motor Policy {pol.policy_number} renewal due in 1 day"
            elif 2 <= days_left <= 7:
                title = f"Motor Policy {pol.policy_number} renewal due in 7 days"
            elif 8 <= days_left <= 30:
                title = f"Motor Policy {pol.policy_number} renewal due in 30 days"

            if not title or (pol.id, title) in existing_notifs:
                continue

            recipients = _staff_for(pol.tenant_id)
            reminders_sent += 1
            _bump(pol.tenant_id, "reminders")
            existing_notifs.add((pol.id, title))
            if not dry_run:
                for uid in recipients:
                    _add_notification(
                        db,
                        pol.tenant_id,
                        uid,
                        title,
                        f"Motor Policy {pol.policy_number} ({pol.registration_number}) status={pol.status} (key date: {key_date.isoformat()}).",
                        "motor_policy_renewal_reminder",
                        "motor_policies",
                        pol.id,
                    )
                send_motor_policy_reminder(db, pol.tenant_id, pol, title, key_date)

    if not dry_run:
        for tid, counts in tenant_counts.items():
            log_audit(
                db,
                tid,
                None,
                "SYSTEM_LIFECYCLE",
                "motor_policies",
                None,
                (
                    f"Motor lifecycle counts: moved_to_grace={counts['moved_to_grace']}, "
                    f"lapsed={counts['lapsed']}, reminders={counts['reminders']}."
                ),
            )
    if not dry_run and (moved_to_grace or lapsed or reminders_sent or tenant_counts):
        db.commit()

    return {
        "as_of": effective_today.isoformat(),
        "moved_to_grace": moved_to_grace,
        "lapsed": lapsed,
        "reminders_sent": reminders_sent,
        "dry_run": dry_run,
    }


def travel_lifecycle_job(db: Session, today: date | None = None, dry_run: bool = False) -> dict:
    """Expire stale travel suggestions, expire ended trips, and send idempotent reminders."""
    from collections import defaultdict
    from app.models.travel import TrvPlanSuggestion, TrvPolicy
    from app.models.user import User
    from app.services.audit_service import log_audit
    from app.services.travel_email_service import send_travel_policy_reminder

    effective_today = today or date.today()
    now = utcnow_naive()
    suggestions_expired = 0
    policies_expired = 0
    reminders_sent = 0
    tenant_counts: dict = defaultdict(lambda: {"suggestions_expired": 0, "policies_expired": 0, "reminders": 0})
    staff_cache: dict = {}

    def _bump(tid, key: str) -> None:
        tenant_counts[tid][key] += 1

    def _staff_for(tid) -> list:
        if tid not in staff_cache:
            staff_cache[tid] = [
                r[0]
                for r in db.query(User.id)
                .filter(User.tenant_id == tid, User.status == "Active")
                .all()
            ]
        return staff_cache[tid]

    stale_suggestions = (
        db.query(TrvPlanSuggestion)
        .filter(
            TrvPlanSuggestion.status == "suggested",
            TrvPlanSuggestion.expires_at.is_not(None),
            TrvPlanSuggestion.expires_at < now,
            TrvPlanSuggestion.deleted_at.is_(None),
        )
        .all()
    )
    for sug in stale_suggestions:
        suggestions_expired += 1
        _bump(sug.tenant_id, "suggestions_expired")
        if not dry_run:
            sug.status = "expired"
            sug.updated_at = now

    ended_policies = (
        db.query(TrvPolicy)
        .filter(
            TrvPolicy.status == "active",
            TrvPolicy.trip_end_date < effective_today,
            TrvPolicy.deleted_at.is_(None),
        )
        .all()
    )
    expired_list: list[TrvPolicy] = []
    for pol in ended_policies:
        policies_expired += 1
        _bump(pol.tenant_id, "policies_expired")
        expired_list.append(pol)
        if not dry_run:
            pol.status = "expired"
            pol.updated_at = now

    candidate_policies = (
        db.query(TrvPolicy)
        .filter(
            TrvPolicy.status == "active",
            TrvPolicy.deleted_at.is_(None),
        )
        .all()
    )
    seen_ids = {p.id for p in candidate_policies}
    for p in expired_list:
        if p.id not in seen_ids:
            candidate_policies.append(p)
            seen_ids.add(p.id)

    if candidate_policies:
        existing_notifs = _already_notified(
            db,
            "travel_policy_reminder",
            [p.id for p in candidate_policies],
        )
        for pol in candidate_policies:
            days_to_start = (pol.trip_start_date - effective_today).days
            title = None
            key_date = pol.trip_end_date
            if pol.id in {ep.id for ep in expired_list} or pol.status == "expired":
                title = f"Travel Policy {pol.policy_number} Expired"
                key_date = pol.trip_end_date
            elif 0 <= days_to_start <= 1:
                title = f"Travel Policy {pol.policy_number} trip starts in 1 day"
                key_date = pol.trip_start_date
            elif 2 <= days_to_start <= 7:
                title = f"Travel Policy {pol.policy_number} trip starts in 7 days"
                key_date = pol.trip_start_date

            if not title or (pol.id, title) in existing_notifs:
                continue

            recipients = _staff_for(pol.tenant_id)
            reminders_sent += 1
            _bump(pol.tenant_id, "reminders")
            existing_notifs.add((pol.id, title))
            if not dry_run:
                for uid in recipients:
                    _add_notification(
                        db,
                        pol.tenant_id,
                        uid,
                        title,
                        f"Travel Policy {pol.policy_number} ({pol.destination_country}) status={pol.status} (key date: {key_date.isoformat()}).",
                        "travel_policy_reminder",
                        "trv_policies",
                        pol.id,
                    )
                send_travel_policy_reminder(db, pol.tenant_id, pol, title, key_date)

    if not dry_run:
        for tid, counts in tenant_counts.items():
            log_audit(
                db,
                tid,
                None,
                "SYSTEM_LIFECYCLE",
                "trv_policies",
                None,
                (
                    f"Travel lifecycle counts: suggestions_expired={counts['suggestions_expired']}, "
                    f"policies_expired={counts['policies_expired']}, reminders={counts['reminders']}."
                ),
            )
    if not dry_run and (suggestions_expired or policies_expired or reminders_sent or tenant_counts):
        db.commit()

    return {
        "as_of": effective_today.isoformat(),
        "suggestions_expired": suggestions_expired,
        "policies_expired": policies_expired,
        "reminders_sent": reminders_sent,
        "dry_run": dry_run,
    }
