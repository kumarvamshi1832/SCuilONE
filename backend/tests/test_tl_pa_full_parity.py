"""Tests for full Health-to-TermLife/PA parity:
- Free-look cancellation (staff & portal, 422 blank reason, 400 outside 15d window)
- Portal claim document upload (mocked Cloudinary, verification_status='pending', 404 isolation)
- PA annual renewal (staff & portal) & TL/PA renewals-due route
- TL revival (lapsed -> active, resets effective_or_revival_date)
- TL Section 80C Tax Certificate PDF (%PDF, 400 if unpaid, 404 isolation)
- Endorsements (TL & PA create/list/approve/reject, nominee_update & occupation_change)
- Commission ledger auto-accrual on payment verify + payout
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.account import Account
from app.models.agency import Agency
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.industry_pack import IndustryPack
from app.models.insurance import InsCustomer, InsInsurerProfile
from app.models.personal_accident import PaClaim, PaPlan, PaPolicy, PaPolicyNominee, PaProposal
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.term_life import TlDeathClaim, TlPlan, TlPolicy, TlPolicyNominee, TlProposal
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
            default_config={"enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]},
        )
        db_session.add(pack)
        db_session.flush()

    owner_role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    slug = uuid.uuid4().hex[:6]

    def _mk_tenant(tag: str):
        t = Tenant(id=uuid.uuid4(), name=f"FP {tag} {slug}", industry="insurance_agencies", business_type=None, status="Active")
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
        admin = User(id=uuid.uuid4(), tenant_id=t.id, full_name=f"Adm {tag}", email=f"adm_{tag}_{slug}@fp.local", password="h", status="Active")
        db_session.add(admin)
        db_session.flush()
        db_session.add(UserRole(user_id=admin.id, role_id=owner_role.id))
        db_session.add(InsInsurerProfile(id=uuid.uuid4(), tenant_id=t.id, company_name=f"FPCo {tag}", irdai_registration_no=f"IRDAI-{tag}-{slug}"))
        acct = Account(id=uuid.uuid4(), tenant_id=t.id, name=f"Acct {tag}", created_by=admin.id)
        db_session.add(acct)
        db_session.flush()
        return t, admin, acct

    t1, admin1, acct1 = _mk_tenant("T1")
    t2, admin2, _ = _mk_tenant("T2")

    agency = Agency(
        id=uuid.uuid4(),
        agency_code=f"AG-{slug}",
        legal_name=f"Apex {slug}",
        display_name=f"Apex {slug}",
        primary_contact_name="Raj",
        verified_email=f"apex_{slug}@ag.local",
        verified_phone=f"91111{uuid.uuid4().hex[:5]}",
        operating_mode="free_external",
        status="Active",
    )
    db_session.add(agency)
    db_session.flush()

    c1 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, full_name="Alice", email=f"a_{slug}@m.local", created_by=admin1.id)
    c2 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, full_name="Bob", email=f"b_{slug}@m.local", created_by=admin1.id)
    db_session.add_all([c1, c2])
    db_session.flush()

    pu1 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, contact_id=c1.id, email=c1.email, password_hash="h", status="Active")
    pu2 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, contact_id=c2.id, email=c2.email, password_hash="h", status="Active")
    cust1 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c1.id, account_id=acct1.id, full_name="Alice", phone=f"94411{uuid.uuid4().hex[:5]}", email=c1.email, dob=date(1992, 1, 1), gender="female")
    cust2 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c2.id, account_id=acct1.id, full_name="Bob", phone=f"94412{uuid.uuid4().hex[:5]}", email=c2.email, dob=date(1990, 1, 1), gender="male")
    db_session.add_all([pu1, pu2, cust1, cust2])
    db_session.flush()

    today = date.today()
    # Term Life plans/policies
    tl_plan = TlPlan(id=uuid.uuid4(), tenant_id=t1.id, name="TL FP", plan_code=f"TLFP-{slug}", status="active", term_min_years=10, term_max_years=30, sum_assured_options=[5000000], gst_percent=Decimal("18.00"), is_active=True)
    db_session.add(tl_plan)
    db_session.flush()

    def _mk_tl_pol(tag: str, st: str, pmt_st: str, start: date, end: date, fl_end: date, agency_id=None):
        p = TlProposal(
            id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"TLP-{tag}-{slug}", customer_id=cust1.id, plan_id=tl_plan.id,
            agency_id=agency_id, term_years=20, sum_assured=Decimal("5000000.00"), is_smoker=False,
            base_annual_premium=Decimal("10000.00"), riders_total=Decimal("0.00"),
            loading_percent=Decimal("0.00"), loading_amount=Decimal("0.00"), final_annual_premium=Decimal("11800.00"),
            underwriting_status="approved", customer_acceptance_status="accepted",
        )
        db_session.add(p)
        db_session.flush()
        pol = TlPolicy(
            id=uuid.uuid4(), tenant_id=t1.id, policy_number=f"TLPOL-{tag}-{slug}", proposal_id=p.id, customer_id=cust1.id, plan_id=tl_plan.id,
            agency_id=agency_id, sum_assured=Decimal("5000000.00"), term_years=20, annual_premium=Decimal("11800.00"),
            start_date=start, end_date=end, effective_or_revival_date=start, free_look_end_date=fl_end,
            status=st, payment_status=pmt_st,
        )
        db_session.add(pol)
        db_session.flush()
        db_session.add(TlPolicyNominee(id=uuid.uuid4(), tenant_id=t1.id, policy_id=pol.id, full_name="Old Nom", relation="spouse", share_percent=Decimal("100.00")))
        return pol

    tl_active = _mk_tl_pol("ACT", "active", "verified", today, today + timedelta(days=10), today + timedelta(days=15))
    tl_lapsed = _mk_tl_pol("LAP", "lapsed", "verified", today - timedelta(days=400), today - timedelta(days=35), today - timedelta(days=385))
    tl_pend = _mk_tl_pol("PND", "pending_payment", "pending", today, today + timedelta(days=365), today + timedelta(days=15), agency_id=agency.id)

    tl_claim = TlDeathClaim(
        id=uuid.uuid4(), tenant_id=t1.id, claim_number=f"TLCLM-{slug}", policy_id=tl_active.id,
        reported_via="portal", reporter_name="Nom", reporter_relation="spouse", cause_of_death="natural",
        date_of_death=today, status="intimated",
    )
    db_session.add(tl_claim)

    # PA plans/policies
    pa_plan = PaPlan(id=uuid.uuid4(), tenant_id=t1.id, name="PA FP", plan_code=f"PAFP-{slug}", status="active", sum_insured_options=[1000000], gst_percent=Decimal("18.00"), is_active=True)
    db_session.add(pa_plan)
    db_session.flush()

    def _mk_pa_pol(tag: str, st: str, pmt_st: str, start: date, end: date, fl_end: date, agency_id=None):
        p = PaProposal(
            id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"PAP-{tag}-{slug}", customer_id=cust1.id, plan_id=pa_plan.id,
            agency_id=agency_id, occupation_class="class_1", sum_insured=Decimal("1000000.00"),
            base_annual_premium=Decimal("2000.00"), final_annual_premium=Decimal("2360.00"),
            underwriting_status="approved", customer_acceptance_status="accepted",
        )
        db_session.add(p)
        db_session.flush()
        pol = PaPolicy(
            id=uuid.uuid4(), tenant_id=t1.id, policy_number=f"PAPOL-{tag}-{slug}", proposal_id=p.id, customer_id=cust1.id, plan_id=pa_plan.id,
            agency_id=agency_id, occupation_class="class_1", sum_insured=Decimal("1000000.00"), annual_premium=Decimal("2360.00"),
            start_date=start, end_date=end, free_look_end_date=fl_end, status=st, payment_status=pmt_st,
        )
        db_session.add(pol)
        db_session.flush()
        db_session.add(PaPolicyNominee(id=uuid.uuid4(), tenant_id=t1.id, policy_id=pol.id, full_name="Old PA Nom", relation="spouse", share_percent=Decimal("100.00")))
        return pol

    pa_active = _mk_pa_pol("ACT", "active", "verified", today, today + timedelta(days=12), today + timedelta(days=15))
    pa_pend = _mk_pa_pol("PND", "pending_payment", "pending", today, today + timedelta(days=365), today + timedelta(days=15), agency_id=agency.id)

    pa_claim = PaClaim(
        id=uuid.uuid4(), tenant_id=t1.id, claim_number=f"PACLM-{slug}", policy_id=pa_active.id,
        claim_type="ttd", reported_via="portal", reporter_name="Alice", reporter_relation="self",
        accident_date=today, disability_weeks=2, status="intimated",
    )
    db_session.add(pa_claim)
    db_session.commit()

    return {
        "admin1_ctx": {"user_id": str(admin1.id), "tenant_id": str(t1.id), "role": "Tenant Owner", "email": admin1.email},
        "admin2_ctx": {"user_id": str(admin2.id), "tenant_id": str(t2.id), "role": "Tenant Owner", "email": admin2.email},
        "pu1_ctx": {"portal_user_id": pu1.id, "tenant_id": t1.id, "account_id": acct1.id, "contact_id": c1.id, "email": pu1.email, "linked": {}},
        "pu2_ctx": {"portal_user_id": pu2.id, "tenant_id": t1.id, "account_id": acct1.id, "contact_id": c2.id, "email": pu2.email, "linked": {}},
        "tl_active": tl_active, "tl_lapsed": tl_lapsed, "tl_pend": tl_pend, "tl_claim": tl_claim,
        "pa_active": pa_active, "pa_pend": pa_pend, "pa_claim": pa_claim,
    }


def test_full_parity_features_and_isolation(db_session, api_client_factory, monkeypatch):
    from app.routes import pa_claims as pa_claims_routes
    from app.routes import term_life_claims as tl_claims_routes

    async def _fake_upload(file, *, tenant_id, folder):
        return file.filename or "doc.pdf", f"https://cdn.example.com/{folder}/doc.pdf"

    monkeypatch.setattr(tl_claims_routes, "upload_insurance_document", _fake_upload)
    monkeypatch.setattr(pa_claims_routes, "upload_insurance_document", _fake_upload)

    w = _setup_world(db_session)
    staff1 = api_client_factory(staff_ctx=w["admin1_ctx"])
    staff2 = api_client_factory(staff_ctx=w["admin2_ctx"])
    p1 = api_client_factory(portal_ctx=w["pu1_ctx"])
    p2 = api_client_factory(portal_ctx=w["pu2_ctx"])

    # 1. Renewals due (must match before /{policy_id})
    r = staff1.get("/api/v1/term-life/policies/renewals-due?days=30")
    assert r.status_code == 200 and len(r.json()) == 1
    r = staff1.get("/api/v1/personal-accident/policies/renewals-due?days=30")
    assert r.status_code == 200 and len(r.json()) == 1

    # 2. TL Section 80C Tax Certificate PDF (400 if unverified, %PDF if verified, 404 cross-customer)
    assert staff1.get(f"/api/v1/term-life/policies/{w['tl_pend'].id}/tax-certificate-pdf").status_code == 400
    r_pdf = staff1.get(f"/api/v1/term-life/policies/{w['tl_active'].id}/tax-certificate-pdf")
    assert r_pdf.status_code == 200 and r_pdf.content.startswith(b"%PDF")
    assert p1.get(f"/api/v1/customer-portal/term-life/policies/{w['tl_active'].id}/tax-certificate-pdf").status_code == 200
    assert p2.get(f"/api/v1/customer-portal/term-life/policies/{w['tl_active'].id}/tax-certificate-pdf").status_code == 404

    # 3. Portal claim doc upload (TL & PA)
    r = p1.post(
        f"/api/v1/customer-portal/term-life/claims/{w['tl_claim'].id}/documents/upload",
        data={"doc_type": "death_certificate"},
        files={"file": ("dc.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert r.status_code == 200, r.text
    assert r.json()["documents"][0]["verification_status"] == "pending"
    assert p2.post(
        f"/api/v1/customer-portal/term-life/claims/{w['tl_claim'].id}/documents/upload",
        data={"doc_type": "death_certificate"},
        files={"file": ("dc.pdf", b"%PDF-1.4", "application/pdf")},
    ).status_code == 404

    r = p1.post(
        f"/api/v1/customer-portal/personal-accident/claims/{w['pa_claim'].id}/documents/upload",
        data={"doc_type": "fir_copy"},
        files={"file": ("fir.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert r.status_code == 200, r.text
    assert r.json()["documents"][0]["verification_status"] == "pending"
    assert p2.post(
        f"/api/v1/customer-portal/personal-accident/claims/{w['pa_claim'].id}/documents/upload",
        data={"doc_type": "fir_copy"},
        files={"file": ("fir.pdf", b"%PDF-1.4", "application/pdf")},
    ).status_code == 404

    # 4. TL Revival resets effective_or_revival_date
    rev_date = date.today().isoformat()
    r = staff1.post(f"/api/v1/term-life/policies/{w['tl_lapsed'].id}/revive", json={"revival_date": rev_date})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "active"
    assert r.json()["effective_or_revival_date"] == rev_date
    assert staff1.post(f"/api/v1/term-life/policies/{w['tl_active'].id}/revive", json={"revival_date": rev_date}).status_code == 400

    # 5. PA Renew (portal) copies nominees
    r = p1.post(f"/api/v1/customer-portal/personal-accident/policies/{w['pa_active'].id}/renew", json={})
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "pending_payment"
    assert len(r.json()["nominees"]) == 1
    assert p2.post(f"/api/v1/customer-portal/personal-accident/policies/{w['pa_active'].id}/renew", json={}).status_code == 404

    # 6. Endorsements (TL nominee update + PA occupation_change + 422 blank reject)
    end_tl = p1.post(
        f"/api/v1/customer-portal/term-life/policies/{w['tl_active'].id}/endorsements",
        json={"endorsement_type": "nominee_update", "payload": {"nominees": [{"full_name": "New Nom", "relation": "son", "share_percent": 100}]}},
    )
    assert end_tl.status_code == 201, end_tl.text
    end_id = end_tl.json()["id"]
    assert staff1.post(f"/api/v1/term-life/endorsements/{end_id}/decide", json={"decision": "rejected"}).status_code == 422
    r = staff1.post(f"/api/v1/term-life/endorsements/{end_id}/decide", json={"decision": "approved"})
    assert r.status_code == 200, r.text
    assert staff1.get(f"/api/v1/term-life/policies/{w['tl_active'].id}").json()["nominees"][0]["full_name"] == "New Nom"

    end_pa = staff1.post(
        f"/api/v1/personal-accident/policies/{w['pa_active'].id}/endorsements",
        json={"endorsement_type": "occupation_change", "payload": {"occupation_class": "class_3"}},
    )
    assert end_pa.status_code == 201, end_pa.text
    r = staff1.post(f"/api/v1/personal-accident/endorsements/{end_pa.json()['id']}/decide", json={"decision": "approved"})
    assert r.status_code == 200, r.text
    assert staff1.get(f"/api/v1/personal-accident/policies/{w['pa_active'].id}").json()["occupation_class"] == "class_3"

    # 7. Free-look cancel (422 blank reason, 400 after window, 200 inside window)
    assert staff1.post(f"/api/v1/term-life/policies/{w['tl_active'].id}/free-look-cancel", json={"reason": "   "}).status_code == 422
    assert staff1.post(
        f"/api/v1/term-life/policies/{w['tl_active'].id}/free-look-cancel",
        json={"reason": "Too late", "cancel_date": (date.today() + timedelta(days=30)).isoformat()},
    ).status_code == 400
    r = p1.post(f"/api/v1/customer-portal/term-life/policies/{w['tl_active'].id}/free-look-cancel", json={"reason": "Changed mind"})
    assert r.status_code == 200 and r.json()["status"] == "cancelled" and r.json()["is_free_look_cancel"] is True

    r = p1.post(f"/api/v1/customer-portal/personal-accident/policies/{w['pa_active'].id}/free-look-cancel", json={"reason": "Changed mind"})
    assert r.status_code == 200 and r.json()["status"] == "cancelled"

    # 8. Commission Ledger auto-accrual on payment verify + payout
    pmt_tl = staff1.post(
        f"/api/v1/term-life/policies/{w['tl_pend'].id}/payments",
        json={"amount": "11800.00", "payment_mode": "upi", "transaction_reference": "UTR-TL-C1"},
    ).json()
    assert staff1.post(f"/api/v1/term-life/payments/{pmt_tl['id']}/verify", json={"decision": "verified"}).status_code == 200
    led_tl = staff1.get(f"/api/v1/term-life/commissions/ledger?policy_id={w['tl_pend'].id}").json()
    assert len(led_tl) == 1 and led_tl[0]["status"] == "pending"
    assert Decimal(led_tl[0]["commission_amount"]) == Decimal("1000.00")
    r_pay = staff1.post(f"/api/v1/term-life/commissions/ledger/{led_tl[0]['id']}/payout", json={"payout_reference": "PAY-TL-01"})
    assert r_pay.status_code == 200 and r_pay.json()["status"] == "paid"

    pmt_pa = staff1.post(
        f"/api/v1/personal-accident/policies/{w['pa_pend'].id}/payments",
        json={"amount": "2360.00", "payment_mode": "upi", "transaction_reference": "UTR-PA-C1"},
    ).json()
    assert staff1.post(f"/api/v1/personal-accident/payments/{pmt_pa['id']}/verify", json={"decision": "verified"}).status_code == 200
    led_pa = staff1.get(f"/api/v1/personal-accident/commissions/ledger?policy_id={w['pa_pend'].id}").json()
    assert len(led_pa) == 1 and led_pa[0]["status"] == "pending"
    assert Decimal(led_pa[0]["commission_amount"]) == Decimal("200.00")
    r_pay = staff1.post(f"/api/v1/personal-accident/commissions/ledger/{led_pa[0]['id']}/payout", json={"payout_reference": "PAY-PA-01"})
    assert r_pay.status_code == 200 and r_pay.json()["status"] == "paid"

    # Cross-tenant isolation -> empty / 404
    assert staff2.get(f"/api/v1/term-life/commissions/ledger?policy_id={w['tl_pend'].id}").json() == []
    assert staff2.post(f"/api/v1/term-life/commissions/ledger/{led_tl[0]['id']}/payout", json={"payout_reference": "REF-X"}).status_code == 404
