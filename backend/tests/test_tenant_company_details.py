"""Company Details: owner/admin-only edit of the caller's own tenant, scoped by the token."""
from __future__ import annotations


def _ctx(world, role):
    ctx = dict(world["staff_ctx"])
    ctx["role"] = role
    ctx["roles"] = [role]
    return ctx


def test_company_details_defaults_to_empty_location(seed_world, api_client_factory):
    t1 = seed_world["t1"]
    client = api_client_factory(staff_ctx=_ctx(t1, "Tenant Owner"))
    res = client.get("/api/v1/tenant/company")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["id"] == str(t1["tenant"].id)
    assert body["name"] == t1["tenant"].name
    assert body["city"] is None and body["state"] is None
    assert body["country"] is None and body["address"] is None


def test_owner_and_admin_can_update_own_company(seed_world, api_client_factory):
    t1 = seed_world["t1"]
    payload = {
        "name": "  Mystore  ",
        "city": " Hyderabad ",
        "state": "Telangana",
        "country": "India",
        "address": " Road No. 1, Banjara Hills ",
    }
    for role in ("Tenant Owner", "Tenant Admin"):
        client = api_client_factory(staff_ctx=_ctx(t1, role))
        res = client.put("/api/v1/tenant/company", json=payload)
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["name"] == "Mystore"
        assert body["city"] == "Hyderabad"
        assert body["address"] == "Road No. 1, Banjara Hills"
        again = client.get("/api/v1/tenant/company").json()
        assert again["state"] == "Telangana" and again["country"] == "India"


def test_optional_fields_can_be_cleared_and_name_is_required(seed_world, api_client_factory):
    t1 = seed_world["t1"]
    client = api_client_factory(staff_ctx=_ctx(t1, "Tenant Owner"))
    assert client.put("/api/v1/tenant/company", json={"name": "Alpha Realty", "city": "Pune"}).status_code == 200
    cleared = client.put("/api/v1/tenant/company", json={"name": "Alpha Realty", "city": "   ", "country": ""})
    assert cleared.status_code == 200
    assert cleared.json()["city"] is None and cleared.json()["country"] is None

    for bad in ({"name": ""}, {"name": "   "}, {"city": "Pune"}):
        assert client.put("/api/v1/tenant/company", json=bad).status_code == 422


def test_other_roles_cannot_update_company(seed_world, api_client_factory):
    t1 = seed_world["t1"]
    for role in ("Sales User", "Manager", "Read-only / Auditor"):
        client = api_client_factory(staff_ctx=_ctx(t1, role))
        res = client.put("/api/v1/tenant/company", json={"name": "Hacked Name", "city": "X"})
        assert res.status_code == 403, role
        assert client.get("/api/v1/tenant/company").json()["name"] == t1["tenant"].name


def test_update_only_touches_the_token_tenant_and_ignores_body_tenant_id(seed_world, api_client_factory):
    t1, t2 = seed_world["t1"], seed_world["t2"]
    client = api_client_factory(staff_ctx=_ctx(t1, "Tenant Owner"))
    res = client.put(
        "/api/v1/tenant/company",
        json={"name": "Alpha Renamed", "city": "Delhi", "tenant_id": str(t2["tenant"].id), "id": str(t2["tenant"].id)},
    )
    assert res.status_code == 200, res.text
    assert res.json()["id"] == str(t1["tenant"].id)

    other = api_client_factory(staff_ctx=_ctx(t2, "Tenant Owner")).get("/api/v1/tenant/company").json()
    assert other["name"] == t2["tenant"].name
    assert other["city"] is None


def test_company_name_must_be_unique_across_tenants(seed_world, api_client_factory):
    t1, t2 = seed_world["t1"], seed_world["t2"]
    client = api_client_factory(staff_ctx=_ctx(t1, "Tenant Owner"))
    res = client.put("/api/v1/tenant/company", json={"name": t2["tenant"].name.upper()})
    assert res.status_code == 409
