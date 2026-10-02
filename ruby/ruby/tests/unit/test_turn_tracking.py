"""Phase 4.2.1 Dedicated Tests for Turn Tracking"""

import uuid
import pytest
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ruby.app.tasks.models import TaskCreate, TaskUpdate, TaskPriority
from ruby.app.tasks.service import TaskService
from ruby.app.tools.service import ToolExecutionService, ToolExecutionRequest, ToolService
from ruby.app.tools.models import ToolCreate, ToolStatus, ToolRiskLevel
from ruby.app.capabilities.models import CapabilityCreate
from ruby.app.capabilities.service import CapabilityService
from ruby.database.models import Task, ToolInvocation, Tool, Capability, User
from ruby.config.settings import get_settings


class TestTaskTurnTracking:
    """Tests for Task max_turns, current_turn, turn_count fields."""

    async def test_task_creation_uses_configured_default_max_turns(
        self,
        db_session: AsyncSession,
        test_user: User
    ):
        """Task creation uses configured default max_turns when not specified."""
        task_service = TaskService(db_session)

        task_data = TaskCreate(
            title="Test Task",
            description="Test description",
            priority=TaskPriority.NORMAL
        )

        task = await task_service.create_task(test_user.id, task_data)

        # Should use default from settings (10)
        assert task.max_turns == 10
        assert task.current_turn == 0
        assert task.turn_count == 0

    async def test_task_creation_persists_explicit_max_turns(
        self,
        db_session: AsyncSession,
        test_user: User
    ):
        """Task creation persists explicitly supplied max_turns."""
        task_service = TaskService(db_session)

        task_data = TaskCreate(
            title="Test Task",
            description="Test description",
            priority=TaskPriority.NORMAL,
            max_turns=25
        )

        task = await task_service.create_task(test_user.id, task_data)

        assert task.max_turns == 25
        assert task.current_turn == 0
        assert task.turn_count == 0

    async def test_task_create_max_turns_validation_rejects_below_1(
        self,
    ):
        """TaskCreate max_turns validation rejects values below 1."""
        with pytest.raises(ValueError):
            TaskCreate(
                title="Test Task",
                max_turns=0
            )

    async def test_task_create_max_turns_validation_rejects_above_50(
        self,
    ):
        """TaskCreate max_turns validation rejects values above 50."""
        with pytest.raises(ValueError):
            TaskCreate(
                title="Test Task",
                max_turns=51
            )

    async def test_task_update_persists_explicit_max_turns(
        self,
        db_session: AsyncSession,
        test_user: User
    ):
        """Task update persists explicitly supplied max_turns."""
        task_service = TaskService(db_session)

        # Create task with default max_turns
        task_data = TaskCreate(
            title="Test Task",
            priority=TaskPriority.NORMAL
        )
        task = await task_service.create_task(test_user.id, task_data)
        assert task.max_turns == 10

        # Update max_turns
        update_data = TaskUpdate(max_turns=15)
        updated_task = await task_service.update_task(task.id, test_user.id, update_data)

        assert updated_task.max_turns == 15

    async def test_task_update_without_max_turns_preserves_existing(
        self,
        db_session: AsyncSession,
        test_user: User
    ):
        """Task update without max_turns preserves the existing value."""
        task_service = TaskService(db_session)

        # Create task with custom max_turns
        task_data = TaskCreate(
            title="Test Task",
            priority=TaskPriority.NORMAL,
            max_turns=20
        )
        task = await task_service.create_task(test_user.id, task_data)
        assert task.max_turns == 20

        # Update without max_turns
        update_data = TaskUpdate(title="Updated Title")
        updated_task = await task_service.update_task(task.id, test_user.id, update_data)

        assert updated_task.max_turns == 20  # Should remain unchanged
        assert updated_task.title == "Updated Title"

    async def test_task_response_serializes_turn_fields(
        self,
        db_session: AsyncSession,
        test_user: User
    ):
        """TaskResponse correctly serializes max_turns, current_turn, turn_count."""
        from ruby.app.tasks.models import TaskResponse

        task_service = TaskService(db_session)

        task_data = TaskCreate(
            title="Test Task",
            priority=TaskPriority.NORMAL,
            max_turns=30
        )
        task = await task_service.create_task(test_user.id, task_data)

        # Convert to response model
        response = TaskResponse.model_validate(task)

        assert response.max_turns == 30
        assert response.current_turn == 0
        assert response.turn_count == 0


class TestToolInvocationTurnTracking:
    """Tests for ToolInvocation turn_number field."""

    async def test_tool_invocation_defaults_turn_number_to_1(
        self,
        db_session: AsyncSession,
        test_user: User,
        sample_task: Task,
    ):
        """ToolInvocation defaults turn_number to 1 when no turn is supplied."""
        # Create a tool and capability first
        capability_service = CapabilityService(db_session)
        from ruby.app.capabilities.models import CapabilityCreate
        capability = await capability_service.register_capability(
            CapabilityCreate(
                name="test_capability_turn1",
                display_name="Test Capability",
                description="Test capability",
                version="1.0.0"
            )
        )

        tool_service = ToolService(db_session)
        tool = await tool_service.register_tool(
            ToolCreate(
                name="test_tool_turn1",
                display_name="Test Tool",
                version="1.0.0",
                description="Test tool",
                capability_id=capability.id,
                input_schema={"type": "object", "properties": {}},
                implementation="ruby.tools.system_info:get_system_info"
            )
        )

        # Create invocation directly with default turn_number
        invocation = ToolInvocation(
            task_id=sample_task.id,
            user_id=test_user.id,
            tool_id=tool.id,
            capability_id=capability.id,
            invocation_id="test_inv_001",
            input_args={"param": "value"},
            permission_decision="allowed",
            status="pending",
            started_at=datetime.now(),
        )

        db_session.add(invocation)
        await db_session.commit()
        await db_session.refresh(invocation)

        assert invocation.turn_number == 1

    async def test_tool_invocation_persists_non_default_turn_number(
        self,
        db_session: AsyncSession,
        test_user: User,
        sample_task: Task,
    ):
        """Tool invocation persists a non-default turn_number."""
        # Create a tool and capability first
        capability_service = CapabilityService(db_session)
        capability = await capability_service.register_capability(
            CapabilityCreate(
                name="test_capability_turn2",
                display_name="Test Capability",
                description="Test capability",
                version="1.0.0"
            )
        )

        tool_service = ToolService(db_session)
        tool = await tool_service.register_tool(
            ToolCreate(
                name="test_tool_turn2",
                display_name="Test Tool",
                version="1.0.0",
                description="Test tool",
                capability_id=capability.id,
                input_schema={"type": "object", "properties": {}},
                implementation="ruby.tools.system_info:get_system_info"
            )
        )

        invocation = ToolInvocation(
            task_id=sample_task.id,
            user_id=test_user.id,
            tool_id=tool.id,
            capability_id=capability.id,
            invocation_id="test_inv_002",
            input_args={"param": "value"},
            permission_decision="allowed",
            status="pending",
            started_at=datetime.now(),
            turn_number=3
        )

        db_session.add(invocation)
        await db_session.commit()
        await db_session.refresh(invocation)

        assert invocation.turn_number == 3

    async def test_failed_tool_invocation_preserves_turn_number(
        self,
        db_session: AsyncSession,
        test_user: User,
        sample_task: Task,
    ):
        """Failed tool invocation preserves the correct turn_number."""
        # Create a tool and capability first
        capability_service = CapabilityService(db_session)
        capability = await capability_service.register_capability(
            CapabilityCreate(
                name="test_capability_turn3",
                display_name="Test Capability",
                description="Test capability",
                version="1.0.0"
            )
        )

        tool_service = ToolService(db_session)
        tool = await tool_service.register_tool(
            ToolCreate(
                name="test_tool_turn3",
                display_name="Test Tool",
                version="1.0.0",
                description="Test tool",
                capability_id=capability.id,
                input_schema={"type": "object", "properties": {}},
                implementation="ruby.tools.system_info:get_system_info"
            )
        )

        invocation = ToolInvocation(
            task_id=sample_task.id,
            user_id=test_user.id,
            tool_id=tool.id,
            capability_id=capability.id,
            invocation_id="test_inv_003",
            input_args={"param": "value"},
            permission_decision="error",
            status="failed",
            started_at=datetime.now(),
            completed_at=datetime.now(),
            error_code="EXECUTION_ERROR",
            error_message="Test error",
            turn_number=2
        )

        db_session.add(invocation)
        await db_session.commit()
        await db_session.refresh(invocation)

        assert invocation.turn_number == 2
        assert invocation.status == "failed"


class TestToolExecutionServiceTurnTracking:
    """Tests for ToolExecutionService turn_number persistence."""

    async def test_execute_tool_sets_turn_number_from_task_current_turn(
        self,
        db_session: AsyncSession,
        test_user: User,
        sample_task: Task,
    ):
        """Tool execution sets turn_number from task.current_turn + 1."""
        # Create a tool and capability
        capability_service = CapabilityService(db_session)
        capability = await capability_service.register_capability(
            CapabilityCreate(
                name="test_capability_exec1",
                display_name="Test Capability",
                description="Test capability",
                version="1.0.0"
            )
        )

        tool_service = ToolService(db_session)
        tool = await tool_service.register_tool(
            ToolCreate(
                name="test_tool_exec1",
                display_name="Test Tool",
                version="1.0.0",
                description="Test tool",
                capability_id=capability.id,
                input_schema={"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
                implementation="ruby.tools.system_info:get_system_info"
            )
        )

        # Set task to a specific turn and RUNNING status
        sample_task.current_turn = 2
        sample_task.status = "running"
        await db_session.commit()

        tool_execution_service = ToolExecutionService(db_session)

        request = ToolExecutionRequest(
            tool_id=tool.id,
            input_args={"query": "test"}
        )

        response = await tool_execution_service.execute_tool(
            task_id=sample_task.id,
            user_id=test_user.id,
            request=request
        )

        # Check that invocation was created with correct turn_number
        result = await db_session.execute(
            select(ToolInvocation).where(ToolInvocation.task_id == sample_task.id)
        )
        invocation = result.scalar_one_or_none()

        assert invocation is not None
        assert invocation.turn_number == 3  # current_turn (2) + 1

    async def test_failed_tool_execution_preserves_turn_number(
        self,
        db_session: AsyncSession,
        test_user: User,
        sample_task: Task,
    ):
        """Failed tool execution preserves turn_number."""
        # Create a tool and capability
        capability_service = CapabilityService(db_session)
        capability = await capability_service.register_capability(
            CapabilityCreate(
                name="test_capability_exec2",
                display_name="Test Capability",
                description="Test capability",
                version="1.0.0"
            )
        )

        tool_service = ToolService(db_session)
        tool = await tool_service.register_tool(
            ToolCreate(
                name="test_tool_exec2",
                display_name="Test Tool",
                version="1.0.0",
                description="Test tool",
                capability_id=capability.id,
                input_schema={"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
                implementation="ruby.tools.system_info:get_system_info"
            )
        )

        sample_task.current_turn = 1
        sample_task.status = "running"
        await db_session.commit()

        tool_execution_service = ToolExecutionService(db_session)

        # Use missing required field to trigger validation error
        request = ToolExecutionRequest(
            tool_id=tool.id,
            input_args={"wrong_field": "test"}  # Missing required "query" field
        )

        response = await tool_execution_service.execute_tool(
            task_id=sample_task.id,
            user_id=test_user.id,
            request=request
        )

        assert response.success is False
        assert response.error_code == "VALIDATION_ERROR"

        # Check that failed invocation was recorded with correct turn_number
        result = await db_session.execute(
            select(ToolInvocation).where(ToolInvocation.task_id == sample_task.id)
        )
        invocation = result.scalar_one_or_none()

        assert invocation is not None
        assert invocation.turn_number == 2  # current_turn (1) + 1
        assert invocation.status == "failed"