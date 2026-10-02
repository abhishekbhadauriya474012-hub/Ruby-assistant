"""Ruby Memory - API Router"""

import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ruby.database.connection import get_db_session
from ruby.app.auth.dependencies import get_current_user
from ruby.app.memory.models import (
    MemoryCreate,
    MemoryUpdate,
    MemoryResponse,
    MemoryListResponse,
    MemorySearchRequest,
    ContextBuildRequest,
    ContextResponse,
)
from ruby.app.memory.service import MemoryService
from ruby.database.models import User


router = APIRouter(prefix="/memory", tags=["memory"])


@router.post("", response_model=MemoryResponse, status_code=status.HTTP_201_CREATED)
async def create_memory(
    memory_data: MemoryCreate,
    task_id: Optional[uuid.UUID] = Query(None),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> MemoryResponse:
    """Create a new memory record."""
    service = MemoryService(session)
    memory = await service.create_memory(current_user.id, memory_data, task_id)
    return MemoryResponse.model_validate(memory)


@router.get("", response_model=MemoryListResponse)
async def list_memories(
    kind: Optional[str] = Query(None),
    source: Optional[str] = Query(None),
    scope: Optional[str] = Query(None),
    tags: Optional[List[str]] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> MemoryListResponse:
    """List memories for the current user."""
    from ruby.database.models import MemoryKind, MemorySource
    
    service = MemoryService(session)
    
    kind_enum = None
    if kind:
        try:
            kind_enum = MemoryKind(kind)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid kind: {kind}")
    
    source_enum = None
    if source:
        try:
            source_enum = MemorySource(source)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid source: {source}")
    
    return await service.list_memories(
        current_user.id, kind_enum, source_enum, scope, tags, page, page_size
    )


@router.post("/search", response_model=MemoryListResponse)
async def search_memories(
    request: MemorySearchRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> MemoryListResponse:
    """Search memories."""
    service = MemoryService(session)
    return await service.search_memories(current_user.id, request)


@router.get("/{memory_id}", response_model=MemoryResponse)
async def get_memory(
    memory_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> MemoryResponse:
    """Get a memory by ID."""
    service = MemoryService(session)
    memory = await service.get_memory(memory_id, current_user.id)
    return MemoryResponse.model_validate(memory)


@router.patch("/{memory_id}", response_model=MemoryResponse)
async def update_memory(
    memory_id: uuid.UUID,
    memory_data: MemoryUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> MemoryResponse:
    """Update a memory record."""
    service = MemoryService(session)
    memory = await service.update_memory(memory_id, current_user.id, memory_data)
    return MemoryResponse.model_validate(memory)


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(
    memory_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Delete a memory record."""
    service = MemoryService(session)
    await service.delete_memory(memory_id, current_user.id)


@router.post("/context", response_model=ContextResponse)
async def build_context(
    request: ContextBuildRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ContextResponse:
    """Build context for a task."""
    service = MemoryService(session)
    return await service.build_context(current_user.id, request)