"""Add tools and tool_invocations tables for Phase 3

Revision ID: 20261003_001
Revises: 20261002_1045_increase_session_token
Create Date: 2026-10-03

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '20261003_001'
down_revision = '20261002_1045'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create tools table
    op.create_table(
        'tools',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('name', sa.String(100), unique=True, nullable=False, index=True),
        sa.Column('display_name', sa.String(255), nullable=False),
        sa.Column('version', sa.String(50), nullable=False),
        sa.Column('description', sa.Text, nullable=True),
        sa.Column('capability_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('capabilities.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('status', sa.String(50), default='active', nullable=False, index=True),
        sa.Column('enabled', sa.Boolean, default=True, nullable=False),
        
        # Schema definitions
        sa.Column('input_schema', postgresql.JSONB, nullable=False),
        sa.Column('output_schema', postgresql.JSONB, nullable=True),
        
        # Risk and permissions
        sa.Column('risk_level', sa.String(50), default='low', nullable=False),
        sa.Column('required_permissions', postgresql.JSONB, nullable=True),  # List of {action, scope}
        sa.Column('requires_confirmation', sa.Boolean, default=False, nullable=False),
        sa.Column('confirmation_message', sa.Text, nullable=True),
        
        # Execution configuration
        sa.Column('timeout_seconds', sa.Integer, default=30, nullable=False),
        sa.Column('max_retries', sa.Integer, default=0, nullable=False),
        sa.Column('retryable_errors', postgresql.JSONB, nullable=True),  # List of error codes
        
        # Idempotency
        sa.Column('idempotent', sa.Boolean, default=False, nullable=False),
        sa.Column('idempotency_key_template', sa.String(255), nullable=True),
        
        # Implementation reference
        sa.Column('implementation', sa.String(255), nullable=False),  # e.g., "ruby.tools.system_info:get_system_info"
        sa.Column('implementation_config', postgresql.JSONB, nullable=True),
        
        # Metadata
        sa.Column('tags', postgresql.JSONB, nullable=True),
        sa.Column('documentation_url', sa.String(500), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
    )
    
    # Create tool_invocations table for audit and traceability
    op.create_table(
        'tool_invocations',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('task_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('tool_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('tools.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('capability_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('capabilities.id', ondelete='CASCADE'), nullable=False, index=True),
        
        # Execution context
        sa.Column('invocation_id', sa.String(255), unique=True, nullable=False, index=True),  # Client-provided or generated
        sa.Column('idempotency_key', sa.String(255), nullable=True, index=True),
        
        # Input/Output (validated)
        sa.Column('input_args', postgresql.JSONB, nullable=False),
        sa.Column('output_result', postgresql.JSONB, nullable=True),
        
        # Permission decision
        sa.Column('permission_decision', sa.String(50), nullable=False),
        sa.Column('permission_reason', sa.Text, nullable=True),
        sa.Column('confirmation_required', sa.Boolean, default=False, nullable=False),
        sa.Column('confirmation_provided', sa.Boolean, default=False, nullable=False),
        
        # Execution tracking
        sa.Column('status', sa.String(50), default='pending', nullable=False, index=True),  # pending, running, completed, failed, timeout, cancelled
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('duration_ms', sa.Integer, nullable=True),
        
        # Error handling
        sa.Column('error_code', sa.String(100), nullable=True),
        sa.Column('error_message', sa.Text, nullable=True),
        sa.Column('retry_count', sa.Integer, default=0, nullable=False),
        sa.Column('last_retry_at', sa.DateTime(timezone=True), nullable=True),
        
        # Budget tracking
        sa.Column('tokens_used', sa.Integer, default=0, nullable=False),
        sa.Column('budget_exceeded', sa.Boolean, default=False, nullable=False),
        
        # Metadata
        sa.Column('metadata', postgresql.JSONB, nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
    )
    
    # Indexes for common queries
    op.create_index('ix_tool_invocations_task_tool', 'tool_invocations', ['task_id', 'tool_id'])
    op.create_index('ix_tool_invocations_user_created', 'tool_invocations', ['user_id', 'created_at'])
    op.create_index('ix_tool_invocations_status_created', 'tool_invocations', ['status', 'created_at'])


def downgrade() -> None:
    op.drop_index('ix_tool_invocations_status_created', table_name='tool_invocations')
    op.drop_index('ix_tool_invocations_user_created', table_name='tool_invocations')
    op.drop_index('ix_tool_invocations_task_tool', table_name='tool_invocations')
    op.drop_table('tool_invocations')
    op.drop_table('tools')