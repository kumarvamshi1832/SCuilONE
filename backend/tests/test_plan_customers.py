"""Tests for Plan Customers / Subscribers endpoints (Health & Term Life)."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.industry_pack import IndustryPack
from app.models.insurance import InsCustomer, InsPlan, InsPolicy, InsProposal
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.term_life import TlPlan, TlPolicy, TlProposal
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
    guest_role = Role(id=uuid.uuid4(), name=f"guest_{uuid.uuid4().hex[:6]}")
    db_session.add(guest_role)
    db_session.flush()

    def _make_tenant(slug: str):
        t = Tenant(id=uuid.uuid4(), name=f"PlanCust {slug}", industry="insurance_agencies", business_type=None, status="Active")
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
        admin = User(id=uuid.uuid4(), tenant_id=t.id, full_name=f"Admin {slug}", email=f"admin_{slug}@pc.local", password="h", status="Active")
        guest = User(id=uuid.uuid4(), tenant_id=t.id, full_name=f"Guest {slug}", email=f"guest_{slug}@pc.local", password="h", status="Active")
        db_session.add_all([admin, guest])
        db_session.flush()
        db_session.add_all([UserRole(user_id=admin.id, role_id=owner_role.id), UserRole(user_id=guest.id, role_id=guest_role.id)])

        c1 = InsCustomer(id=uuid.uuid4(), tenant_id=t.id, full_name="Alice Rao", phone=f"98110{uuid.uuid4().hex[:5]}", email=f"alice_{slug}@mail.local", pan="******123A", id_number_masked="4321")
        c2 = InsCustomer(id=uuid.uuid4(), tenant_id=t.id, full_name="Bob Verma", phone=f"98120{uuid.uuid4().hex[:5]}", email=f"bob_{slug}@mail.local", pan="******456B", id_number_masked="8765")
        db_session.add_all([c1, c2])
        db_session.flush()

        # Health plan + 2 policies (1 active, 1 lapsed)
        h_plan = InsPlan(id=uuid.uuid4(), tenant_id=t.id, name="Health Gold", plan_code=f"HG-{slug}", plan_type="individual", status="active", sum_insured_options=[500000], tenure_options=[1], is_active=True)
        h_other = InsPlan(id=uuid.uuid4(), tenant_id=t.id, name="Health Other", plan_code=f"HO-{slug}", plan_type="individual", status="active", sum_insured_options=[500000], tenure_options=[1], is_active=True)
        db_session.add_all([h_plan, h_other])
        db_session.flush()
        hp1 = InsProposal(id=uuid.uuid4(), tenant_id=t.id, proposal_number=f"HP1-{slug}", customer_id=c1.id, plan_id=h_plan.id, base_payable=Decimal("10000.00"), final_payable=Decimal("11800.00"), underwriting_status="approved")
        hp2 = InsProposal(id=uuid.uuid4(), tenant_id=t.id, proposal_number=f"HP2-{slug}", customer_id=c2.id, plan_id=h_plan.id, base_payable=Decimal("12000.00"), final_payable=Decimal("14160.00"), underwriting_status="approved")
        db_session.add_all([hp1, hp2])
        db_session.flush()
        db_session.add_all([
            InsPolicy(id=uuid.uuid4(), tenant_id=t.id, policy_number=f"HPOL1-{slug}", proposal_id=hp1.id, customer_id=c1.id, plan_id=h_plan.id, sum_insured=Decimal("500000.00"), remaining_sum_insured=Decimal("500000.00"), total_premium=Decimal("11800.00"), start_date=date(2026, 1, 1), end_date=date(2027, 1, 1), status="active", payment_status="verified"),
            InsPolicy(id=uuid.uuid4(), tenant_id=t.id, policy_number=f"HPOL2-{slug}", proposal_id=hp2.id, customer_id=c2.id, plan_id=h_plan.id, sum_insured=Decimal("500000.00"), remaining_sum_insured=Decimal("500000.00"), total_premium=Decimal("14160.00"), start_date=date(2024, 1, 1), end_date=date(2025, 1, 1), status="lapsed", payment_status="verified"),
        ])

        # Term Life plan + 2 policies (1 active, 1 claimed)
        tl_plan = TlPlan(id=uuid.uuid4(), tenant_id=t.id, name="Term Shield", plan_code=f"TS-{slug}", status="active", sum_assured_options=[10000000], is_active=True)
        db_session.add(tl_plan)
        db_session.flush()
        tp1 = TlProposal(id=uuid.uuid4(), tenant_id=t.id, proposal_number=f"TP1-{slug}", customer_id=c1.id, plan_id=tl_plan.id, term_years=20, sum_assured=Decimal("10000000.00"), base_annual_premium=Decimal("10000.00"), final_annual_premium=Decimal("11800.00"), underwriting_status="approved", customer_acceptance_status="accepted")
        tp2 = TlProposal(id=uuid.uuid4(), tenant_id=t.id, proposal_number=f"TP2-{slug}", customer_id=c2.id, plan_id=tl_plan.id, term_years=20, sum_assured=Decimal("5000000.00"), base_annual_premium=Decimal("7000.00"), final_annual_premium=Decimal("8260.00"), underwriting_status="approved", customer_acceptance_status="accepted")
        db_session.add_all([tp1, tp2])
        db_session.flush()
        db_session.add_all([
            TlPolicy(id=uuid.uuid4(), tenant_id=t.id, policy_number=f"TLPOL1-{slug}", proposal_id=tp1.id, customer_id=c1.id, plan_id=tl_plan.id, sum_assured=Decimal("10000000.00"), term_years=20, annual_premium=Decimal("11800.00"), start_date=date(2026, 1, 1), end_date=date(2046, 1, 1), effective_or_revival_date=date(2026, 1, 1), status="active", payment_status="verified"),
            TlPolicy(id=uuid.uuid4(), tenant_id=t.id, policy_number=f"TLPOL2-{slug}", proposal_id=tp2.id, customer_id=c2.id, plan_id=tl_plan.id, sum_assured=Decimal("5000000.00"), term_years=20, annual_premium=Decimal("8260.00"), start_date=date(2022, 1, 1), end_date=date(2042, 1, 1), effective_or_revival_date=date(2022, 1, 1), status="claimed", payment_status="verified"),
        ])
        db_session.commit()

        return {
            "h_plan": h_plan,
            "h_other": h_other,
            "tl_plan": tl_plan,
            "admin_ctx": {"user_id": str(admin.id), "tenant_id": str(t.id), "role": "Tenant Owner", "email": admin.email},
            "guest_ctx": {"user_id": str(guest.id), "tenant_id": str(t.id), "role": guest_role.name, "email": guest.email},
        }

    return {"a": _make_tenant(uuid.uuid4().hex[:6]), "b": _make_tenant(uuid.uuid4().hex[:6])}


def test_health_plan_customers_list_filters_permissions_and_isolation(db_session, api_client_factory):
    w = _setup_world(db_session)
    staff_a = api_client_factory(staff_ctx=w["a"]["admin_ctx"])
    guest_a = api_client_factory(staff_ctx=w["a"]["guest_ctx"])
    staff_b = api_client_factory(staff_ctx=w["b"]["admin_ctx"])
    plan_id = str(w["a"]["h_plan"].id)

    # Permission guard & tenant isolation
    assert guest_a.get(f"/api/v1/insurance/plans/{plan_id}/customers").status_code == 403
    assert staff_b.get(f"/api/v1/insurance/plans/{plan_id}/customers").status_code == 404

    # All 2 customers returned, safe fields only
    res = staff_a.get(f"/api/v1/insurance/plans/{plan_id}/customers")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"] == 2
    for item in body["items"]:
        assert "pan" not in item
        assert "id_number_masked" not in item
        assert "conditions" not in item

    # Filter by status & search
    res_act = staff_a.get(f"/api/v1/insurance/plans/{plan_id}/customers?status=active")
    assert res_act.status_code == 200
    assert res_act.json()["total"] == 1
    assert res_act.json()["items"][0]["customer_name"] == "Alice Rao"

    res_srch = staff_a.get(f"/api/v1/insurance/plans/{plan_id}/customers?search=Bob")
    assert res_srch.status_code == 200
    assert res_srch.json()["total"] == 1
    assert res_srch.json()["items"][0]["customer_name"] == "Bob Verma"

    # Other plan has 0 customers
    assert staff_a.get(f"/api/v1/insurance/plans/{w['a']['h_other'].id}/customers").json()["total"] == 0


def test_term_life_plan_customers_list_filters_permissions_and_isolation(db_session, api_client_factory):
    w = _setup_world(db_session)
    staff_a = api_client_factory(staff_ctx=w["a"]["admin_ctx"])
    guest_a = api_client_factory(staff_ctx=w["a"]["guest_ctx"])
    staff_b = api_client_factory(staff_ctx=w["b"]["admin_ctx"])
    plan_id = str(w["a"]["tl_plan"].id)

    # Permission guard & tenant isolation
    assert guest_a.get(f"/api/v1/term-life/plans/{plan_id}/customers").status_code == 403
    assert staff_b.get(f"/api/v1/term-life/plans/{plan_id}/customers").status_code == 404

    # All 2 customers returned, safe fields only
    res = staff_a.get(f"/api/v1/term-life/plans/{plan_id}/customers")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"] == 2
    for item in body["items"]:
        assert "pan" not in item
        assert "id_number_masked" not in item
        assert "bank_account_masked" not in item

    # Filter by status & search
    res_clm = staff_a.get(f"/api/v1/term-life/plans/{plan_id}/customers?status=claimed")
    assert res_clm.status_code == 200
    assert res_clm.json()["total"] == 1
    assert res_clm.json()["items"][0]["customer_name"] == "Bob Verma"

    res_srch = staff_a.get(f"/api/v1/term-life/plans/{plan_id}/customers?search=Alice")
    assert res_srch.status_code == 200
    assert res_srch.json()["total"] == 1
    assert res_srch.json()["items"][0]["customer_name"] == "Alice Rao"
