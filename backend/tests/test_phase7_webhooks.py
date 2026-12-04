"""Phase 7 tests: HMAC signing/verification, retry exponential backoff, SSRF blocking
(localhost, 10.x, 169.254.x, redirect), event deduplication ID, Slack formatting,
GitHub valid/invalid signature & task update from merged PR, and tenant isolation.
"""

import hashlib
import hmac
import importlib
import json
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
from app.core.timeutils import utcnow_naive
from app.main import app
from app.models.account import Account
from app.models.contact import Contact
from app.models.permission import Permission
from app.models.refresh_session import RefreshSession
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.software_contract import SoftwareContract
from app.models.software_crm_lifecycle import SoftwareProjectTask
from app.models.software_estimate import SoftwareEstimate
from app.models.software_growth_and_integrations import WebhookDelivery, WebhookEndpoint
from app.models.software_project import SoftwareProject
from app.models.software_requirement import SoftwareRequirement
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole
from app.services.webhook_service import (
    _NoRedirectHandler,
    deliver_pending_webhooks_job,
    encrypt_secret,
    enqueue_webhook_event,
    format_slack_message,
    sign_webhook_payload,
    validate_webhook_url,
    verify_webhook_signature,
)


@pytest.fixture()
def wh_client(db_session):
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


def _seed_wh_tenant(db, name: str):
    t = Tenant(id=uuid.uuid4(), name=name, industry="Software Services", status="Active")
    db.add(t)
    db.flush()
    u = User(
        id=uuid.uuid4(), tenant_id=t.id, full_name=f"{name} Admin",
        email=f"wh-{uuid.uuid4().hex[:5]}@example.com", password=hash_password("Pass@12345"), status="Active",
    )
    db.add(u)
    db.flush()
    role = db.query(Role).filter(Role.name == "Tenant Owner").first()
    if not role:
        role = Role(id=uuid.uuid4(), name="Tenant Owner")
        db.add(role)
        db.flush()
    db.add(UserRole(user_id=u.id, role_id=role.id))
    for pname in ("webhook.manage",):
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
            family_id=sid, user_id=u.id, tenant_id=t.id,
            token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=2), revoked=False,
        )
    )
    db.commit()
    hdr = {
        "Authorization": f"Bearer {create_access_token({'user_id': str(u.id), 'tenant_id': str(t.id), 'email': u.email, 'mfa_verified': True, 'token_type': 'access', 'sid': str(sid)})}"
    }
    return t, u, hdr


def test_webhook_signing_ssrf_blocking_redirect_and_slack_formatting():
    body = b'{"event":"invoice.paid"}'
    sig = sign_webhook_payload("whsec_test", "1700000000", body)
    assert verify_webhook_signature("whsec_test", "1700000000", body, sig) is True
    assert verify_webhook_signature("whsec_wrong", "1700000000", body, sig) is False

    # SSRF checks: http, localhost, 10.x, 169.254.x all blocked
    for bad_url in (
        "http://hooks.example.com/wh",
        "https://localhost/wh",
        "https://127.0.0.1/wh",
        "https://10.0.0.5/wh",
        "https://169.254.169.254/latest/meta-data",
    ):
        with pytest.raises(ValueError):
            validate_webhook_url(bad_url)

    # DNS resolving to private IP blocked
    with pytest.raises(ValueError):
        validate_webhook_url(
            "https://internal.example.com/wh",
            resolver=lambda h, p, **kw: [(2, 1, 6, "", ("10.1.2.3", 443))],
        )

    # Public IP allowed
    assert validate_webhook_url(
        "https://hooks.example.com/wh",
        resolver=lambda h, p, **kw: [(2, 1, 6, "", ("93.184.216.34", 443))],
    ) == "https://hooks.example.com/wh"

    # Redirect handler raises HTTPError on 302
    import urllib.error
    import urllib.request
    req = urllib.request.Request("https://hooks.example.com/wh")
    with pytest.raises(urllib.error.HTTPError):
        _NoRedirectHandler().redirect_request(req, None, 302, "Found", {}, "https://127.0.0.1/")

    # Slack formatting
    msg = format_slack_message("milestone.approved", {"title": "Milestone 2", "project_name": "Acme"})
    assert msg == {"text": "Milestone 2 approved for Project Acme"}


def test_webhook_retry_backoff_dedup_id_and_tenant_isolation(db_session, wh_client):
    t1, u1, h1 = _seed_wh_tenant(db_session, "WH Tenant 1")
    t2, _u2, h2 = _seed_wh_tenant(db_session, "WH Tenant 2")

    ep = WebhookEndpoint(
        id=uuid.uuid4(), tenant_id=t1.id, name="Main Hook", channel_type="generic",
        url="https://hooks.example.com/events", secret_encrypted=encrypt_secret("whsec_abc"),
        subscribed_events=["invoice.paid"], is_active=True, created_by=u1.id,
    )
    db_session.add(ep)
    db_session.commit()

    # Tenant isolation
    assert wh_client.get("/api/v1/webhooks/", headers=h2).json()["items"] == []
    assert wh_client.get(f"/api/v1/webhooks/{ep.id}/deliveries", headers=h2).status_code == 404

    deliveries = enqueue_webhook_event(db_session, t1.id, "invoice.paid", {"invoice_number": "INV-1"})
    db_session.commit()
    assert len(deliveries) == 1
    evt_id = deliveries[0].event_id
    assert evt_id.startswith("evt_")

    # First attempt fails (500) -> status=Failed, backoff = 2 min
    t0 = utcnow_naive()
    res1 = deliver_pending_webhooks_job(db_session, now=t0, sender=lambda u, b, h: (500, "err"))
    assert res1["failed_retry_scheduled"] == 1
    d = db_session.query(WebhookDelivery).filter(WebhookDelivery.event_id == evt_id).first()
    assert d.status == "Failed" and d.attempts == 1
    assert d.next_retry_at == t0 + timedelta(minutes=2)

    # Second attempt after backoff succeeds (200) -> Delivered, includes X-SCuilONE-Event-ID
    captured = {}

    def _ok_sender(url, body, headers):
        captured["headers"] = headers
        return 200, "ok"

    res2 = deliver_pending_webhooks_job(db_session, now=t0 + timedelta(minutes=3), sender=_ok_sender)
    assert res2["delivered"] == 1
    assert captured["headers"]["X-SCuilONE-Event-ID"] == evt_id
    db_session.refresh(d)
    assert d.status == "Delivered"


def test_inbound_github_signature_and_merged_pr_task_update(db_session, wh_client):
    t1, u1, h1 = _seed_wh_tenant(db_session, "GH Tenant")
    acct = Account(id=uuid.uuid4(), tenant_id=t1.id, created_by=u1.id, name="GH Co", status="Active")
    db_session.add(acct)
    db_session.flush()
    contact = Contact(id=uuid.uuid4(), tenant_id=t1.id, created_by=u1.id, account_id=acct.id, full_name="GH Buyer", email="gh@example.com")
    db_session.add(contact)
    db_session.flush()
    req = SoftwareRequirement(
        id=uuid.uuid4(), tenant_id=t1.id, created_by=u1.id, account_id=acct.id, contact_id=contact.id,
        title="Req", description="Desc", software_type="Web Application", currency="INR", priority="High", status="Approved",
    )
    db_session.add(req)
    db_session.flush()
    est = SoftwareEstimate(
        id=uuid.uuid4(), tenant_id=t1.id, created_by=u1.id, assigned_to=u1.id,
        software_requirement_id=req.id, account_id=acct.id, contact_id=contact.id,
        estimate_number=f"EST-{uuid.uuid4().hex[:5]}", title="Est", billing_type="Fixed Price",
        subtotal=Decimal("10000"), tax_amount=Decimal("0"), total_amount=Decimal("10000"), status="Accepted",
    )
    db_session.add(est)
    db_session.flush()
    con = SoftwareContract(
        id=uuid.uuid4(), tenant_id=t1.id, created_by=u1.id, assigned_to=u1.id,
        software_estimate_id=est.id, account_id=acct.id, contact_id=contact.id,
        contract_number=f"CON-{uuid.uuid4().hex[:5]}", title="Con", billing_type="Fixed Price",
        contract_value=Decimal("10000"), currency="INR", status="Signed",
        scope_of_work="Scope", deliverables="Deliverables",
    )
    db_session.add(con)
    db_session.flush()
    proj = SoftwareProject(
        id=uuid.uuid4(), tenant_id=t1.id, created_by=u1.id, software_contract_id=con.id,
        project_manager_id=u1.id, project_number=f"PRJ-{uuid.uuid4().hex[:5]}", name="GH Project",
        scope_of_work="Scope", deliverables="Deliverables", status="Active",
        priority="High", budget=Decimal("10000"), currency="INR", start_date=date.today(),
    )
    db_session.add(proj)
    db_session.flush()
    task = SoftwareProjectTask(
        id=uuid.uuid4(), tenant_id=t1.id, project_id=proj.id,
        title="TASK-123 Implement OAuth", status="In Progress", priority="High",
    )
    db_session.add(task)
    db_session.commit()

    # Configure inbound GitHub webhook
    r_cfg = wh_client.post(
        f"/api/v1/webhooks/projects/{proj.id}/inbound",
        json={"provider": "github", "target_status": "Completed", "secret": "gh_secret_123456"},
        headers=h1,
    )
    assert r_cfg.status_code == 201, r_cfg.text

    payload = {
        "action": "closed",
        "pull_request": {
            "merged": True,
            "title": "Fix TASK-123 OAuth flow",
            "body": "Closes TASK-123",
            "html_url": "https://github.com/org/repo/pull/42",
        },
    }
    raw = json.dumps(payload).encode("utf-8")

    # Invalid signature -> 403
    assert wh_client.post(
        f"/api/v1/webhooks/inbound/github/{proj.id}",
        content=raw,
        headers={"Content-Type": "application/json", "X-GitHub-Event": "pull_request", "X-Hub-Signature-256": "sha256=bad"},
    ).status_code == 403

    # Valid signature -> moves TASK-123 to Completed & sets external_* fields
    good_sig = "sha256=" + hmac.new(b"gh_secret_123456", raw, hashlib.sha256).hexdigest()
    r_ok = wh_client.post(
        f"/api/v1/webhooks/inbound/github/{proj.id}",
        content=raw,
        headers={"Content-Type": "application/json", "X-GitHub-Event": "pull_request", "X-Hub-Signature-256": good_sig},
    )
    assert r_ok.status_code == 200, r_ok.text
    assert r_ok.json()["task_updated"] is True
    db_session.refresh(task)
    assert task.status == "Completed"
    assert task.external_system == "github"
    assert task.external_id == "TASK-123"
    assert task.external_url == "https://github.com/org/repo/pull/42"
