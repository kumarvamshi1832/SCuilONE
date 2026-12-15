"""Tests for Day 2 Checkpoint 2.3a: Core Lead -> InsCustomer bridge & Agency -> Core Lead."""
from __future__ import annotations

import uuid
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.core import dependencies as core_deps
from app.core import industry_modules as core_modules
from app.core.agency_auth import require_agency_actor
from app.main import app
from app.models.account import Account
from app.models.agency import Agency, AgencyMember, CompanyAgencyConnection
from app.models.contact import Contact
from app.models.deal import Deal
from app.models.industry_pack import IndustryPack
from app.models.insurance import InsAgencyPlanCommission, InsCustomer, InsLead, InsPlan
from app.models.lead import Lead
from app.models.platform import PlatformSubscriptionPlan, PlatformTenantSubscription
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole
from app.routes import insurance_agency as insurance_agency_route
from app.services.insurance_bridge_service import bridge_converted_lead_to_insurance_customer


def _make_tenant_with_admin(db_session, *, name: str, industry: str, pack_key: str, business_type: str | None = None):
    pack = db_session.query(IndustryPack).filter(IndustryPack.pack_key == pack_key).first()
    if not pack:
        pack = IndustryPack(
            id=uuid.uuid4(),
            pack_key=pack_key,
            name=pack_key,
            description=pack_key,
            version="1.0.0",
            is_active=True,
            default_config={"enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]},
        )
        db_session.add(pack)
        db_session.flush()

    owner_role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    tenant = Tenant(
        id=uuid.uuid4(),
        name=name,
        industry=industry,
        business_type=business_type,
        status="Active",
    )
    db_session.add(tenant)
    db_session.flush()
    db_session.add(
        TenantIndustryConfig(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            industry_pack_id=pack.id,
            overrides={"enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]},
        )
    )
    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name=f"{name} Admin",
        email=f"admin.{uuid.uuid4().hex[:6]}@example.com",
        password="hashed_password_placeholder",
        status="Active",
    )
    db_session.add(user)
    db_session.flush()
    db_session.add(UserRole(user_id=user.id, role_id=owner_role.id))
    db_session.flush()
    return tenant, user, {"user_id": str(user.id), "tenant_id": str(tenant.id), "role": "Tenant Owner", "email": user.email}


def test_convert_lead_insurance_bridge_idempotent_dedupe_and_other_industries_unchanged(
    db_session, seed_world, api_client_factory
):
    ins_t, ins_u, ins_ctx = _make_tenant_with_admin(
        db_session, name="Star Health", industry="insurance_agencies", pack_key="insurance_agencies"
    )
    ins_client = api_client_factory(staff_ctx=ins_ctx)

    # Create core Lead for insurance tenant
    l_res = ins_client.post(
        "/api/v1/leads",
        json={"full_name": "Ananya Verma", "email": "ananya@example.com", "phone": "9848011223", "source": "Website"},
    )
    assert l_res.status_code == 201
    lead_id = l_res.json()["id"]

    # Convert with create_software_requirement=True -> insurance ignores SoftwareRequirement & creates InsCustomer
    conv = ins_client.post(
        f"/api/v1/leads/{lead_id}/convert",
        json={"create_account": True, "create_deal": True, "create_software_requirement": True},
    )
    assert conv.status_code == 200
    body = conv.json()
    assert body["ins_customer_created"] is True
    assert body["ins_customer_id"] is not None
    assert body["software_requirement_id"] is None
    assert body["software_requirement_created"] is False

    cust = db_session.query(InsCustomer).filter(InsCustomer.id == uuid.UUID(body["ins_customer_id"])).first()
    assert cust.contact_id == uuid.UUID(body["contact_id"])
    assert cust.account_id == uuid.UUID(body["account_id"])
    assert cust.deal_id == uuid.UUID(body["deal_id"])
    assert cust.core_lead_id == uuid.UUID(lead_id)

    # Idempotent bridge call + dedupe when a second lead has same email
    contact = db_session.query(Contact).filter(Contact.id == cust.contact_id).first()
    cust2, created2 = bridge_converted_lead_to_insurance_customer(
        db_session,
        tenant_id=ins_t.id,
        user_id=ins_u.id,
        contact=contact,
        account_id=cust.account_id,
        deal_id=cust.deal_id,
        core_lead_id=uuid.UUID(lead_id),
    )
    assert created2 is False
    assert cust2.id == cust.id

    # Dedupe: pre-existing InsCustomer with matching email gets linked (not duplicated) on convert
    pre_cust = InsCustomer(
        id=uuid.uuid4(),
        tenant_id=ins_t.id,
        full_name="Pre Existing",
        email="dedupe@example.com",
        phone="9848099999",
    )
    db_session.add(pre_cust)
    db_session.flush()

    l2_res = ins_client.post(
        "/api/v1/leads",
        json={"full_name": "Ananya Dedupe", "email": "dedupe@example.com", "source": "Walk-in"},
    )
    assert l2_res.status_code == 201
    conv2 = ins_client.post(
        f"/api/v1/leads/{l2_res.json()['id']}/convert",
        json={"create_account": True, "create_deal": False},
    )
    assert conv2.status_code == 200
    assert conv2.json()["ins_customer_created"] is False
    assert conv2.json()["ins_customer_id"] == str(pre_cust.id)

    # Real Estate tenant convert unchanged (ins_customer_id is None)
    re_client = api_client_factory(staff_ctx=seed_world["t1"]["staff_ctx"])
    re_lead = re_client.post(
        "/api/v1/leads",
        json={"full_name": "RE Buyer", "email": "rebuyer@example.com", "source": "Website"},
    ).json()["id"]
    re_conv = re_client.post(f"/api/v1/leads/{re_lead}/convert", json={"create_account": True, "create_deal": True})
    assert re_conv.status_code == 200
    assert re_conv.json()["ins_customer_id"] is None
    assert re_conv.json()["ins_customer_created"] is False

    # Software tenant convert unchanged (creates SoftwareRequirement, ins_customer_id is None)
    sw_t, sw_u, sw_ctx = _make_tenant_with_admin(
        db_session, name="DevCo", industry="software", pack_key="software"
    )
    sw_client = api_client_factory(staff_ctx=sw_ctx)
    sw_lead = sw_client.post(
        "/api/v1/leads",
        json={"full_name": "SW Buyer", "email": "swbuyer@example.com", "source": "Website"},
    ).json()["id"]
    sw_conv = sw_client.post(
        f"/api/v1/leads/{sw_lead}/convert",
        json={"create_account": True, "create_deal": True, "create_software_requirement": True},
    )
    assert sw_conv.status_code == 200
    assert sw_conv.json()["software_requirement_created"] is True
    assert sw_conv.json()["ins_customer_id"] is None


def test_convert_lead_rolls_back_on_bridge_failure(db_session, seed_world, api_client_factory, monkeypatch):
    ins_t, ins_u, ins_ctx = _make_tenant_with_admin(
        db_session, name="Rollback Insurer", industry="insurance_agencies", pack_key="insurance_agencies"
    )
    ins_client = api_client_factory(staff_ctx=ins_ctx)
    lead_id = ins_client.post(
        "/api/v1/leads",
        json={"full_name": "Rollback Lead", "email": "rollback@example.com", "source": "Website"},
    ).json()["id"]

    def _boom(*args, **kwargs):
        raise RuntimeError("Simulated bridge failure")

    monkeypatch.setattr("app.services.insurance_bridge_service.bridge_converted_lead_to_insurance_customer", _boom)

    res = ins_client.post(
        f"/api/v1/leads/{lead_id}/convert",
        json={"create_account": True, "create_deal": True},
    )
    assert res.status_code == 409

    # Entire conversion rolled back
    db_session.expire_all()
    lead_row = db_session.query(Lead).filter(Lead.id == uuid.UUID(lead_id)).first()
    assert lead_row.status == "New"
    assert db_session.query(Contact).filter(Contact.tenant_id == ins_t.id).count() == 0
    assert db_session.query(Account).filter(Account.tenant_id == ins_t.id).count() == 0
    assert db_session.query(Deal).filter(Deal.tenant_id == ins_t.id).count() == 0


def test_agency_lead_creates_core_lead_and_enforces_limit(db_session, seed_world):
    ins_t, ins_u, _ = _make_tenant_with_admin(
        db_session, name="Quota Insurer", industry="insurance_agencies", pack_key="insurance_agencies"
    )
    plan_row = PlatformSubscriptionPlan(
        id=uuid.uuid4(),
        plan_key=f"ins_cap_{uuid.uuid4().hex[:6]}",
        name=f"Ins Cap {uuid.uuid4().hex[:6]}",
        price=0,
        annual_price=0,
        max_users=10,
        max_branches=5,
        storage_limit_gb=5,
        enabled_modules_json=["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"],
        limits_json={"leads": 1, "contacts": 100, "deals": 100},
        is_active=True,
    )
    db_session.add(plan_row)
    db_session.flush()
    now = date.today()
    db_session.add(
        PlatformTenantSubscription(
            id=uuid.uuid4(),
            tenant_id=ins_t.id,
            plan_id=plan_row.id,
            status="Active",
            billing_cycle="Monthly",
            renewal_date=now + timedelta(days=30),
            applied_limits_json={"leads": 1, "contacts": 100, "deals": 100},
        )
    )

    ins_plan = InsPlan(
        id=uuid.uuid4(),
        tenant_id=ins_t.id,
        name="Quota Plan",
        plan_code="Q-01",
        plan_type="individual",
        status="active",
        sum_insured_options=[500000],
        tenure_options=[1],
        is_active=True,
    )
    db_session.add(ins_plan)
    ag = Agency(
        id=uuid.uuid4(),
        agency_code=f"AG-{uuid.uuid4().hex[:5]}",
        legal_name="Quota Agency",
        display_name="Quota Agency",
        primary_contact_name="Rohan",
        verified_email=f"ag.{uuid.uuid4().hex[:5]}@example.com",
        verified_phone="9800000099",
        operating_mode="free_external",
        status="Active",
    )
    db_session.add(ag)
    db_session.flush()
    mem = AgencyMember(
        id=uuid.uuid4(),
        agency_id=ag.id,
        full_name="Rohan",
        email=ag.verified_email,
        password_hash="h",
        role="agency_owner",
        status="Active",
    )
    conn = CompanyAgencyConnection(
        id=uuid.uuid4(),
        company_tenant_id=ins_t.id,
        agency_id=ag.id,
        initiated_by="company",
        status="Active",
        can_sale=True,
    )
    db_session.add_all([mem, conn])
    db_session.flush()
    db_session.add(
        InsAgencyPlanCommission(
            id=uuid.uuid4(),
            tenant_id=ins_t.id,
            company_agency_connection_id=conn.id,
            plan_id=ins_plan.id,
            first_year_percent=10,
            renewal_percent=5,
            effective_from=now - timedelta(days=1),
            is_active=True,
        )
    )
    db_session.flush()

    def _override_db():
        yield db_session

    def _override_actor():
        return {
            "agency_id": ag.id,
            "agency_code": ag.agency_code,
            "operating_mode": "free_external",
            "tenant_id": None,
            "actor_id": mem.id,
            "agency_member_id": mem.id,
            "email": mem.email,
            "role": mem.role,
        }

    prev = dict(app.dependency_overrides)
    app.dependency_overrides.update(
        {
            core_deps.get_db: _override_db,
            core_modules.get_db: _override_db,
            insurance_agency_route.get_db: _override_db,
            require_agency_actor: _override_actor,
        }
    )
    try:
        tc = TestClient(app)
        c1 = tc.post(
            "/api/v1/agency/insurance/customers",
            json={"full_name": "First Customer", "phone": "9900011111", "pan": "ABCDE1234F", "id_number": "123456789012"},
        ).json()["id"]
        l1 = tc.post(
            "/api/v1/agency/insurance/leads",
            json={"customer_id": c1, "interested_plan_id": str(ins_plan.id)},
        )
        assert l1.status_code == 201
        core_lead_id = l1.json()["core_lead_id"]
        assert core_lead_id is not None

        core_lead = db_session.query(Lead).filter(Lead.id == uuid.UUID(core_lead_id)).first()
        assert core_lead.source == "agency"
        assert core_lead.custom_fields == {"agency_id": str(ag.id), "connection_id": str(conn.id)}

        # Second distinct customer hits leads limit (1) -> 403
        c2 = tc.post(
            "/api/v1/agency/insurance/customers",
            json={"full_name": "Second Customer", "phone": "9900022222"},
        ).json()["id"]
        l2 = tc.post(
            "/api/v1/agency/insurance/leads",
            json={"customer_id": c2, "interested_plan_id": str(ins_plan.id)},
        )
        assert l2.status_code == 403
        assert "limit reached" in l2.json()["detail"].lower()
    finally:
        app.dependency_overrides = prev
