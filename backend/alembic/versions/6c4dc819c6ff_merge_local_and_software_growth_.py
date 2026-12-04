"""merge local and software growth migration heads

Revision ID: 6c4dc819c6ff
Revises: 7b84fee8fb26, t4u5v6w7x8y9
Create Date: 2026-12-04 16:43:06.332882

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6c4dc819c6ff'
down_revision: Union[str, Sequence[str], None] = ('7b84fee8fb26', 't4u5v6w7x8y9')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
