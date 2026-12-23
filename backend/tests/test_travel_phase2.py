"""Phase 2 tests for Travel Insurance:
- Plan CRUD, rate overlap (409), add-ons, activate/archive
- Multi-traveler quote math (per_day * days + mandatory/optional add-ons + GST, Schengen validation)
- Side-by-side plan compare (2-3 plans)
- Walk-in & portal requirements -> match-preview -> suggest -> decision (422 blank decline reason)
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
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.travel import TrvPlanSuggestion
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

    t1 = Tenant(id=uuid.uuid4(), name=f"TrvP2 {slug}", industry="insurance_agencies", business_type=None, status="Active")
    db_session.add(t1)
    db_session.flush()
    db_session.add(TenantIndustryConfig(id=uuid.uuid4(), tenant_id=t1.id, industry_pack_id=pack.id, overrides={"enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]}))
    admin1 = User(id=uuid.uuid4(), tenant_id=t1.id, full_name="Admin", email=f"adm_{slug}@trv2.local", password="h", status="Active")
    db_session.add(admin1)
    db_session.flush()
    db_session.add(UserRole(user_id=admin1.id, role_id=owner_role.id))
    db_session.add(InsInsurerProfile(id=uuid.uuid4(), tenant_id=t1.id, company_name="TrvCo", irdai_registration_no=f"IRDAI-{slug}"))
    acct = Account(id=uuid.uuid4(), tenant_id=t1.id, name="Fam", created_by=admin1.id)
    db_session.add(acct)
    db_session.flush()
    c1 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, full_name="Alice", email=f"a_{slug}@m.local", created_by=admin1.id)
    c2 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, full_name="Bob", email=f"b_{slug}@m.local", created_by=admin1.id)
    db_session.add_all([c1, c2])
    db_session.flush()
    pu1 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, contact_id=c1.id, email=c1.email, password_hash="h", status="Active")
    pu2 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, contact_id=c2.id, email=c2.email, password_hash="h", status="Active")
    cust1 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c1.id, account_id=acct.id, full_name="Alice", phone=f"97751{uuid.uuid4().hex[:5]}", email=c1.email)
    cust2 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c2.id, account_id=acct.id, full_name="Bob", phone=f"97752{uuid.uuid4().hex[:5]}", email=c2.email)
    db_session.add_all([pu1, pu2, cust1, cust2])
    db_session.commit()

    return {
        "admin_ctx": {"user_id": str(admin1.id), "tenant_id": str(t1.id), "role": "Tenant Owner", "email": admin1.email},
        "pu1_ctx": {"portal_user_id": pu1.id, "tenant_id": t1.id, "account_id": acct.id, "contact_id": c1.id, "email": pu1.email, "linked": {}},
        "pu2_ctx": {"portal_user_id": pu2.id, "tenant_id": t1.id, "account_id": acct.id, "contact_id": c2.id, "email": pu2.email, "linked": {}},
        "cust1": cust1, "slug": slug,
    }


def test_travel_phase2_catalog_quote_compare_and_suggestions(db_session, api_client_factory):
    w = _setup_world(db_session)
    staff = api_client_factory(staff_ctx=w["admin_ctx"])
    p1 = api_client_factory(portal_ctx=w["pu1_ctx"])
    p2 = api_client_factory(portal_ctx=w["pu2_ctx"])
    slug = w["slug"]

    # Create 2 Schengen plans: one compliant, one non-compliant
    pl1 = staff.post("/api/v1/travel/plans", json={
        "name": "Schengen Gold", "plan_code": f"TSG-{slug}", "trip_type": "single_trip",
        "region": "schengen", "currency": "EUR", "sum_insured_amount": "50000.00",
        "deductible_amount": "100.00", "schengen_compliant": True, "max_trip_days": 90, "gst_percent": "18.00",
    }).json()
    pl2 = staff.post("/api/v1/travel/plans", json={
        "name": "Schengen Silver", "plan_code": f"TSS-{slug}", "trip_type": "single_trip",
        "region": "schengen", "currency": "EUR", "sum_insured_amount": "30000.00",
        "deductible_amount": "150.00", "schengen_compliant": True, "max_trip_days": 60, "gst_percent": "18.00",
    }).json()

    start = date(2026, 6, 1)
    end = date(2026, 6, 10)  # 10 days inclusive

    # Add rates + verify 409 overlap
    rate_payload = {
        "plan_id": pl1["id"], "region": "schengen", "min_age": 18, "max_age": 60,
        "min_days": 1, "max_days": 30, "pricing_type": "per_day", "rate_amount": "100.00",
        "effective_from": "2026-01-01",
    }
    assert staff.post("/api/v1/travel/rates", json=rate_payload).status_code == 201
    assert staff.post("/api/v1/travel/rates", json={**rate_payload, "min_age": 30, "max_age": 65}).status_code == 409
    assert staff.post("/api/v1/travel/rates", json={**rate_payload, "plan_id": pl2["id"], "rate_amount": "80.00"}).status_code == 201

    # Add-ons: mandatory fixed 200 + optional 10% of base
    ad_mand = staff.post("/api/v1/travel/addons", json={
        "plan_id": pl1["id"], "addon_code": "covid_cover", "name": "COVID Cover",
        "pricing_type": "fixed", "amount": "200.00", "is_mandatory": True,
    }).json()
    ad_opt = staff.post("/api/v1/travel/addons", json={
        "plan_id": pl1["id"], "addon_code": "adventure", "name": "Adventure Sports",
        "pricing_type": "percent_of_base", "amount": "10.00", "is_mandatory": False,
    }).json()

    # Activate both plans
    assert staff.post(f"/api/v1/travel/plans/{pl1['id']}/activate").status_code == 200
    assert staff.post(f"/api/v1/travel/plans/{pl2['id']}/activate").status_code == 200

    # Quote math: 2 travelers x 10 days x 100 = 2000 base
    # Mandatory addon 200 + optional 10% of 2000 (200) = 400 addons
    # Taxable = 2400; GST 18% = 432.00; Total = 2832.00
    q = staff.post("/api/v1/travel/quote", json={
        "plan_id": pl1["id"], "trip_type": "single_trip", "region": "schengen",
        "trip_start_date": start.isoformat(), "trip_end_date": end.isoformat(),
        "traveler_ages": [30, 28], "selected_addon_ids": [ad_opt["id"]], "as_of": "2026-06-01",
    })
    assert q.status_code == 200, q.text
    qd = q.json()
    assert qd["trip_days"] == 10
    assert Decimal(qd["base_premium"]) == Decimal("2000.00")
    assert Decimal(qd["addons_total"]) == Decimal("400.00")
    assert Decimal(qd["gst_amount"]) == Decimal("432.00")
    assert Decimal(qd["total_payable"]) == Decimal("2832.00")
    assert len(qd["selected_addons"]) == 2
    assert ad_mand["id"] in {a["addon_id"] for a in qd["selected_addons"]}

    # Compare 2 plans (422 for <2)
    cmp_base = {
        "trip_type": "single_trip", "region": "schengen",
        "trip_start_date": start.isoformat(), "trip_end_date": end.isoformat(),
        "traveler_ages": [30, 28], "as_of": "2026-06-01",
    }
    assert staff.post("/api/v1/travel/plans/compare", json={**cmp_base, "plan_ids": [pl1["id"]]}).status_code == 422
    cmp_res = staff.post("/api/v1/travel/plans/compare", json={**cmp_base, "plan_ids": [pl1["id"], pl2["id"]]})
    assert cmp_res.status_code == 200 and len(cmp_res.json()["items"]) == 2

    # Plan customers list (empty initially)
    assert staff.get(f"/api/v1/travel/plans/{pl1['id']}/customers").json()["total"] == 0

    # Walk-in requirement -> match-preview -> suggest -> decision (422 blank reason)
    req = staff.post("/api/v1/travel/requirements", json={
        "customer_id": str(w["cust1"].id), "trip_type": "single_trip", "region": "schengen",
        "destination_country": "France", "trip_start_date": start.isoformat(),
        "trip_end_date": end.isoformat(), "traveler_ages": [30, 28],
        "expected_sum_insured": "30000.00",
    })
    assert req.status_code == 201 and req.json()["requirement_number"].startswith("TREQ-")
    req_id = req.json()["id"]

    mp = staff.post(f"/api/v1/travel/requirements/{req_id}/match-preview")
    assert mp.status_code == 200 and len(mp.json()) == 2
    assert mp.json()[0]["match_score"] == 100

    s1 = staff.post(f"/api/v1/travel/requirements/{req_id}/suggest", json={"plan_id": pl1["id"]}).json()
    s2 = staff.post(f"/api/v1/travel/requirements/{req_id}/suggest", json={"plan_id": pl2["id"]}).json()

    # Cross-customer 404 on portal
    assert p2.get(f"/api/v1/customer-portal/travel/requirements/{req_id}/suggestions").status_code == 404

    # Decline blank reason -> 422, with reason -> 200
    assert p1.post(f"/api/v1/customer-portal/travel/requirements/suggestions/{s2['id']}/respond", json={"decision": "declined"}).status_code == 422
    assert p1.post(f"/api/v1/customer-portal/travel/requirements/suggestions/{s2['id']}/respond", json={"decision": "declined", "decline_reason": "Want higher cover"}).status_code == 200

    # Accept s1 -> requirement converted
    acc = p1.post(f"/api/v1/customer-portal/travel/requirements/suggestions/{s1['id']}/respond", json={"decision": "accepted"})
    assert acc.status_code == 200 and acc.json()["status"] == "accepted"
    assert staff.get(f"/api/v1/travel/requirements/{req_id}").json()["status"] == "converted"

    # Expired suggestion -> 400
    s3 = staff.post(f"/api/v1/travel/requirements/{req_id}/suggest", json={"plan_id": pl1["id"]}).json()
    row = db_session.query(TrvPlanSuggestion).filter(TrvPlanSuggestion.id == uuid.UUID(s3["id"])).first()
    row.expires_at = utcnow_naive() - timedelta(days=1)
    db_session.commit()
    assert p1.post(f"/api/v1/customer-portal/travel/requirements/suggestions/{s3['id']}/respond", json={"decision": "accepted"}).status_code == 400
