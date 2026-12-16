"""Day 3 Health Insurance proposals, policies, payments, claims, and quote expiry.

Revision ID: a1f001000005
Revises: a1f001000004
Create Date: 2026-12-16
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1f001000005"
down_revision = "a1f001000004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ins_plan_suggestions", sa.Column("valid_until", sa.DateTime(), nullable=True))

    op.create_table(
        "ins_proposals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("proposal_number", sa.String(length=60), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requirement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_plan_requirements.id", ondelete="SET NULL"), nullable=True),
        sa.Column("suggestion_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_plan_suggestions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("deal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("deals.id", ondelete="SET NULL"), nullable=True),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("underwriter_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("base_payable", sa.Numeric(14, 2), nullable=False),
        sa.Column("loading_percent", sa.Numeric(5, 2), nullable=False, server_default="0.00"),
        sa.Column("loading_amount", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("final_payable", sa.Numeric(14, 2), nullable=False),
        sa.Column("form_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("medical_declaration", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("documents", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("exclusions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("underwriting_status", sa.String(length=30), nullable=False, server_default="draft"),
        sa.Column("underwriter_notes", sa.Text(), nullable=True),
        sa.Column("more_info_request", sa.Text(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "underwriting_status IN ('draft', 'submitted', 'under_review', 'more_info_requested', 'approved', 'rejected')",
            name="ck_ins_proposals_uw_status",
        ),
        sa.CheckConstraint("base_payable >= 0", name="ck_ins_proposals_base_payable"),
        sa.CheckConstraint("loading_percent >= 0 AND loading_percent <= 100", name="ck_ins_proposals_loading_pct"),
        sa.CheckConstraint("loading_amount >= 0", name="ck_ins_proposals_loading_amt"),
        sa.CheckConstraint("final_payable >= 0", name="ck_ins_proposals_final_payable"),
    )
    op.create_index("ix_ins_proposals_tenant_id", "ins_proposals", ["tenant_id"])
    op.create_index("ix_ins_proposals_deleted_at", "ins_proposals", ["deleted_at"])
    op.create_index(
        "uq_ins_proposals_tenant_number_active",
        "ins_proposals",
        ["tenant_id", "proposal_number"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index("ix_ins_proposals_tenant_status", "ins_proposals", ["tenant_id", "underwriting_status"])
    op.create_index("ix_ins_proposals_tenant_customer", "ins_proposals", ["tenant_id", "customer_id"])
    op.create_index("ix_ins_proposals_tenant_agency", "ins_proposals", ["tenant_id", "agency_id"])

    op.create_table(
        "ins_policies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_number", sa.String(length=60), nullable=False),
        sa.Column("proposal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_proposals.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("deal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("deals.id", ondelete="SET NULL"), nullable=True),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sum_insured", sa.Numeric(14, 2), nullable=False),
        sa.Column("remaining_sum_insured", sa.Numeric(14, 2), nullable=False),
        sa.Column("total_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("loading_percent", sa.Numeric(5, 2), nullable=False, server_default="0.00"),
        sa.Column("exclusions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("sub_limits", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("copay_percent", sa.Numeric(5, 2), nullable=False, server_default="0.00"),
        sa.Column("copay_from_age", sa.Integer(), nullable=True),
        sa.Column("room_rent_cap_percent", sa.Numeric(5, 2), nullable=True),
        sa.Column("icu_cap_percent", sa.Numeric(5, 2), nullable=True),
        sa.Column("proportionate_deduction", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("initial_waiting_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("ped_waiting_months", sa.Integer(), nullable=False, server_default="36"),
        sa.Column("specific_disease_waiting_months", sa.Integer(), nullable=False, server_default="24"),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("free_look_end_date", sa.Date(), nullable=True),
        sa.Column("nominee_name", sa.String(length=200), nullable=True),
        sa.Column("nominee_relation", sa.String(length=50), nullable=True),
        sa.Column("nominee_phone", sa.String(length=30), nullable=True),
        sa.Column("policy_documents", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending_payment"),
        sa.Column("payment_status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("is_free_look_cancel", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("status IN ('pending_payment', 'active', 'grace_period', 'expired', 'cancelled')", name="ck_ins_policies_status"),
        sa.CheckConstraint("payment_status IN ('pending', 'under_verification', 'verified', 'rejected')", name="ck_ins_policies_payment_status"),
        sa.CheckConstraint("sum_insured > 0", name="ck_ins_policies_sum_insured"),
        sa.CheckConstraint("remaining_sum_insured >= 0", name="ck_ins_policies_rem_si"),
        sa.CheckConstraint("total_premium >= 0", name="ck_ins_policies_total_prem"),
        sa.CheckConstraint("loading_percent >= 0 AND loading_percent <= 100", name="ck_ins_policies_loading_pct"),
        sa.CheckConstraint("copay_percent >= 0 AND copay_percent <= 100", name="ck_ins_policies_copay_pct"),
    )
    op.create_index("ix_ins_policies_tenant_id", "ins_policies", ["tenant_id"])
    op.create_index("ix_ins_policies_deleted_at", "ins_policies", ["deleted_at"])
    op.create_index(
        "uq_ins_policies_tenant_number_active",
        "ins_policies",
        ["tenant_id", "policy_number"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "uq_ins_policies_proposal_active",
        "ins_policies",
        ["proposal_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index("ix_ins_policies_tenant_status", "ins_policies", ["tenant_id", "status"])
    op.create_index("ix_ins_policies_tenant_payment", "ins_policies", ["tenant_id", "payment_status"])
    op.create_index("ix_ins_policies_tenant_customer", "ins_policies", ["tenant_id", "customer_id"])

    op.create_table(
        "ins_policy_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_members.id", ondelete="SET NULL"), nullable=True),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("relation", sa.String(length=20), nullable=False),
        sa.Column("dob", sa.Date(), nullable=False),
        sa.Column("gender", sa.String(length=20), nullable=True),
        sa.Column("is_smoker", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("conditions_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("relation IN ('self', 'spouse', 'son', 'daughter', 'father', 'mother')", name="ck_ins_policy_members_relation"),
    )
    op.create_index("ix_ins_policy_members_tenant_id", "ins_policy_members", ["tenant_id"])
    op.create_index("ix_ins_policy_members_deleted_at", "ins_policy_members", ["deleted_at"])
    op.create_index("ix_ins_policy_members_tenant_policy", "ins_policy_members", ["tenant_id", "policy_id"])

    op.create_table(
        "ins_policy_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recorded_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("verified_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("payment_mode", sa.String(length=40), nullable=False),
        sa.Column("reference_number", sa.String(length=120), nullable=False),
        sa.Column("receipt_url", sa.Text(), nullable=True),
        sa.Column("verification_status", sa.String(length=30), nullable=False, server_default="under_verification"),
        sa.Column("verification_notes", sa.Text(), nullable=True),
        sa.Column("paid_at", sa.DateTime(), nullable=False),
        sa.Column("verified_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_ins_policy_pay_amount"),
        sa.CheckConstraint("verification_status IN ('under_verification', 'verified', 'rejected')", name="ck_ins_policy_pay_verif_status"),
    )
    op.create_index("ix_ins_policy_payments_tenant_id", "ins_policy_payments", ["tenant_id"])
    op.create_index("ix_ins_policy_payments_deleted_at", "ins_policy_payments", ["deleted_at"])
    op.create_index("ix_ins_policy_pay_tenant_policy", "ins_policy_payments", ["tenant_id", "policy_id"])
    op.create_index("ix_ins_policy_pay_tenant_status", "ins_policy_payments", ["tenant_id", "verification_status"])

    op.create_table(
        "ins_claims",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_number", sa.String(length=60), nullable=False),
        sa.Column("policy_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_member_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_policy_members.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("hospital_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_hospital_network.id", ondelete="SET NULL"), nullable=True),
        sa.Column("claim_type", sa.String(length=20), nullable=False),
        sa.Column("diagnosis", sa.String(length=300), nullable=False),
        sa.Column("procedure_category", sa.String(length=120), nullable=True),
        sa.Column("is_ped_related", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_specific_disease", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("admission_date", sa.Date(), nullable=False),
        sa.Column("discharge_date", sa.Date(), nullable=True),
        sa.Column("room_rent_per_day", sa.Numeric(14, 2), nullable=True),
        sa.Column("eligible_room_rent_per_day", sa.Numeric(14, 2), nullable=True),
        sa.Column("preauth_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("claimed_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("approved_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("settled_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("breakdown_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("documents", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="submitted"),
        sa.Column("query_message", sa.Text(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("settlement_reference", sa.String(length=120), nullable=True),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("claim_type IN ('cashless', 'reimbursement')", name="ck_ins_claims_type"),
        sa.CheckConstraint("status IN ('submitted', 'under_review', 'query_raised', 'preauth_approved', 'approved', 'rejected', 'settled')", name="ck_ins_claims_status"),
        sa.CheckConstraint("claimed_amount >= 0", name="ck_ins_claims_claimed_amt"),
        sa.CheckConstraint("approved_amount IS NULL OR approved_amount >= 0", name="ck_ins_claims_approved_amt"),
        sa.CheckConstraint("settled_amount IS NULL OR settled_amount >= 0", name="ck_ins_claims_settled_amt"),
    )
    op.create_index("ix_ins_claims_tenant_id", "ins_claims", ["tenant_id"])
    op.create_index("ix_ins_claims_deleted_at", "ins_claims", ["deleted_at"])
    op.create_index(
        "uq_ins_claims_tenant_number_active",
        "ins_claims",
        ["tenant_id", "claim_number"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index("ix_ins_claims_tenant_policy", "ins_claims", ["tenant_id", "policy_id"])
    op.create_index("ix_ins_claims_tenant_status", "ins_claims", ["tenant_id", "status"])

    op.create_table(
        "ins_claim_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_status", sa.String(length=30), nullable=True),
        sa.Column("to_status", sa.String(length=30), nullable=False),
        sa.Column("changed_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ins_claim_status_history_tenant_id", "ins_claim_status_history", ["tenant_id"])
    op.create_index("ix_ins_claim_status_history_deleted_at", "ins_claim_status_history", ["deleted_at"])
    op.create_index("ix_ins_claim_hist_tenant_claim", "ins_claim_status_history", ["tenant_id", "claim_id"])


def downgrade() -> None:
    op.drop_table("ins_claim_status_history")
    op.drop_table("ins_claims")
    op.drop_table("ins_policy_payments")
    op.drop_table("ins_policy_members")
    op.drop_table("ins_policies")
    op.drop_table("ins_proposals")
    op.drop_column("ins_plan_suggestions", "valid_until")
