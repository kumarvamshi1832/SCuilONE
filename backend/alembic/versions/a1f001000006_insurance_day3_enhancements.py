"""Health Insurance Day 3 enhancements: top-up deductible, loading reason, terms acceptance, free-look refund.

Revision ID: a1f001000006
Revises: a1f001000005
Create Date: 2026-12-16
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "a1f001000006"
down_revision = "a1f001000005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ins_plans",
        sa.Column("deductible_amount", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
    )
    op.create_check_constraint("ck_ins_plans_deductible", "ins_plans", "deductible_amount >= 0")

    op.add_column("ins_proposals", sa.Column("loading_reason", sa.Text(), nullable=True))
    op.add_column(
        "ins_proposals",
        sa.Column("customer_acceptance_status", sa.String(length=20), nullable=False, server_default="pending"),
    )
    op.add_column("ins_proposals", sa.Column("customer_accepted_at", sa.DateTime(), nullable=True))
    op.create_check_constraint(
        "ck_ins_proposals_cust_accept",
        "ins_proposals",
        "customer_acceptance_status IN ('pending', 'accepted', 'declined')",
    )

    op.add_column(
        "ins_policies",
        sa.Column("deductible_amount", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
    )
    op.add_column(
        "ins_policies",
        sa.Column("refund_status", sa.String(length=20), nullable=False, server_default="not_applicable"),
    )
    op.add_column("ins_policies", sa.Column("refund_amount", sa.Numeric(14, 2), nullable=True))
    op.add_column("ins_policies", sa.Column("refund_mode", sa.String(length=40), nullable=True))
    op.add_column("ins_policies", sa.Column("refund_reference", sa.String(length=120), nullable=True))
    op.add_column("ins_policies", sa.Column("refunded_at", sa.DateTime(), nullable=True))
    op.create_check_constraint("ck_ins_policies_deductible", "ins_policies", "deductible_amount >= 0")
    op.create_check_constraint(
        "ck_ins_policies_refund_status",
        "ins_policies",
        "refund_status IN ('not_applicable', 'pending', 'processed')",
    )
    op.create_check_constraint(
        "ck_ins_policies_refund_amt",
        "ins_policies",
        "refund_amount IS NULL OR refund_amount >= 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_ins_policies_refund_amt", "ins_policies", type_="check")
    op.drop_constraint("ck_ins_policies_refund_status", "ins_policies", type_="check")
    op.drop_constraint("ck_ins_policies_deductible", "ins_policies", type_="check")
    op.drop_column("ins_policies", "refunded_at")
    op.drop_column("ins_policies", "refund_reference")
    op.drop_column("ins_policies", "refund_mode")
    op.drop_column("ins_policies", "refund_amount")
    op.drop_column("ins_policies", "refund_status")
    op.drop_column("ins_policies", "deductible_amount")

    op.drop_constraint("ck_ins_proposals_cust_accept", "ins_proposals", type_="check")
    op.drop_column("ins_proposals", "customer_accepted_at")
    op.drop_column("ins_proposals", "customer_acceptance_status")
    op.drop_column("ins_proposals", "loading_reason")

    op.drop_constraint("ck_ins_plans_deductible", "ins_plans", type_="check")
    op.drop_column("ins_plans", "deductible_amount")
