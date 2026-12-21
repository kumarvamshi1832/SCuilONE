"""Personal Accident (PA) Insurance foundation tables (pa_* prefix).

Revision ID: a1f001000009
Revises: a1f001000008
Create Date: 2026-12-21
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1f001000009"
down_revision = "a1f001000008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. pa_plans
    op.create_table(
        "pa_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("plan_code", sa.String(60), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("min_entry_age", sa.Integer(), nullable=False, server_default="18"),
        sa.Column("max_entry_age", sa.Integer(), nullable=False, server_default="65"),
        sa.Column("sum_insured_options", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("gst_percent", sa.Numeric(5, 2), nullable=False, server_default="18.00"),
        sa.Column("ptd_payout_percent", sa.Numeric(5, 2), nullable=False, server_default="100.00"),
        sa.Column("ttd_weekly_percent", sa.Numeric(5, 2), nullable=False, server_default="1.00"),
        sa.Column("ttd_max_weeks", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("ppd_schedule", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("exclusions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("status IN ('draft', 'active', 'retired')", name="ck_pa_plans_status"),
        sa.CheckConstraint("min_entry_age >= 0 AND max_entry_age >= min_entry_age", name="ck_pa_plans_entry_age"),
        sa.CheckConstraint("gst_percent >= 0 AND gst_percent <= 100", name="ck_pa_plans_gst_pct"),
        sa.CheckConstraint("ptd_payout_percent > 0 AND ptd_payout_percent <= 200", name="ck_pa_plans_ptd_pct"),
        sa.CheckConstraint("ttd_weekly_percent > 0 AND ttd_weekly_percent <= 100", name="ck_pa_plans_ttd_pct"),
        sa.CheckConstraint("ttd_max_weeks >= 1", name="ck_pa_plans_ttd_weeks"),
    )
    op.create_index("ix_pa_plans_tenant_id", "pa_plans", ["tenant_id"])
    op.create_index("ix_pa_plans_deleted_at", "pa_plans", ["deleted_at"])
    op.create_index("ix_pa_plans_tenant_status", "pa_plans", ["tenant_id", "status"])
    op.create_index(
        "uq_pa_plans_tenant_code_active",
        "pa_plans",
        ["tenant_id", "plan_code"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 2. pa_plan_rates
    op.create_table(
        "pa_plan_rates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("pa_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("occupation_class", sa.String(20), nullable=False),
        sa.Column("age_min", sa.Integer(), nullable=False),
        sa.Column("age_max", sa.Integer(), nullable=False),
        sa.Column("sum_insured", sa.Numeric(14, 2), nullable=False),
        sa.Column("annual_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("occupation_class IN ('class_1', 'class_2', 'class_3', 'class_4')", name="ck_pa_plan_rates_occ_class"),
        sa.CheckConstraint("age_min >= 0 AND age_max >= age_min", name="ck_pa_plan_rates_age"),
        sa.CheckConstraint("sum_insured > 0", name="ck_pa_plan_rates_sum_insured"),
        sa.CheckConstraint("annual_premium > 0", name="ck_pa_plan_rates_annual_premium"),
    )
    op.create_index("ix_pa_plan_rates_tenant_id", "pa_plan_rates", ["tenant_id"])
    op.create_index("ix_pa_plan_rates_plan_id", "pa_plan_rates", ["plan_id"])
    op.create_index("ix_pa_plan_rates_deleted_at", "pa_plan_rates", ["deleted_at"])
    op.create_index(
        "uq_pa_plan_rates_natural_active",
        "pa_plan_rates",
        ["plan_id", "occupation_class", "age_min", "age_max", "sum_insured"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 3. pa_proposals
    op.create_table(
        "pa_proposals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("proposal_number", sa.String(60), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("pa_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("occupation_class", sa.String(20), nullable=False),
        sa.Column("occupation_description", sa.String(255), nullable=True),
        sa.Column("sum_insured", sa.Numeric(14, 2), nullable=False),
        sa.Column("base_annual_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("final_annual_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("documents", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("underwriting_status", sa.String(30), nullable=False, server_default="draft"),
        sa.Column("customer_acceptance_status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("occupation_class IN ('class_1', 'class_2', 'class_3', 'class_4')", name="ck_pa_proposals_occ_class"),
        sa.CheckConstraint("sum_insured > 0", name="ck_pa_proposals_sum_insured"),
        sa.CheckConstraint("base_annual_premium >= 0 AND final_annual_premium >= 0", name="ck_pa_proposals_amounts"),
        sa.CheckConstraint("underwriting_status IN ('draft', 'submitted', 'under_review', 'more_info_requested', 'approved', 'rejected')", name="ck_pa_proposals_uw_status"),
        sa.CheckConstraint("customer_acceptance_status IN ('pending', 'accepted', 'declined')", name="ck_pa_proposals_cust_accept"),
    )
    op.create_index("ix_pa_proposals_tenant_id", "pa_proposals", ["tenant_id"])
    op.create_index("ix_pa_proposals_customer_id", "pa_proposals", ["customer_id"])
    op.create_index("ix_pa_proposals_plan_id", "pa_proposals", ["plan_id"])
    op.create_index("ix_pa_proposals_agency_id", "pa_proposals", ["agency_id"])
    op.create_index("ix_pa_proposals_deleted_at", "pa_proposals", ["deleted_at"])
    op.create_index("ix_pa_proposals_tenant_uw_status", "pa_proposals", ["tenant_id", "underwriting_status"])
    op.create_index(
        "uq_pa_proposals_tenant_number_active",
        "pa_proposals",
        ["tenant_id", "proposal_number"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 4. pa_policies
    op.create_table(
        "pa_policies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_number", sa.String(60), nullable=False),
        sa.Column("proposal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("pa_proposals.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("pa_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("occupation_class", sa.String(20), nullable=False),
        sa.Column("sum_insured", sa.Numeric(14, 2), nullable=False),
        sa.Column("annual_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("ptd_payout_percent", sa.Numeric(5, 2), nullable=False, server_default="100.00"),
        sa.Column("ttd_weekly_percent", sa.Numeric(5, 2), nullable=False, server_default="1.00"),
        sa.Column("ttd_max_weeks", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("ppd_schedule", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("exclusions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("free_look_end_date", sa.Date(), nullable=True),
        sa.Column("grace_period_end_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="pending_payment"),
        sa.Column("payment_status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("policy_documents", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("occupation_class IN ('class_1', 'class_2', 'class_3', 'class_4')", name="ck_pa_policies_occ_class"),
        sa.CheckConstraint("sum_insured > 0", name="ck_pa_policies_sum_insured"),
        sa.CheckConstraint("annual_premium >= 0", name="ck_pa_policies_annual_premium"),
        sa.CheckConstraint("end_date >= start_date", name="ck_pa_policies_dates"),
        sa.CheckConstraint("status IN ('pending_payment', 'active', 'grace_period', 'lapsed', 'cancelled', 'claimed')", name="ck_pa_policies_status"),
        sa.CheckConstraint("payment_status IN ('pending', 'verified', 'rejected')", name="ck_pa_policies_payment_status"),
    )
    op.create_index("ix_pa_policies_tenant_id", "pa_policies", ["tenant_id"])
    op.create_index("ix_pa_policies_proposal_id", "pa_policies", ["proposal_id"])
    op.create_index("ix_pa_policies_customer_id", "pa_policies", ["customer_id"])
    op.create_index("ix_pa_policies_plan_id", "pa_policies", ["plan_id"])
    op.create_index("ix_pa_policies_agency_id", "pa_policies", ["agency_id"])
    op.create_index("ix_pa_policies_deleted_at", "pa_policies", ["deleted_at"])
    op.create_index("ix_pa_policies_tenant_status", "pa_policies", ["tenant_id", "status"])
    op.create_index(
        "uq_pa_policies_tenant_number_active",
        "pa_policies",
        ["tenant_id", "policy_number"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "uq_pa_policies_proposal_active",
        "pa_policies",
        ["proposal_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 5. pa_policy_nominees
    op.create_table(
        "pa_policy_nominees",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("pa_policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("relation", sa.String(60), nullable=False),
        sa.Column("dob", sa.Date(), nullable=True),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("phone", sa.String(30), nullable=True),
        sa.Column("share_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("appointee_name", sa.String(200), nullable=True),
        sa.Column("appointee_relation", sa.String(60), nullable=True),
        sa.Column("bank_account_masked", sa.String(30), nullable=True),
        sa.Column("bank_ifsc", sa.String(20), nullable=True),
        sa.Column("bank_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("share_percent > 0 AND share_percent <= 100", name="ck_pa_policy_nominees_share_pct"),
    )
    op.create_index("ix_pa_policy_nominees_tenant_id", "pa_policy_nominees", ["tenant_id"])
    op.create_index("ix_pa_policy_nominees_policy_id", "pa_policy_nominees", ["policy_id"])
    op.create_index("ix_pa_policy_nominees_deleted_at", "pa_policy_nominees", ["deleted_at"])
    op.create_index("ix_pa_policy_nominees_tenant_policy", "pa_policy_nominees", ["tenant_id", "policy_id"])

    # 6. pa_claims
    op.create_table(
        "pa_claims",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_number", sa.String(60), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("pa_policies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("claim_type", sa.String(30), nullable=False),
        sa.Column("reported_via", sa.String(20), nullable=False),
        sa.Column("reporter_name", sa.String(200), nullable=False),
        sa.Column("reporter_relation", sa.String(60), nullable=False),
        sa.Column("reporter_email", sa.String(255), nullable=True),
        sa.Column("accident_date", sa.Date(), nullable=False),
        sa.Column("accident_location", sa.String(255), nullable=True),
        sa.Column("accident_description", sa.Text(), nullable=True),
        sa.Column("injury_code", sa.String(60), nullable=True),
        sa.Column("disability_weeks", sa.Integer(), nullable=True),
        sa.Column("required_documents", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("documents", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("payout_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("payout_split", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="intimated"),
        sa.Column("query_message", sa.Text(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("settlement_reference", sa.String(120), nullable=True),
        sa.Column("settled_at", sa.DateTime(), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("claim_type IN ('accidental_death', 'ptd', 'ppd', 'ttd')", name="ck_pa_claims_type"),
        sa.CheckConstraint("reported_via IN ('walk_in', 'portal')", name="ck_pa_claims_reported_via"),
        sa.CheckConstraint("disability_weeks IS NULL OR disability_weeks >= 1", name="ck_pa_claims_weeks"),
        sa.CheckConstraint("payout_amount IS NULL OR payout_amount >= 0", name="ck_pa_claims_payout_amt"),
        sa.CheckConstraint("status IN ('intimated', 'documents_submitted', 'under_review', 'query_raised', 'approved', 'rejected', 'settled')", name="ck_pa_claims_status"),
    )
    op.create_index("ix_pa_claims_tenant_id", "pa_claims", ["tenant_id"])
    op.create_index("ix_pa_claims_policy_id", "pa_claims", ["policy_id"])
    op.create_index("ix_pa_claims_deleted_at", "pa_claims", ["deleted_at"])
    op.create_index("ix_pa_claims_tenant_status", "pa_claims", ["tenant_id", "status"])
    op.create_index(
        "uq_pa_claims_tenant_number_active",
        "pa_claims",
        ["tenant_id", "claim_number"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 7. pa_claim_history
    op.create_table(
        "pa_claim_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("pa_claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_status", sa.String(30), nullable=True),
        sa.Column("to_status", sa.String(30), nullable=False),
        sa.Column("changed_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index("ix_pa_claim_history_tenant_id", "pa_claim_history", ["tenant_id"])
    op.create_index("ix_pa_claim_history_claim_id", "pa_claim_history", ["claim_id"])
    op.create_index("ix_pa_claim_history_deleted_at", "pa_claim_history", ["deleted_at"])
    op.create_index("ix_pa_claim_history_tenant_claim", "pa_claim_history", ["tenant_id", "claim_id"])


def downgrade() -> None:
    op.drop_table("pa_claim_history")
    op.drop_table("pa_claims")
    op.drop_table("pa_policy_nominees")
    op.drop_table("pa_policies")
    op.drop_table("pa_proposals")
    op.drop_table("pa_plan_rates")
    op.drop_table("pa_plans")
