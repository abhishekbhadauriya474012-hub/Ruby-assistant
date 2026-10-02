"""Add turn_number to tool_invocations table

Revision ID: 20261004_002
Revises: 20261004_001
Create Date: 2026-10-04

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '20261004_002'
down_revision = '20261004_001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add turn_number column to tool_invocations table
    op.add_column('tool_invocations', sa.Column('turn_number', sa.Integer(), default=1, nullable=False, server_default='1'))


def downgrade() -> None:
    op.drop_column('tool_invocations', 'turn_number')