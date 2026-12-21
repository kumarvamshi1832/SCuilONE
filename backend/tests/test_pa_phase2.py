"""Phase 2 tests for Personal Accident (PA) Insurance:
- Catalog (plans CRUD, draft->active->retired, rating lock, overlapping rate 409)
- Quote engine (exact Decimal math, 422 on missing rate/age mismatch)
- Proposal -> Underwriting -> Customer accept -> Policy issue (422 on nominee != 100% / minor without appointee)
- Verify payment -> Schedule PDF (%PDF)
- Plan customers list (safe fields only, filters, tenant isolation)
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.industry_pack import IndustryPack
from app.models.insurance import InsCustomer, InsInsurerProfile
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole


def _setup_pa_world(db_session):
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
        t = Tenant(id=uuid.uuid4(), name=f"PA {slug}", industry="insurance_agencies", business_type=None, status="Active")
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
        admin = User(id=uuid.uuid4(), tenant_id=t.id, full_name=f"Admin {slug}", email=f"admin_{slug}@pa.local", password="h", status="Active")
        db_session.add(admin)
        db_session.flush()
        db_session.add(UserRole(user_id=admin.id, role_id=owner_role.id))
        db_session.add(InsInsurerProfile(id=uuid.uuid4(), tenant_id=t.id, company_name=f"GuardPA {slug}", irdai_registration_no=f"IRDAI-{slug.upper()}"))
        cust = InsCustomer(
            id=uuid.uuid4(),
            tenant_id=t.id,
            full_name="Ritu Sharma",
            dob=date.today() - timedelta(days=30 * 365 + 5),
            gender="female",
            phone=f"98600{uuid.uuid4().hex[:5]}",
            email=f"ritu_{slug}@mail.local",
            pan="******999Z",
            id_number_masked="7777",
        )
        db_session.add(cust)
        db_session.commit()
        return {
            "cust": cust,
            "ctx": {"user_id": str(admin.id), "tenant_id": str(t.id), "role": "Tenant Owner", "email": admin.email},
        }

    return {"a": _make_tenant(uuid.uuid4().hex[:6]), "b": _make_tenant(uuid.uuid4().hex[:6])}


def test_pa_phase2_end_to_end_flow_and_guards(db_session, api_client_factory):
    w = _setup_pa_world(db_session)
    client_a = api_client_factory(staff_ctx=w["a"]["ctx"])
    client_b = api_client_factory(staff_ctx=w["b"]["ctx"])

    # 1. Create PA plan
    res_plan = client_a.post(
        "/api/v1/personal-accident/plans",
        json={
            "name": "Guard PA Plus",
            "plan_code": "PA-PLUS-01",
            "min_entry_age": 18,
            "max_entry_age": 60,
            "sum_insured_options": ["1000000.00"],
            "gst_percent": "18.00",
            "ptd_payout_percent": "100.00",
            "ttd_weekly_percent": "1.00",
            "ttd_max_weeks": 52,
            "ppd_schedule": {"loss_of_one_eye": "50", "loss_of_thumb": "25"},
        },
    )
    assert res_plan.status_code == 201, res_plan.text
    plan_id = res_plan.json()["id"]

    # Activate fails without rates
    assert client_a.post(f"/api/v1/personal-accident/plans/{plan_id}/activate").status_code == 422

    # 2. Add rate + verify overlapping rate returns 409
    res_r1 = client_a.post(
        "/api/v1/personal-accident/rates",
        json={
            "plan_id": plan_id,
            "occupation_class": "class_1",
            "age_min": 18,
            "age_max": 40,
            "sum_insured": "1000000.00",
            "annual_premium": "2000.00",
        },
    )
    assert res_r1.status_code == 201, res_r1.text

    assert (
        client_a.post(
            "/api/v1/personal-accident/rates",
            json={
                "plan_id": plan_id,
                "occupation_class": "class_1",
                "age_min": 35,
                "age_max": 50,
                "sum_insured": "1000000.00",
                "annual_premium": "2500.00",
            },
        ).status_code
        == 409
    )

    # Activate plan + verify rating lock
    assert client_a.post(f"/api/v1/personal-accident/plans/{plan_id}/activate").status_code == 200
    assert client_a.patch(f"/api/v1/personal-accident/plans/{plan_id}", json={"gst_percent": "12.00"}).status_code == 400

    # 3. Quote math: 2000 + 18% GST (360) = 2360.00
    res_q = client_a.post(
        "/api/v1/personal-accident/quote",
        json={"plan_id": plan_id, "age": 30, "occupation_class": "class_1", "sum_insured": "1000000.00"},
    )
    assert res_q.status_code == 200, res_q.text
    assert Decimal(res_q.json()["base_annual_premium"]) == Decimal("2000.00")
    assert Decimal(res_q.json()["gst_amount"]) == Decimal("360.00")
    assert Decimal(res_q.json()["total_payable"]) == Decimal("2360.00")

    # Missing rate / age mismatch -> 422
    assert (
        client_a.post(
            "/api/v1/personal-accident/quote",
            json={"plan_id": plan_id, "age": 62, "occupation_class": "class_1", "sum_insured": "1000000.00"},
        ).status_code
        == 422
    )
    assert (
        client_a.post(
            "/api/v1/personal-accident/quote",
            json={"plan_id": plan_id, "age": 30, "occupation_class": "class_4", "sum_insured": "1000000.00"},
        ).status_code
        == 422
    )

    # 4. Proposal -> submit -> underwriting approve -> customer accept
    res_prop = client_a.post(
        "/api/v1/personal-accident/proposals",
        json={
            "customer_id": str(w["a"]["cust"].id),
            "plan_id": plan_id,
            "occupation_class": "class_1",
            "occupation_description": "Accountant",
            "sum_insured": "1000000.00",
        },
    )
    assert res_prop.status_code == 201, res_prop.text
    prop_id = res_prop.json()["id"]
    assert client_a.post(f"/api/v1/personal-accident/proposals/{prop_id}/submit").status_code == 200
    assert (
        client_a.post(
            f"/api/v1/personal-accident/proposals/{prop_id}/underwriting-decision",
            json={"decision": "approved"},
        ).status_code
        == 200
    )
    assert (
        client_a.post(
            f"/api/v1/personal-accident/proposals/{prop_id}/customer-decision",
            json={"decision": "accepted"},
        ).status_code
        == 200
    )

    # 5. Nominee guards (422 on != 100% and minor without appointee)
    assert (
        client_a.post(
            "/api/v1/personal-accident/policies/issue",
            json={"proposal_id": prop_id, "nominees": [{"full_name": "X", "relation": "spouse", "share_percent": "60.00"}]},
        ).status_code
        == 422
    )
    minor_dob = (date.today() - timedelta(days=10 * 365)).isoformat()
    assert (
        client_a.post(
            "/api/v1/personal-accident/policies/issue",
            json={"proposal_id": prop_id, "nominees": [{"full_name": "Kid", "relation": "daughter", "dob": minor_dob, "share_percent": "100.00"}]},
        ).status_code
        == 422
    )

    # Issue valid PA policy (PAPOL-...)
    res_pol = client_a.post(
        "/api/v1/personal-accident/policies/issue",
        json={
            "proposal_id": prop_id,
            "start_date": "2026-01-01",
            "nominees": [
                {"full_name": "Amit Sharma", "relation": "spouse", "share_percent": "60.00", "bank_account_number": "987654321234", "bank_ifsc": "ICIC0000111"},
                {"full_name": "Diya Sharma", "relation": "daughter", "dob": minor_dob, "share_percent": "40.00", "appointee_name": "Amit Sharma", "appointee_relation": "father"},
            ],
        },
    )
    assert res_pol.status_code == 201, res_pol.text
    pol = res_pol.json()
    pol_id = pol["id"]
    assert pol["policy_number"].startswith("PAPOL-")
    assert pol["end_date"] == "2027-01-01"
    assert pol["free_look_end_date"] == "2026-01-16"
    assert pol["grace_period_end_date"] == "2027-01-31"
    assert pol["nominees"][0]["bank_account_masked"] == "********1234"

    # 6. Verify payment -> active & Schedule PDF (%PDF)
    res_ver = client_a.post(f"/api/v1/personal-accident/policies/{pol_id}/verify-payment", json={"decision": "verified"})
    assert res_ver.status_code == 200
    assert res_ver.json()["status"] == "active"

    res_pdf = client_a.get(f"/api/v1/personal-accident/policies/{pol_id}/schedule-pdf")
    assert res_pdf.status_code == 200
    assert res_pdf.headers["content-type"].startswith("application/pdf")
    assert res_pdf.content.startswith(b"%PDF")

    # 7. Plan customers list (safe fields only) & cross-tenant 404
    res_custs = client_a.get(f"/api/v1/personal-accident/plans/{plan_id}/customers?status=active&search=Ritu")
    assert res_custs.status_code == 200, res_custs.text
    assert res_custs.json()["total"] == 1
    item = res_custs.json()["items"][0]
    assert item["customer_name"] == "Ritu Sharma"
    assert "pan" not in item
    assert "bank_account_masked" not in item

    assert client_b.get(f"/api/v1/personal-accident/plans/{plan_id}/customers").status_code == 404
    assert client_b.get(f"/api/v1/personal-accident/policies/{pol_id}").status_code == 404
    assert client_b.get(f"/api/v1/personal-accident/policies/{pol_id}/schedule-pdf").status_code == 404
