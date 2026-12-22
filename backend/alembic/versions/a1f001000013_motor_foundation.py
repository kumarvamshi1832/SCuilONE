"""Motor / Vehicle Insurance foundation: 12 motor_* tables.

Revision ID: a1f001000013
Revises: a1f001000012
Create Date: 2026-12-22
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1f001000013"
down_revision = "a1f001000012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. motor_plans
    op.create_table(
        "motor_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("plan_code", sa.String(60), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("vehicle_type", sa.String(20), nullable=False),
        sa.Column("cover_type", sa.String(20), nullable=False),
        sa.Column("gst_percent", sa.Numeric(5, 2), nullable=False, server_default="18.00"),
        sa.Column("compulsory_deductible", sa.Numeric(14, 2), nullable=False, server_default="1000.00"),
        sa.Column("zero_dep_available", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("pa_owner_driver_cover", sa.Numeric(14, 2), nullable=False, server_default="1500000.00"),
        sa.Column("exclusions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("status IN ('draft', 'active', 'retired')", name="ck_motor_plans_status"),
        sa.CheckConstraint("vehicle_type IN ('two_wheeler', 'private_car', 'commercial')", name="ck_motor_plans_vehicle_type"),
        sa.CheckConstraint("cover_type IN ('third_party', 'own_damage', 'comprehensive')", name="ck_motor_plans_cover_type"),
        sa.CheckConstraint("gst_percent >= 0 AND gst_percent <= 100", name="ck_motor_plans_gst"),
        sa.CheckConstraint("compulsory_deductible >= 0", name="ck_motor_plans_deductible"),
        sa.CheckConstraint("pa_owner_driver_cover >= 0", name="ck_motor_plans_pa_cover"),
    )
    op.create_index("ix_motor_plans_tenant_id", "motor_plans", ["tenant_id"])
    op.create_index("ix_motor_plans_deleted_at", "motor_plans", ["deleted_at"])
    op.create_index("ix_motor_plans_tenant_status", "motor_plans", ["tenant_id", "status"])
    op.create_index(
        "uq_motor_plans_tenant_code_active", "motor_plans", ["tenant_id", "plan_code"],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 2. motor_plan_rates
    op.create_table(
        "motor_plan_rates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("motor_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("vehicle_type", sa.String(20), nullable=False),
        sa.Column("fuel_type", sa.String(20), nullable=False),
        sa.Column("cc_min", sa.Integer(), nullable=False),
        sa.Column("cc_max", sa.Integer(), nullable=False),
        sa.Column("vehicle_age_min", sa.Integer(), nullable=False),
        sa.Column("vehicle_age_max", sa.Integer(), nullable=False),
        sa.Column("zone", sa.String(10), nullable=False),
        sa.Column("tp_base_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("od_rate_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("vehicle_type IN ('two_wheeler', 'private_car', 'commercial')", name="ck_motor_plan_rates_vehicle_type"),
        sa.CheckConstraint("fuel_type IN ('petrol', 'diesel', 'cng', 'electric', 'hybrid')", name="ck_motor_plan_rates_fuel_type"),
        sa.CheckConstraint("cc_min >= 0 AND cc_max >= cc_min", name="ck_motor_plan_rates_cc"),
        sa.CheckConstraint("vehicle_age_min >= 0 AND vehicle_age_max >= vehicle_age_min", name="ck_motor_plan_rates_age"),
        sa.CheckConstraint("zone IN ('zone_a', 'zone_b')", name="ck_motor_plan_rates_zone"),
        sa.CheckConstraint("tp_base_premium >= 0", name="ck_motor_plan_rates_tp"),
        sa.CheckConstraint("od_rate_percent >= 0 AND od_rate_percent <= 100", name="ck_motor_plan_rates_od"),
    )
    op.create_index("ix_motor_plan_rates_tenant_id", "motor_plan_rates", ["tenant_id"])
    op.create_index("ix_motor_plan_rates_plan_id", "motor_plan_rates", ["plan_id"])
    op.create_index("ix_motor_plan_rates_deleted_at", "motor_plan_rates", ["deleted_at"])
    op.create_index("ix_motor_plan_rates_tenant_plan", "motor_plan_rates", ["tenant_id", "plan_id"])

    # 3. motor_plan_addons
    op.create_table(
        "motor_plan_addons",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("motor_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("addon_code", sa.String(30), nullable=False),
        sa.Column("pricing_type", sa.String(20), nullable=False),
        sa.Column("pricing_value", sa.Numeric(14, 2), nullable=False),
        sa.Column("is_mandatory", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("addon_code IN ('zero_dep', 'engine_protect', 'rsa', 'consumables', 'return_to_invoice', 'pa_owner_driver')", name="ck_motor_plan_addons_code"),
        sa.CheckConstraint("pricing_type IN ('fixed', 'percent_of_idv')", name="ck_motor_plan_addons_pricing_type"),
        sa.CheckConstraint("pricing_value >= 0", name="ck_motor_plan_addons_value"),
    )
    op.create_index("ix_motor_plan_addons_tenant_id", "motor_plan_addons", ["tenant_id"])
    op.create_index("ix_motor_plan_addons_plan_id", "motor_plan_addons", ["plan_id"])
    op.create_index("ix_motor_plan_addons_deleted_at", "motor_plan_addons", ["deleted_at"])
    op.create_index("ix_motor_plan_addons_tenant_plan", "motor_plan_addons", ["tenant_id", "plan_id"])

    # 4. motor_requirements
    op.create_table(
        "motor_requirements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requirement_number", sa.String(60), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source", sa.String(20), nullable=False, server_default="walk_in"),
        sa.Column("vehicle_type", sa.String(20), nullable=False),
        sa.Column("fuel_type", sa.String(20), nullable=False),
        sa.Column("cover_type", sa.String(20), nullable=False),
        sa.Column("registration_number", sa.String(40), nullable=True),
        sa.Column("make_model", sa.String(200), nullable=False),
        sa.Column("manufacturing_year", sa.Integer(), nullable=False),
        sa.Column("engine_cc", sa.Integer(), nullable=False),
        sa.Column("zone", sa.String(10), nullable=False),
        sa.Column("expected_idv", sa.Numeric(14, 2), nullable=False),
        sa.Column("previous_ncb_percent", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="new"),
        sa.Column("linked_proposal_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("source IN ('walk_in', 'portal')", name="ck_motor_requirements_source"),
        sa.CheckConstraint("vehicle_type IN ('two_wheeler', 'private_car', 'commercial')", name="ck_motor_requirements_vehicle_type"),
        sa.CheckConstraint("fuel_type IN ('petrol', 'diesel', 'cng', 'electric', 'hybrid')", name="ck_motor_requirements_fuel_type"),
        sa.CheckConstraint("cover_type IN ('third_party', 'own_damage', 'comprehensive')", name="ck_motor_requirements_cover_type"),
        sa.CheckConstraint("zone IN ('zone_a', 'zone_b')", name="ck_motor_requirements_zone"),
        sa.CheckConstraint("expected_idv >= 0", name="ck_motor_requirements_idv"),
        sa.CheckConstraint("previous_ncb_percent >= 0 AND previous_ncb_percent <= 50", name="ck_motor_requirements_ncb"),
        sa.CheckConstraint("status IN ('new', 'quoted', 'converted', 'closed')", name="ck_motor_requirements_status"),
    )
    op.create_index("ix_motor_requirements_tenant_id", "motor_requirements", ["tenant_id"])
    op.create_index("ix_motor_requirements_customer_id", "motor_requirements", ["customer_id"])
    op.create_index("ix_motor_requirements_deleted_at", "motor_requirements", ["deleted_at"])
    op.create_index("ix_motor_requirements_tenant_status", "motor_requirements", ["tenant_id", "status"])
    op.create_index(
        "uq_motor_requirements_tenant_number_active", "motor_requirements", ["tenant_id", "requirement_number"],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 5. motor_plan_suggestions
    op.create_table(
        "motor_plan_suggestions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requirement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("motor_requirements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("motor_plans.id", ondelete="RESTRICT"), nullable=False),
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
        sa.CheckConstraint("quoted_base_premium >= 0", name="ck_motor_plan_suggestions_base"),
        sa.CheckConstraint("quoted_gst_amount >= 0", name="ck_motor_plan_suggestions_gst"),
        sa.CheckConstraint("quoted_total_premium >= 0", name="ck_motor_plan_suggestions_total"),
        sa.CheckConstraint("match_score >= 0 AND match_score <= 100", name="ck_motor_plan_suggestions_score"),
        sa.CheckConstraint("status IN ('suggested', 'accepted', 'declined', 'expired')", name="ck_motor_plan_suggestions_status"),
    )
    op.create_index("ix_motor_plan_suggestions_tenant_id", "motor_plan_suggestions", ["tenant_id"])
    op.create_index("ix_motor_plan_suggestions_requirement_id", "motor_plan_suggestions", ["requirement_id"])
    op.create_index("ix_motor_plan_suggestions_plan_id", "motor_plan_suggestions", ["plan_id"])
    op.create_index("ix_motor_plan_suggestions_customer_id", "motor_plan_suggestions", ["customer_id"])
    op.create_index("ix_motor_plan_suggestions_deleted_at", "motor_plan_suggestions", ["deleted_at"])
    op.create_index("ix_motor_plan_suggestions_tenant_req", "motor_plan_suggestions", ["tenant_id", "requirement_id"])
    op.create_index("ix_motor_plan_suggestions_tenant_cust", "motor_plan_suggestions", ["tenant_id", "customer_id"])
    op.create_index("ix_motor_plan_suggestions_tenant_status", "motor_plan_suggestions", ["tenant_id", "status"])

    # 6. motor_proposals
    op.create_table(
        "motor_proposals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("proposal_number", sa.String(60), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("motor_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("vehicle_type", sa.String(20), nullable=False),
        sa.Column("fuel_type", sa.String(20), nullable=False),
        sa.Column("registration_number", sa.String(40), nullable=False),
        sa.Column("chassis_number_masked", sa.String(40), nullable=True),
        sa.Column("engine_number_masked", sa.String(40), nullable=True),
        sa.Column("make_model", sa.String(200), nullable=False),
        sa.Column("manufacturing_year", sa.Integer(), nullable=False),
        sa.Column("engine_cc", sa.Integer(), nullable=False),
        sa.Column("zone", sa.String(10), nullable=False),
        sa.Column("idv_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("ncb_percent", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("selected_addons", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("tp_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("od_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("ncb_discount_amount", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("addons_total", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("gst_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("final_annual_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("documents", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("underwriting_status", sa.String(30), nullable=False, server_default="draft"),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("customer_acceptance_status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("decline_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("vehicle_type IN ('two_wheeler', 'private_car', 'commercial')", name="ck_motor_proposals_vehicle_type"),
        sa.CheckConstraint("fuel_type IN ('petrol', 'diesel', 'cng', 'electric', 'hybrid')", name="ck_motor_proposals_fuel_type"),
        sa.CheckConstraint("zone IN ('zone_a', 'zone_b')", name="ck_motor_proposals_zone"),
        sa.CheckConstraint("idv_amount >= 0", name="ck_motor_proposals_idv"),
        sa.CheckConstraint("ncb_percent >= 0 AND ncb_percent <= 50", name="ck_motor_proposals_ncb"),
        sa.CheckConstraint("tp_premium >= 0", name="ck_motor_proposals_tp"),
        sa.CheckConstraint("od_premium >= 0", name="ck_motor_proposals_od"),
        sa.CheckConstraint("ncb_discount_amount >= 0", name="ck_motor_proposals_ncb_disc"),
        sa.CheckConstraint("addons_total >= 0", name="ck_motor_proposals_addons"),
        sa.CheckConstraint("gst_amount >= 0", name="ck_motor_proposals_gst"),
        sa.CheckConstraint("final_annual_premium >= 0", name="ck_motor_proposals_final"),
        sa.CheckConstraint("underwriting_status IN ('draft', 'submitted', 'under_review', 'more_info_requested', 'approved', 'rejected')", name="ck_motor_proposals_uw_status"),
        sa.CheckConstraint("customer_acceptance_status IN ('pending', 'accepted', 'declined')", name="ck_motor_proposals_cust_status"),
    )
    op.create_index("ix_motor_proposals_tenant_id", "motor_proposals", ["tenant_id"])
    op.create_index("ix_motor_proposals_customer_id", "motor_proposals", ["customer_id"])
    op.create_index("ix_motor_proposals_plan_id", "motor_proposals", ["plan_id"])
    op.create_index("ix_motor_proposals_agency_id", "motor_proposals", ["agency_id"])
    op.create_index("ix_motor_proposals_deleted_at", "motor_proposals", ["deleted_at"])
    op.create_index("ix_motor_proposals_tenant_status", "motor_proposals", ["tenant_id", "underwriting_status"])
    op.create_index(
        "uq_motor_proposals_tenant_number_active", "motor_proposals", ["tenant_id", "proposal_number"],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 7. motor_policies
    op.create_table(
        "motor_policies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_number", sa.String(60), nullable=False),
        sa.Column("proposal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("motor_proposals.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("renewal_of_policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("motor_policies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("motor_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("vehicle_type", sa.String(20), nullable=False),
        sa.Column("fuel_type", sa.String(20), nullable=False),
        sa.Column("cover_type", sa.String(20), nullable=False),
        sa.Column("registration_number", sa.String(40), nullable=False),
        sa.Column("chassis_number_masked", sa.String(40), nullable=True),
        sa.Column("engine_number_masked", sa.String(40), nullable=True),
        sa.Column("make_model", sa.String(200), nullable=False),
        sa.Column("manufacturing_year", sa.Integer(), nullable=False),
        sa.Column("engine_cc", sa.Integer(), nullable=False),
        sa.Column("zone", sa.String(10), nullable=False),
        sa.Column("idv_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("ncb_percent", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("compulsory_deductible", sa.Numeric(14, 2), nullable=False, server_default="1000.00"),
        sa.Column("selected_addons", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("exclusions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("annual_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("free_look_end_date", sa.Date(), nullable=True),
        sa.Column("grace_period_end_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="pending_payment"),
        sa.Column("payment_status", sa.String(30), nullable=False, server_default="pending"),
        sa.Column("policy_documents", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("vehicle_type IN ('two_wheeler', 'private_car', 'commercial')", name="ck_motor_policies_vehicle_type"),
        sa.CheckConstraint("fuel_type IN ('petrol', 'diesel', 'cng', 'electric', 'hybrid')", name="ck_motor_policies_fuel_type"),
        sa.CheckConstraint("cover_type IN ('third_party', 'own_damage', 'comprehensive')", name="ck_motor_policies_cover_type"),
        sa.CheckConstraint("zone IN ('zone_a', 'zone_b')", name="ck_motor_policies_zone"),
        sa.CheckConstraint("idv_amount >= 0", name="ck_motor_policies_idv"),
        sa.CheckConstraint("ncb_percent >= 0 AND ncb_percent <= 50", name="ck_motor_policies_ncb"),
        sa.CheckConstraint("compulsory_deductible >= 0", name="ck_motor_policies_deductible"),
        sa.CheckConstraint("annual_premium >= 0", name="ck_motor_policies_annual_premium"),
        sa.CheckConstraint("end_date >= start_date", name="ck_motor_policies_dates"),
        sa.CheckConstraint("status IN ('pending_payment', 'active', 'grace_period', 'lapsed', 'cancelled')", name="ck_motor_policies_status"),
        sa.CheckConstraint("payment_status IN ('pending', 'under_verification', 'verified', 'rejected')", name="ck_motor_policies_payment_status"),
    )
    op.create_index("ix_motor_policies_tenant_id", "motor_policies", ["tenant_id"])
    op.create_index("ix_motor_policies_customer_id", "motor_policies", ["customer_id"])
    op.create_index("ix_motor_policies_plan_id", "motor_policies", ["plan_id"])
    op.create_index("ix_motor_policies_agency_id", "motor_policies", ["agency_id"])
    op.create_index("ix_motor_policies_deleted_at", "motor_policies", ["deleted_at"])
    op.create_index("ix_motor_policies_tenant_status", "motor_policies", ["tenant_id", "status"])
    op.create_index(
        "uq_motor_policies_tenant_number_active", "motor_policies", ["tenant_id", "policy_number"],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "uq_motor_policies_proposal_active", "motor_policies", ["proposal_id"],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 8. motor_policy_payments
    op.create_table(
        "motor_policy_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("motor_policies.id", ondelete="CASCADE"), nullable=False),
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
        sa.CheckConstraint("amount > 0", name="ck_motor_policy_payments_amount"),
        sa.CheckConstraint("payment_mode IN ('upi', 'neft', 'rtgs', 'card', 'cash', 'cheque', 'online')", name="ck_motor_policy_payments_mode"),
        sa.CheckConstraint("status IN ('under_verification', 'verified', 'rejected')", name="ck_motor_policy_payments_status"),
    )
    op.create_index("ix_motor_policy_payments_tenant_id", "motor_policy_payments", ["tenant_id"])
    op.create_index("ix_motor_policy_payments_policy_id", "motor_policy_payments", ["policy_id"])
    op.create_index("ix_motor_policy_payments_deleted_at", "motor_policy_payments", ["deleted_at"])
    op.create_index("ix_motor_policy_payments_tenant_policy", "motor_policy_payments", ["tenant_id", "policy_id"])
    op.create_index("ix_motor_policy_payments_tenant_status", "motor_policy_payments", ["tenant_id", "status"])

    # 9. motor_policy_endorsements
    op.create_table(
        "motor_policy_endorsements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("endorsement_number", sa.String(60), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("motor_policies.id", ondelete="CASCADE"), nullable=False),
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
        sa.CheckConstraint("source IN ('staff', 'portal')", name="ck_motor_policy_endorsements_source"),
        sa.CheckConstraint("endorsement_type IN ('ownership_transfer', 'ncb_correction', 'addon_update', 'contact_update', 'other')", name="ck_motor_policy_endorsements_type"),
        sa.CheckConstraint("status IN ('requested', 'approved', 'rejected')", name="ck_motor_policy_endorsements_status"),
    )
    op.create_index("ix_motor_policy_endorsements_tenant_id", "motor_policy_endorsements", ["tenant_id"])
    op.create_index("ix_motor_policy_endorsements_policy_id", "motor_policy_endorsements", ["policy_id"])
    op.create_index("ix_motor_policy_endorsements_customer_id", "motor_policy_endorsements", ["customer_id"])
    op.create_index("ix_motor_policy_endorsements_deleted_at", "motor_policy_endorsements", ["deleted_at"])
    op.create_index("ix_motor_policy_endorsements_tenant_policy", "motor_policy_endorsements", ["tenant_id", "policy_id"])
    op.create_index("ix_motor_policy_endorsements_tenant_status", "motor_policy_endorsements", ["tenant_id", "status"])
    op.create_index(
        "uq_motor_policy_endorsements_tenant_number_active", "motor_policy_endorsements", ["tenant_id", "endorsement_number"],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 10. motor_commission_ledger
    op.create_table(
        "motor_commission_ledger",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("motor_policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("motor_policy_payments.id", ondelete="SET NULL"), nullable=True),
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
        sa.CheckConstraint("commission_rate_percent >= 0 AND commission_rate_percent <= 100", name="ck_motor_comm_ledger_rate"),
        sa.CheckConstraint("base_ex_gst_amount >= 0", name="ck_motor_comm_ledger_base"),
        sa.CheckConstraint("commission_amount >= 0", name="ck_motor_comm_ledger_amount"),
        sa.CheckConstraint("status IN ('pending', 'paid')", name="ck_motor_comm_ledger_status"),
    )
    op.create_index("ix_motor_comm_ledger_tenant_id", "motor_commission_ledger", ["tenant_id"])
    op.create_index("ix_motor_comm_ledger_policy_id", "motor_commission_ledger", ["policy_id"])
    op.create_index("ix_motor_comm_ledger_payment_id", "motor_commission_ledger", ["payment_id"])
    op.create_index("ix_motor_comm_ledger_agency_id", "motor_commission_ledger", ["agency_id"])
    op.create_index("ix_motor_comm_ledger_deleted_at", "motor_commission_ledger", ["deleted_at"])
    op.create_index("ix_motor_comm_ledger_tenant_policy", "motor_commission_ledger", ["tenant_id", "policy_id"])
    op.create_index("ix_motor_comm_ledger_tenant_status", "motor_commission_ledger", ["tenant_id", "status"])

    # 11. motor_claims
    op.create_table(
        "motor_claims",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_number", sa.String(60), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("motor_policies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("claim_type", sa.String(30), nullable=False),
        sa.Column("reported_via", sa.String(20), nullable=False, server_default="walk_in"),
        sa.Column("reporter_name", sa.String(200), nullable=False),
        sa.Column("reporter_relation", sa.String(60), nullable=False),
        sa.Column("reporter_email", sa.String(255), nullable=True),
        sa.Column("incident_date", sa.Date(), nullable=False),
        sa.Column("incident_location", sa.String(255), nullable=True),
        sa.Column("incident_description", sa.Text(), nullable=True),
        sa.Column("garage_name", sa.String(200), nullable=True),
        sa.Column("is_cashless", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("estimated_repair_amount", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("depreciation_deduction", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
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
        sa.CheckConstraint("claim_type IN ('accident', 'theft', 'third_party', 'natural_calamity')", name="ck_motor_claims_type"),
        sa.CheckConstraint("reported_via IN ('walk_in', 'portal')", name="ck_motor_claims_reported_via"),
        sa.CheckConstraint("estimated_repair_amount >= 0", name="ck_motor_claims_estimated"),
        sa.CheckConstraint("depreciation_deduction >= 0", name="ck_motor_claims_depreciation"),
        sa.CheckConstraint("deductible_applied >= 0", name="ck_motor_claims_deductible"),
        sa.CheckConstraint("approved_amount IS NULL OR approved_amount >= 0", name="ck_motor_claims_approved"),
        sa.CheckConstraint("status IN ('intimated', 'documents_submitted', 'under_review', 'query_raised', 'approved', 'rejected', 'settled')", name="ck_motor_claims_status"),
    )
    op.create_index("ix_motor_claims_tenant_id", "motor_claims", ["tenant_id"])
    op.create_index("ix_motor_claims_policy_id", "motor_claims", ["policy_id"])
    op.create_index("ix_motor_claims_deleted_at", "motor_claims", ["deleted_at"])
    op.create_index("ix_motor_claims_tenant_status", "motor_claims", ["tenant_id", "status"])
    op.create_index(
        "uq_motor_claims_tenant_number_active", "motor_claims", ["tenant_id", "claim_number"],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 12. motor_claim_history
    op.create_table(
        "motor_claim_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("motor_claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_status", sa.String(30), nullable=True),
        sa.Column("to_status", sa.String(30), nullable=False),
        sa.Column("changed_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_motor_claim_history_tenant_id", "motor_claim_history", ["tenant_id"])
    op.create_index("ix_motor_claim_history_claim_id", "motor_claim_history", ["claim_id"])
    op.create_index("ix_motor_claim_history_tenant_claim", "motor_claim_history", ["tenant_id", "claim_id"])


def downgrade() -> None:
    for tbl in (
        "motor_claim_history",
        "motor_claims",
        "motor_commission_ledger",
        "motor_policy_endorsements",
        "motor_policy_payments",
        "motor_policies",
        "motor_proposals",
        "motor_plan_suggestions",
        "motor_requirements",
        "motor_plan_addons",
        "motor_plan_rates",
        "motor_plans",
    ):
        op.drop_table(tbl)
