"""Tests for Customer Portal suggested-plan comparison across Health, Term Life & PA."""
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
from app.models.insurance import (
    InsCustomer,
    InsInsurerProfile,
    InsPlan,
    InsPlanRequirement,
    InsPlanSuggestion,
)
from app.models.personal_accident import PaPlan, PaPlanSuggestion, PaRequirement
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.term_life import TlPlan, TlPlanRider, TlPlanSuggestion, TlRequirement
from app.models.user import User
from app.models.user_role import UserRole


def test_portal_compare_suggested_plans_all_lines_and_isolation(db_session, api_client_factory):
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
    t = Tenant(id=uuid.uuid4(), name=f"PCmp {slug}", industry="insurance_agencies", business_type=None, status="Active")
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
    admin = User(id=uuid.uuid4(), tenant_id=t.id, full_name="Admin", email=f"adm_{slug}@pcmp.local", password="h", status="Active")
    db_session.add(admin)
    db_session.flush()
    db_session.add(UserRole(user_id=admin.id, role_id=owner_role.id))
    db_session.add(InsInsurerProfile(id=uuid.uuid4(), tenant_id=t.id, company_name="PCmpCo", irdai_registration_no=f"IRDAI-{slug}"))
    acct = Account(id=uuid.uuid4(), tenant_id=t.id, name="Fam", created_by=admin.id)
    db_session.add(acct)
    db_session.flush()

    c1 = Contact(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, full_name="C1", email=f"c1_{slug}@m.local", created_by=admin.id)
    c2 = Contact(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, full_name="C2", email=f"c2_{slug}@m.local", created_by=admin.id)
    db_session.add_all([c1, c2])
    db_session.flush()
    pu1 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, contact_id=c1.id, email=c1.email, password_hash="h", status="Active")
    pu2 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, contact_id=c2.id, email=c2.email, password_hash="h", status="Active")
    cust1 = InsCustomer(id=uuid.uuid4(), tenant_id=t.id, contact_id=c1.id, account_id=acct.id, full_name="C1", phone=f"95511{uuid.uuid4().hex[:5]}", email=c1.email, dob=date(1992, 1, 1), gender="male", city="Hyderabad")
    cust2 = InsCustomer(id=uuid.uuid4(), tenant_id=t.id, contact_id=c2.id, account_id=acct.id, full_name="C2", phone=f"95512{uuid.uuid4().hex[:5]}", email=c2.email, dob=date(1993, 1, 1), gender="female")
    db_session.add_all([pu1, pu2, cust1, cust2])
    db_session.flush()

    # Health
    hp1 = InsPlan(id=uuid.uuid4(), tenant_id=t.id, name="Health A", plan_code=f"HA-{slug}", plan_type="individual", status="active", sum_insured_options=[500000], is_active=True, initial_waiting_days=30, ped_waiting_months=36)
    hp2 = InsPlan(id=uuid.uuid4(), tenant_id=t.id, name="Health B", plan_code=f"HB-{slug}", plan_type="individual", status="active", sum_insured_options=[500000], is_active=True, initial_waiting_days=15, ped_waiting_months=24)
    db_session.add_all([hp1, hp2])
    db_session.flush()
    hreq = InsPlanRequirement(id=uuid.uuid4(), tenant_id=t.id, customer_id=cust1.id, plan_type="individual", city_tier=1, sum_insured_wanted=Decimal("500000.00"), tenure_years=1, status="quoted")
    db_session.add(hreq)
    db_session.flush()
    db_session.add_all([
        InsPlanSuggestion(id=uuid.uuid4(), tenant_id=t.id, requirement_id=hreq.id, plan_id=hp1.id, estimated_base_premium=Decimal("8000.00"), riders_total=Decimal("0.00"), floater_discount=Decimal("0.00"), gst_amount=Decimal("1440.00"), total_payable=Decimal("9440.00"), breakdown_json={}, valid_until=utcnow_naive() + timedelta(days=30)),
        InsPlanSuggestion(id=uuid.uuid4(), tenant_id=t.id, requirement_id=hreq.id, plan_id=hp2.id, estimated_base_premium=Decimal("10000.00"), riders_total=Decimal("0.00"), floater_discount=Decimal("0.00"), gst_amount=Decimal("1800.00"), total_payable=Decimal("11800.00"), breakdown_json={}, valid_until=utcnow_naive() + timedelta(days=30)),
    ])

    # Term Life
    tl1 = TlPlan(id=uuid.uuid4(), tenant_id=t.id, name="TL A", plan_code=f"TLA-{slug}", status="active", term_min_years=10, term_max_years=30, sum_assured_options=[5000000], is_active=True)
    tl2 = TlPlan(id=uuid.uuid4(), tenant_id=t.id, name="TL B", plan_code=f"TLB-{slug}", status="active", term_min_years=10, term_max_years=35, sum_assured_options=[5000000], is_active=True)
    db_session.add_all([tl1, tl2])
    db_session.flush()
    db_session.add(TlPlanRider(id=uuid.uuid4(), tenant_id=t.id, plan_id=tl2.id, name="ADB", rider_code="accidental_death", payout_type="fixed", payout_value=Decimal("500000.00"), premium_type="fixed", premium_value=Decimal("300.00"), is_mandatory=False, is_active=True))
    treq = TlRequirement(id=uuid.uuid4(), tenant_id=t.id, requirement_number=f"TLREQ-{slug}", customer_id=cust1.id, source="portal", requested_cover_amount=Decimal("5000000.00"), term_years=20, status="quoted")
    db_session.add(treq)
    db_session.flush()
    db_session.add_all([
        TlPlanSuggestion(id=uuid.uuid4(), tenant_id=t.id, requirement_id=treq.id, plan_id=tl1.id, customer_id=cust1.id, quoted_base_premium=Decimal("10000.00"), quoted_gst_amount=Decimal("1800.00"), quoted_total_premium=Decimal("11800.00"), match_score=100, match_reasons=["Matched"], status="suggested"),
        TlPlanSuggestion(id=uuid.uuid4(), tenant_id=t.id, requirement_id=treq.id, plan_id=tl2.id, customer_id=cust1.id, quoted_base_premium=Decimal("12000.00"), quoted_gst_amount=Decimal("2160.00"), quoted_total_premium=Decimal("14160.00"), match_score=100, match_reasons=["Matched"], status="suggested"),
    ])

    # PA
    pa1 = PaPlan(id=uuid.uuid4(), tenant_id=t.id, name="PA A", plan_code=f"PAA-{slug}", status="active", sum_insured_options=[1000000], ppd_schedule={"thumb": 25}, is_active=True)
    pa2 = PaPlan(id=uuid.uuid4(), tenant_id=t.id, name="PA B", plan_code=f"PAB-{slug}", status="active", sum_insured_options=[1000000], ptd_payout_percent=Decimal("125.00"), ppd_schedule={"thumb": 25, "eye": 50}, is_active=True)
    db_session.add_all([pa1, pa2])
    db_session.flush()
    preq = PaRequirement(id=uuid.uuid4(), tenant_id=t.id, requirement_number=f"PAREQ-{slug}", customer_id=cust1.id, source="portal", requested_cover_amount=Decimal("1000000.00"), occupation_class="class_1", status="quoted")
    db_session.add(preq)
    db_session.flush()
    db_session.add_all([
        PaPlanSuggestion(id=uuid.uuid4(), tenant_id=t.id, requirement_id=preq.id, plan_id=pa1.id, customer_id=cust1.id, quoted_base_premium=Decimal("2000.00"), quoted_gst_amount=Decimal("360.00"), quoted_total_premium=Decimal("2360.00"), match_score=100, match_reasons=["Matched"], status="suggested"),
        PaPlanSuggestion(id=uuid.uuid4(), tenant_id=t.id, requirement_id=preq.id, plan_id=pa2.id, customer_id=cust1.id, quoted_base_premium=Decimal("2500.00"), quoted_gst_amount=Decimal("450.00"), quoted_total_premium=Decimal("2950.00"), match_score=100, match_reasons=["Matched"], status="suggested"),
    ])
    db_session.commit()

    p1 = api_client_factory(portal_ctx={"portal_user_id": pu1.id, "tenant_id": t.id, "account_id": acct.id, "contact_id": c1.id, "email": pu1.email, "linked": {}})
    p2 = api_client_factory(portal_ctx={"portal_user_id": pu2.id, "tenant_id": t.id, "account_id": acct.id, "contact_id": c2.id, "email": pu2.email, "linked": {}})

    # Owner gets side-by-side suggested plans for all 3 lines
    rh = p1.get(f"/api/v1/customer-portal/insurance/requirements/{hreq.id}/compare")
    assert rh.status_code == 200, rh.text
    assert len(rh.json()["items"]) == 2
    assert rh.json()["items"][0]["total_payable"] == "9440.00"

    rt = p1.get(f"/api/v1/customer-portal/term-life/requirements/{treq.id}/compare")
    assert rt.status_code == 200, rt.text
    assert len(rt.json()["items"]) == 2
    assert rt.json()["items"][1]["riders_count"] == 1

    rp = p1.get(f"/api/v1/customer-portal/personal-accident/requirements/{preq.id}/compare")
    assert rp.status_code == 200, rp.text
    assert len(rp.json()["items"]) == 2
    assert rp.json()["items"][1]["ppd_schedule_count"] == 2

    # Cross-customer isolation -> 404 on all 3 lines
    assert p2.get(f"/api/v1/customer-portal/insurance/requirements/{hreq.id}/compare").status_code == 404
    assert p2.get(f"/api/v1/customer-portal/term-life/requirements/{treq.id}/compare").status_code == 404
    assert p2.get(f"/api/v1/customer-portal/personal-accident/requirements/{preq.id}/compare").status_code == 404
