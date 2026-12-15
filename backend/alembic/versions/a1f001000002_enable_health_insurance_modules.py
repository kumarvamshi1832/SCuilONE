"""enable health insurance modules for insurance_agencies

Revision ID: a1f001000002
Revises: a1f001000001
Create Date: 2026-12-14 13:00:00.000000

"""
from typing import Sequence, Union
import json

from alembic import op
import sqlalchemy as sa


revision: str = "a1f001000002"
down_revision: Union[str, Sequence[str], None] = "a1f001000001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INS_PACK_MODULES = ["catalog", "customers", "leads", "agency_channel"]
INS_ADDED_ONLY = ["catalog", "customers", "agency_channel"]


def _merge_unique(existing: list | None, to_add: list[str]) -> list[str]:
    result = [str(m) for m in (existing or []) if m]
    for key in to_add:
        if key not in result:
            result.append(key)
    return result


def upgrade() -> None:
    conn = op.get_bind()

    # 1. Merge into insurance_agencies IndustryPack default_config['enabled_modules']
    pack_row = conn.execute(
        sa.text("SELECT id, default_config FROM industry_packs WHERE pack_key = 'insurance_agencies'")
    ).mappings().first()
    if pack_row:
        cfg = dict(pack_row["default_config"] or {})
        cfg["enabled_modules"] = _merge_unique(cfg.get("enabled_modules"), INS_PACK_MODULES)
        conn.execute(
            sa.text("UPDATE industry_packs SET default_config = CAST(:cfg AS JSONB) WHERE id = :id"),
            {"id": pack_row["id"], "cfg": json.dumps(cfg)},
        )

        # 2. Merge into existing insurance_agencies tenant overrides that explicitly specify enabled_modules
        override_rows = conn.execute(
            sa.text(
                "SELECT id, overrides FROM tenant_industry_configs "
                "WHERE industry_pack_id = :pid AND overrides IS NOT NULL AND overrides ? 'enabled_modules'"
            ),
            {"pid": pack_row["id"]},
        ).mappings().all()
        for row in override_rows:
            ov = dict(row["overrides"] or {})
            if isinstance(ov.get("enabled_modules"), list):
                ov["enabled_modules"] = _merge_unique(ov["enabled_modules"], INS_PACK_MODULES)
                conn.execute(
                    sa.text("UPDATE tenant_industry_configs SET overrides = CAST(:ov AS JSONB) WHERE id = :id"),
                    {"id": row["id"], "ov": json.dumps(ov)},
                )

    # 3. Merge into subscription plans' enabled_modules_json
    plan_rows = conn.execute(
        sa.text("SELECT id, enabled_modules_json FROM platform_subscription_plans WHERE enabled_modules_json IS NOT NULL")
    ).mappings().all()
    for plan in plan_rows:
        mods = plan["enabled_modules_json"]
        if isinstance(mods, list):
            merged = _merge_unique(mods, INS_PACK_MODULES)
            conn.execute(
                sa.text("UPDATE platform_subscription_plans SET enabled_modules_json = CAST(:mods AS JSONB) WHERE id = :id"),
                {"id": plan["id"], "mods": json.dumps(merged)},
            )

    # 4. Merge into existing insurance tenants' active subscription applied_limits_json['enabled_modules']
    sub_rows = conn.execute(
        sa.text(
            "SELECT s.id, s.applied_limits_json "
            "FROM platform_tenant_subscriptions s "
            "JOIN tenants t ON t.id = s.tenant_id "
            "WHERE LOWER(REPLACE(COALESCE(t.industry, ''), ' ', '_')) LIKE '%insurance%' "
            "  AND s.applied_limits_json IS NOT NULL "
            "  AND s.applied_limits_json ? 'enabled_modules'"
        )
    ).mappings().all()
    for sub in sub_rows:
        limits = dict(sub["applied_limits_json"] or {})
        if isinstance(limits.get("enabled_modules"), list):
            limits["enabled_modules"] = _merge_unique(limits["enabled_modules"], INS_PACK_MODULES)
            conn.execute(
                sa.text("UPDATE platform_tenant_subscriptions SET applied_limits_json = CAST(:lim AS JSONB) WHERE id = :id"),
                {"id": sub["id"], "lim": json.dumps(limits)},
            )


def downgrade() -> None:
    conn = op.get_bind()

    def _strip_added(existing: list | None) -> list[str]:
        return [str(m) for m in (existing or []) if m not in INS_ADDED_ONLY]

    pack_row = conn.execute(
        sa.text("SELECT id, default_config FROM industry_packs WHERE pack_key = 'insurance_agencies'")
    ).mappings().first()
    if pack_row:
        cfg = dict(pack_row["default_config"] or {})
        if isinstance(cfg.get("enabled_modules"), list):
            cfg["enabled_modules"] = _strip_added(cfg["enabled_modules"])
            conn.execute(
                sa.text("UPDATE industry_packs SET default_config = CAST(:cfg AS JSONB) WHERE id = :id"),
                {"id": pack_row["id"], "cfg": json.dumps(cfg)},
            )

        override_rows = conn.execute(
            sa.text(
                "SELECT id, overrides FROM tenant_industry_configs "
                "WHERE industry_pack_id = :pid AND overrides IS NOT NULL AND overrides ? 'enabled_modules'"
            ),
            {"pid": pack_row["id"]},
        ).mappings().all()
        for row in override_rows:
            ov = dict(row["overrides"] or {})
            if isinstance(ov.get("enabled_modules"), list):
                ov["enabled_modules"] = _strip_added(ov["enabled_modules"])
                conn.execute(
                    sa.text("UPDATE tenant_industry_configs SET overrides = CAST(:ov AS JSONB) WHERE id = :id"),
                    {"id": row["id"], "ov": json.dumps(ov)},
                )

    plan_rows = conn.execute(
        sa.text("SELECT id, enabled_modules_json FROM platform_subscription_plans WHERE enabled_modules_json IS NOT NULL")
    ).mappings().all()
    for plan in plan_rows:
        mods = plan["enabled_modules_json"]
        if isinstance(mods, list):
            conn.execute(
                sa.text("UPDATE platform_subscription_plans SET enabled_modules_json = CAST(:mods AS JSONB) WHERE id = :id"),
                {"id": plan["id"], "mods": json.dumps(_strip_added(mods))},
            )

    sub_rows = conn.execute(
        sa.text(
            "SELECT s.id, s.applied_limits_json "
            "FROM platform_tenant_subscriptions s "
            "JOIN tenants t ON t.id = s.tenant_id "
            "WHERE LOWER(REPLACE(COALESCE(t.industry, ''), ' ', '_')) LIKE '%insurance%' "
            "  AND s.applied_limits_json IS NOT NULL "
            "  AND s.applied_limits_json ? 'enabled_modules'"
        )
    ).mappings().all()
    for sub in sub_rows:
        limits = dict(sub["applied_limits_json"] or {})
        if isinstance(limits.get("enabled_modules"), list):
            limits["enabled_modules"] = _strip_added(limits["enabled_modules"])
            conn.execute(
                sa.text("UPDATE platform_tenant_subscriptions SET applied_limits_json = CAST(:lim AS JSONB) WHERE id = :id"),
                {"id": sub["id"], "lim": json.dumps(limits)},
            )
