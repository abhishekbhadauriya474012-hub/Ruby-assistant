"""Unit Tests for Memory Service"""

import pytest
import uuid
from datetime import datetime, timedelta

from ruby.app.memory.models import (
    MemoryCreate,
    MemoryUpdate,
    MemoryKind,
    MemorySource,
    MemorySearchRequest,
    ContextBuildRequest,
)
from ruby.database.models import Task, TaskStatus, TaskPriority
from ruby.core.exceptions import MemoryError, ValidationError


class TestMemoryService:
    """Tests for MemoryService."""
    
    @pytest.mark.asyncio
    async def test_create_memory(self, memory_service, test_user):
        """Test creating a memory record."""
        memory_data = MemoryCreate(
            kind=MemoryKind.DURABLE,
            source=MemorySource.USER,
            key="preference.theme",
            value={"theme": "dark", "language": "en"},
            confidence=90,
            scope="global",
            tags=["preference", "ui"],
        )
        
        memory = await memory_service.create_memory(test_user.id, memory_data)
        
        assert memory.id is not None
        assert memory.user_id == test_user.id
        assert memory.kind == MemoryKind.DURABLE
        assert memory.source == MemorySource.USER
        assert memory.key == "preference.theme"
        assert memory.value == {"theme": "dark", "language": "en"}
        assert memory.confidence == 90
        assert memory.scope == "global"
        assert "preference" in memory.tags
    
    @pytest.mark.asyncio
    async def test_create_memory_with_task(self, memory_service, test_user):
        """Test creating memory linked to a task."""
        # Create a task first
        task = Task(
            user_id=test_user.id,
            title="Test Task",
            status=TaskStatus.PENDING,
            priority=TaskPriority.NORMAL,
        )
        memory_service.session.add(task)
        await memory_service.session.commit()
        await memory_service.session.refresh(task)
        
        memory_data = MemoryCreate(
            kind=MemoryKind.PROJECT,
            source=MemorySource.ASSISTANT,
            value={"summary": "Task completed successfully"},
            confidence=100,
            scope=f"project:{task.id}",
        )
        
        memory = await memory_service.create_memory(test_user.id, memory_data, task.id)
        
        assert memory.task_id == task.id
        assert memory.scope == f"project:{task.id}"
    
    @pytest.mark.asyncio
    async def test_get_memory(self, memory_service, test_user):
        """Test getting a memory by ID."""
        memory_data = MemoryCreate(
            kind=MemoryKind.FACT,
            source=MemorySource.USER,
            value={"fact": "User likes coffee"},
        )
        
        created = await memory_service.create_memory(test_user.id, memory_data)
        memory = await memory_service.get_memory(created.id, test_user.id)
        
        assert memory.id == created.id
        assert memory.value == {"fact": "User likes coffee"}
    
    @pytest.mark.asyncio
    async def test_get_memory_not_found(self, memory_service, test_user):
        """Test getting non-existent memory."""
        with pytest.raises(MemoryError):
            await memory_service.get_memory(uuid.uuid4(), test_user.id)
    
    @pytest.mark.asyncio
    async def test_update_memory(self, memory_service, test_user):
        """Test updating a memory."""
        memory_data = MemoryCreate(
            kind=MemoryKind.PREFERENCE,
            source=MemorySource.USER,
            value={"setting": "value1"},
        )
        
        created = await memory_service.create_memory(test_user.id, memory_data)
        
        update_data = MemoryUpdate(
            value={"setting": "value2", "new_setting": "value3"},
            confidence=80,
        )
        
        updated = await memory_service.update_memory(created.id, test_user.id, update_data)
        
        assert updated.value == {"setting": "value2", "new_setting": "value3"}
        assert updated.confidence == 80
    
    @pytest.mark.asyncio
    async def test_delete_memory(self, memory_service, test_user):
        """Test deleting a memory."""
        memory_data = MemoryCreate(
            kind=MemoryKind.CONTEXT,
            source=MemorySource.SYSTEM,
            value={"temp": "data"},
        )
        
        created = await memory_service.create_memory(test_user.id, memory_data)
        
        success = await memory_service.delete_memory(created.id, test_user.id)
        
        assert success is True
        
        with pytest.raises(MemoryError):
            await memory_service.get_memory(created.id, test_user.id)
    
    @pytest.mark.asyncio
    async def test_list_memories(self, memory_service, test_user):
        """Test listing memories."""
        for i in range(3):
            memory_data = MemoryCreate(
                kind=MemoryKind.DURABLE,
                source=MemorySource.USER,
                value={"index": i},
                tags=[f"tag{i}"],
            )
            await memory_service.create_memory(test_user.id, memory_data)
        
        result = await memory_service.list_memories(test_user.id, page=1, page_size=10)
        
        assert result.total >= 3
        assert len(result.memories) >= 3
    
    @pytest.mark.asyncio
    async def test_list_memories_with_filters(self, memory_service, test_user):
        """Test listing memories with filters."""
        memory_data = MemoryCreate(
            kind=MemoryKind.FACT,
            source=MemorySource.USER,
            value={"fact": "filtered"},
            scope="test_scope",
            tags=["filter_test"],
        )
        await memory_service.create_memory(test_user.id, memory_data)
        
        # Filter by kind
        result = await memory_service.list_memories(test_user.id, kind=MemoryKind.FACT)
        assert all(m.kind == MemoryKind.FACT for m in result.memories)
        
        # Filter by scope
        result = await memory_service.list_memories(test_user.id, scope="test_scope")
        assert all(m.scope == "test_scope" for m in result.memories)
        
        # Filter by tags
        result = await memory_service.list_memories(test_user.id, tags=["filter_test"])
        assert all("filter_test" in (m.tags or []) for m in result.memories)
    
    @pytest.mark.asyncio
    async def test_search_memories(self, memory_service, test_user):
        """Test searching memories."""
        memory_data = MemoryCreate(
            kind=MemoryKind.DURABLE,
            source=MemorySource.USER,
            value={"content": "important information about project alpha"},
        )
        await memory_service.create_memory(test_user.id, memory_data)
        
        search_request = MemorySearchRequest(
            query="project alpha",
            limit=10,
        )
        
        result = await memory_service.search_memories(test_user.id, search_request)
        
        assert result.total >= 1
        assert len(result.memories) >= 1
        assert "project alpha" in str(result.memories[0].value).lower()
    
    @pytest.mark.asyncio
    async def test_build_context(self, memory_service, test_user):
        """Test building context for a task."""
        # Create some memories
        for kind in [MemoryKind.DURABLE, MemoryKind.PREFERENCE, MemoryKind.FACT]:
            memory_data = MemoryCreate(
                kind=kind,
                source=MemorySource.USER,
                value={f"{kind.value}_data": "test"},
                confidence=80,
            )
            await memory_service.create_memory(test_user.id, memory_data)
        
        request = ContextBuildRequest(
            max_items=20,
            min_confidence=50,
        )
        
        context = await memory_service.build_context(test_user.id, request)
        
        assert context.system_policy is not None
        assert len(context.memories) >= 3
        assert len(context.capabilities) >= 0
        assert isinstance(context.permissions, dict)
    
    @pytest.mark.asyncio
    async def test_build_context_with_task(self, memory_service, test_user):
        """Test building context with task context."""
        task = Task(
            user_id=test_user.id,
            title="Context Task",
            status=TaskStatus.PENDING,
            priority=TaskPriority.NORMAL,
            context={"task_specific": "data"},
        )
        memory_service.session.add(task)
        await memory_service.session.commit()
        await memory_service.session.refresh(task)
        
        request = ContextBuildRequest(
            task_id=task.id,
            max_items=10,
        )
        
        context = await memory_service.build_context(test_user.id, request)
        
        assert context.task_context == {"task_specific": "data"}
    
    @pytest.mark.asyncio
    async def test_create_memory_exceeds_durable_limit(self, memory_service, test_user):
        """Test durable memory limit enforcement."""
        # This test would require creating many memories
        # Skipping for now as it requires setting a low limit in config
        pass