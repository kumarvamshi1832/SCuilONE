"""Insurance parity & payments: proposal reasons, tl/pa policy payments, tl/pa requirements.

Revision ID: a1f001000010
Revises: a1f001000009
Create Date: 2026-12-21
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1f001000010"
down_revision = "a1f001000009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Nullable rejection_reason / decline_reason on proposals
    op.add_column("ins_proposals", sa.Column("decline_reason", sa.Text(), nullable=True))
    op.add_column("tl_proposals", sa.Column("rejection_reason", sa.Text(), nullable=True))
    op.add_column("tl_proposals", sa.Column("decline_reason", sa.Text(), nullable=True))
    op.add_column("pa_proposals", sa.Column("rejection_reason", sa.Text(), nullable=True))
    op.add_column("pa_proposals", sa.Column("decline_reason", sa.Text(), nullable=True))

    # Align pa_policies.payment_status CHECK with tl_policies/ins_policies ('under_verification')
    op.drop_constraint("ck_pa_policies_payment_status", "pa_policies", type_="check")
    op.create_check_constraint(
        "ck_pa_policies_payment_status",
        "pa_policies",
        "payment_status IN ('pending', 'under_verification', 'verified', 'rejected')",
    )

    # 2. tl_policy_payments
    op.create_table(
        "tl_policy_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tl_policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(10), nullable=False, server_default="INR"),
        sa.Column("payment_mode", sa.String(20), nullable=False),
        sa.Column("transaction_reference", sa.String(120), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("receipt_url", sa.Text(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="under_verification"),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("recorded_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("verified_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("verified_at", sa.DateTime(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("amount > 0", name="ck_tl_policy_payments_amount"),
        sa.CheckConstraint("payment_mode IN ('upi', 'neft', 'rtgs', 'card', 'cash', 'cheque', 'online')", name="ck_tl_policy_payments_mode"),
        sa.CheckConstraint("status IN ('under_verification', 'verified', 'rejected')", name="ck_tl_policy_payments_status"),
    )
    op.create_index("ix_tl_policy_payments_tenant_id", "tl_policy_payments", ["tenant_id"])
    op.create_index("ix_tl_policy_payments_policy_id", "tl_policy_payments", ["policy_id"])
    op.create_index("ix_tl_policy_payments_deleted_at", "tl_policy_payments", ["deleted_at"])
    op.create_index("ix_tl_policy_payments_tenant_policy", "tl_policy_payments", ["tenant_id", "policy_id"])
    op.create_index("ix_tl_policy_payments_tenant_status", "tl_policy_payments", ["tenant_id", "status"])

    # 3. pa_policy_payments
    op.create_table(
        "pa_policy_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("pa_policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(10), nullable=False, server_default="INR"),
        sa.Column("payment_mode", sa.String(20), nullable=False),
        sa.Column("transaction_reference", sa.String(120), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("receipt_url", sa.Text(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="under_verification"),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("recorded_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("verified_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("verified_at", sa.DateTime(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("amount > 0", name="ck_pa_policy_payments_amount"),
        sa.CheckConstraint("payment_mode IN ('upi', 'neft', 'rtgs', 'card', 'cash', 'cheque', 'online')", name="ck_pa_policy_payments_mode"),
        sa.CheckConstraint("status IN ('under_verification', 'verified', 'rejected')", name="ck_pa_policy_payments_status"),
    )
    op.create_index("ix_pa_policy_payments_tenant_id", "pa_policy_payments", ["tenant_id"])
    op.create_index("ix_pa_policy_payments_policy_id", "pa_policy_payments", ["policy_id"])
    op.create_index("ix_pa_policy_payments_deleted_at", "pa_policy_payments", ["deleted_at"])
    op.create_index("ix_pa_policy_payments_tenant_policy", "pa_policy_payments", ["tenant_id", "policy_id"])
    op.create_index("ix_pa_policy_payments_tenant_status", "pa_policy_payments", ["tenant_id", "status"])

    # 4. tl_requirements
    op.create_table(
        "tl_requirements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requirement_number", sa.String(60), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source", sa.String(20), nullable=False, server_default="walk_in"),
        sa.Column("requested_cover_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("term_years", sa.Integer(), nullable=True),
        sa.Column("is_smoker", sa.Boolean(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="new"),
        sa.Column("linked_proposal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tl_proposals.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("source IN ('walk_in', 'portal')", name="ck_tl_requirements_source"),
        sa.CheckConstraint("requested_cover_amount > 0", name="ck_tl_requirements_cover"),
        sa.CheckConstraint("term_years IS NULL OR term_years >= 1", name="ck_tl_requirements_term"),
        sa.CheckConstraint("status IN ('new', 'quoted', 'converted', 'closed')", name="ck_tl_requirements_status"),
    )
    op.create_index("ix_tl_requirements_tenant_id", "tl_requirements", ["tenant_id"])
    op.create_index("ix_tl_requirements_customer_id", "tl_requirements", ["customer_id"])
    op.create_index("ix_tl_requirements_deleted_at", "tl_requirements", ["deleted_at"])
    op.create_index("ix_tl_requirements_tenant_status", "tl_requirements", ["tenant_id", "status"])
    op.create_index(
        "uq_tl_requirements_tenant_number_active",
        "tl_requirements",
        ["tenant_id", "requirement_number"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 5. pa_requirements
    op.create_table(
        "pa_requirements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requirement_number", sa.String(60), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source", sa.String(20), nullable=False, server_default="walk_in"),
        sa.Column("requested_cover_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("occupation_class", sa.String(20), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="new"),
        sa.Column("linked_proposal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("pa_proposals.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("source IN ('walk_in', 'portal')", name="ck_pa_requirements_source"),
        sa.CheckConstraint("requested_cover_amount > 0", name="ck_pa_requirements_cover"),
        sa.CheckConstraint("occupation_class IS NULL OR occupation_class IN ('class_1', 'class_2', 'class_3', 'class_4')", name="ck_pa_requirements_occ_class"),
        sa.CheckConstraint("status IN ('new', 'quoted', 'converted', 'closed')", name="ck_pa_requirements_status"),
    )
    op.create_index("ix_pa_requirements_tenant_id", "pa_requirements", ["tenant_id"])
    op.create_index("ix_pa_requirements_customer_id", "pa_requirements", ["customer_id"])
    op.create_index("ix_pa_requirements_deleted_at", "pa_requirements", ["deleted_at"])
    op.create_index("ix_pa_requirements_tenant_status", "pa_requirements", ["tenant_id", "status"])
    op.create_index(
        "uq_pa_requirements_tenant_number_active",
        "pa_requirements",
        ["tenant_id", "requirement_number"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("pa_requirements")
    op.drop_table("tl_requirements")
    op.drop_table("pa_policy_payments")
    op.drop_table("tl_policy_payments")
    op.drop_column("pa_proposals", "decline_reason")
    op.drop_column("pa_proposals", "rejection_reason")
    op.drop_column("tl_proposals", "decline_reason")
    op.drop_column("tl_proposals", "rejection_reason")
    op.drop_column("ins_proposals", "decline_reason")
    op.drop_constraint("ck_pa_policies_payment_status", "pa_policies", type_="check")
    op.create_check_constraint(
        "ck_pa_policies_payment_status",
        "pa_policies",
        "payment_status IN ('pending', 'verified', 'rejected')",
    )
