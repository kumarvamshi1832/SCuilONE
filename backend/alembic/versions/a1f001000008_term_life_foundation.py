"""Term Life / Death Insurance foundation tables (tl_* prefix).

Revision ID: a1f001000008
Revises: a1f001000007
Create Date: 2026-12-18
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1f001000008"
down_revision = "a1f001000007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. tl_plans
    op.create_table(
        "tl_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("plan_code", sa.String(60), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("term_min_years", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("term_max_years", sa.Integer(), nullable=False, server_default="40"),
        sa.Column("min_entry_age", sa.Integer(), nullable=False, server_default="18"),
        sa.Column("max_entry_age", sa.Integer(), nullable=False, server_default="65"),
        sa.Column(
            "sum_assured_options",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("gst_percent", sa.Numeric(5, 2), nullable=False, server_default="18.00"),
        sa.Column("suicide_clause_months", sa.Integer(), nullable=False, server_default="12"),
        sa.Column("contestability_years", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("exclusions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("status IN ('draft', 'active', 'retired')", name="ck_tl_plans_status"),
        sa.CheckConstraint("term_min_years >= 1 AND term_max_years >= term_min_years", name="ck_tl_plans_term_years"),
        sa.CheckConstraint("min_entry_age >= 18 AND max_entry_age >= min_entry_age", name="ck_tl_plans_entry_age"),
        sa.CheckConstraint("gst_percent >= 0 AND gst_percent <= 100", name="ck_tl_plans_gst_pct"),
        sa.CheckConstraint("suicide_clause_months >= 0", name="ck_tl_plans_suicide_months"),
        sa.CheckConstraint("contestability_years >= 0", name="ck_tl_plans_contestability_years"),
    )
    op.create_index("ix_tl_plans_tenant_id", "tl_plans", ["tenant_id"])
    op.create_index("ix_tl_plans_deleted_at", "tl_plans", ["deleted_at"])
    op.create_index("ix_tl_plans_tenant_status", "tl_plans", ["tenant_id", "status"])
    op.create_index(
        "uq_tl_plans_tenant_code_active",
        "tl_plans",
        ["tenant_id", "plan_code"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 2. tl_plan_rates
    op.create_table(
        "tl_plan_rates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tl_plans.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("age_min", sa.Integer(), nullable=False),
        sa.Column("age_max", sa.Integer(), nullable=False),
        sa.Column("gender", sa.String(20), nullable=False),
        sa.Column("is_smoker", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("term_years", sa.Integer(), nullable=False),
        sa.Column("sum_assured", sa.Numeric(14, 2), nullable=False),
        sa.Column("annual_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("gender IN ('male', 'female', 'other')", name="ck_tl_plan_rates_gender"),
        sa.CheckConstraint("age_min >= 0 AND age_max >= age_min", name="ck_tl_plan_rates_age"),
        sa.CheckConstraint("term_years >= 1", name="ck_tl_plan_rates_term_years"),
        sa.CheckConstraint("sum_assured > 0", name="ck_tl_plan_rates_sum_assured"),
        sa.CheckConstraint("annual_premium > 0", name="ck_tl_plan_rates_annual_premium"),
    )
    op.create_index("ix_tl_plan_rates_tenant_id", "tl_plan_rates", ["tenant_id"])
    op.create_index("ix_tl_plan_rates_plan_id", "tl_plan_rates", ["plan_id"])
    op.create_index("ix_tl_plan_rates_deleted_at", "tl_plan_rates", ["deleted_at"])
    op.create_index(
        "uq_tl_plan_rates_natural_active",
        "tl_plan_rates",
        ["plan_id", "age_min", "age_max", "gender", "is_smoker", "term_years", "sum_assured"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 3. tl_plan_riders
    op.create_table(
        "tl_plan_riders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tl_plans.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("rider_code", sa.String(40), nullable=False),
        sa.Column("payout_type", sa.String(30), nullable=False),
        sa.Column("payout_value", sa.Numeric(14, 2), nullable=False),
        sa.Column("premium_type", sa.String(30), nullable=False),
        sa.Column("premium_value", sa.Numeric(14, 2), nullable=False),
        sa.Column("is_mandatory", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint(
            "rider_code IN ('accidental_death', 'critical_illness', 'terminal_illness', 'waiver_of_premium')",
            name="ck_tl_plan_riders_code",
        ),
        sa.CheckConstraint("payout_type IN ('fixed', 'percent_of_sa')", name="ck_tl_plan_riders_payout_type"),
        sa.CheckConstraint("payout_value >= 0", name="ck_tl_plan_riders_payout_val"),
        sa.CheckConstraint("premium_type IN ('fixed', 'percent_of_base')", name="ck_tl_plan_riders_prem_type"),
        sa.CheckConstraint("premium_value >= 0", name="ck_tl_plan_riders_prem_val"),
    )
    op.create_index("ix_tl_plan_riders_tenant_id", "tl_plan_riders", ["tenant_id"])
    op.create_index("ix_tl_plan_riders_plan_id", "tl_plan_riders", ["plan_id"])
    op.create_index("ix_tl_plan_riders_deleted_at", "tl_plan_riders", ["deleted_at"])
    op.create_index(
        "uq_tl_plan_riders_plan_code_active",
        "tl_plan_riders",
        ["plan_id", "rider_code"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 4. tl_proposals
    op.create_table(
        "tl_proposals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("proposal_number", sa.String(60), nullable=False),
        sa.Column(
            "customer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tl_plans.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "agency_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("agencies.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("term_years", sa.Integer(), nullable=False),
        sa.Column("sum_assured", sa.Numeric(14, 2), nullable=False),
        sa.Column("is_smoker", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("base_annual_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("riders_total", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("loading_percent", sa.Numeric(5, 2), nullable=False, server_default="0.00"),
        sa.Column("loading_amount", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("loading_reason", sa.Text(), nullable=True),
        sa.Column("final_annual_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column(
            "selected_riders",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "medical_declaration",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "documents",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("underwriting_status", sa.String(30), nullable=False, server_default="draft"),
        sa.Column("customer_acceptance_status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("submitted_at", sa.DateTime(), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("term_years >= 1", name="ck_tl_proposals_term_years"),
        sa.CheckConstraint("sum_assured > 0", name="ck_tl_proposals_sum_assured"),
        sa.CheckConstraint(
            "base_annual_premium >= 0 AND riders_total >= 0 AND loading_amount >= 0 AND final_annual_premium >= 0",
            name="ck_tl_proposals_amounts",
        ),
        sa.CheckConstraint("loading_percent >= 0 AND loading_percent <= 500", name="ck_tl_proposals_loading_pct"),
        sa.CheckConstraint(
            "underwriting_status IN ('draft', 'submitted', 'under_review', 'more_info_requested', 'approved', 'rejected')",
            name="ck_tl_proposals_uw_status",
        ),
        sa.CheckConstraint(
            "customer_acceptance_status IN ('pending', 'accepted', 'declined')",
            name="ck_tl_proposals_cust_accept",
        ),
    )
    op.create_index("ix_tl_proposals_tenant_id", "tl_proposals", ["tenant_id"])
    op.create_index("ix_tl_proposals_customer_id", "tl_proposals", ["customer_id"])
    op.create_index("ix_tl_proposals_plan_id", "tl_proposals", ["plan_id"])
    op.create_index("ix_tl_proposals_agency_id", "tl_proposals", ["agency_id"])
    op.create_index("ix_tl_proposals_deleted_at", "tl_proposals", ["deleted_at"])
    op.create_index("ix_tl_proposals_tenant_uw_status", "tl_proposals", ["tenant_id", "underwriting_status"])
    op.create_index(
        "uq_tl_proposals_tenant_number_active",
        "tl_proposals",
        ["tenant_id", "proposal_number"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 5. tl_policies
    op.create_table(
        "tl_policies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("policy_number", sa.String(60), nullable=False),
        sa.Column(
            "proposal_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tl_proposals.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "customer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tl_plans.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "agency_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("agencies.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("sum_assured", sa.Numeric(14, 2), nullable=False),
        sa.Column("term_years", sa.Integer(), nullable=False),
        sa.Column("annual_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("loading_percent", sa.Numeric(5, 2), nullable=False, server_default="0.00"),
        sa.Column(
            "selected_riders",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("exclusions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("effective_or_revival_date", sa.Date(), nullable=False),
        sa.Column("free_look_end_date", sa.Date(), nullable=True),
        sa.Column("grace_period_end_date", sa.Date(), nullable=True),
        sa.Column("suicide_clause_months", sa.Integer(), nullable=False, server_default="12"),
        sa.Column("contestability_years", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("status", sa.String(30), nullable=False, server_default="pending_payment"),
        sa.Column("payment_status", sa.String(30), nullable=False, server_default="pending"),
        sa.Column("is_free_look_cancel", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "policy_documents",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("sum_assured > 0", name="ck_tl_policies_sum_assured"),
        sa.CheckConstraint("term_years >= 1", name="ck_tl_policies_term_years"),
        sa.CheckConstraint("annual_premium >= 0", name="ck_tl_policies_annual_premium"),
        sa.CheckConstraint("loading_percent >= 0 AND loading_percent <= 500", name="ck_tl_policies_loading_pct"),
        sa.CheckConstraint("end_date >= start_date", name="ck_tl_policies_dates"),
        sa.CheckConstraint("suicide_clause_months >= 0", name="ck_tl_policies_suicide_months"),
        sa.CheckConstraint("contestability_years >= 0", name="ck_tl_policies_contestability_years"),
        sa.CheckConstraint(
            "status IN ('pending_payment', 'active', 'grace_period', 'lapsed', 'cancelled', 'claimed', 'closed')",
            name="ck_tl_policies_status",
        ),
        sa.CheckConstraint(
            "payment_status IN ('pending', 'under_verification', 'verified', 'rejected')",
            name="ck_tl_policies_payment_status",
        ),
    )
    op.create_index("ix_tl_policies_tenant_id", "tl_policies", ["tenant_id"])
    op.create_index("ix_tl_policies_proposal_id", "tl_policies", ["proposal_id"])
    op.create_index("ix_tl_policies_customer_id", "tl_policies", ["customer_id"])
    op.create_index("ix_tl_policies_plan_id", "tl_policies", ["plan_id"])
    op.create_index("ix_tl_policies_agency_id", "tl_policies", ["agency_id"])
    op.create_index("ix_tl_policies_deleted_at", "tl_policies", ["deleted_at"])
    op.create_index("ix_tl_policies_tenant_status", "tl_policies", ["tenant_id", "status"])
    op.create_index(
        "uq_tl_policies_tenant_number_active",
        "tl_policies",
        ["tenant_id", "policy_number"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "uq_tl_policies_proposal_active",
        "tl_policies",
        ["proposal_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 6. tl_policy_nominees
    op.create_table(
        "tl_policy_nominees",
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
            sa.ForeignKey("tl_policies.id", ondelete="CASCADE"),
            nullable=False,
        ),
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
        sa.CheckConstraint("share_percent > 0 AND share_percent <= 100", name="ck_tl_policy_nominees_share_pct"),
    )
    op.create_index("ix_tl_policy_nominees_tenant_id", "tl_policy_nominees", ["tenant_id"])
    op.create_index("ix_tl_policy_nominees_policy_id", "tl_policy_nominees", ["policy_id"])
    op.create_index("ix_tl_policy_nominees_deleted_at", "tl_policy_nominees", ["deleted_at"])
    op.create_index("ix_tl_policy_nominees_tenant_policy", "tl_policy_nominees", ["tenant_id", "policy_id"])

    # 7. tl_death_claims
    op.create_table(
        "tl_death_claims",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("claim_number", sa.String(60), nullable=False),
        sa.Column(
            "policy_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tl_policies.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("reported_via", sa.String(20), nullable=False),
        sa.Column("reporter_name", sa.String(200), nullable=False),
        sa.Column("reporter_relation", sa.String(60), nullable=False),
        sa.Column("reporter_email", sa.String(255), nullable=True),
        sa.Column("cause_of_death", sa.String(20), nullable=False),
        sa.Column("date_of_death", sa.Date(), nullable=False),
        sa.Column("place_of_death", sa.String(255), nullable=True),
        sa.Column(
            "required_documents",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "documents",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("early_claim_review_required", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("section_45_protected", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("suicide_clause_triggered", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("payout_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("payout_split", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="intimated"),
        sa.Column("query_message", sa.Text(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("settlement_reference", sa.String(120), nullable=True),
        sa.Column("settled_at", sa.DateTime(), nullable=True),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("reported_via IN ('walk_in', 'portal')", name="ck_tl_death_claims_reported_via"),
        sa.CheckConstraint("cause_of_death IN ('natural', 'accidental', 'suicide')", name="ck_tl_death_claims_cause"),
        sa.CheckConstraint("payout_amount IS NULL OR payout_amount >= 0", name="ck_tl_death_claims_payout_amt"),
        sa.CheckConstraint(
            "status IN ('intimated', 'documents_submitted', 'under_review', 'query_raised', 'approved', 'rejected', 'settled')",
            name="ck_tl_death_claims_status",
        ),
    )
    op.create_index("ix_tl_death_claims_tenant_id", "tl_death_claims", ["tenant_id"])
    op.create_index("ix_tl_death_claims_policy_id", "tl_death_claims", ["policy_id"])
    op.create_index("ix_tl_death_claims_deleted_at", "tl_death_claims", ["deleted_at"])
    op.create_index("ix_tl_death_claims_tenant_status", "tl_death_claims", ["tenant_id", "status"])
    op.create_index(
        "uq_tl_death_claims_tenant_number_active",
        "tl_death_claims",
        ["tenant_id", "claim_number"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 8. tl_death_claim_history
    op.create_table(
        "tl_death_claim_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "claim_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tl_death_claims.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("from_status", sa.String(30), nullable=True),
        sa.Column("to_status", sa.String(30), nullable=False),
        sa.Column(
            "changed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index("ix_tl_death_claim_history_tenant_id", "tl_death_claim_history", ["tenant_id"])
    op.create_index("ix_tl_death_claim_history_claim_id", "tl_death_claim_history", ["claim_id"])
    op.create_index("ix_tl_death_claim_history_deleted_at", "tl_death_claim_history", ["deleted_at"])
    op.create_index("ix_tl_death_claim_history_tenant_claim", "tl_death_claim_history", ["tenant_id", "claim_id"])


def downgrade() -> None:
    op.drop_table("tl_death_claim_history")
    op.drop_table("tl_death_claims")
    op.drop_table("tl_policy_nominees")
    op.drop_table("tl_policies")
    op.drop_table("tl_proposals")
    op.drop_table("tl_plan_riders")
    op.drop_table("tl_plan_rates")
    op.drop_table("tl_plans")
