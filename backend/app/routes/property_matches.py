
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.industry_modules import require_enabled_module
from app.core.dependencies import require_active_user
from app.core.permissions import require_permission
from app.database.connection import SessionLocal
from app.models.buyer_requirement import BuyerRequirement
from app.models.property import Property
from app.models.property_image import PropertyImage
from app.models.property_match import PropertyMatch
from app.models.user import User
from app.schemas.property_match import PropertyMatchCreate, PropertyMatchResponse
from app.schemas.property import PropertyResponse
from app.services.audit_service import log_audit
from app.core.timeutils import utcnow_naive

router = APIRouter(
    prefix="/api/v1/property-matches",
    tags=["Property Matches"],
    dependencies=[
        Depends(require_enabled_module("property_matches")),
    ],
)

MAX_AUTO_MATCHES = 20
NEARBY_BUDGET_PERCENT = 10

REQUIREMENT_LISTING_TYPES = {"Buy": "Sale", "Rent": "Rent", "Lease": "Lease"}

def expected_listing_type_for_requirement(requirement: BuyerRequirement) -> str:
    return REQUIREMENT_LISTING_TYPES.get(requirement.requirement_type, "Sale")

# Customer language and the CRM inventory use different names for some types.
# Keep this mapping centralized so AI-extracted values match inventory values.
PROPERTY_TYPE_ALIASES = {
    "apartment": {"apartment", "flat", "flats"},
    "independent house": {"independent house", "independent home", "house"},
    "villa": {"villa", "bungalow"},
    "plot": {"plot", "land"},
    "commercial": {"commercial"},
    "office": {"office"},
    "shop": {"shop", "retail shop"},
    "warehouse": {"warehouse", "godown"},
    "other": {"other"},
}


def property_type_aliases(value: str) -> set[str]:
    """Return every inventory spelling equivalent to a customer property type."""
    normalized = " ".join((value or "").casefold().split())

    # The requirement may contain either the canonical inventory value or
    # a customer-facing alias (for example, Flat instead of Apartment).
    for canonical, aliases in PROPERTY_TYPE_ALIASES.items():
        if normalized == canonical or normalized in aliases:
            return aliases

    return {normalized} if normalized else set()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_tenant_and_user(current_user: dict):
    try:
        return (
            UUID(str(current_user["tenant_id"])),
            UUID(str(current_user["user_id"])),
        )
    except (KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user or tenant context.",
        )


def validate_assigned_user(
    db: Session,
    tenant_id: UUID,
    assigned_to: UUID | None,
):
    if assigned_to is None:
        return

    user = db.query(User).filter(
        User.id == assigned_to,
        User.tenant_id == tenant_id,
    ).first()

    if not user or user.status != "Active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assigned salesperson must be an active user in this tenant.",
        )


def match_snapshot(record: PropertyMatch) -> dict:
    return {
        "id": str(record.id),
        "tenant_id": str(record.tenant_id),
        "buyer_requirement_id": str(record.buyer_requirement_id),
        "property_id": str(record.property_id),
        "assigned_to": (
            str(record.assigned_to) if record.assigned_to else None
        ),
        "status": record.status,
    }


@router.post(
    "/",
    response_model=PropertyMatchResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_property_match(
    payload: PropertyMatchCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    _permission=Depends(require_permission("property_match.create")),
):
    tenant_id, user_id = get_tenant_and_user(current_user)

    requirement = db.query(BuyerRequirement).filter(
        BuyerRequirement.id == payload.buyer_requirement_id,
        BuyerRequirement.tenant_id == tenant_id,
    ).first()

    if not requirement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Buyer requirement not found in this tenant.",
        )

    if requirement.status == "Closed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A closed buyer requirement cannot be matched.",
        )

    property_record = db.query(Property).filter(
        Property.id == payload.property_id,
        Property.tenant_id == tenant_id,
    ).first()

    if not property_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property not found in this tenant.",
        )

    if property_record.status != "Available":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only properties with Available status can be matched.",
        )

    expected_listing_type = expected_listing_type_for_requirement(requirement)

    if property_record.listing_type != expected_listing_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"This requirement is for {requirement.requirement_type}; "
                f"the property listing type is {property_record.listing_type}."
            ),
        )


    if requirement.budget_frequency and (property_record.price_frequency or "One-time").casefold() != requirement.budget_frequency.casefold():
        raise HTTPException(status_code=400, detail="Property price frequency does not match the customer budget frequency.")
    if requirement.min_duration_months is not None and property_record.maximum_term_months is not None and property_record.maximum_term_months < requirement.min_duration_months:
        raise HTTPException(status_code=400, detail="Property maximum term is shorter than the customer's minimum requested duration.")
    if requirement.max_duration_months is not None and property_record.minimum_term_months is not None and property_record.minimum_term_months > requirement.max_duration_months:
        raise HTTPException(status_code=400, detail="Property minimum term is longer than the customer's maximum requested duration.")

    assigned_to = payload.assigned_to

    if assigned_to is None:
        assigned_to = requirement.assigned_to or property_record.assigned_to

    validate_assigned_user(db, tenant_id, assigned_to)

    existing = db.query(PropertyMatch).filter(
        PropertyMatch.tenant_id == tenant_id,
        PropertyMatch.buyer_requirement_id == requirement.id,
        PropertyMatch.property_id == property_record.id,
    ).first()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This buyer requirement is already matched to this property.",
        )

    record = PropertyMatch(
        tenant_id=tenant_id,
        buyer_requirement_id=requirement.id,
        property_id=property_record.id,
        assigned_to=assigned_to,
        created_by=user_id,
        status="Matched",
    )

    try:
        db.add(record)
        db.flush()

        log_audit(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            action="CREATE",
            module="property_matches",
            record_id=record.id,
            description=(
                f"Matched buyer requirement to property {property_record.name}"
            ),
            after_data=match_snapshot(record),
        )

        db.commit()
        db.refresh(record)
        return record

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This buyer requirement is already matched to this property.",
        )

    except Exception:
        db.rollback()
        raise


@router.post(
    "/requirements/{requirement_id}/auto-match",
    response_model=list[PropertyMatchResponse],
    status_code=status.HTTP_200_OK,
)
def auto_match_properties(
    requirement_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    _permission=Depends(require_permission("property_match.create")),
):
    tenant_id, user_id = get_tenant_and_user(current_user)

    requirement = db.query(BuyerRequirement).filter(
        BuyerRequirement.id == requirement_id,
        BuyerRequirement.tenant_id == tenant_id,
    ).first()

    if not requirement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Buyer requirement not found in this tenant.",
        )

    if requirement.status == "Closed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A closed buyer requirement cannot be matched.",
        )

    expected_listing_type = expected_listing_type_for_requirement(requirement)

    query = db.query(Property).filter(
        Property.tenant_id == tenant_id,
        Property.status == "Available",
        func.lower(func.trim(Property.listing_type))
        == expected_listing_type.lower(),
        func.lower(func.trim(Property.property_type)).in_(
            property_type_aliases(requirement.property_type)
        ),
    )
    if requirement.budget_frequency:
        query = query.filter(func.lower(func.trim(Property.price_frequency)) == requirement.budget_frequency.lower())

    if requirement.preferred_city and requirement.preferred_city.strip():
        query = query.filter(
            func.lower(func.trim(Property.city))
            == requirement.preferred_city.strip().lower()
        )

    location = (requirement.preferred_location or "").strip()
    city = (requirement.preferred_city or "").strip()

    if location and location.casefold() != city.casefold():
        query = query.filter(
            Property.address.ilike(f"%{location}%")
        )

    if requirement.min_budget is not None:
        query = query.filter(
            Property.price >= requirement.min_budget
        )

    if requirement.max_budget is not None:
        query = query.filter(
            Property.price <= requirement.max_budget
        )
    if requirement.min_duration_months is not None:
        query = query.filter((Property.maximum_term_months.is_(None)) | (Property.maximum_term_months >= requirement.min_duration_months))
    if requirement.max_duration_months is not None:
        query = query.filter((Property.minimum_term_months.is_(None)) | (Property.minimum_term_months <= requirement.max_duration_months))

    if requirement.bedrooms is not None:
        query = query.filter(
            Property.bedrooms == requirement.bedrooms
        )

    if requirement.min_area is not None:
        query = query.filter(
            Property.area >= requirement.min_area
        )

    if requirement.max_area is not None:
        query = query.filter(
            Property.area <= requirement.max_area
        )

    if (
        requirement.min_area is not None
        or requirement.max_area is not None
    ):
        query = query.filter(
            func.lower(func.trim(Property.area_unit))
            == requirement.area_unit.strip().lower()
        )

    candidates = (
        query
        .order_by(Property.price.asc(), Property.id.asc())
        .limit(MAX_AUTO_MATCHES)
        .all()
    )

    if not candidates:
        return []

    property_ids = [
        property_record.id for property_record in candidates
    ]

    existing_matches = db.query(PropertyMatch).filter(
        PropertyMatch.tenant_id == tenant_id,
        PropertyMatch.buyer_requirement_id == requirement.id,
        PropertyMatch.property_id.in_(property_ids),
    ).all()

    existing_by_property = {
        record.property_id: record
        for record in existing_matches
    }

    results = []

    try:
        for property_record in candidates:
            existing = existing_by_property.get(property_record.id)

            if existing:
                if existing.status == "Matched":
                    results.append(existing)
                continue

            assigned_to = (
                requirement.assigned_to or property_record.assigned_to
            )

            if assigned_to is not None:
                active_assignee = db.query(User.id).filter(
                    User.id == assigned_to,
                    User.tenant_id == tenant_id,
                    User.status == "Active",
                ).first()

                if not active_assignee:
                    continue

            record = PropertyMatch(
                tenant_id=tenant_id,
                buyer_requirement_id=requirement.id,
                property_id=property_record.id,
                assigned_to=assigned_to,
                created_by=user_id,
                status="Matched",
            )

            db.add(record)
            db.flush()

            log_audit(
                db,
                tenant_id=tenant_id,
                user_id=user_id,
                action="CREATE",
                module="property_matches",
                record_id=record.id,
                description=(
                    "Automatically matched buyer requirement "
                    f"to property {property_record.name}"
                ),
                after_data=match_snapshot(record),
            )

            results.append(record)

        if results and requirement.status != "Matched":
            previous_status = requirement.status
            requirement.status = "Matched"

            if hasattr(requirement, "updated_at"):
                requirement.updated_at = utcnow_naive()

            log_audit(
                db,
                tenant_id=tenant_id,
                user_id=user_id,
                action="UPDATE",
                module="buyer_requirements",
                record_id=requirement.id,
                description=(
                    "Buyer requirement status updated after property matching."
                ),
                before_data={"status": previous_status},
                after_data={"status": requirement.status},
            )

        db.commit()

        for record in results:
            db.refresh(record)

        return results

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "A concurrent request created a property match. "
                "Please retry the matching request."
            ),
        )

    except Exception:
        db.rollback()
        raise


@router.get(
    "/requirements/{requirement_id}",
    response_model=list[PropertyMatchResponse],
)
def list_matches_for_requirement(
    requirement_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    _permission=Depends(require_permission("property_match.view")),
):
    tenant_id, _ = get_tenant_and_user(current_user)

    requirement = db.query(BuyerRequirement.id).filter(
        BuyerRequirement.id == requirement_id,
        BuyerRequirement.tenant_id == tenant_id,
    ).first()

    if not requirement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Buyer requirement not found in this tenant.",
        )

    matches = (
        db.query(PropertyMatch)
        .filter(
            PropertyMatch.tenant_id == tenant_id,
            PropertyMatch.buyer_requirement_id == requirement_id,
        )
        .order_by(PropertyMatch.created_at.desc())
        .all()
    )
    if not matches:
        return []

    prop_ids = list({m.property_id for m in matches if m.property_id})
    props_by_id = {
        p.id: p
        for p in db.query(Property)
        .filter(Property.tenant_id == tenant_id, Property.id.in_(prop_ids))
        .all()
    }
    primary_img_by_prop: dict[UUID, str] = {}
    for img in (
        db.query(PropertyImage)
        .filter(PropertyImage.tenant_id == tenant_id, PropertyImage.property_id.in_(prop_ids))
        .order_by(PropertyImage.is_primary.desc(), PropertyImage.sort_order.asc(), PropertyImage.created_at.asc())
        .all()
    ):
        if img.property_id not in primary_img_by_prop:
            primary_img_by_prop[img.property_id] = img.image_url

    enriched = []
    for m in matches:
        p = props_by_id.get(m.property_id)
        enriched.append({
            "id": m.id,
            "tenant_id": m.tenant_id,
            "buyer_requirement_id": m.buyer_requirement_id,
            "property_id": m.property_id,
            "assigned_to": m.assigned_to,
            "created_by": m.created_by,
            "status": m.status,
            "property_name": p.name if p else None,
            "property_unit_number": p.unit_number if p else None,
            "property_address": p.address if p else None,
            "property_city": p.city if p else None,
            "property_state": p.state if p else None,
            "property_postal_code": p.postal_code if p else None,
            "property_price": float(p.price) if p and p.price is not None else None,
            "property_bedrooms": p.bedrooms if p else None,
            "property_area": float(p.area) if p and p.area is not None else None,
            "property_area_unit": p.area_unit if p else None,
            "property_primary_image_url": primary_img_by_prop.get(m.property_id),
            "created_at": m.created_at,
            "updated_at": m.updated_at,
        })
    return enriched


@router.get(
    "/properties/{property_id}",
    response_model=list[PropertyMatchResponse],
)
def list_matches_for_property(
    property_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    _permission=Depends(require_permission("property_match.view")),
):
    tenant_id, _ = get_tenant_and_user(current_user)

    property_exists = db.query(Property.id).filter(
        Property.id == property_id,
        Property.tenant_id == tenant_id,
    ).first()

    if not property_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property not found in this tenant.",
        )

    return db.query(PropertyMatch).filter(
        PropertyMatch.tenant_id == tenant_id,
        PropertyMatch.property_id == property_id,
    ).order_by(PropertyMatch.created_at.desc()).all()


@router.get(
    "/potential/{requirement_id}",
    response_model=list[PropertyResponse],
)
def get_potential_matches(
    requirement_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    _permission=Depends(require_permission("property_match.view")),
):
    from decimal import Decimal

    tenant_id, _ = get_tenant_and_user(current_user)

    requirement = db.query(BuyerRequirement).filter(
        BuyerRequirement.id == requirement_id,
        BuyerRequirement.tenant_id == tenant_id,
    ).first()

    if not requirement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Buyer requirement not found in this tenant.",
        )

    if requirement.status == "Closed":
        return []

    if (
        requirement.min_budget is None
        and requirement.max_budget is None
    ):
        return []

    expected_listing_type = expected_listing_type_for_requirement(requirement)

    query = db.query(Property).filter(
        Property.tenant_id == tenant_id,
        Property.status == "Available",
        func.lower(func.trim(Property.listing_type))
        == expected_listing_type.lower(),
        func.lower(func.trim(Property.property_type)).in_(
            property_type_aliases(requirement.property_type)
        ),
    )
    if requirement.budget_frequency:
        query = query.filter(func.lower(func.trim(Property.price_frequency)) == requirement.budget_frequency.lower())

    city = (requirement.preferred_city or "").strip()
    location = (requirement.preferred_location or "").strip()

    if city:
        query = query.filter(
            func.lower(func.trim(Property.city)) == city.lower()
        )

    if location and location.casefold() != city.casefold():
        query = query.filter(
            Property.address.ilike(f"%{location}%")
        )

    if requirement.min_duration_months is not None:
        query = query.filter((Property.maximum_term_months.is_(None)) | (Property.maximum_term_months >= requirement.min_duration_months))
    if requirement.max_duration_months is not None:
        query = query.filter((Property.minimum_term_months.is_(None)) | (Property.minimum_term_months <= requirement.max_duration_months))

    if requirement.bedrooms is not None:
        query = query.filter(
            Property.bedrooms == requirement.bedrooms
        )

    if requirement.min_area is not None:
        query = query.filter(
            Property.area >= requirement.min_area
        )

    if requirement.max_area is not None:
        query = query.filter(
            Property.area <= requirement.max_area
        )

    if (
        requirement.min_area is not None
        or requirement.max_area is not None
    ):
        query = query.filter(
            func.lower(func.trim(Property.area_unit))
            == requirement.area_unit.strip().lower()
        )

    candidates = query.order_by(Property.price.asc()).all()

    min_budget = requirement.min_budget
    max_budget = requirement.max_budget

    lower_limit = (
        min_budget * Decimal("0.90")
        if min_budget is not None
        else None
    )

    upper_limit = (
        max_budget * Decimal("1.10")
        if max_budget is not None
        else None
    )

    potential_matches = []

    for property_record in candidates:
        price = property_record.price

        within_lower_limit = (
            lower_limit is None or price >= lower_limit
        )

        within_upper_limit = (
            upper_limit is None or price <= upper_limit
        )

        if not within_lower_limit or not within_upper_limit:
            continue

        inside_min_budget = (
            min_budget is None or price >= min_budget
        )

        inside_max_budget = (
            max_budget is None or price <= max_budget
        )

        if inside_min_budget and inside_max_budget:
            continue

        potential_matches.append(property_record)

    return potential_matches


@router.get(
    "/nearby-budget/{requirement_id}",
    response_model=list[PropertyResponse],
)
def get_nearby_budget_matches(
    requirement_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    _permission=Depends(require_permission("property_match.view")),
):
    """Return available properties priced just above the buyer's max budget.

    This is intentionally separate from exact matches and from the legacy
    potential-matches endpoint. The upper tolerance is 10% above max_budget.
    """
    from decimal import Decimal

    tenant_id, _ = get_tenant_and_user(current_user)

    requirement = db.query(BuyerRequirement).filter(
        BuyerRequirement.id == requirement_id,
        BuyerRequirement.tenant_id == tenant_id,
    ).first()

    if not requirement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Buyer requirement not found in this tenant.",
        )

    if requirement.status == "Closed" or requirement.max_budget is None:
        return []

    expected_listing_type = expected_listing_type_for_requirement(requirement)
    max_price = Decimal(str(requirement.max_budget))
    upper_limit = max_price * (
        Decimal("1") + Decimal(NEARBY_BUDGET_PERCENT) / Decimal("100")
    )

    query = db.query(Property).filter(
        Property.tenant_id == tenant_id,
        Property.status == "Available",
        func.lower(func.trim(Property.listing_type)) == expected_listing_type.lower(),
        func.lower(func.trim(Property.property_type)).in_(
            property_type_aliases(requirement.property_type)
        ),
        Property.price > max_price,
        Property.price <= upper_limit,
    )
    if requirement.budget_frequency:
        query = query.filter(func.lower(func.trim(Property.price_frequency)) == requirement.budget_frequency.lower())

    city = (requirement.preferred_city or "").strip()
    location = (requirement.preferred_location or "").strip()

    if city:
        query = query.filter(
            func.lower(func.trim(Property.city)) == city.casefold()
        )

    if location and location.casefold() != city.casefold():
        query = query.filter(Property.address.ilike(f"%{location}%"))

    if requirement.min_duration_months is not None:
        query = query.filter((Property.maximum_term_months.is_(None)) | (Property.maximum_term_months >= requirement.min_duration_months))
    if requirement.max_duration_months is not None:
        query = query.filter((Property.minimum_term_months.is_(None)) | (Property.minimum_term_months <= requirement.max_duration_months))

    if requirement.bedrooms is not None:
        query = query.filter(Property.bedrooms == requirement.bedrooms)

    if requirement.min_area is not None:
        query = query.filter(Property.area >= requirement.min_area)

    if requirement.max_area is not None:
        query = query.filter(Property.area <= requirement.max_area)

    if requirement.min_area is not None or requirement.max_area is not None:
        query = query.filter(
            func.lower(func.trim(Property.area_unit))
            == requirement.area_unit.strip().casefold()
        )

    return (
        query.order_by(Property.price.asc(), Property.id.asc())
        .limit(MAX_AUTO_MATCHES)
        .all()
    )
