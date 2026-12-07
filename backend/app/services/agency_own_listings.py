"""Shortlists and site visits on a paid agency's own listings.

A paid Real Estate Agency has its own tenant, so a property in that tenant needs no partner company:
there is no connection, no sharing scope, no company approval and no commission rule. The visit is an
ordinary internal appointment in the agency's CRM, which its own team confirms or reschedules.

Partner listings keep using the connection-based path in ``agency_workflow``.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.permission_utils import require_permission_for
from app.core.timeutils import utcnow_naive
from app.models.agency import Agency, AgencyMember
from app.models.agency_workflow import AgencyLead, AgencyShortlist
from app.models.notification import Notification
from app.models.property import Property
from app.models.property_match import PropertyMatch
from app.models.role import Role
from app.models.site_visit import SiteVisit
from app.models.site_visit_history import SiteVisitHistory
from app.models.user import User
from app.models.user_role import UserRole
from app.services.agency_collaboration import notify_agency
from app.services.audit_service import log_audit
from app.services.real_estate_lifecycle import has_conflicting_property_commitment

OPEN_VISIT_STATUSES = ("Requested", "Scheduled", "Rescheduled")
CONFIRMED_VISIT_STATUSES = ("Scheduled", "Rescheduled")


def assert_agency_own_property(
    db: Session,
    agency_ctx: dict,
    property_id: UUID,
    *,
    required_transaction_type: str | None = None,
) -> tuple[Agency, Property]:
    """The own-listing counterpart of ``assert_agency_property_authorized``."""
    agency = db.query(Agency).filter(Agency.id == agency_ctx["agency_id"]).first()
    if not agency or agency.operating_mode != "paid_tenant" or not agency.tenant_id:
        # An agency without its own workspace can only reach partner listings.
        raise HTTPException(status_code=403, detail="Active company-agency connection is required for this property.")

    prop = db.query(Property).filter(Property.id == property_id, Property.tenant_id == agency.tenant_id).first()
    if not prop:
        # Same answer for "does not exist" and "belongs to another tenant".
        raise HTTPException(status_code=404, detail="Property not found in your agency's own listings.")
    if (prop.status or "").strip().lower() != "available":
        raise HTTPException(status_code=409, detail="This property is no longer available.")
    if required_transaction_type and (
        (prop.listing_type or "").strip().lower() != required_transaction_type.strip().lower()
    ):
        raise HTTPException(status_code=400, detail="This property's listing type does not match the requirement.")
    return agency, prop


def _active_user_id(db: Session, tenant_id: UUID, user_id: UUID | None) -> UUID | None:
    if not user_id:
        return None
    row = db.query(User.id).filter(User.id == user_id, User.tenant_id == tenant_id, User.status == "Active").first()
    return row[0] if row else None


def _tenant_owner_ids(db: Session, tenant_id: UUID) -> list[UUID]:
    rows = (
        db.query(User.id)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .filter(User.tenant_id == tenant_id, User.status == "Active", Role.name == "Tenant Owner")
        .order_by(User.id)
        .all()
    )
    return [row[0] for row in rows]


def _lead_agent_user_id(db: Session, agency_id: UUID, lead: AgencyLead) -> UUID | None:
    """``assigned_actor_id`` holds a staff user id, or an agency member id that may be linked to a user."""
    if not lead.assigned_actor_id:
        return None
    member = (
        db.query(AgencyMember)
        .filter(AgencyMember.id == lead.assigned_actor_id, AgencyMember.agency_id == agency_id)
        .first()
    )
    return member.user_id if member else lead.assigned_actor_id


def _to_utc_naive(value: datetime) -> datetime:
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value


def ensure_property_slot_free(
    db: Session,
    tenant_id: UUID,
    property_id: UUID,
    start: datetime,
    end: datetime,
    *,
    exclude_visit_id: UUID | None = None,
) -> None:
    """Reject a time that overlaps a confirmed visit on the same property, however that visit was booked."""
    query = (
        db.query(SiteVisit.id)
        .outerjoin(PropertyMatch, PropertyMatch.id == SiteVisit.property_match_id)
        .filter(
            SiteVisit.tenant_id == tenant_id,
            or_(SiteVisit.property_id == property_id, PropertyMatch.property_id == property_id),
            SiteVisit.status.in_(CONFIRMED_VISIT_STATUSES),
            SiteVisit.scheduled_start < end,
            SiteVisit.scheduled_end > start,
        )
    )
    if exclude_visit_id:
        query = query.filter(SiteVisit.id != exclude_visit_id)
    if query.first():
        raise HTTPException(status_code=409, detail="This property already has a confirmed site visit during that time.")


def request_own_listing_visit(db: Session, agency_ctx: dict, lead: AgencyLead, payload) -> SiteVisit:
    """Create a visit request in the agency's own CRM. ``lead`` is already verified as this agency's."""
    agency, prop = assert_agency_own_property(db, agency_ctx, payload.property_id)
    tenant_id = agency.tenant_id

    staff_user_id = _active_user_id(db, tenant_id, agency_ctx["actor_id"])
    if staff_user_id:
        # CRM staff keep their CRM permissions: this writes into the tenant's own site visits.
        require_permission_for(db, {"user_id": staff_user_id, "tenant_id": tenant_id}, "site_visit.create")

    start = _to_utc_naive(payload.scheduled_start)
    end = _to_utc_naive(payload.scheduled_end)
    if start <= utcnow_naive():
        raise HTTPException(status_code=400, detail="A site visit must be scheduled for a future date and time.")
    if has_conflicting_property_commitment(db, tenant_id, prop.id):
        raise HTTPException(status_code=409, detail="This property is held by an active booking or agreement.")

    # Serialises two submissions for the same client, so only one open request can be created.
    db.query(AgencyLead.id).filter(AgencyLead.id == lead.id).with_for_update().first()
    duplicate = (
        db.query(SiteVisit.id)
        .filter(
            SiteVisit.tenant_id == tenant_id,
            SiteVisit.source_agency_id == agency.id,
            SiteVisit.agency_lead_id == lead.id,
            SiteVisit.property_id == prop.id,
            SiteVisit.status.in_(OPEN_VISIT_STATUSES),
        )
        .first()
    )
    if duplicate:
        raise HTTPException(status_code=409, detail="A site visit is already requested or booked for this client on this property.")
    ensure_property_slot_free(db, tenant_id, prop.id, start, end)

    owner_ids = _tenant_owner_ids(db, tenant_id)
    candidates = [
        _lead_agent_user_id(db, agency.id, lead),
        prop.assigned_to,
        prop.created_by,
        staff_user_id,
        *owner_ids,
    ]
    assignee = next((uid for uid in (_active_user_id(db, tenant_id, c) for c in candidates) if uid), None)

    visit = SiteVisit(
        tenant_id=tenant_id,
        property_match_id=None,
        property_id=prop.id,
        source_agency_id=agency.id,
        agency_connection_id=None,
        agency_lead_id=lead.id,
        assigned_to=assignee,
        created_by=staff_user_id,
        scheduled_start=start,
        scheduled_end=end,
        status="Requested",
        company_approval_status="Pending",
        customer_name=lead.full_name,
        customer_phone=lead.phone,
        buyer_feedback=payload.notes,
    )
    db.add(visit)
    db.flush()
    db.add(
        SiteVisitHistory(
            tenant_id=tenant_id,
            site_visit_id=visit.id,
            event_type="own_listing_visit_requested",
            before_data=None,
            after_data={"status": visit.status, "scheduled_start": start.isoformat(), "scheduled_end": end.isoformat()},
            reason=f"Site visit requested for client {lead.full_name}.",
            changed_by=staff_user_id,
        )
    )

    recipients = {uid for uid in (assignee, _active_user_id(db, tenant_id, prop.assigned_to), *owner_ids) if uid}
    for user_id in recipients:
        db.add(
            Notification(
                tenant_id=tenant_id,
                recipient_user_id=user_id,
                title=f"Site visit request for {prop.name}"[:200],
                message=(
                    f"{lead.full_name} asked to visit {prop.name} on {start:%d %b %Y at %H:%M} UTC. "
                    "Confirm or reschedule it in Site Visits."
                ),
                related_module="site_visits",
                related_record_id=visit.id,
            )
        )
    log_audit(
        db=db,
        tenant_id=tenant_id,
        user_id=staff_user_id,
        action="CREATE",
        module="site_visits",
        record_id=visit.id,
        description="Requested a site visit on an own listing from the agency portal.",
        after_data={"id": visit.id, "property_id": prop.id, "assigned_to": assignee, "status": visit.status},
    )
    db.flush()
    return visit


def apply_internal_visit_update(db: Session, visit: SiteVisit, changed_status: str | None) -> None:
    """Keep the agency portal in step when the team updates an own-listing visit in the CRM."""
    if not changed_status:
        return
    if changed_status == "Rescheduled":
        visit.company_approval_status = "Rescheduled"
    elif changed_status in ("Scheduled", "Completed"):
        visit.company_approval_status = "Approved"
    elif changed_status == "Cancelled" and visit.company_approval_status == "Pending":
        visit.company_approval_status = "Rejected"
    prop = db.query(Property).filter(Property.id == visit.property_id, Property.tenant_id == visit.tenant_id).first()
    notify_agency(
        db,
        visit.source_agency_id,
        "own_site_visit_updated",
        f"Site visit updated: {prop.name if prop else 'own listing'}"[:200],
        f"The site visit for {visit.customer_name or 'your client'} is now {changed_status}.",
        property_id=visit.property_id,
    )


def list_agency_shortlists(db: Session, agency_id: UUID, requirement_id: UUID | None = None) -> list[dict]:
    query = db.query(AgencyShortlist).filter(AgencyShortlist.agency_id == agency_id, AgencyShortlist.status != "Removed")
    if requirement_id:
        query = query.filter(AgencyShortlist.agency_requirement_id == requirement_id)
    return [
        {
            "id": str(row.id),
            "agency_requirement_id": str(row.agency_requirement_id),
            "agency_lead_id": str(row.agency_lead_id),
            "property_id": str(row.property_id),
            "connection_id": str(row.connection_id) if row.connection_id else None,
            "source_type": "connected_company" if row.connection_id else "own_agency",
            "status": row.status,
            "created_at": row.created_at,
        }
        for row in query.order_by(AgencyShortlist.created_at.desc()).limit(1000).all()
    ]


def _as_utc(value: datetime | None) -> str | None:
    return f"{value.isoformat()}Z" if value else None


def list_own_listing_visits(db: Session, agency_ctx: dict) -> list[dict]:
    """The agency's visit requests on its own listings, with the status its team has given them."""
    agency = db.query(Agency).filter(Agency.id == agency_ctx["agency_id"]).first()
    if not agency or not agency.tenant_id:
        return []
    rows = (
        db.query(SiteVisit, Property, AgencyLead.full_name, User.full_name)
        .join(Property, (Property.id == SiteVisit.property_id) & (Property.tenant_id == SiteVisit.tenant_id))
        .outerjoin(AgencyLead, (AgencyLead.id == SiteVisit.agency_lead_id) & (AgencyLead.agency_id == agency.id))
        .outerjoin(User, (User.id == SiteVisit.assigned_to) & (User.tenant_id == SiteVisit.tenant_id))
        .filter(
            SiteVisit.tenant_id == agency.tenant_id,
            SiteVisit.source_agency_id == agency.id,
            SiteVisit.agency_connection_id.is_(None),
            SiteVisit.property_match_id.is_(None),
        )
        .order_by(SiteVisit.created_at.desc())
        .limit(500)
        .all()
    )
    return [
        {
            "id": str(visit.id),
            "property_id": str(prop.id),
            "property_name": prop.name,
            "property_location": ", ".join(part for part in (prop.address, prop.city) if part),
            "company_name": agency.display_name or agency.legal_name,
            "agency_lead_id": str(visit.agency_lead_id) if visit.agency_lead_id else None,
            "lead_name": lead_name or visit.customer_name,
            "scheduled_start": _as_utc(visit.scheduled_start),
            "scheduled_end": _as_utc(visit.scheduled_end),
            "status": visit.status,
            "company_approval_status": visit.company_approval_status,
            "assigned_to_name": assignee_name,
            "visit_instructions": visit.visit_instructions,
            "cancellation_reason": visit.cancellation_reason,
            "agency_feedback": visit.agency_feedback,
            "interest_level": visit.interest_level,
            "updated_at": _as_utc(visit.updated_at),
        }
        for visit, prop, lead_name, assignee_name in rows
    ]
