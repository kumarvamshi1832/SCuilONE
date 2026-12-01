"""Add image, file attachment, and location sharing columns to customer_chat_messages.

Revision ID: m7f3c9h4d650
Revises: k6e2b8g3c549
Create Date: 2026-11-25
"""

from alembic import op
import sqlalchemy as sa


revision = "m7f3c9h4d650"
down_revision = "k6e2b8g3c549"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "customer_chat_messages",
        sa.Column("message_type", sa.String(length=20), nullable=False, server_default="text"),
    )
    op.add_column(
        "customer_chat_messages",
        sa.Column("attachment_url", sa.Text(), nullable=True),
    )
    op.add_column(
        "customer_chat_messages",
        sa.Column("attachment_public_id", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "customer_chat_messages",
        sa.Column("attachment_name", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "customer_chat_messages",
        sa.Column("attachment_mime", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "customer_chat_messages",
        sa.Column("attachment_size", sa.Integer(), nullable=True),
    )
    op.add_column(
        "customer_chat_messages",
        sa.Column("latitude", sa.Numeric(9, 6), nullable=True),
    )
    op.add_column(
        "customer_chat_messages",
        sa.Column("longitude", sa.Numeric(9, 6), nullable=True),
    )
    op.add_column(
        "customer_chat_messages",
        sa.Column("location_label", sa.String(length=255), nullable=True),
    )

    op.drop_constraint(
        "ck_customer_chat_message_content_nonempty",
        "customer_chat_messages",
        type_="check",
    )
    op.create_check_constraint(
        "ck_customer_chat_message_type",
        "customer_chat_messages",
        "message_type IN ('text', 'image', 'file', 'location')",
    )
    op.create_check_constraint(
        "ck_customer_chat_message_content_nonempty",
        "customer_chat_messages",
        "message_type <> 'text' OR length(trim(content)) > 0",
    )
    op.create_check_constraint(
        "ck_customer_chat_message_coordinates",
        "customer_chat_messages",
        "(latitude IS NULL AND longitude IS NULL) OR (latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_customer_chat_message_coordinates", "customer_chat_messages", type_="check")
    op.drop_constraint("ck_customer_chat_message_content_nonempty", "customer_chat_messages", type_="check")
    op.drop_constraint("ck_customer_chat_message_type", "customer_chat_messages", type_="check")

    op.execute("UPDATE customer_chat_messages SET content = '[attachment]' WHERE length(trim(content)) = 0")
    op.create_check_constraint(
        "ck_customer_chat_message_content_nonempty",
        "customer_chat_messages",
        "length(trim(content)) > 0",
    )

    op.drop_column("customer_chat_messages", "location_label")
    op.drop_column("customer_chat_messages", "longitude")
    op.drop_column("customer_chat_messages", "latitude")
    op.drop_column("customer_chat_messages", "attachment_size")
    op.drop_column("customer_chat_messages", "attachment_mime")
    op.drop_column("customer_chat_messages", "attachment_name")
    op.drop_column("customer_chat_messages", "attachment_public_id")
    op.drop_column("customer_chat_messages", "attachment_url")
    op.drop_column("customer_chat_messages", "message_type")
