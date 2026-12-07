"""allow agency shortlists on a paid agency's own listings

Revision ID: e1a7c4b9d320
Revises: d5f9b2c8e013
Create Date: 2026-12-04 14:40:00.000000

A paid agency's own property is not reached through a partner connection, so
agency_shortlists.connection_id becomes nullable. Existing rows are left untouched.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "e1a7c4b9d320"
down_revision: Union[str, Sequence[str], None] = "d5f9b2c8e013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column("agency_shortlists", "connection_id", existing_type=postgresql.UUID(as_uuid=True), nullable=True)


def downgrade() -> None:
    own = op.get_bind().execute(sa.text("SELECT count(*) FROM agency_shortlists WHERE connection_id IS NULL")).scalar()
    if own:
        # Dropping a customer's shortlist is a decision for a person, not for a rollback script.
        raise RuntimeError(f"{own} own-listing shortlist(s) exist. Remove them before downgrading.")
    op.alter_column("agency_shortlists", "connection_id", existing_type=postgresql.UUID(as_uuid=True), nullable=False)
