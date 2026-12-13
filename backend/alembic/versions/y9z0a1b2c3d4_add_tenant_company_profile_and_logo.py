"""add tenant company profile fields and logo_url

Revision ID: y9z0a1b2c3d4
Revises: x8y9z0a1b2c3
Create Date: 2026-12-11 16:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'y9z0a1b2c3d4'
down_revision: Union[str, Sequence[str], None] = 'x8y9z0a1b2c3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {col["name"] for col in inspector.get_columns("tenants")}

    columns = [
        ("logo_url", sa.Text()),
        ("city", sa.String(length=100)),
        ("state", sa.String(length=100)),
        ("country", sa.String(length=100)),
        ("address", sa.String(length=500)),
    ]
    for name, col_type in columns:
        if name not in existing:
            op.add_column("tenants", sa.Column(name, col_type, nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {col["name"] for col in inspector.get_columns("tenants")}

    for name in ("address", "country", "state", "city", "logo_url"):
        if name in existing:
            op.drop_column("tenants", name)
