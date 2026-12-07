"""PATCH /api/v1/real-estate/business-profile requires a Real Estate tenant AND the business_profile.update permission.

Authorization here is exercised through REAL role / permission / role-permission rows built from the seed definitions
(app.database.seed_permissions / seed_role_permissions). The new permission dependency is never overridden, and the
tests assert against the database that only Tenant Owner and Tenant Admin hold business_profile.update, so a shared
fixture cannot silently grant it to anyone else.

GET /api/v1/real-estate/business-profile is intentionally unchanged (any active staff user may read).
"""
from __future__ import annotations

import uuid

import pytest

from app.database.seed_permissions import permissions as SEED_PERMISSIONS
from app.database.seed_role_permissions import role_permissions as SEED_ROLE_PERMISSIONS
from app.models.agency import RealEstateBusinessProfile
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole

PERMISSION = "business_profile.update"
PATH = "/api/v1/real-estate/business-profile"
ALLOWED_ROLES = ["Tenant Owner", "Tenant Admin"]
DENIED_ROLES = ["Manager", "Sales User", "Operations User", "Support User", "Read-only / Auditor"]


def _seed_real_rbac(db) -> dict[str, Role]:
    perms = {p.name: p for p in db.query(Permission).all()}
    for name, description in SEED_PERMISSIONS:
        if name not in perms:
            perms[name] = Permission(id=uuid.uuid4(), name=name, description=description)
            db.add(perms[name])
    db.flush()
    roles = {r.name: r for r in db.query(Role).all()}
    for role_name in SEED_ROLE_PERMISSIONS:
        if role_name not in roles:
            roles[role_name] = Role(id=uuid.uuid4(), name=role_name)
            db.add(roles[role_name])
    db.flush()
    linked = {(rp.role_id, rp.permission_id) for rp in db.query(RolePermission).all()}
    for role_name, names in SEED_ROLE_PERMISSIONS.items():
        for pname in names:
            key = (roles[role_name].id, perms[pname].id)
            if key not in linked:
                db.add(RolePermission(role_id=key[0], permission_id=key[1]))
                linked.add(key)
    db.flush()
    return roles


def _ctx_for(db, tenant: Tenant, role: Role) -> dict:
    user = User(
        id=uuid.uuid4(), tenant_id=tenant.id, full_name=f"{role.name} User",
        email=f"{uuid.uuid4().hex[:10]}@profile-authz.example.com", password="hashed_password_placeholder", status="Active",
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    db.flush()
    return {"tenant_id": str(tenant.id), "user_id": str(user.id), "email": user.email, "roles": [role.name]}


def _profile_for(db, tenant: Tenant, display_name: str = "Original Name") -> RealEstateBusinessProfile:
    profile = RealEstateBusinessProfile(
        id=uuid.uuid4(), tenant_id=tenant.id, business_type=tenant.business_type or "real_estate_company",
        legal_name=f"{tenant.name} Pvt Ltd", display_name=display_name, city="Pune", website="https://original.example.com",
    )
    db.add(profile)
    db.flush()
    return profile


def _reload(db, profile_id) -> RealEstateBusinessProfile:
    db.expire_all()
    return db.get(RealEstateBusinessProfile, profile_id)


@pytest.fixture
def rbac(db_session):
    return _seed_real_rbac(db_session)


# --------------------------------------------------------------------------------------------------------------------
# The permission is granted to exactly the intended roles - checked in the database, not assumed
# --------------------------------------------------------------------------------------------------------------------

def test_seed_grants_the_permission_only_to_owner_and_admin():
    assert (PERMISSION, "Update the real estate business profile") in SEED_PERMISSIONS
    holders = sorted(role for role, perms in SEED_ROLE_PERMISSIONS.items() if PERMISSION in perms)
    assert holders == sorted(ALLOWED_ROLES)


def test_database_roles_holding_the_permission_are_exactly_owner_and_admin(db_session, seed_world, rbac):
    """Guards against shared fixtures leaking the permission to other roles."""
    db_session.commit()
    permission = db_session.query(Permission).filter(Permission.name == PERMISSION).one()
    holders = {
        row.name
        for row in db_session.query(Role)
        .join(RolePermission, RolePermission.role_id == Role.id)
        .filter(RolePermission.permission_id == permission.id)
        .all()
    }
    assert holders == set(ALLOWED_ROLES), holders


# --------------------------------------------------------------------------------------------------------------------
# PATCH authorization
# --------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("role_name", ALLOWED_ROLES)
def test_tenant_owner_and_admin_can_update_the_profile(role_name, db_session, seed_world, rbac, api_client_factory):
    tenant = seed_world["t1"]["tenant"]
    profile = _profile_for(db_session, tenant)
    ctx = _ctx_for(db_session, tenant, rbac[role_name])
    db_session.commit()

    res = api_client_factory(staff_ctx=ctx).patch(PATH, json={"display_name": f"Updated by {role_name}", "city": "Hyderabad"})
    assert res.status_code == 200, res.text
    assert res.json()["display_name"] == f"Updated by {role_name}"
    stored = _reload(db_session, profile.id)
    assert stored.display_name == f"Updated by {role_name}" and stored.city == "Hyderabad"


@pytest.mark.parametrize("role_name", DENIED_ROLES)
def test_roles_without_the_permission_get_403_and_nothing_changes(role_name, db_session, seed_world, rbac, api_client_factory):
    tenant = seed_world["t1"]["tenant"]
    profile = _profile_for(db_session, tenant)
    ctx = _ctx_for(db_session, tenant, rbac[role_name])
    db_session.commit()

    res = api_client_factory(staff_ctx=ctx).patch(PATH, json={"display_name": "Hijacked Name", "city": "Nowhere"})
    assert res.status_code == 403, f"{role_name} got {res.status_code}: {res.text}"
    stored = _reload(db_session, profile.id)
    assert stored.display_name == "Original Name" and stored.city == "Pune"


def test_user_with_no_permissions_at_all_gets_403(db_session, seed_world, api_client_factory):
    """The conftest 'Sales Agent' role holds no permissions."""
    profile = _profile_for(db_session, seed_world["t1"]["tenant"])
    db_session.commit()
    res = api_client_factory(staff_ctx=seed_world["t1"]["agent_ctx"]).patch(PATH, json={"display_name": "Hijacked Name"})
    assert res.status_code == 403, res.text
    assert _reload(db_session, profile.id).display_name == "Original Name"


def test_conftest_tenant_owner_fixture_keeps_access(db_session, seed_world, api_client_factory):
    """The existing Tenant Owner fixture receives the permission via conftest (used by the phase tests)."""
    _profile_for(db_session, seed_world["t1"]["tenant"])
    db_session.commit()
    res = api_client_factory(staff_ctx=seed_world["t1"]["staff_ctx"]).patch(PATH, json={"display_name": "Fixture Owner Update"})
    assert res.status_code == 200, res.text


# --------------------------------------------------------------------------------------------------------------------
# Tenant type
# --------------------------------------------------------------------------------------------------------------------

# The tenants table has a CHECK constraint (ck_tenants_business_type_valid): a tenant's business_type is either one of
# the two real-estate values or NULL, so NULL is the only non-real-estate state that can exist.
@pytest.mark.parametrize("industry,business_type", [("Real Estate", None), ("Software", None)])
def test_non_real_estate_tenants_cannot_use_the_endpoint_even_with_the_permission(
    industry, business_type, db_session, seed_world, rbac, api_client_factory
):
    tenant = Tenant(id=uuid.uuid4(), name="Other Industry Ltd", industry=industry, business_type=business_type, status="Active")
    db_session.add(tenant)
    db_session.flush()
    ctx = _ctx_for(db_session, tenant, rbac["Tenant Owner"])  # holds business_profile.update
    db_session.commit()

    res = api_client_factory(staff_ctx=ctx).patch(PATH, json={"display_name": "Should Not Apply"})
    assert res.status_code == 403, res.text
    assert db_session.query(RealEstateBusinessProfile).filter(RealEstateBusinessProfile.tenant_id == tenant.id).count() == 0


def test_paid_real_estate_agency_tenant_is_a_supported_type(db_session, seed_world, rbac, api_client_factory):
    tenant = Tenant(id=uuid.uuid4(), name="Paid Agency Realty", industry="Real Estate", business_type="real_estate_agency", status="Active")
    db_session.add(tenant)
    db_session.flush()
    profile = _profile_for(db_session, tenant)
    ctx = _ctx_for(db_session, tenant, rbac["Tenant Admin"])
    db_session.commit()

    res = api_client_factory(staff_ctx=ctx).patch(PATH, json={"display_name": "Agency Updated"})
    assert res.status_code == 200, res.text
    assert _reload(db_session, profile.id).display_name == "Agency Updated"


# --------------------------------------------------------------------------------------------------------------------
# Unauthenticated
# --------------------------------------------------------------------------------------------------------------------

def test_unauthenticated_requests_are_rejected(db_session, seed_world, api_client_factory):
    profile = _profile_for(db_session, seed_world["t1"]["tenant"])
    db_session.commit()
    anon = api_client_factory()

    no_header = anon.patch(PATH, json={"display_name": "Anonymous Edit"})
    assert no_header.status_code in (401, 403), no_header.text
    bad_token = anon.patch(PATH, json={"display_name": "Anonymous Edit"}, headers={"Authorization": "Bearer not-a-real-token"})
    assert bad_token.status_code == 401, bad_token.text
    assert _reload(db_session, profile.id).display_name == "Original Name"


# --------------------------------------------------------------------------------------------------------------------
# Existing behaviour is preserved
# --------------------------------------------------------------------------------------------------------------------

def test_patch_semantics_omitted_fields_kept_and_explicit_null_clears_nullable_fields(
    db_session, seed_world, rbac, api_client_factory
):
    tenant = seed_world["t1"]["tenant"]
    profile = _profile_for(db_session, tenant)
    ctx = _ctx_for(db_session, tenant, rbac["Tenant Owner"])
    db_session.commit()
    client = api_client_factory(staff_ctx=ctx)

    # Omitted fields are not touched.
    res = client.patch(PATH, json={"gst_number": "36ABCDE1234F1Z5"})
    assert res.status_code == 200, res.text
    stored = _reload(db_session, profile.id)
    assert stored.gst_number == "36ABCDE1234F1Z5"
    assert (stored.display_name, stored.city, stored.website) == ("Original Name", "Pune", "https://original.example.com")

    # An explicitly supplied null on a nullable column clears it; everything else is still untouched.
    res = client.patch(PATH, json={"website": None})
    assert res.status_code == 200, res.text
    stored = _reload(db_session, profile.id)
    assert stored.website is None
    assert (stored.display_name, stored.city, stored.gst_number) == ("Original Name", "Pune", "36ABCDE1234F1Z5")

    # Existing schema validation still applies.
    assert client.patch(PATH, json={"display_name": "x"}).status_code == 422


def test_update_only_touches_the_callers_own_tenant(db_session, seed_world, rbac, api_client_factory):
    t1, t2 = seed_world["t1"]["tenant"], seed_world["t2"]["tenant"]
    own = _profile_for(db_session, t1, display_name="Alpha Original")
    other = _profile_for(db_session, t2, display_name="Beta Original")
    ctx = _ctx_for(db_session, t1, rbac["Tenant Owner"])
    db_session.commit()

    res = api_client_factory(staff_ctx=ctx).patch(PATH, json={"display_name": "Alpha Changed"})
    assert res.status_code == 200, res.text
    assert _reload(db_session, own.id).display_name == "Alpha Changed"
    assert _reload(db_session, other.id).display_name == "Beta Original"


@pytest.mark.parametrize("role_name", DENIED_ROLES)
def test_get_business_profile_is_unchanged_and_still_open_to_every_active_staff_role(
    role_name, db_session, seed_world, rbac, api_client_factory
):
    tenant = seed_world["t1"]["tenant"]
    _profile_for(db_session, tenant)
    ctx = _ctx_for(db_session, tenant, rbac[role_name])
    db_session.commit()

    res = api_client_factory(staff_ctx=ctx).get(PATH)
    assert res.status_code == 200, f"{role_name}: {res.status_code} {res.text}"
    assert res.json()["profile"]["display_name"] == "Original Name"
