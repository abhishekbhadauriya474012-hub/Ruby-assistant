"""Unit Tests for Task Service"""

import pytest
import uuid
from datetime import datetime, timedelta

from ruby.app.tasks.models import TaskCreate, TaskUpdate, TaskPriority
from ruby.database.models import TaskStatus
from ruby.core.exceptions import TaskNotFoundError, TaskError, BudgetExceededError, ValidationError


class TestTaskService:
    """Tests for TaskService."""
    
    @pytest.mark.asyncio
    async def test_create_task(self, task_service, test_user):
        """Test creating a new task."""
        task_data = TaskCreate(
            title="Test Task",
            description="Test description",
            priority=TaskPriority.HIGH,
            timeout_seconds=600,
        )
        
        task = await task_service.create_task(test_user.id, task_data)
        
        assert task.id is not None
        assert task.user_id == test_user.id
        assert task.title == "Test Task"
        assert task.description == "Test description"
        assert task.priority == TaskPriority.HIGH
        assert task.status == TaskStatus.PENDING
        assert task.timeout_seconds == 600
        assert task.max_retries == 3
        assert task.max_tool_calls == 50
        assert task.max_token_budget == 100000
    
    @pytest.mark.asyncio
    async def test_create_task_with_defaults(self, task_service, test_user):
        """Test creating a task with default values."""
        task_data = TaskCreate(title="Minimal Task")
        
        task = await task_service.create_task(test_user.id, task_data)
        
        assert task.timeout_seconds == 300  # default
        assert task.max_retries == 3  # default
        assert task.max_tool_calls == 50  # default
        assert task.max_token_budget == 100000  # default
    
    @pytest.mark.asyncio
    async def test_create_task_idempotency(self, task_service, test_user):
        """Test idempotent task creation."""
        task_data = TaskCreate(title="Idempotent Task")
        idempotency_key = "test-key-123"
        
        task1 = await task_service.create_task(test_user.id, task_data, idempotency_key)
        task2 = await task_service.create_task(test_user.id, task_data, idempotency_key)
        
        assert task1.id == task2.id
    
    @pytest.mark.asyncio
    async def test_get_task(self, task_service, test_user, sample_task):
        """Test getting a task by ID."""
        task = await task_service.get_task(sample_task.id, test_user.id)
        
        assert task.id == sample_task.id
        assert task.title == "Test Task"
    
    @pytest.mark.asyncio
    async def test_get_task_not_found(self, task_service, test_user):
        """Test getting a non-existent task."""
        with pytest.raises(TaskNotFoundError):
            await task_service.get_task(uuid.uuid4(), test_user.id)
    
    @pytest.mark.asyncio
    async def test_get_task_wrong_user(self, task_service, test_user, test_user2, sample_task):
        """Test getting a task owned by another user."""
        with pytest.raises(TaskNotFoundError):
            await task_service.get_task(sample_task.id, test_user2.id)
    
    @pytest.mark.asyncio
    async def test_list_tasks(self, task_service, test_user, sample_task):
        """Test listing tasks."""
        tasks, total = await task_service.list_tasks(test_user.id)
        
        assert total == 1
        assert len(tasks) == 1
        assert tasks[0].id == sample_task.id
    
    @pytest.mark.asyncio
    async def test_list_tasks_with_status_filter(self, task_service, test_user, sample_task):
        """Test listing tasks with status filter."""
        tasks, total = await task_service.list_tasks(test_user.id, status=TaskStatus.PENDING)
        
        assert total == 1
        assert len(tasks) == 1
        
        tasks, total = await task_service.list_tasks(test_user.id, status=TaskStatus.COMPLETED)
        
        assert total == 0
        assert len(tasks) == 0
    
    @pytest.mark.asyncio
    async def test_update_task_pending(self, task_service, test_user, sample_task):
        """Test updating a pending task."""
        update_data = TaskUpdate(
            title="Updated Title",
            description="Updated description",
            priority=TaskPriority.LOW
        )
        
        task = await task_service.update_task(sample_task.id, test_user.id, update_data)
        
        assert task.title == "Updated Title"
        assert task.description == "Updated description"
        assert task.priority == TaskPriority.LOW
    
    @pytest.mark.asyncio
    async def test_update_task_not_pending(self, task_service, test_user, sample_task):
        """Test updating a non-pending task fails."""
        # Start the task first
        await task_service.start_task(sample_task.id)
        
        update_data = TaskUpdate(title="Should Fail")
        
        with pytest.raises(TaskError) as exc_info:
            await task_service.update_task(sample_task.id, test_user.id, update_data)
        
        assert exc_info.value.code == "TASK_INVALID_STATE"
    
    @pytest.mark.asyncio
    async def test_start_task(self, task_service, sample_task):
        """Test starting a task."""
        task = await task_service.start_task(sample_task.id)
        
        assert task.status == TaskStatus.RUNNING
        assert task.started_at is not None
    
    @pytest.mark.asyncio
    async def test_pause_task(self, task_service, sample_task):
        """Test pausing a task."""
        await task_service.start_task(sample_task.id)
        task = await task_service.pause_task(sample_task.id)
        
        assert task.status == TaskStatus.PAUSED
    
    @pytest.mark.asyncio
    async def test_resume_task(self, task_service, sample_task):
        """Test resuming a paused task."""
        await task_service.start_task(sample_task.id)
        await task_service.pause_task(sample_task.id)
        task = await task_service.resume_task(sample_task.id)
        
        assert task.status == TaskStatus.RUNNING
    
    @pytest.mark.asyncio
    async def test_cancel_task(self, task_service, test_user, sample_task):
        """Test cancelling a task."""
        task = await task_service.cancel_task(sample_task.id, test_user.id, "User requested")
        
        assert task.status == TaskStatus.CANCELLED
        assert task.cancelled_at is not None
        assert task.cancelled_reason == "User requested"
    
    @pytest.mark.asyncio
    async def test_cancel_completed_task(self, task_service, test_user, sample_task):
        """Test cancelling a completed task fails."""
        await task_service.start_task(sample_task.id)
        await task_service.complete_task(sample_task.id, {"result": "done"})
        
        with pytest.raises(TaskError) as exc_info:
            await task_service.cancel_task(sample_task.id, test_user.id)
        
        assert exc_info.value.code == "TASK_INVALID_STATE"
    
    @pytest.mark.asyncio
    async def test_complete_task(self, task_service, sample_task):
        """Test completing a task."""
        await task_service.start_task(sample_task.id)
        task = await task_service.complete_task(sample_task.id, {"output": "success"})
        
        assert task.status == TaskStatus.COMPLETED
        assert task.completed_at is not None
        assert task.result == {"output": "success"}
    
    @pytest.mark.asyncio
    async def test_fail_task(self, task_service, sample_task):
        """Test failing a task."""
        await task_service.start_task(sample_task.id)
        task = await task_service.fail_task(sample_task.id, "Something went wrong")
        
        assert task.status == TaskStatus.FAILED
        assert task.completed_at is not None
        assert task.error == "Something went wrong"
    
    @pytest.mark.asyncio
    async def test_fail_task_with_retry(self, task_service, sample_task):
        """Test failing a task with retry."""
        await task_service.start_task(sample_task.id)
        task = await task_service.fail_task(sample_task.id, "Temporary error", retry=True)
        
        assert task.status == TaskStatus.PENDING
        assert task.retry_count == 1
    
    @pytest.mark.asyncio
    async def test_record_tool_call(self, task_service, sample_task):
        """Test recording a tool call."""
        await task_service.start_task(sample_task.id)
        
        task = await task_service.record_tool_call(
            sample_task.id,
            "test_tool",
            {"arg": "value"},
            {"result": "ok"},
            tokens_used=100
        )
        
        assert task.tool_calls_count == 1
        assert task.tokens_used == 100
    
    @pytest.mark.asyncio
    async def test_record_tool_call_budget_exceeded(self, task_service, sample_task):
        """Test tool call budget enforcement."""
        await task_service.start_task(sample_task.id)
        
        # Set tool calls to max
        sample_task.tool_calls_count = sample_task.max_tool_calls
        
        with pytest.raises(BudgetExceededError) as exc_info:
            await task_service.record_tool_call(
                sample_task.id,
                "test_tool",
                {},
                tokens_used=0
            )
        
        assert exc_info.value.budget_type == "tool_calls"
    
    @pytest.mark.asyncio
    async def test_check_timeout(self, task_service, sample_task):
        """Test timeout checking."""
        await task_service.start_task(sample_task.id)
        
        # Set started_at to past
        sample_task.started_at = datetime.utcnow() - timedelta(seconds=400)
        sample_task.timeout_seconds = 300
        
        from ruby.database.connection import get_db_session
        # Need to refresh in session
        from sqlalchemy import select
        result = await task_service.session.execute(
            select(type(sample_task)).where(type(sample_task).id == sample_task.id)
        )
        refreshed_task = result.scalar_one()
        refreshed_task.started_at = datetime.utcnow() - timedelta(seconds=400)
        refreshed_task.timeout_seconds = 300
        await task_service.session.commit()
        
        timed_out = await task_service.check_timeout(sample_task.id)
        
        assert timed_out is True
    
    @pytest.mark.asyncio
    async def test_get_budget_status(self, task_service, sample_task):
        """Test getting budget status."""
        await task_service.start_task(sample_task.id)
        
        status = await task_service.get_budget_status(sample_task.id)
        
        assert status.task_id == sample_task.id
        assert status.timeout_seconds == 300
        assert status.max_tool_calls == 50
        assert status.tool_calls_used == 0
        assert status.max_token_budget == 100000
        assert status.tokens_used == 0
        assert status.budget_exceeded is False