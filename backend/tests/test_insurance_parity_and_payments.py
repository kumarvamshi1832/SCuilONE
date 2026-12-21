"""Insurance Consistency Upgrade tests:
- Mandatory rejection_reason (underwriting & payment) and decline_reason (customer terms) -> 422 if blank
  across Health, Term Life, and Personal Accident.
- TL & PA policy payment ledger: staff record -> portal receipt upload (mocked Cloudinary) -> verify -> active.
- TL & PA walk-in & portal requirements.
- Portal proposal accept/decline with cross-customer and cross-tenant 404 isolation.
"""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.account import Account
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.industry_pack import IndustryPack
from app.models.insurance import InsCustomer, InsInsurerProfile, InsPlan, InsProposal
from app.models.personal_accident import PaPlan, PaPolicy, PaProposal
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.term_life import TlPlan, TlPolicy, TlProposal
from app.models.user import User
from app.models.user_role import UserRole


def _setup_world(db_session):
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
    slug = uuid.uuid4().hex[:6]

    def _mk_tenant(tag: str):
        t = Tenant(id=uuid.uuid4(), name=f"Parity {tag} {slug}", industry="insurance_agencies", business_type=None, status="Active")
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
        admin = User(
            id=uuid.uuid4(),
            tenant_id=t.id,
            full_name=f"Admin {tag}",
            email=f"admin_{tag}_{slug}@parity.local",
            password="h",
            status="Active",
        )
        db_session.add(admin)
        db_session.flush()
        db_session.add(UserRole(user_id=admin.id, role_id=owner_role.id))
        db_session.add(
            InsInsurerProfile(
                id=uuid.uuid4(),
                tenant_id=t.id,
                company_name=f"ParityCo {tag}",
                irdai_registration_no=f"IRDAI-{tag}-{slug}",
            )
        )
        acct = Account(id=uuid.uuid4(), tenant_id=t.id, name=f"Acct {tag}", created_by=admin.id)
        db_session.add(acct)
        db_session.flush()
        return t, admin, acct

    t1, admin1, acct1 = _mk_tenant("T1")
    t2, admin2, acct2 = _mk_tenant("T2")

    c1 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, full_name="Alice", email=f"alice_{slug}@m.local", created_by=admin1.id)
    c2 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, full_name="Bob", email=f"bob_{slug}@m.local", created_by=admin1.id)
    db_session.add_all([c1, c2])
    db_session.flush()

    pu1 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, contact_id=c1.id, email=c1.email, password_hash="h", status="Active")
    pu2 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, contact_id=c2.id, email=c2.email, password_hash="h", status="Active")
    db_session.add_all([pu1, pu2])

    cust1 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c1.id, account_id=acct1.id, full_name="Alice", phone=f"97711{uuid.uuid4().hex[:5]}", email=c1.email)
    cust2 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c2.id, account_id=acct1.id, full_name="Bob", phone=f"97712{uuid.uuid4().hex[:5]}", email=c2.email)
    db_session.add_all([cust1, cust2])
    db_session.flush()

    # Health plan + approved proposal
    ins_plan = InsPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="Health Parity", plan_code=f"HP-{slug}",
        plan_type="individual", status="active", sum_insured_options=[500000], is_active=True,
    )
    db_session.add(ins_plan)
    db_session.flush()
    ins_prop = InsProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"INSP-{slug}",
        customer_id=cust1.id, plan_id=ins_plan.id,
        base_payable=Decimal("10000.00"), loading_percent=Decimal("0.00"),
        loading_amount=Decimal("0.00"), final_payable=Decimal("10000.00"),
        underwriting_status="approved", customer_acceptance_status="pending",
    )
    db_session.add(ins_prop)

    # Term Life plan, submitted/approved proposals, pending_payment policy
    tl_plan = TlPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="TL Parity", plan_code=f"TLP-{slug}",
        status="active", term_min_years=10, term_max_years=30, sum_assured_options=[5000000], is_active=True,
    )
    db_session.add(tl_plan)
    db_session.flush()
    tl_sub = TlProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"TLPSUB-{slug}",
        customer_id=cust1.id, plan_id=tl_plan.id, term_years=20, sum_assured=Decimal("5000000.00"),
        is_smoker=False, base_annual_premium=Decimal("12000.00"), riders_total=Decimal("0.00"),
        loading_percent=Decimal("0.00"), loading_amount=Decimal("0.00"), final_annual_premium=Decimal("14160.00"),
        underwriting_status="submitted", customer_acceptance_status="pending",
    )
    tl_app = TlProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"TLPAPP-{slug}",
        customer_id=cust1.id, plan_id=tl_plan.id, term_years=20, sum_assured=Decimal("5000000.00"),
        is_smoker=False, base_annual_premium=Decimal("12000.00"), riders_total=Decimal("0.00"),
        loading_percent=Decimal("0.00"), loading_amount=Decimal("0.00"), final_annual_premium=Decimal("14160.00"),
        underwriting_status="approved", customer_acceptance_status="pending",
    )
    tl_pol_prop = TlProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"TLPPOL-{slug}",
        customer_id=cust1.id, plan_id=tl_plan.id, term_years=20, sum_assured=Decimal("5000000.00"),
        is_smoker=False, base_annual_premium=Decimal("12000.00"), riders_total=Decimal("0.00"),
        loading_percent=Decimal("0.00"), loading_amount=Decimal("0.00"), final_annual_premium=Decimal("14160.00"),
        underwriting_status="approved", customer_acceptance_status="accepted",
    )
    db_session.add_all([tl_sub, tl_app, tl_pol_prop])
    db_session.flush()
    tl_pol = TlPolicy(
        id=uuid.uuid4(), tenant_id=t1.id, policy_number=f"TLPOL-{slug}", proposal_id=tl_pol_prop.id,
        customer_id=cust1.id, plan_id=tl_plan.id, sum_assured=Decimal("5000000.00"),
        term_years=20, annual_premium=Decimal("14160.00"),
        start_date=date(2026, 1, 1), end_date=date(2046, 1, 1), effective_or_revival_date=date(2026, 1, 1),
        status="pending_payment", payment_status="pending",
    )
    db_session.add(tl_pol)

    # PA plan, submitted/approved proposals, pending_payment policy
    pa_plan = PaPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="PA Parity", plan_code=f"PAP-{slug}",
        status="active", sum_insured_options=[1000000], is_active=True,
    )
    db_session.add(pa_plan)
    db_session.flush()
    pa_sub = PaProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"PAPSUB-{slug}",
        customer_id=cust1.id, plan_id=pa_plan.id, occupation_class="class_1",
        sum_insured=Decimal("1000000.00"), base_annual_premium=Decimal("2000.00"),
        final_annual_premium=Decimal("2360.00"), underwriting_status="submitted", customer_acceptance_status="pending",
    )
    pa_app = PaProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"PAPAPP-{slug}",
        customer_id=cust1.id, plan_id=pa_plan.id, occupation_class="class_1",
        sum_insured=Decimal("1000000.00"), base_annual_premium=Decimal("2000.00"),
        final_annual_premium=Decimal("2360.00"), underwriting_status="approved", customer_acceptance_status="pending",
    )
    pa_pol_prop = PaProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"PAPPOL-{slug}",
        customer_id=cust1.id, plan_id=pa_plan.id, occupation_class="class_1",
        sum_insured=Decimal("1000000.00"), base_annual_premium=Decimal("2000.00"),
        final_annual_premium=Decimal("2360.00"), underwriting_status="approved", customer_acceptance_status="accepted",
    )
    db_session.add_all([pa_sub, pa_app, pa_pol_prop])
    db_session.flush()
    pa_pol = PaPolicy(
        id=uuid.uuid4(), tenant_id=t1.id, policy_number=f"PAPOL-{slug}", proposal_id=pa_pol_prop.id,
        customer_id=cust1.id, plan_id=pa_plan.id, occupation_class="class_1",
        sum_insured=Decimal("1000000.00"), annual_premium=Decimal("2360.00"),
        start_date=date(2026, 1, 1), end_date=date(2027, 1, 1),
        status="pending_payment", payment_status="pending",
    )
    db_session.add(pa_pol)
    db_session.commit()

    return {
        "admin1_ctx": {"user_id": str(admin1.id), "tenant_id": str(t1.id), "role": "Tenant Owner", "email": admin1.email},
        "admin2_ctx": {"user_id": str(admin2.id), "tenant_id": str(t2.id), "role": "Tenant Owner", "email": admin2.email},
        "pu1_ctx": {"portal_user_id": pu1.id, "tenant_id": t1.id, "account_id": acct1.id, "contact_id": c1.id, "email": pu1.email, "linked": {}},
        "pu2_ctx": {"portal_user_id": pu2.id, "tenant_id": t1.id, "account_id": acct1.id, "contact_id": c2.id, "email": pu2.email, "linked": {}},
        "cust1": cust1, "cust2": cust2,
        "ins_prop": ins_prop,
        "tl_sub": tl_sub, "tl_app": tl_app, "tl_pol": tl_pol,
        "pa_sub": pa_sub, "pa_app": pa_app, "pa_pol": pa_pol,
    }


def test_mandatory_reasons_health_tl_pa(db_session, api_client_factory):
    w = _setup_world(db_session)
    staff = api_client_factory(staff_ctx=w["admin1_ctx"])

    # Health decline without reason -> 422
    r = staff.post(
        f"/api/v1/insurance/proposals/{w['ins_prop'].id}/customer-terms",
        json={"decision": "declined"},
    )
    assert r.status_code == 422, r.text
    r = staff.post(
        f"/api/v1/insurance/proposals/{w['ins_prop'].id}/customer-terms",
        json={"decision": "declined", "decline_reason": "Premium too high"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["decline_reason"] == "Premium too high"

    # TL underwriting reject without reason -> 422
    r = staff.post(
        f"/api/v1/term-life/proposals/{w['tl_sub'].id}/underwriting-decision",
        json={"decision": "rejected", "rejection_reason": "   "},
    )
    assert r.status_code == 422, r.text
    r = staff.post(
        f"/api/v1/term-life/proposals/{w['tl_sub'].id}/underwriting-decision",
        json={"decision": "rejected", "rejection_reason": "Incomplete medical disclosures"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["rejection_reason"] == "Incomplete medical disclosures"

    # PA underwriting reject without reason -> 422
    r = staff.post(
        f"/api/v1/personal-accident/proposals/{w['pa_sub'].id}/underwriting-decision",
        json={"decision": "rejected"},
    )
    assert r.status_code == 422, r.text
    r = staff.post(
        f"/api/v1/personal-accident/proposals/{w['pa_sub'].id}/underwriting-decision",
        json={"decision": "rejected", "rejection_reason": "High-risk occupation exclusion"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["rejection_reason"] == "High-risk occupation exclusion"


def test_tl_and_pa_payment_ledger_and_portal_upload(db_session, api_client_factory, monkeypatch):
    from app.routes import pa_claims as pa_claims_routes
    from app.routes import term_life_claims as tl_claims_routes

    async def _fake_upload(file, *, tenant_id, folder):
        return file.filename or "receipt.pdf", f"https://cdn.example.com/{folder}/receipt.pdf"

    monkeypatch.setattr(tl_claims_routes, "upload_insurance_document", _fake_upload)
    monkeypatch.setattr(pa_claims_routes, "upload_insurance_document", _fake_upload)

    w = _setup_world(db_session)
    staff1 = api_client_factory(staff_ctx=w["admin1_ctx"])
    staff2 = api_client_factory(staff_ctx=w["admin2_ctx"])
    portal1 = api_client_factory(portal_ctx=w["pu1_ctx"])
    portal2 = api_client_factory(portal_ctx=w["pu2_ctx"])

    # Portal receipt upload (TL) creates under_verification entry
    r = portal1.post(
        f"/api/v1/customer-portal/term-life/policies/{w['tl_pol'].id}/payments/upload",
        data={"amount": "14160.00", "payment_mode": "upi", "transaction_reference": "UTR-TL-001"},
        files={"file": ("tl_receipt.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )
    assert r.status_code == 201, r.text
    tl_pmt = r.json()
    assert tl_pmt["status"] == "under_verification"
    assert "tl_payments/receipt.pdf" in tl_pmt["receipt_url"]

    # Cross-customer upload -> 404
    r = portal2.post(
        f"/api/v1/customer-portal/term-life/policies/{w['tl_pol'].id}/payments/upload",
        data={"amount": "14160.00", "payment_mode": "upi", "transaction_reference": "UTR-BAD"},
        files={"file": ("bad.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert r.status_code == 404

    # Staff reject without reason -> 422; then verify -> policy active
    r = staff1.post(
        f"/api/v1/term-life/payments/{tl_pmt['id']}/verify",
        json={"decision": "rejected"},
    )
    assert r.status_code == 422, r.text
    r = staff1.post(
        f"/api/v1/term-life/payments/{tl_pmt['id']}/verify",
        json={"decision": "verified", "notes": "UTR matched"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "verified"

    r_pol = staff1.get(f"/api/v1/term-life/policies/{w['tl_pol'].id}")
    assert r_pol.status_code == 200
    assert r_pol.json()["status"] == "active"
    assert r_pol.json()["payment_status"] == "verified"

    # PA staff record -> reject with reason -> portal upload -> verify
    r = staff1.post(
        f"/api/v1/personal-accident/policies/{w['pa_pol'].id}/payments",
        json={"amount": "2360.00", "payment_mode": "neft", "transaction_reference": "NEFT-PA-1"},
    )
    assert r.status_code == 201, r.text
    pa_pmt1 = r.json()
    r = staff1.post(
        f"/api/v1/personal-accident/payments/{pa_pmt1['id']}/verify",
        json={"decision": "rejected", "rejection_reason": "UTR not found in bank"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "rejected"
    assert r.json()["rejection_reason"] == "UTR not found in bank"

    r = portal1.post(
        f"/api/v1/customer-portal/personal-accident/policies/{w['pa_pol'].id}/payments/upload",
        data={"amount": "2360.00", "payment_mode": "upi", "transaction_reference": "UPI-PA-2"},
        files={"file": ("pa_receipt.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )
    assert r.status_code == 201, r.text
    pa_pmt2 = r.json()

    r = staff1.get(f"/api/v1/personal-accident/policies/{w['pa_pol'].id}/payments")
    assert r.status_code == 200
    assert len(r.json()) == 2
    r = staff1.post(
        f"/api/v1/personal-accident/payments/{pa_pmt2['id']}/verify",
        json={"decision": "verified"},
    )
    assert r.status_code == 200
    assert staff1.get(f"/api/v1/personal-accident/policies/{w['pa_pol'].id}").json()["status"] == "active"

    # Cross-tenant isolation -> 404
    assert staff2.get(f"/api/v1/term-life/policies/{w['tl_pol'].id}/payments").status_code == 404
    assert staff2.get(f"/api/v1/personal-accident/policies/{w['pa_pol'].id}/payments").status_code == 404


def test_requirements_and_portal_proposal_decisions(db_session, api_client_factory):
    w = _setup_world(db_session)
    staff1 = api_client_factory(staff_ctx=w["admin1_ctx"])
    portal1 = api_client_factory(portal_ctx=w["pu1_ctx"])
    portal2 = api_client_factory(portal_ctx=w["pu2_ctx"])

    # Walk-in requirements
    r = staff1.post(
        "/api/v1/term-life/requirements",
        json={"customer_id": str(w["cust1"].id), "requested_cover_amount": "10000000", "term_years": 25, "is_smoker": False},
    )
    assert r.status_code == 201, r.text
    assert r.json()["source"] == "walk_in"
    assert r.json()["requirement_number"].startswith("TLREQ-")

    r = staff1.post(
        "/api/v1/personal-accident/requirements",
        json={"customer_id": str(w["cust1"].id), "requested_cover_amount": "2000000", "occupation_class": "class_2"},
    )
    assert r.status_code == 201, r.text
    assert r.json()["source"] == "walk_in"
    assert r.json()["requirement_number"].startswith("PAREQ-")

    # Portal requirements
    r = portal1.post(
        "/api/v1/customer-portal/term-life/requirements",
        json={"requested_cover_amount": "7500000", "term_years": 20},
    )
    assert r.status_code == 201, r.text
    assert r.json()["source"] == "portal"
    assert portal1.get("/api/v1/customer-portal/term-life/requirements").json()["total"] == 2

    r = portal1.post(
        "/api/v1/customer-portal/personal-accident/requirements",
        json={"requested_cover_amount": "1500000", "occupation_class": "class_1"},
    )
    assert r.status_code == 201, r.text
    assert r.json()["source"] == "portal"
    assert portal1.get("/api/v1/customer-portal/personal-accident/requirements").json()["total"] == 2

    # Portal proposal decision: decline requires reason (422), then succeeds
    r = portal1.post(
        f"/api/v1/customer-portal/term-life/proposals/{w['tl_app'].id}/decision",
        json={"decision": "declined"},
    )
    assert r.status_code == 422, r.text
    r = portal1.post(
        f"/api/v1/customer-portal/term-life/proposals/{w['tl_app'].id}/decision",
        json={"decision": "declined", "decline_reason": "Found lower quote"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["decline_reason"] == "Found lower quote"

    r = portal1.post(
        f"/api/v1/customer-portal/personal-accident/proposals/{w['pa_app'].id}/decision",
        json={"decision": "accepted"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["customer_acceptance_status"] == "accepted"

    # Cross-customer isolation -> 404 & empty list
    assert portal2.get("/api/v1/customer-portal/term-life/requirements").json()["total"] == 0
    assert portal2.post(
        f"/api/v1/customer-portal/term-life/proposals/{w['tl_app'].id}/decision",
        json={"decision": "accepted"},
    ).status_code == 404
    assert portal2.post(
        f"/api/v1/customer-portal/personal-accident/proposals/{w['pa_app'].id}/decision",
        json={"decision": "accepted"},
    ).status_code == 404
