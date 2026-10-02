"""Ruby Hermes Adapter - Base Interface"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional, AsyncGenerator
from dataclasses import dataclass
from enum import Enum
import uuid


class HermesTaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class HermesTaskRequest:
    """Request to submit a task to Hermes."""
    task_id: uuid.UUID
    user_id: uuid.UUID
    title: str
    description: Optional[str]
    context: Dict[str, Any]
    capabilities: Dict[str, Any]
    permissions: Dict[str, Any]
    budget: Dict[str, Any]
    priority: str


@dataclass
class HermesTaskResult:
    """Result from Hermes task execution."""
    task_id: uuid.UUID
    status: HermesTaskStatus
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    events: Optional[list] = None
    tokens_used: int = 0
    tool_calls: int = 0


@dataclass
class HermesTaskProgress:
    """Progress update from Hermes."""
    task_id: uuid.UUID
    status: HermesTaskStatus
    progress: float  # 0.0 to 1.0
    message: str
    data: Optional[Dict[str, Any]] = None


class HermesAdapter(ABC):
    """Abstract base class for Hermes integration."""
    
    @abstractmethod
    async def submit_task(self, request: HermesTaskRequest) -> HermesTaskResult:
        """Submit a task to Hermes for execution."""
        pass
    
    @abstractmethod
    async def get_task_status(self, task_id: uuid.UUID) -> HermesTaskStatus:
        """Get the current status of a task."""
        pass
    
    @abstractmethod
    async def cancel_task(self, task_id: uuid.UUID) -> bool:
        """Cancel a running task."""
        pass
    
    @abstractmethod
    async def get_task_result(self, task_id: uuid.UUID) -> HermesTaskResult:
        """Get the final result of a task."""
        pass
    
    @abstractmethod
    async def subscribe_progress(self, task_id: uuid.UUID) -> AsyncGenerator[HermesTaskProgress, None]:
        """Subscribe to task progress updates."""
        pass
    
    @abstractmethod
    async def health_check(self) -> bool:
        """Check if Hermes is healthy."""
        pass
    
    @abstractmethod
    async def close(self) -> None:
        """Close the adapter connection."""
        pass


class MockHermesAdapter(HermesAdapter):
    """Mock Hermes adapter for development/testing (Phase 1)."""
    
    def __init__(self):
        self._tasks: Dict[uuid.UUID, HermesTaskResult] = {}
    
    async def submit_task(self, request: HermesTaskRequest) -> HermesTaskResult:
        """Mock task submission - immediately completes with a mock result."""
        result = HermesTaskResult(
            task_id=request.task_id,
            status=HermesTaskStatus.COMPLETED,
            result={
                "output": f"Mock execution completed for: {request.title}",
                "mock": True
            },
            tokens_used=100,
            tool_calls=0,
        )
        self._tasks[request.task_id] = result
        return result
    
    async def get_task_status(self, task_id: uuid.UUID) -> HermesTaskStatus:
        """Get mock task status."""
        if task_id in self._tasks:
            return self._tasks[task_id].status
        return HermesTaskStatus.PENDING
    
    async def cancel_task(self, task_id: uuid.UUID) -> bool:
        """Mock task cancellation."""
        if task_id in self._tasks:
            self._tasks[task_id].status = HermesTaskStatus.CANCELLED
            return True
        return False
    
    async def get_task_result(self, task_id: uuid.UUID) -> HermesTaskResult:
        """Get mock task result."""
        if task_id in self._tasks:
            return self._tasks[task_id]
        return HermesTaskResult(
            task_id=task_id,
            status=HermesTaskStatus.FAILED,
            error="Task not found"
        )
    
    async def subscribe_progress(self, task_id: uuid.UUID) -> AsyncGenerator[HermesTaskProgress, None]:
        """Mock progress subscription."""
        yield HermesTaskProgress(
            task_id=task_id,
            status=HermesTaskStatus.RUNNING,
            progress=0.5,
            message="Mock progress update"
        )
        yield HermesTaskProgress(
            task_id=task_id,
            status=HermesTaskStatus.COMPLETED,
            progress=1.0,
            message="Mock execution completed"
        )
    
    async def health_check(self) -> bool:
        """Mock health check."""
        return True
    
    async def close(self) -> None:
        """Close mock adapter."""
        self._tasks.clear()