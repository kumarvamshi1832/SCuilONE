"""Phase 1: Monthly Retainer billing model, retainer period ledgers, and timesheet invoicing double-billing protection.

Revision ID: q1r2s3t4u5v6
Revises: p9h5e2j6f872
Create Date: 2026-12-02 11:15:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "q1r2s3t4u5v6"
down_revision = "p9h5e2j6f872"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Add Monthly Retainer columns to software_estimates
    op.add_column("software_estimates", sa.Column("retainer_amount", sa.Numeric(14, 2), nullable=True))
    op.add_column("software_estimates", sa.Column("included_hours", sa.Numeric(10, 2), nullable=True))
    op.add_column("software_estimates", sa.Column("overage_hourly_rate", sa.Numeric(14, 2), nullable=True))
    op.add_column("software_estimates", sa.Column("billing_cycle", sa.String(length=20), nullable=True))
    op.add_column("software_estimates", sa.Column("unused_hours_policy", sa.String(length=20), nullable=True))

    op.drop_constraint("ck_software_estimates_billing_type_valid", "software_estimates", type_="check")
    op.drop_constraint("ck_software_estimates_hourly_rate_matches_billing_type", "software_estimates", type_="check")

    op.create_check_constraint(
        "ck_software_estimates_billing_type_valid",
        "software_estimates",
        "billing_type IN ('Fixed Price', 'Time & Material', 'Monthly Retainer')",
    )
    op.create_check_constraint(
        "ck_software_estimates_hourly_rate_matches_billing_type",
        "software_estimates",
        "(billing_type = 'Time & Material' AND hourly_rate IS NOT NULL AND hourly_rate > 0) "
        "OR (billing_type = 'Fixed Price' AND hourly_rate IS NULL) "
        "OR (billing_type = 'Monthly Retainer' AND hourly_rate IS NULL AND retainer_amount IS NOT NULL AND retainer_amount > 0 AND billing_cycle IS NOT NULL)",
    )
    op.create_check_constraint(
        "ck_software_estimates_retainer_fields",
        "software_estimates",
        "(billing_cycle IS NULL OR billing_cycle IN ('Monthly', 'Quarterly', 'Annual')) "
        "AND (unused_hours_policy IS NULL OR unused_hours_policy IN ('Expire', 'Carry Forward')) "
        "AND (included_hours IS NULL OR included_hours >= 0) "
        "AND (overage_hourly_rate IS NULL OR overage_hourly_rate > 0)",
    )

    # 2. Add Monthly Retainer columns to software_contracts
    op.add_column("software_contracts", sa.Column("retainer_amount", sa.Numeric(14, 2), nullable=True))
    op.add_column("software_contracts", sa.Column("included_hours", sa.Numeric(10, 2), nullable=True))
    op.add_column("software_contracts", sa.Column("overage_hourly_rate", sa.Numeric(14, 2), nullable=True))
    op.add_column("software_contracts", sa.Column("billing_cycle", sa.String(length=20), nullable=True))
    op.add_column("software_contracts", sa.Column("unused_hours_policy", sa.String(length=20), nullable=True))

    op.drop_constraint("ck_software_contracts_billing_type", "software_contracts", type_="check")
    op.drop_constraint("ck_software_contracts_hourly_rate_matches_billing_type", "software_contracts", type_="check")

    op.create_check_constraint(
        "ck_software_contracts_billing_type",
        "software_contracts",
        "billing_type IN ('Fixed Price', 'Time & Material', 'Monthly Retainer')",
    )
    op.create_check_constraint(
        "ck_software_contracts_hourly_rate_matches_billing_type",
        "software_contracts",
        "(billing_type = 'Time & Material' AND hourly_rate IS NOT NULL AND hourly_rate > 0) "
        "OR (billing_type = 'Fixed Price' AND hourly_rate IS NULL) "
        "OR (billing_type = 'Monthly Retainer' AND hourly_rate IS NULL AND retainer_amount IS NOT NULL AND retainer_amount > 0 AND billing_cycle IS NOT NULL)",
    )
    op.create_check_constraint(
        "ck_software_contracts_retainer_fields",
        "software_contracts",
        "(billing_cycle IS NULL OR billing_cycle IN ('Monthly', 'Quarterly', 'Annual')) "
        "AND (unused_hours_policy IS NULL OR unused_hours_policy IN ('Expire', 'Carry Forward')) "
        "AND (included_hours IS NULL OR included_hours >= 0) "
        "AND (overage_hourly_rate IS NULL OR overage_hourly_rate > 0)",
    )

    # 3. Link software_time_entries to software_invoices & allow billing_status = 'Invoiced'
    op.add_column(
        "software_time_entries",
        sa.Column(
            "invoice_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("software_invoices.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_software_time_entries_tenant_invoice", "software_time_entries", ["tenant_id", "invoice_id"])
    op.create_check_constraint(
        "ck_software_time_entries_billing_status",
        "software_time_entries",
        "billing_status IN ('Unreviewed', 'Approved', 'Rejected', 'Invoiced')",
    )

    # 4. Partial unique index on software_invoice_items for non-voided time_entry_id
    op.add_column(
        "software_invoice_items",
        sa.Column("is_voided", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.drop_constraint("uq_software_invoice_items_time_entry", "software_invoice_items", type_="unique")
    op.create_index(
        "uq_software_invoice_items_active_time_entry",
        "software_invoice_items",
        ["time_entry_id"],
        unique=True,
        postgresql_where=sa.text("time_entry_id IS NOT NULL AND is_voided = false"),
    )

    # 5. Retainer period ledger table for carry-forward and overlap protection
    op.create_table(
        "software_retainer_period_ledgers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column(
            "contract_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("software_contracts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "invoice_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("software_invoices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("included_hours", sa.Numeric(10, 2), nullable=False, server_default="0.00"),
        sa.Column("carried_in_hours", sa.Numeric(10, 2), nullable=False, server_default="0.00"),
        sa.Column("used_hours", sa.Numeric(10, 2), nullable=False, server_default="0.00"),
        sa.Column("overage_hours", sa.Numeric(10, 2), nullable=False, server_default="0.00"),
        sa.Column("carried_out_hours", sa.Numeric(10, 2), nullable=False, server_default="0.00"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("tenant_id", "contract_id", "period_start", name="uq_retainer_ledger_contract_period_start"),
        sa.UniqueConstraint("invoice_id", name="uq_retainer_ledger_invoice"),
        sa.CheckConstraint("period_end >= period_start", name="ck_retainer_ledger_period_valid"),
    )
    op.create_index(
        "ix_retainer_ledger_tenant_contract_period",
        "software_retainer_period_ledgers",
        ["tenant_id", "contract_id", "period_start", "period_end"],
    )


def downgrade() -> None:
    op.drop_index("ix_retainer_ledger_tenant_contract_period", table_name="software_retainer_period_ledgers")
    op.drop_table("software_retainer_period_ledgers")

    op.drop_index("uq_software_invoice_items_active_time_entry", table_name="software_invoice_items")
    op.create_unique_constraint("uq_software_invoice_items_time_entry", "software_invoice_items", ["time_entry_id"])
    op.drop_column("software_invoice_items", "is_voided")

    op.drop_constraint("ck_software_time_entries_billing_status", "software_time_entries", type_="check")
    op.drop_index("ix_software_time_entries_tenant_invoice", table_name="software_time_entries")
    op.drop_column("software_time_entries", "invoice_id")

    op.drop_constraint("ck_software_contracts_retainer_fields", "software_contracts", type_="check")
    op.drop_constraint("ck_software_contracts_hourly_rate_matches_billing_type", "software_contracts", type_="check")
    op.drop_constraint("ck_software_contracts_billing_type", "software_contracts", type_="check")
    op.create_check_constraint(
        "ck_software_contracts_billing_type",
        "software_contracts",
        "billing_type IN ('Fixed Price', 'Time & Material')",
    )
    op.create_check_constraint(
        "ck_software_contracts_hourly_rate_matches_billing_type",
        "software_contracts",
        "(billing_type = 'Time & Material' AND hourly_rate IS NOT NULL AND hourly_rate > 0) "
        "OR (billing_type = 'Fixed Price' AND hourly_rate IS NULL)",
    )
    op.drop_column("software_contracts", "unused_hours_policy")
    op.drop_column("software_contracts", "billing_cycle")
    op.drop_column("software_contracts", "overage_hourly_rate")
    op.drop_column("software_contracts", "included_hours")
    op.drop_column("software_contracts", "retainer_amount")

    op.drop_constraint("ck_software_estimates_retainer_fields", "software_estimates", type_="check")
    op.drop_constraint("ck_software_estimates_hourly_rate_matches_billing_type", "software_estimates", type_="check")
    op.drop_constraint("ck_software_estimates_billing_type_valid", "software_estimates", type_="check")
    op.create_check_constraint(
        "ck_software_estimates_billing_type_valid",
        "software_estimates",
        "billing_type IN ('Fixed Price', 'Time & Material')",
    )
    op.create_check_constraint(
        "ck_software_estimates_hourly_rate_matches_billing_type",
        "software_estimates",
        "(billing_type = 'Time & Material' AND hourly_rate IS NOT NULL AND hourly_rate > 0) "
        "OR (billing_type = 'Fixed Price' AND hourly_rate IS NULL)",
    )
    op.drop_column("software_estimates", "unused_hours_policy")
    op.drop_column("software_estimates", "billing_cycle")
    op.drop_column("software_estimates", "overage_hourly_rate")
    op.drop_column("software_estimates", "included_hours")
    op.drop_column("software_estimates", "retainer_amount")
