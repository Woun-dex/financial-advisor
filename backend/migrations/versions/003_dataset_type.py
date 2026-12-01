"""Dataset type

Revision ID: 003_dataset_type
Revises: 002_financial_reports
Create Date: 2026-12-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '003_dataset_type'
down_revision = '002_financial_reports'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'datasets',
        sa.Column('dataset_type', sa.String(20), nullable=False, server_default='sales'),
    )


def downgrade() -> None:
    op.drop_column('datasets', 'dataset_type')
