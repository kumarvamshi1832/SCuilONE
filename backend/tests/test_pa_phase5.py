"""Phase 5 tests for Personal Accident (PA) Insurance:
- KPI Analytics Summary (exact counts & Decimal totals, 403 permission guard)
- All 7 Customer Portal read/PDF endpoints (policies, schedule-pdf, claims, timeline, settlement-pdf)
- Cross-customer 404 isolation
"""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from app.core.timeutils import utcnow_naive
from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.account import Account
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.industry_pack import IndustryPack
from app.models.insurance import InsCustomer, InsInsurerProfile
from app.models.personal_accident import (
    PaClaim,
    PaClaimHistory,
    PaPlan,
    PaPolicy,
    PaPolicyNominee,
    PaProposal,
)
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole


def _setup_pa_p5_world(db_session):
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
    guest_role = Role(id=uuid.uuid4(), name=f"guest_{uuid.uuid4().hex[:6]}")
    db_session.add(guest_role)
    db_session.flush()

    slug = uuid.uuid4().hex[:6]
    t = Tenant(id=uuid.uuid4(), name=f"PA P5 {slug}", industry="insurance_agencies", business_type=None, status="Active")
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
    admin = User(id=uuid.uuid4(), tenant_id=t.id, full_name="Admin", email=f"admin_{slug}@pap5.local", password="h", status="Active")
    guest = User(id=uuid.uuid4(), tenant_id=t.id, full_name="Guest", email=f"guest_{slug}@pap5.local", password="h", status="Active")
    db_session.add_all([admin, guest])
    db_session.flush()
    db_session.add_all([UserRole(user_id=admin.id, role_id=owner_role.id), UserRole(user_id=guest.id, role_id=guest_role.id)])
    db_session.add(InsInsurerProfile(id=uuid.uuid4(), tenant_id=t.id, company_name="GuardPA P5", irdai_registration_no=f"IRDAI-{slug}"))

    acct = Account(id=uuid.uuid4(), tenant_id=t.id, name="Fam P5", created_by=admin.id)
    db_session.add(acct)
    db_session.flush()
    c1 = Contact(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, full_name="C1", email=f"c1_{slug}@mail.local", created_by=admin.id)
    c2 = Contact(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, full_name="C2", email=f"c2_{slug}@mail.local", created_by=admin.id)
    db_session.add_all([c1, c2])
    db_session.flush()
    pu1 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, contact_id=c1.id, email=c1.email, password_hash="h", status="Active")
    pu2 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, contact_id=c2.id, email=c2.email, password_hash="h", status="Active")
    db_session.add_all([pu1, pu2])
    cust1 = InsCustomer(id=uuid.uuid4(), tenant_id=t.id, contact_id=c1.id, account_id=acct.id, full_name="C1", phone=f"98911{uuid.uuid4().hex[:5]}", email=c1.email)
    cust2 = InsCustomer(id=uuid.uuid4(), tenant_id=t.id, contact_id=c2.id, account_id=acct.id, full_name="C2", phone=f"98912{uuid.uuid4().hex[:5]}", email=c2.email)
    db_session.add_all([cust1, cust2])
    db_session.flush()

    plan = PaPlan(id=uuid.uuid4(), tenant_id=t.id, name="PA Gold", plan_code=f"PG-{slug}", status="active", sum_insured_options=[1000000], is_active=True)
    db_session.add(plan)
    db_session.flush()

    # 1 pending underwriting proposal + 5 proposals for each policy status
    props = []
    for i, uw in enumerate(["submitted", "approved", "approved", "approved", "approved", "approved"]):
        p = PaProposal(
            id=uuid.uuid4(), tenant_id=t.id, proposal_number=f"PAP-{i}-{slug}",
            customer_id=cust1.id, plan_id=plan.id, occupation_class="class_1",
            sum_insured=Decimal("1000000.00"), base_annual_premium=Decimal("2000.00"),
            final_annual_premium=Decimal("2360.00"), underwriting_status=uw,
        )
        props.append(p)
    db_session.add_all(props)
    db_session.flush()

    pols = []
    for i, st in enumerate(["active", "pending_payment", "grace_period", "lapsed", "claimed"], start=1):
        pol = PaPolicy(
            id=uuid.uuid4(), tenant_id=t.id, policy_number=f"PAPOL-{st}-{slug}", proposal_id=props[i].id,
            customer_id=cust1.id, plan_id=plan.id, occupation_class="class_1",
            sum_insured=Decimal("1000000.00"), annual_premium=Decimal("2360.00"),
            start_date=date(2025, 1, 1), end_date=date(2026, 1, 1), status=st,
            payment_status="verified" if st != "pending_payment" else "pending",
        )
        pols.append(pol)
    db_session.add_all(pols)
    db_session.flush()

    pol_act, pol_clm = pols[0], pols[4]
    db_session.add(PaPolicyNominee(id=uuid.uuid4(), tenant_id=t.id, policy_id=pol_clm.id, full_name="Nom", relation="spouse", share_percent=Decimal("100.00"), bank_account_masked="****5555"))

    clm_open = PaClaim(
        id=uuid.uuid4(), tenant_id=t.id, claim_number=f"PACLM-OP-{slug}", policy_id=pol_act.id,
        claim_type="ttd", reported_via="portal", reporter_name="C1", reporter_relation="self",
        accident_date=date(2025, 6, 1), disability_weeks=4, payout_amount=Decimal("40000.00"), status="under_review",
    )
    clm_set = PaClaim(
        id=uuid.uuid4(), tenant_id=t.id, claim_number=f"PACLM-ST-{slug}", policy_id=pol_clm.id,
        claim_type="accidental_death", reported_via="walk_in", reporter_name="Nom", reporter_relation="spouse",
        accident_date=date(2025, 6, 1), payout_amount=Decimal("1000000.00"),
        payout_split={"total_payout": "1000000.00", "nominees": [{"full_name": "Nom", "relation": "spouse", "share_percent": "100.00", "payout_amount": "1000000.00", "bank_account_masked": "****5555"}]},
        status="settled", settlement_reference="UTR-PA-P5", settled_at=utcnow_naive(),
    )
    db_session.add_all([clm_open, clm_set])
    db_session.flush()
    db_session.add(PaClaimHistory(id=uuid.uuid4(), tenant_id=t.id, claim_id=clm_set.id, from_status="approved", to_status="settled", note="Settled"))
    db_session.commit()

    return {
        "admin_ctx": {"user_id": str(admin.id), "tenant_id": str(t.id), "role": "Tenant Owner", "email": admin.email},
        "guest_ctx": {"user_id": str(guest.id), "tenant_id": str(t.id), "role": guest_role.name, "email": guest.email},
        "pu1_ctx": {"portal_user_id": pu1.id, "tenant_id": t.id, "account_id": acct.id, "contact_id": c1.id, "email": pu1.email, "linked": {}},
        "pu2_ctx": {"portal_user_id": pu2.id, "tenant_id": t.id, "account_id": acct.id, "contact_id": c2.id, "email": pu2.email, "linked": {}},
        "pol_act": pol_act,
        "clm_set": clm_set,
    }


def test_pa_analytics_summary_and_permission_guard(db_session, api_client_factory):
    w = _setup_pa_p5_world(db_session)
    staff = api_client_factory(staff_ctx=w["admin_ctx"])
    guest = api_client_factory(staff_ctx=w["guest_ctx"])

    assert guest.get("/api/v1/personal-accident/analytics/summary").status_code == 403

    res = staff.get("/api/v1/personal-accident/analytics/summary")
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["active_policies"] == 1
    assert d["pending_payment_policies"] == 1
    assert d["grace_period_policies"] == 1
    assert d["lapsed_policies"] == 1
    assert d["claimed_policies"] == 1
    assert Decimal(d["total_sum_insured_active"]) == Decimal("1000000.00")
    assert Decimal(d["total_annual_premium_active"]) == Decimal("2360.00")
    assert d["pending_underwriting"] == 1
    assert d["open_claims"] == 1
    assert Decimal(d["settled_claims_amount"]) == Decimal("1000000.00")


def test_pa_portal_read_pdf_endpoints_and_isolation(db_session, api_client_factory):
    w = _setup_pa_p5_world(db_session)
    p1 = api_client_factory(portal_ctx=w["pu1_ctx"])
    p2 = api_client_factory(portal_ctx=w["pu2_ctx"])
    pol_id = str(w["pol_act"].id)
    clm_id = str(w["clm_set"].id)

    assert p1.get("/api/v1/customer-portal/personal-accident/policies").json()["total"] == 5
    assert p1.get(f"/api/v1/customer-portal/personal-accident/policies/{pol_id}").status_code == 200
    s_pdf = p1.get(f"/api/v1/customer-portal/personal-accident/policies/{pol_id}/schedule-pdf")
    assert s_pdf.status_code == 200 and s_pdf.content.startswith(b"%PDF")

    assert p1.get("/api/v1/customer-portal/personal-accident/claims").json()["total"] == 2
    assert p1.get(f"/api/v1/customer-portal/personal-accident/claims/{clm_id}").status_code == 200
    assert len(p1.get(f"/api/v1/customer-portal/personal-accident/claims/{clm_id}/timeline").json()) == 1
    c_pdf = p1.get(f"/api/v1/customer-portal/personal-accident/claims/{clm_id}/settlement-pdf")
    assert c_pdf.status_code == 200 and c_pdf.content.startswith(b"%PDF")

    # Cross-customer 404 isolation
    assert p2.get("/api/v1/customer-portal/personal-accident/policies").json()["total"] == 0
    assert p2.get("/api/v1/customer-portal/personal-accident/claims").json()["total"] == 0
    assert p2.get(f"/api/v1/customer-portal/personal-accident/policies/{pol_id}").status_code == 404
    assert p2.get(f"/api/v1/customer-portal/personal-accident/policies/{pol_id}/schedule-pdf").status_code == 404
    assert p2.get(f"/api/v1/customer-portal/personal-accident/claims/{clm_id}").status_code == 404
    assert p2.get(f"/api/v1/customer-portal/personal-accident/claims/{clm_id}/timeline").status_code == 404
    assert p2.get(f"/api/v1/customer-portal/personal-accident/claims/{clm_id}/settlement-pdf").status_code == 404
