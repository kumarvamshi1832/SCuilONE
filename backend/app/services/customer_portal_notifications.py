from uuid import UUID
from sqlalchemy import or_
from app.models.booking import Booking
from app.models.buyer_requirement import BuyerRequirement
from app.models.customer_portal import CustomerPortalUser
from app.models.customer_portal_lifecycle import CustomerPortalNotification
from app.models.customer_booking_journey import CustomerBookingRequest


def notify_customer(db, tenant_id: UUID, portal_user_id: UUID, title: str, message: str,
                    notification_type: str = "general", related_module: str | None = None,
                    related_record_id: UUID | None = None) -> bool:
    portal_user = db.query(CustomerPortalUser.id).filter(
        CustomerPortalUser.id == portal_user_id,
        CustomerPortalUser.tenant_id == tenant_id,
        CustomerPortalUser.status == "Active",
    ).first()
    if not portal_user:
        return False
    db.add(CustomerPortalNotification(
        tenant_id=tenant_id,
        portal_user_id=portal_user_id,
        title=title[:200],
        message=message,
        notification_type=(notification_type or "general")[:60],
        related_module=related_module[:60] if related_module else None,
        related_record_id=related_record_id,
        is_read=False,
    ))
    return True


def notify_portal_users_for_contact_or_account(
    db,
    tenant_id: UUID,
    *,
    contact_id: UUID | None = None,
    account_id: UUID | None = None,
    title: str,
    message: str,
    notification_type: str = "general",
    related_module: str | None = None,
    related_record_id: UUID | None = None,
) -> int:
    conds = []
    if contact_id is not None:
        conds.append(CustomerPortalUser.contact_id == contact_id)
    if account_id is not None:
        conds.append(CustomerPortalUser.account_id == account_id)
    if not conds:
        return 0
    portal_users = db.query(CustomerPortalUser).filter(
        CustomerPortalUser.tenant_id == tenant_id,
        CustomerPortalUser.status == "Active",
        or_(*conds),
    ).all()
    sent = 0
    for pu in portal_users:
        if notify_customer(
            db, tenant_id, pu.id, title, message,
            notification_type, related_module, related_record_id,
        ):
            sent += 1
    return sent


def notify_booking_customer(db, tenant_id: UUID, booking_id: UUID, title: str, message: str,
                            notification_type: str = "booking_update", related_module: str = "bookings",
                            related_record_id: UUID | None = None) -> bool:
    request = db.query(CustomerBookingRequest).filter(
        CustomerBookingRequest.tenant_id == tenant_id,
        CustomerBookingRequest.booking_id == booking_id,
    ).first()
    if request:
        return notify_customer(
            db, tenant_id, request.portal_user_id, title, message,
            notification_type, related_module, related_record_id or booking_id,
        )

    booking = db.query(Booking).filter(
        Booking.id == booking_id,
        Booking.tenant_id == tenant_id,
    ).first()
    if not booking:
        return False

    if booking.buyer_requirement_id:
        req = db.query(BuyerRequirement).filter(
            BuyerRequirement.id == booking.buyer_requirement_id,
            BuyerRequirement.tenant_id == tenant_id,
        ).first()
        if req and req.contact_id:
            if notify_portal_users_for_contact_or_account(
                db, tenant_id, contact_id=req.contact_id,
                title=title, message=message,
                notification_type=notification_type,
                related_module=related_module,
                related_record_id=related_record_id or booking_id,
            ) > 0:
                return True

    if booking.buyer_email:
        portal_user = db.query(CustomerPortalUser).filter(
            CustomerPortalUser.tenant_id == tenant_id,
            CustomerPortalUser.email == booking.buyer_email.strip().lower(),
            CustomerPortalUser.status == "Active",
        ).first()
        if portal_user:
            return notify_customer(
                db, tenant_id, portal_user.id, title, message,
                notification_type, related_module, related_record_id or booking_id,
            )
    return False
