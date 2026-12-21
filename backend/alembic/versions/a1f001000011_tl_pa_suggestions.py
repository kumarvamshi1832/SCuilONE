"""Add tl_plan_suggestions and pa_plan_suggestions tables.

Revision ID: a1f001000011
Revises: a1f001000010
Create Date: 2026-12-21
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1f001000011"
down_revision = "a1f001000010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tl_plan_suggestions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requirement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tl_requirements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tl_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("quoted_base_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("quoted_gst_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("quoted_total_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("match_score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("match_reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("status", sa.String(20), nullable=False, server_default="suggested"),
        sa.Column("decline_reason", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("suggested_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("quoted_base_premium >= 0", name="ck_tl_plan_suggestions_base"),
        sa.CheckConstraint("quoted_gst_amount >= 0", name="ck_tl_plan_suggestions_gst"),
        sa.CheckConstraint("quoted_total_premium >= 0", name="ck_tl_plan_suggestions_total"),
        sa.CheckConstraint("match_score >= 0 AND match_score <= 100", name="ck_tl_plan_suggestions_score"),
        sa.CheckConstraint("status IN ('suggested', 'accepted', 'declined', 'expired')", name="ck_tl_plan_suggestions_status"),
    )
    op.create_index("ix_tl_plan_suggestions_tenant_id", "tl_plan_suggestions", ["tenant_id"])
    op.create_index("ix_tl_plan_suggestions_requirement_id", "tl_plan_suggestions", ["requirement_id"])
    op.create_index("ix_tl_plan_suggestions_plan_id", "tl_plan_suggestions", ["plan_id"])
    op.create_index("ix_tl_plan_suggestions_customer_id", "tl_plan_suggestions", ["customer_id"])
    op.create_index("ix_tl_plan_suggestions_deleted_at", "tl_plan_suggestions", ["deleted_at"])
    op.create_index("ix_tl_plan_suggestions_tenant_req", "tl_plan_suggestions", ["tenant_id", "requirement_id"])
    op.create_index("ix_tl_plan_suggestions_tenant_cust", "tl_plan_suggestions", ["tenant_id", "customer_id"])
    op.create_index("ix_tl_plan_suggestions_tenant_status", "tl_plan_suggestions", ["tenant_id", "status"])

    op.create_table(
        "pa_plan_suggestions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requirement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("pa_requirements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("pa_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("quoted_base_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("quoted_gst_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("quoted_total_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("match_score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("match_reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("status", sa.String(20), nullable=False, server_default="suggested"),
        sa.Column("decline_reason", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("suggested_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("quoted_base_premium >= 0", name="ck_pa_plan_suggestions_base"),
        sa.CheckConstraint("quoted_gst_amount >= 0", name="ck_pa_plan_suggestions_gst"),
        sa.CheckConstraint("quoted_total_premium >= 0", name="ck_pa_plan_suggestions_total"),
        sa.CheckConstraint("match_score >= 0 AND match_score <= 100", name="ck_pa_plan_suggestions_score"),
        sa.CheckConstraint("status IN ('suggested', 'accepted', 'declined', 'expired')", name="ck_pa_plan_suggestions_status"),
    )
    op.create_index("ix_pa_plan_suggestions_tenant_id", "pa_plan_suggestions", ["tenant_id"])
    op.create_index("ix_pa_plan_suggestions_requirement_id", "pa_plan_suggestions", ["requirement_id"])
    op.create_index("ix_pa_plan_suggestions_plan_id", "pa_plan_suggestions", ["plan_id"])
    op.create_index("ix_pa_plan_suggestions_customer_id", "pa_plan_suggestions", ["customer_id"])
    op.create_index("ix_pa_plan_suggestions_deleted_at", "pa_plan_suggestions", ["deleted_at"])
    op.create_index("ix_pa_plan_suggestions_tenant_req", "pa_plan_suggestions", ["tenant_id", "requirement_id"])
    op.create_index("ix_pa_plan_suggestions_tenant_cust", "pa_plan_suggestions", ["tenant_id", "customer_id"])
    op.create_index("ix_pa_plan_suggestions_tenant_status", "pa_plan_suggestions", ["tenant_id", "status"])


def downgrade() -> None:
    op.drop_table("pa_plan_suggestions")
    op.drop_table("tl_plan_suggestions")
