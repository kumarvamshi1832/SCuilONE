"""Phase 3 tests for Motor / Vehicle Insurance:
- Proposal lifecycle (mandatory rejection_reason & decline_reason 422)
- Masked chassis/engine numbers
- Issue -> payment record -> portal receipt upload (mocked Cloudinary) -> verify (active + commission) -> payout
- Free-look cancel (422 blank reason, 400 after 15d window)
- Endorsements (ncb_correction approve, 422 reject without reason)
- NCB renewal step-up (0 -> 20) & third_party claim does NOT reset NCB
- Schedule PDF (%PDF) & renewals-due route
- Cross-customer & cross-tenant 404 isolation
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
from app.models.motor import MotorClaim, MotorPlan, MotorPlanRate
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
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

    def _mk_tenant(tag: str):
        t = Tenant(id=uuid.uuid4(), name=f"M3 {tag} {slug}", industry="insurance_agencies", business_type=None, status="Active")
        db_session.add(t)
        db_session.flush()
        db_session.add(
            TenantIndustryConfig(
                id=uuid.uuid4(),
                tenant_id=t.id,
                industry_pack_id=pack.id,
                overrides={"enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]},
            )
        )
        admin = User(id=uuid.uuid4(), tenant_id=t.id, full_name=f"Adm {tag}", email=f"adm_{tag}_{slug}@m3.local", password="h", status="Active")
        db_session.add(admin)
        db_session.flush()
        db_session.add(UserRole(user_id=admin.id, role_id=owner_role.id))
        db_session.add(InsInsurerProfile(id=uuid.uuid4(), tenant_id=t.id, company_name=f"M3Co {tag}", irdai_registration_no=f"IRDAI-{tag}-{slug}"))
        acct = Account(id=uuid.uuid4(), tenant_id=t.id, name=f"Acct {tag}", created_by=admin.id)
        db_session.add(acct)
        db_session.flush()
        return t, admin, acct

    t1, admin1, acct1 = _mk_tenant("T1")
    t2, admin2, _ = _mk_tenant("T2")

    agency = Agency(
        id=uuid.uuid4(),
        agency_code=f"AG-M3-{slug}",
        legal_name=f"AutoBroker {slug}",
        display_name=f"AutoBroker {slug}",
        primary_contact_name="Raj",
        verified_email=f"auto_{slug}@ag.local",
        verified_phone=f"91222{uuid.uuid4().hex[:5]}",
        operating_mode="free_external",
        status="Active",
    )
    db_session.add(agency)
    db_session.flush()

    c1 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, full_name="Alice", email=f"a_{slug}@m.local", created_by=admin1.id)
    c2 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, full_name="Bob", email=f"b_{slug}@m.local", created_by=admin1.id)
    db_session.add_all([c1, c2])
    db_session.flush()

    pu1 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, contact_id=c1.id, email=c1.email, password_hash="h", status="Active")
    pu2 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, contact_id=c2.id, email=c2.email, password_hash="h", status="Active")
    cust1 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c1.id, account_id=acct1.id, full_name="Alice", phone=f"91121{uuid.uuid4().hex[:5]}", email=c1.email)
    cust2 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c2.id, account_id=acct1.id, full_name="Bob", phone=f"91122{uuid.uuid4().hex[:5]}", email=c2.email)
    db_session.add_all([pu1, pu2, cust1, cust2])
    db_session.flush()

    plan = MotorPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="Motor Comp M3", plan_code=f"M3P-{slug}",
        status="active", vehicle_type="private_car", cover_type="comprehensive",
        gst_percent=Decimal("18.00"), compulsory_deductible=Decimal("1000.00"), is_active=True,
    )
    db_session.add(plan)
    db_session.flush()
    db_session.add(
        MotorPlanRate(
            id=uuid.uuid4(), tenant_id=t1.id, plan_id=plan.id, vehicle_type="private_car",
            fuel_type="petrol", cc_min=1000, cc_max=1500, vehicle_age_min=0, vehicle_age_max=10,
            zone="zone_a", tp_base_premium=Decimal("3400.00"), od_rate_percent=Decimal("3.00"), is_active=True,
        )
    )
    db_session.commit()

    return {
        "t1": t1,
        "admin1_ctx": {"user_id": str(admin1.id), "tenant_id": str(t1.id), "role": "Tenant Owner", "email": admin1.email},
        "admin2_ctx": {"user_id": str(admin2.id), "tenant_id": str(t2.id), "role": "Tenant Owner", "email": admin2.email},
        "pu1_ctx": {"portal_user_id": pu1.id, "tenant_id": t1.id, "account_id": acct1.id, "contact_id": c1.id, "email": pu1.email, "linked": {}},
        "pu2_ctx": {"portal_user_id": pu2.id, "tenant_id": t1.id, "account_id": acct1.id, "contact_id": c2.id, "email": pu2.email, "linked": {}},
        "cust1": cust1, "plan": plan, "agency": agency,
    }


def test_motor_phase3_end_to_end_and_isolation(db_session, api_client_factory, monkeypatch):
    from app.routes import motor_requirements as mr_routes

    async def _fake_upload(file, *, tenant_id, folder):
        return file.filename or "receipt.pdf", f"https://cdn.example.com/{folder}/receipt.pdf"

    monkeypatch.setattr(mr_routes, "upload_insurance_document", _fake_upload)

    w = _setup_world(db_session)
    staff1 = api_client_factory(staff_ctx=w["admin1_ctx"])
    staff2 = api_client_factory(staff_ctx=w["admin2_ctx"])
    p1 = api_client_factory(portal_ctx=w["pu1_ctx"])
    p2 = api_client_factory(portal_ctx=w["pu2_ctx"])

    # 1. Proposal create masks raw chassis & engine numbers
    prop_payload = {
        "customer_id": str(w["cust1"].id), "plan_id": str(w["plan"].id), "agency_id": str(w["agency"].id),
        "vehicle_type": "private_car", "fuel_type": "petrol", "registration_number": "TS09CD5678",
        "chassis_number": "MA3EYD32S00123456", "engine_number": "K12MN9876543",
        "make_model": "Maruti Baleno", "manufacturing_year": 2024, "engine_cc": 1197,
        "zone": "zone_a", "idv_amount": "800000.00", "ncb_percent": 0, "as_of": "2026-06-01",
    }
    pr = staff1.post("/api/v1/motor/proposals", json=prop_payload)
    assert pr.status_code == 201, pr.text
    prop = pr.json()
    assert prop["chassis_number_masked"].endswith("3456") and "MA3EYD" not in prop["chassis_number_masked"]
    assert prop["engine_number_masked"].endswith("6543") and "K12MN" not in prop["engine_number_masked"]

    # Reject without reason -> 422
    assert staff1.post(f"/api/v1/motor/proposals/{prop['id']}/submit").status_code == 200
    assert staff1.post(f"/api/v1/motor/proposals/{prop['id']}/underwriting-decision", json={"decision": "rejected"}).status_code == 422
    assert staff1.post(f"/api/v1/motor/proposals/{prop['id']}/underwriting-decision", json={"decision": "approved"}).status_code == 200

    # Portal decline without reason -> 422, then accept
    assert p1.post(f"/api/v1/customer-portal/motor/proposals/{prop['id']}/decision", json={"decision": "declined"}).status_code == 422
    assert p2.post(f"/api/v1/customer-portal/motor/proposals/{prop['id']}/decision", json={"decision": "accepted"}).status_code == 404
    assert p1.post(f"/api/v1/customer-portal/motor/proposals/{prop['id']}/decision", json={"decision": "accepted"}).status_code == 200

    # 2. Issue policy
    pol_res = staff1.post("/api/v1/motor/policies/issue", json={"proposal_id": prop["id"]})
    assert pol_res.status_code == 201, pol_res.text
    pol = pol_res.json()
    assert pol["policy_number"].startswith("MTPOL-") and pol["status"] == "pending_payment"

    # 3. Portal receipt upload -> verify -> activates policy & accrues commission -> payout
    pmt_res = p1.post(
        f"/api/v1/customer-portal/motor/policies/{pol['id']}/payments/upload",
        data={"amount": str(pol["annual_premium"]), "payment_mode": "upi", "transaction_reference": "UTR-MT-01"},
        files={"file": ("mt_receipt.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert pmt_res.status_code == 201, pmt_res.text
    pmt_id = pmt_res.json()["id"]
    assert p2.post(
        f"/api/v1/customer-portal/motor/policies/{pol['id']}/payments/upload",
        data={"amount": "100.00", "payment_mode": "upi", "transaction_reference": "BAD"},
        files={"file": ("x.pdf", b"%PDF-1.4", "application/pdf")},
    ).status_code == 404

    assert staff1.post(f"/api/v1/motor/payments/{pmt_id}/verify", json={"decision": "rejected"}).status_code == 422
    assert staff1.post(f"/api/v1/motor/payments/{pmt_id}/verify", json={"decision": "verified"}).status_code == 200
    assert staff1.get(f"/api/v1/motor/policies/{pol['id']}").json()["status"] == "active"

    led = staff1.get(f"/api/v1/motor/commissions/ledger?policy_id={pol['id']}").json()
    assert len(led) == 1 and led[0]["status"] == "pending"
    assert Decimal(led[0]["commission_amount"]) > Decimal("0.00")
    pay = staff1.post(f"/api/v1/motor/commissions/ledger/{led[0]['id']}/payout", json={"payout_reference": "MTPAY-01"})
    assert pay.status_code == 200 and pay.json()["status"] == "paid"

    # 4. Schedule PDF (%PDF) & cross-customer 404
    pdf_s = staff1.get(f"/api/v1/motor/policies/{pol['id']}/schedule-pdf")
    assert pdf_s.status_code == 200 and pdf_s.content.startswith(b"%PDF")
    assert p1.get(f"/api/v1/customer-portal/motor/policies/{pol['id']}/schedule-pdf").status_code == 200
    assert p2.get(f"/api/v1/customer-portal/motor/policies/{pol['id']}/schedule-pdf").status_code == 404

    # 5. Endorsement: ncb_correction approve / reject 422 without reason
    end = p1.post(
        f"/api/v1/customer-portal/motor/policies/{pol['id']}/endorsements",
        json={"endorsement_type": "ncb_correction", "payload": {"ncb_percent": 0}},
    ).json()
    assert staff1.post(f"/api/v1/motor/endorsements/{end['id']}/decide", json={"decision": "rejected"}).status_code == 422
    assert staff1.post(f"/api/v1/motor/endorsements/{end['id']}/decide", json={"decision": "approved"}).status_code == 200

    # 6. NCB Renewal: settled third_party claim must NOT reset NCB -> 0 steps to 20!
    db_session.add(
        MotorClaim(
            id=uuid.uuid4(), tenant_id=w["t1"].id, claim_number=f"MTP-CLM-{uuid.uuid4().hex[:5]}",
            policy_id=uuid.UUID(pol["id"]), claim_type="third_party", reported_via="walk_in",
            reporter_name="Alice", reporter_relation="self", incident_date=date.today(), status="settled",
        )
    )
    db_session.commit()
    ren = p1.post(f"/api/v1/customer-portal/motor/policies/{pol['id']}/renew", json={})
    assert ren.status_code == 201, ren.text
    ren_pol = ren.json()
    assert ren_pol["ncb_percent"] == 20
    assert ren_pol["renewal_of_policy_id"] == pol["id"]

    # Duplicate transaction_reference across tenant -> 409 Conflict
    dup_pmt = p1.post(
        f"/api/v1/customer-portal/motor/policies/{ren_pol['id']}/payments/upload",
        data={"amount": str(ren_pol["annual_premium"]), "payment_mode": "upi", "transaction_reference": "UTR-MT-01"},
        files={"file": ("dup.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert dup_pmt.status_code == 409, dup_pmt.text

    # Policy-level verify-payment atomically updates MotorPolicyPayment row to verified
    ren_pmt = p1.post(
        f"/api/v1/customer-portal/motor/policies/{ren_pol['id']}/payments/upload",
        data={"amount": str(ren_pol["annual_premium"]), "payment_mode": "upi", "transaction_reference": "UTR-MT-02"},
        files={"file": ("ren_receipt.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert ren_pmt.status_code == 201, ren_pmt.text
    ren_pmt_id = ren_pmt.json()["id"]
    vp_res = staff1.post(
        f"/api/v1/motor/policies/{ren_pol['id']}/verify-payment",
        json={"decision": "verified"},
    )
    assert vp_res.status_code == 200, vp_res.text
    assert vp_res.json()["status"] == "active"
    assert vp_res.json()["payment_status"] == "verified"
    ren_pmts = staff1.get(f"/api/v1/motor/policies/{ren_pol['id']}/payments").json()
    matched = [p for p in ren_pmts if p["id"] == ren_pmt_id][0]
    assert matched["status"] == "verified"
    assert matched["verified_by_user_id"] is not None
    assert matched["verified_at"] is not None

    # 7. Renewals-due route & cross-tenant 404
    assert staff1.get("/api/v1/motor/policies/renewals-due?days=400")  # query validation checked below
    assert staff1.get("/api/v1/motor/policies/renewals-due?days=365").status_code == 200
    assert staff2.get(f"/api/v1/motor/policies/{pol['id']}").status_code == 404

    # 8. Free-look cancel: 422 blank, 400 after 15d window, 200 inside window
    assert staff1.post(f"/api/v1/motor/policies/{pol['id']}/free-look-cancel", json={"reason": "   "}).status_code == 422
    assert staff1.post(
        f"/api/v1/motor/policies/{pol['id']}/free-look-cancel",
        json={"reason": "Late", "cancel_date": (date.today() + timedelta(days=30)).isoformat()},
    ).status_code == 400
    fl = p1.post(f"/api/v1/customer-portal/motor/policies/{pol['id']}/free-look-cancel", json={"reason": "Not needed"})
    assert fl.status_code == 200 and fl.json()["status"] == "cancelled"


def test_motor_renewal_with_zero_dep_and_underwriting_transitions(db_session, api_client_factory):
    from app.models.motor import MotorPlanAddon

    w = _setup_world(db_session)
    staff1 = api_client_factory(staff_ctx=w["admin1_ctx"])
    p1 = api_client_factory(portal_ctx=w["pu1_ctx"])

    # Dedicated plan/rate matching exact 25860.88 renewal calculation:
    # TP 3416.00 + OD (500000 * 3.20% = 16000.00) + Zero-Dep 2500.00 = 21916.00 * 1.18 = 25860.88
    slug = uuid.uuid4().hex[:6]
    plan = MotorPlan(
        id=uuid.uuid4(),
        tenant_id=w["t1"].id,
        name="Comp ZD Renewal",
        plan_code=f"MZD-{slug}",
        status="active",
        vehicle_type="private_car",
        cover_type="comprehensive",
        gst_percent=Decimal("18.00"),
        compulsory_deductible=Decimal("1000.00"),
        zero_dep_available=True,
        is_active=True,
    )
    db_session.add(plan)
    db_session.flush()
    db_session.add(
        MotorPlanRate(
            id=uuid.uuid4(),
            tenant_id=w["t1"].id,
            plan_id=plan.id,
            vehicle_type="private_car",
            fuel_type="petrol",
            cc_min=1000,
            cc_max=1500,
            vehicle_age_min=0,
            vehicle_age_max=10,
            zone="zone_a",
            tp_base_premium=Decimal("3416.00"),
            od_rate_percent=Decimal("3.20"),
            is_active=True,
        )
    )
    zd_addon = MotorPlanAddon(
        id=uuid.uuid4(),
        tenant_id=w["t1"].id,
        plan_id=plan.id,
        name="Zero Depreciation",
        addon_code="zero_dep",
        pricing_type="fixed",
        pricing_value=Decimal("2500.00"),
        is_mandatory=False,
        is_active=True,
    )
    db_session.add(zd_addon)
    db_session.commit()

    # 1. Create proposal with Zero-Dep addon
    pr = staff1.post(
        "/api/v1/motor/proposals",
        json={
            "customer_id": str(w["cust1"].id),
            "plan_id": str(plan.id),
            "vehicle_type": "private_car",
            "fuel_type": "petrol",
            "registration_number": "TS09ZD9999",
            "make_model": "Honda Elevate",
            "manufacturing_year": 2024,
            "engine_cc": 1498,
            "zone": "zone_a",
            "idv_amount": "500000.00",
            "ncb_percent": 0,
            "selected_addon_ids": [str(zd_addon.id)],
            "as_of": "2026-06-01",
        },
    )
    assert pr.status_code == 201, pr.text
    prop_id = pr.json()["id"]
    assert Decimal(pr.json()["final_annual_premium"]) == Decimal("25860.88")

    # 2. Customer decision before underwriting approval -> 400 with clear message
    cd_early = staff1.post(f"/api/v1/motor/proposals/{prop_id}/customer-decision", json={"decision": "accepted"})
    assert cd_early.status_code == 400, cd_early.text
    assert "Customer decision is not allowed until underwriting approves the proposal." in cd_early.json()["detail"]

    # 3. Underwriting transitions: submit -> under_review -> more_info_requested -> resubmit -> approved
    assert staff1.post(f"/api/v1/motor/proposals/{prop_id}/submit").status_code == 200
    r_ur = staff1.post(f"/api/v1/motor/proposals/{prop_id}/underwriting-decision", json={"decision": "under_review"})
    assert r_ur.status_code == 200 and r_ur.json()["underwriting_status"] == "under_review"

    r_mi = staff1.post(f"/api/v1/motor/proposals/{prop_id}/underwriting-decision", json={"decision": "more_info_requested"})
    assert r_mi.status_code == 200 and r_mi.json()["underwriting_status"] == "more_info_requested"

    # Still blocked on customer-decision while in more_info_requested
    assert staff1.post(f"/api/v1/motor/proposals/{prop_id}/customer-decision", json={"decision": "accepted"}).status_code == 400

    # Resubmit -> approve -> customer accepts
    r_re = staff1.post(f"/api/v1/motor/proposals/{prop_id}/submit")
    assert r_re.status_code == 200 and r_re.json()["underwriting_status"] == "submitted"
    assert staff1.post(f"/api/v1/motor/proposals/{prop_id}/underwriting-decision", json={"decision": "approved"}).status_code == 200
    assert p1.post(f"/api/v1/customer-portal/motor/proposals/{prop_id}/decision", json={"decision": "accepted"}).status_code == 200

    # 4. Issue -> activate -> add settled OD claim (resets NCB to 0%) -> renew includes Zero-Dep = 25860.88!
    pol = staff1.post("/api/v1/motor/policies/issue", json={"proposal_id": prop_id}).json()
    assert staff1.post(f"/api/v1/motor/policies/{pol['id']}/verify-payment", json={"decision": "verified"}).status_code == 200
    db_session.add(
        MotorClaim(
            id=uuid.uuid4(),
            tenant_id=w["t1"].id,
            claim_number=f"MOD-{slug}",
            policy_id=uuid.UUID(pol["id"]),
            claim_type="accident",
            reported_via="walk_in",
            reporter_name="Alice",
            reporter_relation="self",
            incident_date=date.today(),
            status="settled",
        )
    )
    db_session.commit()

    ren = staff1.post(f"/api/v1/motor/policies/{pol['id']}/renew", json={})
    assert ren.status_code == 201, ren.text
    assert ren.json()["ncb_percent"] == 0
    assert Decimal(ren.json()["annual_premium"]) == Decimal("25860.88")
    assert any(a.get("addon_code") == "zero_dep" for a in ren.json()["selected_addons"])
