"""Tenant role assignment: only the seven tenant roles are offered and assignable, within the actor's authority.

Roles/permissions are built from the real seed definitions, plus platform / industry-team roles and an unrelated
legacy role in the same `roles` table, which is exactly how production looks.
"""
from __future__ import annotations

import uuid

import pytest

from app.core.tenant_roles import TENANT_ROLE_NAMES
from app.database.seed_permissions import permissions as SEED_PERMISSIONS
from app.database.seed_role_permissions import role_permissions as SEED_ROLE_PERMISSIONS
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole
from app.routes import users as users_route

EXPECTED_ROLES = [
    "Tenant Owner", "Tenant Admin", "Manager", "Sales User", "Operations User", "Support User", "Read-only / Auditor",
]
EXTRA_ROLES = ["Platform Super Admin", "Platform Admin", "Team Admin", "Industry Sales", "Audit", "Sales Agent"]


def _seed(db) -> dict[str, Role]:
    perms = {p.name: p for p in db.query(Permission).all()}
    for name, description in SEED_PERMISSIONS:
        if name not in perms:
            perms[name] = Permission(id=uuid.uuid4(), name=name, description=description)
            db.add(perms[name])
    db.flush()
    roles = {r.name: r for r in db.query(Role).all()}
    for name in [*SEED_ROLE_PERMISSIONS, *EXTRA_ROLES]:
        if name not in roles:
            roles[name] = Role(id=uuid.uuid4(), name=name)
            db.add(roles[name])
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


def _make_user(db, tenant: Tenant, role: Role, *, status: str = "Active") -> User:
    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name=f"{role.name} Person",
        email=f"{uuid.uuid4().hex[:10]}@roles.example.com",
        password="hashed_password_placeholder",
        status=status,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    db.flush()
    return user


def _ctx(user: User) -> dict:
    return {"tenant_id": str(user.tenant_id), "user_id": str(user.id), "email": user.email}


@pytest.fixture()
def world(db_session, seed_world, api_client_factory, monkeypatch):
    async def _no_email(**_kwargs):
        return None

    monkeypatch.setattr(users_route, "send_user_invitation_email", _no_email)
    roles = _seed(db_session)
    tenant = seed_world["t1"]["tenant"]
    other_tenant = seed_world["t2"]["tenant"]

    def client_for(role_name: str, in_tenant: Tenant = tenant):
        actor = _make_user(db_session, in_tenant, roles[role_name])
        db_session.commit()
        client = api_client_factory(staff_ctx=_ctx(actor))

        def _override_db():
            yield db_session

        client._overrides[users_route.get_db] = _override_db
        return client

    return {"roles": roles, "tenant": tenant, "other_tenant": other_tenant, "client_for": client_for, "db": db_session}


def _invite(client, role: str):
    return client.post(
        "/api/v1/users/",
        json={"full_name": "New Person", "email": f"{uuid.uuid4().hex[:10]}@invitee.example.com", "role": role},
    )


def test_roles_endpoint_returns_exactly_the_seven_tenant_roles(world):
    assert tuple(EXPECTED_ROLES) == TENANT_ROLE_NAMES
    res = world["client_for"]("Tenant Owner").get("/api/v1/users/roles")
    assert res.status_code == 200
    assert res.json() == EXPECTED_ROLES
    # The other roles still exist in the table - they are only never offered.
    names = {r.name for r in world["db"].query(Role).all()}
    assert set(EXTRA_ROLES) <= names


def test_catalog_uses_the_existing_permission_mappings_and_marks_assignable_roles(world):
    owner_view = world["client_for"]("Tenant Owner").get("/api/v1/users/roles/catalog").json()
    assert [r["name"] for r in owner_view] == EXPECTED_ROLES
    db = world["db"]
    for entry in owner_view:
        stored = {
            name
            for (name,) in db.query(Permission.name)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(Role, Role.id == RolePermission.role_id)
            .filter(Role.name == entry["name"])
            .all()
        }
        returned = {p["name"] for p in entry["permissions"]}
        assert returned == stored, f"{entry['name']}: catalog must equal the stored role-permission mapping"
        assert set(SEED_ROLE_PERMISSIONS[entry["name"]]) <= returned
        assert entry["permission_count"] == len(stored)
        assert entry["assignable"] is True

    admin_view = {r["name"]: r for r in world["client_for"]("Tenant Admin").get("/api/v1/users/roles/catalog").json()}
    assert admin_view["Tenant Owner"]["assignable"] is False
    assert all(r["assignable"] for name, r in admin_view.items() if name != "Tenant Owner")

    manager_view = world["client_for"]("Manager").get("/api/v1/users/roles/catalog").json()
    assert [r["name"] for r in manager_view] == EXPECTED_ROLES
    assert not any(r["assignable"] for r in manager_view)


@pytest.mark.parametrize("role_name", EXPECTED_ROLES)
def test_tenant_owner_can_create_every_tenant_role(world, role_name):
    res = _invite(world["client_for"]("Tenant Owner"), role_name)
    assert res.status_code == 201, res.text
    assert res.json()["user"]["role"] == role_name


@pytest.mark.parametrize("role_name", [r for r in EXPECTED_ROLES if r != "Tenant Owner"])
def test_tenant_admin_can_create_every_role_except_owner(world, role_name):
    res = _invite(world["client_for"]("Tenant Admin"), role_name)
    assert res.status_code == 201, res.text
    assert res.json()["user"]["role"] == role_name


def test_tenant_admin_cannot_create_a_tenant_owner(world):
    res = _invite(world["client_for"]("Tenant Admin"), "Tenant Owner")
    assert res.status_code == 403
    assert not world["db"].query(User).filter(User.email.like("%@invitee.example.com")).count()


@pytest.mark.parametrize("role_name", ["Platform Super Admin", "Platform Admin", "Team Admin", "Industry Sales", "Audit"])
def test_platform_and_industry_roles_are_rejected_for_everyone(world, role_name):
    for actor in ("Tenant Owner", "Tenant Admin"):
        assert _invite(world["client_for"](actor), role_name).status_code in (400, 403)


@pytest.mark.parametrize("role_name", ["Sales Agent", "Customer", "Agency Admin", "Owner", "Admin"])
def test_roles_outside_the_seven_are_rejected_even_if_they_exist_in_the_table(world, role_name):
    if role_name not in world["roles"]:
        world["db"].add(Role(id=uuid.uuid4(), name=role_name))
        world["db"].commit()
    res = _invite(world["client_for"]("Tenant Owner"), role_name)
    assert res.status_code == 400
    assert not world["db"].query(User).filter(User.email.like("%@invitee.example.com")).count()


@pytest.mark.parametrize("actor", ["Manager", "Sales User", "Operations User", "Support User", "Read-only / Auditor"])
def test_non_admin_roles_cannot_create_users(world, actor):
    res = _invite(world["client_for"](actor), "Read-only / Auditor")
    assert res.status_code == 403
    assert not world["db"].query(User).filter(User.email.like("%@invitee.example.com")).count()


def test_tenant_admin_cannot_promote_a_user_to_tenant_owner(world):
    target = _make_user(world["db"], world["tenant"], world["roles"]["Manager"])
    world["db"].commit()
    res = world["client_for"]("Tenant Admin").put(
        f"/api/v1/users/{target.id}", json={"role": "Tenant Owner", "status": "Inactive"}
    )
    assert res.status_code == 403
    assert world["db"].query(UserRole).filter(UserRole.user_id == target.id).one().role_id == world["roles"]["Manager"].id


def test_tenant_admin_cannot_demote_a_tenant_owner(world):
    target = _make_user(world["db"], world["tenant"], world["roles"]["Tenant Owner"])
    world["db"].commit()
    res = world["client_for"]("Tenant Admin").put(
        f"/api/v1/users/{target.id}", json={"role": "Read-only / Auditor", "status": "Inactive"}
    )
    assert res.status_code == 403
    assert world["db"].query(UserRole).filter(UserRole.user_id == target.id).one().role_id == world["roles"]["Tenant Owner"].id


def test_tenant_owner_can_change_roles_including_owner(world):
    target = _make_user(world["db"], world["tenant"], world["roles"]["Manager"])
    world["db"].commit()
    client = world["client_for"]("Tenant Owner")
    res = client.put(f"/api/v1/users/{target.id}", json={"role": "Tenant Owner", "status": "Inactive"})
    assert res.status_code == 200, res.text
    assert res.json()["role"] == "Tenant Owner"


def test_tenant_admin_can_change_between_non_owner_roles(world):
    target = _make_user(world["db"], world["tenant"], world["roles"]["Sales User"])
    world["db"].commit()
    res = world["client_for"]("Tenant Admin").put(
        f"/api/v1/users/{target.id}", json={"role": "Support User", "status": "Inactive"}
    )
    assert res.status_code == 200, res.text
    assert res.json()["role"] == "Support User"


def test_update_cannot_assign_a_role_outside_the_seven(world):
    target = _make_user(world["db"], world["tenant"], world["roles"]["Manager"])
    world["db"].commit()
    res = world["client_for"]("Tenant Owner").put(
        f"/api/v1/users/{target.id}", json={"role": "Sales Agent", "status": "Inactive"}
    )
    assert res.status_code == 400


def test_existing_user_with_a_legacy_role_keeps_it_when_only_status_changes(world):
    target = _make_user(world["db"], world["tenant"], world["roles"]["Sales Agent"])
    world["db"].commit()
    res = world["client_for"]("Tenant Admin").put(
        f"/api/v1/users/{target.id}", json={"role": "Sales Agent", "status": "Inactive"}
    )
    assert res.status_code == 200, res.text
    assert res.json()["role"] == "Sales Agent"


def test_tenant_isolation_is_unchanged_for_role_updates(world):
    foreign = _make_user(world["db"], world["other_tenant"], world["roles"]["Manager"])
    world["db"].commit()
    res = world["client_for"]("Tenant Owner").put(
        f"/api/v1/users/{foreign.id}", json={"role": "Support User", "status": "Inactive"}
    )
    assert res.status_code == 404
    assert world["db"].query(UserRole).filter(UserRole.user_id == foreign.id).one().role_id == world["roles"]["Manager"].id
