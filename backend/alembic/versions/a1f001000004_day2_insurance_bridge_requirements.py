"""Day 2 Health Insurance bridge columns, plan requirements, and plan suggestions.

Revision ID: a1f001000004
Revises: a1f001000003
Create Date: 2026-12-15
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1f001000004"
down_revision = "a1f001000003"
branch_labels = None
depends_on = None

_BRIDGE_COLS = ("contact_id", "account_id", "deal_id", "core_lead_id")


def upgrade() -> None:
    # 1. Make ins_customers.phone nullable for email-only converted Contacts
    op.alter_column("ins_customers", "phone", existing_type=sa.String(length=30), nullable=True)

    # 2. Bridge FKs on ins_customers and ins_leads
    for tbl, pfx in (("ins_customers", "ins_cust"), ("ins_leads", "ins_leads")):
        op.add_column(tbl, sa.Column("contact_id", postgresql.UUID(as_uuid=True), nullable=True))
        op.add_column(tbl, sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=True))
        op.add_column(tbl, sa.Column("deal_id", postgresql.UUID(as_uuid=True), nullable=True))
        op.add_column(tbl, sa.Column("core_lead_id", postgresql.UUID(as_uuid=True), nullable=True))

        op.create_foreign_key(f"fk_{pfx}_contact_id", tbl, "contacts", ["contact_id"], ["id"], ondelete="SET NULL")
        op.create_foreign_key(f"fk_{pfx}_account_id", tbl, "accounts", ["account_id"], ["id"], ondelete="SET NULL")
        op.create_foreign_key(f"fk_{pfx}_deal_id", tbl, "deals", ["deal_id"], ["id"], ondelete="SET NULL")
        op.create_foreign_key(f"fk_{pfx}_core_lead_id", tbl, "leads", ["core_lead_id"], ["id"], ondelete="SET NULL")

        for col in _BRIDGE_COLS:
            op.create_index(f"ix_{tbl}_{col}", tbl, [col])

    op.create_index(
        "uq_ins_customers_tenant_contact_active",
        "ins_customers",
        ["tenant_id", "contact_id"],
        unique=True,
        postgresql_where=sa.text("contact_id IS NOT NULL AND deleted_at IS NULL"),
    )
    op.create_index("ix_ins_customers_tenant_core_lead", "ins_customers", ["tenant_id", "core_lead_id"])
    op.create_index("ix_ins_customers_tenant_deal", "ins_customers", ["tenant_id", "deal_id"])
    op.create_index("ix_ins_leads_tenant_core_lead", "ins_leads", ["tenant_id", "core_lead_id"])
    op.create_index("ix_ins_leads_tenant_contact", "ins_leads", ["tenant_id", "contact_id"])
    op.create_index("ix_ins_leads_tenant_deal", "ins_leads", ["tenant_id", "deal_id"])

    # 3. ins_plan_requirements
    op.create_table(
        "ins_plan_requirements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("contact_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("deal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("deals.id", ondelete="SET NULL"), nullable=True),
        sa.Column("portal_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customer_portal_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("plan_type", sa.String(length=30), nullable=False),
        sa.Column("sum_insured_wanted", sa.Numeric(14, 2), nullable=False),
        sa.Column("tenure_years", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("city_tier", sa.Integer(), nullable=False),
        sa.Column("budget_max", sa.Numeric(14, 2), nullable=True),
        sa.Column("member_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="submitted"),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("plan_type IN ('individual', 'family_floater', 'senior_citizen', 'top_up')", name="ck_ins_plan_req_type"),
        sa.CheckConstraint("sum_insured_wanted > 0", name="ck_ins_plan_req_sum_insured"),
        sa.CheckConstraint("tenure_years >= 1", name="ck_ins_plan_req_tenure"),
        sa.CheckConstraint("city_tier >= 1 AND city_tier <= 3", name="ck_ins_plan_req_city_tier"),
        sa.CheckConstraint("budget_max IS NULL OR budget_max >= 0", name="ck_ins_plan_req_budget"),
        sa.CheckConstraint("status IN ('submitted', 'matched', 'quoted', 'closed')", name="ck_ins_plan_req_status"),
    )
    op.create_index("ix_ins_plan_requirements_tenant_id", "ins_plan_requirements", ["tenant_id"])
    op.create_index("ix_ins_plan_requirements_deleted_at", "ins_plan_requirements", ["deleted_at"])
    op.create_index("ix_ins_plan_req_tenant_customer", "ins_plan_requirements", ["tenant_id", "customer_id"])
    op.create_index("ix_ins_plan_req_tenant_status", "ins_plan_requirements", ["tenant_id", "status"])
    op.create_index("ix_ins_plan_req_tenant_contact", "ins_plan_requirements", ["tenant_id", "contact_id"])

    # 4. ins_plan_suggestions
    op.create_table(
        "ins_plan_suggestions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requirement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_plan_requirements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ins_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("suggested_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("estimated_base_premium", sa.Numeric(14, 2), nullable=False),
        sa.Column("riders_total", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("floater_discount", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("gst_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("total_payable", sa.Numeric(14, 2), nullable=False),
        sa.Column("breakdown_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("staff_note", sa.Text(), nullable=True),
        sa.Column("customer_decision", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("customer_decision IN ('pending', 'interested', 'declined')", name="ck_ins_plan_sugg_decision"),
        sa.CheckConstraint("estimated_base_premium >= 0", name="ck_ins_plan_sugg_base"),
        sa.CheckConstraint("riders_total >= 0", name="ck_ins_plan_sugg_riders"),
        sa.CheckConstraint("floater_discount >= 0", name="ck_ins_plan_sugg_discount"),
        sa.CheckConstraint("gst_amount >= 0", name="ck_ins_plan_sugg_gst"),
        sa.CheckConstraint("total_payable >= 0", name="ck_ins_plan_sugg_total"),
    )
    op.create_index("ix_ins_plan_suggestions_tenant_id", "ins_plan_suggestions", ["tenant_id"])
    op.create_index("ix_ins_plan_suggestions_deleted_at", "ins_plan_suggestions", ["deleted_at"])
    op.create_index(
        "uq_ins_plan_sugg_req_plan_active",
        "ins_plan_suggestions",
        ["requirement_id", "plan_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index("ix_ins_plan_sugg_tenant_req", "ins_plan_suggestions", ["tenant_id", "requirement_id"])
    op.create_index("ix_ins_plan_sugg_tenant_decision", "ins_plan_suggestions", ["tenant_id", "customer_decision"])


def downgrade() -> None:
    op.drop_table("ins_plan_suggestions")
    op.drop_table("ins_plan_requirements")

    op.drop_index("ix_ins_leads_tenant_deal", table_name="ins_leads")
    op.drop_index("ix_ins_leads_tenant_contact", table_name="ins_leads")
    op.drop_index("ix_ins_leads_tenant_core_lead", table_name="ins_leads")
    op.drop_index("ix_ins_customers_tenant_deal", table_name="ins_customers")
    op.drop_index("ix_ins_customers_tenant_core_lead", table_name="ins_customers")
    op.drop_index("uq_ins_customers_tenant_contact_active", table_name="ins_customers")

    for tbl, pfx in (("ins_leads", "ins_leads"), ("ins_customers", "ins_cust")):
        for col in reversed(_BRIDGE_COLS):
            op.drop_index(f"ix_{tbl}_{col}", table_name=tbl)
        op.drop_constraint(f"fk_{pfx}_core_lead_id", tbl, type_="foreignkey")
        op.drop_constraint(f"fk_{pfx}_deal_id", tbl, type_="foreignkey")
        op.drop_constraint(f"fk_{pfx}_account_id", tbl, type_="foreignkey")
        op.drop_constraint(f"fk_{pfx}_contact_id", tbl, type_="foreignkey")
        for col in reversed(_BRIDGE_COLS):
            op.drop_column(tbl, col)

    op.execute("UPDATE ins_customers SET phone = '0000000000' WHERE phone IS NULL")
    op.alter_column("ins_customers", "phone", existing_type=sa.String(length=30), nullable=False)
