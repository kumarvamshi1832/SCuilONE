"""Phase 2 tests for Motor / Vehicle Insurance:
- Catalog, rates (409 overlap), add-ons, active plan lock, plan customers
- Pure quote engine (TP vs OD vs comprehensive, NCB on OD only, add-ons + GST, 422 invalid NCB/missing rate)
- Side-by-side plan compare (2-3 plans, 422 for <2 or >3)
- Walk-in & portal requirements -> match-preview -> suggest -> portal compare -> accept/decline (422 blank, 400 expired)
- Cross-customer and cross-tenant 404 isolation
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from app.core.timeutils import utcnow_naive
from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.account import Account
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.industry_pack import IndustryPack
from app.models.insurance import InsCustomer, InsInsurerProfile
from app.models.motor import MotorPlanSuggestion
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
        t = Tenant(id=uuid.uuid4(), name=f"M2 {tag} {slug}", industry="insurance_agencies", business_type=None, status="Active")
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
        admin = User(id=uuid.uuid4(), tenant_id=t.id, full_name=f"Adm {tag}", email=f"adm_{tag}_{slug}@m2.local", password="h", status="Active")
        db_session.add(admin)
        db_session.flush()
        db_session.add(UserRole(user_id=admin.id, role_id=owner_role.id))
        db_session.add(InsInsurerProfile(id=uuid.uuid4(), tenant_id=t.id, company_name=f"M2Co {tag}", irdai_registration_no=f"IRDAI-{tag}-{slug}"))
        acct = Account(id=uuid.uuid4(), tenant_id=t.id, name=f"Acct {tag}", created_by=admin.id)
        db_session.add(acct)
        db_session.flush()
        return t, admin, acct

    t1, admin1, acct1 = _mk_tenant("T1")
    t2, admin2, _ = _mk_tenant("T2")

    c1 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, full_name="Alice", email=f"a_{slug}@m.local", created_by=admin1.id)
    c2 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, full_name="Bob", email=f"b_{slug}@m.local", created_by=admin1.id)
    db_session.add_all([c1, c2])
    db_session.flush()

    pu1 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, contact_id=c1.id, email=c1.email, password_hash="h", status="Active")
    pu2 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, contact_id=c2.id, email=c2.email, password_hash="h", status="Active")
    cust1 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c1.id, account_id=acct1.id, full_name="Alice", phone=f"92211{uuid.uuid4().hex[:5]}", email=c1.email)
    cust2 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c2.id, account_id=acct1.id, full_name="Bob", phone=f"92212{uuid.uuid4().hex[:5]}", email=c2.email)
    db_session.add_all([pu1, pu2, cust1, cust2])
    db_session.commit()

    return {
        "admin1_ctx": {"user_id": str(admin1.id), "tenant_id": str(t1.id), "role": "Tenant Owner", "email": admin1.email},
        "admin2_ctx": {"user_id": str(admin2.id), "tenant_id": str(t2.id), "role": "Tenant Owner", "email": admin2.email},
        "pu1_ctx": {"portal_user_id": pu1.id, "tenant_id": t1.id, "account_id": acct1.id, "contact_id": c1.id, "email": pu1.email, "linked": {}},
        "pu2_ctx": {"portal_user_id": pu2.id, "tenant_id": t1.id, "account_id": acct1.id, "contact_id": c2.id, "email": pu2.email, "linked": {}},
        "cust1": cust1,
        "slug": slug,
    }


def test_motor_catalog_quote_compare_and_suggestions(db_session, api_client_factory):
    w = _setup_world(db_session)
    staff1 = api_client_factory(staff_ctx=w["admin1_ctx"])
    staff2 = api_client_factory(staff_ctx=w["admin2_ctx"])
    p1 = api_client_factory(portal_ctx=w["pu1_ctx"])
    p2 = api_client_factory(portal_ctx=w["pu2_ctx"])
    slug = w["slug"]

    # Create 3 plans: Comprehensive, Third Party, Own Damage
    p_comp = staff1.post("/api/v1/motor/plans", json={"name": "Comp Car", "plan_code": f"MC-{slug}", "vehicle_type": "private_car", "cover_type": "comprehensive", "zero_dep_available": True}).json()
    p_tp = staff1.post("/api/v1/motor/plans", json={"name": "TP Car", "plan_code": f"MT-{slug}", "vehicle_type": "private_car", "cover_type": "third_party"}).json()
    p_od = staff1.post("/api/v1/motor/plans", json={"name": "OD Car", "plan_code": f"MO-{slug}", "vehicle_type": "private_car", "cover_type": "own_damage"}).json()

    # Add rates + verify 409 overlap
    rate_payload = {
        "plan_id": p_comp["id"], "vehicle_type": "private_car", "fuel_type": "petrol",
        "cc_min": 1000, "cc_max": 1500, "vehicle_age_min": 0, "vehicle_age_max": 5,
        "zone": "zone_a", "tp_base_premium": "3400.00", "od_rate_percent": "3.00",
    }
    assert staff1.post("/api/v1/motor/rates", json=rate_payload).status_code == 201
    assert staff1.post("/api/v1/motor/rates", json={**rate_payload, "cc_min": 1200, "cc_max": 1600}).status_code == 409
    assert staff1.post("/api/v1/motor/rates", json={**rate_payload, "plan_id": p_tp["id"]}).status_code == 201
    assert staff1.post("/api/v1/motor/rates", json={**rate_payload, "plan_id": p_od["id"]}).status_code == 201

    # Add-ons on comprehensive plan
    addon_fixed = staff1.post("/api/v1/motor/addons", json={"plan_id": p_comp["id"], "name": "RSA", "addon_code": "rsa", "pricing_type": "fixed", "pricing_value": "500.00"}).json()
    addon_pct = staff1.post("/api/v1/motor/addons", json={"plan_id": p_comp["id"], "name": "Zero Dep", "addon_code": "zero_dep", "pricing_type": "percent_of_idv", "pricing_value": "0.50"}).json()

    # Activate all 3 plans & confirm rating field lock on active
    for pl in (p_comp, p_tp, p_od):
        assert staff1.post(f"/api/v1/motor/plans/{pl['id']}/activate").status_code == 200
    assert staff1.patch(f"/api/v1/motor/plans/{p_comp['id']}", json={"gst_percent": "12.00"}).status_code == 400

    # Quote math: IDV=10,00,000, OD=30,000, NCB 20%=6,000 (OD only!), TP=3,400, RSA=500, ZeroDep=5,000
    # Comprehensive taxable = 3400 + (30000 - 6000) + 5500 = 32900; GST 18% = 5922; total = 38822.00
    q_comp = staff1.post("/api/v1/motor/quote", json={
        "plan_id": p_comp["id"], "vehicle_type": "private_car", "fuel_type": "petrol",
        "engine_cc": 1497, "manufacturing_year": 2024, "zone": "zone_a",
        "idv_amount": "1000000.00", "ncb_percent": 20,
        "selected_addon_ids": [addon_fixed["id"], addon_pct["id"]], "as_of": "2026-06-01",
    })
    assert q_comp.status_code == 200, q_comp.text
    qd = q_comp.json()
    assert Decimal(qd["tp_premium"]) == Decimal("3400.00")
    assert Decimal(qd["od_premium"]) == Decimal("30000.00")
    assert Decimal(qd["ncb_discount_amount"]) == Decimal("6000.00")
    assert Decimal(qd["addons_total"]) == Decimal("5500.00")
    assert Decimal(qd["gst_amount"]) == Decimal("5922.00")
    assert Decimal(qd["total_payable"]) == Decimal("38822.00")

    # Third party quote: OD=0, NCB=0
    q_tp = staff1.post("/api/v1/motor/quote", json={
        "plan_id": p_tp["id"], "vehicle_type": "private_car", "fuel_type": "petrol",
        "engine_cc": 1497, "manufacturing_year": 2024, "zone": "zone_a",
        "idv_amount": "1000000.00", "ncb_percent": 20, "as_of": "2026-06-01",
    }).json()
    assert Decimal(q_tp["od_premium"]) == Decimal("0.00")
    assert Decimal(q_tp["ncb_discount_amount"]) == Decimal("0.00")
    assert Decimal(q_tp["total_payable"]) == Decimal("4012.00")

    # Own damage quote: TP=0
    q_od = staff1.post("/api/v1/motor/quote", json={
        "plan_id": p_od["id"], "vehicle_type": "private_car", "fuel_type": "petrol",
        "engine_cc": 1497, "manufacturing_year": 2024, "zone": "zone_a",
        "idv_amount": "1000000.00", "ncb_percent": 20, "as_of": "2026-06-01",
    }).json()
    assert Decimal(q_od["tp_premium"]) == Decimal("0.00")
    assert Decimal(q_od["total_payable"]) == Decimal("28320.00")

    # Invalid NCB & missing rate -> 422
    assert staff1.post("/api/v1/motor/quote", json={
        "plan_id": p_comp["id"], "vehicle_type": "private_car", "fuel_type": "petrol",
        "engine_cc": 1497, "manufacturing_year": 2024, "zone": "zone_a",
        "idv_amount": "1000000.00", "ncb_percent": 15,
    }).status_code == 422
    assert staff1.post("/api/v1/motor/quote", json={
        "plan_id": p_comp["id"], "vehicle_type": "private_car", "fuel_type": "diesel",
        "engine_cc": 1497, "manufacturing_year": 2024, "zone": "zone_a",
        "idv_amount": "1000000.00", "ncb_percent": 0,
    }).status_code == 422

    # Side-by-side compare (422 for <2 or >3, 200 for 3)
    base_cmp = {"vehicle_type": "private_car", "fuel_type": "petrol", "engine_cc": 1497, "manufacturing_year": 2024, "zone": "zone_a", "idv_amount": "1000000.00", "ncb_percent": 20, "as_of": "2026-06-01"}
    assert staff1.post("/api/v1/motor/plans/compare", json={**base_cmp, "plan_ids": [p_comp["id"]]}).status_code == 422
    cmp_res = staff1.post("/api/v1/motor/plans/compare", json={**base_cmp, "plan_ids": [p_comp["id"], p_tp["id"], p_od["id"]]})
    assert cmp_res.status_code == 200 and len(cmp_res.json()["items"]) == 3

    # Plan customers list (empty initially)
    assert staff1.get(f"/api/v1/motor/plans/{p_comp['id']}/customers").json()["total"] == 0

    # Walk-in & portal requirements -> match-preview -> suggest -> portal compare -> accept/decline
    req_w = staff1.post("/api/v1/motor/requirements", json={
        "customer_id": str(w["cust1"].id), "vehicle_type": "private_car", "fuel_type": "petrol",
        "cover_type": "comprehensive", "make_model": "Hyundai Creta", "manufacturing_year": 2024,
        "engine_cc": 1497, "zone": "zone_a", "expected_idv": "1000000.00", "previous_ncb_percent": 20,
    })
    assert req_w.status_code == 201 and req_w.json()["source"] == "walk_in"
    req_id = req_w.json()["id"]

    assert p1.post("/api/v1/customer-portal/motor/requirements", json={
        "vehicle_type": "private_car", "fuel_type": "petrol", "cover_type": "comprehensive",
        "make_model": "Honda City", "manufacturing_year": 2024, "engine_cc": 1498, "zone": "zone_a", "expected_idv": "900000.00",
    }).status_code == 201

    mp = staff1.post(f"/api/v1/motor/requirements/{req_id}/match-preview")
    assert mp.status_code == 200 and len(mp.json()) == 3
    assert mp.json()[0]["match_score"] == 100

    s1 = staff1.post(f"/api/v1/motor/requirements/{req_id}/suggest", json={"plan_id": p_comp["id"]}).json()
    s2 = staff1.post(f"/api/v1/motor/requirements/{req_id}/suggest", json={"plan_id": p_tp["id"]}).json()

    # Portal compare + cross-customer/cross-tenant 404
    pcmp = p1.get(f"/api/v1/customer-portal/motor/requirements/{req_id}/compare")
    assert pcmp.status_code == 200 and len(pcmp.json()["items"]) == 2
    assert p2.get(f"/api/v1/customer-portal/motor/requirements/{req_id}/compare").status_code == 404
    assert staff2.get(f"/api/v1/motor/requirements/{req_id}").status_code == 404

    # Portal decline blank reason -> 422, with reason -> 200
    assert p1.post(f"/api/v1/customer-portal/motor/requirements/suggestions/{s2['id']}/respond", json={"decision": "declined"}).status_code == 422
    assert p1.post(f"/api/v1/customer-portal/motor/requirements/suggestions/{s2['id']}/respond", json={"decision": "declined", "decline_reason": "Need OD cover"}).status_code == 200

    # Accept s1 -> requirement converted
    r_acc = p1.post(f"/api/v1/customer-portal/motor/requirements/suggestions/{s1['id']}/respond", json={"decision": "accepted"})
    assert r_acc.status_code == 200 and r_acc.json()["status"] == "accepted"
    assert staff1.get(f"/api/v1/motor/requirements/{req_id}").json()["status"] == "converted"

    # Expired suggestion -> 400
    s3 = staff1.post(f"/api/v1/motor/requirements/{req_id}/suggest", json={"plan_id": p_od["id"]}).json()
    row = db_session.query(MotorPlanSuggestion).filter(MotorPlanSuggestion.id == uuid.UUID(s3["id"])).first()
    row.expires_at = utcnow_naive() - timedelta(days=1)
    db_session.commit()
    assert p1.post(f"/api/v1/customer-portal/motor/requirements/suggestions/{s3['id']}/respond", json={"decision": "accepted"}).status_code == 400
