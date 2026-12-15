"""Tests for Day 2 Checkpoint 2.3b: Staff Insurance Requirements & Suggestions."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient

from app.core import dependencies as core_deps
from app.core import industry_modules as core_modules
from app.database.seed_role_permissions import role_permissions as ROLE_PERMISSION_MAP
from app.models.permission import Permission
from app.models.role_permission import RolePermission
from app.main import app
from app.models.industry_pack import IndustryPack
from app.models.audit_log import AuditLog
from app.models.insurance import InsCustomer, InsMember, InsPlan, InsPlanRider, InsPlanSuggestion, InsPremiumRate
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole
from app.routes import insurance_requirements as req_routes


def _ensure_role_with_perms(db_session, role_name: str) -> Role:
    role = db_session.query(Role).filter(Role.name == role_name).first()
    if not role:
        role = Role(id=uuid.uuid4(), name=role_name)
        db_session.add(role)
        db_session.flush()
    for pname in ROLE_PERMISSION_MAP.get(role_name, []):
        perm = db_session.query(Permission).filter(Permission.name == pname).first()
        if not perm:
            perm = Permission(id=uuid.uuid4(), name=pname, description=pname)
            db_session.add(perm)
            db_session.flush()
        exists = (
            db_session.query(RolePermission)
            .filter(RolePermission.role_id == role.id, RolePermission.permission_id == perm.id)
            .first()
        )
        if not exists:
            db_session.add(RolePermission(role_id=role.id, permission_id=perm.id))
    db_session.flush()
    return role


def _setup_tenant_user(db_session, *, name: str, role_name: str):
    role = _ensure_role_with_perms(db_session, role_name)

    pack = db_session.query(IndustryPack).filter(IndustryPack.pack_key == "insurance_agencies").first()
    if not pack:
        pack = IndustryPack(
            id=uuid.uuid4(),
            pack_key="insurance_agencies",
            name="Insurance Agencies",
            description="Insurance Agencies",
            version="1.0.0",
            is_active=True,
            default_config={"enabled_modules": ["leads", "customers", "catalog", "agency_channel"]},
        )
        db_session.add(pack)
        db_session.flush()

    tenant = Tenant(
        id=uuid.uuid4(),
        name=name,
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
            overrides={"enabled_modules": ["leads", "customers", "catalog", "agency_channel"]},
        )
    )

    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        email=f"{uuid.uuid4().hex[:8]}@example.com",
        password="hashed_password_placeholder",
        full_name=f"{role_name} User",
        status="Active",
    )
    db_session.add(user)
    db_session.flush()

    role = _ensure_role_with_perms(db_session, role_name)
    db_session.add(UserRole(user_id=user.id, role_id=role.id))
    db_session.commit()
    return tenant, user


def _add_user_to_tenant(db_session, tenant_id, role_name: str):
    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        email=f"{uuid.uuid4().hex[:8]}@example.com",
        password="hashed_password_placeholder",
        full_name=f"{role_name} User",
        status="Active",
    )
    db_session.add(user)
    db_session.flush()
    role = _ensure_role_with_perms(db_session, role_name)
    db_session.add(UserRole(user_id=user.id, role_id=role.id))
    db_session.commit()
    return user


def _make_client(db_session, tenant_id, user_id):
    def override_db():
        yield db_session

    def override_user():
        return {"tenant_id": str(tenant_id), "user_id": str(user_id), "is_platform_admin": False}

    app.dependency_overrides[req_routes.get_db] = override_db
    app.dependency_overrides[core_deps.get_db] = override_db
    app.dependency_overrides[core_modules.get_db] = override_db
    app.dependency_overrides[core_deps.require_active_user] = override_user
    return TestClient(app)


def _seed_plan_and_customer(db_session, tenant_id, user_id):
    customer = InsCustomer(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        full_name="Walk-in Customer",
        phone=f"+9198{uuid.uuid4().hex[:8]}",
        city_tier=1,
        kyc_status="pending",
        source_user_id=user_id,
    )
    db_session.add(customer)
    db_session.flush()

    member = InsMember(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        customer_id=customer.id,
        full_name="Walk-in Self",
        relation="self",
        dob=date(1992, 5, 10),
        is_smoker=False,
    )
    db_session.add(member)

    active_plan = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        name="SecureCare Gold",
        plan_code=f"SC-{uuid.uuid4().hex[:6]}",
        plan_type="individual",
        status="active",
        min_entry_age=18,
        max_entry_age=65,
        sum_insured_options=[500000],
        tenure_options=[1],
        gst_percent=Decimal("18.00"),
        is_active=True,
    )
    unpriceable_plan = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        name="SecureCare NoRate",
        plan_code=f"NR-{uuid.uuid4().hex[:6]}",
        plan_type="individual",
        status="active",
        min_entry_age=18,
        max_entry_age=65,
        sum_insured_options=[500000],
        tenure_options=[1],
        gst_percent=Decimal("18.00"),
        is_active=True,
    )
    db_session.add_all([active_plan, unpriceable_plan])
    db_session.flush()

    db_session.add(
        InsPremiumRate(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            plan_id=active_plan.id,
            age_min=18,
            age_max=40,
            city_tier=1,
            sum_insured=Decimal("500000.00"),
            tenure_years=1,
            base_premium=Decimal("10000.00"),
            is_active=True,
        )
    )
    db_session.commit()
    return customer, member, active_plan, unpriceable_plan


def test_staff_requirement_match_suggest_duplicate_and_unpriceable(db_session):
    tenant, sales_user = _setup_tenant_user(db_session, name="Insurer A", role_name="sales_agent")
    customer, member, active_plan, unpriceable_plan = _seed_plan_and_customer(
        db_session, tenant.id, sales_user.id
    )

    try:
        client = _make_client(db_session, tenant.id, sales_user.id)

        # Create walk-in requirement (no portal user)
        resp = client.post(
            "/api/v1/insurance/requirements",
            json={
                "customer_id": str(customer.id),
                "plan_type": "individual",
                "sum_insured_wanted": 500000,
                "tenure_years": 1,
                "city_tier": 1,
                "budget_max": 20000,
                "member_ids": [str(member.id)],
                "notes": "Walk-in inquiry",
            },
        )
        assert resp.status_code == 201, resp.text
        req_data = resp.json()
        assert req_data["portal_user_id"] is None
        assert req_data["status"] == "submitted"
        req_id = req_data["id"]

        # Edit requirement
        patch_resp = client.patch(
            f"/api/v1/insurance/requirements/{req_id}",
            json={"notes": "Updated walk-in inquiry"},
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["notes"] == "Updated walk-in inquiry"

        # Match preview does not save suggestions
        preview_resp = client.post(f"/api/v1/insurance/requirements/{req_id}/match-preview")
        assert preview_resp.status_code == 200, preview_resp.text
        matches = preview_resp.json()
        assert len(matches) == 1
        assert matches[0]["plan_id"] == str(active_plan.id)
        assert Decimal(str(matches[0]["total_payable"])) == Decimal("11800.00")
        assert db_session.query(InsPlanSuggestion).count() == 0

        # Unpriceable plan returns 422
        bad_sugg = client.post(
            f"/api/v1/insurance/requirements/{req_id}/suggest",
            json={"plan_id": str(unpriceable_plan.id)},
        )
        assert bad_sugg.status_code == 422

        # Valid suggestion saves immutable breakdown & moves status to quoted
        sugg_resp = client.post(
            f"/api/v1/insurance/requirements/{req_id}/suggest",
            json={"plan_id": str(active_plan.id), "staff_note": "Best fit"},
        )
        assert sugg_resp.status_code == 201, sugg_resp.text
        assert sugg_resp.json()["customer_decision"] == "pending"
        assert Decimal(str(sugg_resp.json()["total_payable"])) == Decimal("11800.00")

        detail_resp = client.get(f"/api/v1/insurance/requirements/{req_id}")
        assert detail_resp.status_code == 200
        assert detail_resp.json()["status"] == "quoted"

        # Duplicate suggestion returns 409
        dup_resp = client.post(
            f"/api/v1/insurance/requirements/{req_id}/suggest",
            json={"plan_id": str(active_plan.id)},
        )
        assert dup_resp.status_code == 409

        # List suggestions
        list_sugg = client.get(f"/api/v1/insurance/requirements/{req_id}/suggestions")
        assert list_sugg.status_code == 200
        assert len(list_sugg.json()) == 1
    finally:
        app.dependency_overrides.clear()


def test_staff_requirement_permissions_and_tenant_isolation(db_session):
    tenant_a, admin_a = _setup_tenant_user(db_session, name="Insurer Alpha", role_name="Tenant Admin")
    pm_a = _add_user_to_tenant(db_session, tenant_a.id, "product_manager")
    tenant_b, admin_b = _setup_tenant_user(db_session, name="Insurer Beta", role_name="Tenant Admin")

    customer, member, active_plan, _ = _seed_plan_and_customer(db_session, tenant_a.id, admin_a.id)

    try:
        client_a = _make_client(db_session, tenant_a.id, admin_a.id)
        req_resp = client_a.post(
            "/api/v1/insurance/requirements",
            json={
                "customer_id": str(customer.id),
                "plan_type": "individual",
                "sum_insured_wanted": 500000,
                "tenure_years": 1,
                "city_tier": 1,
                "member_ids": [str(member.id)],
            },
        )
        assert req_resp.status_code == 201
        req_id = req_resp.json()["id"]

        # product_manager can view but cannot create suggestion (403)
        pm_client = _make_client(db_session, tenant_a.id, pm_a.id)
        assert pm_client.get(f"/api/v1/insurance/requirements/{req_id}").status_code == 200
        assert (
            pm_client.post(
                f"/api/v1/insurance/requirements/{req_id}/suggest",
                json={"plan_id": str(active_plan.id)},
            ).status_code
            == 403
        )

        # Tenant B gets 404 on Tenant A requirement and suggestions
        client_b = _make_client(db_session, tenant_b.id, admin_b.id)
        assert client_b.get(f"/api/v1/insurance/requirements/{req_id}").status_code == 404
        assert client_b.get(f"/api/v1/insurance/requirements/{req_id}/suggestions").status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_suggest_invalid_rider_422_and_close_requirement(db_session):
    tenant, sales_user = _setup_tenant_user(db_session, name="Insurer Close", role_name="sales_agent")
    customer, member, active_plan, other_plan = _seed_plan_and_customer(
        db_session, tenant.id, sales_user.id
    )
    foreign_rider = InsPlanRider(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        plan_id=other_plan.id,
        name="Other Plan Rider",
        premium_type="flat",
        premium_value=Decimal("500.00"),
        is_mandatory=False,
        is_active=True,
    )
    inactive_rider = InsPlanRider(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        plan_id=active_plan.id,
        name="Inactive Rider",
        premium_type="flat",
        premium_value=Decimal("500.00"),
        is_mandatory=False,
        is_active=False,
    )
    db_session.add_all([foreign_rider, inactive_rider])
    db_session.commit()

    try:
        client = _make_client(db_session, tenant.id, sales_user.id)
        req_resp = client.post(
            "/api/v1/insurance/requirements",
            json={
                "customer_id": str(customer.id),
                "plan_type": "individual",
                "sum_insured_wanted": 500000,
                "tenure_years": 1,
                "city_tier": 1,
                "member_ids": [str(member.id)],
            },
        )
        assert req_resp.status_code == 201
        req_id = req_resp.json()["id"]

        # Cannot close from 'submitted' -> 400
        assert client.post(f"/api/v1/insurance/requirements/{req_id}/close").status_code == 400

        # Invalid/foreign rider -> 422 naming rider
        bad_rider_1 = client.post(
            f"/api/v1/insurance/requirements/{req_id}/suggest",
            json={"plan_id": str(active_plan.id), "rider_ids": [str(foreign_rider.id)]},
        )
        assert bad_rider_1.status_code == 422
        assert str(foreign_rider.id) in bad_rider_1.json()["detail"]

        # Inactive rider -> 422 naming rider
        bad_rider_2 = client.post(
            f"/api/v1/insurance/requirements/{req_id}/suggest",
            json={"plan_id": str(active_plan.id), "rider_ids": [str(inactive_rider.id)]},
        )
        assert bad_rider_2.status_code == 422
        assert str(inactive_rider.id) in bad_rider_2.json()["detail"]

        # Valid suggest -> status becomes 'quoted'
        ok_sugg = client.post(
            f"/api/v1/insurance/requirements/{req_id}/suggest",
            json={"plan_id": str(active_plan.id)},
        )
        assert ok_sugg.status_code == 201

        # Close from 'quoted' -> 200 'closed' + audit entry
        close_resp = client.post(f"/api/v1/insurance/requirements/{req_id}/close")
        assert close_resp.status_code == 200, close_resp.text
        assert close_resp.json()["status"] == "closed"
        audit_row = (
            db_session.query(AuditLog)
            .filter(
                AuditLog.tenant_id == tenant.id,
                AuditLog.module == "ins_plan_requirements",
                AuditLog.action == "UPDATE",
            )
            .order_by(AuditLog.created_at.desc())
            .first()
        )
        assert audit_row is not None
        assert "closed" in (audit_row.description or "").lower()

        # Cannot close again from 'closed' -> 400
        assert client.post(f"/api/v1/insurance/requirements/{req_id}/close").status_code == 400
    finally:
        app.dependency_overrides.clear()
