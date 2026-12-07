"""Company-side role/permission enforcement for agency collaboration, commissions and owner finance.

Roles and permissions are built from the REAL seed definitions (app.database.seed_permissions /
seed_role_permissions), so each role is exercised with the permissions it is actually assigned in production - e.g. a
Sales User legitimately holds booking.update, site_visit.update, buyer_requirement.update and support_ticket.create,
but not booking.payment.verify or any of the new contractual/financial permissions.

Allowed means "authorization passed" (anything except 401/403: the handler then answers 404/422/201 because the
request references random ids). Denied means exactly HTTP 403.
"""
from __future__ import annotations

import uuid

import pytest

from app.database.seed_permissions import permissions as SEED_PERMISSIONS
from app.database.seed_role_permissions import role_permissions as SEED_ROLE_PERMISSIONS
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole

ROLES = list(SEED_ROLE_PERMISSIONS.keys())
assert {
    "Tenant Owner", "Tenant Admin", "Manager", "Sales User", "Operations User", "Support User", "Read-only / Auditor",
} <= set(ROLES)

# route key -> permission that must guard it
ROUTE_PERMISSION = {
    "site_visit_decision": "site_visit.update",
    "site_visit_feedback": "site_visit.update",
    "offer_decision": "buyer_requirement.update",
    "booking_decision": "booking.update",
    "booking_confirm": "booking.update",
    "payment_verify": "booking.payment.verify",
    "after_sales": "support_ticket.create",
    "conn_invite": "agency_connection.manage",
    "conn_counterpropose": "agency_connection.manage",
    "conn_sign": "agency_connection.manage",
    "conn_activate": "agency_connection.manage",
    "conn_suspend": "agency_connection.manage",
    "conn_resume": "agency_connection.manage",
    "conn_terminate": "agency_connection.manage",
    "conn_reject": "agency_connection.manage",
    "conn_property_access": "agency_connection.manage",
    "commission_create": "agency_commission.manage",
    "commission_action": "agency_commission.manage",
    "owner_create": "owner.manage",
    "mandate_create": "owner_mandate.manage",
    "payout_create": "owner_payout.manage",
    "payout_mark_paid": "owner_payout.manage",
}

GROUPS = {
    "site_visit.update": {"site_visit_decision", "site_visit_feedback"},
    "buyer_requirement.update": {"offer_decision"},
    "booking.update": {"booking_decision", "booking_confirm"},
    "booking.payment.verify": {"payment_verify"},
    "support_ticket.create": {"after_sales"},
    "agency_connection.manage": {k for k, v in ROUTE_PERMISSION.items() if v == "agency_connection.manage"},
    "agency_commission.manage": {"commission_create", "commission_action"},
    "owner.manage": {"owner_create"},
    "owner_mandate.manage": {"mandate_create"},
    "owner_payout.manage": {"payout_create", "payout_mark_paid"},
}
assert set().union(*GROUPS.values()) == set(ROUTE_PERMISSION)

_OPERATIONAL = ["site_visit.update", "buyer_requirement.update", "booking.update", "booking.payment.verify", "support_ticket.create"]
_SENSITIVE = [
    "agency_connection.manage", "agency_commission.manage", "owner.manage", "owner_mandate.manage", "owner_payout.manage",
]
# Hand-written expectation derived from the approved design (cross-checked against the seed data below).
EXPECTED_GROUPS = {
    "Tenant Owner": _OPERATIONAL + _SENSITIVE,
    "Tenant Admin": _OPERATIONAL + _SENSITIVE,
    "Manager": _OPERATIONAL,
    "Sales User": ["site_visit.update", "buyer_requirement.update", "booking.update", "support_ticket.create"],
    "Operations User": ["booking.update", "booking.payment.verify", "support_ticket.create"],
    "Support User": ["support_ticket.create"],
    "Read-only / Auditor": [],
}


def _routes() -> dict[str, tuple[str, str, dict | None]]:
    """Fresh ids per call. Bodies are valid where practical; denied calls are rejected before body validation."""
    rid = lambda: str(uuid.uuid4())  # noqa: E731
    return {
        "site_visit_decision": ("POST", f"/api/v1/company/site-visits/{rid()}/decision", {"decision": "Approve"}),
        "site_visit_feedback": ("POST", f"/api/v1/company/site-visits/{rid()}/feedback", {"feedback": "Visit went well overall."}),
        "offer_decision": ("POST", f"/api/v1/company/offers/{rid()}/decision", {"decision": "Accept", "response_notes": "Accepted."}),
        "booking_decision": (
            "POST", f"/api/v1/company/agency-booking-requests/{rid()}/decision",
            {"decision": "Approve", "agreed_price": "8300000.00", "booking_amount": "500000.00", "hold_hours": 48,
             "agreement_text": "Standard Sale Agreement Terms for the unit."},
        ),
        "booking_confirm": ("POST", f"/api/v1/company/agency-booking-requests/{rid()}/confirm", None),
        "payment_verify": ("POST", f"/api/v1/company/payments/{rid()}/verify", {"decision": "Verify", "notes": "Credited."}),
        "after_sales": (
            "POST", "/api/v1/company/after-sales/support-requests",
            {"booking_id": rid(), "issue_type": "property_defect", "subject": "Kitchen faucet leak",
             "description": "Minor water drip observed in the utility sink.", "priority": "High"},
        ),
        "conn_invite": (
            "POST", "/api/v1/company/agencies/invitations",
            {"agency_name": "Authz Realty", "contact_name": "Auth Z", "email": f"authz.{uuid.uuid4().hex[:8]}@agency-authz.com",
             "phone": f"+9198{uuid.uuid4().int % 10**8:08d}", "can_sale": True, "sharing_scope": "all_eligible"},
        ),
        "conn_counterpropose": ("POST", f"/api/v1/company/agency-connections/{rid()}/counterpropose", {}),
        "conn_sign": ("POST", f"/api/v1/company/agency-connections/{rid()}/sign", {"signature_name": "Director", "accepted_terms": True}),
        "conn_activate": ("POST", f"/api/v1/company/agency-connections/{rid()}/activate", None),
        "conn_suspend": ("POST", f"/api/v1/company/agency-connections/{rid()}/suspend", {"reason": "Compliance review in progress."}),
        "conn_resume": ("POST", f"/api/v1/company/agency-connections/{rid()}/resume", {"reason": "Review completed."}),
        "conn_terminate": ("POST", f"/api/v1/company/agency-connections/{rid()}/terminate", {"reason": "Contract ended."}),
        "conn_reject": ("POST", f"/api/v1/company/agency-connections/{rid()}/reject", {"reason": "Terms not acceptable."}),
        "conn_property_access": ("PUT", f"/api/v1/company/agency-connections/{rid()}/property-access", {}),
        "commission_create": ("POST", "/api/v1/company/commissions", {"connection_id": rid(), "transaction_type": "Sale", "transaction_value": "100000.00"}),
        "commission_action": ("POST", f"/api/v1/company/commissions/{rid()}/action", {"action": "Approve"}),
        "owner_create": (
            "POST", "/api/v1/property-owners",
            {"full_name": "Authz Owner", "email": f"owner.{uuid.uuid4().hex[:8]}@landlord-authz.com"},
        ),
        "mandate_create": ("POST", "/api/v1/owner-mandates", {"owner_id": rid(), "property_id": rid(), "management_fee_value": "8.00"}),
        "payout_create": ("POST", "/api/v1/owner-payouts", {"mandate_id": rid(), "rental_agreement_id": rid()}),
        "payout_mark_paid": ("POST", f"/api/v1/owner-payouts/{rid()}/mark-paid", {"bank_transfer_reference": "IMPS-AUTHZ-0001"}),
    }


def _seed_real_rbac(db) -> dict[str, Role]:
    """Create every seeded permission and role, and link them exactly as seed_role_permissions defines."""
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


def _user_ctx(db, tenant: Tenant, role: Role) -> dict:
    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name=f"{role.name} User",
        email=f"{uuid.uuid4().hex[:10]}@authz.example.com",
        password="hashed_password_placeholder",
        status="Active",
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    db.flush()
    return {"tenant_id": str(tenant.id), "user_id": str(user.id), "email": user.email, "roles": [role.name]}


def _is_allowed(status_code: int) -> bool:
    return status_code not in (401, 403)


def test_expected_matrix_matches_the_real_seed_data():
    """Guards the test's own expectations against drift in seed_role_permissions."""
    for role, groups in EXPECTED_GROUPS.items():
        seeded = set(SEED_ROLE_PERMISSIONS[role])
        for perm in _OPERATIONAL + _SENSITIVE:
            assert (perm in seeded) == (perm in groups), f"{role}: seed/expectation mismatch for {perm}"


@pytest.mark.parametrize("role_name", ROLES)
def test_each_seeded_role_gets_exactly_the_access_its_permissions_grant(
    role_name, db_session, seed_world, api_client_factory
):
    roles = _seed_real_rbac(db_session)
    ctx = _user_ctx(db_session, seed_world["t1"]["tenant"], roles[role_name])
    db_session.commit()
    client = api_client_factory(staff_ctx=ctx)

    permitted = set(EXPECTED_GROUPS[role_name])
    failures = []
    for key, (method, path, body) in _routes().items():
        kwargs = {"json": body} if body is not None else {}
        res = client.request(method, path, **kwargs)
        should_pass = ROUTE_PERMISSION[key] in permitted
        if should_pass and not _is_allowed(res.status_code):
            failures.append(f"{role_name} should be ALLOWED on {key} but got {res.status_code}: {res.text[:120]}")
        if not should_pass and res.status_code != 403:
            failures.append(f"{role_name} should be DENIED (403) on {key} but got {res.status_code}")
    assert not failures, "\n".join(failures)


def test_sales_user_keeps_its_real_operational_access_and_is_denied_money_and_contracts(
    db_session, seed_world, api_client_factory
):
    """A Sales User is not a no-permission user: it must still work the booking/visit/offer flow."""
    roles = _seed_real_rbac(db_session)
    ctx = _user_ctx(db_session, seed_world["t1"]["tenant"], roles["Sales User"])
    db_session.commit()
    client = api_client_factory(staff_ctx=ctx)
    routes = _routes()

    for key in ("site_visit_decision", "site_visit_feedback", "offer_decision", "booking_decision", "booking_confirm", "after_sales"):
        method, path, body = routes[key]
        res = client.request(method, path, **({"json": body} if body is not None else {}))
        assert res.status_code == 404, f"Sales User must pass authorization on {key} and reach the handler (404), got {res.status_code}"

    for key in ("payment_verify", "conn_activate", "conn_terminate", "commission_action", "owner_create", "mandate_create", "payout_create", "payout_mark_paid"):
        method, path, body = routes[key]
        res = client.request(method, path, **({"json": body} if body is not None else {}))
        assert res.status_code == 403, f"Sales User must be denied {key}, got {res.status_code}"


def test_zero_permission_user_is_denied_everywhere(db_session, seed_world, api_client_factory):
    """The conftest 'Sales Agent' role has no permissions at all."""
    ctx = seed_world["t1"]["agent_ctx"]
    client = api_client_factory(staff_ctx=ctx)
    for key, (method, path, body) in _routes().items():
        res = client.request(method, path, **({"json": body} if body is not None else {}))
        assert res.status_code == 403, f"{key} returned {res.status_code} for a user with no permissions"


def test_tenant_owner_keeps_full_access(db_session, seed_world, api_client_factory):
    client = api_client_factory(staff_ctx=seed_world["t1"]["staff_ctx"])
    for key, (method, path, body) in _routes().items():
        res = client.request(method, path, **({"json": body} if body is not None else {}))
        assert _is_allowed(res.status_code), f"Tenant Owner lost access to {key}: {res.status_code} {res.text[:120]}"


def test_non_real_estate_tenant_is_rejected_even_with_every_permission(db_session, seed_world, api_client_factory):
    roles = _seed_real_rbac(db_session)
    tenant = Tenant(id=uuid.uuid4(), name="Not A Realtor Ltd", industry="Real Estate", business_type=None, status="Active")
    db_session.add(tenant)
    db_session.flush()
    ctx = _user_ctx(db_session, tenant, roles["Tenant Owner"])
    db_session.commit()
    client = api_client_factory(staff_ctx=ctx)

    for key in ("owner_create", "mandate_create", "payout_create", "payout_mark_paid", "commission_create", "conn_activate", "booking_decision"):
        method, path, body = _routes()[key]
        res = client.request(method, path, **({"json": body} if body is not None else {}))
        assert res.status_code == 403, f"{key} must be rejected for a non-real-estate tenant, got {res.status_code}"


def test_paid_agency_tenant_keeps_owner_finance_access_but_not_company_only_routes(
    db_session, seed_world, api_client_factory
):
    roles = _seed_real_rbac(db_session)
    agency_tenant = Tenant(
        id=uuid.uuid4(), name="Paid Agency Realty", industry="Real Estate", business_type="real_estate_agency", status="Active"
    )
    db_session.add(agency_tenant)
    db_session.flush()
    ctx = _user_ctx(db_session, agency_tenant, roles["Tenant Owner"])
    db_session.commit()
    client = api_client_factory(staff_ctx=ctx)
    routes = _routes()

    # Owner finance is open to paid agencies (this was the legitimate workflow the guard must not break).
    method, path, body = routes["owner_create"]
    res = client.request(method, path, json=body)
    assert res.status_code == 201, res.text
    for key in ("mandate_create", "payout_create", "payout_mark_paid"):
        method, path, body = routes[key]
        res = client.request(method, path, json=body)
        assert res.status_code == 404, f"{key}: paid agency should reach the handler (404 for random ids), got {res.status_code}"

    # Company-only collaboration routes remain company-only.
    for key in ("conn_activate", "commission_create", "booking_decision"):
        method, path, body = routes[key]
        res = client.request(method, path, **({"json": body} if body is not None else {}))
        assert res.status_code == 403, f"{key} must stay restricted to Real Estate Company tenants, got {res.status_code}"
