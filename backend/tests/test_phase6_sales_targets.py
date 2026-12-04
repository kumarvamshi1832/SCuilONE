"""Phase 6 tests: Sales targets, achieved calculation inside/outside period, weighted pipeline,
manager vs rep permissions, bulk set, duplicate rejection, and mixed-currency warning.
"""

import importlib
import pkgutil
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core import dependencies as core_deps
from app.core import industry_modules as core_modules
from app.core import permissions as core_perms
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.deal import Deal
from app.models.permission import Permission
from app.models.pipeline import Pipeline, PipelineStage
from app.models.refresh_session import RefreshSession
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole


@pytest.fixture()
def st_client(db_session):
    import app.routes as routes_pkg

    def _override_db():
        yield db_session

    overrides = {
        core_deps.get_db: _override_db,
        core_modules.get_db: _override_db,
        core_perms.get_db: _override_db,
    }
    for _imp, modname, _ispkg in pkgutil.iter_modules(routes_pkg.__path__):
        mod = importlib.import_module(f"app.routes.{modname}")
        if hasattr(mod, "get_db"):
            overrides[mod.get_db] = _override_db

    app.dependency_overrides.clear()
    app.dependency_overrides.update(overrides)
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _make_user(db, tenant_id, name, role_name, perms):
    u = User(
        id=uuid.uuid4(), tenant_id=tenant_id, full_name=name,
        email=f"{name.lower().replace(' ', '')}-{uuid.uuid4().hex[:5]}@example.com",
        password=hash_password("Pass@12345"), status="Active",
    )
    db.add(u)
    db.flush()
    role = db.query(Role).filter(Role.name == role_name).first()
    if not role:
        role = Role(id=uuid.uuid4(), name=role_name)
        db.add(role)
        db.flush()
    db.add(UserRole(user_id=u.id, role_id=role.id))
    for pname in perms:
        perm = db.query(Permission).filter(Permission.name == pname).first()
        if not perm:
            perm = Permission(id=uuid.uuid4(), name=pname, description=pname)
            db.add(perm)
            db.flush()
        if not db.query(RolePermission).filter(RolePermission.role_id == role.id, RolePermission.permission_id == perm.id).first():
            db.add(RolePermission(role_id=role.id, permission_id=perm.id))
    sid = uuid.uuid4()
    db.add(
        RefreshSession(
            family_id=sid, user_id=u.id, tenant_id=tenant_id,
            token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=2), revoked=False,
        )
    )
    db.flush()
    hdr = {
        "Authorization": f"Bearer {create_access_token({'user_id': str(u.id), 'tenant_id': str(tenant_id), 'email': u.email, 'mfa_verified': True, 'token_type': 'access', 'sid': str(sid)})}"
    }
    return u, hdr


def test_sales_targets_attainment_weighted_pipeline_permissions_bulk_and_currency(db_session, st_client):
    tenant = Tenant(id=uuid.uuid4(), name="Target Co", industry="Software Services", status="Active")
    db_session.add(tenant)
    db_session.flush()

    mgr, mgr_hdr = _make_user(db_session, tenant.id, "Sales Mgr", "ST Manager", ["sales_target.manage"])
    rep, rep_hdr = _make_user(db_session, tenant.id, "Sales Rep", "ST Rep", [])

    pipe = Pipeline(id=uuid.uuid4(), tenant_id=tenant.id, name="Software Pipe", is_default=True, is_active=True)
    db_session.add(pipe)
    db_session.flush()
    st_prop = PipelineStage(id=uuid.uuid4(), pipeline_id=pipe.id, name="Proposal", position=1, probability=50, is_closed_won=False, is_closed_lost=False)
    st_won = PipelineStage(id=uuid.uuid4(), pipeline_id=pipe.id, name="Closed Won", position=2, probability=100, is_closed_won=True, is_closed_lost=False)
    db_session.add_all([st_prop, st_won])
    db_session.flush()

    # Deals for rep: 1 won INSIDE Q1 (60k), 1 won OUTSIDE Q1 (90k), 1 open at 50% (40k -> 20k weighted)
    db_session.add_all([
        Deal(
            id=uuid.uuid4(), tenant_id=tenant.id, created_by=rep.id, assigned_to=rep.id,
            name="Q1 Win", stage="Closed Won", pipeline_id=pipe.id, pipeline_stage_id=st_won.id,
            amount=60000.0, closed_at=datetime(2026, 2, 15, 10, 0, 0),
        ),
        Deal(
            id=uuid.uuid4(), tenant_id=tenant.id, created_by=rep.id, assigned_to=rep.id,
            name="Q2 Win (Outside)", stage="Closed Won", pipeline_id=pipe.id, pipeline_stage_id=st_won.id,
            amount=90000.0, closed_at=datetime(2026, 5, 1, 10, 0, 0),
        ),
        Deal(
            id=uuid.uuid4(), tenant_id=tenant.id, created_by=rep.id, assigned_to=rep.id,
            name="Open Proposal", stage="Proposal", pipeline_id=pipe.id, pipeline_stage_id=st_prop.id,
            amount=40000.0,
        ),
    ])
    db_session.commit()

    # Rep cannot set targets (403)
    assert st_client.post(
        "/api/v1/sales-targets/",
        json={
            "user_id": str(rep.id), "period_type": "Quarter",
            "period_start": "2026-01-01", "period_end": "2026-03-31",
            "metric": "closed_won_value", "target_value": "100000.00", "currency": "INR",
        },
        headers=rep_hdr,
    ).status_code == 403

    # Manager sets Q1 target for rep (100k INR)
    r_create = st_client.post(
        "/api/v1/sales-targets/",
        json={
            "user_id": str(rep.id), "period_type": "Quarter",
            "period_start": "2026-01-01", "period_end": "2026-03-31",
            "metric": "closed_won_value", "target_value": "100000.00", "currency": "INR",
        },
        headers=mgr_hdr,
    )
    assert r_create.status_code == 201, r_create.text
    row = r_create.json()
    assert row["achieved"] == 60000.0
    assert row["attainment_percent"] == 60.0
    assert row["gap"] == 40000.0
    assert row["open_pipeline"] == 40000.0
    assert row["weighted_pipeline"] == 20000.0
    assert row["projected_total"] == 80000.0

    # Duplicate target rejected (409)
    assert st_client.post(
        "/api/v1/sales-targets/",
        json={
            "user_id": str(rep.id), "period_type": "Quarter",
            "period_start": "2026-01-01", "period_end": "2026-03-31",
            "metric": "closed_won_value", "target_value": "120000.00", "currency": "INR",
        },
        headers=mgr_hdr,
    ).status_code == 409

    # Rep can view /my
    r_my = st_client.get("/api/v1/sales-targets/my", headers=rep_hdr)
    assert r_my.status_code == 200 and len(r_my.json()["items"]) == 1

    # Bulk set adds USD target for mgr -> team-dashboard flags mixed currencies and omits summed totals
    r_bulk = st_client.post(
        "/api/v1/sales-targets/bulk",
        json={
            "targets": [
                {
                    "user_id": str(mgr.id), "period_type": "Quarter",
                    "period_start": "2026-01-01", "period_end": "2026-03-31",
                    "metric": "closed_won_value", "target_value": "50000.00", "currency": "USD",
                }
            ]
        },
        headers=mgr_hdr,
    )
    assert r_bulk.status_code == 200 and r_bulk.json()["created"] == 1

    r_dash = st_client.get("/api/v1/sales-targets/team-dashboard", headers=mgr_hdr)
    assert r_dash.status_code == 200
    dash = r_dash.json()
    assert dash["mixed_currency_warning"] is not None
    assert dash["totals"] is None
