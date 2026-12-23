"""Create ins_grievances table for cross-vertical Grievance & Customer Appeals.

Revision ID: a1f001000015
Revises: a1f001000014
Create Date: 2026-12-23
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a1f001000015"
down_revision = "a1f001000014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ins_grievances",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("complaint_number", sa.String(length=60), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("vertical", sa.String(length=30), nullable=False, server_default="general"),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False, server_default="walk_in"),
        sa.Column("documents", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("assigned_officer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("escalation_level", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("escalation_reason", sa.Text(), nullable=True),
        sa.Column("target_resolution_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="submitted"),
        sa.Column("resolution_notes", sa.Text(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint(
            "vertical IN ('health', 'term_life', 'personal_accident', 'motor', 'travel', 'general')",
            name="ck_ins_grievances_vertical",
        ),
        sa.CheckConstraint(
            "category IN ("
            "'policy_issuance_delay', 'premium_dispute', 'payment_dispute', "
            "'claim_rejection', 'claim_settlement_delay', 'incorrect_policy_details', "
            "'agent_misconduct', 'customer_service', 'refund_delay', 'other'"
            ")",
            name="ck_ins_grievances_category",
        ),
        sa.CheckConstraint(
            "source IN ('walk_in', 'portal', 'email', 'phone')",
            name="ck_ins_grievances_source",
        ),
        sa.CheckConstraint(
            "status IN ("
            "'submitted', 'acknowledged', 'assigned', 'under_review', "
            "'information_requested', 'resolved', 'rejected', 'escalated', 'closed'"
            ")",
            name="ck_ins_grievances_status",
        ),
        sa.CheckConstraint("escalation_level >= 0", name="ck_ins_grievances_escalation_level"),
    )
    op.create_index("ix_ins_grievances_tenant_id", "ins_grievances", ["tenant_id"])
    op.create_index("ix_ins_grievances_customer_id", "ins_grievances", ["customer_id"])
    op.create_index("ix_ins_grievances_tenant_status", "ins_grievances", ["tenant_id", "status"])
    op.create_index("ix_ins_grievances_tenant_vertical", "ins_grievances", ["tenant_id", "vertical"])
    op.create_index("ix_ins_grievances_tenant_customer", "ins_grievances", ["tenant_id", "customer_id"])
    op.create_index(
        "uq_ins_grievances_tenant_number_active",
        "ins_grievances",
        ["tenant_id", "complaint_number"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_ins_grievances_tenant_number_active", table_name="ins_grievances")
    op.drop_index("ix_ins_grievances_tenant_customer", table_name="ins_grievances")
    op.drop_index("ix_ins_grievances_tenant_vertical", table_name="ins_grievances")
    op.drop_index("ix_ins_grievances_tenant_status", table_name="ins_grievances")
    op.drop_index("ix_ins_grievances_customer_id", table_name="ins_grievances")
    op.drop_index("ix_ins_grievances_tenant_id", table_name="ins_grievances")
    op.drop_table("ins_grievances")
