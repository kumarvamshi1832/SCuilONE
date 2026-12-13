"""Regression tests for backend-frontend parity fixes."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from app.models.account import Account
from app.models.finance_portals import OwnerAgencyMandate, PropertyOwner
from app.models.permission import Permission
from app.models.property import Property
from app.models.rental import RentalAgreement, RentalPayment
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.routes import accounts as accounts_route
from app.routes import activities as activities_route
from app.routes import users as users_route


def _ensure_owner_permissions(db_session, names: list[str]) -> None:
    role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    if not role:
        role = Role(id=uuid.uuid4(), name="Tenant Owner")
        db_session.add(role)
        db_session.flush()
    for name in names:
        perm = db_session.query(Permission).filter(Permission.name == name).first()
        if not perm:
            perm = Permission(id=uuid.uuid4(), name=name, description=name)
            db_session.add(perm)
            db_session.flush()
        exists = (
            db_session.query(RolePermission)
            .filter(RolePermission.role_id == role.id, RolePermission.permission_id == perm.id)
            .first()
        )
        if not exists:
            db_session.add(RolePermission(role_id=role.id, permission_id=perm.id))
    db_session.commit()


def _with_extra_db_overrides(client, db_session):
    def _override():
        yield db_session

    for mod in (activities_route, accounts_route, users_route):
        if hasattr(mod, "get_db"):
            client._overrides[mod.get_db] = _override
    return client


def test_activity_update_non_task_and_clear_nullable_fields(db_session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    _ensure_owner_permissions(
        db_session,
        ["activity.create", "activity.view", "activity.update"],
    )
    client = _with_extra_db_overrides(api_client_factory(staff_ctx=t1["staff_ctx"]), db_session)

    res = client.post(
        "/api/v1/activities/",
        json={
            "title": "Intro Call",
            "description": "Initial notes",
            "activity_type": "Call",
            "status": "Pending",
            "priority": "Medium",
        },
    )
    assert res.status_code == 201, res.text
    activity_id = res.json()["id"]

    # Updating a non-Task activity without changing status previously threw UnboundLocalError
    upd = client.put(
        f"/api/v1/activities/{activity_id}",
        json={"title": "Updated Call", "description": None},
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["title"] == "Updated Call"
    assert upd.json()["description"] is None


def test_account_detail_includes_gst_fields(db_session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    _ensure_owner_permissions(db_session, ["account.view"])
    acct = Account(
        id=uuid.uuid4(),
        tenant_id=t1["tenant"].id,
        name="GST Test Corp",
        gstin="29ABCDE1234F1Z5",
        billing_state_code="29",
        is_export_sez_zero_rated=False,
        status="Active",
        created_by=t1["staff"].id,
    )
    db_session.add(acct)
    db_session.commit()

    client = _with_extra_db_overrides(api_client_factory(staff_ctx=t1["staff_ctx"]), db_session)
    res = client.get(f"/api/v1/accounts/{acct.id}")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["gstin"] == "29ABCDE1234F1Z5"
    assert body["billing_state_code"] == "29"
    assert body["is_export_sez_zero_rated"] is False


def test_roles_catalog_and_site_visit_sort(db_session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    _ensure_owner_permissions(
        db_session,
        ["user.view", "user.create", "site_visit.view"],
    )
    client = _with_extra_db_overrides(api_client_factory(staff_ctx=t1["staff_ctx"]), db_session)

    cat = client.get("/api/v1/users/roles/catalog")
    assert cat.status_code == 200, cat.text
    entries = cat.json()
    assert any(e["name"] == "Tenant Owner" and e["assignable"] is True for e in entries)

    sv = client.get("/api/v1/site-visits/", params={"sort": "newest"})
    assert sv.status_code == 200, sv.text


def test_owner_payout_auto_rent_lookup_without_rent_collected(db_session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    client = _with_extra_db_overrides(api_client_factory(staff_ctx=t1["staff_ctx"]), db_session)

    prop = Property(
        id=uuid.uuid4(),
        tenant_id=t1["tenant"].id,
        name="Rental Unit 101",
        property_type="Apartment",
        listing_type="Rent",
        address="Road 1",
        city="Hyderabad",
        state="Telangana",
        country="India",
        price=Decimal("25000.00"),
        currency="INR",
        status="Available",
        created_by=t1["staff"].id,
    )
    owner = PropertyOwner(
        id=uuid.uuid4(),
        tenant_id=t1["tenant"].id,
        full_name="Owner One",
        email=f"owner.{uuid.uuid4().hex[:6]}@example.com",
    )
    db_session.add_all([prop, owner])
    db_session.flush()

    mandate = OwnerAgencyMandate(
        id=uuid.uuid4(),
        tenant_id=t1["tenant"].id,
        owner_id=owner.id,
        property_id=prop.id,
        management_fee_type="percentage",
        management_fee_value=Decimal("10.00"),
        collection_authority="authorized_collection",
        status="Active",
    )
    agreement = RentalAgreement(
        id=uuid.uuid4(),
        tenant_id=t1["tenant"].id,
        property_id=prop.id,
        agreement_type="Rent",
        customer_name="Tenant A",
        rent_amount=Decimal("25000.00"),
        deposit_amount=Decimal("50000.00"),
        agreement_start=date.today(),
        status="Active",
    )
    db_session.add_all([mandate, agreement])
    db_session.flush()

    payment = RentalPayment(
        id=uuid.uuid4(),
        tenant_id=t1["tenant"].id,
        agreement_id=agreement.id,
        payment_type="Rent",
        amount=Decimal("25000.00"),
        payment_method="Bank Transfer",
        transaction_reference="TXN-VERIFIED-1",
        payment_date=date.today(),
        status="Verified",
    )
    db_session.add(payment)
    db_session.commit()

    payout_res = client.post(
        "/api/v1/owner-payouts",
        json={
            "mandate_id": str(mandate.id),
            "rental_agreement_id": str(agreement.id),
        },
    )
    assert payout_res.status_code == 201, payout_res.text
    assert Decimal(payout_res.json()["rent_collected"]) == Decimal("25000.00")
    assert Decimal(payout_res.json()["management_fee"]) == Decimal("2500.00")
    assert Decimal(payout_res.json()["net_owner_payout"]) == Decimal("22500.00")
