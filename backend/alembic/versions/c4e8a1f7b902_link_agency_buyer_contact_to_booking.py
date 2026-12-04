"""link the agency buyer's contact to the booking and keep the buyer's alternate phone and address

Revision ID: c4e8a1f7b902
Revises: bd0517853293
Create Date: 2026-12-03 10:00:00.000000

- bookings.contact_id: the tenant Contact the booking belongs to. One contact can hold many bookings.
- agency_sale_booking_requests.customer_alt_phone / customer_address: the buyer details the agency
  sends with a booking request, next to the existing name/email/phone snapshot.

Existing agency bookings are linked to the contact that was already created for them
(contacts.custom_fields ->> 'booking_id'), inside the same tenant only. No other data changes.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c4e8a1f7b902"
down_revision: Union[str, Sequence[str], None] = "bd0517853293"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "agency_sale_booking_requests",
        sa.Column("customer_alt_phone", sa.String(length=30), nullable=True),
    )
    op.add_column(
        "agency_sale_booking_requests",
        sa.Column("customer_address", sa.Text(), nullable=True),
    )

    op.add_column(
        "bookings",
        sa.Column("contact_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_bookings_contact_id_contacts",
        "bookings",
        "contacts",
        ["contact_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_bookings_tenant_contact", "bookings", ["tenant_id", "contact_id"])

    # Link agency bookings to the contact already created for them on confirmation.
    op.execute(
        """
        UPDATE bookings AS b
        SET contact_id = c.id
        FROM contacts AS c
        WHERE b.contact_id IS NULL
          AND b.source_agency_id IS NOT NULL
          AND c.tenant_id = b.tenant_id
          AND c.custom_fields IS NOT NULL
          AND (c.custom_fields ->> 'booking_id') = b.id::text
        """
    )


def downgrade() -> None:
    op.drop_index("ix_bookings_tenant_contact", table_name="bookings")
    op.drop_constraint("fk_bookings_contact_id_contacts", "bookings", type_="foreignkey")
    op.drop_column("bookings", "contact_id")
    op.drop_column("agency_sale_booking_requests", "customer_address")
    op.drop_column("agency_sale_booking_requests", "customer_alt_phone")
