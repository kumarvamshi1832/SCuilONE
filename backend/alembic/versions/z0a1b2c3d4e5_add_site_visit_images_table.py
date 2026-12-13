"""add site_visit_images table

Revision ID: z0a1b2c3d4e5
Revises: y9z0a1b2c3d4
Create Date: 2026-12-13 19:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'z0a1b2c3d4e5'
down_revision: Union[str, Sequence[str], None] = 'y9z0a1b2c3d4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table('site_visit_images'):
        op.create_table(
            'site_visit_images',
            sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('tenant_id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('site_visit_id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('uploaded_by', postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column('image_url', sa.String(length=2048), nullable=False),
            sa.Column('public_id', sa.String(length=255), nullable=False),
            sa.Column('caption', sa.String(length=255), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(['site_visit_id'], ['site_visits.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id']),
            sa.ForeignKeyConstraint(['uploaded_by'], ['users.id']),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('public_id'),
        )

    existing_indexes = {idx['name'] for idx in inspector.get_indexes('site_visit_images')}
    if 'ix_site_visit_images_tenant_visit' not in existing_indexes:
        op.create_index('ix_site_visit_images_tenant_visit', 'site_visit_images', ['tenant_id', 'site_visit_id'])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table('site_visit_images'):
        existing_indexes = {idx['name'] for idx in inspector.get_indexes('site_visit_images')}
        if 'ix_site_visit_images_tenant_visit' in existing_indexes:
            op.drop_index('ix_site_visit_images_tenant_visit', table_name='site_visit_images')
        op.drop_table('site_visit_images')
