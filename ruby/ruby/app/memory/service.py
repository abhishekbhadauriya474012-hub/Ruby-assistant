"""Ruby Memory - Service Layer"""

import uuid
import sqlalchemy as sa
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List, Tuple
from sqlalchemy import select, func, and_, or_, text
from sqlalchemy.ext.asyncio import AsyncSession

from ruby.config.settings import get_settings
from ruby.core.exceptions import MemoryError, ValidationError
from ruby.database.models import Memory, MemoryKind, MemorySource, User, Task
from ruby.app.memory.models import (
    MemoryCreate,
    MemoryUpdate,
    MemoryResponse,
    MemoryListResponse,
    MemorySearchRequest,
    ContextBuildRequest,
    ContextResponse,
)


class MemoryService:
    """Service for managing memory/context."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.settings = get_settings()
    
    async def create_memory(
        self,
        user_id: uuid.UUID,
        memory_data: MemoryCreate,
        task_id: Optional[uuid.UUID] = None
    ) -> Memory:
        """Create a new memory record."""
        # Validate task ownership if provided
        if task_id:
            task_result = await self.session.execute(
                select(Task).where(Task.id == task_id, Task.user_id == user_id)
            )
            if not task_result.scalar_one_or_none():
                raise ValidationError("Task not found or access denied")
        
        # Check limits for durable memory
        if memory_data.kind == MemoryKind.DURABLE:
            count_result = await self.session.execute(
                select(func.count()).where(
                    Memory.user_id == user_id,
                    Memory.kind == MemoryKind.DURABLE
                )
            )
            count = count_result.scalar()
            if count >= self.settings.memory.max_durable_memory_items:
                raise MemoryError(
                    f"Durable memory limit reached: {self.settings.memory.max_durable_memory_items}"
                )
        
        memory = Memory(
            user_id=user_id,
            task_id=task_id,
            kind=memory_data.kind,
            source=memory_data.source,
            key=memory_data.key,
            value=memory_data.value,
            confidence=memory_data.confidence,
            scope=memory_data.scope,
            tags=memory_data.tags,
            expires_at=memory_data.expires_at,
            provenance=memory_data.provenance,
        )
        
        self.session.add(memory)
        await self.session.commit()
        await self.session.refresh(memory)
        
        return memory
    
    async def get_memory(self, memory_id: uuid.UUID, user_id: uuid.UUID) -> Memory:
        """Get a memory by ID."""
        result = await self.session.execute(
            select(Memory).where(Memory.id == memory_id, Memory.user_id == user_id)
        )
        memory = result.scalar_one_or_none()
        
        if not memory:
            raise MemoryError(f"Memory not found: {memory_id}")
        
        return memory
    
    async def update_memory(
        self,
        memory_id: uuid.UUID,
        user_id: uuid.UUID,
        memory_data: MemoryUpdate
    ) -> Memory:
        """Update a memory record."""
        memory = await self.get_memory(memory_id, user_id)
        
        if memory_data.value is not None:
            memory.value = memory_data.value
        if memory_data.confidence is not None:
            memory.confidence = memory_data.confidence
        if memory_data.scope is not None:
            memory.scope = memory_data.scope
        if memory_data.tags is not None:
            memory.tags = memory_data.tags
        if memory_data.expires_at is not None:
            memory.expires_at = memory_data.expires_at
        
        memory.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(memory)
        
        return memory
    
    async def delete_memory(self, memory_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Delete a memory record."""
        memory = await self.get_memory(memory_id, user_id)
        
        await self.session.delete(memory)
        await self.session.commit()
        
        return True
    
    async def list_memories(
        self,
        user_id: uuid.UUID,
        kind: Optional[MemoryKind] = None,
        source: Optional[MemorySource] = None,
        scope: Optional[str] = None,
        tags: Optional[List[str]] = None,
        page: int = 1,
        page_size: int = 50
    ) -> MemoryListResponse:
        """List memories for a user."""
        query = select(Memory).where(Memory.user_id == user_id)
        
        # Filter expired
        query = query.where(
            or_(
                Memory.expires_at.is_(None),
                Memory.expires_at > datetime.now(timezone.utc)
            )
        )
        
        if kind:
            query = query.where(Memory.kind == kind)
        if source:
            query = query.where(Memory.source == source)
        if scope:
            query = query.where(Memory.scope == scope)
        if tags:
            for tag in tags:
                query = query.where(Memory.tags.contains([tag]))
        
        # Count total
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(count_query)
        total = total_result.scalar()
        
        # Apply pagination
        query = query.order_by(Memory.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        
        result = await self.session.execute(query)
        memories = result.scalars().all()
        
        return MemoryListResponse(
            memories=[MemoryResponse.model_validate(m) for m in memories],
            total=total
        )
    
    async def search_memories(
        self,
        user_id: uuid.UUID,
        request: MemorySearchRequest
    ) -> MemoryListResponse:
        """Search memories (simple text search for Phase 1)."""
        query = select(Memory).where(Memory.user_id == user_id)
        
        # Filter expired
        query = query.where(
            or_(
                Memory.expires_at.is_(None),
                Memory.expires_at > datetime.now(timezone.utc)
            )
        )
        
        if request.kind:
            query = query.where(Memory.kind == request.kind)
        if request.source:
            query = query.where(Memory.source == request.source)
        if request.scope:
            query = query.where(Memory.scope == request.scope)
        if request.tags:
            for tag in request.tags:
                query = query.where(Memory.tags.contains([tag]))
        
        # Simple text search on value (JSONB)
        if request.query:
            # Search in JSON value - this is a simple implementation
            query = query.where(
                Memory.value.cast(sa.Text).ilike(f"%{request.query}%")
            )
        
        query = query.order_by(Memory.created_at.desc())
        query = query.offset(request.offset).limit(request.limit)
        
        result = await self.session.execute(query)
        memories = result.scalars().all()
        
        # Get total count for pagination
        count_query = select(func.count()).select_from(
            select(Memory).where(Memory.user_id == user_id).subquery()
        )
        total_result = await self.session.execute(count_query)
        total = total_result.scalar()
        
        return MemoryListResponse(
            memories=[MemoryResponse.model_validate(m) for m in memories],
            total=total
        )
    
    async def build_context(
        self,
        user_id: uuid.UUID,
        request: ContextBuildRequest
    ) -> ContextResponse:
        """Build context for a task."""
        # Get system policy (would come from config in real implementation)
        system_policy = (
            "You are Ruby, a personal AI assistant. "
            "Respect user permissions and privacy. "
            "Only use capabilities you are authorized to use. "
            "Maintain user context across interactions."
        )
        
        # Get task context if provided
        task_context = None
        if request.task_id:
            task_result = await self.session.execute(
                select(Task).where(Task.id == request.task_id, Task.user_id == user_id)
            )
            task = task_result.scalar_one_or_none()
            if task:
                task_context = task.context
        
        # Build memory query
        query = select(Memory).where(Memory.user_id == user_id)
        
        # Filter expired
        query = query.where(
            or_(
                Memory.expires_at.is_(None),
                Memory.expires_at > datetime.now(timezone.utc)
            )
        )
        
        if request.include_kinds:
            query = query.where(Memory.kind.in_(request.include_kinds))
        else:
            # Default: include durable, project, preference, fact
            query = query.where(Memory.kind.in_([
                MemoryKind.DURABLE,
                MemoryKind.PROJECT,
                MemoryKind.PREFERENCE,
                MemoryKind.FACT,
                MemoryKind.CONTEXT,
            ]))
        
        if request.scopes:
            query = query.where(Memory.scope.in_(request.scopes))
        
        query = query.where(Memory.confidence >= request.min_confidence)
        query = query.order_by(Memory.created_at.desc())
        query = query.limit(request.max_items)
        
        result = await self.session.execute(query)
        memories = result.scalars().all()
        
        # Get available capabilities (simplified for Phase 1)
        from ruby.database.models import Capability, CapabilityStatus
        cap_result = await self.session.execute(
            select(Capability).where(Capability.status == CapabilityStatus.ACTIVE)
        )
        capabilities = cap_result.scalars().all()
        
        capability_list = [
            {
                "id": str(c.id),
                "name": c.name,
                "display_name": c.display_name,
                "description": c.description,
                "risk_level": c.risk_level.value,
            }
            for c in capabilities
        ]
        
        # Get permission summary (simplified)
        from ruby.database.models import Permission, PermissionAction, PermissionDecision
        perm_result = await self.session.execute(
            select(Permission).where(
                Permission.user_id == user_id,
                Permission.decision == PermissionDecision.ALLOWED
            )
        )
        permissions = perm_result.scalars().all()
        
        permission_summary = {}
        for perm in permissions:
            if perm.capability_id not in permission_summary:
                permission_summary[perm.capability_id] = []
            permission_summary[perm.capability_id].append(perm.action.value)
        
        return ContextResponse(
            system_policy=system_policy,
            task_context=task_context,
            memories=[MemoryResponse.model_validate(m) for m in memories],
            capabilities=capability_list,
            permissions=permission_summary,
            built_at=datetime.now(timezone.utc)
        )
    
    async def cleanup_expired_memories(self) -> int:
        """Clean up expired memories."""
        result = await self.session.execute(
            select(Memory).where(
                Memory.expires_at.is_not(None),
                Memory.expires_at < datetime.now(timezone.utc)
            )
        )
        expired = result.scalars().all()
        
        count = 0
        for memory in expired:
            await self.session.delete(memory)
            count += 1
        
        await self.session.commit()
        
        return count