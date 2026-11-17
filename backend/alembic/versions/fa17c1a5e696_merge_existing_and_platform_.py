"""merge existing and platform subscription migration heads

Revision ID: fa17c1a5e696
Revises: 896b67884659, f1a2b3c4d5e6
Create Date: 2026-11-10 20:03:02.454821

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fa17c1a5e696'
down_revision: Union[str, Sequence[str], None] = ('896b67884659', 'f1a2b3c4d5e6')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
