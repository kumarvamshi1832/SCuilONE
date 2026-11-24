"""Add the unique partial index that allows only one Draft rental agreement per property.

Revision ID: a9d3b7c1e5f4
Revises: f5c8a2d4e6b0
Create Date: 2026-11-22 00:05:00.000000

app/models/rental.py (commit 225d531) declares Index("uq_rental_agreements_one_draft_property", tenant_id, property_id, unique=True,
postgresql_where=status = 'Draft'), but no migration ever created it, so databases built from the migrations lacked it.

IF NOT EXISTS / IF EXISTS are used on purpose: this index existed in the models before any migration did, so a development database
that was built with Base.metadata.create_all() may already have it. If a database has two Draft agreements for one (tenant, property)
the creation fails; resolve those rows first (the check used while preparing this migration found none).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "a9d3b7c1e5f4"
down_revision: Union[str, Sequence[str], None] = "f5c8a2d4e6b0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "uq_rental_agreements_one_draft_property",
        "rental_agreements",
        ["tenant_id", "property_id"],
        unique=True,
        postgresql_where=sa.text("status = 'Draft'"),
        if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_index("uq_rental_agreements_one_draft_property", table_name="rental_agreements", if_exists=True)
