"""Phase 2 tests for Term Life / Death Insurance:
- Catalog (plans, lifecycle, rating-field lock, non-overlapping rates 409, riders)
- Deterministic Decimal quote engine (smoker/non-smoker, riders, GST, 422 guards)
- Proposal -> Underwriting (loading %) -> Customer acceptance -> Policy issue (multi-nominee 100%, minor appointee)
- Verify payment & Schedule PDF (%PDF bytes)
- Tenant isolation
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


def _setup_tl_world(db_session):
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
            name=f"TermLife {slug}",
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
            email=f"admin_{slug}@tl.local",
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
                claims_phone="1800-333-444",
                claims_email=f"claims@{slug}.local",
            )
        )
        cust = InsCustomer(
            id=uuid.uuid4(),
            tenant_id=t.id,
            full_name="Vikram Nair",
            dob=date.today() - timedelta(days=30 * 365 + 10),
            gender="male",
            phone=f"98900{uuid.uuid4().hex[:5]}",
            email=f"vikram_{slug}@mail.local",
            pan="******789K",
            id_number_masked="9988",
        )
        db_session.add(cust)
        db_session.commit()
        return {
            "tenant": t,
            "admin": admin,
            "cust": cust,
            "ctx": {
                "user_id": str(admin.id),
                "tenant_id": str(t.id),
                "role": "Tenant Owner",
                "email": admin.email,
            },
        }

    return {"a": _make_tenant(uuid.uuid4().hex[:6]), "b": _make_tenant(uuid.uuid4().hex[:6])}


def test_tl_catalog_rate_overlap_and_quote_math(db_session, api_client_factory):
    w = _setup_tl_world(db_session)
    client_a = api_client_factory(staff_ctx=w["a"]["ctx"])
    client_b = api_client_factory(staff_ctx=w["b"]["ctx"])

    # Create draft plan
    res_plan = client_a.post(
        "/api/v1/term-life/plans",
        json={
            "name": "Shield Term 100",
            "plan_code": "SHIELD-100",
            "term_min_years": 10,
            "term_max_years": 30,
            "min_entry_age": 18,
            "max_entry_age": 60,
            "sum_assured_options": ["10000000.00"],
            "gst_percent": "18.00",
        },
    )
    assert res_plan.status_code == 201, res_plan.text
    plan_id = res_plan.json()["id"]

    # Activate fails without rates
    assert client_a.post(f"/api/v1/term-life/plans/{plan_id}/activate").status_code == 422

    # Add non-smoker rate (25-35) and smoker rate (25-35)
    res_r1 = client_a.post(
        "/api/v1/term-life/rates",
        json={
            "plan_id": plan_id,
            "age_min": 25,
            "age_max": 35,
            "gender": "male",
            "is_smoker": False,
            "term_years": 20,
            "sum_assured": "10000000.00",
            "annual_premium": "10000.00",
        },
    )
    assert res_r1.status_code == 201, res_r1.text

    # Overlapping age band (30-40) -> 409
    res_overlap = client_a.post(
        "/api/v1/term-life/rates",
        json={
            "plan_id": plan_id,
            "age_min": 30,
            "age_max": 40,
            "gender": "male",
            "is_smoker": False,
            "term_years": 20,
            "sum_assured": "10000000.00",
            "annual_premium": "12000.00",
        },
    )
    assert res_overlap.status_code == 409

    # Smoker rate for same age band succeeds
    res_r2 = client_a.post(
        "/api/v1/term-life/rates",
        json={
            "plan_id": plan_id,
            "age_min": 25,
            "age_max": 35,
            "gender": "male",
            "is_smoker": True,
            "term_years": 20,
            "sum_assured": "10000000.00",
            "annual_premium": "15000.00",
        },
    )
    assert res_r2.status_code == 201

    # Add optional accidental_death rider (10% of base)
    res_rd = client_a.post(
        "/api/v1/term-life/riders",
        json={
            "plan_id": plan_id,
            "name": "Accidental Death Benefit",
            "rider_code": "accidental_death",
            "payout_type": "percent_of_sa",
            "payout_value": "50.00",
            "premium_type": "percent_of_base",
            "premium_value": "10.00",
            "is_mandatory": False,
        },
    )
    assert res_rd.status_code == 201
    rider_id = res_rd.json()["id"]

    # Activate plan
    res_act = client_a.post(f"/api/v1/term-life/plans/{plan_id}/activate")
    assert res_act.status_code == 200
    assert res_act.json()["status"] == "active"

    # Rating-relevant field locked on active plan
    assert (
        client_a.patch(
            f"/api/v1/term-life/plans/{plan_id}",
            json={"gst_percent": "12.00"},
        ).status_code
        == 400
    )

    # Non-smoker quote with rider: base 10000 + rider 1000 = 11000; GST 18% = 1980; total = 12980.00
    q_ns = client_a.post(
        "/api/v1/term-life/quote",
        json={
            "plan_id": plan_id,
            "age": 30,
            "gender": "male",
            "is_smoker": False,
            "term_years": 20,
            "sum_assured": "10000000.00",
            "selected_rider_ids": [rider_id],
        },
    )
    assert q_ns.status_code == 200, q_ns.text
    d_ns = q_ns.json()
    assert Decimal(d_ns["base_annual_premium"]) == Decimal("10000.00")
    assert Decimal(d_ns["riders_total"]) == Decimal("1000.00")
    assert Decimal(d_ns["gst_amount"]) == Decimal("1980.00")
    assert Decimal(d_ns["total_payable"]) == Decimal("12980.00")

    # Smoker quote without rider: base 15000; GST 18% = 2700; total = 17700.00
    q_sm = client_a.post(
        "/api/v1/term-life/quote",
        json={
            "plan_id": plan_id,
            "age": 30,
            "gender": "male",
            "is_smoker": True,
            "term_years": 20,
            "sum_assured": "10000000.00",
        },
    )
    assert q_sm.status_code == 200
    assert Decimal(q_sm.json()["total_payable"]) == Decimal("17700.00")

    # Missing rate / entry age out of range -> 422
    assert (
        client_a.post(
            "/api/v1/term-life/quote",
            json={
                "plan_id": plan_id,
                "age": 62,
                "gender": "male",
                "is_smoker": False,
                "term_years": 20,
                "sum_assured": "10000000.00",
            },
        ).status_code
        == 422
    )

    # Tenant B isolation -> 404
    assert client_b.get(f"/api/v1/term-life/plans/{plan_id}").status_code == 404


def test_tl_proposal_underwriting_policy_nominees_pdf_and_isolation(db_session, api_client_factory):
    w = _setup_tl_world(db_session)
    client_a = api_client_factory(staff_ctx=w["a"]["ctx"])
    client_b = api_client_factory(staff_ctx=w["b"]["ctx"])

    # Create + rate + activate plan
    plan_id = client_a.post(
        "/api/v1/term-life/plans",
        json={
            "name": "LifeCover Pro",
            "plan_code": "LCP-01",
            "term_min_years": 5,
            "term_max_years": 30,
            "sum_assured_options": ["5000000.00"],
            "gst_percent": "18.00",
        },
    ).json()["id"]
    client_a.post(
        "/api/v1/term-life/rates",
        json={
            "plan_id": plan_id,
            "age_min": 25,
            "age_max": 35,
            "gender": "male",
            "is_smoker": False,
            "term_years": 20,
            "sum_assured": "5000000.00",
            "annual_premium": "8000.00",
        },
    )
    client_a.post(f"/api/v1/term-life/plans/{plan_id}/activate")

    # Create & submit proposal
    res_prop = client_a.post(
        "/api/v1/term-life/proposals",
        json={
            "customer_id": str(w["a"]["cust"].id),
            "plan_id": plan_id,
            "term_years": 20,
            "sum_assured": "5000000.00",
            "is_smoker": False,
            "medical_declaration": {"bp": False},
        },
    )
    assert res_prop.status_code == 201, res_prop.text
    prop_id = res_prop.json()["id"]
    assert client_a.post(f"/api/v1/term-life/proposals/{prop_id}/submit").status_code == 200

    # Approve with 25% loading -> 8000 + 2000 = 10000; GST 18% = 1800; final = 11800.00
    res_uw = client_a.post(
        f"/api/v1/term-life/proposals/{prop_id}/underwriting-decision",
        json={"decision": "approved", "loading_percent": "25.00", "loading_reason": "Family history"},
    )
    assert res_uw.status_code == 200, res_uw.text
    assert Decimal(res_uw.json()["loading_amount"]) == Decimal("2000.00")
    assert Decimal(res_uw.json()["final_annual_premium"]) == Decimal("11800.00")

    # Customer accepts terms
    res_acc = client_a.post(
        f"/api/v1/term-life/proposals/{prop_id}/customer-decision",
        json={"decision": "accepted"},
    )
    assert res_acc.status_code == 200

    # Nominee share != 100% -> 422
    res_bad_share = client_a.post(
        "/api/v1/term-life/policies/issue",
        json={
            "proposal_id": prop_id,
            "nominees": [{"full_name": "Spouse", "relation": "spouse", "share_percent": "70.00"}],
        },
    )
    assert res_bad_share.status_code == 422

    # Minor nominee without appointee -> 422
    minor_dob = (date.today() - timedelta(days=10 * 365)).isoformat()
    res_minor = client_a.post(
        "/api/v1/term-life/policies/issue",
        json={
            "proposal_id": prop_id,
            "nominees": [
                {"full_name": "Child", "relation": "son", "dob": minor_dob, "share_percent": "100.00"}
            ],
        },
    )
    assert res_minor.status_code == 422

    # Valid multi-nominee 60% + 40% (minor with appointee)
    res_pol = client_a.post(
        "/api/v1/term-life/policies/issue",
        json={
            "proposal_id": prop_id,
            "start_date": "2026-01-01",
            "nominees": [
                {
                    "full_name": "Ananya Nair",
                    "relation": "spouse",
                    "share_percent": "60.00",
                    "bank_account_number": "123456789012",
                    "bank_ifsc": "HDFC0000123",
                },
                {
                    "full_name": "Aarav Nair",
                    "relation": "son",
                    "dob": minor_dob,
                    "share_percent": "40.00",
                    "appointee_name": "Ananya Nair",
                    "appointee_relation": "mother",
                },
            ],
        },
    )
    assert res_pol.status_code == 201, res_pol.text
    pol = res_pol.json()
    pol_id = pol["id"]
    assert pol["policy_number"].startswith("TLPOL-")
    assert pol["status"] == "pending_payment"
    assert pol["end_date"] == "2046-01-01"
    assert pol["free_look_end_date"] == "2026-01-16"
    assert pol["grace_period_end_date"] == "2046-01-31"
    assert pol["nominees"][0]["bank_account_masked"] == "********9012"

    # Verify payment -> active
    res_ver = client_a.post(
        f"/api/v1/term-life/policies/{pol_id}/verify-payment",
        json={"decision": "verified"},
    )
    assert res_ver.status_code == 200
    assert res_ver.json()["status"] == "active"
    assert res_ver.json()["payment_status"] == "verified"

    # Schedule PDF -> %PDF
    res_pdf = client_a.get(f"/api/v1/term-life/policies/{pol_id}/schedule-pdf")
    assert res_pdf.status_code == 200
    assert res_pdf.headers["content-type"].startswith("application/pdf")
    assert res_pdf.content.startswith(b"%PDF")

    # Tenant B isolation -> 404
    assert client_b.get(f"/api/v1/term-life/proposals/{prop_id}").status_code == 404
    assert client_b.get(f"/api/v1/term-life/policies/{pol_id}").status_code == 404
    assert client_b.get(f"/api/v1/term-life/policies/{pol_id}/schedule-pdf").status_code == 404
