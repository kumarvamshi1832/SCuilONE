"""End-to-end tests for Tenant Dashboard -> Customer Portal -> Invite Contacts mapping."""
from __future__ import annotations

import re
import uuid
from urllib.parse import unquote

import pytest

from app.core.rate_limiter import limiter
from tests.test_agency_buyer_contact_portal_flow import _grant


@pytest.fixture(autouse=True)
def _isolated_limiter():
    limiter.reset()
    yield
    limiter.reset()


def _with_crm_db(client, db_session):
    from app.routes import accounts as accounts_route
    from app.routes import contacts as contacts_route

    def _override_db():
        yield db_session

    client._overrides[contacts_route.get_db] = _override_db
    client._overrides[accounts_route.get_db] = _override_db
    return client


def _extract_invite_token(email_message) -> str:
    match = re.search(r"token=([^&\s]+)", email_message.get_content())
    assert match, f"Activation token missing in email: {email_message.get_content()}"
    return unquote(match.group(1))


def test_complete_invite_contacts_mapping_and_activation_workflow(
    db_session, seed_world, api_client_factory
):
    from app.models.account import Account
    from app.models.contact import Contact
    from app.models.customer_portal import CustomerPortalUser
    from app.services import email_service

    t1, t2 = seed_world["t1"], seed_world["t2"]
    _grant(
        db_session,
        "contact.view",
        "contact.create",
        "contact.update",
        "account.view",
        "account.create",
        "customer_portal.invite",
        "customer_portal.manage",
    )

    owner1 = _with_crm_db(api_client_factory(staff_ctx=t1["staff_ctx"]), db_session)
    owner2 = _with_crm_db(api_client_factory(staff_ctx=t2["staff_ctx"]), db_session)
    anon = api_client_factory()

    # Create contacts covering: linked Account, NO Account, missing optional fields, no email, invalid
    c_no_account_r = owner1.post(
        "/api/v1/contacts/",
        json={
            "full_name": "Meera NoAccount",
            "email": "  Meera.Map@Example.COM ",
            "source": "Agency Collaboration",
        },
    )
    assert c_no_account_r.status_code == 201, c_no_account_r.text
    c_no_account = c_no_account_r.json()
    assert c_no_account["account_id"] is None

    c_linked_r = owner1.post(
        "/api/v1/contacts/",
        json={
            "full_name": "Arjun Linked",
            "email": "arjun.map@example.com",
            "account_id": str(t1["account"].id),
            "company": "Mismatched Text Co",
        },
    )
    assert c_linked_r.status_code == 201, c_linked_r.text
    c_linked = c_linked_r.json()

    c_second_linked_r = owner1.post(
        "/api/v1/contacts/",
        json={
            "full_name": "Kavya Second",
            "email": "kavya.map@example.com",
            "account_id": str(t1["account"].id),
        },
    )
    assert c_second_linked_r.status_code == 201, c_second_linked_r.text
    c_second_linked = c_second_linked_r.json()

    c_no_email_r = owner1.post(
        "/api/v1/contacts/",
        json={"full_name": "NoEmail Contact", "account_id": str(t1["account"].id)},
    )
    assert c_no_email_r.status_code == 201, c_no_email_r.text
    c_no_email = c_no_email_r.json()

    # Contact in tenant 2 with same email as c_linked to test cross-tenant isolation
    t2_same_email_r = owner2.post(
        "/api/v1/contacts/",
        json={
            "full_name": "Arjun BetaTenant",
            "email": "arjun.map@example.com",
            "account_id": str(t2["account"].id),
        },
    )
    assert t2_same_email_r.status_code == 201, t2_same_email_r.text
    t2_same_email = t2_same_email_r.json()

    # Verify tenant 1 sees all its contacts (including no-account & missing optional fields) and ZERO tenant 2 contacts
    list_res = owner1.get("/api/v1/contacts/")
    assert list_res.status_code == 200
    t1_contact_ids = {c["id"] for c in list_res.json()}
    assert {c_no_account["id"], c_linked["id"], c_second_linked["id"], c_no_email["id"]}.issubset(t1_contact_ids)
    assert t2_same_email["id"] not in t1_contact_ids

    # Missing email contact must be rejected cleanly
    err_no_email = owner1.post(
        "/api/v1/customer-portal/invitations",
        json={"contact_id": c_no_email["id"], "create_account_if_missing": True},
    )
    assert err_no_email.status_code == 400

    # Invalid contact ID & cross-tenant contact ID rejected cleanly
    assert owner1.post(
        "/api/v1/customer-portal/invitations",
        json={"contact_id": str(uuid.uuid4()), "create_account_if_missing": True},
    ).status_code == 404
    assert owner1.post(
        "/api/v1/customer-portal/invitations",
        json={"contact_id": t2_same_email["id"], "create_account_if_missing": True},
    ).status_code == 404

    # Single contact invite WITHOUT existing account (create_account_if_missing=True creates isolated individual Account)
    sent_emails: list = []
    email_service.set_email_sender_hook(sent_emails.append)
    try:
        inv1 = owner1.post(
            "/api/v1/customer-portal/invitations",
            json={"contact_id": c_no_account["id"], "create_account_if_missing": True},
        )
        assert inv1.status_code == 201, inv1.text
        inv1_data = inv1.json()
        assert inv1_data["contact_id"] == c_no_account["id"]
        assert inv1_data["email"] == "meera.map@example.com"
        assert inv1_data["account_id"] != str(t1["account"].id)
        assert inv1_data["status"] == "Invited"

        # Multiple contacts under the same Account get distinct portal_user_id & contact_id
        inv2 = owner1.post(
            "/api/v1/customer-portal/invitations",
            json={"contact_id": c_linked["id"]},
        )
        inv3 = owner1.post(
            "/api/v1/customer-portal/invitations",
            json={"contact_id": c_second_linked["id"]},
        )
        assert inv2.status_code == 201 and inv3.status_code == 201
        assert inv2.json()["contact_id"] == c_linked["id"]
        assert inv3.json()["contact_id"] == c_second_linked["id"]
        assert inv2.json()["portal_user_id"] != inv3.json()["portal_user_id"]
        assert inv2.json()["account_id"] == str(t1["account"].id)
        assert inv3.json()["account_id"] == str(t1["account"].id)

        # Cross-tenant same email succeeds for tenant 2 independently
        inv_t2 = owner2.post(
            "/api/v1/customer-portal/invitations",
            json={"contact_id": t2_same_email["id"]},
        )
        assert inv_t2.status_code == 201, inv_t2.text
    finally:
        email_service.set_email_sender_hook(None)

    assert len(sent_emails) == 4
    tok_meera = _extract_invite_token(sent_emails[0])
    tok_arjun_t1 = _extract_invite_token(sent_emails[1])
    tok_arjun_t2 = _extract_invite_token(sent_emails[3])

    # Duplicate email on a different contact within the same tenant must return 409
    c_dup_r = owner1.post(
        "/api/v1/contacts/",
        json={
            "full_name": "Arjun Duplicate",
            "email": "ARJUN.MAP@EXAMPLE.COM",
            "account_id": str(t1["account"].id),
            "allow_duplicate": True,
        },
    )
    assert c_dup_r.status_code == 201, c_dup_r.text
    dup_inv = owner1.post(
        "/api/v1/customer-portal/invitations",
        json={"contact_id": c_dup_r.json()["id"]},
    )
    assert dup_inv.status_code == 409

    # Verify invitation list maps exact IDs, tenant isolation, and Account names
    portal_users_t1 = owner1.get("/api/v1/customer-portal/invitations")
    assert portal_users_t1.status_code == 200
    rows_by_contact = {r["contact_id"]: r for r in portal_users_t1.json()}
    assert t2_same_email["id"] not in rows_by_contact
    assert rows_by_contact[c_no_account["id"]]["account_id"] == inv1_data["account_id"]
    assert rows_by_contact[c_no_account["id"]]["account_name"] == "Meera NoAccount"
    assert rows_by_contact[c_linked["id"]]["account_name"] == t1["account"].name

    # Activate Meera and verify login + tenant association + duplicate active invite prevention
    act1 = anon.post(
        "/api/v1/customer-portal/auth/activate",
        json={"token": tok_meera, "password": "Meera-Secure-Pass-2026!"},
    )
    assert act1.status_code == 200, act1.text
    assert act1.json()["tenant_id"] == str(t1["tenant"].id)

    login1 = anon.post(
        "/api/v1/customer-portal/auth/login",
        json={"email": "meera.map@example.com", "password": "Meera-Secure-Pass-2026!"},
    )
    assert login1.status_code == 200, login1.text
    login1_data = login1.json()
    assert login1_data["customer"]["tenant_id"] == str(t1["tenant"].id)
    assert login1_data["customer"]["contact_id"] == c_no_account["id"]
    assert login1_data["customer"]["account_id"] == inv1_data["account_id"]

    me1 = anon.get(
        "/api/v1/customer-portal/me",
        headers={"Authorization": f"Bearer {login1_data['access_token']}"},
    )
    assert me1.status_code == 200, me1.text
    assert me1.json()["tenant"]["id"] == str(t1["tenant"].id)
    assert me1.json()["contact"]["id"] == c_no_account["id"]
    assert me1.json()["account"]["id"] == inv1_data["account_id"]

    # Already active contact cannot be re-invited or resent
    assert owner1.post(
        "/api/v1/customer-portal/invitations",
        json={"contact_id": c_no_account["id"], "create_account_if_missing": True},
    ).status_code == 409
    assert owner1.post(
        f"/api/v1/customer-portal/invitations/{inv1_data['portal_user_id']}/resend"
    ).status_code == 409

    # Multi-tenant customer with same email activates in both t1 and t2 and stays isolated per tenant
    assert anon.post(
        "/api/v1/customer-portal/auth/activate",
        json={"token": tok_arjun_t1, "password": "Arjun-Secure-Pass-2026!"},
    ).status_code == 200
    assert anon.post(
        "/api/v1/customer-portal/auth/activate",
        json={"token": tok_arjun_t2, "password": "Arjun-Beta-Pass-2026!"},
    ).status_code == 200

    login_t2 = anon.post(
        "/api/v1/customer-portal/auth/login",
        json={
            "email": "arjun.map@example.com",
            "password": "Arjun-Beta-Pass-2026!",
            "tenant_id": str(t2["tenant"].id),
        },
    )
    assert login_t2.status_code == 200, login_t2.text
    assert login_t2.json()["customer"]["tenant_id"] == str(t2["tenant"].id)
    assert login_t2.json()["customer"]["contact_id"] == t2_same_email["id"]
    me_t2 = anon.get(
        "/api/v1/customer-portal/me",
        headers={"Authorization": f"Bearer {login_t2.json()['access_token']}"},
    )
    assert me_t2.status_code == 200 and me_t2.json()["tenant"]["id"] == str(t2["tenant"].id)

    # Updating a Contact's Account & Email in CRM keeps CustomerPortalUser synced (no 403 lockout or wrong customer)
    new_acct_r = owner1.post(
        "/api/v1/accounts/",
        json={"name": "Reassigned Account Corp", "email": "reassigned@example.com"},
    )
    assert new_acct_r.status_code == 201, new_acct_r.text
    new_acct = new_acct_r.json()

    upd_r = owner1.put(
        f"/api/v1/contacts/{c_second_linked['id']}",
        json={"account_id": new_acct["id"], "email": "kavya.updated@example.com"},
    )
    assert upd_r.status_code == 200, upd_r.text

    pu_kavya = db_session.query(CustomerPortalUser).filter(
        CustomerPortalUser.contact_id == uuid.UUID(c_second_linked["id"])
    ).first()
    assert str(pu_kavya.account_id) == new_acct["id"]
    assert pu_kavya.email == "kavya.updated@example.com"

    # Invitations list shows the new Account and updated email immediately
    refreshed_rows = {
        r["contact_id"]: r for r in owner1.get("/api/v1/customer-portal/invitations").json()
    }
    assert refreshed_rows[c_second_linked["id"]]["account_id"] == new_acct["id"]
    assert refreshed_rows[c_second_linked["id"]]["account_name"] == "Reassigned Account Corp"
    assert refreshed_rows[c_second_linked["id"]]["email"] == "kavya.updated@example.com"

    # Resend sends to the updated email and activation + login work seamlessly
    resent_emails: list = []
    email_service.set_email_sender_hook(resent_emails.append)
    try:
        resend_r = owner1.post(f"/api/v1/customer-portal/invitations/{pu_kavya.id}/resend")
        assert resend_r.status_code == 200, resend_r.text
        assert resend_r.json()["email"] == "kavya.updated@example.com"
        assert resend_r.json()["account_id"] == new_acct["id"]
    finally:
        email_service.set_email_sender_hook(None)

    assert len(resent_emails) == 1 and resent_emails[0]["To"] == "kavya.updated@example.com"
    tok_kavya = _extract_invite_token(resent_emails[0])
    act_kavya = anon.post(
        "/api/v1/customer-portal/auth/activate",
        json={"token": tok_kavya, "password": "V7!kM9$qR4@wT8#nZ2"},
    )
    assert act_kavya.status_code == 200, act_kavya.text
    kavya_login = anon.post(
        "/api/v1/customer-portal/auth/login",
        json={"email": "kavya.updated@example.com", "password": "V7!kM9$qR4@wT8#nZ2"},
    )
    assert kavya_login.status_code == 200, kavya_login.text
    kavya_me = anon.get(
        "/api/v1/customer-portal/me",
        headers={"Authorization": f"Bearer {kavya_login.json()['access_token']}"},
    )
    assert kavya_me.status_code == 200
    assert kavya_me.json()["account"]["id"] == new_acct["id"]
    assert kavya_me.json()["contact"]["id"] == c_second_linked["id"]

    # Trial tenants are also permitted to invite, activate, and log in customers
    t1["tenant"].status = "Trial"
    db_session.commit()
    c_trial_r = owner1.post(
        "/api/v1/contacts/",
        json={"full_name": "Trial Buyer", "email": "trial.buyer@example.com"},
    )
    assert c_trial_r.status_code == 201
    trial_emails: list = []
    email_service.set_email_sender_hook(trial_emails.append)
    try:
        inv_trial = owner1.post(
            "/api/v1/customer-portal/invitations",
            json={"contact_id": c_trial_r.json()["id"], "create_account_if_missing": True},
        )
        assert inv_trial.status_code == 201, inv_trial.text
    finally:
        email_service.set_email_sender_hook(None)
    tok_trial = _extract_invite_token(trial_emails[0])
    assert anon.post(
        "/api/v1/customer-portal/auth/activate",
        json={"token": tok_trial, "password": "Trial-Customer-Pass-2026!"},
    ).status_code == 200
    assert anon.post(
        "/api/v1/customer-portal/auth/login",
        json={"email": "trial.buyer@example.com", "password": "Trial-Customer-Pass-2026!"},
    ).status_code == 200
