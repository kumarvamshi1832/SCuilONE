"""Tests for Health Insurance Policy Schedule / E-Card PDFs and Worker Lifecycle Job."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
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
    InsInsurerProfile,
    InsMember,
    InsPlan,
    InsPlanRequirement,
    InsPlanSuggestion,
    InsPolicy,
    InsPolicyMember,
    InsProposal,
)
from app.models.notification import Notification
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole
from app.worker.jobs import JOBS, insurance_lifecycle_job


def _setup_ops_world(db_session, seed_world):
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
    no_perm_role = Role(id=uuid.uuid4(), name=f"guest_{uuid.uuid4().hex[:6]}")
    db_session.add(no_perm_role)
    db_session.flush()

    def _make_tenant(name: str, slug: str):
        tenant = Tenant(id=uuid.uuid4(), name=name, industry="insurance_agencies", business_type=None, status="Active")
        db_session.add(tenant)
        db_session.flush()
        db_session.add(
            TenantIndustryConfig(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                industry_pack_id=pack.id,
                overrides={"enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]},
            )
        )
        admin = User(id=uuid.uuid4(), tenant_id=tenant.id, full_name=f"{name} Admin", email=f"admin@{slug}.local", password="h", status="Active")
        guest = User(id=uuid.uuid4(), tenant_id=tenant.id, full_name=f"{name} Guest", email=f"guest@{slug}.local", password="h", status="Active")
        db_session.add_all([admin, guest])
        db_session.flush()
        db_session.add_all([UserRole(user_id=admin.id, role_id=owner_role.id), UserRole(user_id=guest.id, role_id=no_perm_role.id)])

        db_session.add(
            InsInsurerProfile(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                company_name=f"{name} Ltd",
                irdai_registration_no=f"IRDAI-{slug.upper()}",
                claims_phone="1800-222-333",
                claims_email=f"claims@{slug}.local",
            )
        )

        acct = Account(id=uuid.uuid4(), tenant_id=tenant.id, name=f"{name} Family", created_by=admin.id)
        db_session.add(acct)
        db_session.flush()
        c_a = Contact(id=uuid.uuid4(), tenant_id=tenant.id, account_id=acct.id, full_name="Riya Sen", email=f"riya@{slug}.local", created_by=admin.id)
        c_b = Contact(id=uuid.uuid4(), tenant_id=tenant.id, account_id=acct.id, full_name="Other Buyer", email=f"other@{slug}.local", created_by=admin.id)
        db_session.add_all([c_a, c_b])
        db_session.flush()

        pu_a = CustomerPortalUser(id=uuid.uuid4(), tenant_id=tenant.id, account_id=acct.id, contact_id=c_a.id, email=c_a.email, password_hash="h", status="Active")
        pu_b = CustomerPortalUser(id=uuid.uuid4(), tenant_id=tenant.id, account_id=acct.id, contact_id=c_b.id, email=c_b.email, password_hash="h", status="Active")
        db_session.add_all([pu_a, pu_b])

        cust_a = InsCustomer(id=uuid.uuid4(), tenant_id=tenant.id, contact_id=c_a.id, account_id=acct.id, full_name="Riya Sen", phone=f"98111{uuid.uuid4().hex[:5]}", pan="******123F", id_number_masked="4321")
        cust_b = InsCustomer(id=uuid.uuid4(), tenant_id=tenant.id, contact_id=c_b.id, account_id=acct.id, full_name="Other Buyer", phone=f"98222{uuid.uuid4().hex[:5]}")
        db_session.add_all([cust_a, cust_b])
        db_session.flush()

        plan = InsPlan(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            name="SecureCare Gold",
            plan_code=f"{slug.upper()}-GLD",
            plan_type="family_floater",
            status="active",
            sum_insured_options=[500000],
            tenure_options=[1],
            is_active=True,
        )
        db_session.add(plan)
        db_session.flush()

        prop = InsProposal(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            proposal_number=f"INSP-{slug.upper()}-01",
            customer_id=cust_a.id,
            plan_id=plan.id,
            base_payable=Decimal("11800.00"),
            loading_percent=Decimal("0.00"),
            loading_amount=Decimal("0.00"),
            final_payable=Decimal("11800.00"),
            underwriting_status="approved",
        )
        db_session.add(prop)
        db_session.flush()

        pol = InsPolicy(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            policy_number=f"INSPOL-{slug.upper()}-01",
            proposal_id=prop.id,
            customer_id=cust_a.id,
            plan_id=plan.id,
            sum_insured=Decimal("500000.00"),
            remaining_sum_insured=Decimal("500000.00"),
            total_premium=Decimal("11800.00"),
            selected_riders=[{"name": "Room Rent Waiver", "amount": "1200.00"}],
            exclusions=["Cosmetic surgery"],
            start_date=date(2026, 1, 1),
            end_date=date(2026, 12, 31),
            free_look_end_date=date(2026, 1, 16),
            nominee_name="Amit Sen",
            nominee_relation="spouse",
            nominee_phone="9876543210",
            status="active",
            payment_status="verified",
        )
        db_session.add(pol)
        db_session.flush()
        db_session.add(
            InsPolicyMember(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                policy_id=pol.id,
                full_name="Riya Sen",
                relation="self",
                dob=date(1990, 6, 15),
                conditions_snapshot=[],
            )
        )
        db_session.flush()
        return {
            "tenant": tenant,
            "admin": admin,
            "plan": plan,
            "cust_a": cust_a,
            "pol": pol,
            "admin_ctx": {"user_id": str(admin.id), "tenant_id": str(tenant.id), "role": "Tenant Owner", "email": admin.email},
            "guest_ctx": {"user_id": str(guest.id), "tenant_id": str(tenant.id), "role": no_perm_role.name, "email": guest.email},
            "portal_a_ctx": {"portal_user_id": pu_a.id, "tenant_id": tenant.id, "account_id": acct.id, "contact_id": c_a.id, "email": pu_a.email, "linked": {}},
            "portal_b_ctx": {"portal_user_id": pu_b.id, "tenant_id": tenant.id, "account_id": acct.id, "contact_id": c_b.id, "email": pu_b.email, "linked": {}},
        }

    return {"a": _make_tenant("SecureCare", "opsa"), "b": _make_tenant("OtherCare", "opsb")}


def test_policy_schedule_and_ecard_pdfs_staff_portal_and_isolation(db_session, seed_world, api_client_factory):
    w = _setup_ops_world(db_session, seed_world)
    staff_a = api_client_factory(staff_ctx=w["a"]["admin_ctx"])
    guest_a = api_client_factory(staff_ctx=w["a"]["guest_ctx"])
    staff_b = api_client_factory(staff_ctx=w["b"]["admin_ctx"])
    portal_a = api_client_factory(portal_ctx=w["a"]["portal_a_ctx"])
    portal_b = api_client_factory(portal_ctx=w["a"]["portal_b_ctx"])

    pol_id = str(w["a"]["pol"].id)

    # Staff downloads
    s_sched = staff_a.get(f"/api/v1/insurance/policies/{pol_id}/schedule-pdf")
    assert s_sched.status_code == 200
    assert s_sched.headers["content-type"] == "application/pdf"
    assert "attachment;" in s_sched.headers["content-disposition"]
    assert s_sched.content.startswith(b"%PDF-")

    s_ecard = staff_a.get(f"/api/v1/insurance/policies/{pol_id}/ecard-pdf")
    assert s_ecard.status_code == 200
    assert s_ecard.headers["content-type"] == "application/pdf"
    assert s_ecard.content.startswith(b"%PDF-")

    # Permission & tenant isolation
    assert guest_a.get(f"/api/v1/insurance/policies/{pol_id}/schedule-pdf").status_code == 403
    assert staff_b.get(f"/api/v1/insurance/policies/{pol_id}/schedule-pdf").status_code == 404

    # Portal customer A downloads own PDFs; customer B gets 404
    p_sched = portal_a.get(f"/api/v1/customer-portal/insurance/policies/{pol_id}/schedule-pdf")
    assert p_sched.status_code == 200
    assert p_sched.content.startswith(b"%PDF-")

    p_ecard = portal_a.get(f"/api/v1/customer-portal/insurance/policies/{pol_id}/ecard-pdf")
    assert p_ecard.status_code == 200
    assert p_ecard.content.startswith(b"%PDF-")

    assert portal_b.get(f"/api/v1/customer-portal/insurance/policies/{pol_id}/schedule-pdf").status_code == 404
    assert portal_b.get(f"/api/v1/customer-portal/insurance/policies/{pol_id}/ecard-pdf").status_code == 404


def test_insurance_lifecycle_worker_job_transitions_and_idempotent_reminders(db_session, seed_world):
    assert "insurance_lifecycle" in JOBS
    w = _setup_ops_world(db_session, seed_world)
    t_id = w["a"]["tenant"].id
    plan = w["a"]["plan"]
    cust = w["a"]["cust_a"]

    # Policy 1: due in 5 days (7d reminder milestone)
    pol_due = w["a"]["pol"]
    pol_due.end_date = date(2026, 12, 23)
    pol_due.grace_period_end_date = date(2027, 1, 22)

    # Policy 2: expired end_date (2026-12-10 < 2026-12-18) with null grace_period_end_date -> moves to grace_period
    prop2 = InsProposal(
        id=uuid.uuid4(),
        tenant_id=t_id,
        proposal_number="INSP-JOB-02",
        customer_id=cust.id,
        plan_id=plan.id,
        base_payable=Decimal("5000.00"),
        final_payable=Decimal("5000.00"),
        underwriting_status="approved",
    )
    # Policy 3: grace_period_end_date < 2026-12-18 -> moves to lapsed
    prop3 = InsProposal(
        id=uuid.uuid4(),
        tenant_id=t_id,
        proposal_number="INSP-JOB-03",
        customer_id=cust.id,
        plan_id=plan.id,
        base_payable=Decimal("6000.00"),
        final_payable=Decimal("6000.00"),
        underwriting_status="approved",
    )
    db_session.add_all([prop2, prop3])
    db_session.flush()

    pol_grace = InsPolicy(
        id=uuid.uuid4(),
        tenant_id=t_id,
        policy_number="INSPOL-GRACE-02",
        proposal_id=prop2.id,
        customer_id=cust.id,
        plan_id=plan.id,
        sum_insured=Decimal("500000.00"),
        remaining_sum_insured=Decimal("500000.00"),
        total_premium=Decimal("5000.00"),
        start_date=date(2025, 12, 11),
        end_date=date(2026, 12, 10),
        grace_period_end_date=None,
        status="active",
        payment_status="verified",
    )
    pol_lapsed = InsPolicy(
        id=uuid.uuid4(),
        tenant_id=t_id,
        policy_number="INSPOL-LAPSE-03",
        proposal_id=prop3.id,
        customer_id=cust.id,
        plan_id=plan.id,
        sum_insured=Decimal("500000.00"),
        remaining_sum_insured=Decimal("500000.00"),
        total_premium=Decimal("6000.00"),
        start_date=date(2025, 11, 1),
        end_date=date(2026, 10, 31),
        grace_period_end_date=date(2026, 11, 30),
        status="grace_period",
        payment_status="verified",
    )
    db_session.add_all([pol_grace, pol_lapsed])

    # Expired pending quote
    mem = InsMember(id=uuid.uuid4(), tenant_id=t_id, customer_id=cust.id, full_name="Q Mem", relation="self", dob=date(1990, 1, 1))
    db_session.add(mem)
    db_session.flush()
    req = InsPlanRequirement(
        id=uuid.uuid4(),
        tenant_id=t_id,
        customer_id=cust.id,
        plan_type="family_floater",
        sum_insured_wanted=Decimal("500000.00"),
        tenure_years=1,
        city_tier=1,
        member_ids=[str(mem.id)],
        status="quoted",
    )
    db_session.add(req)
    db_session.flush()
    exp_sugg = InsPlanSuggestion(
        id=uuid.uuid4(),
        tenant_id=t_id,
        requirement_id=req.id,
        plan_id=plan.id,
        estimated_base_premium=Decimal("8000.00"),
        riders_total=Decimal("0.00"),
        floater_discount=Decimal("0.00"),
        gst_amount=Decimal("1440.00"),
        total_payable=Decimal("9440.00"),
        breakdown_json={"total_payable": "9440.00"},
        customer_decision="pending",
        valid_until=datetime(2026, 12, 10, 12, 0, 0),
    )
    db_session.add(exp_sugg)
    db_session.flush()

    as_of = date(2026, 12, 18)
    now = datetime(2026, 12, 18, 9, 0, 0)

    res1 = insurance_lifecycle_job(db_session, as_of=as_of, now=now)
    assert res1["moved_to_grace"] == 1
    assert res1["lapsed"] == 1
    assert res1["renewal_reminders_sent"] >= 2  # pol_due (7d) + pol_grace (grace_period)
    assert res1["expired_quotes_found"] == 1
    assert res1["expired_quote_alerts_sent"] == 1

    db_session.refresh(pol_grace)
    db_session.refresh(pol_lapsed)
    assert pol_grace.status == "grace_period"
    assert pol_grace.grace_period_end_date == date(2027, 1, 9)
    assert pol_lapsed.status == "lapsed"

    notif_count_after_first = db_session.query(Notification).filter(Notification.tenant_id == t_id).count()
    assert notif_count_after_first >= 3

    # Second run on same date is completely idempotent (0 new transitions, 0 duplicate notifications)
    res2 = insurance_lifecycle_job(db_session, as_of=as_of, now=now)
    assert res2["moved_to_grace"] == 0
    assert res2["lapsed"] == 0
    assert res2["renewal_reminders_sent"] == 0
    assert res2["expired_quote_alerts_sent"] == 0
    assert db_session.query(Notification).filter(Notification.tenant_id == t_id).count() == notif_count_after_first


def test_insurance_file_uploads_with_mocked_cloudinary_and_validation(
    db_session, seed_world, api_client_factory, monkeypatch
):
    w = _setup_ops_world(db_session, seed_world)
    staff_a = api_client_factory(staff_ctx=w["a"]["admin_ctx"])
    portal_a = api_client_factory(portal_ctx=w["a"]["portal_a_ctx"])
    portal_b = api_client_factory(portal_ctx=w["a"]["portal_b_ctx"])

    pol = w["a"]["pol"]
    pol_id = str(pol.id)
    pm = db_session.query(InsPolicyMember).filter(InsPolicyMember.policy_id == pol.id).first()

    draft_prop = InsProposal(
        id=uuid.uuid4(),
        tenant_id=w["a"]["tenant"].id,
        proposal_number="INSP-UPL-01",
        customer_id=w["a"]["cust_a"].id,
        plan_id=w["a"]["plan"].id,
        base_payable=Decimal("10000.00"),
        final_payable=Decimal("10000.00"),
        underwriting_status="draft",
    )
    db_session.add(draft_prop)
    db_session.flush()
    prop_id = str(draft_prop.id)

    claim = InsClaim(
        id=uuid.uuid4(),
        tenant_id=w["a"]["tenant"].id,
        claim_number="CLM-UPL-01",
        policy_id=pol.id,
        policy_member_id=pm.id,
        claim_type="reimbursement",
        diagnosis="Fever",
        admission_date=date(2026, 12, 10),
        claimed_amount=Decimal("5000.00"),
        status="submitted",
    )
    db_session.add(claim)
    db_session.flush()
    claim_id = str(claim.id)

    def _fake_upload(fileobj, **kwargs):
        return {
            "secure_url": f"https://res.cloudinary.com/demo/raw/upload/{kwargs.get('public_id', 'doc')}.pdf",
            "public_id": kwargs.get("public_id", "doc"),
        }

    monkeypatch.setattr("cloudinary.uploader.upload", _fake_upload)
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"

    # 1. Invalid extension rejected (400)
    bad_ext = staff_a.post(
        f"/api/v1/insurance/policies/{pol_id}/documents/upload",
        data={"doc_type": "kyc"},
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # 2. Invalid PDF magic bytes rejected (400)
    bad_pdf = staff_a.post(
        f"/api/v1/insurance/policies/{pol_id}/documents/upload",
        data={"doc_type": "kyc"},
        files={"file": ("fake.pdf", b"not a pdf", "application/pdf")},
    )
    assert bad_pdf.status_code == 400

    # 3. Staff uploads to proposal, policy, and claim
    u_prop = staff_a.post(
        f"/api/v1/insurance/proposals/{prop_id}/documents/upload",
        data={"doc_type": "kyc_pan", "notes": "Verified"},
        files={"file": ("pan.pdf", pdf_bytes, "application/pdf")},
    )
    assert u_prop.status_code == 200
    assert u_prop.json()["documents"][-1]["file_name"] == "pan.pdf"
    assert u_prop.json()["documents"][-1]["url"].startswith("https://res.cloudinary.com/")

    u_pol = staff_a.post(
        f"/api/v1/insurance/policies/{pol_id}/documents/upload",
        data={"doc_type": "schedule"},
        files={"file": ("schedule.pdf", pdf_bytes, "application/pdf")},
    )
    assert u_pol.status_code == 200
    assert u_pol.json()["policy_documents"][-1]["file_name"] == "schedule.pdf"

    u_clm = staff_a.post(
        f"/api/v1/insurance/claims/{claim_id}/documents/upload",
        data={"doc_type": "discharge_summary"},
        files={"file": ("discharge.pdf", pdf_bytes, "application/pdf")},
    )
    assert u_clm.status_code == 200
    assert u_clm.json()["documents"][-1]["doc_type"] == "discharge_summary"

    # 4. Portal customer A uploads to own claim; customer B gets 404
    p_upl = portal_a.post(
        f"/api/v1/customer-portal/insurance/claims/{claim_id}/documents/upload",
        data={"doc_type": "pharmacy_bill"},
        files={"file": ("bill.pdf", pdf_bytes, "application/pdf")},
    )
    assert p_upl.status_code == 200
    assert len(p_upl.json()["documents"]) == 2

    p_other = portal_b.post(
        f"/api/v1/customer-portal/insurance/claims/{claim_id}/documents/upload",
        data={"doc_type": "pharmacy_bill"},
        files={"file": ("bill.pdf", pdf_bytes, "application/pdf")},
    )
    assert p_other.status_code == 404
