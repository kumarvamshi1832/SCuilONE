"""add optional company location columns to tenants

Revision ID: d5f9b2c8e013
Revises: c4e8a1f7b902
Create Date: 2026-12-03 12:00:00.000000

Adds nullable city, state, country and address to tenants so the Company Details page can store them.
Existing rows are left untouched (all four stay NULL until a Tenant Owner / Tenant Admin fills them in).
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d5f9b2c8e013"
down_revision: Union[str, Sequence[str], None] = "c4e8a1f7b902"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("tenants", sa.Column("city", sa.String(length=100), nullable=True))
    op.add_column("tenants", sa.Column("state", sa.String(length=100), nullable=True))
    op.add_column("tenants", sa.Column("country", sa.String(length=100), nullable=True))
    op.add_column("tenants", sa.Column("address", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("tenants", "address")
    op.drop_column("tenants", "country")
    op.drop_column("tenants", "state")
    op.drop_column("tenants", "city")
