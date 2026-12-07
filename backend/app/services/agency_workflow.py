
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.agency import (
    Agency,
    AgencyMember,
    AgencyPropertyAccess,
    CompanyAgencyConnection,
)
from app.models.agency_workflow import (
    AgencyLead,
    AgencyRequirement,
    AgencySaleBookingRequest,
    AgencyShortlist,
)
from app.models.booking import Booking
from app.models.customer_portal_lifecycle import CustomerPropertyServiceRequest, PropertyHandover
from app.models.notification import Notification
from app.models.payment import Payment
from app.models.payment_plan import PaymentPlan, PaymentPlanInstallment
from app.models.property import Property
from app.models.property_offer import PropertyOffer
from app.models.site_visit import SiteVisit
from app.models.site_visit_history import SiteVisitHistory
from app.models.tenant import Tenant
from app.models.user import User
from app.services.agency_own_listings import assert_agency_own_property, request_own_listing_visit
from app.services.agency_collaboration import (
    broadcast_property_availability_change,
    list_agency_authorized_properties,
    notify_agency,
)
from app.services.audit_service import log_audit
from app.services.real_estate_lifecycle import (
    has_conflicting_property_commitment,
    sale_booking_net_verified,
)
from app.core.timeutils import utcnow_naive


def _utc_now() -> datetime:
    return utcnow_naive()


def _notify_company_users(db: Session, company_tenant_id: UUID, title: str, message: str, module: str, record_id: UUID) -> None:
    users = db.query(User.id).filter(User.tenant_id == company_tenant_id, User.status == "Active").limit(10).all()
    for (uid,) in users:
        db.add(
            Notification(
                tenant_id=company_tenant_id,
                recipient_user_id=uid,
                title=title,
                message=message,
                related_module=module,
                related_record_id=record_id,
            )
        )


def assert_agency_property_authorized(
    db: Session,
    agency_id: UUID,
    connection_id: UUID,
    property_id: UUID,
    *,
    required_transaction_type: str | None = None,
) -> tuple[CompanyAgencyConnection, Property]:
    """Central authorization guard verifying an agency has Active access to a company's central Property."""
    conn = (
        db.query(CompanyAgencyConnection)
        .filter(
            CompanyAgencyConnection.id == connection_id,
            CompanyAgencyConnection.agency_id == agency_id,
        )
        .first()
    )
    if not conn or conn.status != "Active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active company-agency connection is required for this property.",
        )

    prop = (
        db.query(Property)
        .filter(Property.id == property_id, Property.tenant_id == conn.company_tenant_id)
        .first()
    )
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Authorized property not found.")

    tx_type = (required_transaction_type or prop.listing_type or "").strip().lower()
    if tx_type == "sale" and not conn.can_sale:
        raise HTTPException(status_code=403, detail="Your connection does not include Sale permission.")
    if tx_type == "rent" and not conn.can_rent:
        raise HTTPException(status_code=403, detail="Your connection does not include Rent permission.")
    if tx_type == "lease" and not conn.can_lease:
        raise HTTPException(status_code=403, detail="Your connection does not include Lease permission.")

    grant = (
        db.query(AgencyPropertyAccess)
        .filter(AgencyPropertyAccess.connection_id == conn.id, AgencyPropertyAccess.property_id == prop.id)
        .first()
    )
    if conn.sharing_scope == "selected_properties":
        if not grant or grant.access_status != "Active":
            raise HTTPException(status_code=403, detail="This property is not shared under your connection.")
    else:
        if grant and grant.access_status == "Revoked":
            raise HTTPException(status_code=403, detail="Access to this property has been revoked by the company.")

    return conn, prop


# ==============================================================================
# PHASE 5: AGENCY & COMPANY DASHBOARDS + TEAM CAP
# ==============================================================================

def add_agency_team_member(db: Session, agency_ctx: dict, payload) -> AgencyMember:
    agency = db.query(Agency).filter(Agency.id == agency_ctx["agency_id"]).with_for_update().first()
    if not agency:
        raise HTTPException(status_code=404, detail="Agency not found.")
    if agency_ctx.get("role") != "agency_owner":
        raise HTTPException(status_code=403, detail="Only agency owners can add team members.")

    active_count = (
        db.query(AgencyMember)
        .filter(AgencyMember.agency_id == agency.id, AgencyMember.status == "Active")
        .count()
    )
    if agency.operating_mode == "free_external" and active_count >= agency.max_free_team_members:
        raise HTTPException(
            status_code=403,
            detail=f"Free external agencies are limited to {agency.max_free_team_members} active team members. Upgrade to a paid subscription for unlimited team management.",
        )

    email = payload.email.strip().lower()
    dup = (
        db.query(AgencyMember)
        .filter(AgencyMember.agency_id == agency.id, func.lower(AgencyMember.email) == email)
        .first()
    )
    if dup:
        raise HTTPException(status_code=409, detail="A member with this email already exists in your agency.")

    member = AgencyMember(
        agency_id=agency.id,
        full_name=payload.full_name.strip(),
        email=email,
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        role=payload.role,
        status="Active",
    )
    db.add(member)
    db.flush()
    return member


def get_agency_dashboard_summary(db: Session, agency_ctx: dict) -> dict:
    agency_id = agency_ctx["agency_id"]
    conns = db.query(CompanyAgencyConnection).filter(CompanyAgencyConnection.agency_id == agency_id).all()
    shared_props = list_agency_authorized_properties(db, agency_id)
    leads_count = db.query(AgencyLead).filter(AgencyLead.agency_id == agency_id).count()
    reqs_count = db.query(AgencyRequirement).filter(AgencyRequirement.agency_id == agency_id, AgencyRequirement.status == "Active").count()
    shortlists_count = db.query(AgencyShortlist).filter(AgencyShortlist.agency_id == agency_id, AgencyShortlist.status != "Removed").count()
    visits_count = db.query(SiteVisit).filter(SiteVisit.source_agency_id == agency_id).count()
    offers_count = db.query(PropertyOffer).filter(PropertyOffer.source_agency_id == agency_id).count()
    booking_reqs_count = db.query(AgencySaleBookingRequest).filter(AgencySaleBookingRequest.source_agency_id == agency_id).count()
    bookings_count = db.query(Booking).filter(Booking.source_agency_id == agency_id).count()
    members_count = db.query(AgencyMember).filter(AgencyMember.agency_id == agency_id, AgencyMember.status == "Active").count()

    return {
        "agency_id": str(agency_id),
        "operating_mode": agency_ctx["operating_mode"],
        "can_manage_independent_crm": agency_ctx["operating_mode"] == "paid_tenant",
        "connections": {
            "total": len(conns),
            "active": sum(1 for c in conns if c.status == "Active"),
            "pending": sum(1 for c in conns if c.status in ("Sent", "Pending", "Counterproposed", "Agreement Pending")),
            "suspended": sum(1 for c in conns if c.status == "Suspended"),
            "terminated": sum(1 for c in conns if c.status == "Terminated"),
        },
        "authorized_inventory_count": len(shared_props),
        "pipeline": {
            "leads": leads_count,
            "active_requirements": reqs_count,
            "shortlists": shortlists_count,
            "site_visits": visits_count,
            "offers": offers_count,
            "sale_booking_requests": booking_reqs_count,
            "confirmed_or_pending_bookings": bookings_count,
        },
        "team_members_active": members_count,
    }


def _grouped_counts(db: Session, column, *filters) -> dict[str, int]:
    """{status: row count} for one tenant-scoped query, computed in the database."""
    rows = db.query(column, func.count()).filter(*filters).group_by(column).all()
    return {str(key): int(count) for key, count in rows}


def get_company_dashboard_summary(db: Session, company_tenant_id: UUID) -> dict:
    """Metrics behind the Agency Collaboration overview cards (all scoped to one company tenant).

    - inventory: this company's properties by their current status.
    - agencies: connections by status. At most one live connection exists per agency (partial unique
      index), so an agency is never counted twice among active/pending/suspended.
    - operations_queue: what is waiting on the company's decision, agency-originated only:
        * site visits an agency requested and the company has not yet answered (not cancelled);
        * offers an agency submitted that are still Pending (the company's own counter-offers, which
          wait on the agency, are not counted);
        * agency sale booking requests still in Requested;
        * payments on agency-sourced bookings awaiting verification.
    """
    prop_counts = _grouped_counts(db, Property.status, Property.tenant_id == company_tenant_id)
    conn_counts = _grouped_counts(
        db, CompanyAgencyConnection.status, CompanyAgencyConnection.company_tenant_id == company_tenant_id
    )
    booking_row = (
        db.query(
            func.count(Booking.id),
            func.count(Booking.source_agency_id),
        )
        .filter(Booking.tenant_id == company_tenant_id)
        .one()
    )
    bookings_total, bookings_agency = int(booking_row[0] or 0), int(booking_row[1] or 0)

    pending_visits = (
        db.query(SiteVisit)
        .filter(
            SiteVisit.tenant_id == company_tenant_id,
            SiteVisit.source_agency_id.isnot(None),
            SiteVisit.company_approval_status == "Pending",
            SiteVisit.status != "Cancelled",
        )
        .count()
    )
    pending_offers = (
        db.query(PropertyOffer)
        .filter(
            PropertyOffer.tenant_id == company_tenant_id,
            PropertyOffer.status == "Pending",
            PropertyOffer.submitted_by_side == "agency",
        )
        .count()
    )
    pending_agency_reqs = (
        db.query(AgencySaleBookingRequest)
        .filter(AgencySaleBookingRequest.company_tenant_id == company_tenant_id, AgencySaleBookingRequest.status == "Requested")
        .count()
    )
    pending_payments = (
        db.query(Payment)
        .join(Booking, Booking.id == Payment.booking_id)
        .filter(
            Payment.tenant_id == company_tenant_id,
            Booking.tenant_id == company_tenant_id,
            Booking.source_agency_id.isnot(None),
            Payment.status.in_(("Pending", "Under Verification")),
        )
        .count()
    )
    open_support = (
        db.query(CustomerPropertyServiceRequest)
        .filter(
            CustomerPropertyServiceRequest.tenant_id == company_tenant_id,
            CustomerPropertyServiceRequest.responsible_entity_type == "company",
            CustomerPropertyServiceRequest.status.in_(("Open", "In Progress")),
        )
        .count()
    )
    pending_connection_statuses = ("Sent", "Pending", "Counterproposed", "Agreement Pending")
    return {
        "company_tenant_id": str(company_tenant_id),
        "inventory": {
            "total": sum(prop_counts.values()),
            "available": prop_counts.get("Available", 0),
            "reserved": prop_counts.get("Reserved", 0),
            "booked": prop_counts.get("Booked", 0),
            "sold": prop_counts.get("Sold", 0),
            "booked_or_sold": prop_counts.get("Booked", 0) + prop_counts.get("Sold", 0),
            "rented_or_leased": prop_counts.get("Rented", 0) + prop_counts.get("Leased", 0),
        },
        "agencies": {
            "active": conn_counts.get("Active", 0),
            "pending": sum(conn_counts.get(k, 0) for k in pending_connection_statuses),
            "suspended": conn_counts.get("Suspended", 0),
            "terminated": conn_counts.get("Terminated", 0),
        },
        "bookings": {
            "total": bookings_total,
            "direct": bookings_total - bookings_agency,
            "agency_sourced": bookings_agency,
        },
        "operations_queue": {
            "pending_site_visit_approvals": pending_visits,
            "pending_offers": pending_offers,
            "pending_agency_booking_requests": pending_agency_reqs,
            "pending_payment_verifications": pending_payments,
            "open_company_support_requests": open_support,
        },
    }


# ==============================================================================
# PHASE 6: PRIVATE AGENCY LEADS, REQUIREMENTS, CROSS-COMPANY MATCHING & SHORTLISTS
# ==============================================================================

def serialize_agency_requirement(req: AgencyRequirement, lead_name: str | None = None) -> dict:
    return {
        "id": str(req.id),
        "agency_id": str(req.agency_id),
        "agency_lead_id": str(req.agency_lead_id),
        "lead_name": lead_name,
        "transaction_type": req.transaction_type,
        "property_type": req.property_type,
        "city": req.city,
        "preferred_locality": req.preferred_locality,
        "bedrooms": req.bedrooms,
        "min_budget": str(req.min_budget) if req.min_budget is not None else None,
        "max_budget": str(req.max_budget) if req.max_budget is not None else None,
        "min_area": str(req.min_area) if req.min_area is not None else None,
        "max_area": str(req.max_area) if req.max_area is not None else None,
        "preferred_amenities": req.preferred_amenities or [],
        "lease_duration_months": req.lease_duration_months,
        "lock_in_months": req.lock_in_months,
        "revision_number": req.revision_number,
        "status": req.status,
        "notes": req.notes,
        "created_at": req.created_at.isoformat() if req.created_at else None,
        "updated_at": req.updated_at.isoformat() if req.updated_at else None,
    }


def serialize_agency_lead(
    lead: AgencyLead,
    requirements: list[AgencyRequirement] | None = None,
    shortlists_count: int = 0,
) -> dict:
    req_list = requirements or []
    serialized_reqs = [serialize_agency_requirement(r, lead.full_name) for r in req_list]
    return {
        "id": str(lead.id),
        "agency_id": str(lead.agency_id),
        "full_name": lead.full_name,
        "email": lead.email,
        "phone": lead.phone,
        "source": lead.source,
        "status": lead.status,
        "notes": lead.notes,
        "customer_consent_given": lead.customer_consent_given_at is not None,
        "customer_consent_given_at": (
            lead.customer_consent_given_at.isoformat() if lead.customer_consent_given_at else None
        ),
        "requirements_count": len(serialized_reqs),
        "shortlists_count": shortlists_count,
        "requirements": serialized_reqs,
        "created_at": lead.created_at.isoformat() if lead.created_at else None,
        "updated_at": lead.updated_at.isoformat() if lead.updated_at else None,
    }


def list_agency_leads_with_requirements(db: Session, agency_id: UUID) -> list[dict]:
    leads = (
        db.query(AgencyLead)
        .filter(AgencyLead.agency_id == agency_id)
        .order_by(AgencyLead.created_at.desc())
        .all()
    )
    if not leads:
        return []

    lead_ids = [lead.id for lead in leads]
    reqs = (
        db.query(AgencyRequirement)
        .filter(
            AgencyRequirement.agency_id == agency_id,
            AgencyRequirement.agency_lead_id.in_(lead_ids),
        )
        .order_by(AgencyRequirement.created_at.desc())
        .all()
    )
    reqs_by_lead: dict[UUID, list[AgencyRequirement]] = {}
    for req in reqs:
        reqs_by_lead.setdefault(req.agency_lead_id, []).append(req)

    shortlist_rows = (
        db.query(AgencyShortlist.agency_lead_id)
        .filter(
            AgencyShortlist.agency_id == agency_id,
            AgencyShortlist.agency_lead_id.in_(lead_ids),
            AgencyShortlist.status != "Removed",
        )
        .all()
    )
    shortlists_by_lead: dict[UUID, int] = {}
    for (lid,) in shortlist_rows:
        shortlists_by_lead[lid] = shortlists_by_lead.get(lid, 0) + 1

    return [
        serialize_agency_lead(
            lead,
            reqs_by_lead.get(lead.id, []),
            shortlists_by_lead.get(lead.id, 0),
        )
        for lead in leads
    ]


def create_agency_lead(db: Session, agency_ctx: dict, payload) -> AgencyLead:
    now = _utc_now()
    lead = AgencyLead(
        agency_id=agency_ctx["agency_id"],
        assigned_actor_id=agency_ctx["actor_id"],
        full_name=payload.full_name.strip(),
        email=payload.email.strip().lower() if payload.email else None,
        phone=payload.phone.strip() if payload.phone else None,
        source=payload.source,
        status="Qualified" if payload.customer_consent_given else "New",
        notes=payload.notes.strip() if payload.notes else None,
        customer_consent_given_at=now if payload.customer_consent_given else None,
    )
    db.add(lead)
    db.flush()
    return lead


def update_agency_lead(db: Session, agency_id: UUID, lead_id: UUID, payload) -> AgencyLead:
    lead = (
        db.query(AgencyLead)
        .filter(AgencyLead.id == lead_id, AgencyLead.agency_id == agency_id)
        .first()
    )
    if not lead:
        raise HTTPException(status_code=404, detail="Agency lead not found.")

    if payload.full_name is not None:
        lead.full_name = payload.full_name.strip()
    if payload.email is not None:
        lead.email = payload.email.strip().lower() if payload.email else None
    if payload.phone is not None:
        lead.phone = payload.phone.strip() if payload.phone else None
    if payload.source is not None:
        lead.source = payload.source
    if payload.status is not None:
        lead.status = payload.status
    if payload.notes is not None:
        lead.notes = payload.notes.strip() if payload.notes else None
    if payload.customer_consent_given is True and lead.customer_consent_given_at is None:
        lead.customer_consent_given_at = _utc_now()
    elif payload.customer_consent_given is False:
        lead.customer_consent_given_at = None

    db.flush()
    return lead


def delete_agency_lead(db: Session, agency_id: UUID, lead_id: UUID) -> None:
    lead = (
        db.query(AgencyLead)
        .filter(AgencyLead.id == lead_id, AgencyLead.agency_id == agency_id)
        .first()
    )
    if not lead:
        raise HTTPException(status_code=404, detail="Agency lead not found.")

    # agency_sale_booking_requests.agency_lead_id is ON DELETE CASCADE at the database level. Those rows are owned by
    # the company (approvals, holds, signed agreements, payment evidence), so they must never be removed as a side
    # effect of an agency deleting its private lead.
    has_booking_requests = (
        db.query(AgencySaleBookingRequest.id)
        .filter(AgencySaleBookingRequest.agency_lead_id == lead.id)
        .first()
        is not None
    )
    if has_booking_requests:
        raise HTTPException(
            status_code=409,
            detail=(
                "This lead has linked sale booking requests and cannot be deleted. "
                "Booking records are retained for the company; close or mark the lead as Closed/Lost instead."
            ),
        )

    db.delete(lead)
    db.flush()


def list_agency_requirements(db: Session, agency_id: UUID, agency_lead_id: UUID | None = None) -> list[dict]:
    req_q = db.query(AgencyRequirement).filter(AgencyRequirement.agency_id == agency_id)
    if agency_lead_id is not None:
        req_q = req_q.filter(AgencyRequirement.agency_lead_id == agency_lead_id)
    reqs = req_q.order_by(AgencyRequirement.created_at.desc()).all()
    if not reqs:
        return []

    lead_ids = list({r.agency_lead_id for r in reqs})
    lead_names = {
        lid: name
        for lid, name in db.query(AgencyLead.id, AgencyLead.full_name)
        .filter(AgencyLead.agency_id == agency_id, AgencyLead.id.in_(lead_ids))
        .all()
    }
    return [serialize_agency_requirement(r, lead_names.get(r.agency_lead_id)) for r in reqs]


def create_agency_requirement(db: Session, agency_ctx: dict, payload) -> AgencyRequirement:
    lead = (
        db.query(AgencyLead)
        .filter(AgencyLead.id == payload.agency_lead_id, AgencyLead.agency_id == agency_ctx["agency_id"])
        .first()
    )
    if not lead:
        raise HTTPException(status_code=404, detail="Agency lead not found.")
    req = AgencyRequirement(
        agency_id=agency_ctx["agency_id"],
        agency_lead_id=lead.id,
        transaction_type=payload.transaction_type,
        property_type=payload.property_type,
        city=payload.city.strip() if payload.city else None,
        preferred_locality=payload.preferred_locality.strip() if payload.preferred_locality else None,
        bedrooms=payload.bedrooms,
        min_budget=payload.min_budget,
        max_budget=payload.max_budget,
        min_area=payload.min_area,
        max_area=payload.max_area,
        preferred_amenities=payload.preferred_amenities,
        lease_duration_months=payload.lease_duration_months,
        lock_in_months=payload.lock_in_months,
        revision_number=1,
        revision_history=[{"revision": 1, "created_at": _utc_now().isoformat(), "transaction_type": payload.transaction_type}],
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(req)
    db.flush()
    return req


def update_agency_requirement(db: Session, agency_id: UUID, requirement_id: UUID, payload) -> AgencyRequirement:
    req = (
        db.query(AgencyRequirement)
        .filter(AgencyRequirement.id == requirement_id, AgencyRequirement.agency_id == agency_id)
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Agency requirement not found.")

    update_data = payload.model_dump(exclude_unset=True)

    # NOT NULL columns: an explicit null must be rejected (an omitted field simply keeps its current value).
    for required_field in ("transaction_type", "status"):
        if required_field in update_data and update_data[required_field] is None:
            raise HTTPException(status_code=422, detail=f"{required_field} cannot be null.")

    new_min_budget = update_data.get("min_budget", req.min_budget)
    new_max_budget = update_data.get("max_budget", req.max_budget)
    if new_min_budget is not None and new_max_budget is not None and new_min_budget > new_max_budget:
        raise HTTPException(status_code=422, detail="min_budget cannot exceed max_budget.")

    new_min_area = update_data.get("min_area", req.min_area)
    new_max_area = update_data.get("max_area", req.max_area)
    if new_min_area is not None and new_max_area is not None and new_min_area > new_max_area:
        raise HTTPException(status_code=422, detail="min_area cannot exceed max_area.")

    for field, value in update_data.items():
        if isinstance(value, str) and field in ("city", "preferred_locality", "notes"):
            value = value.strip() or None
        setattr(req, field, value)

    req.revision_number = (req.revision_number or 1) + 1
    history = list(req.revision_history or [])
    history.append(
        {
            "revision": req.revision_number,
            "updated_at": _utc_now().isoformat(),
            "transaction_type": req.transaction_type,
            "status": req.status,
        }
    )
    req.revision_history = history
    db.flush()
    return req


def delete_agency_requirement(db: Session, agency_id: UUID, requirement_id: UUID) -> None:
    req = (
        db.query(AgencyRequirement)
        .filter(AgencyRequirement.id == requirement_id, AgencyRequirement.agency_id == agency_id)
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Agency requirement not found.")
    db.delete(req)
    db.flush()


def _normalize_text(value: str | None) -> str:
    return (value or "").strip().lower()


def match_agency_requirement_across_companies(db: Session, agency_id: UUID, requirement_id: UUID) -> list[dict]:
    req = (
        db.query(AgencyRequirement)
        .filter(AgencyRequirement.id == requirement_id, AgencyRequirement.agency_id == agency_id)
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Agency requirement not found.")

    candidates = list_agency_authorized_properties(
        db=db,
        agency_id=agency_id,
        listing_type=req.transaction_type,
        status_filter="Available",
    )
    for item in candidates:
        item.setdefault("source_type", "connected_company")
        item.setdefault("source_agency", item.get("source_company_name") or item.get("company_name") or "")

    # For paid agency tenants, also include available properties owned by their own tenant workspace
    agency = db.query(Agency).filter(Agency.id == agency_id).first()
    if agency and agency.operating_mode == "paid_tenant" and agency.tenant_id:
        existing_prop_ids = {item["property_id"] for item in candidates}
        own_props = (
            db.query(Property)
            .filter(
                Property.tenant_id == agency.tenant_id,
                func.lower(Property.listing_type) == req.transaction_type.strip().lower(),
                func.lower(Property.status) == "available",
            )
            .order_by(Property.created_at.desc())
            .all()
        )
        own_name = agency.display_name or agency.legal_name or "Own Agency Inventory"
        for prop in own_props:
            if str(prop.id) in existing_prop_ids:
                continue
            candidates.append(
                {
                    "property_id": str(prop.id),
                    "connection_id": None,
                    "source_company_tenant_id": str(agency.tenant_id),
                    "company_tenant_id": str(agency.tenant_id),
                    "source_company_name": own_name,
                    "company_name": own_name,
                    "source_agency": own_name,
                    "source_type": "own_agency",
                    "name": prop.name,
                    "property_name": prop.name,
                    "unit_number": prop.unit_number,
                    "property_type": prop.property_type,
                    "listing_type": prop.listing_type,
                    "status": prop.status,
                    "price": str(prop.price) if prop.price is not None else None,
                    "currency": prop.currency or "INR",
                    "security_deposit": str(prop.security_deposit) if prop.security_deposit is not None else None,
                    "address": prop.address,
                    "city": prop.city,
                    "state": prop.state,
                    "bedrooms": prop.bedrooms,
                    "area": str(prop.area) if prop.area is not None else None,
                    "area_unit": prop.area_unit,
                    "area_sqft": str(prop.area) if prop.area is not None else None,
                }
            )

    req_city = _normalize_text(req.city)
    req_locality = _normalize_text(req.preferred_locality)
    req_type = _normalize_text(req.property_type)

    matched: list[dict] = []
    for item in candidates:
        reasons: list[str] = [f"Transaction: {req.transaction_type}"]
        score = 35

        # City / Location filtering & scoring
        prop_city = _normalize_text(item.get("city"))
        prop_addr = _normalize_text(item.get("address"))
        prop_name_norm = _normalize_text(item.get("name"))
        if req_city:
            if req_city != prop_city and req_city not in prop_city and req_city not in prop_addr:
                continue
            score += 20
            reasons.append(f"City: {item.get('city')}")

        if req_locality:
            if req_locality in prop_addr or req_locality in prop_city or req_locality in prop_name_norm:
                score += 10
                reasons.append(f"Location: {req.preferred_locality}")
            elif not req_city:
                # When only preferred locality/location was specified without city, enforce substring match
                continue

        # Property type matching
        prop_type_norm = _normalize_text(item.get("property_type"))
        if req_type:
            is_type_match = (
                prop_type_norm == req_type
                or ("commercial" in req_type and "commercial" in prop_type_norm)
            )
            if not is_type_match:
                continue
            score += 15
            reasons.append(f"Type: {item.get('property_type')}")

        # BHK / Bedrooms matching
        if req.bedrooms is not None:
            if item.get("bedrooms") is None:
                continue
            if int(item["bedrooms"]) != req.bedrooms:
                continue
            score += 10
            reasons.append(f"{req.bedrooms} BHK")

        # Budget range check
        price = Decimal(item["price"]) if item.get("price") is not None else None
        if price is not None:
            if req.min_budget is not None and price < req.min_budget:
                continue
            if req.max_budget is not None and price > req.max_budget:
                continue
            if req.min_budget is not None or req.max_budget is not None:
                score += 10
                reasons.append("Within Budget")

        # Area check (sq ft)
        area_val = Decimal(item["area"]) if item.get("area") is not None else None
        if area_val is not None:
            if req.min_area is not None and area_val < req.min_area:
                continue
            if req.max_area is not None and area_val > req.max_area:
                continue
            if req.min_area is not None or req.max_area is not None:
                reasons.append(f"Area: {item['area']} {item.get('area_unit') or 'sqft'}")

        clamped_score = min(100, score)
        match_status = (
            "Exact Match"
            if clamped_score >= 85
            else "Strong Match"
            if clamped_score >= 65
            else "Match"
        )
        matched.append(
            {
                **item,
                "match_score": clamped_score,
                "match_status": match_status,
                "match_reasons": reasons,
            }
        )

    matched.sort(key=lambda row: row.get("match_score", 0), reverse=True)
    return matched


def add_agency_shortlist(db: Session, agency_ctx: dict, payload) -> AgencyShortlist:
    agency_id = agency_ctx["agency_id"]
    req = (
        db.query(AgencyRequirement)
        .filter(AgencyRequirement.id == payload.agency_requirement_id, AgencyRequirement.agency_id == agency_id)
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Agency requirement not found.")
    if payload.connection_id is None:
        _, prop = assert_agency_own_property(
            db, agency_ctx, payload.property_id, required_transaction_type=req.transaction_type
        )
        connection_id, company_tenant_id = None, prop.tenant_id
    else:
        conn, prop = assert_agency_property_authorized(
            db, agency_id, payload.connection_id, payload.property_id, required_transaction_type=req.transaction_type
        )
        connection_id, company_tenant_id = conn.id, conn.company_tenant_id
    existing = (
        db.query(AgencyShortlist)
        .filter(AgencyShortlist.agency_requirement_id == req.id, AgencyShortlist.property_id == prop.id)
        .first()
    )
    if existing:
        existing.status = "Shortlisted"
        existing.notes = payload.notes
        db.flush()
        return existing

    row = AgencyShortlist(
        agency_id=agency_id,
        agency_lead_id=req.agency_lead_id,
        agency_requirement_id=req.id,
        connection_id=connection_id,
        company_tenant_id=company_tenant_id,
        property_id=prop.id,
        status="Shortlisted",
        notes=payload.notes,
    )
    db.add(row)
    db.flush()
    return row


# ==============================================================================
# PHASE 7: MULTI-PARTY SITE VISITS & COMPANY-CONTROLLED OFFERS
# ==============================================================================

def agency_request_site_visit(db: Session, agency_ctx: dict, payload) -> SiteVisit:
    agency_id = agency_ctx["agency_id"]
    lead = (
        db.query(AgencyLead)
        .filter(AgencyLead.id == payload.agency_lead_id, AgencyLead.agency_id == agency_id)
        .first()
    )
    if not lead:
        raise HTTPException(status_code=404, detail="Agency lead not found.")
    if payload.connection_id is None:
        return request_own_listing_visit(db, agency_ctx, lead, payload)
    conn, prop = assert_agency_property_authorized(db, agency_id, payload.connection_id, payload.property_id)

    visit = SiteVisit(
        tenant_id=conn.company_tenant_id,
        property_match_id=None,
        property_id=prop.id,
        source_agency_id=agency_id,
        agency_connection_id=conn.id,
        agency_lead_id=lead.id,
        scheduled_start=payload.scheduled_start,
        scheduled_end=payload.scheduled_end,
        status="Scheduled",
        company_approval_status="Pending",
        customer_name=lead.full_name,
        customer_phone=lead.phone,
        buyer_feedback=payload.notes,
    )
    db.add(visit)
    db.flush()
    db.add(
        SiteVisitHistory(
            tenant_id=conn.company_tenant_id,
            site_visit_id=visit.id,
            event_type="agency_visit_requested",
            before_data=None,
            after_data={"status": "Scheduled", "scheduled_start": payload.scheduled_start.isoformat(), "scheduled_end": payload.scheduled_end.isoformat()},
            reason=f"Agency {agency_id} requested site visit for customer {lead.full_name}.",
        )
    )
    _notify_company_users(
        db,
        conn.company_tenant_id,
        f"Site visit request for {prop.name}",
        f"Agency requested a site visit for {lead.full_name} on {payload.scheduled_start.isoformat()}.",
        "site_visits",
        visit.id,
    )
    db.flush()
    return visit


def company_decide_site_visit(db: Session, company_tenant_id: UUID, user_id: UUID, visit_id: UUID, payload) -> SiteVisit:
    visit = (
        db.query(SiteVisit)
        .filter(SiteVisit.id == visit_id, SiteVisit.tenant_id == company_tenant_id)
        .with_for_update()
        .first()
    )
    if not visit:
        raise HTTPException(status_code=404, detail="Site visit not found.")

    old_status = visit.company_approval_status
    if payload.decision == "Approve":
        visit.company_approval_status = "Approved"
        visit.assigned_to = payload.assigned_to or user_id
        visit.visit_instructions = payload.visit_instructions
    elif payload.decision == "Reschedule":
        if not payload.scheduled_start or not payload.scheduled_end:
            raise HTTPException(status_code=422, detail="Provide scheduled_start and scheduled_end to reschedule.")
        visit.company_approval_status = "Rescheduled"
        visit.scheduled_start = payload.scheduled_start
        visit.scheduled_end = payload.scheduled_end
        visit.assigned_to = payload.assigned_to or visit.assigned_to or user_id
        visit.visit_instructions = payload.visit_instructions
    else:
        visit.company_approval_status = "Rejected"
        visit.status = "Cancelled"
        visit.cancellation_reason = payload.reason

    db.add(
        SiteVisitHistory(
            tenant_id=company_tenant_id,
            site_visit_id=visit.id,
            event_type=f"company_visit_{payload.decision.lower()}",
            before_data={"company_approval_status": old_status},
            after_data={"company_approval_status": visit.company_approval_status, "status": visit.status},
            reason=payload.visit_instructions or payload.reason,
            changed_by=user_id,
        )
    )
    if visit.source_agency_id:
        notify_agency(
            db,
            visit.source_agency_id,
            f"site_visit_{payload.decision.lower()}",
            f"Company {payload.decision.lower()}d site visit",
            payload.visit_instructions or payload.reason or f"Site visit status is now {visit.company_approval_status}.",
            connection_id=visit.agency_connection_id,
            property_id=visit.property_id,
        )
    db.flush()
    return visit


def record_site_visit_feedback(
    db: Session, visit: SiteVisit, side: str, actor_id: UUID | None, payload
) -> SiteVisit:
    if side == "agency":
        visit.agency_feedback = payload.feedback
    else:
        visit.company_feedback = payload.feedback
    if payload.interest_level:
        visit.interest_level = payload.interest_level
    if payload.mark_completed:
        visit.status = "Completed"
    db.add(
        SiteVisitHistory(
            tenant_id=visit.tenant_id,
            site_visit_id=visit.id,
            event_type=f"{side}_feedback_recorded",
            before_data=None,
            after_data={"status": visit.status, "side": side, "interest_level": visit.interest_level},
            reason=payload.feedback,
            changed_by=actor_id if side == "company" else None,
        )
    )
    db.flush()
    return visit


def agency_submit_offer(db: Session, agency_ctx: dict, payload) -> PropertyOffer:
    agency_id = agency_ctx["agency_id"]
    lead = (
        db.query(AgencyLead)
        .filter(AgencyLead.id == payload.agency_lead_id, AgencyLead.agency_id == agency_id)
        .first()
    )
    if not lead:
        raise HTTPException(status_code=404, detail="Agency lead not found.")
    conn, prop = assert_agency_property_authorized(db, agency_id, payload.connection_id, payload.property_id)

    now = _utc_now()
    offer = PropertyOffer(
        tenant_id=conn.company_tenant_id,
        property_match_id=None,
        property_id=prop.id,
        source_agency_id=agency_id,
        agency_connection_id=conn.id,
        agency_lead_id=lead.id,
        offered_price=payload.offered_price,
        price_frequency=payload.price_frequency,
        status="Pending",
        offer_type="Buyer",
        submitted_by_side="agency",
        version_number=1,
        customer_name=lead.full_name,
        terms=payload.terms,
        expires_at=now + timedelta(hours=payload.expires_in_hours),
    )
    db.add(offer)
    db.flush()
    _notify_company_users(
        db,
        conn.company_tenant_id,
        f"New customer offer on {prop.name}",
        f"Agency submitted an offer of {payload.offered_price} for {lead.full_name}.",
        "property_offers",
        offer.id,
    )
    return offer


def company_decide_offer(db: Session, company_tenant_id: UUID, user_id: UUID, offer_id: UUID, payload) -> PropertyOffer:
    """Only the property-owning company can Accept, Reject, or Counteroffer (immutable version chain)."""
    offer = (
        db.query(PropertyOffer)
        .filter(PropertyOffer.id == offer_id, PropertyOffer.tenant_id == company_tenant_id)
        .with_for_update()
        .first()
    )
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found.")
    if offer.status != "Pending":
        raise HTTPException(status_code=409, detail=f"Offer cannot be decided from status '{offer.status}'.")

    now = _utc_now()
    offer.responded_by = user_id
    offer.responded_at = now
    offer.response_notes = payload.response_notes

    result_offer = offer
    if payload.decision == "Accept":
        offer.status = "Accepted"
    elif payload.decision == "Reject":
        offer.status = "Rejected"
    else:
        if not payload.counter_price:
            raise HTTPException(status_code=422, detail="counter_price is required for a Counteroffer.")
        offer.status = "Countered"
        counter = PropertyOffer(
            tenant_id=company_tenant_id,
            property_match_id=offer.property_match_id,
            property_id=offer.property_id,
            source_agency_id=offer.source_agency_id,
            agency_connection_id=offer.agency_connection_id,
            agency_lead_id=offer.agency_lead_id,
            parent_offer_id=offer.id,
            offered_price=payload.counter_price,
            price_frequency=offer.price_frequency,
            status="Pending",
            offer_type="Seller",
            submitted_by_side="company",
            version_number=(offer.version_number or 1) + 1,
            customer_name=offer.customer_name,
            terms=payload.response_notes,
            created_by=user_id,
            expires_at=now + timedelta(hours=72),
        )
        db.add(counter)
        db.flush()
        result_offer = counter

    if offer.source_agency_id:
        notify_agency(
            db,
            offer.source_agency_id,
            f"offer_{payload.decision.lower()}",
            f"Company {payload.decision.lower()}ed offer on property",
            payload.response_notes or f"Offer status is now {result_offer.status}.",
            connection_id=offer.agency_connection_id,
            property_id=offer.property_id,
            payload={"offer_id": str(result_offer.id), "price": str(result_offer.offered_price)},
        )
    db.flush()
    return result_offer


# ==============================================================================
# PHASE 8 & 9: AGENCY SALE BOOKING, CENTRAL HOLD, AGREEMENT & FINANCE-ONLY PAYMENT
# ==============================================================================

def agency_submit_sale_booking_request(db: Session, agency_ctx: dict, payload) -> AgencySaleBookingRequest:
    agency_id = agency_ctx["agency_id"]
    lead = (
        db.query(AgencyLead)
        .filter(AgencyLead.id == payload.agency_lead_id, AgencyLead.agency_id == agency_id)
        .first()
    )
    if not lead:
        raise HTTPException(status_code=404, detail="Agency lead not found.")

    conn, prop = assert_agency_property_authorized(
        db, agency_id, payload.connection_id, payload.property_id, required_transaction_type="Sale"
    )
    if prop.status != "Available":
        raise HTTPException(status_code=409, detail=f"Property '{prop.name}' is currently '{prop.status}' and unavailable for booking.")

    from app.services.agency_buyer_contacts import resolve_buyer_snapshot

    buyer = resolve_buyer_snapshot(db, agency_id, lead, payload)

    now = _utc_now()
    if not lead.customer_consent_given_at:
        lead.customer_consent_given_at = now

    req = AgencySaleBookingRequest(
        company_tenant_id=conn.company_tenant_id,
        property_id=prop.id,
        source_agency_id=agency_id,
        agency_connection_id=conn.id,
        agreement_version_id=conn.active_agreement_version_id,
        agency_lead_id=lead.id,
        agency_requirement_id=payload.agency_requirement_id,
        accepted_offer_id=payload.accepted_offer_id,
        agency_assigned_actor_id=agency_ctx["actor_id"],
        customer_name=buyer["customer_name"],
        customer_email=buyer["customer_email"],
        customer_phone=buyer["customer_phone"],
        customer_alt_phone=buyer["customer_alt_phone"],
        customer_address=buyer["customer_address"],
        customer_consent_at=lead.customer_consent_given_at,
        proposed_price=payload.proposed_price,
        booking_amount=payload.booking_amount,
        payment_preference=payload.payment_preference,
        status="Requested",
        agency_notes=payload.agency_notes,
    )
    db.add(req)
    db.flush()
    _notify_company_users(
        db,
        conn.company_tenant_id,
        f"Agency booking request for {prop.name}",
        f"Agency submitted a Sale booking request for {buyer['customer_name']} (Price: {payload.proposed_price}, Token: {payload.booking_amount}).",
        "agency_sale_booking_requests",
        req.id,
    )
    return req


def company_decide_sale_booking_request(
    db: Session, company_tenant_id: UUID, user_id: UUID, request_id: UUID, payload
) -> AgencySaleBookingRequest:
    """Company approves (with row-locked central Property hold + multi-agency broadcast) or rejects."""
    req = (
        db.query(AgencySaleBookingRequest)
        .filter(
            AgencySaleBookingRequest.id == request_id,
            AgencySaleBookingRequest.company_tenant_id == company_tenant_id,
        )
        .with_for_update()
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Agency booking request not found.")
    if payload.decision == "Approve" and req.status in ("Approved", "Confirmed") and req.booking_id:
        # Approving again (double click, retry after a timeout) changes nothing: the same booking
        # and the same buyer contact are returned.
        from app.services.agency_buyer_contacts import ensure_booking_contact

        booking = db.query(Booking).filter(Booking.id == req.booking_id, Booking.tenant_id == company_tenant_id).first()
        if booking:
            contact, _ = ensure_booking_contact(db, company_tenant_id, user_id, req, booking)
            req._contact_id = contact.id
            req._contact_created = False
        return req
    if req.status != "Requested":
        raise HTTPException(status_code=409, detail=f"Booking request cannot be decided from status '{req.status}'.")

    now = _utc_now()
    req.company_reviewed_by = user_id
    req.company_reviewed_at = now
    req.company_notes = payload.company_notes

    if payload.decision == "Reject":
        req.status = "Rejected"
        req.rejection_reason = payload.rejection_reason
        notify_agency(
            db,
            req.source_agency_id,
            "booking_request_rejected",
            "Sale booking request declined",
            payload.rejection_reason or "The company declined this booking request.",
            connection_id=req.agency_connection_id,
            property_id=req.property_id,
        )
        db.flush()
        return req

    # Lock central Property row first to prevent concurrent multi-agency double-booking!
    prop = (
        db.query(Property)
        .filter(Property.id == req.property_id, Property.tenant_id == company_tenant_id)
        .with_for_update()
        .first()
    )
    if not prop or prop.status != "Available":
        raise HTTPException(
            status_code=409,
            detail=f"Property is no longer available (current status: {prop.status if prop else 'Missing'}).",
        )
    if has_conflicting_property_commitment(db, company_tenant_id, prop.id, now=now):
        raise HTTPException(
            status_code=409,
            detail="Property already has an active hold, booking, or rental commitment.",
        )

    agreed_price = payload.agreed_price or req.proposed_price
    booking_amount = payload.booking_amount or req.booking_amount
    hold_expires_at = now + timedelta(hours=payload.hold_hours)

    booking = Booking(
        tenant_id=company_tenant_id,
        property_id=prop.id,
        accepted_offer_id=req.accepted_offer_id,
        buyer_name=req.customer_name,
        buyer_email=req.customer_email,
        buyer_phone=req.customer_phone,
        buyer_address=req.customer_address,
        buyer_details_submitted_at=req.customer_consent_at,
        payment_preference=req.payment_preference,
        agreed_price=agreed_price,
        booking_amount=booking_amount,
        status="Pending",
        hold_created_at=now,
        hold_expires_at=hold_expires_at,
        booking_date=now,
        created_by=user_id,
        source_agency_id=req.source_agency_id,
        agency_connection_id=req.agency_connection_id,
        agency_agreement_version_id=req.agreement_version_id,
        agency_lead_id=req.agency_lead_id,
        agency_assigned_actor_id=req.agency_assigned_actor_id,
    )
    db.add(booking)
    db.flush()

    prop.status = "Reserved"
    prop.updated_at = now

    # The buyer becomes (or is matched to) a Contact of this company, linked to the booking.
    # Portal access is NOT sent here: staff invite the customer from Contacts when ready.
    from app.services.agency_buyer_contacts import ensure_booking_contact

    contact, contact_created = ensure_booking_contact(db, company_tenant_id, user_id, req, booking)
    req._contact_id = contact.id
    req._contact_created = contact_created

    req.booking_id = booking.id
    req.status = "Approved"
    req.hold_expires_at = hold_expires_at
    req.payment_instructions = payload.payment_instructions
    if payload.agreement_text:
        req.agreement_text = payload.agreement_text
        req.agreement_version = 1
        req.agreement_status = "Prepared"

    # Broadcast central hold to ALL connected agencies (including competing agencies!)
    broadcast_property_availability_change(
        db=db,
        company_tenant_id=company_tenant_id,
        property_id=prop.id,
        event_type="property_held",
        title=f"Property '{prop.name}' is now Reserved (Hold)",
        message=f"'{prop.name}' was placed on temporary hold until {hold_expires_at.isoformat()} UTC.",
        payload={"booking_id": str(booking.id), "hold_expires_at": hold_expires_at.isoformat()},
        idempotency_prefix=f"hold:{booking.id}",
    )
    log_audit(
        db,
        company_tenant_id,
        user_id,
        "CREATE",
        "bookings",
        booking.id,
        f"Company approved agency booking request {req.id} and placed central hold on property {prop.id}.",
        after_data={
            "source_agency_id": str(req.source_agency_id),
            "status": "Pending",
            "contact_id": str(contact.id),
            "contact_created": contact_created,
        },
    )
    db.flush()
    return req


def sign_agency_sale_agreement(db: Session, agency_id: UUID, request_id: UUID, customer_signed_name: str) -> AgencySaleBookingRequest:
    req = (
        db.query(AgencySaleBookingRequest)
        .filter(AgencySaleBookingRequest.id == request_id, AgencySaleBookingRequest.source_agency_id == agency_id)
        .with_for_update()
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Booking request not found.")
    if req.status != "Approved" or req.agreement_status != "Prepared":
        raise HTTPException(status_code=409, detail="Agreement must be prepared by the company before signing.")
    req.customer_signed_name = customer_signed_name.strip()
    req.customer_signed_at = _utc_now()
    req.agreement_status = "Signed"
    db.flush()
    return req


def submit_agency_payment_evidence(db: Session, agency_id: UUID, request_id: UUID, payload) -> Payment:
    """Agency assists customer by submitting payment evidence -> ALWAYS 'Under Verification'."""
    req = (
        db.query(AgencySaleBookingRequest)
        .filter(AgencySaleBookingRequest.id == request_id, AgencySaleBookingRequest.source_agency_id == agency_id)
        .first()
    )
    if not req or not req.booking_id:
        raise HTTPException(status_code=404, detail="Approved booking not found.")

    dup = (
        db.query(Payment)
        .filter(
            Payment.tenant_id == req.company_tenant_id,
            Payment.booking_id == req.booking_id,
            func.lower(Payment.transaction_reference) == payload.transaction_reference.strip().lower(),
        )
        .first()
    )
    if dup:
        raise HTTPException(status_code=409, detail="Duplicate transaction reference for this booking.")

    if payload.installment_id:
        # The instalment must belong to this booking's active plan, and a payment can't be
        # more than what is still payable on it (outstanding minus payments awaiting verification).
        from app.models.payment_refund import PaymentRefund
        from app.services.payment_allocation import installment_position

        installment = (
            db.query(PaymentPlanInstallment)
            .join(PaymentPlan, PaymentPlan.id == PaymentPlanInstallment.payment_plan_id)
            .filter(
                PaymentPlanInstallment.id == payload.installment_id,
                PaymentPlanInstallment.tenant_id == req.company_tenant_id,
                PaymentPlan.booking_id == req.booking_id,
                PaymentPlan.status == "Active",
            )
            .first()
        )
        if not installment:
            raise HTTPException(
                status_code=404,
                detail="That instalment isn't part of this booking's current payment schedule.",
            )
        booking_payments = (
            db.query(Payment)
            .filter(Payment.tenant_id == req.company_tenant_id, Payment.booking_id == req.booking_id)
            .all()
        )
        refunds = (
            db.query(PaymentRefund)
            .filter(
                PaymentRefund.tenant_id == req.company_tenant_id,
                PaymentRefund.booking_id == req.booking_id,
                PaymentRefund.status == "Processed",
            )
            .all()
        )
        pos = installment_position(installment, booking_payments, refunds)
        if Decimal(str(payload.amount)) > pos["payable"]:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"{installment.name} has {pos['payable']:.2f} left to pay"
                    + (f" ({pos['pending']:.2f} is already awaiting verification)" if pos["pending"] > 0 else "")
                    + ". Enter that amount or less."
                ),
            )

    payment = Payment(
        tenant_id=req.company_tenant_id,
        booking_id=req.booking_id,
        installment_id=payload.installment_id,
        amount=payload.amount,
        payment_method=payload.payment_method,
        transaction_reference=payload.transaction_reference.strip(),
        status="Under Verification",
        payment_date=_utc_now(),
        notes=payload.notes,
    )
    db.add(payment)
    db.flush()
    _notify_company_users(
        db,
        req.company_tenant_id,
        "Payment evidence submitted via agency",
        f"Payment of {payload.amount} (Ref: {payment.transaction_reference}) awaits company finance verification.",
        "payments",
        payment.id,
    )
    return payment


def company_verify_booking_payment(
    db: Session, company_tenant_id: UUID, user_id: UUID, payment_id: UUID, payload
) -> Payment:
    """Strict company-finance-only payment verification (agencies cannot invoke this)."""
    payment = (
        db.query(Payment)
        .filter(Payment.id == payment_id, Payment.tenant_id == company_tenant_id)
        .with_for_update()
        .first()
    )
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found.")
    if payment.status not in ("Pending", "Under Verification"):
        raise HTTPException(status_code=409, detail=f"Payment cannot be decided from status '{payment.status}'.")

    now = _utc_now()
    if payload.decision == "Verify":
        payment.status = "Verified"
        payment.verified_by = user_id
        payment.verified_at = now
    else:
        payment.status = "Rejected"
    if payload.notes:
        payment.notes = payload.notes
    db.flush()

    booking = db.query(Booking).filter(Booking.id == payment.booking_id).first()
    if booking and booking.source_agency_id:
        notify_agency(
            db,
            booking.source_agency_id,
            f"payment_{payment.status.lower()}",
            f"Booking payment {payment.status}",
            f"Payment {payment.transaction_reference} ({payment.amount}) was marked {payment.status} by company finance.",
            connection_id=booking.agency_connection_id,
            property_id=booking.property_id,
        )
    return payment


def company_confirm_agency_sale_booking(
    db: Session, company_tenant_id: UUID, user_id: UUID, request_id: UUID
) -> Booking:
    """Confirm Sale booking only after signed agreement + verified booking token payment."""
    req = (
        db.query(AgencySaleBookingRequest)
        .filter(
            AgencySaleBookingRequest.id == request_id,
            AgencySaleBookingRequest.company_tenant_id == company_tenant_id,
        )
        .with_for_update()
        .first()
    )
    if not req or not req.booking_id:
        raise HTTPException(status_code=404, detail="Approved booking request not found.")
    if req.agreement_status != "Signed":
        raise HTTPException(status_code=409, detail="Booking agreement must be signed before confirmation.")

    booking = (
        db.query(Booking)
        .filter(Booking.id == req.booking_id, Booking.tenant_id == company_tenant_id)
        .with_for_update()
        .first()
    )
    if not booking or booking.status != "Pending":
        raise HTTPException(status_code=409, detail="Booking is not in Pending status.")

    net_verified = sale_booking_net_verified(db, company_tenant_id, booking.id)
    if net_verified < Decimal(str(booking.booking_amount)):
        raise HTTPException(
            status_code=409,
            detail=f"Verified payment ({net_verified}) is less than required booking amount ({booking.booking_amount}).",
        )

    booking.status = "Confirmed"
    booking.hold_expires_at = None
    finalize_agency_sale_confirmation(db, company_tenant_id, user_id, req, booking)
    return booking


def finalize_agency_sale_confirmation(
    db: Session, company_tenant_id: UUID, user_id: UUID, req: AgencySaleBookingRequest, booking: Booking
) -> None:
    """Side effects of a confirmed agency sale booking: close out the agency request, add the buyer
    to the company's Contacts (matched by email first) and mark the property Booked.

    Safe to run again on an already-confirmed booking: an existing contact is reused and the
    availability broadcast is idempotent per booking.
    """
    prop = (
        db.query(Property)
        .filter(Property.id == booking.property_id, Property.tenant_id == company_tenant_id)
        .with_for_update()
        .first()
    )
    now = _utc_now()
    req.status = "Confirmed"

    # The buyer's Contact is normally created at approval; this covers bookings approved before
    # that existed. Matching is tenant-scoped and reuses any existing contact.
    from app.services.agency_buyer_contacts import ensure_booking_contact

    contact, _ = ensure_booking_contact(db, company_tenant_id, user_id, req, booking)
    booking._auto_contact_id = contact.id
    if prop:
        prop.status = "Booked"
        prop.updated_at = now
        broadcast_property_availability_change(
            db=db,
            company_tenant_id=company_tenant_id,
            property_id=prop.id,
            event_type="property_booked",
            title=f"Property '{prop.name}' is now Booked",
            message=f"'{prop.name}' has been confirmed as Booked and removed from available inventory.",
            payload={"booking_id": str(booking.id)},
            idempotency_prefix=f"booked:{booking.id}",
        )
    db.flush()


def get_agency_booking_payment_summary(db: Session, agency_id: UUID, booking_id: UUID) -> dict:
    booking = (
        db.query(Booking)
        .filter(Booking.id == booking_id, Booking.source_agency_id == agency_id)
        .first()
    )
    if not booking:
        raise HTTPException(status_code=404, detail="Authorized booking not found.")
    payments = db.query(Payment).filter(Payment.booking_id == booking.id, Payment.tenant_id == booking.tenant_id).all()
    net_verified = sale_booking_net_verified(db, booking.tenant_id, booking.id)
    pending_amt = sum((Decimal(str(p.amount)) for p in payments if p.status in ("Pending", "Under Verification")), Decimal("0.00"))
    agreed = Decimal(str(booking.agreed_price or booking.booking_amount))

    # The agency's own booking request carries the buyer's chosen payment preference.
    sale_req = (
        db.query(AgencySaleBookingRequest)
        .filter(AgencySaleBookingRequest.booking_id == booking.id, AgencySaleBookingRequest.source_agency_id == agency_id)
        .first()
    )

    # Instalment schedule, when the company has set up an active payment plan for this booking.
    # Amounts come from the same allocation maths staff see, so both sides always agree.
    from app.models.payment_refund import PaymentRefund
    from app.services.payment_allocation import installment_position

    plan = (
        db.query(PaymentPlan)
        .filter(PaymentPlan.booking_id == booking.id, PaymentPlan.tenant_id == booking.tenant_id, PaymentPlan.status == "Active")
        .order_by(PaymentPlan.created_at.desc())
        .first()
    )
    installments: list[dict] = []
    if plan:
        refunds = (
            db.query(PaymentRefund)
            .filter(
                PaymentRefund.booking_id == booking.id,
                PaymentRefund.tenant_id == booking.tenant_id,
                PaymentRefund.status == "Processed",
            )
            .all()
        )
        rows = (
            db.query(PaymentPlanInstallment)
            .filter(PaymentPlanInstallment.payment_plan_id == plan.id, PaymentPlanInstallment.tenant_id == booking.tenant_id)
            .order_by(PaymentPlanInstallment.sequence)
            .all()
        )
        for inst in rows:
            pos = installment_position(inst, payments, refunds, plan_status=plan.status)
            installments.append(
                {
                    "id": str(inst.id),
                    "sequence": inst.sequence,
                    "installment_number": inst.sequence,
                    "name": inst.name,
                    "due_date": inst.due_date.isoformat() if inst.due_date else None,
                    "amount": str(inst.amount),
                    "paid_amount": str(pos["paid"]),
                    "pending_amount": str(pos["pending"]),
                    "outstanding_balance": str(pos["outstanding"]),
                    "payable_amount": str(pos["payable"]),
                    "status": inst.status,
                    "payment_state": pos["state"],
                    "notes": inst.notes,
                }
            )

    return {
        "booking_id": str(booking.id),
        "booking_status": booking.status,
        "agreed_price": str(agreed),
        "booking_amount": str(booking.booking_amount),
        "net_verified_paid": str(net_verified),
        "under_verification_amount": str(pending_amt),
        "outstanding_balance": str(max(Decimal("0.00"), agreed - net_verified)),
        "payment_preference": sale_req.payment_preference if sale_req else None,
        "total_installments": len(installments) or None,
        "installments": installments,
        "payments": [
            {
                "id": str(p.id),
                "amount": str(p.amount),
                "status": p.status,
                "payment_method": p.payment_method,
                "transaction_reference": p.transaction_reference,
                "installment_id": str(p.installment_id) if p.installment_id else None,
                "verified_at": p.verified_at.isoformat() if p.verified_at else None,
            }
            for p in payments
        ],
    }


# ==============================================================================
# PHASE 10: ENTITY-AWARE AFTER-SALES SUPPORT ROUTING
# ==============================================================================

def route_after_sales_service_request(
    db: Session,
    company_tenant_id: UUID,
    portal_user_id: UUID | None,
    payload,
) -> CustomerPropertyServiceRequest:
    """Route customer after-sales support to the legally responsible party (never Platform Support)."""
    booking = (
        db.query(Booking)
        .filter(Booking.id == payload.booking_id, Booking.tenant_id == company_tenant_id)
        .first()
    )
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found.")

    if payload.issue_type == "agency_complaint":
        if not booking.source_agency_id:
            raise HTTPException(status_code=409, detail="This booking has no associated agency.")
        responsible_type = "agency"
        responsible_agency_id = booking.source_agency_id
        agency_assist = True
    else:
        responsible_type = "company"
        responsible_agency_id = None
        agency_assist = bool(booking.source_agency_id)

    req = CustomerPropertyServiceRequest(
        tenant_id=company_tenant_id,
        portal_user_id=portal_user_id,
        booking_id=booking.id,
        property_id=booking.property_id,
        category=payload.issue_type,
        subject=payload.subject.strip(),
        description=payload.description.strip(),
        priority=payload.priority,
        status="Open",
        responsible_entity_type=responsible_type,
        responsible_agency_id=responsible_agency_id,
        source_agency_id=booking.source_agency_id,
        agency_assist_allowed=agency_assist,
    )
    db.add(req)
    db.flush()

    if responsible_type == "agency" and responsible_agency_id:
        notify_agency(
            db,
            responsible_agency_id,
            "agency_support_ticket",
            f"Customer service request: {req.subject}",
            req.description,
            connection_id=booking.agency_connection_id,
            property_id=booking.property_id,
        )
    else:
        _notify_company_users(
            db,
            company_tenant_id,
            f"After-sales support ({req.category}): {req.subject}",
            req.description,
            "customer_property_service_requests",
            req.id,
        )
    return req
