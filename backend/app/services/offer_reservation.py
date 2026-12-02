from datetime import datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.customer_booking_journey import CustomerBookingRequest
from app.models.property import Property


def reserved_by_this_match(db: Session, tenant_id: UUID, match_id: UUID, prop: Property, now: datetime | None = None) -> bool:
    """True when the property is Reserved only because THIS match's booking request was approved.

    Approving a booking request reserves the property for that customer. The price negotiation that follows is with the
    same customer, so a Reserved property must not block that customer's offer from being accepted. A property reserved
    for anyone else (or by an expired hold) still blocks acceptance.
    """
    if prop.status != "Reserved":
        return False
    now = now or utcnow_naive()
    request = (
        db.query(CustomerBookingRequest.id)
        .filter(
            CustomerBookingRequest.tenant_id == tenant_id,
            CustomerBookingRequest.property_match_id == match_id,
            CustomerBookingRequest.property_id == prop.id,
            CustomerBookingRequest.status == "Approved",
            (CustomerBookingRequest.hold_expires_at.is_(None) | (CustomerBookingRequest.hold_expires_at > now)),
        )
        .first()
    )
    return request is not None
