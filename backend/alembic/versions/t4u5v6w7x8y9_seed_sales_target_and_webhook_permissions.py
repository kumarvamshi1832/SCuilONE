"""Seed sales_target.manage and webhook.manage permissions for Phase 6 and Phase 7.

Revision ID: t4u5v6w7x8y9
Revises: s3t4u5v6w7x8
Create Date: 2026-12-03 12:35:00.000000
"""

from __future__ import annotations

import uuid
from alembic import op
import sqlalchemy as sa

from app.core.timeutils import utcnow_naive

revision = "t4u5v6w7x8y9"
down_revision = "s3t4u5v6w7x8"
branch_labels = None
depends_on = None

NEW_PERMISSIONS = [
    ("sales_target.manage", "Manage sales targets and view team forecast"),
    ("webhook.manage", "Manage outgoing and inbound webhooks"),
]

ROLE_GRANTS = {
    "Tenant Owner": ["sales_target.manage", "webhook.manage"],
    "Tenant Admin": ["sales_target.manage", "webhook.manage"],
    "Manager": ["sales_target.manage"],
}


def upgrade() -> None:
    conn = op.get_bind()
    now = utcnow_naive()

    perm_ids: dict[str, uuid.UUID] = {}
    for name, desc in NEW_PERMISSIONS:
        row = conn.execute(
            sa.text("SELECT id FROM permissions WHERE name = :name"),
            {"name": name},
        ).fetchone()
        if row:
            perm_ids[name] = row[0]
        else:
            pid = uuid.uuid4()
            conn.execute(
                sa.text(
                    "INSERT INTO permissions (id, name, description, created_at, updated_at) "
                    "VALUES (:id, :name, :desc, :now, :now)"
                ),
                {"id": pid, "name": name, "desc": desc, "now": now},
            )
            perm_ids[name] = pid

    for role_name, perm_names in ROLE_GRANTS.items():
        role_row = conn.execute(
            sa.text("SELECT id FROM roles WHERE name = :name"),
            {"name": role_name},
        ).fetchone()
        if not role_row:
            continue
        role_id = role_row[0]
        for pname in perm_names:
            pid = perm_ids[pname]
            exists = conn.execute(
                sa.text(
                    "SELECT 1 FROM role_permissions WHERE role_id = :rid AND permission_id = :pid"
                ),
                {"rid": role_id, "pid": pid},
            ).fetchone()
            if not exists:
                conn.execute(
                    sa.text(
                        "INSERT INTO role_permissions (role_id, permission_id) "
                        "VALUES (:rid, :pid)"
                    ),
                    {"rid": role_id, "pid": pid},
                )


def downgrade() -> None:
    conn = op.get_bind()
    for name, _ in NEW_PERMISSIONS:
        row = conn.execute(
            sa.text("SELECT id FROM permissions WHERE name = :name"),
            {"name": name},
        ).fetchone()
        if row:
            conn.execute(
                sa.text("DELETE FROM role_permissions WHERE permission_id = :pid"),
                {"pid": row[0]},
            )
            conn.execute(
                sa.text("DELETE FROM permissions WHERE id = :pid"),
                {"pid": row[0]},
            )
