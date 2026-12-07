"""Rate limiting on the unauthenticated credential / token endpoints of the agency and owner portals.

The in-memory limiter is shared process-wide, so every test resets it before and after running; nothing here can leak
counters into other test modules.

Limits under test (SlowAPI, keyed per client IP for unauthenticated calls):
- POST /api/v1/agency-auth/login               5/minute
- POST /api/v1/owner-portal/auth/login         5/minute
- POST /api/v1/agency-invitations/onboard      10/minute
- GET  /api/v1/agency-invitations/preview/{t}  30/minute
"""
from __future__ import annotations

import uuid

import pytest

from app.core.rate_limiter import limiter


@pytest.fixture(autouse=True)
def _isolated_limiter():
    limiter.reset()
    yield
    limiter.reset()


def _fake_token() -> str:
    return "x" * 40


def test_agency_login_is_limited_to_5_per_minute(api_client_factory):
    client = api_client_factory()
    body = {"email": "nobody@example.com", "password": "not-the-password"}

    statuses = [client.post("/api/v1/agency-auth/login", json=body).status_code for _ in range(5)]
    assert statuses == [401] * 5, statuses

    blocked = client.post("/api/v1/agency-auth/login", json=body)
    assert blocked.status_code == 429, blocked.text
    assert "rate limit" in blocked.text.lower()


def test_owner_portal_login_is_limited_to_5_per_minute(api_client_factory):
    client = api_client_factory()
    body = {"email": "nobody@example.com", "password": "not-the-password"}

    statuses = [client.post("/api/v1/owner-portal/auth/login", json=body).status_code for _ in range(5)]
    assert statuses == [401] * 5, statuses

    blocked = client.post("/api/v1/owner-portal/auth/login", json=body)
    assert blocked.status_code == 429, blocked.text


def test_invitation_onboard_is_limited_to_10_per_minute(api_client_factory):
    client = api_client_factory()
    body = {"token": _fake_token(), "onboarding_choice": "free_external", "password": "A-long-enough-password-1"}

    statuses = [client.post("/api/v1/agency-invitations/onboard", json=body).status_code for _ in range(10)]
    assert statuses == [404] * 10, statuses  # invalid invitation token, not rate limited yet

    blocked = client.post("/api/v1/agency-invitations/onboard", json=body)
    assert blocked.status_code == 429, blocked.text


def test_invitation_preview_is_limited_to_30_per_minute(api_client_factory):
    client = api_client_factory()
    path = f"/api/v1/agency-invitations/preview/{_fake_token()}"

    statuses = {client.get(path).status_code for _ in range(30)}
    assert statuses == {404}, statuses

    blocked = client.get(path)
    assert blocked.status_code == 429, blocked.text


def test_limits_are_independent_per_endpoint(api_client_factory):
    """Exhausting the agency login budget must not lock out the owner portal login or the invitation preview."""
    client = api_client_factory()
    body = {"email": "nobody@example.com", "password": "not-the-password"}
    for _ in range(6):
        client.post("/api/v1/agency-auth/login", json=body)
    assert client.post("/api/v1/agency-auth/login", json=body).status_code == 429

    assert client.post("/api/v1/owner-portal/auth/login", json=body).status_code == 401
    assert client.get(f"/api/v1/agency-invitations/preview/{_fake_token()}").status_code == 404


def test_reset_restores_access_after_a_block(api_client_factory):
    client = api_client_factory()
    body = {"email": "nobody@example.com", "password": "not-the-password"}
    for _ in range(5):
        client.post("/api/v1/agency-auth/login", json=body)
    assert client.post("/api/v1/agency-auth/login", json=body).status_code == 429

    limiter.reset()
    assert client.post("/api/v1/agency-auth/login", json=body).status_code == 401


def test_valid_login_still_works_within_the_limit(db_session, seed_world, api_client_factory):
    """The limiter must not interfere with a legitimate free-agency login."""
    from app.core.security import hash_password
    from app.models.agency import Agency, AgencyMember

    agency = Agency(
        id=uuid.uuid4(),
        agency_code=f"AGN-T-{uuid.uuid4().hex[:6].upper()}",
        legal_name="Limiter Realty",
        display_name="Limiter Realty",
        primary_contact_name="Lim Iter",
        verified_email=f"lim.{uuid.uuid4().hex[:6]}@agency-limit.com",
        verified_phone="+919000000001",
        operating_mode="free_external",
        status="Active",
    )
    member = AgencyMember(
        id=uuid.uuid4(),
        agency_id=agency.id,
        full_name="Lim Iter",
        email=agency.verified_email,
        password_hash=hash_password("AgencyPassword!1234"),
        role="agency_owner",
        status="Active",
    )
    db_session.add(agency)
    db_session.flush()
    db_session.add(member)
    db_session.commit()

    client = api_client_factory()
    res = client.post(
        "/api/v1/agency-auth/login",
        json={"email": agency.verified_email, "password": "AgencyPassword!1234"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["access_token"]
