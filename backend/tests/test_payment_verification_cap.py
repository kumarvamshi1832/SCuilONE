"""Verifying a booking payment: only already-verified money counts against the cap.

Regression for a booking left with a duplicate/mistaken payment awaiting a decision:
the genuine token payment must still be verifiable, while over-collection stays blocked.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy.orm import Session

from tests.test_e2e_real_estate_journeys import _create_property


def _waiting_payment(db: Session, tenant_id, booking_id, amount: str, ref: str):
    from app.models.payment import Payment

    p = Payment(
        id=uuid.uuid4(), tenant_id=tenant_id, booking_id=booking_id,
        amount=Decimal(amount), payment_method="Bank Transfer",
        transaction_reference=ref, status="Under Verification",
    )
    db.add(p)
    return p


def test_waiting_duplicates_do_not_block_verifying_the_token(db_session: Session, seed_world, api_client_factory):
    from app.models.booking import Booking

    t1 = seed_world["t1"]
    staff = api_client_factory(staff_ctx=t1["staff_ctx"])
    prop = _create_property(
        db_session, t1["tenant"].id, t1["staff"].id, name="Cap Sale", listing_type="Sale",
        price=Decimal("7500000.00"), price_frequency="One-time",
    )
    r = staff.post("/api/v1/bookings/", json={
        "property_id": str(prop.id), "buyer_name": "Cap Buyer",
        "booking_amount": "500000.00", "agreed_price": "7500000.00",
    })
    assert r.status_code == 201, r.text
    booking = db_session.query(Booking).filter(Booking.id == uuid.UUID(r.json()["id"])).first()

    # Same shape as the real case: 2L + 2L + 5L + 5L all waiting against a 5L token.
    _waiting_payment(db_session, t1["tenant"].id, booking.id, "200000.00", "CAP-A")
    _waiting_payment(db_session, t1["tenant"].id, booking.id, "200000.00", "CAP-B")
    token = _waiting_payment(db_session, t1["tenant"].id, booking.id, "500000.00", "CAP-C")
    dup = _waiting_payment(db_session, t1["tenant"].id, booking.id, "500000.00", "CAP-D")
    db_session.commit()

    ok = staff.post(f"/api/v1/bookings/{booking.id}/payments/{token.id}/decision", json={"status": "Verified"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "Verified"

    db_session.refresh(booking)
    assert booking.status == "Confirmed"  # token covered -> standard booking auto-confirms


def test_pending_booking_still_refuses_more_than_the_token(db_session: Session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    staff = api_client_factory(staff_ctx=t1["staff_ctx"])
    prop = _create_property(
        db_session, t1["tenant"].id, t1["staff"].id, name="Cap Sale 2", listing_type="Sale",
        price=Decimal("7500000.00"), price_frequency="One-time",
    )
    r = staff.post("/api/v1/bookings/", json={
        "property_id": str(prop.id), "buyer_name": "Cap Buyer 2",
        "booking_amount": "500000.00", "agreed_price": "7500000.00",
    })
    assert r.status_code == 201, r.text
    booking_id = uuid.UUID(r.json()["id"])

    first = _waiting_payment(db_session, t1["tenant"].id, booking_id, "200000.00", "CAP2-A")
    too_big = _waiting_payment(db_session, t1["tenant"].id, booking_id, "400000.00", "CAP2-B")
    db_session.commit()

    assert staff.post(
        f"/api/v1/bookings/{booking_id}/payments/{first.id}/decision", json={"status": "Verified"}
    ).status_code == 200

    # 2L verified + 4L would pass the 5L token while the booking is still pending.
    blocked = staff.post(f"/api/v1/bookings/{booking_id}/payments/{too_big.id}/decision", json={"status": "Verified"})
    assert blocked.status_code == 409
    detail = blocked.json()["detail"]
    assert "₹5,00,000" in detail and "₹2,00,000" in detail and "₹3,00,000" in detail


def _agency_sale_ready_for_token(db_session, *, sign_agreement: bool):
    """Company + connected agency + approved sale booking request (optionally signed) + token evidence."""
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    from app.models.agency import CompanyAgencyConnection
    from app.models.property import Property
    from app.models.tenant import Tenant
    from app.models.user import User
    from app.services.agency_collaboration import (
        activate_connection,
        complete_invitation_onboarding,
        create_company_agency_invitation,
        provision_real_estate_business_entities,
        sign_agreement_version,
    )
    from app.services.agency_workflow import (
        agency_request_site_visit,
        agency_submit_sale_booking_request,
        company_decide_sale_booking_request,
        company_decide_site_visit,
        create_agency_lead,
        record_site_visit_feedback,
        sign_agency_sale_agreement,
        submit_agency_payment_evidence,
    )

    suffix = uuid.uuid4().hex[:8]
    company = Tenant(id=uuid.uuid4(), name=f"Cap Co {suffix}", industry="Real Estate", business_type="real_estate_company", status="Active")
    db_session.add(company)
    db_session.flush()
    admin = User(id=uuid.uuid4(), tenant_id=company.id, full_name="Cap Admin", email=f"admin-{suffix}@cap.in", password="x", status="Active")
    db_session.add(admin)
    db_session.flush()
    provision_real_estate_business_entities(db_session, company, admin)
    prop = Property(
        id=uuid.uuid4(), tenant_id=company.id, name=f"Vanya {suffix}", property_type="Apartment", listing_type="Sale",
        address="Hyderabad", city="Hyderabad", state="Telangana", country="India", price=Decimal("7500000.00"), status="Available",
    )
    db_session.add(prop)
    db_session.commit()

    _, tok, _, _ = create_company_agency_invitation(
        db_session, company.id, admin.id,
        SimpleNamespace(
            agency_name=f"Edge {suffix}", contact_name="Sai", email=f"edge-{suffix}@agency.in", phone="+919800000000",
            business_details=None, can_sale=True, can_rent=False, can_lease=False, sharing_scope="all_eligible", property_ids=[],
            commission_terms=SimpleNamespace(model_dump=lambda mode="json": {"sale": {"structure": "percentage", "value": "2.00"}}),
            responsibilities={}, agreement_text="Terms", start_date=None, expiry_date=None, termination_notice_days=30, expires_in_hours=72,
        ),
    )
    ob = complete_invitation_onboarding(
        db_session,
        SimpleNamespace(token=tok, onboarding_choice="free_external", password="StrongAgencyPassword!2026", full_name="Sai",
                        rera_registration_number="TS-99", city="Hyderabad", state="Telangana", office_address="Hyderabad"),
    )
    agency_id = uuid.UUID(ob["agency_id"])
    ctx = {"agency_id": agency_id, "actor_id": ob["member"].id, "operating_mode": "free_external", "role": "agency_owner"}
    conn = db_session.query(CompanyAgencyConnection).filter(CompanyAgencyConnection.id == uuid.UUID(ob["connection_id"])).first()
    sign_agreement_version(db_session, conn, "agency", ob["member"].id, "Sai")
    sign_agreement_version(db_session, conn, "company", admin.id, "Cap Admin")
    activate_connection(db_session, company.id, admin.id, conn.id)
    db_session.commit()

    buyer_email = f"sukumar-{suffix}@buyer.in"
    lead = create_agency_lead(db_session, ctx, SimpleNamespace(full_name="Sukumar", email=buyer_email, phone="+919811112222",
                                                              source="Referral", notes="", customer_consent_given=True))
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    visit = agency_request_site_visit(db_session, ctx, SimpleNamespace(connection_id=conn.id, property_id=prop.id, agency_lead_id=lead.id,
                                                                      scheduled_start=now + timedelta(days=1), scheduled_end=now + timedelta(days=1, hours=1), notes=""))
    company_decide_site_visit(db_session, company.id, admin.id, visit.id, SimpleNamespace(decision="Approve", assigned_to=admin.id,
                              scheduled_start=None, scheduled_end=None, visit_instructions="", reason=None))
    record_site_visit_feedback(db_session, visit, "agency", ctx["actor_id"], SimpleNamespace(feedback="Liked it", interest_level="High", mark_completed=True))

    sale_req = agency_submit_sale_booking_request(db_session, ctx, SimpleNamespace(
        connection_id=conn.id, property_id=prop.id, agency_lead_id=lead.id, agency_requirement_id=None, accepted_offer_id=None,
        proposed_price=Decimal("7500000"), booking_amount=Decimal("500000"), payment_preference="Installments",
        customer_consent_confirmed=True, agency_notes="",
    ))
    company_decide_sale_booking_request(db_session, company.id, admin.id, sale_req.id, SimpleNamespace(
        decision="Approve", agreed_price=Decimal("7500000"), booking_amount=Decimal("500000"), hold_hours=48,
        payment_instructions="NEFT", agreement_text="Sale agreement", company_notes="", rejection_reason=None,
    ))
    if sign_agreement:
        sign_agency_sale_agreement(db_session, agency_id, sale_req.id, "Sukumar")
    pay = submit_agency_payment_evidence(db_session, agency_id, sale_req.id, SimpleNamespace(
        amount=Decimal("500000"), payment_method="Bank Transfer", transaction_reference=f"UTR-{suffix}", installment_id=None, notes="Token",
    ))
    db_session.commit()
    return SimpleNamespace(company=company, admin=admin, prop=prop, sale_req=sale_req, payment=pay, agency_id=agency_id, buyer_email=buyer_email)


def _verify_from_payments_screen(db_session, world):
    from app.routes.payments import decide_payment
    from app.schemas.payment import PaymentDecision

    return decide_payment(
        booking_id=world.sale_req.booking_id,
        payment_id=world.payment.id,
        payload=PaymentDecision(status="Verified"),
        db=db_session,
        current_user={"tenant_id": str(world.company.id), "user_id": str(world.admin.id)},
        _permission=None,
    )


def test_verifying_agency_token_from_payments_screen_runs_the_agency_confirmation(db_session):
    from app.models.agency import AgencyNotification
    from app.models.booking import Booking
    from app.models.contact import Contact

    world = _agency_sale_ready_for_token(db_session, sign_agreement=True)
    _verify_from_payments_screen(db_session, world)

    booking = db_session.query(Booking).filter(Booking.id == world.sale_req.booking_id).first()
    db_session.refresh(world.sale_req)
    db_session.refresh(world.prop)
    assert booking.status == "Confirmed"
    assert world.sale_req.status == "Confirmed"
    assert world.prop.status == "Booked"
    contact = db_session.query(Contact).filter(Contact.tenant_id == world.company.id, Contact.email == world.buyer_email).first()
    assert contact is not None and contact.full_name == "Sukumar"
    assert db_session.query(AgencyNotification).filter(
        AgencyNotification.agency_id == world.agency_id, AgencyNotification.event_type == "payment_verified"
    ).count() >= 1


def test_agency_token_without_signed_agreement_keeps_booking_pending(db_session):
    from app.models.booking import Booking
    from app.models.contact import Contact

    world = _agency_sale_ready_for_token(db_session, sign_agreement=False)
    _verify_from_payments_screen(db_session, world)

    booking = db_session.query(Booking).filter(Booking.id == world.sale_req.booking_id).first()
    assert booking.status == "Pending"
    # The buyer's contact is created when the company approves the request (not at confirmation),
    # exactly once, and linked to this still-pending booking.
    contacts = db_session.query(Contact).filter(Contact.tenant_id == world.company.id, Contact.email == world.buyer_email).all()
    assert len(contacts) == 1
    assert booking.contact_id == contacts[0].id


def test_agency_summary_shows_company_instalments_and_instalment_payments_are_checked(db_session):
    from datetime import date, timedelta
    from types import SimpleNamespace

    import pytest
    from fastapi import HTTPException

    from app.models.payment_plan import PaymentPlan, PaymentPlanInstallment
    from app.services.agency_workflow import get_agency_booking_payment_summary, submit_agency_payment_evidence

    world = _agency_sale_ready_for_token(db_session, sign_agreement=True)
    _verify_from_payments_screen(db_session, world)  # token verified -> booking confirmed

    plan = PaymentPlan(
        id=uuid.uuid4(), tenant_id=world.company.id, booking_id=world.sale_req.booking_id,
        total_amount=Decimal("7000000.00"), status="Active", created_by=world.admin.id,
    )
    db_session.add(plan)
    db_session.flush()
    first = PaymentPlanInstallment(
        id=uuid.uuid4(), tenant_id=world.company.id, payment_plan_id=plan.id, sequence=1,
        name="Instalment 1", amount=Decimal("3500000.00"), due_date=date.today() + timedelta(days=30),
    )
    second = PaymentPlanInstallment(
        id=uuid.uuid4(), tenant_id=world.company.id, payment_plan_id=plan.id, sequence=2,
        name="Instalment 2", amount=Decimal("3500000.00"), due_date=date.today() + timedelta(days=60),
    )
    db_session.add_all([first, second])
    db_session.commit()

    summary = get_agency_booking_payment_summary(db_session, world.agency_id, world.sale_req.booking_id)
    assert summary["payment_preference"] == "Installments"
    assert [i["name"] for i in summary["installments"]] == ["Instalment 1", "Instalment 2"]
    assert summary["installments"][0]["payable_amount"] == "3500000.00"

    def pay(amount, inst_id, ref):
        return submit_agency_payment_evidence(db_session, world.agency_id, world.sale_req.id, SimpleNamespace(
            amount=Decimal(amount), payment_method="Bank Transfer", transaction_reference=ref, installment_id=inst_id, notes=None,
        ))

    pay("1000000", first.id, f"INST-OK-{uuid.uuid4().hex[:6]}")
    db_session.commit()
    summary = get_agency_booking_payment_summary(db_session, world.agency_id, world.sale_req.booking_id)
    assert summary["installments"][0]["pending_amount"] == "1000000.00"
    assert summary["installments"][0]["payable_amount"] == "2500000.00"

    with pytest.raises(HTTPException) as too_much:
        pay("3000000", first.id, f"INST-BIG-{uuid.uuid4().hex[:6]}")
    assert too_much.value.status_code == 409

    with pytest.raises(HTTPException) as wrong:
        pay("1000", uuid.uuid4(), f"INST-BAD-{uuid.uuid4().hex[:6]}")
    assert wrong.value.status_code == 404
