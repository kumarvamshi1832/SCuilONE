"""Health Insurance Day 4 Phase 1: riders snapshot, renewals/NCB/grace fields, commission ledger, endorsements.

Revision ID: a1f001000007
Revises: a1f001000006
Create Date: 2026-12-17
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1f001000007"
down_revision = "a1f001000006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Proposals: selected_riders snapshot
    op.add_column(
        "ins_proposals",
        sa.Column(
            "selected_riders",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )

    # 2. Policies: selected_riders, renewal link, cumulative bonus, grace period end date, lapsed status
    op.add_column(
        "ins_policies",
        sa.Column(
            "selected_riders",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "ins_policies",
        sa.Column("renewal_of_policy_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_ins_policies_renewal_of",
        "ins_policies",
        "ins_policies",
        ["renewal_of_policy_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "ins_policies",
        sa.Column("cumulative_bonus_percent", sa.Numeric(5, 2), nullable=False, server_default="0.00"),
    )
    op.add_column(
        "ins_policies",
        sa.Column("grace_period_end_date", sa.Date(), nullable=True),
    )
    op.create_check_constraint(
        "ck_ins_policies_cb_pct",
        "ins_policies",
        "cumulative_bonus_percent >= 0 AND cumulative_bonus_percent <= 100",
    )
    op.drop_constraint("ck_ins_policies_status", "ins_policies", type_="check")
    op.create_check_constraint(
        "ck_ins_policies_status",
        "ins_policies",
        "status IN ('pending_payment', 'active', 'grace_period', 'lapsed', 'expired', 'cancelled')",
    )

    # 3. Commission Ledger
    op.create_table(
        "ins_commission_ledger",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "policy_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("ins_policies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "payment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("ins_policy_payments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "agency_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("agencies.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "agent_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "commission_rule_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("ins_agency_plan_commissions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("commission_type", sa.String(length=20), nullable=False, server_default="new"),
        sa.Column("premium_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("commission_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("commission_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("payout_mode", sa.String(length=40), nullable=True),
        sa.Column("payout_reference", sa.String(length=120), nullable=True),
        sa.Column("paid_at", sa.DateTime(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "approved_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("commission_type IN ('new', 'renewal')", name="ck_ins_comm_ledger_type"),
        sa.CheckConstraint("premium_amount >= 0", name="ck_ins_comm_ledger_prem"),
        sa.CheckConstraint("commission_percent >= 0 AND commission_percent <= 100", name="ck_ins_comm_ledger_pct"),
        sa.CheckConstraint("commission_amount >= 0", name="ck_ins_comm_ledger_amt"),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'paid', 'rejected')",
            name="ck_ins_comm_ledger_status",
        ),
    )
    op.create_index("ix_ins_commission_ledger_tenant_id", "ins_commission_ledger", ["tenant_id"])
    op.create_index("ix_ins_comm_ledger_tenant_status", "ins_commission_ledger", ["tenant_id", "status"])
    op.create_index("ix_ins_comm_ledger_tenant_agency", "ins_commission_ledger", ["tenant_id", "agency_id"])
    op.create_index("ix_ins_comm_ledger_tenant_policy", "ins_commission_ledger", ["tenant_id", "policy_id"])
    op.create_index(
        "uq_ins_comm_ledger_payment_active",
        "ins_commission_ledger",
        ["payment_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 4. Policy Endorsements
    op.create_table(
        "ins_policy_endorsements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "policy_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("ins_policies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("endorsement_number", sa.String(length=60), nullable=False),
        sa.Column("endorsement_type", sa.String(length=30), nullable=False),
        sa.Column(
            "request_data",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("pro_rata_premium", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column(
            "requested_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "requested_by_portal_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("customer_portal_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "decided_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("decision_notes", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint(
            "endorsement_type IN ('update_nominee', 'add_member', 'contact_update')",
            name="ck_ins_endorsement_type",
        ),
        sa.CheckConstraint("pro_rata_premium >= 0", name="ck_ins_endorsement_prorata"),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_ins_endorsement_status",
        ),
    )
    op.create_index("ix_ins_policy_endorsements_tenant_id", "ins_policy_endorsements", ["tenant_id"])
    op.create_index("ix_ins_endorsement_tenant_policy", "ins_policy_endorsements", ["tenant_id", "policy_id"])
    op.create_index("ix_ins_endorsement_tenant_status", "ins_policy_endorsements", ["tenant_id", "status"])
    op.create_index(
        "uq_ins_endorsement_tenant_number_active",
        "ins_policy_endorsements",
        ["tenant_id", "endorsement_number"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_ins_endorsement_tenant_number_active", table_name="ins_policy_endorsements")
    op.drop_index("ix_ins_endorsement_tenant_status", table_name="ins_policy_endorsements")
    op.drop_index("ix_ins_endorsement_tenant_policy", table_name="ins_policy_endorsements")
    op.drop_index("ix_ins_policy_endorsements_tenant_id", table_name="ins_policy_endorsements")
    op.drop_table("ins_policy_endorsements")

    op.drop_index("uq_ins_comm_ledger_payment_active", table_name="ins_commission_ledger")
    op.drop_index("ix_ins_comm_ledger_tenant_policy", table_name="ins_commission_ledger")
    op.drop_index("ix_ins_comm_ledger_tenant_agency", table_name="ins_commission_ledger")
    op.drop_index("ix_ins_comm_ledger_tenant_status", table_name="ins_commission_ledger")
    op.drop_index("ix_ins_commission_ledger_tenant_id", table_name="ins_commission_ledger")
    op.drop_table("ins_commission_ledger")

    op.drop_constraint("ck_ins_policies_status", "ins_policies", type_="check")
    op.create_check_constraint(
        "ck_ins_policies_status",
        "ins_policies",
        "status IN ('pending_payment', 'active', 'grace_period', 'expired', 'cancelled')",
    )
    op.drop_constraint("ck_ins_policies_cb_pct", "ins_policies", type_="check")
    op.drop_column("ins_policies", "grace_period_end_date")
    op.drop_column("ins_policies", "cumulative_bonus_percent")
    op.drop_constraint("fk_ins_policies_renewal_of", "ins_policies", type_="foreignkey")
    op.drop_column("ins_policies", "renewal_of_policy_id")
    op.drop_column("ins_policies", "selected_riders")

    op.drop_column("ins_proposals", "selected_riders")
