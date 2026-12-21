"""Tests for:
1. Per-document verification workflow (Health & Term Life claims)
2. Term Life renewal / grace / lapse lifecycle worker job & email reminders
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.audit_log import AuditLog
from app.models.industry_pack import IndustryPack
from app.models.insurance import (
    InsClaim,
    InsCustomer,
    InsHospitalNetwork,
    InsMember,
    InsPlan,
    InsPolicy,
    InsPolicyMember,
    InsProposal,
)
from app.models.notification import Notification
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.term_life import TlDeathClaim, TlDeathClaimHistory, TlPlan, TlPolicy, TlProposal
from app.models.user import User
from app.models.user_role import UserRole
from app.worker.jobs import JOBS, term_life_lifecycle_job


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

    def _make_tenant(slug: str):
        t = Tenant(id=uuid.uuid4(), name=f"Upgrades {slug}", industry="insurance_agencies", business_type=None, status="Active")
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
        admin = User(id=uuid.uuid4(), tenant_id=t.id, full_name=f"Admin {slug}", email=f"admin_{slug}@upg.local", password="h", status="Active")
        db_session.add(admin)
        db_session.flush()
        db_session.add(UserRole(user_id=admin.id, role_id=owner_role.id))

        cust = InsCustomer(id=uuid.uuid4(), tenant_id=t.id, full_name="Priya Nair", phone=f"98330{uuid.uuid4().hex[:5]}", email=f"priya_{slug}@mail.local")
        db_session.add(cust)
        db_session.flush()

        # Health claim
        h_plan = InsPlan(id=uuid.uuid4(), tenant_id=t.id, name="Health Pro", plan_code=f"HP-{slug}", plan_type="individual", status="active", sum_insured_options=[500000], tenure_options=[1], is_active=True)
        h_hosp = InsHospitalNetwork(id=uuid.uuid4(), tenant_id=t.id, name="City Hosp", hospital_code=f"H-{slug}", city="Hyderabad", state="TS", is_cashless=True, is_active=True)
        h_mem = InsMember(id=uuid.uuid4(), tenant_id=t.id, customer_id=cust.id, full_name="Priya Nair", relation="self", dob=date(1990, 1, 1), gender="female")
        db_session.add_all([h_plan, h_hosp, h_mem])
        db_session.flush()
        h_prop = InsProposal(id=uuid.uuid4(), tenant_id=t.id, proposal_number=f"HP-{slug}", customer_id=cust.id, plan_id=h_plan.id, base_payable=Decimal("10000.00"), final_payable=Decimal("11800.00"), underwriting_status="approved")
        db_session.add(h_prop)
        db_session.flush()
        h_pol = InsPolicy(id=uuid.uuid4(), tenant_id=t.id, policy_number=f"HPOL-{slug}", proposal_id=h_prop.id, customer_id=cust.id, plan_id=h_plan.id, sum_insured=Decimal("500000.00"), remaining_sum_insured=Decimal("500000.00"), total_premium=Decimal("11800.00"), start_date=date(2026, 1, 1), end_date=date(2027, 1, 1), status="active", payment_status="verified")
        db_session.add(h_pol)
        db_session.flush()
        h_pm = InsPolicyMember(id=uuid.uuid4(), tenant_id=t.id, policy_id=h_pol.id, member_id=h_mem.id, full_name="Priya Nair", relation="self", dob=date(1990, 1, 1), gender="female")
        db_session.add(h_pm)
        db_session.flush()
        h_claim = InsClaim(
            id=uuid.uuid4(),
            tenant_id=t.id,
            claim_number=f"HCLM-{slug}",
            policy_id=h_pol.id,
            policy_member_id=h_pm.id,
            hospital_id=h_hosp.id,
            claim_type="cashless",
            diagnosis="Routine",
            admission_date=date(2026, 6, 1),
            discharge_date=date(2026, 6, 2),
            claimed_amount=Decimal("20000.00"),
            status="under_review",
            documents=[{"doc_type": "legacy_bill", "file_name": "old.pdf", "url": "https://cdn/old.pdf"}],
        )
        db_session.add(h_claim)

        # Term Life plan + policy + death claim
        tl_plan = TlPlan(id=uuid.uuid4(), tenant_id=t.id, name="Term Pro", plan_code=f"TP-{slug}", status="active", sum_assured_options=[10000000], is_active=True)
        db_session.add(tl_plan)
        db_session.flush()
        tl_prop = TlProposal(id=uuid.uuid4(), tenant_id=t.id, proposal_number=f"TLP-{slug}", customer_id=cust.id, plan_id=tl_plan.id, term_years=20, sum_assured=Decimal("10000000.00"), base_annual_premium=Decimal("10000.00"), final_annual_premium=Decimal("11800.00"), underwriting_status="approved", customer_acceptance_status="accepted")
        db_session.add(tl_prop)
        db_session.flush()
        tl_pol = TlPolicy(id=uuid.uuid4(), tenant_id=t.id, policy_number=f"TLPOL-{slug}", proposal_id=tl_prop.id, customer_id=cust.id, plan_id=tl_plan.id, sum_assured=Decimal("10000000.00"), term_years=20, annual_premium=Decimal("11800.00"), start_date=date(2024, 1, 1), end_date=date(2026, 12, 10), effective_or_revival_date=date(2024, 1, 1), grace_period_end_date=None, status="active", payment_status="verified")
        db_session.add(tl_pol)
        db_session.flush()
        tl_claim = TlDeathClaim(id=uuid.uuid4(), tenant_id=t.id, claim_number=f"TLCLM-{slug}", policy_id=tl_pol.id, reported_via="walk_in", reporter_name="Nominee", reporter_relation="spouse", cause_of_death="natural", date_of_death=date(2026, 6, 1), status="intimated")
        db_session.add(tl_claim)
        db_session.commit()

        return {
            "tenant": t,
            "cust": cust,
            "tl_plan": tl_plan,
            "h_claim": h_claim,
            "tl_pol": tl_pol,
            "tl_claim": tl_claim,
            "ctx": {"user_id": str(admin.id), "tenant_id": str(t.id), "role": "Tenant Owner", "email": admin.email},
        }

    return {"a": _make_tenant(uuid.uuid4().hex[:6]), "b": _make_tenant(uuid.uuid4().hex[:6])}


def test_claim_doc_verification_workflow_health_and_term_life(db_session, api_client_factory, monkeypatch):
    w = _setup_world(db_session)
    staff_a = api_client_factory(staff_ctx=w["a"]["ctx"])
    staff_b = api_client_factory(staff_ctx=w["b"]["ctx"])

    async def _fake_upload(file, *, tenant_id, folder):
        return file.filename or "doc.pdf", f"https://cdn.example.com/{folder}/doc.pdf"

    monkeypatch.setattr("app.routes.insurance_claims.upload_insurance_document", _fake_upload)
    monkeypatch.setattr("app.routes.term_life_claims.upload_insurance_document", _fake_upload)

    # ── Health claim upload & verify ──
    h_id = str(w["a"]["h_claim"].id)
    res_h_up = staff_a.post(
        f"/api/v1/insurance/claims/{h_id}/documents/upload",
        data={"doc_type": "discharge_summary"},
        files={"file": ("ds.pdf", b"%PDF-1.4\nds", "application/pdf")},
    )
    assert res_h_up.status_code == 200, res_h_up.text
    h_docs = res_h_up.json()["documents"]
    assert len(h_docs) == 2  # legacy doc preserved + new doc
    new_h_doc = h_docs[1]
    assert new_h_doc["id"]
    assert new_h_doc["verification_status"] == "pending"
    assert new_h_doc["ocr_status"] == "not_run"
    assert new_h_doc["ocr_summary"] is None

    # Reject without reason -> 422
    assert (
        staff_a.post(
            f"/api/v1/insurance/claims/{h_id}/documents/{new_h_doc['id']}/verify",
            json={"status": "rejected"},
        ).status_code
        == 422
    )

    # Cross-tenant -> 404
    assert (
        staff_b.post(
            f"/api/v1/insurance/claims/{h_id}/documents/{new_h_doc['id']}/verify",
            json={"status": "verified"},
        ).status_code
        == 404
    )

    # Verify with ocr_summary
    res_h_ver = staff_a.post(
        f"/api/v1/insurance/claims/{h_id}/documents/{new_h_doc['id']}/verify",
        json={"status": "verified", "ocr_summary": {"bill_total": "20000.00"}},
    )
    assert res_h_ver.status_code == 200, res_h_ver.text
    vdoc = res_h_ver.json()["documents"][1]
    assert vdoc["verification_status"] == "verified"
    assert vdoc["ocr_status"] == "completed"
    assert vdoc["ocr_summary"] == {"bill_total": "20000.00"}
    assert vdoc["verified_at"] is not None

    # ── Term Life claim upload & reject ──
    tl_id = str(w["a"]["tl_claim"].id)
    res_tl_up = staff_a.post(
        f"/api/v1/term-life/claims/{tl_id}/documents/upload",
        data={"doc_type": "death_certificate"},
        files={"file": ("dc.pdf", b"%PDF-1.4\ndc", "application/pdf")},
    )
    assert res_tl_up.status_code == 200, res_tl_up.text
    tl_doc = res_tl_up.json()["documents"][0]
    assert tl_doc["verification_status"] == "pending"

    res_tl_rej = staff_a.post(
        f"/api/v1/term-life/claims/{tl_id}/documents/{tl_doc['id']}/verify",
        json={"status": "rejected", "rejection_reason": "Blurry scan"},
    )
    assert res_tl_rej.status_code == 200, res_tl_rej.text
    rdoc = res_tl_rej.json()["documents"][0]
    assert rdoc["verification_status"] == "rejected"
    assert rdoc["rejection_reason"] == "Blurry scan"

    # Cross-tenant -> 404
    assert (
        staff_b.post(
            f"/api/v1/term-life/claims/{tl_id}/documents/{tl_doc['id']}/verify",
            json={"status": "verified"},
        ).status_code
        == 404
    )

    # Audit & history entries recorded
    assert (
        db_session.query(AuditLog)
        .filter(AuditLog.tenant_id == w["a"]["tenant"].id, AuditLog.module == "ins_claims")
        .count()
        >= 1
    )
    assert (
        db_session.query(TlDeathClaimHistory)
        .filter(TlDeathClaimHistory.claim_id == w["a"]["tl_claim"].id)
        .count()
        >= 2
    )


def test_term_life_lifecycle_job_transitions_dry_run_and_email_resilience(db_session, monkeypatch):
    assert "term_life_lifecycle" in JOBS
    w = _setup_world(db_session)
    t = w["a"]["tenant"]
    cust = w["a"]["cust"]
    plan = w["a"]["tl_plan"]

    # Policy 1 (from setup): active, end_date=2026-12-10, grace_period_end_date=None -> should move to grace_period
    pol_grace = w["a"]["tl_pol"]

    # Policy 2: already grace_period, grace_period_end_date=2026-12-05 -> should lapse
    prop2 = TlProposal(
        id=uuid.uuid4(), tenant_id=t.id, proposal_number=f"TLP2-{uuid.uuid4().hex[:5]}",
        customer_id=cust.id, plan_id=plan.id, term_years=10, sum_assured=Decimal("5000000.00"),
        base_annual_premium=Decimal("5000.00"), final_annual_premium=Decimal("5900.00"), underwriting_status="approved",
    )
    db_session.add(prop2)
    db_session.flush()
    pol_lapse = TlPolicy(
        id=uuid.uuid4(), tenant_id=t.id, policy_number=f"TLPOL-L-{uuid.uuid4().hex[:5]}",
        proposal_id=prop2.id, customer_id=cust.id, plan_id=plan.id,
        sum_assured=Decimal("5000000.00"), term_years=10, annual_premium=Decimal("5900.00"),
        start_date=date(2020, 1, 1), end_date=date(2026, 11, 1), effective_or_revival_date=date(2020, 1, 1),
        grace_period_end_date=date(2026, 12, 5), status="grace_period", payment_status="verified",
    )
    db_session.add(pol_lapse)
    db_session.commit()

    sent = []

    def _collect(recipient, subject, body):
        sent.append((recipient, subject, body))

    monkeypatch.setattr("app.services.term_life_email_service.send_notification_email", _collect)

    # Dry run makes no DB writes
    dry = term_life_lifecycle_job(db_session, today=date(2026, 12, 21), dry_run=True)
    assert dry["dry_run"] is True
    assert dry["moved_to_grace"] >= 1
    assert dry["lapsed"] >= 1
    db_session.refresh(pol_grace)
    db_session.refresh(pol_lapse)
    assert pol_grace.status == "active"
    assert pol_lapse.status == "grace_period"
    assert len(sent) == 0

    # Real run transitions both & sends email reminders + notifications
    run1 = term_life_lifecycle_job(db_session, today=date(2026, 12, 21), dry_run=False)
    assert run1["moved_to_grace"] >= 1
    assert run1["lapsed"] >= 1
    db_session.refresh(pol_grace)
    db_session.refresh(pol_lapse)
    assert pol_grace.status == "grace_period"
    assert pol_grace.grace_period_end_date == date(2026, 12, 10) + timedelta(days=30)
    assert pol_lapse.status == "lapsed"
    assert len(sent) >= 2
    assert (
        db_session.query(Notification)
        .filter(Notification.tenant_id == t.id, Notification.notification_type == "tl_policy_renewal_reminder")
        .count()
        >= 2
    )

    # Idempotent re-run sends 0 duplicate reminders
    sent.clear()
    run2 = term_life_lifecycle_job(db_session, today=date(2026, 12, 21), dry_run=False)
    assert run2["reminders_sent"] == 0
    assert len(sent) == 0

    # SMTP exception does not crash job
    def _boom(*_a, **_kw):
        raise RuntimeError("SMTP unavailable")

    monkeypatch.setattr("app.services.term_life_email_service.send_notification_email", _boom)
    run3 = term_life_lifecycle_job(db_session, today=date(2027, 1, 15), dry_run=False)
    assert run3["lapsed"] >= 1
    db_session.refresh(pol_grace)
    assert pol_grace.status == "lapsed"
