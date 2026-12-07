"""Agency booking request -> tenant approval -> buyer Contact -> portal invitation -> portal booking & payments.

Runs over HTTP with real agency and customer-portal tokens against the test database.
Covers: buyer details on the request, tenant-side listing, contact creation at approval,
idempotent re-approval, existing-contact reuse, rejected requests, invitation (sent, failed,
already registered), customer registration and login, the customer's booking and instalment
view, payment verification and remaining balance, and tenant / customer isolation.
"""
from __future__ import annotations

import re
import uuid
from decimal import Decimal

from tests.test_all_phases_1_to_14_endpoints import _bootstrap_active_connection_http, _make_property


def _grant(db_session, *names: str) -> None:
    from app.models.permission import Permission
    from app.models.role import Role
    from app.models.role_permission import RolePermission

    owner = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    for name in names:
        perm = db_session.query(Permission).filter(Permission.name == name).first()
        if not perm:
            perm = Permission(id=uuid.uuid4(), name=name, description=name)
            db_session.add(perm)
            db_session.flush()
        exists = (
            db_session.query(RolePermission)
            .filter(RolePermission.role_id == owner.id, RolePermission.permission_id == perm.id)
            .first()
        )
        if not exists:
            db_session.add(RolePermission(role_id=owner.id, permission_id=perm.id))
    db_session.commit()


def _with_contacts_db(client, db_session):
    from app.routes import contacts as contacts_route

    def _override_db():
        yield db_session

    client._overrides[contacts_route.get_db] = _override_db
    return client


def _new_lead(anon, headers, name, email, phone=None) -> str:
    body = {"full_name": name, "email": email, "customer_consent_given": True}
    if phone:
        body["phone"] = phone
    res = anon.post("/api/v1/agency/leads", headers=headers, json=body)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _sale_request(anon, headers, conn_id, prop_id, lead_id, **buyer):
    body = {
        "connection_id": conn_id,
        "property_id": str(prop_id),
        "agency_lead_id": lead_id,
        "proposed_price": "8000000.00",
        "booking_amount": "500000.00",
        "payment_preference": "Installments",
        "customer_consent_confirmed": True,
        **buyer,
    }
    return anon.post("/api/v1/agency/sale-booking-requests", headers=headers, json=body)


def _approve(company, request_id):
    return company.post(
        f"/api/v1/company/agency-booking-requests/{request_id}/decision",
        json={
            "decision": "Approve",
            "agreed_price": "8000000.00",
            "booking_amount": "500000.00",
            "hold_hours": 48,
            "agreement_text": "Sale agreement",
        },
    )


def test_agency_buyer_becomes_contact_and_portal_customer(db_session, seed_world, api_client_factory):
    from app.models.booking import Booking
    from app.models.contact import Contact
    from app.services import email_service

    t1, t2 = seed_world["t1"], seed_world["t2"]
    _grant(db_session, "contact.view", "customer_portal.invite", "customer_portal.manage", "booking.payment_plan.create", "booking.payment_plan.view")
    ctx = _bootstrap_active_connection_http(db_session, api_client_factory, seed_world, email_prefix="buyerflow")
    company = _with_contacts_db(ctx["company_client"], db_session)
    anon, ah, conn_id = ctx["anon_client"], ctx["agency_headers"], ctx["conn_id"]
    other_company = _with_contacts_db(api_client_factory(staff_ctx=t2["staff_ctx"]), db_session)

    buyer_email = f"meera.{uuid.uuid4().hex[:6]}@buyer.in"
    lead_id = _new_lead(anon, ah, "Meera Lead Name", buyer_email, "+919700011122")

    # --- Invalid buyer details are refused before anything is stored.
    res = _sale_request(anon, ah, conn_id, ctx["sale_prop"].id, lead_id, customer_email=ctx["agency_email"])
    assert res.status_code == 422 and "agency" in res.json()["detail"]
    res = _sale_request(anon, ah, conn_id, ctx["sale_prop"].id, lead_id, customer_phone="12")
    assert res.status_code == 422
    res = _sale_request(anon, ah, conn_id, ctx["sale_prop"].id, lead_id, customer_email="not-an-email")
    assert res.status_code == 422

    # 1. Agency submits the request with the buyer's own details.
    res = _sale_request(
        anon, ah, conn_id, ctx["sale_prop"].id, lead_id,
        customer_name="Meera Reddy",
        customer_phone="+91 97000 11122",
        customer_alt_phone="+91 97000 33344",
        customer_address="Plot 12, Jubilee Hills, Hyderabad",
    )
    assert res.status_code == 201, res.text
    request_id = res.json()["id"]
    assert res.json()["customer_name"] == "Meera Reddy"

    # 2. Tenant sees agency and buyer, separately.
    res = company.get("/api/v1/company/agency-booking-requests")
    assert res.status_code == 200, res.text
    row = next(r for r in res.json()["items"] if r["id"] == request_id)
    assert row["status"] == "Requested"
    assert row["buyer"] == {
        "name": "Meera Reddy",
        "email": buyer_email,
        "phone": "+91 97000 11122",
        "alternate_phone": "+91 97000 33344",
        "address": "Plot 12, Jubilee Hills, Hyderabad",
    }
    assert row["agency"]["name"] and row["agency"]["name"] != "Meera Reddy"
    assert row["request_reference"].startswith("BR-") and row["contact"] is None

    # 3-5. Approval creates the contact and links it to the booking.
    res = _approve(company, request_id)
    assert res.status_code == 200, res.text
    booking_id = res.json()["booking_id"]
    contact_id = res.json()["contact_id"]
    assert res.json()["contact_created"] is True

    contact = db_session.query(Contact).filter(Contact.id == uuid.UUID(contact_id)).first()
    assert contact.tenant_id == t1["tenant"].id
    assert contact.full_name == "Meera Reddy" and contact.email == buyer_email
    assert contact.source == "Agency Collaboration"
    assert contact.custom_fields["source_agency_id"] == ctx["agency_id"]
    assert contact.custom_fields["alternate_phone"] == "+91 97000 33344"
    booking = db_session.query(Booking).filter(Booking.id == uuid.UUID(booking_id)).first()
    assert booking.contact_id == contact.id and booking.buyer_address == "Plot 12, Jubilee Hills, Hyderabad"

    res = company.get("/api/v1/contacts/relationships")
    assert res.status_code == 200, res.text
    rel = next(r for r in res.json()["items"] if r["contact_id"] == contact_id)
    assert rel["portal_status"] == "Not Invited" and rel["contact_status"] == "Pending Invitation"
    assert rel["agency_name"] == row["agency"]["name"]
    assert [b["booking_id"] for b in rel["bookings"]] == [booking_id]
    assert rel["bookings"][0]["property_name"] == ctx["sale_prop"].name

    # Agency sees the decision, not the tenant's contact.
    res = anon.get("/api/v1/agency/sale-booking-requests", headers=ah)
    agency_row = next(r for r in res.json()["items"] if r["id"] == request_id)
    assert agency_row["status"] == "Approved" and agency_row["booking_id"] == booking_id
    assert "contact" not in agency_row

    # 6. Approving again changes nothing.
    res = _approve(company, request_id)
    assert res.status_code == 200 and res.json()["booking_id"] == booking_id
    assert res.json()["contact_id"] == contact_id and res.json()["contact_created"] is False
    assert db_session.query(Contact).filter(Contact.tenant_id == t1["tenant"].id, Contact.email == buyer_email).count() == 1
    assert db_session.query(Booking).filter(Booking.property_id == ctx["sale_prop"].id).count() == 1
    # No portal access is created by approval.
    from app.models.customer_portal import CustomerPortalUser
    assert db_session.query(CustomerPortalUser).filter(CustomerPortalUser.contact_id == contact.id).count() == 0

    # 14. Another tenant cannot see or invite this buyer.
    res = other_company.get("/api/v1/company/agency-booking-requests")
    assert res.status_code == 200 and all(r["id"] != request_id for r in res.json()["items"])
    res = other_company.get("/api/v1/contacts/relationships")
    assert all(r["contact_id"] != contact_id for r in res.json()["items"])
    res = other_company.post("/api/v1/customer-portal/invitations", json={"contact_id": contact_id, "create_account_if_missing": True})
    assert res.status_code == 404

    # Invitation failure is recorded and shown.
    def _broken_sender(_message):
        raise RuntimeError("SMTP down")

    email_service.set_email_sender_hook(_broken_sender)
    try:
        res = company.post("/api/v1/customer-portal/invitations", json={"contact_id": contact_id, "create_account_if_missing": True})
    finally:
        email_service.set_email_sender_hook(None)
    assert res.status_code == 502
    res = company.get("/api/v1/contacts/relationships")
    rel = next(r for r in res.json()["items"] if r["contact_id"] == contact_id)
    assert rel["portal_status"] == "Invitation Failed"

    # Without an Account and without asking for one, the existing rule still applies.
    res = company.post("/api/v1/customer-portal/invitations", json={"contact_id": contact_id})
    assert res.status_code == 400

    # 7-8. Explicit invitation through the existing email mechanism.
    sent: list = []
    email_service.set_email_sender_hook(sent.append)
    try:
        res = company.post("/api/v1/customer-portal/invitations", json={"contact_id": contact_id, "create_account_if_missing": True})
    finally:
        email_service.set_email_sender_hook(None)
    assert res.status_code == 201, res.text
    assert res.json()["status"] == "Invited"
    assert len(sent) == 1 and sent[0]["To"] == buyer_email
    token = re.search(r"token=([^&\s]+)", sent[0].get_content()).group(1)
    from urllib.parse import unquote
    token = unquote(token)
    db_session.refresh(contact)
    assert contact.account_id is not None
    res = company.get("/api/v1/contacts/relationships")
    rel = next(r for r in res.json()["items"] if r["contact_id"] == contact_id)
    assert rel["portal_status"] == "Invitation Sent"

    # 9. Customer sets their own password and logs in.
    res = anon.post("/api/v1/customer-portal/auth/activate", json={"token": token, "password": "Meera-Portal-Pass-2026!"})
    assert res.status_code == 200, res.text
    res = anon.post(
        "/api/v1/customer-portal/auth/login",
        json={"email": buyer_email, "password": "Meera-Portal-Pass-2026!", "tenant_id": str(t1["tenant"].id)},
    )
    assert res.status_code == 200, res.text
    portal_headers = {"Authorization": f"Bearer {res.json()['access_token']}"}

    res = company.get("/api/v1/contacts/relationships")
    rel = next(r for r in res.json()["items"] if r["contact_id"] == contact_id)
    assert rel["portal_status"] == "Registered" and rel["contact_status"] == "Active"
    # Already registered: no second account.
    res = company.post("/api/v1/customer-portal/invitations", json={"contact_id": contact_id, "create_account_if_missing": True})
    assert res.status_code == 409

    # Token proof from the agency, verified by the company.
    res = anon.post(
        f"/api/v1/agency/sale-booking-requests/{request_id}/payment-evidence",
        headers=ah,
        json={"amount": "500000.00", "payment_method": "NEFT", "transaction_reference": "UTR-MEERA-TOKEN"},
    )
    assert res.status_code == 201, res.text
    token_payment = res.json()["payment_id"]

    # 10. Before verification the token is not counted as paid.
    res = anon.get("/api/v1/customer-portal/bookings", headers=portal_headers)
    assert res.status_code == 200, res.text
    assert [b["id"] for b in res.json()] == [booking_id]
    pb = res.json()[0]
    assert pb["verified_paid_amount"] == "0.00" and pb["remaining_balance"] == "8000000.00"
    assert pb["token_status"] == "Under Verification" and pb["booking_reference"].startswith("BK-")

    res = company.post(f"/api/v1/company/payments/{token_payment}/verify", json={"decision": "Verify"})
    assert res.status_code == 200, res.text

    # 11. Company sets the instalment schedule for the remaining balance.
    res = company.post(
        f"/api/v1/bookings/{booking_id}/payment-plan",
        json={
            "installments": [
                {"sequence": 1, "name": "Instalment 1", "amount": "3750000.00", "due_date": "2027-01-15"},
                {"sequence": 2, "name": "Instalment 2", "amount": "3750000.00", "due_date": "2027-03-15"},
            ]
        },
    )
    assert res.status_code == 201, res.text

    res = anon.get(f"/api/v1/customer-portal/bookings/{booking_id}", headers=portal_headers)
    assert res.status_code == 200, res.text
    pb = res.json()
    assert pb["token_status"] == "Verified"
    assert pb["verified_paid_amount"] == "500000.00" and pb["remaining_balance"] == "7500000.00"
    insts = pb["payment_plan"]["installments"]
    assert [i["amount"] for i in insts] == ["3750000.00", "3750000.00"]

    # 12-13. Instalment proof -> verification -> remaining balance updates.
    res = anon.post(
        f"/api/v1/agency/sale-booking-requests/{request_id}/payment-evidence",
        headers=ah,
        json={"amount": "3750000.00", "payment_method": "NEFT", "transaction_reference": "UTR-MEERA-I1", "installment_id": insts[0]["id"]},
    )
    assert res.status_code == 201, res.text
    inst_payment = res.json()["payment_id"]
    res = anon.get(f"/api/v1/customer-portal/bookings/{booking_id}", headers=portal_headers)
    assert res.json()["remaining_balance"] == "7500000.00"  # unverified money is not paid
    res = company.post(f"/api/v1/company/payments/{inst_payment}/verify", json={"decision": "Verify"})
    assert res.status_code == 200, res.text
    res = anon.get(f"/api/v1/customer-portal/bookings/{booking_id}", headers=portal_headers)
    pb = res.json()
    assert pb["verified_paid_amount"] == "4250000.00" and pb["remaining_balance"] == "3750000.00"
    assert pb["payment_plan"]["installments"][0]["outstanding_amount"] == "0.00"

    # 14. A different portal customer of the same tenant does not see this booking.
    other_customer = api_client_factory(portal_ctx=t1["portal_ctx"])
    res = other_customer.get("/api/v1/customer-portal/bookings")
    assert res.status_code == 200 and all(b["id"] != booking_id for b in res.json())
    res = other_customer.get(f"/api/v1/customer-portal/bookings/{booking_id}")
    assert res.status_code == 404


def test_existing_contact_is_reused_and_rejection_creates_none(db_session, seed_world, api_client_factory):
    from app.models.booking import Booking
    from app.models.contact import Contact

    t1 = seed_world["t1"]
    _grant(db_session, "contact.view")
    ctx = _bootstrap_active_connection_http(db_session, api_client_factory, seed_world, email_prefix="reuse")
    company = _with_contacts_db(ctx["company_client"], db_session)
    anon, ah, conn_id = ctx["anon_client"], ctx["agency_headers"], ctx["conn_id"]

    # An existing tenant contact with the same mobile (written differently) and no email.
    existing = Contact(
        tenant_id=t1["tenant"].id, full_name="Kiran (walk-in)", phone="09811100022", address="Old address",
        source="Walk-in",
    )
    db_session.add(existing)
    db_session.commit()

    lead_id = _new_lead(anon, ah, "Kiran Kumar", f"kiran.{uuid.uuid4().hex[:6]}@buyer.in", "+91 98111 00022")
    res = _sale_request(anon, ah, conn_id, ctx["sale_prop"].id, lead_id, customer_address="New address")
    assert res.status_code == 201, res.text
    request_id = res.json()["id"]
    res = _approve(company, request_id)
    assert res.status_code == 200, res.text
    assert res.json()["contact_id"] == str(existing.id) and res.json()["contact_created"] is False

    db_session.refresh(existing)
    # Blank fields are filled; existing details are not overwritten.
    assert existing.full_name == "Kiran (walk-in)" and existing.address == "Old address"
    assert existing.email and existing.email.startswith("kiran.")
    assert existing.source == "Walk-in"
    booking = db_session.query(Booking).filter(Booking.id == uuid.UUID(res.json()["booking_id"])).first()
    assert booking.contact_id == existing.id

    # A rejected request creates no contact and no booking.
    second_prop = _make_property(db_session, t1["tenant"].id, "Reuse Second Sale", "Sale")
    db_session.commit()
    lead2 = _new_lead(anon, ah, "Rejected Buyer", f"rej.{uuid.uuid4().hex[:6]}@buyer.in", "+919822233344")
    res = _sale_request(anon, ah, conn_id, second_prop.id, lead2)
    assert res.status_code == 201, res.text
    rejected_id = res.json()["id"]
    contacts_before = db_session.query(Contact).filter(Contact.tenant_id == t1["tenant"].id).count()
    res = company.post(
        f"/api/v1/company/agency-booking-requests/{rejected_id}/decision",
        json={"decision": "Reject", "rejection_reason": "Unit held for internal allotment"},
    )
    assert res.status_code == 200 and res.json()["status"] == "Rejected"
    assert res.json()["booking_id"] is None and res.json()["contact_id"] is None
    assert db_session.query(Contact).filter(Contact.tenant_id == t1["tenant"].id).count() == contacts_before
    res = company.get("/api/v1/company/agency-booking-requests", params={"status": "Rejected"})
    assert [r["id"] for r in res.json()["items"]] == [rejected_id]
    res = anon.get("/api/v1/agency/sale-booking-requests", headers=ah)
    agency_row = next(r for r in res.json()["items"] if r["id"] == rejected_id)
    assert agency_row["status"] == "Rejected" and agency_row["rejection_reason"] == "Unit held for internal allotment"
    # Approving a rejected request is refused.
    res = _approve(company, rejected_id)
    assert res.status_code == 409


def test_same_mobile_different_email_is_not_merged(db_session, seed_world, api_client_factory):
    from app.models.contact import Contact

    t1 = seed_world["t1"]
    ctx = _bootstrap_active_connection_http(db_session, api_client_factory, seed_world, email_prefix="nomerge")
    anon, ah, conn_id = ctx["anon_client"], ctx["agency_headers"], ctx["conn_id"]
    other = Contact(tenant_id=t1["tenant"].id, full_name="Someone Else", phone="+919833344455", email="someone@else.in")
    db_session.add(other)
    db_session.commit()

    lead_id = _new_lead(anon, ah, "New Person", f"new.{uuid.uuid4().hex[:6]}@buyer.in", "+919833344455")
    res = _sale_request(anon, ah, conn_id, ctx["sale_prop"].id, lead_id)
    assert res.status_code == 201, res.text
    res = _approve(ctx["company_client"], res.json()["id"])
    assert res.status_code == 200, res.text
    assert res.json()["contact_created"] is True and res.json()["contact_id"] != str(other.id)
    db_session.refresh(other)
    assert other.email == "someone@else.in"
