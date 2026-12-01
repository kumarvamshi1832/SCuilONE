"""Phases 1-6 hardening: lead first_contacted_at and index.

Revision ID: p9h5e2j6f872
Revises: n8g4d1h5e761
Create Date: 2026-11-27 10:15:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "p9h5e2j6f872"
down_revision = "n8g4d1h5e761"
branch_labels = None
depends_on = None


def _has_column(conn, table_name: str, col_name: str) -> bool:
    insp = inspect(conn)
    if not insp.has_table(table_name):
        return False
    return any(c["name"] == col_name for c in insp.get_columns(table_name))


def _has_index(conn, table_name: str, index_name: str) -> bool:
    insp = inspect(conn)
    if not insp.has_table(table_name):
        return False
    return any(idx["name"] == index_name for idx in insp.get_indexes(table_name))


def upgrade() -> None:
    conn = op.get_bind()
    if not _has_column(conn, "leads", "first_contacted_at"):
        op.add_column(
            "leads",
            sa.Column("first_contacted_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has_index(conn, "leads", "ix_leads_tenant_first_contacted"):
        op.create_index(
            "ix_leads_tenant_first_contacted",
            "leads",
            ["tenant_id", "first_contacted_at"],
            unique=False,
        )


def downgrade() -> None:
    conn = op.get_bind()
    if _has_index(conn, "leads", "ix_leads_tenant_first_contacted"):
        op.drop_index("ix_leads_tenant_first_contacted", table_name="leads")
    if _has_column(conn, "leads", "first_contacted_at"):
        op.drop_column("leads", "first_contacted_at")
