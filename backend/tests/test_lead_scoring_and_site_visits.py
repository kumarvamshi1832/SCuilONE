"""Tests for mounted Lead Scoring endpoints (with Real Estate SiteVisit + PropertyOffer intent signals),
daily lead-score worker job, and agency SiteVisit conflict-check guard.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from decimal import Decimal

from app.models.buyer_requirement import BuyerRequirement
from app.models.property import Property
from app.models.property_match import PropertyMatch
from app.models.property_offer import PropertyOffer
from app.models.site_visit import SiteVisit
from app.worker.jobs import recalculate_lead_scores_job


def test_lead_scoring_endpoints_real_estate_signals_and_worker(db_session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    client = api_client_factory(staff_ctx=t1["staff_ctx"])

    # Create a Lead -> SQLAlchemy before_insert listener auto-scores profile points on save
    from app.models.lead import Lead

    lead_obj = Lead(
        id=uuid.uuid4(),
        tenant_id=t1["tenant"].id,
        created_by=t1["staff"].id,
        assigned_to=t1["staff"].id,
        full_name="Ananya Buyer",
        email=f"ananya.{uuid.uuid4().hex[:6]}@buyer.com",
        phone="+919848066778",
        source="Referral",
        status="Qualified",
        notes="Interested in ready-to-move 3BHK in Gachibowli",
    )
    db_session.add(lead_obj)
    db_session.commit()
    lead_id = lead_obj.id

    # Seed Property + BuyerRequirement + PropertyMatch + Completed SiteVisit + PropertyOffer
    prop = Property(
        id=uuid.uuid4(),
        tenant_id=t1["tenant"].id,
        name="Scoring Tower 3BHK",
        property_type="Apartment",
        listing_type="Sale",
        address="Gachibowli",
        city="Hyderabad",
        state="Telangana",
        country="India",
        price=Decimal("8500000.00"),
        status="Available",
    )
    req = BuyerRequirement(
        id=uuid.uuid4(),
        tenant_id=t1["tenant"].id,
        lead_id=lead_id,
        contact_id=t1["contact"].id,
        requirement_type="Buy",
        property_type="Apartment",
        preferred_city="Hyderabad",
        min_budget=Decimal("7000000.00"),
        max_budget=Decimal("9500000.00"),
        status="Active",
    )
    match = PropertyMatch(
        id=uuid.uuid4(),
        tenant_id=t1["tenant"].id,
        buyer_requirement_id=req.id,
        property_id=prop.id,
        status="Shortlisted",
    )
    now = datetime.utcnow()
    visit = SiteVisit(
        id=uuid.uuid4(),
        tenant_id=t1["tenant"].id,
        property_match_id=match.id,
        scheduled_start=now - timedelta(days=1),
        scheduled_end=now - timedelta(days=1) + timedelta(hours=1),
        status="Completed",
    )
    offer = PropertyOffer(
        id=uuid.uuid4(),
        tenant_id=t1["tenant"].id,
        property_match_id=match.id,
        offered_price=Decimal("8300000.00"),
        price_frequency="One-Time",
        offer_type="Buyer",
        status="Submitted",
    )
    db_session.add_all([prop, req, match, visit, offer])
    db_session.commit()

    # Recalculate via HTTP endpoint -> should be Hot with both Real Estate intent signals
    rec = client.post(f"/api/v1/lead-scoring/leads/{lead_id}/recalculate")
    assert rec.status_code == 200, rec.text
    data = rec.json()
    assert data["score_label"] == "Hot"
    assert data["breakdown"]["engagement"]["site_visit_completed"] == 15
    assert data["breakdown"]["engagement"]["property_offer_submitted"] == 20

    # Leaderboard endpoint returns Ananya
    lb = client.get("/api/v1/lead-scoring/leaderboard?label=Hot")
    assert lb.status_code == 200, lb.text
    assert any(row["id"] == str(lead_id) for row in lb.json())

    # Worker job runs cleanly
    job_res = recalculate_lead_scores_job(db_session)
    assert job_res["leads_scored"] >= 1


def test_agency_site_visits_with_null_match_do_not_false_conflict(db_session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    client = api_client_factory(staff_ctx=t1["staff_ctx"])

    start = datetime.utcnow() + timedelta(days=3)
    end = start + timedelta(hours=1)
    v1 = SiteVisit(
        id=uuid.uuid4(),
        tenant_id=t1["tenant"].id,
        property_match_id=None,
        scheduled_start=start,
        scheduled_end=end,
        status="Scheduled",
    )
    v2 = SiteVisit(
        id=uuid.uuid4(),
        tenant_id=t1["tenant"].id,
        property_match_id=None,
        scheduled_start=start,
        scheduled_end=end,
        status="Scheduled",
    )
    db_session.add_all([v1, v2])
    db_session.commit()

    # Updating v1 schedule when v2 also has property_match_id=None must NOT raise 409
    res = client.patch(
        f"/api/v1/site-visits/{v1.id}",
        json={
            "scheduled_start": (start + timedelta(minutes=15)).isoformat(),
            "scheduled_end": (end + timedelta(minutes=15)).isoformat(),
        },
    )
    assert res.status_code == 200, res.text


def test_lead_scoring_auto_recalculates_on_quick_call_and_inbound_email(db_session, seed_world):
    from fastapi.testclient import TestClient
    from app.core import dependencies as core_deps
    from app.core import industry_modules as core_modules
    from app.core import permissions as core_perms
    from app.main import app
    from app.models.lead import Lead
    from app.models.permission import Permission
    from app.models.role import Role
    from app.models.role_permission import RolePermission
    from app.routes import email_logs as email_logs_route
    from app.routes import lead_scoring as lead_scoring_route
    from app.routes import software_meetings as software_meetings_route

    owner_role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    assert owner_role is not None
    for pname in ("activity.create", "activity.view", "activity.update", "email.create", "email.view"):
        perm = db_session.query(Permission).filter(Permission.name == pname).first()
        if not perm:
            perm = Permission(id=uuid.uuid4(), name=pname, description=pname)
            db_session.add(perm)
            db_session.flush()
        if not db_session.query(RolePermission).filter(
            RolePermission.role_id == owner_role.id,
            RolePermission.permission_id == perm.id,
        ).first():
            db_session.add(RolePermission(role_id=owner_role.id, permission_id=perm.id))
    db_session.commit()

    t1 = seed_world["t1"]

    def _override_db():
        yield db_session

    app.dependency_overrides.clear()
    app.dependency_overrides.update({
        core_deps.get_db: _override_db,
        core_modules.get_db: _override_db,
        core_perms.get_db: _override_db,
        lead_scoring_route.get_db: _override_db,
        software_meetings_route.get_db: _override_db,
        email_logs_route.get_db: _override_db,
        core_deps.require_active_user: lambda: t1["staff_ctx"],
    })
    try:
        client = TestClient(app)

        lead_obj = Lead(
            id=uuid.uuid4(),
            tenant_id=t1["tenant"].id,
            created_by=t1["staff"].id,
            assigned_to=t1["staff"].id,
            full_name="Quick Call Lead",
            email=f"qcall.{uuid.uuid4().hex[:6]}@example.com",
            phone="+919848011223",
            source="Website",
            status="New",
        )
        db_session.add(lead_obj)
        db_session.commit()

        initial_detail = client.get(f"/api/v1/lead-scoring/leads/{lead_obj.id}")
        assert initial_detail.status_code == 200, initial_detail.text
        initial_score = initial_detail.json()["score"]

        # Quick call log must auto-recalculate engagement score without calling /recalculate
        call_res = client.post(
            "/api/v1/software-meetings/quick-call",
            json={
                "subject": "Outbound discovery call",
                "outcome": "Connected - Interested",
                "actual_duration_minutes": 12,
                "notes": "Discussed timeline and requirements",
                "create_follow_up_task": False,
                "lead_id": str(lead_obj.id),
            },
        )
        assert call_res.status_code == 201, call_res.text

        after_call = client.get(f"/api/v1/lead-scoring/leads/{lead_obj.id}")
        assert after_call.status_code == 200, after_call.text
        call_data = after_call.json()
        assert call_data["score"] > initial_score
        assert call_data["breakdown"]["engagement"]["activities"] == 3
        assert call_data["breakdown"]["engagement"]["fast_response"] == 15
        assert call_data["breakdown"]["engagement"]["recent_activity"] == 10

        # Inbound email logged against lead must auto-recalculate and add inbound_email signal
        email_res = client.post(
            "/api/v1/emails/log",
            json={
                "direction": "Inbound",
                "subject": "Re: Pricing",
                "body_text": "Please send the final proposal.",
                "from_email": lead_obj.email,
                "to_emails": ["sales@example.com"],
                "lead_id": str(lead_obj.id),
            },
        )
        assert email_res.status_code == 201, email_res.text

        after_email = client.get(f"/api/v1/lead-scoring/leads/{lead_obj.id}")
        assert after_email.status_code == 200, after_email.text
        email_data = after_email.json()
        assert email_data["breakdown"]["engagement"]["activities"] == 6
        assert email_data["breakdown"]["engagement"]["inbound_email"] == 10
        assert email_data["score"] > call_data["score"]
    finally:
        app.dependency_overrides.clear()


def test_lead_scoring_software_signals_requirement_demo_and_estimate(db_session):
    from datetime import date, timezone
    from app.models.lead import Lead
    from app.models.software_estimate import SoftwareEstimate
    from app.models.software_growth_and_integrations import SoftwareMeeting
    from app.models.software_requirement import SoftwareRequirement
    from app.models.tenant import Tenant
    from app.services.lead_scoring import recalculate_lead

    tenant = Tenant(id=uuid.uuid4(), name="Soft Co", industry="Software Companies", status="Active")
    db_session.add(tenant)
    db_session.flush()

    lead_obj = Lead(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="Software Buyer",
        email="cto@softbuyer.com",
        phone="+919876543210",
        source="Website",
        status="Qualified",
    )
    db_session.add(lead_obj)
    db_session.flush()

    req = SoftwareRequirement(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        lead_id=lead_obj.id,
        title="CRM Portal",
        description="Custom portal build",
        software_type="Web Application",
        min_budget=Decimal("500000"),
        max_budget=Decimal("800000"),
        currency="INR",
        priority="High",
        status="Discovery",
    )
    demo = SoftwareMeeting(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        meeting_type="Demo",
        subject="Product Walkthrough",
        scheduled_start=datetime.now(timezone.utc).replace(tzinfo=None),
        status="Completed",
        outcome="Interested",
        lead_id=lead_obj.id,
    )
    est = SoftwareEstimate(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        software_requirement_id=req.id,
        lead_id=lead_obj.id,
        estimate_number=f"EST-{uuid.uuid4().hex[:6]}",
        title="CRM Portal Proposal",
        currency="INR",
        issue_date=date.today(),
        subtotal=Decimal("600000"),
        discount_amount=Decimal("0"),
        tax_amount=Decimal("108000"),
        total_amount=Decimal("708000"),
        status="Sent",
    )
    db_session.add_all([req, demo, est])
    db_session.flush()

    recalculate_lead(db_session, lead_obj)
    db_session.commit()

    eng = lead_obj.score_breakdown["engagement"]
    assert eng["software_requirement"] == 10
    assert eng["budget_known"] == 10
    assert eng["software_demo_completed"] == 15
    assert eng["software_estimate_active"] == 20
    assert lead_obj.score == 100
    assert lead_obj.score_label == "Hot"
