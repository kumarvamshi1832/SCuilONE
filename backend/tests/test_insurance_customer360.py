"""Tests for read-only Cross-Vertical Customer 360° Insurance Dashboard."""
from __future__ import annotations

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
    InsCustomer,
    InsPlan,
    InsPolicy,
    InsPolicyMember,
    InsPolicyPayment,
    InsProposal,
)
from app.models.motor import MotorClaim, MotorPlan, MotorPolicy, MotorPolicyPayment, MotorProposal
from app.models.personal_accident import PaClaim, PaPlan, PaPolicy, PaPolicyPayment, PaProposal
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.term_life import TlDeathClaim, TlPlan, TlPolicy, TlPolicyPayment, TlProposal
from app.models.travel import TrvClaim, TrvPlan, TrvPolicy, TrvPolicyPayment, TrvProposal
from app.models.user import User
from app.models.user_role import UserRole


def _seed_pack_and_tenant(db_session, name_prefix: str):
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
    tenant = Tenant(id=uuid.uuid4(), name=f"{name_prefix} {slug}", industry="insurance_agencies", business_type=None, status="Active")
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
    user = User(id=uuid.uuid4(), tenant_id=tenant.id, full_name="Admin", email=f"adm_{slug}@c360.local", password="h", status="Active")
    db_session.add(user)
    db_session.flush()
    db_session.add(UserRole(user_id=user.id, role_id=owner_role.id))
    return tenant, user, slug


def test_customer_360_all_verticals_and_cross_tenant_404(db_session, api_client_factory):
    t1, u1, slug = _seed_pack_and_tenant(db_session, "C360-T1")
    t2, u2, slug2 = _seed_pack_and_tenant(db_session, "C360-T2")
    today = date.today()
    now = utcnow_naive()

    raw_pan = "ABCDE1234F"
    cust = InsCustomer(
        id=uuid.uuid4(),
        tenant_id=t1.id,
        full_name="Priya Sharma",
        phone=f"98800{uuid.uuid4().hex[:5]}",
        email=f"priya_{slug}@mail.local",
        pan=raw_pan,
        id_type="aadhaar",
        id_number_masked="9988",
        kyc_status="verified",
    )
    other_cust = InsCustomer(
        id=uuid.uuid4(),
        tenant_id=t2.id,
        full_name="Other Tenant Cust",
        phone=f"98801{uuid.uuid4().hex[:5]}",
        email=f"other_{slug2}@mail.local",
    )
    db_session.add_all([cust, other_cust])
    db_session.flush()

    # ── Health ──
    h_plan = InsPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="Health Gold", plan_code=f"HG-{slug}",
        plan_type="individual", sum_insured_options=[500000], status="active", is_active=True,
    )
    db_session.add(h_plan)
    db_session.flush()
    h_prop = InsProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"HPROP-{slug}", customer_id=cust.id, plan_id=h_plan.id,
        base_payable=Decimal("10000.00"), final_payable=Decimal("10000.00"), underwriting_status="approved",
        customer_acceptance_status="accepted", created_at=now - timedelta(days=50),
    )
    db_session.add(h_prop)
    db_session.flush()
    h_pol = InsPolicy(
        id=uuid.uuid4(), tenant_id=t1.id, policy_number=f"HPOL-{slug}", proposal_id=h_prop.id, customer_id=cust.id,
        plan_id=h_plan.id, sum_insured=Decimal("500000.00"), remaining_sum_insured=Decimal("500000.00"),
        total_premium=Decimal("10000.00"), status="active", payment_status="verified",
        start_date=today - timedelta(days=30), end_date=today + timedelta(days=335),
        created_at=now - timedelta(days=40),
    )
    db_session.add(h_pol)
    db_session.flush()
    h_mem = InsPolicyMember(
        id=uuid.uuid4(), tenant_id=t1.id, policy_id=h_pol.id, full_name="Priya Sharma", relation="self",
        dob=date(1992, 5, 1),
    )
    db_session.add(h_mem)
    db_session.flush()
    db_session.add(InsPolicyPayment(
        id=uuid.uuid4(), tenant_id=t1.id, policy_id=h_pol.id, amount=Decimal("10000.00"),
        payment_mode="upi", reference_number=f"HREF-{slug}", verification_status="verified",
        paid_at=now - timedelta(days=39), created_at=now - timedelta(days=39),
    ))
    db_session.add(InsClaim(
        id=uuid.uuid4(), tenant_id=t1.id, claim_number=f"HCLM-{slug}", policy_id=h_pol.id, policy_member_id=h_mem.id,
        claim_type="cashless", diagnosis="Fever", admission_date=today - timedelta(days=10),
        claimed_amount=Decimal("2000.00"), approved_amount=Decimal("1500.00"), settled_amount=Decimal("1500.00"),
        status="settled", created_at=now - timedelta(days=10), updated_at=now - timedelta(days=8),
    ))

    # ── Term Life ──
    tl_plan = TlPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="Term Shield", plan_code=f"TL-{slug}",
        term_min_years=10, term_max_years=30, min_entry_age=18, max_entry_age=60,
        sum_assured_options=[5000000], gst_percent=Decimal("18.00"), status="active", is_active=True,
    )
    db_session.add(tl_plan)
    db_session.flush()
    tl_prop = TlProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"TLPROP-{slug}", customer_id=cust.id, plan_id=tl_plan.id,
        term_years=20, sum_assured=Decimal("5000000.00"), is_smoker=False,
        base_annual_premium=Decimal("8000.00"), riders_total=Decimal("0.00"),
        loading_percent=Decimal("0.00"), loading_amount=Decimal("0.00"), final_annual_premium=Decimal("8000.00"),
        underwriting_status="submitted", customer_acceptance_status="pending",
        created_at=now - timedelta(days=5),
    )
    db_session.add(tl_prop)
    db_session.flush()
    tl_pol = TlPolicy(
        id=uuid.uuid4(), tenant_id=t1.id, policy_number=f"TLPOL-{slug}", proposal_id=tl_prop.id, customer_id=cust.id,
        plan_id=tl_plan.id, sum_assured=Decimal("5000000.00"), term_years=20, annual_premium=Decimal("8000.00"),
        start_date=today, end_date=today + timedelta(days=3650), effective_or_revival_date=today,
        status="active", payment_status="verified", created_at=now - timedelta(days=4),
    )
    db_session.add(tl_pol)
    db_session.flush()
    db_session.add(TlPolicyPayment(
        id=uuid.uuid4(), tenant_id=t1.id, policy_id=tl_pol.id, amount=Decimal("8000.00"),
        payment_mode="neft", transaction_reference=f"TLREF-{slug}", payment_date=today, status="verified",
        created_at=now - timedelta(days=3),
    ))
    db_session.add(TlDeathClaim(
        id=uuid.uuid4(), tenant_id=t1.id, claim_number=f"TLCLM-{slug}", policy_id=tl_pol.id,
        reported_via="walk_in", reporter_name="Nominee", reporter_relation="spouse",
        cause_of_death="natural", date_of_death=today, payout_amount=Decimal("5000000.00"),
        status="intimated", created_at=now - timedelta(days=2),
    ))

    # ── PA ──
    pa_plan = PaPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="PA Plus", plan_code=f"PA-{slug}",
        min_entry_age=18, max_entry_age=65, sum_insured_options=[1000000], gst_percent=Decimal("18.00"),
        status="active", is_active=True,
    )
    db_session.add(pa_plan)
    db_session.flush()
    pa_prop = PaProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"PAPROP-{slug}", customer_id=cust.id, plan_id=pa_plan.id,
        occupation_class="class_1", sum_insured=Decimal("1000000.00"),
        base_annual_premium=Decimal("2000.00"), final_annual_premium=Decimal("2000.00"),
        underwriting_status="approved", customer_acceptance_status="accepted",
        created_at=now - timedelta(days=25),
    )
    db_session.add(pa_prop)
    db_session.flush()
    pa_pol = PaPolicy(
        id=uuid.uuid4(), tenant_id=t1.id, policy_number=f"PAPOL-{slug}", proposal_id=pa_prop.id, customer_id=cust.id,
        plan_id=pa_plan.id, occupation_class="class_1", sum_insured=Decimal("1000000.00"), annual_premium=Decimal("2000.00"),
        start_date=today, end_date=today + timedelta(days=365), status="active", payment_status="verified",
        created_at=now - timedelta(days=24),
    )
    db_session.add(pa_pol)
    db_session.flush()
    db_session.add(PaPolicyPayment(
        id=uuid.uuid4(), tenant_id=t1.id, policy_id=pa_pol.id, amount=Decimal("2000.00"),
        payment_mode="card", transaction_reference=f"PAREF-{slug}", payment_date=today, status="under_verification",
        created_at=now - timedelta(days=23),
    ))
    db_session.add(PaClaim(
        id=uuid.uuid4(), tenant_id=t1.id, claim_number=f"PACLM-{slug}", policy_id=pa_pol.id,
        claim_type="ttd", reported_via="walk_in", reporter_name="Priya", reporter_relation="self",
        accident_date=today, payout_amount=Decimal("500.00"), status="settled",
        settled_at=now - timedelta(days=1), created_at=now - timedelta(days=6),
    ))

    # ── Motor ──
    m_plan = MotorPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="Car Shield", plan_code=f"MC-{slug}",
        vehicle_type="private_car", cover_type="comprehensive", gst_percent=Decimal("18.00"),
        status="active", is_active=True,
    )
    db_session.add(m_plan)
    db_session.flush()
    m_prop = MotorProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"MPROP-{slug}", customer_id=cust.id, plan_id=m_plan.id,
        vehicle_type="private_car", fuel_type="petrol",
        registration_number="MH12AB1234", make_model="Honda City", manufacturing_year=2022,
        engine_cc=1498, zone="zone_a", idv_amount=Decimal("800000.00"),
        tp_premium=Decimal("3000.00"), od_premium=Decimal("9000.00"), gst_amount=Decimal("2160.00"),
        final_annual_premium=Decimal("14160.00"), underwriting_status="under_review",
        customer_acceptance_status="pending", chassis_number_masked="****9999", engine_number_masked="****8888",
        created_at=now - timedelta(days=15),
    )
    db_session.add(m_prop)
    db_session.flush()
    m_pol = MotorPolicy(
        id=uuid.uuid4(), tenant_id=t1.id, policy_number=f"MPOL-{slug}", proposal_id=m_prop.id, customer_id=cust.id,
        plan_id=m_plan.id, vehicle_type="private_car", fuel_type="petrol", cover_type="comprehensive",
        registration_number="MH12AB1234", make_model="Honda City", manufacturing_year=2022,
        engine_cc=1498, zone="zone_a", idv_amount=Decimal("800000.00"), annual_premium=Decimal("14160.00"),
        start_date=today, end_date=today + timedelta(days=365), status="pending_payment", payment_status="pending",
        chassis_number_masked="****9999", engine_number_masked="****8888",
        created_at=now - timedelta(days=14),
    )
    db_session.add(m_pol)
    db_session.flush()
    db_session.add(MotorPolicyPayment(
        id=uuid.uuid4(), tenant_id=t1.id, policy_id=m_pol.id, amount=Decimal("14160.00"),
        payment_mode="upi", transaction_reference=f"MREF-{slug}", payment_date=today, status="rejected",
        created_at=now - timedelta(days=13),
    ))
    db_session.add(MotorClaim(
        id=uuid.uuid4(), tenant_id=t1.id, claim_number=f"MCLM-{slug}", policy_id=m_pol.id,
        claim_type="accident", reported_via="walk_in", reporter_name="Priya", reporter_relation="self",
        incident_date=today, estimated_repair_amount=Decimal("5000.00"), approved_amount=Decimal("4000.00"),
        status="under_review", created_at=now - timedelta(days=12),
    ))

    # ── Travel ──
    tr_plan = TrvPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="Schengen Care", plan_code=f"TR-{slug}",
        trip_type="single_trip", region="schengen", currency="EUR",
        sum_insured_amount=Decimal("50000.00"), deductible_amount=Decimal("100.00"),
        schengen_compliant=True, max_trip_days=90, gst_percent=Decimal("18.00"), status="active", is_active=True,
    )
    db_session.add(tr_plan)
    db_session.flush()
    tr_prop = TrvProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"TRPROP-{slug}", customer_id=cust.id, plan_id=tr_plan.id,
        trip_type="single_trip", region="schengen", destination_country="France",
        trip_start_date=today, trip_end_date=today + timedelta(days=10), trip_days=11,
        travelers=[{"full_name": "Priya", "age": 32, "passport_number_masked": "****4567"}],
        base_premium=Decimal("1000.00"), addons_total=Decimal("0.00"), gst_amount=Decimal("180.00"),
        final_premium=Decimal("1180.00"), underwriting_status="approved", customer_acceptance_status="accepted",
        created_at=now - timedelta(days=20),
    )
    db_session.add(tr_prop)
    db_session.flush()
    tr_pol = TrvPolicy(
        id=uuid.uuid4(), tenant_id=t1.id, policy_number=f"TRPOL-{slug}", proposal_id=tr_prop.id, customer_id=cust.id,
        plan_id=tr_plan.id, trip_type="single_trip", region="schengen", destination_country="France",
        trip_start_date=today, trip_end_date=today + timedelta(days=10), trip_days=11, currency="EUR",
        sum_insured_amount=Decimal("50000.00"), deductible_amount=Decimal("100.00"),
        travelers=[{"full_name": "Priya", "age": 32, "passport_number_masked": "****4567"}],
        total_premium=Decimal("1180.00"), status="active", payment_status="verified",
        created_at=now - timedelta(days=19),
    )
    db_session.add(tr_pol)
    db_session.flush()
    db_session.add(TrvPolicyPayment(
        id=uuid.uuid4(), tenant_id=t1.id, policy_id=tr_pol.id, amount=Decimal("1180.00"),
        payment_mode="online", transaction_reference=f"TRREF-{slug}", payment_date=today, status="verified",
        created_at=now - timedelta(days=18),
    ))
    db_session.add(TrvClaim(
        id=uuid.uuid4(), tenant_id=t1.id, claim_number=f"TRCLM-{slug}", policy_id=tr_pol.id,
        claim_type="medical", incident_date=today, reporter_name="Priya", reporter_relation="self",
        claimed_amount=Decimal("500.00"), deductible_applied=Decimal("100.00"), approved_amount=Decimal("400.00"),
        status="settled", settled_at=now, created_at=now - timedelta(hours=2),
    ))
    db_session.commit()

    staff = api_client_factory(
        staff_ctx={"user_id": str(u1.id), "tenant_id": str(t1.id), "role": "Tenant Owner", "email": u1.email}
    )

    # 1. Cross-tenant customer -> 404
    r404 = staff.get(f"/api/v1/insurance/customers/{other_cust.id}/360")
    assert r404.status_code == 404

    # 2. Full 360 response across all 5 verticals
    r = staff.get(f"/api/v1/insurance/customers/{cust.id}/360")
    assert r.status_code == 200, r.text
    body = r.json()

    # Raw PAN never leaked
    assert raw_pan not in r.text
    assert body["customer"]["pan_masked"] == "******234F"
    assert body["customer"]["id_number_masked"] == "9988"

    verticals = {p["vertical"] for p in body["policies"]}
    assert verticals == {"health", "term_life", "personal_accident", "motor", "travel"}
    assert len(body["policies"]) == 5
    assert len(body["proposals"]) == 5
    assert len(body["claims"]) == 5
    assert len(body["payments"]) == 5

    summary = body["summary"]
    assert summary["active_policies"] == 4  # motor is pending_payment
    assert Decimal(summary["total_booked_premium"]) == Decimal("35340.00")  # 10000+8000+2000+14160+1180
    assert Decimal(summary["total_verified_payments"]) == Decimal("19180.00")  # 10000+8000+1180
    assert Decimal(summary["total_settled_claims"]) == Decimal("2400.00")  # 1500+500+400
    assert summary["pending_proposals"] == 2  # tl submitted, motor under_review
    assert summary["open_claims"] == 2  # tl intimated, motor under_review

    # Timeline sorted newest-first and capped at 50
    tl = body["timeline"]
    assert 0 < len(tl) <= 50
    timestamps = [item["timestamp"] for item in tl if item["timestamp"]]
    assert timestamps == sorted(timestamps, reverse=True)
    assert tl[0]["reference"] == f"TRCLM-{slug}"
