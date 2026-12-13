
from datetime import datetime, timezone
import io
from uuid import UUID, uuid4

import app.core.cloudinary_config  # noqa: F401
import cloudinary.uploader
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.encoders import jsonable_encoder
from PIL import Image, UnidentifiedImageError
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.core.industry_modules import require_enabled_module
from app.core.dependencies import require_active_user
from app.core.permissions import require_permission
from app.database.connection import SessionLocal
from app.models.property_match import PropertyMatch
from app.models.property import Property
from app.models.property_image import PropertyImage
from app.models.property_offer import PropertyOffer
from app.models.booking import Booking
from app.models.rental import RentalAgreement, RentalBookingRequest
from app.models.deal import Deal
from app.models.lead import Lead
from app.models.contact import Contact
from app.models.site_visit import SiteVisit
from app.models.site_visit_history import SiteVisitHistory
from app.models.site_visit_image import SiteVisitImage
from app.models.buyer_requirement import BuyerRequirement
from app.models.customer_booking_journey import CustomerSiteVisitFeedback
from app.models.customer_portal import CustomerPortalUser
from app.services.customer_portal_notifications import notify_customer
from app.models.user import User
from app.schemas.site_visit import (
    SiteVisitCreate,
    SiteVisitImageResponse,
    SiteVisitResponse,
    SiteVisitUpdate,
)
from app.services.audit_service import log_audit
from app.services.lead_scoring import recalculate_lead_for_property_match
from app.core.timeutils import utcnow_naive

router = APIRouter(
    prefix="/api/v1/site-visits",
    tags=["Site Visits"],
    dependencies=[
        Depends(require_enabled_module("site_visits")),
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
        return tenant_id, user_id
    except (KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authenticated user context.",
        )


def get_visit_or_404(
    db: Session,
    visit_id: UUID,
    tenant_id: UUID,
) -> SiteVisit:
    visit = (
        db.query(SiteVisit)
        .filter(
            SiteVisit.id == visit_id,
            SiteVisit.tenant_id == tenant_id,
        )
        .first()
    )

    if not visit:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Site visit not found.",
        )

    return visit


def validate_assigned_user(
    db: Session,
    tenant_id: UUID,
    assigned_to: UUID | None,
):
    if assigned_to is None:
        return

    user = (
        db.query(User)
        .filter(
            User.id == assigned_to,
            User.tenant_id == tenant_id,
        )
        .first()
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assigned user not found in this tenant.",
        )

    user_status = getattr(user, "status", None)

    if user_status is not None and str(user_status).lower() not in (
        "active",
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot assign a site visit to an inactive user.",
        )


def validate_no_conflicts(
    db: Session,
    tenant_id: UUID,
    property_match_id: UUID | None,
    assigned_to: UUID | None,
    scheduled_start: datetime,
    scheduled_end: datetime,
    exclude_visit_id: UUID | None = None,
):
    query = db.query(SiteVisit).filter(
        SiteVisit.tenant_id == tenant_id,
        SiteVisit.status.in_(["Scheduled", "Rescheduled"]),
        SiteVisit.scheduled_start < scheduled_end,
        SiteVisit.scheduled_end > scheduled_start,
    )

    if exclude_visit_id is not None:
        query = query.filter(SiteVisit.id != exclude_visit_id)

    for existing in query.all():
        if property_match_id is not None and existing.property_match_id == property_match_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "This property match already has an overlapping "
                    "site visit."
                ),
            )

        if (
            assigned_to is not None
            and existing.assigned_to == assigned_to
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "The assigned salesperson already has an "
                    "overlapping site visit."
                ),
            )


def audit_data(visit: SiteVisit) -> dict:
    return {
        "id": visit.id,
        "property_match_id": visit.property_match_id,
        "assigned_to": visit.assigned_to,
        "created_by": visit.created_by,
        "scheduled_start": visit.scheduled_start,
        "scheduled_end": visit.scheduled_end,
        "status": visit.status,
        "outcome": visit.outcome,
        "buyer_feedback": visit.buyer_feedback,
        "interest_level": visit.interest_level,
        "follow_up_required": visit.follow_up_required,
        "follow_up_date": visit.follow_up_date,
        "cancellation_reason": visit.cancellation_reason,
        "visit_instructions": visit.visit_instructions,
    }


_ALLOWED_VISIT_IMAGE_TYPES = {
    "image/jpeg": "JPEG",
    "image/png": "PNG",
    "image/webp": "WEBP",
}
_MAX_VISIT_IMAGE_SIZE = 5 * 1024 * 1024
_MAX_IMAGES_PER_VISIT = 30


def _serialize_site_visits(db: Session, tenant_id: UUID, visits: list[SiteVisit]) -> list[dict]:
    if not visits:
        return []
    visit_ids = [v.id for v in visits]

    feedback_map: dict[UUID, CustomerSiteVisitFeedback] = {}
    feedback_rows = (
        db.query(CustomerSiteVisitFeedback)
        .filter(
            CustomerSiteVisitFeedback.tenant_id == tenant_id,
            CustomerSiteVisitFeedback.site_visit_id.in_(visit_ids),
        )
        .order_by(CustomerSiteVisitFeedback.updated_at.desc())
        .all()
    )
    for fb in feedback_rows:
        if fb.site_visit_id not in feedback_map:
            feedback_map[fb.site_visit_id] = fb

    photo_counts: dict[UUID, int] = dict(
        db.query(SiteVisitImage.site_visit_id, func.count(SiteVisitImage.id))
        .filter(
            SiteVisitImage.tenant_id == tenant_id,
            SiteVisitImage.site_visit_id.in_(visit_ids),
        )
        .group_by(SiteVisitImage.site_visit_id)
        .all()
    )

    match_ids = list({v.property_match_id for v in visits if v.property_match_id is not None})
    matches_by_id: dict[UUID, PropertyMatch] = {}
    req_ids: set[UUID] = set()
    prop_ids: set[UUID] = {v.property_id for v in visits if v.property_id is not None}

    if match_ids:
        for m in (
            db.query(PropertyMatch)
            .filter(PropertyMatch.tenant_id == tenant_id, PropertyMatch.id.in_(match_ids))
            .all()
        ):
            matches_by_id[m.id] = m
            if m.buyer_requirement_id:
                req_ids.add(m.buyer_requirement_id)
            if m.property_id:
                prop_ids.add(m.property_id)

    reqs_by_id: dict[UUID, BuyerRequirement] = {}
    contact_ids: set[UUID] = set()
    lead_ids: set[UUID] = set()
    if req_ids:
        for r in (
            db.query(BuyerRequirement)
            .filter(BuyerRequirement.tenant_id == tenant_id, BuyerRequirement.id.in_(list(req_ids)))
            .all()
        ):
            reqs_by_id[r.id] = r
            if r.contact_id:
                contact_ids.add(r.contact_id)
            if r.lead_id:
                lead_ids.add(r.lead_id)

    contacts_by_id: dict[UUID, Contact] = {}
    leads_by_id: dict[UUID, Lead] = {}
    account_ids: set[UUID] = set()
    emails_lower: set[str] = set()
    phones_clean: set[str] = set()
    if contact_ids:
        for c in (
            db.query(Contact)
            .filter(Contact.tenant_id == tenant_id, Contact.id.in_(list(contact_ids)))
            .all()
        ):
            contacts_by_id[c.id] = c
            if c.account_id:
                account_ids.add(c.account_id)
            if c.email:
                emails_lower.add(c.email.strip().lower())
            if c.phone and c.phone.strip():
                phones_clean.add(c.phone.strip())

    if lead_ids:
        for l in (
            db.query(Lead)
            .filter(Lead.tenant_id == tenant_id, Lead.id.in_(list(lead_ids)))
            .all()
        ):
            leads_by_id[l.id] = l
            if l.account_id:
                account_ids.add(l.account_id)

    # Also match Lead records by contact email or phone so deals created on the original Lead still link!
    leads_by_email: dict[str, Lead] = {}
    leads_by_phone: dict[str, Lead] = {}
    if emails_lower or phones_clean:
        from sqlalchemy import or_ as _lead_or

        lead_conds = []
        if emails_lower:
            lead_conds.append(func.lower(Lead.email).in_(list(emails_lower)))
        if phones_clean:
            lead_conds.append(Lead.phone.in_(list(phones_clean)))

        for l in (
            db.query(Lead)
            .filter(Lead.tenant_id == tenant_id, _lead_or(*lead_conds))
            .order_by(Lead.updated_at.desc())
            .all()
        ):
            if l.email and l.email.strip().lower() not in leads_by_email:
                leads_by_email[l.email.strip().lower()] = l
            if l.phone and l.phone.strip() not in leads_by_phone:
                leads_by_phone[l.phone.strip()] = l
            if l.id:
                lead_ids.add(l.id)
            if l.account_id:
                account_ids.add(l.account_id)

    props_by_id: dict[UUID, Property] = {}
    primary_img_by_prop: dict[UUID, str] = {}
    bookings_by_prop: dict[UUID, list[Booking]] = {}
    rentals_by_prop: dict[UUID, list[RentalAgreement]] = {}
    rental_reqs_by_prop: dict[UUID, list[RentalBookingRequest]] = {}
    offers_by_match: dict[UUID, list[PropertyOffer]] = {}
    offers_by_prop: dict[UUID, list[PropertyOffer]] = {}
    booking_ids: set[UUID] = set()
    if prop_ids:
        for p in (
            db.query(Property)
            .filter(Property.tenant_id == tenant_id, Property.id.in_(list(prop_ids)))
            .all()
        ):
            props_by_id[p.id] = p

        for img in (
            db.query(PropertyImage)
            .filter(PropertyImage.tenant_id == tenant_id, PropertyImage.property_id.in_(list(prop_ids)))
            .order_by(PropertyImage.is_primary.desc(), PropertyImage.sort_order.asc(), PropertyImage.created_at.asc())
            .all()
        ):
            if img.property_id not in primary_img_by_prop:
                primary_img_by_prop[img.property_id] = img.image_url

        for bk in (
            db.query(Booking)
            .filter(Booking.tenant_id == tenant_id, Booking.property_id.in_(list(prop_ids)))
            .order_by(Booking.booking_date.desc(), Booking.created_at.desc())
            .all()
        ):
            bookings_by_prop.setdefault(bk.property_id, []).append(bk)
            booking_ids.add(bk.id)

        for ra in (
            db.query(RentalAgreement)
            .filter(RentalAgreement.tenant_id == tenant_id, RentalAgreement.property_id.in_(list(prop_ids)))
            .order_by(RentalAgreement.created_at.desc())
            .all()
        ):
            rentals_by_prop.setdefault(ra.property_id, []).append(ra)

        for rreq in (
            db.query(RentalBookingRequest)
            .filter(RentalBookingRequest.tenant_id == tenant_id, RentalBookingRequest.property_id.in_(list(prop_ids)))
            .order_by(RentalBookingRequest.created_at.desc())
            .all()
        ):
            rental_reqs_by_prop.setdefault(rreq.property_id, []).append(rreq)

    if match_ids or prop_ids:
        from sqlalchemy import or_ as _off_or

        off_conds = []
        if match_ids:
            off_conds.append(PropertyOffer.property_match_id.in_(match_ids))
        if prop_ids:
            off_conds.append(PropertyOffer.property_id.in_(list(prop_ids)))
        for off in (
            db.query(PropertyOffer)
            .filter(PropertyOffer.tenant_id == tenant_id, _off_or(*off_conds))
            .order_by(PropertyOffer.created_at.desc())
            .all()
        ):
            if off.property_match_id:
                offers_by_match.setdefault(off.property_match_id, []).append(off)
            if off.property_id:
                offers_by_prop.setdefault(off.property_id, []).append(off)

    # Batch-load recent tenant Deals (includes unlinked/manually-named Deals for safe fallback matching)
    all_deals: list[Deal] = (
        db.query(Deal)
        .filter(
            Deal.tenant_id == tenant_id,
            Deal.deleted_at.is_(None),
        )
        .order_by(Deal.updated_at.desc(), Deal.created_at.desc())
        .limit(500)
        .all()
    )

    out: list[dict] = []
    for visit in visits:
        fb = feedback_map.get(visit.id)
        match = matches_by_id.get(visit.property_match_id) if visit.property_match_id else None
        req = reqs_by_id.get(match.buyer_requirement_id) if match and match.buyer_requirement_id else None
        resolved_prop_id = visit.property_id or (match.property_id if match else None)
        prop = props_by_id.get(resolved_prop_id) if resolved_prop_id else None

        contact = contacts_by_id.get(req.contact_id) if req and req.contact_id else None
        lead = leads_by_id.get(req.lead_id) if req and req.lead_id else None
        if lead is None and contact and contact.email:
            lead = leads_by_email.get(contact.email.strip().lower())
        if lead is None and contact and contact.phone:
            lead = leads_by_phone.get(contact.phone.strip())

        cust_name = visit.customer_name or (lead.full_name if lead else None) or (contact.full_name if contact else None)
        cust_phone = visit.customer_phone or (lead.phone if lead else None) or (contact.phone if contact else None)
        cust_email = (lead.email if lead else None) or (contact.email if contact else None)
        cust_lead_status = (lead.status if lead else None) or (req.status if req else None)
        cust_source = (
            "Agency Portal"
            if visit.property_match_id is None and visit.property_id is not None
            else ("Partner Agency" if visit.property_match_id is None else ("Portal / Contact" if contact else "Lead"))
        )

        # Find related Deal for this visit's buyer/property
        prop_booking_ids = {bk.id for bk in bookings_by_prop.get(resolved_prop_id, [])} if resolved_prop_id else set()
        acct_ids_for_visit = {a for a in (contact.account_id if contact else None, lead.account_id if lead else None) if a is not None}
        matched_deal = None
        for d in all_deals:
            if (
                (d.booking_id and d.booking_id in prop_booking_ids)
                or (req and req.contact_id and d.contact_id == req.contact_id)
                or (req and req.lead_id and d.lead_id == req.lead_id)
                or (lead and d.lead_id == lead.id)
                or (d.account_id and d.account_id in acct_ids_for_visit)
            ):
                matched_deal = d
                break

        if matched_deal is None:
            p_key = (prop.name or "").strip().lower() if prop and prop.name else ""
            c_key = (cust_name or "").strip().lower() if cust_name else ""
            for d in all_deals:
                d_name = (d.name or "").strip().lower()
                if (len(p_key) >= 4 and p_key in d_name) or (len(c_key) >= 4 and c_key in d_name):
                    matched_deal = d
                    break

        # Find related Real Estate transaction (Booking / Rental / Offer)
        related_tx = None
        if resolved_prop_id:
            prop_bks = bookings_by_prop.get(resolved_prop_id, [])
            matching_bk = next(
                (
                    bk
                    for bk in prop_bks
                    if (req and bk.buyer_requirement_id == req.id)
                    or (lead and bk.lead_id == lead.id)
                    or (cust_email and bk.buyer_email and bk.buyer_email.strip().lower() == cust_email.strip().lower())
                    or (cust_name and bk.buyer_name and bk.buyer_name.strip().lower() == cust_name.strip().lower())
                ),
                prop_bks[0] if prop_bks else None,
            )
            if matching_bk:
                related_tx = {
                    "kind": "Booking",
                    "id": matching_bk.id,
                    "title": f"Booking · {matching_bk.buyer_name}",
                    "status": matching_bk.status,
                    "amount": float(matching_bk.agreed_price or matching_bk.booking_amount or 0),
                    "route": "bookings",
                }
            else:
                prop_ras = rentals_by_prop.get(resolved_prop_id, [])
                matching_ra = next(
                    (
                        ra
                        for ra in prop_ras
                        if (visit.property_match_id and ra.property_match_id == visit.property_match_id)
                        or (contact and ra.contact_id == contact.id)
                        or (lead and ra.lead_id == lead.id)
                    ),
                    prop_ras[0] if prop_ras else None,
                )
                if matching_ra:
                    related_tx = {
                        "kind": "Rental",
                        "id": matching_ra.id,
                        "title": f"{matching_ra.agreement_type} · {matching_ra.customer_name}",
                        "status": matching_ra.status,
                        "amount": float(matching_ra.rent_amount or 0),
                        "route": "rentals",
                    }
                else:
                    prop_rreqs = rental_reqs_by_prop.get(resolved_prop_id, [])
                    if prop_rreqs:
                        rreq = prop_rreqs[0]
                        related_tx = {
                            "kind": "Rental",
                            "id": rreq.id,
                            "title": f"{rreq.booking_type} Request · {rreq.customer_name}",
                            "status": rreq.status,
                            "amount": float(rreq.approved_rent_amount or rreq.proposed_rent_amount or 0),
                            "route": "rentals",
                        }

        if related_tx is None:
            match_offs = (
                offers_by_match.get(visit.property_match_id, [])
                if visit.property_match_id
                else []
            ) or (offers_by_prop.get(resolved_prop_id, []) if resolved_prop_id else [])
            if match_offs:
                off = match_offs[0]
                related_tx = {
                    "kind": "Offer",
                    "id": off.id,
                    "title": f"Offer · {off.customer_name or cust_name or (prop.name if prop else 'Property')}",
                    "status": off.status,
                    "amount": float(off.offered_price or 0),
                    "route": "buyer-requirements",
                }

        resolved_contact_id = (req.contact_id if req else None) or (contact.id if contact else None)
        resolved_lead_id = (req.lead_id if req else None) or (lead.id if lead else None)
        resolved_account_id = (contact.account_id if contact else None) or (lead.account_id if lead else None)

        out.append({
            "id": visit.id,
            "tenant_id": visit.tenant_id,
            "property_match_id": visit.property_match_id,
            "property_id": resolved_prop_id,
            "assigned_to": visit.assigned_to,
            "created_by": visit.created_by,
            "scheduled_start": visit.scheduled_start,
            "scheduled_end": visit.scheduled_end,
            "status": visit.status,
            "outcome": visit.outcome,
            "buyer_feedback": visit.buyer_feedback,
            "interest_level": visit.interest_level,
            "follow_up_required": visit.follow_up_required,
            "follow_up_date": visit.follow_up_date,
            "cancellation_reason": visit.cancellation_reason,
            "visit_instructions": visit.visit_instructions,
            "customer_name": cust_name,
            "customer_phone": cust_phone,
            "customer_email": cust_email,
            "customer_lead_status": cust_lead_status,
            "customer_source_label": cust_source,
            "contact_id": resolved_contact_id,
            "lead_id": resolved_lead_id,
            "account_id": resolved_account_id,
            "company_approval_status": visit.company_approval_status,
            "agency_feedback": visit.agency_feedback,
            "company_feedback": visit.company_feedback,
            "customer_rating": fb.rating if fb else None,
            "customer_portal_feedback": fb.feedback if fb else None,
            "customer_decision": fb.decision if fb else None,
            "photo_count": int(photo_counts.get(visit.id, 0) or 0),
            "property_name": prop.name if prop else None,
            "property_unit_number": prop.unit_number if prop else None,
            "property_address": prop.address if prop else None,
            "property_city": prop.city if prop else None,
            "property_state": prop.state if prop else None,
            "property_postal_code": prop.postal_code if prop else None,
            "property_price": float(prop.price) if prop and prop.price is not None else None,
            "property_bedrooms": prop.bedrooms if prop else None,
            "property_area": float(prop.area) if prop and prop.area is not None else None,
            "property_area_unit": prop.area_unit if prop else None,
            "property_type": prop.property_type if prop else None,
            "property_status": prop.status if prop else None,
            "property_primary_image_url": primary_img_by_prop.get(resolved_prop_id) if resolved_prop_id else None,
            "related_deal": (
                {
                    "id": matched_deal.id,
                    "name": matched_deal.name,
                    "stage": matched_deal.stage,
                    "amount": float(matched_deal.amount) if matched_deal.amount is not None else None,
                }
                if matched_deal
                else None
            ),
            "related_transaction": related_tx,
            "created_at": visit.created_at,
            "updated_at": visit.updated_at,
        })
    return out


def record_visit_history(db: Session, visit: SiteVisit, event_type: str, before: dict | None, user_id: UUID, reason: str | None = None):
    db.add(SiteVisitHistory(tenant_id=visit.tenant_id, site_visit_id=visit.id, event_type=event_type, before_data=jsonable_encoder(before) if before is not None else None, after_data=jsonable_encoder(audit_data(visit)), reason=reason, changed_by=user_id))


@router.get("/{visit_id}/history")
def list_site_visit_history(visit_id: UUID, db: Session = Depends(get_db), current_user: dict = Depends(require_active_user), permission=Depends(require_permission("site_visit.view"))):
    tenant_id, _ = get_tenant_and_user(current_user)
    get_visit_or_404(db, visit_id, tenant_id)
    rows = db.query(SiteVisitHistory).filter(SiteVisitHistory.tenant_id == tenant_id, SiteVisitHistory.site_visit_id == visit_id).order_by(SiteVisitHistory.created_at.asc()).all()
    return [{"id": str(r.id), "event_type": r.event_type, "before_data": r.before_data, "after_data": r.after_data, "reason": r.reason, "changed_by": str(r.changed_by) if r.changed_by else None, "created_at": r.created_at.isoformat()} for r in rows]


@router.post(
    "/",
    response_model=SiteVisitResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_site_visit(
    payload: SiteVisitCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    permission=Depends(require_permission("site_visit.create")),
):
    tenant_id, user_id = get_tenant_and_user(current_user)

    match = (
        db.query(PropertyMatch)
        .filter(
            PropertyMatch.id == payload.property_match_id,
            PropertyMatch.tenant_id == tenant_id,
        )
        .first()
    )

    if not match:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property match not found in this tenant.",
        )
    if payload.scheduled_start <= utcnow_naive():
        raise HTTPException(status_code=400, detail="A site visit must be scheduled for a future date and time.")

    assigned_to = (
        payload.assigned_to
        if payload.assigned_to is not None
        else match.assigned_to
    )

    validate_assigned_user(db, tenant_id, assigned_to)

    validate_no_conflicts(
        db=db,
        tenant_id=tenant_id,
        property_match_id=match.id,
        assigned_to=assigned_to,
        scheduled_start=payload.scheduled_start,
        scheduled_end=payload.scheduled_end,
    )

    cleaned_instructions = (
        payload.visit_instructions.strip()
        if isinstance(payload.visit_instructions, str) and payload.visit_instructions.strip()
        else None
    )

    visit = SiteVisit(
        tenant_id=tenant_id,
        property_match_id=match.id,
        assigned_to=assigned_to,
        created_by=user_id,
        scheduled_start=payload.scheduled_start,
        scheduled_end=payload.scheduled_end,
        visit_instructions=cleaned_instructions,
        status="Scheduled",
    )

    try:
        db.add(visit)
        db.flush()
        record_visit_history(db, visit, "CREATED", None, user_id, "Site visit scheduled")

        if payload.notify_customer:
            requirement = (
                db.query(BuyerRequirement)
                .filter(
                    BuyerRequirement.id == match.buyer_requirement_id,
                    BuyerRequirement.tenant_id == tenant_id,
                )
                .first()
            )
            portal_user = (
                db.query(CustomerPortalUser)
                .filter(
                    CustomerPortalUser.tenant_id == tenant_id,
                    CustomerPortalUser.contact_id == requirement.contact_id,
                )
                .first()
                if requirement and requirement.contact_id
                else None
            )
            if portal_user:
                notify_customer(
                    db,
                    tenant_id,
                    portal_user.id,
                    "Site visit scheduled",
                    f"A property site visit has been scheduled for {visit.scheduled_start.isoformat()}.",
                    "site_visit",
                    "site_visits",
                    visit.id,
                )

        log_audit(
            db=db,
            tenant_id=tenant_id,
            user_id=user_id,
            action="CREATE",
            module="site_visits",
            record_id=visit.id,
            description="Created a site visit appointment.",
            after_data=audit_data(visit),
        )

        recalculate_lead_for_property_match(db, tenant_id, visit.property_match_id)
        db.commit()
        db.refresh(visit)
        return _serialize_site_visits(db, tenant_id, [visit])[0]

    except Exception:
        db.rollback()
        raise


@router.get("/", response_model=list[SiteVisitResponse])
def list_site_visits(
    visit_status: str | None = Query(default=None, alias="status"),
    assigned_to: UUID | None = Query(default=None),
    property_match_id: UUID | None = Query(default=None),
    scheduled_from: datetime | None = Query(default=None),
    scheduled_to: datetime | None = Query(default=None),
    sort: str | None = Query(default="scheduled"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    permission=Depends(require_permission("site_visit.view")),
):
    tenant_id, _ = get_tenant_and_user(current_user)

    query = db.query(SiteVisit).filter(
        SiteVisit.tenant_id == tenant_id
    )

    if visit_status:
        query = query.filter(SiteVisit.status == visit_status)

    if assigned_to:
        query = query.filter(SiteVisit.assigned_to == assigned_to)

    if property_match_id:
        query = query.filter(
            SiteVisit.property_match_id == property_match_id
        )

    if scheduled_from:
        query = query.filter(
            SiteVisit.scheduled_start >= scheduled_from
        )

    if scheduled_to:
        query = query.filter(
            SiteVisit.scheduled_start <= scheduled_to
        )

    order_col = (
        SiteVisit.created_at.desc()
        if (sort or "").strip().lower() == "newest"
        else SiteVisit.scheduled_start.asc()
    )
    rows = (
        query.order_by(order_col)
        .offset(skip)
        .limit(limit)
        .all()
    )
    return _serialize_site_visits(db, tenant_id, rows)


@router.get("/{visit_id}", response_model=SiteVisitResponse)
def get_site_visit(
    visit_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    permission=Depends(require_permission("site_visit.view")),
):
    tenant_id, _ = get_tenant_and_user(current_user)

    visit = get_visit_or_404(db, visit_id, tenant_id)
    return _serialize_site_visits(db, tenant_id, [visit])[0]


@router.patch("/{visit_id}", response_model=SiteVisitResponse)
def update_site_visit(
    visit_id: UUID,
    payload: SiteVisitUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    permission=Depends(require_permission("site_visit.update")),
):
    tenant_id, user_id = get_tenant_and_user(current_user)

    visit = get_visit_or_404(db, visit_id, tenant_id)
    before_data = audit_data(visit)

    changes = payload.model_dump(exclude_unset=True)

    if not changes:
        return _serialize_site_visits(db, tenant_id, [visit])[0]

    if visit.status in ("Completed", "Cancelled", "No-show"):
        if any(
            field in changes
            for field in (
                "scheduled_start",
                "scheduled_end",
                "assigned_to",
            )
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Completed, cancelled, or no-show visits cannot "
                    "be rescheduled or reassigned."
                ),
            )

    new_start = changes.get(
        "scheduled_start", visit.scheduled_start
    )
    new_end = changes.get(
        "scheduled_end", visit.scheduled_end
    )
    new_assigned_to = changes.get(
        "assigned_to", visit.assigned_to
    )
    new_status = changes.get("status", visit.status)

    if new_start is None or new_end is None or new_end <= new_start:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="scheduled_end must be after scheduled_start.",
        )
    if "assigned_to" in changes:
        validate_assigned_user(
            db,
            tenant_id,
            new_assigned_to,
        )

    rescheduling = (
        "scheduled_start" in changes
        or "scheduled_end" in changes
    )
    confirming_request = (
        visit.status == "Requested"
        and new_status in ("Scheduled", "Rescheduled")
    )
    if (rescheduling or confirming_request) and new_start <= utcnow_naive():
        raise HTTPException(status_code=400, detail="A site visit must be scheduled for a future date and time.")

    if (
        rescheduling or "assigned_to" in changes or confirming_request
    ) and new_status not in ("Cancelled", "Completed", "No-show"):
        validate_no_conflicts(
            db=db,
            tenant_id=tenant_id,
            property_match_id=visit.property_match_id,
            assigned_to=new_assigned_to,
            scheduled_start=new_start,
            scheduled_end=new_end,
            exclude_visit_id=visit.id,
        )

        if rescheduling and "status" not in changes:
            changes["status"] = "Rescheduled"

    if (
        changes.get("status") == "Cancelled"
        and not changes.get("cancellation_reason")
        and not visit.cancellation_reason
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Provide a cancellation_reason when cancelling "
                "a site visit."
            ),
        )

    if (
        changes.get("status") == "Rescheduled"
        and not rescheduling
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Provide a new scheduled_start or scheduled_end "
                "when rescheduling."
            ),
        )

    try:
        for field, value in changes.items():
            setattr(visit, field, value)

        visit.updated_at = utcnow_naive()
        db.flush()
        event_type = "RESCHEDULED" if rescheduling else ("STATUS_CHANGED" if "status" in changes else "UPDATED")
        record_visit_history(db, visit, event_type, before_data, user_id, changes.get("cancellation_reason") or changes.get("buyer_feedback"))

        match = (
            db.query(PropertyMatch).filter(
                PropertyMatch.id == visit.property_match_id,
                PropertyMatch.tenant_id == tenant_id,
            ).first()
            if visit.property_match_id
            else None
        )
        requirement = db.query(BuyerRequirement).filter(BuyerRequirement.id == match.buyer_requirement_id,
            BuyerRequirement.tenant_id == tenant_id).first() if match else None
        portal_user = (
            db.query(CustomerPortalUser)
            .filter(
                CustomerPortalUser.tenant_id == tenant_id,
                CustomerPortalUser.contact_id == requirement.contact_id,
                CustomerPortalUser.status == "Active",
            )
            .first()
            if requirement and requirement.contact_id is not None
            else None
        )
        if portal_user:
            notify_customer(db, tenant_id, portal_user.id, "Site visit updated",
                f"Your site visit status is {visit.status}. Scheduled start: {visit.scheduled_start.isoformat()}.",
                "site_visit", "site_visits", visit.id)

        log_audit(
            db=db,
            tenant_id=tenant_id,
            user_id=user_id,
            action="UPDATE",
            module="site_visits",
            record_id=visit.id,
            description="Updated a site visit appointment.",
            before_data=before_data,
            after_data=audit_data(visit),
        )

        recalculate_lead_for_property_match(db, tenant_id, visit.property_match_id)
        db.commit()
        db.refresh(visit)
        return _serialize_site_visits(db, tenant_id, [visit])[0]

    except Exception:
        db.rollback()
        raise


@router.get("/{visit_id}/images", response_model=list[SiteVisitImageResponse])
def list_site_visit_images(
    visit_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    permission=Depends(require_permission("site_visit.view")),
):
    tenant_id, _ = get_tenant_and_user(current_user)
    get_visit_or_404(db, visit_id, tenant_id)
    return (
        db.query(SiteVisitImage)
        .filter(
            SiteVisitImage.tenant_id == tenant_id,
            SiteVisitImage.site_visit_id == visit_id,
        )
        .order_by(SiteVisitImage.created_at.desc())
        .all()
    )


@router.post(
    "/{visit_id}/images",
    response_model=list[SiteVisitImageResponse],
    status_code=status.HTTP_201_CREATED,
)
async def upload_site_visit_images(
    visit_id: UUID,
    files: list[UploadFile] = File(...),
    caption: str | None = Form(None),
    current_user: dict = Depends(require_active_user),
    permission=Depends(require_permission("site_visit.update")),
    db: Session = Depends(get_db),
):
    tenant_id, user_id = get_tenant_and_user(current_user)
    get_visit_or_404(db, visit_id, tenant_id)

    if not files:
        raise HTTPException(status_code=400, detail="Select at least one image.")

    existing_count = (
        db.query(SiteVisitImage)
        .filter(
            SiteVisitImage.tenant_id == tenant_id,
            SiteVisitImage.site_visit_id == visit_id,
        )
        .count()
    )
    if existing_count + len(files) > _MAX_IMAGES_PER_VISIT:
        raise HTTPException(
            status_code=400,
            detail=f"A site visit can have at most {_MAX_IMAGES_PER_VISIT} photos.",
        )

    cleaned_caption = caption.strip() if isinstance(caption, str) and caption.strip() else None
    uploaded_public_ids: list[str] = []
    created_rows: list[SiteVisitImage] = []

    try:
        for file in files:
            contents = await file.read(_MAX_VISIT_IMAGE_SIZE + 1)
            if not contents:
                raise HTTPException(status_code=400, detail="Please select a valid image.")
            if len(contents) > _MAX_VISIT_IMAGE_SIZE:
                raise HTTPException(status_code=413, detail="Each image must be 5 MB or smaller.")
            if file.content_type not in _ALLOWED_VISIT_IMAGE_TYPES:
                raise HTTPException(status_code=400, detail="Only JPEG, PNG, and WebP images are allowed.")

            try:
                img = Image.open(io.BytesIO(contents))
                img.verify()
                img = Image.open(io.BytesIO(contents))
                if img.format != _ALLOWED_VISIT_IMAGE_TYPES[file.content_type]:
                    raise HTTPException(status_code=400, detail="Image content does not match declared file type.")
            except HTTPException:
                raise
            except (UnidentifiedImageError, OSError):
                raise HTTPException(status_code=400, detail="The uploaded file is not a valid image.")

            public_id = f"visit_{visit_id}_{uuid4().hex}"
            result = cloudinary.uploader.upload(
                io.BytesIO(contents),
                resource_type="image",
                folder="scuilone/site_visits",
                public_id=public_id,
                allowed_formats=["jpg", "jpeg", "png", "webp"],
            )
            url = result.get("secure_url")
            returned_pid = result.get("public_id") or f"scuilone/site_visits/{public_id}"
            if not url:
                raise HTTPException(status_code=502, detail="Photo upload failed. Please try again.")
            uploaded_public_ids.append(returned_pid)

            row = SiteVisitImage(
                tenant_id=tenant_id,
                site_visit_id=visit_id,
                uploaded_by=user_id,
                image_url=url,
                public_id=returned_pid,
                caption=cleaned_caption,
            )
            db.add(row)
            created_rows.append(row)
            await file.close()

        log_audit(
            db=db,
            tenant_id=tenant_id,
            user_id=user_id,
            action="UPDATE",
            module="site_visits",
            record_id=visit_id,
            description=f"Uploaded {len(created_rows)} site visit photo(s).",
        )
        db.commit()
        for row in created_rows:
            db.refresh(row)
        return created_rows
    except HTTPException:
        db.rollback()
        for pid in uploaded_public_ids:
            try:
                cloudinary.uploader.destroy(pid, resource_type="image", invalidate=True)
            except Exception:
                pass
        raise
    except Exception:
        db.rollback()
        for pid in uploaded_public_ids:
            try:
                cloudinary.uploader.destroy(pid, resource_type="image", invalidate=True)
            except Exception:
                pass
        raise HTTPException(status_code=502, detail="Site visit photo upload failed. Please try again.")


@router.delete("/{visit_id}/images/{image_id}")
def delete_site_visit_image(
    visit_id: UUID,
    image_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    permission=Depends(require_permission("site_visit.update")),
):
    tenant_id, user_id = get_tenant_and_user(current_user)
    get_visit_or_404(db, visit_id, tenant_id)
    row = (
        db.query(SiteVisitImage)
        .filter(
            SiteVisitImage.id == image_id,
            SiteVisitImage.site_visit_id == visit_id,
            SiteVisitImage.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Site visit photo not found.")

    pid = row.public_id
    db.delete(row)
    log_audit(
        db=db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="DELETE",
        module="site_visits",
        record_id=visit_id,
        description="Deleted a site visit photo.",
    )
    db.commit()
    try:
        cloudinary.uploader.destroy(pid, resource_type="image", invalidate=True)
    except Exception:
        pass
    return {"message": "Site visit photo deleted."}
