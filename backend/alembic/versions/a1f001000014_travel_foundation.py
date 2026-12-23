"""Travel Insurance foundation: 12 trv_* tables.

Revision ID: a1f001000014
Revises: a1f001000013
Create Date: 2026-12-22
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1f001000014"
down_revision = "a1f001000013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. trv_plans
    op.create_table(
        "trv_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("plan_code", sa.String(60), nullable=False),
        sa.Column("trip_type", sa.String(30), nullable=False),
        sa.Column("region", sa.String(30), nullable=False),
        sa.Column("currency", sa.String(10), nullable=False, server_default="INR"),
        sa.Column("sum_insured_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("deductible_amount", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("schengen_compliant", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("max_trip_days", sa.Integer(), nullable=False, server_default="180"),
        sa.Column("gst_percent", sa.Numeric(5, 2), nullable=False, server_default="18.00"),
        sa.Column("exclusions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("trip_type IN ('single_trip', 'annual_multi_trip')", name="ck_trv_plans_trip_type"),
        sa.CheckConstraint("region IN ('domestic', 'asia', 'schengen', 'worldwide_ex_us', 'worldwide_inc_us')", name="ck_trv_plans_region"),
        sa.CheckConstraint("currency IN ('INR', 'USD', 'EUR')", name="ck_trv_plans_currency"),
        sa.CheckConstraint("sum_insured_amount > 0", name="ck_trv_plans_sum_insured"),
        sa.CheckConstraint("deductible_amount >= 0", name="ck_trv_plans_deductible"),
        sa.CheckConstraint("max_trip_days >= 1", name="ck_trv_plans_max_days"),
        sa.CheckConstraint("gst_percent >= 0 AND gst_percent <= 100", name="ck_trv_plans_gst"),
        sa.CheckConstraint("status IN ('draft', 'active', 'archived')", name="ck_trv_plans_status"),
    )
    op.create_index("ix_trv_plans_tenant_id", "trv_plans", ["tenant_id"])
    op.create_index("ix_trv_plans_deleted_at", "trv_plans", ["deleted_at"])
    op.create_index("ix_trv_plans_tenant_status", "trv_plans", ["tenant_id", "status"])
    op.create_index(
        "uq_trv_plans_tenant_code_active", "trv_plans", ["tenant_id", "plan_code"],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 2. trv_plan_rates
    op.create_table(
        "trv_plan_rates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("trv_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("region", sa.String(30), nullable=False),
        sa.Column("min_age", sa.Integer(), nullable=False),
        sa.Column("max_age", sa.Integer(), nullable=False),
        sa.Column("min_days", sa.Integer(), nullable=False),
        sa.Column("max_days", sa.Integer(), nullable=False),
        sa.Column("pricing_type", sa.String(20), nullable=False),
        sa.Column("rate_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("region IN ('domestic', 'asia', 'schengen', 'worldwide_ex_us', 'worldwide_inc_us')", name="ck_trv_plan_rates_region"),
        sa.CheckConstraint("min_age >= 0 AND max_age >= min_age", name="ck_trv_plan_rates_age"),
        sa.CheckConstraint("min_days >= 1 AND max_days >= min_days", name="ck_trv_plan_rates_days"),
        sa.CheckConstraint("pricing_type IN ('per_day', 'flat')", name="ck_trv_plan_rates_pricing_type"),
        sa.CheckConstraint("rate_amount >= 0", name="ck_trv_plan_rates_amount"),
    )
    op.create_index("ix_trv_plan_rates_tenant_id", "trv_plan_rates", ["tenant_id"])
    op.create_index("ix_trv_plan_rates_plan_id", "trv_plan_rates", ["plan_id"])
    op.create_index("ix_trv_plan_rates_deleted_at", "trv_plan_rates", ["deleted_at"])
    op.create_index("ix_trv_plan_rates_tenant_plan", "trv_plan_rates", ["tenant_id", "plan_id"])

    # 3. trv_plan_addons
    op.create_table(
        "trv_plan_addons",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("trv_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("addon_code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("pricing_type", sa.String(20), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("is_mandatory", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("pricing_type IN ('fixed', 'percent_of_base')", name="ck_trv_plan_addons_pricing_type"),
        sa.CheckConstraint("amount >= 0", name="ck_trv_plan_addons_amount"),
    )
    op.create_index("ix_trv_plan_addons_tenant_id", "trv_plan_addons", ["tenant_id"])
    op.create_index("ix_trv_plan_addons_plan_id", "trv_plan_addons", ["plan_id"])
    op.create_index("ix_trv_plan_addons_deleted_at", "trv_plan_addons", ["deleted_at"])
    op.create_index("ix_trv_plan_addons_tenant_plan", "trv_plan_addons", ["tenant_id", "plan_id"])

    # 4. trv_requirements
    op.create_table(
        "trv_requirements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requirement_number", sa.String(60), nullable=False),
        sa.Column("source", sa.String(20), nullable=False, server_default="walk_in"),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("trip_type", sa.String(30), nullable=False),
        sa.Column("region", sa.String(30), nullable=False),
        sa.Column("destination_country", sa.String(100), nullable=False),
        sa.Column("trip_start_date", sa.Date(), nullable=False),
        sa.Column("trip_end_date", sa.Date(), nullable=False),
        sa.Column("traveler_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("traveler_ages", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("expected_sum_insured", sa.Numeric(14, 2), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="new"),
        sa.Column("linked_proposal_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("source IN ('walk_in', 'portal')", name="ck_trv_requirements_source"),
        sa.CheckConstraint("trip_type IN ('single_trip', 'annual_multi_trip')", name="ck_trv_requirements_trip_type"),
        sa.CheckConstraint("region IN ('domestic', 'asia', 'schengen', 'worldwide_ex_us', 'worldwide_inc_us')", name="ck_trv_requirements_region"),
        sa.CheckConstraint("trip_end_date >= trip_start_date", name="ck_trv_requirements_dates"),
        sa.CheckConstraint("traveler_count >= 1", name="ck_trv_requirements_travelers"),
        sa.CheckConstraint("expected_sum_insured > 0", name="ck_trv_requirements_sum_insured"),
        sa.CheckConstraint("status IN ('new', 'quoted', 'converted', 'closed')", name="ck_trv_requirements_status"),
    )
    op.create_index("ix_trv_requirements_tenant_id", "trv_requirements", ["tenant_id"])
    op.create_index("ix_trv_requirements_customer_id", "trv_requirements", ["customer_id"])
    op.create_index("ix_trv_requirements_deleted_at", "trv_requirements", ["deleted_at"])
    op.create_index("ix_trv_requirements_tenant_status", "trv_requirements", ["tenant_id", "status"])
    op.create_index(
        "uq_trv_requirements_tenant_number_active", "trv_requirements", ["tenant_id", "requirement_number"],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 5. trv_plan_suggestions
    op.create_table(
        "trv_plan_suggestions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requirement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("trv_requirements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("trv_plans.id", ondelete="RESTRICT"), nullable=False),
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
        sa.CheckConstraint("quoted_base_premium >= 0", name="ck_trv_plan_suggestions_base"),
        sa.CheckConstraint("quoted_gst_amount >= 0", name="ck_trv_plan_suggestions_gst"),
        sa.CheckConstraint("quoted_total_premium >= 0", name="ck_trv_plan_suggestions_total"),
        sa.CheckConstraint("match_score >= 0 AND match_score <= 100", name="ck_trv_plan_suggestions_score"),
        sa.CheckConstraint("status IN ('suggested', 'accepted', 'declined', 'expired')", name="ck_trv_plan_suggestions_status"),
    )
    op.create_index("ix_trv_plan_suggestions_tenant_id", "trv_plan_suggestions", ["tenant_id"])
    op.create_index("ix_trv_plan_suggestions_requirement_id", "trv_plan_suggestions", ["requirement_id"])
    op.create_index("ix_trv_plan_suggestions_plan_id", "trv_plan_suggestions", ["plan_id"])
    op.create_index("ix_trv_plan_suggestions_customer_id", "trv_plan_suggestions", ["customer_id"])
    op.create_index("ix_trv_plan_suggestions_deleted_at", "trv_plan_suggestions", ["deleted_at"])
    op.create_index("ix_trv_plan_suggestions_tenant_req", "trv_plan_suggestions", ["tenant_id", "requirement_id"])
    op.create_index("ix_trv_plan_suggestions_tenant_cust", "trv_plan_suggestions", ["tenant_id", "customer_id"])
    op.create_index("ix_trv_plan_suggestions_tenant_status", "trv_plan_suggestions", ["tenant_id", "status"])

    # 6. trv_proposals
    op.create_table(
        "trv_proposals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("proposal_number", sa.String(60), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("trv_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("trip_type", sa.String(30), nullable=False),
        sa.Column("region", sa.String(30), nullable=False),
        sa.Column("destination_country", sa.String(100), nullable=False),
        sa.Column("trip_start_date", sa.Date(), nullable=False),
        sa.Column("trip_end_date", sa.Date(), nullable=False),
        sa.Column("trip_days", sa.Integer(), nullable=False),
        sa.Column("travelers", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("selected_addons", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("base_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("addons_total", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("gst_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("final_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("documents", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("underwriting_status", sa.String(30), nullable=False, server_default="draft"),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("customer_acceptance_status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("decline_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("trip_type IN ('single_trip', 'annual_multi_trip')", name="ck_trv_proposals_trip_type"),
        sa.CheckConstraint("region IN ('domestic', 'asia', 'schengen', 'worldwide_ex_us', 'worldwide_inc_us')", name="ck_trv_proposals_region"),
        sa.CheckConstraint("trip_end_date >= trip_start_date", name="ck_trv_proposals_dates"),
        sa.CheckConstraint("trip_days >= 1", name="ck_trv_proposals_days"),
        sa.CheckConstraint("base_premium >= 0", name="ck_trv_proposals_base"),
        sa.CheckConstraint("addons_total >= 0", name="ck_trv_proposals_addons"),
        sa.CheckConstraint("gst_amount >= 0", name="ck_trv_proposals_gst"),
        sa.CheckConstraint("final_premium >= 0", name="ck_trv_proposals_final"),
        sa.CheckConstraint("underwriting_status IN ('draft', 'submitted', 'under_review', 'more_info_requested', 'approved', 'rejected')", name="ck_trv_proposals_uw_status"),
        sa.CheckConstraint("customer_acceptance_status IN ('pending', 'accepted', 'declined')", name="ck_trv_proposals_cust_status"),
    )
    op.create_index("ix_trv_proposals_tenant_id", "trv_proposals", ["tenant_id"])
    op.create_index("ix_trv_proposals_customer_id", "trv_proposals", ["customer_id"])
    op.create_index("ix_trv_proposals_plan_id", "trv_proposals", ["plan_id"])
    op.create_index("ix_trv_proposals_agency_id", "trv_proposals", ["agency_id"])
    op.create_index("ix_trv_proposals_deleted_at", "trv_proposals", ["deleted_at"])
    op.create_index("ix_trv_proposals_tenant_status", "trv_proposals", ["tenant_id", "underwriting_status"])
    op.create_index(
        "uq_trv_proposals_tenant_number_active", "trv_proposals", ["tenant_id", "proposal_number"],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 7. trv_policies
    op.create_table(
        "trv_policies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_number", sa.String(60), nullable=False),
        sa.Column("proposal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("trv_proposals.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("trv_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("trip_type", sa.String(30), nullable=False),
        sa.Column("region", sa.String(30), nullable=False),
        sa.Column("destination_country", sa.String(100), nullable=False),
        sa.Column("trip_start_date", sa.Date(), nullable=False),
        sa.Column("trip_end_date", sa.Date(), nullable=False),
        sa.Column("trip_days", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(10), nullable=False, server_default="INR"),
        sa.Column("sum_insured_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("deductible_amount", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("travelers", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("selected_addons", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("total_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("free_look_end_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="pending_payment"),
        sa.Column("payment_status", sa.String(30), nullable=False, server_default="pending"),
        sa.Column("policy_documents", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("trip_type IN ('single_trip', 'annual_multi_trip')", name="ck_trv_policies_trip_type"),
        sa.CheckConstraint("region IN ('domestic', 'asia', 'schengen', 'worldwide_ex_us', 'worldwide_inc_us')", name="ck_trv_policies_region"),
        sa.CheckConstraint("currency IN ('INR', 'USD', 'EUR')", name="ck_trv_policies_currency"),
        sa.CheckConstraint("trip_end_date >= trip_start_date", name="ck_trv_policies_dates"),
        sa.CheckConstraint("sum_insured_amount > 0", name="ck_trv_policies_sum_insured"),
        sa.CheckConstraint("deductible_amount >= 0", name="ck_trv_policies_deductible"),
        sa.CheckConstraint("total_premium >= 0", name="ck_trv_policies_total"),
        sa.CheckConstraint("status IN ('pending_payment', 'active', 'expired', 'cancelled')", name="ck_trv_policies_status"),
        sa.CheckConstraint("payment_status IN ('pending', 'under_verification', 'verified', 'rejected')", name="ck_trv_policies_payment_status"),
    )
    op.create_index("ix_trv_policies_tenant_id", "trv_policies", ["tenant_id"])
    op.create_index("ix_trv_policies_customer_id", "trv_policies", ["customer_id"])
    op.create_index("ix_trv_policies_plan_id", "trv_policies", ["plan_id"])
    op.create_index("ix_trv_policies_agency_id", "trv_policies", ["agency_id"])
    op.create_index("ix_trv_policies_deleted_at", "trv_policies", ["deleted_at"])
    op.create_index("ix_trv_policies_tenant_status", "trv_policies", ["tenant_id", "status"])
    op.create_index(
        "uq_trv_policies_tenant_number_active", "trv_policies", ["tenant_id", "policy_number"],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "uq_trv_policies_proposal_active", "trv_policies", ["proposal_id"],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 8. trv_policy_payments
    op.create_table(
        "trv_policy_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("trv_policies.id", ondelete="CASCADE"), nullable=False),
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
        sa.CheckConstraint("amount > 0", name="ck_trv_policy_payments_amount"),
        sa.CheckConstraint("payment_mode IN ('upi', 'neft', 'rtgs', 'card', 'cash', 'cheque', 'online')", name="ck_trv_policy_payments_mode"),
        sa.CheckConstraint("status IN ('under_verification', 'verified', 'rejected')", name="ck_trv_policy_payments_status"),
    )
    op.create_index("ix_trv_policy_payments_tenant_id", "trv_policy_payments", ["tenant_id"])
    op.create_index("ix_trv_policy_payments_policy_id", "trv_policy_payments", ["policy_id"])
    op.create_index("ix_trv_policy_payments_deleted_at", "trv_policy_payments", ["deleted_at"])
    op.create_index("ix_trv_policy_payments_tenant_policy", "trv_policy_payments", ["tenant_id", "policy_id"])
    op.create_index("ix_trv_policy_payments_tenant_status", "trv_policy_payments", ["tenant_id", "status"])

    # 9. trv_policy_endorsements
    op.create_table(
        "trv_policy_endorsements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("endorsement_number", sa.String(60), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("trv_policies.id", ondelete="CASCADE"), nullable=False),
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
        sa.CheckConstraint("source IN ('staff', 'portal')", name="ck_trv_policy_endorsements_source"),
        sa.CheckConstraint("endorsement_type IN ('trip_extension', 'traveler_fix', 'addon_update', 'other')", name="ck_trv_policy_endorsements_type"),
        sa.CheckConstraint("status IN ('requested', 'approved', 'rejected')", name="ck_trv_policy_endorsements_status"),
    )
    op.create_index("ix_trv_policy_endorsements_tenant_id", "trv_policy_endorsements", ["tenant_id"])
    op.create_index("ix_trv_policy_endorsements_policy_id", "trv_policy_endorsements", ["policy_id"])
    op.create_index("ix_trv_policy_endorsements_customer_id", "trv_policy_endorsements", ["customer_id"])
    op.create_index("ix_trv_policy_endorsements_deleted_at", "trv_policy_endorsements", ["deleted_at"])
    op.create_index("ix_trv_policy_endorsements_tenant_policy", "trv_policy_endorsements", ["tenant_id", "policy_id"])
    op.create_index("ix_trv_policy_endorsements_tenant_status", "trv_policy_endorsements", ["tenant_id", "status"])
    op.create_index(
        "uq_trv_policy_endorsements_tenant_number_active", "trv_policy_endorsements", ["tenant_id", "endorsement_number"],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 10. trv_commissions
    op.create_table(
        "trv_commissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("trv_policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("trv_policy_payments.id", ondelete="SET NULL"), nullable=True),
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
        sa.CheckConstraint("commission_rate_percent >= 0 AND commission_rate_percent <= 100", name="ck_trv_comm_rate"),
        sa.CheckConstraint("base_ex_gst_amount >= 0", name="ck_trv_comm_base"),
        sa.CheckConstraint("commission_amount >= 0", name="ck_trv_comm_amount"),
        sa.CheckConstraint("status IN ('pending', 'paid')", name="ck_trv_comm_status"),
    )
    op.create_index("ix_trv_comm_tenant_id", "trv_commissions", ["tenant_id"])
    op.create_index("ix_trv_comm_policy_id", "trv_commissions", ["policy_id"])
    op.create_index("ix_trv_comm_payment_id", "trv_commissions", ["payment_id"])
    op.create_index("ix_trv_comm_agency_id", "trv_commissions", ["agency_id"])
    op.create_index("ix_trv_comm_deleted_at", "trv_commissions", ["deleted_at"])
    op.create_index("ix_trv_comm_tenant_policy", "trv_commissions", ["tenant_id", "policy_id"])
    op.create_index("ix_trv_comm_tenant_status", "trv_commissions", ["tenant_id", "status"])

    # 11. trv_claims
    op.create_table(
        "trv_claims",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_number", sa.String(60), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("trv_policies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("claim_type", sa.String(30), nullable=False),
        sa.Column("incident_date", sa.Date(), nullable=False),
        sa.Column("incident_country", sa.String(100), nullable=True),
        sa.Column("reported_via", sa.String(20), nullable=False, server_default="walk_in"),
        sa.Column("reporter_name", sa.String(200), nullable=False),
        sa.Column("reporter_relation", sa.String(60), nullable=False),
        sa.Column("claimed_amount", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("deductible_applied", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("approved_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("required_documents", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("documents", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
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
        sa.CheckConstraint(
            "claim_type IN ('medical', 'evacuation', 'trip_cancellation', 'flight_delay', "
            "'baggage_loss', 'baggage_delay', 'passport_loss', 'personal_liability')",
            name="ck_trv_claims_type",
        ),
        sa.CheckConstraint("reported_via IN ('walk_in', 'portal')", name="ck_trv_claims_reported_via"),
        sa.CheckConstraint("claimed_amount >= 0", name="ck_trv_claims_claimed"),
        sa.CheckConstraint("deductible_applied >= 0", name="ck_trv_claims_deductible"),
        sa.CheckConstraint("approved_amount IS NULL OR approved_amount >= 0", name="ck_trv_claims_approved"),
        sa.CheckConstraint("status IN ('intimated', 'documents_submitted', 'under_review', 'query_raised', 'approved', 'rejected', 'settled')", name="ck_trv_claims_status"),
    )
    op.create_index("ix_trv_claims_tenant_id", "trv_claims", ["tenant_id"])
    op.create_index("ix_trv_claims_policy_id", "trv_claims", ["policy_id"])
    op.create_index("ix_trv_claims_deleted_at", "trv_claims", ["deleted_at"])
    op.create_index("ix_trv_claims_tenant_status", "trv_claims", ["tenant_id", "status"])
    op.create_index(
        "uq_trv_claims_tenant_number_active", "trv_claims", ["tenant_id", "claim_number"],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 12. trv_audit_logs
    op.create_table(
        "trv_audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("entity_type", sa.String(60), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_trv_audit_logs_tenant_id", "trv_audit_logs", ["tenant_id"])
    op.create_index("ix_trv_audit_logs_tenant_entity", "trv_audit_logs", ["tenant_id", "entity_type", "entity_id"])


def downgrade() -> None:
    for tbl in (
        "trv_audit_logs",
        "trv_claims",
        "trv_commissions",
        "trv_policy_endorsements",
        "trv_policy_payments",
        "trv_policies",
        "trv_proposals",
        "trv_plan_suggestions",
        "trv_requirements",
        "trv_plan_addons",
        "trv_plan_rates",
        "trv_plans",
    ):
        op.drop_table(tbl)
