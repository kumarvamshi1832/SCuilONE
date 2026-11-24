"""merge agency and rental lifecycle heads

Revision ID: 417a774b3d97
Revises: a9d3b7c1e5f4, k6e2b8g3c549
Create Date: 2026-11-24 19:29:51.508122

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '417a774b3d97'
down_revision: Union[str, Sequence[str], None] = ('a9d3b7c1e5f4', 'k6e2b8g3c549')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
