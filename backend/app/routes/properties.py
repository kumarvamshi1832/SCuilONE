from uuid import UUID

import cloudinary.uploader
import logging
import app.core.cloudinary_config

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.industry_modules import require_enabled_module
from app.database.connection import SessionLocal
from app.core.dependencies import require_active_user
from app.core.permissions import require_permission
from app.models.property import Property
from app.models.property_image import PropertyImage
from app.models.booking import Booking
from app.models.rental import RentalAgreement
from app.models.building import Building
from app.models.user import User
from app.models.role import Role
from app.models.user_role import UserRole
from app.schemas.property import PropertyCreate, PropertyUpdate, PropertyResponse
from app.services.audit_service import log_audit


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/properties",
    tags=["Properties"],
    dependencies=[
        Depends(require_enabled_module("properties")),
    ],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_tenant_and_user(current_user: dict):
    try:
        tenant_id = UUID(str(current_user["tenant_id"]))
        user_id = UUID(str(current_user["user_id"]))
    except (KeyError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user or tenant context.",
        )
    return tenant_id, user_id


def validate_assigned_user(
    db: Session,
    assigned_to: UUID | None,
    tenant_id: UUID,
):
    if assigned_to is None:
        return

    user = db.query(User).filter(
        User.id == assigned_to,
        User.tenant_id == tenant_id,
    ).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assigned salesperson does not belong to this tenant.",
        )

    if user.status != "Active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot assign a property to an inactive user.",
        )


def validate_building(
    db: Session,
    building_id: UUID | None,
    tenant_id: UUID,
):
    if building_id is None:
        return

    building = db.query(Building).filter(
        Building.id == building_id,
        Building.tenant_id == tenant_id,
    ).first()

    if not building:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Building does not belong to this tenant or does not exist.",
        )


def validate_unit_number(
    db: Session,
    tenant_id: UUID,
    building_id: UUID | None,
    unit_number: str | None,
    exclude_property_id: UUID | None = None,
):
    if building_id is None:
        return

    if not unit_number or not unit_number.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unit number is required when a building is selected.",
        )

    query = db.query(Property).filter(
        Property.tenant_id == tenant_id,
        Property.building_id == building_id,
        Property.unit_number == unit_number.strip(),
    )

    if exclude_property_id is not None:
        query = query.filter(Property.id != exclude_property_id)

    if query.first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This unit number already exists in the selected building.",
        )


BOOKING_MANAGED_STATUSES = ("Reserved", "Sold", "Rented", "Leased")


def ensure_status_not_booking_managed(
    current_status: str | None,
    new_status: str | None,
):
    """Transaction-managed property statuses can only be changed by their lifecycle endpoints."""
    if new_status is None or new_status == current_status:
        return

    if new_status in BOOKING_MANAGED_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"A property cannot be set to {new_status} manually. "
                "Sale status is controlled by the booking workflow; occupied Rent/Lease status is controlled by rental agreement activation."
            ),
        )

    if current_status in BOOKING_MANAGED_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"This property is {current_status} through an active transaction. "
                "Complete the applicable booking cancellation or rental exit/handover workflow to release it; its status cannot be changed manually."
            ),
        )


def property_snapshot(property_record: Property) -> dict:
    return {
        "name": property_record.name,
        "building_id": (
            str(property_record.building_id)
            if property_record.building_id else None
        ),
        "unit_number": property_record.unit_number,
        "property_type": property_record.property_type,
        "listing_type": property_record.listing_type,
        "address": property_record.address,
        "city": property_record.city,
        "state": property_record.state,
        "price": str(property_record.price),
        "minimum_acceptable_price": str(property_record.minimum_acceptable_price) if property_record.minimum_acceptable_price is not None else None,
        "require_owner_approval": property_record.require_owner_approval,
        "hold_on_offer_acceptance": property_record.hold_on_offer_acceptance,
        "offer_hold_hours": property_record.offer_hold_hours,
        "price_frequency": property_record.price_frequency,
        "security_deposit": str(property_record.security_deposit) if property_record.security_deposit is not None else None,
        "minimum_term_months": property_record.minimum_term_months,
        "maximum_term_months": property_record.maximum_term_months,
        "status": property_record.status,
        "assigned_to": (
            str(property_record.assigned_to)
            if property_record.assigned_to else None
        ),
    }


@router.post(
    "/",
    response_model=PropertyResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("property.create"))],
)
def create_property(
    data: PropertyCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = get_tenant_and_user(current_user)
    ensure_status_not_booking_managed(None, data.status)
    if data.minimum_acceptable_price is not None and data.minimum_acceptable_price > data.price:
        raise HTTPException(status_code=400, detail="Minimum acceptable price cannot exceed the listing price.")
    if data.minimum_acceptable_price is not None or data.require_owner_approval or data.hold_on_offer_acceptance or data.offer_hold_hours != 48:
        roles = {name for (name,) in db.query(Role.name).join(UserRole, UserRole.role_id == Role.id).filter(UserRole.user_id == user_id).all()}
        if not (roles & {"Platform Super Admin", "Tenant Owner", "Owner", "Tenant Admin", "Admin"}):
            raise HTTPException(status_code=403, detail="Only a tenant owner or administrator can configure offer governance.")

    validate_assigned_user(db, data.assigned_to, tenant_id)
    validate_building(db, data.building_id, tenant_id)
    validate_unit_number(
        db,
        tenant_id,
        data.building_id,
        data.unit_number,
    )

    property_record = Property(
        **data.model_dump(),
        tenant_id=tenant_id,
        created_by=user_id,
    )

    try:
        db.add(property_record)
        db.flush()

        log_audit(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            action="CREATE",
            module="properties",
            record_id=str(property_record.id),
            description=f"Created property: {property_record.name}",
            after_data=property_snapshot(property_record),
        )

        db.commit()
        db.refresh(property_record)
        return property_record

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The property conflicts with an existing database record.",
        )
    except Exception:
        db.rollback()
        raise


@router.get(
    "/",
    response_model=list[PropertyResponse],
    dependencies=[Depends(require_permission("property.view"))],
)
def list_properties(
    city: str | None = Query(default=None, max_length=100),
    property_type: str | None = Query(default=None, max_length=50),
    listing_type: str | None = Query(default=None, max_length=30),
    property_status: str | None = Query(
        default=None,
        alias="status",
        max_length=30,
    ),
    building_id: UUID | None = None,
    unit_number: str | None = Query(default=None, max_length=50),
    assigned_to: UUID | None = None,
    search: str | None = Query(default=None, max_length=200),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = get_tenant_and_user(current_user)

    query = db.query(Property).filter(
        Property.tenant_id == tenant_id
    )

    if city:
        query = query.filter(
            Property.city.ilike(f"%{city.strip()}%")
        )

    if property_type:
        query = query.filter(
            Property.property_type == property_type
        )

    if listing_type:
        query = query.filter(
            Property.listing_type == listing_type
        )

    if property_status:
        query = query.filter(
            Property.status == property_status
        )

    if building_id:
        query = query.filter(
            Property.building_id == building_id
        )

    if unit_number:
        query = query.filter(
            Property.unit_number.ilike(f"%{unit_number.strip()}%")
        )

    if assigned_to:
        query = query.filter(
            Property.assigned_to == assigned_to
        )

    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            Property.name.ilike(term)
            | Property.unit_number.ilike(term)
            | Property.address.ilike(term)
            | Property.city.ilike(term)
        )

    return (
        query.order_by(Property.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get(
    "/{property_id}",
    response_model=PropertyResponse,
    dependencies=[Depends(require_permission("property.view"))],
)
def get_property(
    property_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, _ = get_tenant_and_user(current_user)

    property_record = db.query(Property).filter(
        Property.id == property_id,
        Property.tenant_id == tenant_id,
    ).first()

    if not property_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property not found.",
        )

    return property_record


def _compute_requirement_fit(prop: Property, req) -> int:
    """Compute a deterministic 0-100 compatibility score from real property & requirement attributes."""
    score = 40
    if req.property_type and prop.property_type:
        if req.property_type.strip().lower() == prop.property_type.strip().lower():
            score += 20
    if req.preferred_city and prop.city:
        if req.preferred_city.strip().lower() == prop.city.strip().lower():
            score += 15
    if req.bedrooms is not None and prop.bedrooms is not None:
        if prop.bedrooms >= req.bedrooms:
            score += 10
    if prop.price is not None:
        price_val = float(prop.price)
        min_b = float(req.min_budget) if req.min_budget is not None else None
        max_b = float(req.max_budget) if req.max_budget is not None else None
        if (min_b is None or price_val >= min_b) and (max_b is None or price_val <= max_b):
            score += 15
    return min(100, score)


@router.get(
    "/{property_id}/insights",
    dependencies=[Depends(require_permission("property.view"))],
)
def get_property_insights(
    property_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    """Aggregated real-time metrics, matched buyer requirements, site visits, bookings/rentals,
    offers, price history, and related activities for a single property."""
    from sqlalchemy import or_
    from app.models.audit_log import AuditLog
    from app.models.buyer_requirement import BuyerRequirement
    from app.models.contact import Contact
    from app.models.lead import Lead
    from app.models.project import Project
    from app.models.property_match import PropertyMatch
    from app.models.property_offer import PropertyOffer
    from app.models.site_visit import SiteVisit

    tenant_id, _ = get_tenant_and_user(current_user)
    prop = (
        db.query(Property)
        .filter(Property.id == property_id, Property.tenant_id == tenant_id)
        .first()
    )
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")

    building_info = None
    if prop.building_id:
        bld = (
            db.query(Building)
            .filter(Building.id == prop.building_id, Building.tenant_id == tenant_id)
            .first()
        )
        if bld:
            proj = (
                db.query(Project)
                .filter(Project.id == bld.project_id, Project.tenant_id == tenant_id)
                .first()
                if bld.project_id
                else None
            )
            building_info = {
                "id": str(bld.id),
                "name": bld.name,
                "building_code": bld.building_code,
                "project_id": str(proj.id) if proj else None,
                "project_name": proj.name if proj else None,
            }

    matches = (
        db.query(PropertyMatch)
        .filter(PropertyMatch.tenant_id == tenant_id, PropertyMatch.property_id == prop.id)
        .order_by(PropertyMatch.created_at.desc())
        .all()
    )
    match_ids = [m.id for m in matches]
    req_ids = list({m.buyer_requirement_id for m in matches if m.buyer_requirement_id})

    reqs_by_id: dict[UUID, BuyerRequirement] = {}
    lead_ids: set[UUID] = set()
    contact_ids: set[UUID] = set()
    if req_ids:
        for r in (
            db.query(BuyerRequirement)
            .filter(BuyerRequirement.tenant_id == tenant_id, BuyerRequirement.id.in_(req_ids))
            .all()
        ):
            reqs_by_id[r.id] = r
            if r.lead_id:
                lead_ids.add(r.lead_id)
            if r.contact_id:
                contact_ids.add(r.contact_id)

    leads_by_id = (
        {
            l.id: l
            for l in db.query(Lead)
            .filter(Lead.tenant_id == tenant_id, Lead.id.in_(list(lead_ids)))
            .all()
        }
        if lead_ids
        else {}
    )
    contacts_by_id = (
        {
            c.id: c
            for c in db.query(Contact)
            .filter(Contact.tenant_id == tenant_id, Contact.id.in_(list(contact_ids)))
            .all()
        }
        if contact_ids
        else {}
    )

    matching_requirements_out = []
    for m in matches:
        req = reqs_by_id.get(m.buyer_requirement_id)
        lead = leads_by_id.get(req.lead_id) if req and req.lead_id else None
        contact = contacts_by_id.get(req.contact_id) if req and req.contact_id else None
        buyer_name = (
            (lead.full_name if lead else None)
            or (contact.full_name if contact else None)
            or "Buyer / Lead"
        )
        req_title = (
            f"{f'{req.bedrooms} BHK ' if req.bedrooms else ''}{req.property_type}"
            f"{f' in {req.preferred_city}' if req.preferred_city else ''}"
            if req
            else f"Match #{str(m.id)[:8]}"
        )
        budget_label = None
        if req and (req.min_budget is not None or req.max_budget is not None):
            min_txt = f"₹{int(float(req.min_budget)):,}" if req.min_budget is not None else "Any"
            max_txt = f"₹{int(float(req.max_budget)):,}" if req.max_budget is not None else "Any"
            budget_label = f"{min_txt} – {max_txt}"

        matching_requirements_out.append({
            "match_id": str(m.id),
            "buyer_requirement_id": str(m.buyer_requirement_id) if m.buyer_requirement_id else None,
            "title": req_title,
            "buyer_name": buyer_name,
            "budget_label": budget_label,
            "status": m.status,
            "fit_score": _compute_requirement_fit(prop, req) if req else 70,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        })

    visit_conds = [SiteVisit.property_id == prop.id]
    if match_ids:
        visit_conds.append(SiteVisit.property_match_id.in_(match_ids))
    visits = (
        db.query(SiteVisit)
        .filter(SiteVisit.tenant_id == tenant_id, or_(*visit_conds))
        .order_by(SiteVisit.scheduled_start.desc())
        .all()
    )

    offer_conds = [PropertyOffer.property_id == prop.id]
    if match_ids:
        offer_conds.append(PropertyOffer.property_match_id.in_(match_ids))
    offers = (
        db.query(PropertyOffer)
        .filter(PropertyOffer.tenant_id == tenant_id, or_(*offer_conds))
        .order_by(PropertyOffer.created_at.desc())
        .all()
    )

    bookings = (
        db.query(Booking)
        .filter(Booking.tenant_id == tenant_id, Booking.property_id == prop.id)
        .order_by(Booking.booking_date.desc(), Booking.created_at.desc())
        .all()
    )
    rentals = (
        db.query(RentalAgreement)
        .filter(RentalAgreement.tenant_id == tenant_id, RentalAgreement.property_id == prop.id)
        .order_by(RentalAgreement.created_at.desc())
        .all()
    )

    user_ids_needed = {
        uid
        for uid in (
            [prop.assigned_to]
            + [v.assigned_to for v in visits]
        )
        if uid is not None
    }
    users_by_id = (
        {
            u.id: (u.full_name or u.email)
            for u in db.query(User).filter(User.id.in_(list(user_ids_needed))).all()
        }
        if user_ids_needed
        else {}
    )

    audit_rows = (
        db.query(AuditLog)
        .filter(
            AuditLog.tenant_id == tenant_id,
            AuditLog.record_id == str(prop.id),
        )
        .order_by(AuditLog.created_at.desc())
        .limit(30)
        .all()
    )

    price_history = []
    activities = []
    for log in audit_rows:
        activities.append({
            "id": str(log.id),
            "title": log.description or f"{log.action} property",
            "category": "audit",
            "timestamp": log.created_at.isoformat() if log.created_at else None,
        })
        b_price = log.before_data.get("price") if isinstance(log.before_data, dict) else None
        a_price = log.after_data.get("price") if isinstance(log.after_data, dict) else None
        if a_price is not None and b_price != a_price:
            price_history.append({
                "id": str(log.id),
                "previous_price": b_price,
                "new_price": a_price,
                "changed_at": log.created_at.isoformat() if log.created_at else None,
                "description": log.description or "Price updated",
            })

    for v in visits[:10]:
        activities.append({
            "id": f"visit-{v.id}",
            "title": f"Site Visit {v.status}",
            "category": "visit",
            "timestamp": v.scheduled_start.isoformat() if v.scheduled_start else None,
        })
    for bk in bookings[:10]:
        activities.append({
            "id": f"booking-{bk.id}",
            "title": f"Booking {bk.status} — {bk.buyer_name}",
            "category": "booking",
            "timestamp": (bk.booking_date or bk.created_at).isoformat() if (bk.booking_date or bk.created_at) else None,
        })
    activities.sort(key=lambda item: item["timestamp"] or "", reverse=True)

    return {
        "property_id": str(prop.id),
        "building": building_info,
        "assigned_to_name": users_by_id.get(prop.assigned_to) if prop.assigned_to else None,
        "counts": {
            "matched_buyers": len(matches),
            "offers_count": len(offers),
            "site_visits_count": len(visits),
            "bookings_count": len(bookings) + len(rentals),
        },
        "matching_requirements": matching_requirements_out[:20],
        "site_visits": [
            {
                "id": str(v.id),
                "scheduled_start": v.scheduled_start.isoformat() if v.scheduled_start else None,
                "scheduled_end": v.scheduled_end.isoformat() if v.scheduled_end else None,
                "status": v.status,
                "outcome": v.outcome,
                "customer_name": v.customer_name,
                "assigned_to_name": users_by_id.get(v.assigned_to) if v.assigned_to else None,
            }
            for v in visits
        ],
        "bookings": [
            {
                "id": str(bk.id),
                "kind": "Booking",
                "party_name": bk.buyer_name,
                "status": bk.status,
                "amount": float(bk.agreed_price or bk.booking_amount or 0),
                "date": (bk.booking_date or bk.created_at).isoformat() if (bk.booking_date or bk.created_at) else None,
            }
            for bk in bookings
        ]
        + [
            {
                "id": str(ra.id),
                "kind": ra.agreement_type,
                "party_name": ra.customer_name,
                "status": ra.status,
                "amount": float(ra.rent_amount or 0),
                "date": (ra.agreement_start or ra.created_at).isoformat() if (ra.agreement_start or ra.created_at) else None,
            }
            for ra in rentals
        ],
        "offers": [
            {
                "id": str(off.id),
                "customer_name": off.customer_name,
                "offered_price": float(off.offered_price or 0),
                "status": off.status,
                "created_at": off.created_at.isoformat() if off.created_at else None,
            }
            for off in offers
        ],
        "price_history": price_history,
        "activities": activities[:15],
    }


@router.patch(
    "/{property_id}",
    response_model=PropertyResponse,
    dependencies=[Depends(require_permission("property.update"))],
)
def update_property(
    property_id: UUID,
    data: PropertyUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = get_tenant_and_user(current_user)

    property_record = db.query(Property).filter(
        Property.id == property_id,
        Property.tenant_id == tenant_id,
    ).first()

    if not property_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property not found.",
        )

    changes = data.model_dump(exclude_unset=True)
    governance_fields = {"minimum_acceptable_price", "require_owner_approval", "hold_on_offer_acceptance", "offer_hold_hours"}
    price_changed = "price" in changes and changes["price"] != property_record.price
    governance_changed = bool(governance_fields.intersection(changes))
    user_roles = set()
    if price_changed or governance_changed:
        user_roles = {
            name for (name,) in db.query(Role.name).join(UserRole, UserRole.role_id == Role.id)
            .filter(UserRole.user_id == user_id).all()
        }
    price_roles = {"Platform Super Admin", "Tenant Owner", "Owner", "Tenant Admin", "Admin", "Sales Manager", "Property Manager"}
    owner_roles = {"Platform Super Admin", "Tenant Owner", "Owner", "Tenant Admin", "Admin"}
    if price_changed and not (user_roles & price_roles):
        raise HTTPException(status_code=403, detail="Only an owner, administrator, or sales/property manager can change a listing price.")
    if governance_changed and not (user_roles & owner_roles):
        raise HTTPException(status_code=403, detail="Only a tenant owner or administrator can change minimum price, owner approval, or offer-hold settings.")
    for non_nullable in ("require_owner_approval", "hold_on_offer_acceptance", "offer_hold_hours"):
        if non_nullable in changes and changes[non_nullable] is None:
            raise HTTPException(status_code=400, detail=f"{non_nullable} cannot be null.")

    if "status" in changes:
        ensure_status_not_booking_managed(
            property_record.status,
            changes["status"],
        )

    if "assigned_to" in changes:
        validate_assigned_user(
            db,
            changes["assigned_to"],
            tenant_id,
        )

    new_building_id = changes.get(
        "building_id",
        property_record.building_id,
    )
    new_unit_number = changes.get(
        "unit_number",
        property_record.unit_number,
    )

    validate_building(db, new_building_id, tenant_id)

    validate_unit_number(
        db,
        tenant_id,
        new_building_id,
        new_unit_number,
        exclude_property_id=property_record.id,
    )

    before_data = property_snapshot(property_record)

    try:
        if "listing_type" in changes and changes["listing_type"] != property_record.listing_type:
            active_bookings = db.query(Booking.id).filter(Booking.tenant_id == tenant_id, Booking.property_id == property_record.id, Booking.status.in_(("Pending", "Confirmed"))).first()
            active_rental = db.query(RentalAgreement.id).filter(RentalAgreement.tenant_id == tenant_id, RentalAgreement.property_id == property_record.id, RentalAgreement.status.in_(("Active", "Termination Requested"))).first()
            if active_bookings or active_rental or property_record.status in ("Reserved", "Sold", "Rented", "Leased"):
                raise HTTPException(status_code=409, detail="Listing type cannot be changed while the property has an active or completed transaction history. Create a new listing instead.")
        if "listing_type" in changes and "price_frequency" not in changes:
            changes["price_frequency"] = "One-time" if changes["listing_type"] == "Sale" else "Monthly"
        final_listing_type = changes.get("listing_type", property_record.listing_type)
        final_price_frequency = changes.get("price_frequency", property_record.price_frequency)
        if final_listing_type == "Sale" and final_price_frequency != "One-time":
            raise HTTPException(status_code=400, detail="Sale listings must use One-time pricing.")
        if final_listing_type in ("Rent", "Lease") and final_price_frequency == "One-time":
            raise HTTPException(status_code=400, detail="Rent and Lease listings must use a recurring price frequency.")
        final_listing_price = changes.get("price", property_record.price)
        final_minimum_acceptable = changes.get("minimum_acceptable_price", property_record.minimum_acceptable_price)
        if final_minimum_acceptable is not None and final_minimum_acceptable > final_listing_price:
            raise HTTPException(status_code=400, detail="Minimum acceptable price cannot exceed the listing price.")
        final_minimum_term = changes.get("minimum_term_months", property_record.minimum_term_months)
        final_maximum_term = changes.get("maximum_term_months", property_record.maximum_term_months)
        if final_minimum_term is not None and final_maximum_term is not None and final_minimum_term > final_maximum_term:
            raise HTTPException(status_code=400, detail="Minimum term cannot exceed maximum term.")
        for field, value in changes.items():
            setattr(property_record, field, value)

        db.flush()

        log_audit(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            action="UPDATE",
            module="properties",
            record_id=str(property_record.id),
            description=f"Updated property: {property_record.name}",
            before_data=before_data,
            after_data=property_snapshot(property_record),
        )

        db.commit()
        db.refresh(property_record)
        return property_record

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The property conflicts with an existing database record.",
        )
    except Exception:
        db.rollback()
        raise


@router.delete(
    "/{property_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("property.delete"))],
)
def delete_property(
    property_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
):
    tenant_id, user_id = get_tenant_and_user(current_user)

    property_record = db.query(Property).filter(
        Property.id == property_id,
        Property.tenant_id == tenant_id,
    ).first()

    if not property_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property not found.",
        )

    booking_count = db.query(Booking).filter(
        Booking.tenant_id == tenant_id,
        Booking.property_id == property_record.id,
    ).count()

    rental_count = db.query(RentalAgreement).filter(
        RentalAgreement.tenant_id == tenant_id,
        RentalAgreement.property_id == property_record.id,
    ).count()
    if booking_count or rental_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"This property has {booking_count} sale booking(s) and {rental_count} rental agreement(s); "
                "it cannot be deleted. Set its status to Inactive instead."
            ),
        )

    before_data = property_snapshot(property_record)

    images = db.query(PropertyImage).filter(
        PropertyImage.tenant_id == tenant_id,
        PropertyImage.property_id == property_id,
    ).all()

    image_public_ids = [image.public_id for image in images]

    try:
        for image in images:
            db.delete(image)

        log_audit(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            action="DELETE",
            module="properties",
            record_id=str(property_record.id),
            description=f"Deleted property: {property_record.name}",
            before_data=before_data,
        )

        db.delete(property_record)
        db.commit()

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This record is still referenced by other records "
                "and cannot be deleted."
            ),
        )
    except Exception:
        db.rollback()
        raise

    for public_id in image_public_ids:
        try:
            result = cloudinary.uploader.destroy(
                public_id,
                resource_type="image",
                invalidate=True,
            )

            if result.get("result") not in {"ok", "not found"}:
                logger.warning(
                    "Cloudinary did not confirm deletion of %s: %s",
                    public_id,
                    result,
                )
        except Exception:
            logger.exception(
                "Could not delete Cloudinary image %s", public_id
            )