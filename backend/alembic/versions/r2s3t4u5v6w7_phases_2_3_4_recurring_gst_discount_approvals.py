"""Phases 2, 3 & 4: Recurring billing schedules, India GST compliance, and estimate discount approvals.

Revision ID: r2s3t4u5v6w7
Revises: q1r2s3t4u5v6
Create Date: 2026-12-02 12:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "r2s3t4u5v6w7"
down_revision = "q1r2s3t4u5v6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # =========================================================================
    # PHASE 2: Recurring billing schedules & invoice billing periods
    # =========================================================================
    op.add_column("software_contracts", sa.Column("next_invoice_date", sa.Date(), nullable=True))
    op.add_column(
        "software_contracts",
        sa.Column("auto_send_recurring", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )

    op.add_column("software_amcs", sa.Column("billing_cycle", sa.String(length=20), nullable=True))
    op.add_column("software_amcs", sa.Column("next_invoice_date", sa.Date(), nullable=True))
    op.add_column("software_amcs", sa.Column("recurring_amount", sa.Numeric(14, 2), nullable=True))
    op.add_column(
        "software_amcs",
        sa.Column("auto_send_recurring", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_check_constraint(
        "ck_sw_amcs_billing_cycle",
        "software_amcs",
        "billing_cycle IS NULL OR billing_cycle IN ('Monthly', 'Quarterly', 'Half-Yearly', 'Annual', 'Yearly')",
    )

    op.add_column(
        "software_invoices",
        sa.Column(
            "amc_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("software_amcs.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("software_invoices", sa.Column("billing_period_start", sa.Date(), nullable=True))
    op.add_column("software_invoices", sa.Column("billing_period_end", sa.Date(), nullable=True))
    op.create_check_constraint(
        "ck_software_invoices_billing_period_valid",
        "software_invoices",
        "billing_period_start IS NULL OR billing_period_end IS NULL OR billing_period_end >= billing_period_start",
    )
    op.create_index(
        "uq_software_invoices_active_contract_period",
        "software_invoices",
        ["tenant_id", "software_contract_id", "billing_period_start", "billing_period_end"],
        unique=True,
        postgresql_where=sa.text("status <> 'Void' AND billing_period_start IS NOT NULL AND amc_id IS NULL"),
    )
    op.create_index(
        "uq_software_invoices_active_amc_period",
        "software_invoices",
        ["tenant_id", "amc_id", "billing_period_start", "billing_period_end"],
        unique=True,
        postgresql_where=sa.text("status <> 'Void' AND billing_period_start IS NOT NULL AND amc_id IS NOT NULL"),
    )

    # =========================================================================
    # PHASE 3: India GST compliance
    # =========================================================================
    op.create_table(
        "tenant_tax_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("legal_name", sa.String(length=200), nullable=False),
        sa.Column("gstin", sa.String(length=15), nullable=False),
        sa.Column("state_code", sa.String(length=2), nullable=False),
        sa.Column("registered_address", sa.Text(), nullable=True),
        sa.Column("default_sac_code", sa.String(length=20), nullable=True),
        sa.Column("default_gst_rate", sa.Numeric(5, 2), nullable=False, server_default="18.00"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("tenant_id", name="uq_tenant_tax_profiles_tenant"),
    )
    op.create_index("ix_tenant_tax_profiles_tenant", "tenant_tax_profiles", ["tenant_id"])

    op.add_column("accounts", sa.Column("gstin", sa.String(length=15), nullable=True))
    op.add_column("accounts", sa.Column("billing_state_code", sa.String(length=2), nullable=True))
    op.add_column(
        "accounts",
        sa.Column("is_export_sez_zero_rated", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )

    op.add_column("software_contracts", sa.Column("supplier_gstin", sa.String(length=15), nullable=True))
    op.add_column("software_contracts", sa.Column("customer_gstin", sa.String(length=15), nullable=True))
    op.add_column("software_contracts", sa.Column("place_of_supply", sa.String(length=2), nullable=True))
    op.add_column("software_contracts", sa.Column("tax_regime", sa.String(length=20), nullable=True))

    op.add_column("software_invoices", sa.Column("supplier_gstin", sa.String(length=15), nullable=True))
    op.add_column("software_invoices", sa.Column("customer_gstin", sa.String(length=15), nullable=True))
    op.add_column("software_invoices", sa.Column("place_of_supply", sa.String(length=2), nullable=True))
    op.add_column("software_invoices", sa.Column("tax_regime", sa.String(length=20), nullable=True))
    op.add_column("software_invoices", sa.Column("cgst_amount", sa.Numeric(14, 2), nullable=True))
    op.add_column("software_invoices", sa.Column("sgst_amount", sa.Numeric(14, 2), nullable=True))
    op.add_column("software_invoices", sa.Column("igst_amount", sa.Numeric(14, 2), nullable=True))
    op.add_column("software_invoices", sa.Column("irn", sa.String(length=100), nullable=True))
    op.add_column("software_invoices", sa.Column("ack_number", sa.String(length=100), nullable=True))
    op.create_check_constraint(
        "ck_software_invoices_tax_regime",
        "software_invoices",
        "tax_regime IS NULL OR tax_regime IN ('CGST_SGST', 'IGST', 'ZERO_RATED', 'NONE')",
    )

    op.add_column("software_invoice_items", sa.Column("sac_code", sa.String(length=20), nullable=True))
    op.add_column("software_invoice_items", sa.Column("cgst_amount", sa.Numeric(14, 2), nullable=True))
    op.add_column("software_invoice_items", sa.Column("sgst_amount", sa.Numeric(14, 2), nullable=True))
    op.add_column("software_invoice_items", sa.Column("igst_amount", sa.Numeric(14, 2), nullable=True))

    op.add_column("software_credit_notes", sa.Column("tax_regime", sa.String(length=20), nullable=True))
    op.add_column("software_credit_notes", sa.Column("cgst_amount", sa.Numeric(14, 2), nullable=True))
    op.add_column("software_credit_notes", sa.Column("sgst_amount", sa.Numeric(14, 2), nullable=True))
    op.add_column("software_credit_notes", sa.Column("igst_amount", sa.Numeric(14, 2), nullable=True))

    # =========================================================================
    # PHASE 4: Estimate discount approvals
    # =========================================================================
    op.create_table(
        "software_estimate_approvals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "estimate_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("software_estimates.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("revision_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("requested_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("required_level", sa.String(length=120), nullable=False),
        sa.Column("effective_discount_percent", sa.Numeric(6, 2), nullable=False, server_default="0.00"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="Pending"),
        sa.Column("decided_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "status IN ('Pending', 'Approved', 'Rejected', 'Invalidated')",
            name="ck_software_estimate_approvals_status",
        ),
    )
    op.create_index(
        "ix_sw_est_approvals_tenant_est_rev",
        "software_estimate_approvals",
        ["tenant_id", "estimate_id", "revision_number"],
    )
    op.create_index(
        "ix_sw_est_approvals_tenant_status_level",
        "software_estimate_approvals",
        ["tenant_id", "status", "required_level"],
    )


def downgrade() -> None:
    op.drop_index("ix_sw_est_approvals_tenant_status_level", table_name="software_estimate_approvals")
    op.drop_index("ix_sw_est_approvals_tenant_est_rev", table_name="software_estimate_approvals")
    op.drop_table("software_estimate_approvals")

    op.drop_column("software_credit_notes", "igst_amount")
    op.drop_column("software_credit_notes", "sgst_amount")
    op.drop_column("software_credit_notes", "cgst_amount")
    op.drop_column("software_credit_notes", "tax_regime")

    op.drop_column("software_invoice_items", "igst_amount")
    op.drop_column("software_invoice_items", "sgst_amount")
    op.drop_column("software_invoice_items", "cgst_amount")
    op.drop_column("software_invoice_items", "sac_code")

    op.drop_constraint("ck_software_invoices_tax_regime", "software_invoices", type_="check")
    op.drop_column("software_invoices", "ack_number")
    op.drop_column("software_invoices", "irn")
    op.drop_column("software_invoices", "igst_amount")
    op.drop_column("software_invoices", "sgst_amount")
    op.drop_column("software_invoices", "cgst_amount")
    op.drop_column("software_invoices", "tax_regime")
    op.drop_column("software_invoices", "place_of_supply")
    op.drop_column("software_invoices", "customer_gstin")
    op.drop_column("software_invoices", "supplier_gstin")

    op.drop_column("software_contracts", "tax_regime")
    op.drop_column("software_contracts", "place_of_supply")
    op.drop_column("software_contracts", "customer_gstin")
    op.drop_column("software_contracts", "supplier_gstin")

    op.drop_column("accounts", "is_export_sez_zero_rated")
    op.drop_column("accounts", "billing_state_code")
    op.drop_column("accounts", "gstin")

    op.drop_index("ix_tenant_tax_profiles_tenant", table_name="tenant_tax_profiles")
    op.drop_table("tenant_tax_profiles")

    op.drop_index("uq_software_invoices_active_amc_period", table_name="software_invoices")
    op.drop_index("uq_software_invoices_active_contract_period", table_name="software_invoices")
    op.drop_constraint("ck_software_invoices_billing_period_valid", "software_invoices", type_="check")
    op.drop_column("software_invoices", "billing_period_end")
    op.drop_column("software_invoices", "billing_period_start")
    op.drop_column("software_invoices", "amc_id")

    op.drop_constraint("ck_sw_amcs_billing_cycle", "software_amcs", type_="check")
    op.drop_column("software_amcs", "auto_send_recurring")
    op.drop_column("software_amcs", "recurring_amount")
    op.drop_column("software_amcs", "next_invoice_date")
    op.drop_column("software_amcs", "billing_cycle")

    op.drop_column("software_contracts", "auto_send_recurring")
    op.drop_column("software_contracts", "next_invoice_date")
