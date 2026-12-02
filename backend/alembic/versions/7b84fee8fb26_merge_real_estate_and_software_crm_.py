"""merge real estate and software crm migration heads

Revision ID: 7b84fee8fb26
Revises: 417a774b3d97, p9h5e2j6f872
Create Date: 2026-12-02 09:36:44.615093

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7b84fee8fb26'
down_revision: Union[str, Sequence[str], None] = ('417a774b3d97', 'p9h5e2j6f872')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
