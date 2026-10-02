"""Ruby Tasks - Service Layer"""

import uuid
from datetime import datetime, timezone, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select, func, update, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ruby.config.settings import get_settings
from ruby.core.exceptions import (
    TaskError,
    TaskNotFoundError,
    TaskTimeoutError,
    TaskCancelledError,
    BudgetExceededError,
    ValidationError,
)
from ruby.database.models import Task, TaskEvent, TaskStatus, TaskPriority, User, AuditLog, AuditAction
from ruby.app.tasks.models import TaskCreate, TaskUpdate, TaskBudgetStatus, TaskEventType


class TaskService:
    """Service for managing tasks."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.settings = get_settings()
    
    async def create_task(
        self,
        user_id: uuid.UUID,
        task_data: TaskCreate,
        idempotency_key: Optional[str] = None
    ) -> Task:
        """Create a new task."""
        # Check idempotency
        if idempotency_key:
            existing = await self.session.execute(
                select(Task).where(
                    Task.user_id == user_id,
                    Task.idempotency_key == idempotency_key
                )
            )
            existing_task = existing.scalar_one_or_none()
            if existing_task:
                return existing_task
        
        # Apply defaults from settings
        timeout_seconds = task_data.timeout_seconds or self.settings.tasks.default_timeout_seconds
        max_retries = task_data.max_retries or self.settings.tasks.default_max_retries
        max_tool_calls = task_data.max_tool_calls or self.settings.tasks.max_tool_calls_per_task
        max_token_budget = task_data.max_token_budget or self.settings.tasks.max_token_budget
        max_result_size_bytes = task_data.max_result_size_bytes or self.settings.tasks.max_result_size_bytes
        max_turns = task_data.max_turns or self.settings.tasks.default_max_turns
        
        # Validate limits
        if timeout_seconds > self.settings.tasks.max_timeout_seconds:
            raise ValidationError(
                f"Timeout exceeds maximum allowed: {self.settings.tasks.max_timeout_seconds}s",
                field_errors=[{"field": "timeout_seconds", "message": "Exceeds maximum"}]
            )
        
        task = Task(
            user_id=user_id,
            title=task_data.title,
            description=task_data.description,
            priority=task_data.priority,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            max_tool_calls=max_tool_calls,
            max_token_budget=max_token_budget,
            max_result_size_bytes=max_result_size_bytes,
            max_turns=max_turns,
            context=task_data.context or {},
            idempotency_key=idempotency_key or task_data.idempotency_key,
            status=TaskStatus.PENDING,
        )
        
        self.session.add(task)
        await self.session.flush()
        
        # Create initial event
        await self._add_event(
            task.id,
            TaskEventType.CREATED,
            {"title": task.title, "priority": task.priority.value},
            None,
            TaskStatus.PENDING
        )
        
        # Create audit log entry
        audit_log = AuditLog(
            user_id=user_id,
            action=AuditAction.TASK_CREATED,
            resource_type="task",
            resource_id=str(task.id),
            details={"title": task.title, "priority": task.priority.value},
            success=True,
        )
        self.session.add(audit_log)
        
        await self.session.commit()
        await self.session.refresh(task)
        return task
    
    async def get_task(self, task_id: uuid.UUID, user_id: uuid.UUID) -> Task:
        """Get a task by ID, ensuring ownership."""
        result = await self.session.execute(
            select(Task)
            .options(selectinload(Task.events))
            .where(Task.id == task_id, Task.user_id == user_id)
        )
        task = result.scalar_one_or_none()
        if not task:
            raise TaskNotFoundError(str(task_id))
        return task
    
    async def get_task_by_id(self, task_id: uuid.UUID) -> Task:
        """Get a task by ID without user check (for internal use)."""
        result = await self.session.execute(
            select(Task)
            .options(selectinload(Task.events))
            .where(Task.id == task_id)
        )
        task = result.scalar_one_or_none()
        if not task:
            raise TaskNotFoundError(str(task_id))
        return task
    
    async def list_tasks(
        self,
        user_id: uuid.UUID,
        status: Optional[TaskStatus] = None,
        page: int = 1,
        page_size: int = 20
    ) -> Tuple[List[Task], int]:
        """List tasks for a user with pagination."""
        query = select(Task).where(Task.user_id == user_id)
        
        if status:
            query = query.where(Task.status == status)
        
        # Count total
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(count_query)
        total = total_result.scalar()
        
        # Apply pagination
        query = query.order_by(Task.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        
        result = await self.session.execute(query)
        tasks = result.scalars().all()
        
        return list(tasks), total
    
    async def update_task(
        self,
        task_id: uuid.UUID,
        user_id: uuid.UUID,
        task_data: TaskUpdate
    ) -> Task:
        """Update a task (only allowed in pending state)."""
        task = await self.get_task(task_id, user_id)
        
        if task.status != TaskStatus.PENDING:
            raise TaskError(
                f"Cannot update task in status: {task.status.value}",
                task_id=str(task_id),
                task_status=task.status.value,
                code="TASK_INVALID_STATE"
            )
        
        if task_data.title is not None:
            task.title = task_data.title
        if task_data.description is not None:
            task.description = task_data.description
        if task_data.priority is not None:
            task.priority = task_data.priority
        if task_data.context is not None:
            task.context = task_data.context
        if task_data.max_turns is not None:
            task.max_turns = task_data.max_turns
        
        task.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(task)
        return task
    
    async def start_task(self, task_id: uuid.UUID) -> Task:
        """Mark a task as running."""
        task = await self.get_task_by_id(task_id)
        
        if task.status != TaskStatus.PENDING and task.status != TaskStatus.PAUSED:
            raise TaskError(
                f"Cannot start task in status: {task.status.value}",
                task_id=str(task_id),
                task_status=task.status.value,
                code="TASK_INVALID_STATE"
            )
        
        previous_status = task.status
        task.status = TaskStatus.RUNNING
        task.started_at = task.started_at or datetime.now(timezone.utc)
        task.updated_at = datetime.now(timezone.utc)
        
        await self._add_event(
            task.id,
            TaskEventType.STARTED,
            {},
            previous_status,
            TaskStatus.RUNNING
        )
        
        await self.session.commit()
        await self.session.refresh(task)
        return task
    
    async def pause_task(self, task_id: uuid.UUID) -> Task:
        """Pause a running task."""
        task = await self.get_task_by_id(task_id)
        
        if task.status != TaskStatus.RUNNING:
            raise TaskError(
                f"Cannot pause task in status: {task.status.value}",
                task_id=str(task_id),
                task_status=task.status.value,
                code="TASK_INVALID_STATE"
            )
        
        previous_status = task.status
        task.status = TaskStatus.PAUSED
        task.updated_at = datetime.now(timezone.utc)
        
        await self._add_event(
            task.id,
            TaskEventType.PAUSED,
            {},
            previous_status,
            TaskStatus.PAUSED
        )
        
        await self.session.commit()
        await self.session.refresh(task)
        return task
    
    async def resume_task(self, task_id: uuid.UUID) -> Task:
        """Resume a paused task."""
        task = await self.get_task_by_id(task_id)
        
        if task.status != TaskStatus.PAUSED:
            raise TaskError(
                f"Cannot resume task in status: {task.status.value}",
                task_id=str(task_id),
                task_status=task.status.value,
                code="TASK_INVALID_STATE"
            )
        
        previous_status = task.status
        task.status = TaskStatus.RUNNING
        task.updated_at = datetime.now(timezone.utc)
        
        await self._add_event(
            task.id,
            TaskEventType.RESUMED,
            {},
            previous_status,
            TaskStatus.RUNNING
        )
        
        await self.session.commit()
        await self.session.refresh(task)
        return task
    
    async def cancel_task(
        self,
        task_id: uuid.UUID,
        user_id: uuid.UUID,
        reason: Optional[str] = None
    ) -> Task:
        """Cancel a task."""
        task = await self.get_task(task_id, user_id)
        
        if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
            raise TaskError(
                f"Cannot cancel task in status: {task.status.value}",
                task_id=str(task_id),
                task_status=task.status.value,
                code="TASK_INVALID_STATE"
            )
        
        previous_status = task.status
        task.status = TaskStatus.CANCELLED
        task.cancelled_at = datetime.now(timezone.utc)
        task.cancelled_reason = reason
        task.updated_at = datetime.now(timezone.utc)
        
        await self._add_event(
            task.id,
            TaskEventType.CANCELLED,
            {"reason": reason},
            previous_status,
            TaskStatus.CANCELLED
        )
        
        await self.session.commit()
        await self.session.refresh(task)
        return task
    
    async def complete_task(
        self,
        task_id: uuid.UUID,
        result: Dict[str, Any]
    ) -> Task:
        """Mark a task as completed with result."""
        task = await self.get_task_by_id(task_id)
        
        if task.status != TaskStatus.RUNNING:
            raise TaskError(
                f"Cannot complete task in status: {task.status.value}",
                task_id=str(task_id),
                task_status=task.status.value,
                code="TASK_INVALID_STATE"
            )
        
        previous_status = task.status
        task.status = TaskStatus.COMPLETED
        task.completed_at = datetime.now(timezone.utc)
        task.result = result
        task.updated_at = datetime.now(timezone.utc)
        
        await self._add_event(
            task.id,
            TaskEventType.COMPLETED,
            {"result": result},
            previous_status,
            TaskStatus.COMPLETED
        )
        
        await self.session.commit()
        await self.session.refresh(task)
        return task
    
    async def fail_task(
        self,
        task_id: uuid.UUID,
        error: str,
        retry: bool = False
    ) -> Task:
        """Mark a task as failed."""
        task = await self.get_task_by_id(task_id)
        
        if task.status in (TaskStatus.COMPLETED, TaskStatus.CANCELLED):
            raise TaskError(
                f"Cannot fail task in status: {task.status.value}",
                task_id=str(task_id),
                task_status=task.status.value,
                code="TASK_INVALID_STATE"
            )
        
        previous_status = task.status
        
        if retry and task.retry_count < task.max_retries:
            task.status = TaskStatus.PENDING
            task.retry_count += 1
            task.error = error
            task.updated_at = datetime.now(timezone.utc)
            
            await self._add_event(
                task.id,
                TaskEventType.RETRY,
                {"error": error, "retry_count": task.retry_count},
                previous_status,
                TaskStatus.PENDING
            )
        else:
            task.status = TaskStatus.FAILED
            task.completed_at = datetime.now(timezone.utc)
            task.error = error
            task.updated_at = datetime.now(timezone.utc)
            
            await self._add_event(
                task.id,
                TaskEventType.FAILED,
                {"error": error},
                previous_status,
                TaskStatus.FAILED
            )
        
        await self.session.commit()
        await self.session.refresh(task)
        return task
    
    async def record_tool_call(
        self,
        task_id: uuid.UUID,
        tool_name: str,
        arguments: Dict[str, Any],
        result: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
        tokens_used: int = 0
    ) -> Task:
        """Record a tool call for budget tracking."""
        task = await self.get_task_by_id(task_id)
        
        # Check budget
        if task.tool_calls_count >= task.max_tool_calls:
            raise BudgetExceededError(
                task_id=str(task_id),
                budget_type="tool_calls",
                limit=task.max_tool_calls,
                used=task.tool_calls_count
            )
        
        if task.tokens_used + tokens_used > task.max_token_budget:
            raise BudgetExceededError(
                task_id=str(task_id),
                budget_type="tokens",
                limit=task.max_token_budget,
                used=task.tokens_used + tokens_used
            )
        
        task.tool_calls_count += 1
        task.tokens_used += tokens_used
        task.updated_at = datetime.now(timezone.utc)
        
        await self._add_event(
            task.id,
            TaskEventType.TOOL_CALL,
            {
                "tool": tool_name,
                "arguments": arguments,
                "result": result,
                "error": error,
                "tokens_used": tokens_used
            },
            None,
            None
        )
        
        # Check for budget warnings
        await self._check_budget_warnings(task)
        
        await self.session.commit()
        await self.session.refresh(task)
        return task
    
    async def check_timeout(self, task_id: uuid.UUID) -> bool:
        """Check if a task has timed out."""
        task = await self.get_task_by_id(task_id)
        
        if task.status != TaskStatus.RUNNING:
            return False
        
        if not task.started_at:
            return False
        
        # Ensure both datetimes are timezone-aware for subtraction
        now = datetime.now(timezone.utc)
        started_at = task.started_at
        if started_at.tzinfo is None:
            # Assume UTC if naive
            started_at = started_at.replace(tzinfo=timezone.utc)
        
        elapsed = (now - started_at).total_seconds()
        if elapsed > task.timeout_seconds:
            await self.fail_task(
                task_id,
                f"Task timed out after {task.timeout_seconds} seconds"
            )
            return True
        
        return False
    
    async def get_budget_status(self, task_id: uuid.UUID) -> TaskBudgetStatus:
        """Get budget status for a task."""
        task = await self.get_task_by_id(task_id)
        
        elapsed = None
        if task.started_at:
            now = datetime.now(timezone.utc)
            started_at = task.started_at
            if started_at.tzinfo is None:
                started_at = started_at.replace(tzinfo=timezone.utc)
            elapsed = (now - started_at).total_seconds()
        
        result_size = None
        if task.result:
            import json
            result_size = len(json.dumps(task.result).encode())
        
        warnings = []
        if elapsed and elapsed > task.timeout_seconds * 0.8:
            warnings.append(f"Timeout at 80%: {elapsed:.0f}/{task.timeout_seconds}s")
        if task.tool_calls_count > task.max_tool_calls * 0.8:
            warnings.append(f"Tool calls at 80%: {task.tool_calls_count}/{task.max_tool_calls}")
        if task.tokens_used > task.max_token_budget * 0.8:
            warnings.append(f"Tokens at 80%: {task.tokens_used}/{task.max_token_budget}")
        if result_size and result_size > task.max_result_size_bytes * 0.8:
            warnings.append(f"Result size at 80%: {result_size}/{task.max_result_size_bytes}")
        
        budget_exceeded = False
        if elapsed and elapsed > task.timeout_seconds:
            budget_exceeded = True
        elif task.tool_calls_count >= task.max_tool_calls:
            budget_exceeded = True
        elif task.tokens_used >= task.max_token_budget:
            budget_exceeded = True
        elif result_size and result_size >= task.max_result_size_bytes:
            budget_exceeded = True
        
        return TaskBudgetStatus(
            task_id=task.id,
            timeout_seconds=task.timeout_seconds,
            elapsed_seconds=elapsed,
            max_tool_calls=task.max_tool_calls,
            tool_calls_used=task.tool_calls_count,
            max_token_budget=task.max_token_budget,
            tokens_used=task.tokens_used,
            max_result_size_bytes=task.max_result_size_bytes,
            result_size_bytes=result_size,
            budget_exceeded=budget_exceeded,
            budget_warnings=warnings
        )
    
    async def _add_event(
        self,
        task_id: uuid.UUID,
        event_type: TaskEventType,
        event_data: Optional[Dict[str, Any]],
        previous_status: Optional[TaskStatus],
        new_status: Optional[TaskStatus]
    ) -> TaskEvent:
        """Add a task event."""
        event = TaskEvent(
            task_id=task_id,
            event_type=event_type.value,
            event_data=event_data,
            previous_status=previous_status,
            new_status=new_status,
        )
        self.session.add(event)
        return event
    
    async def _check_budget_warnings(self, task: Task) -> None:
        """Check and emit budget warnings."""
        warnings = []
        
        if task.started_at:
            elapsed = (datetime.now(timezone.utc) - task.started_at).total_seconds()
            if elapsed > task.timeout_seconds * 0.9:
                warnings.append("timeout")
        
        if task.tool_calls_count >= task.max_tool_calls * 0.9:
            warnings.append("tool_calls")
        
        if task.tokens_used >= task.max_token_budget * 0.9:
            warnings.append("tokens")
        
        for warning_type in warnings:
            await self._add_event(
                task.id,
                TaskEventType.BUDGET_WARNING,
                {"warning_type": warning_type},
                None,
                None
            )
    
    async def cleanup_stale_tasks(self) -> int:
        """Clean up stale running tasks (for background worker)."""
        # Find tasks that have been running too long
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=self.settings.tasks.cleanup_interval_seconds * 2)
        
        result = await self.session.execute(
            select(Task).where(
                Task.status == TaskStatus.RUNNING,
                Task.started_at < cutoff
            )
        )
        stale_tasks = result.scalars().all()
        
        count = 0
        for task in stale_tasks:
            await self.fail_task(task.id, "Task stalled - no progress detected")
            count += 1
        
        return count