"""software invoice portal payment verification

Revision ID: w7x8y9z0a1b2
Revises: u5v6w7x8y9z0
Create Date: 2026-12-08 17:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'w7x8y9z0a1b2'
down_revision: Union[str, Sequence[str], None] = 'u5v6w7x8y9z0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('software_invoice_payments', sa.Column('proof_document_url', sa.String(length=500), nullable=True))
    op.add_column('software_invoice_payments', sa.Column('submitted_by_portal_user_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column('software_invoice_payments', sa.Column('verified_by', postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column('software_invoice_payments', sa.Column('verified_at', sa.DateTime(), nullable=True))
    op.add_column('software_invoice_payments', sa.Column('rejection_reason', sa.Text(), nullable=True))
    op.create_foreign_key('fk_software_invoice_payments_submitted_by_portal_user_id', 'software_invoice_payments', 'customer_portal_users', ['submitted_by_portal_user_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key('fk_software_invoice_payments_verified_by', 'software_invoice_payments', 'users', ['verified_by'], ['id'], ondelete='SET NULL')
    op.drop_constraint('ck_software_invoice_payments_status', 'software_invoice_payments', type_='check')
    op.create_check_constraint('ck_software_invoice_payments_status', 'software_invoice_payments', "status IN ('Under Verification', 'Received', 'Rejected', 'Reversed')")
    op.drop_index('uq_software_invoice_payments_tenant_method_reference', table_name='software_invoice_payments', if_exists=True)
    op.create_index('uq_software_invoice_payments_tenant_method_reference', 'software_invoice_payments', ['tenant_id'], unique=True, postgresql_where=sa.text("transaction_reference IS NOT NULL AND btrim(transaction_reference) <> '' AND status IN ('Under Verification', 'Received')"))


def downgrade() -> None:
    op.drop_index('uq_software_invoice_payments_tenant_method_reference', table_name='software_invoice_payments', if_exists=True)
    op.create_index('uq_software_invoice_payments_tenant_method_reference', 'software_invoice_payments', ['tenant_id'], unique=True, postgresql_where=sa.text("transaction_reference IS NOT NULL AND btrim(transaction_reference) <> '' AND status = 'Received'"))
    op.drop_constraint('ck_software_invoice_payments_status', 'software_invoice_payments', type_='check')
    op.create_check_constraint('ck_software_invoice_payments_status', 'software_invoice_payments', "status IN ('Received', 'Reversed')")
    op.drop_constraint('fk_software_invoice_payments_verified_by', 'software_invoice_payments', type_='foreignkey')
    op.drop_constraint('fk_software_invoice_payments_submitted_by_portal_user_id', 'software_invoice_payments', type_='foreignkey')
    op.drop_column('software_invoice_payments', 'rejection_reason')
    op.drop_column('software_invoice_payments', 'verified_at')
    op.drop_column('software_invoice_payments', 'verified_by')
    op.drop_column('software_invoice_payments', 'submitted_by_portal_user_id')
    op.drop_column('software_invoice_payments', 'proof_document_url')
