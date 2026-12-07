"""Merge the own-listing agency shortlist migration into the current head.

Revision ID: c3f1a8e5b7d2
Revises: f8e2c6a1b903, e1a7c4b9d320
Create Date: 2026-12-05

Merge revision only; it makes no schema change of its own.
"""
from typing import Sequence, Union

revision: str = "c3f1a8e5b7d2"
down_revision: Union[str, Sequence[str], None] = ("f8e2c6a1b903", "e1a7c4b9d320")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
