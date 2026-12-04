"""Support unassigned booking token and site visit reference on agency sale requests.

Revision ID: n8a4b2c9f701
Revises: m7f3a9d2e601
Create Date: 2026-12-01 15:40:00
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "n8a4b2c9f701"
down_revision: Union[str, Sequence[str], None] = "m7f3a9d2e601"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "agency_sale_booking_requests",
        "booking_amount",
        existing_type=sa.Numeric(14, 2),
        nullable=True,
    )
    op.add_column(
        "agency_sale_booking_requests",
        sa.Column(
            "token_status",
            sa.String(length=30),
            nullable=False,
            server_default="Pending Assignment",
        ),
    )
    op.create_check_constraint(
        "ck_agency_sale_req_token_status",
        "agency_sale_booking_requests",
        "token_status IN ('Pending Assignment', 'Assigned', 'Cancelled')",
    )
    op.add_column(
        "agency_sale_booking_requests",
        sa.Column(
            "site_visit_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("site_visits.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "agency_sale_booking_requests",
        sa.Column(
            "token_assigned_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "agency_sale_booking_requests",
        sa.Column("token_assigned_at", sa.DateTime(), nullable=True),
    )
    op.create_index(
        "ix_agency_sale_req_site_visit",
        "agency_sale_booking_requests",
        ["site_visit_id"],
    )

    op.execute(
        """
        UPDATE agency_sale_booking_requests
        SET token_status = CASE
            WHEN status IN ('Approved', 'Confirmed') AND booking_amount IS NOT NULL THEN 'Assigned'
            WHEN status IN ('Rejected', 'Expired', 'Cancelled') THEN 'Cancelled'
            ELSE 'Pending Assignment'
        END,
        token_assigned_at = CASE
            WHEN status IN ('Approved', 'Confirmed') AND booking_amount IS NOT NULL
                THEN COALESCE(company_reviewed_at, updated_at)
            ELSE NULL
        END
        """
    )


def downgrade() -> None:
    op.drop_index("ix_agency_sale_req_site_visit", table_name="agency_sale_booking_requests")
    op.drop_column("agency_sale_booking_requests", "token_assigned_at")
    op.drop_column("agency_sale_booking_requests", "token_assigned_by")
    op.drop_column("agency_sale_booking_requests", "site_visit_id")
    op.drop_constraint("ck_agency_sale_req_token_status", "agency_sale_booking_requests", type_="check")
    op.drop_column("agency_sale_booking_requests", "token_status")
    op.execute("UPDATE agency_sale_booking_requests SET booking_amount = 0 WHERE booking_amount IS NULL")
    op.alter_column(
        "agency_sale_booking_requests",
        "booking_amount",
        existing_type=sa.Numeric(14, 2),
        nullable=False,
    )
