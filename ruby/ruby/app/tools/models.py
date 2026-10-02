"""Ruby Tools - Pydantic Models"""

import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, ConfigDict


class ToolStatus(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    DEPRECATED = "deprecated"
    MAINTENANCE = "maintenance"


class ToolRiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ToolInvocationStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


class ToolCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9_.-]+$")
    display_name: str = Field(..., min_length=1, max_length=255)
    version: str = Field(..., min_length=1, max_length=50)
    description: Optional[str] = None
    capability_id: uuid.UUID
    status: ToolStatus = ToolStatus.ACTIVE
    enabled: bool = True

    # Schema definitions
    input_schema: Dict[str, Any] = Field(..., description="JSON Schema for tool input validation")
    output_schema: Optional[Dict[str, Any]] = None

    # Risk and permissions
    risk_level: ToolRiskLevel = ToolRiskLevel.LOW
    required_permissions: Optional[List[Dict[str, str]]] = None  # List of {action, scope}
    requires_confirmation: bool = False
    confirmation_message: Optional[str] = None

    # Execution configuration
    timeout_seconds: int = Field(default=30, ge=1, le=300)
    max_retries: int = Field(default=0, ge=0, le=5)
    retryable_errors: Optional[List[str]] = None

    # Idempotency
    idempotent: bool = False
    idempotency_key_template: Optional[str] = None

    # Implementation reference
    implementation: str = Field(..., min_length=1, max_length=255, description="Python import path to tool function")
    implementation_config: Optional[Dict[str, Any]] = None

    # Metadata
    tags: Optional[List[str]] = None
    documentation_url: Optional[str] = Field(None, max_length=500)


class ToolUpdate(BaseModel):
    display_name: Optional[str] = Field(None, min_length=1, max_length=255)
    version: Optional[str] = Field(None, min_length=1, max_length=50)
    description: Optional[str] = None
    status: Optional[ToolStatus] = None
    enabled: Optional[bool] = None
    input_schema: Optional[Dict[str, Any]] = None
    output_schema: Optional[Dict[str, Any]] = None
    risk_level: Optional[ToolRiskLevel] = None
    required_permissions: Optional[List[Dict[str, str]]] = None
    requires_confirmation: Optional[bool] = None
    confirmation_message: Optional[str] = None
    timeout_seconds: Optional[int] = Field(None, ge=1, le=300)
    max_retries: Optional[int] = Field(None, ge=0, le=5)
    retryable_errors: Optional[List[str]] = None
    idempotent: Optional[bool] = None
    idempotency_key_template: Optional[str] = None
    implementation: Optional[str] = Field(None, min_length=1, max_length=255)
    implementation_config: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = None
    documentation_url: Optional[str] = Field(None, max_length=500)


class ToolResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    display_name: str
    version: str
    description: Optional[str]
    capability_id: uuid.UUID
    status: ToolStatus
    enabled: bool
    input_schema: Dict[str, Any]
    output_schema: Optional[Dict[str, Any]]
    risk_level: ToolRiskLevel
    required_permissions: Optional[List[Dict[str, str]]]
    requires_confirmation: bool
    confirmation_message: Optional[str]
    timeout_seconds: int
    max_retries: int
    retryable_errors: Optional[List[str]]
    idempotent: bool
    idempotency_key_template: Optional[str]
    implementation: str
    implementation_config: Optional[Dict[str, Any]]
    tags: Optional[List[str]]
    documentation_url: Optional[str]
    created_at: datetime
    updated_at: datetime


class ToolListResponse(BaseModel):
    tools: List[ToolResponse]
    total: int


class ToolInvocationCreate(BaseModel):
    tool_id: uuid.UUID
    input_args: Dict[str, Any]
    idempotency_key: Optional[str] = None
    confirmation_provided: bool = False


class ToolInvocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    user_id: uuid.UUID
    tool_id: uuid.UUID
    capability_id: uuid.UUID
    invocation_id: str
    idempotency_key: Optional[str]
    input_args: Dict[str, Any]
    output_result: Optional[Dict[str, Any]]
    permission_decision: str
    permission_reason: Optional[str]
    confirmation_required: bool
    confirmation_provided: bool
    status: ToolInvocationStatus
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    duration_ms: Optional[int]
    error_code: Optional[str]
    error_message: Optional[str]
    retry_count: int
    tokens_used: int
    budget_exceeded: bool
    metadata: Optional[Dict[str, Any]]
    created_at: datetime
    updated_at: datetime


class ToolExecutionRequest(BaseModel):
    tool_id: uuid.UUID
    input_args: Dict[str, Any]
    idempotency_key: Optional[str] = None
    confirmation_provided: bool = False


class ToolExecutionResponse(BaseModel):
    success: bool
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    invocation_id: str
    status: ToolInvocationStatus
    error_code: Optional[str] = None
    duration_ms: Optional[int] = None