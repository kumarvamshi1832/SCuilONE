"""Two-account registration, authentication, dashboard metrics, and cross-agency isolation tests."""
from __future__ import annotations

import os
import re
import uuid
from unittest.mock import patch

import pyotp
from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.main import app
from app.models.agency import (
    Agency,
    AgencyMember,
    CompanyAgencyConnection,
    RealEstateBusinessProfile,
)
from app.models.property import Property
from app.models.role import Role
from app.models.user_role import UserRole


def _seed_tenant_owner_role(db_session) -> Role:
    role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    if not role:
        role = Role(id=uuid.uuid4(), name="Tenant Owner", description="Tenant Owner")
        db_session.add(role)
        db_session.flush()
    return role


def _register_and_verify_agency(client: TestClient, *, company_name: str, email: str, full_name: str) -> dict:
    """Run the full public agency registration -> OTP verify -> login -> MFA setup flow over HTTP."""
    captured_otp: dict[str, str] = {}

    async def _fake_send_otp(recipient_email: str, otp: str):
        captured_otp[recipient_email.lower()] = otp

    reg_payload = {
        "company_name": company_name,
        "company_email": f"desk.{uuid.uuid4().hex[:6]}@agency.example.com",
        "phone": "+919876543210",
        "industry": "Real Estate",
        "business_type": "real_estate_agency",
        "city": "Bengaluru",
        "state": "Karnataka",
        "full_name": full_name,
        "email": email,
        "password": "Vq!9kPz#7xLm@4Rn",
        "confirm_password": "Vq!9kPz#7xLm@4Rn",
    }

    with patch("app.routes.auth.send_otp_email", side_effect=_fake_send_otp):
        r_reg = client.post("/api/v1/auth/register", json=reg_payload)
    assert r_reg.status_code == 200, r_reg.text
    otp = captured_otp.get(email.lower())
    assert otp and re.fullmatch(r"\d{6}", otp)

    r_otp = client.post("/api/v1/auth/verify-otp", json={"email": email, "otp": otp})
    assert r_otp.status_code == 200, r_otp.text
    otp_body = r_otp.json()
    assert otp_body["business_type"] == "real_estate_agency"
    assert otp_body["dashboard_type"] == "real_estate_agency"
    assert otp_body["agency_id"]

    # Step 1 Login -> MFA enrollment challenge
    r_login = client.post("/api/v1/auth/login", json={"email": email, "password": reg_payload["password"]})
    assert r_login.status_code == 200, r_login.text
    login_data = r_login.json()
    assert login_data["mfa_setup_required"] is True
    mfa_token = login_data["mfa_token"]

    r_start = client.post("/api/v1/auth/mfa/enroll/start", json={"mfa_token": mfa_token})
    assert r_start.status_code == 200, r_start.text
    totp_secret = r_start.json()["secret"]
    totp_code = pyotp.TOTP(totp_secret).now()

    r_enroll = client.post(
        "/api/v1/auth/mfa/enroll/verify",
        json={"mfa_token": mfa_token, "code": totp_code},
    )
    assert r_enroll.status_code == 200, r_enroll.text
    auth_body = r_enroll.json()

    return {
        "email": email,
        "password": reg_payload["password"],
        "totp_secret": totp_secret,
        "company_name": company_name,
        "tenant_id": auth_body["tenant"]["id"],
        "agency_id": otp_body["agency_id"],
        "access_token": auth_body["access_token"],
        "refresh_token": auth_body["refresh_token"],
        "headers": {"Authorization": f"Bearer {auth_body['access_token']}"},
    }


def _relogin_agency(client: TestClient, *, email: str, password: str, totp_secret: str) -> dict:
    r_login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r_login.status_code == 200, r_login.text
    mfa_token = r_login.json()["mfa_token"]
    code = pyotp.TOTP(totp_secret).now()
    r_verify = client.post("/api/v1/auth/mfa/verify", json={"mfa_token": mfa_token, "code": code})
    assert r_verify.status_code == 200, r_verify.text
    body = r_verify.json()
    return {
        "access_token": body["access_token"],
        "refresh_token": body["refresh_token"],
        "headers": {"Authorization": f"Bearer {body['access_token']}"},
    }


def test_two_account_registration_login_and_isolation(db_session, seed_world):
    """Covers Test A (Existing Account), Test B (New Account Empty Dashboard), Test C (Switching & Logout), and Test D (Cross-Agency Authorization)."""
    from app.core import dependencies as core_deps
    from app.core import agency_auth as core_agency_auth
    from app.routes import auth as auth_route
    from app.routes import agency_collaboration as agency_collab_route
    from app.routes import agency_workflow as agency_wf_route

    _seed_tenant_owner_role(db_session)

    # Disable SlowAPI limiter during isolated in-memory test sequence
    limiter_orig = app.state.limiter.enabled
    app.state.limiter.enabled = False

    def _override_db():
        yield db_session

    for dep_fn in (
        core_deps.get_db,
        core_agency_auth.get_db,
        auth_route.get_db,
        agency_collab_route.get_db,
        agency_wf_route.get_db,
    ):
        app.dependency_overrides[dep_fn] = _override_db

    try:
        client = TestClient(app)

        # Prepare a Real Estate Company (t1) with 3 shared properties
        company_tenant = seed_world["t1"]["tenant"]
        company_tenant.business_type = "real_estate_company"
        for i in range(3):
            db_session.add(
                Property(
                    id=uuid.uuid4(),
                    tenant_id=company_tenant.id,
                    name=f"Rock Shared Unit {i + 1}",
                    property_type="Apartment",
                    listing_type="Sale",
                    status="Available",
                    price=7500000,
                    currency="INR",
                    address=f"Tower {i + 1}, Indiranagar",
                    city="Bengaluru",
                    state="Karnataka",
                    country="India",
                    area=1850.0,
                    bedrooms=3,
                )
            )
        db_session.commit()

        # Test A: Register Account #1 ("Rock's") and give it 1 Active Company Connection (3 shared properties) + 1 Private Lead
        acc_rocks = _register_and_verify_agency(
            client,
            company_name=f"Rock's {uuid.uuid4().hex[:4]}",
            email=f"rock.{uuid.uuid4().hex[:6]}@rocksrealty.com",
            full_name="Rock Owner",
        )
        conn = CompanyAgencyConnection(
            id=uuid.uuid4(),
            company_tenant_id=company_tenant.id,
            agency_id=uuid.UUID(acc_rocks["agency_id"]),
            initiated_by="company",
            status="Active",
            can_sale=True,
            can_rent=True,
            can_lease=False,
            sharing_scope="all_eligible",
        )
        db_session.add(conn)
        db_session.commit()

        r_lead = client.post(
            "/api/v1/agency/leads",
            json={
                "full_name": "Rock Private Client",
                "email": "private.client@rocksrealty.com",
                "phone": "+919000000001",
                "customer_consent_given": True,
            },
            headers=acc_rocks["headers"],
        )
        assert r_lead.status_code == 201, r_lead.text
        rocks_lead_id = r_lead.json()["id"]

        r_me_1 = client.get("/api/v1/agency-auth/me", headers=acc_rocks["headers"])
        assert r_me_1.status_code == 200
        assert r_me_1.json()["display_name"] == acc_rocks["company_name"]
        assert r_me_1.json()["email"] == acc_rocks["email"]

        r_sum_1 = client.get("/api/v1/agency-dashboard/summary", headers=acc_rocks["headers"])
        assert r_sum_1.status_code == 200
        assert r_sum_1.json()["authorized_inventory_count"] == 3
        assert r_sum_1.json()["connections"]["active"] == 1
        assert r_sum_1.json()["pipeline"]["leads"] == 1

        # Test B: Register brand-new Account #2 with completely different email
        acc_new = _register_and_verify_agency(
            client,
            company_name=f"Horizon Brokerage {uuid.uuid4().hex[:4]}",
            email=f"horizon.{uuid.uuid4().hex[:6]}@horizonrealty.com",
            full_name="Horizon Owner",
        )
        assert acc_new["agency_id"] != acc_rocks["agency_id"]
        assert acc_new["tenant_id"] != acc_rocks["tenant_id"]

        r_me_2 = client.get("/api/v1/agency-auth/me", headers=acc_new["headers"])
        assert r_me_2.status_code == 200
        assert r_me_2.json()["display_name"] == acc_new["company_name"]
        assert r_me_2.json()["email"] == acc_new["email"]
        assert r_me_2.json()["agency_id"] == acc_new["agency_id"]

        # New account starts completely empty (0 inventory, 0 connections, 0 pipeline)
        r_sum_2 = client.get("/api/v1/agency-dashboard/summary", headers=acc_new["headers"])
        assert r_sum_2.status_code == 200
        s2 = r_sum_2.json()
        assert s2["authorized_inventory_count"] == 0
        assert s2["connections"]["active"] == 0
        assert s2["pipeline"]["active_requirements"] == 0
        assert s2["pipeline"]["site_visits"] == 0
        assert s2["pipeline"]["offers"] == 0
        assert s2["pipeline"]["confirmed_or_pending_bookings"] == 0
        assert s2["pipeline"]["leads"] == 0

        # New account creates its own lead -> only visible to New account
        r_new_lead = client.post(
            "/api/v1/agency/leads",
            json={
                "full_name": "Horizon Buyer One",
                "email": "buyer@horizonrealty.com",
                "phone": "+919111111111",
                "customer_consent_given": True,
            },
            headers=acc_new["headers"],
        )
        assert r_new_lead.status_code == 201, r_new_lead.text
        new_leads = client.get("/api/v1/agency/leads", headers=acc_new["headers"]).json()["items"]
        assert len(new_leads) == 1
        assert new_leads[0]["full_name"] == "Horizon Buyer One"

        # Test C: Logout invalidates token immediately; switching accounts preserves isolation
        r_logout = client.post("/api/v1/auth/logout", json={"refresh_token": acc_new["refresh_token"]})
        assert r_logout.status_code == 200
        assert client.get("/api/v1/agency-auth/me", headers=acc_new["headers"]).status_code == 401
        assert client.get("/api/v1/agency-dashboard/summary", headers=acc_new["headers"]).status_code == 401

        # Re-login Account #1 ("Rock's") -> data unchanged & zero Horizon leads leaked
        rocks_relogin = _relogin_agency(
            client,
            email=acc_rocks["email"],
            password=acc_rocks["password"],
            totp_secret=acc_rocks["totp_secret"],
        )
        rocks_leads_after = client.get("/api/v1/agency/leads", headers=rocks_relogin["headers"]).json()["items"]
        assert len(rocks_leads_after) == 1
        assert rocks_leads_after[0]["full_name"] == "Rock Private Client"

        # Re-login Account #2 -> still isolated with only its own lead
        new_relogin = _relogin_agency(
            client,
            email=acc_new["email"],
            password=acc_new["password"],
            totp_secret=acc_new["totp_secret"],
        )
        assert (
            client.get("/api/v1/agency-dashboard/summary", headers=new_relogin["headers"]).json()["pipeline"]["leads"]
            == 1
        )

        # Test D: Cross-agency authorization checks (New account cannot mutate Rock's lead or see Rock's shared properties)
        r_forbidden_patch = client.patch(
            f"/api/v1/agency/leads/{rocks_lead_id}",
            json={"full_name": "Hacked"},
            headers=new_relogin["headers"],
        )
        assert r_forbidden_patch.status_code == 404

        r_forbidden_del = client.delete(
            f"/api/v1/agency/leads/{rocks_lead_id}",
            headers=new_relogin["headers"],
        )
        assert r_forbidden_del.status_code == 404

        r_new_shared = client.get("/api/v1/agency/shared-properties", headers=new_relogin["headers"])
        assert r_new_shared.status_code == 200
        assert r_new_shared.json()["items"] == []

        # Authorized shared properties remain accessible to Rock's
        r_rocks_shared = client.get("/api/v1/agency/shared-properties", headers=rocks_relogin["headers"])
        assert r_rocks_shared.status_code == 200
        assert len(r_rocks_shared.json()["items"]) == 3
    finally:
        app.state.limiter.enabled = limiter_orig
        app.dependency_overrides.clear()
