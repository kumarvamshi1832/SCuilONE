"""Phase 3 tests for Travel Insurance:
- Proposal (masked passport) -> submit -> under_review -> more_info_requested -> submit
- Early /customer-decision returns 400 with exact clear message
- approved -> accepted -> issue -> payment upload (mocked Cloudinary) -> verify -> active + commission + payout
- Schedule PDF (%PDF, masked passport)
- Endorsement (trip_extension carries forward selected_addons and reprices)
- Free-look cancellation (before trip_start_date & inside free_look_end_date)
- Cross-customer 404 isolation
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.account import Account
from app.models.agency import Agency
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.industry_pack import IndustryPack
from app.models.insurance import InsCustomer, InsInsurerProfile
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.travel import TrvPlan, TrvPlanAddon, TrvPlanRate
from app.models.user import User
from app.models.user_role import UserRole


def _setup_world(db_session):
    seed_roles_data(db_session)
    seed_permissions_data(db_session)
    seed_role_permissions_data(db_session)

    pack = db_session.query(IndustryPack).filter(IndustryPack.pack_key == "insurance_agencies").first()
    if not pack:
        pack = IndustryPack(
            id=uuid.uuid4(),
            pack_key="insurance_agencies",
            name="Insurance Agencies",
            description="Insurance Pack",
            version="1.0.0",
            is_active=True,
            default_config={"enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]},
        )
        db_session.add(pack)
        db_session.flush()

    owner_role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    slug = uuid.uuid4().hex[:6]

    t1 = Tenant(id=uuid.uuid4(), name=f"TrvP3 {slug}", industry="insurance_agencies", business_type=None, status="Active")
    db_session.add(t1)
    db_session.flush()
    db_session.add(TenantIndustryConfig(id=uuid.uuid4(), tenant_id=t1.id, industry_pack_id=pack.id, overrides={"enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]}))
    admin1 = User(id=uuid.uuid4(), tenant_id=t1.id, full_name="Admin", email=f"adm_{slug}@trv3.local", password="h", status="Active")
    db_session.add(admin1)
    db_session.flush()
    db_session.add(UserRole(user_id=admin1.id, role_id=owner_role.id))
    db_session.add(InsInsurerProfile(id=uuid.uuid4(), tenant_id=t1.id, company_name="TrvCo3", irdai_registration_no=f"IRDAI-{slug}"))
    agency = Agency(
        id=uuid.uuid4(),
        agency_code=f"AG-T3-{slug}",
        legal_name=f"FlyBroker {slug}",
        display_name=f"FlyBroker {slug}",
        primary_contact_name="Sam",
        verified_email=f"fly_{slug}@ag.local",
        verified_phone=f"91333{uuid.uuid4().hex[:5]}",
        operating_mode="free_external",
        status="Active",
    )
    acct = Account(id=uuid.uuid4(), tenant_id=t1.id, name="Fam", created_by=admin1.id)
    db_session.add_all([agency, acct])
    db_session.flush()
    c1 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, full_name="Alice", email=f"a_{slug}@m.local", created_by=admin1.id)
    c2 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, full_name="Bob", email=f"b_{slug}@m.local", created_by=admin1.id)
    db_session.add_all([c1, c2])
    db_session.flush()
    pu1 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, contact_id=c1.id, email=c1.email, password_hash="h", status="Active")
    pu2 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, contact_id=c2.id, email=c2.email, password_hash="h", status="Active")
    cust1 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c1.id, account_id=acct.id, full_name="Alice", phone=f"96651{uuid.uuid4().hex[:5]}", email=c1.email)
    cust2 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c2.id, account_id=acct.id, full_name="Bob", phone=f"96652{uuid.uuid4().hex[:5]}", email=c2.email)
    db_session.add_all([pu1, pu2, cust1, cust2])
    db_session.flush()

    plan = TrvPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="Schengen Pro", plan_code=f"TSP-{slug}",
        trip_type="single_trip", region="schengen", currency="EUR",
        sum_insured_amount=Decimal("50000.00"), deductible_amount=Decimal("100.00"),
        schengen_compliant=True, max_trip_days=90, gst_percent=Decimal("18.00"), status="active", is_active=True,
    )
    db_session.add(plan)
    db_session.flush()
    db_session.add(TrvPlanRate(
        id=uuid.uuid4(), tenant_id=t1.id, plan_id=plan.id, region="schengen",
        min_age=18, max_age=60, min_days=1, max_days=30, pricing_type="per_day",
        rate_amount=Decimal("100.00"), effective_from=date.today() - timedelta(days=30), is_active=True,
    ))
    addon = TrvPlanAddon(
        id=uuid.uuid4(), tenant_id=t1.id, plan_id=plan.id, addon_code="adventure",
        name="Adventure Sports", pricing_type="fixed", amount=Decimal("500.00"), is_active=True,
    )
    db_session.add(addon)
    db_session.commit()

    return {
        "admin_ctx": {"user_id": str(admin1.id), "tenant_id": str(t1.id), "role": "Tenant Owner", "email": admin1.email},
        "pu1_ctx": {"portal_user_id": pu1.id, "tenant_id": t1.id, "account_id": acct.id, "contact_id": c1.id, "email": pu1.email, "linked": {}},
        "pu2_ctx": {"portal_user_id": pu2.id, "tenant_id": t1.id, "account_id": acct.id, "contact_id": c2.id, "email": pu2.email, "linked": {}},
        "cust1": cust1, "plan": plan, "addon": addon, "agency": agency,
    }


def test_travel_phase3_end_to_end(db_session, api_client_factory, monkeypatch):
    from app.routes import travel_requirements as tr_routes

    async def _fake_upload(file, *, tenant_id, folder):
        return file.filename or "receipt.pdf", f"https://cdn.example.com/{folder}/receipt.pdf"

    monkeypatch.setattr(tr_routes, "upload_insurance_document", _fake_upload)

    w = _setup_world(db_session)
    staff = api_client_factory(staff_ctx=w["admin_ctx"])
    p1 = api_client_factory(portal_ctx=w["pu1_ctx"])
    p2 = api_client_factory(portal_ctx=w["pu2_ctx"])

    start = date.today() + timedelta(days=20)
    end = start + timedelta(days=9)  # 10 days -> base 1000 + addon 500 = 1500 * 1.18 = 1770.00

    pr = staff.post("/api/v1/travel/proposals", json={
        "customer_id": str(w["cust1"].id), "plan_id": str(w["plan"].id), "agency_id": str(w["agency"].id),
        "trip_type": "single_trip", "region": "schengen", "destination_country": "Germany",
        "trip_start_date": start.isoformat(), "trip_end_date": end.isoformat(),
        "travelers": [{"full_name": "Alice", "age": 30, "passport_number": "Z1234567"}],
        "selected_addon_ids": [str(w["addon"].id)], "as_of": date.today().isoformat(),
    })
    assert pr.status_code == 201, pr.text
    prop = pr.json()
    assert prop["proposal_number"].startswith("TRPROP-")
    assert prop["travelers"][0]["passport_number_masked"] == "****4567"
    assert "Z123" not in str(prop["travelers"])
    assert Decimal(prop["final_premium"]) == Decimal("1770.00")

    # submit -> under_review -> more_info_requested -> submit
    assert staff.post(f"/api/v1/travel/proposals/{prop['id']}/submit").status_code == 200
    assert staff.post(f"/api/v1/travel/proposals/{prop['id']}/underwriting-decision", json={"decision": "under_review"}).json()["underwriting_status"] == "under_review"
    assert staff.post(f"/api/v1/travel/proposals/{prop['id']}/underwriting-decision", json={"decision": "more_info_requested"}).json()["underwriting_status"] == "more_info_requested"

    # Early /customer-decision guard
    early = staff.post(f"/api/v1/travel/proposals/{prop['id']}/customer-decision", json={"decision": "accepted"})
    assert early.status_code == 400
    assert early.json()["detail"] == "Customer decision is not allowed until underwriting approves the proposal."

    # Resubmit -> approve -> portal accept (cross-customer 404)
    assert staff.post(f"/api/v1/travel/proposals/{prop['id']}/submit").status_code == 200
    assert staff.post(f"/api/v1/travel/proposals/{prop['id']}/underwriting-decision", json={"decision": "approved"}).status_code == 200
    assert p2.post(f"/api/v1/customer-portal/travel/proposals/{prop['id']}/decision", json={"decision": "accepted"}).status_code == 404
    assert p1.post(f"/api/v1/customer-portal/travel/proposals/{prop['id']}/decision", json={"decision": "declined"}).status_code == 422
    assert p1.post(f"/api/v1/customer-portal/travel/proposals/{prop['id']}/decision", json={"decision": "accepted"}).status_code == 200

    # Issue policy
    pol_res = staff.post("/api/v1/travel/policies/issue", json={"proposal_id": prop["id"]})
    assert pol_res.status_code == 201, pol_res.text
    pol = pol_res.json()
    assert pol["policy_number"].startswith("TRPOL-") and pol["status"] == "pending_payment"

    # Portal receipt upload -> verify -> active + commission (10% of 1500 ex-GST = 150.00) -> payout
    up = p1.post(
        f"/api/v1/customer-portal/travel/policies/{pol['id']}/payments/upload",
        data={"amount": "1770.00", "payment_mode": "upi", "transaction_reference": "UTR-TRV-01"},
        files={"file": ("trv.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert up.status_code == 201, up.text
    pmt_id = up.json()["id"]
    assert staff.post(f"/api/v1/travel/payments/{pmt_id}/verify", json={"decision": "rejected"}).status_code == 422
    assert staff.post(f"/api/v1/travel/payments/{pmt_id}/verify", json={"decision": "verified"}).status_code == 200
    assert staff.get(f"/api/v1/travel/policies/{pol['id']}").json()["status"] == "active"

    comms = staff.get(f"/api/v1/travel/commissions?policy_id={pol['id']}").json()
    assert len(comms) == 1 and Decimal(comms[0]["commission_amount"]) == Decimal("150.00")
    assert staff.post(f"/api/v1/travel/commissions/{comms[0]['id']}/payout", json={"payout_reference": "TPAY-01"}).json()["status"] == "paid"

    # Schedule PDF (%PDF) & cross-customer 404
    pdf_s = staff.get(f"/api/v1/travel/policies/{pol['id']}/schedule-pdf")
    assert pdf_s.status_code == 200 and pdf_s.content.startswith(b"%PDF")
    assert p1.get(f"/api/v1/customer-portal/travel/policies/{pol['id']}/schedule-pdf").status_code == 200
    assert p2.get(f"/api/v1/customer-portal/travel/policies/{pol['id']}/schedule-pdf").status_code == 404

    # Endorsement: trip_extension carries forward addon! (12 days -> 1200 + 500 = 1700 * 1.18 = 2006.00)
    new_end = (end + timedelta(days=2)).isoformat()
    end_res = staff.post(
        f"/api/v1/travel/policies/{pol['id']}/endorsements",
        json={"endorsement_type": "trip_extension", "payload": {"new_trip_end_date": new_end}},
    ).json()
    assert staff.post(f"/api/v1/travel/endorsements/{end_res['id']}/decide", json={"decision": "approved"}).status_code == 200
    pol_after = staff.get(f"/api/v1/travel/policies/{pol['id']}").json()
    assert pol_after["trip_days"] == 12
    assert Decimal(pol_after["total_premium"]) == Decimal("2006.00")

    # Free-look cancel (inside window & before trip_start_date)
    fl = staff.post(f"/api/v1/travel/policies/{pol['id']}/free-look-cancel", json={"reason": "Trip postponed"})
    assert fl.status_code == 200 and fl.json()["status"] == "cancelled"
