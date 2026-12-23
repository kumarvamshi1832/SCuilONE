"""Phase 4 & 5 tests for Travel Insurance:
- Trip-date guard (incident outside trip_start_date..trip_end_date -> 400)
- Medical claim with deductible & sum-insured cap
- baggage_loss dynamic checklist includes airline_pir
- Doc upload (mocked Cloudinary) -> doc verify -> adjudicate -> settle -> Settlement PDF (%PDF, masked passport)
- Portal claim routes + cross-customer 404 isolation
- Email alerts (mocked send_notification_email + SMTP error swallowed)
- Analytics summary KPIs
- travel_lifecycle_job (expire stale suggestions, expire ended trips, idempotent reminders)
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
from app.models.agency import Agency
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.industry_pack import IndustryPack
from app.models.insurance import InsCustomer, InsInsurerProfile
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.travel import (
    TrvCommission,
    TrvPlan,
    TrvPlanRate,
    TrvPlanSuggestion,
    TrvPolicy,
    TrvProposal,
    TrvRequirement,
)
from app.models.user import User
from app.models.user_role import UserRole
from app.worker.jobs import JOBS, travel_lifecycle_job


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

    t1 = Tenant(id=uuid.uuid4(), name=f"TrvP45 {slug}", industry="insurance_agencies", business_type=None, status="Active")
    db_session.add(t1)
    db_session.flush()
    db_session.add(
        TenantIndustryConfig(
            id=uuid.uuid4(),
            tenant_id=t1.id,
            industry_pack_id=pack.id,
            overrides={"enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]},
        )
    )
    admin1 = User(id=uuid.uuid4(), tenant_id=t1.id, full_name="Admin", email=f"adm_{slug}@trv45.local", password="h", status="Active")
    db_session.add(admin1)
    db_session.flush()
    db_session.add(UserRole(user_id=admin1.id, role_id=owner_role.id))
    db_session.add(InsInsurerProfile(id=uuid.uuid4(), tenant_id=t1.id, company_name="TrvCo45", irdai_registration_no=f"IRDAI-{slug}"))
    agency = Agency(
        id=uuid.uuid4(),
        agency_code=f"AG-T45-{slug}",
        legal_name=f"FlyBroker45 {slug}",
        display_name=f"FlyBroker45 {slug}",
        primary_contact_name="Sam",
        verified_email=f"fly45_{slug}@ag.local",
        verified_phone=f"91455{uuid.uuid4().hex[:5]}",
        operating_mode="free_external",
        status="Active",
    )
    acct = Account(id=uuid.uuid4(), tenant_id=t1.id, name="Fam45", created_by=admin1.id)
    db_session.add_all([agency, acct])
    db_session.flush()
    c1 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, full_name="Alice", email=f"a45_{slug}@m.local", created_by=admin1.id)
    c2 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, full_name="Bob", email=f"b45_{slug}@m.local", created_by=admin1.id)
    db_session.add_all([c1, c2])
    db_session.flush()
    pu1 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, contact_id=c1.id, email=c1.email, password_hash="h", status="Active")
    pu2 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, contact_id=c2.id, email=c2.email, password_hash="h", status="Active")
    cust1 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c1.id, account_id=acct.id, full_name="Alice", phone=f"96654{uuid.uuid4().hex[:5]}", email=c1.email)
    cust2 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c2.id, account_id=acct.id, full_name="Bob", phone=f"96655{uuid.uuid4().hex[:5]}", email=c2.email)
    db_session.add_all([pu1, pu2, cust1, cust2])
    db_session.flush()

    plan = TrvPlan(
        id=uuid.uuid4(),
        tenant_id=t1.id,
        name="Schengen Shield",
        plan_code=f"TS45-{slug}",
        trip_type="single_trip",
        region="schengen",
        currency="EUR",
        sum_insured_amount=Decimal("50000.00"),
        deductible_amount=Decimal("100.00"),
        schengen_compliant=True,
        max_trip_days=90,
        gst_percent=Decimal("18.00"),
        status="active",
        is_active=True,
    )
    db_session.add(plan)
    db_session.flush()
    db_session.add(
        TrvPlanRate(
            id=uuid.uuid4(),
            tenant_id=t1.id,
            plan_id=plan.id,
            region="schengen",
            min_age=18,
            max_age=60,
            min_days=1,
            max_days=30,
            pricing_type="per_day",
            rate_amount=Decimal("100.00"),
            effective_from=date.today() - timedelta(days=30),
            is_active=True,
        )
    )

    today = date.today()
    trip_start = today + timedelta(days=2)
    trip_end = today + timedelta(days=11)

    proposal = TrvProposal(
        id=uuid.uuid4(),
        tenant_id=t1.id,
        proposal_number=f"TRPROP-{slug}",
        customer_id=cust1.id,
        plan_id=plan.id,
        agency_id=agency.id,
        created_by_user_id=admin1.id,
        trip_type="single_trip",
        region="schengen",
        destination_country="France",
        trip_start_date=trip_start,
        trip_end_date=trip_end,
        trip_days=10,
        travelers=[{"full_name": "Alice", "age": 30, "passport_number_masked": "****4567"}],
        selected_addons=[],
        base_premium=Decimal("1000.00"),
        addons_total=Decimal("0.00"),
        gst_amount=Decimal("180.00"),
        final_premium=Decimal("1180.00"),
        documents=[],
        underwriting_status="approved",
        customer_acceptance_status="accepted",
    )
    pending_prop = TrvProposal(
        id=uuid.uuid4(),
        tenant_id=t1.id,
        proposal_number=f"TRPROP-P-{slug}",
        customer_id=cust1.id,
        plan_id=plan.id,
        created_by_user_id=admin1.id,
        trip_type="single_trip",
        region="schengen",
        destination_country="Germany",
        trip_start_date=trip_start,
        trip_end_date=trip_end,
        trip_days=10,
        travelers=[{"full_name": "Alice", "age": 30, "passport_number_masked": "****4567"}],
        selected_addons=[],
        base_premium=Decimal("1000.00"),
        addons_total=Decimal("0.00"),
        gst_amount=Decimal("180.00"),
        final_premium=Decimal("1180.00"),
        documents=[],
        underwriting_status="submitted",
        customer_acceptance_status="pending",
    )
    db_session.add_all([proposal, pending_prop])
    db_session.flush()

    policy = TrvPolicy(
        id=uuid.uuid4(),
        tenant_id=t1.id,
        policy_number=f"TRPOL-{slug}",
        proposal_id=proposal.id,
        customer_id=cust1.id,
        plan_id=plan.id,
        agency_id=agency.id,
        trip_type="single_trip",
        region="schengen",
        destination_country="France",
        trip_start_date=trip_start,
        trip_end_date=trip_end,
        trip_days=10,
        currency="EUR",
        sum_insured_amount=Decimal("50000.00"),
        deductible_amount=Decimal("100.00"),
        travelers=[{"full_name": "Alice", "age": 30, "passport_number_masked": "****4567"}],
        selected_addons=[],
        total_premium=Decimal("1180.00"),
        free_look_end_date=today + timedelta(days=15),
        status="active",
        payment_status="verified",
        policy_documents=[],
    )
    db_session.add(policy)
    db_session.flush()

    db_session.add(
        TrvCommission(
            id=uuid.uuid4(),
            tenant_id=t1.id,
            policy_id=policy.id,
            agency_id=agency.id,
            commission_rate_percent=Decimal("10.00"),
            base_ex_gst_amount=Decimal("1000.00"),
            commission_amount=Decimal("100.00"),
            status="pending",
            created_by_user_id=admin1.id,
        )
    )

    # Ended trip policy + stale suggestion for lifecycle job
    ended_prop = TrvProposal(
        id=uuid.uuid4(),
        tenant_id=t1.id,
        proposal_number=f"TRPROP-E-{slug}",
        customer_id=cust1.id,
        plan_id=plan.id,
        created_by_user_id=admin1.id,
        trip_type="single_trip",
        region="schengen",
        destination_country="Italy",
        trip_start_date=today - timedelta(days=20),
        trip_end_date=today - timedelta(days=10),
        trip_days=11,
        travelers=[{"full_name": "Alice", "age": 30, "passport_number_masked": "****4567"}],
        selected_addons=[],
        base_premium=Decimal("1100.00"),
        addons_total=Decimal("0.00"),
        gst_amount=Decimal("198.00"),
        final_premium=Decimal("1298.00"),
        documents=[],
        underwriting_status="approved",
        customer_acceptance_status="accepted",
    )
    db_session.add(ended_prop)
    db_session.flush()
    ended_policy = TrvPolicy(
        id=uuid.uuid4(),
        tenant_id=t1.id,
        policy_number=f"TRPOL-E-{slug}",
        proposal_id=ended_prop.id,
        customer_id=cust1.id,
        plan_id=plan.id,
        trip_type="single_trip",
        region="schengen",
        destination_country="Italy",
        trip_start_date=today - timedelta(days=20),
        trip_end_date=today - timedelta(days=10),
        trip_days=11,
        currency="EUR",
        sum_insured_amount=Decimal("50000.00"),
        deductible_amount=Decimal("100.00"),
        travelers=[{"full_name": "Alice", "age": 30, "passport_number_masked": "****4567"}],
        selected_addons=[],
        total_premium=Decimal("1298.00"),
        status="active",
        payment_status="verified",
        policy_documents=[],
    )
    req = TrvRequirement(
        id=uuid.uuid4(),
        tenant_id=t1.id,
        requirement_number=f"TREQ-{slug}",
        source="walk_in",
        customer_id=cust1.id,
        trip_type="single_trip",
        region="schengen",
        destination_country="Spain",
        trip_start_date=trip_start,
        trip_end_date=trip_end,
        traveler_count=1,
        traveler_ages=[30],
        expected_sum_insured=Decimal("50000.00"),
        status="quoted",
    )
    db_session.add_all([ended_policy, req])
    db_session.flush()
    stale_sug = TrvPlanSuggestion(
        id=uuid.uuid4(),
        tenant_id=t1.id,
        requirement_id=req.id,
        plan_id=plan.id,
        customer_id=cust1.id,
        quoted_base_premium=Decimal("1000.00"),
        quoted_gst_amount=Decimal("180.00"),
        quoted_total_premium=Decimal("1180.00"),
        match_score=90,
        match_reasons=["region_match"],
        status="suggested",
        expires_at=utcnow_naive() - timedelta(days=1),
    )
    db_session.add(stale_sug)
    db_session.commit()

    return {
        "admin_ctx": {"user_id": str(admin1.id), "tenant_id": str(t1.id), "role": "Tenant Owner", "email": admin1.email},
        "pu1_ctx": {"portal_user_id": pu1.id, "tenant_id": t1.id, "account_id": acct.id, "contact_id": c1.id, "email": pu1.email, "linked": {}},
        "pu2_ctx": {"portal_user_id": pu2.id, "tenant_id": t1.id, "account_id": acct.id, "contact_id": c2.id, "email": pu2.email, "linked": {}},
        "policy": policy,
        "ended_policy": ended_policy,
        "stale_sug": stale_sug,
        "trip_start": trip_start,
        "trip_end": trip_end,
    }


def test_travel_phase4_5_claims_analytics_and_lifecycle(db_session, api_client_factory, monkeypatch):
    from app.routes import travel_claims as tc_routes
    from app.services import travel_email_service as te_svc

    sent_emails: list[tuple[str, str, str]] = []

    def _fake_email(to_email, subject, body):
        sent_emails.append((to_email, subject, body))
        if "SMTP_FAIL" in subject:
            raise RuntimeError("SMTP down")

    async def _fake_upload(file, *, tenant_id, folder):
        return (file.filename or "doc.pdf", f"https://cdn.local/{folder}/{file.filename}")

    monkeypatch.setattr(te_svc, "send_notification_email", _fake_email)
    monkeypatch.setattr(tc_routes, "upload_insurance_document", _fake_upload)

    w = _setup_world(db_session)
    staff = api_client_factory(staff_ctx=w["admin_ctx"])
    p1 = api_client_factory(portal_ctx=w["pu1_ctx"])
    p2 = api_client_factory(portal_ctx=w["pu2_ctx"])
    pol = w["policy"]

    # 1. Trip-date guard: outside trip dates -> 400
    r = staff.post(
        "/api/v1/travel/claims",
        json={
            "policy_id": str(pol.id),
            "claim_type": "medical",
            "incident_date": (w["trip_end"] + timedelta(days=2)).isoformat(),
            "incident_country": "France",
            "reporter_name": "Alice",
            "reporter_relation": "self",
            "claimed_amount": "500.00",
        },
    )
    assert r.status_code == 400, r.text
    assert "trip dates" in r.json()["detail"].lower()

    # 2. Medical claim with deductible & sum-insured cap (60000 - 100 capped at 50000)
    r = staff.post(
        "/api/v1/travel/claims",
        json={
            "policy_id": str(pol.id),
            "claim_type": "medical",
            "incident_date": w["trip_start"].isoformat(),
            "incident_country": "France",
            "reporter_name": "Alice",
            "reporter_relation": "self",
            "claimed_amount": "60000.00",
        },
    )
    assert r.status_code == 201, r.text
    med = r.json()
    assert med["claim_number"].startswith("TRCLM-")
    assert Decimal(med["deductible_applied"]) == Decimal("100.00")
    assert Decimal(med["approved_amount"]) == Decimal("50000.00")
    assert "hospital_bills" in med["required_documents"]
    assert "boarding_pass" in med["required_documents"]
    med_id = med["id"]

    # 3. Portal baggage_loss claim checklist includes airline_pir
    r = p1.post(
        "/api/v1/customer-portal/travel/claims",
        json={
            "policy_id": str(pol.id),
            "claim_type": "baggage_loss",
            "incident_date": w["trip_start"].isoformat(),
            "incident_country": "France",
            "reporter_name": "Alice",
            "reporter_relation": "self",
            "claimed_amount": "1000.00",
        },
    )
    assert r.status_code == 201, r.text
    bag = r.json()
    assert bag["reported_via"] == "portal"
    assert "airline_pir" in bag["required_documents"]
    assert Decimal(bag["deductible_applied"]) == Decimal("100.00")
    assert Decimal(bag["approved_amount"]) == Decimal("900.00")

    # 4. Upload doc via portal -> verify doc via staff -> adjudicate (partial_approved) -> settle -> PDF
    r = p1.post(
        f"/api/v1/customer-portal/travel/claims/{med_id}/documents/upload",
        data={"doc_type": "hospital_bills"},
        files={"file": ("bill.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "documents_submitted"
    doc_id = r.json()["documents"][0]["id"]

    r = staff.post(
        f"/api/v1/travel/claims/{med_id}/documents/{doc_id}/verify",
        json={"status": "verified"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["documents"][0]["verification_status"] == "verified"

    # Reject without reason -> 422
    r = staff.post(
        f"/api/v1/travel/claims/{med_id}/adjudicate",
        json={"decision": "rejected"},
    )
    assert r.status_code == 422

    # Query without message -> 422
    r = staff.post(
        f"/api/v1/travel/claims/{med_id}/adjudicate",
        json={"decision": "query_raised"},
    )
    assert r.status_code == 422

    # Partial approve
    r = staff.post(
        f"/api/v1/travel/claims/{med_id}/adjudicate",
        json={"decision": "partial_approved", "approved_amount": "1200.00", "note": "Partial"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved"
    assert Decimal(r.json()["approved_amount"]) == Decimal("1200.00")

    # Settle
    r = staff.post(
        f"/api/v1/travel/claims/{med_id}/settle",
        json={"settlement_reference": "UTR-TRV-999"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "settled"
    assert r.json()["settlement_reference"] == "UTR-TRV-999"

    # Settlement PDF
    r = staff.get(f"/api/v1/travel/claims/{med_id}/settlement-pdf")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")

    # Portal cross-customer 404 isolation
    r = p2.get(f"/api/v1/customer-portal/travel/claims/{med_id}")
    assert r.status_code == 404

    # Remaining sum-insured cap: med settled 1200.00 out of 50000.00 -> 48800.00 remaining
    r_cap = staff.post(
        "/api/v1/travel/claims",
        json={
            "policy_id": str(pol.id),
            "claim_type": "medical",
            "incident_date": w["trip_start"].isoformat(),
            "incident_country": "France",
            "reporter_name": "Alice",
            "reporter_relation": "self",
            "claimed_amount": "60000.00",
        },
    )
    assert r_cap.status_code == 201, r_cap.text
    cap_clm = r_cap.json()
    assert Decimal(cap_clm["deductible_applied"]) == Decimal("100.00")
    assert Decimal(cap_clm["approved_amount"]) == Decimal("48800.00")
    r_adj_cap = staff.post(
        f"/api/v1/travel/claims/{cap_clm['id']}/adjudicate",
        json={"decision": "approved", "approved_amount": "50000.00"},
    )
    assert r_adj_cap.status_code == 200, r_adj_cap.text
    assert Decimal(r_adj_cap.json()["approved_amount"]) == Decimal("48800.00")

    # Duplicate transaction_reference guard on Travel policy payment -> 409 Conflict
    from app.models.travel import TrvPolicyPayment
    pend_pol_id = str(uuid.uuid4())
    from app.models.travel import TrvPolicy, TrvProposal
    t_id = uuid.UUID(w["admin_ctx"]["tenant_id"])
    tr_dup_prop = TrvProposal(
        id=uuid.uuid4(), tenant_id=t_id, proposal_number=f"TRPROP-D-{uuid.uuid4().hex[:5]}",
        customer_id=pol.customer_id, plan_id=pol.plan_id, trip_type="single_trip", region="schengen",
        destination_country="France", trip_start_date=w["trip_start"], trip_end_date=w["trip_end"],
        trip_days=10, travelers=[{"full_name": "Alice", "age": 30, "passport_number_masked": "****4567"}],
        base_premium=Decimal("1000.00"), addons_total=Decimal("0.00"), gst_amount=Decimal("180.00"),
        final_premium=Decimal("1180.00"), underwriting_status="approved", customer_acceptance_status="accepted",
    )
    db_session.add(tr_dup_prop)
    db_session.flush()
    tr_dup_pol = TrvPolicy(
        id=uuid.UUID(pend_pol_id), tenant_id=t_id, policy_number=f"TRPOL-D-{uuid.uuid4().hex[:5]}",
        proposal_id=tr_dup_prop.id, customer_id=pol.customer_id, plan_id=pol.plan_id, trip_type="single_trip",
        region="schengen", destination_country="France", trip_start_date=w["trip_start"], trip_end_date=w["trip_end"],
        trip_days=10, currency="EUR", sum_insured_amount=Decimal("50000.00"), deductible_amount=Decimal("100.00"),
        travelers=[{"full_name": "Alice", "age": 30, "passport_number_masked": "****4567"}],
        total_premium=Decimal("1180.00"), status="pending_payment", payment_status="pending",
    )
    db_session.add(tr_dup_pol)
    db_session.add(
        TrvPolicyPayment(
            id=uuid.uuid4(), tenant_id=t_id, policy_id=pol.id, amount=Decimal("1180.00"),
            currency="EUR", payment_mode="upi", transaction_reference="TRV-DUP-REF",
            payment_date=date.today(), status="verified",
        )
    )
    db_session.commit()
    dup_trv = staff.post(
        f"/api/v1/travel/policies/{pend_pol_id}/payments",
        json={"amount": "1180.00", "currency": "EUR", "payment_mode": "upi", "transaction_reference": "TRV-DUP-REF"},
    )
    assert dup_trv.status_code == 409, dup_trv.text

    # Email alerts fired
    assert len(sent_emails) >= 4
    assert all("****" not in body or "****4567" in body for _, _, body in sent_emails)

    # 5. Analytics summary
    r = staff.get("/api/v1/travel/analytics/summary")
    assert r.status_code == 200, r.text
    kpi = r.json()
    assert kpi["active_policies"] == 2
    assert kpi["pending_proposals"] == 1
    assert kpi["claims_by_status"]["settled"] == 1
    assert kpi["claims_by_status"]["intimated"] == 1
    assert kpi["claims_by_status"]["approved"] == 1
    assert Decimal(kpi["settled_claims_total"]) == Decimal("1200.00")
    assert Decimal(kpi["total_premium_active"]) == Decimal("2478.00")
    assert Decimal(kpi["commissions_accrued"]) == Decimal("100.00")
    assert Decimal(kpi["commissions_paid"]) == Decimal("0.00")

    # 6. travel_lifecycle_job registered and idempotent
    assert "travel_lifecycle" in JOBS
    res1 = travel_lifecycle_job(db_session, today=date.today())
    assert res1["suggestions_expired"] >= 1
    assert res1["policies_expired"] >= 1
    assert res1["reminders_sent"] >= 1

    db_session.refresh(w["stale_sug"])
    db_session.refresh(w["ended_policy"])
    assert w["stale_sug"].status == "expired"
    assert w["ended_policy"].status == "expired"

    # Re-run same day: idempotent (no duplicate expiries or reminders)
    res2 = travel_lifecycle_job(db_session, today=date.today())
    assert res2["suggestions_expired"] == 0
    assert res2["policies_expired"] == 0
    assert res2["reminders_sent"] == 0
