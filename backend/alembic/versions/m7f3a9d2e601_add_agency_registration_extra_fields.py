"""add gst, pan, country, website, and pin_code columns for agency registration

Revision ID: m7f3a9d2e601
Revises: 417a774b3d97
Create Date: 2026-11-26 17:02:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "m7f3a9d2e601"
down_revision: Union[str, Sequence[str], None] = "417a774b3d97"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("pending_registrations", sa.Column("gst_number", sa.String(length=40), nullable=True))
    op.add_column("pending_registrations", sa.Column("pan_number", sa.String(length=20), nullable=True))
    op.add_column("pending_registrations", sa.Column("country", sa.String(length=100), nullable=True))
    op.add_column("pending_registrations", sa.Column("website", sa.String(length=255), nullable=True))
    op.add_column("pending_registrations", sa.Column("pin_code", sa.String(length=20), nullable=True))

    op.add_column("real_estate_business_profiles", sa.Column("pin_code", sa.String(length=20), nullable=True))

    op.add_column("agencies", sa.Column("pan_number", sa.String(length=20), nullable=True))
    op.add_column("agencies", sa.Column("website", sa.String(length=255), nullable=True))
    op.add_column("agencies", sa.Column("pin_code", sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column("agencies", "pin_code")
    op.drop_column("agencies", "website")
    op.drop_column("agencies", "pan_number")

    op.drop_column("real_estate_business_profiles", "pin_code")

    op.drop_column("pending_registrations", "pin_code")
    op.drop_column("pending_registrations", "website")
    op.drop_column("pending_registrations", "country")
    op.drop_column("pending_registrations", "pan_number")
    op.drop_column("pending_registrations", "gst_number")
