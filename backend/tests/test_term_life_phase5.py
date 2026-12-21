"""Phase 5 tests for Term Life / Death Insurance:
- KPI Analytics Summary (exact counts & Decimal totals, permission guard, tenant isolation)
- Customer Portal Read & PDF endpoints (policies, schedule-pdf, claims, timeline, settlement-pdf)
- Cross-customer 404 isolation on portal endpoints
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
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.term_life import TlDeathClaim, TlDeathClaimHistory, TlPlan, TlPolicy, TlPolicyNominee, TlProposal
from app.models.user import User
from app.models.user_role import UserRole


def _setup_phase5_world(db_session):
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

    slug = uuid.uuid4().hex[:6]
    tenant = Tenant(
        id=uuid.uuid4(),
        name=f"TL P5 {slug}",
        industry="insurance_agencies",
        business_type=None,
        status="Active",
    )
    db_session.add(tenant)
    db_session.flush()
    db_session.add(
        TenantIndustryConfig(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            industry_pack_id=pack.id,
            overrides={
                "enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]
            },
        )
    )

    admin = User(id=uuid.uuid4(), tenant_id=tenant.id, full_name="Admin", email=f"admin_{slug}@tlp5.local", password="h", status="Active")
    guest = User(id=uuid.uuid4(), tenant_id=tenant.id, full_name="Guest", email=f"guest_{slug}@tlp5.local", password="h", status="Active")
    db_session.add_all([admin, guest])
    db_session.flush()
    db_session.add_all([UserRole(user_id=admin.id, role_id=owner_role.id), UserRole(user_id=guest.id, role_id=guest_role.id)])
    db_session.add(InsInsurerProfile(id=uuid.uuid4(), tenant_id=tenant.id, company_name="SecureTerm P5", irdai_registration_no=f"IRDAI-{slug}"))

    acct = Account(id=uuid.uuid4(), tenant_id=tenant.id, name="Family P5", created_by=admin.id)
    db_session.add(acct)
    db_session.flush()
    c1 = Contact(id=uuid.uuid4(), tenant_id=tenant.id, account_id=acct.id, full_name="Owner One", email=f"c1_{slug}@mail.local", created_by=admin.id)
    c2 = Contact(id=uuid.uuid4(), tenant_id=tenant.id, account_id=acct.id, full_name="Owner Two", email=f"c2_{slug}@mail.local", created_by=admin.id)
    db_session.add_all([c1, c2])
    db_session.flush()
    pu1 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=tenant.id, account_id=acct.id, contact_id=c1.id, email=c1.email, password_hash="h", status="Active")
    pu2 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=tenant.id, account_id=acct.id, contact_id=c2.id, email=c2.email, password_hash="h", status="Active")
    db_session.add_all([pu1, pu2])
    cust1 = InsCustomer(id=uuid.uuid4(), tenant_id=tenant.id, contact_id=c1.id, account_id=acct.id, full_name="Owner One", phone=f"98101{uuid.uuid4().hex[:5]}", email=c1.email)
    cust2 = InsCustomer(id=uuid.uuid4(), tenant_id=tenant.id, contact_id=c2.id, account_id=acct.id, full_name="Owner Two", phone=f"98102{uuid.uuid4().hex[:5]}", email=c2.email)
    db_session.add_all([cust1, cust2])
    db_session.flush()

    plan = TlPlan(id=uuid.uuid4(), tenant_id=tenant.id, name="Shield", plan_code=f"SH-{slug}", status="active", sum_assured_options=[10000000], is_active=True)
    db_session.add(plan)
    db_session.flush()

    # Proposals: 1 pending underwriting ('submitted'), 3 approved
    p_uw = TlProposal(
        id=uuid.uuid4(), tenant_id=tenant.id, proposal_number=f"TLP-UW-{slug}",
        customer_id=cust1.id, plan_id=plan.id, term_years=20, sum_assured=Decimal("5000000.00"),
        base_annual_premium=Decimal("5000.00"), final_annual_premium=Decimal("5900.00"), underwriting_status="submitted",
    )
    p1 = TlProposal(
        id=uuid.uuid4(), tenant_id=tenant.id, proposal_number=f"TLP-1-{slug}",
        customer_id=cust1.id, plan_id=plan.id, term_years=20, sum_assured=Decimal("10000000.00"),
        base_annual_premium=Decimal("10000.00"), final_annual_premium=Decimal("11800.00"), underwriting_status="approved", customer_acceptance_status="accepted",
    )
    p2 = TlProposal(
        id=uuid.uuid4(), tenant_id=tenant.id, proposal_number=f"TLP-2-{slug}",
        customer_id=cust1.id, plan_id=plan.id, term_years=20, sum_assured=Decimal("5000000.00"),
        base_annual_premium=Decimal("6000.00"), final_annual_premium=Decimal("7080.00"), underwriting_status="approved", customer_acceptance_status="accepted",
    )
    p3 = TlProposal(
        id=uuid.uuid4(), tenant_id=tenant.id, proposal_number=f"TLP-3-{slug}",
        customer_id=cust1.id, plan_id=plan.id, term_years=20, sum_assured=Decimal("8000000.00"),
        base_annual_premium=Decimal("8000.00"), final_annual_premium=Decimal("9440.00"), underwriting_status="approved", customer_acceptance_status="accepted",
    )
    db_session.add_all([p_uw, p1, p2, p3])
    db_session.flush()

    # Policies: 1 active, 1 pending_payment, 1 claimed
    pol_act = TlPolicy(
        id=uuid.uuid4(), tenant_id=tenant.id, policy_number=f"TLPOL-ACT-{slug}", proposal_id=p1.id,
        customer_id=cust1.id, plan_id=plan.id, sum_assured=Decimal("10000000.00"), term_years=20,
        annual_premium=Decimal("11800.00"), start_date=date(2024, 1, 1), end_date=date(2044, 1, 1),
        effective_or_revival_date=date(2024, 1, 1), status="active", payment_status="verified",
    )
    pol_pend = TlPolicy(
        id=uuid.uuid4(), tenant_id=tenant.id, policy_number=f"TLPOL-PND-{slug}", proposal_id=p2.id,
        customer_id=cust1.id, plan_id=plan.id, sum_assured=Decimal("5000000.00"), term_years=20,
        annual_premium=Decimal("7080.00"), start_date=date(2026, 1, 1), end_date=date(2046, 1, 1),
        effective_or_revival_date=date(2026, 1, 1), status="pending_payment", payment_status="pending",
    )
    pol_clm = TlPolicy(
        id=uuid.uuid4(), tenant_id=tenant.id, policy_number=f"TLPOL-CLM-{slug}", proposal_id=p3.id,
        customer_id=cust1.id, plan_id=plan.id, sum_assured=Decimal("8000000.00"), term_years=20,
        annual_premium=Decimal("9440.00"), start_date=date(2020, 1, 1), end_date=date(2040, 1, 1),
        effective_or_revival_date=date(2020, 1, 1), status="claimed", payment_status="verified",
    )
    db_session.add_all([pol_act, pol_pend, pol_clm])
    db_session.flush()

    db_session.add(
        TlPolicyNominee(
            id=uuid.uuid4(), tenant_id=tenant.id, policy_id=pol_clm.id,
            full_name="Nominee A", relation="spouse", share_percent=Decimal("100.00"), bank_account_masked="****9999",
        )
    )

    # Claims: 1 open early-claim review, 1 settled
    clm_open = TlDeathClaim(
        id=uuid.uuid4(), tenant_id=tenant.id, claim_number=f"TLCLM-OPEN-{slug}", policy_id=pol_act.id,
        reported_via="portal", reporter_name="Nominee A", reporter_relation="spouse",
        cause_of_death="natural", date_of_death=date(2025, 6, 1),
        early_claim_review_required=True, section_45_protected=False,
        payout_amount=Decimal("10000000.00"), status="under_review",
    )
    clm_settled = TlDeathClaim(
        id=uuid.uuid4(), tenant_id=tenant.id, claim_number=f"TLCLM-SET-{slug}", policy_id=pol_clm.id,
        reported_via="walk_in", reporter_name="Nominee A", reporter_relation="spouse",
        cause_of_death="natural", date_of_death=date(2025, 6, 1),
        early_claim_review_required=False, section_45_protected=True,
        payout_amount=Decimal("8000000.00"),
        payout_split={"total_payout": "8000000.00", "nominees": [{"full_name": "Nominee A", "relation": "spouse", "share_percent": "100.00", "payout_amount": "8000000.00", "bank_account_masked": "****9999"}]},
        status="settled", settlement_reference="UTR-P5-1", settled_at=utcnow_naive(),
    )
    db_session.add_all([clm_open, clm_settled])
    db_session.flush()
    db_session.add(
        TlDeathClaimHistory(
            id=uuid.uuid4(), tenant_id=tenant.id, claim_id=clm_settled.id,
            from_status="approved", to_status="settled", note="Settled",
        )
    )
    db_session.commit()

    return {
        "admin_ctx": {"user_id": str(admin.id), "tenant_id": str(tenant.id), "role": "Tenant Owner", "email": admin.email},
        "guest_ctx": {"user_id": str(guest.id), "tenant_id": str(tenant.id), "role": guest_role.name, "email": guest.email},
        "pu1_ctx": {"portal_user_id": pu1.id, "tenant_id": tenant.id, "account_id": acct.id, "contact_id": c1.id, "email": pu1.email, "linked": {}},
        "pu2_ctx": {"portal_user_id": pu2.id, "tenant_id": tenant.id, "account_id": acct.id, "contact_id": c2.id, "email": pu2.email, "linked": {}},
        "pol_act": pol_act,
        "clm_settled": clm_settled,
    }


def test_tl_analytics_summary_and_permission_guard(db_session, api_client_factory):
    w = _setup_phase5_world(db_session)
    staff_admin = api_client_factory(staff_ctx=w["admin_ctx"])
    staff_guest = api_client_factory(staff_ctx=w["guest_ctx"])

    assert staff_guest.get("/api/v1/term-life/analytics/summary").status_code == 403

    res = staff_admin.get("/api/v1/term-life/analytics/summary")
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["active_policies"] == 1
    assert d["pending_payment_policies"] == 1
    assert d["claimed_policies"] == 1
    assert Decimal(d["total_sum_assured_active"]) == Decimal("10000000.00")
    assert Decimal(d["total_annual_premium_active"]) == Decimal("11800.00")
    assert d["pending_underwriting"] == 1
    assert d["open_death_claims"] == 1
    assert d["early_claim_reviews_pending"] == 1
    assert Decimal(d["settled_death_claims_amount"]) == Decimal("8000000.00")


def test_tl_portal_read_pdf_endpoints_and_isolation(db_session, api_client_factory):
    w = _setup_phase5_world(db_session)
    portal_1 = api_client_factory(portal_ctx=w["pu1_ctx"])
    portal_2 = api_client_factory(portal_ctx=w["pu2_ctx"])
    pol_id = str(w["pol_act"].id)
    clm_id = str(w["clm_settled"].id)

    # Portal 1 sees own 3 policies & 2 claims
    res_pols = portal_1.get("/api/v1/customer-portal/term-life/policies")
    assert res_pols.status_code == 200
    assert res_pols.json()["total"] == 3

    res_pol = portal_1.get(f"/api/v1/customer-portal/term-life/policies/{pol_id}")
    assert res_pol.status_code == 200
    assert res_pol.json()["id"] == pol_id

    res_sched = portal_1.get(f"/api/v1/customer-portal/term-life/policies/{pol_id}/schedule-pdf")
    assert res_sched.status_code == 200
    assert res_sched.headers["content-type"].startswith("application/pdf")
    assert res_sched.content.startswith(b"%PDF")

    res_clms = portal_1.get("/api/v1/customer-portal/term-life/claims")
    assert res_clms.status_code == 200
    assert res_clms.json()["total"] == 2

    res_clm = portal_1.get(f"/api/v1/customer-portal/term-life/claims/{clm_id}")
    assert res_clm.status_code == 200
    assert res_clm.json()["id"] == clm_id

    res_tl = portal_1.get(f"/api/v1/customer-portal/term-life/claims/{clm_id}/timeline")
    assert res_tl.status_code == 200
    assert len(res_tl.json()) == 1

    res_pdf = portal_1.get(f"/api/v1/customer-portal/term-life/claims/{clm_id}/settlement-pdf")
    assert res_pdf.status_code == 200
    assert res_pdf.headers["content-type"].startswith("application/pdf")
    assert res_pdf.content.startswith(b"%PDF")

    # Portal 2 gets empty lists and 404 on Portal 1's policy/claim/PDFs
    assert portal_2.get("/api/v1/customer-portal/term-life/policies").json()["total"] == 0
    assert portal_2.get("/api/v1/customer-portal/term-life/claims").json()["total"] == 0
    assert portal_2.get(f"/api/v1/customer-portal/term-life/policies/{pol_id}").status_code == 404
    assert portal_2.get(f"/api/v1/customer-portal/term-life/policies/{pol_id}/schedule-pdf").status_code == 404
    assert portal_2.get(f"/api/v1/customer-portal/term-life/claims/{clm_id}").status_code == 404
    assert portal_2.get(f"/api/v1/customer-portal/term-life/claims/{clm_id}/timeline").status_code == 404
    assert portal_2.get(f"/api/v1/customer-portal/term-life/claims/{clm_id}/settlement-pdf").status_code == 404
