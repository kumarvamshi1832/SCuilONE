"""Tests for Health Insurance Customers, Members, Conditions, and Leads (Checkpoint 2B)."""
from __future__ import annotations

import uuid
from datetime import date, timedelta

from app.models.audit_log import AuditLog
from app.models.industry_pack import IndustryPack
from app.models.insurance import InsPlan, InsPremiumRate
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole


def _build_crm_world(db_session, seed_world):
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
                "enabled_modules": ["leads", "contacts", "accounts", "deals", "activities", "catalog", "customers", "agency_channel"]
            },
        )
        db_session.add(pack)
        db_session.flush()

    owner_role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    agent_role = db_session.query(Role).filter(Role.name == "Sales Agent").first()
    uw_role = db_session.query(Role).filter(Role.name == "underwriter").first()
    if not uw_role:
        uw_role = Role(id=uuid.uuid4(), name="underwriter")
        db_session.add(uw_role)
        db_session.flush()

    for pname in (
        "ins_customer.view",
        "ins_customer.create",
        "ins_customer.update",
        "ins_member.view",
        "ins_member.create",
        "ins_lead.view",
        "ins_lead.create",
        "ins_lead.update",
    ):
        perm = db_session.query(Permission).filter(Permission.name == pname).first()
        if perm:
            if not db_session.query(RolePermission).filter_by(role_id=agent_role.id, permission_id=perm.id).first():
                db_session.add(RolePermission(role_id=agent_role.id, permission_id=perm.id))

    for pname in (
        "ins_customer.view",
        "ins_member.view",
        "ins_condition.view",
        "ins_condition.create",
        "ins_condition.update",
        "ins_condition.delete",
        "ins_lead.view",
    ):
        perm = db_session.query(Permission).filter(Permission.name == pname).first()
        if perm:
            if not db_session.query(RolePermission).filter_by(role_id=uw_role.id, permission_id=perm.id).first():
                db_session.add(RolePermission(role_id=uw_role.id, permission_id=perm.id))

    def _make_insurer(name: str, slug: str):
        tenant = Tenant(
            id=uuid.uuid4(),
            name=name,
            industry="insurance_agencies",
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
                overrides={"enabled_modules": ["catalog", "customers", "leads", "agency_channel"]},
            )
        )

        admin = User(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            full_name=f"{name} Admin",
            email=f"admin@{slug}.local",
            password="hashed_password_placeholder",
            status="Active",
        )
        agent = User(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            full_name=f"{name} Agent",
            email=f"agent@{slug}.local",
            password="hashed_password_placeholder",
            status="Active",
        )
        uw = User(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            full_name=f"{name} UW",
            email=f"uw@{slug}.local",
            password="hashed_password_placeholder",
            status="Active",
        )
        db_session.add_all([admin, agent, uw])
        db_session.flush()
        db_session.add_all(
            [
                UserRole(user_id=admin.id, role_id=owner_role.id),
                UserRole(user_id=agent.id, role_id=agent_role.id),
                UserRole(user_id=uw.id, role_id=uw_role.id),
            ]
        )

        active_plan = InsPlan(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            name=f"{name} Active Care",
            plan_code=f"{slug.upper()}-ACT",
            plan_type="family_floater",
            status="active",
            sum_insured_options=[500000, 1000000],
            tenure_options=[1],
            is_active=True,
        )
        draft_plan = InsPlan(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            name=f"{name} Draft Care",
            plan_code=f"{slug.upper()}-DFT",
            plan_type="individual",
            status="draft",
            sum_insured_options=[500000],
            tenure_options=[1],
            is_active=True,
        )
        db_session.add_all([active_plan, draft_plan])
        db_session.flush()
        db_session.add(
            InsPremiumRate(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                plan_id=active_plan.id,
                age_min=18,
                age_max=45,
                city_tier=1,
                sum_insured=500000,
                tenure_years=1,
                base_premium=10000,
                is_active=True,
            )
        )
        db_session.flush()
        return {
            "tenant": tenant,
            "active_plan": active_plan,
            "draft_plan": draft_plan,
            "admin_ctx": {"user_id": str(admin.id), "tenant_id": str(tenant.id), "role": "Tenant Owner", "email": admin.email},
            "agent_ctx": {"user_id": str(agent.id), "tenant_id": str(tenant.id), "role": "Sales Agent", "email": agent.email},
            "uw_ctx": {"user_id": str(uw.id), "tenant_id": str(tenant.id), "role": "underwriter", "email": uw.email},
        }

    return {"a": _make_insurer("SecureCare", "sc2b"), "b": _make_insurer("OtherCare", "oc2b")}


def test_customer_masking_dob_and_phone_unique_409(db_session, seed_world, api_client_factory):
    w = _build_crm_world(db_session, seed_world)
    admin = api_client_factory(staff_ctx=w["a"]["admin_ctx"])
    other_admin = api_client_factory(staff_ctx=w["b"]["admin_ctx"])

    # Future DOB rejected
    future_dob = (date.today() + timedelta(days=5)).isoformat()
    bad_dob = admin.post(
        "/api/v1/insurance/customers",
        json={"full_name": "Future Kid", "phone": "9000011111", "dob": future_dob},
    )
    assert bad_dob.status_code == 422

    # Valid customer: full PAN & full Aadhaar input -> PAN masked & id_number_masked stores only last 4 digits
    res = admin.post(
        "/api/v1/insurance/customers",
        json={
            "full_name": "Aarav Sharma",
            "dob": "1990-05-14",
            "phone": "9876543210",
            "city_tier": 1,
            "pan": "ABCDE1234F",
            "id_type": "aadhaar",
            "id_number": "123456789012",
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["pan"] == "******234F"
    assert body["id_number_masked"] == "9012"
    cust_id = body["id"]

    # Duplicate phone in same tenant -> clean 409
    dup = admin.post(
        "/api/v1/insurance/customers",
        json={"full_name": "Duplicate Phone", "phone": "9876543210"},
    )
    assert dup.status_code == 409

    # Tenant B cannot read Tenant A's customer
    assert other_admin.get(f"/api/v1/insurance/customers/{cust_id}").status_code == 404

    # Soft delete frees phone for re-creation
    assert admin.delete(f"/api/v1/insurance/customers/{cust_id}").status_code == 204
    recreated = admin.post(
        "/api/v1/insurance/customers",
        json={"full_name": "Aarav Reborn", "phone": "9876543210"},
    )
    assert recreated.status_code == 201


def test_member_relation_limits_and_condition_permissions(db_session, seed_world, api_client_factory):
    w = _build_crm_world(db_session, seed_world)
    admin = api_client_factory(staff_ctx=w["a"]["admin_ctx"])
    agent = api_client_factory(staff_ctx=w["a"]["agent_ctx"])
    uw = api_client_factory(staff_ctx=w["a"]["uw_ctx"])

    cust_id = admin.post(
        "/api/v1/insurance/customers",
        json={"full_name": "Meera Iyer", "phone": "9111122222", "city_tier": 1},
    ).json()["id"]

    # First 'self' succeeds; second 'self' returns 409
    m_self = agent.post(
        "/api/v1/insurance/members",
        json={"customer_id": cust_id, "full_name": "Meera Iyer", "relation": "self", "dob": "1988-03-10"},
    )
    assert m_self.status_code == 201
    member_id = m_self.json()["id"]

    assert (
        agent.post(
            "/api/v1/insurance/members",
            json={"customer_id": cust_id, "full_name": "Meera Clone", "relation": "self", "dob": "1988-03-10"},
        ).status_code
        == 409
    )

    # First 'spouse' succeeds; second 'spouse' returns 409
    assert (
        agent.post(
            "/api/v1/insurance/members",
            json={"customer_id": cust_id, "full_name": "Karthik Iyer", "relation": "spouse", "dob": "1986-07-20"},
        ).status_code
        == 201
    )
    assert (
        agent.post(
            "/api/v1/insurance/members",
            json={"customer_id": cust_id, "full_name": "Second Spouse", "relation": "spouse", "dob": "1987-01-01"},
        ).status_code
        == 409
    )

    # Underwriter can create and view conditions; Sales Agent cannot
    cond = uw.post(
        "/api/v1/insurance/conditions",
        json={"member_id": member_id, "condition_name": "Type 2 Diabetes", "since_year": 2021, "on_medication": True},
    )
    assert cond.status_code == 201
    assert uw.get(f"/api/v1/insurance/conditions?member_id={member_id}").json()["total"] == 1

    assert agent.get(f"/api/v1/insurance/conditions?member_id={member_id}").status_code == 403
    assert (
        agent.post(
            "/api/v1/insurance/conditions",
            json={"member_id": member_id, "condition_name": "Asthma"},
        ).status_code
        == 403
    )


def test_lead_lifecycle_active_plan_guard_and_admin_reopen(db_session, seed_world, api_client_factory):
    w = _build_crm_world(db_session, seed_world)
    admin = api_client_factory(staff_ctx=w["a"]["admin_ctx"])
    agent = api_client_factory(staff_ctx=w["a"]["agent_ctx"])

    cust_id = agent.post(
        "/api/v1/insurance/customers",
        json={"full_name": "Vikram Rao", "phone": "9222233333", "city_tier": 1},
    ).json()["id"]
    m_id = agent.post(
        "/api/v1/insurance/members",
        json={"customer_id": cust_id, "full_name": "Vikram Rao", "relation": "self", "dob": "1985-01-15"},
    ).json()["id"]

    # Draft plan cannot be used for a lead
    bad_lead = agent.post(
        "/api/v1/insurance/leads",
        json={"customer_id": cust_id, "source": "call", "interested_plan_id": str(w["a"]["draft_plan"].id)},
    )
    assert bad_lead.status_code == 422

    # Active plan works and generates document_numbers INSL-...
    lead_res = agent.post(
        "/api/v1/insurance/leads",
        json={
            "customer_id": cust_id,
            "source": "call",
            "interested_plan_id": str(w["a"]["active_plan"].id),
            "sum_insured_wanted": 1000000,
            "member_ids": [m_id],
        },
    )
    assert lead_res.status_code == 201
    lead = lead_res.json()
    lead_id = lead["id"]
    assert lead["lead_number"].startswith("INSL-")
    assert lead["status"] == "new"

    # Invalid jump new -> won must fail with 400
    assert (
        agent.post(f"/api/v1/insurance/leads/{lead_id}/status", json={"status": "won"}).status_code
        == 400
    )

    # Valid sequential transitions + activity logging
    for nxt in ("contacted", "needs_captured", "quote_sent", "proposal_started", "won"):
        r = agent.post(f"/api/v1/insurance/leads/{lead_id}/status", json={"status": nxt})
        assert r.status_code == 200
        assert r.json()["status"] == nxt

    # Activity timeline
    act_res = agent.post(
        f"/api/v1/insurance/leads/{lead_id}/activities",
        json={"type": "call", "notes": "Discussed family floater options", "outcome": "interested"},
    )
    assert act_res.status_code == 201
    assert agent.get(f"/api/v1/insurance/leads/{lead_id}/activities").json()["total"] == 1

    # Final 'won' status cannot transition directly
    assert (
        agent.post(
            f"/api/v1/insurance/leads/{lead_id}/status",
            json={"status": "lost", "lost_reason": "changed mind"},
        ).status_code
        == 400
    )

    # Sales Agent cannot reopen (403); Admin can reopen with mandatory reason (200)
    assert (
        agent.post(
            f"/api/v1/insurance/leads/{lead_id}/reopen",
            json={"target_status": "quote_sent", "reason": "Customer requested sum insured upgrade"},
        ).status_code
        == 403
    )
    reopen_res = admin.post(
        f"/api/v1/insurance/leads/{lead_id}/reopen",
        json={"target_status": "quote_sent", "reason": "Customer requested sum insured upgrade"},
    )
    assert reopen_res.status_code == 200
    assert reopen_res.json()["status"] == "quote_sent"

    # Marking lost without lost_reason fails (400); with reason succeeds
    assert (
        agent.post(f"/api/v1/insurance/leads/{lead_id}/status", json={"status": "lost"}).status_code
        == 400
    )
    lost_res = agent.post(
        f"/api/v1/insurance/leads/{lead_id}/status",
        json={"status": "lost", "lost_reason": "Bought competitor policy"},
    )
    assert lost_res.status_code == 200
    assert lost_res.json()["status"] == "lost"

    # Audit logs recorded for status changes + reopen
    audit_count = (
        db_session.query(AuditLog)
        .filter(AuditLog.module == "ins_leads", AuditLog.record_id == str(lead_id))
        .count()
    )
    assert audit_count >= 7
