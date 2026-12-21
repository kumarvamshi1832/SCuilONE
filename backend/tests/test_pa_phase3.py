"""Phase 3 tests for Personal Accident (PA) Claims:
- AD (exact nominee split + closes policy to 'claimed')
- PTD, PPD (422 on unknown injury_code), TTD (week cap)
- Dynamic doc checklists
- Doc upload + verify/reject (422 without reason)
- Portal intimation (404 for non-owner)
- Timeline & Settlement Letter PDF (%PDF)
"""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.account import Account
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.industry_pack import IndustryPack
from app.models.insurance import InsCustomer, InsInsurerProfile
from app.models.personal_accident import PaPlan, PaPolicy, PaPolicyNominee, PaProposal
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole
from app.services.pa_claim_service import evaluate_pa_claim_rules


def _setup_pa_claims_world(db_session):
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

    def _make_tenant(slug: str):
        t = Tenant(id=uuid.uuid4(), name=f"PAClm {slug}", industry="insurance_agencies", business_type=None, status="Active")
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
        admin = User(id=uuid.uuid4(), tenant_id=t.id, full_name=f"Admin {slug}", email=f"admin_{slug}@pac.local", password="h", status="Active")
        db_session.add(admin)
        db_session.flush()
        db_session.add(UserRole(user_id=admin.id, role_id=owner_role.id))
        db_session.add(InsInsurerProfile(id=uuid.uuid4(), tenant_id=t.id, company_name=f"GuardPA {slug}", irdai_registration_no=f"IRDAI-{slug.upper()}"))

        acct = Account(id=uuid.uuid4(), tenant_id=t.id, name=f"Fam {slug}", created_by=admin.id)
        db_session.add(acct)
        db_session.flush()
        c1 = Contact(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, full_name="Ravi", email=f"ravi_{slug}@mail.local", created_by=admin.id)
        c2 = Contact(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, full_name="Other", email=f"other_{slug}@mail.local", created_by=admin.id)
        db_session.add_all([c1, c2])
        db_session.flush()
        pu1 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, contact_id=c1.id, email=c1.email, password_hash="h", status="Active")
        pu2 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, contact_id=c2.id, email=c2.email, password_hash="h", status="Active")
        db_session.add_all([pu1, pu2])
        cust1 = InsCustomer(id=uuid.uuid4(), tenant_id=t.id, contact_id=c1.id, account_id=acct.id, full_name="Ravi", phone=f"98711{uuid.uuid4().hex[:5]}", email=c1.email)
        cust2 = InsCustomer(id=uuid.uuid4(), tenant_id=t.id, contact_id=c2.id, account_id=acct.id, full_name="Other", phone=f"98712{uuid.uuid4().hex[:5]}", email=c2.email)
        db_session.add_all([cust1, cust2])
        db_session.flush()

        plan = PaPlan(id=uuid.uuid4(), tenant_id=t.id, name="PA Gold", plan_code=f"PG-{slug}", status="active", sum_insured_options=[1000000], ptd_payout_percent=Decimal("100.00"), ttd_weekly_percent=Decimal("1.00"), ttd_max_weeks=10, ppd_schedule={"loss_of_one_eye": 50, "loss_of_thumb": 25}, is_active=True)
        db_session.add(plan)
        db_session.flush()
        prop = PaProposal(id=uuid.uuid4(), tenant_id=t.id, proposal_number=f"PAP-{slug}", customer_id=cust1.id, plan_id=plan.id, occupation_class="class_1", sum_insured=Decimal("1000000.00"), base_annual_premium=Decimal("2000.00"), final_annual_premium=Decimal("2360.00"), underwriting_status="approved", customer_acceptance_status="accepted")
        db_session.add(prop)
        db_session.flush()
        pol = PaPolicy(
            id=uuid.uuid4(), tenant_id=t.id, policy_number=f"PAPOL-{slug}", proposal_id=prop.id,
            customer_id=cust1.id, plan_id=plan.id, occupation_class="class_1",
            sum_insured=Decimal("1000000.00"), annual_premium=Decimal("2360.00"),
            ptd_payout_percent=Decimal("100.00"), ttd_weekly_percent=Decimal("1.00"), ttd_max_weeks=10,
            ppd_schedule={"loss_of_one_eye": 50, "loss_of_thumb": 25},
            start_date=date(2026, 1, 1), end_date=date(2027, 1, 1), grace_period_end_date=date(2027, 1, 31),
            status="active", payment_status="verified",
        )
        db_session.add(pol)
        db_session.flush()

        n1 = PaPolicyNominee(id=uuid.uuid4(), tenant_id=t.id, policy_id=pol.id, full_name="N1", relation="spouse", share_percent=Decimal("33.33"), bank_account_masked="****1111")
        n2 = PaPolicyNominee(id=uuid.uuid4(), tenant_id=t.id, policy_id=pol.id, full_name="N2", relation="son", share_percent=Decimal("33.33"), bank_account_masked="****2222")
        n3 = PaPolicyNominee(id=uuid.uuid4(), tenant_id=t.id, policy_id=pol.id, full_name="N3", relation="daughter", share_percent=Decimal("33.34"), bank_account_masked="****3333")
        db_session.add_all([n1, n2, n3])
        db_session.commit()

        return {
            "pol": pol,
            "noms": [n1, n2, n3],
            "admin_ctx": {"user_id": str(admin.id), "tenant_id": str(t.id), "role": "Tenant Owner", "email": admin.email},
            "pu1_ctx": {"portal_user_id": pu1.id, "tenant_id": t.id, "account_id": acct.id, "contact_id": c1.id, "email": pu1.email, "linked": {}},
            "pu2_ctx": {"portal_user_id": pu2.id, "tenant_id": t.id, "account_id": acct.id, "contact_id": c2.id, "email": pu2.email, "linked": {}},
        }

    return {"a": _make_tenant(uuid.uuid4().hex[:6]), "b": _make_tenant(uuid.uuid4().hex[:6])}


def test_pa_claim_benefit_calculator_rules(db_session):
    w = _setup_pa_claims_world(db_session)
    pol = w["a"]["pol"]
    noms = w["a"]["noms"]

    # AD: 1,000,000 split across 33.33/33.33/33.34 summing exactly
    ad = evaluate_pa_claim_rules(pol, noms, "accidental_death", date(2026, 5, 1))
    assert ad["payout_amount"] == Decimal("1000000.00")
    assert sum(Decimal(x["payout_amount"]) for x in ad["payout_split"]["nominees"]) == Decimal("1000000.00")
    assert "post_mortem_report" in ad["required_documents"]

    # PTD: 100% of SA
    ptd = evaluate_pa_claim_rules(pol, noms, "ptd", date(2026, 5, 1))
    assert ptd["payout_amount"] == Decimal("1000000.00")
    assert "disability_certificate" in ptd["required_documents"]

    # PPD: loss_of_one_eye = 50% = 500,000; unknown injury_code -> 422
    ppd = evaluate_pa_claim_rules(pol, noms, "ppd", date(2026, 5, 1), injury_code="loss_of_one_eye")
    assert ppd["payout_amount"] == Decimal("500000.00")
    with pytest.raises(HTTPException) as exc:
        evaluate_pa_claim_rules(pol, noms, "ppd", date(2026, 5, 1), injury_code="unknown_injury")
    assert exc.value.status_code == 422

    # TTD: 1% weekly = 10,000/week; 25 weeks capped at max 10 weeks = 100,000
    ttd = evaluate_pa_claim_rules(pol, noms, "ttd", date(2026, 5, 1), disability_weeks=25)
    assert ttd["payout_amount"] == Decimal("100000.00")
    assert ttd["payout_split"]["calculation"]["capped_weeks"] == 10
    assert "doctor_fitness_certificate" in ttd["required_documents"]


def test_pa_claim_lifecycle_docs_portal_settle_pdf_and_isolation(db_session, api_client_factory, monkeypatch):
    w = _setup_pa_claims_world(db_session)
    staff_a = api_client_factory(staff_ctx=w["a"]["admin_ctx"])
    staff_b = api_client_factory(staff_ctx=w["b"]["admin_ctx"])
    portal_1 = api_client_factory(portal_ctx=w["a"]["pu1_ctx"])
    portal_2 = api_client_factory(portal_ctx=w["a"]["pu2_ctx"])
    pol = w["a"]["pol"]

    # Portal non-owner gets 404
    assert (
        portal_2.post(
            "/api/v1/customer-portal/personal-accident/claims",
            json={"policy_id": str(pol.id), "claim_type": "ttd", "reporter_name": "Other User", "reporter_relation": "self", "accident_date": "2026-06-01", "disability_weeks": 2},
        ).status_code
        == 404
    )

    # Portal AD claim intimation
    res_p = portal_1.post(
        "/api/v1/customer-portal/personal-accident/claims",
        json={"policy_id": str(pol.id), "claim_type": "accidental_death", "reporter_name": "N1", "reporter_relation": "spouse", "accident_date": "2026-06-01"},
    )
    assert res_p.status_code == 201, res_p.text
    claim_id = res_p.json()["id"]
    assert res_p.json()["reported_via"] == "portal"
    assert Decimal(res_p.json()["payout_amount"]) == Decimal("1000000.00")

    # Mock Cloudinary upload -> doc defaults
    async def _fake_upload(file, *, tenant_id, folder):
        return file.filename or "fir.pdf", f"https://cdn.example.com/{folder}/fir.pdf"

    monkeypatch.setattr("app.routes.pa_claims.upload_insurance_document", _fake_upload)
    res_up = staff_a.post(
        f"/api/v1/personal-accident/claims/{claim_id}/documents/upload",
        data={"doc_type": "fir_copy"},
        files={"file": ("fir.pdf", b"%PDF-1.4\nfir", "application/pdf")},
    )
    assert res_up.status_code == 200, res_up.text
    assert res_up.json()["status"] == "documents_submitted"
    doc = res_up.json()["documents"][0]
    assert doc["verification_status"] == "pending"
    assert doc["ocr_status"] == "not_run"

    # Reject without reason -> 422
    assert staff_a.post(f"/api/v1/personal-accident/claims/{claim_id}/documents/{doc['id']}/verify", json={"status": "rejected"}).status_code == 422

    # Verify doc
    res_v = staff_a.post(
        f"/api/v1/personal-accident/claims/{claim_id}/documents/{doc['id']}/verify",
        json={"status": "verified", "ocr_summary": {"fir_no": "FIR-101"}},
    )
    assert res_v.status_code == 200
    assert res_v.json()["documents"][0]["verification_status"] == "verified"

    # Query -> approve -> settle (closes policy to 'claimed')
    assert staff_a.post(f"/api/v1/personal-accident/claims/{claim_id}/query", json={"query_message": "Upload PM report"}).status_code == 200
    assert staff_a.post(f"/api/v1/personal-accident/claims/{claim_id}/adjudicate", json={"decision": "approved"}).status_code == 200
    assert staff_a.get(f"/api/v1/personal-accident/claims/{claim_id}/settlement-pdf").status_code == 400

    res_set = staff_a.post(f"/api/v1/personal-accident/claims/{claim_id}/settle", json={"settlement_reference": "NEFT-PA-1"})
    assert res_set.status_code == 200
    assert res_set.json()["status"] == "settled"
    db_session.refresh(pol)
    assert pol.status == "claimed"

    # Timeline & Settlement PDF
    assert len(staff_a.get(f"/api/v1/personal-accident/claims/{claim_id}/timeline").json()) >= 5
    res_pdf = staff_a.get(f"/api/v1/personal-accident/claims/{claim_id}/settlement-pdf")
    assert res_pdf.status_code == 200
    assert res_pdf.headers["content-type"].startswith("application/pdf")
    assert res_pdf.content.startswith(b"%PDF")

    # Cross-tenant isolation -> 404
    assert staff_b.get(f"/api/v1/personal-accident/claims/{claim_id}").status_code == 404
    assert staff_b.get(f"/api/v1/personal-accident/claims/{claim_id}/settlement-pdf").status_code == 404
