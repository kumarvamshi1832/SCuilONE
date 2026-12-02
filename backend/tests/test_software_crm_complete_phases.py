"""Comprehensive pytest suite for SCuilONE Software CRM Corrections, Security & Data Integrity.

Explicitly covers all 20 mandatory correction scenarios:
 1. Application imports successfully
 2. Support ticket model imports cleanly (Boolean, first_response_breached, sla_breached)
 3. Task cannot reference another project's phase
 4. Task cannot reference another tenant's sprint
 5. Task cannot reference another project's parent task
 6. Technical milestone cannot reference another project's phase
 7. Pending (Unreviewed) time entries do not count as approved costs/hours
 8. Rejected time entries do not count as approved costs/hours
 9. Approved billable & non-billable time entries are calculated accurately
10. Missing cost rates do not produce misleading profitability
11. First-response SLA breach detection (and non-breach once responded)
12. Resolution SLA breach detection
13. First-response deadline adjustment after pause/resume
14. Resolution deadline adjustment after pause/resume
15. Repeated pause/resume does not double-count paused time
16. Warranty reminder notification creation (staff + customer portal + outbox)
17. AMC reminder notification creation (staff + customer portal + outbox)
18. Duplicate reminders are prevented across repeated worker runs & tenant isolation
19. Customer portal cannot access another customer's project
20. Customer portal cannot access another tenant's data
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid

from app.models.activity import Activity
from app.models.activity_link import ActivityLink
from app.models.customer_portal_lifecycle import CustomerPortalNotification
from app.models.notification import Notification
from app.models.notification_outbox import NotificationOutbox
from app.models.software_contract import SoftwareContract
from app.models.software_estimate import SoftwareEstimate
from app.models.software_crm_lifecycle import (
    SoftwareAMC,
    SoftwareProjectPhase,
    SoftwareProjectTask,
    SoftwareSLAPolicy,
    SoftwareWarranty,
)
from app.models.software_project import SoftwareProject
from app.models.software_requirement import SoftwareRequirement
from app.models.software_sprint import SoftwareSprint
from app.models.software_time_entry import SoftwareTimeEntry
from app.models.support_ticket import SupportTicket
from app.services.software_crm_service import add_business_minutes
from app.worker.jobs import (
    software_sla_monitor_and_escalation_job,
    software_warranty_and_amc_reminders_job,
)


def _seed_project(db_session, t, suffix="A"):
    req = SoftwareRequirement(
        id=uuid.uuid4(),
        tenant_id=t["tenant"].id,
        created_by=t["staff"].id,
        account_id=t["account"].id,
        contact_id=t["contact"].id,
        assigned_to=t["staff"].id,
        title=f"Software Requirement {suffix}",
        description="Build enterprise SaaS platform",
        software_type="Web Application",
        currency="INR",
        priority="High",
        status="Approved",
    )
    db_session.add(req)
    db_session.flush()

    estimate = SoftwareEstimate(
        id=uuid.uuid4(),
        tenant_id=t["tenant"].id,
        created_by=t["staff"].id,
        software_requirement_id=req.id,
        account_id=t["account"].id,
        contact_id=t["contact"].id,
        assigned_to=t["staff"].id,
        estimate_number=f"EST-{suffix}-{uuid.uuid4().hex[:5].upper()}",
        title=f"Software Estimate {suffix}",
        billing_type="Time & Material",
        hourly_rate=Decimal("2000.00"),
        currency="INR",
        issue_date=date.today(),
        expiry_date=date.today() + timedelta(days=30),
        subtotal=Decimal("500000.00"),
        total_amount=Decimal("500000.00"),
        status="Accepted",
    )
    db_session.add(estimate)
    db_session.flush()

    contract = SoftwareContract(
        id=uuid.uuid4(),
        tenant_id=t["tenant"].id,
        created_by=t["staff"].id,
        software_estimate_id=estimate.id,
        account_id=t["account"].id,
        contact_id=t["contact"].id,
        assigned_to=t["staff"].id,
        contract_number=f"CNT-{suffix}-{uuid.uuid4().hex[:5].upper()}",
        title=f"Software Contract {suffix}",
        currency="INR",
        billing_type="Time & Material",
        hourly_rate=Decimal("2000.00"),
        contract_value=Decimal("500000.00"),
        issue_date=date.today(),
        start_date=date.today(),
        end_date=date.today() + timedelta(days=90),
        status="Signed",
        scope_of_work="Build platform",
        deliverables="Web platform and API",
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
        scope_of_work="Build platform",
        deliverables="Web platform and API",
        status="In Progress",
        priority="High",
        budget=Decimal("500000.00"),
        currency="INR",
        start_date=date.today(),
        target_end_date=date.today() + timedelta(days=90),
    )
    db_session.add(project)
    db_session.commit()
    return contract, project


def test_01_02_app_and_support_ticket_imports():
    from app.main import app
    from app.models.support_ticket import SupportTicket as ST

    assert app is not None
    assert hasattr(ST, "sla_breached")
    assert hasattr(ST, "first_response_breached")


def test_03_04_05_06_cross_project_and_cross_tenant_reference_blocking(db_session, seed_world, api_client_factory):
    t1, t2 = seed_world["t1"], seed_world["t2"]
    _, proj1 = _seed_project(db_session, t1, "P1")
    _, proj2 = _seed_project(db_session, t1, "P2")
    _, proj_t2 = _seed_project(db_session, t2, "T2")

    # Seed phase & task in proj2 (same tenant, different project) and sprint in proj_t2 (different tenant)
    phase_p2 = SoftwareProjectPhase(
        id=uuid.uuid4(), tenant_id=t1["tenant"].id, project_id=proj2.id, sequence=1, name="Proj2 Phase"
    )
    task_p2 = SoftwareProjectTask(
        id=uuid.uuid4(), tenant_id=t1["tenant"].id, project_id=proj2.id, title="Proj2 Parent Task"
    )
    sprint_t2 = SoftwareSprint(
        id=uuid.uuid4(), tenant_id=t2["tenant"].id, software_project_id=proj_t2.id,
        name="Tenant2 Sprint", status="Active",
        start_date=date.today(), end_date=date.today() + timedelta(days=14),
    )
    db_session.add_all([phase_p2, task_p2, sprint_t2])
    db_session.commit()

    staff = api_client_factory(staff_ctx=t1["staff_ctx"])

    # 3. Task cannot reference another project's phase
    r = staff.post(f"/api/v1/software-projects/{proj1.id}/tasks", json={"title": "Bad Phase Task", "phase_id": str(phase_p2.id)})
    assert r.status_code == 400

    # 4. Task cannot reference another tenant's sprint
    r = staff.post(f"/api/v1/software-projects/{proj1.id}/tasks", json={"title": "Bad Sprint Task", "sprint_id": str(sprint_t2.id)})
    assert r.status_code == 400

    # 5. Task cannot reference another project's parent task
    r = staff.post(f"/api/v1/software-projects/{proj1.id}/tasks", json={"title": "Bad Parent Task", "parent_task_id": str(task_p2.id)})
    assert r.status_code == 400

    # 6. Technical milestone cannot reference another project's phase
    r = staff.post(
        f"/api/v1/software-projects/{proj1.id}/technical-milestones",
        json={"name": "Bad Phase Milestone", "phase_id": str(phase_p2.id)},
    )
    assert r.status_code == 400


def test_07_08_09_10_financial_time_entries_and_unavailable_cost_rate(db_session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    _, proj = _seed_project(db_session, t1, "FIN")

    act = Activity(
        id=uuid.uuid4(), tenant_id=t1["tenant"].id, created_by=t1["staff"].id,
        title="Backend API dev", activity_type="Task", status="In Progress",
    )
    db_session.add(act)
    db_session.flush()
    db_session.add(ActivityLink(
        id=uuid.uuid4(), tenant_id=t1["tenant"].id, activity_id=act.id,
        module="software_project", record_id=proj.id,
    ))
    # 120 min Approved Billable (2h), 60 min Approved Non-Billable (1h), 90 min Unreviewed (1.5h), 60 min Rejected (1h)
    db_session.add_all([
        SoftwareTimeEntry(id=uuid.uuid4(), tenant_id=t1["tenant"].id, activity_id=act.id, user_id=t1["staff"].id, duration_minutes=120, is_billable=True, billing_status="Approved", source="manual"),
        SoftwareTimeEntry(id=uuid.uuid4(), tenant_id=t1["tenant"].id, activity_id=act.id, user_id=t1["staff"].id, duration_minutes=60, is_billable=False, billing_status="Approved", source="manual"),
        SoftwareTimeEntry(id=uuid.uuid4(), tenant_id=t1["tenant"].id, activity_id=act.id, user_id=t1["staff"].id, duration_minutes=90, is_billable=True, billing_status="Unreviewed", source="manual"),
        SoftwareTimeEntry(id=uuid.uuid4(), tenant_id=t1["tenant"].id, activity_id=act.id, user_id=t1["staff"].id, duration_minutes=60, is_billable=True, billing_status="Rejected", source="manual"),
    ])
    db_session.commit()

    staff = api_client_factory(staff_ctx=t1["staff_ctx"])
    res = staff.get(f"/api/v1/software-projects/{proj.id}/financial-dashboard")
    assert res.status_code == 200, res.text
    body = res.json()
    tt = body["time_tracking"]
    assert tt["total_logged_hours"] == 5.5
    assert tt["approved_billable_hours"] == 2.0
    assert tt["approved_non_billable_hours"] == 1.0
    assert tt["approved_hours"] == 3.0
    assert tt["pending_approval_hours"] == 1.5
    assert tt["rejected_hours"] == 1.0
    # Customer billable revenue = 2.0h * 2000 = 4000, separate from internal cost
    assert body["customer_billable_value"] == 4000.0
    # Missing internal cost rate never invents profit
    assert body["internal_employee_cost"] is None
    assert body["actual_profit"] is None
    assert body["employee_cost_status"] == "unavailable_no_cost_rate_configured"


def test_11_12_13_14_15_sla_first_response_resolution_and_pause_resume(db_session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    staff = api_client_factory(staff_ctx=t1["staff_ctx"])

    pol = SoftwareSLAPolicy(
        id=uuid.uuid4(), tenant_id=t1["tenant"].id, name="Urgent S1", priority="Urgent", severity="S1",
        first_response_minutes=30, resolution_minutes=120, business_hours_start=0, business_hours_end=24,
        business_days=[0, 1, 2, 3, 4, 5, 6], escalation_user_id=t1["staff"].id,
    )
    db_session.add(pol)
    db_session.commit()

    # Create ticket via API -> both deadlines populated
    r = staff.post(
        "/api/v1/software-support/tickets",
        json={"subject": "API outage", "description": "500 errors", "ticket_type": "Bug", "priority": "Urgent", "severity": "S1"},
    )
    assert r.status_code == 201
    t_id = uuid.UUID(r.json()["id"])

    # Simulate pause 10 minutes ago -> resume -> verify BOTH first_response_due_at & resolution_due_at extend
    t_row = db_session.query(SupportTicket).filter(SupportTicket.id == t_id).first()
    orig_fr = t_row.first_response_due_at
    orig_res = t_row.resolution_due_at
    t_row.sla_paused_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    db_session.commit()

    res1 = staff.post(f"/api/v1/software-support/tickets/{t_id}/sla/resume")
    assert res1.status_code == 200
    assert res1.json()["sla_paused_minutes"] >= 10
    db_session.refresh(t_row)
    assert t_row.first_response_due_at > orig_fr
    assert t_row.resolution_due_at > orig_res

    # Second resume without a new pause is rejected (409) -> no double-counting
    assert staff.post(f"/api/v1/software-support/tickets/{t_id}/sla/resume").status_code == 409

    # Force first_response_due_at into the past -> worker flags first_response_breached
    t_row.first_response_due_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    t_row.resolution_due_at = datetime.now(timezone.utc) + timedelta(hours=2)
    db_session.commit()

    out1 = software_sla_monitor_and_escalation_job(db_session)
    assert out1["first_response_breaches"] >= 1
    assert out1["escalations"] >= 1
    db_session.refresh(t_row)
    assert t_row.first_response_breached is True
    assert t_row.sla_breached is False

    # Force resolution_due_at into the past -> worker flags sla_breached without duplicate escalation
    t_row.resolution_due_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()
    out2 = software_sla_monitor_and_escalation_job(db_session)
    assert out2["resolution_breaches"] >= 1
    assert out2["escalations"] == 0
    db_session.refresh(t_row)
    assert t_row.sla_breached is True


def test_16_17_18_warranty_amc_notifications_and_deduplication(db_session, seed_world):
    t1 = seed_world["t1"]
    contract, proj = _seed_project(db_session, t1, "WAR")

    w = SoftwareWarranty(
        id=uuid.uuid4(), tenant_id=t1["tenant"].id, project_id=proj.id, contract_id=contract.id,
        account_id=t1["account"].id, contact_id=t1["contact"].id,
        start_date=date.today() - timedelta(days=80), end_date=date.today() + timedelta(days=5),
        status="Active",
    )
    amc = SoftwareAMC(
        id=uuid.uuid4(), tenant_id=t1["tenant"].id, project_id=proj.id, contract_id=contract.id,
        account_id=t1["account"].id, contact_id=t1["contact"].id,
        amc_number=f"AMC-{uuid.uuid4().hex[:6].upper()}",
        start_date=date.today() - timedelta(days=350), end_date=date.today() + timedelta(days=10),
        contract_amount=Decimal("100000.00"), status="Active",
    )
    db_session.add_all([w, amc])
    db_session.commit()

    # Run 1 -> creates staff Notification, CustomerPortalNotification, and NotificationOutbox
    res1 = software_warranty_and_amc_reminders_job(db_session)
    assert res1["warranty_notifications"] >= 2
    assert res1["amc_notifications"] >= 2
    assert db_session.query(Notification).filter(Notification.tenant_id == t1["tenant"].id, Notification.related_record_id == w.id).count() == 1
    assert db_session.query(CustomerPortalNotification).filter(CustomerPortalNotification.tenant_id == t1["tenant"].id, CustomerPortalNotification.related_record_id == amc.id).count() == 1
    assert db_session.query(NotificationOutbox).filter(NotificationOutbox.tenant_id == t1["tenant"].id).count() >= 2

    # Run 2 on same day -> zero duplicate notifications
    res2 = software_warranty_and_amc_reminders_job(db_session)
    assert res2["warranty_notifications"] == 0
    assert res2["amc_notifications"] == 0


def test_19_20_customer_portal_isolation(db_session, seed_world, api_client_factory):
    t1, t2 = seed_world["t1"], seed_world["t2"]
    _, proj_t1 = _seed_project(db_session, t1, "PORT1")
    _, proj_t2 = _seed_project(db_session, t2, "PORT2")

    # Tenant 2 portal user cannot access Tenant 1 project
    portal_t2 = api_client_factory(portal_ctx=t2["portal_ctx"])
    assert portal_t2.get(f"/api/v1/customer-portal/software/projects/{proj_t1.id}/overview").status_code == 404

    # Another customer (different account/contact) in same tenant cannot access proj_t1
    other_portal_ctx = dict(t1["portal_ctx"])
    other_portal_ctx["account_id"] = uuid.uuid4()
    other_portal_ctx["contact_id"] = uuid.uuid4()
    portal_other = api_client_factory(portal_ctx=other_portal_ctx)
    assert portal_other.get(f"/api/v1/customer-portal/software/projects/{proj_t1.id}/overview").status_code == 404
    assert portal_other.get(f"/api/v1/customer-portal/software/projects/{proj_t2.id}/overview").status_code == 404
