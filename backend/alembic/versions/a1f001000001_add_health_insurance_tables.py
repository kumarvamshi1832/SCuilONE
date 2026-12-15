"""add health insurance foundation tables

Revision ID: a1f001000001
Revises: z0a1b2c3d4e5
Create Date: 2026-12-14 12:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "a1f001000001"
down_revision: Union[str, Sequence[str], None] = "z0a1b2c3d4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ins_insurer_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("company_name", sa.String(length=200), nullable=False),
        sa.Column("irdai_registration_no", sa.String(length=80), nullable=False),
        sa.Column("claims_phone", sa.String(length=30), nullable=True),
        sa.Column("claims_email", sa.String(length=255), nullable=True),
        sa.Column("grievance_email", sa.String(length=255), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("gst_number", sa.String(length=40), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ins_insurer_profiles_deleted_at", "ins_insurer_profiles", ["deleted_at"])
    op.create_index("ix_ins_insurer_profiles_tenant_id", "ins_insurer_profiles", ["tenant_id"])
    op.create_index(
        "uq_ins_insurer_profiles_tenant_active",
        "ins_insurer_profiles",
        ["tenant_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "ins_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("plan_code", sa.String(length=60), nullable=False),
        sa.Column("plan_type", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        sa.Column("min_entry_age", sa.Integer(), server_default="18", nullable=False),
        sa.Column("max_entry_age", sa.Integer(), server_default="65", nullable=False),
        sa.Column("sum_insured_options", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("tenure_options", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("initial_waiting_days", sa.Integer(), server_default="30", nullable=False),
        sa.Column("ped_waiting_months", sa.Integer(), server_default="36", nullable=False),
        sa.Column("specific_disease_waiting_months", sa.Integer(), server_default="24", nullable=False),
        sa.Column("copay_percent", sa.Numeric(precision=5, scale=2), server_default="0.00", nullable=False),
        sa.Column("copay_from_age", sa.Integer(), nullable=True),
        sa.Column("room_rent_cap_percent", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("icu_cap_percent", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("proportionate_deduction", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("proportionate_categories", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("floater_discount_percent", sa.Numeric(precision=5, scale=2), server_default="0.00", nullable=False),
        sa.Column("gst_percent", sa.Numeric(precision=5, scale=2), server_default="18.00", nullable=False),
        sa.Column("sub_limits", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("exclusions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("plan_type IN ('individual', 'family_floater', 'senior_citizen', 'top_up')", name="ck_ins_plans_type"),
        sa.CheckConstraint("status IN ('draft', 'active', 'retired')", name="ck_ins_plans_status"),
        sa.CheckConstraint("min_entry_age >= 0 AND max_entry_age >= min_entry_age", name="ck_ins_plans_entry_age"),
        sa.CheckConstraint("copay_percent >= 0 AND copay_percent <= 100", name="ck_ins_plans_copay_pct"),
        sa.CheckConstraint("room_rent_cap_percent IS NULL OR (room_rent_cap_percent >= 0 AND room_rent_cap_percent <= 100)", name="ck_ins_plans_room_cap_pct"),
        sa.CheckConstraint("icu_cap_percent IS NULL OR (icu_cap_percent >= 0 AND icu_cap_percent <= 100)", name="ck_ins_plans_icu_cap_pct"),
        sa.CheckConstraint("floater_discount_percent >= 0 AND floater_discount_percent <= 100", name="ck_ins_plans_floater_pct"),
        sa.CheckConstraint("gst_percent >= 0 AND gst_percent <= 100", name="ck_ins_plans_gst_pct"),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ins_plans_deleted_at", "ins_plans", ["deleted_at"])
    op.create_index("ix_ins_plans_tenant_id", "ins_plans", ["tenant_id"])
    op.create_index("ix_ins_plans_tenant_status", "ins_plans", ["tenant_id", "status"])
    op.create_index(
        "uq_ins_plans_tenant_code_active",
        "ins_plans",
        ["tenant_id", "plan_code"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "ins_plan_riders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("premium_type", sa.String(length=20), server_default="flat", nullable=False),
        sa.Column("premium_value", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("min_age", sa.Integer(), nullable=True),
        sa.Column("max_age", sa.Integer(), nullable=True),
        sa.Column("is_mandatory", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("premium_type IN ('flat', 'percent')", name="ck_ins_riders_premium_type"),
        sa.CheckConstraint("premium_value >= 0", name="ck_ins_riders_premium_val"),
        sa.CheckConstraint("min_age IS NULL OR max_age IS NULL OR min_age <= max_age", name="ck_ins_riders_age_range"),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["plan_id"], ["ins_plans.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ins_plan_riders_deleted_at", "ins_plan_riders", ["deleted_at"])
    op.create_index("ix_ins_plan_riders_plan_id", "ins_plan_riders", ["plan_id"])
    op.create_index("ix_ins_plan_riders_tenant_id", "ins_plan_riders", ["tenant_id"])
    op.create_index("ix_ins_riders_tenant_plan", "ins_plan_riders", ["tenant_id", "plan_id"])

    op.create_table(
        "ins_premium_rates",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("age_min", sa.Integer(), nullable=False),
        sa.Column("age_max", sa.Integer(), nullable=False),
        sa.Column("city_tier", sa.Integer(), nullable=False),
        sa.Column("sum_insured", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("tenure_years", sa.Integer(), nullable=False),
        sa.Column("base_premium", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("age_min >= 0 AND age_min <= age_max", name="ck_ins_rates_age_range"),
        sa.CheckConstraint("city_tier >= 1 AND city_tier <= 3", name="ck_ins_rates_city_tier"),
        sa.CheckConstraint("tenure_years >= 1", name="ck_ins_rates_tenure"),
        sa.CheckConstraint("sum_insured > 0", name="ck_ins_rates_sum_insured"),
        sa.CheckConstraint("base_premium >= 0", name="ck_ins_rates_base_premium"),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["plan_id"], ["ins_plans.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ins_premium_rates_deleted_at", "ins_premium_rates", ["deleted_at"])
    op.create_index("ix_ins_premium_rates_plan_id", "ins_premium_rates", ["plan_id"])
    op.create_index("ix_ins_premium_rates_tenant_id", "ins_premium_rates", ["tenant_id"])
    op.create_index("ix_ins_rates_tenant_plan", "ins_premium_rates", ["tenant_id", "plan_id"])
    op.create_index(
        "uq_ins_rates_natural_key_active",
        "ins_premium_rates",
        ["plan_id", "age_min", "age_max", "city_tier", "sum_insured", "tenure_years"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "ins_hospital_network",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("hospital_code", sa.String(length=60), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=100), nullable=False),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("is_cashless", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("specialties", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("empanelled_from", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ins_hospital_network_deleted_at", "ins_hospital_network", ["deleted_at"])
    op.create_index("ix_ins_hospital_network_tenant_id", "ins_hospital_network", ["tenant_id"])
    op.create_index("ix_ins_hospitals_tenant_city", "ins_hospital_network", ["tenant_id", "city"])
    op.create_index(
        "uq_ins_hospitals_tenant_code_active",
        "ins_hospital_network",
        ["tenant_id", "hospital_code"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "ins_agency_plan_commissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("company_agency_connection_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("first_year_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("renewal_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("first_year_percent >= 0 AND first_year_percent <= 100", name="ck_ins_comm_first_yr_pct"),
        sa.CheckConstraint("renewal_percent >= 0 AND renewal_percent <= 100", name="ck_ins_comm_renewal_pct"),
        sa.ForeignKeyConstraint(["company_agency_connection_id"], ["company_agency_connections.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["plan_id"], ["ins_plans.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ins_agency_plan_commissions_company_agency_connection_id", "ins_agency_plan_commissions", ["company_agency_connection_id"])
    op.create_index("ix_ins_agency_plan_commissions_deleted_at", "ins_agency_plan_commissions", ["deleted_at"])
    op.create_index("ix_ins_agency_plan_commissions_plan_id", "ins_agency_plan_commissions", ["plan_id"])
    op.create_index("ix_ins_agency_plan_commissions_tenant_id", "ins_agency_plan_commissions", ["tenant_id"])
    op.create_index("ix_ins_comm_tenant_plan", "ins_agency_plan_commissions", ["tenant_id", "plan_id"])
    op.create_index(
        "uq_ins_comm_conn_plan_eff_active",
        "ins_agency_plan_commissions",
        ["company_agency_connection_id", "plan_id", "effective_from"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "ins_customers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("dob", sa.Date(), nullable=True),
        sa.Column("gender", sa.String(length=20), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("pincode", sa.String(length=20), nullable=True),
        sa.Column("city_tier", sa.Integer(), nullable=True),
        sa.Column("pan", sa.String(length=20), nullable=True),
        sa.Column("id_type", sa.String(length=40), nullable=True),
        sa.Column("id_number_masked", sa.String(length=4), nullable=True),
        sa.Column("kyc_status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("source_agency_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("kyc_status IN ('pending', 'verified', 'rejected')", name="ck_ins_customers_kyc_status"),
        sa.CheckConstraint("city_tier IS NULL OR (city_tier >= 1 AND city_tier <= 3)", name="ck_ins_customers_city_tier"),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["source_agency_id"], ["agencies.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ins_customers_deleted_at", "ins_customers", ["deleted_at"])
    op.create_index("ix_ins_customers_tenant_agency", "ins_customers", ["tenant_id", "source_agency_id"])
    op.create_index("ix_ins_customers_tenant_id", "ins_customers", ["tenant_id"])
    op.create_index("ix_ins_customers_tenant_phone", "ins_customers", ["tenant_id", "phone"])
    op.create_index(
        "uq_ins_customers_tenant_phone_active",
        "ins_customers",
        ["tenant_id", "phone"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "ins_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("relation", sa.String(length=20), nullable=False),
        sa.Column("dob", sa.Date(), nullable=False),
        sa.Column("gender", sa.String(length=20), nullable=True),
        sa.Column("height_cm", sa.Integer(), nullable=True),
        sa.Column("weight_kg", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("is_smoker", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("relation IN ('self', 'spouse', 'son', 'daughter', 'father', 'mother')", name="ck_ins_members_relation"),
        sa.ForeignKeyConstraint(["customer_id"], ["ins_customers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ins_members_customer_id", "ins_members", ["customer_id"])
    op.create_index("ix_ins_members_deleted_at", "ins_members", ["deleted_at"])
    op.create_index("ix_ins_members_tenant_customer", "ins_members", ["tenant_id", "customer_id"])
    op.create_index("ix_ins_members_tenant_id", "ins_members", ["tenant_id"])

    op.create_table(
        "ins_member_conditions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("condition_name", sa.String(length=200), nullable=False),
        sa.Column("since_year", sa.Integer(), nullable=True),
        sa.Column("on_medication", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["member_id"], ["ins_members.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ins_member_cond_tenant_member", "ins_member_conditions", ["tenant_id", "member_id"])
    op.create_index("ix_ins_member_conditions_deleted_at", "ins_member_conditions", ["deleted_at"])
    op.create_index("ix_ins_member_conditions_member_id", "ins_member_conditions", ["member_id"])
    op.create_index("ix_ins_member_conditions_tenant_id", "ins_member_conditions", ["tenant_id"])

    op.create_table(
        "ins_leads",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lead_number", sa.String(length=60), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assigned_to", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("interested_plan_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("sum_insured_wanted", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("budget", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("priority", sa.String(length=20), server_default="medium", nullable=False),
        sa.Column("status", sa.String(length=30), server_default="new", nullable=False),
        sa.Column("lost_reason", sa.Text(), nullable=True),
        sa.Column("next_followup_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("source IN ('call', 'walk_in', 'website', 'referral', 'agency')", name="ck_ins_leads_source"),
        sa.CheckConstraint("status IN ('new', 'contacted', 'qualified', 'proposal_sent', 'won', 'lost')", name="ck_ins_leads_status"),
        sa.ForeignKeyConstraint(["agency_id"], ["agencies.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["customer_id"], ["ins_customers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["interested_plan_id"], ["ins_plans.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ins_leads_deleted_at", "ins_leads", ["deleted_at"])
    op.create_index("ix_ins_leads_tenant_agency", "ins_leads", ["tenant_id", "agency_id"])
    op.create_index("ix_ins_leads_tenant_assigned", "ins_leads", ["tenant_id", "assigned_to"])
    op.create_index("ix_ins_leads_tenant_followup", "ins_leads", ["tenant_id", "next_followup_at"])
    op.create_index("ix_ins_leads_tenant_id", "ins_leads", ["tenant_id"])
    op.create_index("ix_ins_leads_tenant_status", "ins_leads", ["tenant_id", "status"])
    op.create_index(
        "uq_ins_leads_tenant_number_active",
        "ins_leads",
        ["tenant_id", "lead_number"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "ins_lead_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["lead_id"], ["ins_leads.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["member_id"], ["ins_members.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ins_lead_members_deleted_at", "ins_lead_members", ["deleted_at"])
    op.create_index("ix_ins_lead_members_lead_id", "ins_lead_members", ["lead_id"])
    op.create_index("ix_ins_lead_members_member_id", "ins_lead_members", ["member_id"])
    op.create_index("ix_ins_lead_members_tenant_id", "ins_lead_members", ["tenant_id"])
    op.create_index("ix_ins_lead_members_tenant_lead", "ins_lead_members", ["tenant_id", "lead_id"])
    op.create_index(
        "uq_ins_lead_members_active",
        "ins_lead_members",
        ["lead_id", "member_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "ins_lead_activities",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("outcome", sa.String(length=120), nullable=True),
        sa.Column("done_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("done_at", sa.DateTime(), nullable=False),
        sa.Column("next_followup_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("type IN ('call', 'whatsapp', 'meeting', 'note')", name="ck_ins_lead_act_type"),
        sa.ForeignKeyConstraint(["deleted_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["done_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["lead_id"], ["ins_leads.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ins_lead_act_tenant_lead", "ins_lead_activities", ["tenant_id", "lead_id"])
    op.create_index("ix_ins_lead_activities_deleted_at", "ins_lead_activities", ["deleted_at"])
    op.create_index("ix_ins_lead_activities_lead_id", "ins_lead_activities", ["lead_id"])
    op.create_index("ix_ins_lead_activities_tenant_id", "ins_lead_activities", ["tenant_id"])


def downgrade() -> None:
    op.drop_index("ix_ins_lead_activities_tenant_id", table_name="ins_lead_activities")
    op.drop_index("ix_ins_lead_activities_lead_id", table_name="ins_lead_activities")
    op.drop_index("ix_ins_lead_activities_deleted_at", table_name="ins_lead_activities")
    op.drop_index("ix_ins_lead_act_tenant_lead", table_name="ins_lead_activities")
    op.drop_table("ins_lead_activities")

    op.drop_index("uq_ins_lead_members_active", table_name="ins_lead_members")
    op.drop_index("ix_ins_lead_members_tenant_lead", table_name="ins_lead_members")
    op.drop_index("ix_ins_lead_members_tenant_id", table_name="ins_lead_members")
    op.drop_index("ix_ins_lead_members_member_id", table_name="ins_lead_members")
    op.drop_index("ix_ins_lead_members_lead_id", table_name="ins_lead_members")
    op.drop_index("ix_ins_lead_members_deleted_at", table_name="ins_lead_members")
    op.drop_table("ins_lead_members")

    op.drop_index("uq_ins_leads_tenant_number_active", table_name="ins_leads")
    op.drop_index("ix_ins_leads_tenant_status", table_name="ins_leads")
    op.drop_index("ix_ins_leads_tenant_id", table_name="ins_leads")
    op.drop_index("ix_ins_leads_tenant_followup", table_name="ins_leads")
    op.drop_index("ix_ins_leads_tenant_assigned", table_name="ins_leads")
    op.drop_index("ix_ins_leads_tenant_agency", table_name="ins_leads")
    op.drop_index("ix_ins_leads_deleted_at", table_name="ins_leads")
    op.drop_table("ins_leads")

    op.drop_index("ix_ins_member_conditions_tenant_id", table_name="ins_member_conditions")
    op.drop_index("ix_ins_member_conditions_member_id", table_name="ins_member_conditions")
    op.drop_index("ix_ins_member_conditions_deleted_at", table_name="ins_member_conditions")
    op.drop_index("ix_ins_member_cond_tenant_member", table_name="ins_member_conditions")
    op.drop_table("ins_member_conditions")

    op.drop_index("ix_ins_members_tenant_id", table_name="ins_members")
    op.drop_index("ix_ins_members_tenant_customer", table_name="ins_members")
    op.drop_index("ix_ins_members_deleted_at", table_name="ins_members")
    op.drop_index("ix_ins_members_customer_id", table_name="ins_members")
    op.drop_table("ins_members")

    op.drop_index("uq_ins_customers_tenant_phone_active", table_name="ins_customers")
    op.drop_index("ix_ins_customers_tenant_phone", table_name="ins_customers")
    op.drop_index("ix_ins_customers_tenant_id", table_name="ins_customers")
    op.drop_index("ix_ins_customers_tenant_agency", table_name="ins_customers")
    op.drop_index("ix_ins_customers_deleted_at", table_name="ins_customers")
    op.drop_table("ins_customers")

    op.drop_index("uq_ins_comm_conn_plan_eff_active", table_name="ins_agency_plan_commissions")
    op.drop_index("ix_ins_comm_tenant_plan", table_name="ins_agency_plan_commissions")
    op.drop_index("ix_ins_agency_plan_commissions_tenant_id", table_name="ins_agency_plan_commissions")
    op.drop_index("ix_ins_agency_plan_commissions_plan_id", table_name="ins_agency_plan_commissions")
    op.drop_index("ix_ins_agency_plan_commissions_deleted_at", table_name="ins_agency_plan_commissions")
    op.drop_index("ix_ins_agency_plan_commissions_company_agency_connection_id", table_name="ins_agency_plan_commissions")
    op.drop_table("ins_agency_plan_commissions")

    op.drop_index("uq_ins_hospitals_tenant_code_active", table_name="ins_hospital_network")
    op.drop_index("ix_ins_hospitals_tenant_city", table_name="ins_hospital_network")
    op.drop_index("ix_ins_hospital_network_tenant_id", table_name="ins_hospital_network")
    op.drop_index("ix_ins_hospital_network_deleted_at", table_name="ins_hospital_network")
    op.drop_table("ins_hospital_network")

    op.drop_index("uq_ins_rates_natural_key_active", table_name="ins_premium_rates")
    op.drop_index("ix_ins_rates_tenant_plan", table_name="ins_premium_rates")
    op.drop_index("ix_ins_premium_rates_tenant_id", table_name="ins_premium_rates")
    op.drop_index("ix_ins_premium_rates_plan_id", table_name="ins_premium_rates")
    op.drop_index("ix_ins_premium_rates_deleted_at", table_name="ins_premium_rates")
    op.drop_table("ins_premium_rates")

    op.drop_index("ix_ins_riders_tenant_plan", table_name="ins_plan_riders")
    op.drop_index("ix_ins_plan_riders_tenant_id", table_name="ins_plan_riders")
    op.drop_index("ix_ins_plan_riders_plan_id", table_name="ins_plan_riders")
    op.drop_index("ix_ins_plan_riders_deleted_at", table_name="ins_plan_riders")
    op.drop_table("ins_plan_riders")

    op.drop_index("uq_ins_plans_tenant_code_active", table_name="ins_plans")
    op.drop_index("ix_ins_plans_tenant_status", table_name="ins_plans")
    op.drop_index("ix_ins_plans_tenant_id", table_name="ins_plans")
    op.drop_index("ix_ins_plans_deleted_at", table_name="ins_plans")
    op.drop_table("ins_plans")

    op.drop_index("uq_ins_insurer_profiles_tenant_active", table_name="ins_insurer_profiles")
    op.drop_index("ix_ins_insurer_profiles_tenant_id", table_name="ins_insurer_profiles")
    op.drop_index("ix_ins_insurer_profiles_deleted_at", table_name="ins_insurer_profiles")
    op.drop_table("ins_insurer_profiles")
