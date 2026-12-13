"""Route contract tests for the five newly wired frontend service routers."""
from __future__ import annotations

import uuid

from app.models.lead import Lead
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.routes import audit_logs as audit_logs_route
from app.routes import forecast as forecast_route
from app.routes import reports as reports_route
from app.routes import search as search_route
from app.routes import workflows as workflows_route


def _ensure_owner_permissions(db_session, names: list[str]) -> None:
    role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    if not role:
        role = Role(id=uuid.uuid4(), name="Tenant Owner")
        db_session.add(role)
        db_session.flush()
    for name in names:
        perm = db_session.query(Permission).filter(Permission.name == name).first()
        if not perm:
            perm = Permission(id=uuid.uuid4(), name=name, description=name)
            db_session.add(perm)
            db_session.flush()
        exists = (
            db_session.query(RolePermission)
            .filter(
                RolePermission.role_id == role.id,
                RolePermission.permission_id == perm.id,
            )
            .first()
        )
        if not exists:
            db_session.add(RolePermission(role_id=role.id, permission_id=perm.id))
    db_session.commit()


def _with_wired_db_overrides(client, db_session):
    def _override():
        yield db_session

    for mod in (
        audit_logs_route,
        workflows_route,
        reports_route,
        search_route,
        forecast_route,
    ):
        if hasattr(mod, "get_db"):
            client._overrides[mod.get_db] = _override
    return client


def test_audit_logs_route_permission_and_shape(db_session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    perm = db_session.query(Permission).filter(Permission.name == "audit.view").first()
    if not perm:
        db_session.add(Permission(id=uuid.uuid4(), name="audit.view", description="audit.view"))
        db_session.commit()

    # Agent lacks audit.view -> 403
    agent_client = _with_wired_db_overrides(
        api_client_factory(staff_ctx=t1["agent_ctx"]), db_session
    )
    denied = agent_client.get("/api/v1/audit-logs/")
    assert denied.status_code == 403, denied.text

    _ensure_owner_permissions(db_session, ["audit.view"])
    staff_client = _with_wired_db_overrides(
        api_client_factory(staff_ctx=t1["staff_ctx"]), db_session
    )
    allowed = staff_client.get("/api/v1/audit-logs/?page=1&page_size=25")
    assert allowed.status_code == 200, allowed.text
    body = allowed.json()
    assert isinstance(body.get("items"), list)
    assert body["pagination"]["page"] == 1
    assert body["pagination"]["page_size"] == 25


def test_workflows_crud_activation_and_executions(db_session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    _ensure_owner_permissions(
        db_session,
        [
            "workflow.view",
            "workflow.create",
            "workflow.update",
            "workflow.activate",
            "workflow.execution.view",
            "workflow.delete",
        ],
    )
    client = _with_wired_db_overrides(api_client_factory(staff_ctx=t1["staff_ctx"]), db_session)

    create_res = client.post(
        "/api/v1/workflows/",
        json={
            "name": "Lead Followup Rule",
            "description": "Notify owner on new lead",
            "module_name": "leads",
            "trigger_event": "record_created",
            "condition_logic": "AND",
            "conditions": [],
            "actions": [
                {
                    "action_type": "send_notification",
                    "recipient": "assigned_user",
                    "message": "Follow up within 15 minutes.",
                }
            ],
            "is_active": True,
        },
    )
    assert create_res.status_code == 201, create_res.text
    wf = create_res.json()
    wf_id = wf["id"]
    # Backend always initializes newly created workflows as inactive
    assert wf["is_active"] is False

    list_res = client.get("/api/v1/workflows/")
    assert list_res.status_code == 200, list_res.text
    assert any(item["id"] == wf_id for item in list_res.json())

    get_res = client.get(f"/api/v1/workflows/{wf_id}")
    assert get_res.status_code == 200, get_res.text

    upd_res = client.put(
        f"/api/v1/workflows/{wf_id}",
        json={"name": "Lead Followup Rule Updated"},
    )
    assert upd_res.status_code == 200, upd_res.text
    assert upd_res.json()["name"] == "Lead Followup Rule Updated"

    act_res = client.patch(f"/api/v1/workflows/{wf_id}/activate", json={})
    assert act_res.status_code == 200, act_res.text
    assert act_res.json()["is_active"] is True

    deact_res = client.patch(f"/api/v1/workflows/{wf_id}/deactivate", json={})
    assert deact_res.status_code == 200, deact_res.text
    assert deact_res.json()["is_active"] is False

    exec_res = client.get(f"/api/v1/workflows/{wf_id}/executions?limit=50&offset=0")
    assert exec_res.status_code == 200, exec_res.text
    assert isinstance(exec_res.json(), list)

    del_res = client.delete(f"/api/v1/workflows/{wf_id}")
    assert del_res.status_code in (200, 204), del_res.text
    missing_res = client.get(f"/api/v1/workflows/{wf_id}")
    assert missing_res.status_code == 404


def test_reports_search_and_forecast_contracts(db_session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    _ensure_owner_permissions(
        db_session,
        ["lead.view", "forecast.view", "pipeline.view"],
    )
    client = _with_wired_db_overrides(api_client_factory(staff_ctx=t1["staff_ctx"]), db_session)

    # Reports summary
    rep = client.get("/api/v1/reports/summary")
    assert rep.status_code == 200, rep.text
    rep_body = rep.json()
    for key in ("filters", "sales", "leads", "pipeline", "tasks"):
        assert key in rep_body

    # Global search finds seeded lead
    marker = f"SearchWire{uuid.uuid4().hex[:6]}"
    lead = Lead(
        id=uuid.uuid4(),
        tenant_id=t1["tenant"].id,
        full_name=f"{marker} Prospect",
        email=f"{marker.lower()}@example.com",
        status="New",
        created_by=t1["staff"].id,
    )
    db_session.add(lead)
    db_session.commit()

    srch = client.get(f"/api/v1/search/?q={marker}&limit=15")
    assert srch.status_code == 200, srch.text
    srch_body = srch.json()
    assert srch_body["count"] >= 1
    assert any(
        item["module"] == "leads" and item["id"] == str(lead.id)
        for item in srch_body["results"]
    )

    # Forecast summary & stage probabilities
    fc_sum = client.get("/api/v1/forecast/summary?months=6")
    assert fc_sum.status_code == 200, fc_sum.text
    fc_body = fc_sum.json()
    assert "totals" in fc_body
    assert "months" in fc_body
    assert "by_owner" in fc_body

    fc_stages = client.get("/api/v1/forecast/stages")
    assert fc_stages.status_code == 200, fc_stages.text
    assert isinstance(fc_stages.json(), list)
