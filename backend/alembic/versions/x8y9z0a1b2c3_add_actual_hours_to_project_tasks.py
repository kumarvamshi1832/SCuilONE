"""add actual_hours to software project tasks

Revision ID: x8y9z0a1b2c3
Revises: w7x8y9z0a1b2
Create Date: 2026-12-09 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'x8y9z0a1b2c3'
down_revision: Union[str, Sequence[str], None] = 'w7x8y9z0a1b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'software_project_tasks',
        sa.Column('actual_hours', sa.Numeric(8, 2), nullable=False, server_default='0.00'),
    )


def downgrade() -> None:
    op.drop_column('software_project_tasks', 'actual_hours')
