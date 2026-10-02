"""Increase session token column sizes

Revision ID: 20261002_1045
Revises: 001_initial
Create Date: 2026-10-02 10:45:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '20261002_1045'
down_revision = '001_initial'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Increase session_token and refresh_token column sizes
    op.alter_column('sessions', 'session_token', type_=sa.String(1000))
    op.alter_column('sessions', 'refresh_token', type_=sa.String(1000))


def downgrade() -> None:
    # Revert to original sizes
    op.alter_column('sessions', 'session_token', type_=sa.String(255))
    op.alter_column('sessions', 'refresh_token', type_=sa.String(255))