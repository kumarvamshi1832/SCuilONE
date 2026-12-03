"""Idempotent, tenant-configurable Software CRM workflow automation helpers (Phase 3)."""
from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.deal import Deal
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.software_contract import SoftwareContract
from app.models.software_crm_lifecycle import SoftwareProjectPhase
from app.models.software_estimate import SoftwareEstimate
from app.models.software_project import SoftwareProject
from app.core.timeutils import utcnow_naive

logger = logging.getLogger("scuilone.software_automation")


def _tenant_sw_config(db: Session, tenant_id: UUID) -> dict:
    """Safely load tenant software settings from TenantIndustryConfig.overrides.

    Supports both overrides["settings"][key] and top-level overrides[key] as fallback.
    Never raises on missing or malformed config.
    """
    try:
        row = db.query(TenantIndustryConfig).filter(TenantIndustryConfig.tenant_id == tenant_id).first()
        if not row or not isinstance(row.overrides, dict):
            return {}
        merged = dict(row.overrides)
        nested = row.overrides.get("settings")
        if isinstance(nested, dict):
            merged.update(nested)
        return merged
    except Exception:
        logger.exception("Failed to read TenantIndustryConfig overrides for tenant %s", tenant_id)
        return {}


def on_software_estimate_accepted(
    db: Session,
    tenant_id: UUID,
    estimate: SoftwareEstimate,
    actor_user_id: UUID | None = None,
) -> SoftwareContract | None:
    """If tenant enables `auto_create_contract_on_estimate_accept`, idempotently create a Draft contract."""
    cfg = _tenant_sw_config(db, tenant_id)
    if not cfg.get("auto_create_contract_on_estimate_accept", False):
        return None

    existing = (
        db.query(SoftwareContract)
        .filter(
            SoftwareContract.tenant_id == tenant_id,
            SoftwareContract.software_estimate_id == estimate.id,
        )
        .first()
    )
    if existing:
        return existing

    contract = SoftwareContract(
        tenant_id=tenant_id,
        created_by=actor_user_id or estimate.created_by,
        software_estimate_id=estimate.id,
        deal_id=estimate.deal_id,
        lead_id=estimate.lead_id,
        account_id=estimate.account_id,
        contact_id=estimate.contact_id,
        assigned_to=estimate.assigned_to or actor_user_id,
        contract_number=f"CON-AUTO-{date.today():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}",
        title=f"Contract — {estimate.title}",
        description=estimate.description,
        currency=estimate.currency or "INR",
        billing_type=estimate.billing_type,
        hourly_rate=estimate.hourly_rate,
        retainer_amount=getattr(estimate, "retainer_amount", None),
        included_hours=getattr(estimate, "included_hours", None),
        overage_hourly_rate=getattr(estimate, "overage_hourly_rate", None),
        billing_cycle=getattr(estimate, "billing_cycle", None),
        unused_hours_policy=getattr(estimate, "unused_hours_policy", None),
        contract_value=estimate.total_amount,
        issue_date=date.today(),
        status="Draft",
        scope_of_work=estimate.description or estimate.title,
        deliverables="As specified in accepted estimate",
    )
    db.add(contract)
    db.flush()
    return contract


def on_software_contract_signed(
    db: Session,
    tenant_id: UUID,
    contract: SoftwareContract,
    actor_user_id: UUID | None = None,
) -> SoftwareProject | None:
    """When enabled via `auto_create_project_on_contract_sign`, idempotently create project, phase 1, ready milestone, and close Deal."""
    cfg = _tenant_sw_config(db, tenant_id)
    if not cfg.get("auto_create_project_on_contract_sign", False):
        return None

    # 1. Activate first Pending payment milestone if present
    if getattr(contract, "payment_milestones", None):
        first_ms = min(contract.payment_milestones, key=lambda m: m.sequence)
        if first_ms.status == "Pending":
            first_ms.status = "Ready"

    # 2. Move linked Deal to Closed Won idempotently
    if contract.deal_id:
        deal = db.query(Deal).filter(Deal.id == contract.deal_id, Deal.tenant_id == tenant_id).first()
        if deal and deal.stage != "Closed Won":
            deal.stage = "Closed Won"
            if getattr(deal, "closed_at", None) is None:
                deal.closed_at = utcnow_naive()

    # 3. Idempotent SoftwareProject creation (never duplicate)
    existing_proj = (
        db.query(SoftwareProject)
        .filter(
            SoftwareProject.tenant_id == tenant_id,
            SoftwareProject.software_contract_id == contract.id,
        )
        .with_for_update()
        .first()
    )
    if existing_proj:
        return existing_proj

    proj = SoftwareProject(
        tenant_id=tenant_id,
        created_by=actor_user_id or contract.created_by,
        software_contract_id=contract.id,
        deal_id=contract.deal_id,
        project_manager_id=contract.assigned_to or actor_user_id,
        project_number=f"PRJ-AUTO-{date.today():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}",
        name=contract.title,
        description=contract.description,
        scope_of_work=contract.scope_of_work,
        deliverables=contract.deliverables,
        status="Planned",
        priority="Medium",
        budget=Decimal(str(contract.contract_value or 0)),
        currency=contract.currency or "INR",
        start_date=contract.start_date or date.today(),
        target_end_date=contract.end_date or (date.today() + timedelta(days=90)),
    )
    db.add(proj)
    db.flush()

    # 4. Default Phase 1 (idempotent since project is newly created)
    db.add(
        SoftwareProjectPhase(
            tenant_id=tenant_id,
            project_id=proj.id,
            sequence=1,
            name="Phase 1 — Kickoff & Setup",
            planned_start_date=proj.start_date,
            planned_end_date=proj.target_end_date,
            status="Not Started",
            is_customer_visible=True,
            created_by=actor_user_id or contract.created_by,
        )
    )
    db.flush()
    return proj
