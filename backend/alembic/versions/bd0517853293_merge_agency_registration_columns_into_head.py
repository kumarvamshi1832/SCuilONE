"""merge the restored agency migration line into the current head

Revision ID: bd0517853293
Revises: 7b84fee8fb26, m7f3a9d2e601
Create Date: 2026-12-02 00:00:00.000000

Joins the line that starts at 417a774b3d97 and runs through the restored revision(s) with the current head. Changes no schema.
"""
from __future__ import annotations

from typing import Sequence, Union


# revision identifiers, used by Alembic.
revision: str = "bd0517853293"
down_revision: Union[str, Sequence[str], None] = ("7b84fee8fb26", "m7f3a9d2e601")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass