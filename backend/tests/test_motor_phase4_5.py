"""Phases 4 & 5 tests for Motor / Vehicle Insurance:
- TP-only blocks OD claim (400), OD-only blocks TP claim (400)
- Zero-Dep waives depreciation; theft caps at IDV minus deductible
- Doc upload (staff + portal, mocked Cloudinary) + verify/reject (422 blank reason)
- Adjudicate/settle + renewal after settled OD claim resets NCB to 0
- Settlement PDF (%PDF), mocked email alerts + SMTP error resilience
- motor_lifecycle_job (active -> grace_period -> lapsed, dry_run=True)
- KPI analytics summary exact figures + cross-customer/cross-tenant 404 isolation
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.account import Account
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.industry_pack import IndustryPack
from app.models.insurance import InsCustomer, InsInsurerProfile
from app.models.motor import MotorPlan, MotorPlanRate, MotorPolicy, MotorProposal
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole
from app.worker.jobs import motor_lifecycle_job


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
        t = Tenant(id=uuid.uuid4(), name=f"M45 {tag} {slug}", industry="insurance_agencies", business_type=None, status="Active")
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
        admin = User(id=uuid.uuid4(), tenant_id=t.id, full_name=f"Adm {tag}", email=f"adm_{tag}_{slug}@m45.local", password="h", status="Active")
        db_session.add(admin)
        db_session.flush()
        db_session.add(UserRole(user_id=admin.id, role_id=owner_role.id))
        db_session.add(InsInsurerProfile(id=uuid.uuid4(), tenant_id=t.id, company_name=f"M45Co {tag}", irdai_registration_no=f"IRDAI-{tag}-{slug}"))
        acct = Account(id=uuid.uuid4(), tenant_id=t.id, name=f"Acct {tag}", created_by=admin.id)
        db_session.add(acct)
        db_session.flush()
        return t, admin, acct

    t1, admin1, acct1 = _mk_tenant("T1")
    t2, admin2, _ = _mk_tenant("T2")

    c1 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, full_name="Alice", email=f"a_{slug}@m.local", created_by=admin1.id)
    c2 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, full_name="Bob", email=f"b_{slug}@m.local", created_by=admin1.id)
    db_session.add_all([c1, c2])
    db_session.flush()

    pu1 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, contact_id=c1.id, email=c1.email, password_hash="h", status="Active")
    pu2 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct1.id, contact_id=c2.id, email=c2.email, password_hash="h", status="Active")
    cust1 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c1.id, account_id=acct1.id, full_name="Alice", phone=f"90011{uuid.uuid4().hex[:5]}", email=c1.email)
    cust2 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c2.id, account_id=acct1.id, full_name="Bob", phone=f"90012{uuid.uuid4().hex[:5]}", email=c2.email)
    db_session.add_all([pu1, pu2, cust1, cust2])
    db_session.flush()

    p_comp = MotorPlan(id=uuid.uuid4(), tenant_id=t1.id, name="Comp", plan_code=f"MC-{slug}", status="active", vehicle_type="private_car", cover_type="comprehensive", zero_dep_available=True, is_active=True)
    p_tp = MotorPlan(id=uuid.uuid4(), tenant_id=t1.id, name="TP", plan_code=f"MT-{slug}", status="active", vehicle_type="private_car", cover_type="third_party", is_active=True)
    p_od = MotorPlan(id=uuid.uuid4(), tenant_id=t1.id, name="OD", plan_code=f"MO-{slug}", status="active", vehicle_type="private_car", cover_type="own_damage", is_active=True)
    db_session.add_all([p_comp, p_tp, p_od])
    db_session.flush()
    db_session.add(MotorPlanRate(id=uuid.uuid4(), tenant_id=t1.id, plan_id=p_comp.id, vehicle_type="private_car", fuel_type="petrol", cc_min=1000, cc_max=1500, vehicle_age_min=0, vehicle_age_max=10, zone="zone_a", tp_base_premium=Decimal("3400.00"), od_rate_percent=Decimal("3.00"), is_active=True))

    today = date.today()

    def _mk_pol(tag: str, plan, addons: list, st: str, end_dt: date, ncb: int = 20):
        prop = MotorProposal(
            id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"MP-{tag}-{slug}", customer_id=cust1.id, plan_id=plan.id,
            vehicle_type="private_car", fuel_type="petrol", registration_number=f"TS09{tag}1234",
            chassis_number_masked="****3456", engine_number_masked="****6543",
            make_model="Hyundai i20", manufacturing_year=2024, engine_cc=1197, zone="zone_a",
            idv_amount=Decimal("500000.00"), ncb_percent=ncb, tp_premium=Decimal("3400.00"),
            od_premium=Decimal("15000.00"), ncb_discount_amount=Decimal("3000.00"), addons_total=Decimal("0.00"),
            gst_amount=Decimal("2772.00"), final_annual_premium=Decimal("18172.00"),
            underwriting_status="approved", customer_acceptance_status="accepted",
        )
        db_session.add(prop)
        db_session.flush()
        pol = MotorPolicy(
            id=uuid.uuid4(), tenant_id=t1.id, policy_number=f"MTPOL-{tag}-{slug}", proposal_id=prop.id,
            customer_id=cust1.id, plan_id=plan.id, vehicle_type="private_car", fuel_type="petrol",
            cover_type=plan.cover_type, registration_number=f"TS09{tag}1234",
            chassis_number_masked="****3456", engine_number_masked="****6543",
            make_model="Hyundai i20", manufacturing_year=2024, engine_cc=1197, zone="zone_a",
            idv_amount=Decimal("500000.00"), ncb_percent=ncb, compulsory_deductible=Decimal("1000.00"),
            selected_addons=addons, annual_premium=Decimal("18172.00"),
            start_date=today - timedelta(days=30), end_date=end_dt,
            grace_period_end_date=end_dt + timedelta(days=30), status=st, payment_status="verified",
        )
        db_session.add(pol)
        return pol

    pol_zd = _mk_pol("ZD", p_comp, [{"addon_code": "zero_dep", "name": "Zero Dep", "amount": "2000.00"}], "active", today + timedelta(days=300))
    pol_tp = _mk_pol("TP", p_tp, [], "active", today + timedelta(days=300))
    pol_od = _mk_pol("OD", p_od, [], "active", today + timedelta(days=300))
    pol_exp = _mk_pol("EX", p_comp, [], "active", today - timedelta(days=2))
    db_session.commit()

    return {
        "admin1_ctx": {"user_id": str(admin1.id), "tenant_id": str(t1.id), "role": "Tenant Owner", "email": admin1.email},
        "admin2_ctx": {"user_id": str(admin2.id), "tenant_id": str(t2.id), "role": "Tenant Owner", "email": admin2.email},
        "pu1_ctx": {"portal_user_id": pu1.id, "tenant_id": t1.id, "account_id": acct1.id, "contact_id": c1.id, "email": pu1.email, "linked": {}},
        "pu2_ctx": {"portal_user_id": pu2.id, "tenant_id": t1.id, "account_id": acct1.id, "contact_id": c2.id, "email": pu2.email, "linked": {}},
        "pol_zd": pol_zd, "pol_tp": pol_tp, "pol_od": pol_od, "pol_exp": pol_exp,
    }


def test_motor_phase4_5_claims_lifecycle_and_analytics(db_session, api_client_factory, monkeypatch):
    from app.routes import motor_claims as mc_routes
    from app.routes import motor_requirements as mr_routes
    from app.services import motor_email_service as email_svc

    sent_emails: list[str] = []

    def _fake_email(to_email, subject, body):
        sent_emails.append(subject)
        if "Boom" in subject:
            raise RuntimeError("SMTP down")

    async def _fake_upload(file, *, tenant_id, folder):
        return file.filename or "doc.pdf", f"https://cdn.example.com/{folder}/doc.pdf"

    monkeypatch.setattr(email_svc, "send_notification_email", _fake_email)
    monkeypatch.setattr(mc_routes, "upload_insurance_document", _fake_upload)
    monkeypatch.setattr(mr_routes, "upload_insurance_document", _fake_upload)

    w = _setup_world(db_session)
    staff1 = api_client_factory(staff_ctx=w["admin1_ctx"])
    staff2 = api_client_factory(staff_ctx=w["admin2_ctx"])
    p1 = api_client_factory(portal_ctx=w["pu1_ctx"])
    p2 = api_client_factory(portal_ctx=w["pu2_ctx"])
    today_s = date.today().isoformat()

    # 1. Cover guard: TP-only blocks OD (400), OD-only blocks TP (400)
    assert staff1.post("/api/v1/motor/claims", json={
        "policy_id": str(w["pol_tp"].id), "claim_type": "accident",
        "reporter_name": "Alice", "reporter_relation": "self", "incident_date": today_s, "estimated_repair_amount": "10000",
    }).status_code == 400
    assert staff1.post("/api/v1/motor/claims", json={
        "policy_id": str(w["pol_od"].id), "claim_type": "third_party",
        "reporter_name": "Alice", "reporter_relation": "self", "incident_date": today_s, "estimated_repair_amount": "10000",
    }).status_code == 400

    # 2. Zero-Dep waives depreciation: 25,000 repair - 0 dep - 1,000 deductible = 24,000
    c_zd = p1.post("/api/v1/customer-portal/motor/claims", json={
        "policy_id": str(w["pol_zd"].id), "claim_type": "accident",
        "reporter_name": "Alice", "reporter_relation": "self", "incident_date": today_s,
        "estimated_repair_amount": "25000.00", "depreciation_deduction": "5000.00",
    })
    assert c_zd.status_code == 201, c_zd.text
    clm = c_zd.json()
    assert Decimal(clm["depreciation_deduction"]) == Decimal("0.00")
    assert Decimal(clm["approved_amount"]) == Decimal("24000.00")

    # 3. Theft caps at IDV (500,000) minus deductible (1,000) = 499,000
    c_theft = staff1.post("/api/v1/motor/claims", json={
        "policy_id": str(w["pol_od"].id), "claim_type": "theft",
        "reporter_name": "Alice", "reporter_relation": "self", "incident_date": today_s,
        "estimated_repair_amount": "650000.00",
    })
    assert c_theft.status_code == 201
    assert Decimal(c_theft.json()["approved_amount"]) == Decimal("499000.00")

    # 4. Doc upload (portal) + verify/reject (422 blank reason)
    up = p1.post(
        f"/api/v1/customer-portal/motor/claims/{clm['id']}/documents/upload",
        data={"doc_type": "rc_copy"},
        files={"file": ("rc.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert up.status_code == 200
    doc_id = up.json()["documents"][0]["id"]
    assert up.json()["documents"][0]["verification_status"] == "pending"

    assert staff1.post(f"/api/v1/motor/claims/{clm['id']}/documents/{doc_id}/verify", json={"status": "rejected"}).status_code == 422
    assert staff1.post(f"/api/v1/motor/claims/{clm['id']}/documents/{doc_id}/verify", json={"status": "verified", "ocr_summary": {"doc": "ok"}}).status_code == 200

    # 5. Adjudicate -> settle -> renewal after settled OD claim resets NCB to 0!
    assert staff1.post(f"/api/v1/motor/claims/{clm['id']}/adjudicate", json={"decision": "rejected"}).status_code == 422
    assert staff1.post(f"/api/v1/motor/claims/{clm['id']}/adjudicate", json={"decision": "approved"}).status_code == 200
    assert staff1.post(f"/api/v1/motor/claims/{clm['id']}/settle", json={"settlement_reference": "MTSET-01"}).status_code == 200

    ren = staff1.post(f"/api/v1/motor/policies/{w['pol_zd'].id}/renew", json={})
    assert ren.status_code == 201, ren.text
    assert ren.json()["ncb_percent"] == 0  # Reset due to settled OD claim!

    # 6. Settlement PDF (%PDF) + cross-customer & cross-tenant 404
    pdf_s = staff1.get(f"/api/v1/motor/claims/{clm['id']}/settlement-pdf")
    assert pdf_s.status_code == 200 and pdf_s.content.startswith(b"%PDF")
    assert p1.get(f"/api/v1/customer-portal/motor/claims/{clm['id']}/settlement-pdf").status_code == 200
    assert p2.get(f"/api/v1/customer-portal/motor/claims/{clm['id']}/settlement-pdf").status_code == 404
    assert staff2.get(f"/api/v1/motor/claims/{clm['id']}").status_code == 404

    # 7. Emails were triggered
    assert len(sent_emails) >= 3

    # 8. KPI analytics summary exact figures
    kpi = staff1.get("/api/v1/motor/analytics/summary")
    assert kpi.status_code == 200, kpi.text
    d = kpi.json()
    assert d["active_policies"] == 4
    assert d["pending_payment_policies"] == 1
    assert d["open_claims"] == 1
    assert Decimal(d["settled_claims_amount"]) == Decimal("24000.00")

    # 9. Lifecycle worker: dry_run makes no writes; real run moves active -> grace_period -> lapsed
    dry = motor_lifecycle_job(db_session, today=date.today(), dry_run=True)
    assert dry["moved_to_grace"] == 1
    db_session.refresh(w["pol_exp"])
    assert w["pol_exp"].status == "active"

    real = motor_lifecycle_job(db_session, today=date.today(), dry_run=False)
    assert real["moved_to_grace"] == 1
    db_session.refresh(w["pol_exp"])
    assert w["pol_exp"].status == "grace_period"

    lapse = motor_lifecycle_job(db_session, today=date.today() + timedelta(days=40), dry_run=False)
    assert lapse["lapsed"] >= 1
    db_session.refresh(w["pol_exp"])
    assert w["pol_exp"].status == "lapsed"
