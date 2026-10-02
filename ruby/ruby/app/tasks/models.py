"""Ruby Tasks - Pydantic Models"""

import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, ConfigDict


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskPriority(str, Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class TaskEventType(str, Enum):
    CREATED = "created"
    STARTED = "started"
    STATUS_CHANGED = "status_changed"
    PROGRESS = "progress"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    PAUSED = "paused"
    RESUMED = "resumed"
    RETRY = "retry"
    BUDGET_WARNING = "budget_warning"
    BUDGET_EXCEEDED = "budget_exceeded"


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    description: Optional[str] = None
    priority: TaskPriority = TaskPriority.NORMAL
    timeout_seconds: Optional[int] = Field(None, ge=1, le=3600)
    max_retries: Optional[int] = Field(None, ge=0, le=10)
    max_tool_calls: Optional[int] = Field(None, ge=1, le=200)
    max_token_budget: Optional[int] = Field(None, ge=1000, le=500000)
    max_result_size_bytes: Optional[int] = Field(None, ge=1024, le=10485760)
    context: Optional[Dict[str, Any]] = None
    idempotency_key: Optional[str] = Field(None, max_length=255)
    max_turns: Optional[int] = Field(None, ge=1, le=50)


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=500)
    description: Optional[str] = None
    priority: Optional[TaskPriority] = None
    context: Optional[Dict[str, Any]] = None
    max_turns: Optional[int] = Field(None, ge=1, le=50)


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    description: Optional[str]
    status: TaskStatus
    priority: TaskPriority
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    cancelled_at: Optional[datetime]
    cancelled_reason: Optional[str]
    timeout_seconds: int
    max_retries: int
    retry_count: int
    max_tool_calls: int
    tool_calls_count: int
    max_token_budget: int
    tokens_used: int
    max_result_size_bytes: int
    context: Optional[Dict[str, Any]]
    result: Optional[Dict[str, Any]]
    error: Optional[str]
    idempotency_key: Optional[str]
    created_at: datetime
    updated_at: datetime
    max_turns: int
    current_turn: int
    turn_count: int


class TaskEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: uuid.UUID
    task_id: uuid.UUID
    event_type: str
    event_data: Optional[Dict[str, Any]]
    previous_status: Optional[TaskStatus]
    new_status: Optional[TaskStatus]
    created_at: datetime


class TaskListResponse(BaseModel):
    tasks: List[TaskResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class TaskCancelRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=500)


class TaskBudgetStatus(BaseModel):
    task_id: uuid.UUID
    timeout_seconds: int
    elapsed_seconds: Optional[float]
    max_tool_calls: int
    tool_calls_used: int
    max_token_budget: int
    tokens_used: int
    max_result_size_bytes: int
    result_size_bytes: Optional[int]
    budget_exceeded: bool
    budget_warnings: List[str]


class TaskExecuteRequest(BaseModel):
    force: bool = False  # Skip some validations (use with caution)


class TaskExecuteResponse(BaseModel):
    status: str
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    task_id: uuid.UUID