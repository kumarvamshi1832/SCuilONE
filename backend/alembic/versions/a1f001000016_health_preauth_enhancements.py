"""Create ins_preauth_enhancements table for Health cashless pre-auth enhancements.

Revision ID: a1f001000016
Revises: a1f001000015
Create Date: 2026-12-23
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a1f001000016"
down_revision = "a1f001000015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ins_preauth_enhancements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("previous_approved_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("additional_requested_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("medical_justification", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="submitted"),
        sa.Column("approved_additional_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("decided_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("previous_approved_amount >= 0", name="ck_ins_preauth_enh_prev_amt"),
        sa.CheckConstraint("additional_requested_amount > 0", name="ck_ins_preauth_enh_req_amt"),
        sa.CheckConstraint(
            "approved_additional_amount IS NULL OR approved_additional_amount >= 0",
            name="ck_ins_preauth_enh_appr_amt",
        ),
        sa.CheckConstraint(
            "status IN ('submitted', 'approved', 'partially_approved', 'rejected')",
            name="ck_ins_preauth_enh_status",
        ),
    )
    op.create_index("ix_ins_preauth_enh_tenant_id", "ins_preauth_enhancements", ["tenant_id"])
    op.create_index("ix_ins_preauth_enh_claim_id", "ins_preauth_enhancements", ["claim_id"])
    op.create_index("ix_ins_preauth_enh_tenant_claim", "ins_preauth_enhancements", ["tenant_id", "claim_id"])
    op.create_index("ix_ins_preauth_enh_tenant_status", "ins_preauth_enhancements", ["tenant_id", "status"])


def downgrade() -> None:
    op.drop_index("ix_ins_preauth_enh_tenant_status", table_name="ins_preauth_enhancements")
    op.drop_index("ix_ins_preauth_enh_tenant_claim", table_name="ins_preauth_enhancements")
    op.drop_index("ix_ins_preauth_enh_claim_id", table_name="ins_preauth_enhancements")
    op.drop_index("ix_ins_preauth_enh_tenant_id", table_name="ins_preauth_enhancements")
    op.drop_table("ins_preauth_enhancements")
