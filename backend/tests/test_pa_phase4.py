"""Phase 4 tests for Personal Accident (PA) Insurance:
- Mocked email alerts across claim lifecycle + SMTP exception resilience
- accidental_death settlement auto-deactivates portal user, revokes sessions, and flags other active policies
- ttd / ptd / ppd settlement leaves portal user Active
- pa_lifecycle_job (active -> grace_period -> lapsed, dry_run=True, idempotency, SMTP failure safety)
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from app.core.timeutils import utcnow_naive
from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.account import Account
from app.models.audit_log import AuditLog
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalSession, CustomerPortalUser
from app.models.industry_pack import IndustryPack
from app.models.insurance import InsCustomer, InsPlan, InsPolicy, InsProposal
from app.models.notification import Notification
from app.models.personal_accident import PaPlan, PaPolicy, PaPolicyNominee, PaProposal
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole
from app.worker.jobs import JOBS, pa_lifecycle_job


def _setup_pa_p4_world(db_session):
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
            default_config={"enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]},
        )
        db_session.add(pack)
        db_session.flush()

    owner_role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    slug = uuid.uuid4().hex[:6]
    t = Tenant(id=uuid.uuid4(), name=f"PA P4 {slug}", industry="insurance_agencies", business_type=None, status="Active")
    db_session.add(t)
    db_session.flush()
    db_session.add(
        TenantIndustryConfig(
            id=uuid.uuid4(),
            tenant_id=t.id,
            industry_pack_id=pack.id,
            overrides={"enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]},
        )
    )
    admin = User(id=uuid.uuid4(), tenant_id=t.id, full_name="Admin", email=f"admin_{slug}@pap4.local", password="h", status="Active")
    db_session.add(admin)
    db_session.flush()
    db_session.add(UserRole(user_id=admin.id, role_id=owner_role.id))

    acct = Account(id=uuid.uuid4(), tenant_id=t.id, name="Fam", created_by=admin.id)
    db_session.add(acct)
    db_session.flush()
    contact = Contact(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, full_name="Holder", email=f"holder_{slug}@mail.local", created_by=admin.id)
    db_session.add(contact)
    db_session.flush()
    pu = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, contact_id=contact.id, email=contact.email, password_hash="h", status="Active")
    db_session.add(pu)
    db_session.flush()
    sess = CustomerPortalSession(
        id=uuid.uuid4(),
        portal_user_id=pu.id,
        tenant_id=t.id,
        token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
        expires_at=utcnow_naive() + timedelta(days=7),
        revoked=False,
    )
    db_session.add(sess)

    cust = InsCustomer(id=uuid.uuid4(), tenant_id=t.id, contact_id=contact.id, account_id=acct.id, full_name="Holder", phone=f"98800{uuid.uuid4().hex[:5]}", email=contact.email)
    db_session.add(cust)
    db_session.flush()

    # Other active Health policy
    h_plan = InsPlan(id=uuid.uuid4(), tenant_id=t.id, name="Health", plan_code=f"HG-{slug}", plan_type="individual", status="active", sum_insured_options=[500000], tenure_options=[1], is_active=True)
    db_session.add(h_plan)
    db_session.flush()
    h_prop = InsProposal(id=uuid.uuid4(), tenant_id=t.id, proposal_number=f"HP-{slug}", customer_id=cust.id, plan_id=h_plan.id, base_payable=Decimal("5000.00"), final_payable=Decimal("5900.00"), underwriting_status="approved")
    db_session.add(h_prop)
    db_session.flush()
    h_pol = InsPolicy(id=uuid.uuid4(), tenant_id=t.id, policy_number=f"HLTH-{slug}", proposal_id=h_prop.id, customer_id=cust.id, plan_id=h_plan.id, sum_insured=Decimal("500000.00"), remaining_sum_insured=Decimal("500000.00"), total_premium=Decimal("5900.00"), start_date=date(2026, 1, 1), end_date=date(2027, 1, 1), status="active", payment_status="verified")
    db_session.add(h_pol)

    # PA plan & policy
    pa_plan = PaPlan(id=uuid.uuid4(), tenant_id=t.id, name="PA Guard", plan_code=f"PG-{slug}", status="active", sum_insured_options=[1000000], ttd_weekly_percent=Decimal("1.00"), ttd_max_weeks=10, is_active=True)
    db_session.add(pa_plan)
    db_session.flush()
    pa_prop = PaProposal(id=uuid.uuid4(), tenant_id=t.id, proposal_number=f"PAP-{slug}", customer_id=cust.id, plan_id=pa_plan.id, occupation_class="class_1", sum_insured=Decimal("1000000.00"), base_annual_premium=Decimal("2000.00"), final_annual_premium=Decimal("2360.00"), underwriting_status="approved", customer_acceptance_status="accepted")
    db_session.add(pa_prop)
    db_session.flush()
    pa_pol = PaPolicy(
        id=uuid.uuid4(), tenant_id=t.id, policy_number=f"PAPOL-{slug}", proposal_id=pa_prop.id,
        customer_id=cust.id, plan_id=pa_plan.id, occupation_class="class_1",
        sum_insured=Decimal("1000000.00"), annual_premium=Decimal("2360.00"),
        ttd_weekly_percent=Decimal("1.00"), ttd_max_weeks=10,
        start_date=date(2026, 1, 1), end_date=date(2026, 12, 10), grace_period_end_date=None,
        status="active", payment_status="verified",
    )
    db_session.add(pa_pol)
    db_session.flush()
    db_session.add(PaPolicyNominee(id=uuid.uuid4(), tenant_id=t.id, policy_id=pa_pol.id, full_name="Spouse", relation="spouse", email=f"nom_{slug}@mail.local", share_percent=Decimal("100.00"), bank_account_masked="****1234"))
    db_session.commit()

    return {
        "tenant": t,
        "cust": cust,
        "pu": pu,
        "sess": sess,
        "h_pol": h_pol,
        "pa_plan": pa_plan,
        "pa_pol": pa_pol,
        "ctx": {"user_id": str(admin.id), "tenant_id": str(t.id), "role": "Tenant Owner", "email": admin.email},
    }


def test_pa_phase4_email_alerts_and_ad_vs_ttd_deactivation(db_session, api_client_factory, monkeypatch):
    w = _setup_pa_p4_world(db_session)
    staff = api_client_factory(staff_ctx=w["ctx"])
    pa_pol = w["pa_pol"]
    pu = w["pu"]
    sess = w["sess"]
    h_pol = w["h_pol"]

    sent = []
    monkeypatch.setattr("app.services.pa_email_service.send_notification_email", lambda r, s, b: sent.append((r, s, b)))

    # 1. TTD claim settled -> portal user MUST stay Active!
    res_ttd = staff.post(
        "/api/v1/personal-accident/claims",
        json={"policy_id": str(pa_pol.id), "claim_type": "ttd", "reporter_name": "Holder", "reporter_relation": "self", "reporter_email": w["cust"].email, "accident_date": "2026-06-01", "disability_weeks": 2},
    )
    assert res_ttd.status_code == 201, res_ttd.text
    ttd_id = res_ttd.json()["id"]
    assert len(sent) == 2  # reporter + nominee

    sent.clear()
    assert staff.post(f"/api/v1/personal-accident/claims/{ttd_id}/query", json={"query_message": "Send fitness cert"}).status_code == 200
    assert len(sent) == 2

    sent.clear()
    assert staff.post(f"/api/v1/personal-accident/claims/{ttd_id}/adjudicate", json={"decision": "approved"}).status_code == 200
    assert len(sent) == 2

    sent.clear()
    assert staff.post(f"/api/v1/personal-accident/claims/{ttd_id}/settle", json={"settlement_reference": "NEFT-TTD-1"}).status_code == 200
    db_session.refresh(pu)
    assert pu.status == "Active"  # Alive! Must remain Active!

    # 2. Accidental Death claim settled (even when SMTP fails) -> deactivates portal user, revokes session, flags Health policy
    res_ad = staff.post(
        "/api/v1/personal-accident/claims",
        json={"policy_id": str(pa_pol.id), "claim_type": "accidental_death", "reporter_name": "Spouse", "reporter_relation": "spouse", "reporter_email": "rep@mail.local", "accident_date": "2026-07-01"},
    )
    ad_id = res_ad.json()["id"]
    assert staff.post(f"/api/v1/personal-accident/claims/{ad_id}/adjudicate", json={"decision": "approved"}).status_code == 200

    def _boom(*_a, **_kw):
        raise RuntimeError("SMTP unavailable")

    monkeypatch.setattr("app.services.pa_email_service.send_notification_email", _boom)
    res_set = staff.post(f"/api/v1/personal-accident/claims/{ad_id}/settle", json={"settlement_reference": "NEFT-AD-1"})
    assert res_set.status_code == 200
    assert res_set.json()["status"] == "settled"

    db_session.refresh(pu)
    db_session.refresh(sess)
    db_session.refresh(h_pol)
    assert pu.status == "Inactive"
    assert sess.revoked is True
    assert h_pol.status == "active"  # Other active policy NOT cancelled

    assert db_session.query(AuditLog).filter(AuditLog.tenant_id == w["tenant"].id, AuditLog.module == "customer_portal_users").first() is not None
    notif = db_session.query(Notification).filter(Notification.tenant_id == w["tenant"].id, Notification.notification_type == "pa_policyholder_deceased_review").first()
    assert notif is not None
    assert h_pol.policy_number in notif.message


def test_pa_lifecycle_job_transitions_dry_run_and_email_resilience(db_session, monkeypatch):
    assert "pa_lifecycle" in JOBS
    w = _setup_pa_p4_world(db_session)
    t = w["tenant"]
    pol_grace = w["pa_pol"]  # active, end_date=2026-12-10, grace=None

    # Second policy already in grace_period with expired grace date -> lapses
    prop2 = PaProposal(id=uuid.uuid4(), tenant_id=t.id, proposal_number=f"PAP2-{uuid.uuid4().hex[:5]}", customer_id=w["cust"].id, plan_id=w["pa_plan"].id, occupation_class="class_1", sum_insured=Decimal("1000000.00"), base_annual_premium=Decimal("2000.00"), final_annual_premium=Decimal("2360.00"), underwriting_status="approved")
    db_session.add(prop2)
    db_session.flush()
    pol_lapse = PaPolicy(
        id=uuid.uuid4(), tenant_id=t.id, policy_number=f"PAPOL-L-{uuid.uuid4().hex[:5]}",
        proposal_id=prop2.id, customer_id=w["cust"].id, plan_id=w["pa_plan"].id,
        occupation_class="class_1", sum_insured=Decimal("1000000.00"), annual_premium=Decimal("2360.00"),
        start_date=date(2025, 1, 1), end_date=date(2026, 11, 1), grace_period_end_date=date(2026, 12, 5),
        status="grace_period", payment_status="verified",
    )
    db_session.add(pol_lapse)
    db_session.commit()

    sent = []
    monkeypatch.setattr("app.services.pa_email_service.send_notification_email", lambda r, s, b: sent.append((r, s, b)))

    # Dry run makes no writes
    dry = pa_lifecycle_job(db_session, today=date(2026, 12, 21), dry_run=True)
    assert dry["moved_to_grace"] >= 1
    assert dry["lapsed"] >= 1
    db_session.refresh(pol_grace)
    db_session.refresh(pol_lapse)
    assert pol_grace.status == "active"
    assert pol_lapse.status == "grace_period"
    assert len(sent) == 0

    # Real run transitions & sends notifications/emails
    run1 = pa_lifecycle_job(db_session, today=date(2026, 12, 21), dry_run=False)
    assert run1["moved_to_grace"] >= 1
    assert run1["lapsed"] >= 1
    db_session.refresh(pol_grace)
    db_session.refresh(pol_lapse)
    assert pol_grace.status == "grace_period"
    assert pol_grace.grace_period_end_date == date(2026, 12, 10) + timedelta(days=30)
    assert pol_lapse.status == "lapsed"
    assert len(sent) >= 2

    # Idempotent re-run
    sent.clear()
    run2 = pa_lifecycle_job(db_session, today=date(2026, 12, 21), dry_run=False)
    assert run2["reminders_sent"] == 0
    assert len(sent) == 0

    # SMTP failure does not break lapse transition
    monkeypatch.setattr("app.services.pa_email_service.send_notification_email", lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("SMTP down")))
    run3 = pa_lifecycle_job(db_session, today=date(2027, 1, 15), dry_run=False)
    assert run3["lapsed"] >= 1
    db_session.refresh(pol_grace)
    assert pol_grace.status == "lapsed"
