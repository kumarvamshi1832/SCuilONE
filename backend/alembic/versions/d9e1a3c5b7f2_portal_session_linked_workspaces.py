
"""add customer_portal_sessions.linked_workspaces (workspace switching)

Revision ID: d9e1a3c5b7f2
Revises: c8d2f4a6b9e1

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d9e1a3c5b7f2"
down_revision: Union[str, Sequence[str], None] = "c8d2f4a6b9e1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    table_name = "customer_portal_sessions"
    column_name = "linked_workspaces"

    if not inspector.has_table(table_name):
        raise RuntimeError(
            f"Required table '{table_name}' does not exist."
        )

    columns = {
        column["name"]: column
        for column in inspector.get_columns(table_name)
    }

    if column_name not in columns:
        op.add_column(
            table_name,
            sa.Column(column_name, sa.JSON(), nullable=True),
        )
    else:
        existing_column = columns[column_name]

        if not isinstance(existing_column["type"], sa.JSON):
            raise RuntimeError(
                f"{table_name}.{column_name} exists but is not JSON."
            )

        if not existing_column["nullable"]:
            raise RuntimeError(
                f"{table_name}.{column_name} exists but is not nullable."
            )


def downgrade() -> None:
    # This database already contained linked_workspaces before
    # this migration was applied. Preserve the existing column.
    pass
