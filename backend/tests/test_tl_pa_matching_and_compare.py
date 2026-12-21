"""Tests for Term Life & Personal Accident:
- Deterministic match-preview
- Plan suggestions (staff suggest -> portal list & accept/decline, 422 blank decline reason, 400 expired)
- Side-by-side plan comparison (2-3 plans, 422 for <2 or >3)
- Cross-tenant and cross-customer 404 isolation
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
from app.models.personal_accident import PaPlan, PaPlanRate, PaPlanSuggestion
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.term_life import TlPlan, TlPlanRate, TlPlanRider, TlPlanSuggestion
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
            default_config={
                "enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]
            },
        )
        db_session.add(pack)
        db_session.flush()

    owner_role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    slug = uuid.uuid4().hex[:6]

    def _mk_tenant(tag: str):
        t = Tenant(id=uuid.uuid4(), name=f"Match {tag} {slug}", industry="insurance_agencies", business_type=None, status="Active")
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
        admin = User(id=uuid.uuid4(), tenant_id=t.id, full_name=f"Admin {tag}", email=f"admin_{tag}_{slug}@match.local", password="h", status="Active")
        db_session.add(admin)
        db_session.flush()
        db_session.add(UserRole(user_id=admin.id, role_id=owner_role.id))
        db_session.add(InsInsurerProfile(id=uuid.uuid4(), tenant_id=t.id, company_name=f"MatchCo {tag}", irdai_registration_no=f"IRDAI-{tag}-{slug}"))
        acct = Account(id=uuid.uuid4(), tenant_id=t.id, name=f"Acct {tag}", created_by=admin.id)
        db_session.add(acct)
        db_session.flush()
        return t, admin, acct

    t1, admin1, acct1 = _mk_tenant("T1")
    t2, admin2, _ = _mk_tenant("T2")

    c1 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, full_name="Alice", email=f"alice_{slug}@m.local", created_by=admin1.id)
    c2 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, full_name="Bob", email=f"bob_{slug}@m.local", created_by=admin1.id)
    db_session.add_all([c1, c2])
    db_session.flush()

    pu1 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, contact_id=c1.id, email=c1.email, password_hash="h", status="Active")
    pu2 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, contact_id=c2.id, email=c2.email, password_hash="h", status="Active")
    db_session.add_all([pu1, pu2])

    cust1 = InsCustomer(
        id=uuid.uuid4(), tenant_id=t1.id, contact_id=c1.id, account_id=acct1.id,
        full_name="Alice", phone=f"96611{uuid.uuid4().hex[:5]}", email=c1.email,
        dob=date(1995, 1, 1), gender="female",
    )
    cust2 = InsCustomer(
        id=uuid.uuid4(), tenant_id=t1.id, contact_id=c2.id, account_id=acct1.id,
        full_name="Bob", phone=f"96612{uuid.uuid4().hex[:5]}", email=c2.email,
        dob=date(1990, 1, 1), gender="male",
    )
    db_session.add_all([cust1, cust2])
    db_session.flush()

    # Two active Term Life plans + rates + rider
    tl1 = TlPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="TL Basic", plan_code=f"TLB-{slug}",
        status="active", term_min_years=10, term_max_years=30, min_entry_age=18, max_entry_age=60,
        sum_assured_options=[5000000], gst_percent=Decimal("18.00"), suicide_clause_months=12, contestability_years=3, is_active=True,
    )
    tl2 = TlPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="TL Plus", plan_code=f"TLP-{slug}",
        status="active", term_min_years=10, term_max_years=35, min_entry_age=18, max_entry_age=65,
        sum_assured_options=[5000000], gst_percent=Decimal("18.00"), suicide_clause_months=12, contestability_years=3, is_active=True,
    )
    db_session.add_all([tl1, tl2])
    db_session.flush()
    db_session.add_all([
        TlPlanRate(id=uuid.uuid4(), tenant_id=t1.id, plan_id=tl1.id, age_min=18, age_max=40, gender="female", is_smoker=False, term_years=20, sum_assured=Decimal("5000000.00"), annual_premium=Decimal("10000.00"), is_active=True),
        TlPlanRate(id=uuid.uuid4(), tenant_id=t1.id, plan_id=tl2.id, age_min=18, age_max=40, gender="female", is_smoker=False, term_years=20, sum_assured=Decimal("5000000.00"), annual_premium=Decimal("12000.00"), is_active=True),
        TlPlanRider(id=uuid.uuid4(), tenant_id=t1.id, plan_id=tl2.id, name="ADB", rider_code="accidental_death", payout_type="fixed", payout_value=Decimal("1000000.00"), premium_type="fixed", premium_value=Decimal("500.00"), is_mandatory=False, is_active=True),
    ])

    # Two active PA plans + rates
    pa1 = PaPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="PA Shield", plan_code=f"PAS-{slug}",
        status="active", min_entry_age=18, max_entry_age=65, sum_insured_options=[1000000],
        gst_percent=Decimal("18.00"), ptd_payout_percent=Decimal("100.00"), ttd_weekly_percent=Decimal("1.00"),
        ttd_max_weeks=100, ppd_schedule={"loss_of_thumb": 25, "loss_of_eye": 50}, is_active=True,
    )
    pa2 = PaPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="PA Max", plan_code=f"PAM-{slug}",
        status="active", min_entry_age=18, max_entry_age=60, sum_insured_options=[1000000],
        gst_percent=Decimal("18.00"), ptd_payout_percent=Decimal("125.00"), ttd_weekly_percent=Decimal("1.50"),
        ttd_max_weeks=104, ppd_schedule={"loss_of_thumb": 30}, is_active=True,
    )
    db_session.add_all([pa1, pa2])
    db_session.flush()
    db_session.add_all([
        PaPlanRate(id=uuid.uuid4(), tenant_id=t1.id, plan_id=pa1.id, occupation_class="class_1", age_min=18, age_max=45, sum_insured=Decimal("1000000.00"), annual_premium=Decimal("2000.00"), is_active=True),
        PaPlanRate(id=uuid.uuid4(), tenant_id=t1.id, plan_id=pa2.id, occupation_class="class_1", age_min=18, age_max=45, sum_insured=Decimal("1000000.00"), annual_premium=Decimal("2800.00"), is_active=True),
    ])
    db_session.commit()

    return {
        "admin1_ctx": {"user_id": str(admin1.id), "tenant_id": str(t1.id), "role": "Tenant Owner", "email": admin1.email},
        "admin2_ctx": {"user_id": str(admin2.id), "tenant_id": str(t2.id), "role": "Tenant Owner", "email": admin2.email},
        "pu1_ctx": {"portal_user_id": pu1.id, "tenant_id": t1.id, "account_id": acct1.id, "contact_id": c1.id, "email": pu1.email, "linked": {}},
        "pu2_ctx": {"portal_user_id": pu2.id, "tenant_id": t1.id, "account_id": acct1.id, "contact_id": c2.id, "email": pu2.email, "linked": {}},
        "cust1": cust1, "tl1": tl1, "tl2": tl2, "pa1": pa1, "pa2": pa2,
    }


def test_tl_match_suggest_portal_and_compare(db_session, api_client_factory):
    w = _setup_world(db_session)
    staff1 = api_client_factory(staff_ctx=w["admin1_ctx"])
    staff2 = api_client_factory(staff_ctx=w["admin2_ctx"])
    portal1 = api_client_factory(portal_ctx=w["pu1_ctx"])
    portal2 = api_client_factory(portal_ctx=w["pu2_ctx"])

    # Create TL requirement
    req = staff1.post(
        "/api/v1/term-life/requirements",
        json={"customer_id": str(w["cust1"].id), "requested_cover_amount": "5000000", "term_years": 20, "is_smoker": False},
    ).json()

    # Match preview returns both plans with score 100 and exact quote total
    m = staff1.post(f"/api/v1/term-life/requirements/{req['id']}/match-preview")
    assert m.status_code == 200, m.text
    assert len(m.json()) == 2
    assert m.json()[0]["match_score"] == 100
    assert Decimal(m.json()[0]["quoted_total_premium"]) == Decimal("11800.00")

    # Suggest tl1 and tl2
    s1 = staff1.post(f"/api/v1/term-life/requirements/{req['id']}/suggest", json={"plan_id": str(w["tl1"].id)})
    assert s1.status_code == 201, s1.text
    s2 = staff1.post(f"/api/v1/term-life/requirements/{req['id']}/suggest", json={"plan_id": str(w["tl2"].id)})
    assert s2.status_code == 201, s2.text

    # Cross-tenant & cross-customer 404
    assert staff2.get(f"/api/v1/term-life/requirements/{req['id']}/suggestions").status_code == 404
    assert portal2.get(f"/api/v1/customer-portal/term-life/requirements/{req['id']}/suggestions").status_code == 404
    assert portal2.post(f"/api/v1/customer-portal/term-life/requirements/suggestions/{s1.json()['id']}/respond", json={"decision": "accepted"}).status_code == 404

    # Portal decline without reason -> 422, with reason -> 200
    r = portal1.post(f"/api/v1/customer-portal/term-life/requirements/suggestions/{s1.json()['id']}/respond", json={"decision": "declined"})
    assert r.status_code == 422, r.text
    r = portal1.post(f"/api/v1/customer-portal/term-life/requirements/suggestions/{s1.json()['id']}/respond", json={"decision": "declined", "decline_reason": "Want higher term"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "declined"

    # Accept s2 -> requirement converted
    r = portal1.post(f"/api/v1/customer-portal/term-life/requirements/suggestions/{s2.json()['id']}/respond", json={"decision": "accepted"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "accepted"

    # Expired suggestion cannot be accepted -> 400
    s3 = staff1.post(f"/api/v1/term-life/requirements/{req['id']}/suggest", json={"plan_id": str(w["tl1"].id)}).json()
    row = db_session.query(TlPlanSuggestion).filter(TlPlanSuggestion.id == uuid.UUID(s3["id"])).first()
    row.expires_at = utcnow_naive() - timedelta(days=1)
    db_session.commit()
    r = portal1.post(f"/api/v1/customer-portal/term-life/requirements/suggestions/{s3['id']}/respond", json={"decision": "accepted"})
    assert r.status_code == 400, r.text

    # Side-by-side compare (422 for <2 or >3, 200 for 2)
    assert staff1.post("/api/v1/term-life/plans/compare", json={"plan_ids": [str(w["tl1"].id)], "age": 30, "gender": "female", "term_years": 20, "sum_assured": "5000000"}).status_code == 422
    assert staff1.post("/api/v1/term-life/plans/compare", json={"plan_ids": [str(w["tl1"].id), str(w["tl2"].id), str(w["tl1"].id), str(w["tl2"].id)], "age": 30, "gender": "female", "term_years": 20, "sum_assured": "5000000"}).status_code == 422
    cmp_res = staff1.post("/api/v1/term-life/plans/compare", json={"plan_ids": [str(w["tl1"].id), str(w["tl2"].id)], "age": 30, "gender": "female", "term_years": 20, "sum_assured": "5000000"})
    assert cmp_res.status_code == 200, cmp_res.text
    items = cmp_res.json()["items"]
    assert len(items) == 2
    assert Decimal(items[0]["total_payable"]) == Decimal("11800.00")
    assert items[1]["riders_count"] == 1


def test_pa_match_suggest_portal_and_compare(db_session, api_client_factory):
    w = _setup_world(db_session)
    staff1 = api_client_factory(staff_ctx=w["admin1_ctx"])
    staff2 = api_client_factory(staff_ctx=w["admin2_ctx"])
    portal1 = api_client_factory(portal_ctx=w["pu1_ctx"])
    portal2 = api_client_factory(portal_ctx=w["pu2_ctx"])

    req = staff1.post(
        "/api/v1/personal-accident/requirements",
        json={"customer_id": str(w["cust1"].id), "requested_cover_amount": "1000000", "occupation_class": "class_1"},
    ).json()

    m = staff1.post(f"/api/v1/personal-accident/requirements/{req['id']}/match-preview")
    assert m.status_code == 200, m.text
    assert len(m.json()) == 2
    assert m.json()[0]["match_score"] == 100
    assert Decimal(m.json()[0]["quoted_total_premium"]) == Decimal("2360.00")

    s1 = staff1.post(f"/api/v1/personal-accident/requirements/{req['id']}/suggest", json={"plan_id": str(w["pa1"].id)})
    assert s1.status_code == 201, s1.text

    # Cross-tenant & cross-customer 404
    assert staff2.get(f"/api/v1/personal-accident/requirements/{req['id']}/suggestions").status_code == 404
    assert portal2.get(f"/api/v1/customer-portal/personal-accident/requirements/{req['id']}/suggestions").status_code == 404

    # Decline without reason -> 422, accept -> 200
    assert portal1.post(f"/api/v1/customer-portal/personal-accident/requirements/suggestions/{s1.json()['id']}/respond", json={"decision": "declined"}).status_code == 422
    r = portal1.post(f"/api/v1/customer-portal/personal-accident/requirements/suggestions/{s1.json()['id']}/respond", json={"decision": "accepted"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "accepted"

    # Expired suggestion -> 400
    s2 = staff1.post(f"/api/v1/personal-accident/requirements/{req['id']}/suggest", json={"plan_id": str(w["pa2"].id)}).json()
    row = db_session.query(PaPlanSuggestion).filter(PaPlanSuggestion.id == uuid.UUID(s2["id"])).first()
    row.expires_at = utcnow_naive() - timedelta(days=1)
    db_session.commit()
    assert portal1.post(f"/api/v1/customer-portal/personal-accident/requirements/suggestions/{s2['id']}/respond", json={"decision": "accepted"}).status_code == 400

    # Side-by-side compare
    assert staff1.post("/api/v1/personal-accident/plans/compare", json={"plan_ids": [str(w["pa1"].id)], "age": 30, "occupation_class": "class_1", "sum_insured": "1000000"}).status_code == 422
    cmp_res = staff1.post("/api/v1/personal-accident/plans/compare", json={"plan_ids": [str(w["pa1"].id), str(w["pa2"].id)], "age": 30, "occupation_class": "class_1", "sum_insured": "1000000"})
    assert cmp_res.status_code == 200, cmp_res.text
    items = cmp_res.json()["items"]
    assert len(items) == 2
    assert items[0]["ppd_schedule_count"] == 2
    assert Decimal(items[1]["ptd_payout_percent"]) == Decimal("125.00")
    assert Decimal(items[0]["total_payable"]) == Decimal("2360.00")
