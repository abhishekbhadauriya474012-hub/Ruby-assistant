"""Ruby Tasks - API Router"""

import uuid
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ruby.config.settings import get_settings
from ruby.database.connection import get_db_session
from ruby.core.exceptions import (
    TaskNotFoundError,
    TaskError,
    TaskTimeoutError,
    TaskCancelledError,
    BudgetExceededError,
    ValidationError,
)
from ruby.app.tasks.models import (
    TaskCreate,
    TaskUpdate,
    TaskResponse,
    TaskListResponse,
    TaskCancelRequest,
    TaskBudgetStatus,
    TaskEventResponse,
    TaskExecuteRequest,
    TaskExecuteResponse,
)
from ruby.app.tasks.service import TaskService
from ruby.app.tasks.execution_service import TaskExecutionService
from ruby.app.auth.dependencies import get_current_user
from ruby.database.models import User


router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(
    task_data: TaskCreate,
    idempotency_key: Optional[str] = Query(None, alias="idempotency-key"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> TaskResponse:
    """Create a new task."""
    service = TaskService(session)
    
    # Use header idempotency key if provided
    if idempotency_key:
        task = await service.create_task(current_user.id, task_data, idempotency_key)
    else:
        task = await service.create_task(current_user.id, task_data)
    
    return TaskResponse.model_validate(task)


@router.get("", response_model=TaskListResponse)
async def list_tasks(
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> TaskListResponse:
    """List tasks for the current user."""
    service = TaskService(session)
    
    task_status = None
    if status:
        try:
            from ruby.database.models import TaskStatus
            task_status = TaskStatus(status)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status: {status}"
            )
    
    tasks, total = await service.list_tasks(current_user.id, task_status, page, page_size)
    
    return TaskListResponse(
        tasks=[TaskResponse.model_validate(t) for t in tasks],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size
    )


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> TaskResponse:
    """Get a task by ID."""
    service = TaskService(session)
    task = await service.get_task(task_id, current_user.id)
    return TaskResponse.model_validate(task)


@router.patch("/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: uuid.UUID,
    task_data: TaskUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> TaskResponse:
    """Update a task (only in pending state)."""
    service = TaskService(session)
    task = await service.update_task(task_id, current_user.id, task_data)
    return TaskResponse.model_validate(task)


@router.post("/{task_id}/cancel", response_model=TaskResponse)
async def cancel_task(
    task_id: uuid.UUID,
    cancel_request: TaskCancelRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> TaskResponse:
    """Cancel a task."""
    service = TaskService(session)
    task = await service.cancel_task(task_id, current_user.id, cancel_request.reason)
    return TaskResponse.model_validate(task)


@router.get("/{task_id}/events", response_model=List[TaskEventResponse])
async def get_task_events(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> List[TaskEventResponse]:
    """Get events for a task."""
    service = TaskService(session)
    task = await service.get_task(task_id, current_user.id)
    return [TaskEventResponse.model_validate(e) for e in task.events]


@router.get("/{task_id}/budget", response_model=TaskBudgetStatus)
async def get_task_budget(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> TaskBudgetStatus:
    """Get budget status for a task."""
    service = TaskService(session)
    await service.get_task(task_id, current_user.id)  # Verify ownership
    return await service.get_budget_status(task_id)


@router.post("/{task_id}/execute", response_model=TaskExecuteResponse)
async def execute_task(
    task_id: uuid.UUID,
    execute_request: TaskExecuteRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> TaskExecuteResponse:
    """Execute a task through Hermes runtime."""
    exec_service = TaskExecutionService(session)
    
    try:
        result = await exec_service.execute_task(task_id, current_user.id)
        return TaskExecuteResponse(
            status="completed",
            result=result.get("result"),
            task_id=task_id,
        )
    except TaskTimeoutError:
        return TaskExecuteResponse(
            status="timeout",
            error="Task timed out",
            task_id=task_id,
        )
    except TaskCancelledError:
        return TaskExecuteResponse(
            status="cancelled",
            error="Task cancelled",
            task_id=task_id,
        )
    except Exception as e:
        return TaskExecuteResponse(
            status="failed",
            error=str(e),
            task_id=task_id,
        )


@router.get("/{task_id}/status")
async def get_execution_status(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """Get current execution status of a task."""
    exec_service = TaskExecutionService(session)
    return await exec_service.get_execution_status(task_id, current_user.id)


@router.post("/{task_id}/cancel-execution")
async def cancel_execution(
    task_id: uuid.UUID,
    reason: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """Cancel a running task execution."""
    exec_service = TaskExecutionService(session)
    success = await exec_service.cancel_task_execution(task_id, current_user.id, reason)
    return {"success": success, "task_id": str(task_id)}