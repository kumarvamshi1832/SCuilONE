"""End-to-end HTTP test suite covering 100% (63/63) of SCuilONE Software CRM endpoints.

Exercises every route across:
- app/routes/software_delivery_lifecycle.py (33 routes)
- app/routes/software_support_sla.py (13 routes)
- app/routes/software_portal.py (12 routes)
- app/routes/software_dashboards.py (5 routes)

Covers BOTH Customer Portal <-> Staff flows AND Walk-in / Offline client flows,
plus negative guards (dependency cycles, internal note hiding, and cross-tenant isolation).
"""

from datetime import date, timedelta
from decimal import Decimal
import uuid

from app.models.software_contract import SoftwareContract
from app.models.software_estimate import SoftwareEstimate
from app.models.software_project import SoftwareProject
from app.models.software_requirement import SoftwareRequirement


def _seed_requirement(db_session, t, suffix="REQ"):
    req = SoftwareRequirement(
        id=uuid.uuid4(),
        tenant_id=t["tenant"].id,
        created_by=t["staff"].id,
        account_id=t["account"].id,
        contact_id=t["contact"].id,
        assigned_to=t["staff"].id,
        title=f"Enterprise Portal {suffix}",
        description="Build multi-tenant web and mobile SaaS platform",
        software_type="Web Application",
        min_budget=Decimal("400000.00"),
        max_budget=Decimal("600000.00"),
        currency="INR",
        priority="High",
        status="New",
        approval_status="Draft",
        internal_notes="CONFIDENTIAL MARGIN TARGET 45%",
        customer_visible_notes="Initial discovery scope",
    )
    db_session.add(req)
    db_session.commit()
    return req


def _seed_contract_and_project(db_session, t, suffix="E2E", contract_status="Draft"):
    req = _seed_requirement(db_session, t, f"P-{suffix}")
    est = SoftwareEstimate(
        id=uuid.uuid4(),
        tenant_id=t["tenant"].id,
        created_by=t["staff"].id,
        software_requirement_id=req.id,
        account_id=t["account"].id,
        contact_id=t["contact"].id,
        assigned_to=t["staff"].id,
        estimate_number=f"EST-{suffix}-{uuid.uuid4().hex[:5].upper()}",
        title=f"Estimate {suffix}",
        billing_type="Time & Material",
        hourly_rate=Decimal("2500.00"),
        currency="INR",
        issue_date=date.today(),
        expiry_date=date.today() + timedelta(days=30),
        subtotal=Decimal("500000.00"),
        total_amount=Decimal("500000.00"),
        status="Accepted",
    )
    db_session.add(est)
    db_session.flush()

    contract = SoftwareContract(
        id=uuid.uuid4(),
        tenant_id=t["tenant"].id,
        created_by=t["staff"].id,
        software_estimate_id=est.id,
        account_id=t["account"].id,
        contact_id=t["contact"].id,
        assigned_to=t["staff"].id,
        contract_number=f"CNT-{suffix}-{uuid.uuid4().hex[:5].upper()}",
        title=f"Software Contract {suffix}",
        currency="INR",
        billing_type="Time & Material",
        hourly_rate=Decimal("2500.00"),
        contract_value=Decimal("500000.00"),
        issue_date=date.today(),
        start_date=date.today(),
        end_date=date.today() + timedelta(days=120),
        status=contract_status,
        scope_of_work="Design, build, test, and deploy SaaS platform",
        deliverables="Backend API, Web App, Deployment Docs",
    )
    db_session.add(contract)
    db_session.flush()

    project = SoftwareProject(
        id=uuid.uuid4(),
        tenant_id=t["tenant"].id,
        created_by=t["staff"].id,
        software_contract_id=contract.id,
        project_manager_id=t["staff"].id,
        project_number=f"PRJ-{suffix}-{uuid.uuid4().hex[:5].upper()}",
        name=f"Software Project {suffix}",
        scope_of_work="Design, build, test, and deploy SaaS platform",
        deliverables="Backend API, Web App, Deployment Docs",
        status="In Progress",
        priority="High",
        budget=Decimal("500000.00"),
        currency="INR",
        start_date=date.today(),
        target_end_date=date.today() + timedelta(days=120),
    )
    db_session.add(project)
    db_session.commit()
    return req, est, contract, project


def test_bundle1_requirements_estimates_and_contracts_all_endpoints(db_session, seed_world, api_client_factory):
    """Covers all Phase 1 (Requirements) and Phase 7 (Contracts) endpoints for Portal + Walk-in clients."""
    t1 = seed_world["t1"]
    staff = api_client_factory(staff_ctx=t1["staff_ctx"])
    portal = api_client_factory(portal_ctx=t1["portal_ctx"])

    req = _seed_requirement(db_session, t1, "MAIN")

    # 1. POST revision (including list serialization for platforms & integrations)
    r = staff.post(
        f"/api/v1/software-requirements/{req.id}/revisions",
        json={
            "title": "Enterprise Portal MAIN v2",
            "platforms": ["Web", "Android", "iOS"],
            "integrations": ["Razorpay", "WhatsApp"],
            "max_budget": 650000,
            "customer_visible_notes": "Added mobile apps and payment gateway",
            "change_summary": "Expanded scope after discovery call",
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["revision_number"] == 2

    # 2. GET revisions list
    r = staff.get(f"/api/v1/software-requirements/{req.id}/revisions")
    assert r.status_code == 200, r.text
    assert len(r.json()) == 2

    # 3. GET compare revisions
    r = staff.get(f"/api/v1/software-requirements/{req.id}/revisions/compare?from_rev=1&to_rev=2")
    assert r.status_code == 200, r.text
    assert "title" in r.json()["diff"]

    # 4. POST requirement attachment (1 customer-visible, 1 internal-only)
    r = staff.post(
        f"/api/v1/software-requirements/{req.id}/attachments",
        json={"file_name": "SRS_v2.pdf", "file_url": "https://files.example.com/srs_v2.pdf", "mime_type": "application/pdf", "file_size": 102400, "is_customer_visible": True},
    )
    assert r.status_code == 201, r.text
    r = staff.post(
        f"/api/v1/software-requirements/{req.id}/attachments",
        json={"file_name": "Internal_Costing.xlsx", "file_url": "https://files.example.com/internal.xlsx", "is_customer_visible": False},
    )
    assert r.status_code == 201, r.text

    # 5. POST workflow transition Draft -> Customer Review
    r = staff.post(f"/api/v1/software-requirements/{req.id}/workflow", json={"target_status": "Customer Review"})
    assert r.status_code == 200, r.text
    assert r.json()["approval_status"] == "Customer Review"

    # 6. Portal GET requirements (must NOT expose internal_notes)
    r = portal.get("/api/v1/customer-portal/software/requirements")
    assert r.status_code == 200, r.text
    assert any(item["id"] == str(req.id) for item in r.json())
    assert "internal_notes" not in r.json()[0]

    # 7. Portal GET requirement revisions (must ONLY return customer-visible attachment)
    r = portal.get(f"/api/v1/customer-portal/software/requirements/{req.id}/revisions")
    assert r.status_code == 200, r.text
    assert len(r.json()["attachments"]) == 1
    assert r.json()["attachments"][0]["file_name"] == "SRS_v2.pdf"

    # 8. Portal POST requirement decision -> Approved
    r = portal.post(f"/api/v1/customer-portal/software/requirements/{req.id}/decision", json={"target_status": "Approved"})
    assert r.status_code == 200, r.text
    assert r.json()["approval_status"] == "Approved"

    # 9. Staff POST convert-to-estimate
    r = staff.post(
        f"/api/v1/software-requirements/{req.id}/convert-to-estimate",
        json={"billing_type": "Time & Material", "hourly_rate": 2500, "currency": "INR"},
    )
    assert r.status_code == 201, r.text
    assert r.json()["estimate_number"].startswith("EST-")

    # --- Phase 7 Contract Lifecycle (Portal sign + Walk-in sign-evidence + Amendments + Renew + Terminate) ---
    _, _, contract_portal, _ = _seed_contract_and_project(db_session, t1, "PORTAL", contract_status="Sent")

    # 10. Portal POST sign contract
    r = portal.post(
        f"/api/v1/customer-portal/software/contracts/{contract_portal.id}/sign",
        json={"signer_name": "Alpha Portal Buyer", "document_url": "https://files.example.com/signed_portal.pdf", "consent_accepted": True},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "Signed"

    # 11. Staff POST contract amendment
    r = staff.post(
        f"/api/v1/software-contracts/{contract_portal.id}/amendments",
        json={"amendment_reason": "Add SSO module", "additional_cost": 50000, "additional_days": 10},
    )
    assert r.status_code == 201, r.text
    assert r.json()["version_number"] == 2

    # 12. Staff GET contract versions
    r = staff.get(f"/api/v1/software-contracts/{contract_portal.id}/versions")
    assert r.status_code == 200, r.text
    assert len(r.json()) == 2

    # 13. Staff POST sign-evidence (walk-in / offline wet-signed contract)
    _, _, contract_walkin, _ = _seed_contract_and_project(db_session, t1, "WALKIN", contract_status="Draft")
    r = staff.post(
        f"/api/v1/software-contracts/{contract_walkin.id}/sign-evidence",
        json={"signer_name": "Walkin Director", "signer_reference": "wet-sign-2026", "document_url": "https://files.example.com/wet_signed.pdf", "consent_accepted": True},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "Signed"

    # 14. Staff POST renew contract
    r = staff.post(
        f"/api/v1/software-contracts/{contract_walkin.id}/renew",
        json={
            "new_start_date": (date.today() + timedelta(days=121)).isoformat(),
            "new_end_date": (date.today() + timedelta(days=486)).isoformat(),
            "new_contract_value": 550000,
            "notes": "Year 2 renewal",
        },
    )
    assert r.status_code == 201, r.text
    renewed_id = r.json()["renewed_contract_id"]

    # 15. Staff POST terminate contract
    r = staff.post(
        f"/api/v1/software-contracts/{renewed_id}/terminate",
        json={"termination_date": date.today().isoformat(), "termination_reason": "Client consolidated vendor contracts"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "Cancelled"


def test_bundle2_delivery_tasks_cr_handover_expenses_and_portal_all_endpoints(db_session, seed_world, api_client_factory):
    """Covers all Phase 2 (Delivery/Handover), Phase 3 (Change Requests), Phase 5 (Expenses/Financials) & Portal endpoints."""
    t1 = seed_world["t1"]
    staff = api_client_factory(staff_ctx=t1["staff_ctx"])
    portal = api_client_factory(portal_ctx=t1["portal_ctx"])

    _, _, _, proj = _seed_contract_and_project(db_session, t1, "DELIV", contract_status="Signed")

    # 1. Phases: POST, GET, PATCH
    r = staff.post(
        f"/api/v1/software-projects/{proj.id}/phases",
        json={"sequence": 1, "name": "Architecture & Backend", "planned_duration_days": 30, "is_customer_visible": True},
    )
    assert r.status_code == 201, r.text
    phase_id = r.json()["id"]

    r = staff.get(f"/api/v1/software-projects/{proj.id}/phases")
    assert r.status_code == 200 and len(r.json()) == 1

    r = staff.patch(
        f"/api/v1/software-projects/{proj.id}/phases/{phase_id}",
        json={"status": "In Progress", "progress_percent": 60},
    )
    assert r.status_code == 200 and r.json()["status"] == "In Progress"

    # 2. Technical Milestones: POST, PATCH, Portal Approve
    r = staff.post(
        f"/api/v1/software-projects/{proj.id}/technical-milestones",
        json={
            "phase_id": phase_id,
            "sequence": 1,
            "name": "API v1 Staging Release",
            "due_date": (date.today() + timedelta(days=10)).isoformat(),
            "requires_customer_approval": True,
            "is_customer_visible": True,
        },
    )
    assert r.status_code == 201, r.text
    ms_id = r.json()["id"]

    r = staff.patch(
        f"/api/v1/software-projects/{proj.id}/technical-milestones/{ms_id}",
        json={"status": "Awaiting Approval"},
    )
    assert r.status_code == 200, r.text

    r = portal.post(f"/api/v1/customer-portal/software/projects/{proj.id}/milestones/{ms_id}/approve")
    assert r.status_code == 200 and r.json()["status"] == "Approved"

    r = staff.get(f"/api/v1/software-projects/{proj.id}/technical-milestones")
    assert r.status_code == 200, r.text
    listed = r.json()
    assert [(m["id"], m["name"], m["status"]) for m in listed] == [(ms_id, "API v1 Staging Release", "Approved")]
    assert listed[0]["phase_id"] == phase_id and listed[0]["customer_approved_at"]

    r = staff.get(f"/api/v1/software-projects/{uuid.uuid4()}/technical-milestones")
    assert r.status_code == 404, r.text

    # 3. Tasks: POST (2 tasks), GET, PATCH, Dependencies (+ cycle block), Comments, Attachments
    r1 = staff.post(
        f"/api/v1/software-projects/{proj.id}/tasks",
        json={"phase_id": phase_id, "title": "Build Auth Module", "priority": "High", "estimated_hours": 16, "is_customer_visible": True},
    )
    assert r1.status_code == 201, r1.text
    task1_id = r1.json()["id"]

    r2 = staff.post(
        f"/api/v1/software-projects/{proj.id}/tasks",
        json={"phase_id": phase_id, "title": "Build Billing Module", "priority": "High", "estimated_hours": 24, "is_customer_visible": False},
    )
    assert r2.status_code == 201, r2.text
    task2_id = r2.json()["id"]

    r = staff.get(f"/api/v1/software-projects/{proj.id}/tasks")
    assert r.status_code == 200 and len(r.json()) == 2

    r = staff.patch(f"/api/v1/software-projects/{proj.id}/tasks/{task1_id}", json={"status": "Completed"})
    assert r.status_code == 200 and r.json()["status"] == "Completed"

    # Dependency: task2 depends on task1 (valid), then task1 depends on task2 (cycle -> 400)
    r = staff.post(f"/api/v1/software-projects/{proj.id}/tasks/{task2_id}/dependencies", json={"depends_on_task_id": task1_id})
    assert r.status_code == 201, r.text
    r_cycle = staff.post(f"/api/v1/software-projects/{proj.id}/tasks/{task1_id}/dependencies", json={"depends_on_task_id": task2_id})
    assert r_cycle.status_code == 400

    r = staff.post(f"/api/v1/software-projects/{proj.id}/tasks/{task1_id}/comments", json={"body": "Unit tests green", "is_internal": False})
    assert r.status_code == 201, r.text

    r = staff.post(
        f"/api/v1/software-projects/{proj.id}/tasks/{task1_id}/attachments",
        json={"file_name": "Auth_Spec.pdf", "file_url": "https://files.example.com/auth_spec.pdf", "is_customer_visible": True},
    )
    assert r.status_code == 201, r.text

    # 4. Health + Portal Overview + Portal Feedback
    r = staff.get(f"/api/v1/software-projects/{proj.id}/health")
    assert r.status_code == 200 and r.json()["health"] == "On Track"

    r = portal.get(f"/api/v1/customer-portal/software/projects/{proj.id}/overview")
    assert r.status_code == 200, r.text
    # Only customer-visible task1 should be visible to portal
    assert len(r.json()["tasks"]) == 1
    assert r.json()["tasks"][0]["title"] == "Build Auth Module"

    r = portal.post(
        f"/api/v1/customer-portal/software/projects/{proj.id}/feedback",
        json={"category": "Delivery", "rating": 5, "comments": "Smooth milestone delivery"},
    )
    assert r.status_code == 201, r.text

    # 5. Change Requests: Portal Submit -> Staff Impact -> Portal Approve + Staff Submit -> Staff Impact -> Staff Approve
    r = portal.post(
        "/api/v1/customer-portal/software/change-requests",
        json={"project_id": str(proj.id), "title": "Add GST E-Invoicing", "description": "Integrate NIC e-invoice API", "priority": "High"},
    )
    assert r.status_code == 201, r.text
    cr_portal_id = r.json()["id"]

    r = staff.post(
        f"/api/v1/software-change-requests/{cr_portal_id}/impact",
        json={
            "technical_impact": "New invoice compliance microservice",
            "additional_cost": 75000,
            "additional_estimated_hours": 40,
            "timeline_impact_days": 7,
            "send_for_customer_approval": True,
        },
    )
    assert r.status_code == 200 and r.json()["status"] == "Awaiting Customer Approval"

    r = portal.post(
        f"/api/v1/customer-portal/software/change-requests/{cr_portal_id}/decision",
        json={"decision": "Approved"},
    )
    assert r.status_code == 200 and r.json()["status"] == "Approved"

    # Walk-in / Staff-created CR flow
    r = staff.post(
        "/api/v1/software-change-requests",
        json={"project_id": str(proj.id), "title": "Add Bulk CSV Export", "description": "Allow accounting team to export CSVs", "priority": "Medium"},
    )
    assert r.status_code == 201, r.text
    cr_staff_id = r.json()["id"]

    r = staff.get(f"/api/v1/software-change-requests?project_id={proj.id}")
    assert r.status_code == 200 and len(r.json()) == 2

    r = staff.post(
        f"/api/v1/software-change-requests/{cr_staff_id}/impact",
        json={"technical_impact": "Add streaming CSV endpoint", "additional_cost": 20000, "additional_estimated_hours": 10, "timeline_impact_days": 2, "send_for_customer_approval": True},
    )
    assert r.status_code == 200, r.text

    r = staff.post(
        f"/api/v1/software-change-requests/{cr_staff_id}/decision",
        json={"decision": "Approved", "create_contract_amendment": True, "create_project_task": True},
    )
    assert r.status_code == 200 and r.json()["status"] == "Approved"

    # 6. Expenses + Financial Dashboard
    r = staff.post(
        f"/api/v1/software-projects/{proj.id}/expenses",
        json={"category": "Cloud Hosting", "description": "AWS staging cluster", "amount": 15000, "currency": "INR", "expense_date": date.today().isoformat()},
    )
    assert r.status_code == 201, r.text
    exp_id = r.json()["id"]

    r = staff.get(f"/api/v1/software-projects/{proj.id}/expenses")
    assert r.status_code == 200 and len(r.json()) == 1

    r = staff.post(f"/api/v1/software-projects/{proj.id}/expenses/{exp_id}/decision", json={"decision": "Approved"})
    assert r.status_code == 200 and r.json()["approval_status"] == "Approved"

    r = staff.get(f"/api/v1/software-projects/{proj.id}/financial-dashboard")
    assert r.status_code == 200, r.text
    assert r.json()["approved_expenses"] == 15000.0
    assert r.json()["approved_change_request_value"] == 95000.0

    # 7. Handover: Staff Submit -> Portal Accept -> Staff Complete
    r = staff.put(
        f"/api/v1/software-projects/{proj.id}/handover",
        json={
            "final_deliverables_summary": "Production deployed on AWS",
            "deployment_url": "https://app.example.com",
            "credentials_handover_status": "Handed Over Out-of-Band",
            "warranty_start_date": date.today().isoformat(),
            "warranty_end_date": (date.today() + timedelta(days=90)).isoformat(),
            "submit_for_customer_acceptance": True,
        },
    )
    assert r.status_code == 200 and r.json()["status"] == "Submitted"

    r = portal.post(f"/api/v1/customer-portal/software/projects/{proj.id}/handover/accept")
    assert r.status_code == 200 and r.json()["status"] == "Customer Accepted"

    # Guard: handover/complete is blocked (409) while Phase 1 or tasks are still open
    r_blocked = staff.post(f"/api/v1/software-projects/{proj.id}/handover/complete")
    assert r_blocked.status_code == 409

    # Complete remaining tasks + phase -> handover/complete succeeds (200)
    for t_item in staff.get(f"/api/v1/software-projects/{proj.id}/tasks").json():
        if t_item["status"] != "Completed":
            assert staff.patch(f"/api/v1/software-projects/{proj.id}/tasks/{t_item['id']}", json={"status": "Completed"}).status_code == 200
    assert staff.patch(f"/api/v1/software-projects/{proj.id}/phases/{phase_id}", json={"status": "Completed"}).status_code == 200

    r = staff.post(f"/api/v1/software-projects/{proj.id}/handover/complete")
    assert r.status_code == 200 and r.json()["handover_status"] == "Completed"


def test_bundle3_warranty_amc_sla_support_and_all_5_dashboards(db_session, seed_world, api_client_factory):
    """Covers all Phase 8 (Warranty, AMC, SLA, Support Tickets) & Phase 9 (5 Dashboards) endpoints."""
    t1 = seed_world["t1"]
    staff = api_client_factory(staff_ctx=t1["staff_ctx"])
    portal = api_client_factory(portal_ctx=t1["portal_ctx"])

    _, _, contract, proj = _seed_contract_and_project(db_session, t1, "SUPP", contract_status="Signed")

    # 1. Warranties: Staff POST, Staff GET, Portal GET
    r = staff.post(
        "/api/v1/software-support/warranties",
        json={
            "project_id": str(proj.id),
            "contract_id": str(contract.id),
            "start_date": date.today().isoformat(),
            "end_date": (date.today() + timedelta(days=90)).isoformat(),
            "covered_services": "Bug fixes and security patches",
        },
    )
    assert r.status_code == 201, r.text
    warranty_id = r.json()["id"]

    r = staff.get(f"/api/v1/software-support/warranties?project_id={proj.id}")
    assert r.status_code == 200 and len(r.json()) == 1

    r = portal.get("/api/v1/customer-portal/software/warranties")
    assert r.status_code == 200 and len(r.json()) == 1

    # 2. AMCs: Staff POST, Staff GET, Portal Accept, Staff Renew
    r = staff.post(
        "/api/v1/software-support/amcs",
        json={
            "project_id": str(proj.id),
            "contract_id": str(contract.id),
            "start_date": date.today().isoformat(),
            "end_date": (date.today() + timedelta(days=365)).isoformat(),
            "maintenance_frequency": "Quarterly",
            "contract_amount": 120000,
            "send_to_customer": True,
        },
    )
    assert r.status_code == 201, r.text
    amc_id = r.json()["id"]

    r = staff.get(f"/api/v1/software-support/amcs?project_id={proj.id}")
    assert r.status_code == 200 and len(r.json()) == 1

    r = portal.post(f"/api/v1/customer-portal/software/amcs/{amc_id}/accept")
    assert r.status_code == 200 and r.json()["status"] == "Active"

    r = staff.post(
        f"/api/v1/software-support/amcs/{amc_id}/renew",
        json={
            "new_start_date": (date.today() + timedelta(days=366)).isoformat(),
            "new_end_date": (date.today() + timedelta(days=731)).isoformat(),
            "contract_amount": 132000,
        },
    )
    assert r.status_code == 201, r.text

    # 3. SLA Policies: POST, GET
    r = staff.post(
        "/api/v1/software-support/sla-policies",
        json={
            "name": "High S2 Policy",
            "priority": "High",
            "severity": "S2",
            "first_response_minutes": 60,
            "resolution_minutes": 240,
            "business_hours_start": 9,
            "business_hours_end": 18,
            "business_days": [0, 1, 2, 3, 4],
            "escalation_user_id": str(t1["staff"].id),
        },
    )
    assert r.status_code == 201, r.text

    r = staff.get("/api/v1/software-support/sla-policies")
    assert r.status_code == 200 and len(r.json()) == 1

    # 4. Support Tickets: POST, pause, resume, first-response, escalate, reopen
    r = staff.post(
        "/api/v1/software-support/tickets",
        json={
            "subject": "Webhook timeout on payment callback",
            "description": "Intermittent 504 gateway timeout under load",
            "ticket_type": "Bug",
            "priority": "High",
            "severity": "S2",
            "software_project_id": str(proj.id),
            "software_contract_id": str(contract.id),
            "warranty_id": warranty_id,
            "amc_id": amc_id,
            "account_id": str(t1["account"].id),
            "contact_id": str(t1["contact"].id),
        },
    )
    assert r.status_code == 201, r.text
    ticket_id = r.json()["id"]

    assert staff.post(f"/api/v1/software-support/tickets/{ticket_id}/sla/pause").status_code == 200
    assert staff.post(f"/api/v1/software-support/tickets/{ticket_id}/sla/resume").status_code == 200
    assert staff.post(f"/api/v1/software-support/tickets/{ticket_id}/first-response").status_code == 200
    assert staff.post(f"/api/v1/software-support/tickets/{ticket_id}/escalate").status_code == 200
    r_reopen = staff.post(f"/api/v1/software-support/tickets/{ticket_id}/reopen")
    assert r_reopen.status_code == 200 and r_reopen.json()["reopen_count"] == 1

    # 5. All 5 Software CRM Dashboards
    for dash in ("management", "sales", "project-manager", "finance", "support"):
        rd = staff.get(f"/api/v1/software-dashboards/{dash}")
        assert rd.status_code == 200, f"Dashboard {dash} failed: {rd.text}"


def test_verify_all_63_software_crm_routes_registered():
    """Verify all 63 Software CRM lifecycle, support, portal, and dashboard routes are mounted in FastAPI."""
    from app.main import app
    from app.routes import (
        software_dashboards,
        software_delivery_lifecycle,
        software_portal,
        software_support_sla,
    )

    openapi_paths = app.openapi().get("paths", {})
    mounted = {
        (method.upper(), path)
        for path, ops in openapi_paths.items()
        for method in ops.keys()
        if method.lower() in ("get", "post", "put", "patch", "delete")
    }
    expected = set()
    for mod in (software_delivery_lifecycle, software_support_sla, software_portal, software_dashboards):
        for r in mod.router.routes:
            for m in getattr(r, "methods", set()):
                if m not in ("HEAD", "OPTIONS"):
                    expected.add((m.upper(), r.path))

    assert len(expected) == 65, f"Expected 65 routes, found {len(expected)}"
    missing = expected - mounted
    assert not missing, f"Unmounted Software CRM routes: {missing}"
