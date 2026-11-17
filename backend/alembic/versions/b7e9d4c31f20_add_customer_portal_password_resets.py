
"""add customer portal password resets

Revision ID: b7e9d4c31f20
Revises: a1b2c3d4e5f6
Create Date: 2026-11-05 10:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b7e9d4c31f20"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    table_name = "customer_portal_password_resets"

    # Create the table only when it does not already exist.
    if not inspector.has_table(table_name):
        op.create_table(
            table_name,
            sa.Column("id", sa.UUID(), nullable=False),
            sa.Column("tenant_id", sa.UUID(), nullable=False),
            sa.Column("portal_user_id", sa.UUID(), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "revoked",
                sa.Boolean(),
                server_default="false",
                nullable=False,
            ),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(
                ["portal_user_id"],
                ["customer_portal_users.id"],
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["tenant_id"],
                ["tenants.id"],
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("token_hash"),
        )

    # Refresh inspection after table creation.
    inspector = sa.inspect(bind)

    # Verify that the existing table has the required columns.
    existing_columns = {
        column["name"]
        for column in inspector.get_columns(table_name)
    }

    required_columns = {
        "id",
        "tenant_id",
        "portal_user_id",
        "token_hash",
        "expires_at",
        "used_at",
        "revoked",
        "created_at",
    }

    missing_columns = required_columns - existing_columns

    if missing_columns:
        raise RuntimeError(
            f"{table_name} is missing required columns: "
            f"{sorted(missing_columns)}"
        )

    # Verify primary key.
    primary_key = inspector.get_pk_constraint(table_name)
    if primary_key.get("constrained_columns") != ["id"]:
        raise RuntimeError(
            f"{table_name} has an unexpected primary key."
        )

    # Verify unique constraint on token_hash.
    unique_constraints = inspector.get_unique_constraints(table_name)

    has_token_unique = any(
        constraint.get("column_names") == ["token_hash"]
        for constraint in unique_constraints
    )

    if not has_token_unique:
        raise RuntimeError(
            f"{table_name} is missing the unique constraint on token_hash."
        )

    # Verify the required foreign keys.
    foreign_keys = inspector.get_foreign_keys(table_name)

    required_foreign_keys = {
        ("portal_user_id", "customer_portal_users", "id"),
        ("tenant_id", "tenants", "id"),
    }

    existing_foreign_keys = {
        (
            fk["constrained_columns"][0],
            fk["referred_table"],
            fk["referred_columns"][0],
        )
        for fk in foreign_keys
        if len(fk["constrained_columns"]) == 1
        and len(fk["referred_columns"]) == 1
    }

    missing_foreign_keys = required_foreign_keys - existing_foreign_keys

    if missing_foreign_keys:
        raise RuntimeError(
            f"{table_name} is missing required foreign keys: "
            f"{sorted(missing_foreign_keys)}"
        )

    # Create the index only when it is missing.
    index_name = "ix_customer_portal_pwd_resets_user_created"

    existing_indexes = {
        index["name"]: index
        for index in inspector.get_indexes(table_name)
    }

    if index_name not in existing_indexes:
        op.create_index(
            index_name,
            table_name,
            ["portal_user_id", "created_at"],
            unique=False,
        )
    else:
        index_columns = existing_indexes[index_name].get("column_names", [])

        if index_columns != ["portal_user_id", "created_at"]:
            raise RuntimeError(
                f"Index {index_name} exists with unexpected columns: "
                f"{index_columns}"
            )


def downgrade() -> None:
    # This table already existed in the database before this migration.
    # Preserve the existing password-reset records and table.
    pass
