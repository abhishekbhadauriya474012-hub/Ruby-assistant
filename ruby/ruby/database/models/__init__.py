"""Ruby Database Models"""

import enum
import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any

from sqlalchemy import (
    Column, String, Text, DateTime, Enum, ForeignKey, Index,
    Integer, Boolean, JSON, BigInteger, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship, declarative_base
from sqlalchemy.sql import func

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    is_superuser = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    last_login_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    tasks = relationship("Task", back_populates="user", cascade="all, delete-orphan")
    devices = relationship("Device", back_populates="user", cascade="all, delete-orphan")
    memories = relationship("Memory", back_populates="user", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")
    audit_logs = relationship("AuditLog", back_populates="user", cascade="all, delete-orphan")


class TaskStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskPriority(str, enum.Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class Task(Base):
    __tablename__ = "tasks"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(Enum(TaskStatus, native_enum=False), default=TaskStatus.PENDING, nullable=False, index=True)
    priority = Column(Enum(TaskPriority, native_enum=False), default=TaskPriority.NORMAL, nullable=False)

    # Execution tracking
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    cancelled_at = Column(DateTime(timezone=True), nullable=True)
    cancelled_reason = Column(Text, nullable=True)

    # Budget and limits
    timeout_seconds = Column(Integer, default=300, nullable=False)
    max_retries = Column(Integer, default=3, nullable=False)
    retry_count = Column(Integer, default=0, nullable=False)
    max_tool_calls = Column(Integer, default=50, nullable=False)
    tool_calls_count = Column(Integer, default=0, nullable=False)
    max_token_budget = Column(Integer, default=100000, nullable=False)
    tokens_used = Column(Integer, default=0, nullable=False)
    max_result_size_bytes = Column(Integer, default=1048576, nullable=False)

    # Turn tracking (Phase 4.2)
    max_turns = Column(Integer, default=10, nullable=False)
    current_turn = Column(Integer, default=0, nullable=False)
    turn_count = Column(Integer, default=0, nullable=False)

    # Context and memory references
    context = Column(JSONB, nullable=True)
    result = Column(JSONB, nullable=True)
    error = Column(Text, nullable=True)

    # Idempotency
    idempotency_key = Column(String(255), nullable=True, index=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    user = relationship("User", back_populates="tasks")
    events = relationship("TaskEvent", back_populates="task", cascade="all, delete-orphan", order_by="TaskEvent.created_at")


class TaskEvent(Base):
    __tablename__ = "task_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String(100), nullable=False, index=True)
    event_data = Column(JSONB, nullable=True)
    previous_status = Column(Enum(TaskStatus, native_enum=False), nullable=True)
    new_status = Column(Enum(TaskStatus, native_enum=False), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    task = relationship("Task", back_populates="events")


class PermissionAction(str, enum.Enum):
    ANSWER_ONLY = "answer_only"
    READ_ONLY = "read_only"
    REVERSIBLE_LOCAL_CHANGE = "reversible_local_change"
    EXTERNAL_ACTION = "external_action"
    PROHIBITED = "prohibited"


class PermissionScope(str, enum.Enum):
    GLOBAL = "global"
    USER = "user"
    SESSION = "session"
    TASK = "task"


class PermissionDecision(str, enum.Enum):
    ALLOWED = "allowed"
    DENIED = "denied"
    REQUIRES_CONFIRMATION = "requires_confirmation"


class Permission(Base):
    __tablename__ = "permissions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    capability_id = Column(String(100), nullable=False, index=True)
    action = Column(Enum(PermissionAction, native_enum=False), nullable=False)
    scope = Column(Enum(PermissionScope, native_enum=False), default=PermissionScope.USER, nullable=False)
    scope_id = Column(String(255), nullable=True)  # e.g., specific task_id, device_id
    decision = Column(Enum(PermissionDecision, native_enum=False), default=PermissionDecision.DENIED, nullable=False)
    reason = Column(Text, nullable=True)
    granted_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "capability_id", "action", "scope", "scope_id", name="uq_user_capability_action_scope"),
        Index("ix_permissions_user_capability", "user_id", "capability_id"),
    )


class DeviceType(str, enum.Enum):
    DESKTOP = "desktop"
    ANDROID = "android"
    IOS = "ios"
    WEB = "web"
    IOT = "iot"
    SERVER = "server"


class DeviceStatus(str, enum.Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    UNAUTHORIZED = "unauthorized"
    ERROR = "error"


class Device(Base):
    __tablename__ = "devices"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    device_id = Column(String(255), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    device_type = Column(Enum(DeviceType, native_enum=False), nullable=False)
    platform = Column(String(100), nullable=True)
    platform_version = Column(String(100), nullable=True)
    app_version = Column(String(50), nullable=True)
    status = Column(Enum(DeviceStatus, native_enum=False), default=DeviceStatus.OFFLINE, nullable=False, index=True)
    capabilities = Column(JSONB, nullable=True)  # List of capability IDs this device supports
    auth_token_hash = Column(String(255), nullable=True)  # Hashed auth token
    last_seen_at = Column(DateTime(timezone=True), nullable=True, index=True)
    last_heartbeat_at = Column(DateTime(timezone=True), nullable=True)
    metadata = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    user = relationship("User", back_populates="devices")


class CapabilityStatus(str, enum.Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    DEPRECATED = "deprecated"
    MAINTENANCE = "maintenance"


class CapabilityRiskLevel(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Capability(Base):
    __tablename__ = "capabilities"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), unique=True, nullable=False, index=True)
    display_name = Column(String(255), nullable=False)
    version = Column(String(50), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(Enum(CapabilityStatus, native_enum=False), default=CapabilityStatus.ACTIVE, nullable=False, index=True)

    # Permission requirements
    required_actions = Column(JSONB, nullable=True)  # List of PermissionAction values
    required_scopes = Column(JSONB, nullable=True)   # List of PermissionScope values

    # Credentials/secrets metadata (not actual secrets)
    requires_credentials = Column(Boolean, default=False, nullable=False)
    credential_types = Column(JSONB, nullable=True)  # Metadata about required credentials

    # Risk and health
    risk_level = Column(Enum(CapabilityRiskLevel, native_enum=False), default=CapabilityRiskLevel.LOW, nullable=False)
    health_status = Column(String(50), default="healthy", nullable=False)
    health_checked_at = Column(DateTime(timezone=True), nullable=True)

    # Configuration
    config_schema = Column(JSONB, nullable=True)  # JSON schema for capability config
    default_config = Column(JSONB, nullable=True)

    # Metadata
    tags = Column(JSONB, nullable=True)
    documentation_url = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    tools = relationship("Tool", back_populates="capability", cascade="all, delete-orphan")


class ToolStatus(str, enum.Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    DEPRECATED = "deprecated"
    MAINTENANCE = "maintenance"


class ToolRiskLevel(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ToolInvocationStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


class Tool(Base):
    __tablename__ = "tools"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), unique=True, nullable=False, index=True)
    display_name = Column(String(255), nullable=False)
    version = Column(String(50), nullable=False)
    description = Column(Text, nullable=True)
    capability_id = Column(UUID(as_uuid=True), ForeignKey("capabilities.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(Enum(ToolStatus, native_enum=False), default=ToolStatus.ACTIVE, nullable=False, index=True)
    enabled = Column(Boolean, default=True, nullable=False)

    # Schema definitions
    input_schema = Column(JSONB, nullable=False)
    output_schema = Column(JSONB, nullable=True)

    # Risk and permissions
    risk_level = Column(Enum(ToolRiskLevel, native_enum=False), default=ToolRiskLevel.LOW, nullable=False)
    required_permissions = Column(JSONB, nullable=True)  # List of {action, scope}
    requires_confirmation = Column(Boolean, default=False, nullable=False)
    confirmation_message = Column(Text, nullable=True)

    # Execution configuration
    timeout_seconds = Column(Integer, default=30, nullable=False)
    max_retries = Column(Integer, default=0, nullable=False)
    retryable_errors = Column(JSONB, nullable=True)  # List of error codes

    # Idempotency
    idempotent = Column(Boolean, default=False, nullable=False)
    idempotency_key_template = Column(String(255), nullable=True)

    # Implementation reference
    implementation = Column(String(255), nullable=False)  # e.g., "ruby.tools.system_info:get_system_info"
    implementation_config = Column(JSONB, nullable=True)

    # Metadata
    tags = Column(JSONB, nullable=True)
    documentation_url = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    capability = relationship("Capability", back_populates="tools")
    invocations = relationship("ToolInvocation", back_populates="tool", cascade="all, delete-orphan")


class ToolInvocation(Base):
    __tablename__ = "tool_invocations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    tool_id = Column(UUID(as_uuid=True), ForeignKey("tools.id", ondelete="CASCADE"), nullable=False, index=True)
    capability_id = Column(UUID(as_uuid=True), ForeignKey("capabilities.id", ondelete="CASCADE"), nullable=False, index=True)

    # Execution context
    invocation_id = Column(String(255), unique=True, nullable=False, index=True)
    idempotency_key = Column(String(255), nullable=True, index=True)

    # Input/Output (validated)
    input_args = Column(JSONB, nullable=False)
    output_result = Column(JSONB, nullable=True)

    # Permission decision
    permission_decision = Column(String(50), nullable=False)
    permission_reason = Column(Text, nullable=True)
    confirmation_required = Column(Boolean, default=False, nullable=False)
    confirmation_provided = Column(Boolean, default=False, nullable=False)

    # Execution tracking
    status = Column(Enum(ToolInvocationStatus, native_enum=False), default=ToolInvocationStatus.PENDING, nullable=False, index=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    duration_ms = Column(Integer, nullable=True)
    turn_number = Column(Integer, default=1, nullable=False)

    # Error handling
    error_code = Column(String(100), nullable=True)
    error_message = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0, nullable=False)
    last_retry_at = Column(DateTime(timezone=True), nullable=True)

    # Budget tracking
    tokens_used = Column(Integer, default=0, nullable=False)
    budget_exceeded = Column(Boolean, default=False, nullable=False)

    # Metadata
    metadata = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    tool = relationship("Tool", back_populates="invocations")
    task = relationship("Task")
    capability = relationship("Capability")


class MemoryKind(str, enum.Enum):
    SESSION = "session"          # Working/session context
    DURABLE = "durable"          # Durable user memory
    PROJECT = "project"          # Project/task memory
    PREFERENCE = "preference"    # User preferences
    FACT = "fact"                # Learned facts
    CONTEXT = "context"          # Contextual information


class MemorySource(str, enum.Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"
    EXTERNAL = "external"


class Memory(Base):
    __tablename__ = "memories"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True)
    kind = Column(Enum(MemoryKind, native_enum=False), nullable=False, index=True)
    source = Column(Enum(MemorySource, native_enum=False), nullable=False)
    key = Column(String(255), nullable=True, index=True)  # Optional key for lookup
    value = Column(JSONB, nullable=False)  # The actual memory data
    confidence = Column(Integer, default=100, nullable=False)  # 0-100
    scope = Column(String(100), nullable=True, index=True)  # e.g., "project:abc", "global"
    tags = Column(JSONB, nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    provenance = Column(JSONB, nullable=True)  # Source tracking

    user = relationship("User", back_populates="memories")
    task = relationship("Task")

    __table_args__ = (
        Index("ix_memories_user_kind_scope", "user_id", "kind", "scope"),
        Index("ix_memories_user_created", "user_id", "created_at"),
    )


class EventStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    ARCHIVED = "archived"


class Event(Base):
    __tablename__ = "events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_type = Column(String(100), nullable=False, index=True)
    source = Column(String(255), nullable=False, index=True)  # e.g., "shopify", "device", "system"
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True)
    correlation_id = Column(String(255), nullable=True, index=True)  # For tracing related events
    payload = Column(JSONB, nullable=True)
    payload_reference = Column(String(500), nullable=True)  # Reference to external payload
    status = Column(Enum(EventStatus, native_enum=False), default=EventStatus.PENDING, nullable=False, index=True)
    error = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0, nullable=False)
    processed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_events_type_source_created", "event_type", "source", "created_at"),
        Index("ix_events_user_status_created", "user_id", "status", "created_at"),
    )


class NotificationPriority(str, enum.Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class NotificationChannel(str, enum.Enum):
    IN_APP = "in_app"
    DESKTOP = "desktop"
    ANDROID = "android"
    EMAIL = "email"
    WEBHOOK = "webhook"


class NotificationStatus(str, enum.Enum):
    PENDING = "pending"
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"
    DISMISSED = "dismissed"


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True)
    event_id = Column(UUID(as_uuid=True), ForeignKey("events.id", ondelete="SET NULL"), nullable=True, index=True)
    type = Column(String(100), nullable=False, index=True)
    priority = Column(Enum(NotificationPriority, native_enum=False), default=NotificationPriority.NORMAL, nullable=False)
    title = Column(String(500), nullable=False)
    body = Column(Text, nullable=True)
    channel = Column(Enum(NotificationChannel, native_enum=False), default=NotificationChannel.IN_APP, nullable=False)
    status = Column(Enum(NotificationStatus, native_enum=False), default=NotificationStatus.PENDING, nullable=False, index=True)
    data = Column(JSONB, nullable=True)  # Additional data for the notification
    sent_at = Column(DateTime(timezone=True), nullable=True)
    delivered_at = Column(DateTime(timezone=True), nullable=True)
    read_at = Column(DateTime(timezone=True), nullable=True)
    dismissed_at = Column(DateTime(timezone=True), nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    user = relationship("User", back_populates="notifications")
    task = relationship("Task")
    event = relationship("Event")

    __table_args__ = (
        Index("ix_notifications_user_status_created", "user_id", "status", "created_at"),
    )


class AuditAction(str, enum.Enum):
    TASK_CREATED = "task_created"
    TASK_STARTED = "task_started"
    TASK_STATUS_CHANGED = "task_status_changed"
    TASK_CANCELLED = "task_cancelled"
    TASK_COMPLETED = "task_completed"
    TASK_FAILED = "task_failed"
    PERMISSION_GRANTED = "permission_granted"
    PERMISSION_DENIED = "permission_denied"
    PERMISSION_CHECKED = "permission_checked"
    CAPABILITY_INVOKED = "capability_invoked"
    CAPABILITY_REGISTERED = "capability_registered"
    DEVICE_REGISTERED = "device_registered"
    DEVICE_HEARTBEAT = "device_heartbeat"
    MEMORY_CREATED = "memory_created"
    MEMORY_UPDATED = "memory_updated"
    EVENT_RECEIVED = "event_received"
    EVENT_PROCESSED = "event_processed"
    NOTIFICATION_SENT = "notification_sent"
    AUTH_LOGIN = "auth_login"
    AUTH_LOGOUT = "auth_logout"
    AUTH_FAILED = "auth_failed"
    ERROR = "error"
    CANCELLATION = "cancellation"


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    session_id = Column(String(255), nullable=True, index=True)
    action = Column(Enum(AuditAction, native_enum=False), nullable=False, index=True)
    resource_type = Column(String(100), nullable=True)  # e.g., "task", "capability", "device"
    resource_id = Column(String(255), nullable=True, index=True)
    details = Column(JSONB, nullable=True)  # Structured details (NO secrets)
    ip_address = Column(String(45), nullable=True)  # IPv4 or IPv6
    user_agent = Column(String(500), nullable=True)
    success = Column(Boolean, default=True, nullable=False)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    user = relationship("User", back_populates="audit_logs")

    __table_args__ = (
        Index("ix_audit_logs_user_action_created", "user_id", "action", "created_at"),
        Index("ix_audit_logs_resource", "resource_type", "resource_id"),
    )


class Session(Base):
    __tablename__ = "sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_token = Column(String(1000), unique=True, nullable=False, index=True)
    refresh_token = Column(String(1000), unique=True, nullable=True, index=True)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(String(500), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    last_activity_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_sessions_user_expires", "user_id", "expires_at"),
    )


class UserPresenceStatus(str, enum.Enum):
    ONLINE = "online"
    AWAY = "away"
    BUSY = "busy"
    SLEEPING = "sleeping"
    DO_NOT_DISTURB = "do_not_disturb"


class UserPresence(Base):
    __tablename__ = "user_presence"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    status = Column(Enum(UserPresenceStatus, native_enum=False), default=UserPresenceStatus.ONLINE, nullable=False)
    status_message = Column(String(500), nullable=True)
    last_activity_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    metadata = Column(JSONB, nullable=True)