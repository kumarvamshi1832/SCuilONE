"""Phase 3 tests for Term Life Death Claims:
- Walk-in & portal intimation + portal/tenant isolation
- Dynamic doc checklist by cause (natural, accidental, suicide)
- <12m suicide 80% premium refund vs >=12m full SA
- <3y vs >=3y Section 45 flags
- Accidental death rider addition
- Exact nominee payout split summing to total (Decimal remainder handling)
- Upload docs, query, adjudicate, settle (closing policy to 'claimed'), timeline, Settlement PDF (%PDF)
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
from app.models.insurance import InsCustomer, InsInsurerProfile
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.term_life import TlPlan, TlPolicy, TlPolicyNominee, TlProposal
from app.models.user import User
from app.models.user_role import UserRole
from app.services.term_life_claim_service import evaluate_death_claim_rules


def _setup_claim_world(db_session):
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
        t = Tenant(
            id=uuid.uuid4(),
            name=f"TL Claims {slug}",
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
            email=f"admin_{slug}@tlc.local",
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
                company_name=f"SecureTerm {slug} Ltd",
                irdai_registration_no=f"IRDAI-{slug.upper()}",
                claims_phone="1800-555-666",
                claims_email=f"claims@{slug}.local",
            )
        )
        acct = Account(id=uuid.uuid4(), tenant_id=t.id, name=f"Family {slug}", created_by=admin.id)
        db_session.add(acct)
        db_session.flush()
        c1 = Contact(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, full_name="Rohan Das", email=f"rohan_{slug}@mail.local", created_by=admin.id)
        c2 = Contact(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, full_name="Other User", email=f"other_{slug}@mail.local", created_by=admin.id)
        db_session.add_all([c1, c2])
        db_session.flush()
        pu1 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, contact_id=c1.id, email=c1.email, password_hash="h", status="Active")
        pu2 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t.id, account_id=acct.id, contact_id=c2.id, email=c2.email, password_hash="h", status="Active")
        db_session.add_all([pu1, pu2])
        cust1 = InsCustomer(id=uuid.uuid4(), tenant_id=t.id, contact_id=c1.id, account_id=acct.id, full_name="Rohan Das", phone=f"98123{uuid.uuid4().hex[:5]}", email=c1.email)
        cust2 = InsCustomer(id=uuid.uuid4(), tenant_id=t.id, contact_id=c2.id, account_id=acct.id, full_name="Other User", phone=f"98124{uuid.uuid4().hex[:5]}", email=c2.email)
        db_session.add_all([cust1, cust2])
        db_session.flush()

        plan = TlPlan(
            id=uuid.uuid4(),
            tenant_id=t.id,
            name="Term Shield",
            plan_code=f"TS-{slug}",
            status="active",
            sum_assured_options=[10000000],
            suicide_clause_months=12,
            contestability_years=3,
            is_active=True,
        )
        db_session.add(plan)
        db_session.flush()

        prop = TlProposal(
            id=uuid.uuid4(),
            tenant_id=t.id,
            proposal_number=f"TLP-{slug}-01",
            customer_id=cust1.id,
            plan_id=plan.id,
            term_years=20,
            sum_assured=Decimal("10000000.00"),
            base_annual_premium=Decimal("10000.00"),
            final_annual_premium=Decimal("11800.00"),
            underwriting_status="approved",
            customer_acceptance_status="accepted",
        )
        db_session.add(prop)
        db_session.flush()

        pol = TlPolicy(
            id=uuid.uuid4(),
            tenant_id=t.id,
            policy_number=f"TLPOL-{slug}-01",
            proposal_id=prop.id,
            customer_id=cust1.id,
            plan_id=plan.id,
            sum_assured=Decimal("10000000.00"),
            term_years=20,
            annual_premium=Decimal("10000.00"),
            selected_riders=[
                {
                    "rider_code": "accidental_death",
                    "name": "Accidental Death Benefit",
                    "payout_type": "fixed",
                    "payout_amount": "2000000.00",
                }
            ],
            start_date=date(2022, 1, 1),
            end_date=date(2042, 1, 1),
            effective_or_revival_date=date(2022, 1, 1),
            grace_period_end_date=date(2042, 1, 31),
            suicide_clause_months=12,
            contestability_years=3,
            status="active",
            payment_status="verified",
        )
        db_session.add(pol)
        db_session.flush()

        nom1 = TlPolicyNominee(
            id=uuid.uuid4(),
            tenant_id=t.id,
            policy_id=pol.id,
            full_name="Nominee One",
            relation="spouse",
            share_percent=Decimal("33.33"),
            bank_account_masked="****1111",
        )
        nom2 = TlPolicyNominee(
            id=uuid.uuid4(),
            tenant_id=t.id,
            policy_id=pol.id,
            full_name="Nominee Two",
            relation="son",
            share_percent=Decimal("33.33"),
            bank_account_masked="****2222",
        )
        nom3 = TlPolicyNominee(
            id=uuid.uuid4(),
            tenant_id=t.id,
            policy_id=pol.id,
            full_name="Nominee Three",
            relation="daughter",
            share_percent=Decimal("33.34"),
            bank_account_masked="****3333",
        )
        db_session.add_all([nom1, nom2, nom3])
        db_session.commit()

        return {
            "tenant": t,
            "admin_ctx": {"user_id": str(admin.id), "tenant_id": str(t.id), "role": "Tenant Owner", "email": admin.email},
            "portal1_ctx": {"portal_user_id": pu1.id, "tenant_id": t.id, "account_id": acct.id, "contact_id": c1.id, "email": pu1.email, "linked": {}},
            "portal2_ctx": {"portal_user_id": pu2.id, "tenant_id": t.id, "account_id": acct.id, "contact_id": c2.id, "email": pu2.email, "linked": {}},
            "pol": pol,
            "nominees": [nom1, nom2, nom3],
        }

    return {"a": _make_tenant(uuid.uuid4().hex[:6]), "b": _make_tenant(uuid.uuid4().hex[:6])}


def test_tl_claim_rules_section45_suicide_rider_and_nominee_split(db_session):
    w = _setup_claim_world(db_session)
    pol = w["a"]["pol"]
    noms = w["a"]["nominees"]

    # 1. < 12m suicide -> 80% of annual_premium (8000.00), early claim, suicide checklist
    r_sui_early = evaluate_death_claim_rules(pol, noms, "suicide", date(2022, 6, 1))
    assert r_sui_early["suicide_clause_triggered"] is True
    assert r_sui_early["early_claim_review_required"] is True
    assert r_sui_early["section_45_protected"] is False
    assert r_sui_early["payout_amount"] == Decimal("8000.00")
    assert set(r_sui_early["required_documents"]) >= {"police_report", "post_mortem_report"}

    # 2. >= 12m and < 3y suicide -> full SA, early_claim_review_required=True
    r_sui_after = evaluate_death_claim_rules(pol, noms, "suicide", date(2023, 6, 1))
    assert r_sui_after["suicide_clause_triggered"] is False
    assert r_sui_after["early_claim_review_required"] is True
    assert r_sui_after["section_45_protected"] is False
    assert r_sui_after["payout_amount"] == Decimal("10000000.00")

    # 3. >= 3y accidental -> Section 45 protected + accidental death rider (10M + 2M = 12M), accidental checklist
    r_acc = evaluate_death_claim_rules(pol, noms, "accidental", date(2025, 2, 1))
    assert r_acc["early_claim_review_required"] is False
    assert r_acc["section_45_protected"] is True
    assert r_acc["payout_amount"] == Decimal("12000000.00")
    assert set(r_acc["required_documents"]) >= {"fir_copy", "post_mortem_report"}

    # Nominee split sums exactly to payout_amount
    split_sum = sum(Decimal(x["payout_amount"]) for x in r_acc["payout_split"]["nominees"])
    assert split_sum == Decimal("12000000.00")

    # 4. Natural checklist
    r_nat = evaluate_death_claim_rules(pol, noms, "natural", date(2025, 2, 1))
    assert r_nat["required_documents"] == [
        "death_certificate",
        "policy_document",
        "nominee_kyc",
        "nominee_bank_proof",
        "medical_summary",
    ]


def test_tl_claim_walkin_portal_lifecycle_settle_pdf_and_isolation(db_session, api_client_factory, monkeypatch):
    w = _setup_claim_world(db_session)
    staff_a = api_client_factory(staff_ctx=w["a"]["admin_ctx"])
    staff_b = api_client_factory(staff_ctx=w["b"]["admin_ctx"])
    portal_1 = api_client_factory(portal_ctx=w["a"]["portal1_ctx"])
    portal_2 = api_client_factory(portal_ctx=w["a"]["portal2_ctx"])
    pol = w["a"]["pol"]

    # Other portal user gets 404
    assert (
        portal_2.post(
            "/api/v1/customer-portal/term-life/claims",
            json={
                "policy_id": str(pol.id),
                "reporter_name": "Intruder",
                "reporter_relation": "other",
                "cause_of_death": "natural",
                "date_of_death": "2025-05-01",
            },
        ).status_code
        == 404
    )

    # Portal nominee/owner intimates claim -> reported_via='portal'
    res_p = portal_1.post(
        "/api/v1/customer-portal/term-life/claims",
        json={
            "policy_id": str(pol.id),
            "reporter_name": "Nominee One",
            "reporter_relation": "spouse",
            "cause_of_death": "accidental",
            "date_of_death": "2025-05-01",
        },
    )
    assert res_p.status_code == 201, res_p.text
    c_portal = res_p.json()
    assert c_portal["reported_via"] == "portal"
    assert c_portal["claim_number"].startswith("TLCLM-")
    assert Decimal(c_portal["payout_amount"]) == Decimal("12000000.00")

    # Staff walk-in intimation also works
    res_w = staff_a.post(
        "/api/v1/term-life/claims",
        json={
            "policy_id": str(pol.id),
            "reporter_name": "Nominee One",
            "reporter_relation": "spouse",
            "cause_of_death": "natural",
            "date_of_death": "2025-05-01",
        },
    )
    assert res_w.status_code == 201
    assert res_w.json()["reported_via"] == "walk_in"

    claim_id = c_portal["id"]

    # Mock Cloudinary upload -> moves intimated -> documents_submitted
    async def _fake_upload(file, *, tenant_id, folder):
        return file.filename or "death_cert.pdf", f"https://cdn.example.com/{folder}/death_cert.pdf"

    monkeypatch.setattr("app.routes.term_life_claims.upload_insurance_document", _fake_upload)
    res_up = staff_a.post(
        f"/api/v1/term-life/claims/{claim_id}/documents/upload",
        data={"doc_type": "death_certificate"},
        files={"file": ("death_cert.pdf", b"%PDF-1.4\ncert", "application/pdf")},
    )
    assert res_up.status_code == 200, res_up.text
    assert res_up.json()["status"] == "documents_submitted"

    # Query -> query_raised
    res_qry = staff_a.post(
        f"/api/v1/term-life/claims/{claim_id}/query",
        json={"query_message": "Please provide FIR copy"},
    )
    assert res_qry.status_code == 200
    assert res_qry.json()["status"] == "query_raised"

    # Adjudicate -> approved
    res_adj = staff_a.post(
        f"/api/v1/term-life/claims/{claim_id}/adjudicate",
        json={"decision": "approved", "note": "Verified all documents"},
    )
    assert res_adj.status_code == 200
    assert res_adj.json()["status"] == "approved"

    # Settlement PDF blocked (400) before settled
    assert staff_a.get(f"/api/v1/term-life/claims/{claim_id}/settlement-pdf").status_code == 400

    # Settle -> settled & closes policy to 'claimed'
    res_set = staff_a.post(
        f"/api/v1/term-life/claims/{claim_id}/settle",
        json={"settlement_reference": "NEFT-TL-999"},
    )
    assert res_set.status_code == 200, res_set.text
    assert res_set.json()["status"] == "settled"
    assert res_set.json()["settlement_reference"] == "NEFT-TL-999"

    db_session.refresh(pol)
    assert pol.status == "claimed"

    # Timeline records every transition
    res_tl = staff_a.get(f"/api/v1/term-life/claims/{claim_id}/timeline")
    assert res_tl.status_code == 200
    statuses = [h["to_status"] for h in res_tl.json()]
    assert statuses == ["intimated", "documents_submitted", "query_raised", "approved", "settled"]

    # Settlement PDF -> %PDF
    res_pdf = staff_a.get(f"/api/v1/term-life/claims/{claim_id}/settlement-pdf")
    assert res_pdf.status_code == 200
    assert res_pdf.headers["content-type"].startswith("application/pdf")
    assert res_pdf.content.startswith(b"%PDF")

    # Tenant B isolation -> 404
    assert staff_b.get(f"/api/v1/term-life/claims/{claim_id}").status_code == 404
    assert staff_b.get(f"/api/v1/term-life/claims/{claim_id}/timeline").status_code == 404
    assert staff_b.get(f"/api/v1/term-life/claims/{claim_id}/settlement-pdf").status_code == 404
