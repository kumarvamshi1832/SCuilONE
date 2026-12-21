"""Full Health-to-TL/PA parity: endorsements & commission ledger tables.

Revision ID: a1f001000012
Revises: a1f001000011
Create Date: 2026-12-21
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1f001000012"
down_revision = "a1f001000011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. tl_policy_endorsements
    op.create_table(
        "tl_policy_endorsements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("endorsement_number", sa.String(60), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tl_policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source", sa.String(20), nullable=False, server_default="staff"),
        sa.Column("endorsement_type", sa.String(30), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("status", sa.String(20), nullable=False, server_default="requested"),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("requested_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("decided_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("source IN ('staff', 'portal')", name="ck_tl_policy_endorsements_source"),
        sa.CheckConstraint("endorsement_type IN ('nominee_update', 'contact_update', 'occupation_change', 'other')", name="ck_tl_policy_endorsements_type"),
        sa.CheckConstraint("status IN ('requested', 'approved', 'rejected')", name="ck_tl_policy_endorsements_status"),
    )
    op.create_index("ix_tl_policy_endorsements_tenant_id", "tl_policy_endorsements", ["tenant_id"])
    op.create_index("ix_tl_policy_endorsements_policy_id", "tl_policy_endorsements", ["policy_id"])
    op.create_index("ix_tl_policy_endorsements_customer_id", "tl_policy_endorsements", ["customer_id"])
    op.create_index("ix_tl_policy_endorsements_deleted_at", "tl_policy_endorsements", ["deleted_at"])
    op.create_index("ix_tl_policy_endorsements_tenant_policy", "tl_policy_endorsements", ["tenant_id", "policy_id"])
    op.create_index("ix_tl_policy_endorsements_tenant_status", "tl_policy_endorsements", ["tenant_id", "status"])
    op.create_index(
        "uq_tl_policy_endorsements_tenant_number_active",
        "tl_policy_endorsements",
        ["tenant_id", "endorsement_number"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 2. pa_policy_endorsements
    op.create_table(
        "pa_policy_endorsements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("endorsement_number", sa.String(60), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("pa_policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source", sa.String(20), nullable=False, server_default="staff"),
        sa.Column("endorsement_type", sa.String(30), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("status", sa.String(20), nullable=False, server_default="requested"),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("requested_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("decided_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("source IN ('staff', 'portal')", name="ck_pa_policy_endorsements_source"),
        sa.CheckConstraint("endorsement_type IN ('nominee_update', 'contact_update', 'occupation_change', 'other')", name="ck_pa_policy_endorsements_type"),
        sa.CheckConstraint("status IN ('requested', 'approved', 'rejected')", name="ck_pa_policy_endorsements_status"),
    )
    op.create_index("ix_pa_policy_endorsements_tenant_id", "pa_policy_endorsements", ["tenant_id"])
    op.create_index("ix_pa_policy_endorsements_policy_id", "pa_policy_endorsements", ["policy_id"])
    op.create_index("ix_pa_policy_endorsements_customer_id", "pa_policy_endorsements", ["customer_id"])
    op.create_index("ix_pa_policy_endorsements_deleted_at", "pa_policy_endorsements", ["deleted_at"])
    op.create_index("ix_pa_policy_endorsements_tenant_policy", "pa_policy_endorsements", ["tenant_id", "policy_id"])
    op.create_index("ix_pa_policy_endorsements_tenant_status", "pa_policy_endorsements", ["tenant_id", "status"])
    op.create_index(
        "uq_pa_policy_endorsements_tenant_number_active",
        "pa_policy_endorsements",
        ["tenant_id", "endorsement_number"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 3. tl_commission_ledger
    op.create_table(
        "tl_commission_ledger",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tl_policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tl_policy_payments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("commission_rate_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("base_ex_gst_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("commission_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("payout_reference", sa.String(120), nullable=True),
        sa.Column("paid_at", sa.DateTime(), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("commission_rate_percent >= 0 AND commission_rate_percent <= 100", name="ck_tl_comm_ledger_rate"),
        sa.CheckConstraint("base_ex_gst_amount >= 0", name="ck_tl_comm_ledger_base"),
        sa.CheckConstraint("commission_amount >= 0", name="ck_tl_comm_ledger_amount"),
        sa.CheckConstraint("status IN ('pending', 'paid')", name="ck_tl_comm_ledger_status"),
    )
    op.create_index("ix_tl_comm_ledger_tenant_id", "tl_commission_ledger", ["tenant_id"])
    op.create_index("ix_tl_comm_ledger_policy_id", "tl_commission_ledger", ["policy_id"])
    op.create_index("ix_tl_comm_ledger_payment_id", "tl_commission_ledger", ["payment_id"])
    op.create_index("ix_tl_comm_ledger_agency_id", "tl_commission_ledger", ["agency_id"])
    op.create_index("ix_tl_comm_ledger_deleted_at", "tl_commission_ledger", ["deleted_at"])
    op.create_index("ix_tl_comm_ledger_tenant_policy", "tl_commission_ledger", ["tenant_id", "policy_id"])
    op.create_index("ix_tl_comm_ledger_tenant_status", "tl_commission_ledger", ["tenant_id", "status"])

    # 4. pa_commission_ledger
    op.create_table(
        "pa_commission_ledger",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("pa_policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("pa_policy_payments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("commission_rate_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("base_ex_gst_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("commission_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("payout_reference", sa.String(120), nullable=True),
        sa.Column("paid_at", sa.DateTime(), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("commission_rate_percent >= 0 AND commission_rate_percent <= 100", name="ck_pa_comm_ledger_rate"),
        sa.CheckConstraint("base_ex_gst_amount >= 0", name="ck_pa_comm_ledger_base"),
        sa.CheckConstraint("commission_amount >= 0", name="ck_pa_comm_ledger_amount"),
        sa.CheckConstraint("status IN ('pending', 'paid')", name="ck_pa_comm_ledger_status"),
    )
    op.create_index("ix_pa_comm_ledger_tenant_id", "pa_commission_ledger", ["tenant_id"])
    op.create_index("ix_pa_comm_ledger_policy_id", "pa_commission_ledger", ["policy_id"])
    op.create_index("ix_pa_comm_ledger_payment_id", "pa_commission_ledger", ["payment_id"])
    op.create_index("ix_pa_comm_ledger_agency_id", "pa_commission_ledger", ["agency_id"])
    op.create_index("ix_pa_comm_ledger_deleted_at", "pa_commission_ledger", ["deleted_at"])
    op.create_index("ix_pa_comm_ledger_tenant_policy", "pa_commission_ledger", ["tenant_id", "policy_id"])
    op.create_index("ix_pa_comm_ledger_tenant_status", "pa_commission_ledger", ["tenant_id", "status"])


def downgrade() -> None:
    op.drop_table("pa_commission_ledger")
    op.drop_table("tl_commission_ledger")
    op.drop_table("pa_policy_endorsements")
    op.drop_table("tl_policy_endorsements")
