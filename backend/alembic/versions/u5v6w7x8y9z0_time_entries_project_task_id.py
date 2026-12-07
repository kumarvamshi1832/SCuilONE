"""Allow SoftwareTimeEntry to track time directly on SoftwareProjectTask (project_task_id).

Revision ID: u5v6w7x8y9z0
Revises: t4u5v6w7x8y9
Create Date: 2026-12-07 13:36:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "u5v6w7x8y9z0"
down_revision = "t4u5v6w7x8y9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "software_time_entries",
        "activity_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=True,
    )
    op.add_column(
        "software_time_entries",
        sa.Column(
            "project_task_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("software_project_tasks.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_software_time_entries_tenant_project_task",
        "software_time_entries",
        ["tenant_id", "project_task_id"],
    )
    op.create_check_constraint(
        "ck_software_time_entries_has_target",
        "software_time_entries",
        "activity_id IS NOT NULL OR project_task_id IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_software_time_entries_has_target",
        "software_time_entries",
        type_="check",
    )
    op.drop_index(
        "ix_software_time_entries_tenant_project_task",
        table_name="software_time_entries",
    )
    op.drop_column("software_time_entries", "project_task_id")
    op.alter_column(
        "software_time_entries",
        "activity_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=False,
    )
