"""Property handover scheduling details: location, assignee, instructions, remarks, new statuses.

Revision ID: c4d6e8f0a1b3
Revises: b3c5d7e9f1a2
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "c4d6e8f0a1b3"
down_revision = "b3c5d7e9f1a2"
branch_labels = None
depends_on = None

NEW_STATUSES = "status IN ('Pending', 'Scheduled', 'In Progress', 'Completed', 'On Hold', 'Rescheduled', 'Cancelled')"
OLD_STATUSES = "status IN ('Pending', 'Scheduled', 'In Progress', 'Completed', 'On Hold')"


def upgrade():
    op.add_column("property_handovers", sa.Column("location", sa.String(300), nullable=True))
    op.add_column("property_handovers", sa.Column("assigned_to", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("property_handovers", sa.Column("instructions", sa.Text(), nullable=True))
    op.add_column("property_handovers", sa.Column("completion_remarks", sa.Text(), nullable=True))
    op.add_column("property_handovers", sa.Column("cancellation_reason", sa.Text(), nullable=True))
    op.drop_constraint("ck_property_handovers_status", "property_handovers", type_="check")
    op.create_check_constraint("ck_property_handovers_status", "property_handovers", NEW_STATUSES)


def downgrade():
    op.execute("UPDATE property_handovers SET status = 'On Hold' WHERE status IN ('Rescheduled', 'Cancelled')")
    op.drop_constraint("ck_property_handovers_status", "property_handovers", type_="check")
    op.create_check_constraint("ck_property_handovers_status", "property_handovers", OLD_STATUSES)
    for column in ("cancellation_reason", "completion_remarks", "instructions", "assigned_to", "location"):
        op.drop_column("property_handovers", column)
