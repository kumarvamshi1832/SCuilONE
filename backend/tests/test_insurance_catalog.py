"""Tests for Health Insurance Catalog (Checkpoint 2A)."""
from __future__ import annotations

import uuid
from datetime import date

import pytest

from app.models.agency import Agency, CompanyAgencyConnection
from app.models.industry_pack import IndustryPack
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.insurance import InsCustomer, InsLead
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole


def _build_insurance_world(db_session, seed_world):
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
                "enabled_modules": [
                    "leads",
                    "contacts",
                    "accounts",
                    "deals",
                    "activities",
                    "catalog",
                    "customers",
                    "agency_channel",
                ]
            },
        )
        db_session.add(pack)
        db_session.flush()

    owner_role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    agent_role = db_session.query(Role).filter(Role.name == "Sales Agent").first()

    pm_role = db_session.query(Role).filter(Role.name == "product_manager").first()
    if not pm_role:
        pm_role = Role(id=uuid.uuid4(), name="product_manager")
        db_session.add(pm_role)
        db_session.flush()
    for pname in (
        "ins_plan.view",
        "ins_plan.create",
        "ins_plan.update",
        "ins_plan.delete",
        "ins_rate.view",
        "ins_rate.create",
    ):
        perm = db_session.query(Permission).filter(Permission.name == pname).first()
        if perm:
            exists = (
                db_session.query(RolePermission)
                .filter(RolePermission.role_id == pm_role.id, RolePermission.permission_id == perm.id)
                .first()
            )
            if not exists:
                db_session.add(RolePermission(role_id=pm_role.id, permission_id=perm.id))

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
        pm = User(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            full_name=f"{name} PM",
            email=f"pm@{slug}.local",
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
        db_session.add_all([admin, pm, agent])
        db_session.flush()

        db_session.add_all(
            [
                UserRole(user_id=admin.id, role_id=owner_role.id),
                UserRole(user_id=pm.id, role_id=pm_role.id),
                UserRole(user_id=agent.id, role_id=agent_role.id),
            ]
        )
        db_session.flush()
        return {
            "tenant": tenant,
            "admin_ctx": {"user_id": str(admin.id), "tenant_id": str(tenant.id), "role": "Tenant Owner", "email": admin.email},
            "pm_ctx": {"user_id": str(pm.id), "tenant_id": str(tenant.id), "role": "product_manager", "email": pm.email},
            "agent_ctx": {"user_id": str(agent.id), "tenant_id": str(tenant.id), "role": "Sales Agent", "email": agent.email},
        }

    ins_a = _make_insurer("SecureCare", "securecare")
    ins_b = _make_insurer("OtherCare", "othercare")
    return {"a": ins_a, "b": ins_b}


def test_profile_upsert_and_get(db_session, seed_world, api_client_factory):
    w = _build_insurance_world(db_session, seed_world)
    client = api_client_factory(staff_ctx=w["a"]["admin_ctx"])

    assert client.get("/api/v1/insurance/profile").status_code == 404

    res = client.put(
        "/api/v1/insurance/profile",
        json={
            "company_name": "SecureCare Health Insurance Ltd",
            "irdai_registration_no": "IRDAI-101",
            "claims_phone": "1800-111-222",
            "claims_email": "claims@securecare.local",
        },
    )
    assert res.status_code == 200
    assert res.json()["irdai_registration_no"] == "IRDAI-101"

    res2 = client.put(
        "/api/v1/insurance/profile",
        json={
            "company_name": "SecureCare Health Insurance Ltd",
            "irdai_registration_no": "IRDAI-101-REV",
        },
    )
    assert res2.status_code == 200
    assert res2.json()["irdai_registration_no"] == "IRDAI-101-REV"


def test_plan_activation_rating_lock_retire_and_delete_guard(db_session, seed_world, api_client_factory):
    w = _build_insurance_world(db_session, seed_world)
    admin_client = api_client_factory(staff_ctx=w["a"]["admin_ctx"])

    # Draft plan with empty sum_insured_options cannot be activated
    p_empty = admin_client.post(
        "/api/v1/insurance/plans",
        json={
            "name": "Empty Plan",
            "plan_code": "EMP-01",
            "plan_type": "individual",
            "sum_insured_options": [],
            "tenure_options": [1],
        },
    )
    assert p_empty.status_code == 201
    empty_id = p_empty.json()["id"]
    assert admin_client.post(f"/api/v1/insurance/plans/{empty_id}/activate").status_code == 422

    # Plan with sum_insured_options but no rates still cannot be activated
    p_res = admin_client.post(
        "/api/v1/insurance/plans",
        json={
            "name": "SecureCare Silver",
            "plan_code": "SC-SILV",
            "plan_type": "individual",
            "sum_insured_options": [500000, 1000000],
            "tenure_options": [1, 2],
        },
    )
    assert p_res.status_code == 201
    plan_id = p_res.json()["id"]
    assert admin_client.post(f"/api/v1/insurance/plans/{plan_id}/activate").status_code == 422

    # Add a premium rate -> activation succeeds
    r_res = admin_client.post(
        "/api/v1/insurance/rates",
        json={
            "plan_id": plan_id,
            "age_min": 18,
            "age_max": 35,
            "city_tier": 1,
            "sum_insured": 500000,
            "tenure_years": 1,
            "base_premium": 8500,
        },
    )
    assert r_res.status_code == 201

    act = admin_client.post(f"/api/v1/insurance/plans/{plan_id}/activate")
    assert act.status_code == 200
    assert act.json()["status"] == "active"

    # Active plan blocks edits to rating-relevant fields
    bad_patch = admin_client.patch(f"/api/v1/insurance/plans/{plan_id}", json={"copay_percent": 15})
    assert bad_patch.status_code == 409

    # Non-rating edit (name) is allowed on active plan
    ok_patch = admin_client.patch(f"/api/v1/insurance/plans/{plan_id}", json={"name": "SecureCare Silver Plus"})
    assert ok_patch.status_code == 200
    assert ok_patch.json()["name"] == "SecureCare Silver Plus"

    # Duplicate plan_code returns clean 409
    dup_plan = admin_client.post(
        "/api/v1/insurance/plans",
        json={
            "name": "Duplicate Code",
            "plan_code": "SC-SILV",
            "plan_type": "individual",
            "sum_insured_options": [500000],
        },
    )
    assert dup_plan.status_code == 409

    # Referencing plan by a lead blocks deletion, allows retire
    cust = InsCustomer(
        id=uuid.uuid4(),
        tenant_id=w["a"]["tenant"].id,
        full_name="Test Buyer",
        phone="9998887776",
        city_tier=1,
    )
    db_session.add(cust)
    db_session.flush()
    lead = InsLead(
        id=uuid.uuid4(),
        tenant_id=w["a"]["tenant"].id,
        lead_number="INSL-0001",
        customer_id=cust.id,
        source="call",
        interested_plan_id=uuid.UUID(plan_id),
        status="new",
    )
    db_session.add(lead)
    db_session.flush()

    assert admin_client.delete(f"/api/v1/insurance/plans/{plan_id}").status_code == 409
    ret = admin_client.post(f"/api/v1/insurance/plans/{plan_id}/retire")
    assert ret.status_code == 200
    assert ret.json()["status"] == "retired"


def test_rate_overlap_and_hospital_unique_409(db_session, seed_world, api_client_factory):
    w = _build_insurance_world(db_session, seed_world)
    client = api_client_factory(staff_ctx=w["a"]["admin_ctx"])

    plan_id = client.post(
        "/api/v1/insurance/plans",
        json={
            "name": "Gold Plan",
            "plan_code": "SC-GOLD",
            "plan_type": "family_floater",
            "sum_insured_options": [1000000],
        },
    ).json()["id"]

    assert (
        client.post(
            "/api/v1/insurance/rates",
            json={
                "plan_id": plan_id,
                "age_min": 18,
                "age_max": 35,
                "city_tier": 1,
                "sum_insured": 1000000,
                "tenure_years": 1,
                "base_premium": 14000,
            },
        ).status_code
        == 201
    )

    # Overlapping band [30, 45] on same (plan, tier, SI, tenure) -> 409
    overlap = client.post(
        "/api/v1/insurance/rates",
        json={
            "plan_id": plan_id,
            "age_min": 30,
            "age_max": 45,
            "city_tier": 1,
            "sum_insured": 1000000,
            "tenure_years": 1,
            "base_premium": 16000,
        },
    )
    assert overlap.status_code == 409

    # Adjacent non-overlapping band [36, 45] -> 201
    adj = client.post(
        "/api/v1/insurance/rates",
        json={
            "plan_id": plan_id,
            "age_min": 36,
            "age_max": 45,
            "city_tier": 1,
            "sum_insured": 1000000,
            "tenure_years": 1,
            "base_premium": 16000,
        },
    )
    assert adj.status_code == 201

    # Hospital duplicate hospital_code -> clean 409
    h1 = client.post(
        "/api/v1/insurance/hospitals",
        json={"name": "Apollo Jubilee", "hospital_code": "HOSP-01", "city": "Hyderabad", "state": "Telangana"},
    )
    assert h1.status_code == 201
    h2 = client.post(
        "/api/v1/insurance/hospitals",
        json={"name": "Apollo Copy", "hospital_code": "HOSP-01", "city": "Hyderabad", "state": "Telangana"},
    )
    assert h2.status_code == 409


def test_commission_validation_tenant_isolation_and_permissions(db_session, seed_world, api_client_factory):
    w = _build_insurance_world(db_session, seed_world)
    admin_a = api_client_factory(staff_ctx=w["a"]["admin_ctx"])
    pm_a = api_client_factory(staff_ctx=w["a"]["pm_ctx"])
    agent_a = api_client_factory(staff_ctx=w["a"]["agent_ctx"])
    admin_b = api_client_factory(staff_ctx=w["b"]["admin_ctx"])

    # Sales agent cannot create a plan (403); product_manager can (201)
    plan_payload = {
        "name": "PM Plan",
        "plan_code": "PM-01",
        "plan_type": "individual",
        "sum_insured_options": [500000],
    }
    assert agent_a.post("/api/v1/insurance/plans", json=plan_payload).status_code == 403
    pm_plan = pm_a.post("/api/v1/insurance/plans", json=plan_payload)
    assert pm_plan.status_code == 201
    plan_id = pm_plan.json()["id"]

    # Tenant B cannot see or edit Tenant A's plan
    assert admin_b.get(f"/api/v1/insurance/plans/{plan_id}").status_code == 404
    assert admin_b.patch(f"/api/v1/insurance/plans/{plan_id}", json={"name": "Hack"}).status_code == 404

    # Agency connections: one Active, one Pending, one on Tenant B
    ag = Agency(
        id=uuid.uuid4(),
        agency_code="APEX01",
        legal_name="Apex Shield Insurance Brokers",
        display_name="Apex Shield",
        primary_contact_name="Rohan",
        verified_email="ops@apex.local",
        verified_phone="9876543210",
        operating_mode="free_external",
        status="Active",
    )
    ag2 = Agency(
        id=uuid.uuid4(),
        agency_code="TRUST01",
        legal_name="TrustLine Insurance Brokers",
        display_name="TrustLine",
        primary_contact_name="Meera",
        verified_email="ops@trustline.local",
        verified_phone="9876543211",
        operating_mode="free_external",
        status="Active",
    )
    db_session.add_all([ag, ag2])
    db_session.flush()
    conn_active = CompanyAgencyConnection(
        id=uuid.uuid4(),
        company_tenant_id=w["a"]["tenant"].id,
        agency_id=ag.id,
        initiated_by="company",
        status="Active",
        can_sale=True,
    )
    conn_pending = CompanyAgencyConnection(
        id=uuid.uuid4(),
        company_tenant_id=w["a"]["tenant"].id,
        agency_id=ag2.id,
        initiated_by="company",
        status="Pending",
        can_sale=True,
    )
    conn_other = CompanyAgencyConnection(
        id=uuid.uuid4(),
        company_tenant_id=w["b"]["tenant"].id,
        agency_id=ag.id,
        initiated_by="company",
        status="Active",
        can_sale=True,
    )
    db_session.add_all([conn_active, conn_pending, conn_other])
    db_session.flush()

    # Non-active connection rejected (409)
    assert (
        admin_a.post(
            "/api/v1/insurance/commissions",
            json={
                "company_agency_connection_id": str(conn_pending.id),
                "plan_id": plan_id,
                "first_year_percent": 15,
                "renewal_percent": 7.5,
                "effective_from": date.today().isoformat(),
            },
        ).status_code
        == 409
    )

    # Other tenant's connection returns 404
    assert (
        admin_a.post(
            "/api/v1/insurance/commissions",
            json={
                "company_agency_connection_id": str(conn_other.id),
                "plan_id": plan_id,
                "first_year_percent": 15,
                "renewal_percent": 7.5,
                "effective_from": date.today().isoformat(),
            },
        ).status_code
        == 404
    )

    # Active connection succeeds (201) and duplicate returns 409
    comm_payload = {
        "company_agency_connection_id": str(conn_active.id),
        "plan_id": plan_id,
        "first_year_percent": 15,
        "renewal_percent": 7.5,
        "effective_from": date.today().isoformat(),
    }
    assert admin_a.post("/api/v1/insurance/commissions", json=comm_payload).status_code == 201
    assert admin_a.post("/api/v1/insurance/commissions", json=comm_payload).status_code == 409
