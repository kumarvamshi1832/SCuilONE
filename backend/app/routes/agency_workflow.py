"""API routes for Bundle 2 (Phases 5–10):
- Phase 5: Agency Dashboard, Company Dashboard & Capped Team Management
- Phase 6: Private Agency Leads, Requirements, Cross-Company Matching & Shortlists
- Phase 7: Multi-Party Site Visits & Company-Controlled Offers
- Phase 8 & 9: Agency Sale Booking Requests, Holds, Agreements, Payment Evidence & Company-Finance Verification
- Phase 10: Entity-Aware After-Sales Support Routing
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.agency_auth import require_agency_actor, require_real_estate_company
from app.core.dependencies import get_db
from app.core.timeutils import utcnow_naive
from app.models.agency import Agency
from app.models.agency_workflow import AgencyLead, AgencyRequirement, AgencySaleBookingRequest, AgencyShortlist
from app.models.booking import Booking
from app.models.property import Property
from app.models.site_visit import SiteVisit
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.agency_workflow import (
    AgencyLeadCreateIn,
    AgencyLeadUpdateIn,
    AgencyOfferCreateIn,
    AgencyPaymentEvidenceIn,
    AgencyRequirementCreateIn,
    AgencyRequirementUpdateIn,
    AgencySaleBookingRequestCreateIn,
    AgencyShortlistAddIn,
    AgencySiteVisitRequestIn,
    AgencyTeamMemberCreateIn,
    CompanyOfferDecisionIn,
    CompanyPaymentVerifyIn,
    CompanySaleBookingDecisionIn,
    CompanySiteVisitDecisionIn,
    EntityAwareSupportCreateIn,
    SaleAgreementSignIn,
    SiteVisitFeedbackIn,
)
from app.services.agency_workflow import (
    add_agency_shortlist,
    add_agency_team_member,
    agency_request_site_visit,
    agency_submit_offer,
    agency_submit_sale_booking_request,
    company_confirm_agency_sale_booking,
    company_decide_offer,
    company_decide_sale_booking_request,
    company_decide_site_visit,
    company_verify_booking_payment,
    create_agency_lead,
    create_agency_requirement,
    get_agency_booking_payment_summary,
    get_agency_dashboard_summary,
    get_company_dashboard_summary,
    match_agency_requirement_across_companies,
    record_site_visit_feedback,
    route_after_sales_service_request,
    sign_agency_sale_agreement,
    submit_agency_payment_evidence,
)

router = APIRouter(tags=["Real Estate Collaborative Workflows"])
extensions_router = APIRouter(tags=["Real Estate Collaborative Workflow Extensions"])


# --- Phase 5: Dashboards & Team ---

@router.get("/api/v1/agency-dashboard/summary")
def agency_dashboard(agency_ctx: dict = Depends(require_agency_actor), db: Session = Depends(get_db)):
    return get_agency_dashboard_summary(db, agency_ctx)


@router.get("/api/v1/company-dashboard/summary")
def company_dashboard(company_ctx: dict = Depends(require_real_estate_company), db: Session = Depends(get_db)):
    return get_company_dashboard_summary(db, company_ctx["tenant_uuid"])


@router.post("/api/v1/agency/team-members", status_code=201)
def create_agency_member(
    payload: AgencyTeamMemberCreateIn,
    agency_ctx: dict = Depends(require_agency_actor),
    db: Session = Depends(get_db),
):
    member = add_agency_team_member(db, agency_ctx, payload)
    db.commit()
    return {"id": str(member.id), "full_name": member.full_name, "email": member.email, "role": member.role, "status": member.status}


# --- Phase 6: Leads, Requirements, Matching & Shortlists ---

@router.post("/api/v1/agency/leads", status_code=201)
def post_agency_lead(payload: AgencyLeadCreateIn, agency_ctx: dict = Depends(require_agency_actor), db: Session = Depends(get_db)):
    lead = create_agency_lead(db, agency_ctx, payload)
    db.commit()
    return {"id": str(lead.id), "full_name": lead.full_name, "status": lead.status}


def _serialize_agency_lead(r: AgencyLead) -> dict:
    return {
        "id": str(r.id),
        "agency_id": str(r.agency_id),
        "full_name": r.full_name,
        "email": r.email,
        "phone": r.phone,
        "source": r.source,
        "status": r.status,
        "notes": r.notes,
        "customer_consent_given": r.customer_consent_given_at is not None,
        "customer_consent_given_at": r.customer_consent_given_at.isoformat() if r.customer_consent_given_at else None,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


def _serialize_agency_requirement(r: AgencyRequirement, lead_name: str | None = None) -> dict:
    return {
        "id": str(r.id),
        "agency_id": str(r.agency_id),
        "agency_lead_id": str(r.agency_lead_id),
        "lead_name": lead_name,
        "transaction_type": r.transaction_type,
        "property_type": r.property_type,
        "city": r.city,
        "preferred_locality": r.preferred_locality,
        "bedrooms": r.bedrooms,
        "min_budget": str(r.min_budget) if r.min_budget is not None else None,
        "max_budget": str(r.max_budget) if r.max_budget is not None else None,
        "min_area": str(r.min_area) if r.min_area is not None else None,
        "max_area": str(r.max_area) if r.max_area is not None else None,
        "preferred_amenities": r.preferred_amenities,
        "lease_duration_months": r.lease_duration_months,
        "lock_in_months": r.lock_in_months,
        "notes": r.notes,
        "status": r.status,
        "revision_number": r.revision_number,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


@router.get("/api/v1/agency/leads")
def list_agency_leads(agency_ctx: dict = Depends(require_agency_actor), db: Session = Depends(get_db)):
    rows = db.query(AgencyLead).filter(AgencyLead.agency_id == agency_ctx["agency_id"]).order_by(AgencyLead.created_at.desc()).all()
    return {"items": [_serialize_agency_lead(r) for r in rows]}


@extensions_router.patch("/api/v1/agency/leads/{lead_id}")
def patch_agency_lead(
    lead_id: UUID,
    payload: AgencyLeadUpdateIn,
    agency_ctx: dict = Depends(require_agency_actor),
    db: Session = Depends(get_db),
):
    row = (
        db.query(AgencyLead)
        .filter(AgencyLead.id == lead_id, AgencyLead.agency_id == agency_ctx["agency_id"])
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Agency lead not found.")
    changes = payload.model_dump(exclude_unset=True)
    consent = changes.pop("customer_consent_given", None)
    for k, v in changes.items():
        if k == "full_name" and v is not None:
            v = v.strip()
        setattr(row, k, v)
    if consent is True and row.customer_consent_given_at is None:
        row.customer_consent_given_at = utcnow_naive()
    elif consent is False:
        row.customer_consent_given_at = None
    db.commit()
    db.refresh(row)
    return _serialize_agency_lead(row)


@extensions_router.delete("/api/v1/agency/leads/{lead_id}")
def remove_agency_lead(
    lead_id: UUID,
    agency_ctx: dict = Depends(require_agency_actor),
    db: Session = Depends(get_db),
):
    row = (
        db.query(AgencyLead)
        .filter(AgencyLead.id == lead_id, AgencyLead.agency_id == agency_ctx["agency_id"])
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Agency lead not found.")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": str(lead_id)}


@extensions_router.get("/api/v1/agency/requirements")
def list_agency_requirements(
    agency_lead_id: UUID | None = Query(default=None),
    agency_ctx: dict = Depends(require_agency_actor),
    db: Session = Depends(get_db),
):
    q = (
        db.query(AgencyRequirement, AgencyLead.full_name)
        .join(AgencyLead, AgencyLead.id == AgencyRequirement.agency_lead_id)
        .filter(AgencyRequirement.agency_id == agency_ctx["agency_id"])
    )
    if agency_lead_id is not None:
        q = q.filter(AgencyRequirement.agency_lead_id == agency_lead_id)
    rows = q.order_by(AgencyRequirement.created_at.desc()).all()
    items = [_serialize_agency_requirement(req, lead_name) for req, lead_name in rows]
    return {"items": items, "total": len(items)}


@router.post("/api/v1/agency/requirements", status_code=201)
def post_agency_requirement(payload: AgencyRequirementCreateIn, agency_ctx: dict = Depends(require_agency_actor), db: Session = Depends(get_db)):
    req = create_agency_requirement(db, agency_ctx, payload)
    db.commit()
    return {"id": str(req.id), "agency_lead_id": str(req.agency_lead_id), "transaction_type": req.transaction_type, "revision_number": req.revision_number}


@extensions_router.patch("/api/v1/agency/requirements/{requirement_id}")
def patch_agency_requirement(
    requirement_id: UUID,
    payload: AgencyRequirementUpdateIn,
    agency_ctx: dict = Depends(require_agency_actor),
    db: Session = Depends(get_db),
):
    row = (
        db.query(AgencyRequirement)
        .filter(AgencyRequirement.id == requirement_id, AgencyRequirement.agency_id == agency_ctx["agency_id"])
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Agency requirement not found.")
    changes = payload.model_dump(exclude_unset=True)
    new_min = changes.get("min_budget", row.min_budget)
    new_max = changes.get("max_budget", row.max_budget)
    if new_min is not None and new_max is not None and new_min > new_max:
        raise HTTPException(status_code=422, detail="min_budget cannot exceed max_budget.")
    for k, v in changes.items():
        setattr(row, k, v)
    row.revision_number = int(row.revision_number or 1) + 1
    db.commit()
    db.refresh(row)
    lead = db.query(AgencyLead).filter(AgencyLead.id == row.agency_lead_id).first()
    return _serialize_agency_requirement(row, lead.full_name if lead else None)


@extensions_router.delete("/api/v1/agency/requirements/{requirement_id}")
def remove_agency_requirement(
    requirement_id: UUID,
    agency_ctx: dict = Depends(require_agency_actor),
    db: Session = Depends(get_db),
):
    row = (
        db.query(AgencyRequirement)
        .filter(AgencyRequirement.id == requirement_id, AgencyRequirement.agency_id == agency_ctx["agency_id"])
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Agency requirement not found.")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": str(requirement_id)}


@extensions_router.get("/api/v1/agency/shortlists")
def list_agency_shortlists(
    agency_ctx: dict = Depends(require_agency_actor),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(AgencyShortlist)
        .filter(AgencyShortlist.agency_id == agency_ctx["agency_id"])
        .order_by(AgencyShortlist.created_at.desc())
        .all()
    )
    items = [
        {
            "id": str(s.id),
            "agency_requirement_id": str(s.agency_requirement_id),
            "agency_lead_id": str(s.agency_lead_id),
            "property_id": str(s.property_id),
            "connection_id": str(s.connection_id) if s.connection_id else None,
            "source_type": "connected_company" if s.connection_id else "own_agency",
            "status": s.status,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in rows
    ]
    return {"items": items, "total": len(items)}


@extensions_router.get("/api/v1/agency/own-site-visits")
def list_agency_own_site_visits(
    agency_ctx: dict = Depends(require_agency_actor),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(SiteVisit)
        .filter(SiteVisit.source_agency_id == agency_ctx["agency_id"])
        .order_by(SiteVisit.scheduled_start.desc())
        .all()
    )
    items = []
    for v in rows:
        prop = db.query(Property).filter(Property.id == v.property_id).first() if v.property_id else None
        tenant = db.query(Tenant).filter(Tenant.id == v.tenant_id).first()
        lead = db.query(AgencyLead).filter(AgencyLead.id == v.agency_lead_id).first() if v.agency_lead_id else None
        assignee = db.query(User).filter(User.id == v.assigned_to).first() if v.assigned_to else None
        location_parts = [p for p in [prop.city if prop else None, prop.state if prop else None] if p]
        items.append({
            "id": str(v.id),
            "property_id": str(v.property_id) if v.property_id else "",
            "property_name": prop.name if prop and prop.name else "Property",
            "property_location": ", ".join(location_parts) if location_parts else "",
            "company_name": tenant.name if tenant else "",
            "agency_lead_id": str(v.agency_lead_id) if v.agency_lead_id else None,
            "lead_name": lead.full_name if lead else v.customer_name,
            "scheduled_start": v.scheduled_start.isoformat() if v.scheduled_start else "",
            "scheduled_end": v.scheduled_end.isoformat() if v.scheduled_end else "",
            "status": v.status,
            "company_approval_status": v.company_approval_status,
            "assigned_to_name": assignee.full_name if assignee else None,
            "visit_instructions": v.visit_instructions,
            "cancellation_reason": v.cancellation_reason,
            "agency_feedback": v.agency_feedback,
            "interest_level": v.interest_level,
            "updated_at": v.updated_at.isoformat() if v.updated_at else None,
        })
    return {"items": items, "total": len(items)}


@router.get("/api/v1/agency/requirements/{requirement_id}/matches")
def get_cross_company_matches(requirement_id: UUID, agency_ctx: dict = Depends(require_agency_actor), db: Session = Depends(get_db)):
    items = match_agency_requirement_across_companies(db, agency_ctx["agency_id"], requirement_id)
    return {"items": items, "total": len(items)}


@router.post("/api/v1/agency/shortlists", status_code=201)
def post_agency_shortlist(payload: AgencyShortlistAddIn, agency_ctx: dict = Depends(require_agency_actor), db: Session = Depends(get_db)):
    row = add_agency_shortlist(db, agency_ctx, payload)
    db.commit()
    return {"id": str(row.id), "property_id": str(row.property_id), "status": row.status}


# --- Phase 7: Multi-Party Site Visits & Company-Controlled Offers ---

@router.post("/api/v1/agency/site-visits/request", status_code=201)
def post_agency_site_visit(payload: AgencySiteVisitRequestIn, agency_ctx: dict = Depends(require_agency_actor), db: Session = Depends(get_db)):
    visit = agency_request_site_visit(db, agency_ctx, payload)
    db.commit()
    return {"id": str(visit.id), "company_approval_status": visit.company_approval_status, "status": visit.status}


@router.post("/api/v1/company/site-visits/{visit_id}/decision")
def post_company_site_visit_decision(
    visit_id: UUID,
    payload: CompanySiteVisitDecisionIn,
    company_ctx: dict = Depends(require_real_estate_company),
    db: Session = Depends(get_db),
):
    visit = company_decide_site_visit(db, company_ctx["tenant_uuid"], company_ctx["user_uuid"], visit_id, payload)
    db.commit()
    return {"id": str(visit.id), "company_approval_status": visit.company_approval_status, "status": visit.status}


@router.post("/api/v1/agency/site-visits/{visit_id}/feedback")
def post_agency_visit_feedback(
    visit_id: UUID,
    payload: SiteVisitFeedbackIn,
    agency_ctx: dict = Depends(require_agency_actor),
    db: Session = Depends(get_db),
):
    visit = db.query(SiteVisit).filter(SiteVisit.id == visit_id, SiteVisit.source_agency_id == agency_ctx["agency_id"]).first()
    if not visit:
        raise HTTPException(status_code=404, detail="Site visit not found.")
    record_site_visit_feedback(db, visit, "agency", agency_ctx["actor_id"], payload)
    db.commit()
    return {"id": str(visit.id), "status": visit.status, "agency_feedback": visit.agency_feedback}


@router.post("/api/v1/company/site-visits/{visit_id}/feedback")
def post_company_visit_feedback(
    visit_id: UUID,
    payload: SiteVisitFeedbackIn,
    company_ctx: dict = Depends(require_real_estate_company),
    db: Session = Depends(get_db),
):
    visit = db.query(SiteVisit).filter(SiteVisit.id == visit_id, SiteVisit.tenant_id == company_ctx["tenant_uuid"]).first()
    if not visit:
        raise HTTPException(status_code=404, detail="Site visit not found.")
    record_site_visit_feedback(db, visit, "company", company_ctx["user_uuid"], payload)
    db.commit()
    return {"id": str(visit.id), "status": visit.status, "company_feedback": visit.company_feedback}


@router.post("/api/v1/agency/offers", status_code=201)
def post_agency_offer(payload: AgencyOfferCreateIn, agency_ctx: dict = Depends(require_agency_actor), db: Session = Depends(get_db)):
    offer = agency_submit_offer(db, agency_ctx, payload)
    db.commit()
    return {"id": str(offer.id), "offered_price": str(offer.offered_price), "status": offer.status, "version_number": offer.version_number}


@router.post("/api/v1/company/offers/{offer_id}/decision")
def post_company_offer_decision(
    offer_id: UUID,
    payload: CompanyOfferDecisionIn,
    company_ctx: dict = Depends(require_real_estate_company),
    db: Session = Depends(get_db),
):
    offer = company_decide_offer(db, company_ctx["tenant_uuid"], company_ctx["user_uuid"], offer_id, payload)
    db.commit()
    return {"id": str(offer.id), "offered_price": str(offer.offered_price), "status": offer.status, "offer_type": offer.offer_type, "version_number": offer.version_number}


# --- Phase 8 & 9: Agency Sale Booking Requests, Agreements & Finance-Only Payment Verification ---

def _serialize_sale_booking_request(db: Session, r: AgencySaleBookingRequest) -> dict:
    agency = db.query(Agency).filter(Agency.id == r.source_agency_id).first()
    prop = db.query(Property).filter(Property.id == r.property_id).first()
    booking = db.query(Booking).filter(Booking.id == r.booking_id).first() if r.booking_id else None
    return {
        "id": str(r.id),
        "request_reference": f"SBR-{str(r.id)[:8].upper()}",
        "status": r.status,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "reviewed_at": r.company_reviewed_at.isoformat() if r.company_reviewed_at else None,
        "agency": {
            "id": str(r.source_agency_id),
            "name": agency.display_name if agency else None,
            "contact_name": None,
        },
        "property": {
            "id": str(r.property_id),
            "name": prop.name if prop else None,
            "city": prop.city if prop else None,
            "unit_number": prop.unit_number if prop else None,
            "status": prop.status if prop else None,
        },
        "buyer": {
            "name": r.customer_name,
            "email": r.customer_email,
            "phone": r.customer_phone,
            "alternate_phone": None,
            "address": None,
        },
        "proposed_price": str(r.proposed_price),
        "booking_amount": str(r.booking_amount),
        "payment_preference": r.payment_preference,
        "hold_expires_at": r.hold_expires_at.isoformat() if r.hold_expires_at else None,
        "agreement_status": r.agreement_status,
        "rejection_reason": r.rejection_reason,
        "booking_id": str(r.booking_id) if r.booking_id else None,
        "booking_reference": f"BK-{str(booking.id)[:8].upper()}" if booking else None,
        "booking_status": booking.status if booking else None,
        "agreed_price": str(booking.agreed_price) if booking else None,
        "confirmed_booking_amount": str(booking.booking_amount) if booking else None,
        "agency_notes": r.agency_notes,
        "company_notes": r.company_notes,
        "payment_instructions": r.payment_instructions,
        "agency_lead_id": str(r.agency_lead_id),
    }


@extensions_router.get("/api/v1/agency/sale-booking-requests")
def list_agency_sale_booking_requests(
    status: str | None = Query(default=None),
    agency_ctx: dict = Depends(require_agency_actor),
    db: Session = Depends(get_db),
):
    q = db.query(AgencySaleBookingRequest).filter(AgencySaleBookingRequest.source_agency_id == agency_ctx["agency_id"])
    if status:
        q = q.filter(AgencySaleBookingRequest.status == status)
    rows = q.order_by(AgencySaleBookingRequest.created_at.desc()).all()
    return {"items": [_serialize_sale_booking_request(db, r) for r in rows]}


@extensions_router.get("/api/v1/company/agency-booking-requests")
def list_company_agency_booking_requests(
    status: str | None = Query(default=None),
    company_ctx: dict = Depends(require_real_estate_company),
    db: Session = Depends(get_db),
):
    q = db.query(AgencySaleBookingRequest).filter(AgencySaleBookingRequest.company_tenant_id == company_ctx["tenant_uuid"])
    if status:
        q = q.filter(AgencySaleBookingRequest.status == status)
    rows = q.order_by(AgencySaleBookingRequest.created_at.desc()).all()
    return {"items": [_serialize_sale_booking_request(db, r) for r in rows]}


@router.post("/api/v1/agency/sale-booking-requests", status_code=201)
def post_agency_sale_booking_request(
    payload: AgencySaleBookingRequestCreateIn,
    agency_ctx: dict = Depends(require_agency_actor),
    db: Session = Depends(get_db),
):
    req = agency_submit_sale_booking_request(db, agency_ctx, payload)
    db.commit()
    return {"id": str(req.id), "status": req.status, "property_id": str(req.property_id)}


@router.post("/api/v1/company/agency-booking-requests/{request_id}/decision")
def post_company_sale_booking_decision(
    request_id: UUID,
    payload: CompanySaleBookingDecisionIn,
    company_ctx: dict = Depends(require_real_estate_company),
    db: Session = Depends(get_db),
):
    req = company_decide_sale_booking_request(db, company_ctx["tenant_uuid"], company_ctx["user_uuid"], request_id, payload)
    db.commit()
    return {
        "id": str(req.id),
        "status": req.status,
        "booking_id": str(req.booking_id) if req.booking_id else None,
        "hold_expires_at": req.hold_expires_at.isoformat() if req.hold_expires_at else None,
        "agreement_status": req.agreement_status,
    }


@router.post("/api/v1/agency/sale-booking-requests/{request_id}/sign-agreement")
def post_agency_sign_sale_agreement(
    request_id: UUID,
    payload: SaleAgreementSignIn,
    agency_ctx: dict = Depends(require_agency_actor),
    db: Session = Depends(get_db),
):
    req = sign_agency_sale_agreement(db, agency_ctx["agency_id"], request_id, payload.customer_signed_name)
    db.commit()
    return {"id": str(req.id), "agreement_status": req.agreement_status, "customer_signed_name": req.customer_signed_name}


@router.post("/api/v1/agency/sale-booking-requests/{request_id}/payment-evidence", status_code=201)
def post_agency_payment_evidence(
    request_id: UUID,
    payload: AgencyPaymentEvidenceIn,
    agency_ctx: dict = Depends(require_agency_actor),
    db: Session = Depends(get_db),
):
    payment = submit_agency_payment_evidence(db, agency_ctx["agency_id"], request_id, payload)
    db.commit()
    return {"payment_id": str(payment.id), "status": payment.status, "amount": str(payment.amount)}


@router.post("/api/v1/company/payments/{payment_id}/verify")
def post_company_verify_payment(
    payment_id: UUID,
    payload: CompanyPaymentVerifyIn,
    company_ctx: dict = Depends(require_real_estate_company),
    db: Session = Depends(get_db),
):
    payment = company_verify_booking_payment(db, company_ctx["tenant_uuid"], company_ctx["user_uuid"], payment_id, payload)
    db.commit()
    return {"payment_id": str(payment.id), "status": payment.status}


@router.post("/api/v1/company/agency-booking-requests/{request_id}/confirm")
def post_company_confirm_sale_booking(
    request_id: UUID,
    company_ctx: dict = Depends(require_real_estate_company),
    db: Session = Depends(get_db),
):
    booking = company_confirm_agency_sale_booking(db, company_ctx["tenant_uuid"], company_ctx["user_uuid"], request_id)
    db.commit()
    auto_cid = getattr(booking, "_auto_contact_id", None)
    return {"booking_id": str(booking.id), "status": booking.status, "contact_id": str(auto_cid) if auto_cid else None}


@router.get("/api/v1/agency/bookings/{booking_id}/payment-summary")
def get_agency_booking_payments(
    booking_id: UUID,
    agency_ctx: dict = Depends(require_agency_actor),
    db: Session = Depends(get_db),
):
    return get_agency_booking_payment_summary(db, agency_ctx["agency_id"], booking_id)


# --- Phase 10: Entity-Aware After-Sales Support Routing ---

@router.post("/api/v1/company/after-sales/support-requests", status_code=201)
def post_routed_support_request(
    payload: EntityAwareSupportCreateIn,
    company_ctx: dict = Depends(require_real_estate_company),
    db: Session = Depends(get_db),
):
    req = route_after_sales_service_request(db, company_ctx["tenant_uuid"], None, payload)
    db.commit()
    return {
        "id": str(req.id),
        "category": req.category,
        "responsible_entity_type": req.responsible_entity_type,
        "responsible_agency_id": str(req.responsible_agency_id) if req.responsible_agency_id else None,
        "agency_assist_allowed": req.agency_assist_allowed,
        "status": req.status,
    }
