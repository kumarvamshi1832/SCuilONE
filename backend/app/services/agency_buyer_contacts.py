"""Agency buyer -> tenant Contact -> customer portal, for agency Sale booking requests.

- resolve_buyer_snapshot: the buyer details an agency sends with a booking request, checked so
  that they are complete and are not the agency's own contact details.
- ensure_booking_contact: once the tenant approves, create or reuse the buyer's Contact in the
  tenant and link it to the booking. Safe to call again for the same booking.
- portal_status_for_contacts: the customer portal state of each contact (Not Invited, Invitation
  Sent, Registered, ...), from the existing portal user and invitation records.
- serialize_* / list_*: booking requests as the tenant and the agency each see them.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.agency import Agency, AgencyMember
from app.models.agency_workflow import AgencyLead, AgencySaleBookingRequest
from app.models.booking import Booking
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalInvitation, CustomerPortalUser
from app.models.property import Property

AGENCY_CONTACT_SOURCE = "Agency Collaboration"

PORTAL_NOT_INVITED = "Not Invited"
PORTAL_PENDING = "Invitation Pending"
PORTAL_SENT = "Invitation Sent"
PORTAL_REGISTERED = "Registered"
PORTAL_EXPIRED = "Invitation Expired"
PORTAL_FAILED = "Invitation Failed"
PORTAL_SUSPENDED = "Suspended"


# ------------------------------------------------------------------------------
# Buyer details on the booking request
# ------------------------------------------------------------------------------

def phone_digits(value: str | None) -> str:
    return "".join(ch for ch in (value or "") if ch.isdigit())


def _phone_key(value: str | None) -> str:
    """Last 10 digits: the same mobile written with or without a country code compares equal."""
    return phone_digits(value)[-10:]


def _clean(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def resolve_buyer_snapshot(db: Session, agency_id: UUID, lead: AgencyLead, payload) -> dict:
    """The buyer details to store on a booking request: what the agency typed, else the lead's.

    Name, mobile and email are required. They must not be the agency's own (or a team
    member's) email or mobile, so the company never mistakes the agency for the buyer.
    """
    name = _clean(getattr(payload, "customer_name", None)) or _clean(lead.full_name)
    email = _clean(getattr(payload, "customer_email", None)) or _clean(lead.email)
    phone = _clean(getattr(payload, "customer_phone", None)) or _clean(lead.phone)
    alt_phone = _clean(getattr(payload, "customer_alt_phone", None))
    address = _clean(getattr(payload, "customer_address", None))

    missing = [label for label, value in (("name", name), ("mobile number", phone), ("email", email)) if not value]
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Add the buyer's {', '.join(missing)} before sending the booking request.",
        )
    email = email.lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=422, detail="Enter a valid buyer email address.")
    for label, value in (("mobile number", phone), ("alternative contact number", alt_phone)):
        if value is not None and not 7 <= len(phone_digits(value)) <= 15:
            raise HTTPException(status_code=422, detail=f"Enter a valid buyer {label} (7 to 15 digits).")
    if alt_phone and _phone_key(alt_phone) == _phone_key(phone):
        alt_phone = None

    agency = db.query(Agency).filter(Agency.id == agency_id).first()
    members = db.query(AgencyMember).filter(AgencyMember.agency_id == agency_id).all()
    agency_emails = {(m.email or "").strip().lower() for m in members}
    agency_phones = {_phone_key(m.phone) for m in members if m.phone}
    if agency:
        agency_emails.add((agency.verified_email or "").strip().lower())
        if agency.verified_phone:
            agency_phones.add(_phone_key(agency.verified_phone))
    agency_emails.discard("")
    agency_phones.discard("")
    if email in agency_emails:
        raise HTTPException(
            status_code=422,
            detail="That email belongs to your agency. Enter the buyer's own email address.",
        )
    if _phone_key(phone) in agency_phones:
        raise HTTPException(
            status_code=422,
            detail="That mobile number belongs to your agency. Enter the buyer's own mobile number.",
        )

    return {
        "customer_name": name[:150],
        "customer_email": email,
        "customer_phone": phone,
        "customer_alt_phone": alt_phone,
        "customer_address": address,
    }


# ------------------------------------------------------------------------------
# Tenant Contact for the approved booking
# ------------------------------------------------------------------------------

def _find_contact_by_phone(db: Session, tenant_id: UUID, phone: str | None, email: str | None) -> Contact | None:
    key = _phone_key(phone)
    if len(key) < 7:
        return None
    candidates = (
        db.query(Contact)
        .filter(Contact.tenant_id == tenant_id, Contact.phone.isnot(None), Contact.phone.like(f"%{key[-4:]}"))
        .order_by(Contact.created_at.asc())
        .all()
    )
    for contact in candidates:
        if _phone_key(contact.phone) != key:
            continue
        # Same mobile but a different email is not treated as the same person.
        contact_email = (contact.email or "").strip().lower()
        if contact_email and email and contact_email != email.strip().lower():
            continue
        return contact
    return None


def find_existing_buyer_contact(
    db: Session, tenant_id: UUID, email: str | None, phone: str | None, booking_id: UUID | None = None
) -> Contact | None:
    """Tenant-scoped match: email first, then a contact already made for this booking, then mobile."""
    if email:
        contact = (
            db.query(Contact)
            .filter(Contact.tenant_id == tenant_id, func.lower(Contact.email) == email.strip().lower())
            .order_by(Contact.created_at.asc())
            .first()
        )
        if contact:
            return contact
    if booking_id:
        contact = (
            db.query(Contact)
            .filter(Contact.tenant_id == tenant_id, Contact.custom_fields["booking_id"].astext == str(booking_id))
            .first()
        )
        if contact:
            return contact
    return _find_contact_by_phone(db, tenant_id, phone, email)


def ensure_booking_contact(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    req: AgencySaleBookingRequest,
    booking: Booking,
) -> tuple[Contact, bool]:
    """Create or reuse the buyer's Contact in the tenant and link it to the booking.

    Returns (contact, created). Calling it again for the same booking returns the same contact.
    An existing contact keeps its details: only blank email, mobile and address are filled in.
    """
    if booking.contact_id:
        linked = db.query(Contact).filter(Contact.id == booking.contact_id, Contact.tenant_id == tenant_id).first()
        if linked:
            return linked, False

    agency = db.query(Agency).filter(Agency.id == req.source_agency_id).first()
    agency_name = agency.display_name if agency else None
    contact = find_existing_buyer_contact(db, tenant_id, req.customer_email, req.customer_phone, booking.id)
    created = False

    if contact:
        if not contact.email and req.customer_email:
            contact.email = req.customer_email
        if not contact.phone and req.customer_phone:
            contact.phone = req.customer_phone
        if not contact.address and req.customer_address:
            contact.address = req.customer_address
        fields = dict(contact.custom_fields or {})
        if req.customer_alt_phone and not fields.get("alternate_phone"):
            fields["alternate_phone"] = req.customer_alt_phone
    else:
        contact = Contact(
            tenant_id=tenant_id,
            created_by=user_id,
            full_name=req.customer_name,
            email=req.customer_email,
            phone=req.customer_phone,
            address=req.customer_address,
            source=AGENCY_CONTACT_SOURCE,
            notes=f"Added when the booking request from {agency_name or 'a partner agency'} was approved.",
        )
        fields = {
            "contact_origin": "agency_sourced",
            "source_agency_id": str(req.source_agency_id),
            "source_agency_name": agency_name,
            "agency_connection_id": str(req.agency_connection_id),
            "booking_id": str(booking.id),
        }
        if req.customer_alt_phone:
            fields["alternate_phone"] = req.customer_alt_phone
        created = True

    booking_ids = [str(b) for b in (fields.get("agency_booking_ids") or [])]
    if str(booking.id) not in booking_ids:
        booking_ids.append(str(booking.id))
    fields["agency_booking_ids"] = booking_ids
    contact.custom_fields = fields
    if created:
        db.add(contact)
    db.flush()

    booking.contact_id = contact.id
    if not booking.buyer_address and req.customer_address:
        booking.buyer_address = req.customer_address
    db.flush()
    return contact, created


# ------------------------------------------------------------------------------
# Customer portal status per contact
# ------------------------------------------------------------------------------

def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _parse_iso(value) -> datetime | None:
    if not value:
        return None
    try:
        return _aware(datetime.fromisoformat(str(value)))
    except ValueError:
        return None


def portal_status_for_contacts(db: Session, tenant_id: UUID, contacts: list[Contact]) -> dict[UUID, dict]:
    """contact_id -> {portal_status, contact_status, portal_user_id, invited_at, invitation_expires_at, last_error}."""
    if not contacts:
        return {}
    ids = [c.id for c in contacts]
    users = (
        db.query(CustomerPortalUser)
        .filter(CustomerPortalUser.tenant_id == tenant_id, CustomerPortalUser.contact_id.in_(ids))
        .all()
    )
    by_contact = {u.contact_id: u for u in users}
    latest_invite: dict[UUID, CustomerPortalInvitation] = {}
    if users:
        invites = (
            db.query(CustomerPortalInvitation)
            .filter(
                CustomerPortalInvitation.tenant_id == tenant_id,
                CustomerPortalInvitation.portal_user_id.in_([u.id for u in users]),
            )
            .order_by(CustomerPortalInvitation.created_at.asc())
            .all()
        )
        for inv in invites:
            latest_invite[inv.portal_user_id] = inv

    now = datetime.now(timezone.utc)
    out: dict[UUID, dict] = {}
    for contact in contacts:
        fields = contact.custom_fields or {}
        failed_at = _parse_iso(fields.get("portal_invitation_failed_at"))
        user = by_contact.get(contact.id)
        invite = latest_invite.get(user.id) if user else None
        invited_at = _aware(invite.created_at) if invite else None
        expires_at = _aware(invite.expires_at) if invite else None

        if user is None:
            status = PORTAL_FAILED if failed_at else PORTAL_NOT_INVITED
        elif user.status == "Active":
            status = PORTAL_REGISTERED
        elif user.status == "Suspended":
            status = PORTAL_SUSPENDED
        elif failed_at and (invited_at is None or failed_at > invited_at):
            status = PORTAL_FAILED
        elif invite is None or invite.revoked:
            status = PORTAL_PENDING
        elif expires_at and expires_at < now:
            status = PORTAL_EXPIRED
        else:
            status = PORTAL_SENT

        out[contact.id] = {
            "portal_status": status,
            "contact_status": "Active" if status == PORTAL_REGISTERED else "Pending Invitation",
            "portal_user_id": str(user.id) if user else None,
            "invited_at": invited_at.isoformat() if invited_at else None,
            "invitation_expires_at": expires_at.isoformat() if expires_at else None,
            "last_error": fields.get("portal_invitation_error") if status == PORTAL_FAILED else None,
        }
    return out


def record_portal_invitation_failure(db: Session, contact: Contact, message: str) -> None:
    fields = dict(contact.custom_fields or {})
    fields["portal_invitation_failed_at"] = datetime.now(timezone.utc).isoformat()
    fields["portal_invitation_error"] = message[:300]
    contact.custom_fields = fields


def clear_portal_invitation_failure(contact: Contact) -> None:
    fields = dict(contact.custom_fields or {})
    if "portal_invitation_failed_at" in fields or "portal_invitation_error" in fields:
        fields.pop("portal_invitation_failed_at", None)
        fields.pop("portal_invitation_error", None)
        contact.custom_fields = fields


# ------------------------------------------------------------------------------
# Contact relationships for the Contacts page
# ------------------------------------------------------------------------------

def booking_reference(booking_id) -> str:
    """Booking reference shown to staff and the customer (same format as the customer portal)."""
    return f"BK-{str(booking_id).replace('-', '')[:8].upper()}"


def request_reference(request_id) -> str:
    """Agency booking request reference (before and independent of any booking)."""
    return f"BR-{str(request_id).replace('-', '')[:8].upper()}"


def contact_relationships(db: Session, tenant_id: UUID, contact_ids: list[UUID] | None = None) -> list[dict]:
    """For every contact that has a booking or portal record: agency, bookings, portal status."""
    booking_q = db.query(Booking).filter(Booking.tenant_id == tenant_id, Booking.contact_id.isnot(None))
    if contact_ids is not None:
        booking_q = booking_q.filter(Booking.contact_id.in_(contact_ids))
    bookings = booking_q.order_by(Booking.created_at.desc()).all()

    portal_q = db.query(CustomerPortalUser.contact_id).filter(CustomerPortalUser.tenant_id == tenant_id)
    if contact_ids is not None:
        portal_q = portal_q.filter(CustomerPortalUser.contact_id.in_(contact_ids))
    wanted = {b.contact_id for b in bookings} | {row[0] for row in portal_q.all()}

    agency_q = db.query(Contact).filter(Contact.tenant_id == tenant_id, Contact.source == AGENCY_CONTACT_SOURCE)
    if contact_ids is not None:
        agency_q = agency_q.filter(Contact.id.in_(contact_ids))
    wanted |= {c.id for c in agency_q.all()}
    if not wanted:
        return []

    contacts = db.query(Contact).filter(Contact.tenant_id == tenant_id, Contact.id.in_(list(wanted))).all()
    portal = portal_status_for_contacts(db, tenant_id, contacts)

    prop_ids = {b.property_id for b in bookings}
    props = {
        p.id: p
        for p in (db.query(Property).filter(Property.tenant_id == tenant_id, Property.id.in_(list(prop_ids))).all() if prop_ids else [])
    }
    agency_ids = {b.source_agency_id for b in bookings if b.source_agency_id}
    agencies = {a.id: a for a in (db.query(Agency).filter(Agency.id.in_(list(agency_ids))).all() if agency_ids else [])}
    requests = {
        r.booking_id: r
        for r in (
            db.query(AgencySaleBookingRequest)
            .filter(
                AgencySaleBookingRequest.company_tenant_id == tenant_id,
                AgencySaleBookingRequest.booking_id.in_([b.id for b in bookings]),
            )
            .all()
            if bookings
            else []
        )
    }

    by_contact: dict[UUID, list[Booking]] = {}
    for b in bookings:
        by_contact.setdefault(b.contact_id, []).append(b)

    out = []
    for contact in contacts:
        fields = contact.custom_fields or {}
        rows = []
        for b in by_contact.get(contact.id, []):
            prop = props.get(b.property_id)
            agency = agencies.get(b.source_agency_id) if b.source_agency_id else None
            req = requests.get(b.id)
            rows.append(
                {
                    "booking_id": str(b.id),
                    "booking_reference": booking_reference(b.id),
                    "booking_status": b.status,
                    "request_id": str(req.id) if req else None,
                    "request_status": req.status if req else None,
                    "property_id": str(b.property_id),
                    "property_name": prop.name if prop else None,
                    "property_city": prop.city if prop else None,
                    "agency_id": str(agency.id) if agency else None,
                    "agency_name": agency.display_name if agency else None,
                    "agreed_price": str(b.agreed_price) if b.agreed_price is not None else None,
                    "booking_amount": str(b.booking_amount) if b.booking_amount is not None else None,
                }
            )
        agency_name = next((r["agency_name"] for r in rows if r["agency_name"]), None) or fields.get("source_agency_name")
        out.append(
            {
                "contact_id": str(contact.id),
                "source": contact.source,
                "agency_name": agency_name,
                "alternate_phone": fields.get("alternate_phone"),
                "bookings": rows,
                **portal.get(contact.id, {}),
            }
        )
    return out


# ------------------------------------------------------------------------------
# Booking requests as each side sees them
# ------------------------------------------------------------------------------

def _request_context(db: Session, requests: list[AgencySaleBookingRequest]):
    prop_ids = {r.property_id for r in requests}
    agency_ids = {r.source_agency_id for r in requests}
    booking_ids = {r.booking_id for r in requests if r.booking_id}
    props = {p.id: p for p in (db.query(Property).filter(Property.id.in_(list(prop_ids))).all() if prop_ids else [])}
    agencies = {a.id: a for a in (db.query(Agency).filter(Agency.id.in_(list(agency_ids))).all() if agency_ids else [])}
    bookings = {b.id: b for b in (db.query(Booking).filter(Booking.id.in_(list(booking_ids))).all() if booking_ids else [])}
    return props, agencies, bookings


def _base_request_row(req: AgencySaleBookingRequest, prop, agency, booking) -> dict:
    return {
        "id": str(req.id),
        "request_reference": request_reference(req.id),
        "status": req.status,
        "created_at": req.created_at.isoformat() if req.created_at else None,
        "reviewed_at": req.company_reviewed_at.isoformat() if req.company_reviewed_at else None,
        "agency": {
            "id": str(req.source_agency_id),
            "name": agency.display_name if agency else None,
            "contact_name": agency.primary_contact_name if agency else None,
        },
        "property": {
            "id": str(req.property_id),
            "name": prop.name if prop else None,
            "city": prop.city if prop else None,
            "unit_number": getattr(prop, "unit_number", None) if prop else None,
            "status": prop.status if prop else None,
        },
        "buyer": {
            "name": req.customer_name,
            "email": req.customer_email,
            "phone": req.customer_phone,
            "alternate_phone": req.customer_alt_phone,
            "address": req.customer_address,
        },
        "proposed_price": str(req.proposed_price),
        "booking_amount": str(req.booking_amount),
        "payment_preference": req.payment_preference,
        "hold_expires_at": req.hold_expires_at.isoformat() if req.hold_expires_at else None,
        "agreement_status": req.agreement_status,
        "rejection_reason": req.rejection_reason,
        "booking_id": str(req.booking_id) if req.booking_id else None,
        "booking_reference": booking_reference(req.booking_id) if req.booking_id else None,
        "booking_status": booking.status if booking else None,
        "agreed_price": str(booking.agreed_price) if booking else None,
        "confirmed_booking_amount": str(booking.booking_amount) if booking else None,
    }


def list_company_booking_requests(db: Session, tenant_id: UUID, status: str | None = None) -> list[dict]:
    q = db.query(AgencySaleBookingRequest).filter(AgencySaleBookingRequest.company_tenant_id == tenant_id)
    if status:
        q = q.filter(AgencySaleBookingRequest.status == status)
    requests = q.order_by(AgencySaleBookingRequest.created_at.desc(), AgencySaleBookingRequest.id.desc()).all()
    props, agencies, bookings = _request_context(db, requests)

    contact_ids = {b.contact_id for b in bookings.values() if b.contact_id}
    contacts = (
        db.query(Contact).filter(Contact.tenant_id == tenant_id, Contact.id.in_(list(contact_ids))).all()
        if contact_ids
        else []
    )
    contacts_by_id = {c.id: c for c in contacts}
    portal = portal_status_for_contacts(db, tenant_id, contacts)

    rows = []
    for req in requests:
        booking = bookings.get(req.booking_id) if req.booking_id else None
        row = _base_request_row(req, props.get(req.property_id), agencies.get(req.source_agency_id), booking)
        row["company_notes"] = req.company_notes
        row["agency_notes"] = req.agency_notes
        row["payment_instructions"] = req.payment_instructions
        contact = contacts_by_id.get(booking.contact_id) if booking and booking.contact_id else None
        row["contact"] = (
            {"id": str(contact.id), "name": contact.full_name, **portal.get(contact.id, {})} if contact else None
        )
        rows.append(row)
    return rows


def list_agency_booking_requests(db: Session, agency_id: UUID, status: str | None = None) -> list[dict]:
    """The agency's own requests and the company's decision. No tenant Contact or portal data."""
    q = db.query(AgencySaleBookingRequest).filter(AgencySaleBookingRequest.source_agency_id == agency_id)
    if status:
        q = q.filter(AgencySaleBookingRequest.status == status)
    requests = q.order_by(AgencySaleBookingRequest.created_at.desc(), AgencySaleBookingRequest.id.desc()).all()
    props, agencies, bookings = _request_context(db, requests)
    rows = []
    for req in requests:
        booking = bookings.get(req.booking_id) if req.booking_id else None
        row = _base_request_row(req, props.get(req.property_id), agencies.get(req.source_agency_id), booking)
        row["agency_lead_id"] = str(req.agency_lead_id)
        row["agency_notes"] = req.agency_notes
        row["payment_instructions"] = req.payment_instructions
        rows.append(row)
    return rows
