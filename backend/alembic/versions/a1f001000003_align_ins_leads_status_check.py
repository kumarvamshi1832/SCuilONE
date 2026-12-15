"""Align ins_leads.status CHECK constraint with Part 2 lifecycle stages.

Revision ID: a1f001000003
Revises: a1f001000002
Create Date: 2026-12-14
"""
from __future__ import annotations

from alembic import op

revision = "a1f001000003"
down_revision = "a1f001000002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_ins_leads_status", "ins_leads", type_="check")
    op.execute("UPDATE ins_leads SET status = 'needs_captured' WHERE status = 'qualified'")
    op.execute("UPDATE ins_leads SET status = 'quote_sent' WHERE status = 'proposal_sent'")
    op.create_check_constraint(
        "ck_ins_leads_status",
        "ins_leads",
        "status IN ('new', 'contacted', 'needs_captured', 'quote_sent', 'proposal_started', 'won', 'lost')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_ins_leads_status", "ins_leads", type_="check")
    op.execute("UPDATE ins_leads SET status = 'qualified' WHERE status = 'needs_captured'")
    op.execute("UPDATE ins_leads SET status = 'proposal_sent' WHERE status IN ('quote_sent', 'proposal_started')")
    op.create_check_constraint(
        "ck_ins_leads_status",
        "ins_leads",
        "status IN ('new', 'contacted', 'qualified', 'proposal_sent', 'won', 'lost')",
    )
