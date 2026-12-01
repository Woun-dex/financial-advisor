"""Financial reports and source file checksum

Revision ID: 002_financial_reports
Revises: 001_initial
Create Date: 2026-12-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '002_financial_reports'
down_revision = '001_initial'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('datasets', sa.Column('file_sha256', sa.String(64), nullable=True))
    op.create_table(
        'financial_reports',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('dataset_id', sa.Integer(), nullable=False),
        sa.Column('calculation_version', sa.String(32), nullable=False),
        sa.Column('source_sha256', sa.String(64), nullable=False),
        sa.Column('config_sha256', sa.String(64), nullable=False),
        sa.Column('currency', sa.String(3), nullable=False),
        sa.Column('report', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'dataset_id', 'calculation_version', 'source_sha256', 'config_sha256',
            name='uq_financial_reports_inputs',
        ),
    )
    op.create_index(op.f('ix_financial_reports_id'), 'financial_reports', ['id'])
    op.create_index(op.f('ix_financial_reports_dataset_id'), 'financial_reports', ['dataset_id'])


def downgrade() -> None:
    op.drop_index(op.f('ix_financial_reports_dataset_id'), table_name='financial_reports')
    op.drop_index(op.f('ix_financial_reports_id'), table_name='financial_reports')
    op.drop_table('financial_reports')
    op.drop_column('datasets', 'file_sha256')
