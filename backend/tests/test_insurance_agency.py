"""Tests for Partner Agency Health Insurance routes, isolation, and walkthrough (Checkpoint 2C)."""
from __future__ import annotations

import uuid
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.core import dependencies as core_deps
from app.core import industry_modules as core_modules
from app.core.agency_auth import require_agency_actor
from app.core.security import create_access_token
from app.core.timeutils import utcnow_naive
from app.main import app
from app.models.agency import Agency, AgencyMember, AgencySession, CompanyAgencyConnection
from app.models.audit_log import AuditLog
from app.models.industry_pack import IndustryPack
from app.models.insurance import InsCustomer, InsMemberCondition, InsPlan
from app.models.permission import Permission
from app.models.refresh_session import RefreshSession
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole
from app.routes import (
    insurance_agency as insurance_agency_route,
    insurance_catalog as insurance_catalog_route,
    insurance_crm as insurance_crm_route,
)


def _build_agency_world(db_session, seed_world):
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
    uw_role = db_session.query(Role).filter(Role.name == "underwriter").first()
    if not uw_role:
        uw_role = Role(id=uuid.uuid4(), name="underwriter")
        db_session.add(uw_role)
        db_session.flush()
    for pname in ("ins_condition.view", "ins_condition.create"):
        perm = db_session.query(Permission).filter(Permission.name == pname).first()
        if perm and not db_session.query(RolePermission).filter_by(role_id=uw_role.id, permission_id=perm.id).first():
            db_session.add(RolePermission(role_id=uw_role.id, permission_id=perm.id))

    tenant = Tenant(
        id=uuid.uuid4(),
        name="SecureCare Health Insurance Ltd",
        industry="insurance_agencies",
        business_type=None,
        status="Active",
    )
    db_session.add(tenant)
    db_session.flush()

    tic = TenantIndustryConfig(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        industry_pack_id=pack.id,
        overrides={"enabled_modules": ["catalog", "customers", "leads", "agency_channel"]},
    )
    db_session.add(tic)

    admin = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="SecureCare Admin",
        email="admin@securecare.local",
        password="hashed_password_placeholder",
        status="Active",
    )
    uw = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="SecureCare UW",
        email="uw@securecare.local",
        password="hashed_password_placeholder",
        status="Active",
    )
    db_session.add_all([admin, uw])
    db_session.flush()
    db_session.add_all(
        [
            UserRole(user_id=admin.id, role_id=owner_role.id),
            UserRole(user_id=uw.id, role_id=uw_role.id),
        ]
    )

    apex = Agency(
        id=uuid.uuid4(),
        agency_code="APEX-INS",
        legal_name="Apex Shield Insurance Brokers",
        display_name="Apex Shield",
        primary_contact_name="Rohan",
        verified_email="rohan@apexshield.local",
        verified_phone="9800000001",
        operating_mode="free_external",
        status="Active",
    )
    trustline = Agency(
        id=uuid.uuid4(),
        agency_code="TRUST-INS",
        legal_name="TrustLine Partners",
        display_name="TrustLine",
        primary_contact_name="Meera",
        verified_email="meera@trustline.local",
        verified_phone="9800000002",
        operating_mode="free_external",
        status="Active",
    )
    db_session.add_all([apex, trustline])
    db_session.flush()

    rohan = AgencyMember(
        id=uuid.uuid4(),
        agency_id=apex.id,
        full_name="Rohan Mehta",
        email="rohan@apexshield.local",
        password_hash="hashed",
        role="agency_owner",
        status="Active",
    )
    meera = AgencyMember(
        id=uuid.uuid4(),
        agency_id=trustline.id,
        full_name="Meera Nair",
        email="meera@trustline.local",
        password_hash="hashed",
        role="agency_owner",
        status="Active",
    )
    db_session.add_all([rohan, meera])
    db_session.flush()

    conn_apex = CompanyAgencyConnection(
        id=uuid.uuid4(),
        company_tenant_id=tenant.id,
        agency_id=apex.id,
        initiated_by="company",
        status="Active",
        can_sale=True,
    )
    conn_trustline = CompanyAgencyConnection(
        id=uuid.uuid4(),
        company_tenant_id=tenant.id,
        agency_id=trustline.id,
        initiated_by="company",
        status="Active",
        can_sale=True,
    )
    db_session.add_all([conn_apex, conn_trustline])
    db_session.flush()

    return {
        "tenant": tenant,
        "tic": tic,
        "admin": admin,
        "uw": uw,
        "apex": apex,
        "trustline": trustline,
        "rohan": rohan,
        "meera": meera,
        "conn_apex": conn_apex,
        "conn_trustline": conn_trustline,
        "admin_ctx": {"user_id": str(admin.id), "tenant_id": str(tenant.id), "role": "Tenant Owner", "email": admin.email},
        "uw_ctx": {"user_id": str(uw.id), "tenant_id": str(tenant.id), "role": "underwriter", "email": uw.email},
        "rohan_ctx": {
            "agency_id": apex.id,
            "agency_code": apex.agency_code,
            "operating_mode": "free_external",
            "tenant_id": None,
            "actor_id": rohan.id,
            "agency_member_id": rohan.id,
            "email": rohan.email,
            "role": rohan.role,
        },
        "meera_ctx": {
            "agency_id": trustline.id,
            "agency_code": trustline.agency_code,
            "operating_mode": "free_external",
            "tenant_id": None,
            "actor_id": meera.id,
            "agency_member_id": meera.id,
            "email": meera.email,
            "role": meera.role,
        },
    }


def _agency_client(db_session, agency_ctx: dict):
    def _override_db():
        yield db_session

    def _override_actor():
        return agency_ctx

    overrides = {
        core_deps.get_db: _override_db,
        core_modules.get_db: _override_db,
        insurance_agency_route.get_db: _override_db,
        require_agency_actor: _override_actor,
    }

    class _Client:
        def __init__(self):
            self._tc = TestClient(app)

        def request(self, method, url, **kwargs):
            prev = dict(app.dependency_overrides)
            app.dependency_overrides.update(overrides)
            try:
                return self._tc.request(method, url, **kwargs)
            finally:
                app.dependency_overrides = prev

        def get(self, url, **kw):
            return self.request("GET", url, **kw)

        def post(self, url, **kw):
            return self.request("POST", url, **kw)

        def patch(self, url, **kw):
            return self.request("PATCH", url, **kw)

        def delete(self, url, **kw):
            return self.request("DELETE", url, **kw)

    return _Client()


def test_full_walkthrough_isolation_conditions_and_audit_safety(db_session, seed_world, api_client_factory):
    w = _build_agency_world(db_session, seed_world)
    admin_c = api_client_factory(staff_ctx=w["admin_ctx"])
    uw_c = api_client_factory(staff_ctx=w["uw_ctx"])
    rohan_c = _agency_client(db_session, w["rohan_ctx"])
    meera_c = _agency_client(db_session, w["meera_ctx"])

    # 1. Admin creates 2 active plans; adds commission ONLY for plan 1 on Apex Shield
    p1_id = admin_c.post(
        "/api/v1/insurance/plans",
        json={
            "name": "SecureCare Family Gold",
            "plan_code": "SC-FAM-G",
            "plan_type": "family_floater",
            "sum_insured_options": [500000, 1000000],
            "tenure_options": [1, 2],
        },
    ).json()["id"]
    admin_c.post(
        "/api/v1/insurance/rates",
        json={
            "plan_id": p1_id,
            "age_min": 18,
            "age_max": 45,
            "city_tier": 1,
            "sum_insured": 500000,
            "tenure_years": 1,
            "base_premium": 12000,
        },
    )
    assert admin_c.post(f"/api/v1/insurance/plans/{p1_id}/activate").status_code == 200

    p2_id = admin_c.post(
        "/api/v1/insurance/plans",
        json={
            "name": "Direct Only Plan",
            "plan_code": "SC-DIR-1",
            "plan_type": "individual",
            "sum_insured_options": [500000],
        },
    ).json()["id"]
    admin_c.post(
        "/api/v1/insurance/rates",
        json={
            "plan_id": p2_id,
            "age_min": 18,
            "age_max": 45,
            "city_tier": 1,
            "sum_insured": 500000,
            "tenure_years": 1,
            "base_premium": 7000,
        },
    )
    assert admin_c.post(f"/api/v1/insurance/plans/{p2_id}/activate").status_code == 200

    assert (
        admin_c.post(
            "/api/v1/insurance/commissions",
            json={
                "company_agency_connection_id": str(w["conn_apex"].id),
                "plan_id": p1_id,
                "first_year_percent": 15,
                "renewal_percent": 7.5,
                "effective_from": (date.today() - timedelta(days=1)).isoformat(),
            },
        ).status_code
        == 201
    )

    # 2. Rohan lists available plans -> sees ONLY p1, NOT p2
    avail = rohan_c.get("/api/v1/agency/insurance/plans")
    assert avail.status_code == 200
    assert avail.json()["total"] == 1
    assert avail.json()["items"][0]["plan_id"] == p1_id

    # 3. Rohan creates customer (spoofed tenant_id/agency_id/source_agency_id in body are ignored)
    cust_res = rohan_c.post(
        "/api/v1/agency/insurance/customers",
        json={
            "tenant_id": str(uuid.uuid4()),
            "agency_id": str(w["trustline"].id),
            "source_agency_id": str(w["trustline"].id),
            "full_name": "Kiran Patel",
            "dob": "1986-04-12",
            "phone": "9811122233",
            "city_tier": 1,
            "pan": "ABCDE9876K",
            "id_type": "aadhaar",
            "id_number": "998877665544",
        },
    )
    assert cust_res.status_code == 201
    cust_body = cust_res.json()
    cust_id = cust_body["id"]
    assert cust_body["tenant_id"] == str(w["tenant"].id)
    assert cust_body["source_agency_id"] == str(w["apex"].id)
    assert cust_body["pan"] == "******876K"
    assert cust_body["id_number_masked"] == "5544"

    # Confirm DB never stored full PAN or full Aadhaar, and AuditLog has no PAN/Aadhaar/phone/medical leak
    db_cust = db_session.query(InsCustomer).filter(InsCustomer.id == uuid.UUID(cust_id)).first()
    assert db_cust.pan == "******876K"
    assert db_cust.id_number_masked == "5544"

    # 4. Rohan adds 4 members; underwriter records Diabetes on 1 member
    m_ids = []
    for rel, nm, dob in (
        ("self", "Kiran Patel", "1986-04-12"),
        ("spouse", "Neha Patel", "1988-08-20"),
        ("son", "Aryan Patel", "2015-02-10"),
        ("daughter", "Diya Patel", "2018-11-05"),
    ):
        mr = rohan_c.post(
            "/api/v1/agency/insurance/members",
            json={"customer_id": cust_id, "full_name": nm, "relation": rel, "dob": dob},
        )
        assert mr.status_code == 201
        m_ids.append(mr.json()["id"])

    assert (
        uw_c.post(
            "/api/v1/insurance/conditions",
            json={"member_id": m_ids[0], "condition_name": "Diabetes", "since_year": 2020, "on_medication": True},
        ).status_code
        == 201
    )

    # Agency member list exposes ONLY has_declared_conditions + conditions_count, never condition details
    m_list = rohan_c.get(f"/api/v1/agency/insurance/members?customer_id={cust_id}")
    assert m_list.status_code == 200
    assert m_list.json()["total"] == 4
    first_m = next(x for x in m_list.json()["items"] if x["id"] == m_ids[0])
    assert first_m["has_declared_conditions"] is True
    assert first_m["conditions_count"] == 1
    assert "Diabetes" not in m_list.text

    # 5. Agency cannot create a lead for p2 (no commission row) -> 403
    no_comm = rohan_c.post(
        "/api/v1/agency/insurance/leads",
        json={"customer_id": cust_id, "interested_plan_id": p2_id, "member_ids": m_ids},
    )
    assert no_comm.status_code == 403

    # 6. Rohan creates lead for p1 -> succeeds; new -> won fails with 400; new -> contacted succeeds
    lead_res = rohan_c.post(
        "/api/v1/agency/insurance/leads",
        json={
            "customer_id": cust_id,
            "interested_plan_id": p1_id,
            "sum_insured_wanted": 1000000,
            "member_ids": m_ids,
        },
    )
    assert lead_res.status_code == 201
    lead_id = lead_res.json()["id"]
    assert lead_res.json()["agency_id"] == str(w["apex"].id)

    assert (
        rohan_c.post(f"/api/v1/agency/insurance/leads/{lead_id}/status", json={"status": "won"}).status_code
        == 400
    )
    assert (
        rohan_c.post(f"/api/v1/agency/insurance/leads/{lead_id}/status", json={"status": "contacted"}).status_code
        == 200
    )

    # 7. Meera (TrustLine) cannot see Apex's customer, members, or lead -> 404 (not 403)
    assert meera_c.get(f"/api/v1/agency/insurance/customers/{cust_id}").status_code == 404
    assert meera_c.get(f"/api/v1/agency/insurance/leads/{lead_id}").status_code == 404
    assert meera_c.get("/api/v1/agency/insurance/leads").json()["total"] == 0
    assert meera_c.get("/api/v1/agency/insurance/customers").json()["total"] == 0

    # 8. Confirm AuditLogs for this tenant never contain full PAN, full Aadhaar, phone, or medical details
    logs = db_session.query(AuditLog).filter(AuditLog.tenant_id == w["tenant"].id).all()
    for lg in logs:
        blob = f"{lg.description or ''} {lg.before_data or ''} {lg.after_data or ''}"
        assert "ABCDE9876K" not in blob
        assert "998877665544" not in blob
        assert "9811122233" not in blob
        assert "Diabetes" not in blob


def test_connection_status_module_gating_and_cross_token_isolation(db_session, seed_world):
    w = _build_agency_world(db_session, seed_world)
    rohan_c = _agency_client(db_session, w["rohan_ctx"])

    # Suspended connection blocks agency (403)
    w["conn_apex"].status = "Suspended"
    db_session.flush()
    assert (
        rohan_c.post(
            "/api/v1/agency/insurance/customers",
            json={"full_name": "Blocked Buyer", "phone": "9700011111"},
        ).status_code
        == 403
    )

    # Restore connection, disable agency_channel module -> blocks agency (403)
    w["conn_apex"].status = "Active"
    w["tic"].overrides = {"enabled_modules": ["catalog", "customers", "leads"]}
    db_session.flush()
    assert (
        rohan_c.post(
            "/api/v1/agency/insurance/customers",
            json={"full_name": "Module Blocked", "phone": "9700011112"},
        ).status_code
        == 403
    )
    w["tic"].overrides = {"enabled_modules": ["catalog", "customers", "leads", "agency_channel"]}
    db_session.flush()

    # Real JWT cross-token isolation tests (no auth dependency overrides)
    def _override_db():
        yield db_session

    overrides = {
        core_deps.get_db: _override_db,
        core_modules.get_db: _override_db,
        insurance_catalog_route.get_db: _override_db,
        insurance_crm_route.get_db: _override_db,
        insurance_agency_route.get_db: _override_db,
    }
    prev = dict(app.dependency_overrides)
    app.dependency_overrides.update(overrides)
    try:
        tc = TestClient(app)

        # Create real AgencySession + agency_external JWT
        ag_sess = AgencySession(
            id=uuid.uuid4(),
            agency_id=w["apex"].id,
            agency_member_id=w["rohan"].id,
            token_hash="hash1",
            expires_at=utcnow_naive() + timedelta(days=1),
            revoked=False,
        )
        db_session.add(ag_sess)
        # Create real staff RefreshSession + staff JWT
        st_sess = RefreshSession(
            id=uuid.uuid4(),
            family_id=uuid.uuid4(),
            user_id=w["admin"].id,
            tenant_id=w["tenant"].id,
            token_hash="hash2",
            expires_at=utcnow_naive() + timedelta(days=1),
            revoked=False,
        )
        db_session.add(st_sess)
        db_session.flush()

        agency_token = create_access_token(
            {
                "portal_type": "agency_external",
                "token_type": "access",
                "agency_id": str(w["apex"].id),
                "agency_member_id": str(w["rohan"].id),
                "sid": str(ag_sess.id),
            }
        )
        staff_token = create_access_token(
            {
                "user_id": str(w["admin"].id),
                "tenant_id": str(w["tenant"].id),
                "role": "Tenant Owner",
                "token_type": "access",
                "purpose": "access",
                "mfa_verified": True,
                "sid": str(st_sess.id),
            }
        )

        # Agency token on /api/v1/insurance/* must fail (401)
        assert (
            tc.get("/api/v1/insurance/plans", headers={"Authorization": f"Bearer {agency_token}"}).status_code
            == 401
        )
        # Tenant staff token on /api/v1/agency/insurance/* must fail (403)
        assert (
            tc.get("/api/v1/agency/insurance/plans", headers={"Authorization": f"Bearer {staff_token}"}).status_code
            == 403
        )
    finally:
        app.dependency_overrides = prev
