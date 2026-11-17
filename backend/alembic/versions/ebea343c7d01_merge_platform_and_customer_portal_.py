"""merge platform and customer portal lifecycle heads

Revision ID: ebea343c7d01
Revises: fa17c1a5e696, d901_portal_lifecycle
Create Date: 2026-11-17 07:29:33.153104

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ebea343c7d01'
down_revision: Union[str, Sequence[str], None] = ('fa17c1a5e696', 'd901_portal_lifecycle')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
