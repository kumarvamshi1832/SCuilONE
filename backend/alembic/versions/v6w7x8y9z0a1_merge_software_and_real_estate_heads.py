"""Merge Software time tracking and Real Estate migration heads.

Revision ID: v6w7x8y9z0a1
Revises: c3f1a8e5b7d2, u5v6w7x8y9z0
Create Date: 2026-12-07

Merge revision only; it makes no schema change of its own.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "v6w7x8y9z0a1"
down_revision: Union[str, Sequence[str], None] = (
    "c3f1a8e5b7d2",
    "u5v6w7x8y9z0",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
