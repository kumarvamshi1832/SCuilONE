"""Tests for Health Insurance Day 4+ features:
1. Portal self-service renewal & payment proof upload
2. Section 80D tax certificate & claim pre-auth/settlement letter PDFs
3. Side-by-side plan comparison
4. Best-effort email alerts (with SMTP failure resilience)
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
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.industry_pack import IndustryPack
from app.models.insurance import (
    InsClaim,
    InsCustomer,
    InsHospitalNetwork,
    InsInsurerProfile,
    InsMember,
    InsPlan,
    InsPremiumRate,
    InsPlanRequirement,
    InsPlanSuggestion,
    InsPolicy,
    InsPolicyMember,
    InsPolicyPayment,
    InsProposal,
)
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole
from app.services.email_service import set_email_sender_hook
from app.worker.jobs import insurance_lifecycle_job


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
    guest_role = Role(id=uuid.uuid4(), name=f"guest_{uuid.uuid4().hex[:6]}")
    db_session.add(guest_role)
    db_session.flush()

    slug = uuid.uuid4().hex[:6]
    tenant = Tenant(
        id=uuid.uuid4(),
        name=f"SecureCare Plus {slug}",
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

    admin = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="Insurer Admin",
        email=f"admin_{slug}@ins.local",
        password="h",
        status="Active",
    )
    guest = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="Insurer Guest",
        email=f"guest_{slug}@ins.local",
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

    db_session.add(
        InsInsurerProfile(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            company_name="SecureCare Health Ltd",
            irdai_registration_no=f"IRDAI-{slug.upper()}",
            claims_phone="1800-111-222",
            claims_email=f"claims@{slug}.local",
        )
    )

    acct = Account(id=uuid.uuid4(), tenant_id=tenant.id, name="Sen Family", created_by=admin.id)
    db_session.add(acct)
    db_session.flush()

    c_a = Contact(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        account_id=acct.id,
        full_name="Riya Sen",
        email=f"riya_{slug}@mail.local",
        created_by=admin.id,
    )
    c_b = Contact(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        account_id=acct.id,
        full_name="Other Customer",
        email=f"other_{slug}@mail.local",
        created_by=admin.id,
    )
    db_session.add_all([c_a, c_b])
    db_session.flush()

    pu_a = CustomerPortalUser(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        account_id=acct.id,
        contact_id=c_a.id,
        email=c_a.email,
        password_hash="h",
        status="Active",
    )
    pu_b = CustomerPortalUser(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        account_id=acct.id,
        contact_id=c_b.id,
        email=c_b.email,
        password_hash="h",
        status="Active",
    )
    db_session.add_all([pu_a, pu_b])

    cust_a = InsCustomer(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        contact_id=c_a.id,
        account_id=acct.id,
        full_name="Riya Sen",
        phone=f"98111{uuid.uuid4().hex[:5]}",
        email=c_a.email,
        city="Hyderabad",
        city_tier=1,
        pan="******123F",
        id_number_masked="4321",
    )
    cust_b = InsCustomer(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        contact_id=c_b.id,
        account_id=acct.id,
        full_name="Other Customer",
        phone=f"98222{uuid.uuid4().hex[:5]}",
        email=c_b.email,
        city="Hyderabad",
        city_tier=1,
    )
    db_session.add_all([cust_a, cust_b])
    db_session.flush()

    member_a = InsMember(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        customer_id=cust_a.id,
        full_name="Riya Sen",
        relation="self",
        dob=date(1992, 5, 10),
        gender="female",
        is_smoker=False,
    )
    db_session.add(member_a)
    db_session.flush()

    plan_gold = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="SecureCare Gold",
        plan_code=f"GLD-{slug}",
        plan_type="individual",
        status="active",
        min_entry_age=18,
        max_entry_age=65,
        sum_insured_options=[500000],
        tenure_options=[1],
        initial_waiting_days=30,
        ped_waiting_months=36,
        specific_disease_waiting_months=24,
        copay_percent=Decimal("10.00"),
        copay_from_age=60,
        room_rent_cap_percent=Decimal("1.00"),
        icu_cap_percent=Decimal("2.00"),
        deductible_amount=Decimal("2500.00"),
        gst_percent=Decimal("18.00"),
        is_active=True,
    )
    plan_silver = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="SecureCare Silver",
        plan_code=f"SLV-{slug}",
        plan_type="individual",
        status="active",
        min_entry_age=18,
        max_entry_age=65,
        sum_insured_options=[500000],
        tenure_options=[1],
        initial_waiting_days=30,
        ped_waiting_months=48,
        specific_disease_waiting_months=24,
        copay_percent=Decimal("20.00"),
        copay_from_age=55,
        room_rent_cap_percent=Decimal("1.50"),
        icu_cap_percent=Decimal("3.00"),
        deductible_amount=Decimal("5000.00"),
        gst_percent=Decimal("18.00"),
        is_active=True,
    )
    plan_draft = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="SecureCare Draft",
        plan_code=f"DRF-{slug}",
        plan_type="individual",
        status="draft",
        sum_insured_options=[500000],
        tenure_options=[1],
        gst_percent=Decimal("18.00"),
        is_active=False,
    )
    db_session.add_all([plan_gold, plan_silver, plan_draft])
    db_session.flush()

    db_session.add_all(
        [
            InsPremiumRate(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                plan_id=plan_gold.id,
                age_min=18,
                age_max=45,
                city_tier=1,
                sum_insured=Decimal("500000.00"),
                tenure_years=1,
                base_premium=Decimal("10000.00"),
                is_active=True,
            ),
            InsPremiumRate(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                plan_id=plan_silver.id,
                age_min=18,
                age_max=45,
                city_tier=1,
                sum_insured=Decimal("500000.00"),
                tenure_years=1,
                base_premium=Decimal("8000.00"),
                is_active=True,
            ),
        ]
    )

    hosp = InsHospitalNetwork(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="Apollo Care Hyderabad",
        hospital_code=f"HOSP-{slug}",
        city="Hyderabad",
        state="Telangana",
        is_cashless=True,
        is_active=True,
    )
    db_session.add(hosp)
    db_session.flush()

    req = InsPlanRequirement(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        contact_id=c_a.id,
        customer_id=cust_a.id,
        portal_user_id=pu_a.id,
        plan_type="individual",
        sum_insured_wanted=Decimal("500000.00"),
        tenure_years=1,
        city_tier=1,
        member_ids=[str(member_a.id)],
        status="quoted",
    )
    db_session.add(req)
    db_session.flush()

    sugg = InsPlanSuggestion(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        requirement_id=req.id,
        plan_id=plan_gold.id,
        suggested_by_user_id=admin.id,
        estimated_base_premium=Decimal("10000.00"),
        riders_total=Decimal("0.00"),
        floater_discount=Decimal("0.00"),
        gst_amount=Decimal("1800.00"),
        total_payable=Decimal("11800.00"),
        breakdown_json={"total_payable": "11800.00"},
        customer_decision="interested",
        valid_until=utcnow_naive() + timedelta(days=30),
    )
    db_session.add(sugg)
    db_session.flush()

    prop = InsProposal(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        proposal_number=f"INSP-{slug}-01",
        customer_id=cust_a.id,
        requirement_id=req.id,
        suggestion_id=sugg.id,
        plan_id=plan_gold.id,
        base_payable=Decimal("11800.00"),
        loading_percent=Decimal("0.00"),
        loading_amount=Decimal("0.00"),
        final_payable=Decimal("11800.00"),
        underwriting_status="under_review",
    )
    db_session.add(prop)
    db_session.flush()

    today = date.today()
    pol = InsPolicy(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_number=f"INSPOL-{slug}-01",
        proposal_id=prop.id,
        customer_id=cust_a.id,
        plan_id=plan_gold.id,
        sum_insured=Decimal("500000.00"),
        remaining_sum_insured=Decimal("500000.00"),
        total_premium=Decimal("11800.00"),
        start_date=today - timedelta(days=360),
        end_date=today + timedelta(days=5),
        grace_period_end_date=today + timedelta(days=35),
        status="pending_payment",
        payment_status="pending",
    )
    db_session.add(pol)
    db_session.flush()

    pm = InsPolicyMember(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=pol.id,
        member_id=member_a.id,
        full_name="Riya Sen",
        relation="self",
        dob=member_a.dob,
        gender="female",
        is_smoker=False,
        conditions_snapshot=[],
    )
    db_session.add(pm)
    db_session.commit()

    return {
        "tenant": tenant,
        "admin": admin,
        "guest": guest,
        "pu_a": pu_a,
        "pu_b": pu_b,
        "cust_a": cust_a,
        "member_a": member_a,
        "plan_gold": plan_gold,
        "plan_silver": plan_silver,
        "plan_draft": plan_draft,
        "hosp": hosp,
        "prop": prop,
        "pol": pol,
        "pm": pm,
        "admin_ctx": {
            "user_id": str(admin.id),
            "tenant_id": str(tenant.id),
            "role": "Tenant Owner",
            "email": admin.email,
        },
        "guest_ctx": {
            "user_id": str(guest.id),
            "tenant_id": str(tenant.id),
            "role": guest_role.name,
            "email": guest.email,
        },
        "portal_a_ctx": {
            "portal_user_id": pu_a.id,
            "tenant_id": tenant.id,
            "account_id": acct.id,
            "contact_id": c_a.id,
            "email": pu_a.email,
            "linked": {},
        },
        "portal_b_ctx": {
            "portal_user_id": pu_b.id,
            "tenant_id": tenant.id,
            "account_id": acct.id,
            "contact_id": c_b.id,
            "email": pu_b.email,
            "linked": {},
        },
    }


def test_portal_renew_and_payment_proof_upload(db_session, api_client_factory, monkeypatch):
    w = _setup_world(db_session)
    portal_a = api_client_factory(portal_ctx=w["portal_a_ctx"])
    portal_b = api_client_factory(portal_ctx=w["portal_b_ctx"])
    pol = w["pol"]
    pol.status = "active"
    pol.payment_status = "verified"
    db_session.commit()

    # Other portal customer gets 404 on renew & payment upload
    res_404 = portal_b.post(
        f"/api/v1/customer-portal/insurance/policies/{pol.id}/renew",
        json={"ncb_increment_percent": "10.00"},
    )
    assert res_404.status_code == 404

    # Owner renews policy
    res_ren = portal_a.post(
        f"/api/v1/customer-portal/insurance/policies/{pol.id}/renew",
        json={"ncb_increment_percent": "10.00"},
    )
    assert res_ren.status_code == 201, res_ren.text
    renewed_id = res_ren.json()["id"]
    assert res_ren.json()["status"] == "pending_payment"
    assert res_ren.json()["payment_status"] == "pending"

    # Mock Cloudinary upload
    async def _fake_upload(file, *, tenant_id, folder):
        return file.filename or "receipt.pdf", f"https://cdn.example.com/{folder}/receipt.pdf"

    monkeypatch.setattr("app.services.insurance_upload_service.upload_insurance_document", _fake_upload)

    # Other portal customer gets 404 on payment upload
    res_up_404 = portal_b.post(
        f"/api/v1/customer-portal/insurance/policies/{renewed_id}/payments/upload",
        data={"amount": res_ren.json()["total_premium"], "payment_mode": "upi", "reference_number": "UTR-999"},
        files={"file": ("receipt.pdf", b"%PDF-1.4\nproof", "application/pdf")},
    )
    assert res_up_404.status_code == 404

    # Owner uploads payment proof -> under_verification
    res_up = portal_a.post(
        f"/api/v1/customer-portal/insurance/policies/{renewed_id}/payments/upload",
        data={"amount": res_ren.json()["total_premium"], "payment_mode": "upi", "reference_number": "UTR-12345"},
        files={"file": ("receipt.pdf", b"%PDF-1.4\nproof", "application/pdf")},
    )
    assert res_up.status_code == 201, res_up.text
    body = res_up.json()
    assert body["verification_status"] == "under_verification"
    assert body["receipt_url"] == "https://cdn.example.com/policy_payments/receipt.pdf"

    renewed_pol = db_session.query(InsPolicy).filter(InsPolicy.id == uuid.UUID(renewed_id)).first()
    assert renewed_pol.payment_status == "under_verification"


def test_80d_tax_certificate_and_claim_letter_pdfs(db_session, api_client_factory):
    w = _setup_world(db_session)
    staff_admin = api_client_factory(staff_ctx=w["admin_ctx"])
    staff_guest = api_client_factory(staff_ctx=w["guest_ctx"])
    portal_a = api_client_factory(portal_ctx=w["portal_a_ctx"])
    portal_b = api_client_factory(portal_ctx=w["portal_b_ctx"])
    pol = w["pol"]

    # 80D PDF blocked (400) before verified payment
    res_400 = staff_admin.get(f"/api/v1/insurance/policies/{pol.id}/tax-certificate-pdf")
    assert res_400.status_code == 400

    # Add verified payment & activate policy
    pay = InsPolicyPayment(
        id=uuid.uuid4(),
        tenant_id=w["tenant"].id,
        policy_id=pol.id,
        recorded_by_user_id=w["admin"].id,
        amount=Decimal("11800.00"),
        payment_mode="neft",
        reference_number="NEFT-80D-01",
        verification_status="verified",
        verified_by_user_id=w["admin"].id,
        verified_at=utcnow_naive(),
        paid_at=utcnow_naive(),
    )
    pol.status = "active"
    pol.payment_status = "verified"
    db_session.add(pay)

    # Create a submitted claim (not eligible for letter yet)
    claim = InsClaim(
        id=uuid.uuid4(),
        tenant_id=w["tenant"].id,
        claim_number=f"CLM-{uuid.uuid4().hex[:6]}",
        policy_id=pol.id,
        policy_member_id=w["pm"].id,
        hospital_id=w["hosp"].id,
        claim_type="cashless",
        diagnosis="Fever",
        admission_date=date.today(),
        discharge_date=date.today(),
        claimed_amount=Decimal("25000.00"),
        status="submitted",
    )
    db_session.add(claim)
    db_session.commit()

    # Staff & portal 80D PDF succeed; guest gets 403; other portal customer gets 404
    assert staff_guest.get(f"/api/v1/insurance/policies/{pol.id}/tax-certificate-pdf").status_code == 403
    res_staff_80d = staff_admin.get(f"/api/v1/insurance/policies/{pol.id}/tax-certificate-pdf")
    assert res_staff_80d.status_code == 200
    assert res_staff_80d.headers["content-type"].startswith("application/pdf")
    assert res_staff_80d.content.startswith(b"%PDF")

    res_portal_80d = portal_a.get(f"/api/v1/customer-portal/insurance/policies/{pol.id}/tax-certificate-pdf")
    assert res_portal_80d.status_code == 200
    assert res_portal_80d.content.startswith(b"%PDF")

    assert portal_b.get(f"/api/v1/customer-portal/insurance/policies/{pol.id}/tax-certificate-pdf").status_code == 404

    # Claim letter blocked (400) in 'submitted' status
    assert staff_admin.get(f"/api/v1/insurance/claims/{claim.id}/letter-pdf").status_code == 400

    # Move claim to preauth_approved -> letter PDF works for staff & owner, 404 for pu_b, 403 for guest
    claim.status = "preauth_approved"
    claim.approved_amount = Decimal("20000.00")
    db_session.commit()

    assert staff_guest.get(f"/api/v1/insurance/claims/{claim.id}/letter-pdf").status_code == 403
    res_preauth = staff_admin.get(f"/api/v1/insurance/claims/{claim.id}/letter-pdf")
    assert res_preauth.status_code == 200
    assert res_preauth.content.startswith(b"%PDF")

    # Move claim to settled -> settlement letter works on portal
    claim.status = "settled"
    claim.settled_amount = Decimal("20000.00")
    claim.settlement_reference = "UTR-SETTLE-1"
    db_session.commit()

    res_settle = portal_a.get(f"/api/v1/customer-portal/insurance/claims/{claim.id}/letter-pdf")
    assert res_settle.status_code == 200
    assert res_settle.content.startswith(b"%PDF")

    assert portal_b.get(f"/api/v1/customer-portal/insurance/claims/{claim.id}/letter-pdf").status_code == 404


def test_side_by_side_plan_comparison(db_session, api_client_factory):
    w = _setup_world(db_session)
    staff_admin = api_client_factory(staff_ctx=w["admin_ctx"])
    staff_guest = api_client_factory(staff_ctx=w["guest_ctx"])

    payload = {
        "plan_ids": [str(w["plan_gold"].id), str(w["plan_silver"].id), str(w["plan_draft"].id)],
        "member_ids": [str(w["member_a"].id)],
        "city_tier": 1,
        "sum_insured": "500000.00",
        "tenure_years": 1,
    }

    # Permission check
    assert staff_guest.post("/api/v1/insurance/plans/compare", json=payload).status_code == 403

    res = staff_admin.post("/api/v1/insurance/plans/compare", json=payload)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["city"] == "Hyderabad"
    assert len(data["items"]) == 3

    gold, silver, draft = data["items"]
    assert gold["error"] is None
    assert Decimal(gold["total_payable"]) == Decimal("11800.00")
    assert gold["cashless_hospital_count"] == 1
    assert Decimal(gold["deductible_amount"]) == Decimal("2500.00")

    assert silver["error"] is None
    assert Decimal(silver["total_payable"]) == Decimal("9440.00")

    # Unpriceable draft plan returns error string instead of failing the whole comparison
    assert draft["error"] is not None
    assert draft["total_payable"] is None


def test_insurance_email_alerts_and_smtp_resilience(db_session, api_client_factory):
    w = _setup_world(db_session)
    staff_admin = api_client_factory(staff_ctx=w["admin_ctx"])
    sent_messages = []

    def _collect(msg):
        sent_messages.append((msg["To"], msg["Subject"], msg.get_content()))

    set_email_sender_hook(_collect)
    try:
        # 1. Underwriting more_info_requested -> email sent (no medical details)
        res_uw = staff_admin.post(
            f"/api/v1/insurance/underwriting/{w['prop'].id}/decide",
            json={"decision": "more_info_requested", "more_info_request": "Please upload discharge summary"},
        )
        assert res_uw.status_code == 200, res_uw.text
        assert len(sent_messages) == 1
        assert "Additional Information Requested" in sent_messages[0][1]

        # 2. Policy payment verified -> email sent; even if SMTP raises, commit succeeds!
        pol = w["pol"]
        pay = InsPolicyPayment(
            id=uuid.uuid4(),
            tenant_id=w["tenant"].id,
            policy_id=pol.id,
            recorded_by_user_id=w["admin"].id,
            amount=Decimal("11800.00"),
            payment_mode="neft",
            reference_number="NEFT-ACT-1",
            verification_status="under_verification",
            paid_at=utcnow_naive(),
        )
        db_session.add(pay)
        db_session.commit()

        def _failing_smtp(_msg):
            raise RuntimeError("SMTP connection refused")

        set_email_sender_hook(_failing_smtp)
        res_ver = staff_admin.post(
            f"/api/v1/insurance/policies/{pol.id}/payments/{pay.id}/verify",
            json={"decision": "verified"},
        )
        assert res_ver.status_code == 200, res_ver.text
        assert res_ver.json()["verification_status"] == "verified"

        # 3. Claim preauth_approved, query_raised, settled -> email alerts
        set_email_sender_hook(_collect)
        sent_messages.clear()

        claim = InsClaim(
            id=uuid.uuid4(),
            tenant_id=w["tenant"].id,
            claim_number=f"CLM-EM-{uuid.uuid4().hex[:5]}",
            policy_id=pol.id,
            policy_member_id=w["pm"].id,
            hospital_id=w["hosp"].id,
            claim_type="cashless",
            diagnosis="Confidential Medical Condition",
            admission_date=date.today(),
            discharge_date=date.today(),
            claimed_amount=Decimal("30000.00"),
            preauth_amount=Decimal("25000.00"),
            breakdown_json={"eligible": True, "blocking_reasons": []},
            status="submitted",
        )
        db_session.add(claim)
        db_session.commit()

        res_pre = staff_admin.post(
            f"/api/v1/insurance/claims/{claim.id}/preauth-decision",
            json={"decision": "approve", "approved_amount": "20000.00"},
        )
        assert res_pre.status_code == 200, res_pre.text
        assert len(sent_messages) == 1
        assert "Pre-Authorization Approved" in sent_messages[0][1]
        assert "Confidential Medical Condition" not in sent_messages[0][2]

        claim.status = "under_review"
        db_session.commit()
        res_qry = staff_admin.post(
            f"/api/v1/insurance/claims/{claim.id}/query",
            json={"query_message": "Upload hospital bill"},
        )
        assert res_qry.status_code == 200, res_qry.text
        assert len(sent_messages) == 2
        assert "Action Required on Claim" in sent_messages[1][1]

        claim.status = "approved"
        claim.approved_amount = Decimal("20000.00")
        db_session.commit()
        res_set = staff_admin.post(
            f"/api/v1/insurance/claims/{claim.id}/settle",
            json={"settled_amount": "20000.00", "settlement_reference": "UTR-777"},
        )
        assert res_set.status_code == 200, res_set.text
        assert len(sent_messages) == 3
        assert "Claim Settled" in sent_messages[2][1]

        # 4. Lifecycle job renewal reminder email (idempotent)
        sent_messages.clear()
        summary1 = insurance_lifecycle_job(db_session, as_of=date.today())
        assert summary1["renewal_reminders_sent"] >= 1
        first_count = len(sent_messages)
        assert first_count >= 1
        summary2 = insurance_lifecycle_job(db_session, as_of=date.today())
        assert summary2["renewal_reminders_sent"] == 0
        assert len(sent_messages) == first_count
    finally:
        set_email_sender_hook(None)
