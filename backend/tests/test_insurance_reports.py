"""Tests for read-only Cross-Vertical Insurance Reports & CSV Export."""
from __future__ import annotations

import csv
import io
import uuid
from datetime import date, timedelta
from decimal import Decimal

from app.core.timeutils import utcnow_naive
from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.industry_pack import IndustryPack
from app.models.insurance import (
    InsClaim,
    InsCommissionLedger,
    InsCustomer,
    InsPlan,
    InsPolicy,
    InsPolicyMember,
    InsPolicyPayment,
    InsProposal,
)
from app.models.motor import MotorPlan, MotorPolicy, MotorProposal
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.travel import (
    TrvClaim,
    TrvCommission,
    TrvPlan,
    TrvPolicy,
    TrvPolicyPayment,
    TrvProposal,
)
from app.models.user import User
from app.models.user_role import UserRole


def _seed_tenant(db_session, prefix: str):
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
    tenant = Tenant(id=uuid.uuid4(), name=f"{prefix} {slug}", industry="insurance_agencies", business_type=None, status="Active")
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
    user = User(id=uuid.uuid4(), tenant_id=tenant.id, full_name="Admin", email=f"adm_{slug}@rep.local", password="h", status="Active")
    db_session.add(user)
    db_session.flush()
    db_session.add(UserRole(user_id=user.id, role_id=owner_role.id))
    return tenant, user, slug


def test_insurance_reports_summary_filter_isolation_and_csv(db_session, api_client_factory):
    t1, u1, slug = _seed_tenant(db_session, "RepT1")
    t2, u2, _ = _seed_tenant(db_session, "RepT2")
    today = date.today()
    now = utcnow_naive()

    cust = InsCustomer(
        id=uuid.uuid4(), tenant_id=t1.id, full_name="Asha Rao",
        phone=f"95511{uuid.uuid4().hex[:5]}", email=f"asha_{slug}@rep.local",
    )
    db_session.add(cust)
    db_session.flush()

    # Health: 2 proposals (1 approved, 1 submitted), 1 active policy (10000), 1 verified payment (10000),
    #         1 settled claim (2500), 1 paid commission (800)
    h_plan = InsPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="Health Core", plan_code=f"HC-{slug}",
        plan_type="individual", sum_insured_options=[500000], status="active", is_active=True,
    )
    db_session.add(h_plan)
    db_session.flush()
    hp1 = InsProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"HP1-{slug}", customer_id=cust.id, plan_id=h_plan.id,
        base_payable=Decimal("10000.00"), final_payable=Decimal("10000.00"), underwriting_status="approved",
        customer_acceptance_status="accepted", created_at=now,
    )
    hp2 = InsProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"HP2-{slug}", customer_id=cust.id, plan_id=h_plan.id,
        base_payable=Decimal("12000.00"), final_payable=Decimal("12000.00"), underwriting_status="submitted",
        customer_acceptance_status="pending", created_at=now,
    )
    db_session.add_all([hp1, hp2])
    db_session.flush()
    h_pol = InsPolicy(
        id=uuid.uuid4(), tenant_id=t1.id, policy_number=f"HPOL-{slug}", proposal_id=hp1.id, customer_id=cust.id,
        plan_id=h_plan.id, sum_insured=Decimal("500000.00"), remaining_sum_insured=Decimal("500000.00"),
        total_premium=Decimal("10000.00"), status="active", payment_status="verified",
        start_date=today, end_date=today + timedelta(days=365), created_at=now,
    )
    db_session.add(h_pol)
    db_session.flush()
    h_mem = InsPolicyMember(
        id=uuid.uuid4(), tenant_id=t1.id, policy_id=h_pol.id, full_name="Asha Rao", relation="self", dob=date(1990, 1, 1),
    )
    db_session.add(h_mem)
    db_session.flush()
    h_pay = InsPolicyPayment(
        id=uuid.uuid4(), tenant_id=t1.id, policy_id=h_pol.id, amount=Decimal("10000.00"),
        payment_mode="upi", reference_number=f"HR-{slug}", verification_status="verified", paid_at=now, created_at=now,
    )
    db_session.add(h_pay)
    db_session.flush()
    db_session.add(InsClaim(
        id=uuid.uuid4(), tenant_id=t1.id, claim_number=f"HCLM-{slug}", policy_id=h_pol.id, policy_member_id=h_mem.id,
        claim_type="cashless", diagnosis="Cold", admission_date=today, claimed_amount=Decimal("3000.00"),
        approved_amount=Decimal("2500.00"), settled_amount=Decimal("2500.00"), status="settled", created_at=now,
    ))
    db_session.add(InsCommissionLedger(
        id=uuid.uuid4(), tenant_id=t1.id, policy_id=h_pol.id, payment_id=h_pay.id,
        commission_percent=Decimal("8.00"), premium_amount=Decimal("10000.00"),
        commission_amount=Decimal("800.00"), status="paid", created_at=now,
    ))

    # Motor: 1 approved proposal, 1 lapsed policy (5000), no payment
    m_plan = MotorPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="Car Basic", plan_code=f"MC-{slug}",
        vehicle_type="private_car", cover_type="comprehensive", gst_percent=Decimal("18.00"), status="active", is_active=True,
    )
    db_session.add(m_plan)
    db_session.flush()
    mp = MotorProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"MP-{slug}", customer_id=cust.id, plan_id=m_plan.id,
        vehicle_type="private_car", fuel_type="petrol", registration_number="KA01AA1234", make_model="Swift",
        manufacturing_year=2023, engine_cc=1197, zone="zone_a", idv_amount=Decimal("500000.00"),
        tp_premium=Decimal("2000.00"), od_premium=Decimal("3000.00"), gst_amount=Decimal("900.00"),
        final_annual_premium=Decimal("5000.00"), underwriting_status="approved", customer_acceptance_status="accepted",
        created_at=now,
    )
    db_session.add(mp)
    db_session.flush()
    db_session.add(MotorPolicy(
        id=uuid.uuid4(), tenant_id=t1.id, policy_number=f"MPOL-{slug}", proposal_id=mp.id, customer_id=cust.id,
        plan_id=m_plan.id, vehicle_type="private_car", fuel_type="petrol", cover_type="comprehensive",
        registration_number="KA01AA1234", make_model="Swift", manufacturing_year=2023, engine_cc=1197,
        zone="zone_a", idv_amount=Decimal("500000.00"), annual_premium=Decimal("5000.00"),
        start_date=today - timedelta(days=400), end_date=today - timedelta(days=35),
        status="lapsed", payment_status="pending", created_at=now,
    ))

    # Travel: 1 approved proposal, 1 expired policy (2000), 1 verified payment (2000), 1 open claim, 1 pending commission (150)
    tr_plan = TrvPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="Asia Easy", plan_code=f"TR-{slug}",
        trip_type="single_trip", region="asia", currency="INR", sum_insured_amount=Decimal("100000.00"),
        deductible_amount=Decimal("500.00"), schengen_compliant=False, max_trip_days=60,
        gst_percent=Decimal("18.00"), status="active", is_active=True,
    )
    db_session.add(tr_plan)
    db_session.flush()
    trp = TrvProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"TP-{slug}", customer_id=cust.id, plan_id=tr_plan.id,
        trip_type="single_trip", region="asia", destination_country="Thailand",
        trip_start_date=today - timedelta(days=10), trip_end_date=today - timedelta(days=5), trip_days=6,
        travelers=[{"full_name": "Asha Rao", "age": 35, "passport_number_masked": "****1111"}],
        base_premium=Decimal("1694.92"), addons_total=Decimal("0.00"), gst_amount=Decimal("305.08"),
        final_premium=Decimal("2000.00"), underwriting_status="approved", customer_acceptance_status="accepted",
        created_at=now,
    )
    db_session.add(trp)
    db_session.flush()
    tr_pol = TrvPolicy(
        id=uuid.uuid4(), tenant_id=t1.id, policy_number=f"TRPOL-{slug}", proposal_id=trp.id, customer_id=cust.id,
        plan_id=tr_plan.id, trip_type="single_trip", region="asia", destination_country="Thailand",
        trip_start_date=today - timedelta(days=10), trip_end_date=today - timedelta(days=5), trip_days=6,
        currency="INR", sum_insured_amount=Decimal("100000.00"), deductible_amount=Decimal("500.00"),
        travelers=[{"full_name": "Asha Rao", "age": 35, "passport_number_masked": "****1111"}],
        total_premium=Decimal("2000.00"), status="expired", payment_status="verified", created_at=now,
    )
    db_session.add(tr_pol)
    db_session.flush()
    db_session.add(TrvPolicyPayment(
        id=uuid.uuid4(), tenant_id=t1.id, policy_id=tr_pol.id, amount=Decimal("2000.00"),
        payment_mode="card", transaction_reference=f"TRR-{slug}", payment_date=today, status="verified", created_at=now,
    ))
    db_session.add(TrvClaim(
        id=uuid.uuid4(), tenant_id=t1.id, claim_number=f"TCLM-{slug}", policy_id=tr_pol.id,
        claim_type="baggage_delay", incident_date=today - timedelta(days=7), reporter_name="Asha Rao",
        reporter_relation="self", claimed_amount=Decimal("1000.00"), deductible_applied=Decimal("500.00"),
        approved_amount=Decimal("500.00"), status="intimated", created_at=now,
    ))
    db_session.add(TrvCommission(
        id=uuid.uuid4(), tenant_id=t1.id, policy_id=tr_pol.id, commission_rate_percent=Decimal("10.00"),
        base_ex_gst_amount=Decimal("1500.00"), commission_amount=Decimal("150.00"), status="pending", created_at=now,
    ))
    db_session.commit()

    staff1 = api_client_factory(staff_ctx={"user_id": str(u1.id), "tenant_id": str(t1.id), "role": "Tenant Owner", "email": u1.email})
    staff2 = api_client_factory(staff_ctx={"user_id": str(u2.id), "tenant_id": str(t2.id), "role": "Tenant Owner", "email": u2.email})

    # 1. Full cross-vertical summary
    r = staff1.get("/api/v1/insurance/reports/summary")
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["sales"]["proposals_total"] == 4
    assert s["sales"]["proposals_approved"] == 3
    assert s["sales"]["policies_issued"] == 3
    assert Decimal(s["sales"]["conversion_rate_percent"]) == Decimal("75.00")
    assert Decimal(s["premium"]["total_booked_premium"]) == Decimal("17000.00")
    assert Decimal(s["premium"]["total_verified_collected"]) == Decimal("12000.00")
    assert Decimal(s["premium"]["outstanding_premium"]) == Decimal("5000.00")
    assert s["renewals"]["active_policies"] == 1
    assert s["renewals"]["expired_policies"] == 1
    assert s["renewals"]["lapsed_or_cancelled"] == 1
    assert s["claims"]["claims_total"] == 2
    assert s["claims"]["claims_open"] == 1
    assert s["claims"]["claims_settled"] == 1
    assert Decimal(s["claims"]["total_settled_amount"]) == Decimal("2500.00")
    assert Decimal(s["commissions"]["total_accrued"]) == Decimal("950.00")
    assert Decimal(s["commissions"]["total_paid"]) == Decimal("800.00")
    assert len(s["by_vertical"]) == 5

    # 2. Vertical filter works + invalid vertical -> 422
    rh = staff1.get("/api/v1/insurance/reports/summary?vertical=health")
    assert rh.status_code == 200, rh.text
    hs = rh.json()
    assert len(hs["by_vertical"]) == 1 and hs["by_vertical"][0]["vertical"] == "health"
    assert hs["sales"]["proposals_total"] == 2
    assert Decimal(hs["sales"]["conversion_rate_percent"]) == Decimal("50.00")
    assert Decimal(hs["premium"]["total_booked_premium"]) == Decimal("10000.00")
    assert staff1.get("/api/v1/insurance/reports/summary?vertical=invalid").status_code == 422

    # 3. CSV export
    rcsv = staff1.get("/api/v1/insurance/reports/policies/export")
    assert rcsv.status_code == 200, rcsv.text
    assert rcsv.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(rcsv.text)))
    assert rows[0] == [
        "vertical", "policy_number", "customer_name", "plan_name",
        "status", "payment_status", "premium", "start_date", "end_date",
    ]
    assert len(rows) == 4  # header + 3 policies
    pol_nums = {row[1] for row in rows[1:]}
    assert pol_nums == {f"HPOL-{slug}", f"MPOL-{slug}", f"TRPOL-{slug}"}

    # 4. Cross-tenant isolation (zero totals & header-only CSV)
    r2 = staff2.get("/api/v1/insurance/reports/summary")
    assert r2.status_code == 200
    assert r2.json()["sales"]["policies_issued"] == 0
    assert Decimal(r2.json()["premium"]["total_booked_premium"]) == Decimal("0.00")
    r2csv = staff2.get("/api/v1/insurance/reports/policies/export")
    assert r2csv.status_code == 200
    assert len(list(csv.reader(io.StringIO(r2csv.text)))) == 1
