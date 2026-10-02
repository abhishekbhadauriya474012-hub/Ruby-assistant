"""Add turn tracking to tasks table

Revision ID: 20261004_001
Revises: 20261003_001
Create Date: 2026-10-04

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '20261004_001'
down_revision = '20261003_001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add turn tracking columns to tasks table
    op.add_column('tasks', sa.Column('max_turns', sa.Integer(), default=10, nullable=False, server_default='10'))
    op.add_column('tasks', sa.Column('current_turn', sa.Integer(), default=0, nullable=False, server_default='0'))
    op.add_column('tasks', sa.Column('turn_count', sa.Integer(), default=0, nullable=False, server_default='0'))


def downgrade() -> None:
    op.drop_column('tasks', 'turn_count')
    op.drop_column('tasks', 'current_turn')
    op.drop_column('tasks', 'max_turns')