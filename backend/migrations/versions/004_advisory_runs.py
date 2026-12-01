"""Advisory runs

Revision ID: 004_advisory_runs
Revises: 003_dataset_type
Create Date: 2026-12-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '004_advisory_runs'
down_revision = '003_dataset_type'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'advisory_runs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('organization_id', sa.String(), nullable=False),
        sa.Column('thread_id', sa.String(36), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('request', sa.JSON(), nullable=False),
        sa.Column('pending_approval', sa.JSON(), nullable=True),
        sa.Column('approvals', sa.JSON(), nullable=True),
        sa.Column('report', sa.JSON(), nullable=True),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('thread_id'),
    )
    op.create_index(op.f('ix_advisory_runs_id'), 'advisory_runs', ['id'])
    op.create_index(op.f('ix_advisory_runs_organization_id'), 'advisory_runs', ['organization_id'])


def downgrade() -> None:
    op.drop_table('advisory_runs')
