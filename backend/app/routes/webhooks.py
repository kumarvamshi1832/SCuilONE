"""Phase 7: Outgoing Webhooks, Slack Integration, and Inbound GitHub/Jira Webhooks."""

from __future__ import annotations

import hmac
import re
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.dependencies import require_active_user
from app.core.permissions import require_permission
from app.core.rate_limiter import limiter
from app.core.timeutils import utcnow_naive
from app.database.connection import SessionLocal
from app.models.software_crm_lifecycle import SoftwareProjectTask
from app.models.software_growth_and_integrations import (
    ProjectInboundWebhook,
    WebhookDelivery,
    WebhookEndpoint,
)
from app.models.software_project import SoftwareProject
from app.services.audit_service import log_audit
from app.services.webhook_service import (
    SUPPORTED_WEBHOOK_EVENTS,
    decrypt_secret,
    encrypt_secret,
    enqueue_webhook_event,
    generate_webhook_secret,
    validate_webhook_url,
    verify_github_signature,
)

router = APIRouter(prefix="/api/v1/webhooks", tags=["Webhooks & Integrations"])
_TASK_KEY_RE = re.compile(r"\b([A-Z][A-Z0-9]{1,10}-\d+)\b")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class WebhookCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    channel_type: Literal["generic", "slack"] = "generic"
    url: str = Field(min_length=10, max_length=500)
    subscribed_events: list[str] = Field(min_length=1)

    @field_validator("subscribed_events")
    @classmethod
    def check_events(cls, v: list[str]) -> list[str]:
        bad = [e for e in v if e != "*" and e not in SUPPORTED_WEBHOOK_EVENTS]
        if bad:
            raise ValueError(f"Unsupported webhook events: {bad}")
        return sorted(set(v))


class ProjectInboundWebhookUpsertIn(BaseModel):
    provider: Literal["github", "jira"]
    target_status: Literal["Todo", "In Progress", "In Review", "Completed"] = "Completed"
    secret: str | None = Field(default=None, min_length=12, max_length=200)


def _endpoint_payload(ep: WebhookEndpoint, raw_secret: str | None = None) -> dict:
    data = {
        "id": str(ep.id),
        "tenant_id": str(ep.tenant_id),
        "name": ep.name,
        "channel_type": ep.channel_type,
        "url": ep.url,
        "subscribed_events": ep.subscribed_events,
        "is_active": ep.is_active,
        "created_at": ep.created_at.isoformat() if ep.created_at else None,
    }
    if raw_secret is not None:
        data["signing_secret"] = raw_secret
    return data


@router.post("/", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("webhook.manage"))])
@limiter.limit("20/minute")
def create_webhook_endpoint(
    request: Request,
    response: Response,
    payload: WebhookCreateIn,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    try:
        safe_url = validate_webhook_url(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    raw_secret = generate_webhook_secret()
    ep = WebhookEndpoint(
        tenant_id=tenant_id,
        name=payload.name.strip(),
        channel_type=payload.channel_type,
        url=safe_url,
        secret_encrypted=encrypt_secret(raw_secret),
        subscribed_events=payload.subscribed_events,
        is_active=True,
        created_by=user_id,
    )
    db.add(ep)
    db.flush()
    log_audit(db, tenant_id, user_id, "create", "webhook_endpoint", ep.id, f"Created {ep.channel_type} webhook '{ep.name}'")
    db.commit()
    db.refresh(ep)
    return _endpoint_payload(ep, raw_secret=raw_secret)


@router.get("/", dependencies=[Depends(require_permission("webhook.manage"))])
@limiter.limit("30/minute")
def list_webhook_endpoints(
    request: Request,
    response: Response,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    rows = db.query(WebhookEndpoint).filter(WebhookEndpoint.tenant_id == tenant_id).order_by(WebhookEndpoint.created_at.desc()).all()
    return {"items": [_endpoint_payload(r) for r in rows]}


@router.post("/{endpoint_id}/test", dependencies=[Depends(require_permission("webhook.manage"))])
@limiter.limit("10/minute")
def test_webhook_endpoint(
    request: Request,
    response: Response,
    endpoint_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    ep = db.query(WebhookEndpoint).filter(WebhookEndpoint.id == endpoint_id, WebhookEndpoint.tenant_id == tenant_id).first()
    if not ep:
        raise HTTPException(status_code=404, detail="Webhook endpoint not found.")
    event_name = ep.subscribed_events[0] if ep.subscribed_events and ep.subscribed_events[0] != "*" else "lead.created"
    deliveries = enqueue_webhook_event(db, tenant_id, event_name, {"test": True, "title": "SCuilONE Webhook Test"})
    db.commit()
    return {"queued": len(deliveries), "event_name": event_name}


@router.post("/{endpoint_id}/rotate-secret", dependencies=[Depends(require_permission("webhook.manage"))])
@limiter.limit("10/minute")
def rotate_webhook_secret(
    request: Request,
    response: Response,
    endpoint_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    ep = db.query(WebhookEndpoint).filter(WebhookEndpoint.id == endpoint_id, WebhookEndpoint.tenant_id == tenant_id).first()
    if not ep:
        raise HTTPException(status_code=404, detail="Webhook endpoint not found.")
    raw_secret = generate_webhook_secret()
    ep.secret_encrypted = encrypt_secret(raw_secret)
    ep.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "rotate_secret", "webhook_endpoint", ep.id, f"Rotated secret for webhook '{ep.name}'")
    db.commit()
    return _endpoint_payload(ep, raw_secret=raw_secret)


@router.post("/{endpoint_id}/disable", dependencies=[Depends(require_permission("webhook.manage"))])
@limiter.limit("20/minute")
def disable_webhook_endpoint(
    request: Request,
    response: Response,
    endpoint_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    ep = db.query(WebhookEndpoint).filter(WebhookEndpoint.id == endpoint_id, WebhookEndpoint.tenant_id == tenant_id).first()
    if not ep:
        raise HTTPException(status_code=404, detail="Webhook endpoint not found.")
    ep.is_active = False
    ep.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "disable", "webhook_endpoint", ep.id, f"Disabled webhook '{ep.name}'")
    db.commit()
    return _endpoint_payload(ep)


@router.get("/{endpoint_id}/deliveries", dependencies=[Depends(require_permission("webhook.manage"))])
@limiter.limit("30/minute")
def list_webhook_deliveries(
    request: Request,
    response: Response,
    endpoint_id: UUID,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    ep = db.query(WebhookEndpoint).filter(WebhookEndpoint.id == endpoint_id, WebhookEndpoint.tenant_id == tenant_id).first()
    if not ep:
        raise HTTPException(status_code=404, detail="Webhook endpoint not found.")
    rows = (
        db.query(WebhookDelivery)
        .filter(WebhookDelivery.tenant_id == tenant_id, WebhookDelivery.endpoint_id == ep.id)
        .order_by(WebhookDelivery.created_at.desc())
        .limit(100)
        .all()
    )
    return {
        "items": [
            {
                "id": str(d.id),
                "event_id": d.event_id,
                "event_name": d.event_name,
                "status": d.status,
                "attempts": d.attempts,
                "last_response_code": d.last_response_code,
                "last_error": d.last_error,
                "next_retry_at": d.next_retry_at.isoformat() if d.next_retry_at else None,
                "delivered_at": d.delivered_at.isoformat() if d.delivered_at else None,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in rows
        ]
    }


# =============================================================================
# INBOUND GITHUB & JIRA WEBHOOKS (Per-project secret, no OAuth)
# =============================================================================


@router.get("/inbound", dependencies=[Depends(require_permission("webhook.manage"))])
@limiter.limit("30/minute")
def list_project_inbound_webhooks(
    request: Request,
    response: Response,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    rows = (
        db.query(ProjectInboundWebhook, SoftwareProject)
        .outerjoin(
            SoftwareProject,
            (SoftwareProject.id == ProjectInboundWebhook.project_id)
            & (SoftwareProject.tenant_id == tenant_id),
        )
        .filter(ProjectInboundWebhook.tenant_id == tenant_id)
        .order_by(ProjectInboundWebhook.updated_at.desc())
        .all()
    )
    return {
        "items": [
            {
                "id": str(cfg.id),
                "project_id": str(cfg.project_id),
                "project_name": proj.name if proj else None,
                "project_number": getattr(proj, "project_number", None) if proj else None,
                "project_code": getattr(proj, "project_number", None) if proj else None,
                "provider": cfg.provider,
                "target_status": cfg.target_status,
                "is_active": cfg.is_active,
                "webhook_url": f"/api/v1/webhooks/inbound/{cfg.provider}/{cfg.project_id}",
                "created_at": cfg.created_at,
                "updated_at": cfg.updated_at,
            }
            for cfg, proj in rows
        ]
    }


@router.post(
    "/projects/{project_id}/inbound",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("webhook.manage"))],
)
@limiter.limit("20/minute")
def configure_project_inbound_webhook(
    request: Request,
    response: Response,
    project_id: UUID,
    payload: ProjectInboundWebhookUpsertIn,
    current_user: dict = Depends(require_active_user),
    db: Session = Depends(get_db),
):
    tenant_id = UUID(str(current_user["tenant_id"]))
    user_id = UUID(str(current_user["user_id"]))
    proj = db.query(SoftwareProject).filter(SoftwareProject.id == project_id, SoftwareProject.tenant_id == tenant_id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")

    raw_secret = payload.secret or generate_webhook_secret()
    cfg = (
        db.query(ProjectInboundWebhook)
        .filter(
            ProjectInboundWebhook.tenant_id == tenant_id,
            ProjectInboundWebhook.project_id == project_id,
            ProjectInboundWebhook.provider == payload.provider,
        )
        .first()
    )
    if cfg is None:
        cfg = ProjectInboundWebhook(
            tenant_id=tenant_id,
            project_id=project_id,
            provider=payload.provider,
            secret_encrypted=encrypt_secret(raw_secret),
            target_status=payload.target_status,
            is_active=True,
            created_by=user_id,
        )
        db.add(cfg)
    else:
        cfg.secret_encrypted = encrypt_secret(raw_secret)
        cfg.target_status = payload.target_status
        cfg.is_active = True
        cfg.updated_at = utcnow_naive()
    db.commit()
    return {
        "id": str(cfg.id),
        "project_id": str(project_id),
        "provider": cfg.provider,
        "target_status": cfg.target_status,
        "webhook_url": f"/api/v1/webhooks/inbound/{cfg.provider}/{project_id}",
        "secret": raw_secret,
    }


def _find_matching_task(db: Session, tenant_id: UUID, project_id: UUID, keys: list[str]) -> SoftwareProjectTask | None:
    if not keys:
        return None
    tasks = (
        db.query(SoftwareProjectTask)
        .filter(SoftwareProjectTask.tenant_id == tenant_id, SoftwareProjectTask.project_id == project_id)
        .all()
    )
    key_set = {k.upper() for k in keys}
    for t in tasks:
        if t.external_id and t.external_id.upper() in key_set:
            return t
        for k in key_set:
            if k in (t.title or "").upper():
                return t
    return None


@router.post("/inbound/github/{project_id}")
@limiter.limit("60/minute")
async def receive_github_webhook(
    request: Request,
    response: Response,
    project_id: UUID,
    x_hub_signature_256: str | None = Header(default=None),
    x_github_event: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    cfg = (
        db.query(ProjectInboundWebhook)
        .filter(
            ProjectInboundWebhook.project_id == project_id,
            ProjectInboundWebhook.provider == "github",
            ProjectInboundWebhook.is_active.is_(True),
        )
        .first()
    )
    if not cfg:
        raise HTTPException(status_code=401, detail="Unknown or inactive GitHub webhook.")

    raw_body = await request.body()
    secret = decrypt_secret(cfg.secret_encrypted)
    if not verify_github_signature(secret, raw_body, x_hub_signature_256):
        raise HTTPException(status_code=403, detail="Invalid GitHub webhook signature.")

    data = await request.json()
    texts: list[str] = []
    ext_url: str | None = None
    event = (x_github_event or "").lower()

    if event == "pull_request":
        pr = data.get("pull_request") or {}
        if data.get("action") == "closed" and pr.get("merged") is True:
            texts.append(pr.get("title") or "")
            texts.append(pr.get("body") or "")
            ext_url = pr.get("html_url")
    elif event == "push":
        for commit in data.get("commits") or []:
            texts.append(commit.get("message") or "")
            ext_url = ext_url or commit.get("url")

    keys: list[str] = []
    for txt in texts:
        keys.extend(_TASK_KEY_RE.findall(txt or ""))

    task = _find_matching_task(db, cfg.tenant_id, project_id, keys)
    if not task:
        return {"processed": True, "task_updated": False, "matched_keys": keys}

    task.status = cfg.target_status
    task.external_system = "github"
    task.external_id = task.external_id or (keys[0] if keys else None)
    if ext_url:
        task.external_url = ext_url
    if cfg.target_status == "Completed":
        task.completed_at = utcnow_naive()
    db.commit()
    return {
        "processed": True,
        "task_updated": True,
        "task_id": str(task.id),
        "new_status": task.status,
        "external_id": task.external_id,
    }


@router.post("/inbound/jira/{project_id}")
@limiter.limit("60/minute")
async def receive_jira_webhook(
    request: Request,
    response: Response,
    project_id: UUID,
    x_scuilone_jira_secret: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    cfg = (
        db.query(ProjectInboundWebhook)
        .filter(
            ProjectInboundWebhook.project_id == project_id,
            ProjectInboundWebhook.provider == "jira",
            ProjectInboundWebhook.is_active.is_(True),
        )
        .first()
    )
    if not cfg:
        raise HTTPException(status_code=401, detail="Unknown or inactive Jira webhook.")

    secret = decrypt_secret(cfg.secret_encrypted)
    if not x_scuilone_jira_secret or not hmac.compare_digest(secret, x_scuilone_jira_secret):
        raise HTTPException(status_code=403, detail="Invalid Jira webhook secret.")

    data = await request.json()
    issue = data.get("issue") or {}
    issue_key = issue.get("key")
    fields = issue.get("fields") or {}
    jira_status = ((fields.get("status") or {}).get("name") or "").strip().lower()
    issue_url = issue.get("self")

    task = _find_matching_task(db, cfg.tenant_id, project_id, [issue_key] if issue_key else [])
    if not task:
        return {"processed": True, "task_updated": False, "issue_key": issue_key}

    status_map = {
        "to do": "Todo",
        "in progress": "In Progress",
        "in review": "In Review",
        "done": "Completed",
        "closed": "Completed",
    }
    task.status = status_map.get(jira_status, cfg.target_status)
    task.external_system = "jira"
    task.external_id = issue_key
    if issue_url:
        task.external_url = issue_url
    if task.status == "Completed":
        task.completed_at = utcnow_naive()
    db.commit()
    return {
        "processed": True,
        "task_updated": True,
        "task_id": str(task.id),
        "new_status": task.status,
        "external_id": task.external_id,
    }
