"""Tests for Day 3 Phase 2: Proposals & Underwriting Queue."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from app.core.timeutils import utcnow_naive
from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.audit_log import AuditLog
from app.models.industry_pack import IndustryPack
from app.models.insurance import (
    InsCustomer,
    InsMember,
    InsPlan,
    InsPlanRequirement,
    InsPlanSuggestion,
    InsPremiumRate,
)
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole


def _build_proposal_world(db_session, seed_world):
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
    agent_role = db_session.query(Role).filter(Role.name == "sales_agent").first()
    uw_role = db_session.query(Role).filter(Role.name == "underwriter").first()

    def _make_insurer(name: str, slug: str):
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
        agent = User(id=uuid.uuid4(), tenant_id=tenant.id, full_name=f"{name} Agent", email=f"agent@{slug}.local", password="h", status="Active")
        uw = User(id=uuid.uuid4(), tenant_id=tenant.id, full_name=f"{name} UW", email=f"uw@{slug}.local", password="h", status="Active")
        db_session.add_all([admin, agent, uw])
        db_session.flush()
        db_session.add_all(
            [
                UserRole(user_id=admin.id, role_id=owner_role.id),
                UserRole(user_id=agent.id, role_id=agent_role.id),
                UserRole(user_id=uw.id, role_id=uw_role.id),
            ]
        )

        cust = InsCustomer(id=uuid.uuid4(), tenant_id=tenant.id, full_name="Arjun Rao", phone=f"98000{uuid.uuid4().hex[:5]}")
        db_session.add(cust)
        db_session.flush()
        mem = InsMember(id=uuid.uuid4(), tenant_id=tenant.id, customer_id=cust.id, full_name="Arjun Rao", relation="self", dob=date(1988, 5, 10))
        plan = InsPlan(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            name="Gold Floater",
            plan_code=f"{slug.upper()}-GLD",
            plan_type="individual",
            status="active",
            sum_insured_options=[500000],
            tenure_options=[1],
            is_active=True,
        )
        db_session.add_all([mem, plan])
        db_session.flush()
        db_session.add(
            InsPremiumRate(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                plan_id=plan.id,
                age_min=18,
                age_max=45,
                city_tier=1,
                sum_insured=500000,
                tenure_years=1,
                base_premium=10000,
                is_active=True,
            )
        )
        req = InsPlanRequirement(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            customer_id=cust.id,
            plan_type="individual",
            sum_insured_wanted=Decimal("500000.00"),
            tenure_years=1,
            city_tier=1,
            member_ids=[str(mem.id)],
            status="quoted",
        )
        db_session.add(req)
        db_session.flush()

        sugg_interested = InsPlanSuggestion(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            requirement_id=req.id,
            plan_id=plan.id,
            suggested_by_user_id=agent.id,
            estimated_base_premium=Decimal("10000.00"),
            riders_total=Decimal("0.00"),
            floater_discount=Decimal("0.00"),
            gst_amount=Decimal("1800.00"),
            total_payable=Decimal("11800.00"),
            breakdown_json={"total_payable": "11800.00"},
            customer_decision="interested",
            valid_until=utcnow_naive() + timedelta(days=30),
        )
        db_session.add(sugg_interested)
        db_session.flush()

        return {
            "tenant": tenant,
            "cust": cust,
            "plan": plan,
            "req": req,
            "sugg_interested": sugg_interested,
            "admin_ctx": {"user_id": str(admin.id), "tenant_id": str(tenant.id), "role": "Tenant Owner", "email": admin.email},
            "agent_ctx": {"user_id": str(agent.id), "tenant_id": str(tenant.id), "role": "sales_agent", "email": agent.email},
            "uw_ctx": {"user_id": str(uw.id), "tenant_id": str(tenant.id), "role": "underwriter", "email": uw.email},
        }

    return {"a": _make_insurer("SecureCare", "sc3p2"), "b": _make_insurer("OtherCare", "oc3p2")}


def test_proposal_lifecycle_underwriting_loading_and_isolation(db_session, seed_world, api_client_factory):
    w = _build_proposal_world(db_session, seed_world)
    agent = api_client_factory(staff_ctx=w["a"]["agent_ctx"])
    uw = api_client_factory(staff_ctx=w["a"]["uw_ctx"])
    other_uw = api_client_factory(staff_ctx=w["b"]["uw_ctx"])

    sugg_id = str(w["a"]["sugg_interested"].id)

    # Create proposal from interested unexpired suggestion
    p_res = agent.post(
        "/api/v1/insurance/proposals",
        json={
            "suggestion_id": sugg_id,
            "form_data": {"occupation": "Engineer", "annual_income": 1500000},
            "medical_declaration": {"hospitalized_last_5_years": False},
        },
    )
    assert p_res.status_code == 201
    prop = p_res.json()
    prop_id = prop["id"]
    assert prop["proposal_number"].startswith("INSP-")
    assert prop["underwriting_status"] == "draft"
    assert Decimal(prop["base_payable"]) == Decimal("11800.00")
    assert Decimal(prop["final_payable"]) == Decimal("11800.00")

    # Duplicate proposal for same suggestion returns 409
    assert agent.post("/api/v1/insurance/proposals", json={"suggestion_id": sugg_id}).status_code == 409

    # Upload document & submit proposal
    doc_res = agent.post(
        f"/api/v1/insurance/proposals/{prop_id}/documents",
        json={"doc_type": "kyc_pan", "file_name": "pan_masked.pdf", "url": "https://cdn.example.com/pan.pdf"},
    )
    assert doc_res.status_code == 200
    assert len(doc_res.json()["documents"]) == 1

    sub_res = agent.post(f"/api/v1/insurance/proposals/{prop_id}/submit")
    assert sub_res.status_code == 200
    assert sub_res.json()["underwriting_status"] == "submitted"

    # Sales agent cannot access underwriting decision (403)
    assert (
        agent.post(
            f"/api/v1/insurance/underwriting/{prop_id}/decide",
            json={"decision": "approved"},
        ).status_code
        == 403
    )

    # Tenant B underwriter cannot see or decide Tenant A's proposal (404)
    assert other_uw.get(f"/api/v1/insurance/proposals/{prop_id}").status_code == 404
    assert (
        other_uw.post(
            f"/api/v1/insurance/underwriting/{prop_id}/decide",
            json={"decision": "under_review"},
        ).status_code
        == 404
    )

    # Underwriter sees it in queue, moves under_review -> more_info_requested -> agent updates & resubmits -> approved with 20% loading
    q_res = uw.get("/api/v1/insurance/underwriting/queue")
    assert q_res.status_code == 200
    assert q_res.json()["total"] == 1

    assert (
        uw.post(
            f"/api/v1/insurance/underwriting/{prop_id}/decide",
            json={"decision": "under_review", "underwriter_notes": "Checking medical declaration"},
        ).status_code
        == 200
    )

    # more_info_requested without message fails (400); with message succeeds (200)
    assert (
        uw.post(
            f"/api/v1/insurance/underwriting/{prop_id}/decide",
            json={"decision": "more_info_requested"},
        ).status_code
        == 400
    )
    mir = uw.post(
        f"/api/v1/insurance/underwriting/{prop_id}/decide",
        json={"decision": "more_info_requested", "more_info_request": "Please upload latest HbA1c report"},
    )
    assert mir.status_code == 200
    assert mir.json()["underwriting_status"] == "more_info_requested"

    # Agent updates & resubmits
    assert (
        agent.patch(
            f"/api/v1/insurance/proposals/{prop_id}",
            json={"medical_declaration": {"hospitalized_last_5_years": False, "hba1c_uploaded": True}},
        ).status_code
        == 200
    )
    assert agent.post(f"/api/v1/insurance/proposals/{prop_id}/submit").json()["underwriting_status"] == "submitted"

    # Approve with 20% loading & exclusion -> 11800 * 0.20 = 2360.00; final = 14160.00
    app_res = uw.post(
        f"/api/v1/insurance/underwriting/{prop_id}/decide",
        json={
            "decision": "approved",
            "loading_percent": 20,
            "exclusions": ["Pre-existing endocrine complications for 24 months"],
            "underwriter_notes": "Approved with standard loading",
        },
    )
    assert app_res.status_code == 200
    app_body = app_res.json()
    assert app_body["underwriting_status"] == "approved"
    assert Decimal(app_body["loading_percent"]) == Decimal("20.00")
    assert Decimal(app_body["loading_amount"]) == Decimal("2360.00")
    assert Decimal(app_body["final_payable"]) == Decimal("14160.00")
    assert app_body["exclusions"] == ["Pre-existing endocrine complications for 24 months"]

    # Audit logs recorded
    assert (
        db_session.query(AuditLog)
        .filter(AuditLog.module == "ins_proposals", AuditLog.record_id == str(prop_id))
        .count()
        >= 6
    )


def test_proposal_guards_expired_non_interested_and_rejection(db_session, seed_world, api_client_factory):
    w = _build_proposal_world(db_session, seed_world)
    agent = api_client_factory(staff_ctx=w["a"]["agent_ctx"])
    uw = api_client_factory(staff_ctx=w["a"]["uw_ctx"])

    # Non-interested suggestion blocked (400)
    w["a"]["sugg_interested"].customer_decision = "pending"
    db_session.flush()
    assert (
        agent.post("/api/v1/insurance/proposals", json={"suggestion_id": str(w["a"]["sugg_interested"].id)}).status_code
        == 400
    )

    # Expired interested suggestion blocked (400)
    w["a"]["sugg_interested"].customer_decision = "interested"
    w["a"]["sugg_interested"].valid_until = utcnow_naive() - timedelta(minutes=5)
    db_session.flush()
    assert (
        agent.post("/api/v1/insurance/proposals", json={"suggestion_id": str(w["a"]["sugg_interested"].id)}).status_code
        == 400
    )

    # Restore valid_until, create & submit, then reject (requires rejection_reason)
    w["a"]["sugg_interested"].valid_until = utcnow_naive() + timedelta(days=10)
    db_session.flush()
    prop_id = agent.post("/api/v1/insurance/proposals", json={"suggestion_id": str(w["a"]["sugg_interested"].id)}).json()["id"]
    assert agent.post(f"/api/v1/insurance/proposals/{prop_id}/submit").status_code == 200

    assert (
        uw.post(f"/api/v1/insurance/underwriting/{prop_id}/decide", json={"decision": "rejected"}).status_code
        == 400
    )
    rej = uw.post(
        f"/api/v1/insurance/underwriting/{prop_id}/decide",
        json={"decision": "rejected", "rejection_reason": "High medical risk outside underwriting guidelines"},
    )
    assert rej.status_code == 200
    assert rej.json()["underwriting_status"] == "rejected"
