"""Phase 4 tests for Term Life / Death Insurance:
- Nominee & reporter email alerts (deduped) on intimated, query_raised, approved, rejected, settled
- SMTP failure resilience (does not fail claim settlement)
- Auto-deactivate deceased policyholder CustomerPortalUser on settlement + audit log + staff alert for other active Health policy
- Manual staff activate/deactivate portal user endpoint + permission guard + cross-tenant 404
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.account import Account
from app.models.audit_log import AuditLog
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.industry_pack import IndustryPack
from app.models.insurance import InsCustomer, InsPlan, InsPolicy, InsProposal
from app.models.notification import Notification
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.term_life import TlPlan, TlPolicy, TlPolicyNominee, TlProposal
from app.models.user import User
from app.models.user_role import UserRole
from app.services.email_service import set_email_sender_hook


def _setup_phase4_world(db_session):
    seed_roles_data(db_session)
    seed_permissions_data(db_session)
    seed_role_permissions_data(db_session)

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
                "enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]
            },
        )
        db_session.add(pack)
        db_session.flush()

    owner_role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    guest_role = Role(id=uuid.uuid4(), name=f"guest_{uuid.uuid4().hex[:6]}")
    db_session.add(guest_role)
    db_session.flush()

    def _make_tenant(slug: str):
        t = Tenant(
            id=uuid.uuid4(),
            name=f"TL P4 {slug}",
            industry="insurance_agencies",
            business_type=None,
            status="Active",
        )
        db_session.add(t)
        db_session.flush()
        db_session.add(
            TenantIndustryConfig(
                id=uuid.uuid4(),
                tenant_id=t.id,
                industry_pack_id=pack.id,
                overrides={
                    "enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]
                },
            )
        )
        admin = User(
            id=uuid.uuid4(),
            tenant_id=t.id,
            full_name=f"Admin {slug}",
            email=f"admin_{slug}@tlp4.local",
            password="h",
            status="Active",
        )
        guest = User(
            id=uuid.uuid4(),
            tenant_id=t.id,
            full_name=f"Guest {slug}",
            email=f"guest_{slug}@tlp4.local",
            password="h",
            status="Active",
        )
        db_session.add_all([admin, guest])
        db_session.flush()
        db_session.add_all(
            [
                UserRole(user_id=admin.id, role_id=owner_role.id),
                UserRole(user_id=guest.id, role_id=guest_role.id),
            ]
        )

        acct = Account(id=uuid.uuid4(), tenant_id=t.id, name=f"Acct {slug}", created_by=admin.id)
        db_session.add(acct)
        db_session.flush()
        contact = Contact(
            id=uuid.uuid4(),
            tenant_id=t.id,
            account_id=acct.id,
            full_name="Deceased Policyholder",
            email=f"holder_{slug}@mail.local",
            created_by=admin.id,
        )
        db_session.add(contact)
        db_session.flush()
        pu = CustomerPortalUser(
            id=uuid.uuid4(),
            tenant_id=t.id,
            account_id=acct.id,
            contact_id=contact.id,
            email=contact.email,
            password_hash="h",
            status="Active",
        )
        db_session.add(pu)
        cust = InsCustomer(
            id=uuid.uuid4(),
            tenant_id=t.id,
            contact_id=contact.id,
            account_id=acct.id,
            full_name="Deceased Policyholder",
            phone=f"98765{uuid.uuid4().hex[:5]}",
            email=contact.email,
        )
        db_session.add(cust)
        db_session.flush()

        # Active Health policy on same customer
        h_plan = InsPlan(
            id=uuid.uuid4(),
            tenant_id=t.id,
            name="Health Gold",
            plan_code=f"HG-{slug}",
            plan_type="family_floater",
            status="active",
            sum_insured_options=[500000],
            tenure_options=[1],
            is_active=True,
        )
        db_session.add(h_plan)
        db_session.flush()
        h_prop = InsProposal(
            id=uuid.uuid4(),
            tenant_id=t.id,
            proposal_number=f"HP-{slug}",
            customer_id=cust.id,
            plan_id=h_plan.id,
            base_payable=Decimal("10000.00"),
            final_payable=Decimal("11800.00"),
            underwriting_status="approved",
        )
        db_session.add(h_prop)
        db_session.flush()
        h_pol = InsPolicy(
            id=uuid.uuid4(),
            tenant_id=t.id,
            policy_number=f"HLTH-{slug}-01",
            proposal_id=h_prop.id,
            customer_id=cust.id,
            plan_id=h_plan.id,
            sum_assured=Decimal("500000.00") if hasattr(InsPolicy, "sum_assured") else None,
            sum_insured=Decimal("500000.00"),
            remaining_sum_insured=Decimal("500000.00"),
            total_premium=Decimal("11800.00"),
            start_date=date.today() - timedelta(days=30),
            end_date=date.today() + timedelta(days=335),
            status="active",
            payment_status="verified",
        ) if False else InsPolicy(
            id=uuid.uuid4(),
            tenant_id=t.id,
            policy_number=f"HLTH-{slug}-01",
            proposal_id=h_prop.id,
            customer_id=cust.id,
            plan_id=h_plan.id,
            sum_insured=Decimal("500000.00"),
            remaining_sum_insured=Decimal("500000.00"),
            total_premium=Decimal("11800.00"),
            start_date=date.today() - timedelta(days=30),
            end_date=date.today() + timedelta(days=335),
            status="active",
            payment_status="verified",
        )
        db_session.add(h_pol)

        # Term Life policy + nominees
        tl_plan = TlPlan(
            id=uuid.uuid4(),
            tenant_id=t.id,
            name="Term Protect",
            plan_code=f"TP-{slug}",
            status="active",
            sum_assured_options=[10000000],
            is_active=True,
        )
        db_session.add(tl_plan)
        db_session.flush()
        tl_prop = TlProposal(
            id=uuid.uuid4(),
            tenant_id=t.id,
            proposal_number=f"TLP-{slug}",
            customer_id=cust.id,
            plan_id=tl_plan.id,
            term_years=20,
            sum_assured=Decimal("10000000.00"),
            base_annual_premium=Decimal("10000.00"),
            final_annual_premium=Decimal("11800.00"),
            underwriting_status="approved",
            customer_acceptance_status="accepted",
        )
        db_session.add(tl_prop)
        db_session.flush()
        tl_pol = TlPolicy(
            id=uuid.uuid4(),
            tenant_id=t.id,
            policy_number=f"TLPOL-{slug}-01",
            proposal_id=tl_prop.id,
            customer_id=cust.id,
            plan_id=tl_plan.id,
            sum_assured=Decimal("10000000.00"),
            term_years=20,
            annual_premium=Decimal("10000.00"),
            start_date=date(2022, 1, 1),
            end_date=date(2042, 1, 1),
            effective_or_revival_date=date(2022, 1, 1),
            status="active",
            payment_status="verified",
        )
        db_session.add(tl_pol)
        db_session.flush()
        nom = TlPolicyNominee(
            id=uuid.uuid4(),
            tenant_id=t.id,
            policy_id=tl_pol.id,
            full_name="Nominee Spouse",
            relation="spouse",
            email=f"nominee_{slug}@mail.local",
            share_percent=Decimal("100.00"),
            bank_account_masked="****4444",
        )
        db_session.add(nom)
        db_session.commit()

        return {
            "tenant": t,
            "admin": admin,
            "pu": pu,
            "h_pol": h_pol,
            "tl_pol": tl_pol,
            "admin_ctx": {"user_id": str(admin.id), "tenant_id": str(t.id), "role": "Tenant Owner", "email": admin.email},
            "guest_ctx": {"user_id": str(guest.id), "tenant_id": str(t.id), "role": guest_role.name, "email": guest.email},
        }

    return {"a": _make_tenant(uuid.uuid4().hex[:6]), "b": _make_tenant(uuid.uuid4().hex[:6])}


def test_tl_phase4_nominee_emails_auto_deactivate_and_health_alert(db_session, api_client_factory, monkeypatch):
    w = _setup_phase4_world(db_session)
    staff_a = api_client_factory(staff_ctx=w["a"]["admin_ctx"])
    tl_pol = w["a"]["tl_pol"]
    h_pol = w["a"]["h_pol"]
    pu = w["a"]["pu"]

    sent: list[tuple[str, str, str]] = []

    def _collect(msg):
        sent.append((msg["To"], msg["Subject"], msg.get_content()))

    set_email_sender_hook(_collect)
    try:
        # 1. Intimate claim -> email to reporter + nominee (deduped if same)
        res_int = staff_a.post(
            "/api/v1/term-life/claims",
            json={
                "policy_id": str(tl_pol.id),
                "reporter_name": "Reporter One",
                "reporter_relation": "brother",
                "reporter_email": "reporter@mail.local",
                "cause_of_death": "natural",
                "date_of_death": "2025-06-01",
            },
        )
        assert res_int.status_code == 201, res_int.text
        claim_id = res_int.json()["id"]
        assert len(sent) == 2  # reporter + nominee
        assert "Claim Intimated" in sent[0][1]

        # 2. Query raised -> email
        sent.clear()
        assert (
            staff_a.post(
                f"/api/v1/term-life/claims/{claim_id}/query",
                json={"query_message": "Upload death certificate"},
            ).status_code
            == 200
        )
        assert len(sent) == 2
        assert "Query Raised" in sent[0][1]

        # 3. Approved -> email
        sent.clear()
        assert (
            staff_a.post(
                f"/api/v1/term-life/claims/{claim_id}/adjudicate",
                json={"decision": "approved"},
            ).status_code
            == 200
        )
        assert len(sent) == 2
        assert "Claim Approved" in sent[0][1]

        # 4. Rejected -> email (on a second claim)
        sent.clear()
        res_c2 = staff_a.post(
            "/api/v1/term-life/claims",
            json={
                "policy_id": str(tl_pol.id),
                "reporter_name": "Nominee Spouse",
                "reporter_relation": "spouse",
                "reporter_email": w["a"]["pu"].email.replace("holder_", "nominee_"),
                "cause_of_death": "natural",
                "date_of_death": "2025-06-01",
            },
        )
        c2_id = res_c2.json()["id"]
        sent.clear()
        assert (
            staff_a.post(
                f"/api/v1/term-life/claims/{c2_id}/adjudicate",
                json={"decision": "rejected", "rejection_reason": "Duplicate intimation"},
            ).status_code
            == 200
        )
        assert len(sent) == 1  # deduped reporter_email == nominee email
        assert "Claim Rejected" in sent[0][1]

        # 5. Settle claim even if SMTP raises -> succeeds, auto-deactivates portal user, flags active Health policy
        def _boom(*_a, **_kw):
            raise RuntimeError("SMTP down")

        monkeypatch.setattr("app.services.term_life_email_service.send_notification_email", _boom)
        res_set = staff_a.post(
            f"/api/v1/term-life/claims/{claim_id}/settle",
            json={"settlement_reference": "NEFT-P4-001"},
        )
        assert res_set.status_code == 200, res_set.text
        assert res_set.json()["status"] == "settled"

        db_session.refresh(pu)
        assert pu.status == "Inactive"

        # Audit log for auto-deactivation
        audit = (
            db_session.query(AuditLog)
            .filter(
                AuditLog.tenant_id == w["a"]["tenant"].id,
                AuditLog.module == "customer_portal_users",
                AuditLog.record_id == str(pu.id),
            )
            .first()
        )
        assert audit is not None
        assert "policyholder_deceased" in audit.description

        # Active Health policy is NOT cancelled, and staff notification flags its policy number
        db_session.refresh(h_pol)
        assert h_pol.status == "active"
        notif = (
            db_session.query(Notification)
            .filter(
                Notification.tenant_id == w["a"]["tenant"].id,
                Notification.notification_type == "tl_policyholder_deceased_review",
            )
            .first()
        )
        assert notif is not None
        assert h_pol.policy_number in notif.message
    finally:
        set_email_sender_hook(None)


def test_manual_portal_user_status_control_and_isolation(db_session, api_client_factory):
    w = _setup_phase4_world(db_session)
    staff_a = api_client_factory(staff_ctx=w["a"]["admin_ctx"])
    guest_a = api_client_factory(staff_ctx=w["a"]["guest_ctx"])
    staff_b = api_client_factory(staff_ctx=w["b"]["admin_ctx"])
    pu_a = w["a"]["pu"]

    # Permission guard -> 403
    assert (
        guest_a.post(
            f"/api/v1/insurance/portal-users/{pu_a.id}/status",
            json={"is_active": False, "reason": "Unauthorized attempt"},
        ).status_code
        == 403
    )

    # Cross-tenant -> 404
    assert (
        staff_b.post(
            f"/api/v1/insurance/portal-users/{pu_a.id}/status",
            json={"is_active": False, "reason": "Wrong tenant"},
        ).status_code
        == 404
    )

    # Deactivate -> Inactive
    res_off = staff_a.post(
        f"/api/v1/insurance/portal-users/{pu_a.id}/status",
        json={"is_active": False, "reason": "Customer requested deactivation"},
    )
    assert res_off.status_code == 200, res_off.text
    assert res_off.json()["status"] == "Inactive"
    assert res_off.json()["is_active"] is False

    # Reactivate -> Active
    res_on = staff_a.post(
        f"/api/v1/insurance/portal-users/{pu_a.id}/status",
        json={"is_active": True, "reason": "Verified reactivation request"},
    )
    assert res_on.status_code == 200, res_on.text
    assert res_on.json()["status"] == "Active"
    assert res_on.json()["is_active"] is True
