"""Tests for Day 2 Checkpoint 2.4: Customer Portal Health Insurance routes."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient

from app.core import dependencies as core_deps
from app.core import industry_modules as core_modules
from app.main import app
from app.models.account import Account
from app.models.audit_log import AuditLog
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.industry_pack import IndustryPack
from app.models.insurance import (
    InsCustomer,
    InsHospitalNetwork,
    InsPlan,
    InsPlanRequirement,
    InsPlanSuggestion,
    InsPremiumRate,
)
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.routes import customer_portal as portal_routes
from app.routes import customer_portal_insurance as portal_ins_routes


def _seed_portal_world(db_session, *, enabled_modules=None):
    if enabled_modules is None:
        enabled_modules = ["leads", "customers", "catalog", "agency_channel"]

    pack = db_session.query(IndustryPack).filter(IndustryPack.pack_key == "insurance_agencies").first()
    if not pack:
        pack = IndustryPack(
            id=uuid.uuid4(),
            pack_key="insurance_agencies",
            name="Insurance Agencies",
            description="Insurance Agencies",
            version="1.0.0",
            is_active=True,
            default_config={"enabled_modules": enabled_modules},
        )
        db_session.add(pack)
        db_session.flush()

    tenant = Tenant(
        id=uuid.uuid4(),
        name="SecureCare Portal Insurer",
        industry="Insurance Agencies",
        business_type=None,
        status="Active",
    )
    db_session.add(tenant)
    db_session.flush()

    db_session.add(
        TenantIndustryConfig(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            industry_pack_id=pack.id,
            overrides={"enabled_modules": enabled_modules},
        )
    )

    def _make_customer_portal(name: str, city: str):
        acct = Account(id=uuid.uuid4(), tenant_id=tenant.id, name=f"{name} Household")
        db_session.add(acct)
        db_session.flush()
        contact = Contact(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            account_id=acct.id,
            full_name=f"{name} Sharma",
            email=f"{uuid.uuid4().hex[:6]}@example.com",
        )
        db_session.add(contact)
        db_session.flush()
        portal_user = CustomerPortalUser(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            account_id=acct.id,
            contact_id=contact.id,
            email=contact.email,
            password_hash="hashed",
            status="Active",
        )
        db_session.add(portal_user)
        ins_customer = InsCustomer(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            contact_id=contact.id,
            account_id=acct.id,
            full_name=f"{name} Sharma",
            phone=f"+9199{uuid.uuid4().hex[:8]}",
            city=city,
            city_tier=1,
            kyc_status="pending",
        )
        db_session.add(ins_customer)
        db_session.flush()
        return portal_user, ins_customer

    portal_a, cust_a = _make_customer_portal("CustomerA", "Hyderabad")
    portal_b, cust_b = _make_customer_portal("CustomerB", "Mumbai")

    plan = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="SecureCare Family Shield",
        plan_code=f"SC-{uuid.uuid4().hex[:6]}",
        plan_type="family_floater",
        status="active",
        min_entry_age=18,
        max_entry_age=65,
        sum_insured_options=[500000],
        tenure_options=[1],
        initial_waiting_days=30,
        ped_waiting_months=36,
        specific_disease_waiting_months=24,
        copay_percent=Decimal("10.00"),
        copay_from_age=60,
        floater_discount_percent=Decimal("10.00"),
        gst_percent=Decimal("18.00"),
        sub_limits={"cataract": 40000},
        exclusions=["cosmetic_surgery"],
        is_active=True,
    )
    db_session.add(plan)
    db_session.flush()
    db_session.add(
        InsPremiumRate(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            plan_id=plan.id,
            age_min=18,
            age_max=45,
            city_tier=1,
            sum_insured=Decimal("500000.00"),
            tenure_years=1,
            base_premium=Decimal("10000.00"),
            is_active=True,
        )
    )
    db_session.add_all(
        [
            InsHospitalNetwork(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                name="Apollo Hyderabad",
                hospital_code=f"HYD-{uuid.uuid4().hex[:5]}",
                city="Hyderabad",
                state="Telangana",
                is_cashless=True,
                is_active=True,
            ),
            InsHospitalNetwork(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                name="Lilavati Mumbai",
                hospital_code=f"MUM-{uuid.uuid4().hex[:5]}",
                city="Mumbai",
                state="Maharashtra",
                is_cashless=True,
                is_active=True,
            ),
        ]
    )
    db_session.commit()
    return tenant, portal_a, cust_a, portal_b, cust_b, plan


def _portal_client(db_session, portal_user: CustomerPortalUser):
    def override_db():
        yield db_session

    def override_portal():
        return {
            "portal_user_id": str(portal_user.id),
            "tenant_id": str(portal_user.tenant_id),
            "account_id": str(portal_user.account_id),
            "contact_id": str(portal_user.contact_id),
            "email": portal_user.email,
        }

    app.dependency_overrides[portal_ins_routes.get_db] = override_db
    app.dependency_overrides[core_deps.get_db] = override_db
    app.dependency_overrides[core_modules.get_db] = override_db
    app.dependency_overrides[portal_routes.require_portal_user] = override_portal
    return TestClient(app)


def test_portal_requirement_members_conditions_suggestions_and_isolation(db_session):
    tenant, portal_a, cust_a, portal_b, cust_b, plan = _seed_portal_world(db_session)

    try:
        client_a = _portal_client(db_session, portal_a)

        # Add self + spouse; second self must fail (400/409)
        m_self = client_a.post(
            "/api/v1/customer-portal/insurance/members",
            json={"full_name": "Customer A", "relation": "self", "dob": "1990-01-15"},
        )
        assert m_self.status_code == 201, m_self.text
        member_id = m_self.json()["id"]

        dup_self = client_a.post(
            "/api/v1/customer-portal/insurance/members",
            json={"full_name": "Duplicate Self", "relation": "self", "dob": "1991-01-15"},
        )
        assert dup_self.status_code in (400, 409)

        # Add medical condition for own member
        cond = client_a.post(
            f"/api/v1/customer-portal/insurance/members/{member_id}/conditions",
            json={"condition_name": "Diabetes", "since_year": 2020, "on_medication": True},
        )
        assert cond.status_code == 201, cond.text

        # Submit requirement (bogus tenant_id/customer_id in body ignored)
        req_resp = client_a.post(
            "/api/v1/customer-portal/insurance/requirements",
            json={
                "tenant_id": str(uuid.uuid4()),
                "customer_id": str(cust_b.id),
                "plan_type": "family_floater",
                "sum_insured_wanted": 500000,
                "tenure_years": 1,
                "city_tier": 1,
                "member_ids": [member_id],
                "notes": "Need cashless in Hyderabad",
            },
        )
        assert req_resp.status_code == 201, req_resp.text
        req_id = req_resp.json()["id"]
        assert req_resp.json()["customer_id"] == str(cust_a.id)
        assert req_resp.json()["portal_user_id"] == str(portal_a.id)

        # Seed a suggestion for Customer A's requirement
        sugg = InsPlanSuggestion(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            requirement_id=uuid.UUID(req_id),
            plan_id=plan.id,
            estimated_base_premium=Decimal("10000.00"),
            riders_total=Decimal("0.00"),
            floater_discount=Decimal("1000.00"),
            gst_amount=Decimal("1620.00"),
            total_payable=Decimal("10620.00"),
            breakdown_json={"total_payable": "10620.00"},
            staff_note="Top Hyderabad family plan",
            customer_decision="pending",
        )
        db_session.add(sugg)
        db_session.commit()

        # Customer A sees suggestion with plan details & Hyderabad cashless hospitals only
        suggs_a = client_a.get("/api/v1/customer-portal/insurance/suggestions")
        assert suggs_a.status_code == 200, suggs_a.text
        items_a = suggs_a.json()
        assert len(items_a) == 1
        assert items_a[0]["plan"]["ped_waiting_months"] == 36
        assert items_a[0]["plan"]["sub_limits"] == {"cataract": 40000}
        assert [h["city"] for h in items_a[0]["cashless_hospitals"]] == ["Hyderabad"]

        # Customer A responds 'interested' -> updates decision & logs audit
        resp_ok = client_a.post(
            f"/api/v1/customer-portal/insurance/suggestions/{sugg.id}/respond",
            json={"decision": "interested"},
        )
        assert resp_ok.status_code == 200, resp_ok.text
        assert resp_ok.json()["customer_decision"] == "interested"
        audit = (
            db_session.query(AuditLog)
            .filter(
                AuditLog.tenant_id == tenant.id,
                AuditLog.module == "ins_plan_suggestions",
                AuditLog.record_id == str(sugg.id),
            )
            .first()
        )
        assert audit is not None

        # Customer B cannot see Customer A's requirements, suggestions, or add conditions to A's member (404)
        client_b = _portal_client(db_session, portal_b)
        assert client_b.get("/api/v1/customer-portal/insurance/requirements").json()["items"] == []
        assert client_b.get("/api/v1/customer-portal/insurance/suggestions").json() == []
        assert (
            client_b.post(
                f"/api/v1/customer-portal/insurance/suggestions/{sugg.id}/respond",
                json={"decision": "declined"},
            ).status_code
            == 404
        )
        assert (
            client_b.post(
                f"/api/v1/customer-portal/insurance/members/{member_id}/conditions",
                json={"condition_name": "Snooped"},
            ).status_code
            == 404
        )
        # Conditions only visible to Customer A
        client_a = _portal_client(db_session, portal_a)
        members_a = client_a.get("/api/v1/customer-portal/insurance/members").json()
        assert len(members_a[0]["conditions"]) == 1
        client_b = _portal_client(db_session, portal_b)
        assert client_b.get("/api/v1/customer-portal/insurance/members").json() == []

        # Closed requirement blocks respond -> 400
        client_a = _portal_client(db_session, portal_a)
        req_row = db_session.query(InsPlanRequirement).filter(InsPlanRequirement.id == uuid.UUID(req_id)).first()
        req_row.status = "closed"
        db_session.commit()
        assert (
            client_a.post(
                f"/api/v1/customer-portal/insurance/suggestions/{sugg.id}/respond",
                json={"decision": "declined"},
            ).status_code
            == 400
        )
    finally:
        app.dependency_overrides.clear()


def test_portal_blocks_when_module_inactive_and_409_without_ins_customer(db_session):
    tenant, portal_a, cust_a, _, _, _ = _seed_portal_world(db_session, enabled_modules=["catalog"])
    try:
        client = _portal_client(db_session, portal_a)
        # 'leads' module inactive -> 403
        assert client.get("/api/v1/customer-portal/insurance/requirements").status_code == 403

        # Unlinked portal user -> 409 when 'customers' module is enabled
        cfg = (
            db_session.query(TenantIndustryConfig)
            .filter(TenantIndustryConfig.tenant_id == tenant.id)
            .first()
        )
        cfg.overrides = {"enabled_modules": ["leads", "customers", "catalog"]}
        db_session.delete(cust_a)
        db_session.commit()

        assert client.get("/api/v1/customer-portal/insurance/members").status_code == 409
    finally:
        app.dependency_overrides.clear()
